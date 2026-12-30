"""Policy tests for memory-guard, run when its package is built.

Every program and unit here gets a random name. That alone would let an exception for a named program slip in, since
a random name never matches it: Nameless is what keeps names out.
"""

import ast
import dataclasses
import importlib.util
import inspect
import os
import pty
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
import termios
import time
import tty
import types
import typing
import unittest
from pathlib import Path
from unittest import mock

SOURCE = Path(sys.argv.pop(1))
ROOT = Path(tempfile.mkdtemp())
spec = importlib.util.spec_from_file_location("guard", SOURCE)
guard = importlib.util.module_from_spec(spec)
sys.modules["guard"] = guard
spec.loader.exec_module(guard)

LOGIN = "/user.slice/user-1000.slice/session-2.scope"
USER = "/user.slice/user-1000.slice/user@1000.service"
GB = 1024 * 1024


def clock(text):
    hours, minutes, seconds = map(int, text.split(":"))
    return (hours * 3600 + minutes * 60 + seconds) * guard.TICKS


class Machine(unittest.TestCase):
    def setUp(self):
        for name in ("proc", "cgroup", "run"):
            subprocess.run(["rm", "-rf", str(ROOT / name)], check=True)
        for name in ("proc", "cgroup", "run/systemd/transient", "run/user/1000/systemd/transient"):
            (ROOT / name).mkdir(parents=True)
        self.typing, self.links, self.avoid = set(), [], set()
        for name, fake in {
            "PROC": ROOT / "proc",
            "CGROUPS": ROOT / "cgroup",
            "RUN": ROOT / "run",
            "takes_keys": lambda proc: proc.pid in self.typing,
            "unix_connections": lambda: self.links,
        }.items():
            patch = mock.patch.object(guard, name, fake)
            patch.start()
            self.addCleanup(patch.stop)
        marks = mock.patch.object(guard.os, "listxattr", self.listxattr)
        marks.start()
        self.addCleanup(marks.stop)
        self.proc(2, 1, LOGIN)

    def listxattr(self, path):
        cgroup = "/" + str(Path(path).relative_to(ROOT / "cgroup"))
        return ["user.oomd_avoid"] if cgroup in self.avoid else []

    def connect(self, client, server, path):
        """`client` holds one end of a connection, `server` the other."""
        inode = 10000 + 2 * len(self.links)
        self.links.append((inode, path, inode + 1))
        for pid, end in ((server, inode), (client, inode + 1)):
            (ROOT / f"proc/{pid}/fd/{end}").symlink_to(f"socket:[{end}]")

    def unit(self, kind="service", where="app.slice", once=False, system=False, text=""):
        name = f"{secrets.token_hex(6)}.{kind}"
        if once:
            (ROOT / "run" / ("" if system else "user/1000") / "systemd/transient" / name).write_text(text)
        return f"/system.slice/{name}" if system else f"{USER}/{where}/{name}"

    def proc(
        self, pid, ppid, cgroup, gb=0.0, start="00:00:01", adj=0, swap=0.0, sid=None, pgrp=None, term=0, front=0,
        types=False, window=False, hosts=None,
    ):
        base = ROOT / "proc" / str(pid)
        (base / "fd").mkdir(parents=True)
        (base / "fdinfo").mkdir()
        line = [ppid, pgrp or pid, sid or pid, term and 136 << 8 | term, front or -1] + [0] * 13 + [clock(start), 0, 0]
        (base / "stat").write_text(f"{pid} ({secrets.token_hex(5)}) S " + " ".join(map(str, line)))
        (base / "status").write_text(f"RssAnon:\t{int(gb * GB)} kB\nVmSwap:\t{int(swap * GB)} kB\n")
        (base / "cgroup").write_text(f"0::{cgroup}\n")
        (base / "cmdline").write_bytes(secrets.token_hex(5).encode())
        (base / "oom_score_adj").write_text(str(adj))
        if types:
            self.typing.add(pid)
        if window:
            self.connect(pid, 2, "/run/user/1000/wayland-1")
        if hosts is not None:
            (base / "fd/4").symlink_to("/dev/pts/ptmx")
            (base / "fdinfo/4").write_text(f"flags:\t0104002\ntty-index:\t{hosts}\n")

    def order(self):
        return [{p.pid for p in job.procs} for job in guard.in_line()]

    def terminal(self, pid, term, front, where=None):
        """A pane whose shell has handed the terminal to `front`."""
        pane = where or self.unit("scope", once=True)
        self.proc(pid, 5, pane, term=term, front=front)
        return pane

    def test_crash_night_goes_newest_first(self):
        """2026-12-30: a build, a long run, an emulator and a model, each within its own limit."""
        builds, models = self.unit(system=True), self.unit(system=True)
        self.proc(10, 1, builds)
        self.proc(11, 10, builds, start="00:28:31")
        self.proc(12, 11, builds, start="00:28:40")
        self.proc(13, 12, builds, gb=5, start="00:32:00")
        self.proc(20, 5, self.unit(where="heavy.slice", once=True), gb=14, start="00:28:33")
        self.proc(30, 5, self.unit("scope", once=True), gb=3, start="00:31:22")
        self.proc(40, 1, models)
        self.proc(41, 40, models, gb=8, start="00:33:56")
        self.assertEqual(self.order(), [{41}, {30}, {20}, {11, 12, 13}])

    def test_the_biggest_is_not_singled_out(self):
        self.proc(20, 5, self.unit(once=True), gb=20, start="01:00:00")
        self.proc(21, 5, self.unit(once=True), gb=1, start="02:00:00")
        self.assertEqual(self.order(), [{21}, {20}])

    def test_open_windows_and_the_desktop_stay(self):
        self.proc(50, 1, LOGIN, gb=4)
        app = self.unit("scope", once=True)
        self.proc(51, 5, app, window=True)
        self.proc(52, 5, app, gb=12, start="00:40:00")
        self.assertEqual(self.order(), [])

    def test_the_same_program_without_a_window_is_a_job(self):
        app = self.unit("scope", once=True)
        self.proc(51, 5, app)
        self.proc(52, 51, app, gb=12, start="00:40:00")
        self.assertEqual(self.order(), [{51, 52}])

    def test_an_x11_window_counts_too(self):
        app = self.unit("scope", once=True)
        self.proc(51, 5, app, gb=12)
        self.connect(51, 2, "/tmp/.X11-unix/X0")
        self.assertEqual(self.order(), [])

    def test_a_display_that_belongs_to_a_job_makes_no_window(self):
        job = self.unit("scope", once=True)
        self.proc(51, 5, job)
        self.proc(52, 51, job, gb=12)
        self.connect(52, 51, "/tmp/.X11-unix/X9")
        self.assertEqual(self.order(), [{51, 52}])

    def test_other_connections_to_the_desktop_make_no_window(self):
        job = self.unit("scope", once=True)
        self.proc(52, 5, job, gb=12)
        self.connect(52, 2, "/run/user/1000/bus")
        self.assertEqual(self.order(), [{52}])

    def test_what_systemd_marks_as_avoid_stays(self):
        unit = self.unit("scope", once=True)
        self.proc(52, 5, unit, gb=12)
        self.assertEqual(self.order(), [{52}])
        self.avoid.add(unit)
        self.assertEqual(self.order(), [])

    def test_a_window_under_a_terminal_stays_and_its_neighbour_goes(self):
        pane = self.terminal(60, 1, 60)
        self.typing.add(60)
        self.proc(61, 60, pane, start="00:10:00")
        self.proc(62, 61, pane, gb=2, start="00:10:01", window=True)
        self.proc(63, 62, pane, gb=2, start="00:10:02")
        self.proc(64, 61, pane, gb=2, start="00:10:03")
        self.assertEqual(self.order(), [{64}])

    def test_always_on_services_stay(self):
        self.proc(54, 5, self.unit(where="locked.slice"), gb=6, start="00:40:00", adj=200)
        self.proc(55, 1, self.unit(system=True), gb=3)
        forked = self.unit()
        self.proc(56, 5, forked, start="00:20:00")
        self.proc(57, 56, forked, gb=3, start="00:20:30")
        self.assertEqual(self.order(), [])

    def test_containers_are_left_to_their_manager(self):
        self.proc(58, 1, self.unit("scope", once=True, system=True, text="[Scope]\nDelegate=yes\n"), gb=6)
        self.proc(59, 1, self.unit("scope", once=True, system=True, text="[Scope]\n"), gb=5)
        self.assertEqual(self.order(), [{59}])

    def test_a_command_goes_without_the_program_that_ran_it(self):
        pane = self.terminal(60, 1, 61)
        self.proc(61, 60, pane, gb=1, sid=60, term=1, front=61, types=True)
        self.proc(62, 61, pane, start="00:10:00")
        self.proc(63, 62, pane, gb=10, swap=6, start="00:10:01", sid=62)
        (job,) = guard.in_line()
        self.assertEqual({p.pid for p in job.procs}, {62, 63})
        self.assertEqual(round(job.mb / 1024), 16)

    def test_a_job_typed_into_a_shell_goes_without_the_shell(self):
        pane = self.terminal(70, 1, 72)
        self.proc(71, 70, pane, sid=70, term=1, front=72)
        self.proc(72, 71, pane, gb=9, start="00:10:00", sid=70, term=1, front=72)
        self.assertEqual(self.order(), [{72}])

    def test_a_job_left_behind_by_its_shell_still_counts(self):
        pane = self.terminal(70, 1, 70)
        self.typing.add(70)
        self.proc(73, 1, pane, gb=9, start="00:10:00", sid=70, term=1, front=70)
        self.assertEqual(self.order(), [{73}])

    def test_a_program_that_hosts_other_terminals_stays(self):
        host = self.unit("scope", once=True)
        self.proc(75, 1, host, gb=2, hosts=3)
        self.terminal(76, 3, 76)
        self.assertEqual(self.order(), [])

    def test_services_that_declare_themselves_expendable_count(self):
        self.proc(80, 5, self.unit(), gb=16, start="00:10:00", adj=1000)
        self.assertEqual(self.order(), [{80}])

    def test_what_asks_the_kernel_to_be_spared_stays(self):
        self.proc(81, 5, self.unit(once=True), gb=16, start="00:10:00", adj=-500)
        self.assertEqual(self.order(), [])

    def test_small_new_jobs_are_not_sacrificed_for_nothing(self):
        self.proc(90, 5, self.unit(once=True), gb=0.1, start="00:35:00")
        self.proc(91, 5, self.unit(once=True), gb=9, start="00:30:00")
        self.assertEqual(self.order(), [{91}])

    def test_trigger(self):
        trigger = guard.Trigger()
        self.assertFalse(trigger.update(4.5, 0))
        self.assertFalse(trigger.update(9, 0))
        self.assertFalse(trigger.update(4.5, 0))
        self.assertTrue(trigger.update(4.5, 0))
        self.assertTrue(guard.Trigger().update(2.9, 0))
        self.assertTrue(guard.Trigger().update(8, 25))
        self.assertFalse(guard.Trigger().update(40, 25))


