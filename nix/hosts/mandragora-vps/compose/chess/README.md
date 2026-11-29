# chess

Static frontend for [Chess Lens](https://github.com/mvrozanti/chess-lens-ultimate)
served at `https://chess.mvr.ac`. The heavy backend (Kotlin/Spring + ClickHouse +
Redis + Postgres + Stockfish) runs on the **desktop** (Mandragora) and is reached
over tailscale.

## Routing

- `https://chess.mvr.ac/api/*` → reverse-proxied to the desktop backend
  (`CHESS_BACKEND`, default `100.115.80.79:8080`) over the tailnet, prefix kept.
- everything else → nginx serving the built SPA (`static/`), with SPA fallback to
  `index.html`.

## Deploy

The SPA is the Chess Lens repo's to ship: its `scripts/deploy-frontend.sh` builds it,
syncs it into `/home/opc/chess/static/` and fails unless the served `index.html` carries
the hash it just built.

This stack's own files (compose and nginx config):

```sh
rsync -a docker-compose.yml nginx.conf .env opc@mandragora-vps:/home/opc/chess/
ssh opc@mandragora-vps 'cd /home/opc/chess && docker compose up -d'
```

The backend, its user units and its secrets belong to the Chess Lens repo
(`deploy/desktop/`). This stack only routes to it; mandragora's part is this directory,
the hub tile and the tailnet port in `nix/modules/core/docker.nix`.
