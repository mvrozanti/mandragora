"""Stop the newest heavy job when the whole machine is about to run out of memory.

Per-job limits cannot do this: each one bounds a single job, and several jobs
that all respect theirs still add up to more than the machine has. This looks at
the total, and picks by age: the job that was here first keeps running.

No program, project or service is named here, and none may be added: a list of
names protects yesterday's programs and needs upkeep for every new one. What may
be stopped follows from what the kernel and systemd know about any process: when
it started, what it holds, whether it has a window, whether someone is typing in it.

So the work is split. survey() reads the machine and turns every unit into plain
facts. choose() and queue() decide, and are handed no name at all. Names come back
only in the message. The tests hold all three to that.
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
from dataclasses import dataclass
from pathlib import Path

import procfs

PROC = Path("/proc")
CGROUPS = Path("/sys/fs/cgroup")
RUN = Path("/run")
NOTIFY = os.environ.get("MEMORY_GUARD_NOTIFY", "")

LOW_PCT = 5
CRITICAL_PCT = 3
STALL_PCT = 20
STALL_AVAIL_PCT = 10
MIN_JOB_MB = 512
GRACE_SEC = 3
SETTLE_SEC = 5
STARTUP_SEC = 60
QUIET_AFTER_EMPTY_SEC = 600
EXPENDABLE_ADJ = 500

TICKS = os.sysconf("SC_CLK_TCK")
USER_MANAGER = re.compile(r"^/user\.slice/user-\d+\.slice/user@(\d+)\.service/")
UNIT = re.compile(r"^/?(?:[^/]+\.slice/)*([^/]+\.(?:service|scope))(?=/|$)")
DISPLAY = re.compile(r"/wayland-[^/]*$|/\.X11-unix/X\d+$")

SOCK_DIAG = 4
SOCK_DIAG_BY_FAMILY = 20
NLMSG_ERROR, NLMSG_DONE = 2, 3
NLM_F_REQUEST, NLM_F_DUMP = 0x1, 0x300
TCP_ESTABLISHED = 1
UDIAG_SHOW_NAME, UDIAG_SHOW_PEER = 0x1, 0x4
UNIX_DIAG_NAME, UNIX_DIAG_PEER = 0, 2
NLMSG_HEADER, UNIX_DIAG_MESSAGE = 16, 16
PTY_SLAVE_MAJOR = 136


@dataclass
class Proc:
    pid: int
    ppid: int
    pgrp: int
    sid: int
    tty: int
    tpgid: int
    start: int
    mb: float
    adj: int


@dataclass
class Unit:
    """A systemd unit as the choice sees it."""

    by_hand: bool  # started by a command, caged, or marked expendable: one job as a whole
    procs: dict[int, Proc]
    typing: set[int]  # someone is at the keyboard
    shown: set[int]  # has a window
    hosts: set[int]  # runs terminals that others sit at


@dataclass
class Job:
    name: str
    procs: list[Proc]

    @property
    def mb(self):
        return held(self.procs)

    @property
    def start(self):
        return began(self.procs)


def read_proc(pid):
    base = PROC / str(pid)
    fields = procfs.stat(base)[1]
    ppid, pgrp, sid, tty, tpgid = map(int, fields[1:6])
    adj = int((base / "oom_score_adj").read_text())
    return Proc(int(pid), ppid, pgrp, sid, tty, tpgid, int(fields[19]), procfs.held_kib(base) / 1024, adj)


def processes():
    """({pid: process}, {pid: cgroup})"""
    procs, cgroups = {}, {}
    for entry in os.listdir(PROC):
        if entry.isdigit():
            try:
                proc, cgroup = read_proc(entry), procfs.cgroup(PROC / entry)
            except (OSError, IndexError, ValueError):
                continue
            procs[proc.pid], cgroups[proc.pid] = proc, cgroup
    return procs, cgroups


def command(tree):
    """What the job is, told by its biggest process: store paths and wrappers cut away."""
    base = PROC / str(max(tree, key=lambda p: p.mb).pid)
    try:
        raw = (base / "cmdline").read_bytes()
        comm = procfs.stat(base)[0]
    except (OSError, ValueError, IndexError):
        raw, comm = b"", "?"
    words = raw.decode(errors="replace").replace("\0", " ").split()
    text = " ".join(w.rpartition("/")[2] or w for w in words)
    return (text or comm)[:70]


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
    flags, wanted = NLM_F_REQUEST | NLM_F_DUMP, UDIAG_SHOW_NAME | UDIAG_SHOW_PEER
    anyone = 0xFFFFFFFF
    request = struct.pack("=BBHIIIII", socket.AF_UNIX, 0, 0, 1 << TCP_ESTABLISHED, 0, wanted, anyone, anyone)
    header = struct.pack("=IHHII", NLMSG_HEADER + len(request), SOCK_DIAG_BY_FAMILY, flags, 1, 0)
    with socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, SOCK_DIAG) as link:
        link.settimeout(2)
        link.send(header + request)
        while True:
            data = link.recv(1 << 18)
            while len(data) >= NLMSG_HEADER:
                size, kind = struct.unpack_from("=IH", data)
                if kind == NLMSG_DONE:
                    return
                if kind == NLMSG_ERROR:
                    raise OSError("sock_diag refused the request")
                inode = struct.unpack_from("=I", data, NLMSG_HEADER + 4)[0]
                path, peer, at = "", 0, NLMSG_HEADER + UNIX_DIAG_MESSAGE
                while at + 4 <= size:
                    length, attr = struct.unpack_from("=HH", data, at)
                    if attr == UNIX_DIAG_NAME:
                        path = data[at + 4 : at + length].strip(b"\0").decode(errors="replace")
                    elif attr == UNIX_DIAG_PEER:
                        peer = struct.unpack_from("=I", data, at + 4)[0]
                    at += max(4, (length + 3) & ~3)
                yield inode, path, peer
                data = data[(size + 3) & ~3 :]


def on_the_desktop(cgroup):
    """The login session: the display server and what it cannot live without."""
    return "/session.slice/" in cgroup or (cgroup.startswith("/user.slice/") and not USER_MANAGER.match(cgroup))


def window_sockets(procs, cgroups):
    """Client ends of connections to the login's own display; a headless display of some job does not count."""
    try:
        links = [(own, peer) for own, path, peer in unix_connections() if DISPLAY.search(path)]
    except OSError as error:
        print(f"memory-guard: cannot tell which programs have a window: {error}", file=sys.stderr, flush=True)
        return set()
    served = set().union(*(sockets(p) for p in procs.values() if on_the_desktop(cgroups[p.pid])))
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
                yield (minor & 0xFF) | PTY_SLAVE_MAJOR << 8 | (minor & ~0xFF) << 12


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
    """(its cgroup, its name, the user whose manager runs it or None), or None for the desktop itself."""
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


