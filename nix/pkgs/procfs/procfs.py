"""What several programs here read from /proc/<pid>, in one place.

Each function takes the process's own folder, so a test can hand it a made-up one. It raises OSError when the process
is gone and ValueError or IndexError when the text makes no sense: what to do then is the caller's business.
"""


def _read(proc, name):
    with open(f"{proc}/{name}", encoding="utf-8", errors="replace") as file:
        return file.read()


def stat(proc):
    """(command name, the fields after it): [0] is the state, [1] the parent, [19] the start in clock ticks."""
    head, tail = _read(proc, "stat").rsplit(")", 1)
    return head.split("(", 1)[1], tail.split()


def held_kib(proc):
    """Memory only this process can give back: its own pages, its share of shared memory, and what it has in swap."""
    held = 0
    for line in _read(proc, "status").splitlines():
        if line.startswith(("RssAnon:", "RssShmem:", "VmSwap:")):
            held += int(line.split()[1])
    return held


def cgroup(proc):
    return _read(proc, "cgroup").strip().rpartition("::")[2]
