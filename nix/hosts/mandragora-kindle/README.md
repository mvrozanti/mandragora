# `mandragora-kindle` — the Paperwhite as a host

A Kindle Paperwhite 12th gen (PW6, armhf, firmware 5.19.6), jailbroken with Véra
on 2026-09-12, running as a tailnet node. Everything the device needs beyond the
jailbreak itself lives in this directory and is shipped with `kindle-push`.

```
ssh root@100.80.53.92          # tailscale ssh, from anywhere
ssh -p 2223 root@<lan-ip>      # key-only dropbear, LAN fallback
```

## Layout on device

```
/mnt/us/mandragora/
├── bin/         tailscaled, tailscale (upstream armhf static), dropbear, dropbearkey
├── rc/          start.sh, install.sh, mandragora.conf, authorized_keys
├── scriptlets/  mandragora-*.sh — copied into /mnt/us/documents to become tiles
├── art/         e-ink-ready PNGs pushed by kindle-art
├── icons/       quick-action icons for the KOReader plugin
├── state/       tailscaled.state, dropbear host key, portrait.last
└── log/         start.log, dropbear.log, tailscaled.log
/mnt/us/koreader/plugins/mandragora.koplugin/    SimpleUI quick actions
/etc/upstart/mandragora.conf                      boot job (the one rootfs file)
```

## Boot persistence — the part that took the longest

The jailbreak's own `kmc.conf` runs `/mnt/us/emergency.sh` at `framework_ready`
and then `return 0`, **skipping every one of its own fixups** (gandalf setuid,
KMC permissions, chattr). It is an escape hatch, not a user hook. `RUNME.sh` is a
manual `;log runme` trigger, not boot. So there is no user boot hook and we ship
our own upstart job.

Two traps cost real time and are worth stating:

1. **`/mnt/us` is not mounted at `framework_ready`.** A `start.sh` that touches it
   immediately does nothing and logs nothing. `start.sh` waits up to 180 s for
   `bin/tailscaled` to appear before doing anything.
2. **Upstart kills a `pre-start` that blocks.** The wait above cannot happen inside
   the job, so `mandragora.conf` `setsid`s `start.sh` into the background and
   returns immediately. A `pre-start` that waits is a job that silently never ran.

`install.sh` writes the job the way the hotfix writes its own: `mntroot rw` → `cp`
→ `chmod 0664` → `chattr +i` → `mntroot ro`. Removing it is `chattr -i` then `rm`.

## Other device facts worth not rediscovering

- **root's home is `/tmp/root`**, not `/root`, and `/tmp` is wiped every boot — so
  `start.sh` recreates `~/.ssh/authorized_keys` on each start. Dropbear also refuses
  a home that is group-writable, and `/tmp/root` ships as `drwxrws---`; `start.sh`
  strips the group write bit.
- **The rootfs is read-only** outside `mntroot rw`.
- **MTP is unreliable for writes.** The FUSE mount cannot `mkdir`, `aft-mtp-cli` puts
  fail silently, and MTP is served by the stock UI so it vanishes when KOReader is
  foreground. Use SSH for everything.
- **Dropbear here has no `scp`/sftp-server.** Copy with `ssh host 'cat > path'`.
  KOReader's bundled dropbear does ship sftp, which is why `scp` works on 2222 only.
- **FBInk is at `/var/local/kmc/bin/fbink`**, version 1.25.0 with `Image=Yes`.
  `--eval` segfaults on this build; printing and `--image` are fine. Never rely on
  fbink for screenshots.
- **Screenshots come from `/dev/fb0`**: `virtual_size 1272,3392`, stride 1272, 8 bpp
  — two pages of `1272×1696`, **all of which is drawable**, 8-bit grayscale. Page 0 is
  live and page 1 reads as uniform; pick the non-uniform page rather than assuming.
  `dd if=/dev/fb0 bs=1272 count=3392 | gzip -1` is ~470 KB and under a second.
- **Battery** is `/sys/class/power_supply/bd71827_bat/capacity`; AC is `bd71827_ac/online`.

## Scriptlets

Any `.sh` in `/mnt/us/documents` is indexed as a library item by the jailbreak's
`sh_integration`. The header controls how it appears:

```sh
#!/bin/sh
# Name: mandragora ▸ portrait
# Author: mandragora
# Icon: data:image/png;base64,…
```

- `mandragora-status.sh` — FBInk overlay: firmware, wlan, tailnet, battery, daemons.
- `mandragora-portrait.sh` — legacy tier-1 draw of the next image from `art/`.
  Superseded by the Portrait KOReader widget; kept for the stock-UI tile.
- `mandragora-dash.sh` — draws `dash/latest.png` full-screen. See Dashboard below.

## KOReader plugin

`mandragora.koplugin` registers the scriptlets as **SimpleUI quick actions** through
SimpleUI's public `QA.register{ id, label, icon, execute }` API, so they appear as
tiles in the home screen's action row rather than only as items in the book list.
Plugin load order is not guaranteed, so it retries the lookup for ten seconds before
giving up.

## Dashboard

