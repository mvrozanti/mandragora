# Mandragora Secrets: The Sovereign Vault

This document defines the technical strategy for keeping secrets out of version control while maintaining a fully declarative Nix system.

## 1. Zero-Secret Mandate
No plain-text password, API key, or private key shall exist in any Git branch. 

## 2. Tooling: `sops-nix`
Mandragora uses `sops-nix` for its native integration with the NixOS module system.
- **Encryption:** AES-256 via `sops`, with key wrapping by `age`.
- **Storage:** Encrypted `.yaml` files under `secrets/`, committed to the
  public repo. Ciphertext is safe to publish; the identity is not.

## 3. Key Model
There is exactly **one** recipient. `.sops.yaml` declares a single age
public key (`&main`) and a single creation rule, `path_regex:
secrets/.*\.yaml$` — so any `.yaml` at any depth under `secrets/` is
encrypted to that one identity, with no per-file configuration.

| Item | Value |
|---|---|
| Recipient | the `&main` age public key in `.sops.yaml` |
| Private identity | `/persistent/secrets/keys.txt` (root, `0600`, desktop only) |
| Nix wiring | `nix/modules/core/secrets.nix` (`sops.age.keyFile`) |
| Reference syntax | `config.sops.secrets."<path>".path` |
| Secrets tool | `sss` (`.local/bin/sss.sh`, see below) |
| Decrypt helper | `mandragora-sops-decrypt <in> <out> <file>` (decrypt-only; asks the operator password) |

No sops path is passwordless under sudo. Root `sops` can run commands
(`exec-env`, `exec-file`, the editor behind `sops edit`), so a
passwordless rule for it was root for any process running as `m`; it was
removed. The `mandragora-sops-decrypt` helper, which can *only* decrypt
(fixed key, cleared environment, allowlisted types, input read as the
calling user, so it cannot read a root-only file), was the one caller
that still ran it without a password — but nothing automated needs it,
so its passwordless rule was dropped too. The hand-run `sync-env.sh`
and every `sss` command that decrypts ask for the operator password now.

Secrets are slash-namespaced (`user/password`, `github/personal_access_token`,
`perception/twitch_client_secret`, …). Run `sops filestatus` to confirm a
file is encrypted without decrypting it.

### What the password protects

The password guards the encrypted files, not the running system. At boot
sops-nix decrypts every declared secret into `/run/secrets`, and most of
them belong to `m` so that `m`'s tools can use them. Any program running
as `m`, an agent included, can read those without a password. Only a
secret owned by another user, or one nothing declares, stays behind it.
Give a secret `owner = "m"` only when something running as `m` reads it.

`nix/modules/core/secrets.nix` refuses to build a system with a
passwordless sudo rule for sops, and audit check `27-secret-paths` fails
when a script reads a `/run/secrets` path that nothing declares.

### Adding, replacing, reading, deleting: `sss`

| Command | Password | What it does |
|---|---|---|
| `sss` | per action | picker over every secret: edit, replace, show, delete, add |
| `sss ls` | no | names only |
| `sss set <name>` | no | add or replace; value from stdin or a hidden prompt |
| `sss edit [<name>]` | yes | open in the editor; no name opens `secrets.yaml` |
| `sss get <name>` | yes | print the value |
| `sss rm <name>` | yes | delete, after a confirmation on a terminal |

Every secret has its own file, `secrets/store/<name>.yaml`. Encrypting a
new file needs only the public key in `.sops.yaml`, so an agent can add or
replace a secret without the private key. Adding to a shared file would
need it, because sops reuses that file's data key.
`nix/modules/core/secrets.nix` points each declared secret at its file, so
a declaration needs no `sopsFile` line.

`secrets/secrets.yaml` holds only `user/password` and
`age_backup/lifeboat_key`, where a wrong value locks m out. `sss set` and
`sss rm` refuse any name in that file; change those with `sss edit`. Audit
check `13-sops-encrypted` refuses a commit or a switch when the file lost
one of them or gained anything else, so a script that wipes it cannot
reach the system. Change a secret only through `sss`: writing sops output
back over its own input empties the file.

