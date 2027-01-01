import asyncio
import contextlib
import json
import math
import os
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import cast

import pytest
from aiohttp.test_utils import TestClient, TestServer

os.environ["CLAUDE_BRIDGE_LOCAL_MODELS"] = json.dumps([{"name": "cc-qwen3.6"}, {"name": "cc-gptoss"}])
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app

PERMISSION = """ Bash command

   rm -rf build
   Remove the build folder

 Do you want to proceed?
 ❯ 1. Yes
   2. Yes, and don't ask again for rm commands
   3. No, and tell Claude what to do differently (esc)
"""


QUESTION = """──────────────────────────────────────────────────────────────
←  ☐ Format  ☒ Scope  ✔ Submit  →
Which output format do you want for this task?
❯ 1. Short summary (Recommended)
     A few sentences with the key result. Fastest to read.
  2. Detailed report
     Full explanation with every step and supporting detail.
  3. Type something.
──────────────────────────────────────────────────────────────
  4. Chat about this
Enter to select · Tab/Arrow keys to navigate · Esc to cancel
"""

CHECKBOXES = """──────────────────────────────────────────────────────────────
←  ☐ Format  ☒ Scope  ✔ Submit  →
Which areas should I include in the work?
❯ 1. [✔] Code changes
         Edit files in the repository as needed.
  2. [ ] Verification
         Run checks or tests after making changes.
  3. [ ] Type something
     Submit
──────────────────────────────────────────────────────────────
  4. Chat about this
Enter to select · Tab/Arrow keys to navigate · Esc to cancel
"""

REVIEW = """──────────────────────────────────────────────────────────────
←  ☐ Format  ☒ Scope  ✔ Submit  →
Review your answers
⚠ Some questions are unanswered
❯ 1. Submit answers
  2. Cancel
"""

ANSWERED = """──────────────────────────────────────────────────────────────
←  ☒ Format  ☒ Scope  ✔ Submit  →

Review your answers

 ● Which output format do you want for this task?
   → Bullets please
 ● Which areas should I include in the work?
   → Code changes, Verification

❯ 1. Submit answers
  2. Cancel
"""


RULED = """──────────────────────────────────────────────────────────────
 Bash command
 Touch the probe file
╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌
 │ touch /tmp/probe
╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌
 Do you want to proceed?
 ❯ 1. Yes
   2. Yes, and always allow access to
      /tmp from this project
   3. No
 Esc to cancel · Tab to amend
"""

FOOTER = """──────────────────────────────────────────────────────────────
❯
──────────────────────────────────────────────────────────────
  [Opus 5.5] │ sessions
  Context █░░░░░░░░░ 10% │ Usage ███░░░░░░░ 33% (resets in 4h 16m)
  ⏵⏵ auto mode on · {pill}esc to interrupt · ↓ to manage
"""


def footer(pill: str, *swaps: tuple[str, str]) -> list[str]:
    screen = FOOTER.format(pill=pill)
    for old, new in swaps:
        screen = screen.replace(old, new)
    return screen.splitlines()


def test_the_footer_names_what_runs_in_the_background():
    assert app.desk_background(footer("2 shells, 1 monitor · ")) == ["2 shells", "1 monitor"]
    assert app.desk_background(footer("1 shell · ", ("esc to interrupt · ", ""))) == ["1 shell"]
    assert app.desk_background(footer("1 cloud session · ", ("↓ to manage", "↓ to manage        Update available"))) == ["1 cloud session"]


def test_a_quiet_footer_has_nothing_in_the_background():
    assert app.desk_background(footer("")) == []
    assert app.desk_background(footer("", ("auto mode on", "manual mode on"), ("esc to interrupt · ↓ to manage", "? for shortcuts"))) == []


def test_a_footer_hidden_by_a_dialog_says_nothing():
    assert app.desk_background([str(line) for line in PERMISSION.splitlines()]) is None


def test_a_named_session_is_ready_once_its_prompt_is_empty(monkeypatch):
    rule = "─" * 60
    screen = ["● done", "", rule + " decidir-srm-vs-act-ambev ─", "❯ ", rule, "  [Opus 5.5] │ m"]
    monkeypatch.setattr(app, "pane_lines", lambda pane: screen)
    assert app.desk_ready("%1")
    screen[2] = rule
    assert app.desk_ready("%1")
    screen[3] = "  thinking"
    assert not app.desk_ready("%1")


def test_desk_command_starts_or_resumes_with_the_chosen_settings():
    fresh = app.desk_command("s1", "claude", "opus", {"mode": "default", "effort": "high"}, fresh=True)
    assert fresh == ["claude", "--session-id", "s1", "--permission-mode", "manual", "--model", "opus", "--effort", "high"]
    resumed = app.desk_command("s1", "deepseek", None, {"mode": "plan", "effort": None}, fresh=False)
    assert resumed == ["deepseek", "--resume", "s1", "--permission-mode", "plan"]


def test_upload_names_cannot_escape_or_hide():
    escaped = app.upload_name("../../etc/passwd")
    assert "/" not in escaped
    assert not escaped.startswith(".")
    assert escaped.endswith("etc_passwd")
    assert app.upload_name(".bashrc") == "bashrc"
    assert app.upload_name("a\x00b\nc.txt") == "a_b_c.txt"
    assert app.upload_name("   ") == ""
    long = app.upload_name("x" * 300 + ".verylongextension")
    assert len(long) <= 112
    assert long.startswith("x" * 100)


def test_existing_dirs_keeps_only_real_folders(tmp_path):
    (tmp_path / "file").write_text("x")
    paths = [str(tmp_path), str(tmp_path / "file"), str(tmp_path / "missing"), None, ""]
    assert app.existing_dirs(paths) == {str(tmp_path)}


def test_models_map_to_providers_and_aliases():
    assert app.local_name("cc-qwen3.6:latest") == "cc-qwen3.6"
    assert app.local_name("llama") is None
    assert app.provider_of("cc-gptoss") == "local"
    assert app.provider_of("deepseek-v4-flash") == "deepseek"
    assert app.provider_of("claude-opus-5-5") == "claude"
    assert app.provider_of(None) == "claude"
    assert app.model_alias("claude", "claude-opus-5-5") == "opus"
    assert app.model_alias("claude", None) == "default"
    assert app.model_alias("deepseek", "deepseek-v4-flash") == "deepseek-v4-flash"
    assert app.model_alias("deepseek", "something-else") == "deepseek-v4-pro"
    assert app.model_alias("local", "cc-gptoss:latest") == "cc-gptoss"


def test_a_session_on_a_retired_local_model_goes_on_with_the_current_one(monkeypatch):
    monkeypatch.setattr(app, "LOCAL_MODELS", {"cc-muse": {"name": "cc-muse"}})
    monkeypatch.setitem(app.PROVIDERS, "local", {"name": "Local", "default": "cc-muse", "models": ["cc-muse"]})
    assert app.provider_of("cc-gptoss") == "local"
    assert app.model_alias("local", "cc-gptoss") == "cc-muse"
    bridge = app.Bridge()
    bridge.choices = {"s": {"provider": "local", "model": "cc-qwen3.6", "effort": "medium"}}
    assert bridge.choice("s") == {"provider": "local", "model": "cc-muse", "mode": "auto", "effort": "medium"}
    assert app.prompt_model({}, None, None, bridge.choice("s"), None) == ("local", "cc-muse")


class FakeLock:
    """gpu_lock without the GPU: one holder, a list of what happened, and somebody else who may have it."""

    def __init__(self, other=None):
        self.other, self.held, self.log = other, False, []

    def acquire_async(self, name, expected_seconds=None, on_release=None):
        @contextlib.asynccontextmanager
        async def lease():
            if self.held or self.other:
                raise app.GpuBusy(self.other or {"pid": os.getpid(), "name": name})
            self.held = True
            self.log.append("taken")
            try:
                yield
            finally:
                await on_release()
                self.held = False
                self.log.append("freed")
        return lease()

    def current_holder(self):
        return None if (self.other or {}).get("unmanaged") else self.other


@pytest.fixture
def lock(monkeypatch):
    fake = FakeLock()

    async def evicted(url, model):
        fake.log.append(f"evicted {model}")
        if (fake.other or {}).get("unmanaged"):
            fake.other = None

    async def resident(model):
        return bool((fake.other or {}).get("unmanaged"))

    monkeypatch.setattr(app, "gpu_lock", fake)
    monkeypatch.setattr(app, "evict_model", evicted)
    monkeypatch.setattr(app, "ollama_holds", resident)
    monkeypatch.setattr(app, "local_desk_model", lambda pid: "cc-qwen3.6" if pid else None)
    monkeypatch.setattr(app, "TURN_GRACE_SECONDS", 0)
    monkeypatch.setattr(app, "LOCAL_LINGER_SECONDS", 0)
    return fake


def desk(status, pid=1):
    return {"pid": pid, "status": status, "cwd": "/d"}


def test_a_terminal_on_a_local_model_holds_the_gpu_for_its_turn(lock):
    async def scenario():
        bridge = app.Bridge()
        await bridge.begin_turn("s", "/d", "cc-qwen3.6")
        await bridge.begin_turn("s", "/d", "cc-qwen3.6")
        await bridge.tend_turns({"s": desk("busy")})
        await bridge.tend_turns({"s": desk("waiting")})
        assert lock.log == ["taken"]
        with pytest.raises(app.GpuBusy) as refused:
            await bridge.begin_turn("other", "/d", "cc-qwen3.6")
        assert app.busy_text(refused.value) == "the GPU is busy: another local session is working"
        await bridge.tend_turns({"s": desk("idle")})
        await asyncio.sleep(0.05)
        assert lock.log == ["taken", "evicted cc-qwen3.6", "freed"]
    asyncio.run(scenario())


def test_a_second_local_terminal_takes_over_from_one_that_only_lingers(lock, monkeypatch):
    monkeypatch.setattr(app, "LOCAL_LINGER_SECONDS", 60)

    async def scenario():
        bridge = app.Bridge()
        await bridge.begin_turn("s", "/d", "cc-qwen3.6")
        await bridge.tend_turns({"s": desk("idle")})
        await bridge.begin_turn("other", "/d", "cc-qwen3.6")
        assert lock.log == ["taken", "evicted cc-qwen3.6", "freed", "taken"]
        assert bridge.turns["s"].lease is None
    asyncio.run(scenario())


def test_a_terminal_that_closes_mid_turn_gives_the_gpu_back(lock):
    async def scenario():
        bridge = app.Bridge()
        await bridge.begin_turn("s", "/d", "cc-qwen3.6", pid=2 ** 22 + 1)
        await bridge.tend_turns({})
        await asyncio.sleep(0.05)
        assert lock.log[-1] == "freed" and bridge.turns == {}
        # `muse -p` is not in the index, so its own process is what says it still runs.
        await bridge.begin_turn("p", "/d", "cc-qwen3.6", pid=os.getpid())
        await bridge.tend_turns({})
        await asyncio.sleep(0.05)
        assert lock.held and list(bridge.turns) == ["p"]
        # The same process under another id: the conversation was cleared or copied.
        await bridge.tend_turns({"q": desk("idle", os.getpid())})
        await asyncio.sleep(0.05)
        assert not lock.held
    asyncio.run(scenario())


def test_a_turn_nobody_typed_takes_the_gpu_when_it_is_free(lock, capsys):
    async def scenario():
        bridge = app.Bridge()
        await bridge.tend_turns({"s": desk("idle"), "claude": desk("busy", None)})
        assert lock.log == []
        await bridge.tend_turns({"s": desk("busy")})
        assert lock.log == ["taken"]
        lock.held, lock.other, bridge.turns = False, {"pid": 9, "name": "game"}, {}
        await bridge.tend_turns({"s": desk("busy")})
        assert "without the GPU lock" in capsys.readouterr().out
        asked = bridge.turns["s"].asked
        await bridge.tend_turns({"s": desk("busy")})
        assert bridge.turns["s"].asked == asked, "it asked again at once"
    asyncio.run(scenario())


