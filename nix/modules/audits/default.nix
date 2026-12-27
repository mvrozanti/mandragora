{ pkgs, ... }:

let
  strayscli = pkgs.writeShellApplication {
    name = "strays";
    runtimeInputs = [
      pkgs.findutils
      pkgs.util-linux
    ];
    text = builtins.replaceStrings [ "@VAULT@" "@USER_HOME@" ] [ "/persistent" "/home/m" ] (
      builtins.readFile ../../../.local/bin/strays.sh
    );
  };

  healthCheckWatch = pkgs.replaceVars ../../../.local/bin/health-check.sh {
    diskWarnThreshold = "91";
    diskWarnOverrides = "/mnt/sandisk=95";
    logFile = "/persistent/logs/strays/watch-$(date +%Y-%m-%d).log";
  };

  healthCheckDigest = pkgs.replaceVars ../../../.local/bin/health-check.sh {
    diskWarnThreshold = "75";
    diskWarnOverrides = "/mnt/sandisk=95";
    logFile = "/persistent/logs/strays/digest-$(date +%Y-%m-%d).log";
  };

in
{
  imports = [ ./repo.nix ];

  environment.systemPackages = [ strayscli ];

  system.checks = [
    (pkgs.runCommand "health-check-test"
      {
        nativeBuildInputs = [
          pkgs.python3
          pkgs.gawk
          pkgs.util-linux
        ];
      }
      "python3 ${../../snippets/test_health_check.py} ${../../../.local/bin/health-check.sh} && touch $out"
    )
  ];

  systemd.tmpfiles.rules = [
    "d /persistent/logs/strays 0755 root root -"
  ];

  systemd.services.audit-watch = {
    description = "Mandragora audit — watch (critical checks)";
    after = [ "local-fs.target" ];
    wants = [ "local-fs.target" ];
    path = with pkgs; [
      gawk
      coreutils
      gnused
      gnugrep
      findutils
      util-linux
      btrfs-progs
      smartmontools
      systemd
      iproute2
      lm_sensors
    ];
    serviceConfig = {
      Type = "oneshot";
      ExecStart = "${pkgs.bash}/bin/bash ${healthCheckWatch}";
      StandardOutput = "journal";
      StandardError = "journal";
    };
  };

  systemd.timers.audit-watch = {
    description = "Mandragora audit watch timer";
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnBootSec = "5min";
      OnUnitActiveSec = "30min";
      Persistent = true;
    };
  };

  systemd.services.audit-digest = {
    description = "Mandragora audit — daily digest (full report)";
    after = [ "local-fs.target" ];
    wants = [ "local-fs.target" ];
    path = with pkgs; [
      gawk
      coreutils
      gnused
      gnugrep
      findutils
      util-linux
      btrfs-progs
      smartmontools
      systemd
      iproute2
      lm_sensors
    ];
    serviceConfig = {
      Type = "oneshot";
      ExecStart = "${pkgs.bash}/bin/bash ${healthCheckDigest}";
      SuccessExitStatus = "1";
      StandardOutput = "journal";
      StandardError = "journal";
    };
  };

  systemd.timers.audit-digest = {
    description = "Mandragora audit digest timer";
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnCalendar = "daily";
      RandomizedDelaySec = "10min";
      Persistent = true;
    };
  };
}
