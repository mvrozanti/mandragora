# `mandragora-phone` — the phone as a host

An Android phone on the tailnet, treated the way the kindle is: not NixOS,
declared in the repo, reproducible from a short recipe, and served by the
desktop over the tailnet. Overview and intent: [`docs/phone.md`](../../../docs/phone.md).
Ideas and constraints: [`BACKLOG.md`](BACKLOG.md).

```
tailnet ip          nix/snippets/tailnet.json  →  phone
expected apps       identity.json              →  apps that must run unrestricted
desktop services    phone-bridge :6688, mpd :6600, ytdl-web :6685, gpu-status :6684
the app             app/  (built in `nix develop /etc/nixos/mandragora#phone`, published by `phone-push`, installed by the app itself)
```

## What the phone runs

| app | role | source of truth |
|---|---|---|
| Tailscale | the only network path the desktop trusts | tailnet admin; ip in `tailnet.json` |
| the stock calendar app | the Google and the Hotmail calendar, each signed in on the phone as its own account; the desktop syncs the same two | the accounts themselves; desktop side in [`docs/calendar.md`](../../../docs/calendar.md) |
| DroidCam | mjpeg for the kindle camera widget | `nix/modules/services/kindle-cam.nix` |
| mandragora (this repo's app) | one screen: desktop volume, the pill that moves the music, the song, "play something" (the find screen); with *All files access* on, it is also the desktop's way into the phone's photos and videos and keeps the desktop's music library in `Music/` (below); with notification access, it shows the phone's notifications on the desktop | `app/` |

## What the desktop serves for it

All of it on the tailnet interface only; nothing here has a `*.mvr.ac` host.

| port | unit | what |
|---|---|---|
| 4097 | `claude-bridge` (user) | Claude Code sessions over the same API shape as opencode's: `GET /project` and `GET /session?directory=` from the on-disk session store (each session with the `providerID` and `modelID` that answered last, read from the transcript's tail), `GET /session/:id/message` (an answered `AskUserQuestion` carries `state.metadata.answers`, one list of picked labels per question, as opencode's question tool does), `GET /command?directory=` (the commands and skills Claude Code offers in that folder, for the composer's `/` list), `POST /session` (a fresh id the first prompt will create), `prompt_async`, `abort`, the `/event` stream, `/permission` and `/question` with their replies, `PATCH` rename (typed into the pane as `/rename <title>` for a session open on the desktop, unless it waits on a dialog; written to the transcript otherwise), `DELETE`, `fork`, `POST /session/:id/close` (ends the session's `claude` on the desktop, checked against the start time the session index records so a reused pid is never hit, or stops the run the bridge holds; `false` when nothing was open), and `GET`/`POST /session/:id/settings` (model, effort and permission mode per session, kept in `~/.local/state/claude-bridge/choices.json`; for a session open in a desktop tui, read from its pane and set through its own controls), and `GET /usage` (the Claude plan's limits, `[{label, percent, resetsAt}]` from Anthropic's `/api/oauth/usage` with the desktop's own Claude Code sign-in, read from `~/.claude/.credentials.json` and never refreshed by the bridge, and the DeepSeek balance from `/user/balance` with the declared key; each answer kept 60 s, a failure keeps the last numbers with the error and backs off, honouring `Retry-After`; a sign-in past its `expiresAt` is reported as expired without asking Anthropic, since only a running Claude Code renews it, and a change to the credentials file ends the backoff so the numbers return within a minute of the renewal). A session that is not open anywhere opens in a new tmux window on the desktop when the phone sends to it, so it can be picked up at the desk: `claude` or `deepseek` with `--session-id` for a new session and `--resume` for an old one, in that session's own folder, with the chosen model, effort and permission mode, in the tmux session with the latest client activity and without switching to it (a fresh `claude` tmux session when none is running, started outside the bridge's cgroup); the message is typed in once its input box is up, and from then on it is a desktop session like any other, so a restart of the bridge no longer ends it. A local model opens the same way with `muse`, which is Claude Code on Ollama's own Anthropic-compatible endpoint (`local`: `cc-muse`, a 128k-context variant of the declared `agentic` model that the bridge makes in Ollama on first use; a session last run on a local model since retired goes on with this one); the bridge holds the gpu lock for each of its turns, typed at the desk or sent from the phone (`POST /session/:id/turn`, asked by a hook `muse` brings), a busy GPU answers 409 with the holder and refuses the prompt in the terminal, and the model is evicted a minute after the turn. The model is chosen per session; sessions open in a desktop tui are listed with their name and state, and a message to one is typed into its tmux pane, since resuming it would start a copy; `GET /screen` and `POST /session/:id/screen` mirror the dialog such a session waits on (read with `tmux capture-pane` while the session index says `waiting`, answered with `send-keys`). `GET /file?path=` (any file the bridge's user can read, sent as is with byte ranges; a relative path is taken from `directory`, so the app can open what a session sent with `SendUserFile`), `GET /files?path=` (a folder's entries with size and mtime, hidden ones last, at most 5000; 504 when it does not answer in 8 s, as a dead mount does), `GET /files/search?path=&q=` (names below a folder through `fd`, git-ignored ones included, the best 200). Basic auth as `claude`, password generated once into `~/.local/state/claude-bridge/server-password` |
| 4096 | `opencode-serve` (user) | the opencode HTTP server, the one the desktop `oc` tui attaches to: sessions, messages, `prompt_async`, `abort`, the `/event` stream, permission and question replies, `/project`, `/provider`. Basic auth as `opencode` with a password generated once into `~/.local/state/opencode/server-password`; the bridge hands the port and password to the app under `code` in `/api/config` |
| 6688 | `phone-bridge` (user) | `GET /api/config` (desktop ip, ports, hub manifest, the code backends — claude-bridge and opencode — with port, user and password); `GET/POST /api/volume` (default sink, all sinks, set level, mute, default); `GET/POST /api/lease`, `POST /api/lease/position` (who plays, where, since); `GET /api/lyrics?file=` (`.lrc` beside the track, then the `~/Music/.lyrics` cache, then lrclib, writing the `.lrc` when synced lyrics exist); `GET /api/now`; `GET /api/file?file=` (a song or its `.lrc` from the library, with byte ranges, so the phone can stream what it has not copied yet); `GET /api/music/index[?have=]` (every song and `.lrc` under `~/Music` outside hidden folders as `[path, size, mtime]` with a version, or only `unchanged` when `have` is that version: what the app keeps in the phone's `Music/`); `GET /api/cover?file=` (the picture mpd reads from the file, `readpicture` then `albumart`, 404 when there is none); `GET /api/money` (the money-menu cache plus `stale` and `refreshing`), `POST /api/money/refresh` (starts the `money-menu-refresh` user unit); `GET /api/money/keys` (the wallets' public keys and the EVM address, `[{label, kind, value}]`, read live through `money-menu keys` and never written to the money cache; only the phone's tailnet ip may read them, since an extended public key reveals every address the wallet ever used); `GET /api/mail?folder=` (one Hotmail folder at a time through notmuch, read only: `folder` and `unread` for it, `messages` its newest 50 `[{id, from, subject, date, unread}]` read or unread, and `folders` the picker's list `[{name, unread}]` with Junk left out; nothing picks the inbox; `needs_auth` and `synced_at` from `mail-menu`; the counts cache 30 s; test fixtures use invented mail, never real senders or subjects), `POST /api/mail/refresh` (starts the `mbsync-hotmail` fetch without blocking, so the widget's ↻ does not hang), `GET /api/mail/message?id=` (one message's `from`, `to`, `reply_to`, `subject`, `date`, the words as `text` — read from the HTML part with scripts, hidden blocks and remote loads dropped, or from the plain part when the HTML one says clearly less — `links`, where they sit in it `[{start, end, url}]` in UTF-16 units, and `images`, the message's own image parts `[{part, cid, type, name, disposition}]`, and `files`, its other attachments in the same shape, signatures left out; remote-hosted pictures stay dropped, only what the mail itself carries is shown), `GET /api/mail/file?id=&part=` (one image's or file's bytes, served with its type; 404 unless that message lists that part, capped at 64 MiB; `/api/mail/image` is the same route under the name older builds of the app use), `POST /api/mail/send {to, subject, text, answers}` (sends as the Hotmail account through `msmtp`, setting `In-Reply-To` from `answers`, so the phone never holds mail credentials; only the phone's tailnet ip may send, since that account is the operator's), `POST /api/mail/read {id}` (marks a message read — the notmuch `unread` tag off, which notmuch mirrors to the maildir flag mbsync syncs back to Hotmail; the app fires it when the body reaches the screen); `GET /api/hub` (the hub manifest plus untiled hosts and per-host state from status.mvr.ac, the VPS stats, the desktop's gpu-status; merged on the desktop and cached 20 s so the phone never leaves the tailnet); `GET /api/app` (the build `phone-push` last published: `versionCode`, `versionName`, `sha256`, `size`), `GET /api/app/apk` (that build, as a download); `GET /api/load` (memory, cpu and io pressure from `/proc/pressure`, free memory and swap, and the eight heaviest user units by memory the kernel cannot just drop (anon + shmem) plus swap, with reclaimable page cache reported apart as `cache`; an app scope is named after its app, any other unit after its largest process by anon + swap; the login session scope (`session-N.scope`, the compositor and anything launched outside `app-scope`) is listed as `desktop session` with `killable: false`; read straight from the cgroup tree so it answers while the desktop thrashes); `POST /api/kill {"id"}` (kills that unit's whole cgroup through `cgroup.kill`; the compositor, audio, dbus, the portals and the bridge itself are never listed or killable, and the desktop session row is listed but refused); `GET /api/gpu` (one `nvidia-smi -q -x`, merged by process name with each one's systemd unit, `gpu-lock status --json` for the holder or the program outside the lock, and the residents that can be asked to let go: Ollama models with VRAM from `/api/ps` and stt-core while its model is loaded; the four probes run in parallel), `POST /api/gpu/free {"what": "ollama", "name"}` or `{"what": "stt"}` (Ollama `keep_alive: 0`, stt-core `POST /release`; a model not in VRAM is refused); `GET /api/phone/audit` (the phone's last self-check with its age and the failing ids, read by `mandragora-audit`'s `phone-host`), `POST /api/phone/audit {versionCode, checks}` (only from the phone's tailnet ip, like power); `POST /api/phone/notify {package, app, title, text}` (only from the phone's tailnet ip: one of the phone's notifications, shown on the desktop with `notify-send` under the app's name, unless phone notifications are switched off; WhatsApp and WhatsApp Business are answered `shown: false` while a Firefox runs with `-P whatsapp`, the WhatsApp Web window, which notifies on its own); `GET /api/phone/forward` (`{on}`, whether phone notifications show on the desktop; on unless switched off), `POST /api/phone/forward {"on"}` (only from the phone's tailnet ip; writes the flag, wakes every inbox long poll and refreshes the waybar bell; on the desktop the same flag is `phone-forward on|off|toggle|state`, which the bell's middle-click runs); `GET /api/clipboard` (`{text, rev}`, the desktop's clipboard as text with a short change hash), `POST /api/clipboard {"text"}` (sets the desktop's clipboard, up to 1 MiB); `/api/config` also carries `phone.apps`, the apps `identity.json` says must run unrestricted; `GET /api/power` (uptime in seconds and whether a `mandragora-switch` holds its lock), `POST /api/power {"action": "reboot" or "poweroff"}` (runs `systemctl reboot` or `poweroff`, allowed for `m` without a session by the polkit rule `.local/share/polkit-rules/phone-power.js`; refused while a switch runs, refused from any ip but the phone's, and a logind refusal such as an inhibitor comes back as the error); `GET /api/mic` (`{on, receiving, listeners}`: whether `phone-mic` runs, whether sound arrives, and the programs recording from it), `POST /api/mic {"on"}` (starts or stops it, only from the phone's tailnet ip); `GET /api/media` (the desktop's other MPRIS players through `playerctl` that are playing or paused, mpd excluded and so is the mirror playerctld makes of players that are not the desk's own: instance name, status, title, artist, url, position and length in seconds, an artwork key, and "YouTube" as the source when the url says so), `GET /api/media/art?player=` (that player's artwork when it is a local image file, as Firefox writes one per video), `POST /api/media {"player","action"[,"position"]}` (play-pause, play, pause, next, previous, or seek to `position` seconds on that player); `POST /api/transcribe` (raw audio, `audio/mp4`, passed to the desktop's `stt-core`, faster-whisper on the GPU, which knows English and Portuguese; answers `{text, language, duration}`, or 503 with the reason when the GPU is busy or the service is down; `?task=translate` gives English and `&language=` skips detection); the phone's photos and videos, all under `~/.local/state/phone-bridge/phone-media/`: the app posts its MediaStore listing to `POST /api/phone/media/index` (whenever it changed, and every six hours anyway) and reads its queue from the answer or `GET /api/phone/media/jobs`, uploads a thumbnail to `POST /api/phone/media/thumb?id=`, a file to `POST /api/phone/media/file?id=` with its sha256 in `X-Sha256` (kept under `held/` only when the bytes hash to it), and reports each job's outcome to `POST /api/phone/media/report` (a deletion is logged in `removed.jsonl`; a failure leaves the queue and is listed, so nothing retries forever); the desktop side is `GET /api/phone/media` (index, queue, held copies, failures, when the phone last checked in), `POST /api/phone/media/request {thumbs, pull, remove}` (a deletion is refused until the desktop holds a verified copy, and carries that copy's sha256, which the phone re-hashes before it deletes), `GET /api/phone/media/thumb?id=`, `GET /api/phone/media/held?id=` and `POST /api/phone/media/release {ids}`; `POST /api/phone/media/request {archived: {id: sha256}}` queues a deletion for something the desktop archived elsewhere. Only the phone's tailnet ip (from `tailnet.json`, or `PHONE_BRIDGE_MEDIA_PEERS`) may post an index, fetch jobs, upload or report, so an emulator running the app against the desk cannot stand in for the phone; the jobs answer says `reindex` when the bridge holds no index. `phone-media` (`status`, `ls`, `sheet`, `move ID… --to DIR [--keep]`, `archive`) drives it from a shell; the `phone-media-archive` timer runs `archive` every 10 min: everything in the six drained folders (DCIM, Pictures, Movies, WhatsApp media, Recordings, Download, minus what the old Syncthing ignore list skipped) is copied into `~/Pictures/PhoneInbox/<bucket>/…`, where `phone-archiver` files it by date at once, and an item is deleted from the phone once it is 30 days old and its sha256 is found, re-hashed, in the archive; `GET /api/stt/status`, `POST /api/stt/warmup` (`{"voice"}` loads that desktop voice too), `GET /api/stt/voices`, `POST /api/stt/speak {text, voice, language}` (a 16-bit WAV in that desktop voice; stt-core's own, passed through, since its port stays off the tailnet; the voice itself is `speech-core`, loopback-only on 7891, which stt-core calls inside its own GPU lease and unloads with Whisper when the lease ends); `GET /api/inbox?after=&wait=&app=` (long poll, up to 50 s; every answer carries `forward`, whether phone notifications show on the desktop, and a poll that names the value it last saw with `forward=0|1` comes back as soon as it changes; every answer carries `app`, the `versionCode` `phone-push` last published, and a poll that names the build it last saw comes back within 2 s of a different one being published, so the update line appears at once on the listener's existing connection, with no extra requests), `POST /api/inbox` (`{source, title, text, open, link, level: info or alert, ref}`, what `mandragora-notify`, watch and the tutor send; the newest 300 kept in `inbox.json`), `POST /api/inbox/read {upTo}`, `POST /api/inbox/drop {id}` or `{upTo}`; `/api/watch/<api path>` (any method, forwarded to watch.mvr.ac's tailnet-only `/internal/` route, so the phone needs no Authelia session); `POST /api/complete {system, prompt}` (only from the VPS or this machine: how watch asks the local model to turn a sentence into sources; passed to the `watch-complete` socket, which runs `ask/complete.py` and nothing else, since `phone-ask` also runs a shell and stays out of the bridge's reach; 409 with the holder when the GPU is taken); `/api/share/<path>` (forwarded the same way to share.mvr.ac's tailnet-only `/internal/` route, streamed both ways: `GET inbox/api`, `drops/api`, `pastes/api`, `inbox/<id>/download`, `POST api/drop` (multipart, up to 2 GB), `api/paste`, `DELETE api/inbox/<id>`, `api/drop/<id>`, `api/paste/<id>`; any other path is refused) |
| 6689 | `phone-ask` (user) | the local model and the desktop's shell for the ask screen, the retired llm-via-telegram bot's whole surface: `GET /api/ask?after=&wait=` (long poll: the timeline after an id, busy, the model, thinking on or off, the personas and the registered commands), `POST /api/ask {text}` (plain text goes to the model, a slash command runs in the server), `POST /api/ask/stop`, `POST /api/ask/think {on}`. Tools, system prompt (AGENTS.md and `docs/local-llm.md`), gpu lock and history work as the bot did; state in `~/.local/state/phone-ask` |
| 6700 | `plugin-slots` (user) | the plugin registry: runs every private flake linked under `~/.local/state/plugin-slots/` (each a symlink or directory with a `flake.nix`), one per assigned port (6701, 6711, 6721…), and serves `GET /api/plugins` (`[{name, port}]`) on 6700. Each flake serves `GET /api/plugin/manifest` on its own port: `title`, `subtitle`, `chat {backend, directory}` and `apps [{title, url, port}]`. The conversation is a Claude Code session in the folder `chat` names, served by `claude-bridge` like any other code chat; each `app` is a web UI the phone opens in its browser. Nothing about any plugin lives in this repo — the slot directory is user state |
| 6692/udp | `phone-mic` (user, only while the microphone is on) | the phone's microphone: RTP, 16-bit mono at 48 kHz, 10 ms a packet, each packet sent twice 100 ms apart so a lost one leaves no hole. PipeWire's own RTP module receives it in a process of its own ([`mic/mic.conf`](mic/mic.conf)), and [`mic/mic.py`](mic/mic.py) makes it the default microphone and ends it when nothing uses it. Only the phone's tailnet ip may send (`nix/snippets/tailnet-restrict.sh`) |
| 6600 | mpd (user) | the mpd protocol; the app uses `idle` for push updates. No password: every tailnet node is the operator's |
| 6685 | `ytdl-web` (user) | `POST /api/download`, `GET /api/jobs`, `/api/jobs/<id>/file`, `/cancel` |
| 6684 | `gpu-status` | `GET /api/theme?colors=1`, the matugen palette the app wears |

Source for the bridge: [`bridge/server.py`](bridge/server.py), module
`nix/modules/services/phone-bridge.nix`. State: `~/.local/state/phone-bridge/lease.json`.

### The lease

Exactly one device plays. `lease.owner` is `desk` or `phone`.

- `POST /api/lease {"owner":"phone"}`: mpd pauses, the current file and second
  are recorded, the phone plays its synced copy from that second.
- `POST /api/lease/position {...}` every 15 s while the phone holds the
  lease, and on pause: the desktop always knows where the phone is. A phone
  lease with no heartbeat for 60 s lapses back to the desk. The body names the
  song (file, title, artist, duration), not only the file; a heartbeat that
  changes the file without them makes the bridge read the tags from mpd's
  database, so the lease never describes one song with another's name.
- `POST /api/lease {"owner":"desk"}`: mpd plays the recorded file from the
  recorded second (inserted right after the current song if it is not in the
  queue), paused if the phone was paused.
- `GET /api/lease` with the desk owning reads live mpd state; with the phone
  owning returns the last heartbeat.
- The phone lease names the install that took it (`device`, a random id each
  install keeps in its preferences). A heartbeat from any other install
  changes nothing and gets the lease back, and an install that sees the lease
  held elsewhere stops its own playback and shows the desk side. A lease
  from before devices goes to the first install that beats with one. Without
  this, an emulator a test left running claimed the lease too and overwrote
  the phone's song every five seconds for twenty hours (2026-11-23).

When the tailnet is down the app shows the last known desk state, freezes the
desk controls, keeps local playback working, and offers "play here from the
last known second". It never falls back to a public host.

## Bootstrap from scratch

1. **Tailscale**: install, sign in, enable *Always-on VPN* and *Block
   connections without VPN* in Android's VPN settings, set the app's battery
   use to *Unrestricted*. Confirm the ip matches `tailnet.json` or update it.
2. **Wireless debugging**, only as the fallback install path: Developer options → Wireless debugging → pair
   with code once from the desktop (`adb pair <ip:pairport>`), then
   `adb connect <ip:port>`; the port changes per session, read it off the
   screen. `~/Projects/android-music-sync/setup_adb.sh` has the walkthrough.
   Turn it off again afterwards; nothing below needs it.
3. **The app**: `phone-push` on the desktop builds it and publishes it to the
   bridge. First install: open `http://<desktop tailnet ip>:6688/api/app/apk`
   in the phone's browser, open the download, allow installs from the browser
   once, install. Every later build is offered by the app itself: a line on
   home reads "install update" when the desktop holds a newer build; one tap
   fetches it over the tailnet, checks it against the bridge's hash and
   installs it in place. Android asks once to allow installs from the app,
   then never again: the app updates itself without Android's prompt and
   closes as it does, and the next launch is the new build. `PHONE_ADB_ADDR=<ip:port> phone-push`
   still installs over wireless debugging instead of publishing.

