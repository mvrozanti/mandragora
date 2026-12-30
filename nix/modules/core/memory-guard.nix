{ pkgs, ... }:

let
  procfs = pkgs.callPackage ../../pkgs/procfs { };
  source = builtins.readFile ../../../.local/bin/memory-guard.py;

  guard = pkgs.writers.writePython3Bin "memory-guard" {
    libraries = [ procfs ];
    flakeIgnore = [
      "E203"
      "E501"
      "W503"
    ];
  } source;

  tested =
    pkgs.runCommand "memory-guard" { }
      "${
        pkgs.python3.withPackages (_: [ procfs ])
      }/bin/python3 ${../../../.local/bin/memory-guard-test.py} ${../../../.local/bin/memory-guard.py} && ln -s ${guard} $out";

  notify = import ../../pkgs/mandragora-notify.nix { inherit pkgs; };
in
{
  # The guard asks the kernel who has a window. Loading the module for that on demand would need memory at the very
  # moment there is none.
  boot.kernelModules = [ "unix_diag" ];

  environment.systemPackages = [ tested ];

  systemd.services.memory-guard = {
    description = "Stop the newest heavy job before the machine runs out of memory";
    wantedBy = [ "multi-user.target" ];
    environment = {
      MEMORY_GUARD_NOTIFY = "${notify}/bin/mandragora-notify";
      MANDRAGORA_NOTIFY_DESKTOP = "1";
      MANDRAGORA_NOTIFY_SOURCE = "memory";
      PYTHONUNBUFFERED = "1";
    };
    serviceConfig = {
      ExecStart = "${tested}/bin/memory-guard";
      Restart = "always";
      RestartSec = 2;
      # It has to keep running exactly when nothing else can.
      Nice = -15;
      OOMScoreAdjust = -1000;
      LimitMEMLOCK = "infinity";
      MemoryMin = "48M";
      MemoryMax = "256M";
      MemorySwapMax = "0";
    };
  };
}
