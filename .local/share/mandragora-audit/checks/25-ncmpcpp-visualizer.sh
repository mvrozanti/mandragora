#!/usr/bin/env bash
set -uo pipefail
. "$AUDIT_HOME/lib/common.sh"

CHECK="${AUDIT_NAME:-ncmpcpp-visualizer}"
MPD_CONF=.config/mpd/mpd.conf
NC_CONF=.config/ncmpcpp/config
violations=0

fail() {
  audit_fail "$CHECK" "$*"
  violations=$((violations + 1))
}

if [ ! -f "$MPD_CONF" ] || [ ! -f "$NC_CONF" ]; then
  audit_pass "$CHECK" "skipped (no mpd or ncmpcpp config)"
  exit 0
fi

# "name<TAB>path" for every fifo output mpd declares.
FIFOS=$(awk -F'"' '
  /^[[:space:]]*audio_output/ { type = name = path = "" }
  /^[[:space:]]*type[[:space:]]/ { type = $2 }
  /^[[:space:]]*name[[:space:]]/ { name = $2 }
  /^[[:space:]]*path[[:space:]]/ { path = $2 }
  /^[[:space:]]*}/ && type == "fifo" { print name "\t" path }
' "$MPD_CONF")

nc_setting() { awk -F'"' -v key="$1" '$1 ~ "^" key "[[:space:]]*=" { print $2 }' "$NC_CONF"; }
source=$(nc_setting visualizer_data_source)
output=$(nc_setting visualizer_output_name)

if ! printf '%s\n' "$FIFOS" | grep -Fxq "$output"$'\t'"$source"; then
  fail "$NC_CONF: visualizer reads '$source' from output '$output', which $MPD_CONF does not declare as a fifo"
fi

# Files that name the path in code. "--" opens a comment only in Lua: elsewhere
# it is a command-line flag, and skipping those would hide a real reader.
readers_of() {
  git grep -zF -- "$1" -- . ":!$MPD_CONF" ':!*.md' ':!*.example' | tr '\0' '\t' |
    awk -F'\t' -v path="$1" '
      {
        before = substr($0, length($1) + 2)
        before = substr(before, 1, index(before, path) - 1)
        mark = $1 ~ /\.lua$/ ? "(^|[[:space:]])(#|//|--)" : "(^|[[:space:]])(#|//)"
        if (before !~ mark && !seen[$1]++) print $1
      }'
}

while IFS=$'\t' read -r name path; do
  [ -n "$path" ] || continue
  mapfile -t readers < <(readers_of "$path")
  if [ "${#readers[@]}" -gt 1 ]; then
    fail "$path ($name) has ${#readers[@]} readers: ${readers[*]}"
  fi
done <<<"$FIFOS"

if ! git grep -qE 'ncmpcpp\.override \{[^}]*visualizerSupport = true' -- '*.nix'; then
  fail "no .nix file installs ncmpcpp with visualizerSupport = true"
fi

# ncmpcpp refuses to start on an option or action it does not know, so whatever
# the patches add may only be used while a .nix file applies them.
PATCH_DIR=nix/pkgs/ncmpcpp/patches
mapfile -t patch_only < <(
  git grep -hoE '^(visualizer_song_types|visualizer_ramp_color)|^[[:space:]]+previous_visualization_type' \
    -- "$NC_CONF" .config/ncmpcpp/bindings | tr -d '[:blank:]' | sort -u
)
if [ "${#patch_only[@]}" -gt 0 ]; then
  mapfile -t patches < <(git ls-files -- "$PATCH_DIR/*.patch")
  [ "${#patches[@]}" -gt 0 ] || fail "$PATCH_DIR is empty, but .config/ncmpcpp uses ${patch_only[*]}"
  for patch in "${patches[@]}"; do
    git grep -qF -- "ncmpcpp/patches/${patch##*/}" -- '*.nix' ||
      fail "no .nix file applies $patch, but .config/ncmpcpp uses ${patch_only[*]}: ncmpcpp would not start"
  done
fi

# The same goes for the name of a look that no applied patch brings along.
while read -r look; do
  case "$look" in "" | wave | wave_filled | spectrum | ellipse) continue ;; esac
  git grep -qE "^\+.*VisualizerType::[A-Za-z]+, \"$look\"" -- "$PATCH_DIR/*.patch" ||
    fail "$NC_CONF: no patch in $PATCH_DIR adds the look '$look': ncmpcpp would not start"
done < <(sed -nE 's/^visualizer_(type|song_types)[[:space:]]*=//p' "$NC_CONF" | tr -d '" \t' | tr ',' '\n')

if [ "$violations" -eq 0 ]; then
  audit_pass "$CHECK" "ncmpcpp has its own mpd fifo and a visualizer build"
  exit 0
fi
echo "    ncmpcpp exits on options it does not know: apply the patches or drop the options." >&2
echo "    A fifo gives each byte to one reader: a second reader blanks the visualizer." >&2
echo "    Give every reader its own audio_output { type \"fifo\" } in $MPD_CONF." >&2
exit 1
