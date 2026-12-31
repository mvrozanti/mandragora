# port-guard load | unload: puts the guard on every program of the machine, or takes it off.
pins=/sys/fs/bpf/port-guard
top=/sys/fs/cgroup

unload() {
  for family in 4 6; do
    [ -e "$pins/guard$family" ] || continue
    bpftool cgroup detach "$top" "cgroup_inet${family}_bind" pinned "$pins/guard$family" 2>/dev/null || true
  done
  rm -rf "$pins"
}

case "${1:-}" in
  load)
    unload
    mkdir -p "$pins"
    bpftool prog loadall "$GUARD" "$pins" pinmaps "$pins"
    for family in 4 6; do
      bpftool cgroup attach "$top" "cgroup_inet${family}_bind" pinned "$pins/guard$family" multi
    done
    ;;
  unload) unload ;;
  *)
    echo "usage: port-guard load|unload" >&2
    exit 2
    ;;
esac
