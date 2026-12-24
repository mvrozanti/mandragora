# `trade.mvr.ac` — slot for the strategy machine's page

One nginx serves `./static/` at `https://trade.${MVR_AC:-mvr.ac}`, behind Authelia (`two_factor`). This repo
keeps only the slot: `docker-compose.yml`, `nginx.conf`, the palette files in `theme/` and the hub tile.

The page is not here. It lives in `~/Projects/algotrading` (`web/`: `index.html`, `rules.html`, its test and
`web/deploy.sh`), next to the data it reads, and that repo pushes it into the server's `static/` (the nightly
`strategy-machine-paper` run refreshes `machine.json` there too). Nothing in this stack writes to `static/`.

Deploy the slot (after landing on master; `.no-deploy` keeps the unified driver off it):

```sh
nix/hosts/mandragora-vps/compose/trade/deploy.sh
```

`/api/machine` proxies the page's compute slider to the desktop's `strategy-machine-control` service (`:6695`,
algotrading); it is behind Authelia like the rest of the page, and can only set a number of cores.

The palette follows `setbg`: `theme/` holds the canonical `theme.css`, `components.css` and `theme.js`
(audit `15-design-system-live`), served at `/theme.css`, `/components.css` and `/theme.js` by `nginx.conf`,
which also proxies `/api/theme` to the desktop bridge with a 204 fallback when the desktop sleeps
(docs/design-system.md).
