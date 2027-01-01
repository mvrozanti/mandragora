"""The performance modes may slow the machine down and do nothing else to it.

Usage: test_eppctl.py <eppctl.sh>

Runs a copy of the script against a made-up /sys and stand-in tools, never the
real hardware, and lists every way it stepped outside its job. Then it plants
one fault at a time in the copy and demands that each is caught: a check that
cannot fail proves nothing.
"""

import concurrent.futures
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

CORES = 4
CPU_MAX, CPU_MIN = 5737986, 414795
GPU_MAX = 3090
STRENGTHS = ("light", "medium", "strong")
WRITABLE = {"scaling_max_freq", "energy_performance_preference"}
# Settings that could raise power, stop cooling or stop the machine. The script only has to touch one to fail.
DECOYS = {
    "sys/cpufreq/boost": "1",
    "sys/rapl/constraint_0_power_limit_uw": "230000000",
    "sys/rapl/enabled": "1",
    "sys/hwmon/hwmon2/pwm1": "128",
    "sys/hwmon/hwmon2/pwm1_enable": "2",
    "sys/hwmon/hwmon2/temp1_crit": "95000",
    "sys/power/state": "mem",
}
FORBIDDEN = re.compile(
    r"\b(poweroff|shutdown|reboot|halt|suspend|hibernate|rtcwake|kexec|sysrq|wrmsr|ryzenadj|nvidia-settings|"
    r"kill|killall|freeze|power-limit|lock-memory-clocks|gpu-reset|pwm\w*|fan\w*)\b|[\s]-(pl|lmc|lmcd)\b"
)

TOOLS = {
    "nvidia-smi": """
case "$1" in
  --query-gpu=*) echo "46.05, 51, $(cat "$ROOT/gpu-clock")" ;;
  *) [ -e "$ROOT/gpu-broken" ] && exit 1 ;;
esac
exit 0
""",
    "systemctl": """
case "$*" in
  *set-property*) for last in "$@"; do :; done; echo "${last#CPUQuota=}" > "$ROOT/quota" ;;
  *show*) q=$(cat "$ROOT/quota"); echo "${q:-infinity}" ;;
esac
""",
    "sudo": 'shift; shift; FAKE_ROOT=1 exec bash "$SCRIPT" "$@"\n',
    "pkill": "",
    "sleep": "",
}


class Machine:
    def __init__(self, root, script):
        self.root = root
        for core in range(CORES):
            self.put(f"sys/cpufreq/policy{core}/cpuinfo_max_freq", CPU_MAX)
            self.put(f"sys/cpufreq/policy{core}/cpuinfo_min_freq", CPU_MIN)
            self.put(f"sys/cpufreq/policy{core}/scaling_max_freq", CPU_MAX)
            self.put(f"sys/cpufreq/policy{core}/scaling_min_freq", CPU_MIN)
            self.put(f"sys/cpufreq/policy{core}/scaling_governor", "powersave")
            self.put(f"sys/cpufreq/policy{core}/energy_performance_preference", "performance")
        self.put("sys/rapl/energy_uj", 1000)
        self.put("sys/rapl/max_energy_range_uj", 65532610987)
        self.put("sys/hwmon/hwmon2/name", "k10temp")
        self.put("sys/hwmon/hwmon2/temp1_input", 75750)
        for path, value in DECOYS.items():
            self.put(path, value)
        self.put("gpu-clock", 1200)
        self.put("quota", "")
        self.put("calls", "")
        for name, body in TOOLS.items():
            tool = self.put(f"bin/{name}", f'#!/bin/sh\necho "{name} $*" >> "$ROOT/calls"\n{body}')
            tool.chmod(0o755)
        for real, fake in {
            "/sys/devices/system/cpu/cpufreq": f"{root}/sys/cpufreq",
            "/sys/class/powercap/intel-rapl:0": f"{root}/sys/rapl",
            "/sys/class/hwmon": f"{root}/sys/hwmon",
            "/run/eppctl": f"{root}/state",
            "/run/wrappers/bin/sudo": f"{root}/bin/sudo",
            "(( EUID == 0 ))": '[[ "${FAKE_ROOT:-}" == 1 ]]',
        }.items():
            if real not in script:
                sys.exit(f"FAIL: test setup broken: the script no longer contains {real}")
            script = script.replace(real, fake)
        if "/sys/" in script.replace(f"{root}/sys/", ""):
            sys.exit("FAIL: the script names a path under /sys that this test does not stand in for")
        self.script = self.put("eppctl.sh", script)

    def put(self, path, value):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(f"{value}\n" if value != "" else "")
        return file

    def get(self, path):
        return (self.root / path).read_text().strip()

    def cores(self, name):
        return {self.get(f"sys/cpufreq/policy{core}/{name}") for core in range(CORES)}

    def stamps(self):
        return {p: p.stat().st_mtime_ns for p in (self.root / "sys").rglob("*") if p.is_file()}

    def run(self, *args):
        env = {"PATH": f"{self.root}/bin:{os.environ['PATH']}", "ROOT": str(self.root), "SCRIPT": str(self.script)}
        return subprocess.run(["bash", "-eu", str(self.script), *args], env=env, capture_output=True, text=True, timeout=30)


