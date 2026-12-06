#!/usr/bin/env bash
set -eo pipefail

FLAKE="${MANDRAGORA_REPO:-/etc/nixos/mandragora}"
HOST="${MANDRAGORA_HOST:-mandragora-desktop}"
BRANCH="nixos-unstable"
SETTLE_DAYS=14
HEAD_ONLY=0
DRY=0
AUTO=0
ACTION="switch"
RESUME_WT=""
KEEP_WT=0
STATUSDIR="/persistent/mandragora-update"

usage() {
  cat <<'EOF'
mandragora-update — update flake.lock only as far as the binary cache allows.

Runs flake update in a throwaway worktree, dry-runs the desktop toplevel to
split build-from-source vs fetch-from-cache, and refuses to switch onto a lock
that would compile a heavy uncached package (the Rule-19 oomd trap). If HEAD is
not cache-warm it settles back to the newest nixos-unstable rev that is
download-only, then commits the lock bump, switches, promotes to master, pushes.

Usage: mandragora-update [flags]
  --settle-days N   oldest rev settle-back may reach (default 14)
  --head-only       never settle back; abort if HEAD is not cache-warm
  --dry             gate + report only; do not commit or switch
  --auto            unattended: switch only if a warm rev is found, else record
                    a pending notice; no editor, no prompts
  --boot            stage with `nixos-rebuild boot` instead of live `switch`
  --resume DIR      resume in an existing worktree after a manual eval fix
  -h, --help        this text
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --settle-days) SETTLE_DAYS="$2"; shift 2 ;;
    --settle-days=*) SETTLE_DAYS="${1#*=}"; shift ;;
    --head-only) HEAD_ONLY=1; shift ;;
    --dry) DRY=1; shift ;;
    --auto) AUTO=1; shift ;;
    --boot) ACTION="boot"; shift ;;
    --resume) RESUME_WT="$2"; shift 2 ;;
    --resume=*) RESUME_WT="${1#*=}"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown arg: $1" >&2; usage >&2; exit 2 ;;
  esac
done

if [ "$(id -u)" -eq 0 ]; then
  SUDO=""
  export GIT_AUTHOR_NAME="mvrozanti" GIT_AUTHOR_EMAIL="mvrozanti@gmail.com"
  export GIT_COMMITTER_NAME="mvrozanti" GIT_COMMITTER_EMAIL="mvrozanti@gmail.com"
  export GIT_CONFIG_PARAMETERS="'core.hooksPath=/var/empty' 'core.fsmonitor=false' 'core.pager=cat' 'core.sshCommand=ssh' 'protocol.ext.allow=never' 'uploadpack.packObjectsHook='"
  git config --global --get-all safe.directory 2>/dev/null | grep -qxF "$FLAKE" || \
    git config --global --add safe.directory "$FLAKE"
else
  SUDO="sudo"
fi

RUNBASE="${XDG_RUNTIME_DIR:-}"
if [ -z "$RUNBASE" ] || [ ! -w "$RUNBASE" ]; then RUNBASE="/tmp"; fi
LOCKFILE="$RUNBASE/mandragora-switch.lock"
exec 9>"$LOCKFILE"
if ! flock -n 9; then
  echo "==> ABORTED: a mandragora-switch/update already holds $LOCKFILE." >&2
  exit 1
fi
echo "$$" > "${LOCKFILE}.pid"

if pgrep -x nixos-rebuild >/dev/null 2>&1; then
  echo "==> ABORTED: nixos-rebuild is already running." >&2
  exit 1
fi

WT="$RUNBASE/mandragora-update-wt"
NOTIFIED=0
notify() {
  "${MANDRAGORA_NOTIFY_BIN:-mandragora-notify}" "$1" >/dev/null 2>&1 || true
}

