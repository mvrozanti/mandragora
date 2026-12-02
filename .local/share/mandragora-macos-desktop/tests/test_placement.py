import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = Path(__file__).resolve().parents[4]
SCRIPT = REPO / ".local/bin/mandragora-macos-desktop.py"
FAKE = HERE / "fake_aerospace.py"
PY = sys.executable

FIREFOX = ("org.mozilla.firefox", "Firefox.app")
OBSIDIAN = ("md.obsidian", "Obsidian.app")
KITTY = ("net.kovidgoyal.kitty", "kitty.app")
TEAMS = ("com.microsoft.teams", "Teams.app")
MENU = ("com.example.menu", "Menu.app")


def write_app(root, bundle, name, background=False):
    info = {"CFBundleIdentifier": bundle}
    if background:
        info["LSUIElement"] = True
    path = root / "Applications" / name
    (path / "Contents").mkdir(parents=True, exist_ok=True)
    with open(path / "Contents" / "Info.plist", "wb") as handle:
        plistlib.dump(info, handle)
    return str(path)


def write_dock(root, apps):
    persistent = []
    for bundle, name in apps:
        persistent.append({
            "tile-data": {
                "bundle-identifier": bundle,
                "file-data": {"_CFURLString": f"file://{root}/Applications/{name}/", "_CFURLStringType": 0},
            }
        })
    prefs = root / "Library/Preferences"
    prefs.mkdir(parents=True, exist_ok=True)
    with open(prefs / "com.apple.dock.plist", "wb") as handle:
        plistlib.dump({"persistent-apps": persistent}, handle)


def base_state():
    return {
        "windows": {},
        "focused_window": None,
        "monitors": [
            {"id": "1", "name": "Built-in Retina Display", "is_main": False},
            {"id": "2", "name": "LG UltraFine", "is_main": True},
        ],
        "monitor_workspaces": {"1": "1", "2": "2"},
        "focused_monitor": "2",
        "mouse_monitor": "2",
        "calls": [],
    }


def add_window(state, wid, workspace, bundle, path):
    state["windows"][wid] = {
        "window-id": wid,
        "workspace": workspace,
        "app-bundle-id": bundle,
        "app-bundle-path": path,
    }


def run(scratch, state, args, window_id=None):
    env = {
        "HOME": str(scratch),
        "MANDRAORA_AEROSPACE": str(FAKE),
        "MANDRAORA_OPEN": str(scratch / "open-recorder.sh"),
        "FAKE_STATE": str(scratch / "state.json"),
        "PATH": os.environ.get("PATH", ""),
    }
    if window_id:
        env["AEROSPACE_WINDOW_ID"] = window_id
    with open(scratch / "state.json", "w") as handle:
        json.dump(state, handle)
    result = subprocess.run([PY, "-I", str(SCRIPT), *args], env=env, capture_output=True, text=True)
    assert result.returncode == 0, f"script failed: {result.stderr}"
    with open(scratch / "state.json") as handle:
        return json.load(handle)


def open_calls(scratch):
    logfile = scratch / "open.log"
    if not logfile.exists():
        return []
    return logfile.read_text().splitlines()


def setup():
    scratch = Path(tempfile.mkdtemp(prefix="macos-desk-test-"))
    (scratch / "Applications").mkdir(parents=True, exist_ok=True)
    for bundle, name in (FIREFOX, OBSIDIAN, KITTY, TEAMS, MENU):
        write_app(scratch, bundle, name, background=(name == "Menu.app"))
    write_dock(scratch, [("com.apple.finder", "Finder.app"), FIREFOX, OBSIDIAN, KITTY])
    with open(scratch / "open-recorder.sh", "w") as handle:
        handle.write("#!/bin/sh\nprintf '%s\\n' \"$@\" >> \"$(dirname \"$0\")/open.log\"\n")
    (scratch / "open-recorder.sh").chmod(0o755)
    return scratch


