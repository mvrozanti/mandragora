#!/usr/bin/env bash
set -euo pipefail

CLASS_RE='^steam_app_[0-9a-z_]+$|[Bb][Ff]4|[Bb]attlefield'
TITLE_RE='^[Bb]attlefield 4$|^[Bb][Ff]4$'
RAGNAROK_CLASS='ragexe.exe'

if [ -z "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]; then
  echo "HYPRLAND_INSTANCE_SIGNATURE not set" >&2
  exit 1
fi

runtime_dir="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
sock2="$runtime_dir/hypr/$HYPRLAND_INSTANCE_SIGNATURE/.socket2.sock"

game_owns_alt_mouse() {
  local json class title
  json="$(hyprctl activewindow -j 2>/dev/null || true)"
  [ -n "$json" ] || return 1
  class="$(printf '%s' "$json" | jq -r '.class // empty' 2>/dev/null)"
  title="$(printf '%s' "$json" | jq -r '.title // empty' 2>/dev/null)"
  [ "$class" = "$RAGNAROK_CLASS" ] && return 0
  [[ "${class}" =~ ${CLASS_RE} ]] && [[ "${title}" =~ ${TITLE_RE} ]]
}

unbind_drag='hl.unbind("ALT + mouse:272") hl.unbind("ALT + mouse:273")'

disable_drag() {
  hyprctl eval "$unbind_drag" >/dev/null 2>&1 || true
}

enable_drag() {
  hyprctl eval "$unbind_drag"' hl.bind("ALT + mouse:272", hl.dsp.window.drag(), { mouse = true }) hl.bind("ALT + mouse:273", hl.dsp.window.resize(), { mouse = true })' >/dev/null 2>&1 || true
}

apply_state() {
  if game_owns_alt_mouse; then
    disable_drag
  else
    enable_drag
    hyprctl eval 'hl.config({ input = { sensitivity = 0 } })' >/dev/null 2>&1 || true
  fi
}

hyprctl dispatch 'hl.dsp.submap("reset")' >/dev/null 2>&1 || true

apply_state

exec socat -u "UNIX-CONNECT:$sock2" - | while IFS= read -r line; do
  case "$line" in
    activewindow\>\>*|activewindowv2\>\>*|configreloaded\>\>*) apply_state ;;
  esac
done
