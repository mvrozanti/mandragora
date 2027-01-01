{ lib, pkgs, ... }:

let
  barIcons =
    pkgs.runCommandLocal "bar-icons-full-size"
      {
        nativeBuildInputs = [ (pkgs.python3.withPackages (ps: [ ps.fonttools ])) ];
      }
      ''
        python3 ${../../snippets/test_bar_icons.py} ${./waybar.nix} ${../../snippets} \
          ${pkgs.nerd-fonts.iosevka}/share/fonts/truetype/NerdFonts/Iosevka/IosevkaNerdFont-Regular.ttf \
          ${pkgs.font-awesome}/share/fonts/opentype/*Solid*.otf ${pkgs.font-awesome}/share/fonts/opentype/*Brands*.otf
        touch $out
      '';

  drawer = leader: {
    click-to-reveal = true;
    toggle-button = 2;
    leader-index = leader;
    cycle-on-scroll = true;
    start-revealed = true;
    persist = true;
    transition-duration = 250;
  };
in
{
  imports = [
    ./gpu-menu.nix
    ./monitor-sleep.nix
  ];

  # Makes the test a build input of the home generation, so a bar with a
  # missing or undersized icon cannot be switched to.
  home.extraBuilderCommands = lib.optionalString pkgs.stdenv.hostPlatform.isLinux "test -e ${barIcons}";

  systemd.user.services.waybar = {
    Unit.StartLimitIntervalSec = "0";
    Service.RestartSec = "3";
  };

  programs.waybar = {
    enable = true;
    systemd.enable = true;
    style = builtins.readFile ../../snippets/waybar-style.css;
    settings = {
      mainBar = {
        layer = "top";
        position = "bottom";
        height = 40;
        spacing = 6;

        modules-left = [ "hyprland/workspaces" ];
        modules-center = [ ];
        modules-right = [
          "group/audio"
          "group/devices"
          "group/hardware"
          "group/network"
          "group/info"
          "group/actions"
          "tray"
        ];

        "group/audio" = {
          orientation = "horizontal";
          drawer = drawer 6;
          modules = [
            "custom/mpd"
            "custom/mpd-prev"
            "custom/mpd-toggle"
            "custom/mpd-next"
            "custom/mpd-single"
            "custom/mpd-random"
            "custom/volume"
          ];
        };

        "group/devices" = {
          orientation = "horizontal";
          drawer = drawer 0;
          modules = [
            "custom/bluetooth"
            "custom/dev-phone"
            "custom/dev-kindle"
            "custom/dev-headset"
            "custom/dev-gamepad"
            "custom/dev-drives"
            "custom/dev-vps"
          ];
        };

        "group/hardware" = {
          orientation = "horizontal";
          drawer = drawer 4;
          modules = [
            "disk"
            "custom/disk-io"
            "memory"
            "temperature"
            "cpu"
            "custom/gpu"
            "custom/epp"
          ];
        };

        "group/network" = {
          orientation = "horizontal";
          drawer = drawer 0;
          modules = [
            "custom/network-menu"
            "custom/network"
          ];
        };

        "group/actions" = {
          orientation = "horizontal";
          drawer = drawer 7;
          modules = [
            "custom/monitor"
            "custom/security"
            "custom/mail"
            "custom/rss"
            "custom/notif-menu"
            "custom/screencap"
            "custom/clipboard"
            "custom/powermenu"
          ];
        };

        "group/info" = {
          orientation = "horizontal";
          drawer = drawer 2;
          modules = [
            "custom/money"
            "custom/weather"
            "clock"
            "custom/brightness"
          ];
        };

        "hyprland/workspaces" = {
          format = "{icon}";
          format-icons = {
            "1" = "";
            "2" = "<span size=\"x-large\"></span>";
            "3" = "";
            "4" = "";
            "5" = "";
            "6" = "";
            "8" = "";
            "9" = "";
            "15" = "";
            "16" = "󰮂";
            "17" = "";
            "18" = "<span size=\"large\"></span>";
            "19" = "<span size=\"large\"></span>";
            "21" = "<span size=\"large\"></span>";
            # GTK centres the label on its text box, so a rise on the whole label
            # moves nothing; the zero-width space stays on the baseline and the
            # glider moves up by half the rise
            "22" =
              "<span font_family=\"Iosevka Nerd Font Mono\" size=\"x-large\"><span rise=\"3584\">⣐⡄</span>&#8203;</span>";
            "7" = "<span size=\"large\"></span>";
            "10" = "♟";
            "14" = "";
            "23" = "";
            "27" = "";
            "41" = "<span font_family=\"Font Awesome 7 Brands\" size=\"x-large\"></span>";
            "nixos0" = "";
            "nixos1" = "";
            "nixos2" = "";
            "nixos3" = "";
            default = "";
          };
        };

        "custom/mpd" = {
          exec = "~/.config/waybar/scripts/mpd-status.sh";
          return-type = "json";
          on-click = "app-scope --name ncmpcpp -- kitty --class ncmpcpp -o close_on_child_death=yes -e ncmpcpp";
        };

        "custom/mpd-prev" = {
          format = "";
          on-click = "mpc prev";
          tooltip = false;
        };

        "custom/mpd-toggle" = {
          exec = "~/.config/waybar/scripts/mpd-controls.sh toggle";
          return-type = "json";
          on-click = "mpc toggle";
          tooltip = false;
        };

        "custom/mpd-next" = {
          format = "";
          on-click = "mpc next";
          tooltip = false;
        };

        "custom/mpd-single" = {
          exec = "~/.config/waybar/scripts/mpd-controls.sh single";
          return-type = "json";
          on-click = "mpc single";
          tooltip = false;
        };

        "custom/mpd-random" = {
          exec = "~/.config/waybar/scripts/mpd-controls.sh random";
          return-type = "json";
          on-click = "mpc random";
          tooltip = false;
        };

        "custom/volume" = {
          exec = "~/.config/waybar/scripts/volume-ramp.sh";
          return-type = "json";
          on-click = "pamixer -t";
          on-scroll-up = "pamixer -i 2";
          on-scroll-down = "pamixer -d 2";
          on-click-right = "app-scope -- pavucontrol";
        };

        "custom/brightness" = {
          exec = "~/.config/waybar/scripts/brightness.sh status";
          interval = 5;
          signal = 12;
          format = "";
          tooltip-format = "Brightness: {}";
          on-click = "~/.config/waybar/scripts/brightness.sh toggle";
          on-click-right = "shell-popup monitor-sleep -- monitor-sleep pick";
          on-click-middle = "monitor-sleep now";
          on-scroll-up = "~/.config/waybar/scripts/brightness.sh increase";
          on-scroll-down = "~/.config/waybar/scripts/brightness.sh decrease";
        };

        "custom/dev-phone" = {
          exec = "devices-menu waybar phone";
          return-type = "json";
          interval = 30;
          tooltip = true;
          on-click = "shell-popup devices";
        };

        "custom/dev-kindle" = {
          exec = "devices-menu waybar kindle";
          return-type = "json";
          interval = 60;
          tooltip = true;
          on-click = "shell-popup devices";
        };

        "custom/dev-headset" = {
          exec = "devices-menu waybar headset";
          return-type = "json";
          interval = 5;
          tooltip = true;
          on-click = "shell-popup devices";
          on-click-right = "devices-menu act headset:held hold";
        };

        "custom/dev-gamepad" = {
          exec = "devices-menu waybar gamepad";
          return-type = "json";
          interval = 5;
          tooltip = true;
          on-click = "shell-popup devices";
        };

        "custom/dev-drives" = {
          exec = "devices-menu waybar drive";
          return-type = "json";
          interval = 10;
          tooltip = true;
          on-click = "shell-popup devices";
        };

        "custom/dev-vps" = {
          exec = "devices-menu waybar vps";
          return-type = "json";
          interval = 30;
          tooltip = true;
          on-click = "shell-popup devices";
        };

        "custom/bluetooth" = {
          exec = "~/.config/waybar/scripts/bluetooth.sh status";
          return-type = "json";
          interval = 5;
          signal = 18;
          tooltip = true;
          on-click = "~/.config/waybar/scripts/bluetooth.sh toggle";
        };

        disk = {
          format = "  {percentage_free}%";
          path = "/";
          interval = 30;
        };

        "custom/disk-io" = {
          exec = "~/.config/waybar/scripts/disk-io.sh";
          return-type = "json";
          interval = 2;
          format = "{}";
          tooltip = true;
        };

        memory = {
          format = " {percentage}%";
          interval = 2;
          tooltip-format = "{used:0.1f}G / {total:0.1f}G";
        };

        temperature = {
          critical-threshold = 85;
          format = " {temperatureC}°";
          hwmon-path-abs = "/sys/devices/pci0000:00/0000:00:18.3/hwmon";
          input-filename = "temp1_input";
          interval = 2;
        };

        cpu = {
          format = "  {usage}%";
          interval = 2;
        };
        "custom/gpu" = {
          format = "{}";
          exec = "gpu-menu waybar";
          return-type = "json";
          interval = 10;
          tooltip = true;
          on-click = "shell-popup gpu -- gpu-menu pick";
        };

        "custom/epp" = {
          exec = "eppctl status";
          return-type = "json";
          signal = 14;
          format = "{}";
          tooltip = true;
          on-click = "eppctl next";
          on-click-right = "shell-popup performance";
        };

        "custom/network" = {
          exec = "~/.config/waybar/scripts/network.sh";
          return-type = "json";
          interval = 5;
          format = "{}";
          tooltip = true;
        };

        "custom/network-menu" = {
          exec = "network-menu waybar";
          return-type = "json";
          interval = 5;
          on-click = "shell-popup network -- network-menu pick";
          on-click-right = "app-scope --name impala -- kitty --class impala -o close_on_child_death=yes -e impala";
        };

        clock = {
          format = "  {:%H:%M:%S}";
          format-alt = "  {:%Y-%m-%d %H:%M}";
          interval = 1;
          tooltip-format = "<tt>{calendar}</tt>";
          format-alt-click = "click-right";
          on-click = "shell-popup calendar";
        };

        "custom/screencap" = {
          exec = "screencap status";
          return-type = "json";
          interval = 5;
          signal = 11;
          on-click = "capture toggle";
          on-click-right = "capture stop";
        };

        "custom/weather" = {
          exec = "~/.config/waybar/scripts/weather.sh";
          return-type = "json";
          interval = 600;
          on-click = "shell-popup weather -- weather-menu pick";
          on-click-right = "weather-menu refresh";
        };

        "custom/money" = {
          exec = "money-menu waybar";
          return-type = "json";
          interval = 60;
          signal = 15;
          tooltip = true;
          on-click = "shell-popup money -- money-menu pick";
          on-click-right = "money-menu cycle-unit";
        };

        tray = {
          spacing = 8;
          show-passive-items = true;
        };

        "custom/clipboard" = {
          format = "";
          tooltip = true;
          tooltip-format = "Clipboard history — left-click to pick, right-click to clear";
          on-click = "shell-popup clipboard -- clipboard-menu";
          on-click-right = "clipboard-menu clear";
        };

        "custom/notif-menu" = {
          exec = "~/.config/waybar/scripts/notif-status.sh";
          return-type = "json";
          interval = 30;
          signal = 16;
          tooltip = true;
          on-click = "shell-popup notifications";
          on-click-right = "shell-notif dnd toggle";
          on-click-middle = "phone-forward toggle";
        };

        "custom/monitor" = {
          exec = "monitor-menu waybar";
          return-type = "json";
          interval = 5;
          format = "{}";
          tooltip = true;
          on-click = "app-scope -- nwg-displays";
          on-click-right = "monitor-menu toggle";
          on-click-middle = "shell-popup monitor -- monitor-menu pick";
        };

        "custom/security" = {
          exec = "security-menu waybar";
          return-type = "json";
          interval = 300;
          signal = 13;
          format = "{}";
          tooltip = true;
          on-click = "shell-popup security -- security-menu pick";
          on-click-right = "security-menu rescan";
          on-click-middle = "security-menu fix";
        };

        "custom/mail" = {
          exec = "mail-menu waybar";
          return-type = "json";
          interval = 60;
          signal = 17;
          format = "{}";
          tooltip = true;
          on-click = "mail-menu click";
          on-click-right = "mail-menu open";
          on-click-middle = "mail-menu sync";
        };

        "custom/rss" = {
          exec = "rss-menu waybar";
          return-type = "json";
          interval = 60;
          signal = 10;
          format = "{}";
          tooltip = true;
          on-click = "shell-popup rss -- rss-menu pick";
          on-click-right = "rss-menu mark-all-read";
          on-click-middle = "systemctl --user start rss-menu-poll.service";
        };

        "custom/powermenu" = {
          format = "";
          tooltip = false;
          on-click = "shell-popup power -- rofi-power-menu";
        };
      };
    };
  };
}
