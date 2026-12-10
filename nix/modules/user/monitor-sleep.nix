{ pkgs, ... }:

let
  monitor-sleep = pkgs.writeShellApplication {
    name = "monitor-sleep";
    runtimeInputs = with pkgs; [
      hyprland
      systemd
      coreutils
      libnotify
      rofi
    ];
    text = builtins.readFile ../../snippets/monitor-sleep.sh;
  };
in
{
  home.packages = [ monitor-sleep ];
}
