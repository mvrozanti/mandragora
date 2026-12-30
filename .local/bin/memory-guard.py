"""Stop the newest heavy job when the whole machine is about to run out of memory.

Per-job limits cannot do this: each one bounds a single job, and several jobs
that all respect theirs still add up to more than the machine has. This looks at
the total, and picks by age: the job that was here first keeps running.
"""

import ctypes
import os
import re
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

PROC = Path(os.environ.get("MEMORY_GUARD_PROC", "/proc"))
CGROUPS = Path(os.environ.get("MEMORY_GUARD_CGROUPS", "/sys/fs/cgroup"))
TRANSIENT = Path(os.environ.get("MEMORY_GUARD_TRANSIENT", "/run/user/1000/systemd/transient"))
LOW_PCT = float(os.environ.get("MEMORY_GUARD_LOW_PCT", "5"))
CRITICAL_PCT = float(os.environ.get("MEMORY_GUARD_CRITICAL_PCT", "3"))
STALL_PCT = float(os.environ.get("MEMORY_GUARD_STALL_PCT", "20"))
STALL_AVAIL_PCT = float(os.environ.get("MEMORY_GUARD_STALL_AVAIL_PCT", "10"))
MIN_JOB_MB = float(os.environ.get("MEMORY_GUARD_MIN_JOB_MB", "512"))
GRACE = float(os.environ.get("MEMORY_GUARD_GRACE_SEC", "3"))
SETTLE = float(os.environ.get("MEMORY_GUARD_SETTLE_SEC", "5"))
LAST = set(os.environ.get("MEMORY_GUARD_LAST", "").split())
ONLY = os.environ.get("MEMORY_GUARD_ONLY", "")
NOTIFY = os.environ.get("MEMORY_GUARD_NOTIFY", "")
QUIET_AFTER_EMPTY = 600

TICKS = os.sysconf("SC_CLK_TCK")
UNIT = re.compile(r"/user@\d+\.service/(?:.*/)?([^/]+\.(?:scope|service))$")
PANE = re.compile(r"/app\.slice/((?:tmux-spawn|kitty)-[^/]+\.scope)$")
WORKERS = re.compile(r"/system\.slice/(nix-daemon|ollama)\.service$")
ANCHORS = {"claude", "tmux: server", "kitty", ".kitty-wrapped"}
APP = re.compile(r"steam|^reaper$|^wine|^pv-|pressure-vessel|proton|\.exe$|Hyprland|firefox", re.I)
EXPENDABLE_ADJ = 500


@dataclass
class Proc:
    pid: int
    ppid: int
    comm: str
    start: int
    cgroup: str
    mb: float
    adj: int = 0


@dataclass
class Job:
    name: str
    start: int
    procs: list = field(default_factory=list)

    @property
    def mb(self):
        return sum(p.mb for p in self.procs)

    @property
    def last_resort(self):
        return self.name in LAST


def read_proc(pid):
    base = PROC / str(pid)
    stat = (base / "stat").read_text(errors="replace")
    head, _, tail = stat.rpartition(")")
    fields = tail.split()
    held = sum(
        int(kb)
        for kb in re.findall(
            r"^(?:RssAnon|RssShmem|VmSwap):\s+(\d+)", (base / "status").read_text(errors="replace"), re.M
        )
    )
    cgroup = (base / "cgroup").read_text().strip().rpartition("::")[2]
    adj = int((base / "oom_score_adj").read_text())
    return Proc(int(pid), int(fields[1]), head.partition("(")[2], int(fields[19]), cgroup, held / 1024, adj)


def processes():
    out = {}
    for entry in os.listdir(PROC):
        if entry.isdigit():
            try:
                out[int(entry)] = read_proc(entry)
            except (OSError, IndexError, ValueError):
                continue
    return out


def command(tree):
    """What the job is, told by its biggest process: store paths and wrappers cut away."""
    proc = max(tree, key=lambda p: p.mb)
    try:
        raw = (PROC / str(proc.pid) / "cmdline").read_bytes()
    except OSError:
        raw = b""
    words = raw.decode(errors="replace").replace("\0", " ").split()
    text = " ".join(w.rpartition("/")[2] or w for w in words)
    return (text or proc.comm)[:70]


def derivation(tree):
    for proc in tree:
        try:
            env = (PROC / str(proc.pid) / "environ").read_bytes()
        except OSError:
            continue
        built = re.search(rb"(?:^|\0)name=([^\0]+)", env)
        if built:
            return built.group(1).decode(errors="replace")
    return command(tree)


def kept_alive(cgroup):
    """Desktop apps and the session carry systemd's own "avoid" mark."""
    try:
        return "user.oomd_avoid" in os.listxattr(CGROUPS / cgroup.lstrip("/"))
    except OSError:
        return False


def stoppable(cgroup, name, procs):
    """A caged job, a one-off started with systemd-run, or a service declared expendable."""
    if name.startswith("app-") or kept_alive(cgroup) or any(APP.search(p.comm) for p in procs):
        return False
    return (
        "/heavy.slice/" in cgroup
        or (TRANSIENT / name).exists()
        or all(p.adj >= EXPENDABLE_ADJ for p in procs)
    )


def subtree(root, children):
    out, queue = [], [root]
    while queue:
        proc = queue.pop()
        out.append(proc)
        queue.extend(children.get(proc.pid, []))
    return out


