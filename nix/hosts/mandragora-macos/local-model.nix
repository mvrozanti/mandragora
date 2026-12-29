{
  config,
  lib,
  pkgs,
  ...
}:

let
  user = config.system.primaryUser;
  home = config.users.users.${user}.home;
  port = 18181;
  context = 65536;
  id = "muse-glimmer-1.5-30b";
  modelDir = "${home}/.local/share/mandragora-model";

  # The model the desktop runs, at five bits instead of three. In use it
  # takes about 23 GB of the roughly 27 GB macOS lets the GPU have on a 36 GB
  # machine. Q6 (26 GB) does not fit next to a context; if work apps get
  # squeezed, UD-Q4_K_XL (Meta's own 4-bit training) saves 3.5 GB.
  files = {
    model = {
      name = "Muse-Glimmer-1.5-30B-UD-Q5_K_M.gguf";
      size = 19194299168;
      sha256 = "522167651d54599f1531eff28071d08617be6128256eb2079afae07f0662f349";
    };
    # Guesses a few tokens ahead for the model to check: faster, same answers.
    drafter = {
      name = "dflash-Muse-Glimmer-1.5-30B-Q4_K_M.gguf";
      size = 1883987232;
      sha256 = "06617fd223cfaaa9ced6eb06d926a63e28b91f3ddfe9601de39933203f0e4be9";
    };
  };

  preset = pkgs.writeText "mandragora-model.ini" (
    lib.generators.toINI { } {
      ${id} = {
        model = "${modelDir}/${files.model.name}";
        spec-draft-model = "${modelDir}/${files.drafter.name}";
        spec-type = "draft-dflash";
        spec-draft-n-max = 7;
        spec-draft-ngl = "all";
        ctx-size = context;
        parallel = 1;
        n-gpu-layers = "all";
        # Defaults to 8 GB of saved prompts, on top of the model.
        cache-ram = 2048;
        # Gives the memory back to the rest of the work after a pause.
        sleep-idle-seconds = 300;
        temp = 1.0;
        top-p = 0.95;
        top-k = 64;
        min-p = 0;
      };
    }
  );

  serve = pkgs.writeShellApplication {
    name = "mandragora-macos-model";
    runtimeInputs = [
      pkgs.coreutils
      pkgs.gawk
      pkgs.llama-cpp
      # launchd starts this without the user's profile on PATH.
      (pkgs.writeShellScriptBin "notify-send" (
        builtins.readFile ../../../.local/bin/macos-notify-send.sh
      ))
    ];
    text = builtins.readFile ../../../.local/bin/mandragora-macos-model.sh;
  };

  crushConfig = {
    "$schema" = "https://charm.land/crush.json";
    providers.local = {
      type = "openai-compat";
      name = "This Mac";
      base_url = "http://127.0.0.1:${toString port}/v1";
      api_key = "local";
      discover_models = false;
      models = [
        {
          inherit id;
          name = "Muse Glimmer 1.5";
          context_window = context;
          default_max_tokens = 16384;
          pricing = {
            input = 0;
            output = 0;
            cache_create = 0;
            cache_hit = 0;
          };
          reasoning.thinking = "toggleable";
          capabilities = {
            # llama.cpp 1.1.1 cannot load this model's image part ("unknown
            # projector type"); a later one can, with its mmproj file.
            vision = false;
            audio = false;
          };
        }
      ];
    };
    models = lib.genAttrs [ "large" "small" ] (_: {
      model = id;
      provider = "local";
    });
    options = {
      # Work code stays on the Mac: no cloud provider to pick by accident.
      disable_default_providers = true;
      disable_provider_auto_update = true;
      disable_metrics = true;
      # The default of 60 s is shorter than loading the model and reading a
      # long first prompt.
      request_timeout = 600;
    };
    permissions.allowed_tools = [
      "view"
      "ls"
      "grep"
      "glob"
      "todos"
    ];
  };
in
{
  launchd.user.agents.mandragora-model = {
    environment = {
      MODEL_DIR = modelDir;
      MODEL_URL = "https://huggingface.co/unsloth/Muse-Glimmer-1.5-30B-GGUF/resolve/3fd47b689ebdc2e160b537717cae869a85e1811a";
      MODEL_FILES = lib.concatMapStringsSep "\n" (f: "${f.name} ${toString f.size} ${f.sha256}") (
        lib.attrValues files
      );
      MODEL_PRESET = toString preset;
      MODEL_PORT = toString port;
    };
    serviceConfig = {
      ProgramArguments = [ (lib.getExe serve) ];
      RunAtLoad = true;
      KeepAlive = true;
      StandardOutPath = "${home}/Library/Logs/mandragora-model.log";
      StandardErrorPath = "${home}/Library/Logs/mandragora-model.log";
    };
  };

  home-manager.users.${user} = {
    # Its tests start real processes and are fragile in the macOS build sandbox.
    home.packages = [ (pkgs.crush.overrideAttrs { doCheck = false; }) ];
    home.file.".config/crush/crush.json".source = pkgs.writeText "crush.json" (
      builtins.toJSON crushConfig
    );
  };
}
