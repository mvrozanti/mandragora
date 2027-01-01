{ lib, pkgs, ... }:

let
  secretPatterns = ../../../.local/share/mandragora-audit/lib/secret-patterns.txt;

  mandragoraVault =
    pkgs.writers.writePython3Bin "mandragora-vault"
      {
        flakeIgnore = [
          "E501"
          "W503"
          "W504"
        ];
      }
      (
        builtins.replaceStrings [ "@secretPatterns@" ] [ "${secretPatterns}" ] (
          builtins.readFile ../../../.local/bin/mandragora-vault.py
        )
      );

  vaultHooks = pkgs.writeShellScriptBin "pre-commit" "exec ${mandragoraVault}/bin/mandragora-vault check --staged";

  publishBothersNobody = pkgs.runCommand "vault-publish-bothers-nobody" {
    nativeBuildInputs = [
      pkgs.git
      pkgs.python3
    ];
  } "python3 ${../../snippets/test_vault_publish.py} ${lib.getExe mandragoraVault} && touch $out";
in
{
  home.packages = [ mandragoraVault ];

  home.extraBuilderCommands = "test -e ${publishBothersNobody}";

  programs.git.includes = [
    {
      condition = "gitdir:~/Documents/mandragora-desktop-obsidian-vault/";
      contents.core.hooksPath = "${vaultHooks}/bin";
    }
  ];
}
