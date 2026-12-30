{ config, pkgs, ... }:

let
  port = 4097;
  src = ../../../.local/share/claude-bridge/app.py;
  checkSrc = ../../../.local/share/claude-bridge;
  gpuLockRoot = ../../../.local/share/gpu-lock;
  procfsRoot = ../../pkgs/procfs;
  models = builtins.fromJSON (builtins.readFile ../../snippets/local-llm-models.json);
  # A request is about 33k tokens before any work and Claude Code compacts 30k short of the end, so 64k left no room.
  # At 128k the model takes 12 of the card's 16 GB.
  muse = {
    name = "cc-muse";
    from = models.agentic;
    num_ctx = 131072;
  };
  localModels = [ muse ];
  museTurn = pkgs.writeScript "muse-turn" (
    "#!${pkgs.python3}/bin/python3 -S\nimport sys\nsys.path.append(\"${procfsRoot}\")\n"
    + builtins.readFile ../../../.local/bin/muse-turn.py
  );
  museHook = [
    {
      hooks = [
        {
          type = "command";
          command = "${museTurn}";
          timeout = 150;
        }
      ];
    }
  ];
  museSettings = (pkgs.formats.json { }).generate "muse-settings.json" {
    hooks = {
      UserPromptSubmit = museHook;
      PreCompact = museHook;
    };
  };
  museScript = pkgs.writeShellScript "muse-inner" (builtins.readFile ../../../.local/bin/muse.sh);
  museBin = pkgs.writeShellApplication {
    name = "muse";
    runtimeEnv = {
      MUSE_MODEL = muse.name;
      MUSE_CONTEXT = toString muse.num_ctx;
      MUSE_SETTINGS = "${museSettings}";
    };
    text = "exec ${museScript} \"$@\"";
  };
  pyEnv = pkgs.python3.withPackages (ps: [
    ps.aiohttp
    ps.claude-agent-sdk
    ps.httpx
  ]);
  checkPy = pkgs.python3.withPackages (ps: [
    ps.aiohttp
    ps.claude-agent-sdk
    ps.httpx
    ps.pytest
  ]);
  notifyBin = import ../../pkgs/mandragora-notify.nix { inherit pkgs; };
  checkScript = pkgs.writeShellScript "claude-bridge-check-inner" (
    builtins.readFile ../../../.local/bin/claude-bridge-check.sh
  );
  checkBin = pkgs.writeShellApplication {
    name = "claude-bridge-check";
    runtimeInputs = [
      pkgs.coreutils
      pkgs.gnugrep
      pkgs.tmux
      pkgs.procps
    ];
    runtimeEnv = {
      CLAUDE_BRIDGE_CLI = "${pkgs.claude-code}/bin/claude";
      CLAUDE_BRIDGE_CHECK_SRC = "${checkSrc}";
      CLAUDE_BRIDGE_CHECK_PYTHON = "${checkPy}/bin/python3";
      MANDRAGORA_NOTIFY_BIN = "${notifyBin}/bin/mandragora-notify";
      PYTHONPATH = "${gpuLockRoot}:${procfsRoot}";
    };
    text = "exec ${checkScript} \"$@\"";
  };
in
{
  environment.systemPackages = [
    checkBin
    museBin
  ];

  # Claude Code can start asking something new with no new version: Anthropic turns features on from its side.
  systemd.user.services.claude-bridge-check = {
    description = "Can the phone still open and switch Claude Code sessions?";
    serviceConfig = {
      Type = "oneshot";
      ExecStart = "${checkBin}/bin/claude-bridge-check --notify";
      Nice = 10;
      MemoryMax = "4G";
      TimeoutStartSec = "5min";
    };
  };
  systemd.user.timers.claude-bridge-check = {
    description = "Every six hours: can the phone still open and switch Claude Code sessions?";
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnCalendar = "00/6:20:00";
      Persistent = true;
      RandomizedDelaySec = "10m";
    };
  };

  mandragora.hub.services.claude-bridge = {
    inherit port;
    userService = true;
    memoryMax = "10G";
    systemd = {
      description = "claude-bridge — Claude Code sessions (Claude, DeepSeek or a local Ollama model) over the HTTP and event API the phone speaks";
      wantedBy = [ "default.target" ];
      restartTriggers = [ (builtins.readFile src) ];
      path = [
        pkgs.claude-code
        pkgs.poppler-utils
        "/run/wrappers"
        "/home/m/.nix-profile"
        "/etc/profiles/per-user/m"
        "/nix/var/nix/profiles/default"
        "/run/current-system/sw"
      ];
      environment = {
        CLAUDE_BRIDGE_HOST = "0.0.0.0";
        CLAUDE_BRIDGE_PORT = toString port;
        CLAUDE_BRIDGE_PASSWORD_FILE = "/home/m/.local/state/claude-bridge/server-password";
        CLAUDE_BRIDGE_DEEPSEEK_KEY = config.sops.secrets."deepseek/api_key".path;
        CLAUDE_BRIDGE_CLI = "${pkgs.claude-code}/bin/claude";
        CLAUDE_BRIDGE_LOCAL_MODELS = builtins.toJSON localModels;
        PYTHONPATH = "${gpuLockRoot}:${procfsRoot}";
      };
      serviceConfig = {
        Type = "simple";
        WorkingDirectory = "/home/m";
        ExecStart = "${pyEnv}/bin/python ${src}";
        Restart = "on-failure";
        RestartSec = "5s";
      };
      unitConfig.ConditionPathExists = config.sops.secrets."deepseek/api_key".path;
    };
  };
}
