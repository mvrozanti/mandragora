"""The phone's microphone on the desktop, for as long as it is switched on.

Runs the PipeWire receiver, makes it the default microphone, and ends by
itself when nothing has recorded from it or nothing has arrived for a while.
WirePlumber goes back to the previous default when the device disappears.
What it sees goes out as systemd's status line, which the phone bridge reads.
"""

import json
import os
import signal
import socket
import struct
import subprocess
import sys
import time

CONF = os.environ.get("PHONE_MIC_CONF", "mic.conf")
NODE = os.environ.get("PHONE_MIC_NODE", "PhoneMic")
IDLE_S = float(os.environ.get("PHONE_MIC_IDLE", "600"))
LOST_S = float(os.environ.get("PHONE_MIC_LOST", "120"))
POLL_S = float(os.environ.get("PHONE_MIC_POLL", "5"))
READY_S = 10.0
KNOCK_S = 0.1


def props(item: dict) -> dict:
    return (item.get("info") or {}).get("props") or {}


def flag(value) -> bool:
    return value is True or str(value).lower() == "true"


def seen(dump: list[dict], node: str = NODE) -> dict | None:
    """Whether sound arrives and who records it; None while there is no device."""
    nodes = {item["id"]: props(item) for item in dump if item.get("type") == "PipeWire:Interface:Node"}
    mine = next((nid for nid, p in nodes.items() if p.get("node.name") == node), None)
    if mine is None:
        return None
    listeners = set()
    for item in dump:
        info = item.get("info") or {}
        if item.get("type") != "PipeWire:Interface:Link" or info.get("output-node-id") != mine:
            continue
        who = nodes.get(info.get("input-node-id"), {})
        # A level meter watches every microphone all the time; it keeps nothing.
        # A stream that is open but paused has a link that is not active.
        if info.get("state") == "active" and not flag(who.get("stream.monitor")):
            listeners.add(str(who.get("application.name") or who.get("node.description") or who.get("node.name") or "a program"))
    return {"receiving": flag(nodes[mine].get("rtp.receiving")), "listeners": sorted(listeners)}


class Patience:
    """Why the microphone should end now, if it should."""

    def __init__(self, now: float, idle: float = IDLE_S, lost: float = LOST_S):
        self.idle, self.lost = idle, lost
        self.heard_at = self.used_at = now

    def spent(self, now: float, state: dict) -> str | None:
        if state["receiving"]:
            self.heard_at = now
        if state["listeners"]:
            self.used_at = now
        if now - self.heard_at >= self.lost:
            return f"nothing came from the phone for {self.lost:.0f} s"
        if now - self.used_at >= self.idle:
            return f"nothing recorded from it for {self.idle:.0f} s"
        return None


def notify(**fields: str) -> None:
    path = os.environ.get("NOTIFY_SOCKET")
    if not path:
        return
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
        sock.sendto("\n".join(f"{key}={value}" for key, value in fields.items()).encode(), "\0" + path[1:] if path.startswith("@") else path)


def knock(dump: list[dict], node: str = NODE) -> bool:
    """Send the receiver one packet without sound; False while its port is shut.

    PipeWire claims rtp.receiving from the start and only begins to watch for
    silence after a first packet, so a phone whose sound never gets through
    would count as heard for ever. Timestamp 0 is behind any real stream
    (mic.conf sets sess.ts-offset), so this moves nothing that is playing. The
    device shows up a moment before its port opens, and a shut port answers.
    """
    port = next(int(p["rtp.source.port"]) for p in map(props, dump) if p.get("node.name") == node)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(KNOCK_S)
        sock.connect(("127.0.0.1", port))
        try:
            sock.send(struct.pack("!BBHII", 0x80, 127, 0, 0, 0))
            sock.recv(1)
        except ConnectionRefusedError:
            return False
        except TimeoutError:
            pass
    return True


def look() -> list[dict]:
    done = subprocess.run(["pw-dump"], capture_output=True, text=True, timeout=10, check=True)
    return json.loads(done.stdout)


def make_default() -> None:
    subprocess.run(
        ["pw-metadata", "0", "default.configured.audio.source", json.dumps({"name": NODE}), "Spa:String:JSON"],
        stdout=subprocess.DEVNULL, timeout=10, check=True,
    )


def wait_for_device(receiver: subprocess.Popen) -> dict:
    until = time.monotonic() + READY_S
    while time.monotonic() < until and receiver.poll() is None:
        dump = look()
        state = seen(dump)
        if state is not None and knock(dump):
            return state
        time.sleep(0.1)
    raise RuntimeError("the microphone did not open in PipeWire")


def watch(receiver: subprocess.Popen) -> int:
    state = wait_for_device(receiver)
    make_default()
    patience = Patience(time.monotonic())
    notify(READY="1", STATUS=json.dumps(state))
    while True:
        try:
            receiver.wait(POLL_S)
            print("the receiver ended on its own", file=sys.stderr, flush=True)
            return 1
        except subprocess.TimeoutExpired:
            pass
        now = seen(look())
        if now is None:
            print("the microphone is gone from PipeWire", file=sys.stderr, flush=True)
            return 1
        if now != state:
            state = now
            notify(STATUS=json.dumps(state))
        why = patience.spent(time.monotonic(), state)
        if why:
            print(f"off: {why}", flush=True)
            return 0


def main() -> int:
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    receiver = subprocess.Popen(["pipewire", "-c", CONF])
    try:
        return watch(receiver)
    finally:
        receiver.terminate()
        try:
            receiver.wait(5)
        except subprocess.TimeoutExpired:
            receiver.kill()


if __name__ == "__main__":
    sys.exit(main())
