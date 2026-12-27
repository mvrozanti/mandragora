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

# These run commands or drive Claude as m, most without a password of their own:
# claude-bridge (4097), phone-ask (6689), the plugin slots (6700-6799) and
# cc-pocket (8877) are for the phone alone. claude-web (7682) serves
# claude.mvr.ac through the VPS, behind its login. -I puts the last rule first.
for port in 4097 6689 6700:6799 8877; do
  iptables  -I nixos-fw 1 -i tailscale0 -p tcp --dport "$port" ! -s PHONE_IP -j nixos-fw-refuse
  ip6tables -I nixos-fw 1 -i tailscale0 -p tcp --dport "$port" -j nixos-fw-refuse
done
iptables  -I nixos-fw 1 -i tailscale0 -p tcp --dport 7682 ! -s VPS_IP -j nixos-fw-refuse
ip6tables -I nixos-fw 1 -i tailscale0 -p tcp --dport 7682 -j nixos-fw-refuse
