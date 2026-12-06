@mkdir@ -p /mnt

@mount@ -t btrfs -o subvol=/ /dev/disk/by-label/NIXOS /mnt

# Rename, don't delete: dropping a week-old root here cost 12-14 s of btrfs
# commit work and kept stalling early boot; rollback-gc deletes it later.
if [ -e "/mnt/root-active" ]; then
    @mkdir@ -p /mnt/old-roots
    @mv@ /mnt/root-active "/mnt/old-roots/$(@date@ +%Y%m%d-%H%M%S)"
fi

if [ -e "/mnt/root-blank" ]; then
    @btrfs@ subvolume snapshot "/mnt/root-blank" "/mnt/root-active"
else
    @btrfs@ subvolume create "/mnt/root-active"
fi

@umount@ /mnt