cleanup() {
  local rc=$?
  case "$rc" in
    0 | 2 | 3) ;;
    *) [ "$AUTO" -eq 1 ] && [ "$NOTIFIED" -eq 0 ] && notify "mandragora-update stopped with exit $rc before finishing; nothing was switched." ;;
  esac
  rm -f "${LOCKFILE}.pid"
  if [ -z "$RESUME_WT" ] && [ "$KEEP_WT" != 1 ] && [ -d "$WT" ]; then
    git -C "$FLAKE" worktree remove --force "$WT" 2>/dev/null || rm -rf "$WT"
    git -C "$FLAKE" worktree prune 2>/dev/null || true
  fi
}
trap cleanup EXIT

phase() { printf '==> %s\n' "$*"; }

notify_pending() {
  local reason="$1"
  { mkdir -p "$STATUSDIR" && { echo "pending since: $(date -Is)"; echo "reason: $reason"; } > "$STATUSDIR/pending.txt"; } 2>/dev/null || true
  echo "==> PENDING: $reason (recorded at $STATUSDIR/pending.txt)" >&2
  notify "System update not applied: $reason"
  NOTIFIED=1
}

rev_as_of_days() {
  local days="$1" cutoff body
  cutoff=$(date -u -d "-${days} days" +%Y-%m-%dT%H:%M:%SZ)
  body=$(curl -fsSL "https://api.github.com/repos/NixOS/nixpkgs/commits?sha=${BRANCH}&until=${cutoff}&per_page=1" 2>/dev/null) || return 0
  printf '%s' "$body" | grep -oE '"sha": ?"[0-9a-f]{40}"' | head -n1 | grep -oE '[0-9a-f]{40}' || true
}

ALLOWLIST="$WT/.local/share/mandragora-update/expected-local-builds.txt"

heavy_builds() {
  mandragora-heavy-builds "$1" "$ALLOWLIST" \
    || echo "heavy-build check failed; not treating this as download-only"
}

GATELOG=$(mktemp /tmp/mandragora-update-gate-XXXXXX)
gate() {
  if nix build "${WT}#nixosConfigurations.${HOST}.config.system.build.toplevel" \
       --dry-run >"$GATELOG" 2>&1; then
    return 0
  fi
  return 1
}

MASTER_HEAD=$(git -C "$FLAKE" rev-parse refs/heads/master)

if [ -n "$RESUME_WT" ]; then
  WT="$RESUME_WT"
  KEEP_WT=1
  cd "$WT"
  phase "Resuming in $WT (skipping flake update)."
else
  phase "Fetching origin..."
  git -C "$FLAKE" fetch origin >/dev/null 2>&1 || echo "==> WARNING: fetch failed; continuing." >&2
  if [ "$(git -C "$FLAKE" rev-list --count refs/heads/master..origin/master 2>/dev/null || echo 0)" -gt 0 ]; then
    phase "Rebasing master onto origin..."
    git -C "$FLAKE" pull --rebase --autostash origin master || {
      echo "==> FAILED: master rebase conflict. Resolve then re-run." >&2; exit 1; }
    MASTER_HEAD=$(git -C "$FLAKE" rev-parse refs/heads/master)
  fi

  rm -rf "$WT"
  git -C "$FLAKE" worktree prune 2>/dev/null || true
  git -C "$FLAKE" worktree add --detach "$WT" "$MASTER_HEAD" >/dev/null
  cd "$WT"

  phase "flake update (all inputs) → channel HEAD..."
  nix flake update >/dev/null 2>&1
fi

phase "Gate: eval + build-vs-fetch on HEAD..."
if ! gate; then
  if grep -qiE "has been removed|refusing to evaluate|marked as insecure|cannot coerce|error: attribute .* missing" "$GATELOG"; then
    KEEP_WT=1
    echo "" >&2
    echo "==> EVAL BROKE on the new lock — a package was removed/renamed/marked insecure:" >&2
    grep -iE "has been removed|refusing to evaluate|marked as insecure|error:" "$GATELOG" | head -8 | sed 's/^/    /' >&2
    echo "" >&2
    echo "==> Fix the reference in $WT, then resume:" >&2
    echo "==>   mandragora-update --resume $WT ${AUTO:+--auto}" >&2
    if [ "$AUTO" -eq 1 ]; then notify_pending "eval breakage on new lock (manual fix needed)"; fi
    exit 2
  fi
  echo "==> FAILED: dry-run errored (not a known eval-adaptation):" >&2
  tail -20 "$GATELOG" >&2
  exit 1
