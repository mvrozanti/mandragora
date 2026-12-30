import time

machine.wait_for_unit("user@1000.service")
machine.wait_for_unit("memory-guard.service")
machine.wait_for_unit("server.service")
machine.succeed("lsmod | grep -q unix_diag")
began = time.time()
as_user = "XDG_RUNTIME_DIR=/run/user/1000 setpriv --reuid=1000 --regid=100 --clear-groups "


def start(unit, size):
    machine.succeed(as_user + f"systemd-run --user --quiet --collect --unit={unit} @python@ @hog@ {size} 900")


start("oldest", 900)
time.sleep(3)
start("older", 700)
# What a service starts in its first minute counts as the service itself.
time.sleep(max(0, 66 - (time.time() - began)))
main = machine.succeed("systemctl show -P MainPID server")
machine.succeed("touch /run/go")

slowest, ended, asked = 0.0, 0.0, time.time()
while time.time() - asked < 40 and not (ended and time.time() - ended > 5):
    before = time.time()
    code, out = machine.execute("grep MemAvailable /proc/meminfo; journalctl -u server -o cat | grep 'worker ended'")
    slowest = max(slowest, time.time() - before)
    print(f"{before - asked:.0f} s: answered in {time.time() - before:.1f} s, {out}")
    if code == 0 and not ended:
        ended = time.time()
    time.sleep(1)

print(machine.succeed("journalctl -u memory-guard -o cat"))
assert ended, "the newest job was never stopped"
machine.succeed("journalctl -u memory-guard -o cat | grep 'newest heavy job was stopped: server.service'")
machine.succeed(as_user + "systemctl --user is-active oldest older")
assert main == machine.succeed("systemctl show -P MainPID server"), "the service itself was stopped"
machine.fail("journalctl -k -o cat | grep 'Killed process'")
assert slowest < 3, f"the machine took {slowest:.1f} s to answer"
