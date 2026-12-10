{ pkgs, ... }:

let
  monitor-sleep = pkgs.writeShellApplication {
    name = "monitor-sleep";
    runtimeInputs = with pkgs; [
      hyprland
      coreutils
      libnotify
      rofi
    ];
    text = builtins.readFile ../../snippets/monitor-sleep.sh;
  };
in
{
  home.packages = [ monitor-sleep ];

  systemd.user.services.monitor-sleep-check = {
    Unit = {
      Description = "Fire the monitor sleep timer once its target epoch passes";
      After = [ "graphical-session.target" ];
    };
    Service = {
      Type = "oneshot";
      ExecStart = "${monitor-sleep}/bin/monitor-sleep check";
      PassEnvironment = [
        "HYPRLAND_INSTANCE_SIGNATURE"
        "WAYLAND_DISPLAY"
        "XDG_RUNTIME_DIR"
      ];
    };
  };

  systemd.user.timers.monitor-sleep-check = {
    Unit = {
      Description = "Poll the monitor sleep target for expiry";
    };
    Timer = {
      OnBootSec = "30s";
      OnUnitActiveSec = "15s";
      Unit = "monitor-sleep-check.service";
    };
    Install = {
      WantedBy = [ "timers.target" ];
    };
  };
}
