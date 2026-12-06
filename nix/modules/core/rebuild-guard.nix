{ config, pkgs, ... }:

let
  guard = pkgs.writeShellApplication {
    name = "nixos-rebuild";
    runtimeInputs = [
      pkgs.git
      pkgs.coreutils
      pkgs.gnused
      pkgs.util-linux
      pkgs.getent
      pkgs.jq
      config.systemd.package
      config.nix.package
    ];
    runtimeEnv = {
      REAL_NIXOS_REBUILD = "${config.system.build.nixos-rebuild}/bin/nixos-rebuild";
      MANDRAGORA_REPO_DIR = "/etc/nixos/mandragora";
      MANDRAGORA_BOOT_CHECK = if config.boot.loader.systemd-boot.enable then "1" else "";
    };
    text = builtins.readFile ../../../.local/bin/nixos-rebuild-guard.sh;
  };
in
{
  system.tools.nixos-rebuild.enable = false;
  environment.systemPackages = [ guard ];
}