## The app: every tap

The UI is this table. A row is struck or rewritten before the code changes,
and the on-device check is the table read top to bottom. Ground rules: music
plays in exactly one place; opening the app changes nothing anywhere; the
desktop owns playback unless the phone is actually playing, and play in
ncmpcpp takes it back; handing music back never rewrites mpd's queue; no
pop-ups, errors sit on one reserved line under the pill.

| State | The screen shows | Taps act on |
|---|---|---|
| desktop owns | mpd's current song, position, play state | mpd, the queue ncmpcpp shows |
| phone owns | the phone's current song | the phone's queue: the copy taken from mpd when the music moved (taken again when the app comes back mid-lease), minus files not synced |
| nobody playing | the last song wherever the pill points, paused | that side |
| desktop unreachable | banner under the header; slider and desktop side greyed | the phone only |

Home, three live cards (chosen on 2026-11-14 from the deck of three
directions: a card opens into its screen, the chevron on the title or Android
back collapses it):

| Tap | Does | Lands |
|---|---|---|
| any card: its name, its chevron or the empty space between them (on the power, bluetooth and microphone cards, which open no screen, the whole title line) | collapses or expands the card; the title line stays, and the choice survives restarts | home |
| music card: play / pause (left) | toggles the owner, exactly as on the music screen | home |
| music card: the desktop media line ("<title> · YouTube on the desktop"), shown only while another player on the desktop has something | pauses or resumes that player; resuming it pauses the music first | home |
| music card: volume slider / speaker | desktop system volume, music or not | home |
| music card: subtitle, cover, title | opens the music screen | music |
| money card: the total | cycles the unit BTC → USD → BRL (the phone's own unit) | home |
| money card: subtitle | opens the money screen | money |
| hub card: subtitle or glance | opens the hub screen | hub |
| code card: a session row (only the active ones: every session open on the desktop, working or waiting for you, newest first; with none, the card says "nothing open on the desktop" and the chevron still opens every session; a row is the dot, the model's mark, the title, red when the session needs you, and the last words of the transcript; no subtitle line) | opens that session on the code screen | code |
| the dot on a session row | nothing, display: green when the session is open on the desktop, pulsing in the accent while it works, hollow when it is closed | home |
| the mark on a session row | nothing, display: who answered last, in its brand color: Claude's starburst, DeepSeek's whale, Ollama for Muse, the local model, Qwen or OpenAI on old sessions that ran on those, opencode's square for an opencode session; an empty gap when the bridge does not know. The same mark leads the model chip on the code screen and each model in the session sheet | home |
| a session row, swiped to the left (only a Claude Code session that is open on the desktop or working; the others do not move) | a red strip with "close" follows the finger; past two fifths of the row it fills, buzzes once and reads "let go to close", and letting go there (or a fast flick past a third of that) closes the session: the row turns into "closing on the desktop in 5 s" with a draining line and an "undo" chip, and only when the five seconds run out does `claude-bridge` end that session's `claude` (SIGTERM, then SIGKILL after 6 s if it is still there). A window the phone opened goes away with it; a `claude` started from a shell leaves that shell. A working session says "its turn stops" while it counts down; once the five seconds are up the undo goes away and the row reads "closing on the desktop…" until the bridge answers. The transcript stays, so the next message opens it again. Let go short of the line and the row springs back. The same swipe works in the sessions screen and the sessions sheet | home |
| code card: subtitle or › | opens the sessions screen: every Claude Code session, searchable like `claude-find` | sessions |
| code card: "new session" | opens the code screen on an empty session in the last used directory | code |
| panic card: subtitle or the gauge | opens the panic screen | panic |
| gpu card: subtitle or the vram gauge | opens the gpu screen; the subtitle is how busy and how hot the card is, the line under the gauge who holds the gpu lock, or the program using the GPU outside it (a Proton game) | gpu |
| gpu card: "free <models> · n G" (only while Ollama keeps a model in VRAM or stt-core keeps whisper or the desktop voice loaded) | one tap, no arming: asks each of them to unload (Ollama with `keep_alive: 0`, stt-core through its `/release`), which finishes a turn already running first; it never kills a process and never touches the gpu-lock holder | home |
| "this phone" line under the update line (only while a check fails) | with one failing check that has a fix, opens the Android page that fixes it (Tailscale's app info for its battery setting, the all files access page…); with more, opens settings, where the list is | Android or settings |
| panic card: "kill the biggest", first tap | arms it for 4 s; the button reads "tap again to kill <name>" | home |
| panic card: "kill the biggest", second tap | kills the heaviest killable unit's whole cgroup on the desktop (never the desktop session); the card says what died | home |
| power card: "reboot" or "power off", first tap | arms it for 4 s; the button reads "tap again to reboot" or "tap again to power off" | home |
| power card: the armed button, second tap | reboots or powers off the desktop; the subtitle, otherwise its uptime, reads "rebooting" or "powering off" until it answers again with a fresh uptime. Both buttons are off while a switch runs ("a switch is running") or the desktop is unreachable, and nothing on the phone powers it back on | home |
| bluetooth card: the toggle | turns the desktop's bluetooth off or on in one tap (no arming — the toggle is reversible); the subtitle reads "on", "off", "unavailable" (no adapter) or "desktop unreachable" | home |
| microphone card: the button | makes this phone the desktop's microphone, or stops it. "Phone microphone" appears on the desktop as a device of its own and becomes the default, raw sound about a third of a second late, meant for recording; the one that was the default comes back when it goes. It goes on behind other apps and with the screen off, under a notification with "turn off". The subtitle says what the desktop does with it: "on · nothing is recording", "on · Audacity is recording", or "on · no sound arriving". It turns itself off after ten minutes with no program recording from it (one that records silence counts), after two minutes without contact, and when the app is swiped away. It has to be turned on here: Android lets no app take the microphone from the background | home |
| inbox card: subtitle or a line | opens the inbox screen; the subtitle is "n still open", "n new", "listening" or "not listening", and the lines are what is still open first, then the newest | inbox |
| mail card: subtitle or a line | opens the mail screen; the subtitle is "n unread", the folder, or "not syncing", and the lines are the newest two messages | mail |
| voice card: subtitle | opens the voice screen | voice |
| ask card: subtitle or the last reply | opens the ask screen; the subtitle is the model, or what it is doing | ask |
| plugin card: subtitle or the last line | opens the plugin's conversation; the name and subtitle come from the plugin's manifest | code |
| watch card: subtitle or a trigger | opens the watch screen; the subtitle counts the triggers not yet accepted from watches that notify, the same number as "needs you" | watch |
| share card: subtitle or a file | opens the share screen; the subtitle counts the files people sent to share.mvr.ac, the lines under it are the newest two, and a bar shows a file being sent | share |
| files card: a folder chip | opens that folder of the desktop on the files screen; only the everyday folders home really has are offered | files |
| files card: subtitle | opens the desktop's home folder on the files screen | files |
| clipboard card: subtitle or a line | opens the clipboard screen; the subtitle says "mirroring the desktop" when that setting is on, and the card shows the desktop's clipboard text | clipboard |
| "install update" line (only when the desktop published a newer build; it shows the version, and a ring while the build is fetched) | asks the desktop for its current build first, then fetches it, verifies the hash and installs it in place with no prompt from Android (a build published while the line was showing is the one installed); the ring fills while it downloads, then keeps spinning while it verifies and installs, then the app closes, because Android lets no app reopen itself from the background. The first time it opens the "allow installs from this app" setting instead and says so on the notice line. The line never mentions downloading: the verified build is kept, so leaving the app mid-fetch never costs a second one, and a fetch that finishes in the background installs all the same. Only where Android insists on asking (before Android 12) does its prompt appear, or a "tap to install" notification when the app is in the background | the phone's home screen |
| header dot | nothing, display, a dot with no words (the banner under the header says what is wrong): green when the desktop answers; hollow from the moment the app opens until the first answer, with retries a second apart; red only after three misses in a row, and from then on a retry every five seconds | home |
| gear in the header | opens settings | settings |
| Android back on home | leaves the app | launcher |
| title chevron or Android back, on any sub-app | collapses to home | home |

The settings screen (the first one; card order is the phone's own, like
the money unit and the hub's click counts):

| Tap | Does | Lands |
|---|---|---|
| a red row in "this phone" (the first section: only what would otherwise fail without a sign — Tailscale unrestricted, the listener's battery exemption and notifications while listening, notification access for the forwarding to the desktop, *All files access*, installing updates; whether an app is installed or the tailnet is up is not a row, since the app's own banner already says so) | opens the Android page that fixes it: an expected app's info page for its battery setting (Android offers no direct request for another app), this app's battery exemption, its notification settings, its notification access page, *All files access*, or "install unknown apps". The list is computed again each time settings comes back to the front, every minute while the app is open, and from the background job; it goes to `phone-bridge` when it changes and every 30 min, and `mandragora-audit`'s `phone-host` check reads it there | Android |
| ▲ / ▼ on a card row | moves that card one step on home, saved at once; the update line always stays on top | settings |
| "next and prev start playback" switch | on (the default): a skip while paused plays the new song, on either side; off: a skip while paused stays paused; a skip while playing always keeps playing | settings |
| "squash call chains" switch | on (the default): two or more tool calls in a row show on the code screen as one "n calls" line; off: every call and every thinking block gets its own line, as before | settings |
| "hide closed sessions" switch | on (the default): the sessions screen opens on the sessions open on the desktop, working or waiting for you, with "+n closed" to show the rest; off: it opens on every session | settings |
| "the desktop reaches photos and videos" switch | opens Android's *All files access* page for the app, either way; the line under it says whether it is on and when the app last reached the desktop. While it is on, the app syncs with `phone-bridge` every 10 s while open and every 15 min in the background (a persisted JobScheduler job, no notification): it posts its index when it changed, then makes the thumbnails, copies and deletions the desktop queued | settings |
| the "music" card | nothing to tap: it says how much of the desktop's library is on the phone and when it was last checked. With *All files access* on and on an unmetered network, the app reads `/api/music/index` (every song and `.lrc` outside hidden folders, with size and mtime) and copies what is missing or changed into `Music/` through `/api/file`, resuming a cut download from its hidden `.part` file and keeping 2 GB free; a file it placed is deleted once the desktop no longer has it, and anything else in `Music/` is left alone. Every 15 min while open and from an hourly JobScheduler job (unmetered, storage not low), 8 min per run; the index is only re-walked when its version changed or 6 h passed. What it placed is listed in the app's `music-mirror.tsv` | settings |
| "listen in the background" switch | on (the default): a foreground service keeps a long poll to the bridge's inbox and turns each new item into an Android notification, alerts in a channel of their own; off: items wait in the inbox until the app opens | settings |
| "mail shows" | picks which one folder the mail widget and screen show (the inbox unless you pick another); saved at once | settings |
| "notify on new mail" switch | on (the default): when the inbox long poll sees the bridge's mail change number move because new mail landed, the app posts one notification per batch, opening the mail screen; off: the widget still refreshes | settings |
| "phone notifications on the desktop" switch | the same switch as the phone button in the desktop's notification popup, the bell's middle-click (waybar) and `phone-forward`: one flag on the desktop, `forward.json` in the bridge's state; off, the bridge answers every forwarded notification `shown: false`. It rides the inbox long poll, so a flip on either side shows on the other within 2 s; grey until the desktop has answered | settings |
| "mirror the desktop into this phone" switch | off (the default): nothing changes. on: while the app is open, the phone's clipboard follows the desktop's every few seconds, desktop to phone only; nothing ever goes the other way on its own | settings |
| "settings ⌄" title, Android back | collapses to home | home |

The sessions screen (every Claude Code session on the desktop, the way
`claude-find` finds them; the bridge keeps that index fresh and runs its
full-text search):

| Tap | Does | Lands |
|---|---|---|
| empty box | every session, latest activity first, with its dot and title | sessions |
| the limits panel (above the box) | display: one bar per Claude plan limit, "claude session" and "claude week" (and any per-model week the plan has), each with how much is used and when it resets, red once it reads 90% or more, then the DeepSeek balance; read from `claude-bridge`'s `/usage` when the screen opens and every minute while it stays open. A source that fails says why in red with the time of its last numbers, which stay | sessions |
| the limits panel, tapped | switches every reset between the time left ("4 h 41 min", "5 d 23 h") and the clock time it happens ("today 21:09", "sat 16:59"); the choice is remembered, time left the first time | sessions |
| "hide closed" / "+n closed" (right of the count) | hides or shows again the sessions that are neither open on the desktop, working nor waiting for you; the screen opens with them hidden while the "hide closed sessions" setting is on (the default) and shown while it is off; the chip flips it for this visit only, and it applies to search results too | sessions |
| type | full-text search over every session's turns, a phrase or subject; each row shows the matching passage | sessions |
| a session | opens it on the code screen | code |
| a session, swiped to the left | closes it on the desktop after five seconds with an undo, as on the code card | sessions |
| share pictures, files, a link or text to mandragora from any app ("code session" in the share sheet; one audio or video clip still goes to the voice screen) | opens this screen with "pick a session for 2 pictures and a file" (or "a link", "the text") over the list and a "new session" chip; the files upload to `claude-bridge` meanwhile, the way the + on the code screen does (pictures shrunk to 2048 px, anything else as is up to 30 MB), waiting for the desktop up to 15 s on a cold start, and a failure shows on the line under the strip; shared text joins the box on its own line | sessions |
| a session, or "new session", after a share | opens it on the code screen with the shared files in the box and the text after whatever was typed there; nothing is sent until send | code |
| "sessions ⌄" title, Android back | back to home | home |

The music screen:

| Tap | Does | Lands |
|---|---|---|
| drag the desktop volume slider | moves the desktop's system volume live, music or not | same screen |
| speaker icon | mutes / unmutes the desktop | same screen |
| cover | lyrics replace the cover; tap again brings the cover back; a song with no cover shows its lyrics in that place instead, and no placeholder art anywhere | same screen |
| drag the seek bar | seeks whoever owns playback | same screen |
| prev / next | previous or next song in the owner's queue, as in ncmpcpp; whether a skip while paused starts playback is the "next and prev start playback" setting | same screen |
| repeat icon, left of prev | cycles off → all → one for both sides at once: it sets mpd's repeat and single flags, which the phone's own queue follows; with the desktop unreachable it applies to the phone until mpd is back, and is then sent to mpd once, after which the app follows mpd again (a change made in ncmpcpp shows here) | same screen |
| play / pause | toggles the owner; with nothing playing, resumes the last song where the pill points; after the phone's queue has run out it plays the last song again from the start | same screen |
| a phone song that fails to play (the stream breaks, the desktop answers an error, the file does not decode) | nothing to tap: the notice line says "skipped <song> · <why>" and the next playable song starts; with nothing playable left, or after five failures in a row, it pauses on "can't play <song> · <why>". A song that is neither on the phone nor reachable is skipped the same way | same screen |
| "next ·" line | nothing, display only | same screen |
| pill, the other side | moves the music there at the same second; the old side pauses | same screen, pill moved |
| pill, the side it is on | nothing | same screen |
| pill to phone, file not synced | the phone streams the file from the desktop over the tailnet (`/api/file`, with byte ranges so seeking works) and plays it from the same second; only with the desktop unreachable does it refuse, "not on the phone and the desktop is unreachable" | same screen |
| pill to desktop, unreachable | error line "desktop unreachable", nothing moves | same screen |
| the desktop media line under the pill | pauses or resumes that desktop player (a browser's YouTube tab, mpv); resuming it pauses the music first; absent when nothing but mpd plays | same screen |
| "play something" | opens the find screen with the keyboard up | find |
| "music ⌄" title | collapses to home | home |
| Android back | collapses to home | home |

The find screen (one box answered in facets, chosen on 2026-11-15 from a
deck of five; the library's tags are read once when the screen opens and
again on a later open, so everything below runs on the phone):

| Tap | Does | Lands |
|---|---|---|
| type | filters live across title, artist, album, genre, year and path; every word must match; the match is highlighted and a row says what matched when it was not the title, artist or album | find |
| empty box | newest songs, the top artists and the top albums | find |
| an artist row | narrows to that artist as a crumb and clears the box | find |
| an album row | narrows to that album by that artist as a crumb (albums of the same name by different artists are separate rows) | find |
| the crumb | widens again | find |
| "N in all" / "fewer" on a section | shows every artist or album that matched, or the top few again | find |
| a sort chip (newest · title · artist · album · year · longest) | reorders the songs | find |
| a song | plays it now on the side the pill points, inserted right after the current song | music screen |
| a greyed song (pill on phone, not synced, desktop unreachable) | nothing; with the desktop reachable no song is greyed, the ones not synced stream | find |
| "find ⌄" title, Android back | back to the music screen | music screen |

The money screen (the waybar money-menu and its rofi popup, ported; unit and
hidden amounts are the phone's own, remembered across restarts). It reads as a
statement, top to bottom, with nothing to open: the total; "bitcoin bought"
(how much, in how many buys since when, what was paid on average against
today's price, in reais when the unit is BRL and in dollars otherwise); "what
it is" (each asset with its quantity, value and share, the ones under 1% folded
into one "N small" line that names them); "where it sits" (each place, largest
first, with what it holds). A quantity is left out when the asset is the unit
shown, and a place's own label for a holding (spot, evm, native) only appears
when it tells two holdings apart or says something, such as the CDB's rate:

| Tap | Does | Lands |
|---|---|---|
| the total | cycles the unit | money |
| either amount under the total | sets that unit | money |
| eye, on the "total" line | hides amounts (digits → •), remembered | money |
| refresh, on the "total" line | starts `money-menu refresh` on the desktop; the line reads "refreshing…" until a newer fetched_at arrives | money |
| "fetched … ago" line | nothing; amber with "stale" past 20 min; "desktop unreachable · last known values" offline | money |
| "stale" tag beside a place | nothing; that place kept its last good balance | money |
| "public keys" (the last panel, closed each time the screen opens; shown once the desktop has answered) | opens or closes the list: the jade zpub, the three multisig cosigner Zpubs and the EVM address, each whole, with its label and kind. They come from `/api/money/keys` when the screen opens and stay in memory only, never in the phone's preferences; the eye masks them like the amounts | money |
| the copy button on a key | copies that key whole, marked sensitive so Android's copy preview shows dots; the button is a check for a moment | money |

The hub screen (hub.mvr.ac, ported; the click counts that sort the rows are
the phone's own, since the hub's own counter sits behind authelia):

| Tap | Does | Lands |
|---|---|---|
| the status summary | expands / collapses the desk card, vps card and "needs attention" | hub |
| a service row | opens its url (`url` or `https://host`) in the browser; the tap counts for sort-by-use on this phone | browser |
| "no tile" tag, lock badge, state dot | nothing, display | hub |

The code screen (coding-agent sessions on the desktop, driven over one HTTP
and event API with two backends behind it: `claude-bridge`, which runs Claude
Code with Claude or DeepSeek and lists the same sessions the desktop's `claude`
tui has, and `opencode-serve`, the sessions the `oc` tui attaches to. The transcript is
coloured by meaning the way `salcc` colours a terminal, with its heuristics
ported: destructive commands and irreversible words red and bold, shell
commands mono, sentences that tell the operator to do something in the
tertiary colour, hedged clauses dim italics, narration dimmed. Tool calls are
one line each, reasoning is folded):

| Tap | Does | Lands |
|---|---|---|
| the session title (centred at the top, whole, on as many lines as it needs; session rows show the whole title too) | turns into an edit box holding the whole name, cursor at the end; ✓ or the keyboard's Done renames the session, ✕ or Android back leaves it as it was. A session open on the desktop is renamed through its own `/rename`, which Claude Code runs at once, mid-turn too, and records as a user-set title; a closed one gets the title written to its transcript; an opencode session through opencode's rename. Before a new session exists the title reads "new session" and the tap opens the sessions sheet instead | code |
| "new session" (the title, only before a session's first message) | opens the sessions sheet: "new session in" every project the server knows, then recent sessions newest first, working ones marked. An open session has no way into the sheet; another session is opened from the code card or the sessions screen | sheet |
| a session in the sheet | loads its transcript and follows it live | code |
| a session in the sheet, swiped to the left | closes it on the desktop after five seconds with an undo, as on the code card | sheet |
| a project under "new session in" | an empty session there; it is created on the first message | code |
| the line under the title (the model's mark, then model · effort · mode) | opens the session sheet; the line names the model, the effort when one is set, and the mode, as the session reports them (just "model" until a Claude Code session's settings arrive, never the model of the session opened before); a message never carries the model, so only the sheet changes it | sheet |
| session sheet: a model | claude (your default), fable, opus, sonnet, haiku, deepseek pro, deepseek flash, local muse (all Claude Code; the list is read again each time the code screen opens), opencode · deepseek; a Claude Code session is offered every Claude Code model and an opencode session only opencode's; a model of the kind the session already runs takes effect from the next turn without restarting it, and another kind restarts it with the conversation kept (see the next row for a desktop session); the last pick is what a new session starts with | sheet |
| session sheet: an effort | default (what the desktop's settings say), low, medium, high, xhigh, max; applied to the running session at once | sheet |
| session sheet: a mode | auto (a classifier approves or refuses each tool call), ask, accept edits, plan; every session started from the phone starts in auto; applied to the running session at once; approving a plan returns it to the mode it had before | sheet |
| session sheet, on a session open on the desktop (green dot) | the same model, effort and mode choices, for that session only: `claude-bridge` works the terminal's own controls in its tmux pane (shift+tab for the mode; the model picker, alt+p, for model and effort, confirmed with its "use this session only" key), so the desktop's defaults stay as they are; a model of another kind (claude, deepseek or local, which differ in the terminal's environment) ends that terminal's `claude` and continues the conversation on the new one: it reopens at once in a new tmux window (Claude Code ties a session to the account that started it, so it goes on as a copy under a new id; the bridge answers its two questions about that, gives the copy its name back, and the phone follows it, with the old one kept on disk and out of the lists); refused while the terminal waits on an answer, works on a turn, or runs a background command, since ending it there would lose that work | sheet |
| a session open on the desktop (green dot) | opens it and follows it live: `claude-bridge` watches the transcripts of sessions it does not run itself and pushes a change within about a second, so anything said in the desktop tui or the Claude app appears without reopening | code |
| type, then send | sends to the session (creating it first when new); the reply streams in as it is written. A message sent while the one before is still going out to the same session waits behind it, its bubble shown at once; one that hangs holds back no other session. One the desktop refuses comes back to the box, above whatever was typed since. The box and send work whatever else is wrong, also while the phone bridge is down, since the sessions answer on a port of their own; only attach and the microphone wait for it. Each session keeps its own unsent words and attachments, and so does a session not yet created: leaving and coming back finds them as they were, and a picture still uploading lands in the session it was picked for. Send waits for an upload; ✕ on its spinner gives it up | code |
| `/` as the first character, on a Claude Code session | a list above the box of every command and skill that session can run (built-ins, your skills, project and plugin skills), as `claude-bridge` reads it from Claude Code itself for that folder at `/command` (an Agent SDK start with no prompt, about 1.5 s the first time, kept 5 min); the best match sits nearest the box, a name matching from the start comes first, then from any word in it (`/rules` finds `hookify:writing-hookify-rules`), then anywhere, then by its description from three letters; tapping one fills `/name ` for its arguments and closes the list, and send runs it like typing it in the terminal. OpenCode sessions get no list, since their commands do not run from prompt text | code |
| the + left of the box | a menu: "a picture" or "a file or pdf"; both pick several at once | code |
| "a picture" | opens the phone's photo picker; each picture is shrunk to 2048 px, uploaded to `claude-bridge` (kept under `~/.cache/claude-bridge/uploads`) and shown as a thumbnail with a remove cross; send adds a line per picture naming its path, which Claude Code opens with its Read tool; the bubble shows the picture (or a "picture" chip once the app has restarted) instead of the path | code |
| "a file or pdf" | opens the phone's file picker on any type, up to 30 MB each; a picture picked here goes the picture way, anything else is uploaded as is under its own name and shown as a chip with its name and a remove cross; send adds a line per file naming its path, read the same way (Claude sees a pdf's pages; DeepSeek gets its text through `pdftotext`, which is on the bridge's path for that) | code |
| the transcript | shows the whole conversation like the terminal does, across context compactions, with a thin "earlier context was summarized here" line where each happened; follows new messages and replies while it is at its newest end; scrolled up to read, it stays where it is; it opens on the last 80 messages, and "earlier messages" at the top loads 160 more each tap | code |
| a message just sent | whether it is queued is decided when it is sent, from whether the session was working then. To an idle session: a faded bubble marked "sent · waiting for the session", pinned to the top. While the session works: one small "queued" line under the working line, nothing re-pinned. Either way it gives way to the real message, an ordinary bubble, the moment the transcript shows the session took it in, mid-turn or as a new turn, so "queued" only ever names a message still waiting | code |
| type, then send, on a session open on the desktop (green dot) | types the message into that session's tmux pane, as a bracketed paste followed by Enter, so the desktop tui runs it as if typed there; a session outside tmux answers "send from there" on the error line above the box | code |
| send while it works | queues the message behind the current turn | code |
| stop (replaces send while it works and the box is empty) | aborts the current turn; on a session open on the desktop (green dot) it presses Esc in its tmux pane, and when the tui puts the stopped prompt back in its input box (it does when no reply has been written yet) clears it with one Ctrl+C, so the next message from the phone is not typed after it | code |
| the microphone (replaces send while the box is empty, nothing is attached and nothing is working) | records; the attach button becomes ✕ and the box reads "listening · 0:07 · ✓ sends it". ✓ stops, the desktop's `stt-core` transcribes it through the bridge (a spinner meanwhile; the first one after a while loads the model, a few seconds, and with the GPU busy elsewhere the CPU does it in about ten), and the words go out as the prompt to the session they were said to; if another one is open by then they wait in that session's box. ✕ drops the recording. While it is transcribed the box can be typed in and sent as usual, and ✕ drops what was said. Asks for the microphone the first time; a recording too short says so on the error line | code |
| ↻ in the box, "not transcribed" | the desktop did not transcribe a recording, or voice mode was ended while it was still doing so: the recording is kept on the phone, across restarts of the app, until ↻ sends its words to the session on screen or ✕ drops it. Typing and sending work meanwhile | code |
| the waveform at the top right (voice mode) | a spoken conversation with the session, like ChatGPT's voice mode: a voice bar opens above the box, which stays where it is and works as always, and listens until a pause of about 4.5 s (a shorter pause to think does not end the turn, and there is no limit on how long it listens; ✓ sends at once), the desktop's `stt-core` writes it down, and it goes to the session with one more line asking for a short answer meant to be heard (the line is in the transcript, hidden from the bubble); when the turn ends the voice picked by holding the waveform reads the last reply, without code, tables or links, in the language just spoken (Portuguese or English, as Whisper heard it), then it listens again. While the reply is spoken it keeps listening, on the microphone source the phone cancels its own speaker's echo on: talking over the voice stops it within about half a second and starts the next turn from just before the first word; "cala a boca", "para", "stop" and the like said alone only stop it and are not sent. A dialog on the way (a permission, a question, the answers' review) is read out with its options by number and answered by voice: "a segunda", "option two", "sim", "não", the option's own words, or "cancela"; an answer it cannot place is asked once more, then "I need you on the screen", as is a dialog with checkboxes. Whisper's fillers ("Obrigado.", "Thanks for watching!") are not sent. The screen stays on while the app is in front. It goes on behind another app and with the screen off, where a notification says what it is doing, opens the session on a tap, and has "end"; "end", the waveform again, another screen of this app, swiping the app away, or two minutes of silence ends it. The app's own music pauses while it runs | code |
| hold the waveform | the voice picker, which opens without the desktop. First what reads: "phone" (the phone's own text-to-speech) or a desktop voice: calm, expressive (Chatterbox) or qwen (Qwen3-TTS), all cloned from one Brazilian Portuguese clip. A tap plays a line in it at once (the first one after a while loads the model on the desktop, about ten seconds) and keeps it for every session; while voice mode talks it only switches, from the next reply. The desktop voices are listed by `stt-core`; "the desktop voices are off" when it cannot answer. Then speed (0.8× to 1.5×), then the phone's own voices, used when "phone" is picked or the desktop cannot speak: the installed voices for Portuguese and for English, each tap playing a sample at once in what was picked; "default" leaves the choice to the engine. Google's duplicate offline/online copies and its default alias are listed once; a language with no voice installed offers Android's text-to-speech page to download one, and with two engines installed (Samsung's and Google's) a row of chips switches between them. Voice mode reads with the picked voice from its next sentence | code |
| the voice bar's right button | while listening, ✓ sends before the pause would; while it speaks, the microphone, or a tap anywhere on the bar, cuts the voice short and listens; while the session works, stop aborts the turn as stop does. ✕ ends voice mode at once, whatever it is waiting for | code |
| a stopped turn | its message is marked "stopped" with a "resend" chip: the turn the transcript records as interrupted, or the last message when the session is idle and nothing answered it; only the newest stopped turn carries the chip | code |
| "resend" | sends that message again, pictures and files included, without touching what is in the box | code |
| press and hold a message you sent | a menu: copy (the words), edit, and resend when that turn was stopped | code |
| edit (in the hold menu) | puts the message and its pictures and files in the box with the cursor at the end, for sending as a new message, above whatever the box already held, which stays; the turn already in the transcript stays | code |
| press and hold a reply | a menu with copy, which copies the whole reply's text as markdown | code |
| a reply's text | nothing; it is set in the phone's sans at 17 sp in the full-contrast text colour, as the Claude app sets a Remote Control session (on 2026-11-21 this replaced Source Serif 4 at 15.5 sp, which read small and dim beside it; tool lines and the calls summary went from mono to the same sans, and the composer became one pill with round buttons), and renders as markdown (headings, bold, italics, lists, quotes, links, inline code, code blocks that scroll sideways) with the colour markers and the salcc colouring kept; a table is a grid whose short columns never wrap, whose wordy columns wrap at a readable width, and which scrolls sideways as one with its first column pinned when it has three or more columns (chosen on 2026-11-17 from a deck of five) | code |
| a tool line | expands its command or file and its output; again collapses | code |
| a file the session sent (one card per file, name over folder, the caption above; never folded into "n calls") | fetches it afresh from `claude-bridge` and opens it in the viewer (below). A ring turns on the card while it is fetched, and a file that is gone says so on the notice line | the viewer, over code |
| "n calls · Bash ×4 · Edit ×2" (two or more calls in a row, across messages, with the thinking between them; text the model wrote breaks the run; only while "squash call chains" is on) | expands into the tool lines and thinking lines it stands for; again collapses. While the run is still going, the call in flight shows under it | code |
| "thinking · n lines" | expands the model's reasoning; again collapses | code |
| a permission card: once / always / reject | answers the agent's permission request; the card leaves when the server confirms | code |
| a question card: an option | answers a single-choice question at once; with several choices or several questions the options toggle and "answer" sends. A multiple choice may stay empty; "write my own answer" takes words, which count as soon as they are typed | code |
| a question card: skip | rejects the question | code |
| an answered question in the chat, "answered · Color: Blue · change" (never folded into "n calls") | opens it again with the picked answers marked; another option on a single-choice question, or "send correction" on the others, sends the agent a message naming the question, the new answer and the old one ("Correction to my answer: for "Which?" I meant "Red", not "Blue"."), since the agent has already read the first answer and history is not rewritten; close puts it back. The picks come from opencode's question metadata and, for Claude, from the transcript's `toolUseResult`, which claude-bridge hands over as the same `metadata.answers` lists | code |
| a session marked "needs you" (red) | it is waiting for an answer: a permission, a question or a finished plan; the home card counts them; opening it shows the prompt card at the bottom | code |
| a desktop prompt card: an option | a session open on the desktop that stops to ask shows the same choices here, read off its tmux pane; a tap presses that option's number in the pane, so the desk and the phone answer the same dialog and whichever is first wins; a tap on a prompt that has already changed on the desk is refused and the new one shown. Words half-typed in the desk's prompt box keep the keyboard from the dialog, so the first tap sets them aside with Ctrl+S; Claude Code puts them back after the next message sent | code |
| a desktop prompt card: an option that takes words ("Type something", "Tell Claude what to change") | opens a line to type in, filled with the answer the desk already holds (or with what was typed last, if that never arrived); ✓ puts it in. On a question's typed-answer row the bridge walks the cursor there with the arrow keys, clears the row with Ctrl+E Ctrl+U and types the words: on a single choice it then presses Enter, which answers and moves on; on a multiple choice it presses no Enter (typing ticks the row, Enter would untick it), and the next digit or arrow first steps the cursor off the row so it is not typed into it; next and submit send words still open in the line before moving on, and a question without tabs shows "send" while there are any; ✓ on an empty line drops a multiple-choice answer. Once filled, the row shows the answer itself, "your own answer · tap to change it". On a permission prompt it still presses the number, types the words and Enter. A typed answer whose row the bridge cannot reach (the cursor is nowhere it can read) is refused rather than guessed | code |
| a desktop prompt card: ‹ back / next › / esc | moves between a question's tabs or cancels the prompt, as the arrow keys and Esc do at the desk; when the desk's cursor sits in a typed-answer row or on the Submit/Next line, it is moved up out of it first, since the arrows would only move the text cursor there. Next works with nothing ticked. A lone multiple-choice question has no tab to its right, so next presses its Submit line, and the button says "submit" once something is ticked. What was asked comes from the AskUserQuestion call in the transcript and only the ticks come from the pane; a question drawn in a way the bridge cannot read arrives as up, down and enter keys, never as a card without a way on | code |
| a desktop prompt card: submit (the review step) | the review shows the answers and one filled "submit" button instead of option rows; it presses "Submit answers" | code |
| type, then send, on a desktop session waiting for an answer | refused with "waiting for an answer on the desktop": the paste and its Enter would land in the open dialog | code |
| ← at the top left, or Android back | collapses to home | home |

The panic screen (what is grinding the desktop, and the way to stop it; the
list is the eight heaviest user units by memory the kernel cannot just drop
plus swap, page cache left out; an app is named after itself, anything else
after its largest process; the desktop session shows as a row without a kill
button; refreshed every 3 s while the screen is open and every 10 s from
home):

| Tap | Does | Lands |
|---|---|---|
| "kill the biggest", first tap | arms it for 4 s; reads "tap again to kill <name>" | panic |
| "kill the biggest", second tap | kills the heaviest killable unit's whole cgroup; "killed <name>" appears under the list | panic |
| a row's "kill", first tap | arms that row for 4 s; the row turns red and reads "tap again" | panic |
| a row's "kill", second tap | kills that unit's whole cgroup | panic |
| anything else on a row, the gauges | nothing, display | panic |
| leaving the screen | disarms whatever was armed | home |

The gpu screen (what fills the card's 16 GB and who may hold it; refreshed
every 3 s while open and every 10 s from home; nothing here kills, that is
the panic screen's job, and the gpu-lock contract forbids signalling the
holder):

| Tap | Does | Lands |
|---|---|---|
| "free <models> · n G" | asks every resident below to unload, as on the card | gpu |
| a resident's "free" (an Ollama model in VRAM, or stt-core with whisper loaded) | asks only that one to unload; "freed <name>" appears at the bottom | gpu |
| a row under "using the gpu, by vram" | nothing, display: every process `nvidia-smi` lists, merged by name, with graphics or compute, its systemd service when it has one, and whether it holds the gpu lock or uses the GPU outside it | gpu |
| the gauges, the lock line | nothing, display | gpu |

The inbox screen (everything the desktop sent: unit failures, backups, the
nightly update, claude-code updates, the disk keeper, the tutor's nudges;
what used to arrive on Telegram) opens on "still open", then the rest under
one heading per day, newest first. Messages about one thing share a key in
their `ref` (`mandragora-notify` sets it from `MANDRAGORA_NOTIFY_KEY`, with
`MANDRAGORA_NOTIFY_STATE=open|closed` and, for a sender that repeats itself
while a problem lasts, `MANDRAGORA_NOTIFY_REPEATS` in seconds): one episode,
a failure and the recovery that follows it, or a crash loop and its hourly
pages, is one line showing the newest. A line is still open while its newest
message is open and, when it repeats, younger than two periods; unit-health's
failures, crash loops and dead services send keys, and its pages from before
the keys are read off their headline. Watch triggers notify like everything
else but are not listed here: they live on the watch screen, where accepting
one also takes its notification away, and no watch notification is posted
while the watch screen is open.

The nuclear alarm is the exception to all of it: an item of level `siren`
shakes the phone without a pause and loops a siren at full alarm volume until
it is accepted here or on the desktop. On vibrate it only shakes; on silent, and
in do-not-disturb when alarms are let through, it still sounds. A swiped-away notification comes
back within twelve seconds, and a restart of the app picks the alarm up again.
The phone asks the watch server itself when the desktop is unreachable, so it
rings with the desktop off. The siren is synthesized by `app/siren/make-siren.py`
and is the same file the desktop plays.

| Tap | Does | Lands |
|---|---|---|
| a row | expands or collapses its whole text, and on a folded line the earlier messages | inbox |
| "open <screen>" on a row | opens the screen the sender named (watch, plugin) | that screen |
| "link" | opens the link in the browser | browser |
| "dismiss" | drops the row, every message of a folded line, on the desktop too | inbox |
| "clear all", first tap | arms it for 4 s; it reads "tap again" | inbox |
| "clear all", second tap | drops every row | inbox |
| a notification | opens the inbox, or the screen it names; "accept" on a watch alert accepts it without opening the app; "accept" on the nuclear alarm stops the siren here and on the desktop | the app |

The mail screen (the desktop's Hotmail, read through the bridge; the desktop
stays the only mail client and the phone holds no credentials, so there is no
fresh mail when the desktop or the tailnet is down). It opens on the list: the
unread block first ("N unread"), then the rest under one heading per day,
newest first. A row is the sender, the subject and the date (the date never
truncates) and the unread dot. One folder at a time — the inbox unless you pick
another — and Junk shows too. Mail is rendered as text with its links — the HTML
part's scripts and remote loads never run on the phone:

| Tap | Does | Lands |
|---|---|---|
| the hamburger (bottom left) | opens the folders drawer; folders are nested on the dot and expand or collapse, and picking one shows that folder | mail |
| a message row | opens that message | mail message |
| a message row, swiped to the left | a red strip with "trash" follows the finger; past two fifths it fills and reads "let go to trash", and letting go there (or a fast flick past a third) moves the message to Deleted after five seconds, the row turning into a draining "moving to Deleted" with an "undo" chip; several can be swiped in a row, each on its own countdown, and the widget follows as each lands | mail |
| the pencil (bottom right) | a blank message | mail compose |
| "‹ mail" title, Android back | collapses to home | home |

The message view shows the subject, the sender, the recipients and the cc in
full — the whole addresses, never just the names — then the date and the body.
Links are underlined under their own words; a picture that was a link shows its
description, or its site. An address written out in full is a link too, and a
long one shows only its site. When a link's words name one site and it opens
another, the real one follows in brackets.
"reply", "reply all" and "move" sit at the bottom. The composer is one screen
for both: reply pre-fills to the sender, reply-all to every other recipient, the
subject "Re: " once, and the old text quoted one "> " line at a time; compose
starts blank. To, subject and body scroll together and "send" sits in the bottom
bar:

| Tap | Does | Lands |
|---|---|---|
| a link in the body | opens it in the phone's browser, or the app that takes such links; when nothing does, the notice line says so | the browser |
| "reply" | the composer pre-filled for this message | mail compose |
| "reply all" | the composer pre-filled to the sender and every other recipient | mail compose |
| "move" | the folders list; picking one moves the message there | mail |
| "send" | sends it through the bridge as the Hotmail account; "sending…" while it goes, then "sent" on the notice line and back to the list or the message | mail |
| "‹ mail" title, Android back (message) | back to the list | mail |
| "‹ mail" title, Android back (composer) | drops the half-written composer, back to the list or the message | mail |
| send while the desktop is unreachable or sign-in has expired | nothing sends; the error sits on the notice line and the draft stays | mail compose |

The mail widget (a real Android home-screen widget, `RemoteViews`, no new
dependency): the header counts the unread in the folder it shows and opens the
mail screen, with a ↻ at the right that fetches from Hotmail now; under it the
newest three messages, read or unread, each opening that message; the footer
reads the sync age, and a low widget gives its footer up for another row. It refreshes by push over
the inbox long poll — the bridge names a `mail` change number the way `app` and
`forward` work — and keeps the last answer so it still draws after a reboot or
off the tailnet; with "listen in the background" off nothing pushes and
Android's own 30-min floor is the fallback. Colours come from the matugen
palette, cached with the data. When sign-in has expired the count disappears,
the footer reads "sign in on desktop" and the rows dim.

The voice screen (speech to text on the desktop's faster-whisper, English and
Portuguese, through the bridge; the retired stt-via-telegram bot):

| Tap | Does | Lands |
|---|---|---|
| "record" | records from the microphone; the button counts the time | voice |
| the button while recording | stops and sends the clip; "transcribing on the desktop" until the text comes back | voice |
| "a file" | picks an audio or video file and sends it | voice |
| share audio or video to mandragora from any app | opens the voice screen and sends it | voice |
| "as said" / "to english" | keep the spoken language, or translate to English | voice |
| "auto" / a language | detect the language, or fix it | voice |
| "warm up" (only while the model is cold) | loads the model on the desktop | voice |
| "copy" / "share" / "forget" on a result | copies the text, shares it, or drops it from the phone's last 30 | voice |

The ask screen (the local model with the desktop's shell, the retired
llm-via-telegram bot; replies render as markdown):

| Tap | Does | Lands |
|---|---|---|
| type, send | plain text goes to the model; a slash command runs on the desktop: `/p <persona> <q>`, `/reg prompt, cmd, list or del`, `/run <name>`, `/sh <command>`, `/term <command>` (a terminal on the desktop), `/open <url>`, `/vj stats` or `undo`, `/context`, `/clear`, `/think`, `/help` | ask |
| stop (while it works and the box is empty) | stops between tool turns | ask |
| "thinking on" / "thinking off" | the model reasons before answering, the trace folded above each reply | ask |
| "clear" | forgets the conversation history the model sees | ask |
| a registered command's chip | runs it, as `/run <name>` | ask |
| "thought · tap to read" | unfolds the reasoning | ask |
| a shell or error line | unfolds its whole output | ask |

The plugin screen (the private services in the plugin slots; their titles
and folders come from each service's manifest, so this app knows nothing
about what any of them is) lists every plugin the registry reports. Each
one's conversation door opens the newest Claude Code session in the folder
its manifest names, or a new one there, and hands over to the code screen;
each web app a manifest lists opens in the phone's browser. Everything
after a conversation is a code chat: model and
effort pickers, slash commands (the service ships its own), questions,
permissions, attachments. A folder under `~/.local/` stays the plugin's: its
sessions never show on the code card, in the sessions screen or its search, or
in the new-session folder list, and opening one does not become the code
screen's "last session" (the app remembers those folders from the last
manifests, so this holds before they load too). A plugin that chats in a
project folder hides nothing: the project's sessions are listed as ever.

| Tap | Does | Lands |
|---|---|---|
| (opening it) | opens the conversation | code |
| "try again" (after the desktop did not answer) | asks again | code |

The share screen (share.mvr.ac both ways, through the bridge and the
site's tailnet-only route, so the phone needs no Authelia session; "received"
is what people sent with the public page, which also lands in the inbox as a
notification; "my links" is every file and text made public, newest first):

| Tap | Does | Lands |
|---|---|---|
| a received file's name, or "open" | fetches it into the app's cache (the chip counts the percent) and opens it in the viewer (below); a second tap within a day opens the copy already here | the viewer, over share |
| "save" on a received file | downloads it into the phone's Download folder (the chip counts the percent); afterwards the chip reads "saved" for the rest of the session | share |
| "delete" on a received file, first tap | arms it for 4 s; it reads "tap again" | share |
| "delete", second tap | deletes the file from share.mvr.ac | share |
| a link's name, or "copy link" | copies its public `share.mvr.ac/d/…` or `/p/…` address | share |
| "share" on a link | opens Android's share sheet with the address | the chosen app |
| "revoke" on a link, first tap / second tap | arms it for 4 s, then deletes it: the address answers 404 from then on | share |
| + | picks one or more files; each is sent as is (no shrinking, up to 2 GB) with a bar, and the addresses are copied, one per line | share |
| the box at the bottom, send | makes the text a public page and copies its address | share |
| share anything from any app with "public link" in the share sheet | opens this screen and sends it: files become file links (shared text with them goes along as the drop's message), text alone becomes a text link; the addresses are copied; on a cold start it waits up to 15 s for the desktop | share |
| the line at the top ("link copied · …", "saved to Download · …") | dismisses it | share |

The viewer (`state/ViewerStore.kt`, `ui/Viewer*.kt`: one layer over whatever
screen opened the file, mounted once in `MainActivity`; `store.viewer.openDesk(path)`
opens any file on the desktop from new code). Pictures up to 4096 px a side,
GIFs moving; video and audio with ExoPlayer, which pauses the phone's own
music; PDFs drawn page by page; text as UTF-8, the first 2 MB; Word, Excel,
PowerPoint and OpenDocument files as the pages LibreOffice on the desktop
makes of them (`POST /api/office/pdf` on `phone-bridge`, at most 100 MB, in a
sandbox with no network and no home), so those need the desktop. Web pages
go to the browser, since they may carry scripts:

| Tap | Does | Lands |
|---|---|---|
| "open with" → mandragora, or "open here" in the share sheet, from any app | opens the picture, video, audio, PDF, text or Office file it was given; nothing is sent anywhere, except an Office file to the desktop to become pages | the viewer |
| two fingers on a picture or a PDF | zooms, up to six times | the viewer |
| double tap on a picture | zooms in, or back out | the viewer |
| the arrow at the top, or "open with another app" when the app cannot show the file | Android's list of apps for the type, without this one | the chosen app |
| ✕, Android back | closes it, back to the screen below | that screen |
| leaving the app | pauses a video; audio goes on | the phone |
| volume keys while a file is open | the phone's own volume, not the desktop's | the viewer |

The files screen (the desktop's folders, read only: nothing here renames, moves
or deletes; listing and search are claude-bridge's `/files` and `/files/search`,
the bytes its `/file`; the path, the order and the search sit at the bottom, in
reach of the thumb; a folder seen once is there at once when you come back):

| Tap | Does | Lands |
|---|---|---|
| a folder | opens it | files |
| a file | fetches it and opens it in the app's viewer | viewer |
| the arrow on a file | saves it into the phone's Download folder; a ring counts it, a tick says it is there | files |
| a name in the path | goes to that folder | files |
| "a–z" / "newest" | changes the order, folders always first; kept across restarts | files |
| the box at the bottom | finds files and folders by name in this folder and everything below it, while typing; every word must be in the name; names that start with it come first, then the last changed; starting with a dot looks in hidden ones too | files |
| "show n hidden" (end of the list) | shows or hides the dotfiles, until the app restarts | files |
| Android back | clears the search, else goes to the folder before this one, else home | files, home |

The clipboard screen (the desktop's clipboard, read and set by hand; the
mirror in settings makes it follow automatically):

| Tap | Does | Lands |
|---|---|---|
| "copy to the phone" (under "on the desktop") | copies the desktop's clipboard into the phone's clipboard, so it can be pasted anywhere here; the button reads "copied" for a moment | clipboard |
| "refresh" | reads the desktop's clipboard again | clipboard |
| the box under "send to the desktop", then "set on the desktop" | puts that text on the desktop's clipboard, which now reads it | clipboard |
| "from the phone" | fills the box with the phone's own clipboard, to review before setting | clipboard |
| "clipboard ⌄" title, Android back | collapses to home | home |

The watch screen (watch.mvr.ac, the retired watch bot's commands; triggers
also arrive as notifications) opens on what needs you: every trigger not yet
accepted from a watch that notifies, grouped by watch, newest group first,
then "watching" with one line per watch and a word for its state ("3 open",
"waiting", "waiting · once", "failing"); finished, feed and paused watches fold
into one line each. A watch is either once (one message, then it stops) or repeat
(a message every time), chosen above the box when it is made and changed on its
page. A watch is the condition, not the place: a sentence that became five
places is one group and one line. Counts and lists are what the keyword rule
let through, the same gate push uses, so they match what could have paged.

| Tap | Does | Lands |
|---|---|---|
| the check on an item | accepts that event | watch |
| "accept all N" beside a group | accepts every open trigger of that watch, every place | watch |
| "N more" / "show fewer" | shows the rest of a group's items, or folds them back to two | watch |
| "done · N" / "feeds · N" / "paused · N" | unfolds or folds those watches | watch |
| a group's name or a watch's line | opens the watch's page: its condition, once or repeat, "nags until accepted", the places it watches with when each was polled or its error, and up to 30 things it fired (all the open ones, whatever their number) | the watch's page |
| ← "watch", Android back (on a watch's page) | back to the list, where it was scrolled | watch |
| the check on a trigger (watch's page) | accepts it; the line reads "accepted" | the watch's page |
| "accept all" (bottom row) | accepts every open trigger of the watch | the watch's page |
| "once" / "repeat" (watch's page) | changes the whole watch, every place; a finished watch set to repeat starts looking again, a paused one stays paused | the watch's page |
| "test the siren" (the nuclear alarm's page), first tap | arms it for 4 s; it reads "tap again" | the watch's page |
| "test the siren", second tap | sounds the alarm on the phone and the desktop, marked TEST; it stops when accepted or after two minutes | the watch's page |
| "watch again" (bottom row, a once watch that fired) | starts it again, still once | the watch's page |
| "pause" / "resume" (bottom row) | stops or restarts polling every place of the watch; a watch with one place still running reads "pause" | the watch's page |
| "poll now" (bottom row) | polls every place at once; the line on top says how many new of how many fetched | the watch's page |
| "pause" / "resume", "poll" on a place (a watch with more than one place) | the same for that place alone | the watch's page |
| "delete" / "delete all" (bottom row) | the bottom row, and the watch's group and line on the list, turn into "deleting in 5 s" with a draining line and an "undo" chip, the same countdown as closing a session; only when the five seconds run out is the watch deleted, with every place it watches, and the list says so | watch |
| "undo" on a counting row | keeps the watch; nothing was sent | where it was |
| a trigger's title | opens its link | browser |
| the line on top after an action | dismisses it | watch |
| "once" / "repeat" above the box | how the next watch is made; repeat unless changed, and back to repeat after each one | watch |
| the box at the bottom, send | builds a new watch from a sentence with the desktop's own model, in about ten seconds; when it cannot (GPU taken, nothing to watch found) the line on top says why and the sentence stays in the box | watch |
| "watch ⌄" title, Android back (on the list) | collapses to home | home |

Lock screen and notification: prev / play / next act on the owner; the body
opens the app on the music screen; volume keys follow the pill (desktop side moves the desktop's
volume, phone side the phone's); the subtitle reads "artist · on the
desktop" or "artist · on the phone". No move button on the lock screen.

The lock screen shows whatever plays. Music and a desktop video (a
browser's YouTube tab, mpv) take turns: when only the video plays, that one
player becomes the video's, with its title, thumbnail and position and
"channel · YouTube on the desktop" under it; prev / play / next / seek act on
that tab and the volume keys on the desktop's volume. It stays there paused,
so the video can be resumed, until music plays again or the tab goes away.
Starting either one from the phone pauses the other. When both play anyway,
because one was started at the desk, a second media notification shows the
video beside the music. The app asks the desk every 5 s while it is open;
in the background, from the music player's own foreground service, every
15 s while the screen is on and again the moment it turns on, and not at all
while the screen is off. The inbox listener (settings, "listen in the
background") is a second foreground service with a quiet notification of its
own, started again after a reboot or an update, that holds one long poll to
the bridge and turns new items into notifications. Voice mode is a third
(`TalkService`, type microphone), up only while a conversation is: Android
mutes the microphone of an app off the screen unless such a service was
started while it was on it. The desktop's microphone is a fourth
(`MicService`, same type), up only while it is on. Alerts reach the phone
only over the tailnet; while it is off they queue on the desktop and land on
reconnect.

The listener keeps the app's process alive, so everything else the app
does on a timer runs in the background too unless it is told not to, and
every request wakes the phone's radio. On 2026-11-23 the bridge's log showed
about 800 requests an hour from a phone nobody was using, all night: the
desk's players every 7 s, the config every 40 s, the inbox poll, and the
lease heartbeat every 6 s while the phone held the music. Away from the
screen the app now asks for the desk's players only while the screen is on,
reads the config every 10 min instead of 30 s (and at once on coming back),
renews mpd's idle connection every 290 s instead of 50 (mpd keeps an idle
client past its own 60 s timeout, and coming back to the front ends the
wait at once), sends the lease heartbeat every 15 s, and the ask, voice and
watch screens stop polling until the app is back. What still runs: the
inbox poll (45 s), the heartbeat while the phone holds the lease, the photo
job every 15 min and the music copy hourly on wifi.

The phone's own notifications reach the desktop through the app. With
notification access granted
(a row in "this phone" until it is; on Android 13 and later, for an app first
installed from the browser, the switch stays grey until the app's info page,
⋮, *Allow restricted settings*), every notification that would make the
phone alert goes to `POST /api/phone/notify`: not ongoing ones (music, a
call in progress, a download), not group summaries, not silent or
low-importance channels, not the app's own, and an update with the same
words, or one marked to alert only once, only the first time. Nothing
queues: a notification posted while the desktop is out of reach is not sent
later. WhatsApp stays on the phone while WhatsApp Web is open on the
desktop, since that window notifies by itself; the desktop decides, at the
moment the notification arrives. The same goes for switching them off: one
flag on the desktop, flipped from the bell's middle-click in waybar or the
switch in settings, and each side shows the other's flip.

Not now: ytdl client, sync status, deleting or forking sessions from the phone (the bridge already answers those). They get a card and a table
here when they come.

## Trying the app on the desktop

`phone-emu` runs the real APK in the Android emulator so the app can be
used, not looked at: tap, go back, lock the virtual phone, press its volume
keys. The first run creates a virtual device (Android 35, the phone's 1080×2400
screen) under `~/.local/share/mandragora-phone/`, boots it, builds the debug
APK unless `PHONE_APK` names one, installs it, grants notifications and music
access, pushes the song mpd is on plus the twelve newest files from `~/Music`
into the device's Music folder, at the same path below it as in `~/Music` so the phone side has something to play, and
opens the app. Later runs reuse the booted device. The build signs with the
same debug key `phone-push` uses (`~/.android/debug.keystore`, copied into the
emulator's user home on every run), so a build from either tool installs over
the other; an app on the device signed with any other key is uninstalled and
installed afresh. The emulator reaches the
desktop's tailnet address through the host, so the volume bar, the pill and
"play something" act on the real mpd and the real sink; use it the way the
phone would be used, music included. Rendering is software by default
(`PHONE_EMU_GPU=host` for the GPU), and the window is an X11 window under
Hyprland; `PHONE_EMU_HEADLESS=1` boots it with no window and no audio, for
checks driven over adb while nobody is looking.

## The icon

The launcher icon is the two-tone sprout chosen on 2026-11-15 and it follows
the desktop's wallpaper: twelve hue variants are compiled in as
`activity-alias` entries and the app enables the one nearest the live
palette's primary hue whenever it leaves the foreground. The app-level icon,
the one the lock screen shows beside the app's notifications and media
controls, is a grayscale variant that never changes. `app/icon/README.md`
has the mechanism, the generator and the candidate pages from the three
rounds, for the next time the icon changes.

## Building the app

`app/` is a plain Gradle project (AGP 8.7, Kotlin 2.1, Compose, Media3). The
SDK comes from the `phone` dev shell (`android-nixpkgs`: platform 35,
build-tools 35, platform-tools), so nothing is installed under `~/Android`.

```
cd nix/hosts/mandragora-phone/app
nix develop /etc/nixos/mandragora#phone -c ./gradlew assembleDebug
```

- The SDK lives in the nix store and is read-only, so `buildToolsVersion` is
  pinned to the one the shell provides; AGP's default would try to download
  another and fail.
- The aapt2 Gradle pulls from Maven is a generic Linux binary that cannot run
  on NixOS; the shell points `android.aapt2FromMavenOverride` at the SDK's.
- The desktop's tailnet ip is compiled in from `nix/snippets/tailnet.json`
  (`MANDRAGORA_DESKTOP_IP`); everything else comes from the bridge at runtime.
- Signing: `phone-push` builds **debug** unless `PHONE_KEYSTORE` is set. The
  debug key is `~/.android/debug.keystore`. Moving to a release key later
  changes the signature, which Android only accepts after an uninstall.
- Versions: `versionCode` is the build's minute since the epoch, so every
  build is newer than the one before and Android never sees a downgrade;
  `versionName` is `git describe --always --dirty`, so the update line and
  the installed app name the commit they came from.
- Publishing: `phone-push` copies the APK and an `app.json` (version, sha256,
  size) into `~/.local/share/mandragora-phone/app/`, atomically, APK first;
  the bridge serves both. The emulator's `phone-emu` installs over adb and
  does not touch the slot.

Everything after step 1 is reachable only over the tailnet, so step 1 is the
whole security model: no tailnet, no phone.

## The quality gate

Nothing reaches the phone without passing `phone-gate`. `phone-push` runs it
on the APK it just built and publishes nothing when it fails; commits that
touch the app, either bridge or the gate itself run its fast half through
`mandragora-audit` check 22.

| check | what it holds | fast | full |
|---|---|---|---|
| detekt | Kotlin style and complexity, `quality/detekt.yml` on top of the defaults (Compose's dp literals, PascalCase composables and long composables excepted) | ✓ | ✓ |
| unit tests + Kover | the `logic` package (pure decisions: call folding, stopped turns, which player the lock screen shows, the either/or rule, the active-session test) has at least 80% line coverage; a decision belongs there, with a test, rather than in a composable or a service | ✓ | ✓ |
| lockout tests | nothing may keep him out of a session. `app/app/src/test/kotlin/ac/mvr/phone/lockout` runs the real code screen (Robolectric) against a desktop that hangs or fails one thing at a time, then all at once, and each time opens a session, types, taps send and requires the words to arrive; `BoxRoomTest` opens everything that can sit above the box at five screen sizes, keyboard up included, with normal and double-size letters, and requires the box and send wholly on screen. Anything new that can hang, fail or cover the box gets a test there | ✓ | ✓ |
| ruff | bug rules only on both bridges and the microphone service: pyflakes, bugbear, async pitfalls, pylint errors | ✓ | ✓ |
| basedpyright | standard mode over both bridges, the microphone service and their tests (`pyrightconfig.json` at the repo root, so the editor reads it too) | ✓ | ✓ |
| pytest | `bridge/tests`, `mic/tests` and `.local/share/claude-bridge/tests`, against a fake `playerctl` and a fake `stt-core`, never the real ones; coverage may not fall under `quality/coverage-floors` | ✓ | ✓ |
| live Claude Code | `claude-bridge/tests/test_live_claude.py` opens the real `claude` binary in a tmux server and config folder of its own, offline and with no login, and has the bridge resume a made-up session on another account: no question may reach the phone, and the phone must follow the copy. `claude-code-update` runs it (`claude-bridge-check`) on every new Claude Code before switching to it and leaves the pin where it was when it fails; a timer runs it every six hours with his own cached feature flags, since Anthropic turns new questions on from its side with no new version, and tells the phone inbox | ✓ | ✓ |
| Android lint | warnings are errors | | ✓ |
| `phone-smoke` | a separate headless emulator (`mandragora-phone-check`, port 5560, never the one `phone-emu` gives you) installs the APK, launches it, locks, and requires the app still running, the music player and the inbox listener as its only foreground services, and no crash; then reboots it and requires no crash at boot | | ✓ |

What existed before the gate is grandfathered, not hidden: `quality/detekt-baseline.xml`,
`app/app/lint-baseline.xml` and `quality/pyright-baseline.json` list it, and only a new
finding fails. Fixing an old one and rewriting the baselines with `phone-gate
baseline` shrinks them; a diff that grows them is a decision to defend in the
commit. The coverage floors only go up: raise a floor when the tests raise the
number. `PHONE_GATE_MODE=fast phone-push` skips lint and the emulator, for when
the emulator itself is the broken thing; say so in the commit that follows.

## Traps

- Android stops background VPNs under battery pressure. Without *Always-on*
  and *Unrestricted*, the app is dead exactly when it is reached for. On this
  Samsung, One UI also puts apps it considers unused to sleep after a few
  days (Settings, Battery, Background usage limits); Tailscale belongs in
  *Never sleeping apps*. The app tells the two failures apart: with
  no VPN up at all the header says "tailscale off" and the banner turns into
  "Tailscale is off on this phone · tap to turn it on", which asks Tailscale to
  connect and opens it; it reconnects to the desktop by itself the moment the
  VPN comes back.
- The smoke test's emulator cold-boots every time (`-no-snapshot` whenever
  `PHONE_EMU_HEADLESS` is set). Its quick-boot snapshot used to be saved on
  every exit, and one saved with a wedged network made every later run fail
  with "foreground services after locking: inbox.InboxService": the app
  never reached the desk, so the music player had nothing to run for.
  `toybox nc -w 3 <desktop ip> 6600` from `adb shell` answering "Network is
  unreachable" is that state.
- The music copy takes audio and `.lrc` only, the same list on both ends
  (`MIRROR_SUFFIXES` in `server.py`, `MIRRORED_SUFFIXES` in
  `MusicMirrorPlan.kt`). A new file type needs a line in both, or it never
  arrives. Hidden folders (`.viz`, `.emotion`, `.lyrics`) never travel.
- Files in `Music/` from the Syncthing years that the desktop has since
  deleted are not the app's to delete: it only removes what its own list
  says it placed. Copies already there at the right size were adopted on
  the first pass instead of fetched again.
- Wireless debugging's connect port is not the pairing port, and both change.
- The phone hotspot does not forward ICMP; failover scripts cannot ping it.
