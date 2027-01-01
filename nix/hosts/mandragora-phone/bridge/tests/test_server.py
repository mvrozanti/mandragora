import email
import email.message
import email.policy
import json
import os
import subprocess
import sys
import socketserver
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import cast

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import server

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


class Players:
    def __init__(self, folder: Path):
        self.log = folder / "calls"
        self.output = folder / "output"
        self.output.write_text("")

    def __call__(self, *rows: tuple[str, ...]) -> None:
        self.output.write_text("".join("\t".join(row) + "\n" for row in rows))

    def calls(self) -> list[str]:
        return self.log.read_text().splitlines() if self.log.exists() else []


@pytest.fixture
def playerctl(tmp_path, monkeypatch) -> Players:
    players = Players(tmp_path)
    script = tmp_path / "playerctl"
    script.write_text(f'#!/bin/sh\necho "$@" >> {players.log}\ncat {players.output}\n')
    script.chmod(0o755)
    monkeypatch.setattr(server, "PLAYERCTL", str(script))
    monkeypatch.setattr(server.time, "sleep", lambda seconds: None)
    return players


class SttServer(ThreadingHTTPServer):
    seen: list[tuple[str, bytes]]
    reply: tuple[int, dict]


class FakeStt(BaseHTTPRequestHandler):
    def do_GET(self):
        owner = cast(SttServer, self.server)
        owner.seen.append(("GET " + self.path, b""))
        data = json.dumps({"model_loaded": True, "gpu_lock_holder": None}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        owner = cast(SttServer, self.server)
        body = self.rfile.read(int(self.headers["Content-Length"]))
        owner.seen.append((self.headers["Content-Type"], body))
        status, payload = owner.reply
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):
        return


@pytest.fixture
def stt(monkeypatch):
    fake = SttServer(("127.0.0.1", 0), FakeStt)
    fake.seen = []
    fake.reply = (200, {"text": "  hello there  ", "language": "en", "duration": 1.5})
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    monkeypatch.setattr(server, "STT_URL", f"http://127.0.0.1:{fake.server_port}/transcribe")
    yield fake
    fake.shutdown()


@pytest.fixture(autouse=True)
def forward(tmp_path, monkeypatch) -> Path:
    log = tmp_path / "forward-changed"
    monkeypatch.setattr(server, "FORWARD_FILE", tmp_path / "forward.json")
    monkeypatch.setattr(server, "FORWARD_CHANGED", ["sh", "-c", f"echo changed >> {log}"])
    return log


@pytest.fixture
def bridge():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


def fetch(url, data=None, headers=None):
    request = urllib.request.Request(url, data=data, headers=headers or {}, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read())


def test_micros_to_seconds():
    assert server.micros_to_seconds("13567000012") == pytest.approx(13567.000012)
    assert server.micros_to_seconds("") == 0.0
    assert server.micros_to_seconds("abc") == 0.0


def test_media_art_path_accepts_only_small_local_images(tmp_path, monkeypatch):
    image = tmp_path / "cover.png"
    image.write_bytes(PNG)
    assert server.media_art_path(f"file://{image}") == image
    assert server.media_art_path(f"https://example.org/{image.name}") is None
    other = tmp_path / "notes.txt"
    other.write_text("x")
    assert server.media_art_path(f"file://{other}") is None
    assert server.media_art_path(f"file://{tmp_path}/missing.png") is None
    monkeypatch.setattr(server, "MEDIA_ART_MAX", 4)
    assert server.media_art_path(f"file://{image}") is None


def test_media_state_hides_mirrors_and_stopped_players(playerctl, tmp_path):
    art = tmp_path / "thumb.png"
    art.write_bytes(PNG)
    playerctl(
        ("mpd", "Playing", "song", "artist", "", "", "", ""),
        ("playerctld", "Playing", "proxy", "", "", "", "", ""),
        ("vlc.instance_9", "Stopped", "old", "", "", "", "", ""),
        ("mpv", "Paused", "clip", "", "file:///x.mkv", "5000000", "60000000", ""),
        ("firefox.instance_1_2", "Playing", "video", "chan", "https://www.youtube.com/watch?v=x", "1500000", "3000000", f"file://{art}"),
    )
    players = server.media_state()["players"]
    assert [p["player"] for p in players] == ["firefox.instance_1_2", "mpv"]
    video, clip = players
    assert video["source"] == "YouTube"
    assert video["position"] == pytest.approx(1.5)
    assert video["length"] == pytest.approx(3.0)
    assert video["art"] == "thumb.png"
    assert clip["source"] == "mpv"
    assert clip["art"] == ""


def test_media_action_validates_and_runs(playerctl):
    with pytest.raises(ValueError):
        server.media_action({"player": "firefox", "action": "rm"})
    with pytest.raises(ValueError):
        server.media_action({"player": "a; reboot", "action": "pause"})
    with pytest.raises(ValueError):
        server.media_action({"player": "firefox", "action": "seek"})
    server.media_action({"player": "firefox.instance_1_2", "action": "seek", "position": -3})
    server.media_action({"player": "firefox.instance_1_2", "action": "pause"})
    calls = playerctl.calls()
    assert "-p firefox.instance_1_2 position 0.000" in calls
    assert "-p firefox.instance_1_2 pause" in calls


def test_media_art_reads_the_players_image(playerctl, tmp_path):
    art = tmp_path / "a.png"
    art.write_bytes(PNG)
    (tmp_path / "output").write_text(f"file://{art}\n")
    assert server.media_art("firefox.instance_1_2") == (PNG, "image/png")
    assert server.media_art("playerctld") is None
    assert server.media_art("bad name") is None


def test_transcribe_forwards_audio_as_multipart(stt):
    result = server.transcribe_audio(b"AUDIO", "audio/mp4")
    assert (result["text"], result["language"], result["duration"], result["task"]) == ("hello there", "en", 1.5, "transcribe")
    content_type, body = stt.seen[0]
    assert content_type.startswith("multipart/form-data; boundary=")
    assert b'name="audio"; filename="speech.m4a"' in body
    assert b"\r\n\r\nAUDIO\r\n" in body
    assert b'name="task"\r\n\r\ntranscribe\r\n' in body
    assert b'name="language"' not in body


def test_transcribe_passes_task_and_language_and_refuses_odd_ones(stt):
    server.transcribe_audio(b"AUDIO", "audio/mp4", "translate", "pt")
    _, body = stt.seen[0]
    assert b'name="task"\r\n\r\ntranslate\r\n' in body
    assert b'name="language"\r\n\r\npt\r\n' in body
    with pytest.raises(ValueError, match="task"):
        server.transcribe_audio(b"AUDIO", "audio/mp4", "summarize")
    with pytest.raises(ValueError, match="language"):
        server.transcribe_audio(b"AUDIO", "audio/mp4", "transcribe", "pt\r\nx")


def test_transcribe_reports_why_it_failed(stt, monkeypatch):
    with pytest.raises(ValueError):
        server.transcribe_audio(b"", "audio/mp4")
    stt.reply = (503, {"detail": "gpu busy: ollama"})
    with pytest.raises(OSError, match="gpu busy: ollama"):
        server.transcribe_audio(b"AUDIO", "audio/mp4")
    monkeypatch.setattr(server, "STT_URL", "http://127.0.0.1:9/transcribe")
    with pytest.raises(OSError, match="not running"):
        server.transcribe_audio(b"AUDIO", "audio/mp4")


def test_paths_never_leave_the_music_folder(tmp_path, monkeypatch):
    (tmp_path / "a").mkdir()
    song = tmp_path / "a" / "s.mp3"
    song.write_bytes(b"x")
    (tmp_path / "a" / "notes.txt").write_text("x")
    monkeypatch.setattr(server, "MUSIC_DIR", tmp_path)
    assert server.music_path("a/s.mp3") == song
    for bad in ("../etc/passwd", "a/notes.txt", "a/missing.mp3", "/etc/hostname"):
        with pytest.raises(ValueError):
            server.music_path(bad)
    assert server.safe_track("a/s.mp3") == song
    assert server.safe_track("../outside.mp3") is None


def test_the_music_index_lists_what_the_phone_mirrors(bridge, tmp_path, monkeypatch):
    for rel, data in (("b/two.flac", b"22"), ("a/one.mp3", b"1"), ("a/one.lrc", b"[00:01]x"), ("a/cover.jpg", b"j"), ("a/.one.mp3.part", b"p"), (".viz/stem.mp3", b"v"), (".lyrics/x.lrc", b"l")):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes(data)
    os.utime(tmp_path / "a" / "one.mp3", (1700000000, 1700000000))
    (tmp_path / "a" / "elsewhere.mp3").symlink_to(tmp_path / "b" / "two.flac")
    monkeypatch.setattr(server, "MUSIC_DIR", tmp_path)
    status, body = fetch(f"{bridge}/api/music/index")
    assert status == 200
    assert [row[:2] for row in body["files"]] == [["a/one.lrc", 8], ["a/one.mp3", 1], ["b/two.flac", 2]]
    assert body["files"][1][2] == 1700000000
    status, again = fetch(f"{bridge}/api/music/index?have={body['version']}")
    assert again == {"version": body["version"], "unchanged": True}
    (tmp_path / "b" / "two.flac").write_bytes(b"333")
    status, changed = fetch(f"{bridge}/api/music/index?have={body['version']}")
    assert changed["version"] != body["version"] and changed["files"][2][:2] == ["b/two.flac", 3]
    assert server.music_path("a/one.lrc") == tmp_path / "a" / "one.lrc"


def test_retag_song_rewrites_the_tag_and_updates_mpd(tmp_path, monkeypatch):
    song = tmp_path / "a" / "s.mp3"
    song.parent.mkdir(parents=True)
    song.write_bytes(b"audio")
    monkeypatch.setattr(server, "MUSIC_DIR", tmp_path)
    calls = []

    class Run:
        returncode = 0
        stderr = ""

    def fake_run(cmd, *args, **kwargs):
        calls.append(cmd)
        Path(cmd[-1]).write_bytes(b"tagged")
        return Run

    monkeypatch.setattr(server.subprocess, "run", fake_run)
    updated = []
    monkeypatch.setattr(server, "mpd_update", updated.append)

    result = server.retag_song({"file": "a/s.mp3", "field": "artist", "value": "  Someone  "})
    assert result == {"ok": True, "field": "artist", "value": "Someone"}
    assert calls and calls[0][-1] == str(song.with_name("s.retag.mp3"))
    assert "artist=Someone" in calls[0]
    assert song.read_bytes() == b"tagged"
    assert updated == ["a/s.mp3"]


def test_retag_song_refuses_unknown_fields_and_non_audio(tmp_path, monkeypatch):
    song = tmp_path / "a" / "s.mp3"
    song.parent.mkdir(parents=True)
    song.write_bytes(b"audio")
    monkeypatch.setattr(server, "MUSIC_DIR", tmp_path)
    with pytest.raises(ValueError):
        server.retag_song({"file": "a/s.mp3", "field": "album", "value": "x"})
    with pytest.raises(ValueError):
        server.retag_song({"file": "../x.mp3", "field": "title", "value": "x"})
    (tmp_path / "a" / "s.lrc").write_text("[00:01]x")
    with pytest.raises(ValueError):
        server.retag_song({"file": "a/s.lrc", "field": "title", "value": "x"})


def test_the_kill_list_never_offers_the_session_core():
    for unit in ("phone-bridge.service", "pipewire.service", "dbus.socket", "app-hyprland-1.scope", "session.slice/x"):
        assert server.protected_unit(unit)
    assert not server.protected_unit("app-firefox-123.scope")


def test_unit_names_read_as_people_would():
    assert server.unit_kind("tmux-spawn-abc.scope") == "tmux pane"
    assert server.unit_kind("kitty-12.scope") == "kitty window"
    assert server.unit_kind("mpd.service") == "service"
    assert server.unit_kind("app-firefox-1.scope") == "app"
    assert server.unit_kind("run-u5.scope") == "scope"
    assert server.unit_title("app-org.mozilla.firefox-123.scope") == "firefox"
    assert server.unit_title("mpd.service") == "mpd"
    assert server.unit_title("app-whatsapp-web-4002317.scope") == "whatsapp-web"


