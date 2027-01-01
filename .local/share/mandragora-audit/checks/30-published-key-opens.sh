# shellcheck shell=bash
set -uo pipefail
. "$AUDIT_HOME/lib/common.sh"

CHECK="${AUDIT_NAME:-published-key-opens}"
KEY_REL="nix/hosts/mandragora-vps/compose/gpg/app/static/pubkey.asc"
KEY="$MANDRAGORA_REPO/$KEY_REL"

# Only the desktop holds the private half, so no other machine can answer this.
if [ "$(uname -n)" != "${AUDIT_KEY_HOST:-mandragora}" ]; then
  audit_pass "$CHECK" "skipped: the private key lives on the desktop"
  exit 0
fi

sender=$(mktemp -d)
trap 'gpgconf --homedir "$sender" --kill all 2>/dev/null; rm -rf "$sender"' EXIT
# The page serves master's key. A branch that leaves the key alone may have been
# cut before the key was replaced, and its old copy says nothing about the page.
if base=$(git -C "$MANDRAGORA_REPO" merge-base HEAD refs/heads/master 2>/dev/null) \
  && git -C "$MANDRAGORA_REPO" diff --quiet "$base" -- "$KEY_REL" 2>/dev/null \
  && git -C "$MANDRAGORA_REPO" show "refs/heads/master:$KEY_REL" >"$sender/pubkey.asc" 2>/dev/null; then
  KEY="$sender/pubkey.asc"
fi
said="sent at $(date +%s%N)"
letter=$(printf '%s' "$said" | timeout 20 gpg --homedir "$sender" --batch --quiet --trust-model always --armor --encrypt --recipient-file "$KEY" 2>"$sender/why")
# "error" makes a key behind a passphrase fail here instead of opening a prompt.
heard=$(printf '%s\n' "$letter" | timeout 20 gpg --batch --quiet --pinentry-mode error --decrypt 2>>"$sender/why")

if [ -n "$letter" ] && [ "$heard" = "$said" ]; then
  audit_pass "$CHECK" "this keyring opens what the key on gpg.mvr.ac encrypts"
  exit 0
fi
sed 's/^/    /' "$sender/why" >&2
audit_fail "$CHECK" "this keyring can't open what the key on gpg.mvr.ac encrypts, so every message sent there would be lost"
exit 1
