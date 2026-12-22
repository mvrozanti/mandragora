# `music.mvr.ac` — player, map, analyses

Three tabs in one public shell; music keeps playing across them.

| Tab | What it is |
|---|---|
| Player | the whole library, each song streamed with its file's own sound data and never kept on the device, with a beat-driven visualizer |
| Map | every song as a dot, placed by how it sounds; hovering borrows the player for a preview, clicking keeps the song in it |
| Analyses | the old per-song essay, at `/analyses/` |

| Path | Auth | Backing |
|---|---|---|
| `/`, `/map/`, `/data/*`, `/clips/*`, `/shapes/*` | public | the shell, the map, the list, the 30 s previews, the beat shapes |
| `/songs/*` | public | the full songs — opened 2026-12-18: distribution is the point |
| `/analyses/` | public | the essay visuals (transformative); their sound is `/songs/*`, looked up in `/data/tracks.json` |
| `/api/theme` | public | desktop palette, `?colors=1`, for `theme.js` |
| `/emotion/*` | Authelia | prefix-stripped proxy to desktop `emotion-web` — must stay gated, it reaches the desktop and can spawn GPU jobs |

## Sound

Full songs are the original MP3 or AAC data, copied into an M4A wrapper and
never re-encoded. The wrapper is there for its exact index: jumping inside the
raw MP3s left the clock up to 1.3 s off the sound in Chrome and 9 s in Firefox,
and the visuals follow the clock. On a connection that cannot keep up the
player waits; there is no lower quality to fall back to. `/songs/*` and
`/clips/*` are sent `no-store`, and `sw.js` only removes the worker that used
to keep songs offline. Map previews are 64 kb/s Opus.

## Two things are deployed separately

- **The page** goes out with `mandragora-switch`, like any enrolled stack.
- **The library data** names every song, so it never enters this public repo.
  It publishes itself: the desktop user service `music-site-sync` runs whenever
  mpd rewrites its database, and every 30 minutes besides. It compares the
  live lists with mpd's and sends the difference, so the site always holds what
  mpd has. A new song is in the player within a minute; it joins the map once
  the graphics card is free, because the map needs it. To force a run:
  `systemctl --user start music-site-sync`. The essay bundles are still sent by
  hand with `./publish.sh analyses [slug…]`.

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
