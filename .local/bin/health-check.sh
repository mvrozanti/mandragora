#!/usr/bin/env bash

set -euo pipefail

DISK_WARN_THRESHOLD=@diskWarnThreshold@
DISK_WARN_OVERRIDES=@diskWarnOverrides@
LOG_FILE=@logFile@

WARN=0
WARNINGS=()
TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S')

log() { echo "[$TIMESTAMP] $1"; }

warn() {
  log "WARN $1"
  WARNINGS+=("$1")
  WARN=1
}

while IFS= read -r line; do
  usage=$(echo "$line" | awk '{print $1}' | tr -d '%')
  mount=$(echo "$line" | awk '{print $2}')
  [ -z "$usage" ] && continue
  thresh="$DISK_WARN_THRESHOLD"
  for entry in ${DISK_WARN_OVERRIDES}; do
    [ "${entry%%=*}" = "$mount" ] && thresh="${entry#*=}"
  done
  if [ "$usage" -ge "$thresh" ]; then
    warn "disk ${mount} at ${usage}% (threshold ${thresh}%)"
  else
    log "OK   disk ${mount} at ${usage}%"
  fi
done < <(df --output=pcent,target | tail -n +2 | grep -v "^[[:space:]]*$")

dead_mounts=0
checked_mounts=0
while IFS=' ' read -r target options fstype source; do
  case "$source" in *\[*) continue ;; esac
  checked_mounts=$((checked_mounts + 1))
  case ",${options}," in
    *,shutdown,*)
      warn "mount ${target} is shut down (backing device vanished)"
      dead_mounts=$((dead_mounts + 1))
      continue
      ;;
  esac
  # The first listing after a boot waits for Google: 22 to 69 s measured, once the
  # cache is warm it is instant. A local disk that needs 5 s is broken.
  limit=5
  [ "$fstype" = fuse.rclone ] && limit=180
  if ! timeout "$limit" ls -A "$target" >/dev/null 2>&1; then
    warn "mount ${target} unreadable"
    dead_mounts=$((dead_mounts + 1))
  fi
done < <(findmnt -rn -o TARGET,OPTIONS,FSTYPE,SOURCE -t ext4,btrfs,xfs,vfat,exfat,ntfs3,fuse.rclone)
[ "$dead_mounts" -eq 0 ] && log "OK   all ${checked_mounts} mounts readable"

for dev in /dev/nvme* /dev/sd* /dev/vd*; do
  [ -e "$dev" ] || continue
  [[ "$dev" =~ [0-9]$ && ! "$dev" =~ nvme[0-9]+n[0-9]+$ ]] && continue
  smart_out=$(smartctl -H "$dev" 2>&1 || true)
  if echo "$smart_out" | grep -qE "PASSED|OK"; then
    log "OK   SMART ${dev} healthy"
  elif echo "$smart_out" | grep -qE "FAILED|FAILING"; then
    warn "SMART ${dev} reports failure"
  else
    log "INFO SMART ${dev} status unknown or unsupported"
  fi
done

failed=$(systemctl --failed --no-legend --no-pager --plain 2>/dev/null | awk '{print $1}' | tr '\n' ' ')
if [ -n "${failed// }" ]; then
  log "INFO failed units (paged by unit-health): ${failed}"
else
  log "OK   no failed systemd units"
fi

port_count=$(ss -tlnp 2>/dev/null | tail -n +2 | wc -l)
log "INFO ${port_count} TCP listening sockets active"

if command -v sensors &>/dev/null; then
  chip=""
  while IFS= read -r line; do
    case "$line" in
      *:*) ;;
      "" | [[:space:]]*) continue ;;
      *) chip="$line"; continue ;;
    esac
    temp=$(echo "$line" | grep -oE '[0-9]+\.[0-9]+.C' | grep -oE '[0-9]+\.[0-9]+' | head -1 || true)
    label=$(echo "$line" | awk -F: '{print $1}' | xargs)
    [ -z "$temp" ] && continue
    high=$(echo "$line" | grep -oE 'high[[:space:]]*=[[:space:]]*\+?[0-9]+\.[0-9]+' | grep -oE '[0-9]+\.[0-9]+' | head -1 || true)
    [ -n "$high" ] && [ "${high%.*}" -gt 200 ] && continue
    temp_int=${temp%.*}
    # The CPU boosts until it reaches its 95°C limit and holds there by design, so
    # only a reading past that limit is a fault. The board chip repeats the CPU's.
    max=90
    case "$chip" in k10temp-* | gigabyte_wmi-*) max=100 ;; esac
    label="${chip%%-*} ${label}"
    if [ "$temp_int" -ge "$max" ]; then
      warn "thermal ${label} at ${temp}°C"
    elif [ "$temp_int" -ge 75 ]; then
      log "INFO thermal ${label} at ${temp}°C (elevated)"
    else
      log "OK   thermal ${label} at ${temp}°C"
    fi
  done < <(sensors 2>/dev/null || true)
else
  log "INFO sensors not available"
fi

total=$(grep MemTotal /proc/meminfo | awk '{print $2}')
avail=$(grep MemAvailable /proc/meminfo | awk '{print $2}')
if [ "$total" -gt 0 ]; then
  used_pct=$(( (total - avail) * 100 / total ))
  if [ "$used_pct" -ge 90 ]; then
    warn "memory at ${used_pct}% (${avail} kB available)"
  elif [ "$used_pct" -ge 75 ]; then
    log "INFO memory at ${used_pct}% (${avail} kB available, elevated)"
  else
    log "OK   memory at ${used_pct}% (${avail} kB available)"
  fi
else
  log "INFO memory info unavailable"
fi

for mp in / /nix /persistent; do
  mountpoint -q "$mp" 2>/dev/null || continue
  scrub_out=$(btrfs scrub status "$mp" 2>/dev/null || true)
  last_scrub=$(echo "$scrub_out" | grep -i 'scrub started\|last scrub' | tail -1 || true)
  if [ -z "$last_scrub" ]; then
    warn "btrfs scrub ${mp}: no scrub record — run 'btrfs scrub start ${mp}'"
  else
    log "INFO btrfs scrub ${mp}: ${last_scrub}"
  fi
done

if [ "$WARN" -eq 1 ]; then
  summary=$(printf '%s; ' "${WARNINGS[@]}")
  log "WARN audit complete — ${#WARNINGS[@]} warning(s): ${summary%; }"
  if [ -n "$LOG_FILE" ]; then
    mkdir -p "$(dirname "$LOG_FILE")"
    echo "[$TIMESTAMP] WARN audit complete — see journalctl -u audit-watch or audit-digest" >> "$LOG_FILE"
  fi
  exit 1
else
  log "OK   audit complete — system healthy"
  if [ -n "$LOG_FILE" ]; then
    mkdir -p "$(dirname "$LOG_FILE")"
    echo "[$TIMESTAMP] OK   audit clean" >> "$LOG_FILE"
  fi
fi
