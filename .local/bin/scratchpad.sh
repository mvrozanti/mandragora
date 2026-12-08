#!/usr/bin/env bash
addr=$(hyprctl activewindow -j | jq -r '.address')
[ -z "$addr" ] || [ "$addr" = "null" ] || [ "$addr" = "0x0" ] && exit 0
hyprctl dispatch "hl.dsp.window.move({ workspace = \"special:scratchpad\", follow = false, window = \"address:$addr\" })"
echo "$addr" >> /tmp/scratchpad-stack
