#!/usr/bin/env bash
exec env MOZ_ENABLE_WAYLAND=1 MOZ_APP_REMOTINGNAME=chess-com firefox -P chess --new-instance --url https://www.chess.com
