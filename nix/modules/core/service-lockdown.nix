{
  config,
  lib,
  pkgs,
  ...
}:

let
  oom = import ../../snippets/oom-classes.nix;
  table = import ../../snippets/service-lockdown.nix {
    inherit lib;
    stamp = config.mandragora.unitHealthStamp;
  };
  models = builtins.fromJSON (builtins.readFile ../../snippets/local-llm-models.json);
  uid = "1000"; # users.users.m sets none, so there is nothing to read it from

  dropins = pkgs.linkFarm "service-lockdown-dropins" (
    lib.concatLists (
      lib.mapAttrsToList (
        scope:
        lib.mapAttrsToList (
          unit: text: {
            name = "lib/systemd/${scope}/${unit}.service.d/60-lockdown.conf";
            path = pkgs.writeText "${unit}-lockdown.conf" text;
          }
        )
      ) table
    )
  );

  # A session bus that can start, stop and query existing units and nothing else:
  # no transient units and no environment changes.
  manager = "org.freedesktop.systemd1";
  unitCalls =
    map (method: "--call=${manager}=${manager}.Manager.${method}@/org/freedesktop/systemd1") [
      "StartUnit"
      "StopUnit"
      "RestartUnit"
      "GetUnit"
      "LoadUnit"
      "Subscribe"
      "Unsubscribe"
    ]
    ++ properties manager "/*" [
      "Get"
      "GetAll"
    ]
    ++ [ "--broadcast=${manager}=*@/*" ];

  properties =
    name: path: methods:
    map (method: "--call=${name}=org.freedesktop.DBus.Properties.${method}@${path}") methods;

  login = "org.freedesktop.login1";
  powerCalls =
    map (method: "--call=${login}=${login}.Manager.${method}@/org/freedesktop/login1") [
      "CanReboot"
      "CanPowerOff"
      "ListInhibitors"
      "Reboot"
      "RebootWithFlags"
      "PowerOff"
      "PowerOffWithFlags"
      "SetWallMessage"
    ]
    ++ properties login "/*" [
      "Get"
      "GetAll"
    ];

  busFilter = name: buses: {
    description = "Filtered message bus for sandboxed services (${name})";
    wantedBy = [ "default.target" ];
    unitConfig.ConditionUser = "m";
    serviceConfig = {
      ExecStart = lib.escapeShellArgs (
        [ "${pkgs.xdg-dbus-proxy}/bin/xdg-dbus-proxy" ]
        ++ lib.optionals (buses ? session) (
          [
            "unix:path=/run/user/${uid}/bus"
            "/run/user/${uid}/${name}/bus"
            "--filter"
          ]
          ++ buses.session
        )
        ++ lib.optionals (buses ? system) (
          [
            "unix:path=/run/dbus/system_bus_socket"
            "/run/user/${uid}/${name}/system"
            "--filter"
          ]
          ++ buses.system
        )
      );
      RuntimeDirectory = name;
      RuntimeDirectoryMode = "0700";
      # The sandboxes bind this directory once; a new one would leave them blind.
      RuntimeDirectoryPreserve = "yes";
      Restart = "always";
      RestartSec = "1s";
      MemoryMax = "256M";
    };
  };

  # A job a sandboxed service may ask for by connecting: the command is fixed,
  # only stdin is the caller's.
  helperSocket = path: description: {
    inherit description;
    wantedBy = [ "sockets.target" ];
    unitConfig.ConditionUser = "m";
    listenStreams = [ "%t/${path}" ];
    socketConfig = {
      Accept = true;
      MaxConnections = 8;
      SocketMode = "0600";
      DirectoryMode = "0700";
    };
  };
  helper = description: serviceConfig: {
    inherit description;
    unitConfig = {
      ConditionUser = "m";
      CollectMode = "inactive-or-failed";
    };
    serviceConfig = {
      StandardInput = "socket";
      StandardOutput = "socket";
      StandardError = "journal";
    }
    // serviceConfig;
  };

  script =
    name: runtimeInputs: text:
    lib.getExe (pkgs.writeShellApplication { inherit name runtimeInputs text; });

  net = pkgs.writeShellApplication {
    name = "service-lockdown-net";
    runtimeInputs = [
      pkgs.coreutils
      pkgs.iptables
    ];
    text = builtins.readFile ../../snippets/service-lockdown-net.sh;
  };

  loopbackPorts = [
    53 # dns
    5432 # chess: postgres
    6379 # chess: redis
    6600 # mpd
    6684 # gpu-status
    6742 # openrgb
    7070 # axon, for its web front
    7891 # speech-core, for stt-core
    8091 # stt-core
    8123 # chess: clickhouse
    8428 # victoriametrics
    9000 # chess: clickhouse
    9091 # transmission, for its rpc bridge
    11434 # ollama
    18430 # btc-scan-status (compute tab scan/backlog)
    18443 # btc-wealth-flow scan node
  ];

  # A supervised service talks to its own child over loopback.
  innerPorts = lib.filter (p: p != null) (
    lib.mapAttrsToList (
      name: _: config.systemd.user.services.${name}.environment.UPSTREAM_PORT or null
    ) table.user
    ++ lib.mapAttrsToList (
      name: _: config.systemd.services.${name}.environment.UPSTREAM_PORT or null
    ) table.system
  );

  lockedSlice = {
    description = "Network-facing services confined by service-lockdown.nix";
  };
