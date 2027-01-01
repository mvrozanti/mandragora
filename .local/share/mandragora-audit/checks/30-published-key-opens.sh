# shellcheck shell=bash
set -uo pipefail
. "$AUDIT_HOME/lib/common.sh"

CHECK="${AUDIT_NAME:-published-key-opens}"
KEY="$MANDRAGORA_REPO/nix/hosts/mandragora-vps/compose/gpg/app/static/pubkey.asc"

# Only the desktop holds the private half, so no other machine can answer this.
if [ "$(uname -n)" != "${AUDIT_KEY_HOST:-mandragora}" ]; then
  audit_pass "$CHECK" "skipped: the private key lives on the desktop"
  exit 0
fi

sender=$(mktemp -d)
trap 'gpgconf --homedir "$sender" --kill all 2>/dev/null; rm -rf "$sender"' EXIT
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
