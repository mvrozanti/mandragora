#!/usr/bin/env bash
set -u

STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/waybar"
STATE_FILE="$STATE_DIR/brightness.env"
LOCK_FILE="$STATE_DIR/brightness.lock"
SHADER_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/hypr"
SHADER_FILE="$SHADER_DIR/brightness.frag"
HYPR_STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/hypr"
STATE_LUA="$HYPR_STATE_DIR/brightness.lua"
STEP=5
MIN=10
RAMP_STEPS=8
RAMP_STEP_S=0.016

mkdir -p "$STATE_DIR" "$SHADER_DIR"

exec 9>"$LOCK_FILE"
flock 9

BRIGHTNESS=on
BRIGHTNESS_VAL=100
[[ -f "$STATE_FILE" ]] && . "$STATE_FILE"
[[ "$BRIGHTNESS_VAL" =~ ^[0-9]+$ ]] || BRIGHTNESS_VAL=100
[[ "$BRIGHTNESS_VAL" -lt "$MIN" ]] && BRIGHTNESS_VAL=$MIN
[[ "$BRIGHTNESS_VAL" -gt 100 ]] && BRIGHTNESS_VAL=100

write_state() {
    local tmp_file="$STATE_FILE.tmp"
    cat >"$tmp_file" <<EOF
BRIGHTNESS=$1
BRIGHTNESS_VAL=$2
EOF
    mv "$tmp_file" "$STATE_FILE"
}

write_shader() {
    local f
    f=$(awk -v p="$1" "BEGIN { printf \"%.4f\", (p/100)^1.3 }")
    local tmp_file="$SHADER_FILE.tmp"
    cat >"$tmp_file" <<EOF
precision highp float;
varying highp vec2 v_texcoord;
uniform sampler2D tex;
void main() {
    gl_FragColor = texture2D(tex, v_texcoord) * vec4(vec3($f), 1.0);
}
EOF
    mv "$tmp_file" "$SHADER_FILE"
}

write_state_lua() {
    mkdir -p "$HYPR_STATE_DIR"
    printf 'return { shader = "%s" }\n' "$1" > "$STATE_LUA"
}

set_shader() {
    local pct=$1
    if awk -v p="$pct" 'BEGIN { exit !(p >= 100) }'; then
        hyprctl eval 'hl.config({ decoration = { screen_shader = "" } })' >/dev/null
        return
    fi
    write_shader "$pct"
    hyprctl eval "hl.config({ decoration = { screen_shader = [==[$SHADER_FILE]==] } })" >/dev/null
}

apply() {
    local pct=$1
    set_shader "$pct"
    if awk -v p="$pct" 'BEGIN { exit !(p >= 100) }'; then
        write_state_lua ""
    else
        write_state_lua "$SHADER_FILE"
    fi
}

# Ease the shader factor from $1 to $2 over RAMP_STEPS * RAMP_STEP_S (~128 ms),
# smoothstep-eased so each wheel notch glides instead of snapping. All eased
# values are computed in one awk pass to avoid spawning awk per step.
ramp_to() {
    local from=$1 to=$2
    local v
    mapfile -t vals < <(awk -v a="$from" -v b="$to" -v n="$RAMP_STEPS" \
        'BEGIN { for (i = 1; i <= n; i++) { t = i/n; t = t*t*(3-2*t); printf "%.2f\n", a + (b-a)*t } }')
    for v in "${vals[@]}"; do
        set_shader "$v"
        sleep "$RAMP_STEP_S"
    done
}

notify_waybar() {
    pkill -SIGRTMIN+12 waybar 2>/dev/null || true
}

set_value() {
    local v=$1
    [[ "$v" -lt "$MIN" ]] && v=$MIN
    [[ "$v" -gt 100 ]] && v=100
    BRIGHTNESS_VAL=$v
    BRIGHTNESS=on
    apply "$BRIGHTNESS_VAL"
    write_state on "$BRIGHTNESS_VAL"
    notify_waybar
}

# Wheel path: glide from the currently-applied level (full when toggled off) to
# the new value, then persist. Kept instant for set/toggle/restore.
step_value() {
    local delta=$1
    local target=$((BRIGHTNESS_VAL + delta))
    [[ "$target" -lt "$MIN" ]] && target=$MIN
    [[ "$target" -gt 100 ]] && target=100
    local from=$BRIGHTNESS_VAL
    [[ "$BRIGHTNESS" = on ]] || from=100
    [[ "$target" -ne "$from" ]] && ramp_to "$from" "$target"
    BRIGHTNESS=on
    BRIGHTNESS_VAL=$target
    write_state on "$BRIGHTNESS_VAL"
    notify_waybar
}

set_mode() {
    local m=$1
    if [[ "$m" = on ]]; then
        apply "$BRIGHTNESS_VAL"
    else
        apply 100
    fi
    BRIGHTNESS=$m
    write_state "$m" "$BRIGHTNESS_VAL"
    notify_waybar
}

case "${1:-status}" in
    status)
        if [[ "$BRIGHTNESS" = on ]]; then
            printf '%d%%\n' "$BRIGHTNESS_VAL"
        else
            printf 'off\n'
        fi
        ;;
    toggle)
        if [[ "$BRIGHTNESS" = on ]]; then set_mode off; else set_mode on; fi
        ;;
    increase) step_value +$STEP ;;
    decrease) step_value -$STEP ;;
    set) set_value "${2:?usage: $0 set <pct>}" ;;
    restore)
        if [[ "$BRIGHTNESS" = on ]]; then
            apply "$BRIGHTNESS_VAL"
        else
            apply 100
        fi
        ;;
    *)
        echo "usage: $0 [status|toggle|increase|decrease|set <pct>|restore]" >&2
        exit 1
        ;;
esac
