#!/usr/bin/env bash
state="${1:-}"
[ -n "$state" ] || exit 0
input=""
[ -t 0 ] || input=$(cat)
IFS=$'\x1f' read -r event tool agent transcript session < <(
  jq -r '[.hook_event_name, .tool_name, .agent_id, .transcript_path, .session_id] | map(. // "") | join("\u001f")' <<<"$input" 2>/dev/null
)
[ -n "$agent" ] && exit 0

# A session moved to the background runs under the claude daemon, which strips
# TMUX_PANE. The client still on screen records the job it shows as parkedJobId.
parked_pane() {
  local pid target
  read -r pid target < <(
    jq -rs --arg s "$1" '
      (map(select(.sessionId == $s and .jobId)) | first | .jobId) as $job
      | map(select($job and .parkedJobId == $job and .tmux))
      | max_by(.updatedAt) // empty | "\(.pid) \(.tmux)"
    ' "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/sessions/*.json 2>/dev/null
  )
  [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null && printf '%s' "${target##*.}"
}
[ -n "$TMUX_PANE" ] || { [ -n "$session" ] && TMUX_PANE=$(parked_pane "$session"); }
[ -n "$TMUX_PANE" ] || exit 0

if [ "$event" = PreToolUse ]; then
  case "$tool" in
    AskUserQuestion|ExitPlanMode) state=idle ;;
  esac
fi
if [ "$state" = "off" ]; then
  tmux set -w -u -t "$TMUX_PANE" @claude_state 2>/dev/null
elif [ "$state" = "run" ] && [ -n "$transcript" ]; then
  tmux set -w -t "$TMUX_PANE" @claude_transcript "$transcript" \; \
    set -w -t "$TMUX_PANE" @claude_mark "$(stat -c %s "$transcript" 2>/dev/null || echo 0)" \; \
    set -w -t "$TMUX_PANE" @claude_state run 2>/dev/null
else
  tmux set -w -t "$TMUX_PANE" @claude_state "$state" 2>/dev/null
fi
if [ "$state" = "run" ]; then
  setsid claude-spin-daemon >/dev/null 2>&1 &
fi
if [ "$state" != "run" ] && ! tmux list-windows -a -F '#{@claude_state}' 2>/dev/null | grep -qx run; then
  [ -f /tmp/claude-spin-daemon.pid ] && kill "$(cat /tmp/claude-spin-daemon.pid)" 2>/dev/null
fi
exit 0
