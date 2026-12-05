#!/usr/bin/env bash

log="${1:?usage: mandragora-heavy-builds DRY_RUN_LOG [ALLOWLIST]}"
allowlist="${2:-}"

# nixpkgs tags its heaviest builds with requiredSystemFeatures = big-parallel
# (firefox, chromium, kernel, llvm, rustc, ghc, webkitgtk, qtwebengine,
# libreoffice, thunderbird, torch). Matching names instead flagged the
# home-manager firefox wrapper, a cheap local build named firefox-<version>,
# and blocked every update from 2026-07-04 to 2026-12-05. The names below are
# the heavy builds a control test on 2026-12-05 found untagged.
untagged_heavy='^(blender|gcc|glibc|nodejs|wine|electron|ollama|tensorflow)-[0-9]|^wine|^open-webui-frontend|cuda_(nvcc|cudart|cccl|nvml)|libcublas'
not_a_build='-source$|\.(tgz|tar\.gz|tar\.xz|tar\.zst|zip|run|xpi)$'

mapfile -t drvs < <(sed -n '/ will be built:/,/ will be fetched/{/^  \/nix\/store\//p}' "$log" | sed -E 's/^ +//')
((${#drvs[@]})) || exit 0

tagged_heavy() {
  jq -r '(.derivations // .) | to_entries[] | .value | select(type == "object")
    | select(((.structuredAttrs.requiredSystemFeatures // .env.requiredSystemFeatures // [])
        | if type == "string" then split(" ") else . end) | index("big-parallel"))
    | .name // .env.name'
}

drop_allowed() {
  if [[ -n "$allowlist" && -f "$allowlist" ]]; then
    grep -Evf <(grep -Ev '^\s*(#|$)' "$allowlist") || true
  else
    cat
  fi
}

{
  for ((i = 0; i < ${#drvs[@]}; i += 200)); do
    chunk=("${drvs[@]:i:200}")
    json=$(nix derivation show "${chunk[@]}")
    seen=$(jq '[(.derivations // .) | to_entries[] | .value | select(type == "object")] | length' <<<"$json")
    if ((seen != ${#chunk[@]})); then
      echo "mandragora-heavy-builds: nix derivation show returned $seen of ${#chunk[@]} derivations" >&2
      exit 1
    fi
    tagged_heavy <<<"$json"
  done
  printf '%s\n' "${drvs[@]}" | sed -E 's|^/nix/store/[a-z0-9]+-||; s|\.drv$||' \
    | grep -Ev -- "$not_a_build" | grep -E -- "$untagged_heavy" || true
} | drop_allowed | sort -u
