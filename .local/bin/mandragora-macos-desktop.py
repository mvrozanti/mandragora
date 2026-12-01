import fcntl
import json
import os
import plistlib
import subprocess
import sys
import tempfile
import time
from urllib.parse import unquote, urlparse

AEROSPACE = os.environ.get("MANDRAORA_AEROSPACE", "/run/current-system/sw/bin/aerospace")
OPEN = os.environ.get("MANDRAORA_OPEN", "/usr/bin/open")
HOME = os.path.expanduser("~")
DOCK = os.path.join(HOME, "Library/Preferences/com.apple.dock.plist")
LOG = os.path.join(HOME, "Library/Logs/mandragora-macos-desktop.log")
LOCK = os.path.join(tempfile.gettempdir(), "mandragora-macos-desktop.lock")
CALLBACK_ENV = ("AEROSPACE_WINDOW_ID", "AEROSPACE_WORKSPACE")
FIELDS = ("window-id", "workspace", "app-bundle-id", "app-bundle-path")
FINDER = "com.apple.finder"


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
        bundle = tile.get("bundle-identifier", "")
        if bundle == FINDER:
            continue
        url = tile.get("file-data", {}).get("_CFURLString")
        if not url:
            continue
        path = unquote(urlparse(url).path).rstrip("/")
        if path.endswith("/Finder.app"):
            continue
        apps.append((bundle, path))
    return apps


def dock_index(window, apps):
    for n, (bundle, path) in enumerate(apps, 1):
        if (bundle and bundle == window["app-bundle-id"]) or (path and path == window["app-bundle-path"]):
            return n
    return None


def truthy(value):
    return value in (True, 1, "1", "YES", "true")


def is_background(path):
    try:
        with open(os.path.join(path, "Contents/Info.plist"), "rb") as handle:
            info = plistlib.load(handle)
    except (OSError, ValueError, plistlib.InvalidFileException):
        return False
    return truthy(info.get("LSUIElement")) or truthy(info.get("LSBackgroundOnly"))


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
    if is_background(me["app-bundle-path"]):
        return None
    for other in others:
        home = other["workspace"]
        if other["app-bundle-id"] == me["app-bundle-id"] and home.isdigit() and int(home) > len(apps):
            return home
    return first_free(len(apps), others)


def monitor_under_cursor():
    for flag in ("--mouse", "--focused"):
        out = aero("list-monitors", flag, "--format", "%{monitor-id}").stdout.strip()
        if out.isdigit():
            return out
    return ""


def show(workspace):
    monitor = monitor_under_cursor()
    if monitor:
        aero("focus-monitor", monitor)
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
    n = int(workspace)
    bundle = path = None
    if n <= len(apps):
        bundle, path = apps[n - 1]
    app_windows = [
        window for window in everything
        if bundle and (window["app-bundle-id"] == bundle or window["app-bundle-path"] == path)
    ]
    if app_windows:
        window = app_windows[0]
        show(window["workspace"])
        aero("focus", "--window-id", window["window-id"])
        return
    show(workspace)
    if path:
        log(f"desktop {workspace} is empty, opening {path}")
        subprocess.run([OPEN, path])


def sort_pass():
    apps = dock_apps()
    while True:
        everything = windows()
        moved = False
        for window in everything:
            others = [other for other in everything if other is not window]
            workspace = target(window, others, apps)
            if workspace is None or workspace == window["workspace"]:
                continue
            aero("move-node-to-workspace", "--window-id", window["window-id"], workspace)
            log(f"sort {window['window-id']} {window['app-bundle-id']} -> {workspace}")
            moved = True
            break
        if not moved:
            break


def sort_all(retry):
    delays = (0, 5, 12, 25) if retry else (0,)
    for delay in delays:
        if delay:
            time.sleep(delay)
        run_locked(sort_pass)


def diagnose():
    apps = dock_apps()
    lines = [f"dock apps ({len(apps)}):"]
    for n, (bundle, path) in enumerate(apps, 1):
        lines.append(f"  {n} {bundle} {path}")
    for flag in ("--mouse", "--focused"):
        out = aero("list-monitors", flag, "--format", "%{monitor-id} %{monitor-name}").stdout.strip()
        lines.append(f"monitor {flag}: {out}")
    everything = windows()
    lines.append(f"windows ({len(everything)}):")
    for window in everything:
        others = [other for other in everything if other is not window]
        lines.append(f"  {window['window-id']} {window['app-bundle-id']} {window['app-bundle-path']} on {window['workspace']} -> {target(window, others, apps)}")
    text = "\n".join(lines)
    log(text)
    print(text)


def run_locked(fn):
    with open(LOCK, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        fn()


def dispatch(args):
    if args[:1] == ["place"]:
        run_locked(lambda: place("--startup" in args))
    elif args[:1] == ["sort-all"]:
        sort_all("--retry" in args)
    elif args[:1] == ["diagnose"]:
        diagnose()
    elif len(args) == 2 and args[0] == "go" and args[1].isdigit():
        run_locked(lambda: go(args[1]))
    else:
        log(f"unknown arguments: {args}")


def main():
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    try:
        dispatch(sys.argv[1:])
    except Exception as error:
        log(f"error: {error!r}")
        raise


main()
