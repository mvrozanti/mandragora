{ pkgs, ... }:

let
  onboardingCompletedForEveryVersion = {
    version = 2147483647;
    completedAt = "2026-11-15T00:00:00Z";
  };
in
{
  programs.vicinae = {
    enable = true;
    package = pkgs.vicinae.overrideAttrs (old: {
      patches = (old.patches or [ ]) ++ [
        ../../pkgs/vicinae/dmenu-icons.patch
        ../../pkgs/vicinae/ctrl-alt-jk-nav.patch
        ../../pkgs/vicinae/hyprland-event-reconnect.patch
      ];
    });
    systemd.enable = true;
    enableFirefoxIntegration = false;
    settings = builtins.fromJSON (builtins.readFile ../../../.config/vicinae/settings.json);
  };

  xdg.stateFile."vicinae/onboarding.json".text = builtins.toJSON onboardingCompletedForEveryVersion;

  xdg.dataFile."vicinae/scripts/claude".source = ../../../.local/share/vicinae/scripts/claude;
  xdg.dataFile."vicinae/scripts/deepseek".source = ../../../.local/share/vicinae/scripts/deepseek;
  xdg.dataFile."vicinae/scripts/hyprctl-kill".source =
    ../../../.local/share/vicinae/scripts/hyprctl-kill;

  home.packages =
    map (name: pkgs.writeShellScriptBin name (builtins.readFile ../../../.local/bin/${name}.sh)) [
      "ide-picker"
      "tool-picker"
      "db-picker"
      "wallpaper-picker"
      "light-picker"
      "vicinae-pick"
    ]
    ++ [
      (pkgs.writeShellScriptBin "claude-tmux-prompt" (
        builtins.readFile ../../../.local/bin/claude-tmux-prompt.sh
      ))
    ];
}
