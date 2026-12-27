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

  # 8096 (filebrowser) and 11434 (ollama) are opened on tailscale0 by the
  # hub-services framework, which trusts every tailnet peer. Only the VPS and
  # the desktop itself need them (files.mvr.ac proxy + the LLM bots); drop the
  # phone and kindle before the framework's accepts run. Loopback is unaffected.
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
