{
  config,
  lib,
  pkgs,
  ...
}:

let
  guard = pkgs.callPackage ../../pkgs/port-guard { };
  wiring = pkgs.writers.writePython3Bin "port-wiring" {
    doCheck = false;
  } (builtins.readFile ../../../.local/bin/port-wiring.py);
  declared = pkgs.writeText "port-owners.json" (builtins.toJSON config.mandragora.portOwners);
  state = "/persistent/port-wiring/learned.json";
  pins = "/sys/fs/bpf/port-guard";
  run = "${wiring}/bin/port-wiring ${declared} ${sentByVps} ${state} ${pins}";

  vpsWiring = pkgs.writers.writePython3Bin "vps-wiring" {
    libraries = [ pkgs.python3Packages.pyyaml ];
    doCheck = false;
  } (builtins.readFile ../../../.local/bin/vps-wiring.py);
  tailnet = builtins.fromJSON (builtins.readFile ../../snippets/tailnet.json);
  # Fails when two stacks in the repo claim the same name, port or site.
  sentByVps = pkgs.runCommand "ports-the-vps-sends-requests-to.json" {
    nativeBuildInputs = [ vpsWiring ];
  } "vps-wiring repo ${../../hosts/mandragora-vps/compose} ${tailnet.desktop.ip} > $out";

  tools = [
    pkgs.iproute2
    pkgs.bpftools
    config.systemd.package
    config.virtualisation.docker.package
  ];
  environment.USER_MANAGER = "--machine=m@.host";

  # The guard reads the kernel's own structures, so it is tried on the kernel this machine will boot.
  vm = pkgs.vmTools.override { inherit (config.boot.kernelPackages) kernel; };
  guardTest = vm.runInLinuxVM (
    pkgs.runCommand "port-guard-test"
      {
        memSize = 1024;
        nativeBuildInputs = [
          pkgs.python3
          pkgs.iproute2
          pkgs.util-linux
          pkgs.bpftools
        ];
      }
      "python3 ${../../snippets/test_port_guard.py} ${lib.getExe guard} ${lib.getExe wiring} && mkdir -p $out"
  );
in
{
  options.mandragora.portOwners = lib.mkOption {
    type = lib.types.attrsOf lib.types.str;
    default = { };
    description = "Port number to the unit it belongs to, as \"user\" or \"system\", a space and the unit's name. Filled in from every declared server; ports not listed are learned on the running machine.";
  };

  config = {
    system.checks = [
      guardTest
      (pkgs.runCommand "port-wiring-test" {
        nativeBuildInputs = [ pkgs.python3 ];
      } "python3 ${../../snippets/test_port_wiring.py} ${lib.getExe wiring} && touch $out")
      (pkgs.runCommand "vps-wiring-test" {
        nativeBuildInputs = [ pkgs.python3 ];
      } "python3 ${../../snippets/test_vps_wiring.py} ${lib.getExe vpsWiring} && touch $out")
    ];

    # The live fin page still sends autopilot requests here, but its agent is retired. No unit has this name, so the
    # port is refused to all.
    mandragora.portOwners."8765" = "system nobody.service";

    environment.systemPackages = [ vpsWiring ];

    systemd.user.services.vps-wiring = {
      description = "Fail, and so page, while two containers on the VPS answer to the same name, port or site";
      unitConfig.ConditionUser = "m";
      path = [ pkgs.openssh ];
      serviceConfig = {
        Type = "oneshot";
        ExecStart = "${lib.getExe vpsWiring} live";
        TimeoutStartSec = "2min";
      };
    };
    systemd.user.timers.vps-wiring = {
      description = "Look for crossed wires on the VPS every 15 minutes";
      wantedBy = [ "timers.target" ];
      timerConfig = {
        OnBootSec = "5min";
        OnUnitActiveSec = "15min";
      };
    };

    systemd.tmpfiles.rules = [ "d /persistent/port-wiring 0755 root root -" ];

    systemd.services.port-guard = {
      description = "Refuse a server's port to every other program";
      wantedBy = [ "multi-user.target" ];
      before = [ "user@1000.service" ];
      unitConfig.RequiresMountsFor = "/persistent";
      path = tools;
      inherit environment;
      serviceConfig = {
        Type = "oneshot";
        RemainAfterExit = true;
        ExecStart = "${lib.getExe guard} load";
        ExecStartPost = "${run} --boot";
        TimeoutStartSec = "30s";
        ExecStop = "${lib.getExe guard} unload";
      };
    };

    # A port that changes hands has to change hands in the guard before the new owner is started.
    system.activationScripts.port-wiring = {
      deps = [ "etc" ];
      text = "[ ! -e ${pins}/guarded ] || PATH=${lib.makeBinPath tools}:$PATH USER_MANAGER=${environment.USER_MANAGER} ${run} --before-restarts || true";
    };

    systemd.services.port-wiring = {
      description = "Learn whose port is whose, tell the guard, and fail, and so page, while a server's port is answered by another program";
      after = [ "port-guard.service" ];
      path = tools;
      inherit environment;
      serviceConfig = {
        Type = "oneshot";
        ExecStart = run;
        # Once a minute; only what it finds is worth a line.
        LogLevelMax = "warning";
        TimeoutStartSec = "30s";
      };
    };
    systemd.timers.port-wiring = {
      description = "Look for miswired ports every minute";
      wantedBy = [ "timers.target" ];
      timerConfig = {
        OnBootSec = "2min";
        OnUnitActiveSec = "1min";
      };
    };
  };
}
