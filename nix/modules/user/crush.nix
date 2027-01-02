{ pkgs, ... }:

let
  models = builtins.fromJSON (builtins.readFile ../../snippets/local-llm-models.json);

  roleParams = {
    agentic = {
      label = "agentic";
      # Crush summarises at 80% and then starts the request over. Its own start
      # was about 29k tokens in 0.105.0 (about 14k in 1.2.1), so 64k left too
      # little room to ever finish a big one.
      contextWindow = models.derived.${models.agentic}.num_ctx;
      maxTokens = 16384;
      attachments = false;
      reason = true;
    };
    gemma = {
      label = "chat";
      contextWindow = 131072;
      maxTokens = 16384;
      attachments = true;
      reason = true;
    };
    aux = {
      label = "aux";
      contextWindow = 131072;
      maxTokens = 16384;
      attachments = false;
      reason = true;
    };
    secondary = {
      label = "secondary";
      contextWindow = 40960;
      maxTokens = 8192;
      attachments = false;
      reason = true;
    };
    meme = {
      label = "vision";
      contextWindow = 128000;
      maxTokens = 8192;
      attachments = true;
      reason = false;
    };
  };

  # Keep to the field names of the packaged Crush (`crush schema`). It converts
  # an older format when it opens and saves the result over this link, and the
  # next switch then stops at the file it does not own.
  mkModel = role: p: {
    id = models.${role};
    name = "${p.label} · ${models.${role}}";
    pricing = {
      input = 0;
      output = 0;
      cache_create = 0;
      cache_hit = 0;
    };
    context_window = p.contextWindow;
    default_max_tokens = p.maxTokens;
    reasoning.thinking = if p.reason then "toggleable" else "never";
    capabilities.vision = p.attachments;
    options = { };
  };

  crushConfig = {
    "$schema" = "https://charm.land/crush.json";
    providers.ollama = {
      type = "openai-compat";
      name = "Ollama (local)";
      base_url = "http://127.0.0.1:11434/v1";
      api_key = "ollama";
      models = builtins.attrValues (builtins.mapAttrs mkModel roleParams);
    };
    models = {
      large = {
        model = models.agentic;
        provider = "ollama";
      };
      small = {
        model = models.agentic;
        provider = "ollama";
      };
    };
    # Every MCP Claude Code uses, mirrored so Crush has the same tools.
    # Source of truth: `claude mcp list`. The four claude.ai servers and
    # the two plugin HTTP servers need OAuth, so they are disabled until
    # logged in (Crush's oauth flow); fh6-tuner and axon are stdio and
    # work immediately. Playwright (plugin, disabled in Claude) is
    # omitted; LSP plugins are not MCPs.
    mcp = {
      claude-docs = {
        type = "http";
        url = "https://api.anthropic.com/v1/pages/mcp";
        oauth = true;
        disabled = true;
      };
      google-calendar = {
        type = "http";
        url = "https://calendarmcp.googleapis.com/mcp/v1";
        oauth = true;
        disabled = true;
      };
      gmail = {
        type = "http";
        url = "https://gmailmcp.googleapis.com/mcp/v1";
        oauth = true;
        disabled = true;
      };
      google-drive = {
        type = "http";
        url = "https://drivemcp.googleapis.com/mcp/v1";
        oauth = true;
        disabled = true;
      };
      context7 = {
        type = "http";
        url = "https://mcp.context7.com/mcp?client=claude-code-plugin";
        oauth = true;
        disabled = true;
      };
      huggingface = {
        type = "http";
        url = "https://huggingface.co/mcp?login";
        oauth = true;
        disabled = true;
      };
      fh6-tuner = {
        type = "stdio";
        command = "fh6-tuner";
        args = [ "mcp" ];
        env = { };
      };
      axon = {
        type = "stdio";
        command = "axon";
        args = [ "serve" ];
        env = { };
      };
    };
    options = {
      tui.transparent = true;
      # The default of 60 s is about what a cold load of the main model plus
      # the first prompt takes.
      request_timeout = 300;
      context_paths = [
        "AGENTS.md"
        "CRUSH.md"
        "CLAUDE.md"
        ".cursorrules"
        "/etc/nixos/mandragora/AGENTS.md"
        "/etc/nixos/mandragora/ANTICLAUDE.md"
      ];
      initialize_as = "AGENTS.md";
    };
    permissions.allowed_tools = [
      "bash"
      "view"
      "ls"
      "grep"
      "edit"
      "write"
      "fetch"
      "sourcegraph"
      "glob"
      "todos"
      "download"
    ];
    tools = {
      ls = {
        max_depth = 0;
        max_items = 1000;
      };
      grep.timeout = 30;
    };
    hooks = {
      # Route bash through RTK (AGENTS.md rule 13): `rtk hook claude` reads
      # the PreToolUse stdin payload, rewrites git/ls/grep/cat/... to
      # their `rtk` equivalents, and emits Claude's hookSpecificOutput,
      # which Crush's hook engine maps onto decision/updated_input.
      # Mirrors Claude Code's ~/.claude/hooks/rtk-rewrite.sh and Gemini's
      # ~/.gemini/hooks/rtk-hook-gemini.sh; non-bash tools are no-ops.
      PreToolUse = [
        {
          matcher = "^bash$";
          command = "rtk hook claude";
          timeout = 10;
        }
      ];
      TurnStart = [
        {
          command = "crush-state run";
          timeout = 5;
        }
      ];
      TurnEnd = [
        {
          command = "crush-state idle";
          timeout = 5;
        }
      ];
      SessionStart = [
        {
          command = "crush-state idle";
          timeout = 5;
        }
      ];
      SessionEnd = [
        {
          command = "crush-state off";
          timeout = 5;
        }
      ];
      StopFailure = [
        {
          command = "crush-state fail";
          timeout = 5;
        }
      ];
    };
  };
in
{
  home.file.".config/crush/crush.json".source = pkgs.writeText "crush.json" (
    builtins.toJSON crushConfig
  );
}