The Dash tile is a **KOReader widget that pulls its own data**. It queries
VictoriaMetrics directly over the tailnet and draws native widgets; nothing is
rendered on the desktop and nothing is pushed to the device.

- `koplugin/mandragora.koplugin/dash.lua` — a full-screen `InputContainer` whose
  child paints straight into the blitbuffer. One `curl` through the HTTP proxy
  (`localhost:1056`) fetches all 25 series in a single query — about 3.5 KB —
  parsed with KOReader's bundled `json`. Re-fetches every 30 s on a `UIManager`
  timer, `partial` refresh each tick and a `full` every eighth to clear
  accumulated ghosting. Tap re-fetches now; double-tap or a vertical swipe
  closes. When VictoriaMetrics is unreachable the footer reads
  `stale - <reason>` and the last good numbers stay on screen.

The single query is one selector with a `mountpoint=~"/|"` filter — the empty
alternative matters, because in PromQL an absent label matches the empty string,
so that one filter narrows the filesystem series to `/` while leaving every
non-filesystem metric untouched. Without it the same query returns 85 series of
mostly bind-mount noise instead of 25.

Two traps this went through, both worth not repeating:

- **Never draw with FBInk from inside a KOReader session.** The first version was
  a scriptlet that wrote `/dev/fb0` directly. KOReader does not know the screen
  changed, so its next repaint — a clock tick, a quote refresh, any partial
  update — stamps its widgets back on top of the image. Everything must go
  through KOReader widgets. `Status` still has this defect.
- **KOReader font sizes are not pixels.** `Font:getFace(name, size)` scales by
  screen DPI, so a "size 62" face is far larger than 62 px on this 300 dpi panel.
  Laying out from assumed pixel heights put every element on top of the next.
  Positions now come from measured `TextWidget:getSize()`, and the wordmark
  auto-shrinks until it fits its share of the width.

`dash/render.py` and `.local/bin/kindle-dash.sh` are the older server-side
renderer — a Pillow layout engine producing a `1272x1696` greyscale PNG, still
useful for a pushed still (a desk frame, a screensaver) but no longer what the
tile uses.

The `kindle_*` series come from the scrape job in `nix/modules/core/monitoring-metrics.nix`; see the panel README for how
`/metrics` is gated to the tailnet and why polling has a pause switch.

## Music — the MPD screen and its spectrum analyser

`mpd.lua` is the one widget here that does not compose KOReader widgets. It
subclasses `InputContainer` for gestures and lifecycle but implements
`paintTo` itself, drawing straight into the screen `BlitBuffer` with
`paintRect` / `hatchRect` / `RenderText`. That is deliberate: composing
`VerticalGroup`s gets you a KOReader dialog, and this screen wants the
dashboard's register — hairline rules, tracked small-caps labels, inverted
tags, meter bars — which needs pixel control. Layout is declared once in
`layout()` against the panel's real `1272×1696` grid and scaled from there,
and font sizes are requested in true pixels by dividing out
`Screen:scaleBySize`, so nothing depends on the emulator's DPI matching the
device's.

Type is `DroidSansMono` for every technical string (labels, numerals, chips,
tags) and `NotoSans-Bold` for the track title — both already on the device,
no font shipped. Ink is four values only: black, white, `0x60` for secondary
text and `0xAA` for tertiary, which is the same palette `dash/render.py`
uses and which survives the panel's 16 levels.

### Where the audio comes from

The Kindle is an MPD *client*, so it cannot read the server's fifo, and an
FFT on this CPU at 5 Hz is not free. The work happens on the desktop:

- `vis/server.py`, run as `mandragora-mpd-vis`
  (`nix/modules/services/mpd-vis.nix`), opens `/tmp/mpd-kindle.fifo` — its
  own `audio_output { type "fifo" }` block in `.config/mpd/mpd.conf`, never
  the one ncmpcpp reads, because a fifo gives each byte to one reader —
  non-blocking, takes 2048-frame Hann-windowed FFTs, folds the bins into 48
  log-spaced bands from 35 Hz to 16.5 kHz, applies a +5 dB/octave tilt so
  music's pink slope does not leave the top half of the panel dead, and
  normalises against a decaying AGC ceiling.
- The wire format is one line per frame: `F`, a state character, 48 bytes of
  bar height and 48 of peak height, each byte `value + 48`. 98 bytes at
  10 Hz is under a kilobyte a second, and the client decodes it with
  `line:byte(i) - 48` — no parsing.
- The state character is the honesty valve. `L` means PCM is actually
  flowing, `S` means the fifo is open but silent, `X` means it is not
  readable at all. The widget never fakes motion from elapsed time or
  bitrate: no feed means a flat meter, a boxed reason, and `NO FEED` in the
  corner.
- The same connection answers `COVER <size>`, which pulls the embedded
  picture out of MPD with `readpicture`/`albumart`, greyscales it, applies
  the same sigmoidal contrast and Floyd–Steinberg-to-16-levels treatment
  `kindle-art` uses, and returns a PNG the device only has to blit.

The helper listens on `6612` and the firewall opens it on `enp8s0` beside
MPD's own `6600`, because both are reached over the LAN for the reason in
the networking section below.

