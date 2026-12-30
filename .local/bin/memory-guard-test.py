"""Policy tests for memory-guard, run when its package is built.

Every program and unit gets a random name, so no rule can come to depend on one.
"""

import importlib.util
import os
import pty
import secrets
import signal
import subprocess
import sys
import tempfile
import termios
import time
import tty
import unittest
from pathlib import Path

ROOT = Path(tempfile.mkdtemp())
os.environ.update(
    MEMORY_GUARD_PROC=str(ROOT / "proc"),
    MEMORY_GUARD_CGROUPS=str(ROOT / "cgroup"),
    MEMORY_GUARD_RUN=str(ROOT / "run"),
    MEMORY_GUARD_GRACE_SEC="0.5",
)
spec = importlib.util.spec_from_file_location("guard", sys.argv.pop(1))
guard = importlib.util.module_from_spec(spec)
sys.modules["guard"] = guard
spec.loader.exec_module(guard)
real_takes_keys, real_window_sockets = guard.takes_keys, guard.window_sockets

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
        self.typing, self.windows = set(), set()
        guard.takes_keys = lambda proc: proc.pid in self.typing
        guard.window_sockets = lambda procs: self.windows
        self.addCleanup(setattr, guard, "takes_keys", real_takes_keys)
        self.addCleanup(setattr, guard, "window_sockets", real_window_sockets)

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
            self.windows.add(1000 + pid)
            (base / "fd/3").symlink_to(f"socket:[{1000 + pid}]")
        if hosts is not None:
            (base / "fd/4").symlink_to("/dev/pts/ptmx")
            (base / "fdinfo/4").write_text(f"flags:\t0104002\ntty-index:\t{hosts}\n")

    def order(self):
        return [{p.pid for p in job.procs} for job in guard.ranked(guard.jobs(guard.processes()))]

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
        (job,) = guard.ranked(guard.jobs(guard.processes()))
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


class RealTerminal(unittest.TestCase):
    def test_reading_key_by_key_is_told_from_running(self):
        saved, guard.PROC = guard.PROC, Path("/proc")
        self.addCleanup(setattr, guard, "PROC", saved)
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
        self.saved, guard.PROC = guard.PROC, Path("/proc")
        self.addCleanup(setattr, guard, "PROC", self.saved)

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
        guard.stop(guard.Job("stubborn", proc.start, [proc]))
        self.assertEqual(child.wait(timeout=5), -9)

    def test_a_recycled_pid_is_left_alone(self):
        child, proc = self.victim()
        proc.start -= 1
        guard.stop(guard.Job("gone", proc.start, [proc]))
        time.sleep(0.2)
        self.assertIsNone(child.poll())


if __name__ == "__main__":
    unittest.main()
