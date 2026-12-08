#!/usr/bin/env bash
ADDR=$(hyprctl clients -j | jq -r '.[] | select(.class == "obsidian") | .address' | head -1)
if [ -n "$ADDR" ]; then
    WS=$(hyprctl clients -j | jq -r --arg a "$ADDR" '.[] | select(.address == $a) | .workspace.id')
    hyprctl dispatch "hl.dsp.focus({ workspace = \"$WS\" })"
    hyprctl dispatch "hl.dsp.focus({ window = \"address:$ADDR\" })"
    hyprctl dispatch 'hl.dsp.window.bring_to_top()'
else
    hyprctl dispatch 'hl.dsp.exec_cmd("app-scope -- obsidian", { workspace = "41" })'
fi
