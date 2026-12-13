{ config, pkgs, ... }:

let
  padmode = pkgs.writers.writePython3Bin "padmode" {
    libraries = [ pkgs.python3Packages.evdev ];
    flakeIgnore = [ "E501" ];
  } (builtins.readFile ../../../.local/bin/padmode.py);
  padmodeSelftest = pkgs.writers.writePython3Bin "padmode-selftest" {
    libraries = [ pkgs.python3Packages.evdev ];
    flakeIgnore = [ "E501" ];
  } (builtins.readFile ../../../.local/bin/padmode-selftest.py);
in
{
  environment.systemPackages = [
    padmode
    padmodeSelftest
  ];

  # The daemon's virtual keyboard must bypass keyd: keyd swaps Esc and
  # CapsLock, which would turn the pad's Esc button into CapsLock.
  services.keyd.keyboards.default.ids = [
    "-7064:0001"
    "-7064:0002"
  ];

  systemd.user.services.padmode = {
    description = "padmode: a PlayStation pad drives the desktop after a button code";
    wantedBy = [ "graphical-session.target" ];
    partOf = [ "graphical-session.target" ];
    after = [ "graphical-session.target" ];
    path = [
      config.programs.hyprland.package
      pkgs.rofi
      pkgs.playerctl
      pkgs.wireplumber
      pkgs.libnotify
      pkgs.wvkbd
      pkgs.procps
      pkgs.bash
    ];
    serviceConfig = {
      ExecStart = "${padmode}/bin/padmode";
      Restart = "on-failure";
      RestartSec = "3s";
    };
  };
}