def test_the_model_left_loaded_between_turns_does_not_lock_its_own_session_out(lock):
    async def scenario():
        bridge = app.Bridge()
        lock.other = {"pid": 9, "name": "ollama (unmanaged)", "unmanaged": True}
        with pytest.raises(app.GpuBusy):
            await bridge.begin_turn("s", "/d", "cc-qwen3.6", reclaim=False)
        await bridge.begin_turn("s", "/d", "cc-qwen3.6")
        assert lock.log == ["evicted cc-qwen3.6", "taken"]
    asyncio.run(scenario())


def test_a_process_that_ended_unnoticed_does_not_count_as_running():
    with subprocess.Popen(["true"]) as child:
        time.sleep(0.2)
        assert Path(f"/proc/{child.pid}").exists() and not app.still_runs(child.pid)
    assert app.still_runs(os.getpid()) and not app.still_runs(2 ** 22 + 1)


def test_only_a_claude_pointed_at_ollama_is_a_local_terminal():
    env = {"ANTHROPIC_BASE_URL": app.OLLAMA_URL, "ANTHROPIC_MODEL": "cc-qwen3.6"}
    for given, expected in ((env, "cc-qwen3.6"), (env | {"ANTHROPIC_BASE_URL": "https://api.deepseek.com/anthropic"}, None), ({}, None)):
        with subprocess.Popen(["sleep", "5"], env=given | {"PATH": os.environ["PATH"]}) as child:
            time.sleep(0.05)
            assert app.local_desk_model(child.pid) == expected
            child.kill()
    assert app.local_desk_model(None) is None


def test_a_prompt_without_a_model_keeps_the_session_s_own():
    run = app.Run(sid="s", directory="/d", provider="deepseek", model="deepseek-v4-flash")
    assert app.prompt_model({}, None, run, {}, None) == ("deepseek", "deepseek-v4-flash")
    assert app.prompt_model({}, None, None, {"provider": "claude", "model": "opus"}, None) == ("claude", "opus")
    assert app.prompt_model({}, None, None, {}, {"providerID": "deepseek", "modelID": "deepseek-v4-pro"}) == ("deepseek", "deepseek-v4-pro")
    assert app.prompt_model({}, {"provider": "claude", "model": "sonnet"}, None, {}, None) == ("claude", "sonnet")
    assert app.prompt_model({}, None, None, {}, None) == ("claude", "default")


def test_a_prompt_naming_a_model_takes_it():
    run = app.Run(sid="s", directory="/d", provider="claude", model="opus")
    assert app.prompt_model({"providerID": "claude", "modelID": "haiku"}, None, run, {}, None) == ("claude", "haiku")
    assert app.prompt_model({"providerID": "deepseek"}, None, run, {}, None) == ("deepseek", "deepseek-v4-pro")
    assert app.prompt_model({"providerID": "nope"}, None, run, {}, None) == ("nope", "")


def test_message_content_reads_as_text_and_blocks():
    assert app.text_of("plain") == "plain"
    assert app.text_of([{"type": "text", "text": "a"}, {"type": "image"}, "junk", {"type": "text", "text": "b"}]) == "a\nb"
    assert app.text_of(None) == ""
    assert app.blocks_of("hi") == [{"type": "text", "text": "hi"}]
    assert app.blocks_of([{"type": "x"}, 3]) == [{"type": "x"}]
    assert app.blocks_of(7) == []


def test_tool_calls_summarize_to_their_first_meaningful_line():
    assert app.summarize("Bash", {"command": "git status\ngit log"}) == "git status"
    assert app.summarize("Read", {"file_path": "/etc/hosts"}) == "/etc/hosts"
    assert app.summarize("Todo", {"items": []}) == "Todo"
    assert len(app.summarize("Bash", {"command": "x" * 500})) == 200


def test_times_normalize_to_milliseconds():
    moment = datetime(2026, 11, 21, 12, 0, tzinfo=timezone.utc)
    expected = int(moment.timestamp() * 1000)
    assert app.to_ms(None) == 0
    assert app.to_ms(moment) == expected
    assert app.to_ms(moment.timestamp()) == expected
    assert app.to_ms(expected) == expected
    assert app.to_ms("2026-11-21T12:00:00Z") == expected
    assert app.to_ms("yesterday") == 0


def test_a_permission_dialog_parses_into_options():
    parsed = app.parse_screen(PERMISSION)
    assert parsed is not None
    assert parsed["question"].endswith("Do you want to proceed?")
    assert [o["key"] for o in parsed["options"]] == ["1", "2", "3"]
    assert parsed["options"][0]["current"]
    assert parsed["options"][2]["text"]
    assert app.parse_screen("nothing to answer here") is None
    assert app.parse_screen(" ❯ 1. Only one choice") is None


def parsed_screen(screen: str) -> dict:
    result = app.parse_screen(screen)
    assert result is not None
    return result


def test_a_permission_dialog_splits_its_question_from_the_command():
    parsed = parsed_screen(PERMISSION)
    assert parsed["title"] == "Do you want to proceed?"
    assert "rm -rf build" in parsed["context"]
    assert parsed["steps"] == []
    assert [o["checked"] for o in parsed["options"]] == [None, None, None]


def test_dashed_rules_split_the_command_from_the_question():
    parsed = parsed_screen(RULED)
    assert parsed["title"] == "Do you want to proceed?"
    assert parsed["context"] == "Bash command\nTouch the probe file\n\n│ touch /tmp/probe"
    assert parsed["options"][1]["detail"] == "/tmp from this project"

def test_a_question_dialog_carries_its_steps_and_options():
    parsed = parsed_screen(QUESTION)
    assert parsed["steps"] == [{"label": "Format", "done": False}, {"label": "Scope", "done": True}, {"label": "Submit", "done": False}]
    assert parsed["title"] == "Which output format do you want for this task?"
    assert parsed["context"] == ""
    assert "☐" not in parsed["question"]
    options = parsed["options"]
    assert options[0]["label"] == "Short summary (Recommended)"
    assert options[0]["detail"].startswith("A few sentences")
    assert options[2]["text"]
    assert [o["aside"] for o in options] == [False, False, False, True]


def test_checkboxes_come_without_their_boxes():
    options = parsed_screen(CHECKBOXES)["options"]
    assert [(o["label"], o["checked"]) for o in options[:3]] == [("Code changes", True), ("Verification", False), ("Type something", False)]
    assert options[2]["text"]


def test_ticking_a_box_makes_a_new_screen():
    ticked = CHECKBOXES.replace("[ ] Verification", "[✔] Verification")
    assert app.screen_id("s1", parsed_screen(ticked), []) != app.screen_id("s1", parsed_screen(CHECKBOXES), [])
    assert app.screen_id("s1", parsed_screen(CHECKBOXES), []) == app.screen_id("s1", parsed_screen(CHECKBOXES), [])

def test_the_review_keeps_its_title_above_the_answers():
    unanswered = parsed_screen(REVIEW)
    assert (unanswered["title"], unanswered["context"]) == ("Review your answers", "⚠ Some questions are unanswered")
    answered = parsed_screen(ANSWERED)
    assert answered["title"] == "Review your answers"
    assert answered["context"].startswith("● Which output format")
    assert "→ Code changes, Verification" in answered["context"]
    assert app.screen_step(answered, []) == 2

def test_the_step_shown_is_found_from_the_pending_question():
    pending = [{"name": "AskUserQuestion", "input": {"questions": [
        {"question": "Which output format do you want for this task?"},
        {"question": "Which areas should I include in the work?"},
    ]}}]
    assert app.screen_step(parsed_screen(QUESTION), pending) == 0
    assert app.screen_step(parsed_screen(CHECKBOXES), pending) == 1
    assert app.screen_step(parsed_screen(REVIEW), pending) == 2
    assert app.screen_step(parsed_screen(QUESTION), []) == -1
    assert app.screen_step(parsed_screen(PERMISSION), pending) == -1


def test_a_long_question_loses_the_border_drawn_beside_it():
    bordered = CHECKBOXES.replace("Which areas should I include in the work?", "│ Which areas should I include in the work?")
    parsed = parsed_screen(bordered)
    assert parsed["title"] == "Which areas should I include in the work?"
    pending = [{"name": "AskUserQuestion", "input": {"questions": [{"question": "Which areas should I include in the work?"}]}}]
    assert app.screen_step(parsed, pending) == 0
    assert "│ touch /tmp/probe" in parsed_screen(RULED)["body"]


def test_the_model_picker_and_effort_read_from_the_pane():
    assert app.picker_options(["Select model", " ❯ 1. Default (recommended)  ✔", "   2. Opus"]) == [(True, "Default (recommended)"), (False, "Opus")]
    assert app.picked_effort(["x", "◐ high effort (default) ←/→ to adjust"]) == ("high", True)
    assert app.picked_effort(["● max effort ←/→"]) == ("max", False)
    assert app.picked_effort(["no effort line"]) is None


def test_plans_are_read_only_from_the_plans_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "PLANS", tmp_path)
    inside = tmp_path / "p.md"
    inside.write_text("the plan")
    outside = tmp_path.parent / "elsewhere.md"
    outside.write_text("not this")
    assert app.plan_text({"planFilePath": str(inside)}) == "the plan"
    assert app.plan_text({"planFilePath": str(outside), "plan": "inline"}) == "inline"
    assert app.plan_text({}) is None


@pytest.mark.parametrize(
    ("content", "expected"),
    [('{"model": "opus"}', "opus"), ('{"model": ""}', "default"), ("not json", "default"), ("[]", "default")],
)
def test_the_configured_model_falls_back_to_default(tmp_path, monkeypatch, content, expected):
    settings = tmp_path / "settings.json"
    settings.write_text(content)
    monkeypatch.setattr(app, "USER_SETTINGS", settings)
    assert app.configured_model() == expected


def transcript_line(kind: str, model: str | None = None, sidechain: bool = False) -> str:
    record = {"type": kind, "uuid": "u", "isSidechain": sidechain, "message": {"role": kind}}
    if model is not None:
        record["message"]["model"] = model
    return json.dumps(record)


def test_the_last_main_assistant_model_names_the_conversation():
    lines = [
        transcript_line("assistant", "claude-opus-5-5"),
        transcript_line("assistant", "deepseek-v4-pro"),
        transcript_line("assistant", "claude-haiku-4-5", sidechain=True),
        transcript_line("assistant", "<synthetic>"),
        transcript_line("user"),
        "not json \"assistant\"",
    ]
    assert app.assistant_model("\n".join(lines).encode()) == "deepseek-v4-pro"
    assert app.assistant_model(transcript_line("user").encode()) is None


def test_transcript_models_read_tails_and_remember_them(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "TRANSCRIPTS", tmp_path)
    monkeypatch.setattr(app, "TAIL_REACH", (64, 1 << 20))
    monkeypatch.setattr(app, "tail_models", {})
    folder = tmp_path / "-home-m"
    folder.mkdir()
    early = folder / "s1.jsonl"
    early.write_text(transcript_line("assistant", "cc-gptoss") + "\n" + transcript_line("user") * 4 + "\n")
    (folder / "s2.jsonl").write_text(transcript_line("user") + "\n")
    assert app.transcript_models(["s1", "s2", "s3"]) == {"s1": "cc-gptoss"}
    with early.open("a") as handle:
        handle.write("x" * 2048 + "\n")
    monkeypatch.setattr(app, "TAIL_REACH", (64,))
    assert app.transcript_models(["s1"]) == {"s1": "cc-gptoss"}
    assert app.tail_model(folder / "gone.jsonl") is None