class Nameless(unittest.TestCase):
    """The choice cannot single out a program: it is given no names, and the code around it knows none."""

    DECIDE = ("choose", "queue", "held", "began", "subtree", "ancestors")
    MAY_USE = {*DECIDE, "STARTUP_SEC", "TICKS", "MIN_JOB_MB", "sorted", "sum", "min", "len", "list", "set"}
    # Functions that only word messages, or that run after the choice was made.
    TELL = {"command", "age", "report", "notify", "watch", "show", "stop"}
    # What the kernel, systemd and the display protocols call things. A program, project or unit of ours never goes in.
    KNOWN = {
        "", "/", "fd", "fd/0", "fdinfo", "replace", "ptmx", "socket:[", "oom_score_adj", "sock_diag refused the request",
        "/proc", "/sys/fs/cgroup", "/run", "SC_CLK_TCK", "MEMORY_GUARD_NOTIFY", "=BBHIIIII", "=IHHII", "=IH", "=I", "=HH",
        "user/", "user.oomd_avoid", "systemd/transient", "Delegate=yes", ".service", "init.scope", "meminfo", "MemTotal",
        "/heavy.slice/", "/session.slice/", "/user.slice/", "MemAvailable", "pressure/memory", "__main__", "--list",
        r"^/user\.slice/user-\d+\.slice/user@(\d+)\.service/", r"^/?(?:[^/]+\.slice/)*([^/]+\.(?:service|scope))(?=/|$)",
        r"/wayland-[^/]*$|/\.X11-unix/X\d+$", r"^tty-index:\s+(\d+)", r"^full avg10=([\d.]+)",
        r"^(MemTotal|MemAvailable):\s+(\d+)", " (", ")", "usage: memory-guard [--list]",
        "memory-guard: cannot tell which programs have a window: ",
    }

    def test_what_the_choice_is_given_holds_no_text(self):
        for kind in (guard.Unit, guard.Proc):
            for field in dataclasses.fields(kind):
                parts = {field.type, *typing.get_args(field.type)}
                self.assertLessEqual(parts, {int, float, bool, guard.Proc, set[int], dict[int, guard.Proc]}, field.name)

    def test_the_choice_reaches_for_nothing_else(self):
        def reached(code):
            yield from code.co_names
            for const in code.co_consts:
                if isinstance(const, types.CodeType):
                    yield from reached(const)

        fields = {f.name for kind in (guard.Unit, guard.Proc) for f in dataclasses.fields(kind)}
        methods = {"values", "items", "get", "setdefault", "append", "extend", "add", "update", "pop"}
        for name in self.DECIDE:
            used = set(reached(getattr(guard, name).__code__))
            self.assertLessEqual(used, self.MAY_USE | fields | methods, name)
            body = ast.parse(inspect.getsource(getattr(guard, name))).body[0]
            texts = [n.value for n in ast.walk(body) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
            self.assertEqual(texts, [t for t in [ast.get_docstring(body, clean=False)] if t], name)

    def test_the_code_around_it_knows_no_name(self):
        tree = ast.parse(SOURCE.read_text())
        docs = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef)) and ast.get_docstring(node):
                docs.add(id(node.body[0].value))
        for top in tree.body:
            if isinstance(top, ast.FunctionDef) and top.name in self.TELL:
                continue
            for node in ast.walk(top):
                if isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)) and id(node) not in docs:
                    text = node.value.decode(errors="replace") if isinstance(node.value, bytes) else node.value
                    self.assertIn(text.strip("\0"), self.KNOWN, f"line {node.lineno}: is this a name?")


