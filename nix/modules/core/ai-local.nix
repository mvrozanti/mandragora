{
  config,
  pkgs,
  lib,
  ...
}:

let
  cfg = config.mandragora.ai;
  gpu = config.mandragora.hardware.gpu;

  models = builtins.fromJSON (builtins.readFile ../../snippets/local-llm-models.json);

  mkPythonBin =
    name: src:
    pkgs.stdenv.mkDerivation {
      inherit name;
      inherit src;
      dontUnpack = true;
      installPhase = ''
        mkdir -p $out/bin
        echo "#!${pkgs.python3}/bin/python3" > $out/bin/${name}
        cat $src >> $out/bin/${name}
        chmod +x $out/bin/${name}
      '';
    };

  gemma = mkPythonBin "gemma" ../../../.local/bin/gemma.py;
  local-ai-mcp-server = mkPythonBin "local-ai-mcp-server" ../../../.local/bin/local-ai-mcp-server.py;
  gpu-lock = import ../../pkgs/gpu-lock.nix { inherit pkgs; };
  memeCli = import ../../pkgs/meme-cli.nix { inherit pkgs; };

  crush-wrapped = pkgs.symlinkJoin {
    name = "crush-wrapped";
    paths = [ pkgs.crush ];
    nativeBuildInputs = [ pkgs.makeWrapper ];
    postBuild = ''
      wrapProgram $out/bin/crush \
        --run 'if [ -n "$TMUX" ]; then export TERM=xterm-256color; fi'
    '';
  };

  pullModelService = model: {
    description = "Pre-pull ${model}";
    after = [
      "ollama.service"
      "network-online.target"
    ];
    requires = [ "ollama.service" ];
    wants = [ "network-online.target" ];
    path = [ pkgs.curl ];
    script = builtins.readFile ../../../.local/lib/mandragora/ollama-pull-model.sh;
    serviceConfig = {
      Type = "oneshot";
      TimeoutStartSec = "2h";
      Environment = [
        "MODEL=${model}"
      ]
      ++ lib.optionals (models.derived ? ${model}) (
        let
          recipe = models.derived.${model};
        in
        [
          "DERIVE_FROM=${recipe.from}"
          "DERIVE_RENDERER=${recipe.renderer}"
          "DERIVE_PARSER=${recipe.parser}"
          "DERIVE_NUM_CTX=${toString recipe.num_ctx}"
        ]
      );
    };
  };
  # A changed model restarts the timer. OnActiveSec counts from that restart, so
  # the new model is pulled within minutes; OnBootSec would wait for the next day.
  pullModelTimer = model: {
    restartTriggers = [
      model
      (builtins.toJSON (models.derived.${model} or { }))
    ];
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnActiveSec = "2min";
      OnUnitActiveSec = "1d";
      RandomizedDelaySec = "5min";
    };
  };
  # Only names that exist: an allowed name without a unit file is free for a
  # transient unit, which runs as root.
  pullUnits =
    kind: units:
    map (name: "${name}.${kind}") (lib.filter (lib.hasPrefix "ollama-pull-") (lib.attrNames units));
  manageableUnits = [
    "ollama.service"
  ]
  ++ pullUnits "service" config.systemd.services
  ++ pullUnits "timer" config.systemd.timers;
  sanitizeTag = lib.replaceStrings [ ":" "/" "." "_" ] [ "-" "-" "-" "-" ];
