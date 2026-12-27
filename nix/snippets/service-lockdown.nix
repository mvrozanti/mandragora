# Allow-lists for services that listen on the network as m. m can become root
# (docker group, libvirt, passwordless nixos-rebuild, input injection), so a hole
# in any of these would be a hole in the whole machine. Each unit gets an empty
# /home, /persistent and /run/user plus only the paths listed here.
{ lib, stamp }:

let
  home = "/home/m";
  p = path: "${home}/${path}";
  runtime = "/run/user/1000";
  bus = "${runtime}/service-bus";

  gpuLock = "/persistent/mandragora/.local/share/gpu-lock";

  # NoNewPrivileges stops sudo, not these: each is a socket or device that lets
  # m act as root or type into the live session.
  routesToRoot = [
    "/run/docker.sock"
    "/run/podman"
    "/run/libvirt"
    "/run/containerd"
    "/run/ydotoold"
    "/run/dbus/system_bus_socket" # can raise a password prompt on the desktop
    "/dev/uinput"
    "/dev/input"
    "/tmp/.X11-unix"
  ];

  defaults = {
    ro = [ ];
    rw = [ ];
    hide = [ ];
    unitControl = false;
    privateTmp = true;
    env = [ ];
    needs = [ ];
    lock = [ ]; # read-only spots inside a writable path: code that m runs outside
    secrets = false;
    wholeHome = false; # read all of m's files except `hide`
    nixCache = false; # a private cache; writing m's own would let it plant builds
  };

  user = {
    axon = {
      ro = [ (p "Projects") ];
      rw = [
        (p "Projects/axon/.axon")
        (p ".axon")
        (p ".local/share/axon")
      ];
    };
    axon-web = {
      ro = [ (p "Projects/axon-web") ];
      rw = [ (p ".local/share/axon-web") ];
    };
    bitcoind-main.rw = [ "/persistent/bitcoin" ];
    btc-flow-scan.rw = [ (p ".local/share/btc-wealth-flow") ];
    btc-flow-processor = {
      ro = [ (p "Projects/btc-wealth-flow") ];
      rw = [ (p ".local/share/btc-wealth-flow") ];
      secrets = true;
      unitControl = true;
    };
    ca-hunt.rw = [ (p ".local/state/ca-hunt") ];
    cc-lens = {
      ro = [ (p ".claude") ];
      hide = [ (p ".claude/.credentials.json") ];
    };
    # Starts and stops its own database container, through a filter that knows no other.
    chess-lens-backend = {
      ro = [
        (p "Projects/chess-lens-ultimate")
        (p ".local/state/chess-lens")
        "${runtime}/clickhouse-docker"
      ];
      env = [ "DOCKER_HOST=unix://${runtime}/clickhouse-docker/docker.sock" ];
      needs = [ "clickhouse-docker.service" ];
    };
    emotion-web = {
      ro = [
        (p ".local/share/uv")
        (p ".cache/essentia")
        (p ".cache/huggingface")
        (p ".cache/laion_clap")
        gpuLock
      ];
      # uv rebuilds the environment whenever nixpkgs moves Python, so the jobs get
      # one of their own over .venv: m runs the original outside the sandbox.
      rw = [
        (p "Music")
        (p ".local/state/emotion-web/uv-cache")
        "${p ".local/state/emotion-web/venv"}:${p "Music/.emotion/.venv"}"
      ];
      env = [ "UV_CACHE_DIR=${p ".local/state/emotion-web/uv-cache"}" ];
      lock = map (f: p "Music/.emotion/${f}") [
        "embed.py"
        "map.sh"
        "overnight.sh"
        "pyproject.toml"
        "rank.py"
        "run.sh"
        "sad.py"
        "shell.nix"
        "songmap.py"
        "uv.lock"
      ];
      nixCache = true;
    };
    flybrain-web = {
      ro = [
        (p "Projects/fly-brain")
        (p "Projects/flyverse-core")
        (p ".cache/malecns")
      ];
      rw = [ (p "Projects/fly-brain/web/runs") ];
      nixCache = true;
      unitControl = true;
      privateTmp = false; # talks to the resident daemon on /tmp/fly-brain.sock
    };
    keystats-web = {
      ro = [ "/persistent/keystats" ];
      secrets = true;
    };
    kindle-sync-trigger.unitControl = true;
    lenia-bridge.ro = [ (p "Projects/lenia-experiments") ];
    meme-web.rw = [
      (p ".local/share/meme")
      (p "Documents/PhoneDownloads")
    ];
    mpd = {
      ro = [
        (p "Music")
        "${runtime}/pipewire-0"
        "${runtime}/pulse"
        "${runtime}/systemd/notify"
        "${runtime}/mpd-bus"
      ];
      rw = [
        (p ".local/share/mpd")
        "${runtime}/mpd"
      ];
      env = [ "DBUS_SYSTEM_BUS_ADDRESS=unix:path=${runtime}/mpd-bus/system" ];
      needs = [ "mpd-bus.service" ];
      privateTmp = false; # the visualizer reads /tmp/mpd.fifo
    };
    ofin-ask.ro = [
      (p ".local/state/ofin/runtime")
      (p ".config/ofin-ask")
    ];
    phone-bridge = {
      ro = [
        (p ".config/msmtp")
        (p ".config/mutt")
        (p ".config/notmuch")
        (p ".local/share/mandragora-phone")
        (p ".local/state/claude-bridge")
        (p ".local/state/money-menu")
        (p ".local/state/opencode")
        "${runtime}/office-pdf"
        "${runtime}/phone-bus"
        "${runtime}/phone-clipboard"
        "${runtime}/pipewire-0"
      ];
      rw = [
        (p "Music")
        (p ".cache/mutt")
        (p ".local/share/mail")
        (p ".local/state/msmtp")
        (p ".local/state/phone-bridge")
        "${runtime}/mail-menu"
        "${runtime}/mandragora-switch.lock"
      ];
      lock = [ (p "Music/.emotion") ];
      env = [
        "DBUS_SESSION_BUS_ADDRESS=unix:path=${runtime}/phone-bus/bus"
        "DBUS_SYSTEM_BUS_ADDRESS=unix:path=${runtime}/phone-bus/system"
      ];
      needs = [ "phone-bus.service" ];
      secrets = true;
    };
    slither-io = {
      ro = [ (p "Projects/slither-io-simulator") ];
      rw = map (d: p "Projects/slither-io-simulator/${d}") [
        "autopilot"
        "exported_agents"
        "logs"
        "models"
        "reports"
      ];
      nixCache = true;
    };
    smartdca-web = {
      ro = [
        (p "Projects/smartdca")
        (p ".config/smartdca")
      ];
      rw = [ (p ".local/share/smartdca") ];
    };
    strategy-machine-control = {
      ro = [ (p "Projects/algotrading") ];
      rw = [ (p ".local/state/strategy-machine") ];
      nixCache = true;
      unitControl = true;
    };
    stt-core = {
      ro = [
        (p "Projects/stt-core")
        (p ".local/share/uv")
        gpuLock
      ];
      rw = [ (p ".local/share/stt-core") ];
    };
    transmission-rpc = { };
    transmission.rw = [
      (p ".config/transmission")
      "/mnt/sandisk"
    ];
    tts-clone-core = {
      ro = [
        (p "Projects/tts-clone-core")
        (p ".local/share/uv")
        gpuLock
      ];
      rw = [ (p ".local/share/tts-clone-core") ];
      secrets = true;
    };
    vj-web = {
      ro = [
        (p "Projects/vj")
        (p "Projects/generative-art-playground")
        (p "Music")
        gpuLock
      ];
      rw = [ (p ".local/share/vj") ];
      nixCache = true;
    };
    ytdl-web = {
      ro = [
        (p ".mozilla")
        (p ".config/mozilla")
        (p ".config/yt-dlp")
        "${runtime}/ytdl-tag"
      ];
      rw = [
        (p "Music")
        (p "Videos")
        (p ".cache/yt-dlp")
        (p ".local/state/ytdl-web")
      ];
      lock = [ (p "Music/.emotion") ];
    };
  };

  system = {
    # `share` can publish any file, so it reads everything but the keys to other
    # machines and accounts. Its links look into /tmp too.
    filebrowser = {
      wholeHome = true;
      rw = [ "/var/lib/filebrowser" ];
      privateTmp = false;
      hide = map p [
        ".android"
        ".claude"
        ".claude.json"
        ".config/gh"
        ".config/mozilla"
        ".config/ofin-ask"
        ".config/rclone"
        ".config/sops"
        ".docker"
        ".electrum"
        ".gemini"
        ".gnupg"
        ".local/share/keyrings"
        ".local/state/claude-bridge"
        ".local/state/opencode"
        ".mozilla"
        ".oci"
        ".sparrow"
        ".ssh"
      ];
    };
    gpu-status.ro = [ (p ".cache/matugen") ];
    kindle-cam = { };
    mandragora-agenda = {
      ro = [
        (p ".config/khal")
        (p ".local/share/calendars")
      ];
      rw = [ (p ".local/share/khal") ];
    };
    mandragora-chess-engine = { };
    mandragora-mpd-vis.privateTmp = false;
    mandragora-ticker = { };
    mandragora-weather.secrets = true;
    rgb-control = {
      ro = [ (p ".cache/matugen") ];
      rw = [
        (p ".local/state/rgb-control")
        (p ".config/OpenRGB")
        (p ".config/OpenRGB-rgb-web-hid")
        "${runtime}/rgb-control"
      ];
      unitControl = true;
      privateTmp = false; # shares /tmp/openrgb-write.lock with the wallpaper daemon
    };
  };

  render =
    scope: unit:
    let
      u = defaults // unit;
      needs = u.needs ++ lib.optional u.unitControl "service-bus.service";
    in
    lib.generators.toINI { listsAsDuplicateKeys = true; } (
      lib.optionalAttrs (scope == "user" && needs != [ ]) {
        Unit = {
          Wants = needs;
          After = needs;
        };
      }
      // {
        Service = {
          # Loopback is closed to this slice except for a few ports (see
          # service-lockdown-net.sh): local agent ports would hand out m's shell.
          Slice = "locked.slice";
          ProtectControlGroups = "yes"; # or it could move itself out of the slice
          NoNewPrivileges = "yes";
          PrivateUsers = "yes";
          ProtectHome = if u.wholeHome then "read-only" else "tmpfs";
          TemporaryFileSystem = "/persistent:ro";
          PrivateTmp = if u.privateTmp then "yes" else "no";
          InaccessiblePaths =
            map (r: "-${r}") routesToRoot
            ++ lib.optional (!u.secrets) "-/run/secrets.d"
            ++ lib.optional u.wholeHome "-/run/user"
            ++ map (h: "-${h}") u.hide;
          BindReadOnlyPaths = map (r: "-${r}") u.ro ++ lib.optional u.unitControl "-${bus}";
          ReadOnlyPaths = map (r: "-${r}") u.lock;
          BindPaths = map (r: "-${r}") (
            u.rw ++ lib.optional (scope == "user") (p ".local/state/unit-health")
          );
          Environment =
            u.env
            ++ lib.optional u.unitControl "DBUS_SESSION_BUS_ADDRESS=unix:path=${bus}/bus"
            ++ lib.optional u.nixCache "NIX_CACHE_HOME=%C/locked/%p";
        }
        // lib.optionalAttrs u.nixCache { CacheDirectory = "locked/%p"; }
        # systemctl --user insists on the manager's private socket when it knows the
        # runtime directory; without it, it uses the filtered bus above.
        // lib.optionalAttrs u.unitControl { UnsetEnvironment = "XDG_RUNTIME_DIR"; }
        # The user manager cannot run a "+" step for a unit in its own user
        # namespace ("Operation not supported"), so the health stamp runs inside.
        // lib.optionalAttrs (scope == "user") {
          ExecStopPost = [
            ""
            "-${stamp} %n"
          ];
        };
      }
    );
in
{
  user = lib.mapAttrs (_: render "user") user;
  system = lib.mapAttrs (_: render "system") system;
}
