"""Switching tmux windows must not ring the terminal bell.

Usage: test_window_switch_is_silent.py <tmux.conf>

Attaches a real client to a private tmux server running the given config, with
an app in each window that redraws when it loses focus, and counts the bells
that reach the terminal. The last step turns the beep on deliberately: if that
goes unheard, the silence measured before it proves nothing.
"""

import fcntl
import os
import pty
import re
import select
import struct
import subprocess
import sys
import tempfile
import termios
import time
import tty

FOCUS_LOST = "\x1b[O"
OSC = re.compile(rb"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
SWITCHES = 4
SETTLE = 0.5
DEADLINE = 20


def redraw_on_focus_loss(log):
    tty.setraw(0)
    os.write(1, b"\x1b[?1004h")
    seen = ""
    while chunk := os.read(0, 64):
        seen += chunk.decode(errors="replace")
        while FOCUS_LOST in seen:
            seen = seen.split(FOCUS_LOST, 1)[1]
            os.write(1, b"redraw\r\n")
            with open(log, "a") as f:
                f.write("x")


class Terminal:
    def __init__(self, conf, tmp):
        self.tmp = tmp
        self.output = b""
        # Without this a run by hand reaches the real session-resurrect files.
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("TMUX", "XDG_"))}
        self.env.update(HOME=tmp, TERM="xterm-256color")
        self.base = ["tmux", "-S", f"{tmp}/sock", "-f", conf]
        self.tmux("new-session", "-d", "-s", "t", "-x", "100", "-y", "30", self.app(0))
        self.tmux("new-window", "-d", "-t", "t:", self.app(1))
        self.master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 30, 100, 0, 0))
        self.client = subprocess.Popen(
            [*self.base, "attach", "-t", "t"],
            stdin=slave, stdout=slave, stderr=slave, env=self.env, start_new_session=True,
        )
        os.close(slave)
        self.wait(lambda: self.tmux("list-clients"), "the client never attached")
        self.pump(2 * SETTLE)

    def app(self, n):
        return f"exec {sys.executable} {os.path.abspath(__file__)} --app {self.tmp}/log{n}"

    def tmux(self, *args):
        return subprocess.run(
            [*self.base, *args], env=self.env, check=True, capture_output=True, text=True, timeout=DEADLINE
        ).stdout

    def pump(self, seconds):
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            if select.select([self.master], [], [], left)[0]:
                self.output += os.read(self.master, 65536)

    def wait(self, done, complaint):
        end = time.monotonic() + DEADLINE
        while not done():
            if time.monotonic() > end:
                sys.exit(f"FAIL: test setup broken: {complaint}")
            if hasattr(self, "master"):
                self.pump(0.05)

    def bells(self):
        return OSC.sub(b"", self.output).count(b"\x07")

    def redraws(self):
        logs = [f"{self.tmp}/log{n}" for n in (0, 1)]
        return sum(os.path.getsize(p) for p in logs if os.path.exists(p))

    def switch(self):
        before = self.redraws()
        self.tmux("next-window", "-t", "t:")
        self.wait(lambda: self.redraws() > before, "the app never redrew after losing focus")
        self.pump(SETTLE)

    def close(self):
        subprocess.run([*self.base, "kill-server"], env=self.env, capture_output=True)
        self.client.wait(timeout=DEADLINE)


def main(conf):
    with tempfile.TemporaryDirectory() as tmp:
        term = Terminal(conf, tmp)
        try:
            start = term.bells()
            for _ in range(SWITCHES):
                term.switch()
            heard = term.bells() - start
            if heard:
                sys.exit(
                    f"FAIL: {heard} bell(s) in {SWITCHES} window switches. "
                    "Check activity-action, visual-activity and monitor-activity in .config/tmux/tmux.conf."
                )
            term.tmux("set", "-g", "activity-action", "other")
            term.tmux("set", "-g", "visual-activity", "off")
            term.tmux("set", "-gw", "monitor-activity", "on")
            start = term.bells()
            term.switch()
            term.wait(lambda: term.bells() > start, "a beep turned on deliberately was not heard")
        finally:
            term.close()
    print(f"ok: {SWITCHES} window switches, 0 bells; a deliberate beep was heard")


if __name__ == "__main__":
    if sys.argv[1] == "--app":
        redraw_on_focus_loss(sys.argv[2])
    else:
        main(sys.argv[1])
