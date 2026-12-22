#!/usr/bin/env bash
# Deploy trade.mvr.ac: the page and theme files from this stack, the data from ~/Projects/algotrading.
# The data (machine.json; strategies.json, summary.json, btc.json for rules.html) is never committed here: it is
# staged into static/ at deploy time. Rebuild it with algotrading's scripts/machine/page.py and scripts/atlas.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=/dev/null
. "$HERE/../../deploy-guard.sh"

ATLAS_PAGE="${ATLAS_PAGE:-$HOME/Projects/algotrading/data/atlas/page}"
MACHINE_PAGE="${MACHINE_PAGE:-$HOME/Projects/algotrading/data/machine/page}"

deploy_begin trade "$HERE"

for f in strategies.json summary.json btc.json; do
  [ -s "$ATLAS_PAGE/$f" ] || deploy_refuse "$ATLAS_PAGE/$f missing: run algotrading's scripts/atlas/strategies.py"
  cp "$ATLAS_PAGE/$f" "$HERE/static/$f"
done
# the strategy machine's leaderboard and paper record (index.html); algotrading's nightly run also pushes this file
[ -s "$MACHINE_PAGE/machine.json" ] || deploy_refuse "$MACHINE_PAGE/machine.json missing: run algotrading's scripts/machine/page.py"
cp "$MACHINE_PAGE/machine.json" "$HERE/static/machine.json"
# the direction deck's data (directions.html), while a page redesign is under review; optional
if [ -s "$MACHINE_PAGE/deck.json" ]; then cp "$MACHINE_PAGE/deck.json" "$HERE/static/deck.json"; else rm -f "$HERE/static/deck.json"; fi

deploy_mkdir static
deploy_rsync "$HERE/docker-compose.yml" :
deploy_rsync "$HERE/nginx.conf" :
deploy_rsync --delete "$HERE/static/" :static/
deploy_up
deploy_end

echo "→ done. https://trade.mvr.ac (authelia-gated)"
