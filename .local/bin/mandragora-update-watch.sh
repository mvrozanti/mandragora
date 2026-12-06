#!/usr/bin/env bash
set -uo pipefail

FLAKE="${MANDRAGORA_REPO:-/etc/nixos/mandragora}"
HOST="${MANDRAGORA_HOST:-mandragora-desktop}"
STATUSDIR="${MANDRAGORA_STATUS_DIR:-/persistent/mandragora-update}"
NOTIFY="${MANDRAGORA_NOTIFY_BIN:-mandragora-notify}"
RUNBASE="${XDG_RUNTIME_DIR:-/tmp}"
WT="$RUNBASE/mandragora-update-watch-wt"

LOG="$STATUSDIR/watch-build.log"

cannot_run() {
  "$NOTIFY" "The weekly update check could not run: $1" || true
  exit 1
}

report() {
  local state="$1" detail="$2" message="$3" previous
  previous=$(cut -f4 "$STATUSDIR/$state.txt" 2>/dev/null) || previous=""
  rm -f "$STATUSDIR/viable.txt" "$STATUSDIR/blocked.txt"
  printf '%s\t%s\tnixpkgs %s\t%s\n' "$state" "$(date -Is)" "${rev:0:12}" "$detail" > "$STATUSDIR/$state.txt"
  [ "$previous" = "$detail" ] || "$NOTIFY" "$message" || true
  exit 0
}

if ! { mkdir -p "$STATUSDIR" && : > "$LOG"; } 2>/dev/null; then
  cannot_run "cannot write $STATUSDIR"
fi

cleanup() {
  git -C "$FLAKE" worktree remove --force "$WT" 2>/dev/null || rm -rf "$WT"
  git -C "$FLAKE" worktree prune 2>/dev/null || true
}
trap cleanup EXIT

git -C "$FLAKE" fetch origin >/dev/null 2>&1 || true
MASTER=$(git -C "$FLAKE" rev-parse refs/heads/master)
rm -rf "$WT"
git -C "$FLAKE" worktree prune 2>/dev/null || true
git -C "$FLAKE" worktree add --detach "$WT" "$MASTER" >/dev/null 2>&1 || cannot_run "could not create a worktree of $FLAKE"
cd "$WT" || cannot_run "could not enter $WT"

nix flake update >>"$LOG" 2>&1 || cannot_run "nix flake update failed (see $LOG)"

rev=$(nix eval --impure --raw --expr \
  "let l = builtins.fromJSON (builtins.readFile \"$WT/flake.lock\"); in (builtins.getAttr l.nodes.root.inputs.nixpkgs l.nodes).locked.rev" \
  2>/dev/null) || rev=""

if ! nix build ".#nixosConfigurations.${HOST}.config.system.build.toplevel" --dry-run >>"$LOG" 2>&1; then
  reason=$({ grep -m1 -iE "has been removed|no longer has any effect|marked as insecure|does not exist" "$LOG" \
    || grep -m1 -E "^error: .+" "$LOG"; } | sed -E 's/^\s+//; s/^- //' | cut -c1-160)
  report blocked "${reason:-evaluation failed, see $LOG}" \
    "Update check: the newest nixpkgs does not evaluate with this config: ${reason:-see $LOG}"
fi

heavy=$(mandragora-heavy-builds "$LOG" "$WT/.local/share/mandragora-update/expected-local-builds.txt") \
  || heavy="heavy-build check failed"
if [ -n "$heavy" ]; then
  heavy=$(printf '%s' "$heavy" | tr '\n' ' ')
  report blocked "would compile: $heavy" \
    "Update check: the newest nixpkgs would compile heavy packages locally ($heavy). It will be retried next week."
fi

report viable "download-only" \
  "Update check: the newest nixpkgs is download-only. Run mandragora-update (or Fix all on the security tile) to apply it."
