"""Off-screen regression test for padmode.

Fake pad, touchpad and "Steam" pad are uinput devices with vendor ids the
live daemon ignores; the daemon under test grabs its fake pad and this test
grabs the daemon's outputs, and every desktop command is a logging stand-in,
so nothing reaches the compositor, the live daemon or a running game.
"""

import argparse
import os
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time

import evdev
from evdev import AbsInfo, UInput, ecodes as e

PREFIX = "padmode-test"
PAD_KEYS = [
    e.BTN_SOUTH, e.BTN_EAST, e.BTN_NORTH, e.BTN_WEST, e.BTN_TL, e.BTN_TR,
    e.BTN_TL2, e.BTN_TR2, e.BTN_SELECT, e.BTN_START, e.BTN_MODE,
    e.BTN_THUMBL, e.BTN_THUMBR,
]
STICK = AbsInfo(128, 0, 255, 0, 0, 0)
HATI = AbsInfo(0, -1, 1, 0, 0, 0)

SHIMS = {
    "hyprctl": """#!/bin/sh
echo "hyprctl $*" >> "$SHIM_LOG"
case "$1" in
  activewindow) echo '{"address":"0xccc","class":"'"$(cat "$SHIM_DIR/active" 2>/dev/null || echo kitty)"'"}' ;;
  clients)
    game=''
    [ -e "$SHIM_DIR/game" ] && game='{"address":"0xbbb","class":"steam_app_1","title":"Game","focusHistoryID":0,"mapped":true},'
    echo "[$game"'{"address":"0xaaa","class":"firefox","title":"YouTube","focusHistoryID":1,"mapped":true},{"address":"0xccc","class":"kitty","title":"","focusHistoryID":2,"mapped":true}]' ;;
esac
""",
    "rofi": """#!/bin/sh
cat > /dev/null
echo "rofi $*" >> "$SHIM_LOG"
sleep "$(cat "$SHIM_DIR/rofi-wait" 2>/dev/null || echo 0.3)"
cat "$SHIM_DIR/rofi-pick"
""",
    "wvkbd-mobintl": """#!/bin/sh
echo "wvkbd $*" >> "$SHIM_LOG"
trap 'echo wvkbd-hide >> "$SHIM_LOG"' USR1
trap 'echo wvkbd-show >> "$SHIM_LOG"' USR2
while :; do sleep 0.1; done
""",
}
LOGGING = ["playerctl", "wpctl", "notify-send", "pkill"]

results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""), flush=True)


def drain(dev, secs):
    out, end = [], time.monotonic() + secs
    while True:
        left = end - time.monotonic()
        if left <= 0:
            return out
        if select.select([dev.fd], [], [], left)[0]:
            try:
                out += [(ev.type, ev.code, ev.value) for ev in dev.read() if ev.type != e.EV_SYN]
            except BlockingIOError:
                pass


def find(name, secs=5):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        for path in evdev.list_devices():
            try:
                d = evdev.InputDevice(path)
            except OSError:
                continue
            if d.name == name:
                return d
            d.close()
        time.sleep(0.1)
    raise SystemExit(f"device {name!r} never appeared")


def press(ui, code, hold=0.08, gap=0.08):
    ui.write(e.EV_KEY, code, 1)
    ui.syn()
    time.sleep(hold)
    ui.write(e.EV_KEY, code, 0)
    ui.syn()
    time.sleep(gap)


def axis(ui, code, value):
    ui.write(e.EV_ABS, code, value)
    ui.syn()


