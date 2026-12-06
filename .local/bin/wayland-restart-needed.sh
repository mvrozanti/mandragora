#!/usr/bin/env bash
# ExecCondition for wayland-socket-restart-deps: exit 0 only when the session
# target predates the current compositor socket (a real compositor restart).
# On the first start after boot the target comes up after the socket, and
# restarting the freshly started autostarts just kills them mid-start.

sock="${XDG_RUNTIME_DIR}/wayland-1"
[[ -S "$sock" ]] || exit 1

entered="$(systemctl --user show hyprland-session.target -p ActiveEnterTimestamp --timestamp=unix --value)"
[[ "$entered" == @* ]] || exit 1

(( ${entered#@} < $(stat -c %Y "$sock") ))
