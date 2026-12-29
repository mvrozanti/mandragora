#!/usr/bin/env bash
set -euo pipefail

sid="${1:?session id}"
cwd="${2:-$HOME}"

[ -d "$cwd" ] || {
    echo "claude-reopen: $cwd is gone, opening in $HOME" >&2
    cwd="$HOME"
}

# Which backend does this session belong to? Transcripts stamp every message
# with its model, and the backends are just `claude` plus different env
# (`deepseek` and `muse` wrap `claude` with another base URL). Pick the launcher
# from the last model that isn't a synthetic/inherit placeholder, so a session
# resumes on the backend it ran on; any local model's goes on with muse. An explicit
# CLAUDE_REOPEN_LAUNCHER always wins.
launcher="${CLAUDE_REOPEN_LAUNCHER:-}"
if [ -z "$launcher" ]; then
    cfg="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
    model="$(grep -ho '"model":"[^"]*"' "$cfg"/projects/*/"$sid".jsonl 2>/dev/null \
             | sed -E 's/^"model":"([^"]*)"/\1/' \
             | grep -E '^(claude|deepseek|cc)-' \
             | tail -n 1)"
    case "$model" in
        deepseek*) launcher=deepseek ;;
        cc-*)      launcher=muse ;;
        *)         launcher=claude ;;
    esac
fi

cd "$cwd"
exec "$launcher" --resume "$sid"
