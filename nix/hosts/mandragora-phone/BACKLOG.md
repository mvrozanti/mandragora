# mandragora-phone — backlog

The phone is a host without a package manager the repo controls. Everything
below has to arrive either as a file the desktop pushes, a service the desktop
serves over the tailnet, or an app the phone installs. The constraints at the
bottom are the ones that decide which.

## Shipped

- Files open inside the app (2026-12-22): pictures, video, audio, PDF, text
  and Office files, whether a session sent them, someone sent them through
  share.mvr.ac or another app on the phone handed them over.
- The clipboard card and screen (2026-12-06): the phone reads the desktop's
  clipboard (`GET /api/clipboard`) and sets it (`POST /api/clipboard`) through
  the bridge, which speaks Wayland's `wl-paste`/`wl-copy`; a settings switch
  mirrors the desktop's clipboard into the phone's, desktop to phone only,
  while the app is open.
- Sync-Fork and Syncthing retired (2026-11-22): the app keeps the desktop's
  music in the phone's `Music/` by itself, from `/api/music/index` and
  `/api/file`, on unmetered networks, deleting only what it placed. Notes
  never ran on the phone (Obsidian was not installed and the share was never
  accepted), so the phone side of Notes is dropped; `~/Documents/notes`
  stays for the kindle. The desktop runs no Syncthing at all now. The
  "this phone" list lost the rows that never told anything new: apps being
  installed, the tailnet being up (the banner says it), and the always-on VPN
  (Android never lets the app read it).
- The phone audits itself (2026-11-22): `identity.json` declares the apps
  the phone must run and which must run unrestricted (Tailscale); the app
  checks those plus its own needs (battery exemption and notifications while
  listening, *All files access*, installing updates) and shows a red "this phone"
  line on home only while one fails, with a tap that opens the Android page
  fixing it. The result goes to `phone-bridge`; `mandragora-audit`'s
  `phone-host` check warns on every run and fails a commit that touches the
  phone host while a fresh report has a failure. The old "battery is
  restricted" settings row is one of these checks now.
- The gpu card and screen (2026-11-22): VRAM, load, temperature and power
  from `nvidia-smi`, who holds the gpu lock or uses the GPU outside it,
  every process by VRAM, and a "free" button for what can be asked to let
  go (Ollama models, stt-core's whisper, through a new `/release` on
  stt-core). It frees, it never kills.
- Sync-Fork retired from the photo drain (2026-11-21): the
  `phone-media-archive` timer copies everything in the six drained folders
  through the app into the inbox, `phone-archiver` files it at once
  (retention 0 now), and the phone deletes an item at 30 days only after the
  desktop finds its sha256 in the archive. Syncthing keeps Music and Notes;
  its folders are now declared with `overrideFolders = true`. The bridge
  takes phone media only from the phone's tailnet ip.