in
{
  options.mandragora = {
    hardware.gpu.vramGB = lib.mkOption {
      type = lib.types.nullOr lib.types.int;
      default = null;
      description = "Total dedicated GPU VRAM in GB. Gates VRAM-hungry features.";
    };

    ai.agentic = {
      enable = lib.mkEnableOption "Local agentic LLM stack";
      model = lib.mkOption {
        type = lib.types.str;
        default = models.agentic;
        description = "Ollama tag for the primary local model.";
      };
    };

    ai.meme = {
      enable = lib.mkOption {
        type = lib.types.bool;
        default = true;
        description = "Expose meme / vfind CLIs and pre-pull the VLM model.";
      };
      model = lib.mkOption {
        type = lib.types.str;
        default = models.meme;
        description = "Ollama tag for the meme VLM.";
      };
    };

    ai.aux = {
      enable = lib.mkEnableOption "Pre-pull an auxiliary local chat model";
      model = lib.mkOption {
        type = lib.types.str;
        default = models.aux;
        description = "Ollama tag for the auxiliary chat model.";
      };
    };

    ai.extraModels = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = [ ];
      description = ''
        Additional Ollama tags pre-pulled declaratively. These back
        always-on consumers that hardcode their own model (MCP server,
        oterm/gemma, thought embeddings, telegram bot, crush secondary)
        and would otherwise rely on a manual `ollama pull`.
      '';
    };
  };

  config = lib.mkMerge [
    {
      services.ollama = {
        enable = true;
        package = pkgs.callPackage ../../pkgs/ollama-bin { };
        # Bind to all interfaces. The host firewall only opens 11434 on
        # tailscale0 (rule below), so external access stays tailnet-only.
        # Without 0.0.0.0 the localhost consumers
        # (llm-via-telegram, crush) all get connection-refused.
        host = "0.0.0.0";
        environmentVariables = {
          OLLAMA_CONTEXT_LENGTH = "16384";
          OLLAMA_MAX_LOADED_MODELS = "1";
          # Two agents on the main model answer side by side instead of queueing,
          # and each keeps its own prompt cache. Every model reserves its context
          # twice, so check `ollama ps` for CPU offload before raising this.
          OLLAMA_NUM_PARALLEL = "2";
        };
      };

      networking.firewall.interfaces.tailscale0.allowedTCPPorts = [ 11434 ];

      security.polkit.extraConfig =
        builtins.replaceStrings [ "@OLLAMA_UNITS@" ] [ (builtins.toJSON manageableUnits) ]
          (builtins.readFile ../../../.local/share/polkit-rules/ollama-manage.js);

      systemd.services.ollama = {
        restartIfChanged = false;
        stopIfChanged = false;
        after = [
          "tailscaled.service"
          "network-online.target"
        ];
        wants = [
          "tailscaled.service"
          "network-online.target"
        ];
        serviceConfig = {
          Restart = lib.mkForce "on-failure";
          RestartSec = "5s";
          # No more ExecStartPre — the NixOS ollama unit's sandbox denies
          # AF_NETLINK so `ip addr show tailscale0` errors with "Cannot
          # open netlink socket: Address family not supported by
          # protocol" and the unit hangs in activating(start-pre). With
          # host=0.0.0.0 the daemon doesn't need the tailnet IP to be up
          # before binding anyway; the pre-pull units further down
          # retry-with-backoff against the tailnet IP, so a brief
          # interface delay is harmless.
        };
      };

      environment.systemPackages = [
        crush-wrapped
        pkgs.beep
        pkgs.oterm
        gemma
        local-ai-mcp-server
        gpu-lock
      ];
    }

    (lib.mkIf (cfg.extraModels != [ ]) {
      systemd.services = lib.listToAttrs (
        map (m: lib.nameValuePair "ollama-pull-${sanitizeTag m}" (pullModelService m)) cfg.extraModels
      );
      systemd.timers = lib.listToAttrs (
        map (m: lib.nameValuePair "ollama-pull-${sanitizeTag m}" (pullModelTimer m)) cfg.extraModels
      );
    })

    (lib.mkIf cfg.agentic.enable {
      assertions = [
        {
          assertion = gpu.vramGB != null && gpu.vramGB >= 16;
          message = ''
            mandragora.ai.agentic.enable requires mandragora.hardware.gpu.vramGB >= 16.
            The local model fits in VRAM.
          '';
        }
      ];

      environment.systemPackages = [ ];

      systemd.services.ollama-pull-agentic = pullModelService cfg.agentic.model // {
        description = "Pre-pull primary local model";
      };
      systemd.timers.ollama-pull-agentic = pullModelTimer cfg.agentic.model;
    })

    (lib.mkIf cfg.meme.enable {
      assertions = [
        {
          assertion = gpu.vramGB != null && gpu.vramGB >= 12;
          message = ''
            mandragora.ai.meme.enable requires mandragora.hardware.gpu.vramGB >= 12.
            Qwen2.5-VL 7B Q4_K_M needs ~6 GB plus headroom for other GPU work.
          '';
        }
      ];

      environment.systemPackages = [
        memeCli.meme
        memeCli.vfind
        pkgs.exiftool
      ];

      systemd.services.ollama-pull-meme = pullModelService cfg.meme.model // {
        description = "Pre-pull meme VLM";
      };
      systemd.timers.ollama-pull-meme = pullModelTimer cfg.meme.model;
    })

    (lib.mkIf cfg.aux.enable {
      systemd.services.ollama-pull-aux = pullModelService cfg.aux.model // {
        description = "Pre-pull auxiliary chat model";
      };
      systemd.timers.ollama-pull-aux = pullModelTimer cfg.aux.model;
    })
  ];
}