def refusal(uid: str, resets: float | None, **other) -> str:
    """A limit refusal as Claude Code 2.1.358 writes it."""
    line = {
        "type": "assistant", "uuid": uid, "isSidechain": False, "isApiErrorMessage": True, "error": "rate_limit", "apiErrorStatus": 429, "apiError": "usage_limit_reached",
        "quotaLimits": {"status": "rejected", "resetsAt": resets, "rateLimitType": "five_hour"},
        "message": {"role": "assistant", "model": "<synthetic>", "content": [{"type": "text", "text": "You've hit your 5-hour limit · resets 2:40pm (America/Sao_Paulo)"}]},
    }
    return json.dumps(line | other)


@pytest.mark.parametrize(("other", "until"), [
    ({}, 2000.0),
    ({"apiError": None}, 2000.0),
    ({"apiError": "model_requires_usage_credits", "quotaLimits": None}, math.inf),
    ({"apiError": None, "quotaLimits": None, "error": "unknown", "apiErrorStatus": 402}, math.inf),
    ({"apiError": None, "quotaLimits": None, "error": "billing_error", "apiErrorStatus": 400}, math.inf),
    ({"apiError": None, "quotaLimits": None}, 0.0),
    ({"apiError": None, "quotaLimits": None, "error": "server_error", "apiErrorStatus": None}, 0.0),
    ({"isApiErrorMessage": False}, 0.0),
])
def test_only_running_out_of_tokens_counts_as_a_limit(other, until):
    assert app.spent_until(json.loads(refusal("r", 2000, **other))) == until


def test_a_session_is_out_of_tokens_until_the_reset_or_its_next_answer(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "TRANSCRIPTS", tmp_path)
    monkeypatch.setattr(app, "tail_answers", {})
    folder = tmp_path / "-home-m"
    folder.mkdir()
    said = folder / "s.jsonl"
    live = {"s": {"status": "idle"}, "unsaid": {"status": "idle"}}

    def write(*lines):
        with said.open("a", encoding="utf-8") as handle:
            handle.write("".join(line + "\n" for line in lines))

    write(transcript_line("assistant", "claude-opus-5-6"))
    assert app.out_of_tokens(live, 1000) == {}
    write(refusal("r1", 2000), transcript_line("user"), transcript_line("assistant", "claude-haiku-5-5", sidechain=True))
    assert app.out_of_tokens(live, 1000) == {"s": "r1"}
    assert app.out_of_tokens({"s": {"status": "waiting"}}, 1000) == {"s": "r1"}
    assert app.out_of_tokens({"s": {"status": "busy"}}, 1000) == {}
    assert app.out_of_tokens(live, 2000) == {}
    write(refusal("r2", 2000))
    assert app.out_of_tokens(live, 1000) == {"s": "r2"}
    write(transcript_line("assistant", "claude-opus-5-6"))
    assert app.out_of_tokens(live, 1000) == {}


def test_the_phone_hears_when_a_session_runs_out_of_tokens_and_when_it_is_back(monkeypatch):
    live = {"s": {"status": "idle", "pid": 1}}
    spent: dict[str, str] = {}
    monkeypatch.setattr(app, "WATCH_SECONDS", 0.01)
    monkeypatch.setattr(app, "hot_transcripts", lambda now: {})
    monkeypatch.setattr(app, "out_of_tokens", lambda live, now: dict(spent))

    async def nothing(*args):
        return None

    async def scenario():
        bridge = app.Bridge()
        monkeypatch.setattr(bridge, "live_sessions", lambda: live)
        for name in ("sync_background", "tend_turns", "sync_screen"):
            monkeypatch.setattr(bridge, name, nothing)
        heard = bridge.bus.subscribe()
        watcher = asyncio.create_task(app.watch_outside(bridge))

        async def told():
            async with asyncio.timeout(2):
                return (await heard.get())["properties"]["status"]

        try:
            assert await told() == {"type": "idle"}
            assert bridge.statuses() == {}
            spent["s"] = "r1"
            assert await told() == {"type": "idle", "limited": True}
            assert bridge.statuses() == {"s": {"type": "idle", "limited": True}}
            spent["s"] = "r2"
            assert await told() == {"type": "idle", "limited": True}
            live["s"]["status"] = "waiting"
            assert await told() == {"type": "busy", "message": "waiting", "limited": True}
            live["s"]["status"] = "busy"
            assert await told() == {"type": "busy", "message": "busy"}
            spent.clear()
            live["s"]["status"] = "idle"
            assert await told() == {"type": "idle"}
            spent["s"] = "r3"
            assert await told() == {"type": "idle", "limited": True}
            live.clear()
            assert await told() == {"type": "idle"}
            assert heard.empty()
        finally:
            watcher.cancel()

    asyncio.run(scenario())


def record(uid: str, parent: str | None, kind: str, content, source: str | None = None) -> str:
    line = {"type": kind, "uuid": uid, "parentUuid": parent, "isSidechain": False, "message": {"role": kind, "content": content}}
    if source is not None:
        line["promptSource"] = source
    return json.dumps(line)


def user_texts(entries: list[dict]) -> list[str]:
    return [part["text"] for entry in entries if entry["info"]["role"] == "user" for part in entry["parts"] if part.get("type") == "text"]


def test_a_prompt_dequeued_into_a_rejected_tool_call_still_shows(tmp_path):
    call = [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {}}]
    rejected = [{"type": "tool_result", "tool_use_id": "t1", "content": "rejected", "is_error": True}]
    path = tmp_path / "s.jsonl"
    path.write_text("\n".join([
        record("a1", None, "user", "check the vps disk", "typed"),
        record("a2", "a1", "assistant", call),
        record("q1", "a2", "user", "in the phone app i mean", "queued"),
        record("r1", "a2", "user", rejected),
        record("r2", "r1", "user", [{"type": "text", "text": "[Request interrupted by user for tool use]"}]),
        record("a3", "r2", "user", "in the phone app", "typed"),
    ]) + "\n")
    assert user_texts(app.transcript_entries("s", path, 0)) == ["check the vps disk", "in the phone app i mean", "in the phone app"]


def test_a_prompt_taken_in_mid_turn_shows_where_it_went_in(tmp_path):
    call = [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {}}]
    done = [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]
    queued = {"type": "attachment", "uuid": "q1", "parentUuid": "r1", "isSidechain": False, "attachment": {"type": "queued_command", "prompt": "keep it small"}}
    path = tmp_path / "s.jsonl"
    path.write_text("\n".join([
        record("a1", None, "user", "build it", "typed"),
        record("a2", "a1", "assistant", call),
        record("r1", "a2", "user", done),
        json.dumps(queued),
        record("a3", "q1", "assistant", [{"type": "text", "text": "noted"}]),
    ]) + "\n")
    entries = app.transcript_entries("s", path, 0)
    assert user_texts(entries) == ["build it", "keep it small"]
    assert [entry["info"]["role"] for entry in entries][-2:] == ["user", "assistant"]


def test_an_answered_question_carries_its_picks_per_question(tmp_path):
    asked = {"questions": [
        {"question": "Which?", "options": [{"label": "Red"}, {"label": "Blue"}], "multiSelect": False},
        {"question": "Extras?", "options": [{"label": "Salt, coarse"}, {"label": "Pepper"}], "multiSelect": True},
        {"question": "Name?", "options": [{"label": "Ana"}]},
    ]}
    call = [{"type": "tool_use", "id": "t1", "name": "AskUserQuestion", "input": asked}]
    done = [{"type": "tool_result", "tool_use_id": "t1", "content": "Your questions have been answered"}]
    answer = json.loads(record("r1", "a2", "user", done))
    answer["toolUseResult"] = {"questions": asked["questions"], "answers": {"Which?": "Blue", "Extras?": "Salt, coarse, Pepper", "Name?": "Bia"}}
    path = tmp_path / "s.jsonl"
    path.write_text("\n".join([record("a1", None, "user", "go", "typed"), record("a2", "a1", "assistant", call), json.dumps(answer)]) + "\n")
    part = app.transcript_entries("s", path, 0)[1]["parts"][0]
    assert part["state"]["metadata"] == {"answers": [["Blue"], ["Salt, coarse", "Pepper"], ["Bia"]]}


def test_only_an_answered_ask_user_question_gets_picks():
    assert app.question_answers("Bash", {}, {"answers": {}}) is None
    assert app.question_answers("AskUserQuestion", {"questions": []}, None) is None
    assert app.picked_labels("", []) == []


def test_a_stray_prompt_said_again_later_shows_once(tmp_path):
    call = [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {}}]
    rejected = [{"type": "tool_result", "tool_use_id": "t1", "content": "rejected", "is_error": True}]
    path = tmp_path / "s.jsonl"
    path.write_text("\n".join([
        record("a1", None, "user", "go", "typed"),
        record("a2", "a1", "assistant", call),
        record("q1", "a2", "user", "again", "queued"),
        record("r1", "a2", "user", rejected),
        record("a3", "r1", "user", "again", "typed"),
    ]) + "\n")
    assert user_texts(app.transcript_entries("s", path, 0)) == ["go", "again"]


def test_a_rewound_typed_prompt_stays_hidden(tmp_path):
    path = tmp_path / "s.jsonl"
    path.write_text("\n".join([
        record("a1", None, "user", "first", "typed"),
        record("a2", "a1", "assistant", [{"type": "text", "text": "ok"}]),
        record("old", "a2", "user", "abandoned edit", "typed"),
        record("new", "a2", "user", "rewritten", "typed"),
    ]) + "\n")
    assert user_texts(app.transcript_entries("s", path, 0)) == ["first", "rewritten"]


def test_a_pasted_prompt_shows_without_its_paste_markers(tmp_path):
    pasted = '\n\n<pasted_content id="3cba">\nwhat did he mean:\n\nHello there\n</pasted_content id="3cba">\n'
    path = tmp_path / "s.jsonl"
    path.write_text("\n".join([
        record("a1", None, "user", pasted, "typed"),
        record("a2", "a1", "assistant", [{"type": "text", "text": "he meant hi"}]),
    ]) + "\n")
    assert user_texts(app.transcript_entries("s", path, 0)) == ["what did he mean:\n\nHello there"]


def test_words_typed_around_a_paste_keep_their_place():
    said = 'look at this:\n\n<pasted_content id="a1">\n<html>x</html>\n</pasted_content id="a1">\nthanks'
    assert app.spoken(said) == "look at this:\n\n<html>x</html>\nthanks"


def test_markup_that_is_not_a_paste_stays_hidden():
    assert app.spoken("<command-name>/export</command-name>") == ""
    assert app.spoken("  <local-command-stdout>done</local-command-stdout>") == ""


def test_a_pasted_prompt_queued_mid_turn_shows(tmp_path):
    queued = {"type": "attachment", "uuid": "q1", "parentUuid": "a1", "isSidechain": False, "attachment": {"type": "queued_command", "prompt": '<pasted_content id="b2">\nline one\nline two\n</pasted_content id="b2">'}}
    path = tmp_path / "s.jsonl"
    path.write_text("\n".join([
        record("a1", None, "user", "build it", "typed"),
        json.dumps(queued),
    ]) + "\n")
    assert user_texts(app.transcript_entries("s", path, 0)) == ["build it", "line one\nline two"]


def test_slash_commands_keep_what_a_desk_session_can_run():
    found = [
        {"name": "devil", "description": "Explicit-only (/devil).\n  Attack it. (user)", "argumentHint": ""},
        {"name": "compact", "description": "Free up context", "argumentHint": " <optional instructions> "},
        {"name": "__remote-workflow", "description": "Run the workflow script (server-launched sessions only)"},
        {"name": "workflow-launch-exec", "description": "Execute a handoff (workflow_launch event sessions only)"},
        {"name": "devil", "description": "a second copy"},
        {"name": "", "description": "nameless"},
        "not a command",
    ]
    assert app.slash_commands(found) == [
        {"name": "devil", "description": "Explicit-only (/devil). Attack it. (user)", "argumentHint": ""},
        {"name": "compact", "description": "Free up context", "argumentHint": "<optional instructions>"},
    ]