def fake_unit(path: Path, anon: int, file: int = 0, shmem: int = 0, swap: int = 0, procs: str = "") -> Path:
    path.mkdir(parents=True)
    (path / "memory.stat").write_text(f"anon {anon}\nfile {file}\nkernel 4096\nshmem {shmem}\n")
    (path / "memory.swap.current").write_text(f"{swap}\n")
    (path / "cgroup.procs").write_text(procs)
    (path / "cpu.stat").write_text("usage_usec 0\n")
    (path / "cgroup.kill").write_text("")
    return path


@pytest.fixture
def cgroups(tmp_path, monkeypatch) -> Path:
    user = tmp_path / "user-1000.slice"
    manager = user / "user@1000.service"
    fake_unit(manager / "app.slice" / "app-firefox-123.scope", anon=3 << 30, file=200 << 20, swap=500 << 20)
    fake_unit(manager / "tmux-spawn-abc.scope", anon=0, file=1536 << 20, procs=f"{os.getpid()}\n")
    fake_unit(manager / "app.slice" / "pipewire.service", anon=4 << 30)
    fake_unit(manager / "app.slice" / "meme-web.service", anon=400 << 20, shmem=100 << 20, file=300 << 20, swap=100 << 20)
    fake_unit(user / "session-2.scope", anon=1 << 30, file=2 << 30, swap=50 << 20)
    monkeypatch.setattr(server, "CGROUP_ROOT", manager)
    monkeypatch.setattr(server, "SESSION_ROOT", user)
    monkeypatch.setattr(server, "cpu_last", {})
    return manager


def test_the_memory_view_ranks_what_cannot_be_dropped(cgroups):
    hogs = server.load_state()["hogs"]
    by_id = {h["id"]: h for h in hogs}
    assert [h["id"] for h in hogs][:3] == ["app.slice/app-firefox-123.scope", "session:session-2.scope", "app.slice/meme-web.service"]
    firefox = by_id["app.slice/app-firefox-123.scope"]
    assert (firefox["name"], firefox["kind"], firefox["mem"], firefox["swap"], firefox["cache"], firefox["killable"], firefox["cpu"]) == ("firefox", "app", 3 << 30, 500 << 20, 200 << 20, True, 0)
    meme = by_id["app.slice/meme-web.service"]
    assert (meme["mem"], meme["cache"]) == (500 << 20, 200 << 20)
    pane = by_id["tmux-spawn-abc.scope"]
    assert (pane["mem"], pane["cache"], pane["kind"]) == (0, 1536 << 20, "tmux pane")
    assert hogs[-1]["id"] == "tmux-spawn-abc.scope"
    assert not any("pipewire" in h["id"] for h in hogs)


def test_the_desktop_session_is_shown_but_never_killable(cgroups):
    session = next(h for h in server.load_state()["hogs"] if h["unit"] == "session-2.scope")
    assert (session["kind"], session["killable"], session["mem"]) == ("desktop session", False, 1 << 30)
    with pytest.raises(ValueError):
        server.kill_unit({"id": session["id"]})
    with pytest.raises(ValueError):
        server.kill_unit({"id": "../session-2.scope"})
    assert (cgroups.parent / "session-2.scope" / "cgroup.kill").read_text() == ""


def test_killing_an_app_scope_names_the_app(cgroups):
    result = server.kill_unit({"id": "app.slice/app-firefox-123.scope"})
    assert result == {"killed": "app.slice/app-firefox-123.scope", "name": "firefox", "procs": 0}
    assert (cgroups / "app.slice" / "app-firefox-123.scope" / "cgroup.kill").read_text() == "1"
    with pytest.raises(ValueError):
        server.kill_unit({"id": "app.slice/pipewire.service"})


def test_lyrics_and_quoting():
    assert server.parse_lrc("[00:01.50] one\nnoise\n[1:02]two") == [{"t": 1.5, "x": "one"}, {"t": 62.0, "x": "two"}]
    assert server.mpd_quote('a "b" \\c') == '"a \\"b\\" \\\\c"'
    assert server.sniff_image(b"\xff\xd8rest") == "image/jpeg"
    assert server.sniff_image(PNG) == "image/png"
    assert server.sniff_image(b"RIFF\x00\x00\x00\x00WEBPxx") == "image/webp"
    assert server.sniff_image(b"??") == "application/octet-stream"


def test_a_phone_lease_lapses_without_heartbeats(monkeypatch):
    monkeypatch.setattr(server.time, "time", lambda: 1000.0)
    assert server.phone_lease_live({"owner": "phone", "heartbeat": 1000 - server.PHONE_LEASE_TTL + 1}, None)
    assert not server.phone_lease_live({"owner": "phone", "heartbeat": 1000 - server.PHONE_LEASE_TTL - 1}, None)
    assert not server.phone_lease_live({"owner": "desk", "heartbeat": 1000}, None)
    assert not server.phone_lease_live({"owner": "phone", "heartbeat": 1000}, {"playing": True})


def test_only_the_device_that_took_the_music_moves_the_lease(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "LEASE_FILE", tmp_path / "lease.json")
    monkeypatch.setattr(server, "STATE_DIR", tmp_path)
    monkeypatch.setattr(server, "mpd_now", lambda: {"file": "desk.mp3", "elapsed": 5.0, "playing": False})
    monkeypatch.setattr(server, "safe_now", lambda: {"file": "desk.mp3", "elapsed": 5.0, "playing": False})
    tags = {"title": "t", "artist": "a", "duration": 100.0}
    taken = server.take_lease({"owner": "phone", "file": "mine.mp3", "elapsed": 1.0, "device": "phone-a", **tags})
    assert taken["device"] == "phone-a"
    stray = server.heartbeat({"file": "stray.mp3", "elapsed": 2504.8, "playing": False, "device": "emulator", **tags})
    assert (stray["file"], stray["elapsed"]) == ("mine.mp3", 1.0)
    assert server.heartbeat({"file": "old-build.mp3", "elapsed": 3.0, **tags})["file"] == "mine.mp3"
    moved = server.heartbeat({"file": "next.mp3", "elapsed": 7.0, "playing": True, "device": "phone-a", **tags})
    assert (moved["file"], moved["elapsed"], moved["device"]) == ("next.mp3", 7.0, "phone-a")
    assert server.read_lease()["file"] == "next.mp3"


def test_a_lease_from_before_devices_goes_to_the_first_device_that_beats(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "LEASE_FILE", tmp_path / "lease.json")
    monkeypatch.setattr(server, "STATE_DIR", tmp_path)
    monkeypatch.setattr(server, "safe_now", lambda: {"file": "desk.mp3", "elapsed": 5.0, "playing": False})
    tags = {"title": "t", "artist": "a", "duration": 100.0}
    server.write_lease({"owner": "phone", "file": "mine.mp3", "elapsed": 1.0, "playing": False, "since": 1.0})
    assert server.heartbeat({"file": "mine.mp3", "elapsed": 2.0, "device": "phone-a", **tags})["device"] == "phone-a"
    assert server.heartbeat({"file": "stray.mp3", "elapsed": 9.0, "device": "emulator", **tags})["file"] == "mine.mp3"


def test_http_media_and_transcribe(bridge, playerctl, stt):
    playerctl(("firefox.instance_1_2", "Playing", "video", "", "https://youtu.be/x", "", "", ""))
    status, body = fetch(f"{bridge}/api/media")
    assert status == 200
    assert body["players"][0]["source"] == "YouTube"
    status, body = fetch(f"{bridge}/api/media", json.dumps({"player": "x", "action": "nope"}).encode(), {"Content-Type": "application/json"})
    assert status == 400
    status, body = fetch(f"{bridge}/api/transcribe", b"AUDIO", {"Content-Type": "audio/mp4"})
    assert (status, body["text"]) == (200, "hello there")
    stt.reply = (503, {"detail": "gpu busy: x"})
    status, body = fetch(f"{bridge}/api/transcribe", b"AUDIO", {"Content-Type": "audio/mp4"})
    assert (status, body["error"]) == (503, "gpu busy: x")
    status, _ = fetch(f"{bridge}/api/nothing-here")
    assert status == 404


def test_http_refuses_oversized_audio(bridge, monkeypatch):
    monkeypatch.setattr(server, "STT_MAX", 3)
    status, body = fetch(f"{bridge}/api/transcribe", b"AUDIO", {"Content-Type": "audio/mp4"})
    assert (status, body["error"]) == (400, "audio too long")


JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32
PHOTO = b"car photo bytes" * 100
PHOTO_SHA = server.hashlib.sha256(PHOTO).hexdigest()


@pytest.fixture
def media_dir(tmp_path, monkeypatch):
    folder = tmp_path / "phone-media"
    monkeypatch.setattr(server, "PHONE_MEDIA_DIR", folder)
    monkeypatch.setattr(server, "PHONE_MEDIA_PEERS", "127.0.0.1")
    return folder


def post_json(url, payload):
    return fetch(url, json.dumps(payload).encode(), {"Content-Type": "application/json"})


def index(bridge, *ids):
    items = [{"id": i, "name": f"{i}.jpg", "path": "DCIM/Camera/", "kind": "image", "mime": "image/jpeg", "size": len(PHOTO), "taken": 1, "junk": "x"} for i in ids]
    return post_json(f"{bridge}/api/phone/media/index", {"items": items})


def upload(bridge, mid, data, sha):
    return fetch(f"{bridge}/api/phone/media/file?id={mid}", data, {"Content-Type": "application/octet-stream", "X-Sha256": sha})


def test_media_ids_are_digits_only():
    assert server.media_ids(["1", 2, "1"]) == ["1", "2"]
    assert server.media_ids(None) == []
    for bad in (["../x"], ["1;rm"], "12", [""]):
        with pytest.raises(ValueError):
            server.media_ids(bad)


def test_phone_media_moves_a_photo_end_to_end(bridge, media_dir):
    status, jobs = index(bridge, "7", "8")
    assert (status, jobs) == (200, {"thumbs": [], "pull": [], "remove": [], "reindex": False})
    assert "junk" not in server.media_index_items()["7"]

    status, body = post_json(f"{bridge}/api/phone/media/request", {"thumbs": ["7"], "pull": ["7"]})
    assert status == 200
    assert body["jobs"]["thumbs"] == ["7"] and body["jobs"]["pull"] == ["7"]
    status, jobs = fetch(f"{bridge}/api/phone/media/jobs")
    assert jobs == {"thumbs": ["7"], "pull": ["7"], "remove": [], "reindex": False}

    status, _ = fetch(f"{bridge}/api/phone/media/thumb?id=7", b"not a jpeg", {"Content-Type": "image/jpeg"})
    assert status == 400
    status, _ = fetch(f"{bridge}/api/phone/media/thumb?id=7", JPEG, {"Content-Type": "image/jpeg"})
    assert status == 200
    with urllib.request.urlopen(f"{bridge}/api/phone/media/thumb?id=7") as response:
        assert response.read() == JPEG

    status, body = post_json(f"{bridge}/api/phone/media/request", {"remove": ["7"]})
    assert status == 400 and "not held" in body["error"]

    status, _ = upload(bridge, "7", PHOTO, "0" * 64)
    assert status == 400
    assert not (media_dir / "held" / "7").exists()
    status, body = upload(bridge, "7", PHOTO, PHOTO_SHA)
    assert (status, body["sha256"]) == (200, PHOTO_SHA)
    with urllib.request.urlopen(f"{bridge}/api/phone/media/held?id=7") as response:
        assert response.read() == PHOTO

    status, body = post_json(f"{bridge}/api/phone/media/request", {"remove": ["7"], "pull": ["7"]})
    assert body["jobs"] == {"thumbs": [], "pull": [], "remove": {"7": PHOTO_SHA}}
    assert body["held"][0]["name"] == "7.jpg"
    status, jobs = fetch(f"{bridge}/api/phone/media/jobs")
    assert jobs["remove"] == [{"id": "7", "sha256": PHOTO_SHA}]

    status, body = post_json(f"{bridge}/api/phone/media/release", {"ids": ["7"]})
    assert body["released"] == []
    status, _ = post_json(f"{bridge}/api/phone/media/report", {"id": "7", "job": "remove"})
    assert status == 200
    log = [json.loads(line) for line in (media_dir / "removed.jsonl").read_text().splitlines()]
    assert [(e["id"], e["outcome"], e["name"]) for e in log] == [("7", "removed", "7.jpg")]
    status, body = post_json(f"{bridge}/api/phone/media/release", {"ids": ["7"]})
    assert body["released"] == ["7"]
    status, body = fetch(f"{bridge}/api/phone/media")
    assert body["held"] == [] and body["seen"] is not None and body["thumbs"] == ["7"]


