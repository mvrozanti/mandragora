{ pkgs, ... }:

let
  notifyBin = import ../../pkgs/mandragora-notify.nix { inherit pkgs; };
  diskKeeper = pkgs.writeShellApplication {
    name = "disk-keeper";
    runtimeInputs = with pkgs; [
      coreutils
      findutils
      nix
    ];
    runtimeEnv.MANDRAGORA_NOTIFY_BIN = "${notifyBin}/bin/mandragora-notify";
    text = ''
      exec ${pkgs.python3}/bin/python3 ${../../../.local/bin/disk-keeper.py} "$@"
    '';
  };
  idle = {
    Type = "oneshot";
    Nice = 19;
    IOSchedulingClass = "idle";
    CPUSchedulingPolicy = "idle";
    TimeoutStartSec = "2h";
  };
in
{
  home.packages = [ diskKeeper ];

  # The full scan runs nightly at 03:00, when the machine is idle.
  systemd.user.services.disk-keeper-scan = {
    Unit.Description = "disk-keeper: nightly scan of the ledger";
    Service = idle // {
      ExecStart = "${diskKeeper}/bin/disk-keeper scan";
    };
  };
  systemd.user.timers.disk-keeper-scan = {
    Unit.Description = "disk-keeper nightly scan";
    Timer = {
      OnCalendar = "*-*-* 03:00";
      RandomizedDelaySec = "15min";
      Persistent = true;
    };
    Install.WantedBy = [ "timers.target" ];
  };

  # Hourly: a cheap free-space check that runs the full scan early only when free
  # space dropped 20 GB, so a fast-growing folder is caught within the hour
  # without walking the whole disk every hour.
  systemd.user.services.disk-keeper-check = {
    Unit.Description = "disk-keeper: scan early when free space drops";
    Service = idle // {
      ExecStart = "${diskKeeper}/bin/disk-keeper check";
    };
  };
  systemd.user.timers.disk-keeper-check = {
    Unit.Description = "disk-keeper hourly free-space check";
    Timer = {
      OnBootSec = "15min";
      OnUnitActiveSec = "1h";
      RandomizedDelaySec = "5min";
    };
    Install.WantedBy = [ "timers.target" ];
  };

  systemd.user.services.disk-keeper-unused = {
    Unit.Description = "disk-keeper: weekly list of what went unused for 90+ days";
    Service = idle // {
      ExecStart = "${diskKeeper}/bin/disk-keeper unused";
    };
  };
  systemd.user.timers.disk-keeper-unused = {
    Unit.Description = "disk-keeper weekly unused list";
    Timer = {
      OnCalendar = "Sun 11:00";
      Persistent = true;
    };
    Install.WantedBy = [ "timers.target" ];
  };
}
