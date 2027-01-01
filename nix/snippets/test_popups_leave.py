"""A pop-up must leave the screen by itself, unless its sender asked for it to stay.

Usage: test_popups_leave.py <mandragora-shell> <mandragora-notify.sh>

Starts the real shell on two private screens. One gets a notification of every
urgency, plus one through mandragora-notify, and must be empty again within
LIMIT. The other gets one sent with `-t 0`, the way the nuclear alarm is sent,
and must still show it then: if nothing stays even on purpose, an empty screen
proves nothing.
"""

import http.server
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time

LIMIT = 30
SETUP = 60
STILL = 0.5
WIDTH, HEIGHT = 1280, 1400
SWAY = f"output * resolution {WIDTH}x{HEIGHT}\nxwayland disable\n"


class Inbox(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.send_response(200)
        self.end_headers()

    def log_message(self, *_):
        pass


def wait(done, seconds):
    end = time.monotonic() + seconds
    while not (found := done()) and time.monotonic() < end:
        time.sleep(0.1)
    return found


class Desk:
    def __init__(self, root, shell):
        self.root = root
        self.run_dir = root / "run/user"
        self.procs = []
        (root / "home").mkdir(parents=True)
        self.run_dir.mkdir(parents=True, mode=0o700)
        # The shell tells the bar about each change through pkill; a run by hand must not reach the real one.
        (root / "bin").mkdir()
        (root / "bin/pkill").write_text("#!/bin/sh\n")
        (root / "bin/pkill").chmod(0o755)
        (root / "sway.conf").write_text(SWAY)
        self.env = {
            "PATH": f"{root}/bin:{os.environ['PATH']}",
            "HOME": str(root / "home"),
            "XDG_RUNTIME_DIR": str(self.run_dir),
            "XDG_DATA_DIRS": os.environ.get("XDG_DATA_DIRS", ""),
            "FONTCONFIG_FILE": os.environ.get("FONTCONFIG_FILE", ""),
            "DBUS_SESSION_BUS_ADDRESS": f"unix:path={self.run_dir}/bus",
            "GSETTINGS_BACKEND": "memory",
            "GSK_RENDERER": "cairo",
            "GDK_BACKEND": "wayland",
            "WLR_BACKENDS": "headless",
            "WLR_RENDERER": "pixman",
            "WLR_LIBINPUT_NO_DEVICES": "1",
            "SWAYSOCK": str(self.run_dir / "sway.sock"),
            "LANG": "C.UTF-8",
        }
        self.start(
            "dbus-daemon", "--nofork", "--config-file", os.environ["DBUS_SESSION_CONF"],
            "--address", self.env["DBUS_SESSION_BUS_ADDRESS"],
        )
        self.need((self.run_dir / "bus").exists, "the private message bus did not start")
        self.start("sway", "-c", str(root / "sway.conf"))
        self.need(lambda: self.sway() is not None, "the private screen did not start")
        self.env["WAYLAND_DISPLAY"] = next(p.name for p in self.run_dir.glob("wayland-*") if p.suffix != ".lock")
        self.start(shell)
        self.need(self.shell_is_up, "the shell did not take over notifications")

    def start(self, *command):
        with open(self.root / "log", "ab") as log:
            self.procs.append(subprocess.Popen(command, env=self.env, stdout=log, stderr=log, start_new_session=True))

    def need(self, done, complaint):
        if not wait(done, SETUP):
            sys.exit(f"{(self.root / 'log').read_text(errors='replace')[-4000:]}\nFAIL: test setup broken: {complaint}")

    def output(self, *command):
        done = subprocess.run(command, env=self.env, capture_output=True, text=True, timeout=SETUP)
        return done.stdout if done.returncode == 0 else None

    def sway(self):
        return self.output("swaymsg", "-t", "get_version")

    def shell_is_up(self):
        owned = self.output(
            "dbus-send", "--session", "--print-reply", "--dest=org.freedesktop.DBus", "/org/freedesktop/DBus",
            "org.freedesktop.DBus.NameHasOwner", "string:org.freedesktop.Notifications",
        )
        return owned and "true" in owned

    def popups(self):
        """How many rows of the screen show something, 0 when it is empty."""
        shot = subprocess.run(
            ["grim", "-t", "ppm", "-"], env=self.env, check=True, capture_output=True, timeout=SETUP
        ).stdout
        size = WIDTH * HEIGHT * 3
        pixels = shot[-size:]
        if not shot.startswith(b"P6") or len(shot) < size:
            sys.exit("FAIL: test setup broken: the picture of the private screen has the wrong size")
        empty = pixels[:3] * WIDTH
        return sum(pixels[at:at + WIDTH * 3] != empty for at in range(0, size, WIDTH * 3))

    def settled(self):
        """The same once nothing slides in or out any more."""
        rows, since = self.popups(), time.monotonic()
        while time.monotonic() - since < STILL:
            time.sleep(0.1)
            if (seen := self.popups()) != rows:
                rows, since = seen, time.monotonic()
        return rows

    def send(self, *command):
        before = self.settled()
        subprocess.run(command, env=self.env, check=True, timeout=SETUP)
        self.need(lambda: self.popups() > before, f"no pop-up appeared for: {' '.join(command)}")

    def close(self):
        for proc in reversed(self.procs):
            proc.terminate()
        for proc in self.procs:
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


def main(shell, notifier):
    inbox = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Inbox)
    threading.Thread(target=inbox.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as tmp:
        desks = []
        try:
            for name in ("routine", "asked"):
                desks.append(Desk(pathlib.Path(tmp, name), shell))
            routine, asked = desks

            asked.send("notify-send", "-u", "critical", "-t", "0", "stays", "until it is answered")

            script = routine.root / "mandragora-notify.sh"
            script.write_text(pathlib.Path(notifier).read_text().replace("/run/user/*/bus", f"{routine.run_dir}/bus"))
            routine.env.update(
                MANDRAGORA_INBOX_URL=f"http://127.0.0.1:{inbox.server_port}/", MANDRAGORA_NOTIFY_DESKTOP="1"
            )
            routine.send("bash", str(script), "the newest heavy job was stopped")
            for urgency in ("critical", "normal", "low"):
                routine.send("notify-send", "-u", urgency, urgency, "nothing to answer")

            if not wait(lambda: not routine.popups(), LIMIT):
                sys.exit(
                    f"FAIL: a pop-up that asks nothing is still on screen after {LIMIT} seconds, until someone closes it. "
                    "See arm() in .config/ags/widget/Toasts.tsx and the notify-send calls in .local/bin/mandragora-notify.sh."
                )
            if not asked.popups():
                sys.exit(
                    "FAIL: a pop-up sent with `-t 0` left by itself. The nuclear alarm is sent that way and has to stay "
                    "until it is accepted. See arm() in .config/ags/widget/Toasts.tsx."
                )
        finally:
            for desk in desks:
                desk.close()
            inbox.shutdown()
    print("ok: four routine pop-ups left by themselves; the one asked to stay stayed")


if __name__ == "__main__":
    main(*sys.argv[1:])
