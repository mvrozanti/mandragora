#!/usr/bin/env bash
# Mirror the phone over the tailnet, USB as the fallback.
#
# The phone's app re-enables wireless debugging at boot and reports the (random)
# port it came up on to the bridge (POST /api/phone/adb); we read that port back
# and connect to it, so no cable is ever needed. The port stays reachable only on
# the tailnet and only the desktop's already-authorized adb key may connect.
# `phone` resolves to the phone's tailnet ip (nix/modules/core/tailscale.nix).

set -euo pipefail

host="${PHONE_ADB_HOST:-phone}"
state="${PHONE_ADB_STATE:-$HOME/.local/state/phone-bridge/phone-adb.json}"

# The port the phone last reported, or empty when it has not reported one yet.
reported_port() {
  [ -r "$state" ] || return 1
  jq -r '.port // empty' "$state" 2>/dev/null
}

port="$(reported_port || true)"
if [ -n "$port" ]; then
  serial="${host}:${port}"
  timeout 5 adb connect "${serial}" >/dev/null 2>&1 || true
  if timeout 5 adb -s "${serial}" get-state >/dev/null 2>&1; then
    exec scrcpy -s "${serial}" "$@"
  fi
fi

# No reported port (or it did not answer): fall back to USB.
if adb devices 2>/dev/null | grep -q '[[:space:]]device$'; then
  exec scrcpy "$@"
fi

printf 'scrcpy-phone: no phone over the tailnet and no USB device\n' >&2
printf 'the phone app has not reported its adb port (GET /api/phone/adb); is it up and granted WRITE_SECURE_SETTINGS?\n' >&2
exit 1
