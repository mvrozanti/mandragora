{ lib, pkgs, ... }:

let
  tailnet = builtins.fromJSON (builtins.readFile ../../snippets/tailnet.json);
in
{
  services.tailscale = {
    enable = true;
    openFirewall = true;
    useRoutingFeatures = "client";
  };

  # Ports the hub-services framework opens to every tailnet peer, closed again
  # to the peers that have no business there.
  networking.firewall.extraCommands =
    lib.replaceStrings
      [ "PHONE_IP" "KINDLE_IP" "VPS_IP" ]
      [ tailnet.phone.ip tailnet.kindle.ip tailnet.vps.ip ]
      (builtins.readFile ../../snippets/tailnet-restrict.sh);

  networking.hosts.${tailnet.vps.ip} = [
    "claude.mvr.ac"
    "kindle.mvr.ac"
    "mandragora-vps"
  ];

  networking.hosts.${tailnet.kindle.ip} = [
    "kindle"
  ];

  networking.hosts.${tailnet.phone.ip} = [
    "phone"
  ];

  environment.systemPackages = [ pkgs.tailscale ];
}
