{ config, pkgs, ... }:

let
  pyDictEnv = pkgs.python3.withPackages (
    ps: with ps; [
      requests
      beautifulsoup4
      lxml
    ]
  );
  pySinonEnv = pkgs.python3.withPackages (
    ps: with ps; [
      requests
      beautifulsoup4
      lxml
      unidecode
    ]
  );
  hidWrapperEnv = pkgs.python3.withPackages (ps: [
    ps.colour
    ps.openrgb-python
    ps.smbus2
    (pkgs.python3.pkgs.toPythonModule pkgs.rivalcfg)
  ]);
  lightEnv = pkgs.python3.withPackages (
    ps: with ps; [
      requests
      numpy
    ]
  );
  walToRgbEnv = pkgs.python3.withPackages (ps: with ps; [ openrgb-python ]);
  kioskFirefox = {
    settings = {
      "toolkit.legacyUserProfileCustomizations.stylesheets" = true;
      "browser.tabs.inTitlebar" = 0;
      "browser.uidensity" = 1;
      "widget.wayland.vsync.enabled" = false;
      "gfx.webrender.compositor" = false;
    };
    userChrome = builtins.readFile ../../snippets/firefox-userchrome-kiosk.css;
  };
in
{
  imports = [
    ../shared/home-cli.nix
    ./zsh.nix
    ./sss.nix
    ./tmux.nix
    ./yazi.nix
    ./services.nix
    ./calendar.nix
    ./bots.nix
    ./waybar.nix
    ./money-menu.nix
    ./rss-menu.nix
    ./ea-reaper.nix
    ./link-speed-watch.nix
    ./hyprland-session-watch.nix
    ./mail-menu.nix
    ./calibre-reaper.nix
    ./security-menu.nix
    ./disk-keeper.nix
    ./weather-menu.nix
    ./monitor-menu.nix
    ./devices-menu.nix
    ./scrcpy-phone.nix
    ./network-menu.nix
    ./mandragora-shell.nix
    ./monitor-audio.nix
    ./minecraft.nix
    ./axon.nix
    ./nb-vault-sync.nix
    ./mandragora-vault.nix
    ./gpg-inbox.nix
    ./vault-search.nix
    ./path-filter.nix
    ./autoclaude.nix
    ./session.nix
    ./theme.nix
    ./terminal.nix
    ./desktop-shell.nix
    ./file-links.nix
    ./vicinae.nix
    ./crush.nix
    ./nocturne.nix
  ];

  home.packages = with pkgs; [
    fh6-tuner
    cursor
    xdg-desktop-portal-gtk
    # Qt/GTK only index an icon theme directory that carries an index.theme;
    # this puts one in the per-user hicolor that aggregates every
    # home-manager app icon, so vicinae stops rendering them as "?".
    hicolor-icon-theme
    bubblewrap
    ripgrep
    droidcam
    android-tools
    fd
    fzf
    uv
    jq
    bat
    eza
    htop
    btop
    trash-cli
    unzip
    unp
    atool
    file
    tree
    (pkgs.symlinkJoin {
      name = "isync-xoauth2";
      paths = [ pkgs.isync ];
      nativeBuildInputs = [ pkgs.makeWrapper ];
      postBuild = ''
        wrapProgram $out/bin/mbsync \
          --set SASL_PATH ${pkgs.cyrus_sasl}/lib/sasl2:${pkgs.cyrus-sasl-xoauth2}/lib/sasl2
      '';
    })
    msmtp
    aerc
    notmuch
    transmission_4
    tremc
    rustmission
    libnotify

    (mpv.override { scripts = [ mpvScripts.mpris ]; })
    (pkgs.nsxiv.overrideAttrs (oldAttrs: {
      patches = (oldAttrs.patches or [ ]) ++ [ ../../pkgs/nsxiv/commands.patch ];
      postPatch = (oldAttrs.postPatch or "") + "cp ${../../pkgs/nsxiv/config.h} config.def.h";
    }))
    zathura
    (calibre.override { speechSupport = false; })
    imagemagick
    ffmpeg
    ffmpegthumbnailer
    psmisc
    awww

    gh-dash
    neovim
    (python3.withPackages (
      ps: with ps; [
        pynvim
        grip
        psutil
      ]
    ))
    zoxide
    gnupg

    ((ncmpcpp.override { visualizerSupport = true; }).overrideAttrs (oldAttrs: {
      patches = (oldAttrs.patches or [ ]) ++ [
        ../../pkgs/ncmpcpp/patches/0001-Add-seven-visualizations-and-pick-a-new-one-for-each.patch
        ../../pkgs/ncmpcpp/patches/0002-Add-twelve-more-visualizations.patch
      ];
    }))

    gdb
    cargo
    rustc
    maven
    shellcheck
    universal-ctags
    tokei
    meson
    git-lfs
    upx
    kubectl
    oci-cli
    mediainfo
    img2pdf
    typst
    lean4
    asciidoc
    biber

    nmap
    radare2
    valgrind
    nasm
    sqlmap
    binwalk
    steghide
    gocryptfs
    bettercap
    aflplusplus
    p7zip
    ddrescue

    socat
    sshfs
    rclone
    rsync
    traceroute
    torsocks
    proxychains
    iftop
    iptraf-ng
    ipcalc
    vnstat
    whois

    figlet
    lolcat
    tig
    most
    pv
    parallel
    lynx
    ack
    translate-shell
    (pkgs.writeShellScriptBin "translate" "exec ${pkgs.translate-shell}/bin/trans -b \"$@\"")
    glances
    inxi
    fdupes
    ncdu
    lsof
    urlscan
    inotify-tools
    rmlint
    newsboat
    irssi
    silver-searcher-ng

    gptfdisk
    gparted
    nvtop
    pass
    macchanger
    gnuplot
    taskwarrior3

    vlc
    inkscape
    # Patches come from the fork in ~/Projects/golly: the sidebar watches the
    # folder named by GOLLY_USER_DIR and refreshes when files change, and
    # AsyncECA-R<rule>-S<scheme> rules are built in, stderr goes to
    # ~/.local/state/golly/golly.log when launched from vicinae, and gollyctl
    # drives a running Golly over its control socket. Cool-Rules is read live
    # from the main checkout, so new patterns need no rebuild or restart.
    (pkgs.golly.overrideAttrs (oldAttrs: {
      patches = (oldAttrs.patches or [ ]) ++ [
        ../../pkgs/golly/patches/0001-feat-gui-wx-watch-the-user-folder-and-refresh-the-fi.patch
        ../../pkgs/golly/patches/0002-feat-ruleloader-built-in-AsyncECA-R-rule-S-scheme-ru.patch
        ../../pkgs/golly/patches/0003-feat-gui-wx-keep-stderr-in-a-log-when-started-from-a.patch
        ../../pkgs/golly/patches/0004-feat-gui-wx-control-socket-for-driving-a-running-Gol.patch
        ../../pkgs/golly/patches/0005-feat-gui-wx-start-and-stop-over-the-control-socket-o.patch
        ../../pkgs/golly/patches/0006-feat-gui-wx-socket-keys-reach-a-running-script-like-.patch
        ../../pkgs/golly/patches/0007-feat-gui-wx-swap-Enter-and-Space-Space-runs-Enter-st.patch
        ../../pkgs/golly/patches/0008-feat-gui-wx-toolbar-button-to-randomize-the-lattice-.patch
        ../../pkgs/golly/patches/0009-fix-gui-wx-keep-the-step-size-across-rule-changes-and.patch
        ../../pkgs/golly/patches/0010-feat-gui-wx-lighten-the-toolbar-icons-on-a-dark-desktop.patch
        ../../pkgs/golly/patches/0011-feat-gui-wx-keep-the-view-position-and-zoom-across-f.patch
      ];
      # sourceRoot is gui-wx, but the patches also touch gollybase
      patchFlags = [
        "-p1"
        "-d"
        ".."
      ];
      enableParallelBuilding = true;
      # two targets each run `make -C ../lua`, and in parallel they race on
      # liblua.a; building it first leaves nothing to race on
      preBuild = (oldAttrs.preBuild or "") + "make -C ../lua all\n";
      postInstall = (oldAttrs.postInstall or "") + "install -Dm755 gollyctl $out/bin/gollyctl\n";
      preFixup =
        (oldAttrs.preFixup or "")
        + "gappsWrapperArgs+=(--set-default GOLLY_USER_DIR /etc/nixos/mandragora/nix/pkgs/golly/Cool-Rules)";
    }))
    pinta
    gifsicle
    yt-dlp
    streamlink
    retroarch
    lutris
    prismlauncher
    remmina
    freerdp

    khal
    cava
    calcurse
    clisp
    tldr
    gucharmap
    baobab
    nnn
    yq
    pdfgrep
    sqlitebrowser
    libreoffice
    lazygit
    pueue
    gource
    xdot
    gephi
    mkvtoolnix
    jiq

    telegram-desktop
    (pkgs.symlinkJoin {
      name = "vesktop";
      paths = [ pkgs.vesktop ];
      nativeBuildInputs = [ pkgs.makeWrapper ];
      postBuild = ''
        wrapProgram $out/bin/vesktop \
          --add-flags "--ozone-platform-hint=auto" \
          --add-flags "--enable-features=WaylandWindowDecorations,WebRTCPipeWireCapturer" \
          --add-flags "--enable-wayland-ime"
      '';
    })
    obs-studio
    spotify
    obsidian
    zapzap
    gnome-chess
    degenview
    electrum
    sparrow
    openrgb
    matugen
    qgnomeplatform
    qgnomeplatform-qt6
    qt5.qtwayland
    qt6.qtwayland

    (pkgs.writeShellScriptBin "app-scope" (builtins.readFile ../../../.local/bin/app-scope.sh))
    (pkgs.lib.hiPrio (
      pkgs.writeShellScriptBin "firefox" "exec app-scope --name firefox -- ${config.programs.firefox.finalPackage}/bin/firefox \"$@\""
    ))
    (pkgs.lib.hiPrio (
      pkgs.writeShellScriptBin "steam" "exec app-scope --name steam -- /run/current-system/sw/bin/steam \"$@\""
    ))
    (pkgs.writeShellScriptBin "smart-launch" (builtins.readFile ../../../.local/bin/smart-launch.sh))
    (pkgs.writeShellScriptBin "whatsapp-web" (builtins.readFile ../../../.local/bin/whatsapp-web.sh))
    (pkgs.writeShellScriptBin "chess-com" (builtins.readFile ../../../.local/bin/chess-com.sh))
    (pkgs.writeShellScriptBin "open-follow" (builtins.readFile ../../../.local/bin/open-follow.sh))
    (pkgs.writeShellScriptBin "obsidian-launch" (
      builtins.readFile ../../../.local/bin/obsidian-launch.sh
    ))
    (pkgs.writeShellScriptBin "obsidian-workspace-watcher" (
      builtins.readFile ../../../.local/bin/obsidian-workspace-watcher.sh
    ))
    (pkgs.writeShellScriptBin "mandragora-switch" (
      builtins.readFile ../../../.local/bin/mandragora-switch.sh
    ))
    (pkgs.writeShellScriptBin "spawn-claude-tmux" (
      builtins.readFile ../../../.local/bin/spawn-claude-tmux.sh
    ))
    (pkgs.writeShellScriptBin "tmux-scratchpad" (
      builtins.readFile ../../../.local/bin/tmux-scratchpad.sh
    ))
    (pkgs.writeShellScriptBin "safe-claude" (builtins.readFile ../../../.local/bin/safe-claude.sh))
    (pkgs.writeShellScriptBin "deepseek" (builtins.readFile ../../../.local/bin/deepseek.sh))
    (pkgs.writeShellScriptBin "claude-deepseek" (builtins.readFile ../../../.local/bin/deepseek.sh))
    pkgs.opencode
    (pkgs.writeShellScriptBin "oc" (builtins.readFile ../../../.local/bin/oc.sh))
    (pkgs.writeShellScriptBin "claude-backend-sync" (
      builtins.readFile ../../../.local/bin/claude-backend-sync.sh
    ))
    (pkgs.writeShellScriptBin "mandragora-commit-push" (
      builtins.readFile ../../../.local/bin/mandragora-commit-push.sh
    ))
    (pkgs.writeShellScriptBin "mandragora-diff" (
      builtins.readFile ../../../.local/bin/mandragora-diff.sh
    ))
    (pkgs.writeShellScriptBin "mandragora-diff-last" (
      builtins.readFile ../../../.local/bin/mandragora-diff-last.sh
    ))
    (pkgs.writeShellScriptBin "circleci-fetch" (
      builtins.readFile ../../../.local/bin/circleci-fetch.sh
    ))
    (pkgs.writeShellScriptBin "mandragora-winvm" (
      builtins.readFile ../../../.local/bin/mandragora-winvm.sh
    ))
    (pkgs.writeShellScriptBin "rofi-run" (builtins.readFile ../../../.local/bin/rofi-run.sh))
    (pkgs.writeShellScriptBin "rofi-run-list" (builtins.readFile ../../../.local/bin/rofi-run-list.sh))
    (pkgs.writeShellScriptBin "rofi-run-exec" (builtins.readFile ../../../.local/bin/rofi-run-exec.sh))
    (pkgs.writeShellScriptBin "cycle-audio-output" (
      builtins.readFile ../../../.local/bin/cycle-audio-output.sh
    ))
    (pkgs.writeShellScriptBin "zathura-cycle" (builtins.readFile ../../../.local/bin/zathura-cycle.sh))
    (pkgs.writeShellScriptBin "window-to-corner" (
      builtins.readFile ../../../.local/bin/window-to-corner.sh
    ))
    (pkgs.writeShellScriptBin "gap-adjust" (builtins.readFile ../../../.local/bin/gap-adjust.sh))
    (pkgs.writeShellScriptBin "blur-adjust" (builtins.readFile ../../../.local/bin/blur-adjust.sh))
    (pkgs.writeShellScriptBin "opacity-adjust" (
      builtins.readFile ../../../.local/bin/opacity-adjust.sh
    ))
    (pkgs.writeShellScriptBin "kindle-push" (builtins.readFile ../../../.local/bin/kindle-push.sh))
    (pkgs.writeShellScriptBin "kindle-dash" (builtins.readFile ../../../.local/bin/kindle-dash.sh))
    (pkgs.writeShellScriptBin "kindle-layout" (builtins.readFile ../../../.local/bin/kindle-layout.sh))
    (pkgs.writeShellScriptBin "kindle-settings" (
      builtins.readFile ../../../.local/bin/kindle-settings.sh
    ))
    (pkgs.writeShellScriptBin "clipboard-menu" (
      builtins.readFile ../../../.local/bin/clipboard-menu.sh
    ))
    (pkgs.writeShellScriptBin "rofi-power-menu" (
      builtins.readFile ../../../.local/bin/rofi-power-menu.sh
    ))
    (pkgs.writeShellScriptBin "rofi-capture-menu" (
      builtins.readFile ../../../.local/bin/rofi-capture-menu.sh
    ))
    (pkgs.writeShellScriptBin "screencap" (builtins.readFile ../../../.local/bin/screencap.sh))
    (pkgs.writeShellScriptBin "screenkey-toggle" (
      builtins.readFile ../../../.local/bin/screenkey-toggle.sh
    ))
    (pkgs.writeShellScriptBin "capture" (builtins.readFile ../../../.local/bin/capture.sh))
    (pkgs.writeShellScriptBin "compv" (builtins.readFile ../../../.local/bin/compv.sh))
    (pkgs.writeShellScriptBin "ic" (builtins.readFile ../../../.local/bin/ic.sh))
    (pkgs.writeShellScriptBin "setbg" (builtins.readFile ../../../.local/bin/setbg.sh))
    (pkgs.writers.writePython3Bin "wallpaper-palette" {
      flakeIgnore = [ "E501" ];
    } (builtins.readFile ../../../.local/bin/wallpaper-palette.py))
    (pkgs.writeShellScriptBin "clean" (builtins.readFile ../../../.local/bin/clean.sh))
    (pkgs.writeShellScriptBin "gmp" (builtins.readFile ../../../.local/bin/gmp.sh))
    (pkgs.writeShellScriptBin "mkv2gif" (builtins.readFile ../../../.local/bin/mkv2gif.sh))
    (pkgs.writeShellScriptBin "mov2gif" (builtins.readFile ../../../.local/bin/mov2gif.sh))
    (pkgs.writeShellScriptBin "mp42gif" (builtins.readFile ../../../.local/bin/mp42gif.sh))
    (pkgs.writeShellScriptBin "roman" (builtins.readFile ../../../.local/bin/roman.sh))
    (pkgs.writeShellScriptBin "lipsum" (builtins.readFile ../../../.local/bin/lipsum.sh))
    (pkgs.writeShellScriptBin "wiki" (builtins.readFile ../../../.local/bin/wiki.sh))
    (pkgs.writeShellScriptBin "after" (builtins.readFile ../../../.local/bin/after.sh))
    (pkgs.writeShellScriptBin "are-processes-related" (
      builtins.readFile ../../../.local/bin/are-processes-related.sh
    ))
    (pkgs.writeShellScriptBin "ea-destage-fix" (
      builtins.readFile ../../../.local/bin/ea-destage-fix.sh
    ))
    (pkgs.writeShellScriptBin "explode_tmux" (builtins.readFile ../../../.local/bin/explode_tmux.sh))
    (pkgs.writeShellScriptBin "implode_tmux" (builtins.readFile ../../../.local/bin/implode_tmux.sh))
    (pkgs.writeShellScriptBin "superscript" ''exec ${pkgs.python3}/bin/python3 ${../../../.local/bin/superscript.py} "$@"'')
    (pkgs.writeShellScriptBin "vaporscript" ''exec ${pkgs.python3}/bin/python3 ${../../../.local/bin/vaporscript.py} "$@"'')
    (pkgs.writeShellScriptBin "cursivescript" ''exec ${pkgs.python3}/bin/python3 ${../../../.local/bin/cursivescript.py} "$@"'')
    (pkgs.writeShellScriptBin "dict" ''exec ${pyDictEnv}/bin/python3 ${../../../.local/bin/dict.py} "$@"'')
    (pkgs.writeShellScriptBin "sinon" ''exec ${pySinonEnv}/bin/python3 ${../../../.local/bin/sinon.py} "$@"'')
    (pkgs.writeShellScriptBin "biggest-pane" (builtins.readFile ../../../.local/bin/biggest-pane.sh))
    (pkgs.writeShellScriptBin "desktop-toggle" (
      builtins.readFile ../../../.local/bin/desktop-toggle.sh
    ))
    (pkgs.writeShellScriptBin "pop" (builtins.readFile ../../../.local/bin/pop.sh))
    (pkgs.writeShellScriptBin "hid-wrapper" ''exec ${hidWrapperEnv}/bin/python3 ${../../../.local/bin/hid-wrapper.py} "$@"'')
    (pkgs.writeShellScriptBin "light" ''exec ${lightEnv}/bin/python3 ${../../../.local/bin/light.py} "$@"'')
    yad
    nwg-displays
    (pkgs.writeShellScriptBin "ragnarok" (builtins.readFile ../../../.local/bin/ragnarok.sh))
    (pkgs.writeShellScriptBin "forza-horizon-6" (
      builtins.readFile ../../../.local/bin/forza-horizon-6.sh
    ))
    (pkgs.writeShellScriptBin "screenshot-window" (
      builtins.readFile ../../../.local/bin/screenshot-window.sh
    ))

    (pkgs.writeShellScriptBin "ait" (builtins.readFile ../../../.local/bin/ait.sh))
    (pkgs.writeShellScriptBin "bonsai" (builtins.readFile ../../../.local/bin/bonsai.sh))
    (pkgs.writeShellScriptBin "eit" (builtins.readFile ../../../.local/bin/eit.sh))
    (pkgs.writeShellScriptBin "filedropper" (builtins.readFile ../../../.local/bin/filedropper.sh))
    (pkgs.writeShellScriptBin "mvnexec" (builtins.readFile ../../../.local/bin/mvnexec.sh))
    (pkgs.writeShellScriptBin "pentr" (builtins.readFile ../../../.local/bin/pentr.sh))
    (pkgs.writeShellScriptBin "qit" (builtins.readFile ../../../.local/bin/qit.sh))
    (pkgs.writeShellScriptBin "shfthue" (builtins.readFile ../../../.local/bin/shfthue.sh))
    (pkgs.writeShellScriptBin "sit" (builtins.readFile ../../../.local/bin/sit.sh))

    (pkgs.writeShellScriptBin "health-check" (
      builtins.replaceStrings
        [ "@diskWarnThreshold@" "@diskWarnOverrides@" "@logFile@" ]
        [ "91" "/mnt/sandisk=95" "" ]
        (builtins.readFile ../../../.local/bin/health-check.sh)
    ))
    (pkgs.writeShellScriptBin "keyledsd-reload" (
      builtins.readFile ../../../.local/bin/keyledsd-reload.sh
    ))
    (pkgs.writeShellScriptBin "restore-theme" (builtins.readFile ../../../.local/bin/restore-theme.sh))
    (pkgs.writeShellScriptBin "gemma" ''exec ${pkgs.python3}/bin/python3 ${../../../.local/bin/gemma.py} "$@"'')
    (pkgs.writeShellScriptBin "wal-to-rgb" ''exec ${walToRgbEnv}/bin/python3 ${../../../.local/bin/wal-to-rgb.py} "$@"'')
    (pkgs.writeShellScriptBin "wal-to-rgb-daemon" ''exec ${walToRgbEnv}/bin/python3 ${../../../.local/bin/wal-to-rgb-daemon.py} "$@"'')
    (pkgs.writeShellScriptBin "ds4-lightbar" ''exec ${pkgs.python3}/bin/python3 ${../../../.local/bin/ds4-lightbar.py} "$@"'')
    (pkgs.writeShellScriptBin "fh6-tuner-collect" ''FH6_TUNER_SHARE=${pkgs.fh6-tuner}/share/fh6-tuner exec ${pkgs.fh6-tuner.python}/bin/python3 ${../../../.local/bin/fh6-tuner-collect.py} "$@"'')
    (pkgs.writeShellScriptBin "strays" (
      builtins.replaceStrings [ "@VAULT@" "@USER_HOME@" ] [ "/persistent" "/home/m" ] (
        builtins.readFile ../../../.local/bin/strays.sh
      )
    ))

    (pkgs.writeShellScriptBin "blur-strength" (builtins.readFile ../../../.local/bin/blur-strength.sh))
    (pkgs.writeShellScriptBin "record-window" (builtins.readFile ../../../.local/bin/record-window.sh))
    (pkgs.writeShellScriptBin "center-window" (builtins.readFile ../../../.local/bin/center-window.sh))
    (pkgs.writeShellScriptBin "cycle-kbd-layouts" (
      builtins.readFile ../../../.local/bin/cycle-kbd-layouts.sh
    ))
    (pkgs.writeShellScriptBin "resize-window" (builtins.readFile ../../../.local/bin/resize-window.sh))
    (pkgs.writeShellScriptBin "scratchpad" (builtins.readFile ../../../.local/bin/scratchpad.sh))
    (pkgs.writeShellScriptBin "scratchpad-summon" (
      builtins.readFile ../../../.local/bin/scratchpad-summon.sh
    ))
    gpick
    hyprpicker
  ];

  home.file.".local/bin/resty".source = ../../../.local/bin/resty;

  programs.home-manager.enable = true;
  programs.direnv = {
    enable = true;
    nix-direnv.enable = true;
  };

  programs.git = {
    enable = true;
    signing.format = null;
    settings = {
      user.name = "mvrozanti";
      user.email = "mvrozanti@hotmail.com";
      push.autoSetupRemote = true;
      safe.directory = [
        "/persistent/mandragora"
      ];
    };
  };

  programs.gh = {
    enable = true;
    gitCredentialHelper.enable = true;
  };

  programs.go = {
    enable = true;
    env = {
      GOPATH = "${config.home.homeDirectory}/.local/share/go";
      GOBIN = "${config.home.homeDirectory}/.local/share/go/bin";
    };
  };

  programs.firefox = {
    enable = true;
    configPath = ".mozilla/firefox";
    nativeMessagingHosts = [ pkgs.tridactyl-native ];
    policies.Permissions.Autoplay.Allow = [ "https://voice.mvr.ac" ];
    profiles.default = {
      isDefault = true;
      id = 0;
      path = "iwwxmo01.default";
      settings = {
        "toolkit.legacyUserProfileCustomizations.stylesheets" = true;
        "widget.gtk.native-context-menus" = false;
        "media.ffmpeg.vaapi.enabled" = true;
        "media.hardware-video-decoding.force-enabled" = true;
        "media.rdd-ffmpeg.enabled" = true;
        "widget.dmabuf.force-enabled" = true;
        "extensions.update.enabled" = true;
        "extensions.update.autoUpdateDefault" = true;
        "services.sync.prefs.sync.extensions.update.enabled" = false;
        "browser.tabs.unloadOnLowMemory" = true;
      };
      userChrome = builtins.readFile ../../snippets/firefox-userchrome-default.css;
    };
    profiles.chess = kioskFirefox // {
      id = 2;
      name = "chess";
    };
    profiles.whatsapp = kioskFirefox // {
      id = 1;
      name = "whatsapp";
    };
  };

  xdg.mimeApps = {
    enable = true;
    defaultApplications = {
      "text/html" = "firefox.desktop";
      "application/xhtml+xml" = "firefox.desktop";
      "x-scheme-handler/http" = "firefox.desktop";
      "x-scheme-handler/https" = "firefox.desktop";
      "application/pdf" = "org.pwmt.zathura.desktop";
      "image/png" = "nsxiv.desktop";
      "image/jpeg" = "nsxiv.desktop";
      "image/gif" = "nsxiv.desktop";
      "image/webp" = "nsxiv.desktop";
      "image/bmp" = "nsxiv.desktop";
      "image/tiff" = "nsxiv.desktop";
      "image/avif" = "nsxiv.desktop";
      "image/jxl" = "nsxiv.desktop";
      "image/heic" = "nsxiv.desktop";
      "image/heif" = "nsxiv.desktop";
      "image/x-icon" = "nsxiv.desktop";
      "image/svg+xml" = "firefox.desktop";
      "application/xml" = "firefox.desktop";
      "text/xml" = "firefox.desktop";
      "application/rss+xml" = "firefox.desktop";
      "application/rdf+xml" = "firefox.desktop";
      "application/xhtml_xml" = "firefox.desktop";
    };
  };
}
