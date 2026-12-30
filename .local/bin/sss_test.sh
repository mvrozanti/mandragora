#!/usr/bin/env bash
# Runs sss against a throwaway repo and key. $1 is the sss to test.
set -euo pipefail

sss=$1
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export HOME=$work/home MANDRAGORA_REPO=$work/repo
mkdir -p "$HOME" "$work/bin" "$MANDRAGORA_REPO/secrets/vps" "$MANDRAGORA_REPO/nix"

age-keygen -o "$work/key" 2>/dev/null
recipient=$(age-keygen -y "$work/key")

# Stands in for the password prompt: only a test that allows it gets the key.
cat > "$work/bin/sudo" <<FAKE
#!$BASH
[[ -e "$work/password-known" ]] || { echo "sudo: a password is required" >&2; exit 1; }
shift
SOPS_AGE_KEY_FILE="$work/key" exec "\$@"
FAKE
chmod +x "$work/bin/sudo"
export PATH=$work/bin:$PATH

cd "$MANDRAGORA_REPO"
git init -q .
printf 'creation_rules:\n  - path_regex: secrets/.*\\.yaml$\n    age: %s\n' "$recipient" > .sops.yaml
printf 'github:\n  token: old-token\nuser:\n  password: hash\n' \
  | sops --config .sops.yaml encrypt --input-type yaml --output-type yaml \
      --filename-override secrets/secrets.yaml /dev/stdin > secrets/secrets.yaml
printf 'KEY=v\n' \
  | sops --config .sops.yaml encrypt --input-type dotenv --output-type yaml \
      --filename-override secrets/vps/site.yaml /dev/stdin > secrets/vps/site.yaml
echo 'sops.secrets."github/token" = { };' > nix/a.nix
git add .

fail() { echo "FAIL: $*" >&2; exit 1; }
is() { [[ "$2" == "$3" ]] || fail "$1: expected '$3', got '$2'"; }
refused() { local what=$1; shift; if "$@" >"$work/out" 2>&1 </dev/null; then fail "$what was allowed"; fi; }
typed() { script -qec "$1" /dev/null <<<"$2" >"$work/out" 2>&1; }

is "names" "$("$sss" ls | tr '\n' ' ')" "github/token user/password vps/site "

# Without the password: add and replace work, reading does not.
out=$(echo new-token | "$sss" set github/token)
[[ "$out" == replaced* ]] || fail "replace said: $out"
out=$(echo first | "$sss" set shop/api_key)
[[ "$out" == added* && "$out" == *"nothing in nix/ declares it"* ]] || fail "add said: $out"
refused "get without the password" "$sss" get github/token
! grep -rq 'new-token\|first' secrets || fail "plain text reached the disk"
is "leftovers" "$(find secrets -name '.sss.*')" ""
git ls-files --error-unmatch secrets/store/shop/api_key.yaml >/dev/null || fail "new file is not staged"

refused "an empty value" "$sss" set shop/empty
refused "a value on the command line" "$sss" set shop/api_key value
refused "a path escape" bash -c "echo x | '$sss' set ../../x"
refused "the login password" bash -c "echo x | '$sss' set user/password"
refused "a VPS file" bash -c "echo x | '$sss' set vps/site"
refused "rm without a terminal" "$sss" rm shop/api_key
is "names after refusals" "$("$sss" ls | tr '\n' ' ')" "github/token shop/api_key user/password vps/site "

touch "$work/password-known"
is "replaced value" "$("$sss" get github/token)" new-token
is "added value" "$("$sss" get shop/api_key)" first
is "untouched value" "$("$sss" get user/password)" hash
printf 'a\nb\n' | "$sss" set shop/file >/dev/null
is "multi-line value" "$("$sss" get shop/file; echo .)" $'a\nb\n.'

typed "'$sss' rm shop/file" n || true
"$sss" ls | grep -qx shop/file || fail "answering n deleted it"
typed "'$sss' rm github/token" y || fail "rm: $(cat "$work/out")"
grep -q 'still used there' "$work/out" || fail "rm did not warn about the nix use"
is "names after rm" "$("$sss" ls | tr '\n' ' ')" "shop/api_key shop/file user/password vps/site "
is "neighbour after rm" "$("$sss" get user/password)" hash

echo "sss: all checks passed"
