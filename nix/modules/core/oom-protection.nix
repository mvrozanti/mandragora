{ lib, pkgs, ... }:

let
  oom = import ../../snippets/oom-classes.nix;
  cageSource = builtins.readFile ../../../.local/bin/cage.sh;
  cage = pkgs.writeShellApplication {
    name = "cage";
    runtimeInputs = [
      pkgs.systemd
      pkgs.util-linux
    ];
    text = cageSource;
  };

  heavyVictim = pkgs.linkFarm "heavy-slice-victim" [
    {
      name = "lib/systemd/user/heavy.slice.d/victim.conf";
      path = ../../snippets/heavy-slice-victim.conf;
    }
  ];

  desktopSpine = [
    "mandragora-shell"
    "phone-bridge"
    "pipewire"
    "pipewire-pulse"
    "vicinae"
    "waybar"
    "wireplumber"
    "xdg-desktop-portal"
    "xdg-desktop-portal-gtk"
    "xdg-desktop-portal-hyprland"
  ];

  desktopSpineAvoid = pkgs.linkFarm "desktop-spine-oomd-avoid" (
    map (name: {
      name = "lib/systemd/user/${name}.service.d/oomd-avoid.conf";
      path = ../../snippets/oomd-avoid.conf;
    }) desktopSpine
  );
in
{
  assertions = [
    {
      assertion = lib.hasInfix " choom -n ${toString oom.expendable} " cageSource;
      message = "cage.sh does not start jobs at the `expendable` of oom-classes.nix";
    }
  ];

  systemd.services."user@".serviceConfig = {
    ManagedOOMMemoryPressure = "kill";
    ManagedOOMMemoryPressureLimit = "50%";
  };

  systemd.user.slices.heavy = {
    description = "Capped slice for heavy interactive jobs (builds, training) launched via cage; dies before the desktop spine";
    sliceConfig = {
      MemoryHigh = "16G";
      MemoryMax = "20G";
      MemorySwapMax = "4G";
    };
  };

  systemd.services.nix-daemon.serviceConfig = {
    MemoryHigh = "20G";
    MemoryMax = "24G";
  };

  systemd.user.units."tmux-spawn-.scope" = {
    overrideStrategy = "asDropin";
    text = builtins.readFile ../../../.config/systemd/user/interactive-scope.conf;
  };

  systemd.user.units."kitty-.scope" = {
    overrideStrategy = "asDropin";
    text = builtins.readFile ../../../.config/systemd/user/interactive-scope.conf;
  };

  systemd.packages = [
    heavyVictim
    desktopSpineAvoid
  ];

  environment.systemPackages = [ cage ];
}
