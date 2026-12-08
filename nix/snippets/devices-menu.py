import json
import os
import subprocess
import sys
import time
from functools import cache
from pathlib import Path

GLYPHS = {
    "phone": "\U000F011C",
    "kindle": "\U000F05DA",
    "headset": "\U000F02CB",
    "gamepad": "\U000F02B4",
    "drive": "\U000F02CA",
    "vps": "\U000F048B",
}
BOLT = "\U000F140B"

LOW_BATTERY = 20
FULL_DRIVE = 90
KINDLE_BATTERY_TTL = 300

TAILNET = json.loads(Path(os.environ["DEVICES_TAILNET"]).read_text())
STATE = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "devices-menu"
HEADSET_PIN = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "waybar" / "bluetooth-device"
HEADSET_HOLD = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "waybar" / "bluetooth-hold"

GAMEPAD_MODELS = {
    "0000054C:000005C4": "DualShock 4",
    "0000054C:000009CC": "DualShock 4",
    "0000054C:00000CE6": "DualSense",
    "0000054C:00000DF2": "DualSense Edge",
}


def run(cmd, timeout=5):
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout if result.returncode == 0 else None


def launch(cmd):
    subprocess.Popen(cmd, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def notify(summary, body=""):
    launch(["notify-send", "-t", "3000", summary, body])


def tmux(*args):
    env = {key: value for key, value in os.environ.items() if key != "TMUX"}
    env.setdefault("TMUX_TMPDIR", os.environ.get("XDG_RUNTIME_DIR", "/tmp"))
    try:
        result = subprocess.run(["tmux", *args], capture_output=True, text=True, timeout=5, env=env)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout if result.returncode == 0 else None


def parent(pid):
    try:
        status = Path(f"/proc/{pid}/status").read_text()
    except OSError:
        return 0
    return next((int(line.split()[1]) for line in status.splitlines() if line.startswith("PPid:")), 0)


def focus_window_of(pid):
    out = run(["hyprctl", "clients", "-j"])
    windows = {client["pid"]: client["address"] for client in json.loads(out)} if out else {}
    while pid > 1:
        if pid in windows:
            run(["hyprctl", "dispatch", f'hl.dsp.focus({{ window = "address:{windows[pid]}" }})'])
            return True
        pid = parent(pid)
    return False


def terminal(name, cwd, cmd):
    clients = [line.split() for line in (tmux("list-clients", "-F", "#{client_activity} #{client_pid} #{client_session}") or "").splitlines()]
    clients = [client for client in clients if len(client) == 3]
    if clients:
        _, pid, session = max(clients, key=lambda client: int(client[0]))
    else:
        pid, session = None, next(iter((tmux("list-sessions", "-F", "#{session_name}") or "").split()), None)
    if session is None:
        if tmux("new-session", "-d", "-s", name, "-c", cwd, *cmd) is None:
            notify(f"Could not open {name}", "tmux is not reachable")
            return
        notify(f"Opened {name} in a new tmux session", f"no tmux session was running; attach with: tmux attach -t {name}")
        return
    if tmux("new-window", "-t", f"{session}:", "-n", name, "-c", cwd, *cmd) is None:
        notify(f"Could not open {name}", f"tmux refused a new window in session {session}")
        return
    if pid is None or not focus_window_of(int(pid)):
        notify(f"Opened {name} in tmux", f"window {name} in session {session}")


def action(ident, label, icon, launches=False):
    return {"id": ident, "label": label, "icon": icon, "launch": launches}


def device(ident, kind, icon, title, lines, battery=None, charging=False, warn=None, actions=(), held=False):
    return {
        "id": ident,
        "kind": kind,
        "icon": icon,
        "title": title,
        "lines": lines,
        "battery": battery,
        "charging": charging,
        "low": battery is not None and battery <= LOW_BATTERY and not charging,
        "warn": warn,
        "held": held,
        "actions": list(actions),
    }


def since(epoch):
    seconds = time.time() - epoch
    if seconds < 90:
        return "just now"
    if seconds < 5400:
        return f"{int(seconds // 60)} min ago"
    if seconds < 129600:
        return f"{int(seconds // 3600)} h ago"
    return f"{int(seconds // 86400)} d ago"


def size(count):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if count < 1000:
            return f"{count:.0f} {unit}"
        count /= 1000
    return f"{count:.0f} PB"


@cache
def tailnet_peers():
    out = run(["tailscale", "status", "--json"])
    return list((json.loads(out).get("Peer") or {}).values()) if out else []


def tailnet_peer(name):
    ip = TAILNET[name]["ip"]
    peer = next((p for p in tailnet_peers() if ip in p.get("TailscaleIPs", [])), None)
    return peer if peer and peer.get("Online") else None


def route(peer):
    return f"Tailnet · direct {peer['CurAddr']}" if peer.get("CurAddr") else f"Tailnet · relayed via {peer.get('Relay') or '?'}"


def phones(refresh):
    peer = tailnet_peer("phone")
    if peer is None:
        return []
    return [device("phone", "phone", "mobile", "Phone", [route(peer)])]


def kindle_battery(refresh):
    cache_file = STATE / "kindle-battery.json"
    try:
        cached = json.loads(cache_file.read_text())
    except (OSError, ValueError):
        cached = None
    if refresh and (cached is None or time.time() - cached["at"] > KINDLE_BATTERY_TTL):
        out = run(
            ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=4", "-o", "StrictHostKeyChecking=accept-new",
             f"root@{TAILNET['kindle']['ip']}",
             "lipc-get-prop com.lab126.powerd battLevel; lipc-get-prop com.lab126.powerd isCharging"],
            timeout=8,
        )
        values = (out or "").split()
        if len(values) == 2 and all(v.isdigit() for v in values):
            cached = {"at": time.time(), "level": int(values[0]), "charging": values[1] == "1"}
            STATE.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(cached))
    return cached


