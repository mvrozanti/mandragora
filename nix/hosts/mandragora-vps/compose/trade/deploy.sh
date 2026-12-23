#!/usr/bin/env bash
# Deploy trade.mvr.ac's slot: the nginx container behind Authelia and the palette files. The page itself (static/)
# belongs to ~/Projects/algotrading, whose web/deploy.sh and nightly run push it; nothing here touches static/.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=/dev/null
. "$HERE/../../deploy-guard.sh"

deploy_begin trade "$HERE"

deploy_mkdir static theme
deploy_rsync "$HERE/docker-compose.yml" :
deploy_rsync "$HERE/nginx.conf" :
deploy_rsync --delete "$HERE/theme/" :theme/
deploy_up
deploy_end

echo "→ done. https://trade.mvr.ac (authelia-gated)"
