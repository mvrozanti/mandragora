"""Drives the bridge against the real Claude Code binary, so a new version that asks something new fails here first.

Everything else in this folder feeds the bridge screens copied by hand, which only proves that yesterday's Claude Code
still works. This one opens the binary in a tmux server of its own, with a config folder of its own, a made-up session
and a dead API address: no login, no network, no tokens, nothing of the person's touched.

Two things change what Claude Code asks: a new version, and a feature flag Anthropic turns on from its side with no new
version at all (the account question of 2026-12-23 was one). So claude-code-update runs this on every new version before
switching to it, and claude-bridge-check runs it every day with the flags the person's own Claude Code has cached
(CLAUDE_BRIDGE_LIVE_CLI names the binary, CLAUDE_BRIDGE_LIVE_HOME the home whose flags and look it copies).
"""
import json
import mmap
import os
import shutil
import subprocess
import time
import uuid
from pathlib import Path

import pytest

import app

CLI = os.environ.get("CLAUDE_BRIDGE_LIVE_CLI") or ""
PERSON = os.environ.get("CLAUDE_BRIDGE_LIVE_HOME") or ""
ACCOUNT_FLAG = "tengu_serene_hammock"
pytestmark = pytest.mark.skipif(not CLI, reason="CLAUDE_BRIDGE_LIVE_CLI names no claude to run")

SAID = "Two things shipped:\n\n1. Parser fix, live\n2. Default folders, live"
OPEN_SECONDS = 30
OWNER = "00000000-0000-4000-8000-000000000001"


def transcript(sid, cwd, owner):
    asked, answered = str(uuid.uuid4()), str(uuid.uuid4())
    line = {"isSidechain": False, "userType": "external", "entrypoint": "cli", "cwd": str(cwd), "sessionId": sid, "version": "2.1.355", "gitBranch": ""}
    return "".join(json.dumps(row) + "\n" for row in [
        {"type": "session-owner", "accountUuid": owner, "sessionId": sid},
        {**line, "parentUuid": None, "type": "user", "uuid": asked, "timestamp": "2026-12-23T10:00:00.000Z", "message": {"role": "user", "content": "what shipped"}},
        {**line, "parentUuid": asked, "type": "assistant", "uuid": answered, "timestamp": "2026-12-23T10:00:01.000Z", "message": {
            "id": "msg_live", "type": "message", "role": "assistant", "model": "deepseek-v4-pro", "content": [{"type": "text", "text": SAID}],
            "stop_reason": "end_turn", "usage": {"input_tokens": 10, "output_tokens": 5}}},
    ])


def person():
    """The person's flags, the marks of the one-time questions they have answered, and the look they chose; no names, ids or keys."""
    if not PERSON:
        return {"cachedFeatureFlags": {}}, {"tui": "fullscreen"}
    state = json.loads((Path(PERSON) / ".claude.json").read_text(encoding="utf-8"))
    chosen = json.loads((Path(PERSON) / ".claude" / "settings.json").read_text(encoding="utf-8"))
    assert state.get("cachedFeatureFlags"), "~/.claude.json holds no cachedFeatureFlags any more; find where Claude Code keeps them now"
    marks = {key: value for key, value in state.items() if isinstance(value, (bool, int)) or key == "cachedFeatureFlags"}
    return marks, {key: chosen[key] for key in ("tui",) if key in chosen}


def knows(words):
    """Whether this version still has a flag: once it is gone, what it turned on is either gone or always on."""
    folder = Path(CLI).resolve().parent.parent
    binary = max((p for p in folder.rglob("*") if p.is_file()), key=lambda p: p.stat().st_size)
    with binary.open("rb") as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as held:
        return held.find(words.encode()) >= 0


