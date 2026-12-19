# shellcheck shell=bash
# 8096 (filebrowser) and 11434 (ollama) are opened on tailscale0 by the
# hub-services framework, which trusts every tailnet peer. Only the VPS and
# the desktop itself need them (files.mvr.ac proxy + the LLM bots); the phone
# and kindle must not reach them, so drop those two peers before the
# framework's accepts run. Loopback is unaffected.
iptables  -I nixos-fw 1 -i tailscale0 -p tcp --dport 8096  -s PHONE_IP  -j nixos-fw-refuse
iptables  -I nixos-fw 1 -i tailscale0 -p tcp --dport 8096  -s KINDLE_IP -j nixos-fw-refuse
iptables  -I nixos-fw 1 -i tailscale0 -p tcp --dport 11434 -s PHONE_IP  -j nixos-fw-refuse
iptables  -I nixos-fw 1 -i tailscale0 -p tcp --dport 11434 -s KINDLE_IP -j nixos-fw-refuse
ip6tables -I nixos-fw 1 -i tailscale0 -p tcp --dport 8096  -j nixos-fw-refuse
ip6tables -I nixos-fw 1 -i tailscale0 -p tcp --dport 11434 -j nixos-fw-refuse
