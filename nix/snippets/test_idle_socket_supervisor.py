"""A service behind idle-socket-supervisor must start, and answer for itself, whatever other programs do with ports.

On 2026-12-31 another program held a service's inner port. The service crashed every ten seconds, and in between the
supervisor took that program for the service and handed it the requests, private files included.

usage: test_idle_socket_supervisor.py supervisor <the supervisor>
       test_idle_socket_supervisor.py units <the supervisor> <json: {"<unit>": {"command", "environment"}}>
"""

import http.client
import json
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

WHAT, SUPERVISOR, *UNITS = sys.argv[1:]
BASH = shutil.which("bash")
STRANGER = b"answer from a stranger"
CHILD = b"answer from the service"

# Announces the port it was given, takes its time, then serves. "nested" serves from a grandchild, as `uv run` does.
FAKE_SERVICE = r"""
import http.server, os, subprocess, sys, time
port, note, delay, nested = int(sys.argv[1]), sys.argv[2], float(sys.argv[3]), sys.argv[4] == "nested"
if nested:
    sys.exit(subprocess.call([sys.executable, __file__, str(port), note, str(delay), "direct"]))
open(note + ".tmp", "w").write(f"{port} {os.getpid()}")
os.rename(note + ".tmp", note)
time.sleep(delay)
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"answer from the service")
    def log_message(self, *args):
        pass
http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
"""

# Stands in for a unit's real program: serves on the port the supervisor picked, and says whether the real program
# would have learned that port from its own arguments or settings.
STAND_IN = r"""
import http.server, os, re, sys
port = os.environ.pop("UPSTREAM_PORT")
told = any(re.search(rf"(?<![0-9]){port}(?![0-9])", text) for text in [*sys.argv[1:], *os.environ.values()])
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"answer from the service" if told else b"the service is never told which port to use")
    def log_message(self, *args):
        pass
http.server.ThreadingHTTPServer(("127.0.0.1", int(port)), Handler).serve_forever()
"""


class Stranger:
    """Another program on a port: answers every request and remembers what it was sent."""

    def __init__(self, port):
        self.seen = []
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self.sock.bind(("127.0.0.1", port))
        except OSError:
            self.sock.close()
            raise
        self.sock.listen(64)
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self.answer, args=(conn,), daemon=True).start()

    def answer(self, conn):
        with conn:
            data = conn.recv(65536)
            if data:
                self.seen.append(data)
                conn.sendall(b"HTTP/1.0 200 OK\r\n\r\n" + STRANGER)

    def close(self):
        if self.sock.fileno() != -1:
            self.sock.shutdown(socket.SHUT_RDWR)
            self.sock.close()