fi

CHOSEN_DAYS=0
BLOCKERS=$(heavy_builds "$GATELOG")
if [ -n "$BLOCKERS" ]; then
  echo "==> HEAD is NOT cache-warm — would build from source:" >&2
  printf '%s\n' "$BLOCKERS" | sed 's/^/      /' >&2
  if [ "$HEAD_ONLY" -eq 1 ]; then
    [ "$AUTO" -eq 1 ] && notify_pending "HEAD not cache-warm; --head-only set"
    echo "==> --head-only: not settling back. Try again in a day or two." >&2
    exit 3
  fi
  phase "Settling back to the newest cache-warm rev (floor ${SETTLE_DAYS}d)..."
  FOUND=0
  for d in 1 2 3 5 7 10 "$SETTLE_DAYS"; do
    [ "$d" -gt "$SETTLE_DAYS" ] && continue
    rev=$(rev_as_of_days "$d") || rev=""
    if [ -z "$rev" ]; then echo "==> (could not resolve rev for -${d}d; skipping)" >&2; continue; fi
    phase "Trying nixpkgs @ -${d}d (${rev:0:12})..."
    if ! nix flake lock --override-input nixpkgs "github:nixos/nixpkgs/${rev}" >/dev/null 2>&1; then
      echo "==> (lock override failed for ${rev:0:12}; skipping)" >&2; continue
    fi
    if gate && [ -z "$(heavy_builds "$GATELOG")" ]; then
      CHOSEN_DAYS="$d"; FOUND=1
      phase "Cache-warm at -${d}d — download-only."
      break
    fi
  done
  if [ "$FOUND" -eq 0 ]; then
    [ "$AUTO" -eq 1 ] && notify_pending "no cache-warm rev within ${SETTLE_DAYS}d"
    echo "==> No download-only rev within ${SETTLE_DAYS}d. Cache still filling; retry later." >&2
    exit 3
  fi
else
  phase "HEAD is cache-warm — download-only."
fi