PETS_TYPED = """──────────────────────────────────────────────────────────────
←  ☒ Pets  ☐ Food  ✔ Submit  →
Which pets do you like?
  1. [✔] Cats
         Cats as pets
  2. [ ] Dogs
         Dogs as pets
❯ 3. [✔] rats
     Next
──────────────────────────────────────────────────────────────
  4. Chat about this
Enter to select · Tab/Arrow keys to navigate · ctrl+g to edit in Nvim · Esc to cancel
"""

PETS_ON_NEXT = PETS_TYPED.replace("❯ 3. [✔] rats", "  3. [✔] rats").replace("     Next", "❯    Next")

FOOD_PICKED = """──────────────────────────────────────────────────────────────
←  ☒ Pets  ☒ Food  ✔ Submit  →
Which food?
❯ 1. Pizza
     Pizza
  2. Sushi
     Sushi
  3. tacos ✔
──────────────────────────────────────────────────────────────
  4. Chat about this
Enter to select · Tab/Arrow keys to navigate · Esc to cancel
"""

FOOD_OPEN = FOOD_PICKED.replace("  3. tacos ✔", "  3. Type something.")


def test_the_typed_answer_row_is_found_after_something_was_typed():
    parsed = parsed_screen(PETS_TYPED)
    rats = parsed["options"][2]
    assert (rats["label"], rats["text"], rats["value"], rats["checked"], rats["detail"]) == ("rats", True, "rats", True, "")
    assert parsed["multiple"] and not parsed["below"] and not parsed["review"]
    assert parsed_screen(PETS_ON_NEXT)["below"]
    assert parsed_screen(CHECKBOXES)["options"][2]["value"] == ""


def test_a_picked_single_answer_loses_its_tick_and_says_it_was_picked():
    tacos = parsed_screen(FOOD_PICKED)["options"][2]
    assert (tacos["label"], tacos["picked"], tacos["text"], tacos["value"]) == ("tacos", True, True, "tacos")
    assert not parsed_screen(FOOD_PICKED)["multiple"]


def test_the_review_is_flagged_and_has_no_typed_answer():
    parsed = parsed_screen(ANSWERED)
    assert parsed["review"]
    assert not any(option["text"] for option in parsed["options"])


def test_a_digit_in_a_text_row_would_be_typed_so_the_cursor_leaves_it_first():
    parsed = parsed_screen(PETS_TYPED)
    assert app.screen_keys(parsed, "2", None) == [("key", "Up"), ("key", "2")]
    assert app.screen_keys(parsed, "next", None) == [("key", "Up"), ("key", "Right")]
    assert app.screen_keys(parsed_screen(PETS_ON_NEXT), "previous", None) == [("key", "Up"), ("key", "Up"), ("key", "Left")]
    assert app.screen_keys(parsed, "escape", None) == [("key", "Escape")]


def test_a_multiple_choice_answer_is_typed_in_its_row_without_enter():
    parsed = parsed_screen(PETS_TYPED.replace("❯ 3. [✔] rats", "  3. [✔] rats").replace("  1. [✔] Cats", "❯ 1. [✔] Cats"))
    assert app.screen_keys(parsed, "3", " mice  ") == [
        ("key", "Down"), ("key", "Down"), ("key", "C-e"), ("repeat", "C-u"), ("text", "mice"), ("key", "Up"),
    ]
    assert app.screen_keys(parsed, "3", "") == [("key", "Down"), ("key", "Down"), ("key", "C-e"), ("repeat", "C-u"), ("key", "Up")]


def test_a_single_choice_answer_is_reached_by_arrows_once_it_holds_text():
    assert app.screen_keys(parsed_screen(FOOD_PICKED), "3", "burritos") == [
        ("key", "Down"), ("key", "Down"), ("key", "C-e"), ("repeat", "C-u"), ("text", "burritos"), ("key", "Enter"),
    ]
    assert app.screen_keys(parsed_screen(FOOD_OPEN), "3", "tacos") == [("key", "Down"), ("key", "Down"), ("text", "tacos"), ("key", "Enter")]


def test_a_typed_answer_is_refused_when_the_cursor_cannot_be_placed():
    lost = parsed_screen(FOOD_PICKED.replace("❯ 1. Pizza", "  1. Pizza"))
    assert app.screen_keys(lost, "3", "burritos") is None
    assert app.screen_keys(parsed_screen(FOOD_OPEN.replace("❯ 1. Pizza", "  1. Pizza")), "3", "tacos") == [("key", "3"), ("text", "tacos"), ("key", "Enter")]


def test_a_permission_dialog_keeps_its_old_keys():
    parsed = parsed_screen(PERMISSION)
    assert app.screen_keys(parsed, "3", "use trash instead") == [("key", "3"), ("text", "use trash instead"), ("key", "Enter")]
    assert app.screen_keys(parsed, "1", None) == [("key", "1")]


ACCOUNT = """● tsc is fully clean now.
  ⎿  Interrupted · What should Claude do instead?
▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔
  This session belongs to another account

  Started as    someone@example.com
  Using         API key (ANTHROPIC_AUTH_TOKEN)

  To go back, exit, turn the API key on or off (shell, settings, or /config in
  a new session), then resume.

  ❯ Exit Claude Code
    Copy to API key (ANTHROPIC_AUTH_TOKEN) and continue


  enter to confirm · esc to exit
"""


def test_an_unnumbered_menu_still_reaches_the_phone_with_its_options():
    parsed = parsed_screen(ACCOUNT)
    assert [o["label"] for o in parsed["options"]] == ["Exit Claude Code", "Copy to API key (ANTHROPIC_AUTH_TOKEN) and continue"]
    assert [o["current"] for o in parsed["options"]] == [True, False]
    assert parsed["title"].startswith("To go back, exit")
    assert parsed["context"].startswith("This session belongs to another account")
    assert "tsc is fully clean" not in parsed["body"]


def test_an_unnumbered_menu_is_answered_by_moving_the_cursor():
    parsed = parsed_screen(ACCOUNT)
    assert app.screen_keys(parsed, "2", None) == [("key", "Down"), ("key", "Enter")]
    assert app.screen_keys(parsed, "1", None) == [("key", "Enter")]
    assert app.screen_keys(parsed, "escape", None) == [("key", "Escape")]
    below = parsed_screen(ACCOUNT.replace("  ❯ Exit", "    Exit").replace("    Copy to", "  ❯ Copy to"))
    assert app.screen_keys(below, "1", None) == [("key", "Up"), ("key", "Enter")]


# 2026-12-23: the answer above the dialog ended in a numbered list, and the phone offered that list as the choices.
SHIPPED = """● Found and fixed the real bug. Two things shipped:

  1. Parser fix (live): the parser now walks the structure.
  2. Default folders (live): every folder except Junk.

  On the phone: install the update.

"""


def test_a_numbered_list_in_the_conversation_is_not_the_menu():
    parsed = parsed_screen(SHIPPED + ACCOUNT)
    assert [o["label"] for o in parsed["options"]] == ["Exit Claude Code", "Copy to API key (ANTHROPIC_AUTH_TOKEN) and continue"]
    assert "Parser fix" not in parsed["body"]
    assert app.parse_screen(SHIPPED) is None


def test_a_notice_drawn_over_a_dialogs_edge_does_not_let_the_conversation_in():
    edge = next(line for line in ACCOUNT.splitlines() if line.startswith("▔"))
    parsed = parsed_screen(SHIPPED + ACCOUNT.replace(edge, "▔▔▔▔▔▔▔▔▔ ⚠ claude.ai connectors are disabled · Unset it to load them ▔"))
    assert parsed["body"].startswith("This session belongs to another account")


def test_a_prompt_is_not_mistaken_for_an_unnumbered_menu():
    echoed = "❯ the session is stuck on a dialog\n  without options, fix it\n\n● Looking at it.\n"
    assert app.parse_screen(echoed) is None
    typed = "─" * 60 + "\n❯ fix the bridge\n  and test it\n" + "─" * 60 + "\n  ⏵⏵ auto mode on · esc to interrupt\n"
    assert app.parse_screen(typed) is None
    assert app.parse_screen(ACCOUNT.replace("  enter to confirm · esc to exit\n", "")) is None


LETTER = """│  Dear Marcelo,                                │
│                                               │
│  We can't wait to see what you make next.     │
│                    The Claude Code team ✻     │
│  [ something's attached · enter to flip ]     │
╰───────────────────────────────────────────────╯
                                     esc to close"""


def test_a_screen_no_parser_reads_can_still_be_driven_from_the_phone():
    options = app.raw_options("")
    assert all(option["key"] in app.SCREEN_KEYS for option in options)
    assert [option["key"] for option in options] == ["up", "down", "enter", "escape"]
    raw = {"options": options, "raw": True}
    assert app.screen_keys(raw, "down", None) == [("key", "Down")]
    assert app.screen_keys(raw, "enter", None) == [("key", "Enter")]
    assert app.screen_keys(raw, "escape", None) == [("key", "Escape")]


def test_an_unread_overlay_offers_esc_and_names_its_keys():
    assert app.parse_screen(LETTER) is None
    labels = {option["key"]: option["label"] for option in app.raw_options(LETTER)}
    assert labels["enter"] == "enter · flip"
    assert labels["escape"] == "esc · close"
    assert labels["up"] == "↑ move up"


RULE ="\x1b[38;2;136;136;136m" + "─" * 60
STATUS = "\x1b[39m  \x1b[36m[Opus 5.5]\x1b[38;2;153;153;153m │ \x1b[33m\x1b]8;id=1;file:///tmp/x\x1b\\x\x1b]8;;\x1b\\"
EMPTY_BOX = [RULE, '\x1b[39m❯\xa0\x1b[2mTry "write a test for <filepath>"\x1b[0m', RULE, STATUS]
DRAFT_BOX = [
    RULE,
    "\x1b[38;2;153;153;153m❯\xa0\x1b[39mQueremos uma interface melhor. \x1b[38;2;177;185;249m/elicit-ui\x1b[39m umas 7 opções  ",
    "  por features.  ",
    RULE,
    STATUS,
]


def test_a_dim_placeholder_is_not_a_draft():
    assert app.draft_of(EMPTY_BOX) == ""
    assert app.draft_of(["no", "prompt", "here"]) == ""


def test_typed_text_across_wrapped_lines_is_a_draft():
    assert app.draft_of(DRAFT_BOX) == "Queremos uma interface melhor. /elicit-ui umas 7 opções por features."


def test_a_truecolor_two_is_not_dim():
    assert app.lit_text("\x1b[38;2;2;2;2mkept\x1b[2mgone\x1b[22m back") == "kept back"


def fake_desk(monkeypatch, screens):
    sent = []
    monkeypatch.setattr(app.time, "sleep", lambda seconds: None)

    def tmux(*args, stdin=None):
        sent.append(args[0] if args[0] != "send-keys" else args[-1])
        if args[0] == "capture-pane":
            return "\n".join(screens[0] if len(screens) == 1 else screens.pop(0))
        return ""

    monkeypatch.setattr(app, "tmux", tmux)
    return sent


def test_a_desktop_draft_is_stashed_before_the_phone_text_is_sent(monkeypatch):
    sent = fake_desk(monkeypatch, [DRAFT_BOX, DRAFT_BOX, EMPTY_BOX])
    app.type_into("%1", "sim")
    assert [step for step in sent if step != "capture-pane"] == ["C-s", "load-buffer", "paste-buffer", "Enter"]