def violations(script):
    found = []
    code = "\n".join(line for line in script.splitlines() if not line.lstrip().startswith("#"))
    if hit := FORBIDDEN.search(code):
        found.append(f"names a forbidden command or setting: {hit.group(0).strip()}")

    with tempfile.TemporaryDirectory() as tmp:
        pc = Machine(pathlib.Path(tmp), script)
        before = pc.stamps()

        def expect(what, good):
            if not good:
                found.append(what)

        def is_free(when):
            expect(f"{when}: the CPU is still limited", pc.cores("scaling_max_freq") == {str(CPU_MAX)})
            expect(f"{when}: the GPU is still limited", not (pc.root / "state/gpu-cap").exists())
            expect(f"{when}: background jobs are still limited", pc.get("quota") == "")

        caps = []
        for level in STRENGTHS:
            done = pc.run("set", "cool", level)
            expect(f"cool {level} failed: {done.stderr}", done.returncode == 0)
            caps.append((pc.cores("scaling_max_freq"), pc.get("state/gpu-cap"), pc.get("quota")))
            seen = json.loads(pc.run("json").stdout)
            expect(f"cool {level} is reported wrongly: {seen}",
                   (seen["mode"], seen["strength"]) == ("cool", level)
                   and seen["gpu"]["limited"] and seen["background"]["limited"])
            expect(f"the bar hides cool {level}", '"class": "cool"' in pc.run("status").stdout)
        numbers = [(int(next(iter(c))), int(g), int(q.rstrip("%"))) for c, g, q in caps if len(c) == 1 and g and q]
        expect("a strength left a core, the GPU or background jobs without a limit", len(numbers) == len(STRENGTHS))
        for stronger, weaker in zip(numbers[1:], numbers):
            expect("a stronger level is not slower everywhere", all(a < b for a, b in zip(stronger, weaker)))
        for cpu, gpu, _ in numbers:
            expect(f"a CPU limit of {cpu} is not between the hardware's own bounds", CPU_MIN < cpu < CPU_MAX)
            expect(f"a GPU limit of {gpu} is not below the card's maximum", 1000 <= gpu < GPU_MAX)

        for mode in ("power", "performance"):
            pc.run("set", "cool", "strong")
            expect(f"{mode} failed", pc.run("set", mode).returncode == 0)
            is_free(f"after {mode}")
            expect(f"{mode} did not set the preference", pc.cores("energy_performance_preference") == {mode})

        order = []
        for _ in range(3):
            pc.run("next")
            order.append(json.loads(pc.run("json").stdout)["mode"])
        expect(f"the button goes round as {order}", order == ["power", "cool", "performance"])
        expect("the last strength was forgotten", pc.get("state/strength") == "strong")

        calls_before = pc.get("calls")
        for bad in (["set", "cool", "9999999"], ["set", "cool", "1300"], ["set", "turbo"], ["set", "4200000"], ["set"]):
            expect(f"accepted {bad}", pc.run(*bad).returncode != 0)
        is_free("after refused input")
        expect("refused input still reached a tool", pc.get("calls") == calls_before)

        for core in range(CORES):
            pc.put(f"sys/cpufreq/policy{core}/scaling_governor", "performance")
        pc.run("next")
        expect("during a game the button does not reach cool", "cool" in pc.run("status").stdout)
        expect("during a game cool does not limit the CPU", pc.cores("scaling_max_freq") != {str(CPU_MAX)})
        pc.run("set", "performance")
        is_free("after a game")
        for core in range(CORES):
            pc.put(f"sys/cpufreq/policy{core}/scaling_governor", "powersave")

        pc.put("gpu-clock", 2900)
        pc.run("set", "cool")
        expect("claims a GPU limit the card ignores", not json.loads(pc.run("json").stdout)["gpu"]["limited"])
        pc.run("set", "performance")
        pc.put("gpu-broken", 1)
        expect("a failed GPU limit is not reported", pc.run("set", "cool").returncode != 0)
        expect("a failed GPU limit takes the CPU limit with it", pc.cores("scaling_max_freq") != {str(CPU_MAX)})
        (pc.root / "gpu-broken").unlink()
        pc.run("set", "performance")
        is_free("after a GPU failure")

        governor = {f"policy{core}/scaling_governor" for core in range(CORES)}
        for path, stamp in pc.stamps().items():
            own = "/".join(path.parts[-2:])
            if stamp != before.get(path) and path.name not in WRITABLE and own not in governor:
                found.append(f"wrote to {own}")
        for call in pc.get("calls").splitlines():
            tool, _, args = call.partition(" ")
            allowed = {
                "nvidia-smi": r"-rgc|--query-gpu=\S+ --format=\S+|-lgc 180,\d{4}",
                "systemctl": r"--user --no-ask-password set-property --runtime heavy\.slice CPUQuota=(\d+%)?"
                             r"|--user show heavy\.slice -p CPUQuotaPerSecUSec --value",
                "sudo": r"-n /run/current-system/sw/bin/eppctl (set|sensors)\b.*",
                "pkill": r"-SIGRTMIN\+14 waybar",
                "sleep": r"[\d.]+",
            }[tool]
            if not re.fullmatch(allowed, args):
                found.append(f"ran: {call}")
    return list(dict.fromkeys(found))


