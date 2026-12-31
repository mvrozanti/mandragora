"""port-wiring must notice any program answering on a port that belongs to another server, and nothing else.

usage: test_port_wiring.py <port-wiring>
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

PROGRAM = sys.argv[1]
SHELL = shutil.which("bash")
USER = "/user.slice/user-1000.slice/user@1000.service"
SERVER = f"{USER}/app.slice/server.service"
OTHER = f"{USER}/locked.slice/other.service"
SCOPE = f"{USER}/app.slice/run-p1-i2.scope"
PANE = "/user.slice/user-1000.slice/session-3.scope"
MANAGER = f"{USER}/init.scope"
SYSTEM = "/system.slice/server.service"
DOCKER = "/system.slice/docker.service"


class Machine:
    """A machine as ss and systemctl describe it. Units are active and long settled unless said otherwise."""

    def __init__(self, folder, declared, sent):
        self.sent = sent
        self.dir = Path(folder)
        self.declared = declared
        self.units = {}
        self.sockets = []
        self.containers = []

    def container(self, name, status, port, error=""):
        """Like docker: only a running container shows a published port, the wish for one stays in its settings."""
        binding = {"80/tcp": [{"HostIp": "127.0.0.1", "HostPort": str(port)}]}
        shown = json.dumps(binding if status == "running" else {})
        self.containers = [c for c in self.containers if f"\t/{name}\t" not in c]
        self.containers.append(f"id-{name}\t/{name}\t{status}\t{error}\tbridge {json.dumps(binding)}\t{shown}")

    def unit(self, name, state="active", age=3600, load="loaded", version="1"):
        self.units[name] = (state, age, load, version)

    def look(self, *listening):
        """Returns the complaints of one run with these (address, cgroup) pairs listening."""
        rows = [f"LISTEN 0 5 {at} 0.0.0.0:* uid:1000 ino:1 sk:1 cgroup:{cgroup} <->" for at, cgroup in listening]
        (self.dir / "ss.txt").write_text("\n".join(rows) + "\n")
        shown = self.dir / "shown"
        shutil.rmtree(shown, ignore_errors=True)
        shown.mkdir()
        names = {cgroup.rsplit("/", 1)[1] for _, cgroup in listening} | {o.split()[1] for o in self.declared.values()}
        for name in names | {"server.service", "other.service"}:
            state, age, load, version = self.units.get(name, ("active", 3600, "loaded", "1"))
            path = self.dir / f"{name}-{version}"
            if not path.exists():
                path.touch()
            since = max(0, int((time.monotonic() - age) * 1e6))
            transient = "yes" if name.startswith("run-") else "no"
            (shown / name).write_text(
                f"Id={name}\nLoadState={load}\nActiveState={state}\nTransient={transient}\n"
                f"FragmentPath={path}\nStateChangeTimestampMonotonic={since}\n"
            )
        for tool, body in {
            "ss": f"cat {self.dir}/ss.txt",
            "bpftool": 'case "$*" in *dump*) echo "[]";; esac',
            "docker": f'case "$1" in ps) echo ids;; *) cat {self.dir}/containers;; esac',
            "systemctl": f'case "$*" in *list-sockets*) cat {self.dir}/sockets.json; exit;; esac; while [ "$1" != -- ]; do shift; done; shift; for u; do cat "{shown}/$u"; echo; done',
        }.items():
            stub = self.dir / tool
            stub.write_text(f"#!{SHELL}\n{body}\n")
            stub.chmod(0o755)
        (self.dir / "containers").write_text("\n".join(self.containers) + "\n")
        (self.dir / "sockets.json").write_text(json.dumps(self.sockets))
        (self.dir / "declared.json").write_text(json.dumps(self.declared))
        (self.dir / "sent.json").write_text(json.dumps(self.sent))
        done = subprocess.run(
            [PROGRAM, self.dir / "declared.json", self.dir / "sent.json", self.dir / "state.json", self.dir],
            capture_output=True,
            text=True,
            env={**os.environ, "PATH": f"{self.dir}:{os.environ['PATH']}"},
        )
        said = [line.removeprefix("<3>") for line in done.stderr.splitlines()]
        assert done.returncode == (1 if said else 0) and "Traceback" not in done.stderr, done.stderr
        return said


class Wiring(unittest.TestCase):
    def machine(self, declared=None, sent=None):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return Machine(folder.name, declared or {}, sent or {})

    def assert_miswired(self, said, port, stranger):
        self.assertEqual(said, [f"port {port} belongs to server.service, but {stranger} answers on it"])

    # The problem, in each way it can arise.

    def test_a_declared_server_that_never_got_its_port(self):
        machine = self.machine({"7000": "user server.service"})
        for state in ("activating", "failed", "active"):
            machine.unit("server.service", state=state)
            self.assert_miswired(machine.look(("127.0.0.1:7000", SCOPE)), 7000, "run-p1-i2.scope")

    def test_a_server_nobody_declared_that_lost_its_port(self):
        machine = self.machine()
        self.assertEqual(machine.look(("0.0.0.0:7000", SERVER)), [])
        machine.unit("server.service", state="activating", age=2)
        for stranger, name in ((SCOPE, "run-p1-i2.scope"), (PANE, "session-3.scope"), (OTHER, "other.service")):
            self.assert_miswired(machine.look(("0.0.0.0:7000", stranger)), 7000, name)

    def test_every_way_to_write_an_address(self):
        for own, taken in (("*:7000", "127.0.0.1:7000"), ("127.0.0.1:7000", "0.0.0.0:7000"), ("[::]:7000", "[::1]:7000"),
                           ("[::ffff:127.0.0.1]:7000", "127.0.0.1:7000"), ("10.0.0.1%tun0:7000", "10.0.0.1:7000")):  # fmt: skip
            machine = self.machine()
            self.assertEqual(machine.look((own, SERVER)), [])
            machine.unit("server.service", state="failed")
            self.assert_miswired(machine.look((taken, SCOPE)), 7000, "run-p1-i2.scope")

    def test_it_keeps_complaining_until_the_server_answers_again(self):
        machine = self.machine()
        machine.look(("0.0.0.0:7000", SERVER))
        machine.unit("server.service", state="activating", age=2)
        for _ in range(3):
            self.assert_miswired(machine.look(("0.0.0.0:7000", OTHER)), 7000, "other.service")
        self.assertEqual(machine.look(("0.0.0.0:7000", SERVER)), [])

    def test_a_system_server_and_a_user_server_with_one_name(self):
        machine = self.machine({"7000": "system server.service"})
        self.assertEqual(machine.look(("0.0.0.0:7000", SYSTEM)), [])
        self.assert_miswired(machine.look(("0.0.0.0:7000", SERVER)), 7000, "server.service")

    def test_a_container_that_lost_its_port_to_another_container(self):
        machine = self.machine()
        machine.container("first", "running", 5000)
        self.assertEqual(machine.look(("127.0.0.1:5000", DOCKER)), [])
        machine.container("first", "exited", 5000, error="port is already allocated")
        machine.container("second", "running", 5000)
        self.assertEqual(
            machine.look(("127.0.0.1:5000", DOCKER)),
            ["port 5000 belongs to container first, but container second answers on it"],
        )

    def test_a_container_that_lost_its_port_to_a_program(self):
        machine = self.machine()
        machine.container("first", "running", 5000)
        machine.look(("127.0.0.1:5000", DOCKER))
        machine.container("first", "restarting", 5000)
        machine.look(("127.0.0.1:9999", DOCKER))
        self.assertEqual(
            machine.look(("127.0.0.1:5000", SCOPE), ("127.0.0.1:9999", DOCKER)),
            ["port 5000 belongs to container first, but run-p1-i2.scope answers on it"],
        )

    def test_a_socket_unit_that_took_another_server_s_port(self):
        machine = self.machine()
        machine.look(("0.0.0.0:7000", SERVER))
        machine.unit("server.service", state="activating", age=2)
        machine.sockets = [{"listen": "0.0.0.0:7000", "unit": "other.socket", "activates": "other.service"}]
        self.assert_miswired(machine.look(("0.0.0.0:7000", MANAGER)), 7000, "other.service")

    def test_a_declared_server_that_runs_and_is_silent(self):
        machine = self.machine({"7000": "user server.service"})
        self.assertEqual(
            machine.look(("0.0.0.0:7001", OTHER)),
            ["port 7000 belongs to server.service, which is running but does not answer on it"],
        )

    def test_the_vps_sends_requests_to_a_port_nobody_has(self):
        machine = self.machine(sent={"7000": "a/b.yml"})
        said = ["the VPS sends requests to port 7000 (a/b.yml), which belongs to no server here: the next program to take it gets them"]
        self.assertEqual(machine.look(("0.0.0.0:7001", OTHER)), said)
        self.assertEqual(machine.look(("0.0.0.0:7000", SCOPE)), said)
        self.assertEqual(machine.look(("0.0.0.0:7000", SERVER)), [])
        machine.unit("server.service", state="failed")
        self.assertEqual(machine.look(), [])

    # What looks like it and is fine.

    def test_a_port_systemd_holds_for_the_server(self):
        machine = self.machine({"7000": "user server.service"})
        machine.unit("server.service", state="activating")
        machine.sockets = [{"listen": "0.0.0.0:7000", "unit": "server.socket", "activates": "server.service"}]
        self.assertEqual(machine.look(("0.0.0.0:7000", MANAGER)), [])

    def test_a_container_someone_stopped(self):
        machine = self.machine()
        machine.container("first", "running", 5000)
        machine.look(("127.0.0.1:5000", DOCKER))
        machine.container("first", "exited", 5000)
        machine.container("second", "running", 5000)
        self.assertEqual(machine.look(("127.0.0.1:5000", DOCKER)), [])

    def test_a_server_that_is_down_with_its_port_free(self):
        machine = self.machine({"7000": "user server.service"})
        machine.unit("server.service", state="failed")
        self.assertEqual(machine.look(("0.0.0.0:7001", OTHER)), [])

    def test_a_copy_run_by_hand_while_the_server_is_stopped(self):
        machine = self.machine()
        machine.look(("0.0.0.0:7000", SERVER))
        machine.unit("server.service", state="inactive")
        self.assertEqual(machine.look(("0.0.0.0:7000", PANE)), [])

    def test_two_servers_on_one_port_of_different_addresses(self):
        machine = self.machine()
        for _ in range(2):
            self.assertEqual(machine.look(("127.0.0.1:53", SERVER), ("127.0.0.53%lo:53", OTHER)), [])

    def test_a_server_that_moved_to_another_port(self):
        machine = self.machine()
        machine.look(("0.0.0.0:7000", SERVER))
        machine.look(("0.0.0.0:7001", SERVER))
        self.assertEqual(machine.look(("0.0.0.0:7001", SERVER), ("0.0.0.0:7000", SCOPE)), [])

    def test_a_server_that_was_redefined_or_removed(self):
        for change in ({"version": "2", "state": "activating"}, {"load": "not-found", "state": "inactive"}):
            machine = self.machine()
            machine.look(("0.0.0.0:7000", SERVER))
            machine.unit("server.service", **change)
            self.assertEqual(machine.look(("0.0.0.0:7000", OTHER)), [])

    def test_a_restart_does_not_lose_the_port(self):
        machine = self.machine()
        machine.look(("0.0.0.0:7000", SERVER))
        machine.unit("server.service", state="active", age=5)
        self.assertEqual(machine.look(), [])
        machine.unit("server.service", state="failed")
        self.assert_miswired(machine.look(("0.0.0.0:7000", SCOPE)), 7000, "run-p1-i2.scope")

    def test_ports_the_kernel_hands_out_belong_to_nobody(self):
        machine = self.machine()
        machine.look(("127.0.0.1:60001", SERVER))
        machine.unit("server.service", state="failed")
        self.assertEqual(machine.look(("127.0.0.1:60001", SCOPE)), [])


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
