#!/usr/bin/env bash
state="${1:-}"
[ -n "$state" ] || exit 0
[ -n "$TMUX_PANE" ] || exit 0
if [ "$state" = "off" ]; then
  tmux set -w -u -t "$TMUX_PANE" @crush_state 2>/dev/null
else
  tmux set -w -t "$TMUX_PANE" @crush_state "$state" 2>/dev/null
fi
if [ "$state" = "run" ]; then
  setsid crush-spin-daemon >/dev/null 2>&1 &
fi
if [ "$state" != "run" ] && ! tmux list-windows -a -F '#{@crush_state}' 2>/dev/null | grep -qx run; then
  [ -f /tmp/crush-spin-daemon.pid ] && kill "$(cat /tmp/crush-spin-daemon.pid)" 2>/dev/null
fi
exit 0
