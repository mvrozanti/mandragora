{ config, pkgs, ... }:

{
  networking.hostName = "mandragora";

  networking.useDHCP = false;
  networking.interfaces.enp8s0 = {
    useDHCP = false;
    ipv4.addresses = [
      {
        address = "192.168.0.27";
        prefixLength = 24;
      }
    ];
    tempAddress = "default";
  };
  networking.defaultGateway = {
    address = "192.168.0.1";
    interface = "enp8s0";
    metric = 100;
  };

  boot.kernel.sysctl = {
    "net.ipv6.conf.enp8s0.accept_ra" = 2;
    "net.ipv6.conf.enp8s0.autoconf" = 1;
  };

  services.dnsmasq = {
    enable = true;
    resolveLocalQueries = false;
    settings = {
      server = [
        "1.1.1.1"
        "1.0.0.1"
      ];
      addn-hosts = [ config.sops.templates."hosts-oracle".path ];
      listen-address = "127.0.0.1";
      bind-interfaces = true;
    };
  };

  users.mutableUsers = false;

  users.users.m = {
    isNormalUser = true;
    description = "Mandragora Primary User";
    extraGroups = [
      "input"
      "networkmanager"
      "wheel"
      "video"
      "audio"
      "i2c"
      "plugdev"
      "ydotool"
    ];
    shell = pkgs.zsh;
    linger = true;
  };

  programs.nix-ld.enable = true;

  programs.gpu-screen-recorder.enable = true;

  systemd.settings.Manager.DefaultTimeoutStopSec = "20s";
  # A Steam scope ignored SIGTERM and held a reboot for the 90 s default.
  systemd.user.settings.Manager.DefaultTimeoutStopSec = "10s";

  environment.systemPackages = with pkgs; [
    gemini-cli
    axon
    nodejs
    rofi
    wl-clipboard
    grim
    slurp
    wf-recorder
    satty
    playerctl
    brightnessctl
    pamixer
    pulseaudio
    mpc
    pavucontrol
    crosspipe
    cliphist
    nemo
    scrcpy
    polkit_gnome
    zoxide
    xsel
    xev
    wev
    gnumake
    gcc
    cmake
    yarn
    gawk
    dmidecode
    iotop
    dnsmasq
    (texlive.withPackages (
      ps: with ps; [
        scheme-small
        latexmk
        biber
        biblatex
        changepage
        dashrule
        enumitem
        environ
        fontawesome
        ifmtarg
        logreq
        multirow
        tcolorbox
        tikzfill
        titlesec
        trimspaces
        academicons
        babel-portuges
        lato
      ]
    ))
    sqlite
    postgresql
  ];
}
