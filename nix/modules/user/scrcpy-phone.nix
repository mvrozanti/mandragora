{ pkgs, ... }:

let
  scrcpy-phone = pkgs.writeShellApplication {
    name = "scrcpy-phone";
    text = builtins.readFile ../../../.local/bin/scrcpy-phone.sh;
    runtimeInputs = with pkgs; [
      android-tools
      scrcpy
      coreutils
      jq
    ];
  };
in
{
  home.packages = [ scrcpy-phone ];
}
