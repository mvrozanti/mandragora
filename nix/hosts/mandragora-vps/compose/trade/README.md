# `trade.mvr.ac` — the strategy machine

Static slot in the shape of `cv`: one nginx serves `./static/` at
`https://trade.${MVR_AC:-mvr.ac}`, behind Authelia (`two_factor`).

- `static/index.html`: the race. Each leader of algotrading's strategy machine is
  a line of money in reais, week by week through 2026 (never scored) or month by
  month inside any of the 20 scored stretches, beside payday buying, the CDB alone
  and the money paid in; picking a line opens the strategy. Below it, today's
  decisions and the paper record. It reads
  `machine.json`, built by `~/Projects/algotrading` (`scripts/machine/page.py`,
  run by the nightly `strategy-machine-paper` timer, which also pushes the file
  straight to the server's `static/`).
- `static/rules.html`: the earlier atlas rule search; reads `strategies.json`,
  `summary.json`, `btc.json` (`scripts/atlas/strategies.py`).

The data never enters this repo: `deploy.sh` copies it into `static/` at deploy
time.

Deploy (after landing on master; `.no-deploy` keeps the unified driver off it):

```sh
nix/hosts/mandragora-vps/compose/trade/deploy.sh
```

The palette follows `setbg` through `/api/theme`, proxied by `nginx.conf` to the
desktop bridge with a 204 fallback when the desktop sleeps (docs/design-system.md).

`static/directions.html` is the deck of five remixes of the race (cleaned up, head to head, twenty small
races, a story, a bar race) for a round-two choice. It reads `machine.json` like the page. Link one with
`#clean`, `#duel`, `#grid`, `#story` or `#bars`, and add `/phone` for the phone frame.