### Ghosting

A visualiser on e-ink lives or dies on this. Three rules:

1. **Only the visualiser's bounding box ever repaints.** The header, cover,
   metadata and transport are painted once and left alone;
   `paintTo` dispatches on a zone so a frame redraws roughly a third of the
   screen's pixels, not all of them.
2. **Everything inside that box is pure black or pure white** — the bars,
   the peak caps, the dotted gridlines, the scrubber, the times. Nothing
   grey crosses the line, because the box refreshes with `a2`, a 2-level
   waveform that would dither anything in between into noise. The grey
   section labels sit deliberately just outside the box.
3. **Every `vis_gc16_frames` frames that box gets a `full` refresh
   instead** — one localised GC16 flash, ten seconds apart at the defaults,
   which clears the residue A2 leaves behind. Closing the widget or losing
   the feed forces one immediately so no ghost outlives the screen.

Bars are drawn as stacked segments rather than solid columns, which is both
the right idiom for a meter and a way to put roughly half as much ink on the
panel per frame.

### Touch

Whole-screen `paintTo` means whole-screen hit-testing: `paintAll` records
rectangles into `self.hits` as it draws, and `onTap` walks them. Transport
buttons invert on press with a `fast` refresh before the command goes out,
tapping the scrubber seeks, tapping the spectrum toggles the analyser off
(and with it the polling and the radio), and double-tap or a vertical swipe
leaves — the same exit as `portrait` and `dash`.

### Search

`SEARCH` in the transport row swaps the whole widget into a second mode
rather than opening a sub-window: a KOReader `InputDialog` takes the query
from the on-screen keyboard (there is no hardware one), and the answer to
`search any "<term>" window 0:41` is drawn with the same hairlines and
tracked labels as the player, ten results to a page. Tapping a row runs
`addid` then `playid` on the returned id — appending and jumping straight to
it, so nothing about the existing queue is disturbed — and drops back to the
player. `BACK`, a double-tap or a vertical swipe also come back; only from
the player do those close the widget.

