# shellcheck shell=bash
set -uo pipefail
. "$AUDIT_HOME/lib/common.sh"

CHECK="${AUDIT_NAME:-login-rules}"

# Authelia denies a host it has no rule for, to the owner too, with a bare 403.
out=$(python3 "$AUDIT_HOME/lib/login-rules.py" "$MANDRAGORA_REPO/nix/hosts/mandragora-vps/compose")
rc=$?
if [ "$rc" -eq 0 ]; then
  audit_pass "$CHECK" "$out"
  exit 0
fi
printf '%s\n' "$out" | sed 's/^/    /' >&2
audit_fail "$CHECK" "a site asks Authelia for a login that Authelia refuses to everyone"
exit 1
