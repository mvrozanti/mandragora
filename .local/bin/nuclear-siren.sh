#!/usr/bin/env bash
set -uo pipefail

BASE="${NUCLEAR_SIREN_URL:-https://watch.mvr.ac/internal}"
SOUND="${NUCLEAR_SIREN_SOUND:?path of the siren sound}"
VPS_IP="${NUCLEAR_SIREN_VPS_IP:-}"
MIN_VOLUME="${NUCLEAR_SIREN_MIN_VOLUME:-0.75}"
WAIT=50
STATE="${XDG_RUNTIME_DIR:?}/nuclear-siren"
SINK="@DEFAULT_AUDIO_SINK@"

mkdir -p "$STATE"
rm -f "$STATE"/accepted-*

host="${BASE#*://}"
host="${host%%[:/]*}"
pin=()
[ -n "$VPS_IP" ] && pin=(--resolve "$host:443:$VPS_IP")

ringing=0
player=
notice=
sink_before=

ask() {
  curl -fsS --connect-timeout 10 -m "$((WAIT + 20))" "${pin[@]}" "$BASE/api/alarm?wait=$2&known=$1"
}

raise_volume() {
  sink_before="$(wpctl get-volume "$SINK" 2>/dev/null)" || return 0
  wpctl set-mute "$SINK" 0
  if awk -v v="$(awk '{print $2}' <<<"$sink_before")" -v m="$MIN_VOLUME" 'BEGIN { exit !(v < m) }'; then
    wpctl set-volume "$SINK" "$MIN_VOLUME"
  fi
}

restore_volume() {
  [ -n "$sink_before" ] || return 0
  wpctl set-volume "$SINK" "$(awk '{print $2}' <<<"$sink_before")"
  case "$sink_before" in *MUTED*) wpctl set-mute "$SINK" 1 ;; esac
  sink_before=
}

# Runs in the background: the notification comes back when something clears it, until it is accepted.
hold_notice() {
  local event="$1" title="$2" text="$3" action wait=1
  while :; do
    action="$(notify-send --wait -u critical -t 0 -a "nuclear alarm" -i dialog-warning \
      --action=accept=accept "$title" "$text" 2>/dev/null)" || action=
    [ "$action" = accept ] && break
    sleep 1
  done
  : > "$STATE/accepted-$event"
  until curl -fsS -m 15 "${pin[@]}" -X POST "$BASE/api/events/$event/ack" >/dev/null 2>&1; do
    sleep "$wait"
    wait=$((wait < 30 ? wait * 2 : 30))
  done
}

play() {
  while :; do
    mpv --no-config --no-video --no-terminal --really-quiet --loop-file=inf \
      --audio-client-name=nuclear-siren --force-media-title="nuclear siren" "$SOUND" || true
    sleep 1
  done
}

stop_group() {
  [ -n "$1" ] || return 0
  kill -TERM -- "-$1" 2>/dev/null
  wait "$1" 2>/dev/null
}

hush() {
  [ -n "$player" ] || return 0
  stop_group "$player"
  player=
  restore_volume
}

stop() {
  [ "$ringing" != 0 ] || return 0
  echo "alarm $ringing is over"
  hush
  # Once accepted, its loop is still telling the server, so it is left to finish.
  [ -e "$STATE/accepted-$ringing" ] || stop_group "$notice"
  notice=
  ringing=0
}

ring() {
  local event="$1" title="$2" text="$3"
  stop
  echo "ALARM $event: $title"
  ringing="$event"
  raise_volume
  set -m
  play &
  player=$!
  hold_notice "$event" "$title" "$text" &
  notice=$!
  set +m
}

trap 'stop; exit 0' TERM INT

backoff=2
known=0
wait=0
while :; do
  # In the background with a watch on the accept file, so a click stops the sound at once even with the server away.
  ask "$known" "$wait" > "$STATE/answer" 2> "$STATE/error" &
  asking=$!
  while kill -0 "$asking" 2>/dev/null; do
    [ "$ringing" != 0 ] && [ -e "$STATE/accepted-$ringing" ] && hush
    sleep 0.3
  done
  if ! wait "$asking" || ! event="$(jq -er '.event' "$STATE/answer" 2>/dev/null)"; then
    echo "watch did not answer: $(head -c 200 "$STATE/error")"
    [ "$ringing" != 0 ] && backoff=2
    sleep "$backoff"
    backoff=$((backoff < 60 ? backoff * 2 : 60))
    wait=0
    continue
  fi
  backoff=2
  if [ "$event" = 0 ]; then
    stop
  elif [ "$event" != "$ringing" ] && [ ! -e "$STATE/accepted-$event" ]; then
    ring "$event" "$(jq -r '.alarm.title' "$STATE/answer")" "$(jq -r '.alarm.text' "$STATE/answer")"
  fi
  known="$event"
  wait=$WAIT
done