Two details are easy to get wrong. **MPD's quoting is its own**: inside a
double-quoted argument only `"` and `\` are escaped, each with a backslash,
and `mpdQuote` does exactly that — the library here holds paths with quotes
in them, so a shell-style quoter silently returns nothing. And **the
visualiser must be off the wire while the list is up**: entering search
closes the vis socket and short-circuits `tick`, because an A2 repaint of
the spectrum's bounding box would land in the middle of the results.

Results are capped at 40. The window asks for 41 so an over-long match set
is detectable, and the count line then says `CAPPED AT 40` instead of
pretending the library agreed.

### Mode flags and volume

`RPT` / `RND` / `SGL` are drawn glyphs, not letters: two parallel arrows
running opposite ways for repeat, the same two arrows crossed for random, and
one arrow stopped by a wall for single — which is what `single` actually does
when `repeat` is off. Each is still underlined with a hairline when MPD
reports it on and drawn in `INK_FAINT` when off.

They are blitbuffer primitives rather than SVGs for two reasons. The whole
state affordance is that one colour swap, and an `ImageWidget` cannot recolour
a file — SVGs would mean shipping two per mode. And the box is 36×28: the
first attempt here drew the conventional loop-with-an-arrowhead and it read as
a blob, because an arrowhead large enough to see is half the icon's height at
that size. Anything with interior detail loses; only whole-silhouette
differences survive, which is why the three glyphs differ in shape rather
than in ornament.

Volume is opt-in — `volume_buttons` in `mpd.conf`, default false. With it off
the `VOL +`/`VOL -` buttons and the `VOL nn%` header flag are both gone and
the remaining buttons widen to fill the row.

Configuration is `/mnt/us/mandragora/mpd.conf`, seeded from the
`mpd.conf.example` that `kindle-push` ships beside it and never overwritten
after that; see that file for every key and why each default is what it is.

## The device has no tailnet route for ordinary sockets

`tailscaled` runs `--tun=userspace-networking`, which creates **no network
interface**: `ip route` has nothing for `100.64.0.0/10`. Only the `tailscale` CLI
can reach peers, through tailscaled's own IPC. Everything else — LuaSocket,
busybox `nc`, `ping`, `wget` — fails identically. Proof, from the device:

```
nc -w3 100.115.80.79 6600     → Connection timed out
ping 100.115.80.79            → 100% loss
tailscale ping 100.115.80.79  → 9ms, direct
tailscale nc  100.115.80.79 6600 → full MPD reply
```

This is why `start.sh` also passes `--socks5-server=localhost:1055` and
`--outbound-http-proxy-listen=localhost:1056`. With those, ordinary clients reach
the tailnet through a proxy:

```sh
http_proxy=http://localhost:1056 wget -O- http://100.84.78.83:9100/metrics   # works
ALL_PROXY=socks5://localhost:1055 <client>                                    # works
```

**Anything on-device that wants to reach the VPS or the desktop must go through
one of those two ports.** `mandragora-sync.sh` in the backlog is the obvious
case — "pull art from `kindle.mvr.ac`" cannot work as a plain fetch. Note that
`kindle.mvr.ac` resolves to the *public* IP from the device, which is not a
tailnet destination, so the proxy returns 502 for it; use the tailnet address.

Kernel TUN mode would remove the need for the proxies entirely and `/dev/net/tun`
does exist here, but userspace mode is what is known to work on this device and
the proxies are additive and free.

### Why the MPD ports are opened on `enp8s0`, not `tailscale0`

Everything else the desktop serves is firewalled to `tailscale0`. MPD is the
deliberate exception, and it looks wrong on purpose:

```nix
networking.firewall.interfaces.enp8s0.allowedTCPPorts = [ 6600 ];   # core/security.nix, MPD
networking.firewall.interfaces.enp8s0.allowedTCPPorts = [ 6612 ];   # services/mpd-vis.nix
networking.firewall.interfaces.enp8s0.allowedTCPPorts = [ 6613 ];   # services/chess-engine.nix
```

All three, and for the same reason — `mandragora-mpd-vis` and
`mandragora-chess-engine` are reached by the same LuaSocket in the same
plugin, so their ports have to sit on the same interface as MPD's. The three
rules live in different modules and merge.

The Kindle talks to MPD with plain LuaSocket from inside KOReader, and by the
section above a plain socket on this device has no route to the tailnet. Only
the LAN address works, so the LAN interface is the one that has to be open.
Teaching the widgets to speak through the SOCKS proxy is the fix that would let
this move to `tailscale0`; until then, moving it would close the port where the
device can reach it and open it where it cannot.

This has already been filed as a bug once by someone pattern-matching against
the other modules. It is not one.

## Weather

Now and five days. `mandragora-weather` on the desktop holds the OpenWeatherMap
key and answers on the LAN; the device never sees the key and never talks to the
internet.

The key is the one already in sops as `weather/api_key`, reused rather than
added — the module passes `config.sops.secrets."weather/api_key".path` to the
service as a file path, so the value is read by the service at runtime and never
appears in the repo, the store, or a log.

Cached for 15 minutes, which is far longer than the quote cache because weather
does not move and the free tier is rate limited. Protocol: `PING`, `NOW`,
`REFRESH`. The forecast endpoint returns three-hour steps, so the server buckets
them by local day and takes each day's true min and max plus its most common
description.

## Agenda

The next two weeks of the calendar, read-only. `mandragora-agenda` on the
desktop (`agenda/server.py`, module `nix/modules/services/kindle-agenda.nix`,
port 6616 on the LAN interface like weather) runs `khal list` over the
calendars that `calendar-sync` keeps in `~/.local/share/calendars/` and answers
from a one-minute cache; the device holds no account and no token. What syncs
those calendars and how the accounts sign in: [`docs/calendar.md`](../../../docs/calendar.md).

Protocol: `PING`, `NOW`, `REFRESH`. The answer is `SYNC <seconds|never>` (the
age of the last successful sync, so a stale agenda says so in its header), then
`DAY<tab>date<tab>label` and `E<tab>start<tab>end<tab>calendar<tab>title<tab>location`
lines, `MORE <n>` when the server cut the list, `END`. The widget draws what
fits and counts the rest in the footer. Tap refreshes, double tap or a vertical
swipe leaves.

## Notes

`kindle-sync notes` mirrors the `.md` and `.txt` files of `~/Documents/notes`
into `/mnt/us/documents/notes`,
where KOReader's file browser opens them. One way: a note deleted on the
desktop is deleted on the device, hidden directories never travel, and
KOReader's `.sdr` sidecars are left alone. `kindle-sync-watch` runs it when
the folder changes.

## Camera

The Camera tile shows the phone's DroidCam feed. The phone is a tailnet node, so
nothing here touches the LAN or the public net.

```
phone (DroidCam MJPEG :4747) ──tailnet──▶ desktop kindle-cam :6686 ──tailnet──▶ Kindle
```

The device has no ffmpeg, no python and 956 MB of RAM, so **all** transcoding is
on the desktop. `kindle-cam` keeps one persistent ffmpeg decoding the source and
holds the newest complete JPEG in memory — already scaled, padded and greyscaled
to exactly `1272x1696`. `GET /frame.jpg` is therefore one ready-to-blit image and
`camera.lua` does no image work beyond handing the file to `ImageWidget`. Keeping
the frame in memory rather than on disk is what stops a reader getting a torn
half-written JPEG.

It fetches over `http_proxy=localhost:1056`, per the section above — deliberately
**not** LuaSocket, which is why this port sits on `tailscale0` and not on
`enp8s0` the way MPD's has to. A frame round trip measures ~39 ms, so the
limiting factor is e-ink refresh and JPEG decode, never the network.

Two details are load-bearing and easy to regress:

- **`file_do_cache = false`.** `ImageWidget` caches by filename, and the feed
  reuses filenames forever. With caching left on, the first frame is the only
  frame you ever see.
- **Frames alternate between two paths** (`/tmp/mandragora-cam-a.jpg` and
  `-b.jpg`) so a fetch never overwrites the file the widget is currently
  displaying.

Tap cycles `live` (0.6 s) → `2s` → `10s` → `hold`, and every eighth draw is a
`full` refresh to clear ghosting. The cadence is a tap rather than a constant
because a live feed is the exact opposite of the "wake rarely, draw once, sleep"
rule the rest of the device follows — at `live` this is the most expensive thing
the Kindle can do, and `hold` freezes the last frame at zero cost.

`KINDLE_CAM_SOURCE` accepts a URL, a `/dev/video*` node or an lavfi pattern; the
last is how the pipeline is testable with the phone switched off:

```sh
curl -s 100.115.80.79:6686/status                      # frames, age, live, error
KINDLE_CAM_SOURCE="testsrc2=size=1280x720:rate=10"     # synthetic feed
```

The service is `tailscale0`-only and deliberately has **no hub tile**: it is a
live camera in the house, and `hub.mvr.ac` is public.

## Markets

Sixteen instruments as candlestick charts. The chart is the app: it opens on one
instrument full screen, and the overview is a deliberate second step rather than
the home view — the **chart deck**, chosen from a direction deck over four
alternatives.

```
full screen        symbol · name · price · change
                   candles · 1W / 1M / 3M / 6M · price scale
                   O H L C for the latest bar
                   marker rail · all sixteen
