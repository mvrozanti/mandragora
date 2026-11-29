#!/usr/bin/env bash
IDENTIFIER="$1"
CMD="$2"

LOG="/tmp/smart-launch.log"
echo "--- $(date) ---" >> "$LOG"
echo "Searching for: $IDENTIFIER" >> "$LOG"

ORIGIN_MON=$(hyprctl monitors -j | jq -r '.[] | select(.focused) | .name')

ID_LOWER=$(echo "$IDENTIFIER" | tr '[:upper:]' '[:lower:]')
READ=$(hyprctl clients -j | jq -r --arg id "$ID_LOWER" '.[] | select((.class | ascii_downcase) == $id or (.initialClass | ascii_downcase) == $id or (.title | ascii_downcase) == $id or (.initialTitle | ascii_downcase) == $id) | [.address, (.workspace.id | tostring), .class, .title] | @tsv' | head -1)

if [ -n "$READ" ]; then
    ADDR=$(echo "$READ" | cut -f1)
    WS=$(echo "$READ" | cut -f2)
    CLASS=$(echo "$READ" | cut -f3)
    TITLE=$(echo "$READ" | cut -f4)
    echo "Found: Address $ADDR, WS $WS, Class $CLASS, Title $TITLE" >> "$LOG"
    hyprctl dispatch workspace "$WS"
    hyprctl dispatch focuswindow "address:$ADDR"
    hyprctl dispatch bringactivetotop
else
    echo "Not found. Executing: $CMD" >> "$LOG"
    SCOPE="app-scope --"
    [[ $IDENTIFIER == *.* ]] || SCOPE="app-scope --name $(printf '%q' "$IDENTIFIER") --"
    if [[ $CMD =~ ^(\[[^]]*\])[[:space:]]*(.*)$ ]]; then
        hyprctl dispatch exec "${BASH_REMATCH[1]} $SCOPE ${BASH_REMATCH[2]}"
    else
        hyprctl dispatch exec "$SCOPE $CMD"
    fi
    for _ in $(seq 1 20); do
        sleep 0.2
        WS=$(hyprctl clients -j | jq -r --arg id "$ID_LOWER" '.[] | select((.class | ascii_downcase) == $id or (.initialClass | ascii_downcase) == $id) | .workspace.id' | head -1)
        if [ -n "$WS" ] && [ "$WS" != "null" ]; then
            echo "Window appeared on WS $WS, switching" >> "$LOG"
            [ -n "$ORIGIN_MON" ] && hyprctl dispatch moveworkspacetomonitor "$WS" "$ORIGIN_MON"
            hyprctl dispatch workspace "$WS"
            hyprctl dispatch focuswindow "class:$IDENTIFIER"
            break
        fi
    done
fi
