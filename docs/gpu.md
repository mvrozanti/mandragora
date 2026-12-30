# GPU.md — Whole-GPU Mutex Convention

The Mandragora system has a single RTX 5070 Ti (16 GB). GPU workloads on this machine are **whole-or-nothing**: each tenant assumes it owns the entire device. That premise is intentional — fractional sharing (CUDA MPS, MIG) buys concurrency we do not need with one user, and would just turn contention into OOM.

This file documents how multiple workloads coordinate that single GPU.

---

## Tenants

| Workload class | Examples | Lifecycle |
|---|---|---|
| `llm` | `ollama-cuda` (systemd service) | Long-lived background tenant. Always wants GPU when up. |
| `trading` | XGBoost-GPU walk-forwards, RL training in `~/Projects/orderbook-algotrading` | Bursty foreground; runs are 30 min–several hours. |
| `other` | Ad-hoc CUDA work, model conversions, profiling | Bursty foreground. |

---

## The tool: `gpu-lock`

`gpu-lock` is a Python wrapper around the `gpu_lock` library — a non-blocking `fcntl.flock` mutex on `/dev/shm/gpu-lock/gpu.lock` with a sidecar JSON file describing the current holder. The services (`phone-ask`, `stt-core` and others) coordinate on the same primitive directly via `import gpu_lock`; the CLI extends the same protocol to non-Python and shell callers.

Semantics are **respect-the-holder**, not cooperative preemption: a running holder is never signalled or interrupted. New arrivals fail fast — the caller decides whether to retry, fall back, or surface the busy state.

The library lives at `.local/share/gpu-lock/gpu_lock.py`, the CLI at `.local/share/gpu-lock/gpu_lock_cli.py`, both packaged via `nix/pkgs/gpu-lock.nix` and exported from `nix/modules/core/ai-local.nix` systemPackages.

### Subcommands

```
gpu-lock run --name <name> --expect <seconds> [--wait <seconds>] -- <cmd> [args...]
gpu-lock status [--json]
```

- `run` tries to acquire the lock without blocking, spawns `cmd`, releases on exit. If the lock is held, exits `75` (`EX_TEMPFAIL`) and prints `{"error":"gpu-busy","holder":{...}}` JSON to stderr. With `--wait <seconds>` it polls (exponential backoff, capped at 5s) up to that long for a free lock before giving up — opt-in; the default stays fail-fast.
- `status` shows the current holder (pid, name, held_for, expected_remaining). `--json` emits `{"holder": {...}|null}` (with derived `held_for`/`expected_remaining`) for waybar/scripts.

### Storage

- Lock dir: `/dev/shm/gpu-lock/` (RAM-backed; auto-clears on reboot).
- `gpu.lock` — the `fcntl` mutex file (always present once anyone has used the lock; flock state is kernel-side).
- `gpu.lock.holder` — JSON with `pid`, `name`, `since`, `expected_seconds` for the current holder.

### Coordination rules

