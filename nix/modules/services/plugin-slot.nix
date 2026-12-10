{ pkgs, ... }:

let
  src = ../../hosts/mandragora-phone/plugin-slots.py;
  slotsDir = "/home/m/.local/state/plugin-slots";
in
{
  mandragora.hub.services.plugin-slots = {
    port = 6690;
    userService = true;
    memoryMax = "2G";
    systemd = {
      description = "plugin slots — runs every private flake linked under ~/.local/state/plugin-slots/ and serves the phone app's plugin registry over the tailnet";
      wantedBy = [ "default.target" ];
      path = [
        pkgs.claude-code
        pkgs.git
        pkgs.nix
        "/etc/profiles/per-user/m"
        "/nix/var/nix/profiles/default"
        "/run/current-system/sw"
      ];
      environment = {
        PLUGIN_SLOTS_DIR = slotsDir;
        PLUGIN_REGISTRY_PORT = "6690";
        PLUGIN_BASE_PORT = "6691";
        PLUGIN_SPACING = "10";
        PLUGIN_BIND = "0.0.0.0";
        PLUGIN_INBOX_URL = "http://127.0.0.1:6688/api/inbox";
      };
      serviceConfig = {
        Type = "simple";
        ExecStart = "${pkgs.python3}/bin/python3 ${src}";
        Restart = "on-failure";
        RestartSec = "30s";
        TimeoutStartSec = "10min";
        KillMode = "control-group";
      };
      unitConfig.ConditionPathIsDirectory = slotsDir;
    };
  };
}
