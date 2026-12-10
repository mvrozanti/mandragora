#!/usr/bin/env bash
# Monitor sleep timer: arm a delayed dpms-off and report state to waybar/AGS.
set -euo pipefail

UNIT="monitor-sleep"
OFF_ICON="󰍹"
SLEEP_ICON="󰒳"
STATE="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/monitor-sleep.target"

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

arm() {
  local m=$1
  systemctl --user stop "${UNIT}.timer" "${UNIT}.service" 2>/dev/null || true
  systemd-run --user --on-active="${m}min" --unit="${UNIT}" --collect -- \
    hyprctl dispatch 'hl.dsp.dpms({ action = "off" })'
  local now target
  now="$(date +%s)"
  target=$(( now + m * 60 ))
  printf '%d' "$target" > "$STATE"
  notify-send -a "monitor-sleep" -i "video-display" "Monitor sleep" \
    "Turns off in $(human $(( m * 60 )))" 2>/dev/null || true
}

cancel() {
  systemctl --user stop "${UNIT}.timer" "${UNIT}.service" 2>/dev/null || true
  rm -f "$STATE"
  notify-send -a "monitor-sleep" -i "video-display" "Monitor sleep" \
    "Timer cancelled" 2>/dev/null || true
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
    Now)      off ;;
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
  now)    off ;;
  cancel) cancel ;;
  pick)   pick ;;
  *)      echo "usage: monitor-sleep {waybar|status|arm <m>|now|cancel|pick}" >&2; exit 2 ;;
esac
