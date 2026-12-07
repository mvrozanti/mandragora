#!/usr/bin/env python3
"""ocr-service — on-demand screenshot -> text via a local Ollama vision model.

Runs behind idle-socket-supervisor: binds a loopback HTTP port, is spawned on
first connection and SIGTERM'd after IDLE_TIMEOUT. The supervisor proxies the
public tailnet socket (0.0.0.0:8090) to this loopback port (127.0.0.1:18090).

Endpoints:
  GET  /           tiny upload page
  POST /api/ocr    image in (multipart "file", raw body, or JSON {image: b64})
                   -> JSON {model, text}   (or text/plain with ?raw=1)
  GET  /healthz    200 when alive (the supervisor's readiness probe just needs
                   a TCP connect, but this is handy for curl checks)

Config (env): OCR_LISTEN_HOST/PORT, OCR_MODEL, OLLAMA_BASE_URL, OCR_MAX_BODY,
OCR_OLLAMA_TIMEOUT. Ollama is outside the gpu-lock protocol, so we call it
directly (see ~/.ai-shared/rules/gpu-lock.md).
"""

import base64
import json
import os
import sys
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LISTEN_HOST = os.environ.get("OCR_LISTEN_HOST", "127.0.0.1")
LISTEN_PORT = int(os.environ.get("OCR_LISTEN_PORT", "18090"))
MODEL = os.environ.get("OCR_MODEL", "qwen2.5vl:7b")
OLLAMA_BASE = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
MAX_BODY = int(os.environ.get("OCR_MAX_BODY", str(25 * 1024 * 1024)))
OLLAMA_TIMEOUT = int(os.environ.get("OCR_OLLAMA_TIMEOUT", "300"))

DEFAULT_PROMPT = (
    "Read this screenshot. Transcribe every piece of text verbatim, preserving "
    "line breaks. If it is an error message or stack trace, include the full "
    "error text and any file/line references. Then add a blank line, a line "
    "containing only '---', a blank line, and a 1-3 sentence plain-English "
    "explanation of what went wrong and the most likely fix. If there is no "
    "text, briefly describe what the image shows instead."
)

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ocr</title>
<style>
:root { color-scheme: dark; --bg:#111114; --fg:#e6e6e9; --mut:#9a9aa3;
        --line:#2a2a31; --acc:#c78bd6; }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--fg);
       font:15px/1.5 system-ui,-apple-system,sans-serif; }
main { max-width:680px; margin:0 auto; padding:32px 16px; }
h1 { font-size:20px; margin:0 0 4px; }
.sub { color:var(--mut); font-size:13px; margin:0 0 24px; }
#drop { border:2px dashed var(--line); border-radius:12px; padding:40px 16px;
        text-align:center; color:var(--mut); cursor:pointer; }
#drop.over { border-color:var(--acc); color:var(--acc); }
#out { display:none; margin-top:24px; white-space:pre-wrap;
       background:#17171b; border:1px solid var(--line); border-radius:12px;
       padding:16px; }
#status { margin-top:12px; color:var(--mut); font-size:13px; min-height:18px; }
input[type=file] { display:none; }
</style>
</head>
<body>
<main>
  <h1>ocr.mvr.ac</h1>
  <p class="sub">drop a screenshot — returns the text + a short explanation</p>
  <div id="drop">drop an image here, or click to choose</div>
  <input type="file" id="file" accept="image/*">
  <div id="status"></div>
  <div id="out"></div>
</main>
<script>
const drop = document.getElementById('drop');
const file = document.getElementById('file');
const out = document.getElementById('out');
const status = document.getElementById('status');
drop.addEventListener('click', () => file.click());
file.addEventListener('change', () => { if (file.files[0]) send(file.files[0]); });
['dragenter','dragover'].forEach(e => drop.addEventListener(e, ev => {
  ev.preventDefault(); drop.classList.add('over'); }));
['dragleave','drop'].forEach(e => drop.addEventListener(e, ev => {
  ev.preventDefault(); drop.classList.remove('over'); }));
drop.addEventListener('drop', ev => {
  const f = ev.dataTransfer.files[0]; if (f) send(f); });
