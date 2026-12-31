{
  config,
  lib,
  pkgs,
  ...
}:

let
  oom = import ../../snippets/oom-classes.nix;
  cfg = config.mandragora.memeWeb;
  memePkgs = pkgs.callPackage ../../pkgs/meme-cli.nix { };
  supervisor = import ../../pkgs/idle-socket-supervisor.nix { inherit pkgs; };
  stateDir = "/home/m/.local/share/meme";
  sidecarRoots = lib.concatMapStringsSep ":" toString cfg.sidecarRoots;
  libraryRoots = lib.concatMapStringsSep ":" toString cfg.roots;
  nightlyTag = pkgs.writeShellApplication {
    name = "meme-nightly-tag";
    runtimeInputs = [
      memePkgs.meme
      pkgs.coreutils
    ];
    text = builtins.readFile ../../snippets/meme-nightly-tag.sh;
  };
in
{
  options.mandragora.memeWeb = {
    enable = lib.mkOption {
      type = lib.types.bool;
      default = false;
      description = "Enable meme.mvr.ac, meme search and tagging runner (port 8093, user service).";
    };
    roots = lib.mkOption {
      type = lib.types.listOf lib.types.path;
      description = ''
        The library: the folders meme.mvr.ac searches, the Start button
        and the nightly run tag, the reindex button refreshes, and a bare
        `vfind` indexes. Set per host; no default.
      '';
    };
    listenHost = lib.mkOption {
      type = lib.types.str;
      default = "127.0.0.1";
      description = ''
        Address meme-server binds. Defaults to loopback. Set to the host's
        tailscale IP so the VPS caddy proxy (meme.mvr.ac) can reach it while
        the tailscale0-only firewall keeps port 8093 off the LAN/public net.
      '';
    };
    sidecarRoots = lib.mkOption {
      type = lib.types.listOf lib.types.path;
      default = [ ];
      description = ''
        Directories whose media must stay byte-identical: tags for files
        under them go to a `<file>.xmp` sidecar instead of into the file.
      '';
    };
    nightly = {
      start = lib.mkOption {
        type = lib.types.str;
        default = "02:30";
        description = "Time of day the nightly tagging run starts.";
      };
      until = lib.mkOption {
        type = lib.types.str;
        default = "06:30";
        description = "Time of day the nightly tagging run stops, wherever it is.";
      };
    };
  };

  config = lib.mkIf cfg.enable {
    environment.sessionVariables.VTAG_SEARCH_ROOTS = libraryRoots;

    systemd.user.services.meme-nightly-tag = {
      description = "Tag the library's untagged memes and refresh the meme.mvr.ac index";
      environment = {
        VTAG_STATE_DIR = stateDir;
        VTAG_SIDECAR_ROOTS = sidecarRoots;
        VTAG_SEARCH_ROOTS = libraryRoots;
        MEME_NIGHTLY_UNTIL = cfg.nightly.until;
      };
      serviceConfig = {
        Type = "oneshot";
        ExecStart = "${nightlyTag}/bin/meme-nightly-tag";
        Nice = 15;
        IOSchedulingClass = "idle";
        TimeoutStartSec = "6h";
        MemoryMax = "6G";
      };
    };

    systemd.user.timers.meme-nightly-tag = {
      description = "Nightly trigger for meme tagging, inside the hours the operator sleeps";
      wantedBy = [ "timers.target" ];
      timerConfig = {
        OnCalendar = "*-*-* ${cfg.nightly.start}:00";
        Persistent = false;
      };
    };

    # It holds the whole search index in memory, for a few minutes of use a day.
    systemd.user.sockets.meme-web = {
      description = "meme.mvr.ac socket: holds :8093 while the server is stopped";
      wantedBy = [ "sockets.target" ];
      listenStreams = [ "${cfg.listenHost}:8093" ];
      unitConfig.ConditionUser = "m";
      socketConfig.FreeBind = true; # tailscale may come up later
    };

    mandragora.hub.services.meme-web = {
      maxRuntime = "12h";
      port = 8093;
      userService = true;
      systemd = {
        description = "meme.mvr.ac — meme search and tagging runner: woken by its socket, stops after 15 idle minutes unless it is tagging or reindexing";
        requires = [ "meme-web.socket" ];
        after = [ "meme-web.socket" ];
        environment = {
          VTAG_STATE_DIR = stateDir;
          VTAG_SIDECAR_ROOTS = sidecarRoots;
          VTAG_SEARCH_ROOTS = libraryRoots;
          VTAG_HUB_LISTEN_HOST = "127.0.0.1";
          VTAG_HUB_LISTEN_PORT = "@UPSTREAM_PORT@";
          VTAG_HUB_VTAG_BIN = "${memePkgs.meme}/bin/meme";
          UPSTREAM_ADDR = "127.0.0.1";
          UPSTREAM_PORT = "28093-28100";
          IDLE_TIMEOUT = "900";
          STARTUP_TIMEOUT = "60";
          BUSY_CHECK = "${pkgs.procps}/bin/pgrep -f '^[^ ]+ [^ ]+-meme-src/(cli|find)[.]py'";
        };
        serviceConfig = {
          ExecStart = "${supervisor}/bin/idle-socket-supervisor ${memePkgs.meme-server}/bin/meme-server";
          Restart = "on-failure";
          RestartSec = "5s";
          ProtectHome = false;
          PrivateTmp = true;
          NoNewPrivileges = true;
          RestrictAddressFamilies = "AF_UNIX AF_INET AF_INET6";
          MemoryMax = "1G";
          OOMScoreAdjust = oom.ordinary;
        };
      };
    };
  };
}