in
{
  assertions = [
    {
      assertion = !(lib.elem "auto" innerPorts);
      message = "A service in locked.slice has UPSTREAM_PORT=auto, but the firewall there needs to know its ports: give it a range such as 28093-28100.";
    }
  ];

  systemd.packages = [ dropins ];

  systemd.slices.locked = lockedSlice // {
    wantedBy = [ "multi-user.target" ];
  };
  systemd.user.slices.locked = lockedSlice // {
    wantedBy = [ "default.target" ];
  };

  systemd.services.service-lockdown-net = {
    description = "Close loopback to services in locked.slice, except the ports they work with";
    wantedBy = [ "multi-user.target" ];
    after = [
      "firewall.service"
      "locked.slice"
      "user@${uid}.service"
    ];
    environment = {
      LOCKED_LOOPBACK_PORTS = lib.concatStringsSep " " (
        map toString loopbackPorts ++ map (lib.replaceStrings [ "-" ] [ ":" ]) innerPorts
      );
      LOCKED_SLICES = "locked.slice user.slice/user-${uid}.slice/user@${uid}.service/locked.slice";
    };
    serviceConfig = {
      Type = "oneshot";
      ExecStart = lib.getExe net;
    };
  };
  systemd.timers.service-lockdown-net = {
    description = "Follow locked.slice when the user manager restarts";
    wantedBy = [ "timers.target" ];
    timerConfig.OnUnitActiveSec = "5min";
  };

  systemd.user.services = {
    service-bus = busFilter "service-bus" { session = unitCalls; };
    phone-bus = busFilter "phone-bus" {
      session = unitCalls ++ [
        "--talk=org.freedesktop.Notifications"
        "--talk=org.mpris.MediaPlayer2.*"
      ];
      system =
        powerCalls
        ++ properties "org.bluez" "/org/bluez/*" [
          "Get"
          "GetAll"
          "Set"
        ];
    };

    clickhouse-docker = {
      description = "Docker filter for the chess backend: its own database container and no other";
      wantedBy = [ "default.target" ];
      unitConfig.ConditionUser = "m";
      serviceConfig = {
        ExecStart = "${lib.getExe pkgs.haproxy} -W -db -f ${../../snippets/clickhouse-docker.cfg}";
        RuntimeDirectory = "clickhouse-docker";
        RuntimeDirectoryMode = "0700";
        RuntimeDirectoryPreserve = "yes";
        Restart = "always";
        RestartSec = "1s";
        MemoryMax = "256M";
      };
    };

    "ytdl-tag@" = helper "Song title and artist from one video title" {
      ExecStart = script "ytdl-tag" [
        pkgs.claude-code
        pkgs.coreutils
      ] (builtins.readFile ../../snippets/ytdl-tag.sh);
      RuntimeDirectory = "ytdl-tag-%i";
      RuntimeMaxSec = 120;
      MemoryMax = "2G";
    };
    "phone-clipboard-paste@" = helper "Clipboard text for the phone" {
      ExecStart = "${pkgs.wl-clipboard}/bin/wl-paste --no-newline";
      SuccessExitStatus = 1; # an empty clipboard
      RuntimeMaxSec = 5;
    };
    # In the foreground: this process is what serves the clipboard afterwards.
    "phone-clipboard-copy@" = helper "Clipboard text from the phone" {
      ExecStart = "${pkgs.wl-clipboard}/bin/wl-copy --foreground";
      StandardOutput = "null";
    };
    "watch-complete@" =
      helper "One answer from the local model, for watch" {
        ExecStart = "${
          import ../../pkgs/ask-python.nix { inherit pkgs; }
        }/bin/python ${../../hosts/mandragora-phone/ask/complete.py}";
        RuntimeMaxSec = 90;
        MemoryMax = "512M";
      }
      // {
        path = [ "/run/current-system/sw" ]; # nvidia-smi, for the lock
        environment = {
          OLLAMA_MODEL = models.agentic;
          PYTHONPATH = "${../../../.local/share/gpu-lock}";
          MANDRAGORA_AGENT = "watch-complete";
        };
      };
    "office-pdf@" =
      helper "One office document to PDF" {
        ExecStart = script "office-pdf-serve" [ pkgs.coreutils ] (
          builtins.readFile ../../../.local/bin/office-pdf-serve.sh
        );
        PrivateTmp = true;
        RuntimeMaxSec = 90;
        MemoryMax = "2G";
        MemorySwapMax = 0;
        OOMScoreAdjust = oom.expendable;
        Nice = 5;
      }
      // {
        environment = {
          OFFICE_PDF_BWRAP = "${pkgs.bubblewrap}/bin/bwrap";
          OFFICE_PDF_SOFFICE = "${pkgs.libreoffice}/bin/soffice";
          OFFICE_PDF_PATH = "${pkgs.bash}/bin:${pkgs.coreutils}/bin";
        };
      };
  };

  systemd.user.sockets = {
    ytdl-tag = helperSocket "ytdl-tag/socket" "Song tagging for ytdl-web";
    phone-clipboard-paste = helperSocket "phone-clipboard/paste" "Clipboard to the phone";
    phone-clipboard-copy = helperSocket "phone-clipboard/copy" "Clipboard from the phone";
    watch-complete = helperSocket "watch-complete/socket" "The local model, one prompt at a time, for watch";
    office-pdf = helperSocket "office-pdf/socket" "Office documents to PDF for the phone";
  };

  # Bind sources: a sandbox starts without the ones that do not exist yet.
  systemd.user.tmpfiles.users.m.rules = [
    "d %t/mail-menu 0700 - - -"
    "d %t/mpd 0755 - - -"
    "d %t/mpd/ca 0755 - - -"
    "d %t/rgb-control 0700 - - -"
    "f %t/mandragora-switch.lock 0644 - - -"
    "d %h/.local/state/emotion-web/uv-cache 0700 - - -"
    "d %h/.local/state/emotion-web/venv 0755 - - -"
  ];
}
