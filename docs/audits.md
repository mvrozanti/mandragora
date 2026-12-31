# Repo Audits

Deterministic, errors-only test suite that enforces AGENTS.md
non-negotiables mechanically. Sibling to the runtime health checks in
`nix/modules/audits/{default,cve-scan}.nix` (disk, SMART, units, thermals,
strays) — those audit the *running system*; this audits the *repo*
before changes land.

`nix/modules/audits/port-wiring.nix` keeps every server's address its own. New
servers need no entry: ports declared in the config are read from it, the others
are learned while the server or container runs.

- **The kernel refuses a server's TCP port to every other program**
  (`port-guard`), also while the server is down. The other program gets "Address
  already in use" although nothing listens; `journalctl -u port-wiring` says who
  was refused and whose port it is. A server stopped with `systemctl stop` gives
  its port up within a minute. To run a copy by hand in place of one that is
  failing, start it under its name:
  `systemd-run --user --scope --unit=<server> <command>`.
- **Every minute it checks who answers**, and pages when another program or
  container has a server's port, when a declared server runs but is silent, or
  when the VPS sends requests to a port no server here owns.
- **On the VPS** no two containers may share a name, a published port or a site.
  `vps-wiring` checks the stacks in the repo at build time, the stacks being
  deployed before `deploy-stacks.sh` changes anything, and the running containers
  every 15 minutes.

`systemctl stop port-guard` takes the kernel part off.

Anti-goal: no LLMs in the audit loop. Shell + standard CLI tools plus
purpose-built linters (`statix`, `deadnix`, `shellcheck`, `hyprctl`);
no interpreter or model in the loop. If a check needs judgment, it doesn't belong here.

## Layout

```
.local/share/mandragora-audit/
  audit.sh              dispatcher
  lib/common.sh         OK/FAIL helpers, allowlist loader
  checks/NN-name.sh     one file per check, numbered for ordering
  allowlists/NAME.txt   exact whole-line entries; # for comments
  hooks/{pre-commit,commit-msg}
nix/modules/audits/repo.nix  packages mandragora-audit + sets core.hooksPath
```

## Invocation

- `mandragora-audit` — run everything against `/etc/nixos/mandragora`.
- `mandragora-audit --check NAME` — single check (with or without
  numeric prefix: `01-no-extraconfig` or `no-extraconfig`).
- `mandragora-audit --skip NAME` — drop a check (repeatable).
- `mandragora-audit --staged` — restrict scope to staged files
  (`git diff --cached --name-only`); used by the pre-commit hook.
- `mandragora-audit --list` — discovered checks.

Checks run concurrently, one job per CPU, and their output is printed in
check order once all have finished, each check's stdout and stderr
merged. A check must not depend on another or share a fixed temp path;
use `mktemp`.

Exit code: 0 = clean, 1 = at least one failure, 2 = bad invocation.

## Integration points

