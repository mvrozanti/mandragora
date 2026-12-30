"""mtop: what is eating this machine. A map of programs, nothing else.

The bigger the block, the more the program uses. Programs too small for a
block are in the list beside the map. + and - are what each program gained or
gave back since you opened mtop. Pick a program with the arrows and the
bottom line has all its numbers: memory, CPU, disk and how long it has been up.

  j k      pick the next or previous one
  g G      the biggest, the smallest
  ^d ^u    ten further, ten back
  /        find one by name
  n N      next or previous match
  enter    all about it, and ending it
  m c d    size by memory, CPU or disk
  space    start + and - again from now
  esc      pick nothing
  ?        these keys
  q        quit, or close a screen

Arrows, page up and down, home and end work too.

One entry per program, not per process, and scripts go by their own name.
CPU is a share of the whole machine. Disk is reading plus writing right now;
"?" means the system hides it, because the program belongs to another user.

Piped into something else, it prints a plain list and exits.
"""
import collections
import ctypes
import os
import pwd
import re
import select
import shutil
import signal
import subprocess
import sys
import termios
import textwrap
import time
import tty
import unicodedata

INTERVAL = 2.0
MIB = 2**20
TICKS = os.sysconf("SC_CLK_TCK")
KEYS = __doc__.split("\n\n")[2].splitlines()
PAGE = os.sysconf("SC_PAGE_SIZE")
CPUS = os.cpu_count() or 1


# ------------------------------------------------------- what to call it

INTERPRETER = re.compile(
    r"(python[\d.]*|node|bun|deno|java|bash|sh|zsh|dash|perl|ruby|lua|gjs)$", re.I
)
# A Python worker process: "python -c 'from multiprocessing.spawn import ...'".
# It belongs to the program that started it.
WORKER = re.compile(r"from multiprocessing\.\w+ import ")
TAKES_VALUE = {
    "-W", "-X", "-r", "--require", "-cp", "-classpath", "--class-path", "-o",
    "-O", "--add-opens", "--add-exports", "--add-modules", "--add-reads",
    "--module-path",
}
# File names that say nothing about the program; the folder above them does.
VAGUE = {
    "index", "main", "__main__", "cli", "server", "app", "run", "start", "rc",
    "launcher", "serve", "proxy",
}
VAGUE_DIRS = {
    "dist", "src", "bin", "lib", "build", "libs", "target", "out", "source",
    "store", "nix", "",
}


def says_nothing(name):
    """A bare interpreter, a vague file name, or an AGS bundle (dmFyIF-ags)."""
    return bool(
        name.lower() in VAGUE or INTERPRETER.match(name)
        or re.fullmatch(r"\w{6}-ags", name)
    )


def tidy(name):
    name = re.sub(r"^[a-z0-9]{32}-", "", name)
    name = re.sub(r"\.(py|js|mjs|cjs|ts|sh|jar|exe|pl|rb|lua)$", "", name, flags=re.I)
    name = re.sub(r"^\.(.+?)-wrapped_*$", r"\1", name)
    name = re.sub(r"(?<=.)-(src|source)$", "", name)
    return re.sub(r"-\d+([.-].*)?$", "", name) or name


def printable(name):
    """A program picks its own title, so it could hold escape codes."""
    return "".join(
        ch if ch.isprintable() and not unicodedata.combining(ch)
        and unicodedata.east_asian_width(ch) not in "WF" else "?"
        for ch in name
    )


def from_path(path):
    parts = re.split(r"[/\\]", path)
    name = tidy(parts.pop())
    while name.lower() in VAGUE and parts:
        folder = tidy(parts.pop())
        if folder not in VAGUE_DIRS and not re.fullmatch(r"[\d.]+", folder):
            return folder
    return name


def script_name(args):
    args = iter(args)
    for arg in args:
        if arg == "-m":
            module = next(args, None)
            return from_path(module) if module and "/" in module else module
        if arg == "-e" or re.fullmatch(r"-[a-z]*c", arg):
            return None
        if arg in TAKES_VALUE:
            next(args, None)
        elif arg and not arg.startswith(("-", "@")):
            # A Java main class: org.gradle.launcher.GradleDaemon
            dotted = re.fullmatch(r"\w+(\.\w+){2,}", arg)
            return from_path(arg.rsplit(".", 1)[1] if dotted else arg)
    return None


def program_name(argv, comm, exe=lambda: ""):
    # Browsers and servers rewrite their title into one long string.
    first = re.split(r" --?\w", argv[0])[0] if argv else ""
    if first.startswith("/proc/self/exe"):
        first = exe()
    if not re.match(r"/|[A-Za-z]:\\", first):
        first = re.split(r"[ :]", first)[0]
    name = tidy(re.split(r"[/\\]", first)[-1].lstrip("-")) or tidy(comm) or "?"
    if INTERPRETER.match(name):
        name = script_name(argv[1:]) or name
    return printable(name)


# --------------------------------------------------- reading the machine
#
# sample() returns {key: (cpu seconds, disk bytes or None, own memory,
# shared memory, seconds up)}. A key is (pid, start, comm): comm is in it
# because exec() keeps the pid and the start time.

PF_KTHREAD = 0x00200000