class RealSockets(unittest.TestCase):
    def test_the_kernel_says_who_is_connected_to_whom(self):
        path = ROOT / ".X11-unix/X9"
        path.parent.mkdir()
        with socket.socket(socket.AF_UNIX) as server, socket.socket(socket.AF_UNIX) as client:
            server.bind(str(path))
            server.listen()
            client.connect(str(path))
            end, _ = server.accept()
            with end:
                here, there = (os.fstat(s.fileno()).st_ino for s in (end, client))
                self.assertIn((here, str(path), there), list(guard.unix_connections()))
                self.assertLessEqual({here, there}, guard.sockets(guard.read_proc(os.getpid())))
        self.assertTrue(guard.DISPLAY.search(str(path)))


class RealTerminal(unittest.TestCase):
    def test_reading_key_by_key_is_told_from_running(self):
        pid, master = pty.fork()
        if pid == 0:
            time.sleep(30)
            os._exit(0)
        self.addCleanup(os.close, master)
        self.addCleanup(os.waitpid, pid, 0)
        self.addCleanup(os.kill, pid, signal.SIGKILL)
        deadline = time.monotonic() + 5
        while not guard.read_proc(pid).tty and time.monotonic() < deadline:
            time.sleep(0.01)
        proc = guard.read_proc(pid)
        self.assertFalse(guard.takes_keys(proc))
        tty.setraw(master, termios.TCSANOW)
        self.assertTrue(guard.takes_keys(proc))
        self.assertIn(proc.tty, guard.hosted_terminals(guard.read_proc(os.getpid())))


class Stopping(unittest.TestCase):
    def setUp(self):
        grace = mock.patch.object(guard, "GRACE_SEC", 0.5)
        grace.start()
        self.addCleanup(grace.stop)

    def victim(self):
        code = "import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print(1, flush=True); time.sleep(60)"
        child = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE)
        child.stdout.readline()
        self.addCleanup(child.stdout.close)
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        return child, guard.read_proc(child.pid)

    def test_a_job_that_ignores_term_still_goes(self):
        child, proc = self.victim()
        guard.stop(guard.Job("stubborn", [proc]))
        self.assertEqual(child.wait(timeout=5), -9)

    def test_a_recycled_pid_is_left_alone(self):
        child, proc = self.victim()
        proc.start -= 1
        guard.stop(guard.Job("gone", [proc]))
        time.sleep(0.2)
        self.assertIsNone(child.poll())


if __name__ == "__main__":
    unittest.main()
