#!/usr/bin/env python3
"""nocturne — nightly reflection engine.

Once a night (timer window 03:00–05:00), when the machine is otherwise
idle, this gathers the day's quiet signals — what was committed to the
NixOS config, what changed in the agent memory and handoffs, what the
operator asked their AI assistants, what user units failed — and asks
the local LLM to reflect on it. The result is two things:

  * a private journal note written under `journal_dir`, and
  * a handful of durable, non-obvious insights handed to each configured
    sink (the sink knows where the mentor keeps its own store).

This script is deliberately generic and public. Every path, model and
sink comes from the private config at `$XDG_STATE_HOME/nocturne/config.json`;
the repo carries no private names, paths or values. Without that config
the run is a no-op, so an unconfigured host stays silent.

Idle gate first: if the machine is busy (load, a game holding the GPU, or
the GPU lock held by someone else) the night is skipped. `Persistent` on
the timer plus the 3–5am randomized window make a skipped night self-heal
on the next quiet one.

Subcommands:
  run     (default) gate, gather, reflect, write journal, run sinks
  gather  print the context bundle to stdout (for testing; no LLM)
  idle    print the idle verdict and reason (for testing)

Env: NOCTURNE_SKIP_IDLE=1 bypasses the gate (manual runs).
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

STATE_HOME = Path(os.environ.get("XDG_STATE_HOME", str(Path.home() / ".local" / "state")))
CONFIG_PATH = Path(os.environ.get("NOCTURNE_CONFIG", str(STATE_HOME / "nocturne" / "config.json")))

# GPU utilisation above this counts as "the card is busy" — catches a running
# game or render even when it holds little VRAM. The lock's "unmanaged" check
# (>=1 GB foreign VRAM) stays the primary game signal; this is the backstop.
GPU_UTIL_BUSY = 20.0


def log(msg: str) -> None:
    print(f"nocturne: {msg}", file=sys.stderr)


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        log(f"no config at {CONFIG_PATH}; nothing to do")
        sys.exit(0)
    return json.loads(CONFIG_PATH.read_text())


def _run(cmd: list[str], timeout: int | None = None, check: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=check)


def gpu_lock_status() -> dict:
    """Parse `gpu-lock status --json`; {} if gpu-lock is unavailable."""
    try:
        r = _run(["gpu-lock", "status", "--json"], timeout=30)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return {}
    try:
        return json.loads(r.stdout.strip()) if r.stdout.strip() else {}
    except json.JSONDecodeError:
        return {}


def gpu_util() -> float | None:
    """GPU utilisation percent via nvidia-smi, or None if unavailable."""
    smi = shutil.which("nvidia-smi") or "/run/current-system/sw/bin/nvidia-smi"
    try:
        r = _run(
            [smi, "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
            timeout=30,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    try:
        return float(r.stdout.strip().splitlines()[0])
    except (ValueError, IndexError):
        return None


def load_avg() -> float:
    try:
        return float(Path("/proc/loadavg").read_text().split()[0])
    except (OSError, ValueError):
        return 0.0


def idle_verdict() -> tuple[bool, str]:
    """Return (idle, reason). Busy means skip tonight."""
    lock = gpu_lock_status()
    holder = lock.get("holder")
    unmanaged = lock.get("unmanaged")
    if holder:
        return False, f"gpu-lock held by {holder.get('name', '?')} (~{holder.get('expected_remaining', '?')}s)"
    if unmanaged:
        name = str(unmanaged.get("name", "")).lower()
        # Ollama keeps its runner (llama-server) resident briefly; that is the
        # very server nocturne talks to, not a competing workload.
        if "llama" not in name and "ollama" not in name:
            return False, f"unmanaged GPU process {unmanaged.get('name', '?')} holding VRAM"
    util = gpu_util()
    if util is not None and util > GPU_UTIL_BUSY:
        return False, f"GPU utilisation {util:.0f}% above {GPU_UTIL_BUSY:.0f}%"
    limit = max(2.0, (os.cpu_count() or 4) * 0.75)
    la = load_avg()
    if la > limit:
        return False, f"1-min load {la:.2f} above {limit:.1f}"
    return True, "quiet"


# ---------------------------------------------------------------- context


def _recent_files(directory: Path, lookback_hours: int) -> list[Path]:
    if not directory.is_dir():
        return []
    cutoff = time.time() - lookback_hours * 3600
    out = []
    for p in directory.rglob("*"):
        if p.is_file():
            try:
                if p.stat().st_mtime >= cutoff:
                    out.append(p)
            except OSError:
                continue
    return out


def _mandragora_commits(repo: str, lookback_hours: int) -> str:
    try:
        r = _run(
            ["git", "-C", repo, "log", f"--since={lookback_hours} hours ago",
             "--no-merges", "--pretty=format:%h %ad %s", "--date=short"],
            timeout=30,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return "(git unavailable)"
    return r.stdout.strip() or "(no commits in window)"


def _handoffs(directory: Path, lookback_hours: int) -> list[str]:
    lines = []
    for p in sorted(_recent_files(directory, lookback_hours), key=lambda q: q.name):
        body = p.read_text(errors="replace")[:400].replace("\n", " ").strip()
        lines.append(f"- {p.name}: {body}")
    return lines


def _memory_notes(directory: Path, lookback_hours: int) -> list[str]:
    return [f"- {p.name}" for p in sorted(_recent_files(directory, lookback_hours), key=lambda q: q.name)]


def _prompts(history_jsonl: Path, lookback_hours: int) -> list[str]:
    if not history_jsonl.is_file():
        return []
    cutoff_ms = int((time.time() - lookback_hours * 3600) * 1000)
    lines = []
    try:
        with history_jsonl.open(errors="replace") as fh:
            for raw in fh:
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    obj = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                ts = obj.get("timestamp")
                if isinstance(ts, (int, float)) and ts < cutoff_ms:
                    continue
                display = (obj.get("display") or "").strip().replace("\n", " ")
                if not display:
                    continue
                proj = obj.get("project", "")
                lines.append(f"- [{proj}] {display[:500]}")
    except OSError:
        return []
    # most recent last; keep the tail so we reflect on the newest activity
    return lines[-60:]


def _failed_units() -> list[str]:
    try:
        r = _run(["systemctl", "--user", "--failed", "--no-legend", "--no-pager"], timeout=30)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return []
    out = []
    for line in r.stdout.splitlines():
        line = line.strip()
        if line and not line.startswith("0 loaded"):
            out.append(line)
    return out


def gather_context(cfg: dict) -> str:
    ctx = cfg.get("context", {})
    lookback = int(ctx.get("lookback_hours", 48))
    repo = ctx.get("mandragora_repo", "")

    sections: list[str] = []

    commits = _mandragora_commits(repo, lookback) if repo else "(no repo configured)"
    sections.append(f"## NixOS config commits (last {lookback}h)\n{commits}")

    handoffs = _handoffs(Path(ctx["handoffs_dir"]), lookback) if ctx.get("handoffs_dir") else []
    sections.append("## Agent handoffs\n" + ("\n".join(handoffs) or "(none)"))

    memory = _memory_notes(Path(ctx["memory_dir"]), lookback) if ctx.get("memory_dir") else []
    sections.append("## Memory notes touched\n" + ("\n".join(memory) or "(none)"))

    prompts = _prompts(Path(ctx["history_jsonl"]), lookback) if ctx.get("history_jsonl") else []
    sections.append("## Prompts to AI assistants\n" + ("\n".join(prompts) or "(none)"))

    failed = _failed_units()
    sections.append("## Failed user units\n" + ("\n".join(failed) or "(none)"))

    text = "\n\n".join(sections)
    cap = int(ctx.get("context_max_chars", 24000))
    if len(text) > cap:
        text = text[:cap] + "\n\n[...truncated...]"
    return text


# ---------------------------------------------------------------- reflect

SYSTEM_PROMPT = (
    "You are the nightly reflection of a person's personal workstation. "
    "You have a day's worth of quiet signals: what was committed to their "
    "NixOS config, what changed in their agent memory and handoffs, what "
    "they asked their AI assistants, what failed. Reflect honestly and "
    "concretely. Be evidence-first: only say what the context supports, "
    "never invent facts. The person is an expert software engineer — do "
    "not explain technology to them. No fluff, no praise, no corporate tone."
)


def reflection_prompt(context: str) -> str:
    return (
        "Here is the last window of activity on this workstation:\n\n"
        f"{context}\n\n"
        "Produce a single JSON object, nothing else, exactly these keys:\n"
        '{"journal": "<3-6 paragraphs of plain prose: what happened and what it means>", '
        '"insights": [{"topic": "<short label>", "insight": "<one concrete non-obvious observation>", '
        '"evidence": "<what in the context supports it>"}]}\n'
        "Two to five insights. If nothing supports an insight, use an empty list. "
        "Write in the language the context is mostly in (English or Portuguese). "
        "Do not wrap the JSON in code fences."
    )


def ask_llm(cfg: dict, prompt: str) -> str:
    ollama = cfg.get("ollama", {})
    host = ollama.get("host", "http://127.0.0.1:11434")
    model = cfg["model"]

    parsed = urlparse(host)
    try:
        with socket.create_connection((parsed.hostname or "127.0.0.1", parsed.port or 11434), timeout=5):
            pass
    except OSError:
        log(f"ollama unreachable at {host} — skipping tonight")
        sys.exit(0)
    payload = {
        "model": model,
        "system": SYSTEM_PROMPT,
        "prompt": prompt,
        "stream": False,
        "keep_alive": ollama.get("keep_alive", "5m"),
        "think": False,
        "options": {
            "num_ctx": ollama.get("num_ctx", 16384),
            "temperature": ollama.get("temperature", 0.4),
        },
    }
    expect = str(ollama.get("expect_seconds", 1800))
    wait = str(ollama.get("wait_seconds", 3600))

    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
        fh.write(json.dumps(payload))
        payload_path = fh.name

    try:
        cmd = [
            "gpu-lock", "run", "--name", "nocturne", "--expect", expect, "--wait", wait, "--",
            "curl", "-sS", "--max-time", str(int(expect) + int(wait) + 300),
            f"{host}/api/generate",
            "-H", "Content-Type: application/json",
            "--data-binary", f"@{payload_path}",
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=int(expect) + int(wait) + 360)
    except subprocess.TimeoutExpired:
        log("LLM call timed out")
        return ""
    finally:
        try:
            os.unlink(payload_path)
        except OSError:
            pass

    if r.returncode == 75:
        log("gpu-lock busy after wait — skipping tonight")
        sys.exit(0)
    if r.returncode != 0:
        log(f"LLM call failed (rc={r.returncode}): {r.stderr.strip()[:500]}")
        return ""
    try:
        return json.loads(r.stdout)["response"]
    except (json.JSONDecodeError, KeyError):
        log(f"bad ollama response: {r.stdout[:500]}")
        return ""


def _extract_json(text: str) -> dict | None:
    """Pull the JSON object out of the model's reply.

    Thinking models can leak their reasoning into the answer, and some GGUF
    templates still emit ``<think>``/``</think>`` tags; the real JSON always
    comes *after* the closing tag and is the last ``{...}`` in the string.
    """
    if not text:
        return None
    for closer in ("</think>", "<think>", "</answer>", "<answer>"):
        idx = text.rfind(closer)
        if idx != -1:
            text = text[idx + len(closer) :]
            break
    text = text.replace("```json", "").replace("```", "")
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None


def write_journal(journal_dir: Path, text: str) -> Path | None:
    if not text.strip():
        return None
    journal_dir.mkdir(parents=True, exist_ok=True)
    day = datetime.now().strftime("%Y-%m-%d")
    dest = journal_dir / f"{day}.md"
    body = f"# {day}\n\n{text.strip()}\n"
    fd, tmp = tempfile.mkstemp(dir=journal_dir, prefix=".nocturne-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as fh:
            fh.write(body)
        os.replace(tmp, dest)
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        return None
    return dest


def run_sinks(sinks: list[str], insights: list[dict]) -> None:
    if not sinks:
        return
    payload = json.dumps(insights)
    for sink in sinks:
        try:
            r = subprocess.run(
                ["python3", sink], input=payload, capture_output=True, text=True, timeout=120
            )
            if r.returncode != 0:
                log(f"sink {sink} failed: {r.stderr.strip()[:300]}")
            elif r.stdout.strip():
                log(f"sink {sink}: {r.stdout.strip()[:200]}")
        except (OSError, subprocess.TimeoutExpired) as e:
            log(f"sink {sink} error: {e}")


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else "run"
    cfg = load_config()

    if mode == "idle":
        ok, reason = idle_verdict()
        print("idle" if ok else "busy", "-", reason)
        return

    if mode == "gather":
        print(gather_context(cfg))
        return

    if mode not in ("run",):
        print(__doc__, file=sys.stderr)
        sys.exit(2)

    if os.environ.get("NOCTURNE_SKIP_IDLE") != "1":
        ok, reason = idle_verdict()
        if not ok:
            log(f"skipping — {reason}")
            sys.exit(0)
        log(f"proceeding — {reason}")
    else:
        log("idle gate bypassed (NOCTURNE_SKIP_IDLE)")

    context = gather_context(cfg)
    if not context.strip():
        log("empty context; nothing to reflect on")
        sys.exit(0)

    response = ask_llm(cfg, reflection_prompt(context))
    if not response:
        log("no reflection produced; aborting")
        sys.exit(1)

    parsed = _extract_json(response)
    if parsed is None:
        # The model didn't return JSON; keep the raw text as a journal and
        # skip insights rather than fabricate structure.
        log("model returned non-JSON; writing raw text as journal, no insights")
        dest = write_journal(Path(cfg["journal_dir"]), response)
        log(f"journal written to {dest}" if dest else "journal write failed")
        sys.exit(0)

    journal = str(parsed.get("journal", "")).strip()
    insights = parsed.get("insights") or []
    if not isinstance(insights, list):
        insights = []

    dest = write_journal(Path(cfg["journal_dir"]), journal)
    log(f"journal written to {dest}" if dest else "no journal text")

    clean = []
    for it in insights:
        if isinstance(it, dict) and it.get("insight"):
            clean.append(
                {
                    "topic": str(it.get("topic", "") or "General").strip(),
                    "insight": str(it["insight"]).strip(),
                    "evidence": str(it.get("evidence", "") or "").strip(),
                }
            )
    log(f"{len(clean)} insights to deliver")
    run_sinks(cfg.get("sinks", []), clean)


if __name__ == "__main__":
    main()
