import asyncio
import html
import http.client
import json
import os
import random
import time
import urllib.request
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

import pgp
import store

HERE = Path(__file__).parent
STATIC_DIR = HERE / "static"
OPENPGP_JS = Path(os.environ.get("GPG_OPENPGP_JS", HERE / "node_modules" / "openpgp" / "dist" / "openpgp.min.js"))

MAX_MSG_BYTES = int(os.environ.get("GPG_MAX_MSG_BYTES", str(64 * 1024)))
RATE_PER_MIN = int(os.environ.get("GPG_RATE_PER_MIN", "3"))
RATE_PER_DAY = int(os.environ.get("GPG_RATE_PER_DAY", "50"))

NOTIFY_URL = os.environ.get("GPG_NOTIFY_URL", "")
NOTIFY_LINK = os.environ.get("GPG_NOTIFY_LINK", "https://gpg.mvr.ac/messages")
NOTIFY_GAP = float(os.environ.get("GPG_NOTIFY_GAP", "60"))
NOTIFY_RETRY_MAX = 3600.0

CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
    "img-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)

_hits: dict[str, deque] = defaultdict(deque)
_arrived = asyncio.Event()


def page(name: str) -> str:
    return (
        (HERE / "pages" / name)
        .read_text(encoding="utf-8")
        .replace("{{FINGERPRINT}}", pgp.spaced(store.KEY.fingerprint))
        .replace("{{KEY_ID}}", store.KEY.fingerprint)
        .replace("{{PUBKEY}}", html.escape(store.KEY.armored.strip()))
    )


INDEX = page("index.html")
MESSAGES = page("messages.html")


def post_notice(count: int) -> None:
    body = {
        "source": "gpg",
        "title": "New encrypted message" if count == 1 else f"{count} new encrypted messages",
        "text": "Run gpg-inbox on the desktop to read it." if count == 1 else "Run gpg-inbox on the desktop to read them.",
        "level": "info",
        "link": NOTIFY_LINK,
    }
    request = urllib.request.Request(NOTIFY_URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    urllib.request.urlopen(request, timeout=10).close()


async def announce() -> None:
    wait = NOTIFY_GAP
    while True:
        await _arrived.wait()
        _arrived.clear()
        while new := store.unannounced():
            try:
                await asyncio.to_thread(post_notice, len(new))
            except (OSError, http.client.HTTPException):
                wait = min(wait * 2, NOTIFY_RETRY_MAX)
            else:
                store.mark_announced(new)
                wait = NOTIFY_GAP
            await asyncio.sleep(wait * random.uniform(0.75, 1.25))


@asynccontextmanager
async def lifespan(_: FastAPI):
    store.init()
    _arrived.set()
    task = asyncio.create_task(announce()) if NOTIFY_URL else None
    yield
    if task:
        task.cancel()


class Revalidated(StaticFiles):
    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "0.0.0.0"


def rate_ok(ip: str) -> bool:
    now = time.time()
    dq = _hits[ip]
    while dq and now - dq[0] > 86400:
        dq.popleft()
    last_min = sum(1 for t in dq if now - t <= 60)
    if last_min >= RATE_PER_MIN or len(dq) >= RATE_PER_DAY:
        return False
    dq.append(now)
    if len(_hits) > 10000:
        for k in [k for k, v in _hits.items() if not v or now - v[-1] > 86400][:5000]:
            _hits.pop(k, None)
    return True


def owner(request: Request) -> None:
    if not request.headers.get("remote-user"):
        raise HTTPException(status_code=401, detail="authelia session required")


def html_page(body: str) -> HTMLResponse:
    return HTMLResponse(
        body, headers={"Content-Security-Policy": CSP, "Cache-Control": "no-cache", "Vary": "Accept"}
    )


def key_text() -> PlainTextResponse:
    return PlainTextResponse(store.KEY.armored, headers={"Vary": "Accept"})


async def read_capped(request: Request) -> bytes:
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_MSG_BYTES:
            raise HTTPException(status_code=413, detail=f"message too large (max {MAX_MSG_BYTES} bytes encrypted)")
    return bytes(body)


@app.get("/health")
@app.get("/healthz")
def health() -> PlainTextResponse:
    return PlainTextResponse("ok\n")


@app.api_route("/pubkey.asc", methods=["GET", "HEAD"])
def pubkey_asc() -> PlainTextResponse:
    return key_text()


@app.api_route("/", methods=["GET", "HEAD"])
def root(request: Request):
    return html_page(INDEX) if "text/html" in request.headers.get("accept", "") else key_text()


@app.get("/static/openpgp.min.js")
def openpgp_js() -> FileResponse:
    return FileResponse(OPENPGP_JS, media_type="text/javascript", headers={"Cache-Control": "no-cache"})


app.mount("/static", Revalidated(directory=STATIC_DIR), name="static")


@app.post("/inbox")
async def inbox(request: Request) -> JSONResponse:
    if not rate_ok(client_ip(request)):
        raise HTTPException(status_code=429, detail="too many messages from this address, try again later")

    text = (await read_capped(request)).decode("utf-8", "replace")
    if request.headers.get("content-type", "").startswith("application/json"):
        try:
            payload = json.loads(text)
        except ValueError:
            raise HTTPException(status_code=400, detail="invalid json")
        text = str(payload.get("ciphertext") or "") if isinstance(payload, dict) else ""

    try:
        armored = pgp.block(text, "MESSAGE")
        ids = pgp.recipients(armored)
    except pgp.NotPgp as err:
        raise HTTPException(status_code=400, detail=f"expected an ASCII-armored PGP message: {err}")
    if not store.KEY.opens(ids):
        raise HTTPException(
            status_code=400,
            detail="this is encrypted to a different key, so it could not be read here; "
            f"encrypt it to {store.KEY.fingerprint}",
        )

    try:
        store.add(armored, ids)
    except store.Full:
        raise HTTPException(status_code=507, detail="the inbox is full, so this was not stored")
    _arrived.set()
    return JSONResponse({"ok": True})


@app.get("/messages", dependencies=[Depends(owner)])
def messages_page() -> HTMLResponse:
    return html_page(MESSAGES)


@app.get("/api/messages", dependencies=[Depends(owner)])
def list_messages() -> JSONResponse:
    return JSONResponse(store.listing())


@app.get("/api/messages/{mid}", dependencies=[Depends(owner)])
def get_message(mid: int) -> JSONResponse:
    row = store.get(mid)
    if not row:
        raise HTTPException(status_code=404, detail="not found")
    return JSONResponse(row)


@app.post("/api/messages/{mid}/read", dependencies=[Depends(owner)])
def mark_read(mid: int) -> JSONResponse:
    store.mark_read(mid)
    return JSONResponse({"ok": True})


@app.delete("/api/messages/{mid}", dependencies=[Depends(owner)])
def delete_message(mid: int) -> JSONResponse:
    if not store.delete(mid):
        raise HTTPException(status_code=404, detail="not found")
    return JSONResponse({"ok": True})
