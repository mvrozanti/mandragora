#!/usr/bin/env python3
"""disk-keeper: know why every big thing on disk exists, and say when one balloons.

The ledger (private, never in the repo or the vault) records, per path, what it
is, why it is kept and how big it is expected to be. `scan` measures it, warns
when an entry outgrows its expected size or grows fast, and names big folders
nothing in the ledger explains. `unused` lists what has gone untouched for 90+
days. Nothing here deletes anything.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HOME = Path.home()
DATA = Path(os.environ.get("XDG_DATA_HOME", HOME / ".local/share")) / "disk-keeper"
STATE_DIR = Path(os.environ.get("XDG_STATE_HOME", HOME / ".local/state")) / "disk-keeper"
LEDGER = Path(os.environ.get("DISK_KEEPER_LEDGER", DATA / "ledger.json"))
STATE = STATE_DIR / "state.json"
SNAPSHOTS = STATE_DIR / "snapshots.jsonl"
REPORT = STATE_DIR / "report.txt"
ROOTS = [Path(p).expanduser() for p in os.environ.get("DISK_KEEPER_ROOTS", "~:~/Games").split(":")]
DEPTH = int(os.environ.get("DISK_KEEPER_DEPTH", "5"))
NOTIFY = os.environ.get("MANDRAGORA_NOTIFY_BIN", "mandragora-notify")
STEAM_LIBRARIES = [HOME / "Games/SteamLibrary/steamapps", HOME / ".local/share/Steam/steamapps"]

GB = 1e9
BIG = float(os.environ.get("DISK_KEEPER_BIG_GB", "5")) * GB  # a folder this size must be explained by the ledger
FAST_GROWTH = float(os.environ.get("DISK_KEEPER_GROWTH_GB", "20")) * GB  # growth worth a notification
FREE_DROP = 20 * GB     # free-space drop that triggers a scan from `check`
REGROW = 1.10           # re-notify an over-size entry only after 10% more growth
UNUSED_DAYS = 90


def gb(n):
    return f"{n / GB:.0f} GB" if n >= 10 * GB else f"{n / GB:.1f} GB"


def show(p):
    s = str(p)
    return "~" + s[len(str(HOME)):] if s.startswith(str(HOME)) else s


def load_json(path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return default


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(path)


def ledger():
    entries = load_json(LEDGER, [])
    for e in entries:
        e["_path"] = Path(e["path"]).expanduser()
    return entries


def notify(text):
    env = dict(os.environ, MANDRAGORA_NOTIFY_SOURCE="disk", MANDRAGORA_NOTIFY_TITLE="Disk")
    try:
        subprocess.run([NOTIFY, text], env=env, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired):
        print(f"could not notify: {text}", file=sys.stderr)


def du_tree(root, depth):
    """Bytes per directory under root, down to depth, staying on root's filesystem."""
    out = subprocess.run(["du", "-xB1", f"-d{depth}", str(root)],
                         capture_output=True, text=True).stdout
    sizes = {}
    for line in out.splitlines():
        size, _, path = line.partition("\t")
        if size.isdigit():
            sizes[Path(path)] = int(size)
    return sizes


def du_one(path):
    out = subprocess.run(["du", "-sxB1", str(path)], capture_output=True, text=True).stdout
    first = out.split("\t", 1)[0]
    return int(first) if first.isdigit() else None


def nix_store_bytes():
    out = subprocess.run(["nix", "path-info", "--all", "-s"], capture_output=True, text=True).stdout
    return sum(int(f[1]) for f in (line.split() for line in out.splitlines()) if len(f) == 2 and f[1].isdigit())


def free_bytes():
    return shutil.disk_usage(HOME).free


def inside(child, parent):
    return child == parent or parent in child.parents


