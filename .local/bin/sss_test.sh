#!/usr/bin/env bash
# Runs sss against a throwaway repo and key.
# $1 is the sss to test, $2 the mandragora-sops-decrypt.sh it calls through sudo.
set -euo pipefail

sss=$1 helper=$2
work=$(mktemp -d)
trap 'tmux -L "sss-test-$$" kill-server 2>/dev/null || true; kill $(jobs -p) 2>/dev/null || true; rm -rf "$work"' EXIT
export HOME=$work/home MANDRAGORA_REPO=$work/repo
mkdir -p "$HOME" "$work/bin" "$MANDRAGORA_REPO/secrets/vps" "$MANDRAGORA_REPO/nix"

age-keygen -o "$work/key" 2>/dev/null
recipient=$(age-keygen -y "$work/key")

# Stands in for the password prompt: only a test that allows it gets the key.
cat > "$work/bin/sudo" <<FAKE
#!$BASH
[[ -e "$work/password-known" ]] || { echo "sudo: a password is required" >&2; exit 1; }
case "\$1" in
  -v) exit 0 ;;
  mandragora-sops-decrypt) shift; AGE_KEY_FILE="$work/key" exec bash "$helper" "\$@" ;;
  SOPS_AGE_KEY_FILE=*) shift; SOPS_AGE_KEY_FILE="$work/key" exec "\$@" ;;
esac
echo "sudo: unexpected: \$*" >&2
exit 1
FAKE
chmod +x "$work/bin/sudo"
# An editor that shows the file and leaves, so no test can wait on a real one.
printf '#!%s\ncat "$1"\n' "$BASH" > "$work/bin/show"
chmod +x "$work/bin/show"
export PATH=$work/bin:$PATH
export SOPS_EDITOR=$work/bin/show

cd "$MANDRAGORA_REPO"
git init -q .
printf 'creation_rules:\n  - path_regex: secrets/.*\\.yaml$\n    age: %s\n' "$recipient" > .sops.yaml
printf 'user:\n  password: hash\nage_backup:\n  lifeboat_key: boat\n' \
  | sops --config .sops.yaml encrypt --input-type yaml --output-type yaml \
      --filename-override secrets/secrets.yaml /dev/stdin > secrets/secrets.yaml
printf 'KEY=v\n' \
  | sops --config .sops.yaml encrypt --input-type dotenv --output-type yaml \
      --filename-override secrets/vps/site.yaml /dev/stdin > secrets/vps/site.yaml
echo 'sops.secrets."github/token" = { };' > nix/a.nix
git add .
git config user.email test@example.com
git config user.name sss-test

fail() { echo "FAIL: $*" >&2; exit 1; }
is() { [[ "$2" == "$3" ]] || fail "$1: expected '$3', got '$2'"; }
# refused <what> <the reason it must give> <command...>
refused() {
  local what=$1 why=$2
  shift 2
  if "$@" >"$work/out" 2>&1 </dev/null; then fail "$what was allowed"; fi
  grep -qF -- "$why" "$work/out" || fail "$what failed for another reason: $(cat "$work/out")"
}
typed() { script -qec "$1" /dev/null <<<"$2" >"$work/out" 2>&1; }

is "names" "$("$sss" ls | tr '\n' ' ')" "age_backup/lifeboat_key user/password vps/site "

# Without the password: add and replace work, reading does not.
out=$(echo old-token | "$sss" set github/token)
[[ "$out" == created* && "$out" != *"nothing in nix/"* ]] || fail "first set said: $out"
out=$(echo new-token | "$sss" set github/token)
[[ "$out" == replaced* ]] || fail "replace said: $out"
out=$(echo first | "$sss" set shop/api_key)
[[ "$out" == created* && "$out" == *"nothing in nix/ declares it"* ]] || fail "add said: $out"
refused "get without the password" "a password is required" "$sss" get github/token
! grep -rq 'old-token\|new-token\|first' secrets || fail "plain text reached the disk"
is "leftovers" "$(find secrets -name '.sss.*')" ""
git ls-files --error-unmatch secrets/store/shop/api_key.yaml >/dev/null || fail "new file is not staged"

refused "an empty value" "empty value" "$sss" set shop/empty
refused "a value on the command line" "never goes on the command line" "$sss" set shop/api_key value
refused "a path escape" "bad name" bash -c "echo x | '$sss' set ../../x"
refused "the login password" "can lock you out" bash -c "echo x | '$sss' set user/password"
refused "the recovery key" "can lock you out" bash -c "echo x | '$sss' set age_backup/lifeboat_key"
refused "deleting the recovery key" "can lock you out" "$sss" rm age_backup/lifeboat_key
refused "a VPS file" "whole VPS env file" bash -c "echo x | '$sss' set vps/site"
refused "rm without a terminal" "needs a terminal" "$sss" rm shop/api_key
is "names after refusals" "$("$sss" ls | tr '\n' ' ')" "age_backup/lifeboat_key github/token shop/api_key user/password vps/site "

