"""On a real kernel: a server's port is refused to every other program, and nothing else is refused to anyone.

Runs as root in a throwaway virtual machine. Units are cgroups with a unit's name, which is all the kernel sees of them.

usage: test_port_guard.py <port-guard> <port-wiring>
"""

import errno
import json
import os
import signal
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path

GUARD, WIRING = sys.argv[1:3]
TOP = Path("/sys/fs/cgroup")
PINS = "/sys/fs/bpf/port-guard"
USER = "user.slice/user-1000.slice/user@1000.service"
SERVER = f"{USER}/app.slice/server.service"
OTHER = f"{USER}/locked.slice/other.service"
SCOPE = f"{USER}/app.slice/run-p1-i2.scope"
MANAGER = f"{USER}/init.scope"
SYSTEM = "system.slice/server.service"
WORK = Path("/tmp/work")


def enter(unit):
    folder = TOP / unit
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "cgroup.procs").write_text(str(os.getpid()))


def attempt(unit, port, host="127.0.0.1", kind=socket.SOCK_STREAM, apart=False):
    """What a program in this unit gets when it asks for the port: "ok" or the name of the error."""
    read, write = os.pipe()
    if (child := os.fork()) == 0:
        try:
            enter(unit)
            if apart:
                os.unshare(os.CLONE_NEWNET)
                subprocess.run(["ip", "link", "set", "lo", "up"], check=True)
            with socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET, kind) as sock:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind((host, port))
                if kind == socket.SOCK_STREAM:
                    sock.listen()
            result = "ok"
        except OSError as error:
            result = errno.errorcode[error.errno]
        os.write(write, result.encode())
        os._exit(0)
    os.waitpid(child, 0)
    os.close(write)
    with os.fdopen(read) as pipe:
        return pipe.read()