def systemctl(mine, *args):
    """(did it work, what it said). Never asks for a password."""
    command = ["systemctl", *(["--user"] if mine else []), "--no-ask-password", *args]
    try:
        done = subprocess.run(
            command, capture_output=True, text=True, errors="replace",
            stdin=subprocess.DEVNULL, timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired) as problem:
        return False, str(problem)
    return done.returncode == 0, (done.stdout or done.stderr).strip()


def home(path):
    mine = os.path.expanduser("~")
    return "~" + path[len(mine):] if path == mine or path.startswith(mine + "/") else path


def command(line):
    """A command line fit for a screen: no store paths, no passwords."""
    line = re.sub(r"/nix/store/[a-z0-9]{32}-", "", line)
    secret = r"(?i)([^\s=]*(?:auth|passw|token|secret|api-?key)[\w-]*[= ])[^\s]+"
    return printable(re.sub(secret, r"\1***", line))


def tmux_panes():
    """{process number: "session:3 the pane's title"} for every tmux pane."""
    try:
        said = subprocess.run(
            ["tmux", "list-panes", "-a", "-F", "#{pane_pid} #S:#I #T"], timeout=2,
            capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return {}
    return dict(line.split(" ", 1) for line in said.splitlines() if " " in line)


def owner(uid):
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


class Linux:
    def __init__(self):
        self.names, self.above, self.units = {}, {}, {}

    def parents(self):
        return self.above

    @staticmethod
    def stat(pid):
        """(comm, the fields after it) from /proc/<pid>/stat."""
        with open(f"/proc/{pid}/stat", errors="replace") as f:
            head, tail = f.read().rsplit(")", 1)
        return head.split("(", 1)[1], tail.split()

    @staticmethod
    def argv(pid):
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                return f.read().rstrip(b"\0").decode(errors="replace").split("\0")
        except OSError:
            return []

    @staticmethod
    def cgroup(pid):
        try:
            with open(f"/proc/{pid}/cgroup") as f:
                return f.read().strip().rpartition("::")[2]
        except OSError:
            return ""

    def service(self, pid):
        """The systemd service a process belongs to, if it is in one."""
        unit = self.cgroup(pid).rsplit("/", 1)[-1]
        unit = re.sub(r"\\x([0-9a-f]{2})", lambda m: chr(int(m[1], 16)), unit)
        return unit[:-len(".service")] if unit.endswith(".service") else None

    def same(self, key):
        """Is this still the process it was? Its number may have been reused."""
        try:
            return int(self.stat(key[0])[1][19]) == key[1]
        except (OSError, ValueError):
            return False

    def swapped(self, pids):
        total = 0
        for pid in pids:
            try:
                with open(f"/proc/{pid}/status") as f:
                    total += int(re.search(r"VmSwap:\s+(\d+)", f.read())[1]) * 1024
            except (OSError, TypeError):
                pass
        return total

    def about(self, pid):
        """What the details screen says: who, where, how, and its service."""
        facts = {"runs": " ".join(self.argv(pid))}
        try:
            facts["uid"] = os.stat(f"/proc/{pid}").st_uid
            facts["folder"] = home(os.readlink(f"/proc/{pid}/cwd"))
        except OSError:
            pass
        path = self.cgroup(pid)
        try:
            with open(f"/sys/fs/cgroup{path}/memory.max") as f:
                facts["limit"] = int(f.read())
        except (OSError, ValueError):
            pass
        if self.service(pid):
            unit, mine = path.rsplit("/", 1)[-1], "/user@" in path
            if (path, pid) not in self.units:
                said = systemctl(mine, "show", "-p", "Description,Restart,MainPID", "--", unit)[1]
                self.units[path, pid] = dict(
                    line.split("=", 1) for line in said.splitlines() if "=" in line
                )
            facts["service"] = {
                **self.units[path, pid], "name": self.service(pid), "unit": unit,
                "mine": mine, "path": path,
            }
        return facts

    def name(self, pid, comm):
        argv = self.argv(pid)
        while any(map(WORKER.match, argv)):
            try:
                pid = self.stat(pid)[1][1]
                comm = self.stat(pid)[0]
            except (OSError, ValueError):
                break
            argv = self.argv(pid)

        def exe():
            try:
                return os.readlink(f"/proc/{pid}/exe")
            except OSError:
                return ""
        name = program_name(argv, comm, exe)
        return printable(says_nothing(name) and self.service(pid) or name)

    def sample(self):
        now, procs, above = time.clock_gettime(time.CLOCK_BOOTTIME), {}, {}
        for pid in filter(str.isdigit, os.listdir("/proc")):
            try:
                comm, stat = self.stat(pid)
                with open(f"/proc/{pid}/statm") as f:
                    _, resident, shared = map(int, f.read().split()[:3])
            except (OSError, ValueError):
                continue
            started = int(stat[19])
            key, above[pid] = (pid, started, comm), stat[1]
            if int(stat[6]) & PF_KTHREAD:
                self.names[key] = "(kernel)"
            elif key not in self.names:
                self.names[key] = self.name(pid, comm)
            procs[key] = (
                (int(stat[11]) + int(stat[12])) / TICKS, self.disk(pid),
                (resident - shared) * PAGE, shared * PAGE, now - started / TICKS,
            )
        for gone in self.names.keys() - procs.keys():
            del self.names[gone]
        self.above = above
        return time.monotonic(), procs

    @staticmethod
    def disk(pid):
        try:
            with open(f"/proc/{pid}/io") as f:
                io = dict(line.split(": ") for line in f.read().splitlines())
            return int(io["read_bytes"]) + int(io["write_bytes"])
        except (OSError, KeyError, ValueError):
            return None


def seconds(clock):
    """ps times: 34:12.50, 01:02:03 or 3-04:05:06."""
    days, _, rest = clock.rpartition("-")
    total = 0.0
    for part in rest.split(":"):
        total = total * 60 + float(part)
    return total + int(days or 0) * 86400


class Mac:
    """No /proc here. ps sees every process, libproc adds memory and disk."""

    # struct rusage_info_v2 (xnu bsd/sys/resource.h): a 16-byte uuid, then
    # 18 counters. As 64-bit words, these are the ones that matter.
    FLAVOR, WORDS, FOOTPRINT, READ, WRITTEN = 2, 20, 9, 18, 19

    def __init__(self):
        self.names, self.args = {}, None
        try:
            self.lib = ctypes.CDLL("/usr/lib/libproc.dylib")
        except OSError:
            self.lib = None

    @staticmethod
    def ps(*columns):
        # One -o per column: BSD ps takes everything after "pid=" as that
        # column's header. -ww: it would cut lines to the terminal's width.
        command = ["ps", "-axww", *(arg for c in columns for arg in ("-o", c + "="))]
        return subprocess.run(
            command, capture_output=True, text=True, errors="replace",
            env={**os.environ, "LC_ALL": "C"},
        ).stdout.splitlines()

    def usage(self, pid):
        """(memory footprint, disk bytes), or None for other users' processes."""
        words = (ctypes.c_uint64 * self.WORDS)()
        if not self.lib or self.lib.proc_pid_rusage(int(pid), self.FLAVOR, words):
            return None
        return words[self.FOOTPRINT], words[self.READ] + words[self.WRITTEN]

    def name(self, pid, comm):
        # Everything inside Foo.app, helpers included, is Foo.
        app = re.match(r".*?([^/]+)\.app/", comm)
        name = app.group(1) if app else tidy(comm.split("/")[-1].lstrip("-"))
        if not INTERPRETER.match(name):
            return printable(name or "?")
        if self.args is None:
            rows = (line.split(None, 2) for line in self.ps("pid", "ppid", "args"))
            self.args = {row[0]: row[1:] for row in rows if len(row) == 3}
        parent, line = self.args.get(pid, ("", ""))
        while WORKER.search(line):
            parent, line = self.args.get(parent, ("", ""))
        line = line[len(comm):] if line.startswith(comm) else line.partition(" ")[2]
        return printable(script_name(line.split()) or name)

    def parents(self):
        return dict(line.split() for line in self.ps("pid", "ppid"))

    def same(self, key):
        return [key[0], key[2]] in [line.split(None, 1) for line in self.ps("pid", "comm")]

    def swapped(self, pids):
        return 0

    def about(self, pid):
        for line in self.ps("pid", "uid", "args"):
            found = line.split(None, 2)
            if found[0] == pid and len(found) == 3:
                return {"uid": int(found[1]), "runs": found[2]}
        return {}

    def sample(self):
        self.args, procs = None, {}
        for line in self.ps("pid", "rss", "time", "etime", "comm"):
            try:
                pid, rss, cpu, up, comm = line.split(None, 4)
                cpu, up, memory = seconds(cpu), seconds(up), int(rss) * 1024
            except ValueError:
                continue
            key = (pid, 0, comm)
            if key not in self.names:
                self.names[key] = self.name(pid, comm)
            memory, disk = self.usage(pid) or (memory, None)
            procs[key] = (cpu, disk, memory, 0, up)
        for gone in self.names.keys() - procs.keys():
            del self.names[gone]
        return time.monotonic(), procs


def programs(names, before, after):
    """Two samples in, {program: {mem, cpu, disk, up}} out."""
    (t0, old), (t1, new) = before, after
    old = {key[:2]: value for key, value in old.items()}
    span, table = max(t1 - t0, 0.001), {}
    for key, (cpu, disk, own, shared, up) in new.items():
        row = table.setdefault(
            names[key], {"mem": 0, "shared": 0, "cpu": 0, "disk": None, "up": 0}
        )
        cpu0, disk0 = old.get(key[:2], (0, 0))[:2]
        # Shared pages count once per program, not once per process: a
        # browser's 40 processes map the same libraries.
        row["mem"] += own
        row["shared"] = max(row["shared"], shared)
        row["cpu"] += max(0, cpu - cpu0) / span / CPUS * 100
        if disk is not None:
            row["disk"] = (row["disk"] or 0) + max(0, disk - (disk0 or 0)) / span
        row["up"] = max(row["up"], up)
    for row in table.values():
        row["mem"] += row.pop("shared")
    return table


class Machine:
    def __init__(self):
        self.system = Mac() if sys.platform == "darwin" else Linux()
        self.before = self.system.sample()

    def table(self):
        after = self.system.sample()
        table = programs(self.system.names, self.before, after)
        self.before = after
        return table

    def copies(self, name):
        """A program's processes, under the ones that started them.

        Five terminals running the same editor are five copies, and a browser
        with its forty processes is one.
        """
        names, procs = self.system.names, self.before[1]
        mine = {key[0]: key for key in procs if names.get(key) == name}
        parents, groups = self.system.parents(), {}
        for pid in mine:
            top, seen = pid, {pid}
            while parents.get(top) in mine and parents[top] not in seen:
                top = parents[top]
                seen.add(top)
            groups.setdefault(top, []).append(mine[pid])
        found = []
        for top, keys in groups.items():
            rows = [procs[key] for key in keys]
            memory = sum(row[2] for row in rows) + max(row[3] for row in rows)
            found.append(Copy(mine[top], keys, memory, procs[mine[top]][4]))
        return sorted(found, key=lambda copy: (-copy.mem, copy.key))

    def called(self):
        return {key[0]: self.system.names.get(key, "?") for key in self.before[1]}

    def started_by(self, pid):
        """The programs above it, outermost first: ["tmux", "zsh"]."""
        parents, called, chain, seen = self.system.parents(), self.called(), [], {pid}
        while (pid := parents.get(pid)) in called and pid not in seen:
            seen.add(pid)
            if called[pid] not in ("systemd", "launchd", *chain[-1:]):
                chain.append(called[pid])
        return chain[::-1]

    def beneath(self, copy):
        """The other programs this copy started, and those they started."""
        called, below = self.called(), collections.defaultdict(list)
        for pid, parent in self.system.parents().items():
            below[parent].append(pid)
        todo, seen = [key[0] for key in copy.keys], set()
        while todo:
            pid = todo.pop()
            if pid not in seen:
                seen.add(pid)
                todo += below[pid]
        mine = {key[0] for key in copy.keys}
        return {called[pid] for pid in seen - mine if pid in called}, str(os.getpid()) in seen

    def end(self, copy, force):
        """Ask the first process to quit, or force all of them. None or a problem."""
        try:
            for key in copy.keys if force else [copy.key]:
                if self.system.same(key):
                    os.kill(int(key[0]), signal.SIGKILL if force else signal.SIGTERM)
        except ProcessLookupError:
            pass
        except PermissionError:
            return "The system does not let you end it."


Copy = collections.namedtuple("Copy", "key keys mem up")


# -------------------------------------------------------- numbers as text

def size(n):
    for unit in "KMGT":
        n /= 1024
        if n < 1000 or unit == "T":
            return f"{n:.1f}{unit}" if n < 10 and unit in "GT" else f"{n:.0f}{unit}"


def age(up):
    for unit, length in (("d", 86400), ("h", 3600), ("m", 60)):
        if up >= length:
            return f"{up / length:.0f}{unit}"
    return f"{up:.0f}s"


def show(column, row):
    value = row[column]
    if column == "mem":
        return size(value) if value >= MIB else "-"
    if column == "cpu":
        return f"{value:.0f}%" if value >= 0.5 else "-"
    if column == "disk":
        return "?" if value is None else size(value) + "/s" if value >= 1024 else "-"
    return age(value)


def plain(table):
    rows = sorted(table.items(), key=lambda kv: -kv[1]["mem"])
    room = max([len(name) for name, _ in rows] + [4])
    yield f"{'NAME':{room}}{'MEM':>7}{'CPU':>6}{'DISK':>9}{'UP':>6}"
    for name, row in rows:
        yield (f"{name:{room}}{show('mem', row):>7}{show('cpu', row):>6}"
               f"{show('disk', row):>9}{show('up', row):>6}")


# ---------------------------------------------------------------- drawing

# The terminal's own palette, so it follows the wallpaper.
SGR = {"b": "1", "d": "2", "u": "4", "v": "7", "r": "31", "g": "32"}


class Canvas:
    """A grid of styled cells. Nothing drawn on it can spill over."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.rows = [[(" ", "")] * w for _ in range(h)]

    def put(self, x, y, text, style=""):
        if 0 <= y < self.h:
            for i, ch in enumerate(text, x):
                if 0 <= i < self.w:
                    self.rows[y][i] = (ch, style)
        return x + len(text)

    def text(self):
        return ["".join(ch for ch, _ in row) for row in self.rows]

    def ansi(self):
        out = []
        for row in self.rows:
            line, last = "", ""
            for ch, style in row:
                if style != last:
                    codes = ";".join(SGR[s] for s in style)
                    line += "\033[0m" + (f"\033[{codes}m" if codes else "")
                    last = style
                line += ch
            out.append(line + ("\033[0m" if last else ""))
        return "\r\n".join(out)


def squarify(items, x, y, w, h):
    """Cut the longer side in two halves of equal weight, again and again."""
    if len(items) == 1 or (w < 2 and h < 2):
        yield (*items[0], x, y, w, h)
        return
    total, run, cut = sum(v for _, v in items), 0, 1
    for cut in range(1, len(items)):
        run += items[cut - 1][1]
        if run >= total / 2:
            break
    head, tail, share = items[:cut], items[cut:], run / total
    # A terminal cell is about twice as tall as it is wide.
    if w >= h * 2:
        a = min(w - 1, max(1, round(w * share)))
        yield from squarify(head, x, y, a, h)
        yield from squarify(tail, x + a, y, w - a, h)
    else:
        a = min(h - 1, max(1, round(h * share)))
        yield from squarify(head, x, y, w, a)
        yield from squarify(tail, x, y + a, w, h - a)


def wrap_name(name, width):
    """Break a name after - _ . or a space. None if that is not enough."""
    lines = [""]
    for part in re.findall(r"[^-_. ]*[-_. ]*", name):
        word = part.rstrip()
        if len(word) > width:
            return None
        if len(lines[-1]) + len(word) > width:
            lines.append("")
        lines[-1] += part
    return [line.rstrip() for line in lines]


def list_rows(name, width):
    """A name in the list, uncut: the last row still has space for the numbers."""
    rows = [name[i:i + width] for i in range(0, len(name), width)]
    return rows if len(rows[-1]) <= width - NUMBERS else rows + [""]


def tint(change):
    return "g" if change.startswith(("-", "stopped")) else "r"


def block_text(name, value, change, w, h):
    """What a block says, or None if it is too small to say it uncut."""
    names = wrap_name(name, w - 2)
    if names is None:
        return None
    lines = [[(line, "b")] for line in names] + [[(value, "")]]
    if change and len(value) + 1 + len(change) <= w - 2:
        lines[-1] += [(" ", ""), (change, "b" + tint(change))]
    elif change:
        lines.append([(change, "b" + tint(change))])
    if len(lines) > h - 1 or any(len(line[0][0]) > w - 2 for line in lines):
        return None
    return lines


NUMBERS = 22  # what the size, change and uptime columns of the list take up
COLUMNS = {"m": ("mem", "Memory"), "c": ("cpu", "CPU"), "d": ("disk", "Disk")}
NOTABLE = 10 * MIB


# How far each key moves. The far ones stop at the ends, one step goes around.
STEPS = {
    "j": 1, "l": 1, "down": 1, "right": 1, "k": -1, "h": -1, "up": -1, "left": -1,
    "\x04": 10, "\x06": 10, "pgdn": 10, "\x15": -10, "\x02": -10, "pgup": -10,
    "G": 10**6, "end": 10**6, "g": -10**6, "home": -10**6,
}


class View:
    def __init__(self, table, machine=None):
        self.by, self.machine, self.page = "mem", machine, None
        self.typing, self.sought, self.came_from = None, "", None
        self.reset(table)
        self.forget()

    def reset(self, table):
        self.since, self.old = time.monotonic(), table

    def forget(self):
        self.picked, self.order, self.count = None, [], 0
        self.shape, self.frames, self.top, self.stops = None, 0, 0, []

    def key(self, key, table):
        """True when it is time to quit."""
        if self.typing is not None:
            self.type(key)
        elif isinstance(self.page, Details):
            if not self.page.key(key):
                self.page = None
        elif self.page:
            self.page = None
        elif key == "q":
            return True
        elif key == "?":
            self.page = KEYS
        elif key in STEPS:
            self.step(STEPS[key])
        elif key == "/":
            self.typing, self.came_from = "", self.picked
        elif key in "nN" and self.sought:
            self.seek(1 if key == "n" else -1)
        elif key == "esc":
            self.picked = None
        elif key in "\r\n" and self.picked and self.machine:
            self.page = Details(self.machine, self.picked)
        elif key == " ":
            self.reset(table)
        elif key in COLUMNS and COLUMNS[key][0] != self.by:
            self.by = COLUMNS[key][0]
            self.forget()

    def step(self, by):
        if self.picked in self.stops:
            at, last = self.stops.index(self.picked) + by, len(self.stops) - 1
            at = at % (last + 1) if abs(by) == 1 else max(0, min(at, last))
            self.picked = self.stops[at]
        elif self.stops:
            self.picked = self.stops[-1 if by == STEPS["G"] else 0]

    def matches(self, text):
        return [name for name in self.stops if text.lower() in name.lower()]

    def seek(self, by):
        found = self.matches(self.sought)
        if self.picked in found:
            self.picked = found[(found.index(self.picked) + by) % len(found)]
        elif found:
            self.picked = found[0]

    def type(self, key):
        """The name after /: every letter jumps to the biggest match at once."""
        if key in ("\r", "\n"):
            self.sought, self.typing = self.typing or self.sought, None
            return
        if key == "esc" or (key in ("\x7f", "\b") and not self.typing):
            self.typing, self.picked = None, self.came_from
            return
        if key in ("\x7f", "\b"):
            self.typing = self.typing[:-1]
        elif key == "\x15":
            self.typing = ""
        elif len(key) == 1 and key.isprintable():
            self.typing += key
        found = self.matches(self.typing) if self.typing else []
        self.picked = found[0] if found else self.came_from

    def changes(self, table):
        """Memory only: CPU and disk are different every second anyway."""
        found = {}
        for name in (self.old.keys() | table.keys()) if self.by == "mem" else ():
            was, now = self.old.get(name), table.get(name)
            delta = (now["mem"] if now else 0) - (was["mem"] if was else 0)
            if abs(delta) >= NOTABLE:
                text = ("+" if delta > 0 else "-") + size(abs(delta))
                found[name] = (abs(delta), "new" if not was else text if now else "stopped")
        return found

    def ranked(self, values):
        """Neighbours swap only when clearly out of order, so blocks sit still."""
        known = [name for name in self.order if name in values]
        fresh = sorted(values.keys() - set(known), key=lambda name: -values[name])
        order = known + fresh
        for i in range(1, len(order)):
            while i and values[order[i]] > values[order[i - 1]] * 1.15:
                order[i - 1], order[i] = order[i], order[i - 1]
                i -= 1
        self.order = order
        return order

    def blocks(self, table, values, changes, w, h):
        def layout(count):
            out = []
            items = [(name, values[name]) for name in self.order[:count]]
            for name, _, x, y, bw, bh in squarify(items, 0, 1, w, h):
                change = changes.get(name, (0, ""))[1]
                text = block_text(name, show(self.by, table[name]), change, bw, bh)
                if text is None:
                    return None
                out.append((name, text, x, y, bw, bh))
            return out

        # Keep the number of blocks while it works; look again now and then.
        self.frames += 1
        if self.count and self.shape == (w, h) and self.frames % 15:
            placed = layout(self.count)
            if placed:
                return placed
        self.shape = (w, h)
        for count in range(min(14, len(self.order)), 0, -1):
            placed = layout(count)
            if placed:
                self.count = len(placed)
                return placed
        self.count = 0
        return []

    def draw(self, c, table):
        if isinstance(self.page, Details):
            self.page.draw(c, table)
            return
        if self.page:
            for y, line in enumerate(self.page[:c.h]):
                c.put(0, y, line.strip())
            return
        x = 0
        for column, title in COLUMNS.values():
            style = "b" if column == self.by else "d"
            x = c.put(c.put(x, 0, title[0], style + "u"), 0, title[1:], style) + 2
        tabs = x

        values = {n: r[self.by] for n, r in table.items() if show(self.by, r) not in "-?"}
        changes = self.changes(table)
        self.ranked(values)

        side = c.w >= 84
        longest = max([len(name) for name in values.keys() | changes.keys()] + [12])
        list_w = min(longest + NUMBERS, c.w // 2) if side else c.w
        map_w = c.w - list_w - 2 if side else c.w
        map_h = c.h - 2 if side else max(4, (c.h - 3) * 3 // 5)
        placed = self.blocks(table, values, changes, map_w, map_h)
        if self.by == "mem":
            since = age(time.monotonic() - self.since)
            for hint in (f" + and - since {since} ago, space resets",
                         f" +/- since {since}, space resets", f" +/- since {since}"):
                if tabs + len(hint) <= map_w:
                    c.put(tabs, 0, hint, "d")
                    break

        big = {block[0] for block in placed}
        small = sorted(changes.keys() - big, key=lambda name: -changes[name][0])
        small += [n for n in self.order if n not in big and n not in changes]
        self.stops = [block[0] for block in placed] + small
        if not self.stops:
            c.put(0, 2, "Nobody is using it.", "d")
            return
        if self.picked not in self.stops:
            self.picked = None

        for block in placed:
            self.draw_block(c, table, *block)
        at = (map_w + 2, 0) if side else (0, map_h + 1)
        self.draw_list(c, table, changes, small, *at, list_w)
        if self.typing is not None:
            missing = self.typing and not self.matches(self.typing)
            end = c.put(0, c.h - 1, "/" + self.typing, "b")
            c.put(end, c.h - 1, " ", "v")
            c.put(end + 2, c.h - 1, "nothing is called that" if missing else "", "d")
            return
        if not self.picked:
            c.put(0, c.h - 1, "j k pick   / find   ? all keys", "d")
            return
        row = table.get(self.picked)
        numbers = "  ".join(f"{k} {show(k, row)}" for k in row) if row else "stopped"
        # When there is no space for both, the name is highlighted above anyway.
        both = f"{self.picked}   {numbers}"
        c.put(0, c.h - 1, both if len(both) <= c.w else numbers, "b")

    def draw_block(self, c, table, name, text, x, y, w, h):
        for j in range(y, y + h):
            c.put(x + w - 1, j, "│", "d")
        c.put(x, y + h - 1, "─" * (w - 1) + "┘", "d")
        mark = "v" if name == self.picked else ""
        for j, line in enumerate(text, y):
            if mark:
                c.put(x, j, " " * (w - 1), mark)
            end = x + 1
            for part, style in line:
                end = c.put(end, j, part, style + mark)
        up = "up " + show("up", table[name])
        if len(text) < h - 1 and len(up) <= w - 2:
            c.put(x + 1, y + len(text), up, "d")

    def draw_list(self, c, table, changes, names, x, y, w):
        if not names:
            return
        room = c.h - 2 - y
        tall = [len(list_rows(name, w)) for name in names]
        at = names.index(self.picked) if self.picked in names else 0
        self.top = min(self.top, at)
        while self.top < at and sum(tall[self.top:at + 1]) > room:
            self.top += 1
        c.put(x, y, f"{len(names)} smaller one" + "s" * (len(names) != 1)
              + (", changed most first" if changes else ""), "d")
        last = y + room
        for name, lines in zip(names[self.top:], tall[self.top:]):
            if y + lines > last:
                break
            mark = "v" if name == self.picked else ""
            for j, part in enumerate(list_rows(name, w), y + 1):
                c.put(x, j, part.ljust(w), mark)
            y += lines
            if name in table:
                c.put(x + w - 21, y, show(self.by, table[name]).rjust(7), mark)
                c.put(x + w - 5, y, show("up", table[name]).rjust(5), "d" + mark)
            change = changes.get(name, (0, ""))[1]
            c.put(x + w - 14, y, change.rjust(8), "b" + tint(change) + mark)


class Details:
    """Everything about one program, and the ways to end it."""

    def __init__(self, machine, name):
        self.machine, self.name = machine, name
        self.at, self.top, self.asking, self.note, self.sent = None, 0, None, "", None
        self.copies, self.panes = machine.copies(name), tmux_panes()

    def place(self, copy):
        """Where a copy runs: its tmux window, or else its folder."""
        parents, pid, seen = self.machine.system.parents(), copy.key[0], set()
        while pid and pid not in seen:
            if pid in self.panes:
                return "tmux " + self.panes[pid]
            seen.add(pid)
            pid = parents.get(pid)
        return self.machine.system.about(copy.key[0]).get("folder", "")

    def copy(self):
        for copy in self.copies:
            if copy.key == self.at:
                return copy
        return self.copies[0] if self.copies else None

    def key(self, key):
        """False when it is time to go back to the map."""
        copy, self.note = self.copy(), ""
        if self.asking:
            act, self.asking = self.asking[1], None
            if key == "y":
                self.note = act()
        elif key in ("q", "esc", "h", "left"):
            return False
        elif copy and key in STEPS:
            at = self.copies.index(copy) + STEPS[key]
            self.at = self.copies[max(0, min(at, len(self.copies) - 1))].key
        elif copy and key in ("x", "X", "s"):
            self.at = copy.key
            facts = self.machine.system.about(copy.key[0])
            if key == "s" and "service" in facts:
                self.ask_stop(facts["service"])
            elif key != "s" and self.allowed(facts):
                self.ask_end(copy, facts, key == "X")
        return True

    @staticmethod
    def allowed(facts):
        return os.geteuid() in (0, facts.get("uid"))

    def ask_end(self, copy, facts, force):
        pid, count = copy.key[0], len(copy.keys)
        crowd = f" and its {count} processes" if count > 1 else ""
        if force:
            text = f"Force {self.name} ({pid}){crowd} to end? Unsaved work is lost."
        else:
            text = f"Ask {self.name} ({pid}) to quit?"
        others, inside = self.machine.beneath(copy)
        if others:
            text += f" It also started {listed(others)}, which may end with it."
        if inside:
            text += " This mtop runs inside it."
        service = facts.get("service", {})
        restart = ("always", "on-failure", "on-abnormal", "on-abort") if force else ("always",)
        if service.get("MainPID") == pid and service.get("Restart") in restart:
            text += " Its service will start it again; s stops the service."

        def act():
            problem = self.machine.end(copy, force)
            self.sent = None if problem else (copy.key, time.monotonic(), force)
            return problem or ("Forced it to end." if force else "Asked it to quit.")
        self.asking = text, act

    def ask_stop(self, service):
        system = self.machine.system
        inside = {
            name for pid, name in self.machine.called().items()
            if name not in (self.name, service["name"]) and system.cgroup(pid) == service["path"]
        }
        text = f"Stop the service {service['name']}?"
        if inside:
            text += f" It also runs {listed(inside)}."

        def act():
            done, said = systemctl(service["mine"], "stop", "--no-block", "--", service["unit"])
            return f"Stopping {service['name']}." if done else printable(
                (said.splitlines() or ["systemd refused."])[0])
        self.asking = text, act

    def news(self):
        """What came of the last thing you did."""
        if self.sent:
            key, when, force = self.sent
            if all(copy.key != key for copy in self.copies):
                self.sent, self.note = None, "It has ended."
            elif time.monotonic() - when > 5 and not self.note.startswith("Still"):
                self.note = "Still running." + ("" if force else " X forces it to end.")
        return self.note

    def facts(self, copy):
        """(label, text) for each line, the most useful first."""
        pid = copy.key[0]
        about = self.machine.system.about(pid)
        service, chain = about.get("service"), self.machine.started_by(pid)
        if service and service.get("Description"):
            yield "is", printable(service["Description"])
        if about.get("runs"):
            yield "runs", command(about["runs"])
        if about.get("folder"):
            yield "in", printable(about["folder"])
        if self.place(copy) != about.get("folder", ""):
            yield "window", printable(self.place(copy))
        began = time.time() - copy.up
        days = time.localtime()[:3] != time.localtime(began)[:3]
        when = time.strftime("%a %d %b %H:%M" if days else "today %H:%M", time.localtime(began))
        yield "since", when + (", started by " + " > ".join(chain) if chain else "")
        if service:
            yield "service", printable(service["name"]) + ("" if service["mine"] else " (system)")
        swapped = self.machine.system.swapped(key[0] for key in copy.keys)
        if swapped >= MIB:
            yield "swap", f"{size(swapped)} more, moved out of memory"
        if about.get("limit"):
            yield "limit", f"{size(about['limit'])} of memory"
        if not self.allowed(about):
            yield "user", printable(owner(about.get("uid", 0)))

    def ways(self, about, w):
        for ask, force, stop, back in (
            ("x ask it to quit", "X force it", "s stop its service", "esc back"),
            ("x quit", "X force", "s stop service", "esc"),
        ):
            found = [ask, force] if self.allowed(about) else []
            line = "   ".join(found + [stop] * ("service" in about) + [back])
            if len(line) <= w:
                break
        return line

    def draw(self, c, table):
        self.copies = self.machine.copies(self.name)
        copy, row, news = self.copy(), table.get(self.name), self.news()
        # Stay on the same copy when another one outgrows it.
        self.at = copy.key if copy else None
        y = 0
        for y in range(-(-len(self.name) // c.w)):
            c.put(0, y, self.name[y * c.w:(y + 1) * c.w], "b")
        if row:
            c.put(0, y + 1, "  ".join(f"{k} {show(k, row)}" for k in row))
        if not copy:
            c.put(0, y + 1, news or "It is not running any more.")
            c.put(0, c.h - 1, "esc back", "d")
            return
        about = self.machine.system.about(copy.key[0])
        foot, style = [self.ways(about, c.w)], "d"
        if self.asking:
            foot, style = textwrap.wrap(self.asking[0], c.w) + ["y yes   any other key no"], "b"
        elif news:
            foot = [news] + foot
        foot = foot[-(c.h - 5):]
        for j, line in enumerate(foot, c.h - len(foot)):
            c.put(0, j, line, "b" if line == news else style)

        many = len(self.copies) > 1
        y, last = y + 3, c.h - len(foot) - 1
        room = last - y - (min(len(self.copies), 4) + 2 if many else 0)
        for label, text in self.facts(copy):
            lines = textwrap.wrap(text, max(10, c.w - 9)) or [""]
            if len(lines) > 4:
                lines = lines[:4]
                lines[3] = lines[3][:c.w - 13] + " ..."
            if len(lines) > room:
                break
            c.put(0, y, label, "d")
            for line in lines:
                c.put(9, y, line)
                y += 1
            room -= len(lines)
        if many:
            self.draw_copies(c, copy, y + 1, last)

    def draw_copies(self, c, picked, y, last):
        c.put(0, y, f"{len(self.copies)} separate copies, j k picks one", "d")
        room, at = max(1, last - y - 1), self.copies.index(picked)
        self.top = max(min(self.top, at, len(self.copies) - room), at - room + 1, 0)
        for j, copy in enumerate(self.copies[self.top:self.top + room], y + 1):
            mark = "v" if copy is picked else ""
            count = len(copy.keys)
            line = (f"{copy.key[0]:>8} {size(copy.mem):>6} {age(copy.up):>5}  "
                    + (f"{count} processes  " if count > 1 else "") + printable(self.place(copy)))
            c.put(0, j, line[:c.w].ljust(c.w), mark)


def listed(names):
    names = sorted(names, key=str.lower)
    if len(names) > 6:
        names[5:] = [f"{len(names) - 5} more"]
    return " and ".join(filter(None, [", ".join(names[:-1]), names[-1]]))


# ------------------------------------------------------------------- main

SPECIAL = {
    "A": "up", "B": "down", "C": "right", "D": "left", "H": "home", "F": "end",
    "1~": "home", "4~": "end", "5~": "pgup", "6~": "pgdn",
}


def keys(data):
    text = data.decode(errors="ignore")
    for raw in re.findall(r"\033\[[0-?]*[ -/]*[@-~]|\033O.|.", text, re.S):
        if raw == "\033":
            yield "esc"
        elif raw[2:] in SPECIAL:
            yield SPECIAL[raw[2:]]
        elif len(raw) == 1:
            yield raw


def live():
    machine, fd = Machine(), sys.stdin.fileno()
    time.sleep(0.4)
    table = machine.table()
    view, due = View(table, machine), time.monotonic() + INTERVAL

    # A resize wakes select() up through this pipe and redraws at once.
    wake, poke = os.pipe()
    os.set_blocking(poke, False)
    signal.set_wakeup_fd(poke, warn_on_full_buffer=False)
    signal.signal(signal.SIGWINCH, lambda *_: None)
    # Ctrl-Z would leave the shell on the hidden screen without a cursor.
    signal.signal(signal.SIGTSTP, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

    saved = termios.tcgetattr(fd)
    sys.stdout.write("\033[?1049h\033[?25l")
    try:
        tty.setcbreak(fd)
        while True:
            w, h = shutil.get_terminal_size()
            if w < 40 or h < 10:
                frame = "Too small for a map."[:w]
            else:
                canvas = Canvas(w, h)
                view.draw(canvas, table)
                frame = canvas.ansi()
            # 2026 is "synchronized update": show the frame in one go.
            sys.stdout.write(f"\033[?2026h\033[H{frame}\033[J\033[?2026l")
            sys.stdout.flush()
            ready = select.select([fd, wake], [], [], max(0, due - time.monotonic()))[0]
            if wake in ready:
                os.read(wake, 64)
            if fd in ready:
                data = os.read(fd, 64)
                for key in keys(data):
                    if view.key(key, table):
                        return
                if not data:
                    return
            if time.monotonic() >= due:
                table, due = machine.table(), time.monotonic() + INTERVAL
    except KeyboardInterrupt:
        pass
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)
        sys.stdout.write("\033[?25h\033[?1049l")
        sys.stdout.flush()


def main():
    if len(sys.argv) > 1:
        print(__doc__.strip())
        return 0 if sys.argv[1] in ("-h", "--help") else 2
    if sys.stdin.isatty() and sys.stdout.isatty():
        live()
        return 0
    machine = Machine()
    time.sleep(1)
    try:
        print("\n".join(plain(machine.table())), flush=True)
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
