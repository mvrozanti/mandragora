{ pkgs, ... }:

let
  # Built and linked by the project's own install.sh, so changing the hunt needs no switch.
  runtime = ".local/state/ca-hunt/runtime";
in
{
  # Reachable from this machine only, on purpose: http://localhost:6694
  systemd.user.services.ca-hunt = {
    description = "Portal, schedule and search for rare cellular automaton rules";
    wantedBy = [ "default.target" ];
    unitConfig = {
      ConditionPathExists = "%h/${runtime}/bin/hunt";
      ConditionUser = "m";
    };
    path = [
      "/run/current-system/sw"
      "/etc/profiles/per-user/m"
    ];
    environment = {
      HUNT_HOST = "127.0.0.1";
      HUNT_PORT = "6694";
    };
    serviceConfig = {
      ExecStart = "%h/${runtime}/bin/hunt serve";
      Restart = "on-failure";
      RestartSec = "10s";
      # Everything else on the desktop goes first: idle CPU class, first in line for the OOM killer.
      CPUSchedulingPolicy = "idle";
      IOSchedulingClass = "idle";
      Nice = 19;
      # The engine measured 80 MB on 16 threads.
      MemoryMax = "2G";
      MemorySwapMax = 0;
      OOMScoreAdjust = 1000;
      TimeoutStopSec = "20s";
    };
  };

  environment.systemPackages = [
    (pkgs.writeShellScriptBin "hunt" ''
      exec "$HOME/${runtime}/bin/hunt" "$@"
    '')
  ];
}