class Machine(unittest.TestCase):
    def setUp(self):
        subprocess.run([GUARD, "load"], check=True)
        subprocess.run(["rm", "-rf", WORK], check=True)
        WORK.mkdir(parents=True)
        self.units = {"server.service": "active", "other.service": "active"}
        self.running = []

    def tearDown(self):
        for child in self.running:
            os.kill(child, signal.SIGKILL)
            os.waitpid(child, 0)
        subprocess.run([GUARD, "unload"], check=True)

    def serve(self, unit, port, host="127.0.0.1"):
        read, write = os.pipe()
        if (child := os.fork()) == 0:
            enter(unit)
            sock = socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((host, port))
            sock.listen()
            os.write(write, b"up")
            signal.pause()
        os.close(write)
        self.assertEqual(os.read(read, 2), b"up")
        os.close(read)
        self.running.append(child)
        return child

    def crash(self, child):
        self.running.remove(child)
        os.kill(child, signal.SIGKILL)
        os.waitpid(child, 0)
        self.units["server.service"] = "activating"

    def look(self, declared=None, boot=False):
        """One run of the watcher: real sockets, real guard, and systemd as this test describes it."""
        for name, state in self.units.items():
            unit = WORK / name
            unit.touch()
            os.utime(unit, (1, 1))
            (WORK / f"{name}.shown").write_text(
                f"Id={name}\nLoadState=loaded\nActiveState={state}\nTransient=no\nFragmentPath={unit}\nStateChangeTimestampMonotonic=1\n"
            )
        stub = WORK / "systemctl"
        stub.write_text(
            f'#!/bin/sh\ncase "$*" in *list-sockets*) echo "[]"; exit;; esac\nwhile [ "$1" != -- ]; do shift; done; shift\n'
            f'for u; do cat "{WORK}/$u.shown" 2>/dev/null || printf "Id=%s\\nLoadState=not-found\\nActiveState=inactive\\nTransient=no\\nFragmentPath=\\nStateChangeTimestampMonotonic=0\\n" "$u"; echo; done\n'
        )
        if boot:
            stub.write_text("#!/bin/sh\nsleep 60\n")  # Nothing answers yet, and waiting for it would hang the boot.
        stub.chmod(0o755)
        (WORK / "declared.json").write_text(json.dumps(declared or {}))
        (WORK / "sent.json").write_text("{}")
        done = subprocess.run(
            [WIRING, WORK / "declared.json", WORK / "sent.json", WORK / "state.json", PINS, *(["--boot"] if boot else [])],
            capture_output=True,
            text=True,
            env={**os.environ, "PATH": f"{WORK}:{os.environ['PATH']}"},
            timeout=10,
        )
        self.assertNotIn("Traceback", done.stderr)
        return done.stderr.splitlines()

    def test_a_crashed_server_keeps_its_port(self):
        child = self.serve(SERVER, 7000)
        self.assertEqual(self.look(), [])
        self.crash(child)
        for stranger in (SCOPE, OTHER, "user.slice/user-1000.slice/session-3.scope", "system.slice/docker.service", ""):
            for host in ("127.0.0.1", "0.0.0.0", "::", "::1"):
                self.assertEqual(attempt(stranger, 7000, host), "EADDRINUSE", f"{stranger} {host}")
        self.assertEqual(attempt(SERVER, 7000), "ok")
        self.assertEqual(attempt(f"{SERVER}/deeper/still", 7000), "ok")

    def test_the_refusal_is_reported_once_with_its_owner(self):
        child = self.serve(SERVER, 7000)
        self.look()
        self.crash(child)
        attempt(SCOPE, 7000)
        self.assertRegex("\n".join(self.look()), r"^<4>refused port 7000 to \S+ \(run-p1-i2\.scope\): it belongs to server\.service$")
        self.assertEqual(self.look(), [])

    def test_a_declared_port_is_kept_before_the_server_ever_ran(self):
        self.units["server.service"] = "activating"
        self.look({"7000": "system server.service"}, boot=True)
        self.assertEqual(attempt(SCOPE, 7000), "EADDRINUSE")
        self.assertEqual(attempt(SYSTEM, 7000), "ok")

    def test_what_was_learned_holds_from_the_next_boot(self):
        self.crash(self.serve_and_learn())
        subprocess.run([GUARD, "load"], check=True)
        self.assertEqual(attempt(SCOPE, 7000), "ok")
        self.look(boot=True)
        self.assertEqual(attempt(SCOPE, 7000), "EADDRINUSE")

    def serve_and_learn(self):
        child = self.serve(SERVER, 7000)
        self.look()
        return child

    def test_a_server_stopped_on_purpose_gives_its_port_up(self):
        self.crash(self.serve_and_learn())
        self.units["server.service"] = "inactive"
        self.look()
        self.assertEqual(attempt(SCOPE, 7000), "ok")

    def test_who_else_may_have_it(self):
        self.crash(self.serve_and_learn())
        self.assertEqual(attempt(MANAGER, 7000), "ok", "systemd holds ports for socket units")
        self.assertEqual(attempt(f"{USER}/app.slice/server.scope", 7000), "ok", "a copy started by hand under its name")
        self.assertEqual(attempt(f"{USER}/app.slice/server.service.scope", 7000), "EADDRINUSE")

    def test_everything_else_is_left_alone(self):
        self.crash(self.serve_and_learn())
        self.assertEqual(attempt(SCOPE, 7001), "ok", "another port")
        self.assertEqual(attempt(SCOPE, 0), "ok", "any port")
        self.assertEqual(attempt(SCOPE, 7000, kind=socket.SOCK_DGRAM), "ok", "the same number over UDP")
        self.assertEqual(attempt(SCOPE, 7000, apart=True), "ok", "inside a container, which has ports of its own")

    def test_without_the_guard_the_theft_works(self):
        self.crash(self.serve_and_learn())
        subprocess.run([GUARD, "unload"], check=True)
        self.assertEqual(attempt(SCOPE, 7000), "ok")
        self.serve(SCOPE, 7000)
        said = "\n".join(self.look())
        self.assertIn("<3>port 7000 belongs to server.service, but run-p1-i2.scope answers on it", said)
        self.assertIn("<3>the port guard is not working", said)


if __name__ == "__main__":
    for kind, at in (("cgroup2", TOP), ("bpf", "/sys/fs/bpf")):
        if not os.path.ismount(at):
            subprocess.run(["mount", "-t", kind, kind, at], check=True)
    subprocess.run(["ip", "link", "set", "lo", "up"], check=True)
    time.sleep(0.1)
    unittest.main(argv=sys.argv[:1])