@pytest.fixture
def desk(tmp_path, monkeypatch):
    config, work = tmp_path / "config", tmp_path / "work"
    projects = config / "projects" / "".join(c if c.isalnum() else "-" for c in str(work))
    projects.mkdir(parents=True)
    work.mkdir()
    state, look = person()
    (config / "settings.json").write_text(json.dumps(look))
    (config / ".claude.json").write_text(json.dumps(state | {
        "hasCompletedOnboarding": True, "theme": "dark", "autoUpdates": False,
        "projects": {str(work): {"hasTrustDialogAccepted": True, "hasCompletedProjectOnboarding": True}},
        "cachedFeatureFlags": state["cachedFeatureFlags"] | {ACCOUNT_FLAG: True}, "cachedFeatureFlagsAt": int(time.time() * 1000),
    }))
    env = {key: os.environ[key] for key in ("PATH", "LANG", "LOCALE_ARCHIVE", "TERMINFO_DIRS") if key in os.environ}
    env |= {
        "HOME": str(tmp_path), "TERM": "xterm-256color", "XDG_RUNTIME_DIR": str(tmp_path), "CLAUDE_CONFIG_DIR": str(config),
        "ANTHROPIC_BASE_URL": "http://127.0.0.1:9", "ANTHROPIC_AUTH_TOKEN": "nobody", "DISABLE_AUTOUPDATER": "1",
        # A dead proxy keeps it offline. CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC would too, but it also turns every flag off.
        "HTTPS_PROXY": "http://127.0.0.1:9", "HTTP_PROXY": "http://127.0.0.1:9", "NO_PROXY": "127.0.0.1",
    }
    socket = tmp_path / "tmux.sock"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))
    for name, value in {
        "SESSIONS_INDEX": config / "sessions", "TRANSCRIPTS": config / "projects", "CHOICES_FILE": tmp_path / "choices.json",
        "REWOUND_FILE": tmp_path / "rewound.json", "TMUX_SOCKET": socket, "DESK_COMMANDS": {"claude": CLI, "deepseek": CLI},
    }.items():
        monkeypatch.setattr(app, name, value)
    tmux = [shutil.which("tmux") or "tmux", "-S", str(socket)]
    subprocess.run([*tmux, "-f", "/dev/null", "new-session", "-d", "-s", "live", "-x", "140", "-y", "45", "-c", str(work), "sleep", "600"], env=env, check=True)
    try:
        yield projects, work
    finally:
        subprocess.run([*tmux, "kill-server"], capture_output=True)
        time.sleep(0.5)


def opened(sid, work):
    bridge = app.Bridge()
    events = []
    emit = bridge.bus.emit
    bridge.bus.emit = lambda kind, payload: (events.append((kind, payload)), emit(kind, payload))[1]
    bridge.choose(sid, provider="deepseek", model="deepseek-v4-pro")

    async def scenario():
        opening = bridge.open_on_desk(sid, str(work), "deepseek", "deepseek-v4-pro")
        until = time.monotonic() + OPEN_SECONDS
        while not opening.done():
            if time.monotonic() > until:
                pane = bridge.starting.get(sid)
                opening.cancel()
                pytest.fail(f"not ready after {OPEN_SECONDS} s; live: {bridge.live_sessions()}; the window shows:\n" + "\n".join(line for line in app.pane_lines(pane or "%1") if line.strip()))
            for live_sid, live in bridge.live_sessions().items():
                await bridge.sync_screen(live_sid, live)
            await app.asyncio.sleep(0.3)
        return await opening

    return bridge, events, app.asyncio.run(scenario())


def test_switching_models_carries_the_session_to_the_other_account(desk):
    projects, work = desk
    sid = str(uuid.uuid4())
    (projects / f"{sid}.jsonl").write_text(transcript(sid, work, OWNER))
    bridge, events, pane = opened(sid, work)
    shown = [payload for kind, payload in events if kind == "screen.asked"]
    assert shown == [], "a question reached the phone that the switch should have answered: " + json.dumps(shown)[:600]
    moved = [payload for kind, payload in events if kind == "session.replaced"]
    if knows(ACCOUNT_FLAG):
        assert [payload["sessionID"] for payload in moved] == [sid], "the copy was not followed"
    new = moved[0]["info"]["id"] if moved else sid
    assert list(bridge.live_sessions()) == [new]
    assert bridge.choice(new)["provider"] == "deepseek" and bridge.choice(new)["model"] == "deepseek-v4-pro"
    assert "Parser fix, live" in "\n".join(app.pane_lines(pane))
    assert app.last_prompt(new) == "what shipped"
    info = app.get_session_info(new, None)
    assert info is not None and "Branch" not in app.session_title(info)


def test_resuming_on_the_same_account_asks_nothing(desk):
    projects, work = desk
    sid = str(uuid.uuid4())
    (projects / f"{sid}.jsonl").write_text(transcript(sid, work, "ANTHROPIC_AUTH_TOKEN"))
    bridge, events, _ = opened(sid, work)
    assert [kind for kind, _ in events if kind in ("screen.asked", "session.replaced")] == []
    assert list(bridge.live_sessions()) == [sid]