def test_phone_media_failures_stop_retries_and_gone_items_leave_the_queue(bridge, media_dir):
    index(bridge, "1", "2", "3")
    post_json(f"{bridge}/api/phone/media/request", {"pull": ["1", "2"], "thumbs": ["3"]})
    status, _ = post_json(f"{bridge}/api/phone/media/report", {"id": "1", "job": "pull", "error": "permission denied"})
    assert status == 200
    status, body = fetch(f"{bridge}/api/phone/media")
    assert body["jobs"]["pull"] == ["2"]
    assert body["failed"]["1"]["error"] == "permission denied"
    status, _ = post_json(f"{bridge}/api/phone/media/report", {"id": "1", "job": "nope"})
    assert status == 400

    upload(bridge, "2", PHOTO, PHOTO_SHA)
    post_json(f"{bridge}/api/phone/media/request", {"remove": ["2"]})
    status, jobs = index(bridge, "1")
    assert jobs == {"thumbs": [], "pull": [], "remove": [], "reindex": False}
    log = [json.loads(line) for line in (media_dir / "removed.jsonl").read_text().splitlines()]
    assert [(e["id"], e["outcome"]) for e in log] == [("2", "gone")]

    status, _ = post_json(f"{bridge}/api/phone/media/index", {"items": "nope"})
    assert status == 400
    status, _ = fetch(f"{bridge}/api/phone/media/thumb?id=99")
    assert status == 404
    status, _ = fetch(f"{bridge}/api/phone/media/held?id=99")
    assert status == 404
    status, _ = fetch(f"{bridge}/api/phone/media/held?id=../x")
    assert status == 400


def test_phone_media_removes_what_the_desktop_archived(bridge, media_dir):
    index(bridge, "5")
    status, body = post_json(f"{bridge}/api/phone/media/request", {"archived": {"5": "nope"}})
    assert status == 400
    status, body = post_json(f"{bridge}/api/phone/media/request", {"archived": {"../5": PHOTO_SHA}})
    assert status == 400
    status, body = post_json(f"{bridge}/api/phone/media/request", {"archived": {"5": PHOTO_SHA}})
    assert status == 200 and body["jobs"]["remove"] == {"5": PHOTO_SHA}
    status, jobs = fetch(f"{bridge}/api/phone/media/jobs")
    assert jobs["remove"] == [{"id": "5", "sha256": PHOTO_SHA}]


def test_only_the_phone_sends_media(bridge, media_dir, monkeypatch):
    status, jobs = fetch(f"{bridge}/api/phone/media/jobs")
    assert (status, jobs["reindex"]) == (200, True)
    monkeypatch.setattr(server, "PHONE_MEDIA_PEERS", "100.64.0.9")
    for path in ("index", "report"):
        status, body = post_json(f"{bridge}/api/phone/media/{path}", {"items": []})
        assert (status, body["error"]) == (403, "only the phone sends its media")
    status, _ = fetch(f"{bridge}/api/phone/media/jobs")
    assert status == 403
    status, _ = upload(bridge, "7", PHOTO, PHOTO_SHA)
    assert status == 403
    status, _ = fetch(f"{bridge}/api/phone/media")
    assert status == 200
    status, _ = post_json(f"{bridge}/api/phone/media/request", {"thumbs": []})
    assert status == 200


def test_media_peers_default_to_the_phone_on_the_tailnet(tmp_path, monkeypatch):
    tailnet = tmp_path / "tailnet.json"
    tailnet.write_text(json.dumps({"phone": {"ip": "100.64.0.5"}}))
    monkeypatch.setattr(server, "TAILNET_JSON", str(tailnet))
    monkeypatch.setattr(server, "PHONE_MEDIA_PEERS", None)
    assert server.media_peers() == {"100.64.0.5"}
    assert server.media_from_phone("/api/phone/media/thumb", "GET", "127.0.0.1")
    assert not server.media_from_phone("/api/phone/media/thumb", "POST", "127.0.0.1")
    assert server.media_from_phone("/api/phone/media/index", "POST", "100.64.0.5")


@pytest.fixture
def money_menu(tmp_path, monkeypatch) -> Path:
    output = tmp_path / "keys.json"
    script = tmp_path / "money-menu"
    script.write_text(f'#!/bin/sh\n[ "$1" = keys ] || exit 2\ncat {output}\n')
    script.chmod(0o755)
    monkeypatch.setattr(server, "MONEY_MENU", str(script))
    return output


def test_only_the_phone_reads_the_wallet_keys(bridge, money_menu, monkeypatch):
    money_menu.write_text(json.dumps([
        {"label": "jade", "kind": "single-sig zpub", "value": "zpub-fake", "extra": 1},
        {"label": "evm", "kind": "EVM address", "value": "0x" + "ab" * 20},
        {"label": "broken", "kind": "EVM address", "value": None},
        "junk",
    ]))
    monkeypatch.setattr(server, "PHONE_MEDIA_PEERS", "127.0.0.1")
    status, body = fetch(f"{bridge}/api/money/keys")
    assert status == 200
    assert body == {"keys": [
        {"label": "jade", "kind": "single-sig zpub", "value": "zpub-fake"},
        {"label": "evm", "kind": "EVM address", "value": "0x" + "ab" * 20},
    ]}
    monkeypatch.setattr(server, "PHONE_MEDIA_PEERS", "100.64.0.9")
    status, body = fetch(f"{bridge}/api/money/keys")
    assert (status, body) == (403, {"error": "only the phone reads the wallet keys"})
    status, _ = fetch(f"{bridge}/healthz")
    assert status == 200


def test_wallet_keys_say_so_when_the_desktop_cannot_read_them(bridge, money_menu, monkeypatch):
    monkeypatch.setattr(server, "PHONE_MEDIA_PEERS", "127.0.0.1")
    money_menu.write_text("not json")
    status, body = fetch(f"{bridge}/api/money/keys")
    assert (status, body["keys"]) == (503, [])
    monkeypatch.setattr(server, "MONEY_MENU", str(money_menu.parent / "missing"))
    status, body = fetch(f"{bridge}/api/money/keys")
    assert (status, body["error"]) == (503, "the desktop could not read the wallet keys")


def test_stt_proxy_passes_only_status_and_warmup(bridge, stt, monkeypatch):
    monkeypatch.setattr(server, "STT_BASE", f"http://127.0.0.1:{stt.server_port}")
    status, body = fetch(f"{bridge}/api/stt/status")
    assert (status, body["model_loaded"]) == (200, True)
    assert stt.seen[-1][0] == "GET /status"
    status, _ = fetch(f"{bridge}/api/stt/warmup", b"")
    assert status == 200
    status, body = fetch(f"{bridge}/api/stt/transcribe", b"AUDIO", {"Content-Type": "audio/mp4"})
    assert status == 400
    status, _ = fetch(f"{bridge}/api/stt/../etc")
    assert status == 400
    monkeypatch.setattr(server, "STT_BASE", "http://127.0.0.1:9")
    status, body = fetch(f"{bridge}/api/stt/status")
    assert (status, body["error"]) == (503, "speech-to-text is not running on the desktop")


def test_stt_proxy_passes_the_desktop_voice(bridge, stt, monkeypatch):
    monkeypatch.setattr(server, "STT_BASE", f"http://127.0.0.1:{stt.server_port}")
    status, _ = fetch(f"{bridge}/api/stt/voices")
    assert (status, stt.seen[-1][0]) == (200, "GET /voices")
    stt.reply = (200, {"ok": True})
    said = json.dumps({"text": "oi", "voice": "calm", "language": "pt"}).encode()
    status, _ = fetch(f"{bridge}/api/stt/speak", said, {"Content-Type": "application/json"})
    assert (status, stt.seen[-1]) == (200, ("application/json", said))


def test_stt_resident_counts_the_voice_it_carries():
    procs = [{"unit": "stt-core.service", "mem": 3}, {"unit": "speech-core.service", "mem": 4}, {"unit": "", "mem": 9}]
    assert server.stt_resident({"model_loaded": False, "speech_loaded": None}, procs) is None
    both = {"model_loaded": True, "speech_loaded": "chatterbox", "config": {"model": "large-v3"}}
    assert server.stt_resident(both, procs) == {"kind": "stt", "name": "stt-core · large-v3 + chatterbox voice", "mem": 7}
    voice = server.stt_resident({"model_loaded": False, "speech_loaded": "qwen"}, procs)
    assert voice is not None and voice["name"] == "stt-core · qwen voice"


def test_transcribe_route_reads_task_and_language(bridge, stt):
    status, body = fetch(f"{bridge}/api/transcribe?task=translate&language=pt", b"AUDIO", {"Content-Type": "audio/mp4"})
    assert (status, body["task"]) == (200, "translate")
    status, body = fetch(f"{bridge}/api/transcribe?task=nope", b"AUDIO", {"Content-Type": "audio/mp4"})
    assert status == 400


@pytest.fixture
def inbox(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "INBOX_FILE", tmp_path / "inbox.json")
    monkeypatch.setattr(server, "inbox_data", {"items": [], "next": 1, "read": 0})
    return tmp_path / "inbox.json"


def test_inbox_keeps_reads_and_drops_items(bridge, inbox):
    status, body = post_json(f"{bridge}/api/inbox", {"source": "watch", "title": "fired", "text": "a thing happened", "level": "alert", "ref": {"event": 7}})
    assert (status, body["id"]) == (200, 1)
    post_json(f"{bridge}/api/inbox", {"text": "plain note"})
    status, view = fetch(f"{bridge}/api/inbox?after=0")
    assert [item["id"] for item in view["items"]] == [1, 2]
    assert view["items"][0]["level"] == "alert" and view["items"][1]["title"] == "mandragora"
    assert json.loads(inbox.read_text())["next"] == 3
    status, body = post_json(f"{bridge}/api/inbox/read", {"upTo": 99})
    assert body["read"] == 2
    status, body = post_json(f"{bridge}/api/inbox/drop", {"id": 1})
    assert body["left"] == 1
    status, body = post_json(f"{bridge}/api/inbox/drop", {"upTo": 2})
    assert body["left"] == 0
    server.inbox_data.update({"items": [], "next": 1, "read": 0})
    server.inbox_load()
    assert server.inbox_data["next"] == 3 and server.inbox_data["read"] == 2


def test_inbox_passes_a_siren_on_to_the_phone(bridge, inbox):
    status, _ = post_json(f"{bridge}/api/inbox", {"source": "watch", "text": "nuclear alarm", "level": "siren", "ref": {"event": 9}})
    assert status == 200
    assert fetch(f"{bridge}/api/inbox?after=0")[1]["items"][0]["level"] == "siren"


def test_inbox_refuses_bad_posts_and_long_polls_until_something_arrives(bridge, inbox):
    assert post_json(f"{bridge}/api/inbox", {"text": "  "})[0] == 400
    assert post_json(f"{bridge}/api/inbox", {"text": "x", "level": "loud"})[0] == 400
    assert post_json(f"{bridge}/api/inbox", {"text": "x", "ref": {"big": "y" * 600}})[0] == 400
    started = time.monotonic()
    threading.Timer(0.3, lambda: server.inbox_post({"text": "late"})).start()
    status, view = fetch(f"{bridge}/api/inbox?after=0&wait=5")
    assert status == 200 and view["items"][0]["text"] == "late"
    assert time.monotonic() - started < 4


