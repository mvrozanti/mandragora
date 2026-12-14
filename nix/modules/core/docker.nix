_:

{
  virtualisation.docker = {
    enable = true;
    daemon.settings.data-root = "/persistent/docker";
  };

  users.users.m.extraGroups = [ "docker" ];

  # 8080: the Chess Lens backend; 6690: ofin-ask (ofin's Pergunte), both reached from the VPS over the tailnet.
  networking.firewall.interfaces.tailscale0.allowedTCPPorts = [
    8080
    6690
  ];
}
