{ pkgs, ... }:

let
  port = 4097;
  src = ../../../.local/share/claude-bridge/app.py;
  checkSrc = ../../../.local/share/claude-bridge;
  gpuLockRoot = ../../../.local/share/gpu-lock;
  models = builtins.fromJSON (builtins.readFile ../../snippets/local-llm-models.json);
  localModels = [
    {
      name = "cc-qwen3.6";
      from = models.coder;
      num_ctx = 65536;
    }
    {
      name = "cc-muse";
      from = models.agentic;
      num_ctx = 65536;
    }
    {
      name = "cc-gptoss";
      from = models.fallback;
      num_ctx = 65536;
    }
  ];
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
      PYTHONPATH = "${gpuLockRoot}";
    };
    text = "exec ${checkScript} \"$@\"";
  };
in
{
  environment.systemPackages = [ checkBin ];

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
        CLAUDE_BRIDGE_DEEPSEEK_KEY = "/run/secrets/deepseek/api_key";
        CLAUDE_BRIDGE_CLI = "${pkgs.claude-code}/bin/claude";
        CLAUDE_BRIDGE_LOCAL_MODELS = builtins.toJSON localModels;
        PYTHONPATH = "${gpuLockRoot}";
      };
      serviceConfig = {
        Type = "simple";
        WorkingDirectory = "/home/m";
        ExecStart = "${pyEnv}/bin/python ${src}";
        Restart = "on-failure";
        RestartSec = "5s";
      };
      unitConfig.ConditionPathExists = "/run/secrets/deepseek/api_key";
    };
  };
}
