{ pkgs, ... }:

let
  externalMountLazyUnmount = {
    overrideStrategy = "asDropin";
    text = builtins.readFile ../../snippets/external-mount-lazy-unmount.conf;
  };
in
{
  boot.supportedFilesystems = [
    "ntfs"
    "exfat"
  ];

  services.udisks2.enable = true;

  services.btrfs.autoScrub = {
    enable = true;
    interval = "monthly";
    fileSystems = [ "/" ];
  };
  systemd.tmpfiles.rules = [
    "L+ /media - - - - /mnt"
  ];

  services.udev.extraRules =
    builtins.readFile ../../snippets/udisks-shared-mounts.rules
    + builtins.readFile ../../snippets/fstab-managed-udisks-ignore.rules
    + builtins.readFile ../../snippets/mtp-uaccess.rules;

  services.udev.packages = [ pkgs.libmtp.out ];

  environment.systemPackages = with pkgs; [
    android-file-transfer
    go-mtpfs
    libmtp
  ];

  fileSystems."/" = {
    device = "/dev/disk/by-label/NIXOS";
    fsType = "btrfs";
    options = [
      "subvol=root-active"
      "compress=zstd:1"
      "relatime"
      "ssd"
      "discard=async"
      "space_cache=v2"
    ];
  };

  fileSystems."/nix" = {
    device = "/dev/disk/by-label/NIXOS";
    fsType = "btrfs";
    options = [
      "subvol=nix"
      "compress=zstd:1"
      "relatime"
      "ssd"
      "discard=async"
      "space_cache=v2"
    ];
  };

  fileSystems."/persistent" = {
    device = "/dev/disk/by-label/NIXOS";
    fsType = "btrfs";
    options = [
      "subvol=persistent"
      "compress=zstd:1"
      "relatime"
      "ssd"
      "discard=async"
      "space_cache=v2"
    ];
    neededForBoot = true;
  };

  fileSystems."/home/m/Games" = {
    device = "/dev/disk/by-label/NIXOS";
    fsType = "btrfs";
    options = [
      "subvol=games"
      "compress=zstd:1"
      "relatime"
      "ssd"
      "discard=async"
      "space_cache=v2"
    ];
  };

  fileSystems."/boot" = {
    device = "/dev/disk/by-label/BOOT";
    fsType = "vfat";
    options = [
      "fmask=0077"
      "dmask=0077"
    ];
  };

  fileSystems."/mnt/toshiba" = {
    device = "/dev/disk/by-uuid/14fdc735-6642-4688-b0b3-1deb3170490e";
    fsType = "ext4";
    options = [
      "noauto"
      "nofail"
      "x-systemd.automount"
      "x-systemd.device-bound=true"
      "x-systemd.device-timeout=5"
      "x-systemd.idle-timeout=300"
    ];
  };

  fileSystems."/mnt/sandisk" = {
    device = "/dev/disk/by-uuid/f892fa0d-ce81-4137-bf64-5a1a40a8c4b1";
    fsType = "ext4";
    options = [
      "noauto"
      "nofail"
      "x-systemd.automount"
      "x-systemd.device-bound=true"
      "x-systemd.device-timeout=5"
      "x-systemd.idle-timeout=300"
    ];
  };
  fileSystems."/mnt/adata" = {
    device = "/dev/disk/by-uuid/8f573b56-3312-44b2-abcf-21b4bff1996d";
    fsType = "ext4";
    options = [
      "noauto"
      "nofail"
      "x-systemd.automount"
      "x-systemd.device-bound=true"
      "x-systemd.device-timeout=5"
      "x-systemd.idle-timeout=300"
    ];
  };

  systemd.units = {
    "mnt-toshiba.mount" = externalMountLazyUnmount;
    "mnt-sandisk.mount" = externalMountLazyUnmount;
    "mnt-adata.mount" = externalMountLazyUnmount;
  };

  swapDevices = [ ];

  zramSwap = {
    enable = true;
    algorithm = "zstd";
    memoryPercent = 150;
    priority = 100;
    writebackDevice = "/dev/disk/by-partlabel/SWAP";
  };

  boot.initrd.systemd.storePaths = [
    "${pkgs.util-linux}/bin/mount"
    "${pkgs.util-linux}/bin/umount"
    "${pkgs.btrfs-progs}/bin/btrfs"
    "${pkgs.coreutils}/bin/mkdir"
    "${pkgs.coreutils}/bin/mv"
    "${pkgs.coreutils}/bin/date"
  ];

  boot.initrd.systemd.services.rollback = {
    description = "Rollback BTRFS root subvolume to a pristine state";
    wantedBy = [ "initrd.target" ];
    after = [ "initrd-root-device.target" ];
    before = [ "sysroot.mount" ];
    unitConfig.DefaultDependencies = "no";
    serviceConfig.Type = "oneshot";
    script =
      builtins.replaceStrings
        [ "@mkdir@" "@mv@" "@date@" "@mount@" "@umount@" "@btrfs@" ]
        [
          "${pkgs.coreutils}/bin/mkdir"
          "${pkgs.coreutils}/bin/mv"
          "${pkgs.coreutils}/bin/date"
          "${pkgs.util-linux}/bin/mount"
          "${pkgs.util-linux}/bin/umount"
          "${pkgs.btrfs-progs}/bin/btrfs"
        ]
        (builtins.readFile ./initrd-rollback.sh);
  };

  systemd.services.rollback-gc = {
    description = "Delete root subvolumes the initrd rollback set aside";
    path = [
      pkgs.btrfs-progs
      pkgs.coreutils
      pkgs.util-linux
    ];
    serviceConfig = {
      Type = "oneshot";
      ExecStart = "${pkgs.writeShellScript "rollback-gc" (builtins.readFile ./rollback-gc.sh)}";
      PrivateMounts = true;
      Nice = 19;
      IOSchedulingClass = "idle";
    };
  };

  systemd.timers.rollback-gc = {
    description = "Delete set-aside root subvolumes once the desktop is up";
    wantedBy = [ "timers.target" ];
    timerConfig.OnBootSec = "5min";
  };
}
