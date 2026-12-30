"""Stop the newest heavy job when the whole machine is about to run out of memory.

Per-job limits cannot do this: each one bounds a single job, and several jobs
that all respect theirs still add up to more than the machine has. This looks at
the total, and picks by age: the job that was here first keeps running.

No program, project or service is named here, and none may be added: a list of
names protects yesterday's programs and needs upkeep for every new one. What may
be stopped follows from what the kernel and systemd know about any process: when
it started, what it holds, whether it has a window, whether someone is typing in it.
"""

import ctypes
import os
import re
import signal
import socket
import struct
import subprocess
import sys
import termios
import time
from dataclasses import dataclass, field
from pathlib import Path

PROC = Path(os.environ.get("MEMORY_GUARD_PROC", "/proc"))
CGROUPS = Path(os.environ.get("MEMORY_GUARD_CGROUPS", "/sys/fs/cgroup"))
RUN = Path(os.environ.get("MEMORY_GUARD_RUN", "/run"))
LOW_PCT = float(os.environ.get("MEMORY_GUARD_LOW_PCT", "5"))
CRITICAL_PCT = float(os.environ.get("MEMORY_GUARD_CRITICAL_PCT", "3"))
STALL_PCT = float(os.environ.get("MEMORY_GUARD_STALL_PCT", "20"))
STALL_AVAIL_PCT = float(os.environ.get("MEMORY_GUARD_STALL_AVAIL_PCT", "10"))
MIN_JOB_MB = float(os.environ.get("MEMORY_GUARD_MIN_JOB_MB", "512"))
GRACE = float(os.environ.get("MEMORY_GUARD_GRACE_SEC", "3"))
SETTLE = float(os.environ.get("MEMORY_GUARD_SETTLE_SEC", "5"))
STARTUP = float(os.environ.get("MEMORY_GUARD_STARTUP_SEC", "60"))
ONLY = os.environ.get("MEMORY_GUARD_ONLY", "")
NOTIFY = os.environ.get("MEMORY_GUARD_NOTIFY", "")
QUIET_AFTER_EMPTY = 600

TICKS = os.sysconf("SC_CLK_TCK")
USER_MANAGER = re.compile(r"^/user\.slice/user-\d+\.slice/user@(\d+)\.service/")
UNIT = re.compile(r"^/?(?:[^/]+\.slice/)*([^/]+\.(?:service|scope))(?=/|$)")
DISPLAY = re.compile(r"/wayland-[^/]*$|/\.X11-unix/X\d+$")
EXPENDABLE_ADJ = 500


@dataclass
class Proc:
    pid: int
    ppid: int
    pgrp: int
    sid: int
    tty: int
    tpgid: int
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
    ppid, pgrp, sid, tty, tpgid = map(int, fields[1:6])
    return Proc(
        int(pid), ppid, pgrp, sid, tty, tpgid, head.partition("(")[2], int(fields[19]), cgroup, held / 1024, adj
    )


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


def open_files(proc):
    base = PROC / str(proc.pid) / "fd"
    try:
        names = os.listdir(base)
    except OSError:
        return
    for name in names:
        try:
            yield name, os.readlink(base / name)
        except OSError:
            continue


def sockets(proc):
    return {int(link[8:-1]) for _, link in open_files(proc) if link.startswith("socket:[")}


def unix_connections():
    """(own inode, path, peer inode) of every connected unix socket, from the kernel's sock_diag."""
    dump, established, name_and_peer = 0x301, 1 << 1, 1 | 4
    request = struct.pack("=BBHIIIII", socket.AF_UNIX, 0, 0, established, 0, name_and_peer, 0xFFFFFFFF, 0xFFFFFFFF)
    with socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, 4) as link:
        link.settimeout(2)
        link.send(struct.pack("=IHHII", 16 + len(request), 20, dump, 1, 0) + request)
        while True:
            data = link.recv(1 << 18)
            while len(data) >= 16:
                size, kind = struct.unpack_from("=IH", data)
                if kind == 3:
                    return
                if kind == 2:
                    raise OSError("sock_diag refused the request")
                inode, path, peer, at = struct.unpack_from("=I", data, 20)[0], "", 0, 32
                while at + 4 <= size:
                    length, attr = struct.unpack_from("=HH", data, at)
                    if attr == 0:
                        path = data[at + 4 : at + length].strip(b"\0").decode(errors="replace")
                    elif attr == 2:
                        peer = struct.unpack_from("=I", data, at + 4)[0]
                    at += max(4, (length + 3) & ~3)
                yield inode, path, peer
                data = data[(size + 3) & ~3 :]


def on_the_desktop(cgroup):
    """The login session: the display server and what it cannot live without."""
    return "/session.slice/" in cgroup or (cgroup.startswith("/user.slice/") and not USER_MANAGER.match(cgroup))


def window_sockets(procs):
    """Client ends of connections to the login's own display; a headless display of some job does not count."""
    try:
        links = [(own, peer) for own, path, peer in unix_connections() if DISPLAY.search(path)]
    except OSError as error:
        print(f"memory-guard: cannot tell which programs have a window: {error}", file=sys.stderr, flush=True)
        return set()
    served = set().union(*(sockets(p) for p in procs.values() if on_the_desktop(p.cgroup)))
    return {peer for own, peer in links if own in served}


