"""padmode: a PlayStation pad drives the Hyprland desktop when no game has it.

Steam reads the pad over hidraw and feeds games a virtual pad (vendor 28de),
so the pad's own evdev node is free and this daemon listens there. The code
grabs Steam's virtual devices, which leaves the game deaf, and the pad becomes
a mouse and keyboard. The kernel drops the grabs if this process dies, so the
game always gets its pad back.

With no game running the pad drives the desktop as soon as it connects; a game
starting hands it over, the game closing takes it back. A game is a Steam
virtual gamepad or a steam_app_* window.
"""

import argparse
import json
import math
import os
import select
import signal
import subprocess
import sys
import time

import evdev
from evdev import UInput, ecodes as e, ff

SONY = 0x054C
STEAM = 0x28DE
OUT_VENDOR = 0x7064

CODE = [e.BTN_NORTH, e.BTN_NORTH, e.BTN_THUMBR, e.BTN_THUMBR, e.BTN_THUMBR]
CODE_GAP = 1.0
TRI_WAIT = 0.35
TICK = 1 / 120
DEADZONE = 0.12
CURSOR_MAX = 1600.0
SCROLL_MAX = 14.0
REPEAT_DELAY = 0.4
REPEAT_EVERY = 0.12

BUTTONS = {
    e.BTN_SOUTH: "click",
    e.BTN_EAST: "esc",
    e.BTN_WEST: "playpause",
    e.BTN_NORTH: "fullscreen",
    e.BTN_TL: "vol_down",
    e.BTN_TR: "vol_up",
    e.BTN_TL2: "back",
    e.BTN_TR2: "forward",
    e.BTN_START: "switcher",
    e.BTN_SELECT: "enter",
    e.BTN_THUMBL: "keyboard",
}
TOUCHPAD_BUTTONS = {e.BTN_LEFT: "right_click"}
HAT = {
    (e.ABS_HAT0X, -1): (e.KEY_LEFT,),
    (e.ABS_HAT0X, 1): (e.KEY_RIGHT,),
    (e.ABS_HAT0Y, -1): (e.KEY_UP,),
    (e.ABS_HAT0Y, 1): (e.KEY_DOWN,),
}
# In Firefox, d-pad left/right change tab. With the on-screen keyboard up they
# stay arrows, so the caret still moves in a search box.
FIREFOX_HAT = {
    (e.ABS_HAT0X, -1): (e.KEY_LEFTCTRL, e.KEY_PAGEUP),
    (e.ABS_HAT0X, 1): (e.KEY_LEFTCTRL, e.KEY_PAGEDOWN),
}
KEYS = [
    e.KEY_ESC, e.KEY_ENTER, e.KEY_F, e.KEY_LEFTALT, e.KEY_LEFTMETA,
    e.KEY_LEFTCTRL, e.KEY_PAGEUP, e.KEY_PAGEDOWN,
    e.KEY_LEFT, e.KEY_RIGHT, e.KEY_UP, e.KEY_DOWN,
]
TRIGGERS = {e.ABS_Z, e.ABS_RZ, e.ABS_GAS, e.ABS_BRAKE}


def log(*parts):
    print("padmode:", *parts, file=sys.stderr, flush=True)


def run(*argv):
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError) as err:
        log("failed:", argv[0], err)
        return ""


def spawn(*argv):
    try:
        subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as err:
        log("failed:", argv[0], err)


def hypr_json(what):
    try:
        return json.loads(run("hyprctl", what, "-j") or "null")
    except json.JSONDecodeError:
        return None


def focus(address):
    run("hyprctl", "dispatch", f'hl.dsp.focus({{ window = "address:{address}" }})')


def vendor_of(path):
    try:
        with open(f"/sys/class/input/{os.path.basename(path)}/device/id/vendor") as f:
            return int(f.read(), 16)
    except (OSError, ValueError):
        return None


def notify(title, body):
    spawn("notify-send", "-a", "padmode", "-t", "2500", title, body)


def curve(v):
    a = abs(v)
    if a <= DEADZONE:
        return 0.0
    return ((min(a, 1.0) - DEADZONE) / (1 - DEADZONE)) ** 2


