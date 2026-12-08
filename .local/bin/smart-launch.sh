#!/usr/bin/env bash
IDENTIFIER="$1"
CMD="$2"

LOG="/tmp/smart-launch.log"
echo "--- $(date) ---" >> "$LOG"
echo "Searching for: $IDENTIFIER" >> "$LOG"

# "[key value; key]" exec rules -> Lua table for hl.dsp.exec_cmd
lua_rules() {
    local out="" item key val
    local -a items
    IFS=';' read -ra items <<<"$1"
    for item in "${items[@]}"; do
        read -r key val <<<"$item"
        [ -n "$key" ] || continue
        if [ -n "$val" ]; then out+="$key = [==[$val]==], "; else out+="$key = true, "; fi
    done
    printf '{ %s}' "$out"
}

ORIGIN_MON=$(hyprctl monitors -j | jq -r '.[] | select(.focused) | .name')

ID_LOWER=$(echo "$IDENTIFIER" | tr '[:upper:]' '[:lower:]')
READ=$(hyprctl clients -j | jq -r --arg id "$ID_LOWER" '.[] | select((.class | ascii_downcase) == $id or (.initialClass | ascii_downcase) == $id or (.title | ascii_downcase) == $id or (.initialTitle | ascii_downcase) == $id) | [.address, (.workspace.id | tostring), .class, .title] | @tsv' | head -1)

if [ -n "$READ" ]; then
    ADDR=$(echo "$READ" | cut -f1)
    WS=$(echo "$READ" | cut -f2)
    CLASS=$(echo "$READ" | cut -f3)
    TITLE=$(echo "$READ" | cut -f4)
    echo "Found: Address $ADDR, WS $WS, Class $CLASS, Title $TITLE" >> "$LOG"
    hyprctl dispatch "hl.dsp.focus({ workspace = \"$WS\" })"
    hyprctl dispatch "hl.dsp.focus({ window = \"address:$ADDR\" })"
    hyprctl dispatch "hl.dsp.window.bring_to_top()"
else
    echo "Not found. Executing: $CMD" >> "$LOG"
    SCOPE="app-scope --"
    [[ $IDENTIFIER == *.* ]] || SCOPE="app-scope --name $(printf '%q' "$IDENTIFIER") --"
    if [[ $CMD =~ ^\[([^]]*)\][[:space:]]*(.*)$ ]]; then
        hyprctl dispatch "hl.dsp.exec_cmd([==[$SCOPE ${BASH_REMATCH[2]}]==], $(lua_rules "${BASH_REMATCH[1]}"))"
    else
        hyprctl dispatch "hl.dsp.exec_cmd([==[$SCOPE $CMD]==])"
    fi
    for _ in $(seq 1 20); do
        sleep 0.2
        WS=$(hyprctl clients -j | jq -r --arg id "$ID_LOWER" '.[] | select((.class | ascii_downcase) == $id or (.initialClass | ascii_downcase) == $id) | .workspace.id' | head -1)
        if [ -n "$WS" ] && [ "$WS" != "null" ]; then
            echo "Window appeared on WS $WS, switching" >> "$LOG"
            [ -n "$ORIGIN_MON" ] && hyprctl dispatch "hl.dsp.workspace.move({ workspace = \"$WS\", monitor = \"$ORIGIN_MON\" })"
            hyprctl dispatch "hl.dsp.focus({ workspace = \"$WS\" })"
            hyprctl dispatch "hl.dsp.focus({ window = [==[class:$IDENTIFIER]==] })"
            break
        fi
    done
fi
