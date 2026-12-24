{ pkgs, ... }:

let
  nbVaultSync = pkgs.writers.writePython3Bin "nb-vault-sync" {
    libraries = [ pkgs.python3Packages.requests ];
    flakeIgnore = [
      "E501"
      "E402"
    ];
  } (builtins.readFile ../../snippets/nb-vault-sync.py);
in
{
  home.packages = [ nbVaultSync ];

  # The mirror used to be a manual /nb-sync skill; it now refreshes on its own
  # so the Open Notebook copy stays current without anyone remembering to run it.
  systemd.user.services.nb-vault-sync = {
    Unit = {
      Description = "One-way mirror of the knowledge vault into Open Notebook (nb.mvr.ac)";
      ConditionPathExists = "%h/Documents/mandragora-desktop-obsidian-vault";
    };
    Service = {
      Type = "oneshot";
      ExecStart = "${nbVaultSync}/bin/nb-vault-sync";
      TimeoutStartSec = "300";
    };
  };

  systemd.user.timers.nb-vault-sync = {
    Unit = {
      Description = "Refresh the Open Notebook mirror every 15 minutes";
    };
    Timer = {
      OnBootSec = "2min";
      OnUnitActiveSec = "15min";
      Persistent = false;
    };
    Install = {
      WantedBy = [ "timers.target" ];
    };
  };
}
