#!/usr/bin/env bash
set -uo pipefail
. "$AUDIT_HOME/lib/common.sh"

CHECK="${AUDIT_NAME:-oom-classes}"

hits=$(git grep -nE 'OOMScoreAdjust"? *= *(lib\.mkForce )?"?-?[0-9]' -- '*.nix' || true)
if [ -n "$hits" ]; then
  printf '%s\n' "$hits" | sed 's/^/    /' >&2
  audit_fail "$CHECK" "OOMScoreAdjust written as a number; use a name from nix/snippets/oom-classes.nix"
  exit 1
fi
audit_pass "$CHECK" "every OOMScoreAdjust is a named class"
