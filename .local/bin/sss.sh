#!/usr/bin/env bash
set -euo pipefail

MAIN_REPO=/etc/nixos/mandragora
OBS_LOG_DIR="${HOME}/.config/obs-studio/logs"

# Holds only what a wrong value would lock the operator out with: the login
# password and the recovery key. Every other secret has a file in STORE.
LOCKOUT_FILE=secrets/secrets.yaml
STORE=secrets/store

usage() {
  cat <<'USAGE'
sss                 pick a secret, then edit, replace, show, delete or add one
sss ls              list every secret by name (no password)
sss set <name>      add or replace; value from stdin or a hidden prompt (no password)
sss edit [<name>]   open in the editor (password)
sss get <name>      print the value (password)
sss rm <name>       delete, after a confirmation (password)

Names look like github/personal_access_token. Each secret has its own file,
secrets/store/<name>.yaml. secrets/secrets.yaml holds only the login password and
the recovery key, which `set` and `rm` refuse: losing one locks you out.
USAGE
}

die() {
  echo "sss: $*" >&2
  exit 1
}

# In a worktree of the repo, act on that worktree; anywhere else, on the main one.
find_repo() {
  local common main
  if [[ -n "${MANDRAGORA_REPO:-}" ]]; then
    echo "$MANDRAGORA_REPO"
    return
  fi
  main=$(git -C "$MAIN_REPO" rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)
  common=$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)
  if [[ -n "$common" && -n "$main" && "$common" -ef "$main" ]]; then
    git rev-parse --show-toplevel
  else
    echo "$MAIN_REPO"
  fi
}

obs_running() {
  local pid
  for pid in $(pgrep -x obs 2>/dev/null) $(pgrep -x .obs-wrapped 2>/dev/null); do
    [[ -n "$pid" ]] && return 0
  done
  for pid in /proc/[0-9]*; do
    [[ "$(readlink "$pid/exe" 2>/dev/null)" == */bin/obs ]] && return 0
  done
  return 1
}

