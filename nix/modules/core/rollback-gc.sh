set -eu

top=/run/rollback-gc
mkdir -p "$top"
mount -t btrfs -o subvolid=5 /dev/disk/by-label/NIXOS "$top"
trap 'umount "$top"' EXIT

[ -d "$top/old-roots" ] || exit 0

for old in "$top"/old-roots/*; do
    [ -e "$old" ] || continue
    btrfs subvolume delete --recursive "$old"
done