def kindles(refresh):
    peer = tailnet_peer("kindle")
    if peer is None:
        return []
    battery = kindle_battery(refresh)
    lines = [route(peer)]
    if battery:
        lines.append(f"Battery read {since(battery['at'])}")
    return [device(
        "kindle", "kindle", "auto_stories", "Kindle", lines,
        battery["level"] if battery else None, bool(battery and battery["charging"]),
        actions=[action("sync", "Sync now", "sync"), action("shell", "Shell", "terminal", True)],
    )]


def vpses(refresh):
    peer = tailnet_peer("vps")
    if peer is None:
        return []
    lines = [route(peer), f"Received {size(peer.get('RxBytes', 0))} · sent {size(peer.get('TxBytes', 0))}"]
    return [device("vps", "vps", "dns", "VPS", lines, actions=[action("ssh", "SSH", "terminal", True)])]


def bluez_objects():
    out = run(["busctl", "--json=short", "call", "org.bluez", "/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects"])
    if not out:
        return {}
    data = json.loads(out)["data"]
    return data[0] if data else {}


def prop(ifaces, iface, name):
    value = ifaces.get(iface, {}).get(name)
    return value["data"] if value else None


def headset_target(objects):
    try:
        pinned = HEADSET_PIN.read_text().strip().upper()
    except OSError:
        pinned = ""
    paired = [(path, ifaces) for path, ifaces in objects.items() if prop(ifaces, "org.bluez.Device1", "Paired")]
    for path, ifaces in paired:
        if pinned and prop(ifaces, "org.bluez.Device1", "Address") == pinned:
            return path, ifaces
    for path, ifaces in paired:
        if (prop(ifaces, "org.bluez.Device1", "Icon") or "").startswith("audio-"):
            return path, ifaces
    return None, None


def has_sink(address):
    node = "bluez_output." + address.replace(":", "_")
    sinks = run(["pactl", "list", "short", "sinks"]) or ""
    return any(len(fields) > 1 and fields[1].startswith(node) for fields in (line.split() for line in sinks.splitlines()))


def hold_active():
    return HEADSET_HOLD.exists()