def test_an_empty_prompt_is_typed_into_without_stashing(monkeypatch):
    sent = fake_desk(monkeypatch, [EMPTY_BOX])
    app.type_into("%1", "sim")
    assert "C-s" not in sent and sent[-1] == "Enter"


def test_a_draft_that_will_not_move_refuses_the_phone_text(monkeypatch):
    sent = fake_desk(monkeypatch, [DRAFT_BOX])
    with pytest.raises(RuntimeError, match="draft"):
        app.type_into("%1", "sim")
    assert "paste-buffer" not in sent


def test_a_rewind_lands_on_the_entry_before_the_prompt(tmp_path):
    path = tmp_path / "s.jsonl"
    side = {"type": "user", "uuid": "side", "parentUuid": "a2", "isSidechain": True, "message": {"role": "user", "content": "helper"}}
    path.write_text("\n".join([
        record("a1", None, "user", "first", "typed"),
        record("a2", "a1", "assistant", [{"type": "text", "text": "ok"}]),
        record("a3", "a2", "user", "second", "typed"),
        json.dumps(side),
    ]) + "\n")
    assert app.rewind_point(path, "a3") == "a2"
    assert app.rewind_point(path, "a1") is None
    for missing in ("gone", "side"):
        with pytest.raises(LookupError):
            app.rewind_point(path, missing)


def test_a_rewound_session_hides_until_it_moves_again():
    rewound = {"old": {"by": "new", "at": 2_000_000_000_000}}
    assert app.rewound_away(rewound, "old", 1_900_000_000_000, live=False)
    assert not app.rewound_away(rewound, "old", 2_100_000_000_000, live=False)
    assert not app.rewound_away(rewound, "old", 1_900_000_000_000, live=True)
    assert not app.rewound_away(rewound, "other", 0, live=False)


class FakeInfo:
    def __init__(self, cwd: str) -> None:
        self.cwd = cwd
        self.custom_title = None
        self.summary = "the title"
        self.first_prompt = "first"


def rewind_bridge(tmp_path, monkeypatch, live=None, status=204):
    monkeypatch.setattr(app, "TRANSCRIPTS", tmp_path)
    monkeypatch.setattr(app, "CHOICES_FILE", tmp_path / "choices.json")
    monkeypatch.setattr(app, "REWOUND_FILE", tmp_path / "rewound.json")
    folder = tmp_path / "-work"
    folder.mkdir()
    (folder / "old.jsonl").write_text("\n".join([
        record("a1", None, "user", "first", "typed"),
        record("a2", "a1", "assistant", [{"type": "text", "text": "ok"}]),
        record("a3", "a2", "user", "second", "typed"),
    ]) + "\n")
    bridge = app.Bridge()
    calls = {"submitted": [], "forked": [], "deleted": [], "ended": []}
    monkeypatch.setattr(bridge, "live_sessions", lambda: {"old": live} if live else {})

    async def settings_of(sid):
        return {"providerID": "claude", "modelID": "claude-opus-5-5", "mode": "plan", "effort": "high"}

    async def submit(_, sid, body, directory):
        calls["submitted"].append((sid, app.prompt_text(body), directory))
        return app.web.Response(status=status)

    def fork_session(sid, directory, point, title):
        calls["forked"].append((sid, point, title))
        return app.SimpleNamespace(session_id="fork")

    monkeypatch.setattr(bridge, "settings_of", settings_of)
    monkeypatch.setattr(app, "submit", submit)
    monkeypatch.setattr(app, "fork_session", fork_session)
    monkeypatch.setattr(app, "get_session_info", lambda sid, directory: FakeInfo("/work"))
    monkeypatch.setattr(app, "session_entries", lambda sid, directory, limit: [{"info": {"id": "k1", "role": "user"}}, {"info": {"id": "k2", "role": "assistant"}}])
    monkeypatch.setattr(app, "delete_session", lambda sid, directory: calls["deleted"].append(sid))
    monkeypatch.setattr(app, "end_process", lambda pid, started: calls["ended"].append(pid))
    return bridge, calls


def call_rewind(bridge, sid, body):
    async def read():
        return body

    request = app.SimpleNamespace(match_info={"sid": sid}, query={}, app={app.BRIDGE: bridge}, json=read)
    return app.asyncio.run(app.rewind(cast(app.web.Request, request)))


def sent_json(answer) -> dict:
    return json.loads(answer.text or "")


def test_a_rewind_branches_before_the_prompt_and_sends_there(tmp_path, monkeypatch):
    bridge, calls = rewind_bridge(tmp_path, monkeypatch, live={"status": "idle", "pid": 4242, "cwd": "/work"})
    events = []
    monkeypatch.setattr(bridge.bus, "emit", lambda kind, data: events.append((kind, data)))
    answer = call_rewind(bridge, "old", {"messageID": "a3", "parts": [{"type": "text", "text": "second, better"}]})
    assert answer.status == 200
    sent = sent_json(answer)
    assert sent["session"]["id"] == "fork" and sent["session"]["title"] == "the title"
    assert sent["kept"] == ["k1"]
    assert calls["forked"] == [("old", "a2", "the title")]
    assert calls["submitted"] == [("fork", "second, better", "/work")]
    assert calls["ended"] == [4242]
    assert bridge.choice("fork") == {"mode": "plan", "effort": "high", "provider": "claude", "model": "opus"}
    assert bridge.rewound["old"]["by"] == "fork"
    assert ("session.replaced", {"sessionID": "old", "info": sent["session"]}) in events


def test_rewinding_the_first_prompt_starts_afresh(tmp_path, monkeypatch):
    bridge, calls = rewind_bridge(tmp_path, monkeypatch)
    answer = call_rewind(bridge, "old", {"messageID": "a1", "parts": [{"type": "text", "text": "start over"}]})
    sent = sent_json(answer)
    assert calls["forked"] == [] and sent["kept"] == []
    assert bridge.fresh[sent["session"]["id"]] == {"directory": "/work", "provider": "claude", "model": "opus"}
    assert calls["submitted"][0][1] == "start over"


def test_a_rewind_that_cannot_send_leaves_no_branch(tmp_path, monkeypatch):
    bridge, calls = rewind_bridge(tmp_path, monkeypatch, status=409)
    answer = call_rewind(bridge, "old", {"messageID": "a3", "parts": [{"type": "text", "text": "again"}]})
    assert answer.status == 409
    assert calls["deleted"] == ["fork"]
    assert "old" not in bridge.rewound


@pytest.mark.parametrize(
    ("body", "live", "status"),
    [
        ({"messageID": "a3"}, None, 400),
        ({"messageID": "a3", "parts": [{"type": "text", "text": "x"}]}, {"status": "busy", "pid": 1}, 409),
        ({"messageID": "nope", "parts": [{"type": "text", "text": "x"}]}, None, 409),
    ],
)
def test_a_rewind_refuses_what_it_cannot_branch(tmp_path, monkeypatch, body, live, status):
    bridge, calls = rewind_bridge(tmp_path, monkeypatch, live=live)
    assert call_rewind(bridge, "old", body).status == status
    assert calls["forked"] == [] and calls["submitted"] == []


USAGE_BODY = {
    "five_hour": {"utilization": 66.0, "utilization_precise": 65.2, "resets_at": "2026-12-06T21:09:59.973210+00:00"},
    "seven_day": {"utilization": 35.0, "utilization_precise": 34.7, "resets_at": "2026-12-12T19:59:59.973231+00:00"},
    "limits": [
        {"kind": "session", "group": "session", "percent": 66, "percent_precise": 65.2, "resets_at": "2026-12-06T21:09:59.973210+00:00", "scope": None},
        {"kind": "weekly_all", "group": "weekly", "percent": 35, "percent_precise": None, "resets_at": "2026-12-12T19:59:59.973231+00:00", "scope": None},
        {"kind": "weekly_scoped", "group": "weekly", "percent": 12, "resets_at": None, "scope": {"display_name": "Opus"}},
        {"kind": "weekly_sonnet", "group": "weekly", "percent": 4, "resets_at": "not a date"},
    ],
}


def test_claude_limits_read_the_server_s_own_list():
    limits = app.claude_limits(USAGE_BODY)
    assert [item["label"] for item in limits] == ["session", "week", "week · opus", "week · sonnet"]
    assert [item["percent"] for item in limits] == [65.2, 35.0, 12.0, 4.0]
    assert limits[0]["resetsAt"] == int(datetime(2026, 12, 6, 21, 9, 59, 973210, tzinfo=timezone.utc).timestamp() * 1000)
    assert limits[2]["resetsAt"] is None and limits[3]["resetsAt"] is None


def test_claude_limits_fall_back_to_the_named_windows():
    body = {key: value for key, value in USAGE_BODY.items() if key != "limits"} | {"seven_day_opus": None}
    assert [(item["label"], item["percent"]) for item in app.claude_limits(body)] == [("session", 65.2), ("week", 34.7)]
    assert app.claude_limits({}) == []


def serve_usage(monkeypatch, tmp_path, answers):
    seen = []

    async def handler(request):
        seen.append((request.path, dict(request.headers)))
        status, body, headers = answers[request.path]
        return app.web.json_response(body, status=status, headers=headers)

    async def run(fetch):
        server = app.web.Application()
        server.router.add_get("/usage", handler)
        server.router.add_get("/balance", handler)
        runner = app.web.AppRunner(server)
        await runner.setup()
        site = app.web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        monkeypatch.setattr(app, "CLAUDE_USAGE_URL", f"http://127.0.0.1:{port}/usage")
        monkeypatch.setattr(app, "DEEPSEEK_BALANCE_URL", f"http://127.0.0.1:{port}/balance")
        try:
            async with app.ClientSession() as http:
                return await fetch(http)
        finally:
            await runner.cleanup()

    creds = tmp_path / "creds.json"
    creds.write_text(json.dumps({"claudeAiOauth": {"accessToken": "tok", "subscriptionType": "pro"}}))
    key = tmp_path / "key"
    key.write_text("sk-test\n")
    monkeypatch.setattr(app, "CLAUDE_CREDENTIALS", creds)
    monkeypatch.setattr(app, "DEEPSEEK_KEY_FILE", key)
    return run, seen


def test_claude_usage_asks_with_the_desktop_sign_in(tmp_path, monkeypatch):
    run, seen = serve_usage(monkeypatch, tmp_path, {"/usage": (200, USAGE_BODY, None)})
    answer = app.asyncio.run(run(app.claude_usage))
    assert answer["limits"][0]["label"] == "session"
    assert seen[0][1]["Authorization"] == "Bearer tok"
    assert seen[0][1]["anthropic-beta"] == "oauth-2025-04-20"


def test_deepseek_usage_reads_every_balance(tmp_path, monkeypatch):
    body = {"is_available": True, "balance_infos": [{"currency": "USD", "total_balance": "58.51"}, "junk"]}
    run, seen = serve_usage(monkeypatch, tmp_path, {"/balance": (200, body, None)})
    assert app.asyncio.run(run(app.deepseek_usage)) == {"available": True, "balances": [{"currency": "USD", "total": "58.51"}]}
    assert seen[0][1]["Authorization"] == "Bearer sk-test"


@pytest.mark.parametrize(
    ("status", "headers", "message", "retry"),
    [
        (401, None, "Anthropic refused the desktop's sign-in", None),
        (429, {"Retry-After": "120"}, "Anthropic asked to slow down", 120.0),
        (429, {"Retry-After": "soon"}, "Anthropic asked to slow down", None),
        (500, None, "Anthropic answered 500", None),
    ],
)
def test_claude_usage_names_what_went_wrong(tmp_path, monkeypatch, status, headers, message, retry):
    run, _ = serve_usage(monkeypatch, tmp_path, {"/usage": (status, {"error": "x"}, headers)})
    with pytest.raises(app.UsageError) as caught:
        app.asyncio.run(run(app.claude_usage))
    assert str(caught.value) == message and caught.value.retry_after == retry