def palette_args():
    path = os.path.expanduser("~/.cache/matugen/colors.json")
    try:
        with open(path) as f:
            pal = json.load(f)
        c, s = pal["colors"], pal["special"]
    except (OSError, ValueError, KeyError):
        return []
    hexes = {
        "--bg": s["background"], "--fg": c["color8"], "--fg-sp": c["color5"],
        "--press": c["color1"], "--press-sp": c["color1"],
        "--text": s["foreground"], "--text-sp": s["foreground"],
    }
    out = []
    for flag, value in hexes.items():
        out += [flag, value.lstrip("#")]
    return out


class Pad:
    def __init__(self, args):
        self.args = args
        self.prefix = args.prefix
        self.pointer = UInput(
            {
                e.EV_KEY: [e.BTN_LEFT, e.BTN_RIGHT, e.BTN_MIDDLE],
                e.EV_REL: [e.REL_X, e.REL_Y, e.REL_WHEEL, e.REL_HWHEEL,
                           e.REL_WHEEL_HI_RES, e.REL_HWHEEL_HI_RES],
            },
            name=f"{self.prefix} pointer", vendor=OUT_VENDOR, product=1,
        )
        self.keyboard = UInput(
            {e.EV_KEY: KEYS}, name=f"{self.prefix} keyboard",
            vendor=OUT_VENDOR, product=2,
        )
        self.pad = None
        self.touch = None
        self.ranges = {}
        self.axes = {}
        self.grabbed = {}
        self.mode = False
        self.code_at = 0
        self.code_last = 0.0
        self.code_done = False
        self.later = []
        self.tri_due = None
        self.repeat = None
        self.hat = {e.ABS_HAT0X: 0, e.ABS_HAT0Y: 0}
        self.hat_keys = {}
        self.held = set()
        self.frac = [0.0, 0.0, 0.0, 0.0]
        self.wheel = [0, 0]
        self.last_tick = time.monotonic()
        self.next_scan = 0.0
        self.next_grab = 0.0
        self.next_game = 0.0
        self.game = None
        self.down = {}
        self.came_from = None
        self.switcher = None
        self.switcher_rows = []
        self.osk = None
        self.osk_shown = False
        self.running = True

    # ---- devices ----------------------------------------------------

    def scan(self):
        if self.args.pad:
            if self.pad is None:
                self.attach(evdev.InputDevice(self.args.pad))
            if self.args.touchpad and self.touch is None:
                self.touch = evdev.InputDevice(self.args.touchpad)
            if self.args.exclusive:
                for d in (self.pad, self.touch):
                    if d:
                        d.grab()
            return
        for path in evdev.list_devices():
            if self.pad and self.touch:
                return
            try:
                d = evdev.InputDevice(path)
            except OSError:
                continue
            keys = d.capabilities().get(e.EV_KEY, [])
            if d.info.vendor != SONY:
                d.close()
            elif self.pad is None and e.BTN_SOUTH in keys and e.ABS_X in [c for c, _ in d.capabilities().get(e.EV_ABS, [])]:
                self.attach(d)
            elif self.touch is None and d.name.endswith("Touchpad") and e.BTN_LEFT in keys:
                self.touch = d
                log("touchpad", d.path)
            else:
                d.close()

    def attach(self, d):
        self.pad = d
        self.game = None
        self.next_game = 0.0
        self.ranges = {code: (info.min, info.max) for code, info in d.capabilities().get(e.EV_ABS, [])}
        self.axes = {}
        log("pad", d.path, d.name)

    def lost(self, d):
        log("lost", d.path)
        if d is self.pad:
            self.pad = None
            self.game = None
            self.close_touch()
            if self.mode:
                self.leave(restore=False)
        elif d is self.touch:
            self.close_touch()
        elif d.path in self.grabbed:
            self.grabbed.pop(d.path, None)
        try:
            d.close()
        except OSError:
            pass

    def close_touch(self):
        if self.touch:
            try:
                self.touch.close()
            except OSError:
                pass
        self.touch = None

    def steam_devices(self):
        for path in evdev.list_devices():
            if path in self.grabbed or vendor_of(path) != self.args.grab_vendor:
                continue
            try:
                yield evdev.InputDevice(path)
            except OSError:
                continue

    def game_running(self):
        for path in evdev.list_devices():
            if vendor_of(path) != self.args.grab_vendor:
                continue
            d = self.grabbed.get(path)
            try:
                d = d or evdev.InputDevice(path)
            except OSError:
                continue
            try:
                if e.BTN_SOUTH in d.capabilities().get(e.EV_KEY, []):
                    return True
            finally:
                if path not in self.grabbed:
                    d.close()
        clients = hypr_json("clients") or []
        return any(c.get("class", "").startswith("steam_app_") for c in clients)

    def check_game(self, now):
        if not self.pad or now < self.next_game:
            return
        self.next_game = now + 2.0
        running = self.game_running()
        was, self.game = self.game, running
        if running == was:
            return
        log("game", "running" if running else "not running")
        if running and self.mode and was is not None:
            self.leave(restore=False)
        elif not running and not self.mode:
            self.enter()

    def neutralise(self, d):
        """Tell the game every button is up and every stick centred, so a
        throttle held while entering the code doesn't stay held."""
        caps = d.capabilities()
        for code in caps.get(e.EV_KEY, []):
            d.write(e.EV_KEY, code, 0)
        for code, info in caps.get(e.EV_ABS, []):
            if code in TRIGGERS or info.min >= 0 and code not in (e.ABS_X, e.ABS_Y, e.ABS_RX, e.ABS_RY):
                rest = info.min
            elif info.min < 0 < info.max:
                rest = 0
            else:
                rest = (info.min + info.max) // 2
            d.write(e.EV_ABS, code, rest)
        d.write(e.EV_SYN, e.SYN_REPORT, 0)

    def grab_steam(self):
        for d in self.steam_devices():
            if not self.game and e.BTN_SOUTH in d.capabilities().get(e.EV_KEY, []):
                # A Steam gamepad appearing with no game known means one is
                # starting: hand it over instead of grabbing it.
                d.close()
                self.next_game = 0.0
                continue
            try:
                self.neutralise(d)
            except OSError as err:
                log("neutralise failed", d.path, err)
            try:
                d.grab()
            except OSError as err:
                log("grab failed", d.path, err)
                d.close()
                continue
            self.grabbed[d.path] = d
            log("grabbed", d.path, d.name)

    def release_steam(self):
        for d in self.grabbed.values():
            try:
                d.ungrab()
            except OSError:
                pass
            try:
                d.close()
            except OSError:
                pass
        self.grabbed = {}

    # ---- output -----------------------------------------------------

    def key(self, code, value):
        self.keyboard.write(e.EV_KEY, code, value)
        self.keyboard.syn()
        if value:
            self.held.add(("k", code))
        else:
            self.held.discard(("k", code))

    def tap(self, *codes):
        for c in codes:
            self.keyboard.write(e.EV_KEY, c, 1)
        for c in reversed(codes):
            self.keyboard.write(e.EV_KEY, c, 0)
        self.keyboard.syn()

    def button(self, code, value):
        self.pointer.write(e.EV_KEY, code, value)
        self.pointer.syn()
        if value:
            self.held.add(("p", code))
        else:
            self.held.discard(("p", code))

    def release_all(self):
        for kind, code in list(self.held):
            (self.key if kind == "k" else self.button)(code, 0)
        self.down = {}
        self.hat_keys = {}
        self.repeat = None
        self.tri_due = None

    def rumble(self, times):
        if not self.pad:
            return
        effect = ff.Effect(
            e.FF_RUMBLE, -1, 0, ff.Trigger(0, 0), ff.Replay(140, 0),
            ff.EffectType(ff_rumble_effect=ff.Rumble(strong_magnitude=0xC000, weak_magnitude=0x8000)),
        )
        pad = self.pad
        try:
            eid = pad.upload_effect(effect)
        except OSError as err:
            log("rumble unavailable:", err)
            return
        now = time.monotonic()
        for i in range(times):
            self.after(now + i * 0.3, lambda: self.ff_play(pad, eid))
        self.after(now + times * 0.3 + 0.2, lambda: self.ff_erase(pad, eid))

    @staticmethod
    def ff_play(pad, eid):
        try:
            pad.write(e.EV_FF, eid, 1)
        except OSError:
            pass

    @staticmethod
    def ff_erase(pad, eid):
        try:
            pad.erase_effect(eid)
        except OSError:
            pass

    def after(self, when, fn):
        self.later.append((when, fn))

    # ---- mode -------------------------------------------------------

    def enter(self):
        active = hypr_json("activewindow") or {}
        self.came_from = active.get("address")
        self.grab_steam()
        self.mode = True
        self.last_tick = time.monotonic()
        self.rumble(1)
        notify("Desktop mode", "The pad drives the desktop")
        log("enter; came from", self.came_from, active.get("class"))

    def leave(self, restore=True):
        self.release_all()
        self.close_switcher()
        self.stop_osk()
        self.release_steam()
        self.mode = False
        if restore and self.came_from:
            clients = hypr_json("clients") or []
            if any(c.get("address") == self.came_from for c in clients):
                focus(self.came_from)
        self.rumble(2)
        notify("Game mode", "The pad is back in the game")
        log("leave")

    def toggle(self):
        if self.mode:
            self.leave()
        else:
            self.enter()

    # ---- code -------------------------------------------------------

    def code_press(self, code, now):
        if code == CODE[self.code_at] and (self.code_at == 0 or now - self.code_last <= CODE_GAP):
            self.code_at += 1
        else:
            self.code_at = 1 if code == CODE[0] else 0
        self.code_last = now
        if self.code_at == len(CODE):
            self.code_at = 0
            self.code_done = True

    def code_reset(self):
        self.code_at = 0

    # ---- input ------------------------------------------------------

    def handle(self, d, ev, now):
        if d.path in self.grabbed:
            return
        if d is self.touch:
            if ev.type == e.EV_KEY and self.mode and ev.code in TOUCHPAD_BUTTONS and ev.value in (0, 1):
                self.action(TOUCHPAD_BUTTONS[ev.code], ev.value, now)
            return
        if ev.type == e.EV_KEY and ev.value in (0, 1):
            if ev.value == 1:
                self.code_press(ev.code, now)
            elif self.code_done and ev.code == CODE[-1]:
                self.code_done = False
                self.toggle()
                return
            if self.mode and ev.code in BUTTONS:
                self.action(BUTTONS[ev.code], ev.value, now)
        elif ev.type == e.EV_ABS:
            if ev.code in self.hat:
                if ev.value != 0:
                    self.code_reset()
                if self.mode:
                    self.hat_move(ev.code, ev.value)
                self.hat[ev.code] = ev.value
            else:
                self.axes[ev.code] = ev.value

    def hat_move(self, code, value):
        for k in reversed(self.hat_keys.pop(code, ())):
            self.key(k, 0)
        keys = HAT.get((code, value))
        if not keys:
            return
        if (code, value) in FIREFOX_HAT and self.in_firefox():
            keys = FIREFOX_HAT[(code, value)]
        for k in keys:
            self.key(k, 1)
        self.hat_keys[code] = keys

    def in_firefox(self):
        if self.switcher is not None or self.osk_shown:
            return False
        return (hypr_json("activewindow") or {}).get("class") == "firefox"

    def hold_target(self, name):
        if name == "click":
            return ("k", e.KEY_ENTER) if self.switcher is not None else ("p", e.BTN_LEFT)
        return {
            "right_click": ("p", e.BTN_RIGHT),
            "esc": ("k", e.KEY_ESC),
            "enter": ("k", e.KEY_ENTER),
        }.get(name)

    def action(self, name, value, now):
        if value == 0:
            target = self.down.pop(name, None)
            if target:
                (self.key if target[0] == "k" else self.button)(target[1], 0)
            if name in ("vol_down", "vol_up"):
                self.repeat = None
            return
        target = self.hold_target(name)
        if target:
            self.down[name] = target
            (self.key if target[0] == "k" else self.button)(target[1], 1)
        elif name == "fullscreen":
            self.tri_due = None if self.tri_due else now + TRI_WAIT
        elif name == "playpause":
            spawn("playerctl", "--player=firefox", "play-pause")
        elif name in ("vol_down", "vol_up"):
            self.volume(name)
            self.repeat = (name, now + REPEAT_DELAY)
        elif name == "back":
            self.tap(e.KEY_LEFTALT, e.KEY_LEFT)
        elif name == "forward":
            self.tap(e.KEY_LEFTALT, e.KEY_RIGHT)
        elif name == "switcher":
            if self.switcher is not None:
                self.tap(e.KEY_ESC)
            else:
                self.open_switcher()
        elif name == "keyboard":
            self.toggle_osk()

    @staticmethod
    def volume(name):
        step = "4%-" if name == "vol_down" else "4%+"
        spawn("sh", "-c", f"wpctl set-volume -l 1.0 @DEFAULT_AUDIO_SINK@ {step} && pkill -RTMIN+10 waybar")

    # ---- switcher ---------------------------------------------------

    def open_switcher(self):
        clients = hypr_json("clients") or []
        rows = [c for c in clients if c.get("mapped", True) and not c.get("hidden") and c.get("title")]
        rows.sort(key=lambda c: c.get("focusHistoryID", 99))
        if not rows:
            return
        lines = "\n".join(f"{c['title'][:90]}   ·   {c.get('class', '')}" for c in rows)
        try:
            self.switcher = subprocess.Popen(
                ["rofi", "-dmenu", "-i", "-no-custom", "-format", "i", "-p", "Switch to"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
            )
        except OSError as err:
            log("switcher failed:", err)
            return
        self.switcher_rows = rows
        self.switcher.stdin.write(lines + "\n")
        self.switcher.stdin.close()

    def poll_switcher(self):
        if self.switcher is None or self.switcher.poll() is None:
            return
        out = self.switcher.stdout.read().strip()
        self.switcher = None
        if not out.isdigit() or int(out) >= len(self.switcher_rows):
            return
        chosen = self.switcher_rows[int(out)]
        focus(chosen["address"])
        if chosen.get("class", "").startswith("steam_app_"):
            self.came_from = None
            self.leave(restore=False)

    def close_switcher(self):
        if self.switcher is not None:
            self.switcher.terminate()
            self.switcher = None

    # ---- on-screen keyboard ----------------------------------------

    def toggle_osk(self):
        if self.osk is None or self.osk.poll() is not None:
            try:
                self.osk = subprocess.Popen(
                    ["wvkbd-mobintl", "-L", "460", "-H", "460", "--fn", "Sans 24", *palette_args()],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                self.osk_shown = True
            except OSError as err:
                log("keyboard failed:", err)
            return
        self.osk.send_signal(signal.SIGUSR1 if self.osk_shown else signal.SIGUSR2)
        self.osk_shown = not self.osk_shown

    def stop_osk(self):
        if self.osk is not None and self.osk.poll() is None:
            self.osk.terminate()
        self.osk = None
        self.osk_shown = False

    # ---- timing -----------------------------------------------------

    def norm(self, code):
        lo, hi = self.ranges.get(code, (0, 255))
        mid = (lo + hi) / 2
        half = (hi - lo) / 2 or 1
        return (self.axes.get(code, mid) - mid) / half

    def moving(self):
        return any(curve(self.norm(c)) for c in (e.ABS_X, e.ABS_Y, e.ABS_RX, e.ABS_RY))

    def motion(self, now):
        dt = min(now - self.last_tick, 0.05)
        self.last_tick = now
        x, y = self.norm(e.ABS_X), self.norm(e.ABS_Y)
        mag = math.hypot(x, y)
        moved = False
        if curve(mag):
            speed = CURSOR_MAX * curve(mag)
            for i, (axis, v) in enumerate(((e.REL_X, x), (e.REL_Y, y))):
                self.frac[i] += v / mag * speed * dt
                step = int(self.frac[i])
                if step:
                    self.frac[i] -= step
                    self.pointer.write(e.EV_REL, axis, step)
                    moved = True
        for i, (hires, lores, v) in enumerate((
            (e.REL_WHEEL_HI_RES, e.REL_WHEEL, -self.norm(e.ABS_RY)),
            (e.REL_HWHEEL_HI_RES, e.REL_HWHEEL, self.norm(e.ABS_RX)),
        )):
            amount = math.copysign(curve(v), v) * SCROLL_MAX * 120 * dt
            self.frac[2 + i] += amount
            step = int(self.frac[2 + i])
            if step:
                self.frac[2 + i] -= step
                self.pointer.write(e.EV_REL, hires, step)
                before = int(self.wheel[i] / 120)
                self.wheel[i] += step
                after = int(self.wheel[i] / 120)
                if after != before:
                    self.pointer.write(e.EV_REL, lores, after - before)
                moved = True
        if moved:
            self.pointer.syn()

    def run_due(self, now):
        due = [item for item in self.later if item[0] <= now]
        self.later = [item for item in self.later if item[0] > now]
        for _, fn in due:
            fn()
        if self.tri_due and now >= self.tri_due:
            self.tri_due = None
            if self.mode:
                self.tap(e.KEY_LEFTMETA, e.KEY_F)
        if self.repeat and now >= self.repeat[1]:
            self.volume(self.repeat[0])
            self.repeat = (self.repeat[0], now + REPEAT_EVERY)

    def timeout(self, now):
        if self.mode and self.moving():
            return TICK
        deadlines = [w for w, _ in self.later]
        deadlines += [d for d in (self.tri_due, self.repeat and self.repeat[1]) if d]
        if self.switcher is not None:
            deadlines.append(now + 0.1)
        if not self.pad:
            deadlines.append(self.next_scan)
        else:
            deadlines.append(self.next_game)
        if not deadlines:
            return 2.0
        return max(0.0, min(min(deadlines) - now, 2.0))

    # ---- loop -------------------------------------------------------

    def loop(self):
        while self.running:
            now = time.monotonic()
            if (not self.pad or (self.pad and not self.touch and not self.args.pad)) and now >= self.next_scan:
                self.scan()
                self.next_scan = now + 2.0
            self.check_game(now)
            if self.mode and now >= self.next_grab:
                self.grab_steam()
                self.next_grab = now + 2.0
            devices = [d for d in (self.pad, self.touch) if d] + list(self.grabbed.values())
            try:
                ready, _, _ = select.select([d.fd for d in devices], [], [], self.timeout(now))
            except InterruptedError:
                continue
            except (OSError, ValueError):
                ready = []
            now = time.monotonic()
            by_fd = {d.fd: d for d in devices}
            for fd in ready:
                d = by_fd[fd]
                try:
                    for ev in d.read():
                        self.handle(d, ev, now)
                except OSError:
                    self.lost(d)
            self.run_due(now)
            if self.mode:
                self.poll_switcher()
                if self.moving():
                    self.motion(now)
                else:
                    self.last_tick = now

    def stop(self, *_):
        self.running = False

    def close(self):
        if self.mode:
            self.leave(restore=False)
        self.release_steam()
        self.pointer.close()
        self.keyboard.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pad", help="use this evdev node as the pad instead of finding one")
    ap.add_argument("--touchpad", help="use this evdev node as the touchpad")
    ap.add_argument("--grab-vendor", type=lambda s: int(s, 16), default=STEAM,
                    help="vendor id (hex) of the game-facing virtual devices to grab")
    ap.add_argument("--prefix", default="padmode", help="name prefix for the output devices")
    ap.add_argument("--exclusive", action="store_true",
                    help="grab --pad/--touchpad so nothing else sees them (self-test)")
    args = ap.parse_args()
    pad = Pad(args)
    signal.signal(signal.SIGTERM, pad.stop)
    signal.signal(signal.SIGINT, pad.stop)
    try:
        pad.loop()
    finally:
        pad.close()


if __name__ == "__main__":
    main()