typed "'$sss' rm shop/api_key" y && fail "rm without the password was allowed"
grep -q 'a password is required' "$work/out" || fail "rm failed for another reason: $(cat "$work/out")"
is "names after rm without the password" "$("$sss" ls | tr '\n' ' ')" "age_backup/lifeboat_key github/token shop/api_key user/password vps/site "

touch "$work/password-known"
is "replaced value" "$("$sss" get github/token)" new-token
is "added value" "$("$sss" get shop/api_key)" first
is "untouched value" "$("$sss" get user/password)" hash
printf 'a\nb\n' | "$sss" set shop/file >/dev/null
is "VPS file" "$("$sss" get vps/site)" "KEY: v"
is "multi-line value" "$("$sss" get shop/file; echo .)" $'a\nb\n.'

typed "'$sss' rm shop/file" n || true
"$sss" ls | grep -qx shop/file || fail "answering n deleted it"
typed "'$sss' rm github/token" y || fail "rm: $(cat "$work/out")"
grep -q 'still used there' "$work/out" || fail "rm did not warn about the nix use"
is "names after rm" "$("$sss" ls | tr '\n' ' ')" "age_backup/lifeboat_key shop/api_key shop/file user/password vps/site "
is "neighbour after rm" "$("$sss" get user/password)" hash

# A name in both files is an error, not a silent winner.
cp secrets/secrets.yaml "$work/before"
SOPS_AGE_KEY_FILE=$work/key sops set secrets/secrets.yaml '["shop"]["api_key"]' '"stale"'
refused "a name in both files" "is in both" "$sss" get shop/api_key
: > secrets/secrets.yaml
refused "the login password once its file is wiped" "empty or gone" bash -c "echo x | '$sss' set user/password"
cp "$work/before" secrets/secrets.yaml

# Nothing goes on screen while OBS records. obs is a copy of bash under that name.
cp "$BASH" "$work/bin/obs"
mkfifo "$work/hold"
"$work/bin/obs" -c "read -r < '$work/hold'" &
obs=$!
logs=$HOME/.config/obs-studio/logs
mkdir -p "$logs"
echo '==== Recording Start ====' > "$logs/now.txt"
refused "get while recording" "OBS is recording" "$sss" get shop/api_key
refused "edit while recording" "OBS is recording" "$sss" edit shop/api_key
echo '==== Recording Stop ====' >> "$logs/now.txt"
is "get after the recording" "$("$sss" get shop/api_key)" first
kill "$obs"

# The picker, key by key, on a private tmux server.
export TERM=xterm-256color LC_ALL=C.UTF-8
tm() { env -u TMUX tmux -L "sss-test-$$" -f /dev/null "$@"; }
screen() { tm capture-pane -pt t 2>/dev/null; }
see() {
  local i
  for ((i = 0; i < 100; i++)); do
    if screen | grep -qF -- "$1"; then return 0; fi
    sleep 0.1
  done
  fail "the picker never showed '$1': $(screen)"
}
# pick <search> <how many match> <key>; a key sent before the list is filtered
# would act on whatever is under the cursor then.
pick() {
  tm kill-server 2>/dev/null || true
  tm new-session -d -s t -x 150 -y 20 "'$sss'; echo; echo over; read -r"
  see 'enter edit'
  tm send-keys -t t "$1"
  see "secret> $1"
  see " $2/$("$sss" ls | wc -l) "
  tm send-keys -t t "$3"
}
pick shop/api 1 C-v
see first
pick shop/api 1 C-r
see 'value for shop/api_key'
tm send-keys -t t second Enter
see 'replaced shop/api_key'
is "value replaced in the picker" "$("$sss" get shop/api_key)" second
pick nothing-like-it 0 C-n
see 'name (like'
tm send-keys -t t new/one Enter
see 'value for new/one'
tm send-keys -t t third Enter
see 'created new/one'
is "value added in the picker" "$("$sss" get new/one)" third
pick shop/api 1 Enter
see 'api_key: second'
pick new/one 1 C-d
see 'delete new/one?'
tm send-keys -t t y Enter
see 'deleted new/one'
is "names after the picker" "$("$sss" ls | tr '\n' ' ')" "age_backup/lifeboat_key shop/api_key shop/file user/password vps/site "

echo "sss: all checks passed"