def test_usage_without_credentials_says_so(tmp_path, monkeypatch):
    run, seen = serve_usage(monkeypatch, tmp_path, {})
    monkeypatch.setattr(app, "CLAUDE_CREDENTIALS", tmp_path / "missing.json")
    monkeypatch.setattr(app, "DEEPSEEK_KEY_FILE", tmp_path / "missing")
    for fetch, message in ((app.claude_usage, "not signed in on the desktop"), (app.deepseek_usage, "no DeepSeek key on the desktop")):
        with pytest.raises(app.UsageError, match=message):
            app.asyncio.run(run(fetch))
    assert seen == []


def test_a_usage_source_keeps_its_last_answer_and_backs_off(monkeypatch):
    clock = {"now": 1000.0}
    answers = [{"limits": [1]}, app.UsageError("Anthropic asked to slow down", 600), {"limits": [2]}]
    calls = []

    async def fetch(_http):
        calls.append(clock["now"])
        answer = answers[len(calls) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(app.time, "time", lambda: clock["now"])
    monkeypatch.setattr(app.random, "uniform", lambda a, b: 1.0)
    source = app.UsageSource(fetch)
    read = lambda: app.asyncio.run(source.read())  # noqa: E731
    assert read() == {"limits": [1], "at": 1000000, "error": None}
    clock["now"] += 30
    assert read()["limits"] == [1] and len(calls) == 1
    clock["now"] += 31
    assert read() == {"limits": [1], "at": 1000000, "error": "Anthropic asked to slow down"}
    assert source.next_try == clock["now"] + 600
    clock["now"] += 300
    read()
    assert len(calls) == 2
    clock["now"] += 301
    assert read() == {"limits": [2], "at": int(clock["now"] * 1000), "error": None}
    assert source.misses == 0


def test_an_expired_sign_in_is_named_without_asking_anthropic(tmp_path, monkeypatch):
    run, seen = serve_usage(monkeypatch, tmp_path, {"/usage": (401, {"error": "x"}, None)})
    app.CLAUDE_CREDENTIALS.write_text(json.dumps({"claudeAiOauth": {"accessToken": "tok", "expiresAt": 1000}}))
    with pytest.raises(app.UsageError, match="sign-in expired"):
        app.asyncio.run(run(app.claude_usage))
    assert seen == []


def test_a_sign_in_still_in_date_is_asked_about(tmp_path, monkeypatch):
    run, seen = serve_usage(monkeypatch, tmp_path, {"/usage": (200, USAGE_BODY, None)})
    later = (app.time.time() + 3600) * 1000
    app.CLAUDE_CREDENTIALS.write_text(json.dumps({"claudeAiOauth": {"accessToken": "tok", "expiresAt": later}}))
    assert app.asyncio.run(run(app.claude_usage))["limits"][0]["label"] == "session"
    assert len(seen) == 1


def backed_off_source(monkeypatch, answers: list, retry_after: float | None = None):
    clock = {"now": 1000.0}
    stamp = {"value": 1}
    calls = []

    async def fetch(_http):
        calls.append(clock["now"])
        answer = answers[len(calls) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(app.time, "time", lambda: clock["now"])
    monkeypatch.setattr(app.random, "uniform", lambda a, b: 1.0)
    source = app.UsageSource(fetch, lambda: stamp["value"])
    return source, clock, stamp, calls


def test_a_renewed_sign_in_skips_the_backoff(monkeypatch):
    # Overnight the token lapsed and the source backed off for up to half an hour;
    # once a desktop session renews it the meter must come back within a poll.
    expired = app.UsageError("the desktop's sign-in expired")
    source, clock, stamp, calls = backed_off_source(monkeypatch, [expired, expired, {"limits": [1]}])
    read = lambda: app.asyncio.run(source.read())  # noqa: E731
    assert read()["error"] == "the desktop's sign-in expired"
    clock["now"] += 10
    assert read()["error"] and len(calls) == 1
    clock["now"] += 200
    read()
    assert len(calls) == 2 and source.next_try - clock["now"] == 240
    clock["now"] += 5
    stamp["value"] = 2
    assert read() == {"limits": [1], "at": int(clock["now"] * 1000), "error": None}
    assert len(calls) == 3


def test_a_renewed_sign_in_still_honours_retry_after(monkeypatch):
    slow = app.UsageError("Anthropic asked to slow down", 600)
    source, clock, stamp, calls = backed_off_source(monkeypatch, [slow, {"limits": [1]}])
    read = lambda: app.asyncio.run(source.read())  # noqa: E731
    read()
    clock["now"] += 100
    stamp["value"] = 2
    assert read()["error"] == "Anthropic asked to slow down" and len(calls) == 1
    clock["now"] += 501
    assert read()["error"] is None and len(calls) == 2


def test_a_usage_source_that_never_answered_says_why(monkeypatch):
    async def fetch(_http):
        raise app.ClientError("down")

    source = app.UsageSource(fetch)
    assert app.asyncio.run(source.read()) == {"at": None, "error": "unreachable from the desktop"}
    assert source.misses == 1


def hot(tmp_path, sid: str, text: str = "{}\n") -> Path:
    path = tmp_path / f"{sid}.jsonl"
    path.write_text(text)
    return path


def test_the_first_pass_learns_the_transcripts_without_announcing_them(tmp_path):
    seen: dict = {}
    assert app.changed_transcripts({"a": hot(tmp_path, "a")}, seen, set(), announce_new=False) == []
    assert "a" in seen


def test_a_transcript_that_appears_later_is_announced_even_if_it_never_moves_again(tmp_path):
    # A session the phone opened can stop at a desktop permission prompt seconds
    # after its first message; its file then never changes, so the first sight
    # is the only chance to tell the phone there is something to show.
    path = hot(tmp_path, "fresh")
    seen: dict = {}
    changed = app.changed_transcripts({"fresh": path}, seen, set(), announce_new=True)
    assert changed == [("fresh", int(path.stat().st_mtime * 1000))]
    assert app.changed_transcripts({"fresh": path}, seen, set(), announce_new=True) == []


def test_a_transcript_that_grows_is_announced_unless_the_bridge_runs_it(tmp_path):
    path = hot(tmp_path, "a")
    seen: dict = {}
    app.changed_transcripts({"a": path}, seen, set(), announce_new=False)
    path.write_text("{}\n{}\n")
    assert app.changed_transcripts({"a": path}, seen, {"a"}, announce_new=True) == []
    path.write_text("{}\n{}\n{}\n")
    assert [sid for sid, _ in app.changed_transcripts({"a": path}, seen, set(), announce_new=True)] == ["a"]


def test_a_vanished_transcript_is_skipped(tmp_path):
    assert app.changed_transcripts({"gone": tmp_path / "gone.jsonl"}, {}, set(), announce_new=True) == []


def test_a_live_session_without_a_known_transcript_rescans_soon():
    paths = {"a": Path("a.jsonl")}
    assert not app.rescan_due(100.0, 99.0, {"a": {}}, paths)
    assert app.rescan_due(100.0, 100.0 - app.RESCAN_SOON_SECONDS - 0.1, {"a": {}, "b": {}}, paths)
    assert not app.rescan_due(100.0, 99.5, {"a": {}, "b": {}}, paths)
    assert app.rescan_due(100.0, 100.0 - app.RESCAN_SECONDS - 0.1, {}, paths)


def test_a_session_error_reaches_the_journal(capsys):
    app.Bus().emit("session.error", {"sessionID": "s1", "error": {"name": "UnknownError", "data": {"message": "it broke"}}})
    app.Bus().emit("session.status", {"sessionID": "s1", "status": {"type": "idle"}})
    out = capsys.readouterr().out
    assert "s1" in out and "it broke" in out
    assert "idle" not in out


RULE = "─" * 70
ASKED = [
    {"question": "What should happen on a weak signal? Tick nothing and it always waits.", "header": "Weak signal", "multiSelect": True, "options": [
        {"label": "Drop quality, don't stop", "description": "some songs play compressed"},
        {"label": "A save-data switch", "description": "1. one more button\n2. half the data"},
    ]},
    {"question": "How much may each device keep?", "header": "Offline", "multiSelect": False, "options": [
        {"label": "250 songs (Recommended)", "description": "grows to 1.9 GB"},
        {"label": "About 120 songs", "description": "stays at 0.9 GB"},
    ]},
]
ASK_MULTI = f"""● Measuring first.
{RULE}
  Ask  Weak signal   Offline   Submit

  │ What should happen on a weak signal? Tick nothing and it always
  │ waits.
  ❯ 1. [ ] Drop quality, don't stop
           some songs play compressed
    2. [ ] A save-data switch
           1. one more button
           2. half the data
    3. [ ] Type something else
       Next

  ↑/↓ to navigate · ←/→ to switch · space to toggle · esc to cancel
"""
ASK_SINGLE = f"""{RULE}
  Ask  Weak signal ✔   Offline ✔   Submit

  How much may each device keep?
    1. 250 songs (Recommended)
       grows to 1.9 GB
  ❯ 2. About 120 songs ✔
       stays at 0.9 GB
    3. Type something else

  ↑/↓ to navigate · ←/→ to switch · enter to select · esc to cancel
"""
ASK_REVIEW = f"""{RULE}
  Ask  Weak signal ✔   Offline   Submit

  Weak signal:  "Drop quality, don't stop", "my own words that go on until
                they wrap"
  Offline:      Not answered

  ❯ 1. Submit answers
    2. Cancel

  ↑/↓ to navigate · ←/→ to switch · enter to select · esc to cancel
"""
ASK_LONE = f"""{RULE}
  Ask · Weak signal

  │ What should happen on a weak signal? Tick nothing and it always
  │ waits.
    1. [✔] Drop quality, don't stop
           some songs play compressed
  ❯ 2. [ ] A save-data switch
           1. one more button
           2. half the data
    3. [ ] Type something else
       Submit

  ↑/↓ to navigate · space to toggle · esc to cancel
"""
ASK_CUT = """  │ waits.
    ↑ 1 more
  ❯ 2. [✔] A save-data switch
           1. one more button
           2. half the data
    ↓ 1 more
       Next
 ↑ 4 more lines · Option 2 selected
  ←/→ to switch · space to toggle · esc to cancel
"""


def asked_screen(screen: str, questions: list[dict] = ASKED, previous: dict | None = None) -> dict:
    result = app.read_screen(screen, [{"name": "AskUserQuestion", "input": {"questions": questions}}], previous)
    assert result is not None
    return result


def test_a_redrawn_question_dialog_keeps_its_way_forward():
    parsed = asked_screen(ASK_MULTI)
    assert (parsed["title"], parsed["context"], parsed["step"], parsed["tabs"], parsed["multiple"]) == (ASKED[0]["question"], "", 0, True, True)
    assert parsed["steps"] == [{"label": "Weak signal", "done": False}, {"label": "Offline", "done": False}, {"label": "Submit", "done": False}]
    assert [(o["key"], o["label"], o["checked"], o["text"], o["value"]) for o in parsed["options"]] == [
        ("1", "Drop quality, don't stop", False, False, ""),
        ("2", "A save-data switch", False, False, ""),
        ("3", "Type something else", False, True, ""),
    ]
    assert parsed["options"][1]["detail"] == "1. one more button\n2. half the data"
    assert app.screen_keys(parsed, "next", None) == [("key", "Right")]
    single = asked_screen(ASK_SINGLE)
    assert (single["title"], single["step"], single["multiple"]) == (ASKED[1]["question"], 1, False)
    assert [(o["picked"], o["checked"]) for o in single["options"]] == [(False, None), (True, None), (False, None)]
    assert [step["done"] for step in single["steps"]] == [True, True, False]


def test_a_rule_under_the_dialog_does_not_hide_it():
    for screen in (ASK_MULTI, ASK_REVIEW):
        assert asked_screen(f"{screen}{RULE}\n\n") == asked_screen(screen)


def test_a_redrawn_review_lists_one_answer_per_line():
    parsed = asked_screen(ASK_REVIEW)
    assert (parsed["title"], parsed["review"], parsed["step"]) == (app.SCREEN_REVIEW, True, 2)
    assert parsed["context"] == 'Weak signal: "Drop quality, don\'t stop", "my own words that go on until they wrap"\nOffline: Not answered'
    assert app.screen_keys(parsed, "1", None) == [("key", "1")]
    assert app.screen_keys(parsed, "previous", None) == [("key", "Left")]


def test_a_lone_multiple_choice_is_sent_from_its_submit_line():
    parsed = asked_screen(ASK_LONE, ASKED[:1])
    assert parsed["tabs"] and parsed["solo"]
    assert app.screen_keys(parsed, "next", None) == [("key", "Down"), ("key", "Down"), ("key", "Enter")]
    on_submit = asked_screen(ASK_LONE.replace("  ❯ 2.", "    2.").replace("       Submit", "  ❯    Submit"), ASKED[:1])
    assert app.screen_keys(on_submit, "next", None) == [("key", "Enter")]
    assert app.screen_keys(asked_screen(ASK_LONE.replace("  ❯ 2.", "    2."), ASKED[:1]), "next", None) is None


def test_a_lone_single_choice_needs_no_steps():
    lone = ASK_SINGLE.replace("Ask  Weak signal ✔   Offline ✔   Submit", "Ask · Offline")
    parsed = asked_screen(lone, ASKED[1:])
    assert (parsed["tabs"], parsed["steps"], parsed["step"]) == (False, [], -1)
    assert app.screen_keys(parsed, "3", "60 songs") == [("key", "Down"), ("key", "C-e"), ("repeat", "C-u"), ("text", "60 songs"), ("key", "Enter")]


def test_a_wrapped_typed_answer_is_read_whole_and_cleared_whole():
    typed = ASK_MULTI.replace("  ❯ 1.", "    1.").replace("    3. [ ] Type something else", "  ❯ 3. [✔] wait for the signal and\n           2. tell me about it")
    parsed = asked_screen(typed)
    assert parsed["options"][2]["value"] == "wait for the signal and 2. tell me about it"
    assert app.screen_keys(parsed, "3", "wait") == [("key", "Up"), ("key", "Down"), ("key", "C-e"), ("repeat", "C-u"), ("text", "wait")]


def test_a_short_window_hides_rows_but_not_from_the_card():
    before = asked_screen(ASK_MULTI.replace("[ ] Drop", "[✔] Drop"))
    parsed = asked_screen(ASK_CUT, previous=before)
    assert (parsed["title"], parsed["step"]) == (ASKED[0]["question"], 0)
    assert [(o["label"], o["checked"], o["current"]) for o in parsed["options"]] == [
        ("Drop quality, don't stop", True, False), ("A save-data switch", True, True), ("Type something else", False, False),
    ]
    assert [o["checked"] for o in asked_screen(ASK_CUT)["options"]] == [False, True, False]


def test_another_dialog_on_top_of_a_question_is_read_as_itself():
    pending = [{"name": "AskUserQuestion", "input": {"questions": ASKED}}, {"name": "Bash", "input": {"command": "rm -rf build"}}]
    parsed = app.read_screen(PERMISSION, pending, None)
    assert parsed is not None and parsed["title"] == "Do you want to proceed?"
    assert app.read_screen(ASK_MULTI, [], None) is not None


def test_a_question_drawn_in_an_unknown_way_falls_back_to_raw_keys():
    unknown = "  Which one?\n  ❯ 1) Drop quality\n    2) Save data\n"
    assert app.read_screen(unknown, [{"name": "AskUserQuestion", "input": {"questions": ASKED}}], None) is None
    renamed = ASK_MULTI.replace("Drop quality, don't stop", "Option A")
    assert app.read_screen(renamed, [{"name": "AskUserQuestion", "input": {"questions": ASKED}}], None) is None
    old = [{"question": "Which output format do you want for this task?", "header": "Format", "options": []}, {"question": "Which areas should I include in the work?", "header": "Scope", "options": []}]
    assert asked_screen(QUESTION, old)["tabs"]


def test_a_dialog_seen_before_its_call_is_read_again_once_the_call_is_there(monkeypatch):
    pending: list[dict] = []
    monkeypatch.setattr(app, "pane_of", lambda pid: "%1")
    monkeypatch.setattr(app, "tmux", lambda *args: ASK_LONE)
    monkeypatch.setattr(app, "pending_tools", lambda sid: pending)
    early = app.screen_payload("s1", {"pid": 1}, None)
    assert early is not None and not early["tabs"]
    pending.append({"name": "AskUserQuestion", "input": {"questions": ASKED[:1]}})
    late = app.screen_payload("s1", {"pid": 1}, early)
    assert late is not None and late["tabs"] and late["title"] == ASKED[0]["question"]
    assert app.screen_payload("s1", {"pid": 1}, late) is late


HELD = f"""  Send or clear your message to answer · ctrl+s to stash

{RULE}
❯ 1. half typed
{RULE}
  [Opus 5.5] │ m
  ⏵⏵ auto mode on (shift+tab to cycle)
"""


def test_a_dialog_kept_waiting_by_a_half_typed_prompt_says_so():
    footer = "  ↑/↓ to navigate · ←/→ to switch · space to toggle · esc to cancel\n"
    held = asked_screen(ASK_MULTI.replace(footer, HELD).replace("  ❯ 1.", "    1."))
    assert held["held"] and held["title"] == ASKED[0]["question"]
    assert [o["label"] for o in held["options"][:2]] == ["Drop quality, don't stop", "A save-data switch"]
    assert not any(o["current"] for o in held["options"])
    assert app.screen_id("s1", held, []) != app.screen_id("s1", held | {"held": False}, [])
    permission = app.read_screen(PERMISSION.replace(" ❯ 1.", "   1.") + HELD, [{"name": "Bash", "input": {}}], None)
    assert permission is not None and permission["held"] and [o["key"] for o in permission["options"]] == ["1", "2", "3"]


def test_a_transcript_quoting_the_held_line_does_not_hold_the_dialog():
    quoted = "  Send or clear your message to answer · ctrl+s to stash\n" + ASK_MULTI
    assert not asked_screen(quoted).get("held")


class HeldBridge:
    """A bridge whose dialog is seen held, then half drawn, then free."""

    def __init__(self, *seen: dict | None):
        self.seen = list(seen)

    async def sync_screen(self, sid: str, live: dict, patient: bool = True) -> dict | None:
        return self.seen.pop(0) if len(self.seen) > 1 else self.seen[0]


def test_a_held_dialog_is_freed_with_one_ctrl_s(monkeypatch):
    sent = []
    monkeypatch.setattr(app, "tmux", lambda *args: sent.append(args))
    monkeypatch.setattr(app, "SCREEN_STEP_SECONDS", 0)
    held = asked_screen(ASK_MULTI + HELD)
    free = asked_screen(ASK_MULTI)
    undrawn = free | {"options": [o | {"current": False} for o in free["options"]]}
    freed = app.asyncio.run(app.free_dialog(cast(app.Bridge, HeldBridge(held, None, undrawn, free)), "s1", {}, "%1"))
    assert freed is free
    assert sent == [("send-keys", "-t", "%1", "C-s")]
    assert app.asyncio.run(app.free_dialog(cast(app.Bridge, HeldBridge(held)), "s1", {}, "%1")) is None


def call_file(query):
    request = app.SimpleNamespace(query=query)
    return app.asyncio.run(app.file_get(cast(app.web.Request, request)))


def test_a_sent_file_is_served_by_its_path_or_from_the_session_folder(tmp_path):
    song = tmp_path / "out" / "voz feminina.m4a"
    song.parent.mkdir()
    song.write_bytes(b"\x00\x00\x00\x18ftypM4A ")
    answer = call_file({"path": str(song)})
    assert isinstance(answer, app.web.FileResponse)
    assert answer.headers["Content-Type"] == "audio/mp4"
    assert answer.headers["Content-Disposition"] == "inline; filename*=UTF-8''voz%20feminina.m4a"
    relative = call_file({"path": "out/voz feminina.m4a", "directory": str(tmp_path)})
    assert isinstance(relative, app.web.FileResponse)
    assert call_file({"path": str(tmp_path / "out" / "x.nix")}).status == 404


def test_a_folder_a_missing_path_or_an_unreadable_file_is_refused(tmp_path):
    assert call_file({}).status == 400
    assert call_file({"path": "  "}).status == 400
    assert call_file({"path": str(tmp_path)}).status == 404
    locked = tmp_path / "locked.txt"
    locked.write_text("no")
    locked.chmod(0)
    try:
        assert call_file({"path": str(locked)}).status == 403
    finally:
        locked.chmod(0o600)


def call_files(handler, query):
    request = app.SimpleNamespace(query=query)
    answer = app.asyncio.run(handler(cast(app.web.Request, request)))
    return answer.status, json.loads(answer.text)


def test_a_folder_lists_folders_files_and_broken_links_with_the_hidden_ones_last(tmp_path):
    (tmp_path / ".secret").write_text("x")
    (tmp_path / "Zeta").mkdir()
    (tmp_path / "ação.txt").write_text("four")
    (tmp_path / "gone").symlink_to(tmp_path / "nowhere")
    status, said = call_files(app.files_list, {"path": str(tmp_path)})
    assert status == 200
    assert (said["path"], said["parent"], said["total"]) == (str(tmp_path), str(tmp_path.parent), 4)
    assert [(e["name"], e["dir"]) for e in said["entries"]] == [("ação.txt", False), ("gone", False), ("Zeta", True), (".secret", False)]
    assert said["entries"][0]["size"] == 4
    assert said["entries"][1]["broken"]


def test_a_folder_that_is_gone_locked_or_a_file_says_so(tmp_path):
    (tmp_path / "f").write_text("")
    locked = tmp_path / "locked"
    locked.mkdir(mode=0)
    try:
        assert call_files(app.files_list, {"path": str(locked)})[0] == 403
    finally:
        locked.chmod(0o700)
    assert call_files(app.files_list, {"path": str(tmp_path / "x")})[0] == 404
    assert call_files(app.files_list, {"path": str(tmp_path / "f")})[0] == 404


def test_a_folder_on_a_dead_mount_is_reported_instead_of_waited_on(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "FILES_SECONDS", 0.05)
    monkeypatch.setattr(app, "list_files", lambda folder: app.time.sleep(0.3))
    assert call_files(app.files_list, {"path": str(tmp_path)})[0] == 504


@pytest.mark.skipif(shutil.which("fd") is None, reason="needs fd")
def test_search_wants_every_word_and_puts_names_that_start_with_it_first(tmp_path):
    for name in ("sub/Relatorio final.pdf", "meu relatorio.txt", "final.txt", "node_modules/relatorio.js", "-relatorio [1].txt"):
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(name)
    status, said = call_files(app.files_search, {"path": str(tmp_path), "q": " relatorio "})
    assert status == 200
    assert said["entries"][0]["path"] == str(tmp_path / "sub" / "Relatorio final.pdf")
    assert {e["name"] for e in said["entries"]} == {"Relatorio final.pdf", "meu relatorio.txt", "-relatorio [1].txt"}
    assert [e["name"] for e in call_files(app.files_search, {"path": str(tmp_path), "q": "FINAL relat"})[1]["entries"]] == ["Relatorio final.pdf"]
    assert [e["name"] for e in call_files(app.files_search, {"path": str(tmp_path), "q": "-relatorio [1]"})[1]["entries"]] == ["-relatorio [1].txt"]
    assert call_files(app.files_search, {"path": str(tmp_path), "q": " "})[0] == 400


# Read off the window the phone opened in a folder Claude Code had never run in (2026-12-21).
TRUST = "\n".join([
    "─" * 110,
    " Trust this folder?",
    " /home/m/Projects/golly",
    " Files here can run code without asking. Learn more",
    " ❯ No, exit",
    "   Yes, I trust this folder",
    " enter to confirm · esc to cancel",
    "",
])


def test_a_folder_trust_dialog_is_a_card_the_phone_can_answer(monkeypatch):
    monkeypatch.setattr(app, "tmux", lambda *args, stdin=None: TRUST if args[0] == "capture-pane" else "")
    card = app.starting_payload("s1", "%9", None)
    assert card is not None
    assert [o["label"] for o in card["options"]] == ["No, exit", "Yes, I trust this folder"]
    assert "/home/m/Projects/golly" in card["body"]
    assert app.screen_keys(card, "2", None) == [("key", "Down"), ("key", "Enter")]


def test_a_window_still_drawing_is_not_a_card(monkeypatch):
    monkeypatch.setattr(app, "tmux", lambda *args, stdin=None: "\n\n Claude Code v2.1.353\n" if args[0] == "capture-pane" else "")
    assert app.starting_payload("s1", "%9", None) is None


def starting_bridge(monkeypatch, tmp_path, screens, live, alive):
    monkeypatch.setattr(app, "CHOICES_FILE", tmp_path / "choices.json")
    monkeypatch.setattr(app, "REWOUND_FILE", tmp_path / "rewound.json")
    monkeypatch.setattr(app, "session_cwd", lambda sid: None)
    monkeypatch.setattr(app, "open_window", lambda directory, command: ("2:7", "%9"))
    monkeypatch.setattr(app, "desk_ready", lambda pane: True)
    monkeypatch.setattr(app, "pane_alive", lambda pane: alive.pop(0) if len(alive) > 1 else alive[0])
    monkeypatch.setattr(app, "tmux", lambda *args, stdin=None: (screens.pop(0) if len(screens) > 1 else screens[0]) if args[0] == "capture-pane" else "")
    real_sleep = app.asyncio.sleep
    monkeypatch.setattr(app.asyncio, "sleep", lambda seconds: real_sleep(0))
    bridge = app.Bridge()
    events = []
    monkeypatch.setattr(bridge.bus, "emit", lambda kind, payload: events.append((kind, payload)))
    monkeypatch.setattr(bridge, "live_sessions", lambda: live.pop(0) if len(live) > 1 else live[0])
    return bridge, events


def test_a_dialog_before_the_session_starts_reaches_the_phone_and_clears(monkeypatch, tmp_path):
    ready = {"s1": {"status": "idle", "pid": 1}}
    bridge, events = starting_bridge(monkeypatch, tmp_path, [TRUST, TRUST, "❯ \n"], [{}, {}, {}, ready], [True])
    assert app.asyncio.run(bridge.bring_up("s1", "/home/m/Projects/golly", "claude", "opus")) == "%9"
    kinds = [kind for kind, _ in events]
    assert kinds == ["screen.asked", "screen.cleared"]
    assert events[0][1]["sessionID"] == "s1" and events[0][1]["options"][1]["label"] == "Yes, I trust this folder"
    assert bridge.screens == {} and bridge.starting == {}


def test_answering_no_ends_the_start_with_a_reason(monkeypatch, tmp_path):
    bridge, events = starting_bridge(monkeypatch, tmp_path, [TRUST], [{}], [True, True, False])
    with pytest.raises(RuntimeError, match="before the session started"):
        app.asyncio.run(bridge.bring_up("s1", "/home/m/Projects/golly", "claude", "opus"))
    assert [kind for kind, _ in events] == ["screen.asked", "screen.cleared"]
    assert bridge.screens == {} and bridge.starting == {}


SURE = "\n".join([
    "▔" * 80,
    "  Copy this session to someone@example.com?",
    "",
    "  Continuing this conversation in a new account shares its history, including the files that Claude read, with that account.",
    "",
    "    Continue",
    "  ❯ Go Back",
    "",
    "  enter to confirm · esc to cancel",
    "",
])


def carried_bridge(monkeypatch, tmp_path, screens, live):
    pressed = []
    bridge, events = starting_bridge(monkeypatch, tmp_path, screens, live, [True])
    monkeypatch.setattr(app, "press_into", lambda pane, steps: pressed.append([value for _, value in steps]))
    monkeypatch.setattr(app, "get_session_info", lambda sid, directory: None)
    bridge.choose("old", provider="claude", model="opus", mode="plan", effort="high")
    events.clear()
    return bridge, events, pressed


def test_switching_accounts_answers_both_questions_and_the_phone_follows_the_copy(monkeypatch, tmp_path):
    asking = {"old": {"status": "waiting", "pid": 7}}
    copied = {"new": {"status": "idle", "pid": 7}}
    bridge, events, pressed = carried_bridge(monkeypatch, tmp_path, [SHIPPED + ACCOUNT, SURE], [{}, asking, asking, copied])
    assert app.asyncio.run(bridge.bring_up("old", "/home/m", "claude", "opus")) == "%9"
    assert pressed == [["Down", "Enter"], ["Up", "Enter"]]
    assert [kind for kind, _ in events] == ["session.settings", "session.replaced"]
    said = events[1][1]
    assert said["sessionID"] == "old" and said["info"]["id"] == "new" and said["info"]["modelID"] == "opus"
    assert bridge.choice("new") == {"mode": "plan", "effort": "high", "provider": "claude", "model": "opus"}
    assert bridge.rewound["old"]["by"] == "new"
    assert bridge.carrying == set() and bridge.starting == {}


def test_a_question_the_switch_cannot_answer_goes_to_the_phone(monkeypatch, tmp_path):
    asking = {"old": {"status": "waiting", "pid": 7}}
    bridge, events, _ = carried_bridge(monkeypatch, tmp_path, [ACCOUNT], [asking])
    monkeypatch.setattr(app, "pane_of", lambda pid: "%9")
    monkeypatch.setattr(app, "pending_tools", lambda sid: [])
    bridge.carrying.add("old")
    assert app.asyncio.run(bridge.sync_screen("old", asking["old"])) is None
    bridge.carrying.discard("old")
    card = app.asyncio.run(bridge.sync_screen("old", asking["old"]))
    assert card is not None and card["options"][1]["label"].startswith("Copy to")
    assert [kind for kind, _ in events] == ["screen.asked"]


def test_only_the_same_window_counts_as_the_copy():
    lives = {"other": {"pid": 3, "tmux": "2:@4.%5"}, "new": {"pid": 7, "tmux": "2:@9.%9"}}
    assert app.moved_to("%9", 7, lives, {"old"}) == "new"
    assert app.moved_to("%9", None, lives, {"old"}) == "new"
    assert app.moved_to("%9", 7, lives, {"old", "new"}) is None
    assert app.moved_to("%1", 8, lives, {"old"}) is None


def test_a_session_that_never_takes_its_message_holds_back_no_other(monkeypatch):
    # 2026-12-22: one thing that hung locked the phone out of every session.
    typed: list[tuple[str, str]] = []
    freed = threading.Event()

    def type_into(pane, text):
        if pane == "%1":
            freed.wait(30)
        typed.append((pane, text))

    live = {"stuck": {"name": "stuck", "status": "idle", "pid": 1}, "fine": {"name": "fine", "status": "idle", "pid": 2}}
    monkeypatch.setattr(app, "load_password", lambda: None)
    monkeypatch.setattr(app, "type_into", type_into)
    monkeypatch.setattr(app, "pane_of", lambda pid: f"%{pid}")
    monkeypatch.setattr(app, "session_entries", lambda sid, directory, limit: [])
    monkeypatch.setattr(app.Bridge, "live_sessions", lambda self: live)

    async def scenario():
        served = app.make_app()
        served.on_startup.clear()
        served.on_cleanup.clear()
        async with TestClient(TestServer(served)) as phone:
            say = lambda sid, text: phone.post(f"/session/{sid}/prompt_async", json={"parts": [{"type": "text", "text": text}]})
            held = [app.asyncio.ensure_future(say("stuck", f"held {n}")) for n in range(8)]
            try:
                await app.asyncio.sleep(0.2)
                async with app.asyncio.timeout(2):
                    assert (await say("fine", "are you there")).status == 204
                    assert (await phone.get("/session/stuck/message")).status == 200
                    assert (await phone.get("/screen")).status == 200
                assert typed == [("%2", "are you there")]
                assert not any(task.done() for task in held)
            finally:
                freed.set()
                await app.asyncio.gather(*held)

    app.asyncio.run(scenario())


def saved(sid: str, cwd: str, at: int):
    return app.SDKSessionInfo(session_id=sid, summary=sid, last_modified=at, cwd=cwd)


def test_every_open_session_is_listed(monkeypatch):
    now = 1_798_000_000_000
    store = [saved(f"recent-{n}", "/work", now - n) for n in range(5)] + [saved("old", "/work", now - 9_000_000)]
    live = {
        "old": {"name": "old", "status": "idle", "cwd": "/moved/since", "pid": 1, "startedAt": now - 9_000_000},
        "unsaid": {"name": "unsaid", "status": "idle", "cwd": "/work", "pid": 2, "startedAt": now + 1},
    }
    monkeypatch.setattr(app, "list_sessions", lambda directory, limit: [s for s in store if directory in (None, s.cwd)][:limit])
    monkeypatch.setattr(app, "get_session_info", lambda sid, directory: next((s for s in store if s.session_id == sid and directory in (None, s.cwd)), None))
    monkeypatch.setattr(app, "transcript_models", lambda sids: {})
    bridge = app.Bridge()
    monkeypatch.setattr(bridge, "live_sessions", lambda: live)

    def ids(sessions):
        return [session["id"] for session in sessions if session.get("live")]

    assert ids(app.asyncio.run(bridge.sessions(None, 1))) == ["old", "unsaid"]
    assert ids(app.asyncio.run(bridge.sessions("/work", 2))) == ["unsaid"]
    assert ids(app.asyncio.run(bridge.sessions("/moved/since", 2))) == ["old"]
    found = app.asyncio.run(bridge.find("", 3))
    assert [session["id"] for session in found] == ["unsaid", "recent-0", "recent-1", "recent-2", "old"]
    assert found[0]["title"] == "unsaid" and found[0]["directory"] == "/work" and found[0]["time"]["updated"] == now + 1


def test_a_live_session_s_card_names_the_model_on_screen_not_the_last_answer(monkeypatch):
    # The transcript's last answer was by deepseek, but the terminal has since
    # been switched to opus. The card must follow the screen, or it disagrees
    # with the chat, which reads the screen.
    now = 1_798_000_000_000
    sid = "switched"
    store = [saved(sid, "/work", now)]
    live = {sid: {"name": "switched", "status": "idle", "cwd": "/work", "pid": 7, "startedAt": now}}
    monkeypatch.setattr(app, "list_sessions", lambda directory, limit: [s for s in store if directory in (None, s.cwd)][:limit])
    monkeypatch.setattr(app, "get_session_info", lambda sid, directory: next((s for s in store if s.session_id == sid), None))
    monkeypatch.setattr(app, "transcript_models", lambda sids: {sid: "deepseek-v4-pro"})
    monkeypatch.setattr(app, "pane_of", lambda pid: "%7")
    monkeypatch.setattr(app, "pane_lines", lambda pane: ["─" * 60, "  [Opus 5.6] │ m"])
    bridge = app.Bridge()
    monkeypatch.setattr(bridge, "live_sessions", lambda: live)
    [card] = app.asyncio.run(bridge.sessions(None, 1))
    assert (card["providerID"], card["modelID"]) == ("claude", "opus")