def takes_keys(proc):
    """Its input is its terminal and it reads key by key, as an editor, a prompt or a chat does; a job never does."""
    path = PROC / str(proc.pid) / "fd/0"
    try:
        if os.stat(path).st_rdev != proc.tty:
            return False
        handle = os.open(path, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
    except OSError:
        return False
    try:
        return not termios.tcgetattr(handle)[3] & termios.ICANON
    except termios.error:
        return False
    finally:
        os.close(handle)


def hosted_terminals(proc):
    for name, link in open_files(proc):
        if link.endswith("ptmx"):
            try:
                info = (PROC / str(proc.pid) / "fdinfo" / name).read_text()
            except OSError:
                continue
            index = re.search(r"^tty-index:\s+(\d+)", info, re.M)
            if index:
                minor = int(index.group(1))
                yield (minor & 0xFF) | 136 << 8 | (minor & ~0xFF) << 12


def ancestors(proc, members):
    seen = set()
    while proc.ppid in members and proc.ppid not in seen:
        seen.add(proc.ppid)
        proc = members[proc.ppid]
        yield proc


def subtree(root, children):
    out, queue = [], [root]
    while queue:
        proc = queue.pop()
        out.append(proc)
        queue.extend(children.get(proc.pid, []))
    return out


def in_use(members):
    """Programs someone is typing in, and the shells that handed them (or a running command) the terminal."""
    out = set()
    for proc in members.values():
        if proc.tty and proc.sid in members and proc.pgrp == proc.tpgid:
            if takes_keys(proc):
                out.add(proc.pid)
            out.update(p.pid for p in ancestors(proc, members) if p.tty == proc.tty and p.pgrp != p.tpgid)
    return out


def unit_of(cgroup):
    """(its cgroup, its name, the user whose manager runs it or None) for a unit that is not the desktop itself."""
    manager = USER_MANAGER.match(cgroup)
    at = manager.end() if manager else 0
    unit = UNIT.match(cgroup[at:])
    if not unit or unit.group(1) == "init.scope" or on_the_desktop(cgroup):
        return None
    return cgroup[: at + unit.end()], unit.group(1), manager and manager.group(1)


def one_off(name, uid):
    """Started by a command and not by the configuration. Containers have a manager of their own."""
    base = RUN / f"user/{uid}" if uid else RUN
    try:
        return "Delegate=yes" not in (base / "systemd/transient" / name).read_text(errors="replace")
    except OSError:
        return False


def spared(cgroup):
    """systemd's own "avoid" mark."""
    try:
        return "user.oomd_avoid" in os.listxattr(CGROUPS / cgroup.lstrip("/"))
    except OSError:
        return False


def jobs_in(unit, members, windows, elsewhere):
    cgroup, name, uid = unit
    procs = members.values()
    whole = "/heavy.slice/" in cgroup or one_off(name, uid) or all(p.adj >= EXPENDABLE_ADJ for p in procs)
    if spared(cgroup) or not (whole or name.endswith(".service")):
        return []

    children = {}
    for proc in procs:
        if proc.ppid in members:
            children.setdefault(proc.ppid, []).append(proc)

    typing = in_use(members)
    shown = {p.pid for p in procs if windows and not windows.isdisjoint(sockets(p))}
    if shown and not typing:
        return []
    watched = elsewhere | {members[pid].tty for pid in typing}
    stays = typing | {p.pid for p in procs if p.adj < 0 or not watched.isdisjoint(hosted_terminals(p))}
    for pid in shown:
        stays.update(p.pid for p in subtree(members[pid], children))
    if not whole:
        born = min(p.start for p in procs)
        stays.update(p.pid for p in procs if p.start - born <= STARTUP * TICKS)
    if whole and not stays:
        return [Job(f"{name} ({command(procs)})", min(p.start for p in procs), list(procs))]

    for pid in list(stays):
        stays.update(p.pid for p in ancestors(members[pid], members))
    found = []
    for proc in procs:
        if proc.pid not in stays and (proc.ppid not in members or proc.ppid in stays):
            tree = subtree(proc, children)
            what = command(tree)
            found.append(Job(what if whole else f"{name} ({what})", proc.start, tree))
    return found


def jobs(procs):
    """Everything that may be stopped: work that was started, as opposed to what is open or always on.

    A one-off, caged or self-declared expendable unit is a job as a whole. Where someone sits at a terminal, the
    commands below it are the jobs. In a service, what it started long after its own start is a job (a build it was
    asked for, a model it loaded) and the service itself stays.
    """
    units = {}
    for proc in procs.values():
        unit = unit_of(proc.cgroup)
        if unit:
            units.setdefault(unit, {})[proc.pid] = proc
    heavy = {u: members for u, members in units.items() if sum(p.mb for p in members.values()) >= MIN_JOB_MB}
    windows = window_sockets(procs) if heavy else set()
    found = []
    for unit, members in heavy.items():
        elsewhere = {p.tty for p in procs.values() if p.tty and p.pid not in members}
        found += jobs_in(unit, members, windows, elsewhere)
    return found


def ranked(all_jobs):
    """Newest first, whatever it is."""
    heavy = [j for j in all_jobs if j.mb >= MIN_JOB_MB and (not ONLY or ONLY in j.name)]
    return sorted(heavy, key=lambda j: -j.start)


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
        print(f"{place}. {job.name}  {job.mb / 1024:.1f} GB, running for {age(job)}")
    if not order:
        print("no heavy job is running")


if __name__ == "__main__":
    if sys.argv[1:] == ["--list"]:
        show()
    elif sys.argv[1:]:
        sys.exit("usage: memory-guard [--list]")
    else:
        watch()
