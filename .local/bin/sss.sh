#!/usr/bin/env bash
set -euo pipefail

MAIN_REPO=/etc/nixos/mandragora
OBS_LOG_DIR="${HOME}/.config/obs-studio/logs"

# A wrong value here locks the operator out of the machine or out of recovery.
EDIT_ONLY=(user/password age_backup/lifeboat_key)

usage() {
  cat <<'USAGE'
sss                 pick a secret, then edit, replace, show, delete or add one
sss ls              list every secret by name (no password)
sss set <name>      add or replace; value from stdin or a hidden prompt (no password)
sss edit [<name>]   open in the editor (password)
sss get <name>      print the value (password)
sss rm <name>       delete, after a confirmation (password)

Names look like github/personal_access_token. A set value lives in its own file,
secrets/store/<name>.yaml, and wins over the same name in secrets/secrets.yaml.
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

index_of() {
  jq -rn --arg name "$1" '$name / "/" | map("[" + tojson + "]") | join("")'
}

# name <TAB> file relative to the repo. sops leaves key names in the clear.
list_secrets() {
  local file name
  {
    if [[ -d secrets/store ]]; then
      find secrets/store -type f -name '*.yaml' | sort | while IFS= read -r file; do
        name=${file#secrets/store/}
        printf '%s\t%s\n' "${name%.yaml}" "$file"
      done
    fi
    for file in secrets/*.yaml; do
      [[ -f "$file" ]] || continue
      # shellcheck disable=SC2016
      yq -r --arg file "$file" \
        'del(.sops) | paths(scalars) | map(tostring) | join("/") + "\t" + $file' "$file"
    done
    for file in secrets/vps/*.yaml; do
      [[ -f "$file" ]] || continue
      name=${file#secrets/}
      printf '%s\t%s\n' "${name%.yaml}" "$file"
    done
  } | awk -F'\t' '!seen[$1]++' | sort
}

file_of() {
  list_secrets | awk -F'\t' -v name="$1" '$1 == name { print $2 }'
}

require_file() {
  local file
  file=$(file_of "$1")
  [[ -n "$file" ]] || die "no secret named '$1' (see: sss ls)"
  echo "$file"
}

refuse_vps() {
  [[ "$1" != vps/* ]] || die "$1 is a whole VPS env file: change it with 'sss edit $1'"
}

cmd_set() {
  local name=$1 protected file tmp value
  valid_name "$name" || die "bad name '$name': use letters, digits, _ and -, with / between parts"
  refuse_vps "$name"
  for protected in "${EDIT_ONLY[@]}"; do
    [[ "$name" != "$protected" ]] || die "$name can lock you out: change it with 'sss edit $name'"
  done

  file="secrets/store/$name.yaml"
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

  local verb=added
  [[ -z "$(file_of "$name")" ]] || verb=replaced
  chmod 644 "$tmp"
  mv -f "$tmp" "$file"
  git add -- "$file"
  echo "$verb $name ($PWD/$file); live after the next switch"
  if ! git grep -qF "\"$name\"" -- 'nix/*.nix'; then
    echo "nothing in nix/ declares it yet: sops.secrets.\"$name\" = { owner = \"m\"; mode = \"0400\"; };"
  fi
}

cmd_edit() {
  local name=${1:-} file=secrets/secrets.yaml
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
  [[ -t 0 ]] || die "rm asks for a confirmation, so it needs a terminal"
  if git --no-pager grep --color=never -nF "\"$name\"" -- 'nix/*.nix' >&2; then
    echo "^ still used there: the next build fails until those lines go" >&2
  fi
  read -rp "delete $name? [y/N] " reply
  [[ "$reply" == [yY] ]] || die "kept"
  sudo -v || die "kept"
  # A stored value can hide an older one in secrets.yaml, so go on until none is left.
  while [[ -n "$file" ]]; do
    if [[ "$file" == secrets/store/* ]]; then
      git rm -qf --ignore-unmatch -- "$file"
      rm -f -- "$file"
    else
      root_sops unset "$file" "$(index_of "$name")"
      git add -- "$file"
    fi
    file=$(file_of "$name")
  done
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
