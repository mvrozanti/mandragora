# `music.mvr.ac` — player, map, analyses

Three tabs in one public shell; music keeps playing across them.

| Tab | What it is |
|---|---|
| Player | the whole library, streamed as ~96 kb/s Opus and cached by a service worker, with a beat-driven visualizer |
| Map | every song as a dot, placed by how it sounds; hovering borrows the player for a preview, clicking keeps the song in it |
| Analyses | the old per-song essay, at `/analyses/` |

| Path | Auth | Backing |
|---|---|---|
| `/`, `/map/`, `/data/*`, `/clips/*`, `/shapes/*` | public | the shell, the map, the list, the 30 s previews, the beat shapes |
| `/songs/*` | Authelia | the full songs — the one thing kept behind login (distribution) |
| `/analyses/` | public | the essay visuals (transformative) |
| `/analyses/audio/*` | Authelia | full MP3s |
| `/api/theme` | public | desktop palette, `?colors=1`, for `theme.js` |
| `/emotion/*` | Authelia | prefix-stripped proxy to desktop `emotion-web` — must stay gated, it reaches the desktop and can spawn GPU jobs |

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
