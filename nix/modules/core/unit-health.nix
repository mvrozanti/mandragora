{
  config,
  lib,
  pkgs,
  ...
}:

let
  systemDir = "/persistent/unit-health";
  systemctl = config.systemd.package;

  withSystemDir =
    file: builtins.replaceStrings [ "@systemDir@" ] [ systemDir ] (builtins.readFile file);

  notifyBin = import ../../pkgs/mandragora-notify.nix { inherit pkgs; };

  stamp = pkgs.writeShellApplication {
    name = "unit-health-stamp";
    bashOptions = [ "nounset" ];
    runtimeInputs = [
      pkgs.coreutils
      systemctl
    ];
    text = withSystemDir ../../../.local/bin/unit-health-stamp.sh;
  };

  notify = pkgs.writeShellApplication {
    name = "unit-health-notify";
    bashOptions = [
      "nounset"
      "pipefail"
    ];
    runtimeInputs = [
      pkgs.coreutils
      pkgs.gnugrep
      pkgs.curl
      pkgs.libnotify
      systemctl
      notifyBin
    ];
    text = withSystemDir ../../../.local/bin/unit-health-notify.sh;
  };

  userManagerProbe = pkgs.writeShellApplication {
    name = "user-manager-probe";
    runtimeInputs = [
      pkgs.systemd
      pkgs.coreutils
    ];
    text = builtins.readFile ../../../.local/bin/user-manager-probe.sh;
  };

  report = pkgs.writers.writePython3Bin "unit-health-report" {
    flakeIgnore = [ "E501" ];
  } (builtins.readFile ../../../.local/bin/unit-health-report.py);

  dropin = pkgs.replaceVars ../../snippets/unit-health-dropin.conf {
    stamp = "${stamp}/bin/unit-health-stamp";
  };
  self = ../../snippets/unit-health-self.conf;

  handlers = [
    "unit-health-failed@"
    "unit-health-recovered@"
  ];
  dropins = pkgs.linkFarm "unit-health-dropins" (
    lib.concatMap
      (
        scope:
        [
          {
            name = "lib/systemd/${scope}/service.d/50-unit-health.conf";
            path = dropin;
          }
        ]
        ++ map (h: {
          name = "lib/systemd/${scope}/${h}.service.d/90-unit-health-self.conf";
          path = self;
        }) handlers
      )
      [
        "system"
        "user"
      ]
  );

  handler = mode: {
    description = "Page on the ${mode} transition of %i";
    serviceConfig = {
      Type = "oneshot";
      Environment = "MANDRAGORA_NOTIFY_SOURCE=health";
      ExecStart = "${notify}/bin/unit-health-notify ${mode} %i";
    };
  };
  userHandler =
    mode:
    lib.recursiveUpdate (handler mode) {
      unitConfig.ConditionUser = "m";
    };

  sweep = {
    description = "Page long-running services that stopped and stayed down";
    serviceConfig = {
      Type = "oneshot";
      Environment = "MANDRAGORA_NOTIFY_SOURCE=health";
      ExecStart = "${notify}/bin/unit-health-notify sweep";
    };
  };
  sweepTimer = {
    description = "Look for services that stayed down every 5 minutes";
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnBootSec = "10min";
      OnUnitActiveSec = "5min";
    };
  };
in
{
  options.mandragora.unitHealthStamp = lib.mkOption {
    type = lib.types.str;
    readOnly = true;
    default = "${stamp}/bin/unit-health-stamp";
    description = "Command a unit runs on stop to record that it was healthy.";
  };

  config = {
    environment.systemPackages = [ report ];

    systemd.packages = [ dropins ];

    systemd.tmpfiles.rules = [
      "d ${systemDir} 0755 root root -"
    ];

    systemd.services."unit-health-failed@" = handler "failed";
    systemd.services."unit-health-recovered@" = handler "recovered";
    systemd.user.services."unit-health-failed@" = userHandler "failed";
    systemd.user.services."unit-health-recovered@" = userHandler "recovered";

    systemd.services.unit-health-sweep = sweep;
    systemd.timers.unit-health-sweep = sweepTimer;
    systemd.user.services.unit-health-sweep = lib.recursiveUpdate sweep {
      unitConfig.ConditionUser = "m";
    };
    systemd.user.timers.unit-health-sweep = sweepTimer;

    systemd.services.user-manager-probe = {
      description = "Page when the primary user's systemd manager stops answering";
      serviceConfig = {
        Type = "oneshot";
        User = "m";
        Environment = "XDG_RUNTIME_DIR=/run/user/1000";
        ExecStart = "${userManagerProbe}/bin/user-manager-probe";
        TimeoutStartSec = "1min";
      };
    };

    systemd.timers.user-manager-probe = {
      description = "Probe the primary user's systemd manager every 5 minutes";
      wantedBy = [ "timers.target" ];
      timerConfig = {
        OnBootSec = "5min";
        OnUnitActiveSec = "5min";
      };
    };

    systemd.user.services.unit-health-publish = {
      description = "Publish timer freshness for the watch.mvr.ac dead-man check";
      unitConfig.ConditionUser = "m";
      path = [
        pkgs.rsync
        pkgs.openssh
        systemctl
      ];
      environment.UNIT_HEALTH_SYSTEM_DIR = systemDir;
      serviceConfig = {
        Type = "oneshot";
        ExecStart = "${report}/bin/unit-health-report";
        Nice = 19;
        TimeoutStartSec = "5min";
      };
    };

    systemd.user.timers.unit-health-publish = {
      description = "Publish timer freshness every 15 minutes";
      wantedBy = [ "timers.target" ];
      timerConfig = {
        OnBootSec = "3min";
        OnUnitActiveSec = "15min";
      };
    };
  };
}
