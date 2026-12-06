#!/usr/bin/env bash
# Under linger the user manager starts at boot, long before any tmux server
# exists; wait for one instead of failing (and paging) until it appears.

until tmux list-sessions >/dev/null 2>&1; do
  sleep 5
done
