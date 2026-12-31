# A real boot with the port guard: it must be in force before the user's services start, and never make them wait.
{ pkgs }:

let
  learned = pkgs.writeText "learned.json" (
    builtins.toJSON [
      [
        "*"
        7000
        "user server.service"
        "defined-before-the-reboot"
      ]
    ]
  );
in
pkgs.testers.runNixOSTest {
  name = "port-guard-boot";
  nodes.machine =
    { lib, pkgs, ... }:
    {
      imports = [ ../modules/audits/port-wiring.nix ];
      system.checks = lib.mkForce [ ];
      boot.kernelPackages = pkgs.linuxPackages_zen;
      virtualisation.docker.enable = true;
      virtualisation.memorySize = 2048;
      users.users.m = {
        isNormalUser = true;
        uid = 1000;
        linger = true;
      };
      systemd.tmpfiles.rules = [ "C /persistent/port-wiring/learned.json 0644 root root - ${learned}" ];
      # Asks for the server's port as early as a user service can, while the server itself is still down.
      systemd.user.services.thief = {
        wantedBy = [ "default.target" ];
        serviceConfig.ExecStart = "${pkgs.python3}/bin/python3 -m http.server 7000 --directory /var/empty";
      };
    };
  testScript = builtins.readFile ./port-guard-boot/script.py;
}