def survey(procs, cgroups):
    """({key: unit}, {key: name}) of every unit big enough to matter that something may be taken from."""
    found = {}
    for pid, cgroup in cgroups.items():
        unit = unit_of(cgroup)
        if unit:
            found.setdefault(unit, {})[pid] = procs[pid]
    heavy = {unit: members for unit, members in found.items() if held(members.values()) >= MIN_JOB_MB}
    windows = window_sockets(procs, cgroups) if heavy else set()

    units, names = {}, {}
    for key, ((cgroup, name, uid), members) in enumerate(heavy.items()):
        expendable = all(p.adj >= EXPENDABLE_ADJ for p in members.values())
        by_hand = "/heavy.slice/" in cgroup or one_off(name, uid) or expendable
        if spared(cgroup) or not (by_hand or name.endswith(".service")):
            continue
        typing = in_use(members)
        sat_at = {p.tty for p in procs.values() if p.tty and p.pid not in members} | {members[p].tty for p in typing}
        shown = {pid for pid, p in members.items() if windows and not windows.isdisjoint(sockets(p))}
        hosts = {pid for pid, p in members.items() if not sat_at.isdisjoint(hosted_terminals(p))}
        units[key], names[key] = Unit(by_hand, members, typing, shown, hosts), name
    return units, names


def held(tree):
    return sum(p.mb for p in tree)


def began(tree):
    return min(p.start for p in tree)


def choose(unit):
    """The jobs in a unit, each a list of processes: work that was started, not what is open or always on.

    A unit started by hand is a job as a whole. Where someone sits at a terminal, the commands below it are the jobs.
    In a service, what it started long after its own start is a job (a build it was asked for, a model it loaded) and
    the service itself stays.
    """
    procs = unit.procs
    if unit.shown and not unit.typing:
        return []
    children = {}
    for proc in procs.values():
        if proc.ppid in procs:
            children.setdefault(proc.ppid, []).append(proc)

    stays = unit.typing | unit.hosts | {p.pid for p in procs.values() if p.adj < 0}
    for pid in unit.shown:
        stays.update(p.pid for p in subtree(procs[pid], children))
    if not unit.by_hand:
        born = began(procs.values())
        stays.update(p.pid for p in procs.values() if p.start - born <= STARTUP_SEC * TICKS)
    elif not stays:
        return [list(procs.values())]

    for pid in list(stays):
        stays.update(p.pid for p in ancestors(procs[pid], procs))
    tops = [p for p in procs.values() if p.pid not in stays and (p.ppid not in procs or p.ppid in stays)]
    return [subtree(top, children) for top in tops]


def queue(units):
    """[(unit key, job)] in the order they go: newest first, whatever it is."""
    found = [(key, tree) for key, unit in units.items() for tree in choose(unit) if held(tree) >= MIN_JOB_MB]
    return sorted(found, key=lambda job: -began(job[1]))


def in_line():
    units, names = survey(*processes())
    out = []
    for key, tree in queue(units):
        part = units[key].by_hand and len(tree) < len(units[key].procs)
        out.append(Job(command(tree) if part else f"{names[key]} ({command(tree)})", tree))
    return out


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
    deadline = time.monotonic() + GRACE_SEC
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


def report(line, avail):
    job = line[0]
    text = (
        f"Memory was running out ({avail:.0f}% free), so the newest heavy job was stopped: "
        f"{job.name} ({job.mb / 1024:.1f} GB, running for {age(job)})."
    )
    kept = ", ".join(f"{j.name} ({j.mb / 1024:.1f} GB)" for j in line[1:4])
    return text + (f"\n\nStill running: {kept}" if kept else "")


def relieve(avail):
    line = in_line()
    if not line:
        return None
    text = report(line, avail)
    stop(line[0])
    notify(text)
    return line[0]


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
                settled = time.monotonic() + SETTLE_SEC
                while time.monotonic() < settled and available_pct() < STALL_AVAIL_PCT:
                    time.sleep(0.25)
            elif time.monotonic() - empty_since > QUIET_AFTER_EMPTY_SEC or not empty_since:
                empty_since = time.monotonic()
                notify(f"Memory is running out ({avail:.0f}% free) and no heavy job is left to stop.")
        time.sleep(1 if avail < 25 else 2)


def show():
    order = in_line()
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
