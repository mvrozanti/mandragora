#!/usr/bin/env bash
# Monitor sleep timer: arm a delayed dpms-off and report state to waybar/AGS.
# Firing is a persistent systemd timer (monitor-sleep-check) that polls the
# target file — a transient systemd-run unit would be dropped by every
# nixos-rebuild switch, silently losing an armed timer.
set -euo pipefail

OFF_ICON="󰍹"
SLEEP_ICON="󰒳"
STATE="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/monitor-sleep.target"
HOLD="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/monitor-sleep.hold"

human() {
  local s=$1
  if (( s < 60 )); then printf '%ds' "$s"; return; fi
  local m=$(( s / 60 ))
  if (( m < 60 )); then printf '%dm' "$m"; return; fi
  printf '%dh %02dm' $(( m / 60 )) $(( m % 60 ))
}

# Seconds until the armed timer fires; 0 when none is pending.
remaining() {
  [[ -f "$STATE" ]] || { printf '0'; return; }
  local target now
  target="$(cat "$STATE" 2>/dev/null || true)"
  [[ "$target" =~ ^[0-9]+$ ]] || { printf '0'; return; }
  now="$(date +%s)"
  local rem=$(( target - now ))
  (( rem > 0 )) && printf '%d' "$rem" || printf '0'
}

off() {
  hyprctl dispatch 'hl.dsp.dpms({ action = "off" })'
}

panel_on() {
  hyprctl monitors -j 2>/dev/null | grep -q '"dpmsStatus": *true'
}

mouse_wake() {
  hyprctl eval "hl.config({ misc = { mouse_move_enables_dpms = $1 } })" >/dev/null
}

# Hyprland wakes the panel on a single count of mouse motion, so a nudged desk
# lights the room mid-night. While a timer-fired off is held only a key wakes
# it. Re-asserted every tick because a config reload resets the option.
hold() {
  [[ -f "$HOLD" ]] || return 0
  if panel_on; then
    mouse_wake true && rm -f "$HOLD"
  else
    mouse_wake false
  fi
}

# Immediate off, held through the click's own wake-up: clicking the button and
# the hand settling on the mouse both send tiny movements that wake the panel
# microseconds after it blanks. Re-assert off for ~1.2s whenever the panel
# woke inside that window, then leave normal wake behaviour alone.
blank() {
  off
  local _
  for _ in 1 2 3; do
    sleep 0.4
    if panel_on; then off; fi
  done
}

arm() {
  local m=$1
  local now target
  now="$(date +%s)"
  target=$(( now + m * 60 ))
  printf '%d' "$target" > "$STATE"
  notify-send -a "monitor-sleep" -i "video-display" "Monitor sleep" \
    "Turns off in $(human $(( m * 60 ))). Press a key to wake it." 2>/dev/null || true
}

cancel() {
  rm -f "$STATE"
  notify-send -a "monitor-sleep" -i "video-display" "Monitor sleep" \
    "Timer cancelled" 2>/dev/null || true
}

# Run by monitor-sleep-check.timer every few seconds; fires the off once the
# target epoch has passed. The state file is only cleared after a successful
# off, so a transient hyprctl failure is retried on the next tick.
check() {
  hold || true
  [[ -f "$STATE" ]] || return 0
  local target now
  target="$(cat "$STATE" 2>/dev/null || true)"
  [[ "$target" =~ ^[0-9]+$ ]] || return 0
  now="$(date +%s)"
  if (( now >= target )); then
    : > "$HOLD"
    mouse_wake false || true
    off
    rm -f "$STATE"
  fi
}

waybar() {
  local rem
  rem="$(remaining)"
  if (( rem > 0 )); then
    printf '{"text": "%s", "class": "armed", "tooltip": "Monitor turns off in %s"}' \
      "$SLEEP_ICON" "$(human "$rem")"
  else
    printf '{"text": "%s", "class": "", "tooltip": "Monitor sleep"}' "$OFF_ICON"
  fi
}

status() {
  local rem
  rem="$(remaining)"
  printf '{"armed": %s, "remaining": %s}' \
    "$([ "$rem" -gt 0 ] && printf 'true' || printf 'false')" "$rem"
}

pick() {
  local sel
  sel="$(printf 'Now\n30 min\n1 hour\n2 hours\n3 hours\n4 hours\nCancel\n' |
    rofi -dmenu -i -p "Monitor sleep" 2>/dev/null || true)"
  case "$sel" in
    Now)      blank ;;
    "30 min") arm 30 ;;
    "1 hour") arm 60 ;;
    "2 hours") arm 120 ;;
    "3 hours") arm 180 ;;
    "4 hours") arm 240 ;;
  esac
}

case "${1:-}" in
  waybar) waybar ;;
  status) status ;;
  arm)    arm "${2:?minutes}" ;;
  now)    blank ;;
  cancel) cancel ;;
  check)  check ;;
  pick)   pick ;;
  *)      echo "usage: monitor-sleep {waybar|status|arm <m>|now|cancel|check|pick}" >&2; exit 2 ;;
esac
