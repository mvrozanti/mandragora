# The memory of a small machine really runs out. memory-guard has to stop the newest job, leave the older ones and the
# service that started it alone, and the machine has to keep answering. Takes about two minutes.
{ pkgs }:

let
  python = "${pkgs.python3}/bin/python3";
  hog = ./memory-guard/hog.py;
  server = ./memory-guard/server.py;
in
pkgs.testers.runNixOSTest {
  name = "memory-guard";
  globalTimeout = 240;
  nodes.machine =
    { lib, ... }:
    {
      imports = [ ../modules/core/memory-guard.nix ];
      virtualisation.memorySize = 3072;
      virtualisation.cores = 4;
      # As on the desktop: swap is compressed memory, so it looks half empty when the real memory is gone.
      zramSwap = {
        enable = true;
        memoryPercent = 150;
      };
      boot.kernel.sysctl."vm.swappiness" = 1;
      # The test harness panics when the kernel has to kill something; the desktop does not.
      boot.kernel.sysctl."vm.panic_on_oom" = lib.mkForce 0;
      users.users.m = {
        isNormalUser = true;
        uid = 1000;
        linger = true;
      };
      systemd.services.server = {
        wantedBy = [ "multi-user.target" ];
        serviceConfig.ExecStart = "${python} ${server} ${hog}";
      };
    };
  testScript = builtins.replaceStrings [ "@python@" "@hog@" ] [ python "${hog}" ] (
    builtins.readFile ./memory-guard/script.py
  );
}
