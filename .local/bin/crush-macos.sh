#!/usr/bin/env bash
# `crush` on the Mac: offers to download the local model the first time, starts
# its server if it is not running, then opens Crush. The variables come from
# nix/hosts/mandragora-macos/local-model.nix.
: "${CRUSH_BIN:?}" "${LLAMA_SERVER:?}" "${MODEL_DIR:?}" "${MODEL_URL:?}" "${MODEL_FILES:?}" "${MODEL_PRESET:?}" "${MODEL_PORT:?}" "${MODEL_LOG:?}"
# Apple's curl trusts the system keychain, where a managed Mac keeps the
# company's certificates; the one from Nix does not.
curl=${MODEL_CURL:-/usr/bin/curl}

case "${1:-}" in
  "" | run) ;;
  -h | --help | -v | --version) exec "$CRUSH_BIN" "$@" ;;
  -*) ;;
  *) exec "$CRUSH_BIN" "$@" ;;
esac

die() {
  echo "$*" >&2
  exit 1
}

missing=0
while read -r name size _; do
  [ -e "$MODEL_DIR/$name" ] && continue
  have=$(stat -c %s "$MODEL_DIR/$name.part" 2>/dev/null || echo 0)
  missing=$((missing + size - have))
done <<<"$MODEL_FILES"

download() {
  local name size sha part free
  mkdir -p "$MODEL_DIR"
  exec 9>"$MODEL_DIR/.lock"
  flock -n 9 || die "Another window is already downloading the model."
  free=$(($(df -Pk "$MODEL_DIR" | awk 'NR == 2 { print $4 }') * 1024))
  [ $((free - missing)) -ge 20000000000 ] ||
    die "Not enough disk space: it needs $((missing / 1000000000)) GB and must leave 20 GB free, and the disk has $((free / 1000000000)) GB."
  while read -r name size sha; do
    [ -e "$MODEL_DIR/$name" ] && continue
    part=$MODEL_DIR/$name.part
    if [ "$(stat -c %s "$part" 2>/dev/null || echo 0)" -lt "$size" ]; then
      echo "$name"
      "$curl" --fail --location --progress-bar --continue-at - --output "$part" "$MODEL_URL/$name" ||
        die "The download stopped. Run crush again and it continues from here."
    fi
    echo "Checking the file..."
    if [ "$(sha256sum "$part" | cut -d' ' -f1)" != "$sha" ]; then
      rm "$part"
      die "$name arrived damaged, so it was deleted. Run crush again to download it again."
    fi
    mv "$part" "$MODEL_DIR/$name"
  done <<<"$MODEL_FILES"
  exec 9>&-
}

if [ "$missing" -gt 0 ]; then
  [ -t 0 ] || die "The local model is not on this Mac yet. Run crush in a terminal to download it."
  read -r -p "The local model is not on this Mac yet. Download it now ($(((missing + 500000000) / 1000000000)) GB)? [y/N] " answer
  case "$answer" in
    [yY]*) download ;;
    *) die "Nothing downloaded. Crush needs the model, so it did not open." ;;
  esac
fi

answers() { "$curl" --fail --silent --max-time 2 --output /dev/null "http://127.0.0.1:$MODEL_PORT/health"; }

# A server from before the last nrs still has the old settings.
for pid in $(pgrep -f "llama-server .*--port $MODEL_PORT " || true); do
  case "$(ps -ww -o args= -p "$pid")" in
    *"$MODEL_PRESET"*) ;;
    *)
      kill "$pid" || true
      while kill -0 "$pid" 2>/dev/null; do sleep 0.2; done
      ;;
  esac
done

if ! answers; then
  mkdir -p "$(dirname "$MODEL_LOG")"
  # Job control gives the server its own process group, so Ctrl-C here does not
  # reach it. It holds no model until a question comes and lets go when idle.
  (
    set -m
    nohup "$LLAMA_SERVER" --host 127.0.0.1 --port "$MODEL_PORT" --offline --no-ui \
      --models-preset "$MODEL_PRESET" --models-max 1 </dev/null >"$MODEL_LOG" 2>&1 &
  )
  for _ in $(seq 75); do
    answers && break
    sleep 0.2
  done
  answers || die "The local model's server did not start. Its log: $MODEL_LOG"
fi

exec "$CRUSH_BIN" "$@"