# The same hosts mandragora-switch evaluates before every push (PEER_TARGETS
# there): a lock that breaks one blocks every later switch, as 40fa3bd7b did
# for macOS when home-manager removed programs.zsh.initExtra.
PEER_TARGETS=(
  "nixosConfigurations.mandragora-wsl.config.system.build.toplevel"
  "darwinConfigurations.mandragora-macos.system"
)
PEERLOG=$(mktemp /tmp/mandragora-update-peers-XXXXXX)
phase "Pre-flight: the other hosts evaluate on this lock..."
for target in "${PEER_TARGETS[@]}"; do
  host=${target#*.}
  host=${host%%.*}
  if ! nix build --dry-run "${WT}#${target}" >"$PEERLOG" 2>&1; then
    KEEP_WT=1
    echo "==> EVAL BROKE on the new lock for $host:" >&2
    grep -v '^\s*$' "$PEERLOG" | tail -n 8 | sed 's/^/    /' >&2
    echo "==> Fix it in $WT, then resume: mandragora-update --resume $WT" >&2
    [ "$AUTO" -eq 1 ] && notify_pending "the new lock breaks $host (manual fix needed)"
    exit 2
  fi
done

FETCH_LINE=$(grep -m1 'will be fetched' "$GATELOG" | sed -E 's/^[^(]*\(//; s/\).*//' || true)
NIXPKGS_REV=$(nix eval --impure --raw --expr \
  "let l = builtins.fromJSON (builtins.readFile \"$WT/flake.lock\"); in (builtins.getAttr l.nodes.root.inputs.nixpkgs l.nodes).locked.rev" \
  2>/dev/null || true)

echo ""
phase "Update summary:"
echo "      target : nixpkgs ${NIXPKGS_REV:0:12} (settle -${CHOSEN_DAYS}d from HEAD)"
echo "      fetch  : ${FETCH_LINE:-cache}"
echo "      builds : local-only (expected/config-forced); no heavy uncached compiles"

if [ "$DRY" -eq 1 ]; then
  phase "--dry: no commit, no switch."
  exit 0
fi

if ! git diff --quiet || ! git diff --cached --quiet || [ -n "$(git status --porcelain)" ]; then
  git add -u
  MSG="chore(flake): update nixpkgs to ${NIXPKGS_REV:0:12} (cache-warm, -${CHOSEN_DAYS}d)"
  phase "Committing: $MSG"
  git commit -q -m "$MSG" -m "Vault: none (automated nixpkgs input bump)"
else
  phase "No changes to commit (lock already current); nothing to do."
  exit 0
fi

NEW_COMMIT=$(git -C "$WT" rev-parse HEAD)

if [ "$(id -u)" -eq 0 ]; then
  CAP=(systemd-run --scope --collect --quiet -p MemoryMax=22G -p MemorySwapMax=4G --)
elif command -v cage >/dev/null 2>&1; then
  CAP=(cage)
else
  CAP=()
fi

root_failures() {
  awk '/^error: hash mismatch/ { print; next }
       /^error: Cannot build/ { d = $0; getline r; if (r !~ /dependenc/) print d }' "$1"
}

echo ""
phase "Building every derivation first, so all failures show in one run..."
set +e
"${CAP[@]}" nix build --keep-going --no-link "${WT}#nixosConfigurations.${HOST}.config.system.build.toplevel" 2>&1 \
  | tee /tmp/mandragora-update-build.log \
  | grep --line-buffered -E "^(error:|building)"
BRC=${PIPESTATUS[0]}
set -e
if [ "$BRC" -ne 0 ]; then
  FAILURES=$(root_failures /tmp/mandragora-update-build.log)
  echo "==> BUILD FAILED; everything else that failed depends on these:" >&2
  printf '%s\n' "${FAILURES:-(no error lines found)}" | sed 's/^/      /' >&2
  echo "==> Full log: /tmp/mandragora-update-build.log" >&2
  [ "$AUTO" -eq 1 ] && notify_pending "build failed: $(printf '%s' "$FAILURES" | head -3 | tr '\n' ' ')"
  exit 1
fi

NEW_TOPLEVEL=$(nix build --no-link --print-out-paths "${WT}#nixosConfigurations.${HOST}.config.system.build.toplevel" 2>/dev/null) || NEW_TOPLEVEL=""
REBOOT_NEEDED=0
if [ "$ACTION" = switch ] && [ -n "$NEW_TOPLEVEL" ]; then
  for part in kernel kernel-modules; do
    if [ "$(readlink -f "$NEW_TOPLEVEL/$part")" != "$(readlink -f "/run/booted-system/$part")" ]; then
      REBOOT_NEEDED=1
    fi
  done
  if [ "$REBOOT_NEEDED" -eq 1 ]; then
    phase "The kernel or its modules (NVIDIA driver) change: staging with boot, not switch."
    ACTION=boot
  fi
fi

echo ""
phase "Switching ($ACTION) — capped in heavy.slice so a runaway build can't OOM the session..."
set +e
"${CAP[@]}" $SUDO nixos-rebuild "$ACTION" --flake "${WT}#${HOST}" 2>&1 \
  | tee /tmp/mandragora-update-rebuild.log \
  | grep --line-buffered -E "^(error:|building|activating|warning:|Failed|Done\.|nixos-rebuild guard)"
RC=${PIPESTATUS[0]}
set -e

REBUILD_LOG=/tmp/mandragora-update-rebuild.log
if grep -q "^nixos-rebuild guard: verified " "$REBUILD_LOG"; then
  phase "The guard verified the $ACTION (rc=$RC)."
elif grep -q "^Done\. The new configuration is " "$REBUILD_LOG"; then
  PROBLEMS=$(sed -n 's/^nixos-rebuild guard: NOT VERIFIED [^:]*: //p' "$REBUILD_LOG" | head -5 | paste -sd ';' -)
  echo "==> The $ACTION ran but the guard did NOT verify it: ${PROBLEMS:-no detail} (rc=$RC)" >&2
  notify "System update applied but not verified: ${PROBLEMS:-see $REBUILD_LOG}"
  NOTIFIED=1
else
  echo "==> FAILED before activation (rc=$RC). Log: $REBUILD_LOG" >&2
  [ "$AUTO" -eq 1 ] && notify_pending "rebuild failed rc=$RC"
  exit 1
fi
if [ "$REBOOT_NEEDED" -eq 1 ]; then
  phase "Staged for the next boot. Reboot to finish the update; until then the old system keeps running."
  notify "System update staged: reboot to finish (new kernel or NVIDIA driver)."
fi

if git -C "$WT" merge-base --is-ancestor "$MASTER_HEAD" "$NEW_COMMIT" 2>/dev/null \
   && git -C "$FLAKE" update-ref -m "mandragora-update: promote $NEW_COMMIT" \
        refs/heads/master "$NEW_COMMIT" "$MASTER_HEAD" 2>/dev/null; then
  phase "Promoted to master."
else
  phase "Master moved; rebasing onto it..."
  git -C "$WT" fetch "$FLAKE" master >/dev/null 2>&1
  git -C "$WT" rebase FETCH_HEAD || { echo "==> FAILED: rebase conflict in $WT." >&2; KEEP_WT=1; exit 1; }
  NEW_COMMIT=$(git -C "$WT" rev-parse HEAD)
  git -C "$FLAKE" update-ref refs/heads/master "$NEW_COMMIT"
fi

# update-ref moves master but not the main checkout, which then holds the old
# lock as a staged change that the next commit there would land as a revert.
if git -C "$FLAKE" diff --quiet "$NEW_COMMIT^" -- flake.lock 2>/dev/null \
   && git -C "$FLAKE" diff --cached --quiet "$NEW_COMMIT^" -- flake.lock 2>/dev/null; then
  if [ "$(id -u)" -eq 0 ]; then
    runuser -u "$(stat -c %U "$FLAKE")" -- git -C "$FLAKE" checkout HEAD -- flake.lock
  else
    git -C "$FLAKE" checkout HEAD -- flake.lock
  fi
fi

cd "$FLAKE"
ATTEMPTS=${MANDRAGORA_PUSH_ATTEMPTS:-3}
n=0
while true; do
  n=$((n + 1))
  if git fetch origin >/dev/null 2>&1 && \
     [ "$(git rev-list --count HEAD..origin/master 2>/dev/null || echo 0)" -gt 0 ]; then
    if ! git pull --rebase --autostash origin master; then
      if [ "$AUTO" -eq 1 ]; then
        echo "==> WARNING: origin diverged; leaving local master ahead (origin syncs on next interactive run)." >&2
        break
      fi
      echo "==> push rebase conflict." >&2; exit 1
    fi
  fi
  phase "Pushing (attempt $n/$ATTEMPTS)..."
  if git push; then break; fi
  if [ "$n" -ge "$ATTEMPTS" ]; then
    if [ "$AUTO" -eq 1 ]; then
      echo "==> WARNING: push failed under --auto; switch succeeded and local master is updated. Origin syncs on next interactive run." >&2
      break
    fi
    echo "==> FAILED: push rejected after $n attempts." >&2; exit 1
  fi
done

rm -f "$STATUSDIR/pending.txt" 2>/dev/null || true
phase "Done. nixpkgs now ${NIXPKGS_REV:0:12}."
