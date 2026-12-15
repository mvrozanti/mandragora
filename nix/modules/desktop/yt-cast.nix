{ lib, pkgs, ... }:

let
  port = 8099;
  lan = "enp8s0";
  deviceName = "mandragora-desktop";
  mpvArgs = [
    "--autofit=1280x720"
    "--geometry=50%:50%"
  ];
  escapeSystemdSpecifiers = lib.replaceStrings [ "%" ] [ "%%" ];
  ssdpGroup = "239.255.255.250";
  # yt-cast-receiver 2.1.0 is broken against YouTube's current lounge API
  # (upstream breakage, no fixed release yet). Disabled so it stops
  # crash-looping and paging the phone on every boot; the
  # yt-cast-upstream-watch timer below pages once when a fixed release lands,
  # and re-enabling is flipping this flag back to true plus the version bump.
  ytCastEnabled = false;
  igmpKeepalive = pkgs.writers.writePython3Bin "igmp-keepalive" {
    flakeIgnore = [ "E501" ];
  } (builtins.readFile ../../snippets/igmp-keepalive.py);
  watchBin = pkgs.writers.writePython3Bin "yt-cast-upstream-watch" {
    flakeIgnore = [ "E501" ];
  } (builtins.readFile ../../snippets/yt-cast-upstream-watch.py);
  notifyBin = import ../../pkgs/mandragora-notify.nix { inherit pkgs; };
in
{
  systemd.user.services.yt-cast = {
    description = "yt-cast-mpv — YouTube Cast receiver advertising mandragora-desktop over DIAL";
    enable = ytCastEnabled;
    wantedBy = [ "hyprland-session.target" ];
    partOf = [ "hyprland-session.target" ];
    after = [ "hyprland-session.target" ];
    serviceConfig = {
      Type = "simple";
      ExecStart = "${pkgs.yt-cast-mpv}/bin/yt-cast-mpv";
      Restart = "on-failure";
      RestartSec = "1min";
      # Startup reaches YouTube's lounge API once; without internet, or while
      # YouTube's API rejects the pairing session (upstream breakage in
      # yt-cast-receiver 2.1.0, no fixed release yet), the process exits
      # uncaught. Back off exponentially so a transient outage self-heals,
      # but bound the retries so a multi-day upstream breakage stops
      # crash-looping and stops paging the phone. Once the start limit is
      # hit the unit stays failed until a reboot or:
      #   systemctl --user reset-failed yt-cast && systemctl --user restart yt-cast
      RestartSteps = 6;
      RestartMaxDelaySec = "1h";
      Environment = [
        "YT_CAST_DEVICE_NAME=${deviceName}"
        "YT_CAST_PORT=${toString port}"
        "YT_CAST_INTERFACES=${lan}"
        "YT_CAST_MPV_ARGS=\"${escapeSystemdSpecifiers (lib.concatStringsSep " " mpvArgs)}\""
      ];
    };
    # Start-limit directives live in [Unit], not [Service]; 12 starts within
    # one day is the bound that stops the multi-day upstream-breakage loop.
    unitConfig = {
      StartLimitIntervalSec = "1day";
      StartLimitBurst = 12;
    };
  };

  systemd.services.yt-cast-igmp-keepalive = {
    description = "Re-announce SSDP multicast membership on ${lan} so the router's IGMP snooping keeps forwarding phone discovery to yt-cast";
    wantedBy = [ "multi-user.target" ];
    wants = [ "network-online.target" ];
    after = [ "network-online.target" ];
    serviceConfig = {
      ExecStart = "${igmpKeepalive}/bin/igmp-keepalive --interface ${lan} --interval 60 ${ssdpGroup}";
      Restart = "always";
      RestartSec = "10s";
      DynamicUser = true;
      AmbientCapabilities = [ "CAP_NET_RAW" ];
      CapabilityBoundingSet = [ "CAP_NET_RAW" ];
      NoNewPrivileges = true;
      ProtectSystem = "strict";
      ProtectHome = true;
      PrivateTmp = true;
      RestrictAddressFamilies = [
        "AF_INET"
        "AF_UNIX"
        "AF_NETLINK"
      ];
      MemoryMax = "64M";
    };
  };

  systemd.user.services.yt-cast-upstream-watch = {
    description = "Page once when a yt-cast-receiver release newer than the pinned one lands";
    path = [
      pkgs.curl
      pkgs.jq
      pkgs.coreutils
      pkgs.libnotify
    ];
    environment = {
      MANDRAGORA_REPO = "/etc/nixos/mandragora";
      MANDRAGORA_NOTIFY_BIN = "${notifyBin}/bin/mandragora-notify";
      MANDRAGORA_NOTIFY_SOURCE = "yt-cast";
      MANDRAGORA_NOTIFY_TITLE = "yt-cast";
    };
    serviceConfig = {
      Type = "oneshot";
      ExecStart = "${watchBin}/bin/yt-cast-upstream-watch";
    };
  };

  systemd.user.timers.yt-cast-upstream-watch = {
    description = "Daily: is there a fixed yt-cast-receiver release?";
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnCalendar = "daily";
      Persistent = true;
      RandomizedDelaySec = "2h";
    };
  };

  networking.firewall.interfaces.${lan} = {
    allowedTCPPorts = [ port ];
    allowedUDPPorts = [ 1900 ];
  };
}
