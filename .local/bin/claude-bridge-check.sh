#!/usr/bin/env bash
set -uo pipefail

case "${1:-}" in
  -h|--help)
    cat <<'EOF'
claude-bridge-check — can the phone still switch and open sessions on this Claude Code?

Opens the real binary in a tmux server and a config folder of its own, offline and with no login,
and lets claude-bridge resume a made-up session on another account. Exits 0 when nothing got stuck.

Usage: claude-bridge-check [--cli CLAUDE] [--src DIR] [--notify]
  --cli     the claude binary to try (default: the installed one)
  --src     the claude-bridge folder to try it with (default: the installed one)
  --notify  tell the phone when it fails, and close that message once it passes
EOF
    exit 0 ;;
esac

CLI="${CLAUDE_BRIDGE_CLI:-$(command -v claude)}"
SRC="${CLAUDE_BRIDGE_CHECK_SRC:-/etc/nixos/mandragora/.local/share/claude-bridge}"
PYTHON="${CLAUDE_BRIDGE_CHECK_PYTHON:-python3}"
TELL=0
while [ $# -gt 0 ]; do
  case "$1" in
    --cli) CLI="${2:?--cli needs a path}"; shift 2 ;;
    --src) SRC="${2:?--src needs a folder}"; shift 2 ;;
    --notify) TELL=1; shift ;;
    *) echo "unknown arg: $1" >&2; exit 2 ;;
  esac
done

notify() {
  [ "$TELL" -eq 1 ] || return 0
  MANDRAGORA_NOTIFY_SOURCE=claude-bridge MANDRAGORA_NOTIFY_KEY=claude-bridge-check MANDRAGORA_NOTIFY_STATE="$1" \
    "${MANDRAGORA_NOTIFY_BIN:-mandragora-notify}" "$2" >/dev/null 2>&1 || true
}

LOG=$(mktemp)
trap 'rm -f "$LOG"' EXIT
STATE="${XDG_STATE_HOME:-$HOME/.local/state}/claude-bridge/check-failing"

cd "$SRC" || exit 2
CLAUDE_BRIDGE_LIVE_CLI="$CLI" CLAUDE_BRIDGE_LIVE_HOME="$HOME" PYTHONDONTWRITEBYTECODE=1 \
  timeout 180 "$PYTHON" -m pytest -q -p no:cacheprovider tests/test_live_claude.py >"$LOG" 2>&1
rc=$?
# A run that skipped everything also exits 0, and proves nothing.
if [ "$rc" -eq 0 ] && grep -qE '[0-9]+ passed' "$LOG" && ! grep -q 'skipped' "$LOG"; then
  tail -1 "$LOG"
  if [ "$TELL" -eq 1 ] && [ -e "$STATE" ]; then
    rm -f "$STATE"
    notify closed "Opening and switching sessions from the phone works again."
  fi
  exit 0
fi
cat "$LOG" >&2
if [ "$TELL" -eq 1 ]; then
  mkdir -p "$(dirname "$STATE")" && touch "$STATE"
  notify open "Claude Code changed something at startup: opening or switching a session from the phone may get stuck. Details: journalctl --user -u claude-bridge-check"
fi
exit 1
