#!/usr/bin/env bash
# `-P whatsapp` must match the DESK_TWINS profile name in phone-bridge and the
# home.nix profile; the remoting name sets the class smart-launch + the
# workspace-7 rule match on.
exec env MOZ_ENABLE_WAYLAND=1 MOZ_APP_REMOTINGNAME=whatsapp-web firefox -P whatsapp --new-instance --url https://web.whatsapp.com
