<div align="center">

# `mandragora`

[![NixOS](https://img.shields.io/badge/NixOS-unstable-5277C3?style=flat-square&logo=nixos&logoColor=white)](https://nixos.org)
[![Hyprland](https://img.shields.io/badge/Hyprland-Wayland-58E1FF?style=flat-square&logo=wayland&logoColor=white)](https://hyprland.org)
[![Flakes](https://img.shields.io/badge/flakes-enabled-7EBAE4?style=flat-square&logo=snowflake&logoColor=white)]()
[![Impermanent](https://img.shields.io/badge/root-ephemeral-FF6B6B?style=flat-square)]()
[![sops-nix](https://img.shields.io/badge/secrets-sops--nix-F5A623?style=flat-square&logo=gnuprivacyguard&logoColor=white)](https://github.com/Mic92/sops-nix)

<a href="https://demo.mvr.ac"><img src="docs/assets/readme/gource.png" width="600" alt="gource visualization of mandragora's git history" /></a>

</div>

---

## Why this exists

This is my second skin: the whole machine is one Nix flake, and I can
rebuild it from zero in about half an hour. Between rebuilds it only
changes when I change it, because nothing runs that isn't declared here.
It is one user on one machine, not a framework for anyone else. The
things I don't want to hold in my head are written down in
[`docs/`](docs/index.md).

## What you get

- **Declarative everything.** No `pacman`, no hand-placed dotfiles, no
  `systemctl enable`. Every program, keybind, service and theme is a Nix
  expression in this repo.
- **A clean slate on every boot.** The root is wiped at reboot; only
  `/nix`, `/persistent` and `/home/m` survive. It keeps the disk small
  and the system tidy ([`docs/persistence.md`](docs/persistence.md)).
- **Hyprland on NVIDIA, running Wayland.** Tuned for a single RTX 5070 Ti
  ([`docs/hardware.md`](docs/hardware.md)).
- **Secrets stay encrypted.** sops-nix + age; the vault is never read
  directly, only through `sops` ([`docs/secrets.md`](docs/secrets.md)).
- **One flake, seven hosts.** Desktop, WSL, macOS (nix-darwin), rescue
  USB, VPS, Kindle and phone, each a directory that builds from the same
  lockfile (see [Hosts](#hosts)).
- **The repo checks itself.** `mandragora-audit` runs the invariants
  (language purity, doc-link integrity, Hyprland syntax, formatting,
  shellcheck) as a pre-commit gate ([`docs/audits.md`](docs/audits.md)).

## Getting in

| You want to… | Do this |
| ------------ | ------- |
| See what a build would pull | `nix build .#nixosConfigurations.mandragora-desktop.config.system.build.toplevel --dry-run` |
| Reproduce it from scratch | [`docs/install/INSTALL.md`](docs/install/INSTALL.md) — partition, mount, bootstrap age key, install, reboot |
| Build a rescue USB | `nix build .#usbImage` |

## Hosts

| Host | Purpose |
| ---- | ------- |
| `mandragora-desktop` | Primary workstation — Hyprland, impermanent Btrfs root, full ricing pipeline |
| `mandragora-wsl` | Same profile under WSL2 — corporate-laptop fallback ([`docs/appendix/wsl/README.md`](docs/appendix/wsl/README.md)) |
| `mandragora-macos` | Same CLI baseline on a work-issued Apple Silicon Mac via nix-darwin ([`docs/appendix/macos/README.md`](docs/appendix/macos/README.md)) |
| `mandragora-usb` | Bootable installer / rescue image — `nix build .#usbImage`, test-driven via `nix run .#refiner -- --auto` |
| `mandragora-vps` | Oracle Cloud aarch64 VPS — **not NixOS**; home-manager + Docker Compose stacks behind a Caddy proxy ([`nix/hosts/mandragora-vps/INVENTORY.md`](nix/hosts/mandragora-vps/INVENTORY.md)) |
| `mandragora-kindle` | Jailbroken Kindle Paperwhite (armhf) — Tailnet node + KOReader dashboard, **not NixOS** ([`nix/hosts/mandragora-kindle/README.md`](nix/hosts/mandragora-kindle/README.md)) |
| `mandragora-phone` | Android phone — Tailnet node, native remote/player app that also keeps the music library, **not NixOS** ([`nix/hosts/mandragora-phone/README.md`](nix/hosts/mandragora-phone/README.md)) |

## Repository structure

```
.
├── flake.nix              # the single entry point; every host resolves from here
├── nix/
│   ├── hosts/             # one directory per host (desktop, wsl, macos, usb, vps, kindle, phone)
│   ├── modules/
│   │   ├── core/          # system-level: boot, secrets, impermanence, networking
│   │   ├── desktop/       # Hyprland, waybar, input, theming
│   │   ├── user/          # per-user programs and home config
│   │   ├── services/      # systemd services
│   │   ├── shared/        # modules shared across hosts
│   │   └── audits/        # the mandragora-audit invariant suite
│   ├── pkgs/              # custom packages, registered in overlays.nix
│   ├── snippets/          # lua / css / shell loaded via builtins.readFile (language purity)
│   └── etc/               # system-wide files
├── .config/               # XDG-mirrored non-Nix config at the repo root (hypr, waybar, …)
├── .local/                # XDG data mirror (bin/, state)
├── docs/                  # the router, survivor docs, ADRs and the incident archive
├── secrets/               # sops-encrypted vault — never read directly, use `sops`
└── AGENTS.md / CLAUDE.md / GEMINI.md / RTK.md / ANTICLAUDE.md   # what the agents read
```

Non-Nix config lives in XDG-mirrored directories at the repo root and is
loaded with `builtins.readFile`, never embedded in a `.nix` heredoc.

## Workflow

```
Edit    nix/... or XDG-mirrored config at repo root
Rebuild mandragora-switch [msg]   # commit + nixos-rebuild switch + push
Verify  test the changed feature directly — there is no unit test suite
```

Full common-tasks reference and aliases: [`docs/workflow.md`](docs/workflow.md).

## Docs

Start at [`docs/index.md`](docs/index.md); the rest of the docs link from
there. [`docs/architecture.md`](docs/architecture.md) covers the
architecture, and [`docs/incidents/`](docs/incidents/) holds the
post-mortems.

AI agents (Claude Code, Gemini, local LLMs) read [`AGENTS.md`](AGENTS.md)
first — it holds the non-negotiables, file-safety rules, and per-agent
policy variances.

## Knowledge Base

<div align="center">

<a href="https://demo.mvr.ac"><img src="docs/assets/readme/demo.gif" width="900" alt="mandragora desktop demo" /></a>

</div>

---

<div align="center">

> *If a system is to serve the creative spirit, it must be entirely
> comprehensible to a single individual.*

</div>
