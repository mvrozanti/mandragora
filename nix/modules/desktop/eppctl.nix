{ config, pkgs, ... }:

let
  eppctl = pkgs.writeShellApplication {
    name = "eppctl";
    runtimeInputs = [
      pkgs.coreutils
      pkgs.jq
      pkgs.procps
      pkgs.systemd
      config.hardware.nvidia.package.bin
    ];
    text = builtins.readFile ../../snippets/eppctl.sh;
  };

  # The installed command is the test's output, so a version that could do more
  # than lower speeds cannot be switched to.
  eppctlTested = pkgs.runCommandLocal "eppctl-tested" {
    nativeBuildInputs = [
      pkgs.python3
      pkgs.jq
    ];
  } "python3 ${../../snippets/test_eppctl.py} ${../../snippets/eppctl.sh} && ln -s ${eppctl} $out";
in
{
  environment.systemPackages = [ eppctlTested ];

  security.sudo.extraRules = [
    {
      users = [ "m" ];
      commands = [
        {
          command = "/run/current-system/sw/bin/eppctl";
          options = [ "NOPASSWD" ];
        }
      ];
    }
  ];
}