def test_dock_app_gets_its_desktop_and_maximizes():
    scratch = setup()
    state = base_state()
    add_window(state, "101", "3", FIREFOX[0], str(scratch / "Applications/Firefox.app"))
    state = run(scratch, state, ["place"], window_id="101")
    assert state["windows"]["101"]["workspace"] == "1", state["windows"]["101"]
    assert state["windows"]["101"].get("fullscreen") is True, state["windows"]["101"]
    shutil.rmtree(scratch)


def test_non_dock_stays_on_current_desktop_and_maximizes():
    scratch = setup()
    state = base_state()
    add_window(state, "201", "1", TEAMS[0], str(scratch / "Applications/Teams.app"))
    state = run(scratch, state, ["place"], window_id="201")
    assert state["windows"]["201"]["workspace"] == "1", state["windows"]["201"]
    assert state["windows"]["201"].get("fullscreen") is True, state["windows"]["201"]
    shutil.rmtree(scratch)


def test_second_window_not_maximized():
    scratch = setup()
    state = base_state()
    add_window(state, "101", "1", FIREFOX[0], str(scratch / "Applications/Firefox.app"))
    add_window(state, "102", "1", FIREFOX[0], str(scratch / "Applications/Firefox.app"))
    state = run(scratch, state, ["place"], window_id="102")
    assert state["windows"]["102"]["workspace"] == "1", state["windows"]["102"]
    assert state["windows"]["102"].get("fullscreen") is not True, state["windows"]["102"]
    shutil.rmtree(scratch)


def test_background_app_untouched():
    scratch = setup()
    state = base_state()
    add_window(state, "301", "1", MENU[0], str(scratch / "Applications/Menu.app"))
    state = run(scratch, state, ["place"], window_id="301")
    assert state["windows"]["301"]["workspace"] == "1", state["windows"]["301"]
    assert state["windows"]["301"].get("fullscreen") is not True, state["windows"]["301"]
    shutil.rmtree(scratch)


def test_go_focuses_open_app():
    scratch = setup()
    state = base_state()
    add_window(state, "101", "1", FIREFOX[0], str(scratch / "Applications/Firefox.app"))
    state = run(scratch, state, ["go", "1"])
    assert state["focused_window"] == "101", state["focused_window"]
    shutil.rmtree(scratch)


def test_go_opens_closed_app():
    scratch = setup()
    state = base_state()
    state = run(scratch, state, ["go", "1"])
    calls = open_calls(scratch)
    assert any("Firefox.app" in call for call in calls), calls
    shutil.rmtree(scratch)


def test_go_follows_cursor_monitor():
    scratch = setup()
    state = base_state()
    state["mouse_monitor"] = "1"
    add_window(state, "101", "1", FIREFOX[0], str(scratch / "Applications/Firefox.app"))
    state = run(scratch, state, ["go", "1"])
    assert state["focused_monitor"] == "1", state["focused_monitor"]
    shutil.rmtree(scratch)


def test_sort_all_moves_dock_apps_only():
    scratch = setup()
    state = base_state()
    add_window(state, "101", "1", FIREFOX[0], str(scratch / "Applications/Firefox.app"))
    add_window(state, "201", "1", OBSIDIAN[0], str(scratch / "Applications/Obsidian.app"))
    add_window(state, "401", "1", "com.example.a", str(scratch / "Applications/Teams.app"))
    state = run(scratch, state, ["sort-all"])
    assert state["windows"]["101"]["workspace"] == "1", state["windows"]["101"]
    assert state["windows"]["201"]["workspace"] == "2", state["windows"]["201"]
    assert state["windows"]["401"]["workspace"] == "1", state["windows"]["401"]
    shutil.rmtree(scratch)


def main():
    tests = [f for name, f in sorted(globals().items()) if name.startswith("test_") and callable(f)]
    for test in tests:
        test()
        print(f"ok {test.__name__}")
    print(f"{len(tests)} tests passed")


if __name__ == "__main__":
    main()
