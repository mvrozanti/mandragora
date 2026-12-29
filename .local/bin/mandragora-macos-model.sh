#!/usr/bin/env bash
# Runs under launchd (nix/hosts/mandragora-macos/local-model.nix): downloads the
# model once, then serves it on localhost. launchd restarts it when it exits, and
# the download resumes from the partial file.
: "${MODEL_DIR:?}" "${MODEL_URL:?}" "${MODEL_FILES:?}" "${MODEL_PRESET:?}" "${MODEL_PORT:?}"
# Apple's curl trusts the system keychain, where a managed Mac keeps the
# company's certificates; the one from Nix does not.
curl=${MODEL_CURL:-/usr/bin/curl}

say() { printf '%s %s\n' "$(date '+%F %T')" "$*"; }

# Not being able to show a notification must not stop the download.
note() { notify-send "Local model" "$1" || true; }

retry_later() {
  local tries wait
  tries=$(cat "$MODEL_DIR/.tries" 2>/dev/null || echo 0)
  echo $((tries + 1)) >"$MODEL_DIR/.tries"
  wait=$((30 * 2 ** (tries < 7 ? tries : 7)))
  wait=$((wait + RANDOM % (wait / 3)))
  say "$* Trying again in ${wait}s."
  sleep "$wait"
  exit 1
}

mkdir -p "$MODEL_DIR"
fetched=0
while read -r name size sha; do
  file=$MODEL_DIR/$name
  [ -e "$file" ] && continue
  part=$file.part
  have=$(stat -c %s "$part" 2>/dev/null || echo 0)
  free=$(($(df -Pk "$MODEL_DIR" | awk 'NR == 2 { print $4 }') * 1024))
  if [ $((free - (size - have))) -lt 20000000000 ]; then
    [ -e "$MODEL_DIR/.tries" ] || note "Not enough disk space to download it."
    retry_later "$name needs $(((size - have) / 1000000000)) GB more and must leave 20 GB free; the disk has $((free / 1000000000)) GB."
  fi
  if [ "$have" -lt "$size" ]; then
    [ "$fetched$have" != 00 ] || note "Downloading in the background."
    fetched=1
    say "downloading $name, $((size / 1000000)) MB, starting at $((have / 1000000)) MB"
    "$curl" --fail --location --silent --show-error --continue-at - --output "$part" "$MODEL_URL/$name" ||
      retry_later "The download of $name stopped."
  fi
  say "checking $name"
  if [ "$(sha256sum "$part" | cut -d' ' -f1)" != "$sha" ]; then
    rm "$part"
    retry_later "$name arrived damaged, so it was deleted."
  fi
  mv "$part" "$file"
done <<<"$MODEL_FILES"
rm -f "$MODEL_DIR/.tries"
[ "$fetched" = 0 ] || note "Ready. Run crush in a project folder."

say "serving on 127.0.0.1:$MODEL_PORT"
exec llama-server --host 127.0.0.1 --port "$MODEL_PORT" --offline --no-ui \
  --models-preset "$MODEL_PRESET" --models-max 1