- The app as the desktop's way into the phone's photos and videos
  (2026-11-21): with *All files access* on, the app posts its MediaStore
  listing to `phone-bridge` and runs what the desktop queued (thumbnails,
  sha256-checked copies, deletions that re-hash the file against the
  desktop's copy first), every 10 s while open and every 15 min from a
  persisted JobScheduler job, with no foreground service. `phone-media` on
  the desktop lists, makes contact sheets and moves files off the phone.
  No wireless debugging, and no Syncthing, for a one-off move.
- Quieter code screens (2026-11-21): session rows say only what tells
  sessions apart (needs you / working, a non-Claude backend, a project
  folder that is not home, age), not "claude · m · on the desktop · open";
  the prompt card drops its "on the desktop" too. Chains of two or more
  tool calls fold into one "n calls" line, a setting that is on by default.
- Desktop video on the lock screen (2026-11-21): when only the desk's
  YouTube tab (or any other MPRIS player) plays, the music player's session
  becomes that tab's, with thumbnail, position and seek through the bridge;
  a second media notification appears only while both play; starting one
  from the phone pauses the other. A first cut the same morning ran its own
  foreground service with a permanent "watching the desk" notification and a
  boot receiver; both are gone.
- Host declaration: identity and tailnet entry read from one place.
- `phone-bridge` on the desktop: config, desktop sink volume, the playback
  lease, lyrics.
- mpd reachable over the tailnet.
- Settings (2026-11-15): a gear on home opens a screen where the cards are
  reordered; the order is the phone's own, remembered across restarts.
- The launcher icon (2026-11-15): the two-tone sprout, traced from the chosen
  render into a vector, compiled as twelve hue variants that follow the
  desktop's wallpaper palette; the candidate pages are kept in `app/icon/`.
- The panic card (2026-11-15): pressure gauges and the eight heaviest user
  units, two taps to kill one through `cgroup.kill`, from a card on home and
  its own screen.
- `phone-push`: build the app in the `phone` dev shell and publish it to the
  bridge (2026-11-15; before that, install it over wireless debugging, still
  there behind `PHONE_ADB_ADDR`). The app offers the published build on home
  and hands it to Android's installer, so wireless debugging stays off.
- `phone-emu`: the same APK in the Android emulator on the desktop, against
  the real mpd and sink, with real songs in its Music folder.
- `claude-bridge` (2026-11-15): Claude Code is the harness that runs both
  Claude on the subscription and DeepSeek, so the code screen got a second
  backend speaking the same API shape as opencode's server, built on the
  packaged Claude Agent SDK: the desktop's own sessions listed from the
  store with their tui state, new sessions in any project, prompts, stop,
  permission and question replies, the harness and model picked per
  session. OpenCode stays as the other backend.
- The code card and screen (2026-11-15): opencode runs as one server on the
  desktop (`opencode-serve`, tailnet only, basic auth with a password made
  once on the desktop and handed over by the bridge), the desktop's `oc`
  attaches its tui to it, and the phone drives the same sessions over the
  HTTP API and its event stream: start in any known project, resume, prompt,
  stop, answer permission and question requests, pick the model. The
  transcript is coloured by meaning with the `salcc` heuristics ported to
  Kotlin. DeepSeek is the connected provider.
- The app v0.1 (2026-11-02): Verbs home, The Stage player, six sheets, share
  target. Replaced on 2026-11-14 by the one-screen app built row by row from
  the tap map in the README: desktop volume, cover or lyrics, transport, the
  pill, "play something", a Media3 session whose remote player maps to mpd and
  routes the volume keys to the desktop sink, wallpaper palette. The ytdl,
  sync and hub clients left with it; git history before 2026-11-14 has them.

## In flight

- The live-cards build (2026-11-15) compiled and reviewed by reading, not
  yet tapped: run `phone-emu`, read the four tap-map tables top to bottom
  against `mpc status`, `wpctl get-volume` and `/api/lease`, then install on
  the device. Known to need the device: the handoff gap and position in both
  directions, ncmpcpp taking the pill back, the lock-screen skip buttons on
  the phone side, the money refresh path end to end, a service row opening
  the browser, airplane mode on each screen.

## Next up

Stated by the operator on 2026-11-15, in their order:

- Session housekeeping from the phone: delete and fork are served by
  `claude-bridge` (and opencode) but have no tap yet; a long press on a
  session row is the natural place. Rename is the title tap on the code
  screen, closing is a swipe on the row.
- Notifications both ways: desktop notifications mirrored to the phone and
  the phone's to the desktop, each direction and each app class
  configurable. The settings screen exists since 2026-11-15 (card order);
  this feature adds its first switches.
- ytdl ported in: the `ytdl-web` client that left with the one-screen
  rewrite returns as a card (paste or share a URL, watch the job, play the
  result on either side).
- More, to be picked from, suggested by the agent on the same day:
  "open on the desktop" as a share target (a URL goes to the desktop's
  browser or mpv, text to the clipboard); a glance card for the desktop
  itself (focused window, workspace, uptime, what is building) with
  lock / suspend / wake-on-lan under it; a home-screen widget and a Quick
  Settings tile for the music card ("move music here", play/pause); money
  alerts when the total moves more than a chosen share in a day; tap and
  hold on a hub row for the service's last log lines through the bridge;
  the local model (llm-via-telegram) reachable from a card without Telegram.

- Release keystore in sops (`phone/keystore`, `phone/keystore-password`),
  exported to the dev shell as `PHONE_KEYSTORE`/`PHONE_KEYSTORE_PASS`; then a
  minified release build (the debug APK is about 68 MB).
- The next desktop controls (ytdl, sync status) come back as a card on home
  and a table in the tap map.
- A fourth lock-screen button that moves the music, if the operator strikes
  the "no move button" line.
- Off the tailnet, "play something" could list the phone's own synced files
  instead of saying the desktop is unreachable.
- nix-on-droid (`nixOnDroidConfigurations.phone`): zsh, tmux, git, mpc from
  the same flake; reuse dotfiles through `home.file` + `readFile` only.
- F-Droid repo on the hub: `compose/fdroid/`, tailnet-only vhost (403 off the
  tailnet, no Authelia since the client cannot SSO), repo signing key in sops,
  tile under infra.
- The phone reports the rest of its state to the bridge (battery, media
  volume, sync lag) so the hub can show a phone row; the self-audit report
  (`/api/phone/audit`) is the first piece of it.
- The lyrics cache under `~/Music/.lyrics` has no owner in the repo; decide
  whether the bridge's lrclib path should also fill it.

## Known, and deliberately not fixed

- mpd has no password on the tailnet. Every tailnet node is the operator's;
  the firewall is the gate, as for ytdl-web and cc-pocket.

## Ideas

- Share target for images → meme pipeline through the Phone Downloads folder.

## Constraints worth re-reading before starting any of these

- Android kills background VPNs: Tailscale needs always-on VPN and battery
  Unrestricted, or nothing here works when it is needed.
- Left and right screen edges are the system back gesture; never put a
  swipe there.
- Everything the app talks to is a tailnet ip from `/api/config`. Nothing
  resolves `*.mvr.ac`; when the tailnet is down the app fails closed.
- Exactly one device plays at a time. The lease on the desktop is the truth;
  the phone pushes its position while it owns playback.
