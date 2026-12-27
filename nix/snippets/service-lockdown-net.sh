# shellcheck shell=bash
# Loopback for services in locked.slice: only the ports they work with. Anything
# else on this machine that trusts local clients (the ask screen's shell, the
# trading terminal's Python bridge) would run commands as m for them.
# iptables pins the slice by its current cgroup id, so this reruns on a timer.
chain=service-lockdown

paths=()
for path in $LOCKED_SLICES; do
  for _ in $(seq 30); do
    [ -d "/sys/fs/cgroup/$path" ] && break
    sleep 1
  done
  [ -d "/sys/fs/cgroup/$path" ] || { echo "no cgroup $path" >&2; exit 1; }
  paths+=("$path")
done

for family in iptables ip6tables; do
  {
    echo "*filter"
    echo ":$chain - [0:0]"
    echo ":$chain-ports - [0:0]"
    for path in "${paths[@]}"; do
      echo "-A $chain -m cgroup --path $path -j $chain-ports"
    done
    for port in $LOCKED_LOOPBACK_PORTS; do
      echo "-A $chain-ports -p tcp --dport $port -j RETURN"
    done
    echo "-A $chain-ports -p tcp -j REJECT --reject-with tcp-reset"
    echo "COMMIT"
  } | "$family-restore" --noflush --wait 10
  "$family" -w 10 -C OUTPUT -o lo -p tcp --syn -j "$chain" 2>/dev/null \
    || "$family" -w 10 -I OUTPUT 1 -o lo -p tcp --syn -j "$chain"
done
