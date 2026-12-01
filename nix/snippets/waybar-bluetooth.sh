#!/usr/bin/env bash
set -u

adapter=/org/bluez/hci0

powered() {
  [ "$(busctl get-property org.bluez "$adapter" org.bluez.Adapter1 Powered 2>/dev/null)" = "b true" ]
}

icon_on=$'\U000F00AF'
icon_off=$'\U000F00B2'

case "${1:-status}" in
  status)
    if powered; then
      text=$icon_on
      class=on
      tooltip="Bluetooth on"
      action="click to turn off"
    else
      text=$icon_off
      class=off
      tooltip="Bluetooth off"
      action="click to turn on"
    fi
    jq -cn \
      --arg text "$text" \
      --arg class "$class" \
      --arg tooltip "$tooltip"$'\n'"$action" \
      '{text: $text, class: $class, tooltip: $tooltip}'
    ;;
  toggle)
    if powered; then
      busctl set-property org.bluez "$adapter" org.bluez.Adapter1 Powered b false
    else
      busctl set-property org.bluez "$adapter" org.bluez.Adapter1 Powered b true
    fi
    pkill -SIGRTMIN+18 waybar 2>/dev/null || true
    ;;
  *)
    echo "usage: $0 [status|toggle]" >&2
    exit 1
    ;;
esac