def test_inbox_long_poll_wakes_when_a_new_build_is_published(bridge, inbox, tmp_path, monkeypatch):
    meta = tmp_path / "app.json"
    monkeypatch.setattr(server, "APP_META", meta)
    monkeypatch.setattr(server, "INBOX_SLICE", 0.1)
    monkeypatch.setattr(server, "app_seen", {"mtime": None, "code": 0})
    meta.write_text(json.dumps({"versionCode": 5}))
    status, view = fetch(f"{bridge}/api/inbox?after=0")
    assert (status, view["app"]) == (200, 5)
    started = time.monotonic()
    threading.Timer(0.3, lambda: meta.write_text(json.dumps({"versionCode": 6}))).start()
    status, view = fetch(f"{bridge}/api/inbox?after=0&wait=5&app=5")
    assert (status, view["app"], view["items"]) == (200, 6, [])
    assert time.monotonic() - started < 3
    started = time.monotonic()
    status, view = fetch(f"{bridge}/api/inbox?after=0&wait=1&app=6")
    assert view["app"] == 6 and time.monotonic() - started >= 0.9


def test_inbox_long_poll_wakes_when_phone_notifications_are_switched(bridge, inbox, monkeypatch):
    monkeypatch.setattr(server, "INBOX_SLICE", 0.1)
    monkeypatch.setattr(server, "PHONE_MEDIA_PEERS", "127.0.0.1")
    status, view = fetch(f"{bridge}/api/inbox?after=0")
    assert (status, view["forward"]) == (200, True)
    started = time.monotonic()
    threading.Timer(0.3, lambda: server.FORWARD_FILE.write_text(json.dumps({"on": False}))).start()
    status, view = fetch(f"{bridge}/api/inbox?after=0&wait=5&forward=1")
    assert (status, view["forward"], view["items"]) == (200, False, [])
    assert time.monotonic() - started < 3
    monkeypatch.setattr(server, "INBOX_SLICE", 30.0)
    started = time.monotonic()
    threading.Timer(0.3, lambda: server.forward_set({"on": True})).start()
    status, view = fetch(f"{bridge}/api/inbox?after=0&wait=5&forward=0")
    assert view["forward"] is True and time.monotonic() - started < 3
    started = time.monotonic()
    status, view = fetch(f"{bridge}/api/inbox?after=0&wait=1&forward=1")
    assert view["forward"] is True and time.monotonic() - started >= 0.9


def test_watch_proxy_only_forwards_watchs_api(bridge):
    status, body = fetch(f"{bridge}/api/watch/admin/secrets")
    assert (status, body["error"]) == (400, "only watch's api is proxied")
    status, _ = fetch(f"{bridge}/api/watch/api/../../etc")
    assert status == 400


def test_only_watch_may_ask_the_model_and_a_busy_gpu_is_said(bridge, monkeypatch, tmp_path):
    asked = []

    class Helper(socketserver.StreamRequestHandler):
        def handle(self):
            asked.append(json.loads(self.rfile.read()))
            if len(asked) < 3:
                self.wfile.write([b'{"status": 200, "text": "{}"}', b'{"status": 409, "error": "busy with a game"}'][len(asked) - 1])

    helper = socketserver.UnixStreamServer(str(tmp_path / "socket"), Helper)
    threading.Thread(target=helper.serve_forever, daemon=True).start()
    monkeypatch.setattr(server, "COMPLETE_SOCKET", str(tmp_path / "socket"))

    def ask():
        request = urllib.request.Request(f"{bridge}/api/complete", data=b'{"system": "s", "prompt": "p", "command": "x"}')
        try:
            with urllib.request.urlopen(request) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as err:
            return err.code, json.load(err)

    assert ask() == (200, {"text": "{}"})
    assert ask() == (409, {"error": "busy with a game"})
    assert ask()[0] == 503
    assert asked == [{"system": "s", "prompt": "p"}] * 3
    assert server.complete({"prompt": "p"}, "192.0.2.9")[0] == 403
    assert len(asked) == 3
    helper.shutdown()


def test_building_a_watch_from_a_sentence_gets_time_to_finish(monkeypatch):
    waits = {}

    class Conn:
        def __init__(self, host, addr, timeout=20):
            self.timeout = timeout

        def request(self, method, path, body=None, headers=None):
            waits[path] = self.timeout
            raise OSError("no network in tests")

        def close(self):
            pass

    monkeypatch.setattr(server, "PinnedHTTPS", Conn)
    monkeypatch.setattr(server, "vps_ip", lambda: "192.0.2.1")
    for rest in ("api/compose/quick", "api/watchers"):
        with pytest.raises(OSError):
            server.watch_call("POST", rest, "", b"{}")
    assert waits == {"/internal/api/compose/quick": 175, "/internal/api/watchers": 20}
def test_an_empty_file_is_still_a_file(bridge, media_dir):
    index(bridge, "3")
    empty = server.hashlib.sha256(b"").hexdigest()
    status, body = upload(bridge, "3", b"", empty)
    assert (status, body["sha256"]) == (200, empty)
    assert (media_dir / "held" / "3").read_bytes() == b""


@pytest.fixture
def systemctl(tmp_path, monkeypatch):
    log = tmp_path / "systemctl-calls"
    script = tmp_path / "systemctl"
    script.write_text(f'#!/bin/sh\necho "$@" >> {log}\n[ "$1" = poweroff ] && {{ echo "inhibited by backup" >&2; exit 1; }}\nexit 0\n')
    script.chmod(0o755)
    uptime = tmp_path / "uptime"
    uptime.write_text("93784.52 1000.00\n")
    monkeypatch.setattr(server, "SYSTEMCTL", str(script))
    monkeypatch.setattr(server, "UPTIME_FILE", str(uptime))
    monkeypatch.setattr(server, "SWITCH_LOCK", str(tmp_path / "switch.lock"))
    monkeypatch.setattr(server, "PHONE_MEDIA_PEERS", "127.0.0.1")
    return log


@pytest.fixture
def busctl(tmp_path, monkeypatch):
    log = tmp_path / "busctl-calls"
    state = tmp_path / "powered"
    state.write_text("b true\n")
    script = tmp_path / "busctl"
    script.write_text(
        f'#!/bin/sh\n'
        f'echo "$@" >> {log}\n'
        f'if [ "$1" = get-property ]; then cat {state}; exit 0; fi\n'
        f'if [ "$1" = set-property ]; then echo "b $7" > {state}; exit 0; fi\n'
        f'exit 1\n'
    )
    script.chmod(0o755)
    monkeypatch.setattr(server, "BUSCTL", str(script))
    return log, state


def test_power_reboots_through_systemctl_and_reports_failures(bridge, systemctl):
    status, body = fetch(f"{bridge}/api/power")
    assert (status, body) == (200, {"uptime": 93784.52, "switching": False})
    status, body = post_json(f"{bridge}/api/power", {"action": "reboot"})
    assert (status, body) == (200, {"action": "reboot"})
    status, body = post_json(f"{bridge}/api/power", {"action": "poweroff"})
    assert (status, body["error"]) == (503, "inhibited by backup")
    status, body = post_json(f"{bridge}/api/power", {"action": "suspend"})
    assert status == 400
    assert systemctl.read_text().splitlines() == ["reboot", "poweroff"]


def test_power_waits_for_a_running_switch(bridge, systemctl):
    import fcntl

    with open(server.SWITCH_LOCK, "w") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        status, body = fetch(f"{bridge}/api/power")
        assert body["switching"] is True
        status, body = post_json(f"{bridge}/api/power", {"action": "reboot"})
        assert (status, body["error"]) == (400, "a switch is running; try again when it ends")
    assert not systemctl.exists()


def test_only_the_phone_powers_the_desktop(bridge, systemctl, monkeypatch):
    monkeypatch.setattr(server, "PHONE_MEDIA_PEERS", "100.64.0.9")
    status, body = post_json(f"{bridge}/api/power", {"action": "reboot"})
    assert (status, body["error"]) == (403, "only the phone may power the desktop off")
    status, _ = fetch(f"{bridge}/api/power")
    assert status == 200
    assert not systemctl.exists()


def test_bluetooth_reports_and_toggles_the_adapter(bridge, busctl):
    log, state = busctl
    status, body = fetch(f"{bridge}/api/bluetooth")
    assert (status, body) == (200, {"on": True})
    status, body = post_json(f"{bridge}/api/bluetooth", {"on": False})
    assert (status, body) == (200, {"on": False})
    assert state.read_text().strip() == "b false"
    status, body = fetch(f"{bridge}/api/bluetooth")
    assert (status, body) == (200, {"on": False})
    status, body = post_json(f"{bridge}/api/bluetooth", {"on": 1})
    assert status == 400
    assert "set-property org.bluez /org/bluez/hci0 org.bluez.Adapter1 Powered b false" in log.read_text().splitlines()


@pytest.fixture
def mic_unit(tmp_path, monkeypatch):
    log, shown = tmp_path / "mic-calls", tmp_path / "mic-shown"
    shown.write_text("ActiveState=inactive\nStatusText=\n")
    heard = json.dumps({"receiving": True, "listeners": ["Audacity", "a = b"]})
    script = tmp_path / "mic-systemctl"
    script.write_text(
        f"#!/bin/sh\n"
        f'echo "$@" >> {log}\n'
        f'case "$2" in\n'
        f"  show) cat {shown} ;;\n"
        f"  start) [ -e {tmp_path}/broken ] && {{ echo 'no PipeWire' >&2; exit 1; }}\n"
        f"    printf '%s\\n' 'ActiveState=active' 'StatusText={heard}' > {shown} ;;\n"
        f"  stop) printf '%s\\n' 'ActiveState=inactive' 'StatusText=' > {shown} ;;\n"
        f"esac\n"
    )
    script.chmod(0o755)
    monkeypatch.setattr(server, "SYSTEMCTL", str(script))
    monkeypatch.setattr(server, "PHONE_MEDIA_PEERS", "127.0.0.1")
    return log, shown


MIC_OFF = {"on": False, "receiving": False, "listeners": []}


def test_the_microphone_starts_stops_and_says_who_records(bridge, mic_unit):
    log, _ = mic_unit
    assert fetch(f"{bridge}/api/mic") == (200, MIC_OFF)
    assert post_json(f"{bridge}/api/mic", {"on": True}) == (200, {"on": True, "receiving": True, "listeners": ["Audacity", "a = b"]})
    assert post_json(f"{bridge}/api/mic", {"on": False}) == (200, MIC_OFF)
    assert post_json(f"{bridge}/api/mic", {"on": "yes"})[0] == 400
    assert [line.split()[1] for line in log.read_text().splitlines()] == ["show", "start", "show", "stop", "show"]


def test_a_microphone_that_cannot_start_says_why(bridge, mic_unit, tmp_path):
    (tmp_path / "broken").touch()
    status, body = post_json(f"{bridge}/api/mic", {"on": True})
    assert (status, body["error"]) == (503, "no PipeWire")


def test_a_microphone_without_a_readable_status_is_on_and_silent(bridge, mic_unit):
    _, shown = mic_unit
    for text in ("", "starting", '{"receiving": 1, "listeners": "x"}'):
        shown.write_text(f"ActiveState=active\nStatusText={text}\n")
        assert fetch(f"{bridge}/api/mic") == (200, {"on": True, "receiving": False, "listeners": []})


def test_a_microphone_coming_back_after_a_crash_is_still_on(bridge, mic_unit):
    _, shown = mic_unit
    shown.write_text("ActiveState=activating\nStatusText=\n")
    assert fetch(f"{bridge}/api/mic") == (200, {"on": True, "receiving": False, "listeners": []})
    shown.write_text("ActiveState=failed\nStatusText=\n")
    assert fetch(f"{bridge}/api/mic") == (200, MIC_OFF)