def headsets(refresh):
    path, ifaces = headset_target(bluez_objects())
    held = hold_active()
    if ifaces is not None and prop(ifaces, "org.bluez.Device1", "Connected"):
        name = prop(ifaces, "org.bluez.Device1", "Alias") or "Headset"
        sink = has_sink(prop(ifaces, "org.bluez.Device1", "Address"))
        lines = ["Bluetooth · " + ("audio output up" if sink else "connected, no audio output")]
        warn = "Held off" if held else (None if sink else "No audio output")
        if held:
            lines.append("held off, disconnecting")
        return [device(
            f"headset:{path}", "headset", "headphones", name, lines,
            prop(ifaces, "org.bluez.Battery1", "Percentage"),
            warn=warn, held=held,
            actions=[
                action("hold", "Release (auto-connect)" if held else "Hold off (for macOS)", "link" if held else "link_off"),
                action("reconnect", "Reconnect", "refresh"),
                action("disconnect", "Disconnect", "bluetooth_disabled"),
                action("blueman", "Bluetooth", "open_in_new", True),
            ],
        )]
    if held:
        return [device(
            "headset:held", "headset", "headphones_off", "Headset held off",
            ["Held for macOS · auto-connect disabled"],
            warn="Held off", held=True,
            actions=[
                action("hold", "Release (auto-connect)", "link"),
                action("blueman", "Bluetooth", "open_in_new", True),
            ],
        )]
    return []


def uevent(path):
    try:
        return dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)
    except OSError:
        return {}


def gamepads(refresh):
    found = []
    supplies = sorted(Path("/sys/class/power_supply").glob("ps-controller-battery-*")) + sorted(Path("/sys/class/power_supply").glob("sony_controller_battery_*"))
    for supply in supplies:
        try:
            level = int((supply / "capacity").read_text())
            status = (supply / "status").read_text().strip()
        except (OSError, ValueError):
            continue
        hid = uevent(supply / "device" / "uevent")
        bus, _, model = hid.get("HID_ID", "").partition(":")
        mac = hid.get("HID_UNIQ", "").upper()
        bluetooth = bus == "0005"
        lines = ["Bluetooth" if bluetooth else "USB" if bus == "0003" else "Unknown link", f"Battery {status.lower()}"]
        actions = [action("disconnect", "Disconnect", "bluetooth_disabled")] if bluetooth and mac else []
        found.append(device(
            f"gamepad:{mac or supply.name}", "gamepad", "sports_esports",
            GAMEPAD_MODELS.get(model, "PlayStation controller"), lines,
            level, status == "Charging", actions=actions,
        ))
    return found


def fstab_mounts():
    try:
        return {fields[1] for fields in (line.split() for line in Path("/etc/fstab").read_text().splitlines()) if len(fields) > 1 and not fields[0].startswith("#")}
    except OSError:
        return set()


def mounted(node):
    for point in node.get("mountpoints") or []:
        if point:
            yield point, node
    for child in node.get("children") or []:
        yield from mounted(child)


def drives(refresh):
    out = run(["lsblk", "-J", "-b", "-o", "NAME,TRAN,RM,SIZE,MOUNTPOINTS,FSAVAIL,FSSIZE,FSUSE%,MODEL,LABEL"])
    fstab = fstab_mounts()
    found = []
    for disk in json.loads(out)["blockdevices"] if out else []:
        if disk.get("tran") != "usb" or not disk.get("size"):
            continue
        rows = list(mounted(disk))
        lines = [f"{point} · {size(node.get('fsavail') or 0)} free of {size(node.get('fssize') or 0)}" for point, node in rows] or ["Not mounted"]
        used = max((int((node.get("fsuse%") or "0%").rstrip("%")) for _, node in rows), default=0)
        actions = [action(f"open:{point}", "Open", "folder_open", True) for point, _ in rows[:1]]
        if not any(point in fstab for point, _ in rows):
            actions.append(action("eject", "Eject", "eject"))
        found.append(device(
            f"drive:{disk['name']}", "drive", "usb" if disk.get("rm") else "hard_drive",
            (disk.get("model") or disk["name"]).strip(), lines,
            warn="Almost full" if used >= FULL_DRIVE else None, actions=actions,
        ))
    return found


PROBES = {"phone": phones, "kindle": kindles, "headset": headsets, "gamepad": gamepads, "drive": drives, "vps": vpses}


