{ lib, ... }:

let
  anticlaude = ../../../ANTICLAUDE.md;
in
{
  # mkDefault: the desktop's file-links.nix points these at the full AGENTS.md,
  # which imports ANTICLAUDE.md itself; every other host gets ANTICLAUDE.md alone.
  home.file = {
    ".claude/CLAUDE.md".source = lib.mkDefault anticlaude;
    ".gemini/GEMINI.md".source = lib.mkDefault anticlaude;
    ".qwen/QWEN.md".source = lib.mkDefault anticlaude;
  };
}
