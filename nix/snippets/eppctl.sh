#!/usr/bin/env bash
# Performance modes for the bar: performance, power, cool.
# Cool exists to put less heat into the room, so it only ever LOWERS top speeds.
# It must never touch voltage, power limits, fans, memory clocks or thermal
# trip points, and never stop a process or the machine; test_eppctl.py holds
# it to that on every build. Nothing is saved to disk, so a restart clears it.
set -eu

CPUFREQ=/sys/devices/system/cpu/cpufreq
RAPL=/sys/class/powercap/intel-rapl:0
HWMON=/sys/class/hwmon
STATE=/run/eppctl
SUDO=/run/wrappers/bin/sudo
SELF=/run/current-system/sw/bin/eppctl
WAYBAR_SIGNAL=14
BACKGROUND=heavy.slice

VALUES=(performance power cool)
STRENGTHS=(light medium strong)

# Lower end of the GPU range: the card's own slowest clock, so it still idles down.
GPU_FLOOR_MHZ=180

cpu_cap_khz() {
  case "$1" in
    light)  printf 4200000 ;;
    medium) printf 3600000 ;;
    strong) printf 3000000 ;;
  esac
}

gpu_cap_mhz() {
  case "$1" in
    light)  printf 2300 ;;
    medium) printf 1800 ;;
    strong) printf 1300 ;;
  esac
}

background_quota() {
  case "$1" in
    light)  printf '800%%' ;;
    medium) printf '400%%' ;;
    strong) printf '200%%' ;;
  esac
}

is_root() { (( EUID == 0 )); }

one_of() {
  local want=$1 v
  shift
  for v in "$@"; do [[ "$v" == "$want" ]] && return 0; done
  return 1
}

fail() { printf 'eppctl: %s\n' "$1" >&2; }

read_or() {
  local v=""
  [[ -r "$1" ]] && { read -r v < "$1" || true; } 2>/dev/null
  printf '%s' "${v:-$2}"
}

# gamemode switches the governor to performance while a game runs, and then the
# kernel refuses every other energy preference. Speed limits still work.
preference_locked() {
  [[ "$(read_or "$CPUFREQ/policy0/scaling_governor" "")" == performance ]]
}

# Read from the live limit, not from a saved file, so the bar cannot claim a
# mode the CPU is not in.
current() {
  local max cap
  max=$(read_or "$CPUFREQ/policy0/cpuinfo_max_freq" 0)
  cap=$(read_or "$CPUFREQ/policy0/scaling_max_freq" "$max")
  if (( cap < max )); then
    printf cool
  elif [[ "$(read_or "$CPUFREQ/policy0/energy_performance_preference" "")" == power ]]; then
    printf power
  else
    printf performance
  fi
}

strength() {
  local s
  s=$(read_or "$STATE/strength" medium)
  one_of "$s" "${STRENGTHS[@]}" || s=medium
  printf '%s' "$s"
}