def test_only_the_phone_switches_its_microphone(bridge, mic_unit, monkeypatch):
    monkeypatch.setattr(server, "PHONE_MEDIA_PEERS", "100.64.0.9")
    assert post_json(f"{bridge}/api/mic", {"on": True})[0] == 403
    assert fetch(f"{bridge}/api/mic")[0] == 200


SMI_XML = """<?xml version="1.0" ?>
<nvidia_smi_log>
  <gpu id="00000000:01:00.0">
    <product_name>NVIDIA GeForce RTX 5070 Ti</product_name>
    <fb_memory_usage><total>16303 MiB</total><used>10585 MiB</used></fb_memory_usage>
    <utilization><gpu_util>42 %</gpu_util></utilization>
    <temperature><gpu_temp>55 C</gpu_temp></temperature>
    <gpu_power_readings><instant_power_draw>106.05 W</instant_power_draw></gpu_power_readings>
    <processes>
      <process_info><pid>12384</pid><type>G</type><process_name>/etc/profiles/per-user/m/bin/firefox</process_name><used_memory>109 MiB</used_memory></process_info>
      <process_info><pid>13135</pid><type>C+G</type><process_name>/nix/store/x-firefox/lib/firefox/firefox -contentproc -appDir x</process_name><used_memory>324 MiB</used_memory></process_info>
      <process_info><pid>3298250</pid><type>C+G</type><process_name>S:\\steamapps\\common\\ForzaHorizon6\\forzahorizon6.exe</process_name><used_memory>8501 MiB</used_memory></process_info>
      <process_info><pid>777</pid><type>C</type><process_name>/nix/store/y-python3/bin/python3</process_name><used_memory>3900 MiB</used_memory></process_info>
      <process_info><pid>x</pid><type>G</type><process_name>broken</process_name><used_memory>N/A</used_memory></process_info>
    </processes>
  </gpu>
</nvidia_smi_log>
"""


class LocalServer(ThreadingHTTPServer):
    seen: list[tuple[str, dict]]
    replies: dict[str, tuple[int, dict]]


class FakeLocal(BaseHTTPRequestHandler):
    def answer(self, status: int, payload: dict) -> None:
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        owner = cast(LocalServer, self.server)
        self.answer(*owner.replies.get("GET " + self.path, (404, {"error": "nope"})))

    def do_POST(self):
        owner = cast(LocalServer, self.server)
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        owner.seen.append((self.path, json.loads(raw) if raw else {}))
        self.answer(*owner.replies.get("POST " + self.path, (404, {"error": "nope"})))

    def log_message(self, format, *args):
        return


@pytest.fixture
def gpu_desk(tmp_path, monkeypatch):
    xml = tmp_path / "smi.xml"
    xml.write_text(SMI_XML)
    smi = tmp_path / "nvidia-smi"
    smi.write_text(f"#!/bin/sh\ncat {xml}\n")
    smi.chmod(0o755)
    lock_json = tmp_path / "lock.json"
    lock_json.write_text(json.dumps({"holder": None, "unmanaged": {"pid": 3298250, "name": "forzahorizon6.exe (unmanaged)", "since": 5.0, "expected_seconds": None}}))
    lock = tmp_path / "gpu-lock"
    lock.write_text(f"#!/bin/sh\n[ \"$1 $2\" = 'status --json' ] && cat {lock_json}\n")
    lock.chmod(0o755)
    fake = LocalServer(("127.0.0.1", 0), FakeLocal)
    fake.seen = []
    fake.replies = {
        "GET /api/ps": (200, {"models": [{"name": "qwen3:8b", "size_vram": 5_000_000_000}, {"name": "on-cpu", "size_vram": 0}]}),
        "GET /status": (200, {"model_loaded": True, "config": {"model": "large-v3"}}),
        "POST /api/generate": (200, {"done": True, "done_reason": "unload"}),
        "POST /release": (200, {"ok": True}),
    }
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{fake.server_port}"
    monkeypatch.setattr(server, "NVIDIA_SMI", str(smi))
    monkeypatch.setattr(server, "GPU_LOCK", str(lock))
    monkeypatch.setattr(server, "OLLAMA_URL", base)
    monkeypatch.setattr(server, "STT_BASE", base)
    monkeypatch.setattr(server, "pid_unit", lambda pid: "stt-core.service" if pid == 777 else "")
    yield fake
    fake.shutdown()


def test_gpu_state_merges_processes_and_names_who_is_outside_the_lock(bridge, gpu_desk):
    status, body = fetch(f"{bridge}/api/gpu")
    assert status == 200
    assert body["gpu"]["name"] == "NVIDIA GeForce RTX 5070 Ti"
    assert body["gpu"]["memTotal"] == 16303 * 1024 * 1024
    assert body["gpu"]["util"] == 42.0
    assert body["gpu"]["power"] == pytest.approx(106.05)
    names = [row["name"] for row in body["procs"]]
    assert names == ["forzahorizon6.exe", "python3", "firefox"]
    firefox = next(row for row in body["procs"] if row["name"] == "firefox")
    assert (firefox["mem"], firefox["kind"], firefox["pid"]) == (433 * 1024 * 1024, "compute", 13135)
    game = body["procs"][0]
    assert (game["outside"], game["holder"]) == (True, False)
    assert body["lock"]["holder"] is None
    assert body["lock"]["unmanaged"]["name"] == "forzahorizon6.exe"
    assert body["residents"] == [
        {"kind": "ollama", "name": "qwen3:8b", "mem": 5_000_000_000},
        {"kind": "stt", "name": "stt-core · large-v3", "mem": 3900 * 1024 * 1024},
    ]


def test_gpu_state_names_the_holder_when_its_model_runs_in_a_child(bridge, gpu_desk, monkeypatch):
    held = {"holder": {"pid": 4242, "name": "stt-core", "since": 5.0, "expected_seconds": 150}, "unmanaged": None}
    monkeypatch.setattr(server, "gpu_lock_state", lambda: held)
    monkeypatch.setattr(server, "pid_unit", lambda pid: "stt-core.service" if pid in (777, 4242) else "")
    _, body = fetch(f"{bridge}/api/gpu")
    assert [row["name"] for row in body["procs"] if row["holder"]] == ["python3"]


def test_gpu_state_survives_a_desk_without_any_gpu_tool(bridge, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "NVIDIA_SMI", str(tmp_path / "missing"))
    monkeypatch.setattr(server, "GPU_LOCK", str(tmp_path / "missing"))
    monkeypatch.setattr(server, "OLLAMA_URL", "http://127.0.0.1:9")
    monkeypatch.setattr(server, "STT_BASE", "http://127.0.0.1:9")
    status, body = fetch(f"{bridge}/api/gpu")
    assert status == 200
    assert (body["gpu"], body["procs"], body["residents"]) == (None, [], [])
    assert body["lock"]["error"] == "gpu-lock did not answer"


def test_gpu_free_asks_ollama_and_stt_core_to_let_go(bridge, gpu_desk):
    status, body = post_json(f"{bridge}/api/gpu/free", {"what": "ollama", "name": "qwen3:8b"})
    assert (status, body) == (200, {"freed": "qwen3:8b"})
    status, body = post_json(f"{bridge}/api/gpu/free", {"what": "stt"})
    assert (status, body) == (200, {"freed": "stt-core"})
    assert gpu_desk.seen == [("/api/generate", {"model": "qwen3:8b", "keep_alive": 0}), ("/release", {})]


def test_gpu_free_refuses_what_is_not_in_vram(bridge, gpu_desk):
    status, body = post_json(f"{bridge}/api/gpu/free", {"what": "ollama", "name": "on-cpu"})
    assert (status, body["error"]) == (400, "on-cpu is not in VRAM")
    status, body = post_json(f"{bridge}/api/gpu/free", {"what": "forzahorizon6.exe"})
    assert (status, body["error"]) == (400, "what must be ollama or stt")
    del gpu_desk.replies["POST /release"]
    status, body = post_json(f"{bridge}/api/gpu/free", {"what": "stt"})
    assert (status, body["error"]) == (503, "stt-core cannot release its model (HTTP 404)")
    assert gpu_desk.seen == [("/release", {})]


def test_config_carries_the_apps_the_phone_must_run(bridge, tmp_path, monkeypatch):
    identity = tmp_path / "identity.json"
    identity.write_text(json.dumps({"apps": [{"package": "com.tailscale.ipn", "name": "Tailscale", "unrestricted": True}, {"package": "md.obsidian"}, {"name": "no package"}]}))
    monkeypatch.setattr(server, "IDENTITY_JSON", str(identity))
    status, body = fetch(f"{bridge}/api/config")
    assert status == 200
    assert body["phone"] == {"apps": [
        {"package": "com.tailscale.ipn", "name": "Tailscale", "unrestricted": True},
        {"package": "md.obsidian", "name": "md.obsidian", "unrestricted": False},
    ]}


def test_phone_audit_is_kept_and_read_back(bridge, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "STATE_DIR", tmp_path)
    monkeypatch.setattr(server, "PHONE_AUDIT_FILE", tmp_path / "phone-audit.json")
    monkeypatch.setattr(server, "PHONE_MEDIA_PEERS", "127.0.0.1")
    status, body = fetch(f"{bridge}/api/phone/audit")
    assert (status, body["checks"], body["ts"]) == (200, [], None)
    checks = [
        {"id": "battery:com.tailscale.ipn", "label": "Tailscale runs unrestricted", "ok": False, "detail": "battery optimised"},
        {"id": "always-on", "label": "Tailscale is the always-on VPN", "ok": None},
        {"id": "all-files", "label": "the desktop reaches photos", "ok": True, "extra": "dropped"},
    ]
    status, body = post_json(f"{bridge}/api/phone/audit", {"versionCode": 41, "checks": checks})
    assert (status, body) == (200, {"stored": 3})
    status, body = fetch(f"{bridge}/api/phone/audit")
    assert body["versionCode"] == 41
    assert body["failing"] == ["battery:com.tailscale.ipn"]
    assert body["checks"][2] == {"id": "all-files", "label": "the desktop reaches photos", "ok": True, "detail": ""}
    assert 0 <= body["age"] < 60
    status, body = post_json(f"{bridge}/api/phone/audit", {"checks": [{"label": "no id"}]})
    assert (status, body["error"]) == (400, "every check needs an id")


def test_only_the_phone_reports_on_itself(bridge, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "PHONE_AUDIT_FILE", tmp_path / "phone-audit.json")
    monkeypatch.setattr(server, "PHONE_MEDIA_PEERS", "100.64.0.9")
    status, body = post_json(f"{bridge}/api/phone/audit", {"checks": []})
    assert (status, body["error"]) == (403, "only the phone reports on itself")
    assert not (tmp_path / "phone-audit.json").exists()


def test_phone_adb_is_kept_and_read_back(bridge, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "STATE_DIR", tmp_path)
    monkeypatch.setattr(server, "PHONE_ADB_FILE", tmp_path / "phone-adb.json")
    monkeypatch.setattr(server, "PHONE_MEDIA_PEERS", "127.0.0.1")
    status, body = fetch(f"{bridge}/api/phone/adb")
    assert (status, body["port"], body["ts"]) == (200, None, None)
    status, body = post_json(f"{bridge}/api/phone/adb", {"port": 40000})
    assert (status, body) == (200, {"stored": 40000})
    status, body = fetch(f"{bridge}/api/phone/adb")
    assert body["port"] == 40000
    assert 0 <= body["age"] < 60
    status, body = post_json(f"{bridge}/api/phone/adb", {"port": "nope"})
    assert (status, body["error"]) == (400, "port must be an int between 1 and 65535")


def test_only_the_phone_reports_its_adb_port(bridge, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "PHONE_ADB_FILE", tmp_path / "phone-adb.json")
    monkeypatch.setattr(server, "PHONE_MEDIA_PEERS", "100.64.0.9")
    status, body = post_json(f"{bridge}/api/phone/adb", {"port": 40000})
    assert (status, body["error"]) == (403, "only the phone reports its adb port")
    assert not (tmp_path / "phone-adb.json").exists()


