from __future__ import annotations

import asyncio
import base64
import json
import math
import mimetypes
import random
import re
import os
import secrets
import signal
import stat
import subprocess
import textwrap
import time
import uuid
from collections.abc import Awaitable, Callable
from contextlib import AsyncExitStack
from hashlib import sha1
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote

import procfs
from aiohttp import ClientError, ClientSession, ClientTimeout, web
from gpu_lock import GpuBusy, gpu_lock
from gpu_lock_ollama import evict_model
from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    PermissionResultAllow,
    PermissionResultDeny,
    ResultMessage,
    StreamEvent,
    SystemMessage,
    TextBlock,
    ThinkingBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
    delete_session,
    fork_session,
    get_session_info,
    get_session_messages,
    list_sessions,
    rename_session,
)
from claude_agent_sdk.types import SDKSessionInfo, SettingSource

HOME = Path(os.environ.get("HOME", "/home/m"))
HOST = os.environ.get("CLAUDE_BRIDGE_HOST", "0.0.0.0")
PORT = int(os.environ.get("CLAUDE_BRIDGE_PORT", "4097"))
USER = os.environ.get("CLAUDE_BRIDGE_USER", "claude")
PASSWORD_FILE = Path(os.environ.get("CLAUDE_BRIDGE_PASSWORD_FILE", "~/.local/state/claude-bridge/server-password")).expanduser()
DEEPSEEK_KEY_FILE = Path(os.environ.get("CLAUDE_BRIDGE_DEEPSEEK_KEY", "/run/secrets/deepseek/api_key"))
CLI_PATH = os.environ.get("CLAUDE_BRIDGE_CLI") or None
IDLE_SECONDS = int(os.environ.get("CLAUDE_BRIDGE_IDLE_SECONDS", "900"))
SESSIONS_INDEX = HOME / ".claude" / "sessions"
TRANSCRIPTS = HOME / ".claude" / "projects"
USER_SETTINGS = HOME / ".claude" / "settings.json"
PLANS = HOME / ".claude" / "plans"
UPLOADS = HOME / ".cache" / "claude-bridge" / "uploads"
IMAGE_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif"}
TMUX = os.environ.get("CLAUDE_BRIDGE_TMUX", "tmux")
FINDER = os.environ.get("CLAUDE_BRIDGE_FIND", "claude-find")
FIND_REINDEX_SECONDS = 15
MARKER = re.compile(r"⟦[nracdwu]:|⟧")
finder_state = {"indexed": 0.0}
TMUX_SOCKET = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")) / f"tmux-{os.getuid()}" / "default"
WATCH_SECONDS = 1.0
HOT_SECONDS = 900
RESCAN_SECONDS = 15
RESCAN_SOON_SECONDS = 2
PROJECTS_TTL = 10
VERSION = "claude-bridge/1"
DEEPSEEK_BASE_URL = "https://api.deepseek.com/anthropic"
OLLAMA_URL = os.environ.get("CLAUDE_BRIDGE_OLLAMA_URL", "http://127.0.0.1:11434")
LOCAL_MODELS = {spec["name"]: spec for spec in json.loads(os.environ.get("CLAUDE_BRIDGE_LOCAL_MODELS") or "[]")}
LOCAL_LINGER_SECONDS = int(os.environ.get("CLAUDE_BRIDGE_LOCAL_LINGER", "60"))
LOCAL_TURN_SECONDS = 600
# How long a terminal may take to show as working after its prompt was let through, and how often a turn that began
# without asking tries for the GPU again.
TURN_GRACE_SECONDS = 5
TURN_RETRY_SECONDS = 15
GPU_HOLDER = "claude-bridge"
PROVIDERS = {
    "claude": {"name": "Claude Code", "default": "default", "models": ["default", "fable", "opus", "sonnet", "haiku"]},
    "deepseek": {"name": "DeepSeek via Claude Code", "default": "deepseek-v4-pro", "models": ["deepseek-v4-pro", "deepseek-v4-flash"]},
}
if LOCAL_MODELS:
    PROVIDERS["local"] = {"name": "Local models via Claude Code", "default": next(iter(LOCAL_MODELS)), "models": list(LOCAL_MODELS)}
MODES = ("auto", "default", "acceptEdits", "plan")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
CHOICES_FILE = HOME / ".local" / "state" / "claude-bridge" / "choices.json"
CHOICES_KEPT = 400
REWOUND_FILE = HOME / ".local" / "state" / "claude-bridge" / "rewound.json"
REWOUND_KEPT = 4000
INPUT_KEYS = ("command", "description", "file_path", "pattern", "path", "url", "query")
SETTING_SOURCES: list[SettingSource] = ["user", "project", "local"]
SCREEN_OPTION = re.compile(r"^(\s*)(?:❯\s*)?(\d)\.\s+(.*?)\s*$")
SCREEN_RULE = re.compile(r"^\s*[─━]{12,}(?: [^─━\s][^─━]* [─━]+)?\s*$")
SCREEN_SGR = re.compile(r"\x1b\[([0-9;]*)m")
SCREEN_LINK = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
# Claude Code can draw a notice over a dialog's top edge, so a few ▔ at the start and one at the end still make one.
SCREEN_DASH = re.compile(r"^\s*(?:[╌┄▔]{12,}|▔{4,}.*▔)\s*$")
SCREEN_FOOTER = re.compile(r"Esc to cancel|Enter to select|to navigate|ctrl\+g to edit|Tab to amend")
SCREEN_TEXT = re.compile(r"type something|tell claude", re.I)
SCREEN_TABS = re.compile(r"^\s*←.*→\s*$")
SCREEN_TAB = re.compile(r"^([☐☒✔])\s+(.+)$")
SCREEN_BOX = re.compile(r"^\[([ ✔])\]\s+(.*)$")
SCREEN_ASIDE = re.compile(r"^chat about this$", re.I)
SCREEN_REVIEW = "Review your answers"
SCREEN_REVIEW_ROWS = ["Submit answers", "Cancel"]
SCREEN_MORE = re.compile(r"^\s*([↑↓]) \d+ more\b")
OWN_ROW = "Type something else"
SCREEN_OWN = re.compile(r"^type something(?: else)?\.?$", re.I)
SCREEN_HELD = re.compile(r"^\s*Send or clear your message to answer\b.*ctrl\+s to stash\s*$")
SCREEN_ASK = re.compile(r"^\s*Ask(?:\s{2,}| · )")
SCREEN_SUBMIT = re.compile(r"^\s*(❯)?\s*(?:Submit|Next)\s*$")
SCREEN_BORDER = re.compile(r"^│ ?")
SCREEN_PICKED = re.compile(r"\s+✔$")
SCREEN_CURSOR = re.compile(r"^(\s*)❯\s+(\S.*?)\s*$")
SCREEN_MENU_END = re.compile(r"enter to (?:confirm|select|continue)|esc to (?:exit|cancel|go back)", re.I)
SCREEN_STEP_SECONDS = 0.15
# Since 2.1.355 a session belongs to the account that started it, and resuming it on another one asks twice before it
# goes on as a copy under a new id. Picking the other model on the phone is that answer already.
SCREEN_CARRY = ((re.compile(r"^This session belongs to another account\b"), re.compile(r"^Copy to .+ and continue$")),
                (re.compile(r"^Copy this session to .+\?"), re.compile(r"^Continue$")))
CARRY_SECONDS = 8
# Ctrl+U clears one wrapped line at a time, and a dictated answer can fill a dozen.
SCREEN_REPEATS = 40
SCREEN_FREE_TRIES = 16
SCREEN_KEYS = {"escape": "Escape", "next": "Right", "previous": "Left", "up": "Up", "down": "Down", "enter": "Enter"}
# A screen no parser reads still goes out with keys that drive it, so a card never arrives without a way to answer.
# Esc is always among them: an overlay like the year-end letter is left only by esc, and without it the phone was stuck.
SCREEN_RAW_KEYS = (("up", "↑ move up", ""), ("down", "↓ move down", ""), ("enter", "enter", "enter"), ("escape", "esc · close or go back", "esc"))
# The footer of a screen names its own keys ("enter to flip", "esc to close"); the verb makes the card say what a key does.
SCREEN_RAW_HINT = re.compile(r"\b(esc|enter) to ([a-z][a-z']*(?: [a-z][a-z']*){0,2})(?= *(?:·|\]|,|\)|$))", re.I | re.M)
SCREEN_EDGE = re.compile(r"^\s*[─━]{12,}")
SCREEN_EFFORT = re.compile(r"[○◐●◉◈]\s+(low|medium|high|xhigh|max) · /effort")
SCREEN_PICKED_EFFORT = re.compile(r"[○◐●◉◈]\s+(\w+) effort( \(default\))?\s+←/→")
SCREEN_MODEL = re.compile(r"\[(deepseek-v4-pro|deepseek-v4-flash|cc-[\w.-]+|Opus|Sonnet|Haiku|Fable)\b[^\]]*\]")
SCREEN_MODES = (("auto mode on", "auto"), ("manual mode on", "default"), ("accept edits on", "acceptEdits"), ("plan mode on", "plan"))
SCREEN_PICKER = "Select model"
SCREEN_TAIL_BYTES = 262144
SCREEN_MISSES = 2
SCREEN_PIECES = re.compile(r" · |, |\s{2,}")
SCREEN_BACKGROUND = re.compile(r"^\d+ [a-z][a-z ]*[a-z]$")
BACKGROUND_SECONDS = 3
DESK_COMMANDS = {"claude": "claude", "deepseek": "deepseek", "local": "muse"}
DESK_MODES = {"default": "manual"}
DESK_READY_SECONDS = 45
# A dialog before the session starts (a folder's trust, since Claude Code 2.1.353 no longer lets the home folder's
# trust cover the folders under it) waits for an answer from the phone, which can take longer than a start.
DESK_ANSWER_SECONDS = 600
DESK_FALLBACK_SESSION = os.environ.get("CLAUDE_BRIDGE_TMUX_SESSION", "claude")
DESK_WINDOW = "#{session_name}:#{window_index} #{pane_id}"
CLOSE_SECONDS = 6
TAIL_REACH = (65536, 1048576)
COMMANDS_TTL = 300
COMMAND_ELSEWHERE = re.compile(r"sessions only\)\s*$")
tail_models: dict[Path, tuple[tuple[int, int], str | None]] = {}
tail_answers: dict[Path, tuple[tuple[int, int], tuple[str, float] | None]] = {}
# What Claude Code calls an answer refused because the plan, the credits or the balance ran out. A 429 without one of
# these is a server asking to slow down, which passes by itself in seconds.
SPENT_ERRORS = {"usage_limit_reached", "model_requires_usage_credits"}
CLAUDE_CREDENTIALS = HOME / ".claude" / ".credentials.json"
CLAUDE_USAGE_URL = os.environ.get("CLAUDE_BRIDGE_CLAUDE_USAGE_URL", "https://api.anthropic.com/api/oauth/usage")
DEEPSEEK_BALANCE_URL = os.environ.get("CLAUDE_BRIDGE_DEEPSEEK_BALANCE_URL", "https://api.deepseek.com/user/balance")
USAGE_FRESH_SECONDS = 60
USAGE_BACKOFF_CAP = 1800
USAGE_WINDOWS = (("five_hour", "session"), ("seven_day", "week"), ("seven_day_opus", "week · opus"), ("seven_day_sonnet", "week · sonnet"))

PASSWORD = web.AppKey("password", object)
BRIDGE = web.AppKey("bridge", object)
USAGE = web.AppKey("usage", object)


def now_ms() -> int:
    return int(time.time() * 1000)


def to_ms(value) -> int:
    if value is None:
        return 0
    if isinstance(value, datetime):
        return int(value.timestamp() * 1000)
    if isinstance(value, (int, float)):
        return int(value if value > 1e11 else value * 1000)
    try:
        return int(datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return 0


def load_password() -> str | None:
    try:
        text = PASSWORD_FILE.read_text(encoding="utf-8").strip()
        if text:
            return text
    except OSError:
        pass
    try:
        PASSWORD_FILE.parent.mkdir(parents=True, exist_ok=True)
        text = secrets.token_urlsafe(24)
        tmp = PASSWORD_FILE.with_suffix(".tmp")
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, PASSWORD_FILE)
        return text
    except OSError:
        return None


