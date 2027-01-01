{
  lib,
  pkgs,
  inputs,
  ...
}:

let
  astal = inputs.ags.packages.${pkgs.stdenv.hostPlatform.system};

  mandragora-shell = pkgs.stdenv.mkDerivation {
    pname = "mandragora-shell";
    version = "1.0.0";
    src = ../../../.config/ags;

    nativeBuildInputs = [
      pkgs.wrapGAppsHook3
      pkgs.gobject-introspection
      astal.default
    ];

    buildInputs = [
      astal.io
      astal.astal4
      astal.notifd
      pkgs.gjs
      pkgs.glib
      pkgs.gdk-pixbuf
      pkgs.libsoup_3
    ];

    installPhase = ''
      runHook preInstall
      mkdir -p $out/bin
      ags bundle app.ts $out/bin/mandragora-shell
      install -Dm644 ${../../snippets/mandragora-shell-notifications.service} \
        $out/share/dbus-1/services/org.freedesktop.Notifications.service
      runHook postInstall
    '';
  };

  shell-popup = pkgs.writeShellScriptBin "shell-popup" (
    builtins.readFile ../../../.local/bin/shell-popup.sh
  );

  shell-notif = pkgs.writeShellScriptBin "shell-notif" (
    builtins.readFile ../../../.local/bin/shell-notif.sh
  );

  popupsLeave =
    pkgs.runCommand "popups-leave-by-themselves"
      {
        nativeBuildInputs = [
          pkgs.python3
          pkgs.sway-unwrapped
          pkgs.grim
          pkgs.dbus
          pkgs.libnotify
          pkgs.curl
          pkgs.jq
        ];
        DBUS_SESSION_CONF = "${pkgs.dbus}/share/dbus-1/session.conf";
        FONTCONFIG_FILE = pkgs.makeFontsConf { fontDirectories = [ pkgs.dejavu_fonts ]; };
      }
      "python3 ${../../snippets/test_popups_leave.py} ${mandragora-shell}/bin/mandragora-shell ${../../../.local/bin/mandragora-notify.sh} && touch $out";
in
{
  home.packages = [
    mandragora-shell
    shell-popup
    shell-notif
  ];

  # Makes the test a build input of the home generation, so a shell whose
  # routine pop-ups wait to be closed cannot be switched to.
  home.extraBuilderCommands = lib.optionalString pkgs.stdenv.hostPlatform.isLinux "test -e ${popupsLeave}";

  systemd.user.services.mandragora-shell = {
    Unit = {
      Description = "Mandragora shell popups (AGS)";
      PartOf = [ "graphical-session.target" ];
      After = [ "graphical-session.target" ];
      # D-Bus activation (org.freedesktop.Notifications) can fire at boot under
      # linger, before Hyprland exports WAYLAND_DISPLAY; skip instead of crash-looping.
      ConditionEnvironment = "WAYLAND_DISPLAY";
    };
    Service = {
      ExecStart = "${mandragora-shell}/bin/mandragora-shell";
      Restart = "always";
      RestartSec = "2";
    };
    Install.WantedBy = [ "graphical-session.target" ];
  };
}
