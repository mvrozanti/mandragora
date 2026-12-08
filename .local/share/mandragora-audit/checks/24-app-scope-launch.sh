# shellcheck shell=bash
set -uo pipefail
. "$AUDIT_HOME/lib/common.sh"

CHECK="${AUDIT_NAME:-app-scope-launch}"
ALLOWLIST=$(audit_load_allowlist "$AUDIT_HOME/allowlists/app-scope-launch.txt")

# Commands handed to exec(...), hl.exec_cmd(...) or hl.dsp.exec_cmd(...) as a
# string literal ("...", '...' or [[...]]); helpers taking a variable are skipped.
hypr_exec_heads() {
  [ "$#" -gt 0 ] || return 0
  gawk '
    match($0, /(^|[^[:alnum:]_.])(hl\.exec_cmd|hl\.dsp\.exec_cmd|exec)\([[:space:]]*("([^"]*)"|\047([^\047]*)\047|\[\[([^]]*)\]\])/, m) {
      cmd = m[4] m[5] m[6]
      sub(/^[[:space:]]+/, "", cmd)
      split(cmd, t, /[[:space:]]+/)
      print FILENAME ":" FNR "\t" t[1]
    }' "$@"
}

mapfile -t FILES < <(audit_changed_files)
mapfile -t CONFS < <(printf '%s\n' "${FILES[@]}" | grep -E '^\.config/hypr/[^/]+\.lua$' || true)
mapfile -t SCRIPTS < <(printf '%s\n' "${FILES[@]}" | grep -E '^(\.local/bin|nix/snippets|\.config/ags)/' || true)

violations=0

while IFS=$'\t' read -r loc head; do
  [ -n "$loc" ] || continue
  case $head in smart-launch | app-scope) continue ;; esac
  if audit_in_allowlist "$head" "$ALLOWLIST" || audit_in_allowlist "$loc" "$ALLOWLIST"; then continue; fi
  audit_fail "$CHECK" "$loc: '$head' runs inside the Hyprland session scope"
  violations=$((violations + 1))
done < <(hypr_exec_heads "${CONFS[@]}")

if [ "${#SCRIPTS[@]}" -gt 0 ]; then
  while IFS= read -r hit; do
    [ -n "$hit" ] || continue
    file=${hit%%:*}
    rest=${hit#*:}
    loc="$file:${rest%%:*}"
    case $hit in *app-scope*) continue ;; esac
    if audit_in_allowlist "$file" "$ALLOWLIST" || audit_in_allowlist "$loc" "$ALLOWLIST"; then continue; fi
    audit_fail "$CHECK" "$loc: hyprctl dispatch exec without app-scope"
    violations=$((violations + 1))
  done < <(grep -nE 'hyprctl dispatch exec|"dispatch", *"exec"|hl\.dsp\.exec_cmd\(' -- "${SCRIPTS[@]}" 2>/dev/null)
fi

if [ "$violations" -eq 0 ]; then
  audit_pass "$CHECK" "every GUI launch gets its own app scope"
  exit 0
fi
echo "    Launch GUI apps as 'app-scope -- CMD' (or through smart-launch) so each one gets" >&2
echo "    its own cgroup under app.slice instead of sharing the compositor's session scope." >&2
echo "    A one-shot command that exits at once goes in allowlists/app-scope-launch.txt." >&2
exit 1
