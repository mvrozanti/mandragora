import re
import sys
from pathlib import Path

LABEL = re.compile(r'^\s*(?:- )?"?(caddy(?:_\d+)?)((?:\.[^:=\s]+)?)\s*[:=]\s*"?(.*?)"?\s*$')
SITE = re.compile(r"https://(?:\$\{\w+:-)?([a-z0-9-]+)\.(?:\$\{MVR_AC(?::-mvr\.ac)?\}|mvr\.ac)")


def gated(compose: str) -> set[str]:
    sites, asking = {}, set()
    for line in compose.splitlines():
        found = LABEL.match(line)
        if not found:
            continue
        label, directive, value = found.groups()
        if not directive:
            sites[label] = set(SITE.findall(value))
        elif re.search(r"(?:^\.|[._])forward_auth$", directive):
            asking.add(label)
    return {f"{name}.mvr.ac" for label in asking for name in sites.get(label, ())}


def allowed(configuration: str) -> set[str]:
    rules = configuration.split("access_control:", 1)[1].split("\n\n", 1)[0]
    hosts = set()
    for rule in rules.split("- domain:")[1:]:
        if re.search(r"policy: '(one|two)_factor'", rule):
            hosts |= set(re.findall(r"'([a-z0-9-]+\.mvr\.ac)'", rule))
    return hosts


root = Path(sys.argv[1])
rules = allowed((root / "authelia/config/configuration.yml").read_text())
asking = {host: path.parent.name for path in sorted(root.glob("*/docker-compose.yml")) for host in gated(path.read_text())}
if len(asking) < 10 or len(rules) < 10:
    sys.exit(f"read only {len(asking)} gated sites and {len(rules)} rules: this check no longer understands the files")
missing = sorted(set(asking) - rules)
for host in missing:
    print(f"{host} (stack {asking[host]}) has no rule in compose/authelia/config/configuration.yml")
if missing:
    sys.exit(1)
print(f"all {len(asking)} sites behind a login have an Authelia rule")