`sss` acts on the worktree it is run from, and on the main checkout from
anywhere else. Files under `secrets/vps/` hold a whole env file each, so
they are edit-only too, and `sync-env.sh --push` sends them.

**No host other than `mandragora-desktop` holds a decryption identity.**
There are no SSH-key-derived recipients and no per-host age keys. Adding a
host means adding its public key to `.sops.yaml` and re-encrypting — note
that `docs/install/bootstrap-age-key.sh` *overwrites* `.sops.yaml`
wholesale and would drop any recipient added after first install.

## 4. VPS Runtime Secrets
`mandragora-vps` is not a NixOS host and has no age identity, so
`sops.secrets` does not reach it. Its docker-compose stacks read plain
`.env` files, which for a long time existed **only** on that instance's
boot volume — unrecoverable if the volume were ever lost.

Those files are now mirrored into `secrets/vps/<name>.yaml`, one encrypted
file per runtime file, described by
[`../nix/hosts/mandragora-vps/env-manifest.json`](../nix/hosts/mandragora-vps/env-manifest.json)
and moved by
[`../nix/hosts/mandragora-vps/sync-env.sh`](../nix/hosts/mandragora-vps/sync-env.sh):

```
sync-env.sh --pull   --all    # VPS  -> secrets/vps/*.yaml  (capture)
sync-env.sh --push   <name>   # secrets/vps/*.yaml -> VPS   (restore)
sync-env.sh --verify --all    # compare both sides, revealing nothing
```

The desktop is always the one that decrypts; the VPS only ever receives a
rendered file, restored to the uid/gid/mode recorded in the manifest.
Plaintext is streamed through a pipe in both directions and never written
to local disk. `--verify` compares key names and per-value digests for
dotenv entries, and a whole-content digest for binary entries, so it can
prove the two sides agree without printing a secret.

Note that `--pull`/`--push` normalises dotenv whitespace: values, keys and
comments round-trip byte-exactly, but blank lines are dropped. Three files
(`basilica`, `drive-crypto-stox`, `seafile`) therefore differ cosmetically
from their VPS copies while being functionally identical.

`deploy-stacks.sh` deliberately never sends or deletes remote `.env`
files, so the two drivers do not interfere.

## 5. Agent Instructions for Secrets
- **NEVER** ask for a password in plain text.
- **NEVER** propose a Nix module that contains a string like `password = "123456";`.
- **ALWAYS** check for the existence of a corresponding `sops.secrets` entry before configuring a service that requires authentication.
- **ADD or REPLACE** a secret with `<command that prints it> | sss set <name>`, from your worktree. Never put the value in an argument, a file, or a commit message.
- **NEVER** read, print, or log the contents of `secrets/`, or of any `.env` on `mandragora-vps`. Use `sync-env.sh --verify` to check them instead.

## 6. Key Recovery (The "Lifeboat")
A master `age` key must be stored in physical "Cold Storage" (e.g., a paper backup or a dedicated USB in a safe) to prevent total lockout if all machines are lost.

In addition to cold storage, the `age-key-backup` service (`nix/modules/core/backup.nix`) mirrors the key weekly to `mandragora-vps` and verifies the copy — see [`docs/persistence.md`](persistence.md) §2–3 for the stream/verify mechanics and restore runbook.

The mirror is **encrypted to a lifeboat age recipient** before it leaves the desktop, landing at `/home/opc/backups/age-key/keys.txt.age`. This matters because the ciphertext the master key unlocks is published in a public repo: a plaintext mirror would make a VPS compromise a total secret compromise. The lifeboat identity's private half lives in sops at `age_backup/lifeboat_key` and, critically, must **also** be kept in cold storage — in the disaster where the desktop is gone, sops cannot be read, and without the lifeboat identity the VPS mirror is unopenable.

Retrieve it for cold storage with:

```
sudo SOPS_AGE_KEY_FILE=/persistent/secrets/keys.txt \
  sops decrypt --extract '["age_backup"]["lifeboat_key"]' \
  /etc/nixos/mandragora/secrets/secrets.yaml
```
