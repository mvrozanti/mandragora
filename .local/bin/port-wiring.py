"""Every server's address must be answered by that server.

A server that lost its port to another program is down, and whatever talks to its address talks to the other program.
Servers in the config declare their port. The others are learned: an address belongs to the service that listens on it,
until that service is redefined, moves away or is removed. The kernel says which unit opened each socket.

usage: port-wiring.py <json: {"<port>": "user|system <unit>"}> <state file>
"""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ANY = "*"
EPHEMERAL = Path("/proc/sys/net/ipv4/ip_local_port_range")
SETTLED = 60


def run(*args):
    return subprocess.run(args, capture_output=True, text=True, check=True).stdout


def listeners():
    """(host, port, owner) of every listening socket; owner is None when systemd holds it for a socket unit."""
    found = []
    for line in run("ss", "-ltneH").splitlines():
        cgroup = re.search(r"cgroup:(/\S*)", line)
        units = re.findall(r"[^/]+\.(?:service|scope|socket)(?=/|$)", cgroup[1]) if cgroup else []
        if not units:
            continue
        host, _, port = line.split()[3].rpartition(":")
        host = host.partition("%")[0].strip("[]").removeprefix("::ffff:")
        host = ANY if host in ("0.0.0.0", "::", "*") else host
        scope = "user" if re.search(r"/user@\d+\.service/", cgroup[1]) else "system"
        by_systemd = units[-1] == "init.scope" or units[-1].endswith(".socket")
        found.append((host, int(port), None if by_systemd else f"{scope} {units[-1]}"))
    return found


def describe(owners):
    """What systemd knows about each unit: is it a lasting service, in which state, for how long, defined where."""
    facts = {}
    for scope in ("user", "system"):
        units = sorted({o.split()[1] for o in owners if o.startswith(scope)})
        if not units:
            continue
        fields = "Id,LoadState,ActiveState,Transient,FragmentPath,StateChangeTimestampMonotonic"
        for block in run("systemctl", f"--{scope}", "show", "-p", fields, "--", *units).strip().split("\n\n"):
            unit = dict(line.split("=", 1) for line in block.splitlines())
            path = unit.get("FragmentPath", "")
            real = os.path.realpath(path)
            facts[f"{scope} {unit['Id']}"] = {
                "lasting": unit["Id"].endswith(".service") and unit["LoadState"] == "loaded" and unit["Transient"] == "no",
                "state": unit["ActiveState"],
                "age": time.monotonic() - int(unit["StateChangeTimestampMonotonic"] or 0) / 1e6,
                "definition": f"{real} {os.stat(real).st_mtime_ns if path and os.path.exists(real) else 0}",
            }
    return facts


def overlap(one, other):
    return ANY in (one, other) or one == other


def check(held, declared, learned, facts, first_ephemeral):
    """Returns the miswired addresses, and what is known for the next run."""
    problems, kept = [], {}
    claims = [(ANY, port, owner, None) for port, owner in declared.items()]
    claims += [(host, port, owner, definition) for (host, port), (owner, definition) in learned.items()]
    for host, port, owner, definition in claims:
        here = [who for at, p, who in held if p == port and overlap(at, host)]
        unit = facts.get(owner)
        if not unit or not unit["lasting"]:
            continue
        settled = unit["state"] == "active" and unit["age"] > SETTLED
        if definition and owner not in here and (definition != unit["definition"] or (settled and not here)):
            continue
        if definition:
            kept[host, port] = (owner, unit["definition"])
        # A server someone stopped is not missing its port.
        if here and owner not in here and None not in here and unit["state"] not in ("inactive", "deactivating"):
            problems.append(
                f"port {port} belongs to {owner.split()[1]}, but {' and '.join(sorted({w.split()[1] for w in here}))} answers on it"
            )
    for host, port, owner in held:
        claimed = port in declared or any(p == port and overlap(at, host) for at, p in kept)
        if owner in facts and facts[owner]["lasting"] and port < first_ephemeral and not claimed:
            kept[host, port] = (owner, facts[owner]["definition"])
    return sorted(set(problems)), kept


def main():
    declared = {int(port): owner for port, owner in json.loads(Path(sys.argv[1]).read_text()).items()}
    state = Path(sys.argv[2])
    try:
        learned = {(h, p): (owner, definition) for h, p, owner, definition in json.loads(state.read_text())}
    except (FileNotFoundError, ValueError):
        learned = {}
    held = listeners()
    owners = {who for _, _, who in held if who} | set(declared.values()) | {owner for owner, _ in learned.values()}
    first_ephemeral = int(EPHEMERAL.read_text().split()[0])
    problems, kept = check(held, declared, learned, describe(owners), first_ephemeral)
    rows = json.dumps(sorted([h, p, *value] for (h, p), value in kept.items()), indent=0)
    if not state.exists() or state.read_text() != rows:
        state.parent.mkdir(parents=True, exist_ok=True)
        fresh = state.with_suffix(".new")
        fresh.write_text(rows)
        fresh.replace(state)
    for problem in problems:
        print(f"<3>{problem}", file=sys.stderr)
    sys.exit(bool(problems))


if __name__ == "__main__":
    main()
