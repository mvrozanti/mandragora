import fcntl
import json
import os
import plistlib
import subprocess
import sys
import tempfile
import time
from urllib.parse import unquote, urlparse

AEROSPACE = "/run/current-system/sw/bin/aerospace"
HOME = os.path.expanduser("~")
DOCK = os.path.join(HOME, "Library/Preferences/com.apple.dock.plist")
LOG = os.path.join(HOME, "Library/Logs/mandragora-macos-desktop.log")
LOCK = os.path.join(tempfile.gettempdir(), "mandragora-macos-desktop.lock")
CALLBACK_ENV = ("AEROSPACE_WINDOW_ID", "AEROSPACE_WORKSPACE")
FIELDS = ("window-id", "workspace", "app-bundle-id", "app-bundle-path")


def log(message):
    try:
        if os.path.getsize(LOG) > 1_000_000:
            os.replace(LOG, LOG + ".1")
    except OSError:
        pass
    with open(LOG, "a") as handle:
        handle.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")


def aero(*args):
    env = {k: v for k, v in os.environ.items() if k not in CALLBACK_ENV}
    result = subprocess.run([AEROSPACE, *args], capture_output=True, text=True, env=env)
    if result.returncode != 0:
        log(f"aerospace {' '.join(args)} -> {result.returncode} {result.stderr.strip()}")
    return result


def windows():
    format_ = " ".join("%{" + field + "}" for field in FIELDS)
    out = aero("list-windows", "--all", "--json", "--format", format_).stdout
    try:
        found = json.loads(out or "[]")
    except json.JSONDecodeError:
        log(f"unreadable window list: {out!r}")
        return []
    return [{field: str(item.get(field, "")) for field in FIELDS} for item in found]


def dock_apps():
    try:
        with open(DOCK, "rb") as handle:
            data = plistlib.load(handle)
    except (OSError, plistlib.InvalidFileException) as error:
        log(f"dock unreadable: {error}")
        return []
    apps = []
    for item in data.get("persistent-apps", []):
        tile = item.get("tile-data", {})
        url = tile.get("file-data", {}).get("_CFURLString")
        if url:
            apps.append((tile.get("bundle-identifier", ""), unquote(urlparse(url).path).rstrip("/")))
    return apps


def dock_index(window, apps):
    for n, (bundle, path) in enumerate(apps, 1):
        if (bundle and bundle == window["app-bundle-id"]) or (path and path == window["app-bundle-path"]):
            return n
    return None


def truthy(value):
    return value in (True, 1, "1", "YES", "true")


def is_regular(path):
    try:
        with open(os.path.join(path, "Contents/Info.plist"), "rb") as handle:
            info = plistlib.load(handle)
    except (OSError, ValueError, plistlib.InvalidFileException):
        return False
    return not truthy(info.get("LSUIElement")) and not truthy(info.get("LSBackgroundOnly"))


def first_free(after, others):
    used = {window["workspace"] for window in others}
    n = after + 1
    while str(n) in used:
        n += 1
    return str(n)


def target(me, others, apps):
    index = dock_index(me, apps)
    if index:
        return str(index)
    if not is_regular(me["app-bundle-path"]):
        return None
    for other in others:
        home = other["workspace"]
        if other["app-bundle-id"] == me["app-bundle-id"] and home.isdigit() and int(home) > len(apps):
            return home
    return first_free(len(apps), others)


def show(workspace):
    mouse = aero("list-monitors", "--mouse", "--format", "%{monitor-id}").stdout.strip()
    if mouse:
        aero("focus-monitor", mouse)
    if aero("summon-workspace", workspace).returncode != 0:
        aero("workspace", workspace)


def focused_window():
    return aero("list-windows", "--focused", "--format", "%{window-id}").stdout.strip()


def place(startup):
    wid = os.environ.get("AEROSPACE_WINDOW_ID", "")
    if not wid.isdigit():
        log(f"place without a window id: {wid!r}")
        return
    apps, everything = dock_apps(), windows()
    me = next((window for window in everything if window["window-id"] == wid), None)
    if me is None:
        log(f"window {wid} is not in the window list")
        return
    others = [window for window in everything if window is not me]
    workspace = target(me, others, apps)
    first = not any(other["app-bundle-id"] == me["app-bundle-id"] for other in others)
    follow = not startup and workspace is not None and (first or focused_window() == wid)
    log(f"window {wid} {me['app-bundle-id']} on {me['workspace']} -> {workspace} startup={startup} follow={follow}")
    if workspace is None:
        return
    if workspace != me["workspace"]:
        aero("move-node-to-workspace", "--window-id", wid, workspace)
    if follow:
        show(workspace)
        aero("focus", "--window-id", wid)


def go(workspace):
    apps, everything = dock_apps(), windows()
    show(workspace)
    if any(window["workspace"] == workspace for window in everything):
        return
    n = int(workspace)
    if n <= len(apps):
        log(f"desktop {workspace} is empty, opening {apps[n - 1][1]}")
        subprocess.run(["/usr/bin/open", apps[n - 1][1]])


def main():
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    args = sys.argv[1:]
    with open(LOCK, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            if args[:1] == ["place"]:
                place("--startup" in args)
            elif len(args) == 2 and args[0] == "go" and args[1].isdigit():
                go(args[1])
            else:
                log(f"unknown arguments: {args}")
        except Exception as error:
            log(f"error: {error!r}")
            raise


main()
