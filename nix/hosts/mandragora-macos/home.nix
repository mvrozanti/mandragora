{ lib, pkgs, ... }:

let
  cmdAsCtrl = true;
  ctrlBytes = {
    a = "01";
    b = "02";
    c = "03";
    d = "04";
    e = "05";
    g = "07";
    i = "09";
    j = "0a";
    k = "0b";
    l = "0c";
    n = "0e";
    o = "0f";
    p = "10";
    q = "11";
    r = "12";
    s = "13";
    t = "14";
    u = "15";
    w = "17";
    x = "18";
    y = "19";
    z = "1a";
  };
  cmdAsCtrlBindings = lib.mapAttrs' (
    k: v: lib.nameValuePair "cmd+${k}" "send_text all \\x${v}"
  ) ctrlBytes;
in
{
  home.packages = with pkgs; [
    coreutils
    gnused
    gnugrep
    gawk
    findutils
    gnutar
    diffutils
    flock
    iproute2mac
    pngpaste
    jdk
    nodejs
    python3
    socat
    uv
  ];

  home.file.".hammerspoon/init.lua".source = ../../../.config/hammerspoon/init.lua;
  home.file.".config/tridactyl" = {
    source = ../../../.config/tridactyl;
    recursive = true;
  };

  programs.firefox = {
    enable = true;
    package = null;
    darwinDefaultsId = "org.mozilla.firefox";
    nativeMessagingHosts = [ pkgs.tridactyl-native ];
    globalExtensions = [ pkgs.tridactyl ];
  };

  programs.zsh.initExtra = builtins.readFile ../../../.config/zsh/zshrc-macos.zsh;

  programs.kitty = {
    font.size = lib.mkForce 13.5;
    settings = {
      listen_on = lib.mkForce "unix:/tmp/kitty";
      macos_option_as_alt = "yes";
      background_blur = "32";
    };
    keybindings = {
      "cmd+f" = "toggle_maximized";
    }
    // (if cmdAsCtrl then cmdAsCtrlBindings else { });
  };
}
