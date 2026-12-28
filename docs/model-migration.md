# Local LLM Migration Protocol

Local model tags used to be scattered across every consumer, so a
migration (Model A → Model B) meant editing each site or one silently
kept serving the old model. The tags now live in one file keyed by
role:

- [`../nix/snippets/local-llm-models.json`](../nix/snippets/local-llm-models.json)

Deployed (and imported by consumers) at
`/etc/nixos/mandragora/nix/snippets/local-llm-models.json`.

## Source of truth

```json
{
  "agentic": "muse-glimmer-1.5:30b-iq3",
  "fallback": "gpt-oss:20b",
  "meme": "qwen2.5vl:7b",
  "aux": "igorls/gemma-4-12B-it-heretic-GGUF:Q4_K_M",
  "gemma": "gemma4:12b",
  "secondary": "qwen3:14b",
  "embeddings": "nomic-embed-text"
}
```

Roles, and who reads each:

- `agentic` — primary agentic model. `mandragora.ai.agentic.model`
  default in `nix/modules/core/ai-local.nix`; the phone's ask screen
  (`phone-ask`); crush primary; `cc-muse` in the phone's code sessions.
- `fallback` — the previous agentic model, kept pulled so a migration can
  be undone by swapping two lines. Backs `cc-gptoss`, so phone sessions
  started on it keep working.
- `meme` — VLM. `mandragora.ai.meme.model` default in
  `nix/modules/core/ai-local.nix`.
- `aux` — auxiliary chat model.
  Text-only: the GGUF ships without the multimodal projector, so it
  has none of stock gemma4's vision/audio. Image work belongs on the
  `gemma` or `meme` role. `mandragora.ai.aux.model`
  default in `nix/modules/core/ai-local.nix`; backs the MCP
  `ask_aux` tool via `.local/bin/local-ai-mcp-server.py`.
- `gemma` — chat.mvr.ac default (`CHAT_DEFAULT_MODEL` in
  `nix/hosts/mandragora-vps/compose/chat/docker-compose.yml`), oterm/gemma chat
  and the MCP `ask_gemma` tool
  (`.local/bin/gemma.py`, `.local/bin/local-ai-mcp-server.py`).
- `secondary` — crush secondary + the watch judge (both manual, see
  below).
- `embeddings` — thought embeddings (external project).

## Models that are not in Ollama's own library

A tag under `derived` in the JSON is built, not pulled: the pull unit
fetches `from` and then creates the tag with the given `renderer`,
`parser` and `num_ctx`. A GGUF from Hugging Face needs this because it
carries no Ollama renderer or parser, and without them Ollama offers
neither tool calls nor thinking for it. Take the two names from the
config blob of the same model in Ollama's library. The tag
is text-only: the image projector is left out because it does not fit
in VRAM beside a 64K context.

## Wired consumers (edit the JSON, nothing else)

Changing a role key in the JSON flows through automatically:

1. **Declarative pulls** — `nix/modules/core/ai-local.nix` reads the
   JSON with `builtins.fromJSON` for the `agentic`/`meme`/`aux`
   option defaults. `nix/hosts/mandragora-desktop/default.nix` builds
   `mandragora.ai.extraModels` from `gemma`/`secondary`/`embeddings`.
   A pull unit is generated per tag, so every tag in one of these
   sites is fetched on a from-scratch rebuild; a tag reachable by no
   consumer is never pulled.
2. **MCP server** — `.local/bin/local-ai-mcp-server.py` reads the
   `gemma` and `aux` keys (env override still wins:
   `MCP_GEMMA_MODEL` / `MCP_AUX_MODEL`).
3. **gemma (oterm)** — `.local/bin/gemma.py` reads the `gemma` key
   when seeding a fresh oterm store.
4. **crush** — `nix/modules/user/crush.nix` generates
   `.config/crush/crush.json` from the JSON, wiring every chat role as
   a distinct provider model named `<role> · <tag>` and pointing
   `models.large`/`models.small` at `agentic`. Per-role context and
   token budgets live in that module, not the JSON. Note crush also
   keeps a mutable `~/.local/share/crush/crush.json` holding
   `recent_models`; after a role change it can still offer the old tag
   until reselected.
5. **phone-ask** — `nix/modules/services/phone-ask.nix` passes the
   `agentic` key as `OLLAMA_MODEL` to the service behind the phone
   app's ask screen. It reads `AGENTS.md` + `docs/local-llm.md` for its
   system prompt and talks to raw ollama `:11434`.

The MCP server and gemma.py open the deployed JSON path and fall back to the
prior hardcoded tag if the file is unreadable.

## Manual touchpoints (the JSON does not reach these)

Edit the JSON, then also edit these by hand — each is a static tracked
file with no Nix generator, or runs where the JSON is not mounted:

1. **watch judge** — `WATCH_OLLAMA_MODEL` default (`qwen3:14b`,
   the `secondary` role) in
   `nix/hosts/mandragora-vps/compose/watch/app/judge.py` and
   `nix/hosts/mandragora-vps/compose/watch/docker-compose.yml`. The
   judge runs in a VPS container where the desktop repo JSON is not
   present; env-overridable but the in-code/compose default is a
   hand-edit.

## External projects (not tracked in this repo)

These live outside `/etc/nixos/mandragora`; migrate them in their own
repos. Listed for completeness:

1. **thought** (`~/Projects/thought`) — `model` in `thought/config.py`
   and the `model:` key in every `configs/*.yaml`; embeddings use the
   `embeddings` tag (`nomic-embed-text`).
2. **meme** — fetched from GitHub (`nix/pkgs/meme-cli.nix`); the VLM
   tag it pulls is the `meme` role via the pre-pull unit, but the
   upstream default lives in the vtag repo.

## Wrap-up

- **open-webui** runs on the VPS (`compose/chat/`) and talks to the
  desktop's context proxy on `:11435` over the tailnet. It pins the
  `gemma` role as its default via `DEFAULT_MODELS` in that compose
  file, so a model migration edits the JSON snippet and the compose
  default together. That key is an open-webui *PersistentConfig*
  variable, so the value in its database wins over the environment
  once the instance has booted; the compose therefore also sets
  `ENABLE_PERSISTENT_CONFIG=False` so the committed value is
  authoritative on every start. Admin-panel edits will not survive a
  restart — that is the intended trade for declarative supremacy.
- **Documentation** — re-check `AGENTS.md` and `docs/local-llm.md`.
  `local-llm.md` uses generic identity strings to avoid stale model
  references; keep it that way.
- **Persistence** — `mandragora-switch` to rebuild, commit, and push.
  The generated pull unit fetches the new tag on next boot/activation.
