"""Every server's port must be answered by that server, and refused to every other program.

A server that lost its port to another program is down, and whatever talks to its address talks to the other program.
Servers in the config declare their port. The others are learned: a port belongs to the service or container that
listens on it, until that one is redefined, moves away or is removed. A server someone stopped gives its port up; one
that crashed or is restarting keeps it. The kernel says which unit opened each socket, and the port guard
(nix/pkgs/port-guard) refuses the ports given to it here.

usage: port-wiring.py <json: {"<port>": "user|system <unit>"}> <json: {"<port the VPS sends requests to>": "<by what>"}>
                      <state file> <guard's directory> [--boot | --before-restarts]
--boot: only fills the guard with what is known. Asks systemd nothing: the user's session waits for this to finish, and
        asking for it would wait for the session.
--before-restarts: the same while a switch is under way, forgetting the servers it redefined.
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
UNIT = 120  # as in guard.bpf.c
PROGRAM = 16
SYSTEMD = {"user": ["systemctl", *os.environ.get("USER_MANAGER", "").split(), "--user"], "system": ["systemctl"]}


def run(*args):
    return subprocess.run(args, capture_output=True, text=True, check=True).stdout


def address(text):
    host, _, port = text.rpartition(":")
    host = host.partition("%")[0].strip("[]").removeprefix("::ffff:")
    return (ANY if host in ("0.0.0.0", "::", "*", "") else host), int(port)


def overlap(one, other):
    return ANY in (one, other) or one == other


def containers():
    ids = run("docker", "ps", "-aq", "--no-trunc").split()
    fields = "{{.Id}}\t{{.Name}}\t{{.State.Status}}\t{{.State.Error}}\t{{.HostConfig.NetworkMode}} {{json .HostConfig.PortBindings}}\t{{json .NetworkSettings.Ports}}"
    found = {}
    for line in run("docker", "inspect", "-f", fields, *ids).splitlines() if ids else []:
        key, name, status, error, definition, ports = line.split("\t")
        published = [(b["HostIp"], b["HostPort"]) for bindings in (json.loads(ports) or {}).values() for b in bindings or []]
        found[key] = {
            "owner": f"container {name.lstrip('/')}",
            "ports": [address(f"{ip}:{port}") for ip, port in published],
            "lasting": True,
            # A container that was stopped has no error; one that could not get its port has.
            "state": {"running": "active", "restarting": "activating"}.get(status, "failed" if error else "inactive"),
            "age": float("inf"),
            "definition": definition,
        }
    return found


def sockets():
    """(scope, host, port) of every address systemd holds, and the service behind it."""
    found = {}
    for scope, systemctl in SYSTEMD.items():
        for row in json.loads(run(*systemctl, "list-sockets", "--all", "--output=json")):
            if re.search(r":\d+$", row["listen"]) and row.get("activates"):
                found[scope, *address(row["listen"])] = f"{scope} {row['activates']}"
    return found


def listeners():
    """(host, port, owner) of every listening socket, and what is known about the containers among the owners."""
    rows = []
    for line in run("ss", "-ltneH").splitlines():
        cgroup = re.search(r"cgroup:(/\S*)", line)
        units = re.findall(r"[^/]+\.(?:service|scope|socket)(?=/|$)", cgroup[1]) if cgroup else []
        if units:
            scope = "user" if re.search(r"/user@\d+\.service/", cgroup[1]) else "system"
            rows.append((*address(line.split()[3]), scope, units[-1]))
    by_systemd = [r for r in rows if r[3] == "init.scope" or r[3].endswith(".socket")]
    by_docker = [r for r in rows if re.fullmatch(r"docker(\.service|-[0-9a-f]{64}\.scope)", r[3])]
    held_by_systemd = sockets() if by_systemd else {}
    known = containers() if by_docker else {}

    held = []
    for row in rows:
        host, port, scope, unit = row
        owner = f"{scope} {unit}"
        if row in by_systemd:
            owner = held_by_systemd.get((scope, host, port), owner)
        elif unit == "docker.service":
            owner = next((c["owner"] for c in known.values() for h, p in c["ports"] if p == port and overlap(h, host)), owner)
        elif row in by_docker:
            owner = known[unit[7:-6]]["owner"] if unit[7:-6] in known else owner
        held.append((host, port, owner))
    return held, {c["owner"]: c for c in known.values()}


def describe(owners, tolerant):
    """What systemd knows about each unit: is it a lasting service, in which state, for how long, defined where."""
    facts = {}
    fields = "Id,LoadState,ActiveState,Transient,FragmentPath,StateChangeTimestampMonotonic"
    for scope, systemctl in SYSTEMD.items():
        units = sorted({o.split()[1] for o in owners if o.startswith(f"{scope} ")})
        if not units:
            continue
        try:
            shown = run(*systemctl, "show", "-p", fields, "--", *units)
        except subprocess.CalledProcessError:
            if tolerant:
                continue
            raise
        for block in shown.strip().split("\n\n"):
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


def title(owner):
    kind, name = owner.split(" ", 1)
    return owner if kind == "container" else name


def check(held, declared, learned, facts, first_ephemeral):
    """Returns the miswired ports, what is known for the next run, and the ports to refuse to others: (port, owner)."""
    problems, kept, reserved = [], {}, set()
    claims = [(ANY, port, owner, None) for port, owner in declared.items()]
    claims += [(host, port, owner, definition) for (host, port), (owner, definition) in learned.items()]
    for host, port, owner, definition in claims:
        here = [who for at, p, who in held if p == port and overlap(at, host)]
        unit = facts.get(owner)
        if not unit or not unit["lasting"]:
            if definition is None:
                reserved.add((port, owner))
            continue
        settled = unit["state"] == "active" and unit["age"] > SETTLED
        if definition and owner not in here and (definition != unit["definition"] or (settled and not here)):
            continue
        if definition:
            kept[host, port] = (owner, unit["definition"])
        stopped = unit["state"] in ("inactive", "deactivating") and owner not in here
        if stopped:
            continue
        reserved.add((port, owner))
        if owner not in here and here:
            others = " and ".join(sorted({title(who) for who in here}))
            problems.append(f"port {port} belongs to {title(owner)}, but {others} answers on it")
        elif owner not in here and settled:
            problems.append(f"port {port} belongs to {title(owner)}, which is running but does not answer on it")
    for host, port, owner in held:
        claimed = port in declared or any(p == port and overlap(at, host) for at, p in kept)
        if owner in facts and facts[owner]["lasting"] and port < first_ephemeral and not claimed:
            kept[host, port] = (owner, facts[owner]["definition"])
            reserved.add((port, owner))
    return sorted(set(problems)), kept, reserved


def before_restarts(declared, learned, facts):
    kept = {
        at: (owner, definition)
        for at, (owner, definition) in learned.items()
        if owner not in facts or facts[owner]["definition"] == definition
    }
    return kept, set(declared.items()) | {(port, owner) for (_, port), (owner, _) in kept.items()}


def admitted(owner):
    """The unit names the guard lets through: the server, systemd holding the port for it, and a copy started by hand
    as `systemd-run --user --scope --unit=<server>`."""
    kind, name = owner.split(" ", 1)
    if kind == "container":
        return {"docker.service", "docker.socket", "init.scope"}
    stem = name.removesuffix(".service")
    return {f"{stem}.service", f"{stem}.scope", f"{stem}.socket", "init.scope"}


class Guard:
    def __init__(self, folder):
        self.folder = folder

    def rows(self, table):
        dump = json.loads(run("bpftool", "-j", "map", "dump", "pinned", f"{self.folder}/{table}"))
        return {bytes(int(byte, 16) for byte in row["key"]) for row in dump}

    def change(self, commands):
        if commands:
            subprocess.run(["bpftool", "batch", "file", "-"], input="\n".join(commands) + "\n", capture_output=True, text=True, check=True)

    def fill(self, reserved):
        def key(port, name=None):
            text = b"" if name is None else name.encode()[: UNIT - 1].ljust(UNIT, b"\0")
            return port.to_bytes(4, sys.byteorder) + text

        ports = {key(port) for port, _ in reserved}
        claims = {key(port, name) for port, owner in reserved for name in admitted(owner)}
        old_ports, old_claims = self.rows("guarded"), self.rows("claims")
        # A port is refused to all until its claims are in, so they go in first and come out last.
        self.change(
            [self.command("update", "claims", k) for k in claims - old_claims]
            + [self.command("update", "guarded", k) for k in ports - old_ports]
            + [self.command("delete", "guarded", k) for k in old_ports - ports]
            + [self.command("delete", "claims", k) for k in old_claims - claims]
        )

    def command(self, action, table, key):
        value = " value hex 01 00 00 00" if action == "update" else ""
        return f"map {action} pinned {self.folder}/{table} key hex {key.hex(' ')}{value}"

    def refusals(self):
        rows = self.rows("refused")
        self.change([self.command("delete", "refused", row) for row in rows])
        for row in sorted(rows):
            unit, program = (part.split(b"\0")[0].decode(errors="replace") for part in (row[4 : 4 + UNIT], row[4 + UNIT :]))
            yield int.from_bytes(row[:4], sys.byteorder), program, unit


def main():
    boot, switching = "--boot" in sys.argv, "--before-restarts" in sys.argv
    declared = {int(port): owner for port, owner in json.loads(Path(sys.argv[1]).read_text()).items()}
    sent = {int(port): files for port, files in json.loads(Path(sys.argv[2]).read_text()).items()}
    state, guard = Path(sys.argv[3]), Guard(sys.argv[4])
    try:
        learned = {(h, p): (owner, definition) for h, p, owner, definition in json.loads(state.read_text())}
    except (FileNotFoundError, ValueError):
        learned = {}
    problems = []
    if boot or switching:
        facts = describe({owner for owner, _ in learned.values()}, tolerant=True) if switching else {}
        kept, reserved = before_restarts(declared, learned, facts)
    else:
        held, known = listeners()
        owners = {who for _, _, who in held} | set(declared.values()) | {owner for owner, _ in learned.values()}
        if not known and any(o.startswith("container ") for o in owners):
            known = {c["owner"]: c for c in containers().values()}
        facts = {**describe(owners, tolerant=False), **known}
        first_ephemeral = int(EPHEMERAL.read_text().split()[0])
        problems, kept, reserved = check(held, declared, learned, facts, first_ephemeral)
        owned = declared.keys() | {port for _, port in kept}
        problems += [
            f"the VPS sends requests to port {port} ({files}), which belongs to no server here: the next program to take it gets them"
            for port, files in sorted(sent.items())
            if port not in owned
        ]

    rows = json.dumps(sorted([h, p, *value] for (h, p), value in kept.items()), indent=0)
    if not state.exists() or state.read_text() != rows:
        state.parent.mkdir(parents=True, exist_ok=True)
        fresh = state.with_suffix(".new")
        fresh.write_text(rows)
        fresh.replace(state)

    try:
        guard.fill(reserved)
        whose = {port: title(owner) for port, owner in reserved}
        for port, program, unit in guard.refusals():
            print(f"<4>refused port {port} to {program} ({unit}): it belongs to {whose.get(port, 'a server')}", file=sys.stderr)
    except (subprocess.CalledProcessError, FileNotFoundError):
        problems.append("the port guard is not working, so nothing stops a program from taking a server's port: port-guard.service")
    for problem in problems:
        print(f"<3>{problem}", file=sys.stderr)
    sys.exit(bool(problems))


if __name__ == "__main__":
    main()
