# ofin · brazilian personal finance

Personal finance built from the Itaú statements, card bills and the Swile
meal-card statement that `~/Projects/ofin/scripts/sync-import.sh` imports.
Serves at https://ofin.mvr.ac (Authelia two-factor gated via the
`forward_auth` Caddy labels in `docker-compose.yml`; `/webhook/*` is left
open for the old Pluggy receiver). The app checks the Authelia session
itself only to allow writes; the proxy is the gate.

## Source

`~/Projects/ofin/` — FastAPI + Postgres, and a React page in `web/` that
the Dockerfile builds into the image. Built on the VPS itself by
`deploy.sh` (no docker needed on the desktop); `deploy.sh` skips
`node_modules/` and a local `webdist/` so the image always builds its own.

## Pergunte

The page's Pergunte tab posts to the app's `/api/ask`, which calls
`OFIN_ASK_URL` (compose: the desktop's tailnet address, port 6692). That
is `ofin-ask`, a user unit owned by the ofin repo (`deploy/desktop/`):
the Claude CLI behind bubblewrap with no tools. Mandragora's part is the
port on `tailscale0` (`nix/modules/core/docker.nix`) and the URL here. With
the desktop asleep Pergunte says so; nothing else depends on it.

## Pluggy credentials

- `client_id` is hard-coded into `deploy.sh` (treat as moderately
  sensitive; widget never sees it, only the server-side `/auth` exchange
  does). Override per-run with `PLUGGY_CLIENT_ID=...`.
- `client_secret` is declared in sops as
  `sops.secrets."pluggy/client_secret"` (`nix/modules/core/secrets.nix`,
  owner=m, 0400) and sops-nix mounts it at
  `/run/secrets/pluggy/client_secret` on the desktop. **`deploy.sh` does
  not read it.** The `.env` that `deploy.sh` writes contains no Pluggy
  values at all, so a deploy alone leaves the container without
  credentials; supply them out of band until this is wired up.
- `webhook_secret` is optional. Set `PLUGGY_WEBHOOK_SECRET=...` in the
  deploy env; if empty, the receiver skips HMAC verification.

## Deploy

```bash
cd /etc/nixos/mandragora/nix/hosts/mandragora-vps/compose/ofin
./deploy.sh
```

What it does:

1. Decrypts `pluggy/client_secret` via sops (reads
   `/persistent/secrets/keys.txt`; falls back to `sudo cat` if not
   readable by user m).
2. `rsync`s `~/Projects/ofin/` into `/home/opc/ofin/src/`.
3. Writes `/home/opc/ofin/.env` (mode 0600) with both Pluggy keys, a
   freshly-generated `OFIN_DB_PASSWORD` (rotates only if the file is
   deleted), and `MVR_AC`.
4. `docker build -t ofin:latest` on the VPS.
5. `docker compose up -d`.

## Webhook

Pluggy → `https://ofin.mvr.ac/webhook/pluggy`. The backend sets
`webhookUrl` per connect-token, so it's wired automatically the first
time a bank is linked. Verify:

```bash
curl -s https://ofin.mvr.ac/webhook/pluggy -d '{"event":"item/updated","itemId":"..."}'
#   → 200 if PLUGGY_WEBHOOK_SECRET unset
#   → 401 if PLUGGY_WEBHOOK_SECRET set and X-Signature missing/wrong
```

## Schedule

APScheduler runs full resync every 12h. Webhook events trigger per-item
resync immediately. Manual sync via `POST /api/items/{id}/sync` or the
`sync` button on `/items`.

## Volumes

- `/home/opc/ofin/db` → Postgres data, persistent. Routine VPS backup
  covers it.

## Palette

The page follows the desktop wallpaper (AGENTS.md rule 20): Caddy
answers `/api/theme` itself, rewriting to `?colors=1` and proxying to
the desktop's `gpu-status` bridge on `host.docker.internal:6684`, before
the `forward_auth` handle. `theme.js` falls back to its cache when the
desktop is asleep.

## Auth — two parts, both required

Gating needs BOTH, or the host is wide open:
1. **Caddy `forward_auth` labels** in `docker-compose.yml` — these make
   Caddy actually route requests through Authelia. `0_handle @webhook`
   bypasses `/webhook/*` (Pluggy); `1_handle` forward_auths everything
   else. **Without these labels Caddy proxies straight to the app and
   the Authelia rules below never run.**
2. `compose/authelia/config/configuration.yml` — `bypass` on
   `^/webhook/.*$` *before* the `two_factor` rule for the rest of the host.

The app has no auth of its own (`OFIN_AUTHED` is a client-side display
flag only), so the proxy is the sole gate. Incident 2026-06-14: the
forward_auth labels were missing → `/api/*` served bank data unauth to
the public internet. Fixed by adding them (mirrors the `fin` stack).

## Hub tile

Per AGENTS.md §16 a matching tile in `compose/hub/static/index.html`
ships in the same branch.

## Disable / rollback

```bash
ssh opc@mandragora-vps "cd /home/opc/ofin && docker compose down"
```

DB volume kept; `docker compose up -d` resumes. To wipe state:
`rm -rf /home/opc/ofin/{db,.env}`.
