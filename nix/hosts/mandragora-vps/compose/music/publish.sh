#!/usr/bin/env bash
set -euo pipefail

SITE="${MUSIC_SITE:-$HOME/Music/.emotion/site}"
VIZ_OUT="${VIZ_OUT:-$HOME/Music/.viz/out}"
REMOTE="${REMOTE:-opc@mandragora-vps}"
REMOTE_DIR="${REMOTE_DIR:-/home/opc/music/static}"

send() { rsync -a --partial --info=stats1 "$@" | grep -E 'files transferred|Total transferred' || true; }

songs() {
  [ -s "$SITE/data/map.json" ] && [ -s "$SITE/data/songs.json" ] \
    || { echo "nothing built at $SITE: run ~/Music/.emotion/map.sh" >&2; exit 1; }
  # Audio before lists: a list that names a file the server lacks is a song that plays nothing.
  for folder in clips songs shapes; do send --exclude='*.part' "$SITE/$folder/" "$REMOTE:$REMOTE_DIR/$folder/"; done
  send "$SITE/data/" "$REMOTE:$REMOTE_DIR/data/"
  for folder in clips songs shapes; do send --exclude='*.part' --delete "$SITE/$folder/" "$REMOTE:$REMOTE_DIR/$folder/"; done
}

analyses() {
  local to="$REMOTE:$REMOTE_DIR/analyses"
  if [ $# -eq 0 ]; then
    send "$VIZ_OUT/tracks/" "$to/tracks/"
    send "$VIZ_OUT/audio/" "$to/audio/"
    return
  fi
  for slug in "$@"; do
    send "$VIZ_OUT/tracks/$slug/" "$to/tracks/$slug/"
    send "$VIZ_OUT/audio/$slug.mp3" "$to/audio/$slug.mp3"
  done
  send "$VIZ_OUT/tracks/manifest.json" "$to/tracks/manifest.json"
}

case "${1:-}" in
  songs) songs ;;
  analyses) shift; analyses "$@" ;;
  *) echo "usage: publish.sh songs | analyses [slug...]" >&2; exit 2 ;;
esac
