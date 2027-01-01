import json
import re
import socket
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

import mic

NODE, LINK = "PipeWire:Interface:Node", "PipeWire:Interface:Link"


def node(nid, name, **props):
    return {"id": nid, "type": NODE, "info": {"props": {"node.name": name, **{key.replace("_", "."): value for key, value in props.items()}}}}


def link(lid, source, sink, state="active"):
    return {"id": lid, "type": LINK, "info": {"output-node-id": source, "input-node-id": sink, "state": state}}


def test_no_device_is_not_the_same_as_silence():
    assert mic.seen([node(1, "VirtualMic")]) is None
    assert mic.seen([node(1, "PhoneMic")]) == {"receiving": False, "listeners": []}


def test_it_says_what_records_and_leaves_meters_and_paused_streams_out():
    dump = [
        node(1, "PhoneMic", rtp_receiving=True),
        node(2, "rec", application_name="Audacity"),
        node(3, "meter", application_name="Volume control", stream_monitor=True),
        node(4, "call", application_name="Firefox"),
        node(5, "other", application_name="OBS"),
        node(6, "VirtualMic"),
        node(7, "nameless"),
        link(10, 1, 2), link(11, 1, 2), link(12, 1, 3), link(13, 1, 4, "paused"), link(14, 6, 5), link(15, 1, 7),
    ]
    assert mic.seen(dump) == {"receiving": True, "listeners": ["Audacity", "nameless"]}


def test_objects_without_details_are_passed_over():
    assert mic.seen([{"id": 9, "type": NODE, "info": None}, {"id": 8, "type": LINK}, node(1, "PhoneMic", rtp_receiving="true")]) == {"receiving": True, "listeners": []}


def state(receiving, *listeners):
    return {"receiving": receiving, "listeners": list(listeners)}


def test_it_ends_when_nothing_has_recorded_for_long_enough():
    patience = mic.Patience(0, idle=600, lost=120)
    assert patience.spent(599, state(True)) is None
    assert "recorded" in (patience.spent(600, state(True)) or "")


def test_a_recording_however_long_and_silent_keeps_it_on():
    patience = mic.Patience(0, idle=600, lost=120)
    assert all(patience.spent(at, state(True, "Audacity")) is None for at in range(0, 36_000, 5))
    assert patience.spent(36_000 + 590, state(True)) is None
    assert patience.spent(36_000 + 600, state(True)) is not None


def test_a_phone_that_is_gone_ends_it_even_while_something_records():
    patience = mic.Patience(0, idle=600, lost=120)
    assert patience.spent(100, state(True, "Audacity")) is None
    assert patience.spent(219, state(False, "Audacity")) is None
    assert patience.spent(225, state(True, "Audacity")) is None
    assert "phone" in (patience.spent(345, state(False, "Audacity")) or "")


def test_the_status_line_reaches_systemd(tmp_path, monkeypatch):
    path = tmp_path / "notify"
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as manager:
        manager.bind(str(path))
        monkeypatch.setenv("NOTIFY_SOCKET", str(path))
        mic.notify(READY="1", STATUS=json.dumps(state(True, "Audacity")))
        assert manager.recv(4096).decode().splitlines() == ["READY=1", 'STATUS={"receiving": true, "listeners": ["Audacity"]}']


def test_the_first_packet_is_empty_and_older_than_any_sound():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
        receiver.bind(("127.0.0.1", 0))
        receiver.settimeout(5)
        dump = [node(1, "VirtualMic"), node(2, "PhoneMic", rtp_source_port=str(receiver.getsockname()[1]))]
        assert mic.knock(dump)
        packet = receiver.recv(2048)
    assert not mic.knock(dump)
    assert len(packet) == 12
    assert packet[0] >> 6 == 2
    assert packet[4:8] == bytes(4)


def test_the_port_is_the_same_everywhere():
    conf = (HERE / "mic.conf").read_text()
    port = re.search(r"source\.port = (\d+)", conf)
    assert port
    root = HERE.parents[3]
    assert f'"mic": {port[1]}' in (HERE.parent / "bridge/server.py").read_text()
    assert f"--dport {port[1]} " in (root / "nix/snippets/tailnet-restrict.sh").read_text()


def test_the_receiver_is_set_up_for_an_app_that_restarts():
    conf = (HERE / "mic.conf").read_text()
    for line in ("sess.ignore-ssrc = true", "source.ip = 0.0.0.0", "sess.ts-offset = 0", f"node.name = {mic.NODE}"):
        assert line in conf


def test_the_settings_the_module_only_reads_inside_stream_props_are_there():
    # Anywhere else they are ignored without a word.
    outside, _, inside = (HERE / "mic.conf").read_text().partition("stream.props = {")
    for line in ("node.always-process = true", "cleanup.sec = 5", "rtp.ptime = 10"):
        assert line in inside.partition("}")[0]
        assert line not in outside


class Receiver:
    """A pipewire process that runs until the given poll, or forever."""

    def __init__(self, ends_at=None):
        self.polls, self.ends_at = 0, ends_at

    def poll(self):
        return None

    def wait(self, timeout):
        self.polls += 1
        if self.polls == self.ends_at:
            return 1
        raise mic.subprocess.TimeoutExpired("pipewire", timeout)


def run_watch(monkeypatch, looks, receiver):
    clock = iter(range(0, 100_000, 50))
    looks, said = iter(looks), []
    monkeypatch.setattr(mic.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(mic.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(mic, "look", lambda: next(looks))
    monkeypatch.setattr(mic, "seen", lambda dump: dump)
    monkeypatch.setattr(mic, "knock", lambda dump: bool(said.append("knock")) or said.count("knock") == 2)
    monkeypatch.setattr(mic, "make_default", lambda: said.append("default"))
    monkeypatch.setattr(mic, "notify", lambda **fields: said.append(fields))
    monkeypatch.setattr(mic, "READY_S", 1000)
    return mic.watch(receiver), said


def test_it_is_ready_only_once_the_device_is_there_and_ends_well_when_unused(monkeypatch):
    used, unused = state(True, "Audacity"), state(True)
    code, said = run_watch(monkeypatch, [None, unused, unused, used, used] + [unused] * 20, Receiver())
    assert code == 0
    assert said == ["knock", "knock", "default", {"READY": "1", "STATUS": json.dumps(unused)}, {"STATUS": json.dumps(used)}, {"STATUS": json.dumps(unused)}]


def test_a_receiver_that_falls_over_is_a_failure_so_systemd_restarts_it(monkeypatch):
    assert run_watch(monkeypatch, [state(True)] * 6, Receiver(ends_at=3))[0] == 1
    assert run_watch(monkeypatch, [state(True)] * 3 + [None], Receiver())[0] == 1
