{ pkgs, ... }:

let
  cage = pkgs.writeShellApplication {
    name = "cage";
    runtimeInputs = [
      pkgs.systemd
      pkgs.util-linux
    ];
    text = builtins.readFile ../../../.local/bin/cage.sh;
  };

  heavyVictim = pkgs.linkFarm "heavy-slice-victim" [
    {
      name = "lib/systemd/user/heavy.slice.d/victim.conf";
      path = ../../snippets/heavy-slice-victim.conf;
    }
  ];
in
{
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

  systemd.packages = [ heavyVictim ];

  environment.systemPackages = [ cage ];
}
