machine.wait_for_unit("multi-user.target", timeout=60)
machine.wait_for_unit("user@1000.service", timeout=10)
machine.succeed("systemctl is-active port-guard.service")
machine.wait_until_succeeds("journalctl _SYSTEMD_USER_UNIT=thief.service | grep 'Address already in use'", timeout=20)
# The way back.
machine.succeed("systemctl stop port-guard.service && systemctl restart --user --machine=m@.host thief.service")
machine.wait_for_open_port(7000, timeout=20)