def jobs(procs):
    """Everything that may be stopped. Apps, games, services, shells and Claude sessions are not in it."""
    found, units = [], {}
    children = {}
    for proc in procs.values():
        parent = procs.get(proc.ppid)
        if parent and parent.cgroup == proc.cgroup:
            children.setdefault(proc.ppid, []).append(proc)

    for proc in procs.values():
        parent = procs.get(proc.ppid)
        inside = parent and parent.cgroup == proc.cgroup
        worker = WORKERS.search(proc.cgroup)
        if worker:
            if inside and parent.ppid == 1:
                tree = subtree(proc, children)
                what = derivation(tree) if worker.group(1) == "nix-daemon" else command(tree)
                found.append(Job(f"{worker.group(1)}: {what}", proc.start, tree))
        elif PANE.search(proc.cgroup):
            if not inside:
                continue
            tree = subtree(proc, children)
            above = procs.get(parent.ppid)
            anchored = parent.comm in ANCHORS or not above or above.cgroup != proc.cgroup
            if anchored and not any(p.comm in ANCHORS or APP.search(p.comm) for p in tree):
                found.append(Job(command(tree), proc.start, tree))
        elif UNIT.search(proc.cgroup):
            units.setdefault(proc.cgroup, []).append(proc)

    for cgroup, members in units.items():
        name = UNIT.search(cgroup).group(1)
        if stoppable(cgroup, name, members):
            label = f"{name} ({command(members)})" if name.startswith("run-") else name
            found.append(Job(label, min(p.start for p in members), members))
    return found


def ranked(all_jobs):
    """Newest first; jobs named in MEMORY_GUARD_LAST only once nothing else is left."""
    heavy = [j for j in all_jobs if j.mb >= MIN_JOB_MB and (not ONLY or ONLY in j.name)]
    return sorted(heavy, key=lambda j: (j.last_resort, -j.start))


def available_pct():
    info = dict(re.findall(r"^(MemTotal|MemAvailable):\s+(\d+)", (PROC / "meminfo").read_text(), re.M))
    return 100 * int(info["MemAvailable"]) / int(info["MemTotal"])


def stalled_pct():
    try:
        return float(re.search(r"^full avg10=([\d.]+)", (PROC / "pressure/memory").read_text(), re.M).group(1))
    except (OSError, AttributeError):
        return 0.0


class Trigger:
    """Low on two samples in a row, critically low once, or already stalling."""

    def __init__(self):
        self.low = 0

    def update(self, avail, stalled):
        self.low = self.low + 1 if avail < LOW_PCT else 0
        return self.low >= 2 or avail < CRITICAL_PCT or (avail < STALL_AVAIL_PCT and stalled >= STALL_PCT)


def age(job):
    seconds = max(0, time.clock_gettime(time.CLOCK_BOOTTIME) - job.start / TICKS)
    if seconds < 90:
        return f"{seconds:.0f} seconds"
    if seconds < 5400:
        return f"{seconds / 60:.0f} minutes"
    return f"{seconds / 3600:.0f} hours"


def stop(job):
    """TERM, then KILL what is left. A pidfd plus the start time rules out hitting a recycled pid."""
    handles = []
    for proc in job.procs:
        try:
            handle = os.pidfd_open(proc.pid)
        except OSError:
            continue
        try:
            same = read_proc(proc.pid).start == proc.start
        except (OSError, IndexError, ValueError):
            same = False
        if same:
            handles.append(handle)
        else:
            os.close(handle)

    def send(sig):
        alive = 0
        for handle in handles:
            try:
                signal.pidfd_send_signal(handle, sig)
                alive += 1
            except OSError:
                pass
        return alive

    send(signal.SIGTERM)
    deadline = time.monotonic() + GRACE
    while time.monotonic() < deadline and available_pct() >= CRITICAL_PCT / 2:
        if not send(0):
            break
        time.sleep(0.1)
    send(signal.SIGKILL)
    for handle in handles:
        os.close(handle)


def notify(text):
    print(text, flush=True)
    if NOTIFY:
        subprocess.Popen(
            [NOTIFY, text],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )


def relieve(avail):
    order = ranked(jobs(processes()))
    if not order:
        return None
    job = order[0]
    text = (
        f"Memory was running out ({avail:.0f}% free), so the newest heavy job was stopped: "
        f"{job.name} ({job.mb / 1024:.1f} GB, running for {age(job)})."
    )
    kept = ", ".join(f"{j.name} ({j.mb / 1024:.1f} GB)" for j in order[1:4])
    stop(job)
    notify(text + (f"\n\nStill running: {kept}" if kept else ""))
    return job


def watch():
    signal.signal(signal.SIGCHLD, signal.SIG_IGN)
    if ctypes.CDLL(None, use_errno=True).mlockall(3) != 0:
        print("memory-guard: could not lock itself in memory", file=sys.stderr, flush=True)
    trigger, empty_since = Trigger(), 0.0
    while True:
        avail = available_pct()
        if trigger.update(avail, stalled_pct()):
            if relieve(avail):
                trigger = Trigger()
                settled = time.monotonic() + SETTLE
                while time.monotonic() < settled and available_pct() < STALL_AVAIL_PCT:
                    time.sleep(0.25)
            elif time.monotonic() - empty_since > QUIET_AFTER_EMPTY or not empty_since:
                empty_since = time.monotonic()
                notify(f"Memory is running out ({avail:.0f}% free) and no heavy job is left to stop.")
        time.sleep(1 if avail < 25 else 2)


def show():
    order = ranked(jobs(processes()))
    print(f"{available_pct():.0f}% of memory available; stops at {LOW_PCT:.0f}%")
    for place, job in enumerate(order, 1):
        note = "  [only if nothing else is left]" if job.last_resort else ""
        print(f"{place}. {job.name}  {job.mb / 1024:.1f} GB, running for {age(job)}{note}")
    if not order:
        print("no heavy job is running")


if __name__ == "__main__":
    if sys.argv[1:] == ["--list"]:
        show()
    elif sys.argv[1:]:
        sys.exit("usage: memory-guard [--list]")
    else:
        watch()
