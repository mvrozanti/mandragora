{
  config,
  lib,
  pkgs,
  ...
}:

let
  tmuxCmdpick = pkgs.callPackage ../../pkgs/tmux-cmdpick { };
  tmuxEmoji = pkgs.callPackage ../../pkgs/tmux-emoji { };
  tmuxDirpick = pkgs.callPackage ../../pkgs/tmux-dirpick { };
  windowSwitchIsSilent =
    pkgs.runCommand "tmux-window-switch-is-silent"
      {
        nativeBuildInputs = [
          pkgs.python3
          config.programs.tmux.package
        ];
      }
      "python3 ${../../../.config/tmux/test_window_switch_is_silent.py} ${
        config.xdg.configFile."tmux/tmux.conf".source
      } && touch $out";
in
{
  home.packages = [
    tmuxCmdpick
    tmuxEmoji
    tmuxDirpick
  ];

  # Makes the test a build input of the home generation, so a config that beeps
  # on window switches cannot be switched to.
  home.extraBuilderCommands = lib.optionalString pkgs.stdenv.hostPlatform.isLinux "test -e ${windowSwitchIsSilent}";

  home.file.".config/tmux/claude-resurrect.sh" = {
    source = ../../../.config/tmux/claude-resurrect.sh;
    executable = true;
  };

  programs.tmux = {
    enable = true;
    shortcut = "a";
    mouse = true;
    historyLimit = 100000;
    baseIndex = 0;
    escapeTime = 0;
    keyMode = "vi";
    terminal = "tmux-256color";

    plugins = with pkgs.tmuxPlugins; [
      sensible
      yank
      urlview
      {
        plugin = open;
        extraConfig = builtins.readFile ../../../.config/tmux/open-plugin.conf;
      }
      {
        plugin = jump;
        extraConfig =
          builtins.readFile ../../../.config/tmux/jump-plugin.conf
          + "\nbind-key -T root M-f if-shell -F '#{==:#{pane_current_command},nvim}' 'send-keys M-f' 'run-shell -b ${pkgs.tmuxPlugins.jump}/share/tmux-plugins/jump/scripts/tmux-jump.sh'";
      }
      {
        plugin = resurrect;
        extraConfig = builtins.readFile ../../../.config/tmux/resurrect.conf;
      }
      {
        plugin = continuum;
        extraConfig = builtins.concatStringsSep "\n" [
          (builtins.readFile ../../../.config/tmux/statusline.conf)
          (builtins.readFile ../../../.config/tmux/continuum.conf)
        ];
      }
    ];

    extraConfig = builtins.concatStringsSep "\n" [
      (builtins.readFile ../../../.config/tmux/tmux.conf)
      (builtins.readFile ../../../.config/tmux/cmdpick.conf)
      (builtins.readFile ../../../.config/tmux/dirsick.conf)
    ];
  };
}
