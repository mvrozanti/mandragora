# `music.mvr.ac` — player, map, analyses

Three tabs in one login-gated shell; music keeps playing across them.

| Tab | What it is |
|---|---|
| Player | the whole library, streamed as ~96 kb/s Opus and cached by a service worker, with a beat-driven visualizer |
| Map | every song as a dot, placed by how it sounds |
| Analyses | the old per-song essay, at `/analyses/` |

| Path | Auth | Backing |
|---|---|---|
| `/` | Authelia | the shell (`static/`, this repo) |
| `/songs/*`, `/clips/*`, `/data/*`, `/shapes/*` | Authelia | built on the desktop, gitignored here |
| `/analyses/` | public | the essay visuals (transformative) |
| `/analyses/audio/*` | Authelia | full MP3s |
| `/api/theme` | public | desktop palette, for `theme.js` |
| `/emotion/*` | Authelia | prefix-stripped proxy to desktop `emotion-web` at `${MUSIC_UPSTREAM:-100.115.80.79:8094}` |

## Two things are deployed separately

- **The page** goes out with `mandragora-switch`, like any enrolled stack.
- **The library data** names every song, so it never enters this public repo.
  `~/Music/.emotion/map.sh` listens to new songs and rebuilds the map, the
  previews, the whole-song audio and the beat shapes; then
  `./publish.sh songs` sends them, and `./publish.sh analyses [slug…]` sends
  the essay bundles.

Songs listed in `~/Music/.emotion/blacklist.txt` (one filename per line) are
left out of the player, the map and the previews.

## Emotion upstream

- Desktop user service: `systemctl --user status emotion-web`, port `8094`
  (opened only on `tailscale0`)
- Source: `nix/modules/services/emotion-web.nix` + `nix/pkgs/emotion-web.nix`
  + `.local/share/emotion-web/{server.py,static/index.html}`

**WARNING:** `/emotion/*` is served through a prefix-stripping `handle_path`,
so emotion-web's UI must reference its API and assets with RELATIVE URLs
(`api/status`, `data/scores.csv`). Any absolute `/api/...` or `/data/...` URL
escapes the `/emotion/` mount and the page silently breaks behind the proxy
while still working on the desktop.
