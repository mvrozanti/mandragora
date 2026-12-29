"""Claude Code hook for `muse`: hold the GPU for the turn that is about to run on the local model.

claude-bridge holds the lock, because the hook is gone before the model answers. Exit 2 refuses the prompt and shows
why; so does a bridge that is down, since the model would otherwise load next to whatever has the GPU.
"""
import base64
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

URL = os.environ.get("CLAUDE_BRIDGE_URL", "http://127.0.0.1:4097")
PASSWORD_FILE = Path(os.environ.get("CLAUDE_BRIDGE_PASSWORD_FILE", "~/.local/state/claude-bridge/server-password")).expanduser()
WAIT_SECONDS = 140


def claude_pid():
    pid = os.getppid()
    for _ in range(4):
        try:
            stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        except OSError:
            return None
        name, rest = stat[stat.index("(") + 1:stat.rindex(")")], stat[stat.rindex(")") + 2:].split()
        if "claude" in name:
            return pid
        pid = int(rest[1])
    return None


def main():
    asked = json.load(sys.stdin)
    body = {"model": os.environ.get("ANTHROPIC_MODEL"), "directory": asked.get("cwd"), "pid": claude_pid()}
    token = base64.b64encode(f"claude:{PASSWORD_FILE.read_text(encoding='utf-8').strip()}".encode()).decode()
    request = urllib.request.Request(
        f"{URL}/session/{asked['session_id']}/turn", data=json.dumps(body).encode(),
        headers={"Authorization": f"Basic {token}", "Content-Type": "application/json"},
    )
    try:
        urllib.request.urlopen(request, timeout=WAIT_SECONDS).close()
    except urllib.error.HTTPError as err:
        try:
            return json.load(err).get("error") or f"claude-bridge answered {err.code}"
        except (ValueError, AttributeError):
            return f"claude-bridge answered {err.code}"
    return None


if __name__ == "__main__":
    try:
        refused = main()
    except (OSError, ValueError, KeyError) as err:
        refused = f"claude-bridge, which holds the GPU for this session, did not answer ({err}); systemctl --user restart claude-bridge"
    if refused:
        print(refused, file=sys.stderr)
        sys.exit(2)
