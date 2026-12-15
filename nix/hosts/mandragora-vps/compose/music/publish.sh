#!/usr/bin/env bash
set -euo pipefail

SITE="${SONG_MAP_SITE:-$HOME/Music/.emotion/site}"
REMOTE="${REMOTE:-opc@mandragora-vps}"
REMOTE_DIR="${REMOTE_DIR:-/home/opc/music/static}"

[ -s "$SITE/data/map.json" ] || { echo "no map at $SITE: run ~/Music/.emotion/map.sh" >&2; exit 1; }

# Clips first: a map that names a clip the server lacks is a song that plays nothing.
rsync -a "$SITE/clips/" "$REMOTE:$REMOTE_DIR/clips/"
rsync -a "$SITE/data/" "$REMOTE:$REMOTE_DIR/data/"
rsync -a --delete "$SITE/clips/" "$REMOTE:$REMOTE_DIR/clips/"
echo "published $(find "$SITE/clips" -name '*.ogg' | wc -l) previews and the map"
