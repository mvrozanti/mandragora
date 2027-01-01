#!/usr/bin/env bash
exec 200>/tmp/crush-spin-daemon.lock
flock -n 200 || exit 0
echo $$ > /tmp/crush-spin-daemon.pid
trap 'rm -f /tmp/crush-spin-daemon.pid' EXIT

idle_rounds=0
while :; do
  tmux set -g @spin_glyph "$(claude-spin)" 2>/dev/null
  tmux refresh-client -S 2>/dev/null
  if tmux list-windows -a -F '#{@crush_state}' 2>/dev/null | grep -qx run; then
    idle_rounds=0
  else
    idle_rounds=$((idle_rounds + 1))
    [ "$idle_rounds" -ge 5 ] && exit 0
  fi
  sleep 0.1
done
