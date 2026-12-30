{ pkgs, ... }:

let
  oom = import ../../snippets/oom-classes.nix;
  # Built and linked by the project's own install.sh, so changing the hunt needs no switch.
  runtime = ".local/state/ca-hunt/runtime";
in
{
  mandragora.hub.services.ca-hunt = {
    port = 6694;
    userService = true;
    # The engine measured 80 MB on 16 threads, the portal about 30 MB.
    memoryMax = "2G";
    systemd = {
      description = "ca.mvr.ac — cellular automaton playground: rare rules, their hunt and its schedule";
      wantedBy = [ "default.target" ];
      unitConfig.ConditionPathExists = "%h/${runtime}/bin/hunt";
      path = [
        "/run/current-system/sw"
        "/etc/profiles/per-user/m"
      ];
      environment = {
        HUNT_HOST = "0.0.0.0";
        HUNT_PORT = "6694";
        HUNT_FIFO = "/run/user/1000/mpd/ca/fifo"; # the music, for the Lenia page
      };
      serviceConfig = {
        ExecStart = "%h/${runtime}/bin/hunt serve";
        Restart = "on-failure";
        RestartSec = "10s";
        # Everything else on the desktop goes first: idle CPU class, first in line for the OOM killer.
        CPUSchedulingPolicy = "idle";
        IOSchedulingClass = "idle";
        Nice = 19;
        MemorySwapMax = 0;
        OOMScoreAdjust = oom.first;
        TimeoutStopSec = "20s";
      };
    };
  };

  environment.systemPackages = [
    (pkgs.writeShellScriptBin "hunt" ''
      exec "$HOME/${runtime}/bin/hunt" "$@"
    '')
  ];
}
