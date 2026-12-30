#!/usr/bin/env bash
set -uo pipefail
. "$AUDIT_HOME/lib/common.sh"

CHECK="${AUDIT_NAME:-secret-paths}"
cd "$MANDRAGORA_REPO" || exit 1

# Scripts skip a missing secret file without a word, so a renamed secret breaks
# them silently. Every path written out by hand must be one nix/ declares.
declared() {
  git grep -qF "\"${1#/run/secrets/}\"" -- 'nix/*.nix' \
    || git grep -qF "path = \"$1\"" -- 'nix/*.nix'
}

failures=0
checked=0
while IFS= read -r path; do
  checked=$((checked + 1))
  declared "$path" && continue
  printf '    %s is read here, but no sops.secrets entry creates it:\n' "$path" >&2
  git grep -nF "$path" -- ':!docs' ':!secrets' ':!*.md' | cut -d: -f1,2 | sed 's/^/      /' >&2
  failures=$((failures + 1))
done < <(
  git grep -hoE '/run/secrets/[A-Za-z0-9_-]+(/[A-Za-z0-9_-]+)*' -- ':!docs' ':!secrets' ':!*.md' | sort -u
)

if [ "$failures" -gt 0 ]; then
  audit_fail "$CHECK" "$failures secret path(s) nothing declares"
  exit 1
fi
audit_pass "$CHECK" "$checked hand-written secret paths are all declared"
