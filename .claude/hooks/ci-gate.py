#!/usr/bin/env python3
"""Refuse to let a Claude Code turn end while CI for a commit it pushed is not green.

PostToolUse(Bash): after a successful `git push` / `mandragora-switch`, record
each repo the command touched whose HEAD is now on origin and which has GitHub
workflows. Stop: ask GitHub for the runs of every recorded commit; while any is
queued, running or red, block the stop and say which run to watch or fix.

Fails open: no gh, no network, no GitHub remote, or a commit with no runs after
the grace period never blocks.
"""
import json
import os
import re
import shlex
import subprocess
import sys
import time

STATE_DIR = os.path.join(
    os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"),
    "claude-ci-gate",
)
PUSH = re.compile(r"\bgit\b[^|;&\n]*\bpush\b|\bmandragora-switch\b")
SWITCH_REPO = "/etc/nixos/mandragora"
GITHUB = re.compile(r"github\.com[:/]([^/\s]+/[^/\s]+?)(?:\.git)?/?$")
# A push takes a few seconds to show up as runs; until then "no runs" means "not yet".
GRACE_SECONDS = 120
PENDING = {"queued", "in_progress", "waiting", "requested", "pending"}
RED = {"failure", "cancelled", "timed_out", "startup_failure", "action_required"}
# Past this many blocks on an unchanged red verdict, let the turn end: the agent
# has been told, and a red it cannot fix (runner capacity) must not trap it.
RED_BLOCK_CAP = 3


def git(repo, *args):
    try:
        out = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def state_path(session):
    return os.path.join(STATE_DIR, re.sub(r"[^\w.-]", "_", session or "unknown") + ".json")


def load(session):
    try:
        with open(state_path(session)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(session, entries):
    path = state_path(session)
    if not entries:
        try:
            os.unlink(path)
        except OSError:
            pass
        return
    os.makedirs(STATE_DIR, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(entries, f, indent=1)
    os.replace(tmp, path)


def candidate_dirs(command, cwd):
    dirs = [cwd] if cwd else []
    try:
        words = shlex.split(command, comments=False)
    except ValueError:
        words = command.split()
    for i, w in enumerate(words[:-1]):
        if w == "-C" or w == "cd":
            dirs.append(words[i + 1])
    if "mandragora-switch" in command:
        dirs.append(SWITCH_REPO)
    out = []
    for d in dirs:
        d = os.path.expanduser(d)
        if not os.path.isabs(d) and cwd:
            d = os.path.join(cwd, d)
        if os.path.isdir(d) and d not in out:
            out.append(d)
    return out


def record(payload):
    command = (payload.get("tool_input") or {}).get("command") or ""
    if not PUSH.search(command):
        return
    session = payload.get("session_id")
    entries = load(session)
    changed = False
    for d in candidate_dirs(command, payload.get("cwd")):
        top = git(d, "rev-parse", "--show-toplevel")
        if not top:
            continue
        url = git(top, "remote", "get-url", "origin") or ""
        m = GITHUB.search(url)
        sha = git(top, "rev-parse", "HEAD")
        if not m or not sha:
            continue
        if not git(top, "ls-tree", "-d", "HEAD", ".github/workflows"):
            continue
        if not git(top, "for-each-ref", "--contains", sha, "refs/remotes/origin"):
            continue
        branch = git(top, "rev-parse", "--abbrev-ref", "HEAD") or "HEAD"
        key = f"{m.group(1)}#{branch}"
        if entries.get(key, {}).get("sha") != sha:
            entries[key] = {"slug": m.group(1), "branch": branch, "sha": sha, "repo": top, "at": time.time(), "blocks": 0}
            changed = True
    if changed:
        save(session, entries)


def runs_for(slug, sha):
    try:
        out = subprocess.run(
            ["gh", "api", f"repos/{slug}/actions/runs?head_sha={sha}&per_page=100",
             "-q", "[.workflow_runs[] | {id, workflow_id, name, status, conclusion, html_url}]"],
            capture_output=True, text=True, timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode != 0:
        return None
    try:
        runs = json.loads(out.stdout or "[]")
    except ValueError:
        return None
    latest = {}
    for r in runs:
        if r["workflow_id"] not in latest or r["id"] > latest[r["workflow_id"]]["id"]:
            latest[r["workflow_id"]] = r
    return list(latest.values())


def gate(payload):
    session = payload.get("session_id")
    entries = load(session)
    if not entries:
        return
    pending, red = [], []
    for key in list(entries):
        e = entries[key]
        runs = runs_for(e["slug"], e["sha"])
        if runs is None:
            continue
        where = f"{e['slug']}@{e['sha'][:8]} ({e['branch']})"
        if not runs:
            if time.time() - e["at"] < GRACE_SECONDS:
                pending.append((e, where, "no runs registered yet", None))
            else:
                del entries[key]
            continue
        p = [r for r in runs if r["status"] in PENDING]
        f = [r for r in runs if r["status"] == "completed" and r["conclusion"] in RED]
        if p:
            for r in p:
                pending.append((e, where, f"{r['name']}: {r['status']}", r))
        elif f:
            verdict = sorted(f"{r['id']}:{r['conclusion']}" for r in f)
            if e.get("verdict") == verdict and e.get("blocks", 0) >= RED_BLOCK_CAP:
                del entries[key]
                continue
            if e.get("verdict") != verdict:
                e["verdict"], e["blocks"] = verdict, 0
            for r in f:
                red.append((e, where, f"{r['name']}: {r['conclusion']}", r))
        else:
            del entries[key]
    if not pending and not red:
        save(session, entries)
        return
    for e, *_ in pending + red:
        e["blocks"] = e.get("blocks", 0) + 1
    save(session, entries)
    lines = ["CI gate: a commit you pushed this session does not have green remote CI yet."]
    for e, where, what, r in red:
        lines.append(f"- RED {where} {what} {r['html_url']}")
        lines.append(f"  inspect: gh run view {r['id']} -R {e['slug']} --log-failed")
    for e, where, what, r in pending:
        lines.append(f"- RUNNING {where} {what}" + (f" {r['html_url']}" if r else ""))
        if r:
            lines.append(f"  wait: gh run watch {r['id']} -R {e['slug']} --exit-status")
    lines.append(
        "Do not report the work as done or working while CI is running or red. "
        "Wait for running CI to finish; fix a red run and push again, or, if it cannot be "
        "fixed from here (e.g. runner capacity), tell the user plainly that CI is red and why."
    )
    print(json.dumps({"decision": "block", "reason": "\n".join(lines)}))


def main():
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    event = payload.get("hook_event_name")
    if event == "PostToolUse" and payload.get("tool_name") == "Bash":
        record(payload)
    elif event == "Stop":
        gate(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