async function send(f) {
  out.style.display = 'none'; status.textContent = 'reading…';
  try {
    const r = await fetch('/api/ocr', { method:'POST', body:f,
      headers:{ 'Content-Type': f.type || 'application/octet-stream' } });
    if (!r.ok) { const t = await r.text(); status.textContent = 'error ' + r.status + ': ' + t; return; }
    const j = await r.json(); out.textContent = j.text; out.style.display = 'block';
    status.textContent = 'model: ' + j.model;
  } catch (e) { status.textContent = 'error: ' + e; }
}
</script>
</body>
</html>
"""


def read_limited(rfile, length):
    if length is None:
        length = MAX_BODY
    if length > MAX_BODY:
        raise ValueError("body too large (%d > %d)" % (length, MAX_BODY))
    chunks = []
    remaining = length
    while remaining > 0:
        chunk = rfile.read(min(65536, remaining))
        if not chunk:
            raise ValueError("short read: expected %d more bytes" % remaining)
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def parse_multipart(body, content_type):
    """Return the bytes of the `file` field (and optional `prompt`) from a
    multipart/form-data body. Handles a single file field robustly enough for
    curl -F and browser FormData uploads."""
    for part in content_type.split(";"):
        part = part.strip()
        if part.startswith("boundary="):
            boundary = part[len("boundary="):].strip('"').encode()
            break
    else:
        raise ValueError("no boundary")
    delimiter = b"--" + boundary
    prompt = None
    image = None
    for segment in body.split(delimiter):
        segment = segment.strip(b"\r\n")
        if not segment or segment == b"--":
            continue
        header_blob, sep, content = segment.partition(b"\r\n\r\n")
        if not sep:
            continue
        headers = header_blob.decode("latin-1", "replace")
        if 'name="file"' in headers:
            image = content
        elif 'name="prompt"' in headers:
            prompt = content.decode("utf-8", "replace").strip() or None
    if image is None:
        raise ValueError("no file field")
    return image, prompt


def extract_image(handler):
    """Return (image_bytes, prompt_or_None) from the request body/headers."""
    ctype = handler.headers.get("Content-Type", "")
    length = int(handler.headers.get("Content-Length") or 0)
    body = read_limited(handler.rfile, length)

    if ctype.startswith("multipart/form-data"):
        return parse_multipart(body, ctype)

    if ctype.startswith("application/json"):
        data = json.loads(body.decode("utf-8", "replace"))
        if "image" not in data:
            raise ValueError("json needs an 'image' key")
        return base64.b64decode(data["image"]), data.get("prompt")

    # raw body: the bytes are the image
    return body, None


def run_ollama(image_bytes, prompt):
    payload = {
        "model": MODEL,
        "prompt": prompt or DEFAULT_PROMPT,
        "images": [base64.b64encode(image_bytes).decode("ascii")],
        "stream": False,
    }
    req = urllib.request.Request(
        OLLAMA_BASE + "/api/generate",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=OLLAMA_TIMEOUT) as resp:
        result = json.loads(resp.read().decode("utf-8"))
    text = (result.get("response") or "").strip()
    if not text:
        raise ValueError("ollama returned an empty response")
    return text


class Handler(BaseHTTPRequestHandler):
    server_version = "ocr-service/1.0"

    def _send(self, code, body, ctype="text/plain; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj), "application/json; charset=utf-8")

    def do_GET(self):
        if self.path == "/healthz":
            self._send(200, "ok\n")
            return
        if self.path in ("/", "/index.html"):
            self._send(200, PAGE, "text/html; charset=utf-8")
            return
        self._send(404, "not found\n")

    def do_POST(self):
        if self.path.split("?")[0] != "/api/ocr":
            self._send(404, "not found\n")
            return
        try:
            image_bytes, prompt = extract_image(self)
            text = run_ollama(image_bytes, prompt)
        except ValueError as exc:
            self._json(400, {"error": str(exc)})
            return
        except urllib.error.HTTPError as exc:
            self._json(502, {"error": "ollama upstream %s" % exc.code})
            return
        except urllib.error.URLError as exc:
            self._json(502, {"error": "ollama unreachable: %s" % exc.reason})
            return
        except Exception as exc:  # noqa: BLE001 — surface anything to the caller
            self._json(500, {"error": "%s: %s" % (type(exc).__name__, exc)})
            return

        raw = "raw=1" in self.path
        if raw:
            self._send(200, text)
        else:
            self._json(200, {"model": MODEL, "text": text})

    def log_message(self, format, *args):  # noqa: A002 — matches base signature
        sys.stderr.write("ocr-service: %s\n" % (format % args))


def main():
    server = ThreadingHTTPServer((LISTEN_HOST, LISTEN_PORT), Handler)
    server.serve_forever()


if __name__ == "__main__":
    main()
