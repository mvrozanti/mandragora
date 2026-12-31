{
  config,
  lib,
  pkgs,
  ...
}:

let
  wiring = pkgs.writers.writePython3Bin "port-wiring" {
    doCheck = false;
  } (builtins.readFile ../../../.local/bin/port-wiring.py);
  declared = pkgs.writeText "port-owners.json" (builtins.toJSON config.mandragora.portOwners);
in
{
  options.mandragora.portOwners = lib.mkOption {
    type = lib.types.attrsOf lib.types.str;
    default = { };
    description = "Port number to the unit it belongs to, as \"user\" or \"system\", a space and the unit's name. Filled in from every declared server; ports not listed are learned on the running machine.";
  };

  config = {
    system.checks = [
      (pkgs.runCommand "port-wiring-test" {
        nativeBuildInputs = [ pkgs.python3 ];
      } "python3 ${../../snippets/test_port_wiring.py} ${wiring}/bin/port-wiring && touch $out")
    ];

    systemd.user.services.port-wiring = {
      description = "Fail, and so page, while another program answers on a server's port";
      unitConfig.ConditionUser = "m";
      path = [
        pkgs.iproute2
        config.systemd.package
      ];
      serviceConfig = {
        Type = "oneshot";
        ExecStart = "${wiring}/bin/port-wiring ${declared} %S/port-wiring.json";
        # Once a minute; only what it finds is worth a line.
        LogLevelMax = "err";
        TimeoutStartSec = "30s";
      };
    };
    systemd.user.timers.port-wiring = {
      description = "Look for miswired ports every minute";
      wantedBy = [ "timers.target" ];
      timerConfig = {
        OnBootSec = "2min";
        OnUnitActiveSec = "1min";
      };
    };
  };
}
