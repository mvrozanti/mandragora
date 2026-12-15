# `music.mvr.ac` — song map

Every song in the library as a dot, placed by how it sounds. Hover a dot to
hear it and light up the artist; click it to see its 10 closest songs.

| Path | Backing |
|---|---|
| `/` | the page (`static/`, this repo) |
| `/data/map.json`, `/clips/*.ogg` | built on the desktop, gitignored here |
| `/api/theme` | desktop palette, for `theme.js` |
| `/emotion/*` | prefix-stripped proxy to the desktop `emotion-web` at `${MUSIC_UPSTREAM:-100.115.80.79:8094}` |

The whole host sits behind Authelia: the map lists the entire library, and the
previews are commercial music.

## Two things are deployed separately

- **The page** goes out with `mandragora-switch`, like any enrolled stack.
- **The map and previews** name every song, so they never enter this public
  repo. `~/Music/.emotion/map.sh` listens to new songs, rebuilds both, and runs
  `./publish.sh` to send them.

Songs listed in `~/Music/.emotion/blacklist.txt` (one filename per line) are
left out of the map, the neighbour lists and the previews.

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
