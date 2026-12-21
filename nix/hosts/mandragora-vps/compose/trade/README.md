# `trade.mvr.ac` — BTC pattern atlas

Static slot in the shape of `cv`: one nginx serves `./static/` at
`https://trade.${MVR_AC:-mvr.ac}`, behind Authelia (`two_factor`). The page
(`static/index.html`) and the canonical theme files live here; the data it
reads (`strategies.json`, `summary.json`) is built by `~/Projects/algotrading`
(`scripts/atlas/strategies.py`) and copied into `static/` by `deploy.sh` at deploy time,
so it never enters this repo.

Deploy (after landing on master; `.no-deploy` keeps the unified driver off it):

```sh
nix/hosts/mandragora-vps/compose/trade/deploy.sh
```

The palette follows `setbg` through `/api/theme`, proxied by `nginx.conf` to the
desktop bridge with a 204 fallback when the desktop sleeps (docs/design-system.md).