def keys(events, dev_type=e.EV_KEY):
    return [(c, v) for t, c, v in events if t == dev_type]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--daemon", default="padmode")
    args = ap.parse_args()

    shim = tempfile.mkdtemp(prefix="padmode-selftest-")
    log = os.path.join(shim, "log")
    for name, body in SHIMS.items():
        with open(os.path.join(shim, name), "w") as f:
            f.write(body)
    for name in LOGGING:
        with open(os.path.join(shim, name), "w") as f:
            f.write(f'#!/bin/sh\necho "{name} $*" >> "$SHIM_LOG"\n')
    for name in os.listdir(shim):
        os.chmod(os.path.join(shim, name), 0o755)
    with open(os.path.join(shim, "rofi-pick"), "w") as f:
        f.write("1\n")
    game_file = os.path.join(shim, "game")
    open(game_file, "w").close()

    def shim_log():
        try:
            with open(log) as f:
                return f.read()
        except OSError:
            return ""

    pad = UInput({e.EV_KEY: PAD_KEYS, e.EV_ABS: [
        (e.ABS_X, STICK), (e.ABS_Y, STICK), (e.ABS_Z, AbsInfo(0, 0, 255, 0, 0, 0)),
        (e.ABS_RX, STICK), (e.ABS_RY, STICK), (e.ABS_RZ, AbsInfo(0, 0, 255, 0, 0, 0)),
        (e.ABS_HAT0X, HATI), (e.ABS_HAT0Y, HATI),
    ]}, name=f"{PREFIX} pad", vendor=0x7065, product=1)
    touch = UInput({e.EV_KEY: [e.BTN_LEFT]}, name=f"{PREFIX} touchpad", vendor=0x7065, product=2)

    def steam_pad():
        return UInput({e.EV_KEY: PAD_KEYS, e.EV_ABS: [
            (e.ABS_X, AbsInfo(0, -32768, 32767, 16, 128, 0)), (e.ABS_Y, AbsInfo(0, -32768, 32767, 16, 128, 0)),
            (e.ABS_Z, AbsInfo(0, 0, 255, 0, 0, 0)), (e.ABS_HAT0X, HATI),
        ]}, name=f"{PREFIX} steam", vendor=0x7066, product=1)

    steam = steam_pad()
    time.sleep(0.5)

    env = dict(os.environ, PATH=f"{shim}:{os.environ['PATH']}", SHIM_LOG=log, SHIM_DIR=shim)
    err = open(os.path.join(shim, "daemon.log"), "w")
    proc = subprocess.Popen(
        [args.daemon, "--pad", pad.device.path, "--touchpad", touch.device.path,
         "--grab-vendor", "7066", "--prefix", PREFIX, "--exclusive"],
        env=env, stderr=err,
    )
    try:
        out_ptr = find(f"{PREFIX} pointer")
        out_kbd = find(f"{PREFIX} keyboard")
        out_ptr.grab()
        try:
            out_kbd.grab()
            check("daemon keyboard is not taken by keyd", True)
        except OSError as ex:
            check("daemon keyboard is not taken by keyd", False, str(ex))
            raise SystemExit(1)
        reader = evdev.InputDevice(steam.device.path)
        time.sleep(0.5)

        def daemon_log():
            with open(os.path.join(shim, "daemon.log")) as f:
                return f.read()

        def steam_sees():
            drain(reader, 0.05)
            steam.write(e.EV_KEY, e.BTN_WEST, 1)
            steam.syn()
            steam.write(e.EV_KEY, e.BTN_WEST, 0)
            steam.syn()
            return bool(keys(drain(reader, 0.3)))

        check("a running game keeps the pad at start", "enter" not in daemon_log())
        check("game sees its pad before the code", steam_sees())
        axis(steam, e.ABS_Z, 255)
        drain(reader, 0.1)

        for code in (e.BTN_NORTH, e.BTN_THUMBR, e.BTN_THUMBR, e.BTN_THUMBR):
            press(pad, code)
        time.sleep(0.3)
        check("a wrong sequence does nothing", "enter" not in daemon_log() and steam_sees())

        press(pad, e.BTN_NORTH)
        press(pad, e.BTN_NORTH)
        time.sleep(1.2)
        for code in (e.BTN_THUMBR, e.BTN_THUMBR, e.BTN_THUMBR):
            press(pad, code)
        time.sleep(0.3)
        check("a slow sequence does nothing", "enter" not in daemon_log())
        time.sleep(1.2)

        drain(reader, 0.05)
        for code in (e.BTN_NORTH, e.BTN_NORTH, e.BTN_THUMBR, e.BTN_THUMBR, e.BTN_THUMBR):
            press(pad, code)
        seen = drain(reader, 0.4)
        check("the code enters desktop mode", "enter" in daemon_log(), daemon_log()[-300:])
        check("held throttle is released before the grab", (e.EV_ABS, e.ABS_Z, 0) in seen, str(seen))
        check("game stops seeing its pad", not steam_sees())
        check("entering shows a notice", "notify-send" in shim_log())
        check("the code's own presses type nothing", not drain(out_ptr, 0.2) and not drain(out_kbd, 0.2))

        axis(pad, e.ABS_X, 255)
        ev = drain(out_ptr, 0.4)
        axis(pad, e.ABS_X, 128)
        dx = sum(v for t, c, v in ev if t == e.EV_REL and c == e.REL_X)
        check("left stick moves the cursor right", dx > 100, f"dx={dx}")
        drain(out_ptr, 0.1)

        axis(pad, e.ABS_RY, 0)
        ev = drain(out_ptr, 0.4)
        axis(pad, e.ABS_RY, 128)
        hi = sum(v for t, c, v in ev if t == e.EV_REL and c == e.REL_WHEEL_HI_RES)
        lo = sum(v for t, c, v in ev if t == e.EV_REL and c == e.REL_WHEEL)
        check("right stick up scrolls up", hi > 0 and lo >= 0, f"hi={hi} lo={lo}")
        drain(out_ptr, 0.1)

        press(pad, e.BTN_SOUTH)
        check("cross clicks", keys(drain(out_ptr, 0.2)) == [(e.BTN_LEFT, 1), (e.BTN_LEFT, 0)])
        press(touch, e.BTN_LEFT)
        check("touchpad press right-clicks", keys(drain(out_ptr, 0.2)) == [(e.BTN_RIGHT, 1), (e.BTN_RIGHT, 0)])
        press(pad, e.BTN_EAST)
        check("circle is Esc", keys(drain(out_kbd, 0.2)) == [(e.KEY_ESC, 1), (e.KEY_ESC, 0)])
        press(pad, e.BTN_SELECT)
        check("share is Enter", keys(drain(out_kbd, 0.2)) == [(e.KEY_ENTER, 1), (e.KEY_ENTER, 0)])
        press(pad, e.BTN_NORTH)
        got = keys(drain(out_kbd, 0.6))
        check("triangle alone is Super+F after a pause", got == [(e.KEY_LEFTMETA, 1), (e.KEY_F, 1), (e.KEY_F, 0), (e.KEY_LEFTMETA, 0)], str(got))
        axis(pad, e.ABS_HAT0X, 1)
        time.sleep(0.1)
        axis(pad, e.ABS_HAT0X, 0)
        check("d-pad right is the right arrow", keys(drain(out_kbd, 0.2)) == [(e.KEY_RIGHT, 1), (e.KEY_RIGHT, 0)])
        with open(os.path.join(shim, "active"), "w") as f:
            f.write("firefox")
        axis(pad, e.ABS_HAT0X, 1)
        time.sleep(0.1)
        axis(pad, e.ABS_HAT0X, 0)
        got = keys(drain(out_kbd, 0.3))
        check("in Firefox, d-pad right is the next tab", got == [(e.KEY_LEFTCTRL, 1), (e.KEY_PAGEDOWN, 1), (e.KEY_PAGEDOWN, 0), (e.KEY_LEFTCTRL, 0)], str(got))
        axis(pad, e.ABS_HAT0X, -1)
        time.sleep(0.1)
        axis(pad, e.ABS_HAT0X, 0)
        got = keys(drain(out_kbd, 0.3))
        check("in Firefox, d-pad left is the previous tab", got == [(e.KEY_LEFTCTRL, 1), (e.KEY_PAGEUP, 1), (e.KEY_PAGEUP, 0), (e.KEY_LEFTCTRL, 0)], str(got))
        axis(pad, e.ABS_HAT0Y, 1)
        time.sleep(0.1)
        axis(pad, e.ABS_HAT0Y, 0)
        check("in Firefox, d-pad down is still the down arrow", keys(drain(out_kbd, 0.3)) == [(e.KEY_DOWN, 1), (e.KEY_DOWN, 0)])
        press(pad, e.BTN_TL2)
        got = keys(drain(out_kbd, 0.2))
        check("L2 is browser back", got == [(e.KEY_LEFTALT, 1), (e.KEY_LEFT, 1), (e.KEY_LEFT, 0), (e.KEY_LEFTALT, 0)], str(got))
        press(pad, e.BTN_WEST)
        time.sleep(0.2)
        check("square plays/pauses Firefox", "playerctl --player=firefox play-pause" in shim_log())
        press(pad, e.BTN_TR)
        time.sleep(0.2)
        check("R1 raises the volume", "4%+" in shim_log())
        press(pad, e.BTN_THUMBL)
        time.sleep(0.3)
        press(pad, e.BTN_THUMBL)
        time.sleep(0.3)
        check("L3 opens then hides the keyboard", "wvkbd" in shim_log() and "wvkbd-hide" in shim_log(), shim_log()[-200:])
        press(pad, e.BTN_THUMBL)
        time.sleep(0.3)
        axis(pad, e.ABS_HAT0X, 1)
        time.sleep(0.1)
        axis(pad, e.ABS_HAT0X, 0)
        got = keys(drain(out_kbd, 0.3))
        check("with the keyboard up, d-pad right in Firefox moves the caret", got == [(e.KEY_RIGHT, 1), (e.KEY_RIGHT, 0)], str(got))
        press(pad, e.BTN_THUMBL)
        time.sleep(0.3)
        os.remove(os.path.join(shim, "active"))

        with open(os.path.join(shim, "rofi-wait"), "w") as f:
            f.write("0.6\n")
        press(pad, e.BTN_START)
        time.sleep(0.15)
        pad.write(e.EV_KEY, e.BTN_SOUTH, 1)
        pad.syn()
        time.sleep(0.8)
        pad.write(e.EV_KEY, e.BTN_SOUTH, 0)
        pad.syn()
        got = keys(drain(out_kbd, 0.3)) + keys(drain(out_ptr, 0.1))
        check("cross in the switcher is Enter, released after it closes", got == [(e.KEY_ENTER, 1), (e.KEY_ENTER, 0)], str(got))
        check("switcher focuses the picked window", 'address:0xaaa' in shim_log())
        check("picking a non-game window keeps desktop mode", not steam_sees())

        with open(os.path.join(shim, "rofi-pick"), "w") as f:
            f.write("0\n")
        with open(os.path.join(shim, "rofi-wait"), "w") as f:
            f.write("0.2\n")
        press(pad, e.BTN_START)
        time.sleep(0.6)
        check("picking the game leaves desktop mode", "leave" in daemon_log() and steam_sees())

        for code in (e.BTN_NORTH, e.BTN_NORTH, e.BTN_THUMBR, e.BTN_THUMBR, e.BTN_THUMBR):
            press(pad, code)
        time.sleep(0.3)
        for code in (e.BTN_NORTH, e.BTN_NORTH, e.BTN_THUMBR, e.BTN_THUMBR, e.BTN_THUMBR):
            press(pad, code)
        time.sleep(0.3)
        check("the code again leaves and refocuses where we came from",
              daemon_log().count("leave") == 2 and 'address:0xccc' in shim_log() and steam_sees())
        check("leaving with the code goes no fullscreen", (e.KEY_F, 1) not in keys(drain(out_kbd, 0.5)))

        n = daemon_log().count("enter")
        reader.close()
        steam.close()
        os.remove(game_file)
        time.sleep(3)
        check("the game closing hands the pad to the desktop", daemon_log().count("enter") == n + 1)
        n = daemon_log().count("leave")
        open(game_file, "w").close()
        time.sleep(3)
        check("a steam_app window alone counts as a game", daemon_log().count("leave") == n + 1)
        os.remove(game_file)
        time.sleep(3)
        n = daemon_log().count("leave")
        steam = steam_pad()
        reader = evdev.InputDevice(steam.device.path)
        never_grabbed = all([steam_sees() for _ in range(8)])
        check("a Steam pad appearing hands the pad to the game", daemon_log().count("leave") == n + 1 and steam_sees())
        check("a starting game's pad is never grabbed, even briefly", never_grabbed)

        for code in (e.BTN_NORTH, e.BTN_NORTH, e.BTN_THUMBR, e.BTN_THUMBR, e.BTN_THUMBR):
            press(pad, code)
        time.sleep(0.3)
        check("re-entered", not steam_sees())
        proc.send_signal(signal.SIGKILL)
        proc.wait(5)
        time.sleep(0.2)
        check("a crashed daemon gives the game its pad back", steam_sees())

        reader.close()
        steam.close()
        time.sleep(0.5)
        err2 = open(os.path.join(shim, "daemon2.log"), "w")
        proc = subprocess.Popen(
            [args.daemon, "--pad", pad.device.path, "--grab-vendor", "7066",
             "--prefix", PREFIX + "2", "--exclusive"],
            env=env, stderr=err2,
        )
        time.sleep(2)
        with open(os.path.join(shim, "daemon2.log")) as f:
            check("with no game, a connecting pad drives the desktop at once", "enter" in f.read())
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(5)
        for ui in (pad, touch, steam):
            try:
                ui.close()
            except OSError:
                pass
    if all(results):
        shutil.rmtree(shim, ignore_errors=True)
        print(f"{len(results)}/{len(results)} passed")
        sys.exit(0)
    print(f"{sum(results)}/{len(results)} passed; logs in {shim}")
    sys.exit(1)


if __name__ == "__main__":
    main()
