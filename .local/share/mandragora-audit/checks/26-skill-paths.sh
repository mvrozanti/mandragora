#!/usr/bin/env bash
set -uo pipefail
. "$AUDIT_HOME/lib/common.sh"

CHECK="${AUDIT_NAME:-skill-paths}"
violations=0

TOP=$(git ls-tree -d --name-only HEAD | sed 's/[.]/\\./g' | paste -sd'|')

while IFS=: read -r file line span; do
  [ -n "$span" ] || continue
  path=${span//\`/}
  path=${path%%:*}
  if [ ! -e "$path" ]; then
    audit_fail "$CHECK" "$file:$line no such path in the repo -> $path"
    violations=$((violations + 1))
  fi
done < <(git grep -noE "\`($TOP)/[A-Za-z0-9_./-]+(:[0-9]+(-[0-9]+)?)?\`" -- 'agent-skills/*.md')

if [ "$violations" -eq 0 ]; then
  audit_pass "$CHECK" "every repo path named in a skill exists"
  exit 0
fi
echo "    An agent following the skill would look for a file that is gone: update the path." >&2
exit 1
