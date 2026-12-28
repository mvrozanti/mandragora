for i in $(seq 1 30); do
  curl -fsS http://100.115.80.79:11434/api/version >/dev/null && break
  sleep 1
done
post() {
  curl -fsS --no-buffer -X POST "http://100.115.80.79:11434$1" \
    -H 'Content-Type: application/json' -d "$2"
}

post /api/pull "{\"model\":\"${DERIVE_FROM:-$MODEL}\",\"stream\":false}"

# A GGUF pulled from Hugging Face carries no Ollama renderer or parser, and
# without them Ollama offers neither tool calls nor thinking for it. The tag is
# built from the weights alone: the image projector that comes with them takes
# 2 GB of VRAM, and with it the agentic model ran out of memory at 64K context.
if [ -n "${DERIVE_FROM:-}" ]; then
  weights=$(post /api/show "{\"model\":\"$DERIVE_FROM\"}" | grep -o 'blobs/sha256-[0-9a-f]*' | head -n 1 | sed 's#blobs/sha256-#sha256:#')
  [ -n "$weights" ] || { echo "no weights found in $DERIVE_FROM" >&2; exit 1; }
  post /api/create "{\"model\":\"$MODEL\",\"files\":{\"model.gguf\":\"$weights\"},\"renderer\":\"$DERIVE_RENDERER\",\"parser\":\"$DERIVE_PARSER\",\"parameters\":{\"num_ctx\":$DERIVE_NUM_CTX},\"stream\":false}"
fi