def tile(kind):
    found = PROBES[kind](True)
    if not found:
        return {"text": "", "tooltip": "", "class": ""}
    glyph = GLYPHS[kind]
    if kind == "drive":
        text = f"{glyph} {len(found)}"
    else:
        parts = []
        for d in found:
            part = glyph
            if d["battery"] is not None:
                part += f" {d['battery']}%" + (f" {BOLT}" if d["charging"] else "")
            parts.append(part)
        text = "  ".join(parts)
    tooltip = "\n".join(f"{d['title']} · {d['lines'][0]}" for d in found)
    cls = "held" if any(d["held"] for d in found) else "warn" if any(d["warn"] for d in found) else "low" if any(d["low"] for d in found) else ""
    return {"text": text, "tooltip": tooltip, "class": cls}


def snapshot():
    return {"devices": [d for probe in PROBES.values() for d in probe(False)]}


def busctl_device(path, method):
    return run(["busctl", "call", "org.bluez", path, "org.bluez.Device1", method], timeout=20) is not None


def bluez_path(mac):
    return "/org/bluez/hci0/dev_" + mac.replace(":", "_")


def connected(path):
    out = run(["busctl", "--json=short", "get-property", "org.bluez", path, "org.bluez.Device1", "Connected"])
    return bool(out and json.loads(out)["data"])


def act(ident, verb):
    if ident == "kindle":
        if verb == "sync":
            run(["systemctl", "--user", "start", "--no-block", "kindle-sync.service"])
            notify("Kindle", "Sync started")
        elif verb == "shell":
            terminal("kindle", str(Path.home()), ["ssh", f"root@{TAILNET['kindle']['ip']}"])
    elif ident == "vps" and verb == "ssh":
        terminal("vps", str(Path.home()), ["ssh", "opc@mandragora-vps"])
    elif ident.startswith("headset:"):
        path = ident.split(":", 1)[1]
        if verb == "hold":
            if hold_active():
                HEADSET_HOLD.unlink(missing_ok=True)
                notify("Headset", "Hold released — auto-connect allowed again")
            else:
                HEADSET_HOLD.parent.mkdir(parents=True, exist_ok=True)
                HEADSET_HOLD.write_text("held")
                target, _ = headset_target(bluez_objects())
                if target:
                    busctl_device(target, "Disconnect")
                notify("Headset", "Held off — staying disconnected for macOS")
        elif verb == "disconnect":
            busctl_device(path, "Disconnect")
        elif verb == "reconnect":
            busctl_device(path, "Disconnect")
            for _ in range(20):
                if not connected(path):
                    break
                time.sleep(0.25)
            if not busctl_device(path, "Connect"):
                notify("Headset", "Reconnect failed")
        elif verb == "blueman":
            launch(["blueman-manager"])
    elif ident.startswith("gamepad:") and verb == "disconnect":
        busctl_device(bluez_path(ident.split(":", 1)[1]), "Disconnect")
    elif ident.startswith("drive:"):
        name = ident.split(":", 1)[1]
        if verb.startswith("open:"):
            point = verb.split(":", 1)[1]
            terminal("yazi", point, ["yazi", point])
        elif verb == "eject":
            eject(name)
    else:
        print(f"unknown action {verb} for {ident}", file=sys.stderr)
        sys.exit(2)


def eject(name):
    out = run(["lsblk", "-J", "-o", "NAME,MOUNTPOINTS", f"/dev/{name}"])
    disk = json.loads(out)["blockdevices"][0] if out else {"name": name}
    for _, node in mounted(disk):
        if run(["udisksctl", "unmount", "-b", f"/dev/{node['name']}"], timeout=30) is None:
            notify("Eject failed", f"/dev/{node['name']} is busy")
            return
    run(["udisksctl", "power-off", "-b", f"/dev/{name}"], timeout=30)
    notify("Safe to remove", f"/dev/{name}")


def main():
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == "waybar" and args[1] in PROBES:
        print(json.dumps(tile(args[1]), ensure_ascii=False))
    elif args == ["json"]:
        print(json.dumps(snapshot(), ensure_ascii=False))
    elif len(args) == 3 and args[0] == "act":
        act(args[1], args[2])
    else:
        print(f"usage: devices-menu waybar {{{'|'.join(PROBES)}}} | json | act ID ACTION", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
