"""Policy tests for memory-guard, run when its package is built. The first one is the night of 2026-12-30."""

import importlib.util
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(tempfile.mkdtemp())
os.environ.update(
    MEMORY_GUARD_PROC=str(ROOT / "proc"),
    MEMORY_GUARD_CGROUPS=str(ROOT / "cgroup"),
    MEMORY_GUARD_TRANSIENT=str(ROOT / "transient"),
    MEMORY_GUARD_LAST="btc-pipeline.service",
    MEMORY_GUARD_GRACE_SEC="0.5",
)
spec = importlib.util.spec_from_file_location("guard", sys.argv.pop(1))
guard = importlib.util.module_from_spec(spec)
sys.modules["guard"] = guard
spec.loader.exec_module(guard)

USER = "/user.slice/user-1000.slice/user@1000.service"
PANE = f"{USER}/app.slice/tmux-spawn-1.scope"
GB = 1024 * 1024


def clock(text):
    hours, minutes, seconds = map(int, text.split(":"))
    return (hours * 3600 + minutes * 60 + seconds) * guard.TICKS


class Machine(unittest.TestCase):
    def setUp(self):
        for name in ("proc", "cgroup", "transient"):
            subprocess.run(["rm", "-rf", str(ROOT / name)], check=True)
            (ROOT / name).mkdir()

    def proc(self, pid, ppid, comm, cgroup, gb=0.0, start="00:00:01", adj=0, swap=0.0, env=""):
        base = ROOT / "proc" / str(pid)
        base.mkdir()
        (base / "stat").write_text(f"{pid} ({comm}) S {ppid} " + "0 " * 17 + f"{clock(start)} 0 0")
        (base / "status").write_text(f"RssAnon:\t{int(gb * GB)} kB\nVmSwap:\t{int(swap * GB)} kB\n")
        (base / "cgroup").write_text(f"0::{cgroup}\n")
        (base / "cmdline").write_bytes(comm.encode())
        (base / "environ").write_bytes(env.encode())
        (base / "oom_score_adj").write_text(str(adj))

    def transient(self, *names):
        for name in names:
            (ROOT / "transient" / name).touch()

    def order(self):
        return [job.name for job in guard.ranked(guard.jobs(guard.processes()))]

    def crash_night(self):
        self.transient("btc-pipeline.service", "watch-lab-emu-1.scope", "tmux-spawn-1.scope")
        nix, ollama = "/system.slice/nix-daemon.service", "/system.slice/ollama.service"
        self.proc(10, 1, "nix-daemon", nix)
        self.proc(11, 10, "nix-daemon", nix, start="00:28:31")
        self.proc(12, 11, "bash", nix, start="00:28:40", env="PATH=/x\0name=llama-cpp\0")
        self.proc(13, 12, "cudafe++", nix, gb=5, start="00:32:00")
        self.proc(20, 5, "python3.14", f"{USER}/heavy.slice/btc-pipeline.service", gb=14, start="00:28:33", adj=0)
        self.proc(30, 5, "qemu-system-x86", f"{USER}/app.slice/watch-lab-emu-1.scope", gb=3, start="00:31:22")
        self.proc(40, 1, "ollama", ollama)
        self.proc(41, 40, "llama-server", ollama, gb=8, start="00:33:56")

    def test_crash_night_stops_newest_first_and_the_pipeline_last(self):
        self.crash_night()
        self.assertEqual(
            self.order(),
            ["ollama: llama-server", "watch-lab-emu-1.scope", "nix-daemon: llama-cpp", "btc-pipeline.service"],
        )

    def test_a_build_goes_as_one_job(self):
        self.crash_night()
        build = next(j for j in guard.jobs(guard.processes()) if j.name.startswith("nix-daemon"))
        self.assertEqual({p.pid for p in build.procs}, {11, 12, 13})

    def test_desktop_games_services_and_sessions_are_never_offered(self):
        self.transient("run-p1-i1.scope", "app-firefox-1.scope", "tmux-spawn-1.scope")
        self.proc(50, 1, "Hyprland", "/user.slice/user-1000.slice/session-2.scope", gb=4)
        self.proc(51, 5, "steam", f"{USER}/app.slice/run-p1-i1.scope", gb=1)
        self.proc(52, 51, "forzahorizon6.exe", f"{USER}/app.slice/run-p1-i1.scope", gb=12, start="00:40:00")
        self.proc(53, 5, "python3", f"{USER}/app.slice/app-firefox-1.scope", gb=6, start="00:40:00", adj=600)
        self.proc(54, 5, "java", f"{USER}/locked.slice/chess-lens-backend.service", gb=6, start="00:40:00", adj=200)
        self.proc(55, 1, "victoria-metrics", "/system.slice/victoriametrics.service", gb=3)
        self.proc(56, 5, "zsh", PANE)
        self.proc(57, 56, "claude", PANE, gb=4, start="00:40:00")
        self.assertEqual(self.order(), [])

    def test_a_command_inside_a_claude_session_goes_without_the_session(self):
        self.transient("tmux-spawn-1.scope")
        self.proc(60, 5, "zsh", PANE)
        self.proc(61, 60, "claude", PANE, gb=1)
        self.proc(62, 61, "zsh", PANE, start="00:10:00")
        self.proc(63, 62, "rtk", PANE, gb=10, swap=6, start="00:10:01")
        (job,) = guard.ranked(guard.jobs(guard.processes()))
        self.assertEqual((job.name, {p.pid for p in job.procs}), ("rtk", {62, 63}))
        self.assertEqual(round(job.mb / 1024), 16)

    def test_a_job_typed_into_a_plain_shell_counts(self):
        self.proc(70, 5, "zsh", PANE)
        self.proc(71, 70, "lean", PANE, gb=9, start="00:10:00")
        self.assertEqual(self.order(), ["lean"])

    def test_services_that_declare_themselves_expendable_count(self):
        self.proc(80, 5, "python3", f"{USER}/app.slice/model-web.service", gb=16, start="00:10:00", adj=1000)
        self.assertEqual(self.order(), ["model-web.service"])

    def test_small_new_jobs_are_not_sacrificed_for_nothing(self):
        self.crash_night()
        self.transient("tiny.service")
        self.proc(90, 5, "python3", f"{USER}/app.slice/tiny.service", gb=0.1, start="00:35:00")
        self.assertNotIn("tiny.service", self.order())

    def test_trigger(self):
        trigger = guard.Trigger()
        self.assertFalse(trigger.update(4.5, 0))
        self.assertFalse(trigger.update(9, 0))
        self.assertFalse(trigger.update(4.5, 0))
        self.assertTrue(trigger.update(4.5, 0))
        self.assertTrue(guard.Trigger().update(2.9, 0))
        self.assertTrue(guard.Trigger().update(8, 25))
        self.assertFalse(guard.Trigger().update(40, 25))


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
