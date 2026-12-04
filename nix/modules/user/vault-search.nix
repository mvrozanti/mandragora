{ pkgs, ... }:

let
  vaultSearch = pkgs.writers.writePython3Bin "vault-search" {
    flakeIgnore = [
      "E501"
      "E203"
      "W503"
    ];
  } (builtins.readFile ../../snippets/vault-search.py);
in
{
  home.packages = [ vaultSearch ];

  systemd.user.services.vault-search-reindex = {
    Unit = {
      Description = "Rebuild the semantic vault search index";
    };
    Service = {
      Type = "oneshot";
      ExecStart = "${vaultSearch}/bin/vault-search --reindex";
      TimeoutStartSec = "45min";
      Nice = 19;
      IOSchedulingClass = "idle";
    };
  };

  systemd.user.timers.vault-search-reindex = {
    Unit = {
      Description = "Periodic vault semantic reindex";
    };
    Timer = {
      OnBootSec = "2min";
      OnUnitActiveSec = "10min";
      RandomizedDelaySec = "30s";
    };
    Install = {
      WantedBy = [ "timers.target" ];
    };
  };
}
