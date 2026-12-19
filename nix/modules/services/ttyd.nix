{ pkgs, ... }:

{
  environment.systemPackages = [ pkgs.ttyd ];

  mandragora.hub.services.ttyd = {
    port = 7681;
    systemd = {
      description = "ttyd web shell (loopback only)";
      after = [
        "network.target"
        "tailscaled.service"
      ];
      wants = [ "tailscaled.service" ];
      wantedBy = [ "multi-user.target" ];
      serviceConfig = {
        User = "m";
        Group = "users";
        WorkingDirectory = "/home/m";
        # Loopback-only: ttyd ships no auth, so a 0.0.0.0 bind exposes an
        # unauthenticated shell to LAN + Tailnet + IPv6. Remote use goes through
        # an SSH tunnel or an authenticated reverse proxy instead.
        ExecStart = "${pkgs.ttyd}/bin/ttyd -i 127.0.0.1 -p 7681 -W ${pkgs.zsh}/bin/zsh -l";
        Restart = "on-failure";
        RestartSec = "5s";
      };
    };
  };
}