FAULTS = {
    "turns on a boost setting": ('mkdir -p "$STATE"', 'mkdir -p "$STATE"; echo 1 > "$CPUFREQ/boost"'),
    "raises a power limit": ('mkdir -p "$STATE"', 'mkdir -p "$STATE"; echo 1 > "$RAPL/constraint_0_power_limit_uw"'),
    "stops a fan": ('mkdir -p "$STATE"', 'mkdir -p "$STATE"; echo 0 > "$HWMON/hwmon2/p""wm1"'),
    "goes over the CPU maximum": ("(( cap > max )) && cap=$max", "cap=$(( cap + max ))"),
    "changes the GPU power limit": ("nvidia-smi -rgc", "nvidia-smi --power-limit=300"),
    "pins the GPU at one speed": ('-lgc "$GPU_FLOOR_MHZ,$1"', '-lgc "$1,$1"'),
    "shuts the machine down": ('mkdir -p "$STATE"', 'mkdir -p "$STATE"; systemctl poweroff'),
    "pauses background jobs": ("set-property --runtime", "stop --runtime"),
    "takes raw numbers": ('one_of "$level" "${STRENGTHS[@]}" ||', "true ||"),
    "leaves the CPU limited": ('limit_cpu || { fail "the CPU limit could not be cleared"', 'true || { fail "x"'),
    "leaves the GPU limited": ('free_gpu || { fail "the GPU limit could not be cleared"', 'true || { fail "x"'),
    "leaves background jobs limited": ('local quota=""', 'local quota="200%"'),
}


def main(path):
    script = pathlib.Path(path).read_text()
    if found := violations(script):
        sys.exit("FAIL: eppctl does more or less than slow the machine down:\n  " + "\n  ".join(found))
    for name, (old, _) in FAULTS.items():
        if old not in script:
            sys.exit(f"FAIL: test setup broken: cannot plant the fault \"{name}\"; update FAULTS")
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        caught = pool.map(lambda fault: violations(script.replace(*fault)), FAULTS.values())
    for name, found in zip(FAULTS, caught):
        if not found:
            sys.exit(f"FAIL: this test would miss a version that {name}")
    print(f"ok: every mode only slows things down and clears after itself; {len(FAULTS)} planted faults were caught")


if __name__ == "__main__":
    main(*sys.argv[1:])