def measure():
    """Sizes of every ledger entry, plus the untracked big folders."""
    entries = ledger()
    tree = {}
    for root in ROOTS:
        if root.is_dir():
            tree.update(du_tree(root, DEPTH))
    sizes = {}
    for e in entries:
        p = e["_path"]
        if str(p) == "/nix/store":
            sizes[e["path"]] = nix_store_bytes()
        elif p in tree:
            sizes[e["path"]] = tree[p]
        elif p.exists():
            sizes[e["path"]] = du_one(p)
    tracked = [e["_path"] for e in entries]

    def untracked_bytes(d):
        if any(inside(d, t) for t in tracked):
            return 0
        top = [t for t in tracked if inside(t, d) and not any(o != t and inside(t, o) for o in tracked)]
        return tree[d] - sum(sizes.get(next(e["path"] for e in entries if e["_path"] == t)) or 0 for t in top)

    big = {d: untracked_bytes(d) for d, n in tree.items() if n >= BIG}
    big = {d: n for d, n in big.items() if n >= BIG}
    leaves = {d: n for d, n in big.items()
              if not any(o != d and inside(o, d) for o in big) and d not in ROOTS}
    return entries, sizes, leaves


def last_touched(e):
    rule = e.get("used") or ""
    if rule.startswith("steam:"):
        appid = rule.split(":", 1)[1]
        for lib in STEAM_LIBRARIES:
            m = lib / f"appmanifest_{appid}.acf"
            if m.exists():
                found = re.search(r'"LastPlayed"\s+"(\d+)"', m.read_text(errors="replace"))
                return int(found.group(1)) if found and found.group(1) != "0" else 0
        return None
    p = e["_path"]
    if not p.exists():
        return None
    out = subprocess.run(["find", str(p), "-xdev", "-type", "f", "-printf", "%A@ %T@\n"],
                         capture_output=True, text=True).stdout
    newest = 0.0
    for line in out.splitlines():
        for v in line.split():
            try:
                newest = max(newest, float(v))
            except ValueError:
                pass
    return int(newest)


def cmd_scan(args):
    state = load_json(STATE, {})
    entries, sizes, leaves = measure()
    now = int(time.time())
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with SNAPSHOTS.open("a") as f:
        f.write(json.dumps({"t": now, "free": free_bytes(), "sizes": sizes,
                            "untracked": {str(d): n for d, n in leaves.items()}}) + "\n")
    prev = state.get("sizes", {})
    warned = state.get("warned", {})
    seen_untracked = state.get("untracked", {})
    messages = []
    for e in entries:
        size = sizes.get(e["path"])
        if size is None:
            continue
        name = e.get("what") or show(e["_path"])
        expected = e.get("expected_gb")
        if expected and size > expected * GB:
            if size >= warned.get(e["path"], 0) * REGROW:
                messages.append(f"{name} is {gb(size)}, over its expected {expected} GB ({show(e['_path'])}).")
                warned[e["path"]] = size
        elif e["path"] in warned:
            del warned[e["path"]]
        if e["path"] in prev and size - prev[e["path"]] >= FAST_GROWTH:
            messages.append(f"{name} grew {gb(size - prev[e['path']])} since the last scan, now {gb(size)}.")
    for d, n in leaves.items():
        if str(d) not in seen_untracked:
            messages.append(f"{gb(n)} in {show(d)} that the disk ledger doesn't explain. Tell an agent what it is.")
            seen_untracked[str(d)] = n
    seen_untracked = {k: v for k, v in seen_untracked.items() if Path(k) in leaves}
    state.update(sizes=sizes, warned=warned, untracked=seen_untracked, scanned=now, free=free_bytes())
    save_json(STATE, state)
    write_report(entries, sizes, leaves, state)
    if messages and not args.quiet:
        notify("\n".join(messages[:6]) + (f"\n… and {len(messages) - 6} more" if len(messages) > 6 else ""))
    for m in messages:
        print(m)
    return 0


def cmd_check(args):
    state = load_json(STATE, {})
    last = state.get("free")
    if last is None or last - free_bytes() >= FREE_DROP or time.time() - state.get("scanned", 0) > 86400:
        return cmd_scan(args)
    return 0


