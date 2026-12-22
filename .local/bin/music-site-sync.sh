#!/usr/bin/env bash
# Keeps music.mvr.ac holding exactly the songs mpd has. The site itself is the
# record of what was published, so a missed trigger or a failed upload heals on
# the next run.
set -euo pipefail

: "${MUSIC_PUBLISH:?MUSIC_PUBLISH must point at compose/music/publish.sh}"

url="${MUSIC_URL:-https://music.mvr.ac}"
env="$HOME/.local/state/music-env"
served=$(mktemp -d)
trap 'rm -rf "$served"' EXIT
cd "$HOME/Music/.emotion"

# Seafile follows links out of ~/Music, so the link to this environment lives elsewhere.
[ -x "$env/bin/python3" ] || nix build --impure --out-link "$env" --expr \
  '(builtins.getFlake "nixpkgs").legacyPackages.x86_64-linux.python3.withPackages (p: [p.numpy p.scipy p.scikit-learn p.umap-learn])'

songmap() { "$env/bin/python3" -W ignore songmap.py "$@"; }

gap() {
  curl -fsS --retry 2 --max-time 60 -o "$served/$1.json" "$url/data/$1.json" || {
    echo "$url does not answer; the next run tries again" >&2
    exit 0
  }
  # Called as a condition, where bash ignores failures: a crash must not read as "no difference".
  songmap gap "$1" "$served/$1.json" > "$served/$1.gap" || exit 1
  [ -s "$served/$1.gap" ]
}

# The networks run on the graphics card only: on the processor they describe some songs quite differently.
describe() {
  local free
  free=$(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits) || exit 1
  if [ "$free" -lt 4000 ]; then
    echo "graphics card has ${free} MB free; new songs join the map later"
    return 1
  fi
  local rc=0
  gpu-lock run --name song-embed --expect 60 -- \
    nix-shell shell.nix --run \
    "PYTHONPATH=$PWD/.venv/lib/python3.11/site-packages python3.11 embed.py" \
    > /dev/null 2> >(grep --line-buffered -E '^\[emo\]|Traceback|Error' >&2) || rc=$?
  if [ "$rc" -eq 75 ]; then
    echo "graphics card is taken; new songs join the map later"
    return 1
  fi
  [ "$rc" -eq 0 ] || exit "$rc"
}

for _ in 1 2 3 4 5; do
  mpc -q update --wait
  busy=0

  if gap songs; then
    echo "player differs from mpd:"
    cat "$served/songs.gap"
    songmap shapes
    songmap songs
    "$MUSIC_PUBLISH" songs
  fi

  waiting=$(songmap pending)
  if [ "$waiting" -gt 0 ]; then
    describe || busy=1
  fi
  if gap map; then
    echo "map differs from mpd:"
    cat "$served/map.gap"
    songmap build --metric clap+effnet:white128
    songmap clips
    songmap songs
    "$MUSIC_PUBLISH" songs
  fi

  if ! gap songs && ! gap map; then
    waiting=$(songmap pending)
    if [ "$busy" -eq 1 ] || [ "$waiting" -eq 0 ]; then
      echo "in sync with mpd"
      exit 0
    fi
  fi
done

echo "still different from mpd after five rounds:" >&2
cat "$served"/*.gap >&2
exit 1