def get(port, path="/", timeout=20):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request("GET", path)
        return conn.getresponse().read()
    except (OSError, http.client.HTTPException) as error:
        return f"no answer: {type(error).__name__}".encode()
    finally:
        conn.close()


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_for(what, condition, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = condition()
        if value:
            return value
        time.sleep(0.02)
    raise AssertionError(f"timed out waiting for {what}")


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.fake = os.path.join(self.dir, "service.py")
        with open(self.fake, "w") as file:
            file.write(FAKE_SERVICE)
        # What systemd's .socket holds: it outlives the service, so a waiting visitor is served after a restart.
        self.public = socket.socket()
        self.public.bind(("127.0.0.1", 0))
        self.public.listen(64)
        self.addCleanup(self.public.close)
        self.port = self.public.getsockname()[1]

    def start(self, command, environment):
        fd = self.public.fileno()
        log = open(os.path.join(self.dir, "log"), "ab")
        self.addCleanup(log.close)
        proc = subprocess.Popen(
            [BASH, "-c", f'exec 3<&{fd}; exec "$@"', "activate", *command],
            env={"HOME": self.dir, **environment, "LISTEN_FDS": "1"},
            pass_fds=(fd,),
            stdout=log,
            stderr=log,
            start_new_session=True,
        )
        self.addCleanup(self.stop, proc)
        return proc

    def stop(self, proc):
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()

    def start_fake(self, ports="auto", delay=0.0, shape="direct"):
        note = os.path.join(self.dir, f"note-{time.monotonic_ns()}")
        proc = self.start(
            [SUPERVISOR, sys.executable, self.fake, "@UPSTREAM_PORT@", note, str(delay), shape],
            {"UPSTREAM_PORT": ports, "STARTUP_TIMEOUT": "20", "IDLE_TIMEOUT": "60"},
        )
        return proc, note

    def note(self, path):
        wait_for("the service to start", lambda: os.path.exists(path))
        with open(path) as file:
            return [int(word) for word in file.read().split()]

    def log(self):
        with open(os.path.join(self.dir, "log")) as file:
            return file.read()

    def stranger(self, port):
        stranger = Stranger(port)
        self.addCleanup(stranger.close)
        return stranger

    def assert_not_leaked(self, *strangers):
        for stranger in strangers:
            self.assertEqual(stranger.seen, [], "another program was handed the service's requests")


class Units(Case):
    """Every unit of this machine that runs behind the supervisor, with its real settings and a stand-in program."""

    def test_answers_while_other_programs_hold_every_port_it_names(self):
        with open(UNITS[0]) as file:
            units = json.load(file)
        self.assertTrue(units, "no unit runs behind the supervisor, so this tested nothing")
        for name, unit in units.items():
            with self.subTest(unit=name):
                self.check(unit)

    def check(self, unit):
        stand_in = os.path.join(self.dir, "stand-in.py")
        with open(stand_in, "w") as file:
            file.write(STAND_IN)
        arguments = shlex.split(unit["command"])[2:]
        text = " ".join([*arguments, *unit["environment"].values()])
        named = {int(n) for n in re.findall(r"(?<![0-9.])[0-9]{4,5}(?![0-9.])", text) if 1024 <= int(n) <= 65535}
        strangers = [self.stranger(port) for port in named]
        proc = self.start([SUPERVISOR, sys.executable, stand_in, *arguments], unit["environment"])
        try:
            self.assertEqual(get(self.port, timeout=6), CHILD, self.log()[-600:])
            self.assert_not_leaked(*strangers)
        finally:
            self.stop(proc)
            for stranger in strangers:
                stranger.close()
            open(os.path.join(self.dir, "log"), "w").close()


class Supervisor(Case):
    def test_the_stranger_would_be_noticed(self):
        stranger = self.stranger(free_port())
        self.assertEqual(get(stranger.sock.getsockname()[1]), STRANGER)
        self.assertEqual(len(stranger.seen), 1)

    def test_takes_the_one_free_port_of_its_range(self):
        ports = self.ports_in_a_row(4)
        strangers = [self.stranger(port) for port in ports[:2] + ports[3:]]
        self.start_fake(f"{ports[0]}-{ports[3]}")
        self.assertEqual(get(self.port), CHILD, self.log())
        self.assert_not_leaked(*strangers)

    def ports_in_a_row(self, count):
        while True:
            first = free_port()
            try:
                for port in range(first, first + count):
                    with socket.socket() as sock:
                        sock.bind(("127.0.0.1", port))
                return list(range(first, first + count))
            except (OSError, OverflowError):
                continue

    def test_a_single_port_is_refused(self):
        proc, _ = self.start_fake(str(free_port()))
        self.assertNotEqual(proc.wait(timeout=20), 0)
        self.assertIn("another program can have a single port", self.log())

    def test_serves_from_a_grandchild(self):
        self.start_fake(shape="nested")
        self.assertEqual(get(self.port), CHILD, self.log())

    def test_a_range_with_no_port_left_is_named_and_never_forwarded_to(self):
        ports = self.ports_in_a_row(2)
        strangers = [self.stranger(port) for port in ports]
        proc, _ = self.start_fake(f"{ports[0]}-{ports[1]}")
        self.assertNotEqual(proc.wait(timeout=20), 0)
        self.assertNotEqual(get(self.port, timeout=1), STRANGER)
        self.assert_not_leaked(*strangers)
        self.assertIn(f"other programs hold every port in {ports[0]}-{ports[1]}", self.log())

    def test_port_taken_while_the_service_starts(self):
        """The visitor waits, the first start is lost, the restart serves them."""
        answers = []
        visitor = threading.Thread(target=lambda: answers.append(get(self.port, timeout=30)), daemon=True)
        visitor.start()
        proc, note = self.start_fake(delay=1.0)
        stranger = self.stranger(self.note(note)[0])
        self.assertNotEqual(proc.wait(timeout=20), 0)
        self.assert_not_leaked(stranger)
        self.start_fake()
        visitor.join()
        self.assertEqual(answers, [CHILD], self.log())
        self.assert_not_leaked(stranger)

    def test_port_taken_after_the_service_died(self):
        _, note = self.start_fake()
        self.assertEqual(get(self.port), CHILD, self.log())
        port, pid = self.note(note)
        os.kill(pid, signal.SIGKILL)
        stranger = wait_for("the port to be free", lambda: self.try_stranger(port))
        self.assertNotEqual(get(self.port, timeout=4), STRANGER)
        self.assert_not_leaked(stranger)

    def try_stranger(self, port):
        try:
            return self.stranger(port)
        except OSError:
            return None


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0], {"supervisor": "Supervisor", "units": "Units"}[WHAT]])