grid               4x4 of the same charts, tap one to open it
```

| gesture | does |
|---|---|
| tap a marker | jump to that instrument |
| swipe east / west | page to the previous or next |
| tap a range | redraw from bars already cached on device |
| tap **all sixteen** | zoom out to the grid; tap a chart to come back |
| tap the chart | force a refresh |
| double-tap, swipe north / south | close |

The four gridlines carry a price on the right. They were drawn in `COLOR_GRAY_E`
(0xEE) and unlabelled, which on this panel is chart furniture you cannot read a
value off and can barely see; they are `COLOR_LIGHT_GRAY` now, and the inactive
marker rail moved from 0xCC to `COLOR_GRAY` for the same reason.

**Candles are greyscale, which is the point.** Hollow body up, filled body down —
the Japanese convention, the one charting idiom designed for ink on paper, and
the only one that survives a panel with no colour. A bar whose open and close are
equal draws as a **doji tick**: a hollow body three pixels high is white on white
and vanishes, which is exactly what happened on the first pass. It matters
because `CNY=X` returns 99 flat bars out of 130.

**A candle body is clamped to 5-26 px.** Below five the hollow body loses its
interior to the two border strokes and an up day is indistinguishable from a down
day — which is what 6M (130 bars across 1204 px) and every cell of the grid looked
like. Above twenty-six the 1W view draws seven 106 px slabs that read as a bar
chart. The border stroke scales with the body and drops to 1 px rather than let
the interior close up.

**Candles cost nothing extra.** Yahoo's chart endpoint already returns OHLC in the
response the quote is read from, and all nine crypto resolve there too
(`HYPE32196-USD`, `UNI7083-USD`). So the server dropped CoinGecko and reads
`indicators.quote` from a call it was already making — one source, one rate
limit, sixteen instruments.

Protocol: `PING`, `QUOTES`, `REFRESH`, and `CANDLES <key|ALL> <n>`. Every reply
path ends in `END`, including `PONG` and every `ERR` — a client that reads until
the terminator would otherwise hang for its whole timeout on any of them.

The device pulls 130 bars once per instrument and slices ranges locally, so
changing 1W to 6M is a repaint with no round trip. The grid pulls 30 bars for all
sixteen in one request, and a 30-bar reply never evicts a 130-bar series — it did
once, which silently reduced every chart to 30 bars after the first visit to the
grid while the range button still read `6M`.

`REFRESH` fans the sixteen symbols out across a thread pool rather than walking
them in series: measured on this machine, 16.4 s became 2.3 s. The fetch no longer
holds the cache lock, so a concurrent `CANDLES` is answered from cache instead of
queueing behind the network, and a forced refresh inside `TICKER_FORCE_FLOOR`
(15 s) of the last one is served from cache — a stray tap cannot walk the device
into a multi-second stall.

## Chess

Playing a real game against the engine. The board, the rules and the touch
handling live on the device; the engine does not — `stockfish` runs on the
desktop as `mandragora-chess-engine` and answers over the LAN for the same
reason MPD does.

Piece art is twelve SVGs in `chess/pieces/`, drawn in the icon set's idiom
and pushed to `/mnt/us/mandragora/chess/pieces/`. White pieces are outlined,
black are filled; detail strokes *inside* a black body are white, but anything
sitting outside the silhouette — the king's cross — stays black or it vanishes
against the page.

### The rules

`koplugin/mandragora.koplugin/chess/rules.lua` is a self-contained rules engine:
no drawing, no sockets, no KOReader imports, Lua 5.1 only. Full legality —
castling through and into attacked squares, en passant that would expose your
own king, promotion, the fifty-move rule, insufficient material, threefold
repetition.

Correctness is not asserted, it is measured. `chess/perft.lua` walks the five
standard perft positions and compares node counts against the published values;
every one matches exactly, to depth 5 where those are published:

```
startpos  d5  4865609    kiwipete  d4  4085603    position 3  d5   674624
position 4  d4   422333    position 5  d4  2103487
```

An off-by-one node count is a rules bug that reaches the player as an illegal
move, so this is the gate: if perft does not match, the engine is wrong no
matter how right it looks. Startpos depth 3 takes 2.8 ms on the desktop, which
leaves plenty of headroom for the same work behind a tap on the device.

A move repaints only the squares it touched. The MPD visualiser uses A2 for its
spectrum, and that is wrong here: A2 is two-level, so it would flatten the grey
dark squares to white. A move is rare enough to afford a proper partial refresh
of a small region.

### The engine service

The device is never getting its own engine: Stockfish on this CPU is either
unusably weak or unusably slow, and the binary would have to be carried across
every firmware reset. So the device keeps the game and asks the desktop every
question that needs search.

`chess/server.py`, run as `mandragora-chess-engine`
(`nix/modules/services/chess-engine.nix`), is what answers. It holds **one**
Stockfish process for the lifetime of the unit — spawning one costs more than
most of the searches it will be asked to run — behind a mutex, so concurrent
clients queue rather than fork engines. If the engine dies, the next request
respawns it and retries once; a second failure answers `ERR` rather than
hanging.

### Protocol

Plain TCP on `6613`, ASCII, **one line in, one line out**, `\n`-terminated.
The connection is a session: issue as many requests as you like on it, and
close it with `QUIT` or just hang up. Idle connections are dropped after five
minutes.

```
PING                                   →  PONG
BESTMOVE <skill> <movetime_ms> <fen>   →  MOVE <uci>   |  MOVE none
EVAL <movetime_ms> <fen>               →  CP <cp>      |  MATE <n>
QUIT                                   →  (server closes)
```

Anything malformed comes back as a single `ERR <reason>` line, never a hang
and never a dropped connection — the device can log it and carry on.

**Framing: the FEN goes last, and it is the entire rest of the line.** A FEN
contains spaces, so it cannot sit in the middle of a positional argument list
without a quoting rule, and a quoting rule is one more thing for LuaSocket to
get wrong. Putting it last removes the problem instead of solving it: the
verb's fixed arguments are read off the front by count, and everything after
them is the FEN verbatim — no quoting, no escaping, no delimiter. It also
means a short FEN works: only the placement and side-to-move fields are
required, so `… 8/8/… w` parses as happily as the full six-field form. This is
why the argument order is *skill then movetime then FEN* rather than the
FEN-first ordering a reader might expect.

The rest of the rules:

- `<skill>` is Stockfish's own `Skill Level`, `0`–`20`, and is **clamped**
  into that range rather than rejected. `EVAL` always searches at 20 — an
  evaluation deliberately weakened is worse than no evaluation.
- `<movetime_ms>` is clamped to `10 … CHESS_ENGINE_MAX_MOVETIME` (5000 by
  default). `0` means "server's default" (`CHESS_ENGINE_DEFAULT_MOVETIME`,
  1000). Both clamps exist so a typo on the device cannot pin a core.
- `MOVE none` is the honest answer for checkmate and stalemate — Stockfish's
  `bestmove (none)`. The client must not treat it as an error.
- `CP` is centipawns **from the side to move's point of view**, not White's;
  `MATE <n>` is mate in `n` for the side to move, negative when the side to
  move is the one being mated. `MATE 0` means the side to move is already
  checkmated.
- Searches finish early when the position is resolved, so a mate-in-one comes
  back in milliseconds regardless of the movetime asked for.

Every knob is an environment variable set by the module: `CHESS_ENGINE_BIN`
(the Stockfish path, wired to `pkgs.stockfish` — never a hardcoded store
path), `_BIND`, `_PORT`, `_DEFAULT_MOVETIME`, `_MAX_MOVETIME`, `_THREADS`,
`_HASH`.

The port sits on `enp8s0` for exactly the reason the MPD ports do; read the
section above before deciding it belongs on `tailscale0`.

## The framework status bar

Amazon's own status bar repaints on its own minute tick over whatever KOReader
last drew, so it crept onto Portrait's art and forced the dashboard's header
40px down. It is redundant here — SimpleUI draws its own clock, wifi and
battery — and the two are told apart by format: **12-hour is the framework,
24-hour is SimpleUI**. Seeing `2:54 PM` on a full-screen widget is the tell.

`start.sh` hides it at boot through the one property the framework exposes:

```sh
lipc-set-prop com.lab126.pillow disableEnablePillow \
  '{"clientId":"mandragora","pillowId":"default_status_bar","hide":true}'
