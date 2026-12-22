{ config, pkgs, ... }:

let
  src = ../../hosts/mandragora-phone/bridge/server.py;
  servicesJson = ../../hosts/mandragora-vps/compose/hub/static/services.json;
  tailnetJson = ../../snippets/tailnet.json;
  identityJson = ../../hosts/mandragora-phone/identity.json;
  metricsJson = config.mandragora.monitoring.phonePanelsJson;
  stateDir = "/home/m/.local/state/phone-bridge";
  forwardFile = "${stateDir}/forward.json";
  phoneForward = pkgs.writeShellApplication {
    name = "phone-forward";
    runtimeInputs = [
      pkgs.jq
      pkgs.procps
      pkgs.coreutils
    ];
    runtimeEnv.PHONE_FORWARD_FILE = forwardFile;
    text = builtins.readFile ../../../.local/bin/phone-forward.sh;
  };
  officePdf = pkgs.writeShellApplication {
    name = "office-pdf";
    runtimeInputs = [
      pkgs.coreutils
      pkgs.systemd
    ];
    runtimeEnv = {
      OFFICE_PDF_BWRAP = "${pkgs.bubblewrap}/bin/bwrap";
      OFFICE_PDF_SOFFICE = "${pkgs.libreoffice}/bin/soffice";
      OFFICE_PDF_PATH = "${pkgs.bash}/bin:${pkgs.coreutils}/bin";
    };
    text = builtins.readFile ../../../.local/bin/office-pdf.sh;
  };
  phoneMedia = pkgs.writeShellApplication {
    name = "phone-media";
    runtimeInputs = [
      pkgs.python3
      pkgs.imagemagick
    ];
    runtimeEnv.PHONE_MEDIA_FONT = "${pkgs.dejavu_fonts}/share/fonts/truetype/DejaVuSans.ttf";
    text = ''
      exec python3 ${../../../.local/bin/phone-media.py} "$@"
    '';
  };
in
{
  networking.firewall.interfaces.tailscale0.allowedTCPPorts = [ 6600 ];

  environment.systemPackages = [
    phoneMedia
    phoneForward
  ];

  security.polkit.extraConfig = builtins.readFile ../../../.local/share/polkit-rules/phone-power.js;

  systemd.user.services.phone-media-archive = {
    description = "Drain the phone through the mandragora app into ~/Pictures/PhoneInbox, and delete from the phone what is archived and 30 days old";
    after = [ "phone-bridge.service" ];
    serviceConfig = {
      Type = "oneshot";
      ExecStart = "${phoneMedia}/bin/phone-media archive";
      TimeoutStartSec = "30min";
      Nice = 19;
      IOSchedulingClass = "idle";
    };
  };

  systemd.user.timers.phone-media-archive = {
    description = "Phone media drain timer";
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnBootSec = "6min";
      OnUnitInactiveSec = "10min";
      RandomizedDelaySec = "30s";
      Persistent = true;
    };
  };

  mandragora.hub.services.phone-bridge = {
    port = 6688;
    userService = true;
    systemd = {
      description = "phone-bridge — config, desktop volume, playback lease and lyrics for the phone over the tailnet";
      wantedBy = [ "default.target" ];
      after = [ "mpd.service" ];
      restartTriggers = [
        (builtins.readFile src)
        (builtins.readFile metricsJson)
      ];
      path = [
        pkgs.wireplumber
        pkgs.playerctl
        pkgs.libnotify
        pkgs.wl-clipboard
        "/run/current-system/sw"
        "/etc/profiles/per-user/m"
      ];
      environment = {
        PHONE_BRIDGE_HOST = "0.0.0.0";
        PHONE_BRIDGE_PORT = "6688";
        PHONE_BRIDGE_OFFICE_PDF = "${officePdf}/bin/office-pdf";
        PHONE_BRIDGE_MUSIC_DIR = "/home/m/Music";
        PHONE_BRIDGE_STATE = stateDir;
        PHONE_BRIDGE_FORWARD_FILE = forwardFile;
        PHONE_BRIDGE_APP_DIR = "/home/m/.local/share/mandragora-phone/app";
        PHONE_BRIDGE_SERVICES_JSON = "${servicesJson}";
        PHONE_BRIDGE_METRICS_JSON = "${metricsJson}";
        PHONE_BRIDGE_TAILNET_JSON = "${tailnetJson}";
        PHONE_BRIDGE_IDENTITY_JSON = "${identityJson}";
        PHONE_BRIDGE_OPENCODE_PASSWORD = "/home/m/.local/state/opencode/server-password";
        PHONE_BRIDGE_CLAUDE_PASSWORD = "/home/m/.local/state/claude-bridge/server-password";
      };
      serviceConfig = {
        Type = "simple";
        ExecStart = "${pkgs.python3}/bin/python3 ${src}";
        Restart = "on-failure";
        RestartSec = "5s";
        MemoryMax = "512M";
        CPUWeight = 1000;
        IOWeight = 1000;
      };
    };
  };
}