obs_recording_status() {
  obs_running || return 1
  [[ -d "$OBS_LOG_DIR" ]] || return 1

  local log
  log=$(find "$OBS_LOG_DIR" -maxdepth 1 -type f -name '*.txt' -printf '%T@\t%p\n' 2>/dev/null \
        | sort -rn | head -1 | cut -f2-)
  [[ -n "$log" && -f "$log" ]] || return 1

  local last
  last=$(grep -E '==== Recording (Start|Stop)' "$log" | tail -1)
  [[ "$last" == *"Recording Start"* ]] || return 1

  local file_line
  file_line=$(grep -E "Writing .* file '" "$log" | tail -1)
  if [[ "$file_line" =~ \'([^\']+)\' ]]; then
    echo "${BASH_REMATCH[1]}"
  else
    echo "unknown output file"
  fi
  return 0
}

refuse_while_recording() {
  local hit
  if hit=$(obs_recording_status); then
    echo "sss: OBS is recording (${hit}) — refusing to put a secret on screen." >&2
    echo "     Stop the recording in OBS first, then re-run sss." >&2
    exit 1
  fi
}

# AGE_KEY is set by nix/modules/user/sss.nix, from the path sops-nix uses.
root_sops() {
  sudo SOPS_AGE_KEY_FILE="$AGE_KEY" sops "$@"
}

decrypt_as() {
  sudo mandragora-sops-decrypt yaml "$1" "$2"
}

valid_name() {
  [[ "$1" =~ ^[A-Za-z0-9_-]+(/[A-Za-z0-9_-]+)*$ ]]
}

# name <TAB> file relative to the repo. sops leaves key names in the clear.
list_secrets() {
  local file name
  {
    if [[ -d "$STORE" ]]; then
      find "$STORE" -type f -name '*.yaml' | while IFS= read -r file; do
        name=${file#"$STORE"/}
        printf '%s\t%s\n' "${name%.yaml}" "$file"
      done
    fi
    # shellcheck disable=SC2016
    yq -r --arg file "$LOCKOUT_FILE" \
      'del(.sops) | paths(scalars) | map(tostring) | join("/") + "\t" + $file' "$LOCKOUT_FILE"
    for file in secrets/vps/*.yaml; do
      [[ -f "$file" ]] || continue
      name=${file#secrets/}
      printf '%s\t%s\n' "${name%.yaml}" "$file"
    done
  } | sort
}

file_of() {
  list_secrets | awk -F'\t' -v name="$1" '$1 == name { print $2 }'
}

require_file() {
  local file
  file=$(file_of "$1")
  [[ -n "$file" ]] || die "no secret named '$1' (see: sss ls)"
  [[ "$file" != *$'\n'* ]] || die "$1 is in both $LOCKOUT_FILE and $STORE: take it out of the first with 'sss edit'"
  echo "$file"
}

refuse_lockout() { # $1 = name, $2 = its file
  [[ "$2" != "$LOCKOUT_FILE"* ]] || die "$1 can lock you out: change it with 'sss edit $1'"
}

refuse_vps() {
  [[ "$1" != vps/* ]] || die "$1 is a whole VPS env file: change it with 'sss edit $1'"
}

# Commit only the file this command touched, so another agent's staged work
# never rides along. A failed commit (no identity, a hook refusal) must not
# hide that the value was stored, so it is reported, not fatal.
commit_secret() {
  local verb=$1 name=$2 file=$3 err
  if err=$(git commit -q -m "chore(secrets): $verb $name" -- "$file" 2>&1); then
    return 0
  fi
  echo "sss: stored $name but the commit failed; commit it by hand:" >&2
  echo "$err" >&2
}

cmd_set() {
  local name=$1 current file tmp value
  valid_name "$name" || die "bad name '$name': use letters, digits, _ and -, with / between parts"
  refuse_vps "$name"
  current=$(file_of "$name")
  refuse_lockout "$name" "$current"

  file="$STORE/$name.yaml"
  mkdir -p "$(dirname "$file")"
  tmp=$(mktemp "$(dirname "$file")/.sss.XXXXXX")
  # shellcheck disable=SC2064
  trap "rm -f '$tmp'" EXIT

  # The newline that echo adds to a one-line value is dropped; a multi-line
  # value (a key file, an rclone config) is stored exactly as given.
  # shellcheck disable=SC2016
  local wrap='
    (if rtrimstr("\n") | contains("\n") then . else rtrimstr("\n") end) as $value
    | if $value == "" then error("empty value")
      elif $value | contains("\ufffd") then error("value is not text")
      else null | setpath($name / "/"; $value) end'

  encrypt() {
    jq -Rs --arg name "$name" "$wrap" \
      | sops --config .sops.yaml encrypt --input-type json --output-type yaml \
          --filename-override "$file" /dev/stdin > "$tmp"
  }

  if [[ -t 0 ]]; then
    read -rsp "value for $name (hidden): " value
    echo >&2
    printf '%s' "$value" | encrypt || die "nothing stored"
  else
    encrypt || die "nothing stored"
  fi

  local verb=created
  [[ -z "$current" ]] || verb=replaced
  chmod 644 "$tmp"
  mv -f "$tmp" "$file"
  git add -- "$file"
  commit_secret "$verb" "$name" "$file"
  echo "$verb $name ($PWD/$file); live after the next switch"
  if ! git grep -qF "\"$name\"" -- 'nix/*.nix'; then
    echo "nothing in nix/ declares it yet: sops.secrets.\"$name\" = { owner = \"m\"; mode = \"0400\"; };"
  fi
}

cmd_edit() {
  local name=${1:-} file=$LOCKOUT_FILE
  [[ -z "$name" ]] || file=$(require_file "$name")
  refuse_while_recording
  root_sops "$file"
  [[ "$name" != vps/* ]] \
    || echo "to send it to the VPS: nix/hosts/mandragora-vps/sync-env.sh --push ${name#vps/}"
}

cmd_get() {
  local name=$1 file
  file=$(require_file "$name")
  refuse_while_recording
  if [[ "$name" == vps/* ]]; then
    decrypt_as yaml "$file"
  else
    # shellcheck disable=SC2016
    decrypt_as json "$file" | jq -j --arg name "$name" 'getpath($name / "/")'
    [[ ! -t 1 ]] || echo
  fi
}

cmd_rm() {
  local name=$1 file reply
  file=$(require_file "$name")
  refuse_vps "$name"
  refuse_lockout "$name" "$file"
  [[ -t 0 ]] || die "rm asks for a confirmation, so it needs a terminal"
  if git --no-pager grep --color=never -nF "\"$name\"" -- 'nix/*.nix' >&2; then
    echo "^ still used there: the next build fails until those lines go" >&2
  fi
  read -rp "delete $name? [y/N] " reply
  [[ "$reply" == [yY] ]] || die "kept"
  sudo -v || die "kept"
  git rm -qf --ignore-unmatch -- "$file"
  rm -f -- "$file"
  commit_secret deleted "$name" "$file"
  echo "deleted $name"
}

cmd_pick() {
  local out key name
  [[ -t 0 && -t 1 ]] || { usage; exit 1; }
  out=$(list_secrets | fzf --delimiter='\t' --with-nth=1 --accept-nth=1 --layout=reverse \
    --prompt='secret> ' --query="${1:-}" --expect=ctrl-n,ctrl-r,ctrl-v,ctrl-d \
    --header='enter edit · ctrl-r replace · ctrl-v show · ctrl-d delete · ctrl-n new') || [[ -n "$out" ]] || exit 0
  key=$(sed -n 1p <<<"$out")
  name=$(sed -n 2p <<<"$out")
  if [[ "$key" == ctrl-n ]]; then
    read -rp 'name (like github/token): ' name
    [[ -z "$(file_of "$name")" ]] || die "$name exists already: replace it with ctrl-r"
    cmd_set "$name"
    return
  fi
  [[ -n "$name" ]] || exit 0
  case "$key" in
    ctrl-r) cmd_set "$name" ;;
    ctrl-v) cmd_get "$name" ;;
    ctrl-d) cmd_rm "$name" ;;
    *) cmd_edit "$name" ;;
  esac
}

one_name() {
  [[ $# -eq 2 ]] || die "usage: sss $1 <name>  (a value never goes on the command line)"
}

cd "$(find_repo)"
# Without it, nothing would mark its names as the ones to refuse.
[[ -s "$LOCKOUT_FILE" ]] || die "$LOCKOUT_FILE is empty or gone; bring it back with: git -C $PWD restore --staged --worktree $LOCKOUT_FILE"

case "${1:-}" in
  '') cmd_pick ;;
  ls | list) list_secrets | cut -f1 ;;
  set) one_name "$@"; cmd_set "$2" ;;
  get) one_name "$@"; cmd_get "$2" ;;
  rm) one_name "$@"; cmd_rm "$2" ;;
  edit) [[ $# -le 2 ]] || die "usage: sss edit [<name>]"; cmd_edit "${2:-}" ;;
  -h | --help | help) usage ;;
  *) [[ $# -eq 1 ]] || { usage >&2; exit 1; }; cmd_pick "$1" ;;
esac
