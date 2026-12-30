#!/usr/bin/env bash
set -euo pipefail

model="${MUSE_MODEL:?run the installed muse, which names the model}"
context="${MUSE_CONTEXT:?run the installed muse, which names the context size}"

# The server keeps one model loaded, so every slot names the same one: a second, smaller model would swap it out.
export ANTHROPIC_BASE_URL="${MUSE_BASE_URL:-http://127.0.0.1:11434}"
export ANTHROPIC_AUTH_TOKEN="ollama"
export ANTHROPIC_API_KEY=""
export ANTHROPIC_MODEL="$model"
export ANTHROPIC_DEFAULT_OPUS_MODEL="$model"
export ANTHROPIC_DEFAULT_SONNET_MODEL="$model"
export ANTHROPIC_DEFAULT_HAIKU_MODEL="$model"
export ANTHROPIC_SMALL_FAST_MODEL="$model"
export CLAUDE_CODE_MAX_CONTEXT_TOKENS="$context"
export CLAUDE_CODE_MAX_OUTPUT_TOKENS="16384"
export CLAUDE_CODE_AUTO_MODE_SERVER="0"
export CLAUDE_CODE_INLINE_TOOLS="false"

exec claude --settings "${MUSE_SETTINGS:?run the installed muse, which brings its settings}" "$@"
