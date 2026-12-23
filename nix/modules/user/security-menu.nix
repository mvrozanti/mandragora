{ pkgs, ... }:

let
  security-menu = pkgs.writeShellApplication {
    name = "security-menu";
    text = ''
      VULN_NOISE=${../../hosts/mandragora-vps/compose/vuln/static/noise.json} exec ${pkgs.python3}/bin/python3 ${../../snippets/security-menu.py} "$@"
    '';
    runtimeInputs = with pkgs; [
      rofi
      libnotify
      xdg-utils
      procps
      systemd
      tmux
    ];
    checkPhase = ''
      runHook preCheck
      testdir=$(mktemp -d)
      cp ${../../snippets/security-menu.py} "$testdir/security-menu.py"
      cp ${../../snippets/test_security_menu.py} "$testdir/test_security_menu.py"
      ${pkgs.python3}/bin/python3 "$testdir/test_security_menu.py"
      runHook postCheck
    '';
  };
in
{
  home.packages = [ security-menu ];
}
