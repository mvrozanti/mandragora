#!/usr/bin/env bash
# Mirror the phone over the tailnet, USB as the fallback.
#
# The phone's adb listener (wireless debugging / `adb tcpip`) is reachable only
# on the tailnet — never the raw LAN — and only the desktop's already-authorized
# adb key may connect, so mirroring over wifi is safe. `phone` resolves to the
# phone's tailnet ip (nix/modules/core/tailscale.nix).
#
# After a phone reboot the listener is gone until `adb tcpip <port>` runs over
# USB once more; this script then falls back to USB or says so, instead of hanging.

set -euo pipefail

host="${PHONE_ADB_HOST:-phone}"
port="${PHONE_ADB_PORT:-5555}"
serial="${host}:${port}"

# Tailnet first: reconnect the phone's listener (no-op when already up).
timeout 5 adb connect "${serial}" >/dev/null 2>&1 || true

if timeout 5 adb -s "${serial}" get-state >/dev/null 2>&1; then
  exec scrcpy -s "${serial}" "$@"
fi

# No tailnet listener (e.g. after a phone reboot): fall back to USB.
if adb devices 2>/dev/null | grep -q '[[:space:]]device$'; then
  exec scrcpy "$@"
fi

printf 'scrcpy-phone: no phone over the tailnet and no USB device\n' >&2
printf 'after a reboot: plug in USB once and run: adb tcpip %s\n' "${port}" >&2
exit 1
