{ lib, pkgs, ... }:

let
  notify = pkgs.writeShellScript "ssh-login-notify" ''
    export PATH="${
      lib.makeBinPath [
        pkgs.coreutils
        pkgs.gnugrep
        pkgs.gawk
        pkgs.libnotify
      ]
    }:$PATH"
    set -euo pipefail
    state="''${XDG_STATE_HOME:-$HOME/.local/state}/ssh-login-notify.seen"
    mkdir -p "$(dirname "$state")"
    touch "$state"

    new=""
    while IFS= read -r l; do
      line=$(printf '%s' "$l" | awk '{print $2}')
      remote=$(printf '%s' "$l" | awk '{print $NF}')
      case "$line" in pts/*) ;; *) continue ;; esac
      case "$remote" in \(*\)) ;; *) continue ;; esac
      user=$(printf '%s' "$l" | awk '{print $1}')
      key="$user $line $remote"
      if ! grep -qxF "$key" "$state"; then
        printf '%s\n' "$key" >> "$state"
        new="''${new}''${user} on ''${line} from ''${remote}\n"
      fi
    done < <(who)

    [ -n "$new" ] || exit 0
    notify-send -u critical -t 0 "SSH login on mandragora" "''${new}"
  '';
in
{
  systemd.user.services.ssh-login-notify = {
    description = "Critical desktop notification on a new inbound SSH session";
    serviceConfig = {
      Type = "oneshot";
      ExecStart = "${notify}";
    };
  };

  systemd.user.paths.ssh-login-notify = {
    description = "Fire ssh-login-notify when the login database changes";
    wantedBy = [ "default.target" ];
    pathConfig.PathChanged = "/run/utmp";
  };
}