1. **One holder at a time.** `acquire` is non-blocking. If free, you get the lock. If held, you get `GpuBusy(holder=...)` immediately.
2. **No preemption.** The holder is never signalled, never killed, never asked to yield. Whatever is running runs to completion. This is a deliberate trade against responsiveness — interactive callers (the phone's ask screen) are expected to tell the user "GPU busy, try in ~Ns" rather than waiting indefinitely or pre-empting a long-running training job.
3. **PID death releases the lock.** `fcntl` flocks are released by the kernel on process exit, so a crashed holder doesn't wedge the system — the next acquirer just gets the lock. (The stale `gpu.lock.holder` JSON file may linger for a moment until overwritten, but the lock itself is free.)
4. **No `eta`, no priority, no queue ordering.** First non-busy `acquire` wins. `expected_seconds` is metadata for `status` and `GpuBusy.expected_remaining()`, not enforced.
5. **PyTorch holders MUST clean VRAM before release.** Call `torch.cuda.empty_cache()` before exiting the `with gpu_lock.acquire(...)` block, or the caching allocator keeps the pages and the next holder sees a near-full GPU. This bit us on 2026-04-27.
6. **Non-reentrant by design.** The mutex is a cross-process `flock`; a nested `acquire` in the same process raises `GpuBusy` rather than re-entering. Deliberate — under the bots' async event loop two concurrent tasks must each fail fast, never silently share one lease. `acquire` yields a `_Lease` (introspectable, idempotent `release()`); existing `with`/`async with` callers can ignore it.
7. **`on_release` hook (optional).** `acquire`/`acquire_async` take an `on_release` callback run just before the lock is released — sync, or awaited if the async form's callback returns a coroutine. Use it for the rule-5 cleanup (`torch.cuda.empty_cache` / `evict_model`). Best-effort only: a SIGKILL/oomd still skips it, so it does not replace a bounded `keep_alive`.
8. **Holder metadata is advisory.** `gpu.lock.holder` exists only for `status`/`GpuBusy`; the `flock` on `gpu.lock` is the real mutex. Failing to write, read, or clear the holder file never denies or wedges the lock — it is logged and the lock proceeds. This matters across UIDs: `/dev/shm/gpu-lock` is sticky, so a stale holder file from a crashed root acquirer (`emotion-web`) cannot be replaced by a user-bot acquirer; the bot still gets the lock, and `status` just under-reports until the next successful write. `gpu-status` (running as `m`) opportunistically clears dead holders it can.

### Idiomatic use

Shell, with retry-after-busy left to the caller's policy:

```bash
if ! gpu-lock run --name trading --expect 3600 -- ./run-walk-forward.sh; then
    rc=$?
    if [ "$rc" = "75" ]; then
        echo "GPU busy, will not start training run"
        exit 75
    fi
    exit "$rc"
fi
```

Python (CLI wrapper, any project):

```python
import subprocess
proc = subprocess.run([
    "gpu-lock", "run",
    "--name", "trading", "--expect", "3600",
    "--", "python", "walk_forward.py",
])
if proc.returncode == 75:
    raise RuntimeError("GPU was busy; aborted")
```

Python (direct library use, in-tree projects):

```python
from gpu_lock import gpu_lock, GpuBusy
import torch

try:
    with gpu_lock.acquire("trading", expected_seconds=3600):
        for fold in folds:
            run_fold(fold)
        torch.cuda.empty_cache()
except GpuBusy as busy:
    name = busy.holder["name"] if busy.holder else "unknown"
    eta = busy.expected_remaining()
    raise RuntimeError(
        f"GPU held by {name}; expected ~{eta:.0f}s remaining" if eta else f"GPU held by {name}"
    )
```

`gpu-lock status` to inspect.

---

## Ollama clients hold the lock too

Ollama runs as a systemd service (`services.ollama` in `nix/modules/core/ai-local.nix`), but it does **not** hold the GPU continuously: a model only occupies VRAM while loaded, and unloads once `keep_alive` expires. An idle Ollama holds no VRAM, so it does not need a manual `systemctl stop` before other GPU jobs — that older protocol is retired.

Instead, every Ollama *client* participates in the lease directly (`phone-ask`, `meme`, `stt-core`, `local-ai-mcp-server`, `claude-bridge`). The contract:

> Wrap each `/api/chat`|`/api/generate` call in `gpu_lock.acquire_async(...)`, and `await evict_model(...)` in the `finally` — **while still holding the lock**, before releasing.

watch.mvr.ac turns a sentence into a watch with the same model: a socket-started helper (`watch-complete`, `nix/hosts/mandragora-phone/ask/complete.py`) holds the lock for that one answer (about ten seconds). Do not move it, or any small job, to the CPU to avoid the lock: with a 12B model in main memory beside a phone emulator, the desktop ran out of memory and hung on 2026-12-30.

`claude-bridge` is the one client whose requests it does not make itself: a `local` code session is Claude Code in a terminal, started by `muse` and pointed at Ollama's Anthropic-compatible `/v1/messages`, and a turn is many requests. So the bridge holds one lease per turn for it. `muse` adds a `UserPromptSubmit` and `PreCompact` hook (`.local/bin/muse-turn.py`) that asks `POST /session/:id/turn` before a prompt reaches the model; a taken GPU refuses the prompt with the holder's name, and so does a bridge that is down. The bridge reads the end of the turn from Claude Code's session index, since an interrupted turn runs no `Stop` hook, keeps the lease `CLAUDE_BRIDGE_LOCAL_LINGER` seconds (60) longer so a quick reply does not reload the model, then releases it with the eviction. A turn nobody typed (a background task that ended) cannot be refused: the bridge takes the lock within a second if it is free, and logs it if it is not.

The eviction is mandatory, not optional. Releasing the lock with the model still resident lets the next holder fault with CUDA OOM even though the lock looked free (the 2026-04-27 incident). The shared eviction helpers live at `.local/share/gpu-lock/gpu_lock_ollama.py` — `wait_for_unload`, `evict_others`, `evict_model` — and clients import them rather than re-implementing.

**Never pin `keep_alive=-1`.** A SIGKILL/oomd skips the `finally` and leaks the whole model into VRAM until reboot. Use a bounded value (e.g. `"10m"`) so any leak self-clears.

There is no Layer-2 proxy and none is planned. A bare `crush` against `127.0.0.1:11434` from a one-off shell is the only remaining bypass; treat it as user-supervised, not a contract violation.

### The operator's "free" (the phone's gpu card)

Rule 2 binds clients and agents; the operator has one lever on top of it. The phone's gpu card (`phone-bridge` `POST /api/gpu/free`) asks a *resident* to unload: an Ollama model still in VRAM gets `keep_alive: 0`, and stt-core gets `POST /release`, which ends its lingering lease early. Neither is a signal. Ollama finishes a request already running before it honours `keep_alive: 0`, and stt-core's release waits on the same lock its transcriptions take, so a running turn always completes. Nothing on the card kills a process, and a gpu-lock holder that is not a resident (a training job, a game outside the lock) is shown, never touched.

---

## Unmanaged GPU users (games, manual apps)

Cooperative holders opt in via `acquire`. A game launched through Steam/Proton
does not — it takes the GPU directly, so an empty lock does not mean the GPU is
free. To close that gap, `acquire` (and `gpu-lock run`) also checks for an
**unmanaged** GPU process before taking the lock: if any process other than
itself occupies at least `GPU_LOCK_FOREIGN_VRAM_MIB` (default `1000`) of VRAM
(`nvidia-smi --query-compute-apps`), the acquire raises `GpuBusy` with a
synthetic `{"name": "<proc> (unmanaged)", ...}` holder, and the job defers
exactly as if a cooperative holder were present.

The always-on desktop stack (Hyprland, Firefox, kitty, the AGS shell, Xwayland, idle
bots) sits well under 1 GiB, so only a real foreground app — a game, a manual
CUDA session — trips it. Set `GPU_LOCK_FOREIGN_VRAM_MIB=0` to disable the check,
or raise it if a legitimate background process is misclassified. This is
best-effort: sampled at acquire time, not enforced at the kernel.

---

## What `gpu-lock` does NOT do

- It does not prevent you from launching a CUDA process. Nothing intercepts at the kernel level. `gpu-lock` is a *convention*, not enforcement; the unmanaged-user check above is a best-effort sample, not a guarantee.
- It does not stop or start Ollama for you. See the section above.
- It does not detect VRAM exhaustion. If your workload OOMs, that is on you.
- It does not preempt, queue, or rate-limit. One tenant at a time, fail-fast on contention.
- It does not retry. The caller decides whether to back off, fall back to CPU, or surface the busy state to a human.

This is intentional. The system is one user, one GPU, and a small number of well-known workload classes — heavyweight orchestration would cost more than it saves.

---

## See also

- [`../AGENTS.md`](../AGENTS.md) rule 15 — Non-Negotiable: hold `gpu-lock` around any GPU job.
- `~/.ai-shared/rules/gpu-lock.md` — short cross-agent rule (always loaded), points here for the long form.
- `~/.claude/skills/gpu-lock/SKILL.md` and `~/.gemini/skills/gpu-lock/SKILL.md` — full contract loaded on demand when the agent recognizes a GPU-related task. Source: [`../agent-skills/gpu-lock/SKILL.md`](../agent-skills/gpu-lock/SKILL.md).
- [`local-llm.md`](local-llm.md) — peer doc; what the local LLM agent should know about its environment.
- [`../nix/modules/core/ai-local.nix`](../nix/modules/core/ai-local.nix) — Ollama service definition.
- [`../nix/pkgs/gpu-lock.nix`](../nix/pkgs/gpu-lock.nix) — the package; implementation lives at `.local/share/gpu-lock/`.
