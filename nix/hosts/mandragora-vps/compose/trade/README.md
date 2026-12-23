# `trade.mvr.ac` — the strategy machine

Static slot in the shape of `cv`: one nginx serves `./static/` at
`https://trade.${MVR_AC:-mvr.ac}`, behind Authelia (`two_factor`).

- `static/index.html`: BTC strategies. Today's call of the machine's 20 best strategies (hold BTC, stay out,
  or split), then one strategy at a time: BTC's price since 2012 with its time in BTC shaded and each buy and sell
  marked, its money in 2026 against buying every payday, its 20 four-year windows, and its rule in one sentence.
  Titles are short phrases cut from each rule's conditions ("Copper/gold ratio low · …"), written into the data by
  page.py; every strategy trades only BTC. It reads `machine.json`, built by `~/Projects/algotrading` (`scripts/machine/page.py`, run by the
  nightly `strategy-machine-paper` timer, which also pushes the file straight to the server's `static/`).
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

Test the page (synthetic data, no real amounts; needs happy-dom, see the file's header):
`node nix/hosts/mandragora-vps/compose/trade/test/page.test.mjs`