def cmd_unused(args):
    entries = ledger()
    state = load_json(STATE, {})
    sizes = state.get("sizes", {})
    now = time.time()
    rows = []
    touched = state.get("touched", {})
    for e in entries:
        t = last_touched(e)
        if t is None:
            continue
        touched[e["path"]] = t
        days = (now - t) / 86400 if t else None
        if days is None or days >= UNUSED_DAYS:
            rows.append((sizes.get(e["path"]) or 0, e, days))
    state["touched"] = touched
    save_json(STATE, state)
    rows.sort(key=lambda r: -r[0])
    if not rows:
        print("nothing unused for 90+ days")
        return 0
    total = sum(r[0] for r in rows)
    lines = [f"{e.get('what') or show(e['_path'])} {gb(n)} ({'never used' if d is None else f'{d:.0f} days'})"
             for n, e, d in rows]
    for line in lines:
        print(line)
    if not args.quiet:
        notify(f"Unused 90+ days, {gb(total)} in all:\n" + "\n".join(lines[:8]))
    return 0


def write_report(entries, sizes, leaves, state):
    lines = [f"disk-keeper report {time.strftime('%F %H:%M')}, {gb(free_bytes())} free", ""]
    touched = state.get("touched", {})
    for e in sorted(entries, key=lambda e: -(sizes.get(e["path"]) or 0)):
        size = sizes.get(e["path"])
        exp = e.get("expected_gb")
        t = touched.get(e["path"])
        flags = []
        if size is not None and exp and size > exp * GB:
            flags.append("OVER")
        if not e.get("why"):
            flags.append("WHY?")
        if t is not None and (t == 0 or time.time() - t > UNUSED_DAYS * 86400):
            flags.append("UNUSED")
        lines.append(f"{gb(size) if size is not None else 'missing':>9}  exp {str(exp or '?'):>4} GB  "
                     f"{' '.join(flags):<12} {show(e['_path'])}: {e.get('what') or '?'}; why: {e.get('why') or '?'}")
    if leaves:
        lines += ["", "Not explained by the ledger:"]
        lines += [f"{gb(n):>9}  {show(d)}" for d, n in sorted(leaves.items(), key=lambda kv: -kv[1])]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n")


def cmd_report(args):
    if args.fresh or not REPORT.exists():
        entries, sizes, leaves = measure()
        write_report(entries, sizes, leaves, load_json(STATE, {}))
    sys.stdout.write(REPORT.read_text())
    return 0


def cmd_set(args):
    path = str(Path(args.path).expanduser().resolve())
    path = "~" + path[len(str(HOME)):] if path.startswith(str(HOME)) else path
    entries = load_json(LEDGER, [])
    entry = next((e for e in entries if e["path"] == path), None)
    if entry is None:
        entry = {"path": path}
        entries.append(entry)
    for key in ("what", "why", "used"):
        if getattr(args, key) is not None:
            entry[key] = getattr(args, key)
    if args.expected_gb is not None:
        entry["expected_gb"] = args.expected_gb
    entries.sort(key=lambda e: e["path"])
    save_json(LEDGER, entries)
    print(json.dumps(entry, ensure_ascii=False))
    return 0


def cmd_forget(args):
    entries = load_json(LEDGER, [])
    path = str(Path(args.path).expanduser())
    path = "~" + path[len(str(HOME)):] if path.startswith(str(HOME)) else path
    kept = [e for e in entries if e["path"] != path]
    save_json(LEDGER, kept)
    print("forgotten" if len(kept) < len(entries) else "not in the ledger")
    return 0


def main():
    ap = argparse.ArgumentParser(prog="disk-keeper", description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("scan", "check", "unused"):
        p = sub.add_parser(name)
        p.add_argument("--quiet", action="store_true", help="print only, no notification")
    p = sub.add_parser("report")
    p.add_argument("--fresh", action="store_true", help="measure now instead of using the last scan")
    p = sub.add_parser("set", help="add or update a ledger entry")
    p.add_argument("path")
    p.add_argument("--what")
    p.add_argument("--why")
    p.add_argument("--expected-gb", type=float)
    p.add_argument("--used", help="how to tell last use, e.g. steam:<appid>; default: newest file access")
    p = sub.add_parser("forget", help="remove a ledger entry")
    p.add_argument("path")
    args = ap.parse_args()
    return {"scan": cmd_scan, "check": cmd_check, "unused": cmd_unused, "report": cmd_report,
            "set": cmd_set, "forget": cmd_forget}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
