"""On the VPS a request must reach the container it was meant for, and what it sends here must reach a server that exists.

Docker answers one name shared by two containers with either of them, Caddy spreads one site shared by two containers
over both, and a port can only be published once. None of these is an error to Docker or Caddy.

usage: vps-wiring.py repo <compose folder> <desktop address>
           checks the stacks in the repo, and prints {"<desktop port they send requests to>": "<files>"}
       vps-wiring.py live [<compose folder> <stack being deployed>...]
           checks the running containers, with these stacks as the repo has them
"""

import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import yaml

VPS = os.environ.get("MANDRAGORA_VPS_SSH", "opc@100.84.78.83")
TEXT = {".yml", ".yaml", ".conf", ".py", ".js", ".mjs", ".sh", ".json", ".example", ".template"}
# Only names, networks, ports and sites: the other settings of a container hold secrets.
SITES = " ".join(f'{{{{index .Config.Labels "{key}"}}}}' for key in ["caddy", *(f"caddy_{n}" for n in range(20))])
INSPECT = (
    '{"owner":"{{index .Config.Labels "com.docker.compose.project"}}/{{index .Config.Labels "com.docker.compose.service"}}",'
    '"name":{{json .Name}},"networks":{{json .NetworkSettings.Networks}},"ports":{{json .HostConfig.PortBindings}},"sites":"'
    + SITES
    + '"}'
)


def listed(value):
    return value.items() if isinstance(value, dict) else [str(item).partition("=")[::2] for item in value or []]


def sites(text):
    return {site for site in re.split(r"[\s,]+", text.replace("<no value>", "")) if "." in site}


def from_repo(folder, stack):
    """What each service of a stack will answer to: {"owner", "names": {network: names}, "ports", "sites"}."""
    file = folder / stack / "docker-compose.yml"
    if not file.exists():
        return []
    text = re.sub(r"\$\{\w+:?-([^}]*)\}", r"\1", file.read_text())
    parsed = yaml.safe_load(text) or {}
    project = parsed.get("name", stack)
    networks = parsed.get("networks") or {}
    found = []
    for service, body in (parsed.get("services") or {}).items():
        joined = body.get("networks") or {"default": None}
        joined = joined if isinstance(joined, dict) else dict.fromkeys(joined)
        names = {}
        for network, options in joined.items():
            declared = networks.get(network) or {}
            real = declared.get("name", network if declared.get("external") else f"{project}_{network}")
            names[real] = {service, body.get("container_name", service), *((options or {}).get("aliases") or [])}
        ports = set()
        for port in body.get("ports") or []:
            published = str(port.get("published", "")) if isinstance(port, dict) else (str(port).split("/")[0].rsplit(":", 2)[-2:-1] or [""])[0]
            ports |= {published} - {""}
        labels = " ".join(str(value) for key, value in listed(body.get("labels")) if re.fullmatch(r"caddy(_\d+)?", key))
        found.append({"owner": f"{project}/{service}", "names": {} if body.get("network_mode") else names, "ports": ports, "sites": sites(labels)})
    return found


def from_vps():
    script = f"docker ps -q | xargs -r docker inspect -f '{INSPECT}'"
    shown = subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", VPS, script], capture_output=True, text=True, timeout=60, check=True
    ).stdout
    found = []
    for line in shown.splitlines():
        row = json.loads(line)
        name = row["name"].lstrip("/")
        found.append(
            {
                "owner": row["owner"] if row["owner"].strip("/") and "<no value>" not in row["owner"] else name,
                "names": {net: {name, *(seen.get("Aliases") or [])} for net, seen in row["networks"].items() if net not in ("none", "host")},
                "ports": {b["HostPort"] for bindings in (row["ports"] or {}).values() for b in bindings or [] if b["HostPort"]},
                "sites": sites(row["sites"]),
            }
        )
    return found


def clashes(services):
    """Every name, port or site that more than one service answers to."""
    owners = defaultdict(set)
    for one in services:
        for port in one["ports"]:
            owners[f"port {port}"].add(one["owner"])
        for site in one["sites"]:
            owners[f"site {site}"].add(one["owner"])
        # A name is looked up on all networks a container has joined at once.
        for other in services:
            for network in one["names"].keys() & other["names"].keys():
                for name in other["names"][network]:
                    owners[f"name {name}", one["owner"]].add(other["owner"])
    found = set()
    for what, who in owners.items():
        if len(who) > 1:
            found.add((what if isinstance(what, str) else what[0], " and ".join(sorted(who))))
    return [f"{what} is claimed by {who}: requests meant for one can reach the other" for what, who in sorted(found)]


def sent_to(address, folder):
    """{port: files} of everything in the stacks that names the desktop with a port."""
    ports = defaultdict(set)
    for file in sorted(folder.rglob("*")):
        inside = file.relative_to(folder)
        if file.suffix not in TEXT or not file.is_file() or {"tests", "fixtures", "node_modules"} & set(inside.parts):
            continue
        for line in file.read_text(errors="replace").splitlines():
            if not re.match(r"\s*(#|//|\*)", line):
                for port in re.findall(rf"(?<![\d.]){re.escape(address)}\}}?:(\d+)", line):
                    ports[int(port)].add(str(inside))
    return ports


def main():
    mode, *rest = sys.argv[1:]
    if mode == "repo":
        folder, address = Path(rest[0]), rest[1]
        stacks = sorted(p.parent.name for p in folder.glob("*/docker-compose.yml") if not (p.parent / "RETIRED.md").exists())
        problems = clashes([service for stack in stacks for service in from_repo(folder, stack)])
        print(json.dumps({port: ", ".join(sorted(files)) for port, files in sorted(sent_to(address, folder).items())}))
    else:
        deploying = {stack: from_repo(Path(rest[0]), stack) for stack in rest[1:]}
        services = [s for s in from_vps() if s["owner"].split("/")[0] not in deploying]
        problems = clashes(services + [s for stack in deploying.values() for s in stack])
    for problem in problems:
        print(f"<3>{problem}" if os.environ.get("INVOCATION_ID") else problem, file=sys.stderr)
    sys.exit(bool(problems))


if __name__ == "__main__":
    main()
