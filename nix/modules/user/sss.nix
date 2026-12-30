{ osConfig, pkgs, ... }:

let
  sss = pkgs.writeShellApplication {
    name = "sss";
    runtimeInputs = with pkgs; [
      coreutils
      findutils
      fzf
      gawk
      git
      gnugrep
      gnused
      jq
      procps
      sops
      yq
    ];
    runtimeEnv.AGE_KEY = osConfig.sops.age.keyFile;
    text = builtins.readFile ../../../.local/bin/sss.sh;
  };

  # The tested copy is the one installed, so an sss that leaks or loses a
  # secret cannot be switched to.
  sssTested =
    pkgs.runCommand "sss-tested"
      {
        nativeBuildInputs = with pkgs; [
          age
          git
          procps
          sops
          tmux
          util-linux
        ];
      }
      "bash ${../../../.local/bin/sss_test.sh} ${sss}/bin/sss ${../../../.local/bin/mandragora-sops-decrypt.sh} && ln -s ${sss} $out";
in
{
  home.packages = [ sssTested ];
}