```

Two honest caveats. **Passing `hide:false` did not bring it back** in testing —
the bar stayed gone across a minute tick — so treat this as one-way within a
session; a reboot restores it, and `start.sh` then hides it again. And the call
is guarded: if `lipc-set-prop` is missing or fails, boot carries on and says so
in the log rather than failing.

## Getting out of things

The device has three ways back to the home screen, and which one applies depends
on where you are:

| where | way out |
|---|---|
| **open book** | **tap the top-left corner**, or long-press the **bottom-right corner** (the plugin's own zone), or tap the top → the **folder icon**, second from the right |
| **file browser** | **tap the top-left corner**, or the bottom bar's **Home** — the house, third of five |
| **portrait / mpd widget** | double-tap, or swipe up/down |

The bottom bar's first tab is labelled *Library* but its internal id is `home`,
and the one labelled *Home* is `homescreen` — SimpleUI's own naming, and the
easiest thing to misread when reading `sui_settings.lua`.

The top-left **tap** is bound in `gestures.lua` to SimpleUI's own
`simpleui_go_homescreen` action, in both reader and file-browser modes. It has
to be that action and not KOReader's `filemanager`: the latter fires the `Home`
event, which is a no-op when you are already in the file browser and can never
reach SimpleUI's home screen, since that is a different screen SimpleUI draws.
Beware that the corner sits inside `DSWIPE_ZONE_LEFT_EDGE`, the full-height
left-hand column — so a *tap* there goes home while a *swipe down* dims the
frontlight.

The bottom-right corner gesture is registered by `mandragora.koplugin` itself rather than
bound through KOReader's Gestures plugin, and it is **reader-only on purpose**.
SimpleUI puts a full-width `hold` zone on both its top bar and its nav bar
(`sui_topbar.lua`, `sui_bottombar.lua`) — a long-press anywhere on either opens
SimpleUI's settings — so a corner-hold in the file browser would fight it. In the
reader those bars do not exist, and the zone overrides `readerhighlight_hold` and
`readerfooter_hold`, which is exactly what KOReader's own corner gestures do.

## SimpleUI layout

The home-screen rows are declared in `simpleui/layout.conf` — one line per
quick-action row, ids separated by spaces — and applied with `kindle-layout`:

```
mandragora_portrait mandragora_dash mandragora_mpd mandragora_status
continue bookmark_browser random_document stats_calendar frontlight
```

`kindle-layout` stops KOReader first, because SimpleUI holds its settings in
memory and rewrites the file on exit, so an edit underneath a running KOReader is
silently clobbered. It patches **only** the `*_items` blocks, leaving every other
setting the device has accumulated alone, checks the result parses as Lua, and
restores its backup if it does not.

It discovers the row instance ids positionally rather than hard-coding them.
SimpleUI names rows with generated hashes (`quick_actions_row_248e20`) that differ
on every install, so the rows themselves must already exist — add them in
SimpleUI's settings first, then `kindle-layout` fills them. That is the one manual
step a fresh device still needs.

`simpleui/sui_settings.reference.lua` is a snapshot of the whole settings file
from 2026-09-12, kept as a record of what the working configuration looked like
rather than as something any script applies.

## Editing a widget takes effect on the next open

`openWidget` clears `package.loaded[name]` before requiring, so pushing a widget
file and reopening its tile is enough — no KOReader restart.

This was not obvious and cost real time: KOReader caches modules, so a widget
you had already opened kept running the old code after `kindle-push`. The
symptom is the worst kind — the file on the device is demonstrably correct, and
the screen demonstrably is not. Weather's condition icons "did not work" for an
entire round of debugging for exactly this reason, and the icons were fine.

The exception is `main.lua` itself, which is the plugin KOReader loads at
startup. Changing the action list, the tile set or `openWidget` still needs a
restart.

## Weather icons

Eleven SVGs in `weather/icons/`, mapped from OpenWeatherMap's condition codes in
`ICON_FOR`. Day and night differ only where it is visible — a sun or a crescent
behind the cloud — so `03n` and `03d` share one drawing.

A forecast row uses the **most common** code across that day's three-hour steps,
with night codes folded into their day equivalents, so a row labelled Wed is
never lit by whatever the 3am step happened to be.

## KOReader settings we own

`kindle-settings` patches a handful of keys in `settings.reader.lua` and leaves
everything else alone. It stops KOReader first, because SimpleUI and KOReader
both rewrite that file on exit, then checks the result still parses as Lua and
rolls back if it does not. It is idempotent — running it twice changes nothing.

| key | value | why |
|---|---|---|
| `screensaver_type` | `random_image` | see below |
| `screensaver_dir` | `/mnt/us/mandragora/art` | the 823 synced wallpapers |
| `screensaver_show_message` | `false` | this is what printed "Sleeping" |
| `home_dir` | `/mnt/us/documents/library/books` | where **Library** opens |
| `lastdir` | same | where the browser starts on a cold boot |

`home_dir` is the one SimpleUI reads to decide what the Library tab means
(`sui_patches.lua` normalises it and resolves the active tab against it), so
setting it is what makes Library land on the books rather than on `/mnt/us`.
It was never set at all, which is why Library opened at the filesystem root.

## Lock screen

Two candidate layers can paint what shows when the device locks: Amazon's own
`blanket` framework, and KOReader's own screensaver. Only one of them actually
runs here. SimpleUI *is* a KOReader distribution — the home screen, Portrait,
Dash and MPD are all KOReader widgets — so KOReader is always the foreground
app and always owns suspend. `koreader.sh` starts its own
`lipc-wait-event -m -s 0 com.lab126.powerd goingToScreenSaver outOfScreenSaver
exitingScreenSaver charging notCharging wakeupFromSuspend readyToSuspend`, and
`frontend/ui/screensaver.lua` is what paints the lock frame in response.
`blanket`'s `screensaver` module (`/usr/lib/blanket/screensaver.so`, images at
`/usr/share/blanket/screensaver/bg_ss*.png`, state in
`/var/local/blanket/screensaver/last_ss`) is still running as a framework
process, but with KOReader always in front it never gets the chance to paint —
confirmed on-device, not assumed. It does read a `/var/local/custom_screensavers`
override directory if one is ever created, which is the hook to reach for if
KOReader is ever *not* the foreground app on this device; it does not exist
today and nothing here creates it.

"Sleeping" is KOReader's own `Screensaver.default_screensaver_message`, shown
because the shipped defaults are `screensaver_type = "disable"` with
`screensaver_show_message = true`. `kindle-settings` patches
`settings.reader.lua` to `screensaver_type = "random_image"`,
`screensaver_dir = "/mnt/us/mandragora/art"` and `screensaver_show_message =
false`, so the lock screen holds one of the 823 e-ink images instead — with
the radio and CPU off, exactly as cheap as the portrait it borrows from.

While the **Portrait** widget is open it pins the lock screen to the image it is
currently showing rather than drawing a random one: the widget writes
`screensaver_type = "document_cover"` and points `screensaver_document_cover` at
the current file, and restores the previous `screensaver_type` when it is
dismissed. Because the lock frame reads those keys fresh on every suspend (see
`intoScreenSaver` in `device/kindle/device.lua`), the pin is picked up on the
very next lock with no restart, and it follows taps to shuffle.

KOReader loads `settings.reader.lua` once into memory and holds it for its
whole run, writing the in-memory copy back over any on-disk edit whenever it
next flushes — so, like `kindle-layout`, `kindle-settings` stops KOReader
first, backs up the file to
`/mnt/us/mandragora/state/settings.reader.pre-lockscreen.lua`, patches only
the `screensaver_*` keys, checks the result parses as Lua, and restarts
KOReader itself. **That restart is real and immediate** — run
`kindle-settings` when the device isn't mid-page. It is the one manual step
a fresh device still needs after `kindle-push`; nothing here restarts KOReader
on its own.

## Library and wallpaper sync

Books and wallpapers reach the device by themselves; there is no Sync tile and
nothing to run by hand.

- `.local/bin/kindle-sync.sh` — diffs a local manifest against the device by
  path and size and tars across only what is missing, so the library reconciles
  incrementally rather than re-pushing every time. Refuses to push if the device
  would drop below a free-space floor, and exits 0 quietly when the device is
  unreachable, which is its normal state.
- `.local/bin/kindle-sync-watch.sh` — an inotify loop over
  `~/Documents/library/books` and `~/Pictures/wllpps`, debounced so unpacking a
  folder of books is one sync and not forty. **Not** a `systemd.path` unit:
  those do not watch recursively, so every book in a subdirectory would be
  missed.
- `nix/modules/desktop/kindle-sync.nix` — the user service, plus a 30-minute
  timer that reconciles whatever changed while the device was asleep.

Wallpapers are delegated to `kindle-art`, which converts only what is missing.
Packaging it surfaced a latent bug worth remembering: its parallel convert
shells out to `bash`, which is **not on a systemd unit's PATH**, so conversion
died with exit 127. It had only ever worked because interactive shells have bash.

## Desktop commands, and where they are defined

`kindle-art` and `kindle-sync` are `writeShellApplication`s in
`nix/modules/desktop/kindle-sync.nix`, so their runtime dependencies
(imagemagick, openssh, inotify-tools) are closed over rather than borrowed from
whatever happens to be installed. `kindle-push`, `kindle-dash` and
`kindle-layout` are still plain `writeShellScriptBin`s in `home.nix` and rely on
the ambient environment.

Define each one **once**. `kindle-art` was briefly declared in both files; the
per-user profile shadows the system one, so the version actually on `PATH` was
the unwrapped one, working only because imagemagick happened to be installed
globally.

## Energy

E-ink holds an image at zero power; only the refresh and the radio cost anything.
A portrait that changes hourly is close to free, a per-second clock is not. Design
everything here to **wake rarely, draw once, sleep**.

## Deploy

```sh
kindle-push          # rc, scriptlets, plugin, boot job, restart services
kindle-dash          # render host status → device
kindle-art 12        # 12 wallpapers from $WALLPAPER_DIR → e-ink → device
kindle-settings    # point KOReader's screensaver at art/, restarts KOReader
```

`kindle-push` takes the public key from `~/.ssh/id_ed25519.pub` at push time rather
than committing one. `kindle-art` shares the desktop's `$WALLPAPER_DIR`
(`~/Pictures/wllpps`), cover-cropping to `1272×1696`, converting to grayscale, and
Floyd–Steinberg dithering to 16 levels — the panel's actual depth. `kindle-settings`
is a one-time (or re-run-after-wipe) step, not something `kindle-push` invokes on its
own, because it restarts KOReader — see Lock screen above.
