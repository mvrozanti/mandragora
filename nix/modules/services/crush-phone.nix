{ pkgs, ... }:

let
  port = 4099;
in
{
  mandragora.hub.services.crush-phone = {
    inherit port;
    userService = true;
    memoryMax = "10G";
    systemd = {
      description = "crush-phone — crush sessions over the HTTP and event API the phone speaks";
      wantedBy = [ "default.target" ];
      restartTriggers = [ (builtins.readFile ./crush-phone.nix) ];
      path = [
        pkgs.crush
        "/run/wrappers"
        "/home/m/.nix-profile"
        "/etc/profiles/per-user/m"
        "/nix/var/nix/profiles/default"
        "/run/current-system/sw"
      ];
      environment = {
        # Generated on first run into a 0600 file, like claude-bridge, so the
        # phone reads the same secret instead of a repo plaintext.
        CRUSH_PHONE_PASSWORD_FILE = "/home/m/.local/state/crush-phone/server-password";
      };
      serviceConfig = {
        Type = "simple";
        WorkingDirectory = "/home/m";
        ExecStart = "${pkgs.crush}/bin/crush serve-phone --host tcp://0.0.0.0:${toString port} --allow-remote";
        Restart = "on-failure";
        RestartSec = "5s";
      };
    };
  };
}
