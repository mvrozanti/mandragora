#!/usr/bin/env bash
# Deploy trade.mvr.ac: the page and theme files from this stack, the atlas data from ~/Projects/algotrading.
# The data (strategies.json, summary.json, btc.json) is never committed here: it is staged into static/ at deploy time.
# Rebuild it first with algotrading's scripts/atlas (atlas.py, then strategies.py).
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=/dev/null
. "$HERE/../../deploy-guard.sh"

ATLAS_PAGE="${ATLAS_PAGE:-$HOME/Projects/algotrading/data/atlas/page}"

deploy_begin trade "$HERE"

for f in strategies.json summary.json btc.json; do
  [ -s "$ATLAS_PAGE/$f" ] || deploy_refuse "$ATLAS_PAGE/$f missing: run algotrading's scripts/atlas/strategies.py"
  cp "$ATLAS_PAGE/$f" "$HERE/static/$f"
done

deploy_mkdir static
deploy_rsync "$HERE/docker-compose.yml" :
deploy_rsync "$HERE/nginx.conf" :
deploy_rsync --delete "$HERE/static/" :static/
deploy_up
deploy_end

echo "→ done. https://trade.mvr.ac (authelia-gated)"
