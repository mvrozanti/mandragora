# `share/` — file sharing, both ways (`share.mvr.ac`)

One stack for both directions of handing a file across:

- **them → me** — a friend opens `share.mvr.ac/` (public, no login), sends
  a message or a file, and it lands in a gated inbox with a phone notification.
- **me → them** — the owner opens `/drop` (Authelia), uploads a file, and
  gets a `share.mvr.ac/d/<token>` link. Since 2026-12-14 a drop opens only
  with a login unless "public link" is ticked at upload. A private
  document dropped for an agent was readable by anyone with its link, and
  the owner wants uploads private by default.

`upload.mvr.ac` is retired with no redirect — it existed for minutes and
no one had the URL. This stack replaces the retired `gokapi` stack, which
did only the "me → them" half.

## Container

| Container | Image | Port | Persistence |
|---|---|---|---|
| `share` | `mandragora/share:local` (built from `./app`) | `8080` (in-container) | bind mount `./data` → `/data` |

Runs on the VPS in `seafile-net` (caddy reaches it by service name) plus
`tailnet-fwd`, which is how the `/api/theme` proxy reaches the desktop
palette at `host.docker.internal:6684` (the `socat-tailnet@6684` bridge).

## Surfaces

| Path | Auth | Purpose |
|---|---|---|
| `GET /` | none — public | the friend's send-to-me page (message and/or file) |
| `POST /api/upload` | none — public | multipart file + optional `name`/`message`; stores it and notifies |
| `POST /api/message` | none — public | multipart `name`/`message` with no file; stores a text note and notifies |
| `GET /d/<token>` | none — public | download a public drop; a private one answers 302 to `/f/<token>` |
| `GET /f/<token>` | Authelia | download any drop (where private drops land) |
| `GET /p/<token>` | none — public | read text the owner pasted |
| `GET /api/theme` | none — public | palette proxy for the page theme (`?colors=1`) |
| `GET /drop` | Authelia | the owner's drop-a-file page |
| `POST /api/drop` | Authelia | stores a drop (`public=1` makes it open without login) and returns its `/d/` link |
| `GET /paste` | Authelia | the owner's paste-a-text page |
| `POST /api/paste` | Authelia | stores text (its first line becomes its `name`) and returns a public link |
| `GET /inbox` | Authelia | list of files people sent |
| `GET /inbox/api` | Authelia | that list as JSON |
| `GET /inbox/<id>/download` | Authelia | download one received file |
| `GET /drops/api` | Authelia | every file the owner made public, as JSON |
| `GET /pastes/api` | Authelia | every text the owner made public, as JSON |
| `DELETE /api/inbox/<id>` | Authelia | delete a received file |
| `DELETE /api/drop/<token>` | Authelia | revoke a file link (it answers 404 from then on) |
| `DELETE /api/paste/<token>` | Authelia | revoke a text link |
| `/internal/<any of the above>` | tailnet only | the same app with the prefix stripped, for the phone app through `phone-bridge` (`/api/share/…`); anything outside `100.64.0.0/10` gets 403 |

Caddy splits by path: `/internal/*` is answered only from the tailnet,
with the prefix stripped (the same pattern as `watch`); `/inbox*`, `/drop*`, `/f/*`,
`/drops/api`, `/pastes/api`, `/paste*` and `/api/{drop,paste,inbox}…` are
gated by Authelia `two_factor`; everything else (the send page, the upload
endpoint, the drop and paste download links, the theme proxy) is public. The
app itself has no gate — caddy is the gate.

## Storage

Three directories under `data/`, each holding one directory per item with a
`file` and a `meta.json`:

- `data/inbox/<id>/` — files and messages people sent (them → me). A message
  has `kind: "message"` in its `meta.json` and no `file`; a file has both.
- `data/drops/<token>/` — files the owner shared (me → them).
- `data/pastes/<token>/` — texts the owner shared.

Inbox and drop keys are `uuid4().hex` (32 hex chars), paste keys
`token_urlsafe(6)`; the download and delete routes reject anything that is
not exactly that shape, so a key cannot traverse out of its directory.

## Notification

After a them → me upload, the app posts to the desktop phone-bridge inbox
(`SHARE_INBOX_URL`, default `http://100.115.80.79:6688/api/inbox`) with
`source: share`, sender and filename as title, message as body, and a
`link` to `https://share.mvr.ac/inbox`. Best-effort: a missed notification
never fails the upload — the file is already on disk.

## Live location

`/home/opc/share/`

```
cd /home/opc/share && sudo docker compose up -d --build
```

## Env

`.env` (root-owned, gitignored) holds:
- `MVR_AC` (default: `mvr.ac`)
- optional `SHARE_IMAGE`, `SHARE_DATA_VOLUME`, `SHARE_INBOX_URL`,
  `SHARE_MAX_MB`, `SHARE_MAX_BODY`

## Verification

- `curl -sI https://share.mvr.ac/` → `200` (public, no auth).
- `curl -sI https://share.mvr.ac/inbox` → `302 → auth.mvr.ac/?rd=…`.
- `curl -F file=@./f -F name=ada https://share.mvr.ac/api/upload` →
  `{"ok": true, ...}` and a phone-inbox notification arrives.
