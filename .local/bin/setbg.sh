#!/usr/bin/env bash
set -u

# Native resolution of the largest connected monitor ("W H"). Wallpapers
# smaller than this get upscaled and look soft, so setbg refuses them.
mon="$(hyprctl monitors -j 2>/dev/null | jq -r \
    '[.[] | {w: .width, h: .height}] | max_by(.w * .h) | "\(.w) \(.h)"')"
read -r mon_w mon_h <<< "$mon"

# True when the wallpaper's resolution matches or exceeds the monitor's.
wp_meets() {
    local w h
    [[ -n "$mon_w" && -n "$mon_h" ]] || return 0   # monitor unknown → don't block
    read -r w h <<< "$(identify -format '%w %h' "$1" 2>/dev/null)"
    [[ -n "$w" && -n "$h" ]] || return 0           # image unreadable → don't block
    [[ "$w" -ge "$mon_w" && "$h" -ge "$mon_h" ]]
}

dir="${WALLPAPER_DIR:-$HOME/Pictures/wllpps}"
fpath="${1:-}"
if [[ -z "$fpath" ]]; then
    fpath="$(find "$dir" -maxdepth 2 -type f \
        \( -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.png' \
           -o -iname '*.gif' -o -iname '*.webp' \) 2>/dev/null \
        | shuf \
        | while IFS= read -r f; do
              if wp_meets "$f"; then
                  printf '%s\n' "$f"
                  break
              fi
          done)"
    if [[ -z "$fpath" ]]; then
        printf 'setbg: no wallpaper in %s meets the %sx%s monitor resolution\n' \
            "$dir" "$mon_w" "$mon_h" >&2
        exit 1
    fi
fi
if [[ -z "$fpath" || ! -e "$fpath" ]]; then
    exit 1
fi
fpath="$(realpath "$fpath")"

if ! wp_meets "$fpath"; then
    read -r w h <<< "$(identify -format '%w %h' "$fpath" 2>/dev/null)"
    printf 'setbg: %s is %sx%s, below the %sx%s monitor — refusing to upscale\n' \
        "$fpath" "$w" "$h" "$mon_w" "$mon_h" >&2
    exit 1
fi

pos_x=$(printf "0.%02d" $((RANDOM % 100)))
pos_y=$(printf "0.%02d" $((RANDOM % 100)))
pos="$pos_x,$pos_y"
awww img "$fpath" --transition-type grow --transition-pos "$pos" --transition-duration 1

mkdir -p ~/.cache/matugen
echo "$fpath" > ~/.cache/matugen/last-wallpaper
wallpaper-palette "$fpath" 2>/dev/null || true

if tmux info &>/dev/null; then
    tmux source-file ~/.cache/matugen/colors-tmux.conf
    tmux refresh-client -S 2>/dev/null || true
fi

if ! systemctl is-active --quiet openrgb; then
    sudo systemctl start openrgb
    sleep 1
fi

wal-to-rgb &>/dev/null &
systemctl --user start wal-to-rgb-daemon 2>/dev/null || true
hid-wrapper &>/dev/null &
systemctl --user kill -s SIGUSR1 ds4-lightbar 2>/dev/null || true
keyledsd-reload &>/dev/null &
pkill -SIGUSR2 waybar 2>/dev/null || true
pkill -SIGUSR1 kitty 2>/dev/null || true
makoctl reload 2>/dev/null || true
hyprctl reload &>/dev/null || true
pkill -SIGUSR2 cava 2>/dev/null || true
wait

