#!/usr/bin/env python3
import argparse
import html
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

STATE_DIR = Path.home() / ".local/state/cve-scan"
LATEST = STATE_DIR / "latest.json"
LATEST_SYSTEM = STATE_DIR / "latest.system"
RUNNING_SYSTEM = Path("/run/current-system")

NOISE_FILE = Path(os.environ.get("VULN_NOISE", ""))
LOCAL_NOISE_FILE = Path(
    os.environ.get(
        "VULN_NOISE_LOCAL",
        str(Path.home() / ".local/state/cve-scan/noise.local.json"),
    )
)


def _read_noise(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def load_noise() -> dict:
    noise = _read_noise(NOISE_FILE)
    local = _read_noise(LOCAL_NOISE_FILE)
    for key in (
        "pname_suffixes",
        "version_suffixes",
        "version_contains",
        "pname_version",
        "pname_cve",
    ):
        if key in local:
            merged = noise.get(key, []) + local.get(key, [])
            seen, out = set(), []
            for item in merged:
                marker = tuple(item) if isinstance(item, list) else item
                if marker not in seen:
                    seen.add(marker)
                    out.append(item)
            noise[key] = out
    if "version_regex" in local:
        noise["version_regex"] = local["version_regex"]
    return noise


NOISE = load_noise()
NOISE_PNAME_SUFFIXES = tuple(NOISE.get("pname_suffixes", ()))
NOISE_VERSION_SUFFIXES = tuple(NOISE.get("version_suffixes", ()))
NOISE_VERSION_REGEX = re.compile(NOISE["version_regex"]) if NOISE.get("version_regex") else None
NOISE_VERSION_CONTAINS = tuple(NOISE.get("version_contains", ()))
NOISE_PNAME_VERSION = {tuple(p) for p in NOISE.get("pname_version", ())}
NOISE_EXACT = {tuple(p) for p in NOISE.get("pname_cve", ())}

SEVERITIES = [
    ("CRITICAL", 9.0, float("inf"), "", "color1"),
    ("HIGH",     7.0, 9.0,          "", "color3"),
    ("MEDIUM",   4.0, 7.0,          "", "color3"),
    ("LOW",      0.1, 4.0,          "", "color4"),
    ("UNKNOWN",  -1,  0.1,          "", "color8"),
]


def max_score(entry: dict) -> float:
    scores = entry.get("cvssv3_basescore", {}) or {}
    return max(scores.values()) if scores else 0.0


def is_noise(entry: dict) -> bool:
    pname = entry.get("pname", "") or ""
    version = entry.get("version", "") or ""
    if any(pname.endswith(s) for s in NOISE_PNAME_SUFFIXES):
        return True
    if any(version.endswith(s) for s in NOISE_VERSION_SUFFIXES):
        return True
    if NOISE_VERSION_REGEX and NOISE_VERSION_REGEX.search(version):
        return True
    if any(tok in version for tok in NOISE_VERSION_CONTAINS):
        return True
    if (pname, version) in NOISE_PNAME_VERSION:
        return True
    cves = entry.get("affected_by", []) or []
    if cves and all((pname, cve) in NOISE_EXACT for cve in cves):
        return True
    return False


def severity_of(score: float) -> str:
    for label, lo, hi, *_ in SEVERITIES:
        if lo <= score < hi:
            return label
    return "UNKNOWN"


def load_report():
    if not LATEST.exists():
        return None, None
    try:
        data = json.loads(LATEST.read_text())
    except (OSError, json.JSONDecodeError):
        return None, None
    try:
        mtime = LATEST.stat().st_mtime
    except OSError:
        mtime = None
    return data, mtime


def bucketize(data, include_noise=False):
    buckets = {label: [] for label, *_ in SEVERITIES}
    suppressed = 0
    for entry in data:
        if is_noise(entry):
            suppressed += 1
            if not include_noise:
                continue
        scores = entry.get("cvssv3_basescore", {}) or {}
        descs = entry.get("description", {}) or {}
        if not scores:
            buckets["UNKNOWN"].append((entry, None, 0.0, ""))
            continue
        for cve, score in scores.items():
            buckets[severity_of(score)].append(
                (entry, cve, score, descs.get(cve, ""))
            )
    for label in buckets:
        buckets[label].sort(key=lambda row: -row[2])
    return buckets, suppressed


def _is_stale() -> bool:
    """True when the report was not scanned against the running system closure."""
    try:
        recorded = LATEST_SYSTEM.read_text().strip()
        return recorded != str(RUNNING_SYSTEM.resolve())
    except (OSError, RuntimeError):
        return True


def cmd_waybar(_args) -> int:
    data, mtime = load_report()
    icon = '<span font_family="Font Awesome 7 Free Solid"></span>'
    if data is None or _is_stale():
        payload = {
            "text": f"… {icon}",
            "tooltip": "CVE scan\nscanning the running system — no current report yet",
            "class": "stale",
            "alt": "stale",
        }
        print(json.dumps(payload), flush=True)
        return 0

    buckets, suppressed = bucketize(data)

    def sev_pkgs(*labels):
        s = set()
        for lb in labels:
            for entry, *_ in buckets[lb]:
                s.add((entry.get("pname"), entry.get("version")))
        return s

    crit_pkgs = sev_pkgs("CRITICAL")
    crit = len(crit_pkgs)
    high = len(sev_pkgs("HIGH") - crit_pkgs)
    med = len(sev_pkgs("MEDIUM"))
    low = len(sev_pkgs("LOW"))
    unk = len(sev_pkgs("UNKNOWN"))
    total = len(sev_pkgs("CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"))

    badge = crit if crit else high
    if crit:
        cls = "critical"
    elif high:
        cls = "high"
    else:
        cls = "clean"
    text = f"{badge} {icon}" if badge else icon

    age = ""
    if mtime is not None:
        try:
            age = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M")
        except (OverflowError, OSError, ValueError):
            age = ""

    tip_lines = [f"<b>CVE scan</b> — {age}" if age else "<b>CVE scan</b>"]
    tip_lines.append("<i>distinct packages by top severity</i>")
    tip_lines.append("")
    tip_lines.append(f"CRITICAL ≥9.0  {crit}")
    tip_lines.append(f"HIGH     7–9   {high}")
    tip_lines.append(f"MEDIUM   4–7   {med}")
    tip_lines.append(f"LOW      &lt;4    {low}")
    if unk:
        tip_lines.append(f"UNKNOWN  -     {unk}")
    tip_lines.append("")
    tip_lines.append(f"<i>{total} pkgs flagged · {suppressed} suppressed</i>")
    tip_lines.append("<i>vulnix over-reports nixpkgs backports</i>")
    tip_lines.append("<i>click — browse · right — rescan</i>")

    payload = {
        "text": text,
        "tooltip": "\n".join(tip_lines),
        "class": cls,
        "alt": cls,
    }
    print(json.dumps(payload), flush=True)
    return 0


def trigger_rescan() -> None:
    subprocess.Popen(
        ["systemctl", "--user", "start", "cve-scan.service"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def rofi_pick(rows, *, include_noise: bool):
    if not rows:
        rows = [(None, "no vulnerabilities — enter to close", "CLEAN", 0.0, {}, None)]
    lines = []
    for idx, (_url, label, sev, _score, _entry, _cve) in enumerate(rows):
        glyph = next((g for s, _, _, g, _ in SEVERITIES if s == sev), "")
        lines.append(f"{glyph}  {label}\x00info\x1f{idx}")
    theme = Path.home() / ".config/rofi/themes/menu.rasi"
    mesg = (
        "<b>Enter</b> open NVD · <b>Alt+r</b> rescan · "
        f"<b>Alt+n</b> {'hide' if include_noise else 'show'} suppressed"
    )
    proc = subprocess.run(
        [
            "rofi",
            "-dmenu",
            "-i",
            "-p",
            "cve",
            "-theme",
            str(theme),
            "-theme-str",
            "window { width: 60%; } listview { lines: 18; }",
            "-format",
            "i:s",
            "-kb-custom-1",
            "Alt+r",
            "-kb-custom-2",
            "Alt+n",
            "-markup-rows",
            "-mesg",
            mesg,
        ],
        input="\n".join(lines),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 10:
        return "__rescan__", None
    if proc.returncode == 11:
        return "__toggle_noise__", None
    if proc.returncode != 0:
        return None, None
    out = proc.stdout.strip()
    if not out:
        return None, None
    idx_str, _, _ = out.partition(":")
    try:
        idx = int(idx_str)
    except ValueError:
        return None, None
    if idx < 0 or idx >= len(rows):
        return None, None
    return "__open__", rows[idx]


def build_rows(buckets):
    rows = []
    for label, *_ in SEVERITIES:
        entries = buckets.get(label, [])
        for entry, cve, score, desc in entries:
            pname = entry.get("pname", "?")
            version = entry.get("version", "")
            score_str = f"{score:0.1f}" if score else "  -"
            desc_short = (desc or "").strip().splitlines()[0] if desc else ""
            if len(desc_short) > 110:
                desc_short = desc_short[:107] + "..."
            cve_str = cve or "(no CVE id)"
            label_text = (
                f"<b>{label:<8}</b> {score_str}  "
                f"<b>{html.escape(pname)}</b> {html.escape(version)}  "
                f"<i>{html.escape(cve_str)}</i>"
            )
            if desc_short:
                label_text += f"  — {html.escape(desc_short)}"
            url = (
                f"https://nvd.nist.gov/vuln/detail/{cve}" if cve else None
            )
            rows.append((url, label_text, label, score, entry, cve))
    return rows


def rofi_choose(prompt, options):
    theme = Path.home() / ".config/rofi/themes/menu.rasi"
    proc = subprocess.run(
        [
            "rofi", "-dmenu", "-i", "-p", prompt,
            "-theme", str(theme),
            "-theme-str", "window { width: 34%; } listview { lines: 5; }",
            "-no-custom",
        ],
        input="\n".join(options),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() or None


def confirm_fix() -> bool:
    return (
        rofi_choose("update the whole system?", ["No, cancel", "Yes, update now"])
        == "Yes, update now"
    )


def confirm_suppress() -> bool:
    return (
        rofi_choose("hide this finding?", ["No, cancel", "Yes, suppress"])
        == "Yes, suppress"
    )


def tmux(*args):
    env = {key: value for key, value in os.environ.items() if key != "TMUX"}
    env.setdefault("TMUX_TMPDIR", os.environ.get("XDG_RUNTIME_DIR", "/tmp"))
    try:
        result = subprocess.run(["tmux", *args], capture_output=True, text=True, timeout=5, env=env)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout if result.returncode == 0 else None


def _ppid(pid):
    try:
        status = Path(f"/proc/{pid}/status").read_text()
    except OSError:
        return 0
    return next((int(line.split()[1]) for line in status.splitlines() if line.startswith("PPid:")), 0)


def _focus_window_of(pid):
    result = subprocess.run(["hyprctl", "clients", "-j"], capture_output=True, text=True, timeout=5)
    try:
        windows = {c["pid"]: c["address"] for c in json.loads(result.stdout)}
    except (OSError, json.JSONDecodeError, ValueError):
        windows = {}
    while pid > 1:
        if pid in windows:
            subprocess.run(["hyprctl", "dispatch", f'hl.dsp.focus({{ window = "address:{windows[pid]}" }})'], check=False)
            return True
        pid = _ppid(pid)
    return False


def open_in_tmux(name, cwd, cmd):
    clients = [line.split() for line in (tmux("list-clients", "-F", "#{client_activity} #{client_pid} #{client_session}") or "").splitlines()]
    clients = [c for c in clients if len(c) == 3]
    if clients:
        _, pid, session = max(clients, key=lambda c: int(c[0]))
    else:
        pid, session = None, next(iter((tmux("list-sessions", "-F", "#{session_name}") or "").split()), None)
    if session is None:
        if tmux("new-session", "-d", "-s", name, "-c", cwd, *cmd) is None:
            subprocess.run(["notify-send", "-a", "security-menu", "CVE fix", "tmux is not reachable"], check=False)
            return
        subprocess.run(["notify-send", "-a", "security-menu", "CVE fix", f"no tmux session; attach with: tmux attach -t {name}"], check=False)
        return
    if tmux("new-window", "-t", f"{session}:", "-n", name, "-c", cwd, *cmd) is None:
        subprocess.run(["notify-send", "-a", "security-menu", "CVE fix", "tmux refused a new window"], check=False)
        return
    if pid is None or not _focus_window_of(int(pid)):
        subprocess.run(["notify-send", "-a", "security-menu", "CVE fix", f"opened {name} in tmux"], check=False)


def do_fix() -> int:
    open_in_tmux(
        "cve-fix",
        str(Path.home()),
        ["sh", "-c", 'mandragora-update --auto; rc=$?; echo; echo "mandragora-update exited with $rc"; exec "${SHELL:-sh}"'],
    )
    return 0


def do_suppress(pname, version, cve) -> None:
    key = "pname_cve" if cve else "pname_version"
    entry = [pname, cve] if cve else [pname, version]
    LOCAL_NOISE_FILE.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = (
            json.loads(LOCAL_NOISE_FILE.read_text())
            if LOCAL_NOISE_FILE.exists()
            else {}
        )
    except (OSError, json.JSONDecodeError):
        data = {}
    items = [x for x in data.get(key, []) if isinstance(x, list)]
    if tuple(entry) not in {tuple(x) for x in items}:
        items.append(entry)
        data[key] = items
        tmp = LOCAL_NOISE_FILE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2) + "\n")
        tmp.replace(LOCAL_NOISE_FILE)
    label = f"{pname} {cve or version}"
    subprocess.run(
        ["notify-send", "-a", "security-menu", "CVE suppress", f"Hidden {label}"],
        check=False,
    )
    subprocess.run(["pkill", "-RTMIN+13", "-x", "waybar"], check=False)


def cmd_fix(_args) -> int:
    return do_fix()


def cmd_suppress(args) -> int:
    do_suppress(args.pname, args.version, args.cve)
    return 0


def cmd_pick(args) -> int:
    include_noise = bool(args.show_suppressed)
    while True:
        data, _ = load_report()
        if data is None:
            subprocess.run(
                [
                    "notify-send",
                    "-a",
                    "security-menu",
                    "CVE scan",
                    "No report yet — running scan now (up to 5 min)…",
                ],
                check=False,
            )
            trigger_rescan()
            return 0
        buckets, _suppressed = bucketize(data, include_noise=include_noise)
        rows = build_rows(buckets)
        action, picked = rofi_pick(rows, include_noise=include_noise)
        if action is None:
            return 0
        if action == "__rescan__":
            trigger_rescan()
            subprocess.run(
                [
                    "notify-send",
                    "-a",
                    "security-menu",
                    "CVE scan",
                    "Rescan started — refresh in a few minutes.",
                ],
                check=False,
            )
            return 0
        if action == "__toggle_noise__":
            include_noise = not include_noise
            continue
        if action == "__open__" and picked:
            url, _label, _sev, _score, entry, cve = picked
            pname = entry.get("pname", "?")
            version = entry.get("version", "")
            choice = rofi_choose(
                "cve action",
                ["Open NVD", "Fix (system update)", "Suppress this finding"],
            )
            if choice == "Open NVD" and url:
                subprocess.Popen(
                    ["xdg-open", url],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
            elif choice == "Fix (system update)" and confirm_fix():
                do_fix()
            elif choice == "Suppress this finding" and confirm_suppress():
                do_suppress(pname, version, cve)
        return 0


def cmd_json(args) -> int:
    data, mtime = load_report()
    running = subprocess.run(
        ["systemctl", "--user", "is-active", "--quiet", "cve-scan.service"],
        check=False,
    ).returncode == 0
    if data is None:
        print(json.dumps({"report": False, "running": running}))
        return 0
    buckets, suppressed = bucketize(data, include_noise=bool(args.show_suppressed))
    counts = {}
    for label in buckets:
        counts[label.lower()] = len({(e.get("pname"), e.get("version")) for e, *_ in buckets[label]})
    items = []
    for label, *_ in SEVERITIES:
        for entry, cve, score, desc in buckets[label]:
            items.append({
                "severity": label.lower(),
                "score": round(score, 1) if score else None,
                "pname": entry.get("pname", "?"),
                "version": entry.get("version", ""),
                "cve": cve,
                "desc": ((desc or "").strip().splitlines() or [""])[0][:220],
                "url": f"https://nvd.nist.gov/vuln/detail/{cve}" if cve else None,
                "derivation": entry.get("derivation"),
            })
    print(json.dumps({
        "report": True,
        "running": running,
        "scanned": datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M") if mtime else None,
        "counts": counts,
        "suppressed": suppressed,
        "items": items,
    }))
    return 0


def cmd_rescan(_args) -> int:
    trigger_rescan()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="security-menu")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_waybar = sub.add_parser("waybar", help="emit waybar JSON")
    p_waybar.set_defaults(func=cmd_waybar)
    p_pick = sub.add_parser("pick", help="open rofi vulnerability picker")
    p_pick.add_argument(
        "--show-suppressed",
        action="store_true",
        help="include name-collision false positives",
    )
    p_pick.set_defaults(func=cmd_pick)
    p_json = sub.add_parser("json", help="emit popup data as JSON")
    p_json.add_argument("--show-suppressed", action="store_true")
    p_json.set_defaults(func=cmd_json)
    p_rescan = sub.add_parser("rescan", help="trigger cve-scan.service")
    p_rescan.set_defaults(func=cmd_rescan)
    p_fix = sub.add_parser("fix", help="start the global CVE fix (system update)")
    p_fix.set_defaults(func=cmd_fix)
    p_suppress = sub.add_parser("suppress", help="hide a false-positive finding")
    p_suppress.add_argument("--pname", required=True, help="package name")
    p_suppress.add_argument("--version", default="", help="package version")
    p_suppress.add_argument("--cve", default=None, help="CVE id (narrow); omit for version-wide")
    p_suppress.set_defaults(func=cmd_suppress)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
