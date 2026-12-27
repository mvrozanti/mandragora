# shellcheck shell=bash
# One video title on stdin, one JSON answer on stdout. Runs outside ytdl-web's
# sandbox because it needs m's Claude login; the title comes from the internet,
# so the model gets no tools, no hooks and no MCP servers.
schema='{"type":"object","properties":{"is_music":{"type":"boolean"},"title":{"type":"string"},"artist":{"type":"string"}},"required":["is_music","title","artist"]}'
prompt='Extract the song title and performing artist from this YouTube video title. Strip junk like '\''(Official Video)'\'', '\''[HD]'\'', '\''Lyrics'\'', channel names. Fill artist only when the title itself names the performer; never guess it or use what you know about who recorded a song. If the title names no artist, set artist to an empty string. If it is not a song (lecture, talk, podcast, video essay, news), set is_music to false and artist to an empty string; never answer with a placeholder such as '\''Unknown'\''. Title: '
title=$(head -c 500 | tr -d '\000-\037')
[ -n "$title" ] || exit 1
cd "$RUNTIME_DIRECTORY" || exit 1
exec claude -p --model haiku --output-format json --json-schema "$schema" \
  --tools "" --strict-mcp-config --disable-slash-commands --no-session-persistence \
  --settings '{"disableAllHooks":true}' "$prompt$title"
