{ pkgs, ... }:

let
  gpuLock = import ../../pkgs/gpu-lock.nix { inherit pkgs; };
  nocturne = pkgs.writeShellApplication {
    name = "nocturne";
    runtimeInputs = with pkgs; [
      python3
      git
      curl
      gpuLock
    ];
    text = ''
      exec ${pkgs.python3}/bin/python3 ${../../snippets/nocturne.py} "$@"
    '';
  };
in
{
  home.packages = [ nocturne ];

  # Run once a night in a 03:00–05:00 window (RandomizedDelaySec spreads it),
  # Persistent so a powered-off night self-heals. The CPU scheduler deprioritises
  # the whole run to the idle class; the GPU is protected by the in-script idle
  # gate plus the gpu-lock contract rather than by nice levels.
  systemd.user.services.nocturne = {
    Unit.Description = "nocturne: nightly reflection over the day's activity";
    Service = {
      Type = "oneshot";
      Nice = 19;
      IOSchedulingClass = "idle";
      CPUSchedulingPolicy = "idle";
      TimeoutStartSec = "3h";
      ExecStart = "${nocturne}/bin/nocturne run";
    };
  };

  systemd.user.timers.nocturne = {
    Unit.Description = "nocturne nightly reflection";
    Timer = {
      OnCalendar = "*-*-* 03:00";
      RandomizedDelaySec = "2h";
      Persistent = true;
    };
    Install.WantedBy = [ "timers.target" ];
  };
}