def text_of(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(block.get("text", "") for block in content if isinstance(block, dict) and block.get("type") == "text")
    return ""


def blocks_of(content) -> list[dict]:
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    if isinstance(content, list):
        return [block for block in content if isinstance(block, dict)]
    return []


def picked_labels(answer, options) -> list[str]:
    if not isinstance(answer, str) or not answer:
        return []
    labels = {o.get("label") for o in options if isinstance(o, dict)}
    if answer in labels:
        return [answer]
    out: list[str] = []
    held: list[str] = []
    for piece in answer.split(", "):
        held.append(piece)
        if ", ".join(held) in labels:
            out.append(", ".join(held))
            held = []
    if held:
        out.append(", ".join(held))
    return out


def question_answers(tool: str, data: dict, result) -> dict | None:
    # Claude Code joins a multiple choice into one string; the phone wants opencode's per-question lists.
    if tool != "AskUserQuestion" or not isinstance(result, dict) or not isinstance(result.get("answers"), dict):
        return None
    asked = [q for q in data.get("questions") or [] if isinstance(q, dict)]
    return {"answers": [picked_labels(result["answers"].get(q.get("question")), q.get("options") or []) for q in asked]}


def summarize(tool: str, data: dict) -> str:
    for key in INPUT_KEYS:
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip().splitlines()[0][:200]
    return tool


def local_name(model: str | None) -> str | None:
    name = (model or "").removesuffix(":latest")
    return name if name in LOCAL_MODELS else None


def still_runs(pid: int) -> bool:
    """Whether a process is there and not only waiting for its parent to notice that it ended."""
    try:
        return procfs.stat(f"/proc/{pid}")[1][0] not in ("Z", "X")
    except (OSError, ValueError, IndexError):
        return False


def local_desk_model(pid) -> str | None:
    try:
        env = dict(pair.partition("=")[::2] for pair in Path(f"/proc/{int(pid)}/environ").read_text(errors="replace").split("\0"))
    except (OSError, ValueError, TypeError):
        return None
    return local_name(env.get("ANTHROPIC_MODEL")) if env.get("ANTHROPIC_BASE_URL") == OLLAMA_URL else None


async def ollama_holds(model: str) -> bool:
    try:
        async with ClientSession(timeout=ClientTimeout(total=5)) as http, http.get(f"{OLLAMA_URL}/api/ps") as got:
            return any(str(held.get("name", "")).removesuffix(":latest") == model for held in (await got.json()).get("models") or [])
    except (ClientError, ValueError, asyncio.TimeoutError):
        return False


def configured_model() -> str:
    try:
        model = json.loads(USER_SETTINGS.read_text(encoding="utf-8")).get("model")
    except (OSError, ValueError, AttributeError):
        model = None
    return model if isinstance(model, str) and model else "default"


def provider_of(model: str | None) -> str:
    # A local model that was retired still names the sessions it answered.
    if local_name(model) or (LOCAL_MODELS and model and model.startswith("cc-")):
        return "local"
    return "deepseek" if model and model.startswith("deepseek") else "claude"


def model_alias(provider: str, model: str | None) -> str:
    known = PROVIDERS[provider]["models"]
    if provider != "claude":
        name = local_name(model) or model or ""
        return name if name in known else PROVIDERS[provider]["default"]
    return next((alias for alias in known[1:] if model and alias in model), "default")


def read_state(path: Path) -> dict[str, dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_state(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    spare = path.with_suffix(".tmp")
    spare.write_text(json.dumps(data), encoding="utf-8")
    os.replace(spare, path)


def rewind_point(path: Path, message_id: str) -> str | None:
    line = transcript_index(path)["by_uuid"].get(message_id)
    if line is None or not line.main:
        raise LookupError("that message is not in the saved conversation; reload it and try again")
    return line.parent or line.logical


def rewound_away(rewound: dict, sid: str, modified, live: bool) -> bool:
    mark = rewound.get(sid)
    return not live and isinstance(mark, dict) and to_ms(modified) <= mark.get("at", 0)


def session_title(info) -> str:
    first = (info.first_prompt or "").strip().splitlines()
    return info.custom_title or info.summary or (first[0][:80] if first else "")


def unsaid_session(sid: str, desk: dict) -> SDKSessionInfo:
    # Claude Code writes no transcript before the first prompt, nor after a /clear until the next one.
    return SDKSessionInfo(session_id=sid, summary=desk.get("name") or "", last_modified=desk.get("startedAt") or now_ms(), cwd=desk.get("cwd"))


def last_model(sid: str) -> str | None:
    path = next(TRANSCRIPTS.glob(f"*/{sid}.jsonl"), None)
    if path is None:
        return None
    for entry in reversed(transcript_entries(sid, path, 6)):
        if entry["info"]["role"] == "assistant" and entry["info"].get("modelID"):
            return entry["info"]["modelID"]
    return None


def assistant_model(data: bytes) -> str | None:
    for raw in reversed(data.split(b"\n")):
        if b'"assistant"' not in raw:
            continue
        try:
            record = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(record, dict) or record.get("type") != "assistant" or record.get("isSidechain"):
            continue
        model = (record.get("message") or {}).get("model")
        if isinstance(model, str) and model and model != "<synthetic>":
            return model
    return None


def tail_model(path: Path) -> str | None:
    try:
        stat = path.stat()
    except OSError:
        return None
    key = (stat.st_size, stat.st_mtime_ns)
    known = tail_models.get(path)
    if known is not None and known[0] == key:
        return known[1]
    model = read_tail(path, stat.st_size, assistant_model)
    if model is None and known is not None:
        model = known[1]
    tail_models[path] = (key, model)
    return model


def read_tail[T](path: Path, size: int, find: Callable[[bytes], T | None]) -> T | None:
    with path.open("rb") as handle:
        for reach in TAIL_REACH:
            handle.seek(max(0, size - reach))
            found = find(handle.read())
            if found is not None or size <= reach:
                return found
    return None


def spent_until(record: dict) -> float:
    """When the tokens that ran out come back, in seconds: infinity if nobody says when, 0 if this answer was not refused for that."""
    if not record.get("isApiErrorMessage"):
        return 0.0
    quota = record.get("quotaLimits")
    quota = quota if isinstance(quota, dict) else {}
    if quota.get("status") != "rejected" and record.get("apiError") not in SPENT_ERRORS and record.get("error") != "billing_error" and record.get("apiErrorStatus") != 402:
        return 0.0
    resets = quota.get("resetsAt")
    return float(resets) if isinstance(resets, (int, float)) else math.inf


def last_answer(data: bytes) -> tuple[str, float] | None:
    for raw in reversed(data.split(b"\n")):
        if b'"assistant"' not in raw:
            continue
        try:
            record = json.loads(raw)
        except ValueError:
            continue
        if isinstance(record, dict) and record.get("type") == "assistant" and not record.get("isSidechain") and not record.get("teamName"):
            return str(record.get("uuid")), spent_until(record)
    return None


def tail_answer(path: Path) -> tuple[str, float] | None:
    try:
        stat = path.stat()
        key = (stat.st_size, stat.st_mtime_ns)
        known = tail_answers.get(path)
        if known is not None and known[0] == key:
            return known[1]
        answer = read_tail(path, stat.st_size, last_answer)
    except OSError:
        return None
    if answer is None and known is not None:
        answer = known[1]
    tail_answers[path] = (key, answer)
    return answer


def out_of_tokens(live: dict[str, dict], now: float) -> dict[str, str]:
    """The open sessions whose last answer was refused by a limit that still holds, each with the id of that refusal."""
    found = {}
    for sid, info in live.items():
        if info.get("status") == "busy":
            continue
        path = next(TRANSCRIPTS.glob(f"*/{sid}.jsonl"), None)
        answer = tail_answer(path) if path is not None else None
        if answer is not None and answer[1] > now:
            found[sid] = answer[0]
    return found


def transcript_models(sids: list[str]) -> dict[str, str]:
    paths = {path.stem: path for path in TRANSCRIPTS.glob("*/*.jsonl")}
    found = {}
    for sid in sids:
        path = paths.get(sid)
        model = tail_model(path) if path is not None else None
        if model is not None:
            found[sid] = model
    return found


def tool_part(part_id: str, message_id: str, sid: str, call_id: str, tool: str, data: dict | None, status: str = "pending") -> dict:
    data = data or {}
    return {
        "id": part_id,
        "messageID": message_id,
        "sessionID": sid,
        "type": "tool",
        "callID": call_id,
        "tool": tool,
        "state": {"status": status, "input": data, "title": summarize(tool, data)},
    }


def text_part(part_id: str, message_id: str, sid: str, kind: str, text: str) -> dict:
    return {"id": part_id, "messageID": message_id, "sessionID": sid, "type": kind, "text": text}


def entry_for(message_id: str, sid: str, role: str, model: str | None = None, created: int = 0) -> dict:
    info = {"id": message_id, "sessionID": sid, "role": role, "time": {"created": created}}
    if role == "assistant":
        info["modelID"] = model
        info["providerID"] = provider_of(model)
    return {"info": info, "parts": []}


def usage_tokens(usage: dict | None) -> dict | None:
    """Claude Code's per-message `usage` into opencode's `tokens` shape.

    Anthropic's `input_tokens` is already the non-cached input, so
    `input + cache.read + cache.write` equals the total prompt tokens — the
    size of the context window for that turn.
    """
    if not usage:
        return None
    read = int(usage.get("cache_read_input_tokens") or 0)
    write = int(usage.get("cache_creation_input_tokens") or 0)
    details = usage.get("output_tokens_details") or {}
    return {
        "input": int(usage.get("input_tokens") or 0),
        "output": int(usage.get("output_tokens") or 0),
        "reasoning": int(details.get("thinking_tokens") or 0),
        "cache": {"read": read, "write": write},
    }


def context_limit(provider: str, model: str) -> int:
    """The model's context window in tokens, for the load meter's denominator.

    Claude and DeepSeek run through Claude Code with a 1M ceiling (see
    `env_for`), so their limit is 1,000,000; local Ollama models use `num_ctx`.
    """
    if provider == "local":
        return int(LOCAL_MODELS.get(model, {}).get("num_ctx") or 200_000)
    return 1_000_000


STOPPED = "[Request interrupted by user"
PASTE_OPEN = "<pasted_content"
PASTED = re.compile(r'<pasted_content(?: [^>]*)?>\n?|\n?</pasted_content(?: [^>]*)?>')
TRANSCRIPT_KINDS = {"user", "assistant", "attachment", "system", "progress"}
TRANSCRIPT_CACHE = 16
transcripts: dict[Path, dict] = {}


@dataclass
class TranscriptLine:
    uuid: str
    parent: str | None
    logical: str | None
    main: bool
    visible: bool
    summary: bool
    queued: str | None
    offset: int
    length: int
    dequeued: bool = False


def spoken(text: str) -> str:
    text = text.strip()
    if text.startswith("<") and not text.startswith(PASTE_OPEN):
        return ""
    return PASTED.sub("", text).strip()


def queued_text(prompt) -> str:
    if isinstance(prompt, str):
        return prompt.strip()
    if isinstance(prompt, list):
        return "\n".join(block.get("text", "") for block in prompt if isinstance(block, dict) and block.get("type") == "text").strip()
    return ""


def index_line(index: dict, raw: bytes, offset: int) -> None:
    try:
        record = json.loads(raw)
    except ValueError:
        return
    if not isinstance(record, dict):
        return
    kind = record.get("type")
    uid = record.get("uuid")
    if kind not in TRANSCRIPT_KINDS or not isinstance(uid, str):
        return
    main = not record.get("isSidechain") and not record.get("teamName")
    attachment = record.get("attachment") if kind == "attachment" else None
    queued = None
    if main and isinstance(attachment, dict) and attachment.get("type") == "queued_command":
        said = spoken(queued_text(attachment.get("prompt")))
        if said:
            queued = said
    line = TranscriptLine(
        uuid=uid,
        parent=record.get("parentUuid"),
        logical=record.get("logicalParentUuid"),
        main=main,
        visible=main and kind in ("user", "assistant") and not record.get("isMeta"),
        summary=bool(record.get("isCompactSummary")),
        queued=queued,
        offset=offset,
        length=len(raw),
        dequeued=main and kind == "user" and record.get("promptSource") == "queued" and not record.get("isMeta"),
    )
    index["lines"].append(line)
    index["by_uuid"][uid] = line


def transcript_index(path: Path) -> dict:
    stat = path.stat()
    key = (stat.st_dev, stat.st_ino)
    index = transcripts.pop(path, None)
    if index is None or index["key"] != key or stat.st_size < index["offset"]:
        index = {"key": key, "offset": 0, "lines": [], "by_uuid": {}}
    transcripts[path] = index
    while len(transcripts) > TRANSCRIPT_CACHE:
        transcripts.pop(next(iter(transcripts)))
    if stat.st_size == index["offset"]:
        return index
    with path.open("rb") as handle:
        handle.seek(index["offset"])
        data = handle.read(stat.st_size - index["offset"])
    cursor = 0
    while True:
        stop = data.find(b"\n", cursor)
        if stop < 0:
            break
        index_line(index, data[cursor:stop], index["offset"] + cursor)
        cursor = stop + 1
    index["offset"] += cursor
    return index


def transcript_chain(index: dict) -> list[TranscriptLine]:
    lines = index["lines"]
    by_uuid = index["by_uuid"]
    newest = next((line for line in reversed(lines) if line.visible), None)

    def walk(leaf: TranscriptLine | None) -> list[TranscriptLine]:
        chain: list[TranscriptLine] = []
        seen: set[str] = set()
        current = leaf
        while current is not None and current.uuid not in seen:
            seen.add(current.uuid)
            chain.append(current)
            step = current.parent or current.logical
            current = by_uuid.get(step) if step else None
        chain.reverse()
        return chain

    chain = walk(next((line for line in reversed(lines) if line.main), None))
    if newest is not None and all(line.uuid != newest.uuid for line in chain):
        chain = walk(newest)
    return chain


def with_stray_prompts(index: dict, chain: list[TranscriptLine]) -> tuple[list[TranscriptLine], set[str]]:
    placed = {line.uuid for line in chain}
    strays: dict[str, list[TranscriptLine]] = {}
    for line in index["lines"]:
        if line.dequeued and line.uuid not in placed and line.parent in placed:
            strays.setdefault(line.parent, []).append(line)
    if not strays:
        return chain, set()
    merged: list[TranscriptLine] = []
    for line in chain:
        merged.append(line)
        merged.extend(strays.get(line.uuid, ()))
    return merged, {line.uuid for group in strays.values() for line in group}


def transcript_entries(sid: str, path: Path, limit: int) -> list[dict]:
    index = transcript_index(path)
    chain, strays = with_stray_prompts(index, transcript_chain(index))
    shown = [line for line in chain if line.visible or line.queued]
    if limit:
        shown = shown[-(limit * 8 + 50):]
    records = []
    queued_ids = set(strays)
    with path.open("rb") as handle:
        for line in shown:
            if line.queued:
                queued_ids.add(line.uuid)
                records.append(SimpleNamespace(type="user", uuid=line.uuid, message={"role": "user", "content": line.queued}))
                continue
            if line.summary:
                records.append(SimpleNamespace(type="divider", uuid=line.uuid, message={}))
                continue
            handle.seek(line.offset)
            try:
                record = json.loads(handle.read(line.length))
            except ValueError:
                continue
            records.append(SimpleNamespace(type=record.get("type"), uuid=line.uuid, message=record.get("message") or {}, result=record.get("toolUseResult")))
    entries = convert_records(sid, records)
    if queued_ids:
        said_later: set[str] = set()
        kept = []
        for entry in reversed(entries):
            said = "\n".join(part.get("text", "") for part in entry["parts"] if part.get("type") == "text").strip()
            if entry["info"]["id"] in queued_ids and said in said_later:
                continue
            if entry["info"]["role"] == "user":
                said_later.add(said)
            kept.append(entry)
        entries = kept[::-1]
    return entries


def session_entries(sid: str, directory: str | None, limit: int) -> list[dict]:
    path = next(TRANSCRIPTS.glob(f"*/{sid}.jsonl"), None)
    if path is not None:
        return transcript_entries(sid, path, limit)
    return convert_records(sid, get_session_messages(sid, directory))


def convert_records(sid: str, records) -> list[dict]:
    entries: list[dict] = []
    by_id: dict[str, dict] = {}
    tools: dict[str, dict] = {}
    for rec in records:
        if getattr(rec, "parent_agent_id", None) or getattr(rec, "parent_tool_use_id", None):
            continue
        message = rec.message or {}
        role = message.get("role") or rec.type
        content = message.get("content")
        if role == "assistant":
            message_id = message.get("id") or rec.uuid
            entry = by_id.get(message_id)
            if entry is None:
                entry = entry_for(message_id, sid, "assistant", message.get("model"))
                by_id[message_id] = entry
                entries.append(entry)
            tokens = usage_tokens(message.get("usage"))
            if tokens is not None:
                entry["info"]["tokens"] = tokens
            for block in blocks_of(content):
                kind = block.get("type")
                index = len(entry["parts"])
                if kind == "text":
                    entry["parts"].append(text_part(f"{message_id}:{index}", message_id, sid, "text", block.get("text", "")))
                elif kind == "thinking":
                    entry["parts"].append(text_part(f"{message_id}:{index}", message_id, sid, "reasoning", block.get("thinking", "")))
                elif kind == "tool_use":
                    call_id = block.get("id") or f"{message_id}:{index}"
                    part = tool_part(call_id, message_id, sid, call_id, block.get("name", "tool"), block.get("input") if isinstance(block.get("input"), dict) else {})
                    entry["parts"].append(part)
                    tools[call_id] = part
        elif role == "divider":
            entry = entry_for(rec.uuid, sid, "system")
            entry["parts"].append(text_part(f"{rec.uuid}:0", rec.uuid, sid, "divider", "earlier context was summarized here"))
            entries.append(entry)
        elif role == "user":
            blocks = blocks_of(content)
            for block in blocks:
                if block.get("type") != "tool_result":
                    continue
                part = tools.get(block.get("tool_use_id", ""))
                if part is None:
                    continue
                output = text_of(block.get("content"))
                part["state"] = {
                    "status": "error" if block.get("is_error") else "completed",
                    "input": part["state"].get("input", {}),
                    "title": part["state"].get("title"),
                    "output": output,
                    "error": output if block.get("is_error") else None,
                }
                answered = question_answers(part["tool"], part["state"]["input"], getattr(rec, "result", None))
                if answered is not None and not block.get("is_error"):
                    part["state"]["metadata"] = answered
            text = spoken("\n".join(block.get("text", "") for block in blocks if block.get("type") == "text"))
            if text.startswith(STOPPED):
                entry = entry_for(rec.uuid, sid, "system")
                entry["info"]["error"] = {"name": "MessageAbortedError", "data": {"message": "stopped"}}
                entries.append(entry)
            elif text:
                entry = entry_for(rec.uuid, sid, "user")
                entry["parts"].append(text_part(f"{rec.uuid}:0", rec.uuid, sid, "text", text))
                entries.append(entry)
    return entries


class Bus:
    def __init__(self) -> None:
        self.queues: set[asyncio.Queue] = set()

    def emit(self, kind: str, properties: dict) -> None:
        event = {"id": "evt_" + uuid.uuid4().hex[:12], "type": kind, "properties": properties}
        if kind == "session.error":
            detail = ((properties.get("error") or {}).get("data") or {}).get("message")
            print(f"claude-bridge: session {properties.get('sessionID')}: {detail}", flush=True)
        for queue in list(self.queues):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                self.queues.discard(queue)

    def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=2000)
        self.queues.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        self.queues.discard(queue)

    def close(self) -> None:
        for queue in list(self.queues):
            queue.shutdown(immediate=True)
        self.queues.clear()


@dataclass
class Run:
    sid: str
    directory: str
    provider: str
    model: str
    client: ClaudeSDKClient | None = None
    reader: asyncio.Task | None = None
    busy: bool = False
    message_id: str | None = None
    message_model: str | None = None
    parts: dict[str, dict] = field(default_factory=dict)
    order: dict[str, list[str]] = field(default_factory=dict)
    tools: dict[str, str] = field(default_factory=dict)
    raw_input: dict[str, str] = field(default_factory=dict)
    idle_handle: asyncio.TimerHandle | None = None
    started: int = field(default_factory=now_ms)
    lease: AsyncExitStack | None = None
    linger: asyncio.TimerHandle | None = None
    asked: float = 0.0
    pid: int | None = None


@dataclass
class Ask:
    kind: str
    payload: dict
    future: asyncio.Future


class Bridge:
    def __init__(self) -> None:
        self.bus = Bus()
        self.runs: dict[str, Run] = {}
        self.fresh: dict[str, dict] = {}
        self.asks: dict[str, Ask] = {}
        self.screens: dict[str, dict] = {}
        self.background: dict[str, list[str]] = {}
        self.spent: dict[str, str] = {}
        self.misses: dict[str, int] = {}
        self.choices: dict[str, dict] = read_state(CHOICES_FILE)
        self.rewound: dict[str, dict] = read_state(REWOUND_FILE)
        self.projects_cache: tuple[float, list[dict]] = (0.0, [])
        self.made: set[str] = set()
        self.releasing: set[asyncio.Task] = set()
        self.turns: dict[str, Run] = {}
        self.taking = asyncio.Lock()
        self.desk_models: dict[tuple, str | None] = {}
        self.opening: dict[str, asyncio.Task] = {}
        self.starting: dict[str, str] = {}
        self.carrying: set[str] = set()
        self.typing: dict[str, asyncio.Lock] = {}
        self.deliveries: set[asyncio.Task] = set()
        self.commands_cache: dict[str, tuple[float, list[dict]]] = {}
        self.listing: dict[str, asyncio.Lock] = {}

    def live_sessions(self) -> dict[str, dict]:
        found: dict[str, dict] = {}
        for path in SESSIONS_INDEX.glob("*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            sid = data.get("sessionId")
            pid = data.get("pid")
            if not sid or not pid or sid in self.runs or not Path(f"/proc/{pid}").exists():
                continue
            if data.get("kind") not in (None, "interactive"):
                continue
            waiting = data.get("waitingFor") if data.get("status") == "waiting" else None
            found[sid] = {"name": data.get("name"), "status": data.get("status"), "waiting": waiting, "cwd": data.get("cwd"), "tmux": data.get("tmux"), "pid": pid, "procStart": data.get("procStart"), "startedAt": data.get("startedAt")}
        return found

    async def projects(self) -> list[dict]:
        stamp, cached = self.projects_cache
        if time.time() - stamp < PROJECTS_TTL:
            return cached
        infos = await asyncio.to_thread(list_sessions, None, 400)
        lives = list(self.live_sessions().values())
        present = await asyncio.to_thread(existing_dirs, [info.cwd for info in infos] + [live.get("cwd") for live in lives])
        grouped: dict[str, dict] = {}
        for info in infos:
            cwd = info.cwd
            if not cwd or cwd not in present:
                continue
            updated = to_ms(info.last_modified)
            project = grouped.get(cwd)
            if project is None:
                grouped[cwd] = {"id": cwd, "worktree": cwd, "name": Path(cwd).name or cwd, "time": {"created": updated, "updated": updated}, "sandboxes": []}
            elif updated > project["time"]["updated"]:
                project["time"]["updated"] = updated
        for live in lives:
            cwd = live.get("cwd")
            if not cwd or cwd not in present:
                continue
            if cwd in grouped:
                grouped[cwd]["time"]["updated"] = now_ms()
            else:
                grouped[cwd] = {"id": cwd, "worktree": cwd, "name": Path(cwd).name or cwd, "time": {"created": now_ms(), "updated": now_ms()}, "sandboxes": []}
        result = sorted(grouped.values(), key=lambda p: p["time"]["updated"], reverse=True)
        self.projects_cache = (time.time(), result)
        return result

    def session_dict(self, info, live: dict | None, model: tuple[str, str] | None = None) -> dict:
        title = session_title(info)
        session = {
            "id": info.session_id,
            "title": title or (live or {}).get("name") or "",
            "directory": info.cwd or "",
            "parentID": None,
            "time": {"created": to_ms(info.created_at) or to_ms(info.last_modified), "updated": to_ms(info.last_modified)},
        }
        if live:
            session["live"] = {
                "name": live.get("name"),
                "status": live.get("status"),
                "waiting": live.get("waiting"),
                "tmux": live.get("tmux"),
                "background": self.background.get(info.session_id, []),
            }
        if model is not None:
            session["providerID"], session["modelID"] = model
        return session

    async def models_of(self, sids: list[str], live: dict[str, dict] | None = None) -> dict[str, tuple[str, str]]:
        seen = await asyncio.to_thread(transcript_models, sids)
        result = {}
        for sid in sids:
            run, fresh, chosen = self.runs.get(sid), self.fresh.get(sid), self.choices.get(sid, {})
            if run is not None:
                result[sid] = (run.provider, run.model)
                continue
            info = (live or {}).get(sid)
            if info is not None:
                # A session open on the desktop may have been switched since its
                # last answer; its card must agree with the chat, which reads the
                # screen, so resolve both from the same place.
                settings = await asyncio.to_thread(self.desk_settings, sid, info)
                if settings["modelID"] is not None:
                    result[sid] = (settings["providerID"], settings["modelID"])
                    continue
            if sid in seen:
                result[sid] = (provider_of(seen[sid]), seen[sid])
            elif chosen.get("provider") in PROVIDERS:
                result[sid] = (chosen["provider"], chosen.get("model") or PROVIDERS[chosen["provider"]]["default"])
            elif fresh is not None:
                result[sid] = (fresh["provider"], fresh["model"])
        return result

    async def find(self, query: str, limit: int) -> list[dict]:
        live = self.live_sessions()
        infos = self.unrewound(await asyncio.to_thread(list_sessions, None, 400), live)
        if not query.strip():
            shown = await self.with_open(infos[:limit], live)
            shown.sort(key=lambda info: to_ms(info.last_modified), reverse=True)
            models = await self.models_of([info.session_id for info in shown], live)
            return [self.session_dict(info, live.get(info.session_id), models.get(info.session_id)) for info in shown]
        by_id = {info.session_id: info for info in infos}
        hits = []
        for sid, snippet in await asyncio.to_thread(find_rows, query):
            if sid in by_id:
                hits.append((by_id[sid], snippet))
                if len(hits) >= limit:
                    break
        models = await self.models_of([info.session_id for info, _ in hits], live)
        found = []
        for info, snippet in hits:
            session = self.session_dict(info, live.get(info.session_id), models.get(info.session_id))
            session["snippet"] = MARKER.sub("", snippet)
            found.append(session)
        return found

    async def sessions(self, directory: str | None, limit: int) -> list[dict]:
        live = self.live_sessions()
        infos = self.unrewound(await asyncio.to_thread(list_sessions, directory, limit), live)
        infos = await self.with_open(infos, live, directory)
        models = await self.models_of([info.session_id for info in infos], live)
        return [self.session_dict(info, live.get(info.session_id), models.get(info.session_id)) for info in infos]

    async def with_open(self, infos: list, live: dict[str, dict], directory: str | None = None) -> list:
        """Every session open on the desktop is in the list, however old it is and even with nothing said in it yet."""
        listed = {info.session_id for info in infos}
        missing = [(sid, desk) for sid, desk in live.items() if sid not in listed and directory in (None, desk.get("cwd"))]
        return infos + [await asyncio.to_thread(get_session_info, sid, None) or unsaid_session(sid, desk) for sid, desk in missing]

    def unrewound(self, infos: list, live: dict[str, dict]) -> list:
        return [info for info in infos if not rewound_away(self.rewound, info.session_id, info.last_modified, info.session_id in live)]

    def rewound_to(self, old: str, new: str) -> None:
        self.rewound.pop(old, None)
        self.rewound[old] = {"by": new, "at": now_ms()}
        while len(self.rewound) > REWOUND_KEPT:
            self.rewound.pop(next(iter(self.rewound)))
        write_state(REWOUND_FILE, self.rewound)

    def replace(self, old: str, new: str, title: str, directory: str, provider: str, model: str) -> dict:
        self.rewound_to(old, new)
        stamp = now_ms()
        session = {"id": new, "title": title, "directory": directory, "parentID": None, "time": {"created": stamp, "updated": stamp}, "providerID": provider, "modelID": model}
        self.bus.emit("session.replaced", {"sessionID": old, "info": session})
        return session

    async def carried(self, old: str, new: str, directory: str) -> str:
        """Claude Code went on with a copy of `old`: the phone follows it there, with the settings and the name it had."""
        settings = await self.settings_of(old)
        info = await asyncio.to_thread(get_session_info, old, None)
        kept = self.choose(new, provider=settings["providerID"], model=settings["modelID"], mode=settings["mode"], effort=settings["effort"])
        title = session_title(info) if info else ""
        self.replace(old, new, title, directory, kept["provider"], kept["model"])
        return title

    def statuses(self) -> dict[str, dict]:
        result = {sid: {"type": "busy"} for sid, run in self.runs.items() if run.busy}
        for ask in self.asks.values():
            if ask.payload.get("sessionID") in result:
                result[ask.payload["sessionID"]] = {"type": "busy", "message": "waiting"}
        for sid, live in self.live_sessions().items():
            state = live_status(live, sid in self.spent)
            if state != {"type": "idle"}:
                result[sid] = state
        return result

    def env_for(self, provider: str, model: str) -> dict[str, str]:
        if provider == "local":
            spec = LOCAL_MODELS[model]
            return {
                "ANTHROPIC_BASE_URL": OLLAMA_URL,
                "ANTHROPIC_AUTH_TOKEN": "ollama",
                "ANTHROPIC_API_KEY": "",
                "ANTHROPIC_MODEL": model,
                "ANTHROPIC_DEFAULT_OPUS_MODEL": model,
                "ANTHROPIC_DEFAULT_SONNET_MODEL": model,
                "ANTHROPIC_DEFAULT_HAIKU_MODEL": model,
                "ANTHROPIC_SMALL_FAST_MODEL": model,
                "CLAUDE_CODE_MAX_CONTEXT_TOKENS": str(spec["num_ctx"]),
                "CLAUDE_CODE_MAX_OUTPUT_TOKENS": str(spec["num_ctx"] // 4),
            }
        if provider != "deepseek":
            return {}
        key = DEEPSEEK_KEY_FILE.read_text(encoding="utf-8").strip()
        return {
            "ANTHROPIC_BASE_URL": DEEPSEEK_BASE_URL,
            "ANTHROPIC_AUTH_TOKEN": key,
            "ANTHROPIC_API_KEY": "",
            "ANTHROPIC_MODEL": "deepseek-v4-pro",
            "ANTHROPIC_DEFAULT_OPUS_MODEL": "deepseek-v4-pro",
            "ANTHROPIC_DEFAULT_SONNET_MODEL": "deepseek-v4-pro",
            "ANTHROPIC_DEFAULT_HAIKU_MODEL": "deepseek-v4-flash",
            "ANTHROPIC_SMALL_FAST_MODEL": "deepseek-v4-flash",
            "CLAUDE_CODE_MAX_CONTEXT_TOKENS": "1000000",
            "CLAUDE_CODE_AUTO_MODE_SERVER": "0",
            "CLAUDE_CODE_INLINE_TOOLS": "false",
        }

    def model_arg(self, provider: str, model: str) -> str:
        if provider == "claude":
            return configured_model() if model in ("", "default") else model
        return model or PROVIDERS[provider]["default"]

    def choice(self, sid: str) -> dict:
        kept = {"mode": "auto", "effort": None} | self.choices.get(sid, {})
        if kept.get("provider") == "local" and "local" in PROVIDERS:
            kept["model"] = model_alias("local", kept.get("model"))
        return kept

    def choose(self, sid: str, **changes) -> dict:
        now = self.choice(sid) | changes
        self.choices.pop(sid, None)
        self.choices[sid] = now
        while len(self.choices) > CHOICES_KEPT:
            self.choices.pop(next(iter(self.choices)))
        write_state(CHOICES_FILE, self.choices)
        shown = {"providerID": now.get("provider"), "modelID": now.get("model"), "mode": now["mode"], "effort": now["effort"]}
        self.bus.emit("session.settings", {"sessionID": sid, "settings": shown})
        return now

    def desk_settings(self, sid: str, live: dict) -> dict:
        stored = self.choice(sid)
        view = {"mode": None, "effort": None, "model": None}
        try:
            pane = pane_of(int(live["pid"]))
            if pane is not None:
                view = desk_view(pane_lines(pane))
        except (RuntimeError, OSError, subprocess.SubprocessError, ValueError):
            pass
        model = view["model"] or self.desk_model(live) or stored.get("model")
        if model is None:
            seen = last_model(sid)
            model = model_alias(provider_of(seen), seen)
        return {"providerID": provider_of(model), "modelID": model, "mode": view["mode"] or stored["mode"], "effort": view["effort"] or stored["effort"]}

    async def settings_of(self, sid: str) -> dict:
        live = self.live_sessions().get(sid)
        if live is not None:
            return await asyncio.to_thread(self.desk_settings, sid, live)
        stored = self.choice(sid)
        provider, model = stored.get("provider"), stored.get("model")
        if provider not in PROVIDERS:
            run, fresh = self.runs.get(sid), self.fresh.get(sid)
            if run is not None:
                provider, model = run.provider, run.model
            elif fresh is not None:
                provider, model = fresh["provider"], fresh["model"]
            else:
                seen = await asyncio.to_thread(last_model, sid)
                provider = provider_of(seen)
                model = model_alias(provider, seen)
        return {"providerID": provider, "modelID": model or PROVIDERS[provider]["default"], "mode": stored["mode"], "effort": stored["effort"]}

    async def apply_effort(self, run: Run, effort: str | None) -> None:
        send = getattr(getattr(run.client, "_query", None), "_send_control_request", None)
        try:
            if send is None:
                raise RuntimeError("no control channel")
            await send({"subtype": "apply_flag_settings", "settings": {"effortLevel": effort}})
        except Exception:
            if run.busy:
                raise
            await self.stop_run(run)

    async def make_local(self, model: str) -> None:
        if model in self.made:
            return
        spec = LOCAL_MODELS[model]
        async with ClientSession(timeout=ClientTimeout(total=120)) as http:
            async with http.post(f"{OLLAMA_URL}/api/show", json={"model": model}) as shown:
                if shown.status == 200:
                    parameters = (await shown.json()).get("parameters") or ""
                    if re.search(rf"^num_ctx\s+{spec['num_ctx']}\s*$", parameters, re.M):
                        self.made.add(model)
                        return
            body = {"model": model, "from": spec["from"], "parameters": {"num_ctx": spec["num_ctx"]}, "stream": False}
            async with http.post(f"{OLLAMA_URL}/api/create", json=body) as made:
                if made.status != 200:
                    raise RuntimeError(f"ollama could not make {model} from {spec['from']}: {(await made.text())[:160]}")
        self.made.add(model)

    async def take_gpu(self, run: Run, reclaim: bool = True) -> None:
        for other in [*self.runs.values(), *self.turns.values()]:
            if other is not run and other.lease is not None and not other.busy:
                self.free_gpu(other)
        if self.releasing:
            await asyncio.gather(*self.releasing, return_exceptions=True)
        model = run.model
        lease = AsyncExitStack()
        hold = lambda: lease.enter_async_context(gpu_lock.acquire_async(GPU_HOLDER, LOCAL_TURN_SECONDS, on_release=lambda: evict_model(OLLAMA_URL, model)))  # noqa: E731
        try:
            await hold()
        except GpuBusy:
            # Claude Code can ask for a title or a suggestion between turns, which loads the model with nobody holding the lock.
            if not reclaim or gpu_lock.current_holder() is not None or not await ollama_holds(model):
                raise
            await evict_model(OLLAMA_URL, model)
            await asyncio.sleep(0.5)
            await hold()
        run.lease = lease

    def free_gpu(self, run: Run) -> None:
        if run.linger:
            run.linger.cancel()
            run.linger = None
        lease, run.lease = run.lease, None
        if lease is None:
            return
        task = asyncio.ensure_future(lease.aclose())
        self.releasing.add(task)
        task.add_done_callback(self.releasing.discard)

    def settle_gpu(self, run: Run) -> None:
        if run.lease is None:
            return
        if run.linger:
            run.linger.cancel()
        run.linger = asyncio.get_running_loop().call_later(LOCAL_LINGER_SECONDS, lambda: None if run.busy else self.free_gpu(run))

    def desk_model(self, live: dict) -> str | None:
        """The local model a terminal's claude was started on, from its environment; None for the other providers."""
        key = (live.get("pid"), live.get("procStart"))
        if key not in self.desk_models:
            if len(self.desk_models) > 500:
                self.desk_models.clear()
            self.desk_models[key] = local_desk_model(live.get("pid"))
        return self.desk_models[key]

    async def begin_turn(self, sid: str, directory: str, model: str, pid: int | None = None, reclaim: bool = True) -> None:
        """Hold the GPU for a turn a terminal runs itself. Raises GpuBusy when somebody else has it."""
        turn = self.turns.setdefault(sid, Run(sid=sid, directory=directory, provider="local", model=model))
        turn.asked, turn.pid = time.monotonic(), pid or turn.pid
        async with self.taking:
            if turn.linger:
                turn.linger.cancel()
                turn.linger = None
            if turn.lease is None:
                await self.take_gpu(turn, reclaim)
            turn.busy = True

    async def tend_turns(self, live: dict[str, dict]) -> None:
        """Follow the terminals on a local model: hold the GPU while one works, let it go a while after it stops.

        The end of a turn is read from the session index and not from a Stop hook, which an interrupted turn never runs.
        """
        for sid, info in live.items():
            model = self.desk_model(info)
            if model is None:
                continue
            turn, since = self.turns.get(sid), time.monotonic()
            if info.get("status") in ("busy", "waiting"):
                if turn is not None and turn.lease is not None:
                    turn.busy = True
                    if turn.linger:
                        turn.linger.cancel()
                        turn.linger = None
                elif turn is None or since - turn.asked > TURN_RETRY_SECONDS:
                    # Nobody typed: a background task ended and Claude Code went on by itself, or this bridge restarted mid-turn.
                    try:
                        await self.begin_turn(sid, info.get("cwd") or str(HOME), model, reclaim=False)
                    except GpuBusy as busy:
                        print(f"claude-bridge: {sid} runs on {model} without the GPU lock: {busy}", flush=True)
            elif turn is not None and turn.busy and since - turn.asked > TURN_GRACE_SECONDS:
                turn.busy = False
                self.settle_gpu(turn)
        shown = {info.get("pid") for info in live.values()}
        for sid, turn in list(self.turns.items()):
            if sid in live or sid in self.opening or time.monotonic() - turn.asked < TURN_GRACE_SECONDS:
                continue
            # `muse -p` never shows in the index: its turn lasts as long as its process.
            if turn.pid is not None and turn.pid not in shown and still_runs(turn.pid):
                continue
            self.turns.pop(sid)
            self.free_gpu(turn)

    async def ensure_run(self, sid: str, directory: str, provider: str, model: str) -> Run:
        run = self.runs.get(sid)
        if run is not None and run.provider == provider and (provider != "local" or run.model == model or run.busy):
            if provider != "local" and run.model != model and run.client is not None:
                await run.client.set_model(self.model_arg(provider, model))
                run.model = model
            return run
        if run is not None:
            await self.stop_run(run)
        fresh = sid in self.fresh
        run = Run(sid=sid, directory=directory, provider=provider, model=model)
        choice = self.choice(sid)
        options = ClaudeAgentOptions(
            cwd=directory,
            env=self.env_for(provider, model),
            model=self.model_arg(provider, model),
            can_use_tool=self.permission_handler(sid),
            include_partial_messages=True,
            permission_mode=choice["mode"],
            setting_sources=SETTING_SOURCES,
            **({"effort": choice["effort"]} if choice["effort"] else {}),
            cli_path=CLI_PATH,
            **({"session_id": sid} if fresh else {"resume": sid}),
        )
        run.client = ClaudeSDKClient(options)
        await run.client.connect()
        self.fresh.pop(sid, None)
        self.runs[sid] = run
        run.reader = asyncio.create_task(self.read(run))
        return run

    async def commands(self, directory: str) -> list[dict]:
        stamp, cached = self.commands_cache.get(directory, (0.0, []))
        if cached and time.time() - stamp < COMMANDS_TTL:
            return cached
        async with self.listing.setdefault(directory, asyncio.Lock()):
            stamp, cached = self.commands_cache.get(directory, (0.0, []))
            if cached and time.time() - stamp < COMMANDS_TTL:
                return cached
            running = next((run.client for run in self.runs.values() if run.directory == directory and run.client is not None), None)
            info = await (running.get_server_info() if running is not None else server_info(directory))
            listed = slash_commands((info or {}).get("commands") or [])
            self.commands_cache[directory] = (time.time(), listed)
            return listed

    def open_on_desk(self, sid: str, directory: str, provider: str, model: str) -> asyncio.Task:
        task = self.opening.get(sid)
        if task is None:
            task = asyncio.ensure_future(self.bring_up(sid, directory, provider, model))
            self.opening[sid] = task
            task.add_done_callback(lambda _: self.opening.pop(sid, None))
        return task

    async def bring_up(self, sid: str, directory: str, provider: str, model: str) -> str:
        self.fresh.pop(sid, None)
        before = set(self.live_sessions())
        known = await asyncio.to_thread(session_cwd, sid)
        command = desk_command(sid, DESK_COMMANDS[provider], self.model_arg(provider, model), self.choice(sid), known is None)
        place, pane = await asyncio.to_thread(open_window, known or directory, command)
        self.starting[sid] = pane
        self.carrying.add(sid)
        now, title, pid, pressed, stuck = sid, "", None, "", 0.0
        try:
            deadline = time.monotonic() + DESK_READY_SECONDS
            while time.monotonic() < deadline:
                await asyncio.sleep(0.5)
                lives = self.live_sessions()
                live = lives.get(now)
                if live is None and now == sid and (new := moved_to(pane, pid, lives, before | {sid})) is not None:
                    title = await self.carried(sid, new, known or directory)
                    now, live = new, lives[new]
                if live is not None:
                    pid = live.get("pid")
                    if live.get("status") == "idle" and await asyncio.to_thread(desk_ready, pane):
                        if title:
                            await asyncio.to_thread(name_on_desk, pane, title)
                        return pane
                    if live.get("status") == "waiting":
                        deadline = max(deadline, time.monotonic() + DESK_ANSWER_SECONDS)
                elif not await asyncio.to_thread(pane_alive, pane):
                    raise RuntimeError(f"claude closed in tmux window {place} before the session started, so nothing was sent")
                if now != sid or (live is not None and live.get("status") != "waiting"):
                    continue
                if sid in self.carrying:
                    seen, key = await asyncio.to_thread(carry_card, sid, pane)
                    if seen is not None and key is not None:
                        if seen["id"] != pressed:
                            pressed, stuck = seen["id"], time.monotonic() + CARRY_SECONDS
                            await asyncio.to_thread(press_into, pane, screen_keys(seen, key, None) or [])
                        elif time.monotonic() > stuck:
                            self.carrying.discard(sid)
                        continue
                # Until the session starts it has no index entry, so the watcher never reads its window: this loop does.
                if live is None and await self.sync_starting(sid, pane) is not None:
                    deadline = max(deadline, time.monotonic() + DESK_ANSWER_SECONDS)
            raise RuntimeError(f"opened in tmux window {place} on the desktop, but it was not ready within {DESK_READY_SECONDS} s; a dialog there may be waiting")
        finally:
            self.starting.pop(sid, None)
            self.carrying.discard(sid)
            if sid not in self.live_sessions():
                self.show_screen(sid, None)

    def deliver(self, sid: str, opened: asyncio.Task, text: str) -> None:
        lock = self.typing.setdefault(sid, asyncio.Lock())

        async def run() -> None:
            async with lock:
                try:
                    pane = await opened
                    await asyncio.to_thread(type_into, pane, text)
                except Exception as err:
                    self.bus.emit("session.error", {"sessionID": sid, "error": {"name": "UnknownError", "data": {"message": str(err)[:300]}}})
                    self.bus.emit("session.status", {"sessionID": sid, "status": {"type": "idle"}})
                    self.bus.emit("session.idle", {"sessionID": sid})

        task = asyncio.ensure_future(run())
        self.deliveries.add(task)
        task.add_done_callback(self.deliveries.discard)

    def reopen(self, sid: str, opened: asyncio.Task) -> None:
        async def run() -> None:
            try:
                await opened
            except Exception as err:
                self.bus.emit("session.error", {"sessionID": sid, "error": {"name": "UnknownError", "data": {"message": str(err)[:300]}}})

        task = asyncio.ensure_future(run())
        self.deliveries.add(task)
        task.add_done_callback(self.deliveries.discard)

    async def stop_run(self, run: Run) -> None:
        if run.idle_handle:
            run.idle_handle.cancel()
        self.runs.pop(run.sid, None)
        for key, ask in list(self.asks.items()):
            if ask.payload.get("sessionID") == run.sid and not ask.future.done():
                ask.future.set_result(None)
                self.asks.pop(key, None)
        if run.reader:
            run.reader.cancel()
        if run.client:
            try:
                await run.client.disconnect()
            except Exception:
                pass
        self.free_gpu(run)
        self.set_busy(run, False)

    def set_busy(self, run: Run, busy: bool) -> None:
        run.busy = busy
        self.bus.emit("session.status", {"sessionID": run.sid, "status": {"type": "busy" if busy else "idle"}})
        if not busy:
            self.bus.emit("session.idle", {"sessionID": run.sid})

    def schedule_idle(self, run: Run) -> None:
        if run.idle_handle:
            run.idle_handle.cancel()
        loop = asyncio.get_running_loop()
        run.idle_handle = loop.call_later(IDLE_SECONDS, lambda: asyncio.ensure_future(self.stop_run(run)))

    async def read(self, run: Run) -> None:
        try:
            async for message in run.client.receive_messages():
                self.handle(run, message)
        except asyncio.CancelledError:
            raise
        except Exception as err:
            self.bus.emit("session.error", {"sessionID": run.sid, "error": {"name": "UnknownError", "data": {"message": str(err)[:300]}}})
            self.runs.pop(run.sid, None)
            self.free_gpu(run)
            self.set_busy(run, False)

    def part_id(self, run: Run, index: int) -> str:
        return f"{run.message_id}:{index}"

    def emit_part(self, run: Run, part: dict) -> None:
        self.bus.emit("message.part.updated", {"sessionID": run.sid, "part": part, "time": now_ms()})

    def start_message(self, run: Run, message_id: str, model: str | None) -> None:
        run.message_id = message_id
        run.message_model = model
        run.order.setdefault(message_id, [])
        info = entry_for(message_id, run.sid, "assistant", model, now_ms())["info"]
        self.bus.emit("message.updated", {"sessionID": run.sid, "info": info})

    def handle(self, run: Run, message) -> None:
        if isinstance(message, SystemMessage):
            mode = message.data.get("permissionMode") if isinstance(message.data, dict) else None
            if mode in MODES and mode != self.choice(run.sid)["mode"]:
                self.choose(run.sid, mode=mode)
            if message.subtype == "init":
                self.set_busy(run, True)
            return
        if isinstance(message, StreamEvent):
            self.handle_stream(run, message.event)
            return
        if isinstance(message, AssistantMessage):
            if run.message_id != message.message_id and message.message_id:
                self.start_message(run, message.message_id, message.model)
            for block in message.content:
                if isinstance(block, ToolUseBlock):
                    part_id = run.tools.get(block.id)
                    part = run.parts.get(part_id) if part_id else None
                    if part is None:
                        part = tool_part(block.id, run.message_id, run.sid, block.id, block.name, block.input)
                        self.register_part(run, block.id, part)
                        run.tools[block.id] = block.id
                    else:
                        part["state"] = {"status": "pending", "input": block.input, "title": summarize(block.name, block.input)}
                    self.emit_part(run, part)
                elif isinstance(block, (TextBlock, ThinkingBlock)) and not any(p["type"] in ("text", "reasoning") for p in self.parts_of(run, run.message_id)):
                    kind = "text" if isinstance(block, TextBlock) else "reasoning"
                    part = text_part(self.part_id(run, len(run.order.get(run.message_id, []))), run.message_id, run.sid, kind, block.text if isinstance(block, TextBlock) else block.thinking)
                    self.register_part(run, part["id"], part)
                    self.emit_part(run, part)
            return
        if isinstance(message, UserMessage):
            content = message.content if isinstance(message.content, list) else []
            for block in content:
                if isinstance(block, ToolResultBlock):
                    part_id = run.tools.get(block.tool_use_id)
                    part = run.parts.get(part_id) if part_id else None
                    if part is None:
                        continue
                    output = text_of(block.content) if not isinstance(block.content, str) else block.content
                    part["state"] = {
                        "status": "error" if block.is_error else "completed",
                        "input": part["state"].get("input", {}),
                        "title": part["state"].get("title"),
                        "output": output,
                        "error": output if block.is_error else None,
                    }
                    answered = question_answers(part["tool"], part["state"]["input"], getattr(message, "tool_use_result", None))
                    if answered is not None and not block.is_error:
                        part["state"]["metadata"] = answered
                    self.emit_part(run, part)
            return
        if isinstance(message, ResultMessage):
            if message.is_error:
                detail = message.result or "; ".join(str(e) for e in (message.errors or [])) or message.subtype
                self.bus.emit("session.error", {"sessionID": run.sid, "error": {"name": "UnknownError", "data": {"message": str(detail)[:300]}}})
            self.set_busy(run, False)
            self.schedule_idle(run)
            self.settle_gpu(run)

    def register_part(self, run: Run, part_id: str, part: dict) -> None:
        run.parts[part_id] = part
        run.order.setdefault(run.message_id, []).append(part_id)

    def parts_of(self, run: Run, message_id: str | None) -> list[dict]:
        return [run.parts[pid] for pid in run.order.get(message_id or "", []) if pid in run.parts]

    def handle_stream(self, run: Run, event: dict) -> None:
        kind = event.get("type")
        if kind == "message_start":
            message = event.get("message") or {}
            self.start_message(run, message.get("id") or "msg_" + uuid.uuid4().hex[:12], message.get("model"))
        elif kind == "content_block_start":
            block = event.get("content_block") or {}
            index = event.get("index", 0)
            block_type = block.get("type")
            if block_type == "tool_use":
                call_id = block.get("id") or self.part_id(run, index)
                part = tool_part(call_id, run.message_id, run.sid, call_id, block.get("name", "tool"), {})
                self.register_part(run, call_id, part)
                run.tools[call_id] = call_id
                run.raw_input[call_id] = ""
                run.tools[f"index:{index}"] = call_id
            elif block_type in ("text", "thinking"):
                part = text_part(self.part_id(run, index), run.message_id, run.sid, "text" if block_type == "text" else "reasoning", block.get("text") or block.get("thinking") or "")
                self.register_part(run, part["id"], part)
            else:
                return
            self.emit_part(run, part)
        elif kind == "content_block_delta":
            index = event.get("index", 0)
            delta = event.get("delta") or {}
            delta_type = delta.get("type")
            if delta_type in ("text_delta", "thinking_delta"):
                part = run.parts.get(self.part_id(run, index))
                chunk = delta.get("text") if delta_type == "text_delta" else delta.get("thinking")
                if part is None or not chunk:
                    return
                part["text"] = (part.get("text") or "") + chunk
                self.bus.emit("message.part.delta", {"sessionID": run.sid, "messageID": run.message_id, "partID": part["id"], "field": "text", "delta": chunk})
            elif delta_type == "input_json_delta":
                call_id = run.tools.get(f"index:{index}")
                if call_id:
                    run.raw_input[call_id] = run.raw_input.get(call_id, "") + (delta.get("partial_json") or "")
        elif kind == "content_block_stop":
            index = event.get("index", 0)
            call_id = run.tools.pop(f"index:{index}", None)
            if call_id and call_id in run.parts:
                raw = run.raw_input.pop(call_id, "")
                try:
                    data = json.loads(raw) if raw else {}
                except ValueError:
                    data = {}
                part = run.parts[call_id]
                if isinstance(data, dict) and data:
                    part["state"] = {"status": "pending", "input": data, "title": summarize(part["tool"], data)}
                self.emit_part(run, part)

    def live_entries(self, sid: str) -> list[dict]:
        run = self.runs.get(sid)
        if run is None:
            return []
        entries = []
        for message_id in run.order:
            entry = entry_for(message_id, sid, "assistant", run.message_model, run.started)
            entry["parts"] = self.parts_of(run, message_id)
            entries.append(entry)
        return entries

    def permission_handler(self, sid: str):
        async def can_use_tool(tool: str, data: dict, context):
            if tool == "AskUserQuestion":
                return await self.ask_question(sid, data)
            return await self.ask_permission(sid, tool, data, context)

        return can_use_tool

    async def wait(self, ask: Ask):
        sid = ask.payload["sessionID"]
        self.asks[ask.payload["id"]] = ask
        self.bus.emit("session.status", {"sessionID": sid, "status": {"type": "busy", "message": "waiting"}})
        try:
            return await ask.future
        finally:
            self.asks.pop(ask.payload["id"], None)
            run = self.runs.get(sid)
            if run is not None and run.busy and not any(a.payload.get("sessionID") == sid for a in self.asks.values()):
                self.bus.emit("session.status", {"sessionID": sid, "status": {"type": "busy"}})

    async def sync_screen(self, sid: str, live: dict | None, patient: bool = True) -> dict | None:
        payload = None
        if live is not None and live.get("status") == "waiting":
            try:
                payload = await asyncio.to_thread(screen_payload, sid, live, self.screens.get(sid))
            except (RuntimeError, OSError, subprocess.SubprocessError, ValueError):
                payload = None
            if payload is not None and payload.get("raw"):
                self.misses[sid] = self.misses.get(sid, 0) + 1
                if not patient or self.misses[sid] <= SCREEN_MISSES:
                    payload = self.screens.get(sid)
            elif payload is not None:
                self.misses.pop(sid, None)
        else:
            self.misses.pop(sid, None)
        # bring_up is answering this one itself; it reaches the phone only once that failed.
        if payload is not None and sid in self.carrying and carry_key(payload) is not None:
            payload = None
        return self.show_screen(sid, payload)

    async def sync_starting(self, sid: str, pane: str) -> dict | None:
        try:
            payload = await asyncio.to_thread(starting_payload, sid, pane, self.screens.get(sid))
        except (RuntimeError, OSError, subprocess.SubprocessError, ValueError):
            payload = None
        return self.show_screen(sid, payload)

    def show_screen(self, sid: str, payload: dict | None) -> dict | None:
        before = self.screens.get(sid)
        if payload is None:
            if before is not None:
                self.screens.pop(sid, None)
                self.bus.emit("screen.cleared", {"sessionID": sid, "requestID": before["id"]})
            return None
        if before is None or before["id"] != payload["id"]:
            self.screens[sid] = payload
            self.bus.emit("screen.asked", payload)
        return payload

    async def sync_background(self, live: dict[str, dict]) -> None:
        seen = await asyncio.to_thread(desk_backgrounds, live)
        for sid in [s for s in self.background if s not in live]:
            self.background.pop(sid)
            self.bus.emit("session.background", {"sessionID": sid, "tasks": []})
        for sid, tasks in seen.items():
            if tasks is None or tasks == self.background.get(sid, []):
                continue
            if tasks:
                self.background[sid] = tasks
            else:
                self.background.pop(sid, None)
            self.bus.emit("session.background", {"sessionID": sid, "tasks": tasks})

    async def ask_permission(self, sid: str, tool: str, data: dict, context):
        run = self.runs.get(sid)
        suggestions = list(getattr(context, "suggestions", None) or [])
        plan = plan_text(data) if tool == "ExitPlanMode" else None
        payload = {
            "id": "per_" + uuid.uuid4().hex[:16],
            "sessionID": sid,
            "permission": tool,
            "patterns": [getattr(context, "title", None) or summarize(tool, data)],
            "always": [json.dumps(s)[:120] for s in suggestions],
            "metadata": {k: v for k, v in data.items() if k in INPUT_KEYS and isinstance(v, str)} | ({"description": context.description} if getattr(context, "description", None) else {}) | ({"plan": plan} if plan else {}),
            "tool": {"messageID": run.message_id if run else "", "callID": getattr(context, "tool_use_id", None) or ""},
        }
        ask = Ask("permission", payload, asyncio.get_running_loop().create_future())
        self.bus.emit("permission.asked", payload)
        reply = await self.wait(ask)
        self.bus.emit("permission.replied", {"sessionID": sid, "requestID": payload["id"], "reply": reply or "reject"})
        if reply == "always":
            return PermissionResultAllow(updated_permissions=suggestions or None)
        if reply == "once":
            return PermissionResultAllow()
        return PermissionResultDeny(message="rejected from the phone")

    async def ask_question(self, sid: str, data: dict):
        questions = []
        for item in data.get("questions") or []:
            if not isinstance(item, dict):
                continue
            questions.append({
                "question": item.get("question", ""),
                "header": item.get("header", ""),
                "options": [{"label": o.get("label", ""), "description": o.get("description", "")} for o in item.get("options") or [] if isinstance(o, dict)],
                "multiple": bool(item.get("multiSelect")),
                "custom": True,
            })
        payload = {"id": "que_" + uuid.uuid4().hex[:16], "sessionID": sid, "questions": questions}
        ask = Ask("question", payload, asyncio.get_running_loop().create_future())
        self.bus.emit("question.asked", payload)
        answers = await self.wait(ask)
        if answers is None:
            self.bus.emit("question.rejected", {"sessionID": sid, "requestID": payload["id"]})
            return PermissionResultDeny(message="the question was skipped from the phone")
        self.bus.emit("question.replied", {"sessionID": sid, "requestID": payload["id"], "answers": answers})
        chosen = {}
        for question, picked in zip(questions, answers, strict=False):
            if picked:
                chosen[question["question"]] = ", ".join(picked)
        return PermissionResultAllow(updated_input={**data, "answers": chosen})

    def reply(self, ask_id: str, value) -> bool:
        ask = self.asks.get(ask_id)
        if ask is None or ask.future.done():
            return False
        ask.future.set_result(value)
        return True

    def pending(self, kind: str) -> list[dict]:
        return [ask.payload for ask in self.asks.values() if ask.kind == kind]


class UsageError(Exception):
    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


def retry_seconds(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        return None


def iso_ms(value: object) -> int | None:
    if not isinstance(value, str):
        return None
    try:
        return int(datetime.fromisoformat(value).timestamp() * 1000)
    except ValueError:
        return None


def limit_label(item: dict) -> str:
    group = str(item.get("group") or "")
    kind = str(item.get("kind") or group)
    scope = item.get("scope")
    name = scope.get("display_name") if isinstance(scope, dict) else scope
    base = {"session": "session", "weekly": "week"}.get(group, group or kind)
    if isinstance(name, str) and name:
        return f"{base} · {name.lower()}"
    if group == "weekly" and kind not in ("weekly", "weekly_all"):
        return f"week · {kind.removeprefix('weekly_').replace('_', ' ')}"
    return base


def claude_limits(body: dict) -> list[dict]:
    limits = []
    for item in body.get("limits") or []:
        if not isinstance(item, dict):
            continue
        percent = item.get("percent_precise")
        if not isinstance(percent, (int, float)):
            percent = item.get("percent")
        if isinstance(percent, (int, float)):
            limits.append({"label": limit_label(item), "percent": float(percent), "resetsAt": iso_ms(item.get("resets_at"))})
    if limits:
        return limits
    for key, label in USAGE_WINDOWS:
        window = body.get(key)
        if not isinstance(window, dict):
            continue
        percent = window.get("utilization_precise")
        if not isinstance(percent, (int, float)):
            percent = window.get("utilization")
        if isinstance(percent, (int, float)):
            limits.append({"label": label, "percent": float(percent), "resetsAt": iso_ms(window.get("resets_at"))})
    return limits


async def fetch_usage_json(http: ClientSession, url: str, headers: dict, who: str) -> dict:
    async with http.get(url, headers=headers) as response:
        if response.status in (401, 403):
            raise UsageError(f"{who} refused the desktop's sign-in")
        if response.status == 429:
            raise UsageError(f"{who} asked to slow down", retry_seconds(response.headers.get("Retry-After")))
        if response.status != 200:
            raise UsageError(f"{who} answered {response.status}")
        body = await response.json(content_type=None)
    if not isinstance(body, dict):
        raise UsageError(f"{who} answered something unreadable")
    return body


def claude_oauth() -> dict:
    # Read-only on purpose: Claude Code owns the OAuth refresh, and refreshing here
    # would rotate the refresh token out from under every desktop session.
    try:
        oauth = json.loads(CLAUDE_CREDENTIALS.read_text(encoding="utf-8")).get("claudeAiOauth") or {}
    except (OSError, ValueError, AttributeError):
        return {}
    return oauth if isinstance(oauth, dict) else {}


def credentials_stamp() -> int | None:
    try:
        return CLAUDE_CREDENTIALS.stat().st_mtime_ns
    except OSError:
        return None


def deepseek_key() -> str | None:
    try:
        return DEEPSEEK_KEY_FILE.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


async def claude_usage(http: ClientSession) -> dict:
    oauth = claude_oauth()
    token = oauth.get("accessToken")
    if not token:
        raise UsageError("not signed in on the desktop")
    expires = oauth.get("expiresAt")
    # The token lives ~8 h and only a running Claude Code renews it, so after a
    # night with no session the usage API answers 401; say that instead of "refused".
    if isinstance(expires, (int, float)) and expires <= time.time() * 1000:
        raise UsageError("the desktop's sign-in expired · it renews the next time Claude runs there")
    headers = {"Authorization": f"Bearer {token}", "anthropic-beta": "oauth-2025-04-20", "User-Agent": VERSION}
    body = await fetch_usage_json(http, CLAUDE_USAGE_URL, headers, "Anthropic")
    return {"limits": claude_limits(body)}


async def deepseek_usage(http: ClientSession) -> dict:
    key = deepseek_key()
    if not key:
        raise UsageError("no DeepSeek key on the desktop")
    body = await fetch_usage_json(http, DEEPSEEK_BALANCE_URL, {"Authorization": f"Bearer {key}", "Accept": "application/json"}, "DeepSeek")
    balances = [
        {"currency": str(info.get("currency") or ""), "total": str(info.get("total_balance") or "0")}
        for info in body.get("balance_infos") or []
        if isinstance(info, dict)
    ]
    return {"available": bool(body.get("is_available")), "balances": balances}


@dataclass
class UsageSource:
    fetch: Callable[[ClientSession], Awaitable[dict]]
    stamp: Callable[[], object] | None = None
    value: dict | None = None
    at: float = 0.0
    error: str | None = None
    misses: int = 0
    next_try: float = 0.0
    failed_on: object = None
    told_until: float = 0.0
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def failed(self, now: float, message: str, retry_after: float | None) -> None:
        self.misses += 1
        self.error = message
        self.failed_on = self.stamp() if self.stamp else None
        self.told_until = now + (retry_after or 0.0)
        wait = min(USAGE_FRESH_SECONDS * 2 ** self.misses, USAGE_BACKOFF_CAP) * random.uniform(0.8, 1.2)
        self.next_try = now + max(wait, retry_after or 0.0)

    async def read(self) -> dict:
        async with self.lock:
            now = time.time()
            # A renewed sign-in is worth a try at once rather than after the backoff.
            renewed = self.error is not None and now >= self.told_until and self.stamp is not None and self.stamp() != self.failed_on
            if now >= self.next_try or renewed:
                try:
                    async with ClientSession(timeout=ClientTimeout(total=15)) as http:
                        self.value = await self.fetch(http)
                    self.at, self.error, self.misses = now, None, 0
                    self.next_try = now + USAGE_FRESH_SECONDS
                except UsageError as err:
                    self.failed(now, str(err), err.retry_after)
                except (ClientError, asyncio.TimeoutError, OSError, ValueError):
                    self.failed(now, "unreachable from the desktop", None)
            return (self.value or {}) | {"at": int(self.at * 1000) if self.at else None, "error": self.error}


def json_error(message: str, status: int) -> web.Response:
    return web.json_response({"error": message}, status=status)


@web.middleware
async def auth_middleware(request: web.Request, handler):
    password = request.app[PASSWORD]
    if password is not None:
        header = request.headers.get("Authorization", "")
        ok = False
        if header.startswith("Basic "):
            try:
                user, _, given = base64.b64decode(header[6:]).decode("utf-8").partition(":")
                ok = user == USER and secrets.compare_digest(given, password)
            except (ValueError, UnicodeDecodeError):
                ok = False
        if not ok:
            return web.json_response({"error": "unauthorized"}, status=401, headers={"WWW-Authenticate": 'Basic realm="claude-bridge"'})
    return await handler(request)


def bridge_of(request: web.Request) -> Bridge:
    return request.app[BRIDGE]


async def health(request: web.Request) -> web.Response:
    return web.json_response({"healthy": True, "version": VERSION})


async def providers(request: web.Request) -> web.Response:
    return web.json_response({
        "all": [
            {
                "id": pid,
                "name": p["name"],
                "models": {m: {"id": m, "name": m, "limit": {"context": context_limit(pid, m)}} for m in p["models"]},
            }
            for pid, p in PROVIDERS.items()
        ],
        "connected": list(PROVIDERS),
        "default": {pid: p["default"] for pid, p in PROVIDERS.items()},
    })


async def config(request: web.Request) -> web.Response:
    return web.json_response({"model": "claude/default"})


async def usage(request: web.Request) -> web.Response:
    sources = request.app[USAGE]
    claude, deepseek = await asyncio.gather(sources["claude"].read(), sources["deepseek"].read())
    return web.json_response({"claude": claude, "deepseek": deepseek})


async def projects(request: web.Request) -> web.Response:
    return web.json_response(await bridge_of(request).projects())


async def sessions(request: web.Request) -> web.Response:
    directory = request.query.get("directory") or None
    limit = int(request.query.get("limit") or 30)
    return web.json_response(await bridge_of(request).sessions(directory, limit))


async def find(request: web.Request) -> web.Response:
    limit = max(1, min(int(request.query.get("limit") or 60), 200))
    try:
        return web.json_response(await bridge_of(request).find(request.query.get("q") or "", limit))
    except (OSError, subprocess.SubprocessError) as err:
        return json_error(f"search failed: {str(err)[:160]}", 503)


async def server_info(directory: str) -> dict | None:
    options = ClaudeAgentOptions(cwd=directory, setting_sources=SETTING_SOURCES, cli_path=CLI_PATH)
    async with ClaudeSDKClient(options) as client:
        return await client.get_server_info()


def slash_commands(found: list) -> list[dict]:
    listed: dict[str, dict] = {}
    for item in found:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip().lstrip("/")
        description = " ".join(str(item.get("description") or "").split())
        if not name or name.startswith("_") or name in listed or COMMAND_ELSEWHERE.search(description):
            continue
        listed[name] = {"name": name, "description": description, "argumentHint": str(item.get("argumentHint") or "").strip()}
    return list(listed.values())


async def commands(request: web.Request) -> web.Response:
    directory = request.query.get("directory") or str(HOME)
    if not await asyncio.to_thread(os.path.isdir, directory):
        return json_error(f"{directory} is not a folder on the desktop", 400)
    try:
        listed = await bridge_of(request).commands(directory)
    except Exception as err:
        return json_error(f"could not list the commands: {str(err)[:200]}", 503)
    return web.json_response(listed)


DIR_EXCLUDE = {".git", "node_modules", "__pycache__", ".venv", ".direnv", ".cache", ".tmp"}


def resolve_dir(raw: str | None) -> Path:
    if raw is None or raw == "":
        return HOME
    raw = raw.strip()
    if raw == "~":
        return HOME
    if raw.startswith("~/"):
        return (HOME / raw[2:]).resolve()
    return Path(raw).expanduser().resolve()


def list_dirs(p: Path) -> list[dict]:
    with os.scandir(p) as it:
        names = []
        for e in it:
            if e.name in DIR_EXCLUDE or e.name.startswith(".cache"):
                continue
            try:
                if e.is_dir():
                    names.append(e.name)
            except OSError:
                continue
    return [{"name": n} for n in sorted(names, key=str.lower)]


async def dir_list(request: web.Request) -> web.Response:
    p = resolve_dir(request.query.get("path", ""))
    if not await asyncio.to_thread(p.is_dir):
        return json_error(f"not a directory: {p}", 400)
    try:
        entries = await asyncio.to_thread(list_dirs, p)
    except PermissionError as exc:
        return json_error(str(exc), 403)
    parent = str(p.parent) if p != p.parent else None
    return web.json_response({"ok": True, "path": str(p), "parent": parent, "entries": entries})


def readable_file(raw: str, directory: str | None) -> tuple[Path, int | None]:
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = Path(directory or HOME).expanduser() / path
    if not path.is_file():
        return path, 404
    return path, None if os.access(path, os.R_OK) else 403


# Any file the bridge's user can read, for the phone to open what a session sent:
# a session can already run any command here, so reading a file widens nothing.
async def file_get(request: web.Request) -> web.StreamResponse:
    raw = (request.query.get("path") or "").strip()
    if not raw:
        return json_error("no path", 400)
    path, refused = await asyncio.to_thread(readable_file, raw, request.query.get("directory"))
    if refused is not None:
        return json_error(f"{'not a file' if refused == 404 else 'not readable'}: {path}", refused)
    kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return web.FileResponse(path, headers={
        "Content-Type": kind,
        "Content-Disposition": f"inline; filename*=UTF-8''{quote(path.name)}",
    })


FILES_MAX = 5000
FILES_SECONDS = 8.0
FOUND_MAX = 200
FOUND_SCAN = 5000
FOUND_EXCLUDE = (".git", "node_modules", "__pycache__", ".venv", ".direnv")


def file_entry(path: str, name: str) -> dict:
    try:
        info = os.stat(path)
    except OSError:
        return {"name": name, "path": path, "dir": False, "size": 0, "mtime": 0, "broken": True}
    folder = stat.S_ISDIR(info.st_mode)
    return {"name": name, "path": path, "dir": folder, "size": 0 if folder else info.st_size, "mtime": int(info.st_mtime)}


def list_files(folder: Path) -> tuple[list[dict], int]:
    names = sorted(os.listdir(folder), key=lambda n: (n.startswith("."), n.lower()))
    return [file_entry(os.path.join(folder, n), n) for n in names[:FILES_MAX]], len(names)


# A folder on a dead mount never answers, and the thread asking it cannot be
# stopped, so the phone is told instead of waiting on it.
async def files_list(request: web.Request) -> web.Response:
    folder = resolve_dir(request.query.get("path"))
    try:
        entries, total = await asyncio.wait_for(asyncio.to_thread(list_files, folder), FILES_SECONDS)
    except TimeoutError:
        return json_error(f"{folder} does not answer", 504)
    except PermissionError:
        return json_error(f"the desktop may not read {folder}", 403)
    except (FileNotFoundError, NotADirectoryError):
        return json_error(f"{folder} is no longer a folder", 404)
    except OSError as err:
        return json_error(f"could not read {folder}: {err.strerror}", 503)
    parent = str(folder.parent) if folder != folder.parent else None
    return web.json_response({"path": str(folder), "parent": parent, "home": str(HOME), "total": total, "entries": entries})


def search_command(folder: Path, terms: list[str]) -> list[str]:
    command = ["fd", "--fixed-strings", "--ignore-case", "--no-ignore-vcs", "--absolute-path", "--print0", "--color=never"]
    command += [f"--max-results={FOUND_SCAN}", *(f"--exclude={name}" for name in FOUND_EXCLUDE)]
    if any(term.startswith(".") for term in terms):
        command.append("--hidden")
    command += [f"--and={term}" for term in terms[1:]]
    return [*command, "--", terms[0], str(folder)]


def rank_found(paths: list[str], query: str) -> list[dict]:
    wanted = query.lower()
    entries = [file_entry(p, os.path.basename(p)) for p in (raw.rstrip("/") for raw in paths) if p]
    entries.sort(key=lambda e: (not e["name"].lower().startswith(wanted), -e["mtime"]))
    return entries[:FOUND_MAX]


async def files_search(request: web.Request) -> web.Response:
    folder = resolve_dir(request.query.get("path"))
    query = " ".join((request.query.get("q") or "").split())
    if not query:
        return json_error("no query", 400)
    try:
        proc = await asyncio.create_subprocess_exec(*search_command(folder, query.split()), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    except OSError as err:
        return json_error(str(err), 503)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), FILES_SECONDS)
        paths = os.fsdecode(out).split("\0")
        entries = await asyncio.wait_for(asyncio.to_thread(rank_found, paths, query), FILES_SECONDS)
    except TimeoutError:
        return json_error(f"searching {folder} took too long", 504)
    finally:
        if proc.returncode is None:
            proc.kill()
    return web.json_response({"path": str(folder), "home": str(HOME), "total": len([p for p in paths if p]), "entries": entries})


async def zoxide_list(request: web.Request) -> web.Response:
    try:
        proc = await asyncio.create_subprocess_exec(
            "zoxide", "query", "--list", "--score", "--all",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
    except OSError as exc:
        return json_error(str(exc), 503)
    out, _ = await proc.communicate()
    entries = []
    for line in out.decode(errors="replace").splitlines():
        score_str, _, path_str = line.strip().partition(" ")
        path_str = path_str.strip()
        if not path_str:
            continue
        try:
            score = float(score_str)
        except ValueError:
            continue
        entries.append({"score": score, "path": path_str})
    return web.json_response({"ok": True, "home": str(HOME), "entries": entries})


def existing_dirs(paths: list) -> set[str]:
    return {path for path in paths if path and Path(path).is_dir()}


def upload_name(raw: str) -> str:
    name = re.sub(r"[\x00-\x1f\x7f/\\]+", "_", raw).strip().lstrip(".")
    if not name:
        return ""
    path = Path(name)
    return path.stem[:100].strip() + path.suffix[:12]


async def upload(request: web.Request) -> web.Response:
    name = upload_name(request.query.get("name") or "")
    suffix = IMAGE_TYPES.get((request.content_type or "").lower())
    if not name and suffix is None:
        return json_error("only pictures can be attached without a file name", 415)
    data = await request.read()
    if not data:
        return json_error("empty upload", 400)
    stamp = f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"
    path = UPLOADS / stamp / name if name else UPLOADS / f"{stamp}{suffix}"
    path.parent.mkdir(parents=True, exist_ok=True)
    await asyncio.to_thread(path.write_bytes, data)
    return web.json_response({"path": str(path)})


async def session_status(request: web.Request) -> web.Response:
    return web.json_response(bridge_of(request).statuses())


async def create_session(request: web.Request) -> web.Response:
    bridge = bridge_of(request)
    directory = request.query.get("directory") or str(HOME)
    try:
        body = await request.json()
    except ValueError:
        body = {}
    body = body if isinstance(body, dict) else {}
    model = body.get("model") if isinstance(body.get("model"), dict) else {}
    provider = model.get("providerID") if model.get("providerID") in PROVIDERS else "claude"
    sid = str(uuid.uuid4())
    chosen = model.get("id") or PROVIDERS[provider]["default"]
    bridge.fresh[sid] = {"directory": directory, "provider": provider, "model": chosen}
    mode = body.get("mode") if body.get("mode") in MODES else "auto"
    effort = body.get("effort") if body.get("effort") in EFFORTS else None
    bridge.choose(sid, provider=provider, model=chosen, mode=mode, effort=effort)
    stamp = now_ms()
    return web.json_response({"id": sid, "title": body.get("title") or "", "directory": directory, "parentID": None, "time": {"created": stamp, "updated": stamp}})


async def messages(request: web.Request) -> web.Response:
    bridge = bridge_of(request)
    sid = request.match_info["sid"]
    directory = request.query.get("directory") or None
    limit = int(request.query.get("limit") or 80)
    try:
        entries = await asyncio.to_thread(session_entries, sid, directory, limit)
    except Exception:
        entries = []
    if limit and len(entries) > limit:
        entries = entries[-limit:]
    known = {entry["info"]["id"] for entry in entries}
    for entry in bridge.live_entries(sid):
        if entry["info"]["id"] not in known:
            entries.append(entry)
    return web.json_response(entries)


def prompt_model(asked: dict, fresh: dict | None, run: Run | None, stored: dict, known: dict | None) -> tuple[str, str]:
    seen = known or {}
    provider = asked.get("providerID") or (fresh or {}).get("provider") or (run.provider if run else None) or stored.get("provider") or seen.get("providerID") or "claude"
    if provider not in PROVIDERS:
        return provider, ""
    chosen = (
        asked.get("modelID")
        or (fresh or {}).get("model")
        or (run.model if run and run.provider == provider else None)
        or (stored.get("model") if stored.get("provider") == provider else None)
        or (seen.get("modelID") if seen.get("providerID") == provider else None)
        or PROVIDERS[provider]["default"]
    )
    return provider, chosen


def prompt_text(body: dict) -> str:
    parts = body.get("parts") if isinstance(body.get("parts"), list) else []
    return "\n".join(p.get("text", "") for p in parts if isinstance(p, dict) and p.get("type") == "text").strip()


async def prompt(request: web.Request) -> web.Response:
    body = await request.json()
    return await submit(bridge_of(request), request.match_info["sid"], body if isinstance(body, dict) else {}, request.query.get("directory"))


async def submit(bridge: Bridge, sid: str, body: dict, asked_directory: str | None) -> web.Response:
    text = prompt_text(body)
    if not text:
        return json_error("text required", 400)
    live = bridge.live_sessions().get(sid)
    if live is not None:
        name = live.get("name") or "an open session"
        if live.get("status") == "waiting":
            return json_error(f"{name} is waiting for an answer on the desktop; answer that first", 409)
        try:
            pane = await asyncio.to_thread(pane_of, int(live["pid"]))
        except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as err:
            return json_error(f"running on the desktop as {name}, and tmux could not be reached: {str(err)[:120]}", 409)
        if pane is None:
            return json_error(f"running on the desktop as {name} outside tmux; send from there", 409)
        local = bridge.desk_model(live)
        if local is not None and (refused := await reserve_gpu(bridge, sid, live.get("cwd") or str(HOME), local)) is not None:
            return refused
        try:
            await asyncio.to_thread(type_into, pane, text)
        except (RuntimeError, OSError, subprocess.SubprocessError) as err:
            return json_error(f"could not type into {name}: {str(err)[:120]}", 503)
        bridge.bus.emit("session.status", {"sessionID": sid, "status": {"type": "busy", "message": "busy"}})
        return web.Response(status=204)
    fresh = bridge.fresh.get(sid)
    run = bridge.runs.get(sid)
    stored = bridge.choice(sid)
    directory = asked_directory or (fresh or {}).get("directory") or (run.directory if run else None) or str(HOME)
    asked = body.get("model")
    model: dict = asked if isinstance(asked, dict) else {}
    known = None if model.get("providerID") or fresh or run or stored.get("provider") in PROVIDERS else await bridge.settings_of(sid)
    provider, chosen = prompt_model(model, fresh, run, stored, known)
    if provider not in PROVIDERS:
        return json_error(f"unknown provider {provider}", 400)
    if provider == "local" and chosen not in LOCAL_MODELS:
        return json_error(f"unknown local model {chosen}", 400)
    if (stored.get("provider"), stored.get("model")) != (provider, chosen):
        bridge.choose(sid, provider=provider, model=chosen)
    if sid in bridge.opening or (provider in DESK_COMMANDS and (run is None or run.provider != provider)):
        if run is not None and sid not in bridge.opening:
            if run.busy:
                return json_error("still working on the last turn; stop it or let it finish, then switch", 409)
            await bridge.stop_run(run)
        if provider == "local" and sid not in bridge.opening:
            refused = await reserve_gpu(bridge, sid, directory, chosen)
            if refused is not None:
                return refused
            # Only kept for the usual while: the window can stop at a dialog, and its own prompt asks again anyway.
            bridge.turns[sid].busy = False
            bridge.settle_gpu(bridge.turns[sid])
        opened = bridge.open_on_desk(sid, directory, provider, chosen)
        bridge.deliver(sid, opened, text)
        bridge.bus.emit("session.status", {"sessionID": sid, "status": {"type": "busy", "message": "busy"}})
        return web.Response(status=204)
    if provider == "local":
        try:
            await bridge.make_local(chosen)
        except (ClientError, RuntimeError, OSError, asyncio.TimeoutError) as err:
            return json_error(f"the local model is not ready: {str(err)[:200]}", 503)
    try:
        run = await bridge.ensure_run(sid, directory, provider, chosen)
    except Exception as err:
        return json_error(f"could not start claude: {str(err)[:200]}", 503)
    if run.provider == "local" and run.lease is None:
        try:
            await bridge.take_gpu(run)
        except GpuBusy as busy:
            bridge.schedule_idle(run)
            return json_error(f"the GPU is busy: {busy}", 409)
    if run.linger:
        run.linger.cancel()
        run.linger = None
    if run.idle_handle:
        run.idle_handle.cancel()
    user_id = "usr_" + uuid.uuid4().hex[:16]
    bridge.bus.emit("message.updated", {"sessionID": sid, "info": entry_for(user_id, sid, "user", created=now_ms())["info"]})
    bridge.bus.emit("message.part.updated", {"sessionID": sid, "part": text_part(f"{user_id}:0", user_id, sid, "text", text), "time": now_ms()})
    bridge.set_busy(run, True)
    try:
        await run.client.query(text)
    except Exception:
        bridge.set_busy(run, False)
        bridge.free_gpu(run)
        raise
    return web.Response(status=204)


def busy_text(busy: GpuBusy) -> str:
    if (busy.holder or {}).get("pid") == os.getpid():
        return "the GPU is busy: another local session is working"
    return f"the GPU is busy: {busy}"


async def reserve_gpu(bridge: Bridge, sid: str, directory: str, model: str, pid: int | None = None) -> web.Response | None:
    try:
        await bridge.make_local(model)
        await bridge.begin_turn(sid, directory, model, pid)
    except GpuBusy as busy:
        return json_error(busy_text(busy), 409)
    except (ClientError, RuntimeError, OSError, asyncio.TimeoutError) as err:
        return json_error(f"the local model is not ready: {str(err)[:200]}", 503)
    return None


async def begin_turn(request: web.Request) -> web.Response:
    """`muse` asks here before a prompt reaches the model; anything but 204 refuses the prompt."""
    bridge = bridge_of(request)
    try:
        body = await request.json()
    except ValueError:
        body = None
    body = body if isinstance(body, dict) else {}
    model, pid = local_name(body.get("model")), body.get("pid")
    if model is None:
        return json_error("not a local model", 400)
    refused = await reserve_gpu(bridge, request.match_info["sid"], str(body.get("directory") or HOME), model, pid if isinstance(pid, int) else None)
    return refused or web.Response(status=204)


async def rewind(request: web.Request) -> web.Response:
    bridge = bridge_of(request)
    sid = request.match_info["sid"]
    try:
        body = await request.json()
    except ValueError:
        body = {}
    body = body if isinstance(body, dict) else {}
    message_id = body.get("messageID")
    if not isinstance(message_id, str) or not prompt_text(body):
        return json_error("messageID and text required", 400)
    if sid in bridge.opening:
        return json_error("it is still opening on the desktop; try again once it is up", 409)
    live = bridge.live_sessions().get(sid)
    run = bridge.runs.get(sid)
    if (live is not None and live.get("status") != "idle") or (run is not None and run.busy):
        return json_error("it is still working on a turn; stop it first", 409)
    path = next(TRANSCRIPTS.glob(f"*/{sid}.jsonl"), None)
    if path is None:
        return json_error("that conversation is not saved on the desktop", 404)
    try:
        point = await asyncio.to_thread(rewind_point, path, message_id)
    except LookupError as err:
        return json_error(str(err), 409)
    info = await asyncio.to_thread(get_session_info, sid, None)
    directory = (live or {}).get("cwd") or (info.cwd if info else None) or request.query.get("directory") or str(HOME)
    title = session_title(info) if info else ""
    settings = await bridge.settings_of(sid)
    provider = settings["providerID"] if settings["providerID"] in PROVIDERS else "claude"
    model = model_alias(provider, settings["modelID"])
    kept: list[str] = []
    if point is None:
        new = str(uuid.uuid4())
        bridge.fresh[new] = {"directory": directory, "provider": provider, "model": model}
    else:
        try:
            new = (await asyncio.to_thread(fork_session, sid, None, point, title or None)).session_id
        except (ValueError, OSError) as err:
            return json_error(f"could not branch the conversation there: {str(err)[:160]}", 409)
        kept = [entry["info"]["id"] for entry in await asyncio.to_thread(session_entries, new, None, 0) if entry["info"]["role"] == "user"]
    bridge.choose(new, provider=provider, model=model, mode=settings["mode"], effort=settings["effort"])
    sent = await submit(bridge, new, body, directory)
    if sent.status >= 300:
        bridge.fresh.pop(new, None)
        if point is not None:
            await asyncio.to_thread(delete_session, new, None)
        return sent
    if run is not None:
        await bridge.stop_run(run)
    if live is not None:
        try:
            await asyncio.to_thread(end_process, int(live["pid"]), live.get("procStart"))
        except (OSError, RuntimeError, ValueError):
            pass
    session = bridge.replace(sid, new, title, directory, provider, model)
    return web.json_response({"session": session, "kept": kept})


async def abort(request: web.Request) -> web.Response:
    bridge = bridge_of(request)
    sid = request.match_info["sid"]
    live = bridge.live_sessions().get(sid)
    if live is not None:
        if live.get("status") != "busy":
            return web.json_response(False)
        try:
            pane = await asyncio.to_thread(pane_of, int(live["pid"]))
            if pane is None:
                return json_error("that session runs outside tmux; stop it there", 409)
            said = await asyncio.to_thread(last_prompt, sid)
            await asyncio.to_thread(stop_pane, pane, said)
        except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as err:
            return json_error(f"could not reach the desktop terminal: {str(err)[:120]}", 503)
        return web.json_response(True)
    run = bridge.runs.get(sid)
    if run is None or run.client is None:
        return web.json_response(False)
    await run.client.interrupt()
    return web.json_response(True)


async def close_session(request: web.Request) -> web.Response:
    bridge = bridge_of(request)
    sid = request.match_info["sid"]
    if sid in bridge.opening:
        return json_error("it is still opening on the desktop; close it once it is up", 409)
    run = bridge.runs.get(sid)
    if run is not None:
        await bridge.stop_run(run)
        return web.json_response(True)
    live = bridge.live_sessions().get(sid)
    if live is None:
        return web.json_response(False)
    try:
        await asyncio.to_thread(end_process, int(live["pid"]), live.get("procStart"))
    except (OSError, RuntimeError, ValueError) as err:
        return json_error(f"could not close it on the desktop: {str(err)[:160]}", 503)
    bridge.bus.emit("session.status", {"sessionID": sid, "status": {"type": "idle"}})
    bridge.bus.emit("session.idle", {"sessionID": sid})
    return web.json_response(True)


async def get_settings(request: web.Request) -> web.Response:
    return web.json_response(await bridge_of(request).settings_of(request.match_info["sid"]))


async def set_settings(request: web.Request) -> web.Response:
    bridge = bridge_of(request)
    sid = request.match_info["sid"]
    try:
        body = await request.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        return json_error("a settings object is required", 400)
    changes: dict = {}
    if "mode" in body:
        if body["mode"] not in MODES:
            return json_error(f"mode must be one of {', '.join(MODES)}", 400)
        changes["mode"] = body["mode"]
    if "effort" in body:
        if body["effort"] is not None and body["effort"] not in EFFORTS:
            return json_error(f"effort must be one of {', '.join(EFFORTS)} or null", 400)
        changes["effort"] = body["effort"]
    if "providerID" in body or "modelID" in body:
        provider, model = body.get("providerID"), body.get("modelID")
        if provider not in PROVIDERS or not isinstance(model, str) or not model or (provider == "local" and model not in LOCAL_MODELS):
            return json_error("unknown model", 400)
        changes["provider"], changes["model"] = provider, model
    if not changes:
        return json_error("nothing to change", 400)
    live = bridge.live_sessions().get(sid)
    if live is not None:
        return await tune_live(bridge, sid, live, changes)
    bridge.choose(sid, **changes)
    fresh = bridge.fresh.get(sid)
    if fresh is not None and "provider" in changes:
        fresh["provider"], fresh["model"] = changes["provider"], changes["model"]
    run = bridge.runs.get(sid)
    if run is not None and run.client is not None:
        try:
            if "mode" in changes:
                await run.client.set_permission_mode(changes["mode"])
            if "effort" in changes:
                await bridge.apply_effort(run, changes["effort"])
            if run.provider != "local" and changes.get("provider") == run.provider and changes.get("model") != run.model and bridge.runs.get(sid) is run:
                await run.client.set_model(bridge.model_arg(run.provider, changes["model"]))
                run.model = changes["model"]
        except Exception as err:
            return json_error(f"saved; the running session did not take it yet: {str(err)[:120]}", 503)
    return web.json_response(await bridge.settings_of(sid))


async def switch_harness(bridge: Bridge, sid: str, live: dict, now: dict, changes: dict) -> web.Response:
    if live.get("status") in ("busy", "shell"):
        return json_error("that terminal is still working; stop it or let it finish, then switch", 409)
    try:
        await asyncio.to_thread(end_process, int(live["pid"]), live.get("procStart"))
    except (OSError, RuntimeError, ValueError) as err:
        return json_error(f"could not close the desktop terminal: {str(err)[:160]}", 503)
    kept = bridge.choose(sid, **({"provider": now["providerID"], "model": now["modelID"], "mode": now["mode"], "effort": now["effort"]} | changes))
    bridge.bus.emit("session.status", {"sessionID": sid, "status": {"type": "idle"}})
    if kept["provider"] in DESK_COMMANDS:
        bridge.reopen(sid, bridge.open_on_desk(sid, live.get("cwd") or str(HOME), kept["provider"], kept["model"]))
    return web.json_response({"providerID": kept["provider"], "modelID": kept["model"], "mode": kept["mode"], "effort": kept["effort"]})


async def tune_live(bridge: Bridge, sid: str, live: dict, changes: dict) -> web.Response:
    if live.get("status") == "waiting":
        return json_error("that terminal is waiting on an answer; answer it first", 409)
    now = await asyncio.to_thread(bridge.desk_settings, sid, live)
    if "provider" in changes:
        if changes["provider"] != now["providerID"]:
            return await switch_harness(bridge, sid, live, now, changes)
        if changes["model"] == now["modelID"]:
            changes = {key: value for key, value in changes.items() if key not in ("provider", "model")}
    try:
        pane = await asyncio.to_thread(pane_of, int(live["pid"]))
        if pane is None:
            return json_error("that session runs outside tmux; change it there", 409)
        await asyncio.to_thread(tune_desk, pane, now["providerID"], changes)
    except RuntimeError as err:
        return json_error(str(err)[:160], 409)
    except (OSError, subprocess.SubprocessError, ValueError) as err:
        return json_error(f"could not reach the desktop terminal: {str(err)[:120]}", 503)
    kept = bridge.choose(sid, **({"provider": now["providerID"], "model": now["modelID"], "mode": now["mode"], "effort": now["effort"]} | changes))
    return web.json_response({"providerID": kept["provider"], "modelID": kept["model"], "mode": kept["mode"], "effort": kept["effort"]})


async def rename(request: web.Request) -> web.Response:
    bridge = bridge_of(request)
    sid = request.match_info["sid"]
    body = await request.json()
    title = (body or {}).get("title") if isinstance(body, dict) else None
    title = " ".join(str(title).split())[:200] if title else ""
    if not title:
        return json_error("title required", 400)
    live = bridge.live_sessions().get(sid)
    typed = False
    if live is not None and live.get("status") != "waiting":
        try:
            pane = await asyncio.to_thread(pane_of, int(live["pid"]))
            if pane is not None:
                await asyncio.to_thread(type_into, pane, f"/rename {title}")
                typed = True
        except (RuntimeError, OSError, subprocess.SubprocessError, ValueError):
            typed = False
    if not typed:
        await asyncio.to_thread(rename_session, sid, title, request.query.get("directory") or None)
    bridge_of(request).bus.emit("session.updated", {"sessionID": sid, "info": {"id": sid, "title": title, "directory": request.query.get("directory") or "", "time": {"created": 0, "updated": now_ms()}}})
    return web.json_response(True)


async def remove(request: web.Request) -> web.Response:
    bridge = bridge_of(request)
    sid = request.match_info["sid"]
    if sid in bridge.runs or sid in bridge.live_sessions():
        return json_error("the session is running", 409)
    await asyncio.to_thread(delete_session, sid, request.query.get("directory") or None)
    bridge.bus.emit("session.deleted", {"sessionID": sid, "info": {"id": sid, "title": "", "directory": request.query.get("directory") or "", "time": {"created": 0, "updated": now_ms()}}})
    return web.json_response(True)


async def fork(request: web.Request) -> web.Response:
    sid = request.match_info["sid"]
    directory = request.query.get("directory") or None
    result = await asyncio.to_thread(fork_session, sid, directory)
    stamp = now_ms()
    return web.json_response({"id": result.session_id, "title": "", "directory": directory or "", "parentID": None, "time": {"created": stamp, "updated": stamp}})


async def permissions(request: web.Request) -> web.Response:
    return web.json_response(bridge_of(request).pending("permission"))


async def questions(request: web.Request) -> web.Response:
    return web.json_response(bridge_of(request).pending("question"))


async def reply_permission(request: web.Request) -> web.Response:
    body = await request.json()
    response = (body or {}).get("response") if isinstance(body, dict) else None
    if response not in ("once", "always", "reject"):
        return json_error("response must be once, always or reject", 400)
    return web.json_response(bridge_of(request).reply(request.match_info["pid"], response))


async def reply_question(request: web.Request) -> web.Response:
    body = await request.json()
    answers = (body or {}).get("answers") if isinstance(body, dict) else None
    if not isinstance(answers, list):
        return json_error("answers required", 400)
    clean = [[str(x) for x in one] if isinstance(one, list) else [str(one)] for one in answers]
    return web.json_response(bridge_of(request).reply(request.match_info["qid"], clean))


async def reject_question(request: web.Request) -> web.Response:
    return web.json_response(bridge_of(request).reply(request.match_info["qid"], None))


async def screens(request: web.Request) -> web.Response:
    return web.json_response(list(bridge_of(request).screens.values()))


async def free_dialog(bridge: Bridge, sid: str, live: dict, pane: str) -> dict | None:
    """Sets the half-typed prompt aside and returns the dialog once the keyboard is on it."""
    await asyncio.to_thread(tmux, "send-keys", "-t", pane, "C-s")
    for _ in range(SCREEN_FREE_TRIES):
        await asyncio.sleep(SCREEN_STEP_SECONDS)
        now = await bridge.sync_screen(sid, live, patient=False)
        if now is not None and not now.get("held") and any(option["current"] for option in now["options"]):
            return now
    return None


async def press_screen(request: web.Request) -> web.Response:
    bridge = bridge_of(request)
    sid = request.match_info["sid"]
    body = await request.json()
    body = body if isinstance(body, dict) else {}
    key = str(body.get("key") or "")
    said = body.get("text") if isinstance(body.get("text"), str) else None
    live = bridge.live_sessions().get(sid)
    starting = bridge.starting.get(sid) if live is None else None
    if live is None and starting is None:
        return json_error("that session is no longer open on the desktop", 409)
    current = await (bridge.sync_screen(sid, live, patient=False) if starting is None else bridge.sync_starting(sid, starting))
    if current is None:
        return json_error("nothing is waiting for an answer there any more", 409)
    if current["id"] != body.get("id"):
        return json_error("the prompt changed on the desktop; here is the new one", 409)
    if key.isdigit():
        if not any(option["key"] == key for option in current["options"]):
            return json_error("that option is gone", 409)
    elif key not in SCREEN_KEYS:
        return json_error("unknown key", 400)
    try:
        pane = starting or await asyncio.to_thread(pane_of, int(live["pid"]))
        if pane is None:
            return json_error("that session runs outside tmux; answer it there", 409)
        if current.get("held") and live is not None:
            # Until the half-typed prompt is set aside, every key would be typed into it instead of reaching the dialog.
            current = await free_dialog(bridge, sid, live, pane)
            if current is None:
                return json_error("the desktop prompt holds a draft that ctrl+s could not set aside; clear it there", 409)
        steps = screen_keys(current, key, said)
        if steps is None:
            return json_error("the desktop's cursor is not on that question's choices; answer it there", 409)
        await asyncio.to_thread(press_into, pane, steps)
    except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as err:
        return json_error(f"could not reach the desktop terminal: {str(err)[:120]}", 503)
    await asyncio.sleep(0.7)
    now = bridge.live_sessions().get(sid)
    still = bridge.starting.get(sid) if now is None else None
    after = await (bridge.sync_starting(sid, still) if still is not None else bridge.sync_screen(sid, now, patient=False))
    return web.json_response({"screen": after})


async def events(request: web.Request) -> web.StreamResponse:
    bridge = bridge_of(request)
    response = web.StreamResponse(headers={"Content-Type": "text/event-stream", "Cache-Control": "no-store", "X-Accel-Buffering": "no"})
    await response.prepare(request)
    queue = bridge.bus.subscribe()
    try:
        await response.write(("data: " + json.dumps({"type": "server.connected", "properties": {}}) + "\n\n").encode("utf-8"))
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), 15)
            except asyncio.TimeoutError:
                await response.write(b": keepalive\n\n")
                continue
            await response.write(("data: " + json.dumps(event) + "\n\n").encode("utf-8"))
    except (ConnectionResetError, asyncio.QueueShutDown, RuntimeError):
        pass
    finally:
        bridge.bus.unsubscribe(queue)
    return response


def tmux(*args: str, stdin: str | None = None) -> str:
    done = subprocess.run([TMUX, "-S", str(TMUX_SOCKET), *args], input=stdin, capture_output=True, text=True, timeout=5)
    if done.returncode != 0:
        raise RuntimeError(done.stderr.strip() or f"tmux {args[0]} failed")
    return done.stdout


def parent_of(pid: int) -> int:
    try:
        return int(procfs.stat(f"/proc/{pid}")[1][1])
    except (OSError, ValueError, IndexError):
        return 0


def tmux_panes() -> dict[int, str]:
    panes: dict[int, str] = {}
    for line in tmux("list-panes", "-a", "-F", "#{pane_id} #{pane_pid}").splitlines():
        pane, _, owner = line.partition(" ")
        if owner.isdigit():
            panes[int(owner)] = pane
    return panes


def pane_of(pid: int) -> str | None:
    return pane_among(tmux_panes(), pid)


def pane_among(panes: dict[int, str], pid: int) -> str | None:
    for _ in range(32):
        if pid in panes:
            return panes[pid]
        pid = parent_of(pid)
        if pid <= 1:
            return None
    return None


def session_cwd(sid: str) -> str | None:
    path = next(TRANSCRIPTS.glob(f"*/{sid}.jsonl"), None)
    if path is None:
        return None
    try:
        with path.open(encoding="utf-8") as lines:
            for line in lines:
                try:
                    cwd = json.loads(line).get("cwd")
                except (ValueError, AttributeError):
                    continue
                if cwd and Path(cwd).is_dir():
                    return cwd
    except OSError:
        return None
    return str(HOME)


def desk_command(sid: str, program: str, model: str | None, choice: dict, fresh: bool) -> list[str]:
    command = [program, "--session-id" if fresh else "--resume", sid, "--permission-mode", DESK_MODES.get(choice["mode"], choice["mode"])]
    if model:
        command += ["--model", model]
    if choice["effort"]:
        command += ["--effort", choice["effort"]]
    return command


def desk_session() -> str | None:
    for listing, fmt in (("list-clients", "#{client_activity} #{session_name}"), ("list-sessions", "#{session_activity} #{session_name}")):
        try:
            out = tmux(listing, "-F", fmt)
        except RuntimeError:
            return None
        rows = [line.split(" ", 1) for line in out.splitlines() if " " in line]
        if rows:
            return max(rows, key=lambda row: int(row[0]) if row[0].isdigit() else 0)[1]
    return None


def open_window(directory: str, command: list[str]) -> tuple[str, str]:
    session = desk_session()
    if session is not None:
        out = tmux("new-window", "-d", "-t", f"{session}:", "-c", directory, "-P", "-F", DESK_WINDOW, *command)
    else:
        started = subprocess.run(
            ["systemd-run", "--user", "--scope", "--quiet", "--collect", "--slice=app.slice",
             TMUX, "-S", str(TMUX_SOCKET), "new-session", "-d", "-s", DESK_FALLBACK_SESSION, "-c", directory, "-P", "-F", DESK_WINDOW, *command],
            capture_output=True, text=True, timeout=10,
        )
        if started.returncode != 0:
            raise RuntimeError(started.stderr.strip() or "tmux new-session failed")
        out = started.stdout
    place, _, pane = out.strip().splitlines()[-1].partition(" ")
    return place, pane


def desk_ready(pane: str) -> bool:
    lines = pane_lines(pane)
    rules = [at for at, line in enumerate(lines) if SCREEN_RULE.match(line)]
    return len(rules) >= 2 and lines[rules[-2] + 1].lstrip().startswith("❯")


def moved_to(pane: str, pid: int | None, lives: dict[str, dict], known: set[str]) -> str | None:
    """The id a session goes on under once Claude Code copied it: the same process, or the same pane before a pid was seen."""
    for sid, live in lives.items():
        if sid not in known and (live.get("pid") == pid if pid is not None else str(live.get("tmux") or "").endswith("." + pane)):
            return sid
    return None


def started_at(pid: int) -> str | None:
    try:
        return procfs.stat(f"/proc/{pid}")[1][19]
    except (OSError, ValueError, IndexError):
        return None


def end_process(pid: int, started: str | None) -> None:
    now = started_at(pid)
    if now is None:
        return
    if started is not None and str(started) != now:
        raise RuntimeError(f"process {pid} is no longer that session")
    os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + CLOSE_SECONDS
    while time.monotonic() < deadline:
        time.sleep(0.2)
        if started_at(pid) != now:
            return
    os.kill(pid, signal.SIGKILL)


def dim_after(codes: str, dim: bool) -> bool:
    params = codes.split(";") if codes else ["0"]
    at = 0
    while at < len(params):
        code = params[at]
        if code in ("38", "48", "58"):
            at += 3 if params[at + 1:at + 2] == ["5"] else 5
            continue
        if code in ("", "0", "22"):
            dim = False
        elif code == "2":
            dim = True
        at += 1
    return dim


def lit_text(line: str) -> str:
    line = SCREEN_LINK.sub("", line)
    kept, dim, at = [], False, 0
    for match in SCREEN_SGR.finditer(line):
        if not dim:
            kept.append(line[at:match.start()])
        dim = dim_after(match.group(1), dim)
        at = match.end()
    if not dim:
        kept.append(line[at:])
    return "".join(kept)


def draft_of(screen: list[str]) -> str:
    plain = [SCREEN_SGR.sub("", SCREEN_LINK.sub("", line)) for line in screen]
    rules = [at for at, line in enumerate(plain) if SCREEN_RULE.match(line)]
    if len(rules) < 2:
        return ""
    box = " ".join(lit_text(line).strip().removeprefix("❯").strip() for line in screen[rules[-2] + 1:rules[-1]])
    return " ".join(box.split())


def desk_draft(pane: str) -> str:
    return draft_of(tmux("capture-pane", "-p", "-e", "-J", "-t", pane).splitlines())


def set_draft_aside(pane: str) -> None:
    if not desk_draft(pane):
        return
    tmux("send-keys", "-t", pane, "C-s")
    for _ in range(10):
        time.sleep(0.2)
        if not desk_draft(pane):
            return
    raise RuntimeError("the desktop prompt holds a draft that ctrl+s could not set aside; send from there")


def type_into(pane: str, text: str) -> None:
    set_draft_aside(pane)
    tmux("load-buffer", "-b", "phone-bridge", "-", stdin=text)
    tmux("paste-buffer", "-p", "-d", "-b", "phone-bridge", "-t", pane)
    time.sleep(0.2)
    tmux("send-keys", "-t", pane, "Enter")


def name_on_desk(pane: str, title: str) -> None:
    """A copy is called "<name> (Branch)"; to the person it is the same conversation, so it gets its name back."""
    try:
        type_into(pane, f"/rename {' '.join(title.split())[:200]}")
        for _ in range(10):
            time.sleep(0.2)
            if not desk_draft(pane):
                return
    except (RuntimeError, OSError, subprocess.SubprocessError):
        return


def last_prompt(sid: str) -> str | None:
    path = next(TRANSCRIPTS.glob(f"*/{sid}.jsonl"), None)
    if path is None:
        return None
    for entry in reversed(transcript_entries(sid, path, 4)):
        if entry["info"]["role"] == "user":
            return "\n".join(part.get("text", "") for part in entry["parts"])
    return None


def holds(pane: str, said: str) -> bool:
    screen = tmux("capture-pane", "-p", "-J", "-t", pane).splitlines()
    rules = [at for at, line in enumerate(screen) if SCREEN_RULE.match(line)]
    if len(rules) < 2:
        return False
    box = " ".join(line.strip().removeprefix("❯").strip() for line in screen[rules[-2] + 1:rules[-1]])
    head = " ".join(said.split())[:30]
    return bool(head) and " ".join(box.split()).startswith(head)


def stop_pane(pane: str, said: str | None) -> None:
    tmux("send-keys", "-t", pane, "Escape")
    if not said:
        return
    for _ in range(6):
        time.sleep(0.25)
        if holds(pane, said):
            tmux("send-keys", "-t", pane, "C-c")
            return


def pane_lines(pane: str) -> list[str]:
    return tmux("capture-pane", "-p", "-J", "-t", pane).splitlines()


def pane_alive(pane: str) -> bool:
    try:
        return tmux("display-message", "-p", "-t", pane, "#{pane_dead}").strip() == "0"
    except RuntimeError:
        return False


def desk_mode(lines: list[str]) -> str | None:
    for line in reversed(lines[-8:]):
        for words, mode in SCREEN_MODES:
            if words in line:
                return mode
    return None


def desk_background(lines: list[str]) -> list[str] | None:
    for line in reversed(lines[-8:]):
        if any(words in line for words, _ in SCREEN_MODES):
            return [piece for piece in SCREEN_PIECES.split(line.strip()) if SCREEN_BACKGROUND.match(piece)]
    return None


def desk_backgrounds(live: dict[str, dict]) -> dict[str, list[str] | None]:
    try:
        panes = tmux_panes()
    except (RuntimeError, OSError, subprocess.SubprocessError):
        return {}
    found: dict[str, list[str] | None] = {}
    for sid, info in live.items():
        try:
            pane = pane_among(panes, int(info["pid"]))
            found[sid] = desk_background(pane_lines(pane)) if pane else []
        except (RuntimeError, OSError, subprocess.SubprocessError, ValueError):
            found[sid] = None
    return found


def desk_view(lines: list[str]) -> dict:
    edges = [at for at, line in enumerate(lines) if SCREEN_EDGE.match(line)]
    below = lines[edges[-1] + 1:] if edges else []
    seen = next((found.group(1) for line in below if (found := SCREEN_MODEL.search(line))), None)
    near = lines[max(edges[-2] - 1, 0):edges[-2] + 1] if len(edges) >= 2 else []
    effort = next((found.group(1) for line in near if (found := SCREEN_EFFORT.search(line))), None)
    model = seen if seen is None or seen.startswith(("deepseek", "cc-")) else seen.lower()
    return {"mode": desk_mode(lines), "effort": effort, "model": model}


def picker_open(lines: list[str]) -> bool:
    return any(SCREEN_PICKER in line for line in lines[-40:])


def picker_options(lines: list[str]) -> list[tuple[bool, str]]:
    start = max((at for at, line in enumerate(lines) if SCREEN_PICKER in line), default=0)
    options = []
    for line in lines[start:]:
        found = SCREEN_OPTION.match(line)
        if found:
            options.append((line.lstrip().startswith("❯"), found.group(3).split("  ")[0].replace("✔", "").strip()))
    return options


def picker_means(provider: str, model: str, label: str) -> bool:
    if model == "default":
        return label.startswith("Default")
    if provider == "claude":
        return label.lower().startswith(model)
    return label == model


def picked_effort(lines: list[str]) -> tuple[str, bool] | None:
    for line in reversed(lines):
        found = SCREEN_PICKED_EFFORT.search(line)
        if found:
            return found.group(1).lower(), bool(found.group(2))
    return None


def settle(pane: str, ready, tries: int = 12) -> list[str] | None:
    for _ in range(tries):
        time.sleep(0.2)
        lines = pane_lines(pane)
        if ready(lines):
            return lines
    return None


def cycle_mode(pane: str, mode: str) -> None:
    for _ in range(len(MODES) + 1):
        now = desk_mode(pane_lines(pane))
        if now is None:
            raise RuntimeError("the terminal shows no mode line; is a dialog open there?")
        if now == mode:
            return
        tmux("send-keys", "-t", pane, "BTab")
        time.sleep(0.4)
    raise RuntimeError(f"the terminal did not reach {mode} mode")


def walk_effort(pane: str, effort: str | None) -> None:
    heading = "Left"
    for _ in range(len(EFFORTS) * 2 + 2):
        found = picked_effort(pane_lines(pane))
        if found is None:
            raise RuntimeError("that model has no effort setting")
        level, default = found
        if (default if effort is None else level == effort):
            return
        if effort is not None:
            if level not in EFFORTS:
                raise RuntimeError(f"the terminal shows an unknown effort {level}")
            heading = "Right" if EFFORTS.index(effort) > EFFORTS.index(level) else "Left"
        tmux("send-keys", "-t", pane, heading)
        time.sleep(0.25)
        after = picked_effort(pane_lines(pane))
        if after is not None and after[0] == level:
            if effort is not None or heading == "Right":
                raise RuntimeError(f"that model does not offer {effort or 'a default'} effort")
            heading = "Right"
    raise RuntimeError("the terminal did not reach that effort")


def pick_on_desk(pane: str, provider: str, model: str | None, effort: str | None, effort_given: bool) -> None:
    if desk_mode(pane_lines(pane)) is None:
        raise RuntimeError("the terminal has a dialog open; answer it first")
    tmux("send-keys", "-t", pane, "M-p")
    lines = settle(pane, picker_open)
    if lines is None:
        raise RuntimeError("the model picker did not open in that terminal")
    try:
        if model is not None:
            options = picker_options(lines)
            target = next((at for at, (_, label) in enumerate(options) if picker_means(provider, model, label)), None)
            cursor = next((at for at, (on, _) in enumerate(options) if on), None)
            if target is None or cursor is None:
                raise RuntimeError(f"that terminal does not offer {model}")
            for _ in range(abs(target - cursor)):
                tmux("send-keys", "-t", pane, "Down" if target > cursor else "Up")
                time.sleep(0.1)
            landed = settle(pane, lambda now: any(on and picker_means(provider, model, label) for on, label in picker_options(now)), 6)
            if landed is None:
                raise RuntimeError(f"could not reach {model} in the model picker")
        if effort_given:
            walk_effort(pane, effort)
        tmux("send-keys", "-t", pane, "s")
    except Exception:
        if picker_open(pane_lines(pane)):
            tmux("send-keys", "-t", pane, "Escape")
        raise
    if settle(pane, lambda now: not picker_open(now)) is None:
        raise RuntimeError("the model picker did not close")


def tune_desk(pane: str, provider: str, changes: dict) -> None:
    if "mode" in changes:
        cycle_mode(pane, changes["mode"])
    if "model" in changes or "effort" in changes:
        pick_on_desk(pane, provider, changes.get("model"), changes.get("effort"), "effort" in changes)


def press_into(pane: str, steps: list[tuple[str, str]]) -> None:
    for n, (kind, value) in enumerate(steps):
        if n:
            time.sleep(SCREEN_STEP_SECONDS)
        if kind == "text":
            tmux("send-keys", "-t", pane, "-l", "--", value)
        elif kind == "repeat":
            tmux("send-keys", "-t", pane, "-N", str(SCREEN_REPEATS), value)
        else:
            tmux("send-keys", "-t", pane, value)


def indent_of(line: str) -> int:
    return len(line) - len(line.lstrip())


def cursor_menu(lines: list[str]) -> dict | None:
    for at in range(len(lines) - 1, -1, -1):
        found = SCREEN_CURSOR.match(lines[at])
        if found is None:
            continue
        column = found.start(2)

        def inside(k: int, column: int = column, at: int = at) -> bool:
            return k == at or (bool(lines[k].strip()) and indent_of(lines[k]) >= column)

        top = at
        while top > 0 and inside(top - 1):
            top -= 1
        end = at + 1
        while end < len(lines) and inside(end):
            end += 1
        after = next((line for line in lines[end:end + 4] if line.strip()), "")
        if not SCREEN_MENU_END.search(after) or (top != at and indent_of(lines[top]) != column):
            continue
        options: list[dict] = []
        for k in range(top, end):
            line = lines[k]
            if k != at and indent_of(line) > column:
                options[-1]["detail"] = " ".join(filter(None, [options[-1]["detail"], line.strip()]))
                continue
            options.append({
                "key": str(len(options) + 1),
                "label": found.group(2) if k == at else line.strip(),
                "detail": "",
                "text": False,
                "value": "",
                "current": k == at,
                "checked": None,
                "picked": False,
                "aside": False,
            })
        if len(options) < 2:
            continue
        start = max((k + 1 for k in range(top) if SCREEN_RULE.match(lines[k]) or SCREEN_DASH.match(lines[k])), default=0)
        region = [SCREEN_BORDER.sub("", line) for line in lines[start:top]][-60:]
        prose = re.sub(r"\n{3,}", "\n\n", textwrap.dedent("\n".join(region)).strip())
        title, context = screen_title(prose)
        return {
            "body": prose,
            "question": prose,
            "title": title,
            "context": context,
            "options": options,
            "tabs": False,
            "steps": [],
            "review": False,
            "multiple": False,
            "below": False,
            "arrows": True,
        }
    return None


def parse_screen(screen: str, held: bool = False) -> dict | None:
    lines = [line.rstrip() for line in screen.splitlines()]
    hits = [(i, match) for i, line in enumerate(lines) if (match := SCREEN_OPTION.match(line))]
    first = next((k for k in range(len(hits) - 1, -1, -1) if hits[k][1].group(2) == "1"), None)
    if first is None:
        return cursor_menu(lines)
    chosen = [hits[first]]
    for hit in hits[first + 1:]:
        if int(hit[1].group(2)) != int(chosen[-1][1].group(2)) + 1:
            break
        chosen.append(hit)
    if len(chosen) < 2:
        return None
    options = []
    below = False
    for n, (i, match) in enumerate(chosen):
        end = chosen[n + 1][0] if n + 1 < len(chosen) else len(lines)
        column = match.start(2)
        detail = []
        for line in lines[i + 1:end]:
            stripped = line.strip()
            submit = SCREEN_SUBMIT.match(line)
            if submit:
                below = below or submit.group(1) is not None
                continue
            if not stripped or SCREEN_RULE.match(line) or SCREEN_DASH.match(line):
                continue
            if SCREEN_FOOTER.search(line) or len(line) - len(line.lstrip()) <= column:
                break
            detail.append(stripped)
        raw = match.group(3)
        box = SCREEN_BOX.match(raw)
        label = box.group(2) if box else raw
        options.append({
            "key": match.group(2),
            "label": SCREEN_PICKED.sub("", label),
            "detail": " ".join(detail),
            "text": bool(SCREEN_TEXT.search(raw)),
            "value": "",
            "current": "❯" in lines[i][:column],
            "checked": (box.group(1) != " ") if box else None,
            "picked": bool(SCREEN_PICKED.search(label)),
            "aside": bool(SCREEN_ASIDE.match(raw)),
        })
    top = chosen[0][0]
    start = next((k + 1 for k in range(top - 1, -1, -1) if SCREEN_RULE.match(lines[k])), 0)
    region = [SCREEN_BORDER.sub("", line) for line in lines[start:top]]
    bar = next((line for line in region if SCREEN_TABS.match(line)), None)
    # A menu has the cursor on one of its rows; a numbered list without one, and without a tab bar, is something the
    # conversation said. A dialog held back by a half-typed prompt is the one menu that shows no cursor.
    if not held and not below and bar is None and not any(option["current"] for option in options):
        return cursor_menu(lines)
    last_dash = max((k for k, line in enumerate(region) if SCREEN_DASH.match(line)), default=-1)
    kept = [line for line in region if not SCREEN_DASH.match(line)]
    question = [line for line in region[last_dash + 1:] if line.strip() and not SCREEN_TABS.match(line)]
    body = textwrap.dedent("\n".join(kept[-60:])).strip()
    body = re.sub(r"\n{3,}", "\n\n", body)
    prose = ["" if SCREEN_DASH.match(line) else line for line in region[-60:] if not SCREEN_TABS.match(line)]
    title, context = screen_title(textwrap.dedent("\n".join(prose)).strip())
    review = title == SCREEN_REVIEW
    if bar is not None and not review:
        own_answer(options)
    return {
        "body": body,
        "question": textwrap.dedent("\n".join(question)).strip(),
        "title": title,
        "context": context,
        "options": options,
        "tabs": bar is not None,
        "steps": screen_steps(bar) if bar else [],
        "review": review,
        "multiple": any(option["checked"] is not None for option in options),
        "below": below,
    }


def squashed(text: str) -> str:
    return re.sub(r"[\W_]+", "", text)


def option_rows(lines: list[str]) -> list[tuple[int, int, str]]:
    """Each numbered row as (line, number, label), leaving out numbered lists inside a question or a description."""
    hits = [(n, match) for n, line in enumerate(lines) if (match := SCREEN_OPTION.match(line))]
    if not hits:
        return []
    column = next((m.start(2) for n, m in hits if "❯" in lines[n][: m.start(2)]), min(m.start(2) for _, m in hits))
    rows: list[tuple[int, int, str]] = []
    for n, match in hits:
        number = int(match.group(2))
        if match.start(2) != column:
            continue
        rows = [*rows, (n, number, match.group(3))] if rows and number == rows[-1][1] + 1 else [(n, number, match.group(3))]
    return rows


def question_done(bar: str | None, headers: list[str]) -> list[bool] | None:
    if bar is None:
        return None
    at = match.end() if (match := SCREEN_ASK.match(bar)) else 0
    done = []
    for header in headers:
        found = bar.find(header, at)
        if found < 0:
            return None
        at = found + len(header)
        done.append(re.match(r'"? ✔', bar[at:]) is not None)
    return done


def question_shown(questions: list[dict], rows: list[tuple[int, int, str]], prose: str, cut: set[str], previous: dict | None) -> int | None:
    """Which question the rows on screen belong to. A short window hides rows and words, and says so with "↑ 2 more"."""
    said = squashed(prose)
    fits = []
    for n, question in enumerate(questions):
        labels = [str(o.get("label", "")) for o in question["options"]]
        numbers = [number for _, number, _ in rows]
        if numbers[-1] > len(labels) + 1 or (numbers[0] != 1 and "↑" not in cut) or (numbers[-1] <= len(labels) and "↓" not in cut):
            continue
        if any((SCREEN_BOX.match(raw) is not None) != bool(question.get("multiSelect")) for _, _, raw in rows):
            continue
        shown = [(labels[number - 1], raw) for _, number, raw in rows if number <= len(labels)]
        if not all(squashed(label).startswith(squashed(SCREEN_PICKED.sub("", SCREEN_BOX.sub(r"\2", raw)))) for label, raw in shown):
            continue
        worded = bool(said) and squashed(str(question["question"])).endswith(said)
        held = previous is not None and previous.get("title") == question["question"]
        if shown or worded or held:
            fits.append((worded, held, -n))
    return -max(fits)[2] if fits else None


def read_question(lines: list[str], questions: list[dict], previous: dict | None) -> dict | None:
    """The question dialog Claude Code draws since 2.1.348. What was asked comes from the call itself; the pane only
    says which question shows and what is picked, so wrapping, cropping or a new look cannot garble the card."""
    # A named session draws a rule under the dialog as well, so it lies between the two rules around its last row.
    last = max((n for n, line in enumerate(lines) if SCREEN_OPTION.match(line)), default=0)
    rules = [n for n, line in enumerate(lines) if SCREEN_RULE.match(line)]
    region = lines[max((n + 1 for n in rules if n < last), default=0) : min((n for n in rules if n > last), default=len(lines))]
    rows = option_rows(region)
    if not rows or not questions or any(SCREEN_TABS.match(line) for line in region):
        return None
    top = rows[0][0]
    above = [line for line in region[:top] if line.strip() and not SCREEN_MORE.match(line)]
    # The tab bar wraps in a narrow window and its first lines scroll away in a short one, so it ends at "Submit", wherever it starts.
    ends = next((n + 1 for n, line in enumerate(above) if line.endswith("Submit") and not line.lstrip().startswith("│")), 0)
    ends = ends or int(bool(above) and SCREEN_ASK.match(above[0]) is not None)
    bar = " ".join([above[0].rstrip(), *(line.strip() for line in above[1:ends])]) if ends and SCREEN_ASK.match(above[0]) else None
    words = above[ends:]
    prose = [line.strip().removeprefix("│").strip() for line in words if line.lstrip().startswith("│")] or [line.strip() for line in words[-1:]]
    cut = {match.group(1) for line in region if (match := SCREEN_MORE.match(line))}
    cursor = next((n for n, line in enumerate(region) if line.lstrip().startswith("❯")), None)
    below = cursor is not None and SCREEN_SUBMIT.match(region[cursor]) is not None
    headers = [str(q.get("header", "")) for q in questions]
    several = len(questions) > 1
    done = question_done(bar, headers) if several else [False]
    if done is None:
        kept = [step["done"] for step in (previous or {}).get("steps") or []]
        done = kept[: len(headers)] if len(kept) == len(headers) + 1 else [False] * len(headers)
    shared = {"body": textwrap.dedent("\n".join(region[:top])).strip(), "context": "", "below": below, "asked": True, "solo": not several}

    if [raw for _, _, raw in rows] == SCREEN_REVIEW_ROWS:
        answers: list[str] = []
        for line in words:
            if re.match(r"^ {2}\S.*?:\s{2,}\S", line) or not answers:
                answers.append(re.sub(r":\s{2,}", ": ", line.strip(), count=1))
            else:
                answers[-1] += " " + line.strip()
        options = [
            {"key": str(number), "label": raw, "detail": "", "text": False, "value": "", "current": n == cursor, "checked": None, "picked": False, "aside": False}
            for n, number, raw in rows
        ]
        steps = [{"label": h, "done": d} for h, d in zip(headers, done, strict=True)] + [{"label": "Submit", "done": False}]
        return {**shared, "question": SCREEN_REVIEW, "title": SCREEN_REVIEW, "context": "\n".join(answers), "options": options, "tabs": True, "steps": steps, "step": len(headers), "review": True, "multiple": False, "known": (previous or {}).get("known") or {}}

    index = question_shown(questions, rows, " ".join(prose), cut, previous)
    if index is None:
        return None
    asked = questions[index]
    multiple = bool(asked.get("multiSelect"))
    title = str(asked["question"])
    known = (previous or {}).get("known") or {}
    before = {o["key"]: o for o in known.get(title, [])}
    seen: dict[int, tuple[int, str]] = {}
    for k, (n, number, _) in enumerate(rows):
        column = len(region[n]) - len(region[n].lstrip(" ❯"))
        block = [region[n].lstrip(" ❯")]
        for line in region[n + 1 : rows[k + 1][0] if k + 1 < len(rows) else len(region)]:
            if not line.strip() or indent_of(line) <= column or SCREEN_SUBMIT.match(line) or SCREEN_MORE.match(line):
                break
            block.append(line.strip())
        seen[number] = (n, " ".join(block))
    options = []
    for number, given in enumerate([*asked["options"], None], start=1):
        key = str(number)
        option = {"key": key, "label": OWN_ROW, "detail": "", "text": given is None, "value": "", "current": False, "checked": False if multiple else None, "picked": False, "aside": False}
        if given is not None:
            option |= {"label": str(given.get("label", "")), "detail": str(given.get("description") or "")}
        if number not in seen:
            options.append(option if key not in before else before[key] | {"current": False})
            continue
        at, text = seen[number]
        raw = re.sub(r"^\d\.\s+", "", text)
        box = SCREEN_BOX.match(raw)
        shown = box.group(2) if box else raw
        if given is None:
            option["picked"] = not multiple and SCREEN_PICKED.search(shown) is not None
            own = SCREEN_PICKED.sub("", shown) if option["picked"] else shown
            option |= {"label": own, "value": "" if SCREEN_OWN.match(own) else own}
        else:
            option["picked"] = "".join(shown.split()).removeprefix("".join(option["label"].split())).startswith("✔")
        if box:
            option["checked"] = box.group(1) != " "
        options.append(option | {"current": at == cursor})
    steps = []
    if several or multiple:
        done[index if several else 0] = any(o["checked"] or o["picked"] or o["value"] for o in options)
        steps = [{"label": h, "done": d} for h, d in zip(headers, done, strict=True)] + [{"label": "Submit", "done": False}]
    return {**shared, "question": title, "title": title, "options": options, "tabs": bool(steps), "steps": steps, "step": index if steps else -1, "review": False, "multiple": multiple, "known": {**known, title: options}}


def asked_questions(pending: list[dict]) -> list[dict]:
    given = next((tool["input"].get("questions") for tool in pending if tool["name"] == "AskUserQuestion"), None)
    found = [q for q in given if isinstance(q, dict) and q.get("question")] if isinstance(given, list) else []
    return [{**q, "options": [o for o in q.get("options") or [] if isinstance(o, dict)]} for q in found]


def own_answer(options: list[dict]) -> None:
    listed = [option for option in options if not option["aside"]]
    if not listed or listed[-1]["detail"]:
        return
    last = listed[-1]
    last["text"] = True
    if not SCREEN_TEXT.search(last["label"]):
        last["value"] = last["label"]


def cursor_row(screen: dict, listed: list[dict]) -> int | None:
    found = next((n for n, option in enumerate(listed) if option.get("current")), None)
    if found is not None:
        return found
    rows = len(listed) + (1 if screen.get("multiple") else 0)
    if screen.get("below"):
        return len(listed)
    asides = [option for option in screen.get("options") or [] if option.get("aside")]
    return next((rows + n for n, option in enumerate(asides) if option.get("current")), None)


def screen_keys(screen: dict, key: str, said: str | None) -> list[tuple[str, str]] | None:
    if key == "escape":
        return [("key", SCREEN_KEYS[key])]
    if screen.get("arrows"):
        if not key.isdigit():
            return [("key", SCREEN_KEYS[key])]
        listed = screen.get("options") or []
        at = next((n for n, option in enumerate(listed) if option.get("current")), None)
        target = next((n for n, option in enumerate(listed) if option["key"] == key), None)
        if at is None or target is None:
            return None
        return [("key", "Down" if target > at else "Up")] * abs(target - at) + [("key", "Enter")]
    words = " ".join((said or "").split())
    if not screen.get("tabs") and not screen.get("asked"):
        if not key.isdigit():
            return [("key", SCREEN_KEYS[key])]
        return [("key", key)] + ([("text", words), ("key", "Enter")] if words else [])
    options = screen.get("options") or []
    listed = [option for option in options if not option.get("aside")]
    multiple = bool(screen.get("multiple"))
    steps: list[tuple[str, str]] = []
    at = cursor_row(screen, listed)
    while at is not None and at > 0 and (at >= len(listed) or listed[at].get("text")):
        steps.append(("key", "Up"))
        at -= 1
    if key == "next" and screen.get("solo"):
        # A lone question has no tab to the right; its Submit line sits right under the choices.
        start = cursor_row(screen, listed)
        return None if start is None else [("key", "Down")] * (len(listed) - start) + [("key", "Enter")]
    if not key.isdigit():
        return steps + [("key", SCREEN_KEYS[key])]
    target = next((n for n, option in enumerate(listed) if option["key"] == key), None)
    option = listed[target] if target is not None else next((o for o in options if o["key"] == key), None)
    if said is None or option is None or not option.get("text"):
        return steps + [("key", key)]
    if target is not None and at is not None:
        steps += [("key", "Down" if target > at else "Up")] * abs(target - at)
    elif not multiple and not option.get("value"):
        steps.append(("key", key))
    else:
        return None
    if option.get("value") or screen.get("asked"):
        steps += [("key", "C-e"), ("repeat", "C-u")]
    if words:
        steps.append(("text", words))
    if multiple:
        # A short window scrolls the row away with the cursor, and the card could not show what was typed.
        steps += [] if screen.get("asked") else [("key", "Up")]
    elif words:
        steps.append(("key", "Enter"))
    return steps


def screen_title(prose: str) -> tuple[str, str]:
    if prose.startswith(SCREEN_REVIEW):
        return SCREEN_REVIEW, textwrap.dedent(prose[len(SCREEN_REVIEW):].strip("\n")).strip()
    paragraphs = [p for p in re.split(r"\n\s*\n", prose) if p.strip()]
    return (paragraphs[-1].strip(), "\n\n".join(paragraphs[:-1])) if paragraphs else ("", "")


def screen_steps(bar: str) -> list[dict]:
    inner = bar.strip().removeprefix("←").removesuffix("→").strip()
    found = (SCREEN_TAB.match(token.strip()) for token in re.split(r"\s{2,}", inner))
    return [{"label": match.group(2), "done": match.group(1) == "☒"} for match in found if match]


def screen_step(parsed: dict, pending: list[dict]) -> int:
    if not parsed["steps"]:
        return -1
    shown = " ".join(parsed["title"].split())
    if shown.startswith(SCREEN_REVIEW):
        return len(parsed["steps"]) - 1
    asked = next((tool["input"].get("questions") for tool in pending if tool["name"] == "AskUserQuestion"), None)
    texts = [" ".join(str(q.get("question", "")).split()) for q in asked or [] if isinstance(q, dict)]
    return texts.index(shown) if shown in texts else -1


def plan_text(data: dict) -> str | None:
    path = data.get("planFilePath")
    if isinstance(path, str):
        target = Path(path).expanduser()
        try:
            if target.suffix == ".md" and target.resolve().parent == PLANS.resolve():
                return target.read_text(encoding="utf-8")
        except OSError:
            pass
    plan = data.get("plan")
    return plan if isinstance(plan, str) else None


def pending_tools(sid: str) -> list[dict]:
    path = next(TRANSCRIPTS.glob(f"*/{sid}.jsonl"), None)
    if path is None:
        return []
    with path.open("rb") as handle:
        size = handle.seek(0, 2)
        handle.seek(max(0, size - SCREEN_TAIL_BYTES))
        data = handle.read()
    answered: set[str] = set()
    pending = []
    for raw in reversed(data.split(b"\n")):
        try:
            record = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(record, dict) or record.get("isSidechain") or record.get("type") not in ("user", "assistant"):
            continue
        content = (record.get("message") or {}).get("content")
        if record["type"] == "user" and not (isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content)):
            break
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_result":
                answered.add(block.get("tool_use_id"))
            elif block.get("type") == "tool_use" and block.get("id") not in answered:
                pending.append({"name": block.get("name"), "input": block.get("input") or {}})
    return pending


def held_at(lines: list[str]) -> int | None:
    """The line under a dialog that a half-typed prompt keeps the keyboard from. The prompt box has to follow it, since a transcript can quote the line."""
    at = next((n for n in range(len(lines) - 1, -1, -1) if SCREEN_HELD.match(lines[n])), None)
    if at is None:
        return None
    rule = next((n for n in range(at + 1, len(lines)) if SCREEN_RULE.match(lines[n])), None)
    return at if rule is not None and rule + 1 < len(lines) and lines[rule + 1].startswith("❯") else None


def read_screen(screen: str, pending: list[dict], previous: dict | None, held: bool = False) -> dict | None:
    lines = screen.splitlines()
    at = held_at(lines)
    if at is not None:
        parsed = read_screen("\n".join(lines[:at]), pending, previous, held=True)
        return parsed and parsed | {"held": True}
    questions = asked_questions(pending)
    asked = read_question([line.rstrip() for line in screen.splitlines()], questions, previous) if questions else None
    if asked is not None:
        return asked
    parsed = parse_screen(screen, held)
    # Only a question is open, yet no reader knows its look: raw keys beat a card with no way forward.
    if parsed is not None and questions and len(pending) == 1 and not parsed["tabs"] and not any(o["aside"] for o in parsed["options"]):
        return None
    return parsed


def screen_id(sid: str, parsed: dict, pending: list[dict]) -> str:
    # A dialog can show a moment before its call reaches the transcript; naming the call makes the fuller reading a new screen.
    seed = json.dumps([sid, [tool["name"] for tool in pending], parsed["body"], [(o["key"], o["label"], o["current"], o.get("checked"), o.get("picked")) for o in parsed["options"]], parsed.get("below"), parsed.get("held", False)], ensure_ascii=False)
    return "scr_" + sha1(seed.encode("utf-8")).hexdigest()[:16]


def raw_options(body: str) -> list[dict]:
    named: dict[str, str] = {}
    for hint in SCREEN_RAW_HINT.finditer(body):
        named.setdefault(hint[1].lower(), hint[2].lower())
    return [
        {"key": key, "label": f"{shown} · {named[shown]}" if shown in named else label, "detail": "", "text": False, "value": "", "current": False, "checked": None, "picked": False, "aside": False}
        for key, label, shown in SCREEN_RAW_KEYS
    ]


def screen_payload(sid: str, live: dict, previous: dict | None) -> dict | None:
    pane = pane_of(int(live["pid"]))
    if pane is None:
        return None
    screen = tmux("capture-pane", "-p", "-J", "-t", pane)
    pending = pending_tools(sid)
    parsed = read_screen(screen, pending, previous)
    if parsed is None:
        tail = [line.rstrip() for line in screen.splitlines() if line.strip()][-25:]
        body = textwrap.dedent("\n".join(tail)).strip()
        parsed = {"body": body, "question": "", "title": "", "context": "", "options": raw_options(body), "tabs": False, "steps": [], "raw": True}
    return screen_card(sid, live.get("waiting") or "an answer", parsed, pending, previous)


def starting_payload(sid: str, pane: str, previous: dict | None) -> dict | None:
    # Only a menu the parser reads becomes a card here: a window still drawing its first screen is not a question.
    parsed = parse_screen(tmux("capture-pane", "-p", "-J", "-t", pane))
    return None if parsed is None else screen_card(sid, "an answer before it starts", parsed, [], previous)


def carry_key(card: dict) -> str | None:
    """The key that lets a session go on under the account it is being resumed with, when that is what the card asks."""
    for heading, choice in SCREEN_CARRY:
        if heading.match(card["body"].lstrip()):
            return next((option["key"] for option in card["options"] if choice.match(option["label"])), None)
    return None


def carry_card(sid: str, pane: str) -> tuple[dict | None, str | None]:
    try:
        card = starting_payload(sid, pane, None)
    except (RuntimeError, OSError, subprocess.SubprocessError, ValueError):
        return None, None
    return card, carry_key(card) if card is not None else None


def screen_card(sid: str, waiting: str, parsed: dict, pending: list[dict], previous: dict | None) -> dict:
    ask_id = screen_id(sid, parsed, pending)
    if previous is not None and previous["id"] == ask_id:
        return previous
    plan = next((text for tool in pending if tool["name"] == "ExitPlanMode" and (text := plan_text(tool["input"]))), None)
    return {
        "id": ask_id,
        "sessionID": sid,
        "waiting": waiting,
        "body": parsed["question"] if plan else parsed["body"],
        "plan": plan,
        "title": parsed["title"],
        "context": "" if plan else parsed["context"],
        "options": parsed["options"],
        "tabs": parsed["tabs"],
        "steps": parsed["steps"],
        "step": parsed["step"] if "step" in parsed else screen_step(parsed, pending),
        "review": parsed.get("review", False),
        "multiple": parsed.get("multiple", False),
        "below": parsed.get("below", False),
        "arrows": parsed.get("arrows", False),
        "asked": parsed.get("asked", False),
        "solo": parsed.get("solo", False),
        "known": parsed.get("known", {}),
        "held": parsed.get("held", False),
        "raw": parsed.get("raw", False),
    }


def find_rows(query: str) -> list[tuple[str, str]]:
    now = time.time()
    if now - finder_state["indexed"] > FIND_REINDEX_SECONDS:
        subprocess.run([FINDER, "index", "--quiet"], capture_output=True, timeout=180)
        finder_state["indexed"] = now
    done = subprocess.run([FINDER, "query", *query.split()], capture_output=True, text=True, timeout=60)
    rows = []
    for line in done.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) >= 5:
            rows.append((parts[0], parts[4]))
    return rows


def hot_transcripts(now: float) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for path in TRANSCRIPTS.glob("*/*.jsonl"):
        try:
            if now - path.stat().st_mtime < HOT_SECONDS:
                found[path.stem] = path
        except OSError:
            continue
    return found


def live_status(live: dict, spent: bool = False) -> dict:
    status = live.get("status")
    state: dict = {"type": "busy", "message": status} if status in ("busy", "waiting") else {"type": "idle"}
    return state | {"limited": True} if spent and status != "busy" else state


def rescan_due(now: float, scanned: float, live: dict[str, dict], paths: dict[str, Path]) -> bool:
    if now - scanned > RESCAN_SECONDS:
        return True
    return now - scanned > RESCAN_SOON_SECONDS and any(sid not in paths for sid in live)


def changed_transcripts(paths: dict[str, Path], seen: dict[str, tuple[float, int]], skip, announce_new: bool) -> list[tuple[str, int]]:
    # A transcript first seen after the opening pass is new or newly busy, and is
    # announced: a session can stop at a desktop prompt seconds after it starts
    # and never write again, so its first sight may be the only change there is.
    changed = []
    for sid, path in paths.items():
        try:
            stat = path.stat()
        except OSError:
            continue
        key = (stat.st_mtime, stat.st_size)
        before = seen.get(sid)
        seen[sid] = key
        if before == key or sid in skip or (before is None and not announce_new):
            continue
        changed.append((sid, int(stat.st_mtime * 1000)))
    return changed


async def watch_outside(bridge) -> None:
    paths: dict[str, Path] = {}
    seen: dict[str, tuple[float, int]] = {}
    statuses: dict[str, str] = {}
    scanned = 0.0
    looked = 0.0
    seeded = False
    while True:
        try:
            now = time.time()
            live = bridge.live_sessions()
            if rescan_due(now, scanned, live, paths):
                paths = await asyncio.to_thread(hot_transcripts, now)
                scanned = now
            if now - looked > BACKGROUND_SECONDS:
                await bridge.sync_background(live)
                looked = now
            await bridge.tend_turns(live)
            bridge.spent = await asyncio.to_thread(out_of_tokens, live, now)
            for sid, info in live.items():
                state = live_status(info, sid in bridge.spent)
                # The refusal's id is in the mark because a second refusal can come and go between two looks, and the
                # phone, which was told "busy" when it sent the prompt, has to hear that the session stopped again.
                mark = f"{state['type']}:{state.get('message') or ''}{bridge.spent.get(sid, '') if 'limited' in state else ''}"
                if statuses.get(sid) != mark:
                    statuses[sid] = mark
                    bridge.bus.emit("session.status", {"sessionID": sid, "status": state})
                if info.get("status") == "waiting" or sid in bridge.screens:
                    await bridge.sync_screen(sid, info)
            for sid in [s for s in statuses if s not in live]:
                if statuses.pop(sid) != "idle:":
                    bridge.bus.emit("session.status", {"sessionID": sid, "status": {"type": "idle"}})
            for sid in [s for s in bridge.screens if s not in live and s not in bridge.starting]:
                await bridge.sync_screen(sid, None)
            for sid, updated in changed_transcripts(paths, seen, bridge.runs.keys(), announce_new=seeded):
                bridge.bus.emit("transcript.changed", {"sessionID": sid, "updated": updated})
            seeded = True
        except Exception as err:
            print(f"claude-bridge: watcher: {err}", flush=True)
        await asyncio.sleep(WATCH_SECONDS)


async def start_watcher(app: web.Application) -> None:
    app["watcher"] = asyncio.create_task(watch_outside(app[BRIDGE]))


async def stop_watcher(app: web.Application) -> None:
    app["watcher"].cancel()


async def close_streams(app: web.Application) -> None:
    bridge = app[BRIDGE]
    if isinstance(bridge, Bridge):
        bridge.bus.close()


def make_app() -> web.Application:
    app = web.Application(middlewares=[auth_middleware], client_max_size=32 * 1024 * 1024)
    app[PASSWORD] = load_password()
    app[BRIDGE] = Bridge()
    app[USAGE] = {"claude": UsageSource(claude_usage, credentials_stamp), "deepseek": UsageSource(deepseek_usage)}
    app.on_startup.append(start_watcher)
    app.on_shutdown.append(close_streams)
    app.on_cleanup.append(stop_watcher)
    if app[PASSWORD] is None:
        print("claude-bridge: no password file could be written; the server is unsecured", flush=True)
    app.router.add_get("/global/health", health)
    app.router.add_get("/provider", providers)
    app.router.add_get("/config", config)
    app.router.add_get("/usage", usage)
    app.router.add_get("/project", projects)
    app.router.add_get("/session", sessions)
    app.router.add_get("/find", find)
    app.router.add_get("/command", commands)
    app.router.add_get("/dir", dir_list)
    app.router.add_get("/file", file_get)
    app.router.add_get("/files", files_list)
    app.router.add_get("/files/search", files_search)
    app.router.add_get("/zoxide", zoxide_list)
    app.router.add_post("/upload", upload)
    app.router.add_post("/session", create_session)
    app.router.add_get("/session/status", session_status)
    app.router.add_get("/session/{sid}/message", messages)
    app.router.add_post("/session/{sid}/prompt_async", prompt)
    app.router.add_post("/session/{sid}/turn", begin_turn)
    app.router.add_post("/session/{sid}/rewind", rewind)
    app.router.add_post("/session/{sid}/abort", abort)
    app.router.add_post("/session/{sid}/close", close_session)
    app.router.add_get("/session/{sid}/settings", get_settings)
    app.router.add_post("/session/{sid}/settings", set_settings)
    app.router.add_patch("/session/{sid}", rename)
    app.router.add_delete("/session/{sid}", remove)
    app.router.add_post("/session/{sid}/fork", fork)
    app.router.add_post("/session/{sid}/permissions/{pid}", reply_permission)
    app.router.add_get("/permission", permissions)
    app.router.add_get("/question", questions)
    app.router.add_post("/question/{qid}/reply", reply_question)
    app.router.add_post("/question/{qid}/reject", reject_question)
    app.router.add_get("/screen", screens)
    app.router.add_post("/session/{sid}/screen", press_screen)
    app.router.add_get("/event", events)
    return app


if __name__ == "__main__":
    web.run_app(make_app(), host=HOST, port=PORT, print=lambda line: print(line, flush=True))
