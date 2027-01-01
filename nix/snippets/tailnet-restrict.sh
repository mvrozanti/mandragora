# shellcheck shell=bash
# Per-peer limits on the tailnet. They sit in the raw table because tailscaled
# puts "accept everything from tailscale0" at the top of INPUT and restores it
# whenever it restarts, so a rule in nixos-fw never sees tailnet traffic.
# Loopback, and this machine's own tailnet address, are unaffected.
chain=tailnet-restrict
for family in iptables ip6tables; do
  "$family" -w -t raw -N "$chain" 2>/dev/null || "$family" -w -t raw -F "$chain"
  "$family" -w -t raw -C PREROUTING -i tailscale0 -j "$chain" 2>/dev/null \
    || "$family" -w -t raw -A PREROUTING -i tailscale0 -j "$chain"
done

# filebrowser (8096) and ollama (11434): only the VPS (files.mvr.ac, the LLM
# bots) and the desktop itself need them, not the phone or the kindle.
for port in 8096 11434; do
  iptables  -w -t raw -A "$chain" -p tcp --dport "$port" -s PHONE_IP  -j DROP
  iptables  -w -t raw -A "$chain" -p tcp --dport "$port" -s KINDLE_IP -j DROP
  ip6tables -w -t raw -A "$chain" -p tcp --dport "$port" -j DROP
done

# claude-bridge (4097), phone-ask (6689), the plugin slots (6700-6799) and
# cc-pocket (8877) are for the phone alone; claude-web (7682) serves
# claude.mvr.ac through the VPS.
for port in 4097 6689 6700:6799 8877; do
  iptables  -w -t raw -A "$chain" -p tcp --dport "$port" ! -s PHONE_IP -j DROP
  ip6tables -w -t raw -A "$chain" -p tcp --dport "$port" -j DROP
done
iptables  -w -t raw -A "$chain" -p tcp --dport 7682 ! -s VPS_IP -j DROP
ip6tables -w -t raw -A "$chain" -p tcp --dport 7682 -j DROP

# The phone's microphone (6692, UDP): nobody else may put sound into it.
iptables  -w -t raw -A "$chain" -p udp --dport 6692 ! -s PHONE_IP -j DROP
ip6tables -w -t raw -A "$chain" -p udp --dport 6692 -j DROP
