"""A service behind idle-socket-supervisor must start, and answer for itself, when another program has its port.

On 2026-12-31 another program held the OCR service's inner port. OCR crashed every ten seconds, and in between the
supervisor took that program for OCR and handed it the requests, screenshots included.

usage: test_idle_socket_supervisor.py supervisor <path of the program>
       test_idle_socket_supervisor.py unit <json: {"name", "command", "environment"} of a real unit>
"""

import http.client
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

WHAT, TARGET = sys.argv[1:3]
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

    def start_fake(self, port, delay=0.0, shape="direct"):
        note = os.path.join(self.dir, f"note-{time.monotonic_ns()}")
        inner = "@UPSTREAM_PORT@" if port == "auto" else str(port)
        proc = self.start(
            [TARGET, sys.executable, self.fake, inner, note, str(delay), shape],
            {"UPSTREAM_PORT": str(port), "STARTUP_TIMEOUT": "20", "IDLE_TIMEOUT": "60"},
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


class RealUnit(Case):
    def test_starts_while_other_programs_hold_its_ports(self):
        """The unit as it is deployed, with every port it names already taken, and 18090, which was the one."""
        with open(TARGET) as file:
            unit = json.load(file)
        named = {
            int(value)
            for key, value in unit["environment"].items()
            if "PORT" in key and re.fullmatch(r"[0-9]{4,5}", value)
        }
        strangers = [self.stranger(port) for port in named | {18090}]
        self.start(unit["command"], unit["environment"])
        answer = get(self.port, "/healthz")
        self.assertEqual(
            answer, b"ok\n", f"{unit['name']} does not start when another program has its port\n{self.log()[-1500:]}"
        )
        self.assert_not_leaked(*strangers)


class Supervisor(Case):
    def test_the_stranger_would_be_noticed(self):
        stranger = self.stranger(free_port())
        self.assertEqual(get(stranger.sock.getsockname()[1]), STRANGER)
        self.assertEqual(len(stranger.seen), 1)

    def test_serves_on_a_fixed_port(self):
        self.start_fake(free_port())
        self.assertEqual(get(self.port), CHILD, self.log())

    def test_serves_from_a_grandchild(self):
        self.start_fake("auto", shape="nested")
        self.assertEqual(get(self.port), CHILD, self.log())

    def test_a_taken_fixed_port_is_named_and_never_forwarded_to(self):
        port = free_port()
        stranger = self.stranger(port)
        answers = []
        visitor = threading.Thread(target=lambda: answers.append(get(self.port, timeout=4)), daemon=True)
        visitor.start()
        proc, _ = self.start_fake(port)
        self.assertNotEqual(proc.wait(timeout=20), 0)
        visitor.join()
        self.assertNotIn(STRANGER, answers)
        self.assert_not_leaked(stranger)
        self.assertRegex(self.log(), f"port {port} is held by another program")

    def test_port_taken_while_the_service_starts(self):
        """The visitor waits, the first start is lost, the restart serves them."""
        answers = []
        visitor = threading.Thread(target=lambda: answers.append(get(self.port, timeout=30)), daemon=True)
        visitor.start()
        proc, note = self.start_fake("auto", delay=1.0)
        stranger = self.stranger(self.note(note)[0])
        self.assertNotEqual(proc.wait(timeout=20), 0)
        self.assert_not_leaked(stranger)
        self.start_fake("auto")
        visitor.join()
        self.assertEqual(answers, [CHILD], self.log())
        self.assert_not_leaked(stranger)

    def test_port_taken_after_the_service_died(self):
        _, note = self.start_fake("auto")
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
    unittest.main(argv=[sys.argv[0], {"supervisor": "Supervisor", "unit": "RealUnit"}[WHAT]])