@pytest.fixture
def desktop(tmp_path, monkeypatch):
    proc = tmp_path / "proc"
    proc.mkdir()
    log = tmp_path / "notified"
    script = tmp_path / "notify-send"
    script.write_text(f'#!/bin/sh\nprintf "%s|" "$@" >> {log}\necho >> {log}\n')
    script.chmod(0o755)
    monkeypatch.setattr(server, "PROC_ROOT", proc)
    monkeypatch.setattr(server, "NOTIFY_SEND", str(script))

    def launch(pid: int, *argv: str) -> None:
        (proc / str(pid)).mkdir()
        (proc / str(pid) / "cmdline").write_bytes(b"\0".join(arg.encode() for arg in argv) + b"\0")

    def shown() -> list[str]:
        return log.read_text().splitlines() if log.exists() else []

    return launch, shown


def test_a_phone_notification_shows_on_the_desktop(desktop):
    launch, shown = desktop
    launch(10, "firefox", "-P", "default")
    assert server.phone_notify({"package": "org.telegram.messenger", "app": "Telegram", "title": "ana", "text": "-oi"}) == {"shown": True}
    assert shown() == ["--print-id|--app-name|Telegram|--icon|phone|--|ana|-oi|"]


@pytest.mark.parametrize("package", ["com.whatsapp", "com.whatsapp.w4b"])
def test_whatsapp_stays_on_the_phone_while_it_is_open_on_the_desktop(desktop, package):
    launch, shown = desktop
    note = {"package": package, "app": "WhatsApp", "title": "ana", "text": "oi"}
    assert server.phone_notify(note)["shown"] is True
    launch(11, ".firefox-wrapped", "-P", "whatsapp", "--new-instance", "--url", "https://web.whatsapp.com")
    assert server.phone_notify(note) == {"shown": False, "reason": "WhatsApp is open on the desktop"}
    assert len(shown()) == 1


def test_a_phone_notification_needs_a_package_and_words(desktop):
    with pytest.raises(ValueError):
        server.phone_notify({"package": "org.example", "title": " ", "text": ""})
    with pytest.raises(ValueError):
        server.phone_notify({"title": "ana", "text": "oi"})


def test_only_the_phone_forwards_notifications(bridge, desktop, monkeypatch):
    monkeypatch.setattr(server, "PHONE_MEDIA_PEERS", "100.64.0.9")
    status, body = fetch(f"{bridge}/api/phone/notify", json.dumps({"package": "a.b", "title": "x"}).encode(), {"Content-Type": "application/json"})
    assert status == 403
    assert body["error"] == "only the phone forwards its notifications"
    monkeypatch.setattr(server, "PHONE_MEDIA_PEERS", "127.0.0.1")
    status, body = fetch(f"{bridge}/api/phone/notify", json.dumps({"package": "a.b", "title": "x"}).encode(), {"Content-Type": "application/json"})
    assert (status, body) == (200, {"shown": True})


def test_phone_notifications_are_on_until_switched_off(bridge, desktop, forward, monkeypatch):
    _, shown = desktop
    monkeypatch.setattr(server, "PHONE_MEDIA_PEERS", "127.0.0.1")
    assert fetch(f"{bridge}/api/phone/forward") == (200, {"on": True})
    assert post_json(f"{bridge}/api/phone/forward", {"on": False}) == (200, {"on": False})
    assert json.loads(server.FORWARD_FILE.read_text()) == {"on": False}
    assert forward.read_text().splitlines() == ["changed"]
    assert fetch(f"{bridge}/api/phone/forward") == (200, {"on": False})
    note = {"package": "org.telegram.messenger", "app": "Telegram", "title": "ana", "text": "oi"}
    assert server.phone_notify(note) == {"shown": False, "reason": "phone notifications are off"}
    assert shown() == []
    server.FORWARD_FILE.write_text(json.dumps({"on": True}))
    assert server.phone_notify(note) == {"shown": True}
    assert len(shown()) == 1


def test_a_reposted_phone_notification_replaces_the_desktop_copy(monkeypatch):
    server.PHONE_NOTIF_IDS.clear()
    closed = []
    ids = iter(["7", "8"])

    def fake_run(args: list[str]) -> str:
        if args and args[0] == "dbus-send":
            closed.append(args[-1])
            return ""
        return next(ids)

    monkeypatch.setattr(server, "run", fake_run)
    note = {"package": "org.example", "app": "Example", "title": "Battery power 15%", "text": "low", "key": "k-batt"}
    assert server.phone_notify(note) == {"shown": True}
    assert server.PHONE_NOTIF_IDS["k-batt"] == 7
    assert server.phone_notify(note) == {"shown": True}
    assert server.PHONE_NOTIF_IDS["k-batt"] == 8
    assert closed == ["uint32:7"]
    assert server.phone_notify_dismiss({"key": "k-batt"}) == {"dismissed": True}
    assert closed == ["uint32:7", "uint32:8"]
    assert "k-batt" not in server.PHONE_NOTIF_IDS


def test_a_dismiss_needs_a_key(desktop):
    with pytest.raises(ValueError):
        server.phone_notify_dismiss({"package": "org.example"})
    assert server.phone_notify_dismiss({"key": "never-seen"}) == {"dismissed": False, "reason": "unknown key"}


def test_only_the_phone_dismisses_its_notifications(bridge, desktop, monkeypatch):
    monkeypatch.setattr(server, "PHONE_MEDIA_PEERS", "100.64.0.9")
    status, body = fetch(f"{bridge}/api/phone/notify/dismiss", json.dumps({"key": "k"}).encode(), {"Content-Type": "application/json"})
    assert status == 403
    assert body["error"] == "only the phone dismisses its forwarded notifications"


def test_only_the_phone_switches_its_notifications_over_the_bridge(bridge, monkeypatch):
    monkeypatch.setattr(server, "PHONE_MEDIA_PEERS", "100.64.0.9")
    status, body = post_json(f"{bridge}/api/phone/forward", {"on": False})
    assert (status, body["error"]) == (403, "only the phone switches its notifications over the bridge; the desktop uses phone-forward")
    assert not server.FORWARD_FILE.exists()
    assert fetch(f"{bridge}/api/phone/forward") == (200, {"on": True})
    monkeypatch.setattr(server, "PHONE_MEDIA_PEERS", "127.0.0.1")
    assert post_json(f"{bridge}/api/phone/forward", {"on": "no"})[0] == 400


def test_a_broken_forward_file_reads_as_on(forward):
    server.FORWARD_FILE.write_text("{not json")
    assert server.forward_on() is True
    server.FORWARD_FILE.write_text(json.dumps({"on": None}))
    assert server.forward_on() is True


class ShareServer(ThreadingHTTPServer):
    seen: list[tuple[str, str, str, bytes]]


