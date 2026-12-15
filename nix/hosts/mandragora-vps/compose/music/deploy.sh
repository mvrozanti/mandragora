#!/usr/bin/env bash
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=/dev/null
. "$HERE/../../deploy-guard.sh"
deploy_begin music "$HERE"
deploy_mkdir static/data static/clips
deploy_rsync "$HERE/docker-compose.yml" :docker-compose.yml
deploy_rsync --delete --exclude=/data/ --exclude=/clips/ "$HERE/static/" :static/
deploy_up
deploy_end