- **pre-commit hook** — runs all repo-tier checks on staged files,
  skips `conventional-commits` (commit message doesn't exist yet). It
  does nothing when `mandragora-switch` has just audited the exact tree
  being committed (see below).
- **commit-msg hook** — runs `conventional-commits` against the
  candidate message file.
- **mandragora-switch** — stages with `git add -A`, then runs the full
  audit on that snapshot, so brand-new files are in scope. A failure
  aborts the switch and restores the index to what it was before
  staging. A pass records the audited tree hash in the worktree's git
  dir (`mandragora-audited-tree`); the pre-commit hook consumes that
  record once and skips its own run when the tree it is about to commit
  is the same one, because the full-tree run already covered the staged
  scope. Any other commit, including a partial `git commit <paths>`,
  gets the normal hook run.

`core.hooksPath` is set declaratively by `system.activationScripts`
(see `nix/modules/audits/repo.nix`), pointing at the hooks dir inside
the audit's `/nix/store` derivation.

## Current checks

| # | Name | Rule | What it catches |
|---|------|------|-----------------|
| 01 | `no-extraconfig` | R2 | New `extraConfig = ''…''` blocks in `.nix` files. Allowlist: `allowlists/no-extraconfig.txt` (paths from repo root). |
| 02 | `doc-links`      | —  | Broken relative ``links`` links in tracked Markdown. |
| 03 | `conventional-commits` | R14 | Commit subjects not matching `<type>[(scope)][!]: <lowercase>`. |
| 04 | `hyprland-config` | R11 | Non-empty `hyprctl configerrors` when staged `.config/hypr/*.{conf,lua}` changes; skips when hyprctl absent or no reachable instance. |
| 05 | `hub-tile` | R16 | A `https://<sub>.mvr.ac` host served by caddy or declared under `compose/` with no hub tile. When live `hub.mvr.ac` lacks tiles master has, it only notes it: the next `mandragora-switch` deploys the hub. Allowlist: `allowlists/hub-tile.txt` (bare subdomains). |
| 06 | `no-projects-in-local-share` | R17 | Project markers (`.git`, `pyproject.toml`, `Cargo.toml`, `package.json`, `flake.nix`) under `.local/share/`. Allowlist: `allowlists/local-share-projects.txt` (top-level dir names). |
| 07 | `language-purity` | R2 | New inline `''…''` non-Nix heredocs (and `extraConfig = "…"`) in `.nix` files, excluding build phases, `writeShellScript*` wrappers, and prose-metadata attrs. Allowlist: `allowlists/language-purity.txt` (`path` or `path:line`). |
| 08 | `statix` | — | statix antipatterns in changed `.nix` files; skips unparseable files. Config in `statix.toml`. |
| 09 | `deadnix` | — | Dead code (unused `let` bindings / lambda args) in changed `.nix` files. |
| 10 | `shellcheck` | — | shellcheck findings (severity warning+) in changed shell scripts — `.sh` under `.local/bin/`, `.local/share/`, `nix/snippets/`, `docs/install/`, `agent-skills/`, plus extensionless executables with a bash/sh shebang; skips when shellcheck absent. Allowlist: `allowlists/shellcheck.txt` (paths from repo root). |
| 11 | `proxy-stacks` | — | Hand-edited docker-proxy compose files under `nix/hosts/mandragora-vps/compose/` that no longer match `generate-proxy-stacks.py --check` against `proxy-stacks.json`; skips when the generator, manifest, or python3 is absent. |
| 12 | `nixfmt` | — | Changed `.nix` files not formatted by `nixfmt-rfc-style`; skips when nixfmt absent. No allowlist — the whole tree is formatted, so there are no grandfather cases. |
| 13 | `sops-encrypted` | R4 | Tracked `secrets/*.{yaml,yml,json}` that is not sops ciphertext, or raw private-key material in any tracked file; skips when `secrets/` or `sops` is absent. |
| 14 | `vault-secrets` | R4 | Credential-shaped strings (provider API keys, GitHub/Slack/Tailscale tokens, telegram bot tokens, age secret keys, private-key blocks, JWTs, URL credentials) in the publicly-served Obsidian vault. Cites `file:line` without echoing the value. Path via `MANDRAGORA_VAULT`; skips when the vault is absent. Patterns live in `lib/secret-patterns.txt`, shared with `mandragora-vault`. Allowlist: `allowlists/vault-secrets.txt` (`path` or `path:line`). |
| 17 | `vault-verdict` | R22 | commit-msg only: an agent commit (`MANDRAGORA_AGENT`, `AI_AGENT`, `CLAUDECODE` or `GEMINI_CLI` set) whose message has no valid `Vault:` line — a committed, recently changed vault note, or `none (<reason>)`. Delegates to `mandragora-vault trailer-check`; skips human commits and when the tool is not installed yet. See [`vault.md`](vault.md). |
| 18 | `stacks-deployed` | — | Reads every `/home/opc/.deployed/<stack>` stamp on the VPS and fails when a stack is serving a commit master does not contain (unlanded work deployed by hand). Stacks behind master and stacks not yet enrolled are noted, not failed: the next switch deploys them, and enrollment needs a human decision. Also verifies the demo page byte for byte against master. Compares against `refs/heads/master`, never the worktree being audited, so a stale worktree is never blocked by drift it did not cause. |
| 24 | `app-scope-launch` | — | Every Hyprland `exec`/`exec-once`/`bind…exec` must start with `smart-launch` or `app-scope` (a leading `[rule]` is skipped), and every `hyprctl dispatch exec` in `.local/bin`, `nix/snippets` or `.config/ags` must go through `app-scope`. Otherwise the app runs inside the compositor's `session-N.scope`: invisible to the phone's memory view, and sharing the session's fate under oomd. One-shot commands and session daemons are listed in `allowlists/app-scope-launch.txt` (bare command name, path, or `path:line`). |
| 25 | `ncmpcpp-visualizer` | — | Whatever blanks the ncmpcpp visualizer: a second tracked file using the same mpd fifo path (a fifo gives each byte to one reader; a comment that mentions it does not count), a `visualizer_data_source` / `visualizer_output_name` pair `.config/mpd/mpd.conf` does not declare, ncmpcpp installed without `visualizerSupport = true`, or `.config/ncmpcpp` using options that only exist in `nix/pkgs/ncmpcpp/patches` while no `.nix` file applies them, or a look that no patch adds (ncmpcpp exits on an unknown option or look). Docs and `*.example` files are not counted as readers. |
| 26 | `skill-paths` | — | A repo path in backticks in an `agent-skills/**/*.md` file that no longer exists. Only paths starting at a tracked top-level directory are checked (`nix/…`, `docs/…`, `.config/…`); a trailing `:line` is ignored, and paths with placeholders are skipped. |
| 28 | `oom-classes` | — | An `OOMScoreAdjust` in a `.nix` file written as a number. The number decides who is stopped first when memory runs out, so it is picked by name from `nix/snippets/oom-classes.nix`. |

## Where a test goes

For a test that must keep a fixed problem from coming back (the `/vaccinate`
skill sends agents here). Take the first row that fits.

| What broke | Where the test goes | What it stops | Copy from |
|---|---|---|---|
| A program packaged in `nix/pkgs/` | a `tests` derivation, required by the package's `postBuild` | the switch | `nix/pkgs/mtop/default.nix` |
| A user program's config or script | a derivation named in `home.extraBuilderCommands` | the switch | `nix/modules/user/tmux.nix` |
| A system service or script | a derivation in `system.checks` | the switch | `nix/modules/audits/default.nix` |
| Something visible in the repo's files, that cannot be run in a build | an audit check (below) | the commit and the switch | `.local/share/mandragora-audit/checks/25-ncmpcpp-visualizer.sh` |
| A page or stack that is already live | an audit check that reads the live host | the next commit and switch, not the bad deploy itself | `.local/share/mandragora-audit/checks/18-stacks-deployed.sh` |
| Something that only shows on a whole machine (memory running out, boot) | a NixOS test in `nix/tests/`, listed under `checks` in `flake.nix` | nothing by itself: run `nix build .#checks.x86_64-linux.<name>` after touching what it covers | `nix/tests/memory-guard.nix` |
| Only the running machine (disk, memory, a unit, a sensor) | `.local/bin/health-check.sh`, with a case in `nix/snippets/test_health_check.py` | nothing: it warns, every 30 minutes and in a daily digest | the disk check in the same script |

Modules under `nix/modules/user/` can also build on the Mac and WSL. A test
that needs Linux must be limited with `pkgs.stdenv.hostPlatform.isLinux`, or it
stops the Mac's switch.

## Adding a check

1. Drop a script at `.local/share/mandragora-audit/checks/NN-name.sh`.
2. It receives `$AUDIT_HOME` and `$AUDIT_NAME` from the dispatcher.
   Source `lib/common.sh` for `audit_fail`, `audit_pass`,
   `audit_load_allowlist`, `audit_changed_files`.
3. Exit 0 = pass, 1 = fail. Print one `FAIL ...` line per violation
   with `file:line` citation.
4. If pre-existing violations exist, list them in
   `allowlists/<name>.txt` (one exact whole-line entry per line —
   a path, `path:line`, or bare name as the check matches; `#` for
   comments) and have the check load it via `audit_load_allowlist`.
5. Run `mandragora-switch` — the activation re-builds the audit tree
   and the new check participates immediately.

## Anti-patterns

- Magic in-code disable comments (`# audit-skip`) — violates R3.
  Use exact-match entries in `allowlists/`.
- Reading `secrets/` for validation — never. Use `sops` metadata
  if a secret-presence check is needed.
- Python or other interpreters in the loop — shell + standard CLI
  tools only; the sole compiled deps are the linters `statix`,
  `deadnix`, and `shellcheck` (and `hyprctl` on desktop hosts).
- LLM-based checks. The whole point is to stop trusting agent
  self-reports; layering an LLM under that defeats it.
