{
  config,
  lib,
  pkgs,
  ...
}:

let
  mkAppIcon =
    name: src:
    pkgs.writeTextFile {
      name = "${name}-icon";
      destination = "/share/icons/hicolor/scalable/apps/${name}.svg";
      text = builtins.readFile src;
    };
  gollyIcon = mkAppIcon "golly" ../../../.local/share/icons/hicolor/scalable/apps/golly.svg;
  gephiIcon = mkAppIcon "gephi" ../../../.local/share/icons/hicolor/scalable/apps/gephi.svg;
  gourceIcon = mkAppIcon "gource" ../../../.local/share/icons/hicolor/scalable/apps/gource.svg;
in
{
  home.file.".XCompose".source = ../../../.XCompose;
  home.file.".gradle/gradle.properties".source = ../../../.gradle/gradle.properties;
  home.file.".config/opencode/opencode.json".source = ../../../.config/opencode/opencode.json;
  home.file.".config/nvim" = {
    source = ../../../.config/nvim;
    recursive = true;
  };
  home.file.".config/ncmpcpp" = {
    source = ../../../.config/ncmpcpp;
    recursive = true;
  };
  home.file.".config/zathura" = {
    source = ../../../.config/zathura;
    recursive = true;
  };
  home.file.".config/mpv" = {
    source = ../../../.config/mpv;
    recursive = true;
  };
  home.file.".config/rofi" = {
    source = ../../../.config/rofi;
    recursive = true;
  };
  home.file.".config/tridactyl" = {
    source = ../../../.config/tridactyl;
    recursive = true;
  };
  home.file.".config/matugen" = {
    source = ../../../.config/matugen;
    recursive = true;
  };
  home.file.".local/share/TelegramDesktop/matugen.tdesktop-palette".source =
    config.lib.file.mkOutOfStoreSymlink "${config.home.homeDirectory}/.cache/matugen/telegram.tdesktop-palette";

  home.activation.seedKeyledsd = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    if [ ! -e "$HOME/.config/keyledsd.conf" ]; then
      install -Dm644 ${../../../.config/keyledsd/keyledsd.conf} "$HOME/.config/keyledsd.conf"
    fi
  '';

  home.activation.seedObsStudio = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
        OBS_PROFILE_DIR="$HOME/.config/obs-studio/basic/profiles/Untitled"
        if [ ! -e "$OBS_PROFILE_DIR/basic.ini" ]; then
          mkdir -p "$OBS_PROFILE_DIR"
          cat <<EOF > "$OBS_PROFILE_DIR/basic.ini"
    [General]
    Name=Untitled

    [SimpleOutput]
    FilePath=$HOME/Videos

    [AdvOut]
    RecFilePath=$HOME/Videos
    EOF
        fi
  '';

  home.file.".config/nsxiv" = {
    source = ../../../.config/nsxiv;
    recursive = true;
  };
  home.file.".config/cava/config".source =
    config.lib.file.mkOutOfStoreSymlink "${config.home.homeDirectory}/.cache/matugen/cava";
  home.file.".config/khal" = {
    source = ../../../.config/khal;
    recursive = true;
  };
  home.file.".config/aerc" = {
    source = ../../../.config/aerc;
    recursive = true;
  };
  home.file.".mbsyncrc".source = ../../../.mbsyncrc;
  home.file.".config/notmuch/default/config".source = ../../../.config/notmuch/default/config;
  home.activation.notmuchInit = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    if [ ! -d "$HOME/.local/share/mail/.notmuch" ]; then
      ${pkgs.notmuch}/bin/notmuch new || true
    fi
  '';
  home.file.".config/satty/config.toml".source = ../../../.config/satty/config.toml;
  home.file.".config/yt-dlp/config".source = ../../../.config/yt-dlp/config;
  home.file.".config/waybar/scripts/mpd-status.sh" = {
    source = ../../snippets/waybar-mpd.sh;
    executable = true;
  };
  home.file.".config/waybar/scripts/mpd-controls.sh" = {
    source = ../../snippets/waybar-mpd-controls.sh;
    executable = true;
  };
  home.file.".config/waybar/scripts/volume-ramp.sh" = {
    source = ../../snippets/waybar-volume-ramp.sh;
    executable = true;
  };
  home.file.".config/waybar/scripts/weather.sh" = {
    source = ../../snippets/waybar-weather.sh;
    executable = true;
  };
  home.file.".config/waybar/scripts/brightness.sh" = {
    source = ../../snippets/waybar-brightness.sh;
    executable = true;
  };
  home.file.".config/waybar/scripts/notif-status.sh" = {
    source = ../../snippets/waybar-notif.sh;
    executable = true;
  };
  home.file.".config/waybar/scripts/disk-io.sh" = {
    source = ../../snippets/waybar-disk-io.sh;
    executable = true;
  };
  home.file.".config/waybar/scripts/network.sh" = {
    source = ../../snippets/waybar-network.sh;
    executable = true;
  };
  home.file.".config/waybar/scripts/bluetooth.sh" = {
    source = ../../snippets/waybar-bluetooth.sh;
    executable = true;
  };
  home.file.".local/share/applications/chess-com.desktop".source =
    pkgs.replaceVars ../../../.local/share/applications/chess-com.desktop
      {
        icon = "${pkgs.gnome-chess}/share/icons/hicolor/scalable/apps/org.gnome.Chess.svg";
      };
  home.file.".local/share/applications/golly.desktop".source =
    pkgs.replaceVars ../../../.local/share/applications/golly.desktop
      {
        icon = "${gollyIcon}/share/icons/hicolor/scalable/apps/golly.svg";
      };
  home.file.".local/share/applications/gephi.desktop".source =
    pkgs.replaceVars ../../../.local/share/applications/gephi.desktop
      {
        icon = "${gephiIcon}/share/icons/hicolor/scalable/apps/gephi.svg";
      };
  home.file.".local/share/applications/gource.desktop".source =
    pkgs.replaceVars ../../../.local/share/applications/gource.desktop
      {
        icon = "${gourceIcon}/share/icons/hicolor/scalable/apps/gource.svg";
      };
  home.file.".local/share/applications/whatsapp-web.desktop".source =
    pkgs.replaceVars ../../../.local/share/applications/whatsapp-web.desktop
      {
        icon = "${pkgs.zapzap}/share/icons/hicolor/scalable/apps/com.rtosta.zapzap.svg";
      };
  systemd.user.tmpfiles.rules = [
    "L+ %h/.claude/settings.local.json - - - - /etc/nixos/mandragora/.claude/settings.local.json"
  ];

  home.file.".gemini/settings.json".source =
    config.lib.file.mkOutOfStoreSymlink "/etc/nixos/mandragora/.gemini/settings.json";
  home.file.".gemini/GEMINI.md".source =
    config.lib.file.mkOutOfStoreSymlink "/etc/nixos/mandragora/GEMINI.md";
  home.file.".gemini/AGENTS.md".source =
    config.lib.file.mkOutOfStoreSymlink "/etc/nixos/mandragora/AGENTS.md";
  # Gemini and Qwen resolve @imports from the linked file's own directory, not its target's.
  home.file.".gemini/ANTICLAUDE.md".source =
    config.lib.file.mkOutOfStoreSymlink "/etc/nixos/mandragora/ANTICLAUDE.md";
  home.file.".qwen/ANTICLAUDE.md".source =
    config.lib.file.mkOutOfStoreSymlink "/etc/nixos/mandragora/ANTICLAUDE.md";
  home.file.".claude/CLAUDE.md".source =
    config.lib.file.mkOutOfStoreSymlink "/home/m/.ai-shared/AGENTS.md";
  home.file.".qwen/QWEN.md".source =
    config.lib.file.mkOutOfStoreSymlink "/home/m/.ai-shared/AGENTS.md";

  home.activation.aiSharedDocs = lib.hm.dag.entryBefore [ "checkLinkTargets" ] ''
    $DRY_RUN_CMD install $VERBOSE_ARG -Dm644 ${../../../AGENTS.md} "$HOME/.ai-shared/AGENTS.md"
    $DRY_RUN_CMD install $VERBOSE_ARG -Dm644 ${../../../CLAUDE.md} "$HOME/.ai-shared/CLAUDE.md"
    $DRY_RUN_CMD install $VERBOSE_ARG -Dm644 ${../../../GEMINI.md} "$HOME/.ai-shared/GEMINI.md"
    $DRY_RUN_CMD install $VERBOSE_ARG -Dm644 ${../../../docs/local-llm.md} "$HOME/.ai-shared/local-llm.md"
    $DRY_RUN_CMD install $VERBOSE_ARG -Dm644 ${../../../RTK.md} "$HOME/.ai-shared/RTK.md"
    $DRY_RUN_CMD install $VERBOSE_ARG -Dm644 ${../../../ANTICLAUDE.md} "$HOME/.ai-shared/ANTICLAUDE.md"
    $DRY_RUN_CMD rm -rf "$HOME/.ai-shared/rules"
    $DRY_RUN_CMD cp -r ${../../../.ai-shared/rules} "$HOME/.ai-shared/rules"
    $DRY_RUN_CMD chmod -R u+w "$HOME/.ai-shared/rules"
    $DRY_RUN_CMD mkdir -p "$HOME/.ai-shared/templates"
    $DRY_RUN_CMD rm -f "$HOME/.claude/CLAUDE.md" "$HOME/.qwen/QWEN.md" "$HOME/.claude/RTK.md"
  '';
  home.file.".gemini/hooks/rtk-hook-gemini.sh".source =
    config.lib.file.mkOutOfStoreSymlink "/etc/nixos/mandragora/.gemini/hooks/rtk-hook-gemini.sh";
  home.file.".gemini/hooks/.rtk-hook.sha256".source =
    config.lib.file.mkOutOfStoreSymlink "/etc/nixos/mandragora/.gemini/hooks/.rtk-hook.sha256";
  home.file.".local/share/applications/ragnarok.desktop".source =
    ../../../.local/share/applications/ragnarok.desktop;
}