next_of() {
  local i n=${#VALUES[@]} nxt=${VALUES[0]}
  for (( i = 0; i < n; i++ )); do
    [[ "${VALUES[i]}" == "$1" ]] && nxt=${VALUES[$(( (i + 1) % n ))]}
  done
  [[ "$nxt" == power ]] && preference_locked && nxt=cool
  printf '%s' "$nxt"
}

prefer() {
  local f
  preference_locked && return 1
  for f in "$CPUFREQ"/policy*/energy_performance_preference; do
    printf '%s\n' "$1" > "$f" || return 1
  done
}

# No argument restores each core's own maximum.
limit_cpu() {
  local p max cap
  for p in "$CPUFREQ"/policy*; do
    read -r max < "$p/cpuinfo_max_freq"
    cap=${1:-$max}
    (( cap > max )) && cap=$max
    printf '%s\n' "$cap" > "$p/scaling_max_freq" || return 1
  done
}

# The driver does not report its clock limit, so the request is noted here.
limit_gpu() {
  printf '%s\n' "$1" > "$STATE/gpu-cap"
  timeout 5 nvidia-smi -lgc "$GPU_FLOOR_MHZ,$1" > /dev/null && return 0
  free_gpu || true
  return 1
}

free_gpu() {
  [[ -e "$STATE/gpu-cap" ]] || return 0
  timeout 5 nvidia-smi -rgc > /dev/null && rm -f "$STATE/gpu-cap"
}

set_hardware() {
  local mode=$1 level=$2 bad=0
  mkdir -p "$STATE"
  if [[ "$mode" == cool ]]; then
    if ! limit_cpu "$(cpu_cap_khz "$level")"; then
      limit_cpu || true
      free_gpu || true
      fail "the CPU limit could not be set"
      return 1
    fi
    printf '%s\n' "$level" > "$STATE/strength"
    prefer power || true
    limit_gpu "$(gpu_cap_mhz "$level")" || { fail "the GPU limit could not be set"; bad=1; }
    return "$bad"
  fi
  limit_cpu || { fail "the CPU limit could not be cleared"; bad=1; }
  free_gpu || { fail "the GPU limit could not be cleared"; bad=1; }
  if ! prefer "$mode" && [[ "$mode" != performance ]]; then
    fail "a running game holds the CPU preference; $mode has no effect now"
    bad=1
  fi
  return "$bad"
}

# Empty value removes the limit. --runtime keeps it out of the disk config.
set_background() {
  local quota=""
  [[ "$1" == cool ]] && quota=$(background_quota "$2")
  systemctl --user --no-ask-password set-property --runtime "$BACKGROUND" "CPUQuota=$quota" \
    || { fail "the limit on background jobs could not be changed"; return 1; }
}

change() {
  local mode=$1 level=${2:-} bad=0
  one_of "$mode" "${VALUES[@]}" || { fail "invalid mode \"$mode\" (use: ${VALUES[*]})"; return 1; }
  [[ -n "$level" ]] || level=$(strength)
  one_of "$level" "${STRENGTHS[@]}" || { fail "invalid strength \"$level\" (use: ${STRENGTHS[*]})"; return 1; }
  if is_root; then
    set_hardware "$mode" "$level" || bad=1
  else
    "$SUDO" -n "$SELF" set "$mode" "$level" || bad=1
    set_background "$(current)" "$level" || bad=1
  fi
  pkill -SIGRTMIN+"$WAYBAR_SIGNAL" waybar 2>/dev/null || true
  return "$bad"
}

cpu_temp() {
  local h
  for h in "$HWMON"/hwmon*; do
    [[ "$(read_or "$h/name" "")" == k10temp ]] || continue
    read_or "$h/temp1_input" ""
    return
  done
}

# Only root may read the energy counter, hence the sudo round trip in `json`.
sensors() {
  local e0 e1 t0 t1 range gpu
  e0=$(read_or "$RAPL/energy_uj" "")
  t0=${EPOCHREALTIME/[.,]/}
  gpu=$(timeout 3 nvidia-smi --query-gpu=power.draw,temperature.gpu,clocks.gr --format=csv,noheader,nounits 2>/dev/null || true)
  sleep 0.4
  e1=$(read_or "$RAPL/energy_uj" "")
  t1=${EPOCHREALTIME/[.,]/}
  range=$(read_or "$RAPL/max_energy_range_uj" 0)
  [[ -n "$e0" && -n "$e1" ]] && (( e1 < e0 )) && e1=$(( e1 + range ))
  jq -cn \
    --arg e0 "$e0" --arg e1 "$e1" --arg us "$(( t1 - t0 ))" \
    --arg ctemp "$(cpu_temp)" --arg gpu "$gpu" '
    def num: tonumber? // null;
    ($gpu | split(",") | map(gsub("\\s"; "") | num)) as $g
    | {
        cpu: {
          watts: (if $e0 == "" or $e1 == "" then null
                  else (($e1 | tonumber) - ($e0 | tonumber)) / ($us | tonumber) end),
          temp: (($ctemp | num) as $t | if $t then $t / 1000 else null end)
        },
        gpu: { watts: $g[0], temp: $g[1], clock: $g[2] }
      }'
}

json() {
  local live quota
  if is_root; then live=$(sensors); else live=$("$SUDO" -n "$SELF" sensors || printf '{}'); fi
  quota=$(systemctl --user show "$BACKGROUND" -p CPUQuotaPerSecUSec --value 2>/dev/null || true)
  jq -cn \
    --argjson live "$live" --arg mode "$(current)" --arg strength "$(strength)" \
    --arg cap "$(read_or "$CPUFREQ/policy0/scaling_max_freq" "")" \
    --arg gcap "$(read_or "$STATE/gpu-cap" "")" --arg quota "$quota" \
    --argjson locked "$(preference_locked && printf true || printf false)" '
    def num: tonumber? // null;
    ($gcap | num) as $g
    | {
        mode: $mode,
        strength: $strength,
        locked: $locked,
        cpu: (($live.cpu // {}) + { cap_mhz: (($cap | num) as $c | if $c then $c / 1000 else null end) }),
        gpu: (($live.gpu // {}) + {
          cap_mhz: $g,
          limited: ($g != null and (($live.gpu.clock // 0) <= $g + 45))
        }),
        background: { limited: ($quota != "" and $quota != "infinity") }
      }'
}

status() {
  local mode icon label
  mode=$(current)
  case "$mode" in
    performance) icon=$'\xef\x83\xa7'; label="Performance" ;;
    power)       icon=$'\xef\x81\xac'; label="Power saving" ;;
    cool)        icon=$'\xe2\x9d\x84'; label="Cool · $(strength)" ;;
  esac
  printf '{"text": "%s", "tooltip": "%s\\n<i>click: next mode · right click: details</i>", "class": "%s"}\n' \
    "$icon" "$label" "$mode"
}

case "${1:-status}" in
  status)  status ;;
  json)    json ;;
  sensors) sensors ;;
  next)    change "$(next_of "$(current)")" ;;
  set)     change "${2:-}" "${3:-}" ;;
  *)
    printf 'usage: eppctl [status|json|next|set <mode> [strength]]\n' >&2
    exit 1
    ;;
esac
