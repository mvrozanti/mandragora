import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SCRIPT = Path(sys.argv.pop(1)).read_text()
BASH = shutil.which("bash")

SENSORS = """k10temp-pci-00c3
Adapter: PCI adapter
Tctl:         +{cpu}°C  
Tccd1:        +{cpu}°C  

nvme-pci-0200
Adapter: PCI adapter
Composite:    +{nvme}°C  (low  = -273.1°C, high = +74.8°C)
                       (crit = +79.8°C)
Sensor 1:     +95.8°C  (low  = -273.1°C, high = +65261.8°C)

amdgpu-pci-1000
Adapter: PCI adapter
vddgfx:        1.30 V  
edge:         +55.0°C  

gigabyte_wmi-virtual-0
Adapter: Virtual device
temp3:        +{cpu}°C  
"""

MOUNTS = """/mnt/gdrive rw,allow_other fuse.rclone gdrive:
/mnt/disk rw,relatime ext4 /dev/sda1
"""


def run(cpu="60.0", nvme="50.0", ls="exit 0"):
    text = SCRIPT
    for key, value in {"diskWarnThreshold": "91", "diskWarnOverrides": "", "logFile": ""}.items():
        text = text.replace(f"@{key}@", f'"{value}"')
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "sensors.txt").write_text(SENSORS.format(cpu=cpu, nvme=nvme))
        (tmp / "mounts.txt").write_text(MOUNTS)
        stubs = {
            "sensors": f"cat {tmp}/sensors.txt",
            "findmnt": f"cat {tmp}/mounts.txt",
            "df": "printf 'Use%% Mounted\\n 10%% /\\n'",
            "ls": ls,
            "smartctl": "echo PASSED",
            "systemctl": "exit 0",
            "ss": "exit 0",
            "mountpoint": "exit 1",
        }
        for name, body in stubs.items():
            stub = tmp / name
            stub.write_text(f"#!{BASH}\n{body}\n")
            stub.chmod(0o755)
        script = tmp / "health-check.sh"
        script.write_text(text)
        out = subprocess.run(
            [BASH, str(script)], capture_output=True, text=True,
            env={**os.environ, "PATH": f"{tmp}:{os.environ['PATH']}"},
        )
    assert "audit complete" in out.stdout, out.stdout + out.stderr
    warned = [line.split("WARN ", 1)[1] for line in out.stdout.splitlines() if "] WARN " in line]
    # Memory is the build host's own, so it says nothing about the script.
    return [w for w in warned if w.startswith(("thermal", "mount"))]


class Thermal(unittest.TestCase):
    def test_cpu_at_its_design_limit_is_not_a_warning(self):
        self.assertEqual(run(cpu="96.6"), [])

    def test_cpu_past_its_limit_warns_and_names_the_chip(self):
        self.assertEqual(run(cpu="101.0"), [
            "thermal k10temp Tctl at 101.0°C",
            "thermal k10temp Tccd1 at 101.0°C",
            "thermal gigabyte_wmi temp3 at 101.0°C",
        ])

    def test_other_chips_keep_the_lower_limit(self):
        self.assertEqual(run(nvme="91.0"), ["thermal nvme Composite at 91.0°C"])


class Mounts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cases = {
            "slow network": '[ "$2" = /mnt/gdrive ] && exec sleep 7; exit 0',
            "slow disk": '[ "$2" = /mnt/disk ] && exec sleep 7; exit 0',
            "broken network": '[ "$2" = /mnt/gdrive ] && exit 2; exit 0',
        }
        with ThreadPoolExecutor() as pool:
            cls.warned = dict(zip(cases, pool.map(lambda ls: run(ls=ls), cases.values())))

    def test_slow_network_mount_is_not_a_warning(self):
        self.assertEqual(self.warned["slow network"], [])

    def test_slow_local_disk_warns(self):
        self.assertEqual(self.warned["slow disk"], ["mount /mnt/disk unreadable"])

    def test_broken_network_mount_warns(self):
        self.assertEqual(self.warned["broken network"], ["mount /mnt/gdrive unreadable"])


if __name__ == "__main__":
    unittest.main()
