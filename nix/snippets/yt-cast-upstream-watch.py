#!/usr/bin/env python3
"""Notify (once) when a yt-cast-receiver release newer than the pinned one lands.

yt-cast-receiver 2.1.0 is broken against YouTube's current lounge API, so the
yt-cast service is disabled until upstream ships a fix. This daily check reads
the npm registry; when a release newer than the pinned one appears it pages the
phone exactly once, then stays quiet until an even newer one lands (or the pin
is bumped). It never rebuilds anything — applying the update is a short agent
task, because the two hand-written patches in the package must be re-checked
against whatever upstream changed.
"""
import json
import os
import re
import subprocess
import sys
import urllib.request

REPO = os.environ.get("MANDRAGORA_REPO", "/etc/nixos/mandragora")
PKG_JSON = os.path.join(REPO, "nix/pkgs/yt-cast-mpv/package.json")
STATE = os.environ.get(
    "YT_CAST_WATCH_STATE",
    os.path.expanduser("~/.local/state/yt-cast-upstream-watch/seen.json"),
)
REGISTRY = os.environ.get("YT_CAST_REGISTRY", "https://registry.npmjs.org/yt-cast-receiver")
NOTIFY = os.environ.get("MANDRAGORA_NOTIFY_BIN", "mandragora-notify")


def version_key(text):
    return tuple(int(x) for x in re.findall(r"\d+", text)[:3])


def pinned_version():
    with open(PKG_JSON, encoding="utf-8") as fh:
        spec = json.load(fh)["dependencies"]["yt-cast-receiver"]
    return spec.lstrip("^~=").strip()


def latest_version():
    with urllib.request.urlopen(f"{REGISTRY}/latest", timeout=30) as resp:
        return json.load(resp)["version"]


def load_seen():
    try:
        with open(STATE, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def save_seen(seen):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE, "w", encoding="utf-8") as fh:
        json.dump(seen, fh)


def main():
    try:
        pinned = pinned_version()
        latest = latest_version()
    except Exception as exc:  # network or file hiccup: stay silent, retry next run
        print(f"yt-cast-upstream-watch: {exc}", file=sys.stderr)
        return 0

    if not re.fullmatch(r"\d+\.\d+\.\d+", latest):
        return 0
    if version_key(latest) <= version_key(pinned):
        return 0

    seen = load_seen()
    if seen.get("notified") == latest:
        return 0  # already told them about this one
    seen["notified"] = latest
    save_seen(seen)

    subprocess.run(
        [
            NOTIFY,
            f"yt-cast-receiver {latest} released (pinned {pinned}) — the fix may be in; "
            "bump the pin and re-enable yt-cast.",
        ],
        check=False,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
