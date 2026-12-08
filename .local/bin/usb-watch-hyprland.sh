#!/usr/bin/env bash
udevadm monitor --udev --subsystem-match=usb --property |
  while read -r line; do
    [ "$line" = "ACTION=add" ] || continue
    sig=$(hypr-live-instance) || continue
    export HYPRLAND_INSTANCE_SIGNATURE="$sig"
    hyprctl eval 'hl.config({ input = { repeat_rate = 50, repeat_delay = 300, kb_layout = "us", kb_variant = "intl" } })'
  done