class FakeShare(BaseHTTPRequestHandler):
    def answer(self, status: int, data: bytes, content_type: str, extra: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        for name, value in (extra or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def note(self, body: bytes = b"") -> None:
        owner = cast(ShareServer, self.server)
        owner.seen.append((self.command, self.path, self.headers.get("Content-Type") or "", body))

    def do_GET(self):
        self.note()
        if self.path.endswith("/download"):
            self.answer(200, b"the bytes", "image/png", {"Content-Disposition": 'attachment; filename="a.png"', "X-Secret": "no"})
        else:
            self.answer(200, json.dumps({"items": [{"id": "a" * 32, "name": "a.png"}]}).encode(), "application/json")

    def do_POST(self):
        self.note(self.rfile.read(int(self.headers["Content-Length"])))
        self.answer(200, json.dumps({"ok": True, "url": "https://share.mvr.ac/d/" + "b" * 32}).encode(), "application/json")

    def do_DELETE(self):
        self.note()
        self.answer(404, json.dumps({"detail": "not found"}).encode(), "application/json")

    def log_message(self, format, *args):
        return


@pytest.fixture
def share(monkeypatch):
    fake = ShareServer(("127.0.0.1", 0), FakeShare)
    fake.seen = []
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    monkeypatch.setattr(server, "share_connection", lambda: server.http.client.HTTPConnection("127.0.0.1", fake.server_port, timeout=5))
    yield fake
    fake.shutdown()


def test_share_routes_only_reach_the_phone_api():
    allowed = server.share_route_allowed
    assert allowed("GET", "inbox/api")
    assert allowed("GET", "drops/api")
    assert allowed("GET", "pastes/api")
    assert allowed("GET", f"inbox/{'c' * 32}/download")
    assert allowed("POST", "api/drop")
    assert allowed("POST", "api/paste")
    assert allowed("DELETE", f"api/drop/{'d' * 32}")
    assert allowed("DELETE", "api/paste/Ab_-9xyz")
    assert not allowed("GET", "inbox/../../etc/passwd")
    assert not allowed("GET", "inbox/123/download")
    assert not allowed("POST", "api/upload")
    assert not allowed("DELETE", "inbox/api")
    assert not allowed("PATCH", "api/drop")


def test_bounded_reader_stops_at_the_length_and_notices_a_short_body():
    import io
    reader = server.BoundedReader(io.BytesIO(b"abcdef"), 4)
    assert reader.read(3) == b"abc"
    assert reader.read(3) == b"d"
    assert reader.read(3) == b""
    short = server.BoundedReader(io.BytesIO(b"ab"), 4)
    assert short.read() == b"ab"
    with pytest.raises(OSError):
        short.read()


def test_share_proxy_lists_through_the_internal_route(bridge, share):
    status, body = fetch(f"{bridge}/api/share/inbox/api")
    assert (status, body["items"][0]["name"]) == (200, "a.png")
    assert share.seen[0][:2] == ("GET", "/internal/inbox/api")


def test_share_proxy_streams_a_download_with_its_name(bridge, share):
    with urllib.request.urlopen(f"{bridge}/api/share/inbox/{'e' * 32}/download", timeout=10) as response:
        assert response.read() == b"the bytes"
        assert response.headers["Content-Disposition"] == 'attachment; filename="a.png"'
        assert response.headers["Content-Type"] == "image/png"
        assert response.headers["X-Secret"] is None


def test_share_proxy_passes_an_upload_through_untouched(bridge, share):
    form = b"--x\r\nContent-Disposition: form-data; name=\"file\"; filename=\"a.txt\"\r\n\r\nhello\r\n--x--\r\n"
    status, body = fetch(f"{bridge}/api/share/api/drop", data=form, headers={"Content-Type": "multipart/form-data; boundary=x"})
    assert (status, body["ok"]) == (200, True)
    method, path, content_type, seen = share.seen[0]
    assert (method, path, content_type, seen) == ("POST", "/internal/api/drop", "multipart/form-data; boundary=x", form)


def test_share_proxy_passes_the_upstream_status_and_refuses_other_paths(bridge, share):
    request = urllib.request.Request(f"{bridge}/api/share/api/drop/{'f' * 32}", method="DELETE")
    with pytest.raises(urllib.error.HTTPError) as err:
        urllib.request.urlopen(request, timeout=10)
    assert err.value.code == 404
    status, body = fetch(f"{bridge}/api/share/api/upload", data=b"x")
    assert (status, body["error"]) == (400, "only share's api is proxied")
    assert [seen[1] for seen in share.seen] == [f"/internal/api/drop/{'f' * 32}"]


def test_share_proxy_refuses_a_body_over_the_limit(bridge, share, monkeypatch):
    monkeypatch.setattr(server, "SHARE_MAX", 3)
    status, body = fetch(f"{bridge}/api/share/api/paste", data=b"content=toolong", headers={"Content-Type": "application/x-www-form-urlencoded"})
    assert (status, body["error"]) == (400, "file too large")
    assert share.seen == []


class FakeVictoria(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        owner = cast(VictoriaServer, self.server)
        url = urllib.parse.urlparse(self.path)
        params = dict(urllib.parse.parse_qsl(url.query))
        owner.seen.append((url.path.rsplit("/", 1)[-1], params))
        body = json.dumps({"data": {"result": owner.rows}}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class VictoriaServer(ThreadingHTTPServer):
    seen: list[tuple[str, dict]]
    rows: list[dict]


@pytest.fixture
def victoria(tmp_path, monkeypatch):
    fake = VictoriaServer(("127.0.0.1", 0), FakeVictoria)
    fake.seen, fake.rows = [], []
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    manifest = tmp_path / "panels.json"
    manifest.write_text(json.dumps({"panels": [
        {"key": "cpu", "kind": "chart", "unit": "percent", "targets": [{"expr": "rate(cpu[5m])", "legend": "{{groupname}}"}]},
        {"key": "mem", "kind": "bar", "unit": "bytes", "targets": [{"expr": "mem", "legend": "{{groupname}}"}]},
    ]}))
    monkeypatch.setattr(server, "VICTORIA_URL", f"http://127.0.0.1:{fake.server_address[1]}")
    monkeypatch.setattr(server, "METRICS_JSON", str(manifest))
    monkeypatch.setattr(server, "metrics_cache", {})
    yield fake
    fake.shutdown()
    fake.server_close()


def test_metrics_answers_the_range_asked_for_even_right_after_another(bridge, victoria):
    for asked, got in (("1h", "1h"), ("7d", "7d"), ("1h", "1h"), ("nonsense", "6h")):
        assert fetch(f"{bridge}/api/metrics?range={asked}")[1]["range"] == got
    assert len([path for path, _ in victoria.seen if path == "query_range"]) == 3


def test_metrics_rate_window_covers_the_step(victoria):
    server.metrics_payload("1h")
    server.metrics_payload("7d")
    asked = [params for path, params in victoria.seen if path == "query_range"]
    assert [(params["query"], params["step"]) for params in asked] == [("rate(cpu[300s])", "30"), ("rate(cpu[5040s])", "5040")]


def test_metrics_bars_are_current_values_heaviest_first(victoria):
    victoria.rows = [
        {"metric": {"groupname": "small"}, "value": [100, "1"]},
        {"metric": {"groupname": "a" * 32 + "-app.py"}, "value": [100, "9"]},
        {"metric": {"groupname": "broken"}, "value": [100, "NaN"]},
    ]
    bars = server.metrics_payload("7d")["panels"][1]["series"]
    assert bars == [{"label": "app.py", "points": [[100, 9.0]]}, {"label": "small", "points": [[100, 1.0]]}]


def test_metrics_cgroup_legends_name_the_unit():
    root = "/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice"
    assert server.render_legend("{{cgroup}}", {"cgroup": f"{root}/seafile-daemon.service"}) == "seafile-daemon"
    assert server.render_legend("{{cgroup}}", {"cgroup": f"{root}/app-firefox-99999999.scope"}) == "firefox"
    assert server.render_legend("{{cgroup}}", {"cgroup": f"{root}/tmux-spawn-dead0000-none.scope"}) == "pane dead"
    assert server.render_legend("", {"cgroup": root}) == ""


def fake_office(tmp_path, monkeypatch, script: str) -> None:
    tool = tmp_path / "office-pdf"
    tool.write_text("#!/bin/sh\n" + script)
    tool.chmod(0o755)
    monkeypatch.setattr(server, "OFFICE_PDF", str(tool))
    monkeypatch.setattr(server, "STATE_DIR", tmp_path / "state")


def test_an_office_document_comes_back_as_pdf_and_leaves_nothing_behind(bridge, tmp_path, monkeypatch):
    fake_office(tmp_path, monkeypatch, 'printf "%%PDF-" > "$2/document.pdf"; cat "$1" >> "$2/document.pdf"\n')
    with urllib.request.urlopen(urllib.request.Request(bridge + "/api/office/pdf?kind=DOCX", data=b"words", method="POST"), timeout=10) as answer:
        assert answer.headers["Content-Type"] == "application/pdf"
        assert answer.read() == b"%PDF-words"
    assert list((tmp_path / "state").iterdir()) == []


def test_an_unreadable_or_foreign_document_is_refused(tmp_path, monkeypatch):
    fake_office(tmp_path, monkeypatch, "exit 0\n")
    with pytest.raises(OSError, match="could not read"):
        server.office_pdf("docx", b"junk")
    for kind in ("exe", "../x", ""):
        with pytest.raises(ValueError):
            server.office_pdf(kind, b"x")
    with pytest.raises(ValueError, match="empty"):
        server.office_pdf("docx", b"")


class Mailbox:
    """A throwaway maildir read by the real notmuch, so its answers have the shape the desktop's have."""

    def __init__(self, root: Path):
        self.root = root
        self.count = 0
        for box in ("INBOX", "Junk", "Sent", "Work | Acme"):
            for sub in ("cur", "new", "tmp"):
                (root / box / sub).mkdir(parents=True)

    def add(self, *boxes: str, subject: str = "hello", sender: str = "Ana Souza <ana@example.org>", hours_ago: float = 0, read: bool = True, body: str = "plain body", kind: str = "text/plain", extra: str = "") -> str:
        self.count += 1
        mid = f"m{self.count}@example.org"
        date = server.formatdate(1_700_000_000 - hours_ago * 3600)
        text = f"From: {sender}\nTo: me@example.org\nSubject: {subject}\nDate: {date}\nMessage-ID: <{mid}>\n{extra}MIME-Version: 1.0\nContent-Type: {kind}; charset=utf-8\n\n{body}\n"
        for box in boxes:
            (self.root / box / "cur" / f"{self.count}.host:2,{'S' if read else ''}").write_text(text)
        return mid

    def index(self) -> None:
        subprocess.run([server.NOTMUCH, "new", "--quiet"], check=True, capture_output=True)
        server.mail_seen.update(at=0.0, revision="")

    def listed(self, folder: str | None = None) -> list[str]:
        return [row["subject"] for row in server.mail_state(folder)["messages"]]


@pytest.fixture
def mailbox(tmp_path, monkeypatch) -> Mailbox:
    root = tmp_path / "mail" / "me@example.org"
    config = tmp_path / "notmuch-config"
    config.write_text(f"[database]\npath={tmp_path / 'mail'}\n[user]\nname=me\nprimary_email=me@example.org\n[new]\ntags=unread;inbox;\n[maildir]\nsynchronize_flags=true\n")
    monkeypatch.setenv("NOTMUCH_CONFIG", str(config))
    monkeypatch.delenv("NOTMUCH_PROFILE", raising=False)
    state = tmp_path / "mail-menu"
    state.mkdir()
    monkeypatch.setattr(server, "MAIL_ACCOUNT", "me@example.org")
    monkeypatch.setattr(server, "MAIL_DIR", root)
    monkeypatch.setattr(server, "MAIL_STATE_DIR", state)
    monkeypatch.setattr(server, "mail_seen", {"at": 0.0, "revision": ""})
    return Mailbox(root)


def test_read_mail_in_the_inbox_shows_whatever_waits_unread_elsewhere(mailbox):
    mailbox.add("INBOX", subject="older", hours_ago=30)
    mailbox.add("INBOX", subject="newer", hours_ago=20)
    for number in range(60):
        mailbox.add("Work | Acme", subject=f"work {number}", read=False)
    mailbox.index()
    assert mailbox.listed() == ["newer", "older"]


def test_mail_sent_to_oneself_is_in_the_inbox_and_in_sent(mailbox):
    mailbox.add("Sent", "INBOX", subject="note to self")
    mailbox.index()
    assert mailbox.listed() == ["note to self"]
    assert mailbox.listed("Sent") == ["note to self"]


def test_mail_folders_are_shown_one_at_a_time_and_never_added_up(mailbox):
    mailbox.add("INBOX", subject="mine", read=False)
    mailbox.add("Work | Acme", subject="work", read=False)
    mailbox.add("Work | Acme", subject="more work", hours_ago=1, read=False)
    mailbox.add("Junk", subject="spam", read=False)
    mailbox.index()
    assert [mailbox.listed(name) for name in ("INBOX", "Work | Acme", "Junk", "Sent")] == [["mine"], ["work", "more work"], ["spam"], []]
    assert mailbox.listed("Gone") == ["mine"]
    inbox, work = server.mail_state(), server.mail_state("Work | Acme")
    assert (inbox["folder"], inbox["unread"], work["folder"], work["unread"]) == ("INBOX", 1, "Work | Acme", 2)
    assert inbox["folders"] == [{"name": "INBOX", "unread": 1}, {"name": "Junk", "unread": 1}, {"name": "Sent", "unread": 0}, {"name": "Work | Acme", "unread": 2}]


def test_mail_move_moves_this_folders_copy_and_keeps_the_other(mailbox):
    (mailbox.root / "Deleted" / "cur").mkdir(parents=True, exist_ok=True)
    mid = mailbox.add("Sent", "INBOX", subject="note to self")
    mailbox.index()
    assert server.mail_move({"id": mid, "from": "INBOX", "to": "Deleted"}) == {"moved": True}
    assert mailbox.listed("INBOX") == []
    assert mailbox.listed("Deleted") == ["note to self"]
    assert mailbox.listed("Sent") == ["note to self"]


def test_mail_move_drops_the_old_folders_mbsync_number(mailbox):
    mid = mailbox.add("INBOX", subject="numbered")
    (source,) = (mailbox.root / "INBOX" / "cur").iterdir()
    base, flags = source.name.split(":2,")
    source.rename(source.with_name(f"{base},U=1955:2,{flags}"))
    (mailbox.root / "Work" / "cur").mkdir(parents=True)
    mailbox.index()
    assert server.mail_move({"id": mid, "from": "INBOX", "to": "Work"}) == {"moved": True}
    (moved,) = (mailbox.root / "Work" / "cur").iterdir()
    assert moved.name == f"{base}:2,{flags}"
    assert mailbox.listed("Work") == ["numbered"]


def test_mail_move_refuses_an_unknown_folder_and_noop(mailbox):
    mid = mailbox.add("INBOX", subject="keep")
    mailbox.index()
    with pytest.raises(ValueError, match="no such folder"):
        server.mail_move({"id": mid, "from": "INBOX", "to": "Nope"})
    assert server.mail_move({"id": mid, "from": "INBOX", "to": "INBOX"}) == {"moved": False}
    assert mailbox.listed("INBOX") == ["keep"]


def test_mail_message_reads_the_cc_for_reply_all(mailbox):
    mid = mailbox.add("INBOX", subject="group", extra="Cc: Carol <carol@example.org>, Dan <dan@example.org>\n")
    mailbox.index()
    message = server.mail_message(mid)
    assert message is not None and message["cc"] == "Carol <carol@example.org>, Dan <dan@example.org>"


def test_mail_message_lists_what_it_carries_and_serves_only_that(mailbox):
    inner = email.message.EmailMessage()
    inner["Subject"] = "inner"
    inner.set_content("inner body")
    inner.add_attachment(b"%PDF", maintype="application", subtype="pdf", filename="in.pdf")
    message = email.message.EmailMessage()
    message["From"], message["Subject"], message["Date"], message["Message-ID"] = "ana@example.org", "media", server.formatdate(), "<media@example.org>"
    message.set_content("look")
    message.add_attachment(PNG, maintype="image", subtype="png", filename="a.png")
    message.add_attachment(b"moving picture", maintype="video", subtype="mp4", filename="clip.mp4")
    message.add_attachment("a note", filename="note.txt")
    message.add_attachment(b"sig", maintype="application", subtype="pgp-signature", filename="signature.asc")
    message.add_attachment(inner)
    (mailbox.root / "INBOX" / "cur" / "9.host:2,S").write_bytes(message.as_bytes())
    mailbox.index()
    shown = server.mail_message("media@example.org")
    assert shown is not None
    assert [image["name"] for image in shown["images"]] == ["a.png"]
    assert [(file["name"], file["type"]) for file in shown["files"]] == [("clip.mp4", "video/mp4"), ("note.txt", "text/plain"), ("in.pdf", "application/pdf")]
    assert server.mail_file("media@example.org", shown["images"][0]["part"]) == (PNG, "image/png")
    assert server.mail_file("media@example.org", shown["files"][0]["part"]) == (b"moving picture", "video/mp4")
    assert server.mail_file("media@example.org", shown["files"][2]["part"]) == (b"%PDF", "application/pdf")
    assert server.mail_file("media@example.org", "1") is None
    assert server.mail_file("gone@example.org", "2") is None


def test_only_the_phone_fetches_a_mails_files():
    assert server.phone_only("/api/mail/file", "GET")
    assert server.phone_only("/api/mail/image", "GET")


def test_mail_read_takes_the_unread_tag_off_the_message_and_the_folder(mailbox):
    mid = mailbox.add("INBOX", subject="fresh", read=False)
    mailbox.index()
    assert server.mail_state()["unread"] == 1
    assert server.mail_read({"id": mid}) == {"read": True}
    state = server.mail_state()
    assert state["unread"] == 0
    assert state["messages"][0]["unread"] is False
    message = server.mail_message(mid)
    assert message is not None and message["unread"] is False


def test_mail_read_refuses_an_empty_id(mailbox):
    mailbox.index()
    with pytest.raises(ValueError, match="a read needs the message"):
        server.mail_read({"id": ""})


def test_mail_replies_are_listed_though_notmuch_nests_them(mailbox):
    first = mailbox.add("INBOX", subject="question", hours_ago=2)
    mailbox.add("INBOX", subject="Re: question", hours_ago=1, extra=f"In-Reply-To: <{first}>\nReferences: <{first}>\n")
    mailbox.index()
    assert mailbox.listed() == ["Re: question", "question"]


def test_mail_state_says_when_the_sign_in_lapsed(mailbox):
    mailbox.index()
    before = server.mail_signal()
    (server.MAIL_STATE_DIR / "needs-auth").write_text("")
    state = server.mail_state()
    assert (state["needs_auth"], state["synced_at"], state["messages"]) == (True, None, [])
    assert server.mail_signal() != before


def test_mail_signal_moves_when_mail_only_changes_folder(mailbox, monkeypatch):
    monkeypatch.setattr(server, "MAIL_SIGNAL_TTL", 0)
    mailbox.add("INBOX")
    mailbox.index()
    before = server.mail_signal()
    assert server.mail_signal() == before
    (mailbox.root / "INBOX" / "cur" / "1.host:2,S").rename(mailbox.root / "Sent" / "cur" / "1.host:2,S")
    subprocess.run([server.NOTMUCH, "new", "--quiet"], check=True, capture_output=True)
    moved = server.mail_signal()
    assert moved != before
    monkeypatch.setattr(server, "NOTMUCH", "/nonexistent/notmuch")
    assert server.mail_signal() == moved


def test_mail_message_opens_plain_text(mailbox):
    mid = mailbox.add("INBOX", subject="hi", body="first line\nsecond line", extra="Reply-To: list@example.org\n")
    mailbox.index()
    message = server.mail_message(mid)
    assert message is not None
    assert message["text"] == "first line\nsecond line"
    assert (message["from"], message["to"], message["reply_to"]) == ("Ana Souza <ana@example.org>", "me@example.org", "list@example.org")
    assert server.mail_message("nobody@example.org") is None


def test_mail_message_reads_html_only_mail_without_scripts_or_remote_loads(mailbox):
    mid = mailbox.add("INBOX", kind="text/html", body="<html><style>p{}</style><script>bad()</script><p>Hello\nthere</p><img src=\"http://evil.example/x\"><p>bye</p></html>")
    mailbox.index()
    message = server.mail_message(mid)
    assert message is not None
    assert message["text"] == "Hello there\n\nbye"


def _versions(plain: str, html: str) -> dict:
    return {"content-type": "multipart/alternative", "content": [
        {"content-type": "text/plain", "content": plain},
        {"content-type": "multipart/related", "content": [{"content-type": "text/html", "content": html}]},
    ]}


def _linked(shown: dict) -> list[tuple[str, str]]:
    """Each link as the app cuts it: by UTF-16 units."""
    units = shown["text"].encode("utf-16-le")
    return [(units[2 * link["start"]:2 * link["end"]].decode("utf-16-le"), link["url"]) for link in shown["links"]]


def test_mail_reads_the_html_version_for_its_links_and_leaves_attachments_out():
    body = [{"content-type": "multipart/mixed", "content": [
        _versions("View your order (https://click.example/abc?u=1)", '<p>\U0001f389 Hi. <a href="https://click.example/abc?u=1">View your\n order</a>.</p>'),
        {"content-type": "text/plain", "content-disposition": "attachment", "content": "a log file"},
        {"content-type": "text/plain", "content": "the list's footer"},
    ]}]
    shown = server.mail_shown(body)
    assert shown["text"] == "\U0001f389 Hi. View your order.\n\nthe list's footer"
    assert _linked(shown) == [("View your order", "https://click.example/abc?u=1")]


def test_mail_keeps_the_plain_version_when_the_html_says_clearly_less():
    assert server.mail_shown([_versions("one two three four five", "<p>one two</p>")]) == {"text": "one two three four five", "links": []}
    assert server.mail_shown([_versions(" \n", "<p>only here</p>")])["text"] == "only here"
    assert server.mail_shown([_versions("only here", "")])["text"] == "only here"
    assert server.mail_shown([]) == {"text": "", "links": []}


def test_mail_links_on_pictures_take_the_description_or_the_site():
    shown = server.html_body(
        '<a href="https://x.example/1"><img alt="Shop\nnow"></a><a href="https://www.site.example/2"><img src="b.png"></a>'
        '<a href="http://[broken/3"><img></a><a href="https://x.example/4"></a><a name="top">Top</a> <a href="javascript:bad()">run</a> <a href="/there">there</a>'
        '<a href="mailto:ana@example.org">write<a href="tel:+55 11">call'
    )
    assert shown.text == "Shop now site.example link Top run therewritecall"
    assert _linked(shown._asdict()) == [
        ("Shop now", "https://x.example/1"), ("site.example", "https://www.site.example/2"), ("link", "http://[broken/3"),
        ("write", "mailto:ana@example.org"), ("call", "tel:+55%2011"),
    ]


def test_mail_html_keeps_paragraphs_lists_quotes_and_code_apart():
    html = """<p>One</p><div>Two</div><div><br></div><div>Three<br>Four</div><ul><li>a</li><li>b</li></ul>
      <table><tr><td>Total</td><td>R$ 10</td></tr></table><pre>def f():\n    pass\n\nend</pre>
      <p class=MsoNormal>tight</p><p class=MsoNormal>lines</p><p class=MsoNormal>&nbsp;</p><p class=MsoNormal>after</p>
      <div>Ana wrote:</div><blockquote type="cite"><p>old</p><p>older</p></blockquote><p>end</p>"""
    assert server.html_body(html).text == (
        "One\n\nTwo\n\nThree\nFour\n\n• a\n• b\n\nTotal R$ 10\n\ndef f():\n    pass\n\nend\n\n"
        "tight\nlines\n\nafter\nAna wrote:\n\n> old\n>\n> older\n\nend"
    )


def test_mail_html_leaves_out_what_the_sender_hid_unless_it_never_ends():
    assert server.html_body('<div style="display: none">peek<div>a</div>boo</div><img hidden><p>shown</p>').text == "shown"
    assert server.html_body('<div style="display:none">peek<p>shown</p>').text == "peek\n\nshown"


def test_mail_links_past_the_size_limit_are_cut_with_the_text(monkeypatch):
    monkeypatch.setattr(server, "MAIL_TEXT_MAX", 6)
    shown = server.mail_shown([{"content-type": "text/html", "content": '<a href="https://a.example">one</a> <a href="https://b.example">two</a> <a href="https://c.example">three</a>'}])
    assert shown["text"] == "one tw"
    assert _linked(shown) == [("one", "https://a.example"), ("tw", "https://b.example")]


@pytest.fixture
def msmtp(tmp_path, monkeypatch) -> Path:
    script = tmp_path / "msmtp"
    script.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" > {tmp_path}/args\ncat > {tmp_path}/message\n')
    script.chmod(0o755)
    monkeypatch.setattr(server, "MSMTP", str(script))
    monkeypatch.setattr(server, "MAIL_ACCOUNT", "me@example.org")
    return tmp_path


def test_mail_send_hands_msmtp_bare_addresses_and_a_proper_message(msmtp):
    assert server.mail_send({"to": "João Lima <joao@example.org>", "subject": "Re: Alteração", "text": "olá\n> antes", "answers": "m1@example.org"}) == {"sent": True}
    assert (msmtp / "args").read_text().split("\n")[:4] == ["-a", "me@example.org", "--", "joao@example.org"]
    raw = (msmtp / "message").read_bytes()
    assert raw.partition(b"\n\n")[0].isascii()
    message = email.message_from_bytes(raw, policy=email.policy.default)
    assert (message["to"], message["subject"], message["in-reply-to"]) == ("João Lima <joao@example.org>", "Re: Alteração", "<m1@example.org>")
    assert message.get_content() == "olá\n> antes\n"


@pytest.mark.parametrize("body", [
    {"to": "ana@example.org\nBcc: other@example.org", "text": "x"},
    {"to": "ana@example.org", "subject": "a\nBcc: other@example.org", "text": "x"},
    {"to": "ana@example.org", "answers": "a\r\nBcc: other@example.org", "text": "x"},
    {"to": "-Cfile@example.org", "text": "x"},
    {"to": "ana", "text": "x"},
    {"to": "ana@example.org", "text": " "},
])
def test_mail_send_refuses_what_is_not_one_plain_message(msmtp, body):
    with pytest.raises(ValueError):
        server.mail_send(body)
    assert not (msmtp / "args").exists()


def test_mail_refresh_starts_the_fetch_and_answers_at_once(mailbox, tmp_path, monkeypatch):
    calls = tmp_path / "calls"
    script = tmp_path / "systemctl"
    script.write_text(f'#!/bin/sh\necho "$@" >> {calls}\nexit 0\n')
    script.chmod(0o755)
    monkeypatch.setattr(server, "SYSTEMCTL", str(script))
    assert server.mail_refresh() == {"started": True, "needs_auth": False}
    assert calls.read_text().splitlines() == ["--user start --no-block mbsync-hotmail.service"]


def test_only_the_phone_reads_sends_and_fetches_mail(bridge, mailbox, monkeypatch):
    mid = mailbox.add("INBOX", subject="hi")
    mailbox.add("Sent", subject="gone out")
    mailbox.index()
    monkeypatch.setattr(server, "PHONE_MEDIA_PEERS", "100.64.0.9")
    assert fetch(f"{bridge}/api/mail") == (403, {"error": "only the phone reads the operator's mail"})
    assert fetch(f"{bridge}/api/mail/message?id={mid}")[0] == 403
    assert post_json(f"{bridge}/api/mail/send", {"to": "a@b.c", "text": "x"}) == (403, {"error": "only the phone sends mail as the operator"})
    assert post_json(f"{bridge}/api/mail/refresh", {}) == (403, {"error": "only the phone asks for new mail"})
    assert post_json(f"{bridge}/api/mail/move", {"id": "x", "from": "INBOX", "to": "Deleted"}) == (403, {"error": "only the phone moves mail"})
    monkeypatch.setattr(server, "PHONE_MEDIA_PEERS", "127.0.0.1")
    status, body = fetch(f"{bridge}/api/mail")
    assert (status, [row["subject"] for row in body["messages"]]) == (200, ["hi"])
    status, body = fetch(f"{bridge}/api/mail?folder=Sent")
    assert (status, [row["subject"] for row in body["messages"]]) == (200, ["gone out"])
    status, body = fetch(f"{bridge}/api/mail/message?id={urllib.parse.quote(mid)}")
    assert (status, body["text"]) == (200, "plain body")
    assert fetch(f"{bridge}/api/mail/message?id=none")[0] == 404
