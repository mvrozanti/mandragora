"""mtop: what is eating this machine. A map of programs, nothing else.

The bigger the block, the more the program uses. Programs too small for a
block are in the list beside the map. + and - are what each program gained or
gave back since you opened mtop. Pick a program with the arrows and the
bottom line has all its numbers: memory, CPU, disk and how long it has been up.

  m c d    size by memory, CPU or disk
  arrows   pick a program, scroll the list
  space    start the + and - again from now
  q        quit

One entry per program, not per process, and scripts go by their own name.
CPU is a share of the whole machine. Disk is reading plus writing right now;
"?" means the system hides it, because the program belongs to another user.

Piped into something else, it prints a plain list and exits.
"""
import ctypes
import os
import re
import select
import shutil
import signal
import subprocess
import sys
import termios
import time
import tty
import unicodedata

INTERVAL = 2.0
MIB = 2**20
TICKS = os.sysconf("SC_CLK_TCK")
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


class Linux:
    def __init__(self):
        self.names = {}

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
    def service(pid):
        """The systemd service a process belongs to, if it is in one."""
        try:
            with open(f"/proc/{pid}/cgroup") as f:
                unit = f.read().strip().rsplit("/", 1)[-1]
        except OSError:
            return None
        unit = re.sub(r"\\x([0-9a-f]{2})", lambda m: chr(int(m[1], 16)), unit)
        return unit[:-len(".service")] if unit.endswith(".service") else None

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
        now, procs = time.clock_gettime(time.CLOCK_BOOTTIME), {}
        for pid in filter(str.isdigit, os.listdir("/proc")):
            try:
                comm, stat = self.stat(pid)
                with open(f"/proc/{pid}/statm") as f:
                    _, resident, shared = map(int, f.read().split()[:3])
            except (OSError, ValueError):
                continue
            started = int(stat[19])
            key = (pid, started, comm)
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


class View:
    def __init__(self, table):
        self.by = "mem"
        self.reset(table)
        self.forget()

    def reset(self, table):
        self.since, self.old = time.monotonic(), table

    def forget(self):
        self.picked, self.order, self.count = None, [], 0
        self.shape, self.frames, self.top, self.move = None, 0, 0, 0

    def key(self, key, table):
        if key in ("right", "down"):
            self.move = 1
        elif key in ("left", "up"):
            self.move = -1
        elif key == " ":
            self.reset(table)
        elif key in COLUMNS and COLUMNS[key][0] != self.by:
            self.by = COLUMNS[key][0]
            self.forget()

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
        stops = [block[0] for block in placed] + small
        if not stops:
            c.put(0, 2, "Nobody is using it.", "d")
            return
        if self.picked in stops:
            self.picked = stops[(stops.index(self.picked) + self.move) % len(stops)]
        else:
            self.picked = stops[0] if self.move else None
        self.move = 0

        for block in placed:
            self.draw_block(c, table, *block)
        at = (map_w + 2, 0) if side else (0, map_h + 1)
        self.draw_list(c, table, changes, small, *at, list_w)
        if not self.picked:
            c.put(0, c.h - 1, "arrows pick a program", "d")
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


# ------------------------------------------------------------------- main

ARROWS = {"A": "up", "B": "down", "C": "right", "D": "left"}


def keys(data):
    for raw in re.findall(r"\033[\[O][A-D]|[^\033]", data.decode(errors="ignore")):
        yield ARROWS[raw[-1]] if len(raw) == 3 else raw


def live():
    machine, fd = Machine(), sys.stdin.fileno()
    time.sleep(0.4)
    table = machine.table()
    view, due = View(table), time.monotonic() + INTERVAL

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
                    if key == "q":
                        return
                    view.key(key, table)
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
