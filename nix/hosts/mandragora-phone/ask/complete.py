"""One prompt on stdin, one JSON answer on stdout, from the local model under the GPU lock.

Runs behind a socket (service-lockdown.nix) so that phone-bridge, which is sandboxed, can ask
for this and for nothing else: the ask screen's own service runs a shell and stays out of reach.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import urllib.request

from gpu_lock import GpuBusy, gpu_lock
from gpu_lock_ollama import evict_model, evict_others

OLLAMA = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
MODEL = os.environ.get("OLLAMA_MODEL", "")
TIMEOUT = 75
INPUT_MAX = 64 * 1024


def complete(system: str, prompt: str) -> str:
    payload = {
        "model": MODEL,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        "format": "json",
        "stream": False,
        "keep_alive": "2m",
        "think": False,
        "options": {"num_ctx": 8192, "temperature": 0, "num_predict": 600},
    }
    request = urllib.request.Request(f"{OLLAMA}/api/chat", data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    with gpu_lock.acquire("watch-complete", expected_seconds=60):
        asyncio.run(evict_others(OLLAMA, MODEL))
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                message = json.load(response).get("message") or {}
        finally:
            asyncio.run(evict_model(OLLAMA, MODEL))
    return str(message.get("content") or "").strip()


def answer(raw: bytes) -> dict:
    try:
        body = json.loads(raw)
        system, prompt = str(body.get("system") or ""), str(body.get("prompt") or "")
    except (ValueError, AttributeError):
        return {"status": 400, "error": "the request is not json"}
    if not prompt.strip() or len(raw) > INPUT_MAX:
        return {"status": 400, "error": "the prompt is empty or too long"}
    try:
        return {"status": 200, "text": complete(system, prompt)}
    except GpuBusy as busy:
        name = (busy.holder or {}).get("name", "another workload")
        left = busy.expected_remaining()
        return {"status": 409, "error": f"the desktop's GPU is busy with {name}" + (f", about {int(left)} s left" if left else "") + ", try again then"}
    except OSError as err:
        return {"status": 503, "error": f"the desktop's model did not answer: {err}"}


if __name__ == "__main__":
    json.dump(answer(sys.stdin.buffer.read(INPUT_MAX + 1)), sys.stdout)
