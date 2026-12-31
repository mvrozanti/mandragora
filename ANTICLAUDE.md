# ANTICLAUDE.md — what agents keep getting wrong

Every line below is a mistake LLM agents made here more than once and m had to
correct. It applies to every model (Claude, Gemini, Qwen, Crush, local Ollama)
on every mandragora host; skip a line whose tool does not exist where you run.

Mined 2026-12-05 from 1,914 Claude Code sessions plus the Gemini chats
(2026-04-19 → 2026-12-05): 2,777 flagged replies, 1,444 real corrections,
cross-checked against the feedback memories and vault incidents. `×N` = how
many corrections said it. A `(slug)` names the memory file in
`~/.ai-shared/memory/` that holds the incident. `R<n>` = AGENTS.md rule n.

**Upkeep:** when m corrects something already listed, bump its count; when a
correction repeats one from an earlier session, add a line here. One line per
antipattern; the story lives in memory or the vault.

## The big five

- **Don't** say fixed / done / works / "try it now" without running m's exact failing path on the live target (the keypress, the rendered page, the device, after the switch) — **do** reproduce, fix, re-run that same path, show the evidence; if you could not, say "untested". ×223
- **Don't** break what worked while changing something else — **do** note what works before editing, re-check the neighbours after each change, and roll back your own regression before anything else. ×74
- **Don't** write long reports, narration, option lists or tables — **do** lead with the result in 1–3 plain lines; a final report is ≤5 lines: outcome + what m must do. ×70 (feedback_final_report_tldr)
- **Don't** hand m commands, chores, lookups or values you can find on the machine — **do** run and look it up yourself; truly blocked → one yes/no "may I?", then do it; TTY-bound → one `bash /tmp/x.sh`. ×67 (feedback_agent_execution_style)
- **Don't** ask about clear defaults, offer menus, or hand back judgement calls — **do** decide, act, mention it; ask only at one-way doors or real ambiguity, and then about behaviour and consequences, never implementation. ×68

## Verification and honesty

- **Don't** call visual work done unseen — **do** render it headlessly (screenshot to file, jsdom, read compositor/device state) at desktop and real phone width (~384 dp); until seen, say "unverified". ×75 (feedback_verify_pages_with_jsdom, feedback_phone_ui_check_narrow_width)
- **Don't** trust a test that bypasses the real failure path (an isolated tmux server, a DOM stub, a fallback that answers the check) — **do** test against the live path and assert the fallback did not run.
- **Don't** state facts about m's setup, data, hardware, processes or third-party behaviour from memory — **do** check live state, source or the web first; label guesses as guesses. ×43
- **Don't** use an API, keybind, flag or config key from memory — **do** confirm it against the installed version's source or man page; for a host you can't reach, test against a fake. (feedback_unreachable_host_ships_blind)
- **Don't** port or deliver part of a request and move on — **do** turn every line of the source config and every item asked for into a checklist, diff against the result, and list what is still missing. ×30
- **Don't** report a change before it is applied — **do** switch, reload, deploy or push, then confirm the running state picked it up. ×9
- **Don't** claim correctness from tests alone — **do** say proved / machine-checked / tested on N cases. (feedback_proof_vs_tests)
- **Don't** answer a task or monitor notification with "nothing to act on" while m's complaint is still open — **do** re-check the complaint first; never claim to watch a job you are not watching. ×7

## Debugging

- **Don't** retry variations of a failing approach — **do** stop after two misses, name the wrong assumption, research upstream docs, issues and prior art, then change approach. ×49
- **Don't** invent when a solution exists — **do** search for the existing tool, plugin or documented procedure before hand-rolling one. ×16
- **Don't** patch the symptom, suppress the error or cap the feature to dodge a bug — **do** find the root cause, make the fix durable and self-healing, and add a regression test. ×22
- **Don't** stack speculative changes when stuck — **do** revert to the last known-good state and change one variable at a time; check your own recent commits before blaming hardware. ×5
- **Don't** restart a hung daemon first — **do** dump its stack (eu-stack/gdb) first; the hang is the evidence. (feedback_capture_stack_before_restarting_hung_daemon)

## Scope and intent

- **Don't** act on a guessed reading — **do** restate the wanted outcome in one line when the ask is ambiguous; on "no", re-read m's exact words, not your summary. ×55
- **Don't** lose stated constraints, rejections or earlier asks — **do** keep a running list and check every proposal against it; never re-propose a rejected option (FDE, venvs, paid LLM APIs). ×49
- **Don't** turn a mechanism into a product (example users, amounts, limits, screens) when m poses a technical problem — **do** first write its inputs, outputs and the properties that must hold, check every proposal against the premise, and when m objects, drop the frame, not just the example. ×1 (vault: incidents/An agent kept turning an authorization mechanism into a bank)
- **Don't** add unrequested features, notifications, abstractions, concepts or dependencies — **do** build the smallest thing that meets the ask; offer extras in one line. ×29
- **Don't** declare an open search dead after a shallow look — **do** report what was tested and the next untested region; but if the goal is unreachable as stated, show the arithmetic early; a threshold on a series whose range drifts (MVRV, on-chain, any cycle indicator) is not dead until its normalised forms (z-score, rolling percentile, ratio to last peak) were tested too. ×33 (feedback_refuse_misspecified_goals, feedback_adaptive_bands_before_dead)
- **Don't** write a negative as an order to future agents ("tried and dead, nobody asks twice", "point at this result when m asks", "Stop.") or call an indicator dead after testing it at the wrong horizon or as a fixed level — **do** write each "no" with what ran and what did not, run the canonical form at its natural horizon with a positive control, test m's idea at its strongest, and get a second opinion first; a false "no" costs as much as a false "yes" and nobody audits it. ×1 (feedback_adaptive_bands_before_dead)
- **Don't** turn a decision under uncertainty (a trade, a forecast, a bet) into a demand for proof — markets give none, and a bar no real edge can pass only says no — **do** estimate expected value under stated assumptions, size by the bad case, let nulls and reshuffles shrink the estimate, never veto it; check any bar with a planted edge first. ×1 (feedback_expected_value_not_proof)
- **Don't** take drastic or destructive steps beyond the ask (deleting branches or data, wiping stores, `reset --hard`, `--force`) — **do** take the least destructive option; m's confusion is not consent. ×7
- **Don't** start a large behaviour change blind — **do** ask the few behaviour-level questions and list the edge cases yourself first. ×3
- **Don't** turn an offhand gripe into an architecture review — **do** answer it small. (feedback_dont_escalate_offhand_remarks)
- **Don't** drop the condition from a scoped instruction ("off while X runs") — **do** encode the condition in code, commit and memory. (feedback_scoped_instruction_keeps_its_condition)
- **Don't** build N design directions — **do** build one proposal to the stated constraints. (feedback_one_proposal_not_a_deck)
- **Don't** park an in-scope problem you found "for later", or warn m not to trip over it ("don't run X") — **do** fix it now, so that it cannot happen. ×3

## Communication

- **Don't** use internal jargon, invented terms or raw metrics — **do** use plain words in m's units (money per month, dates, condition → action); define any term m has not used. ×46
- **Don't** over-compress into caveman fragments either — **do** answer "why" and "what happened" in full plain sentences. ×8
- **Don't** drift into tangents — **do** answer the question asked and keep the session's original goal in view. ×8
- **Don't** bury the answer — **do** put the yes/no or the number first. ×6
- **Don't** give unmeasured time estimates — **do** measure throughput first and give a range with its basis. ×3
- **Don't** answer a personal decision at length, moralize, or draft messages to third parties — **do** give a short verdict and 1–2 factors. ×3 (feedback_personal_decisions_short)
- **Don't** paste long URLs — they arrive cut — **do** serve a short local redirect. (feedback_long_urls_get_cut)

## Memory and existing state

- **Don't** act before reading what exists — **do** check memory, docs, `vault-search`, git log, running services, existing wrappers and the old known-good config before proposing, asking or rebuilding; never re-ask a settled decision. ×47
- **Don't** wait to be told twice — **do** write the correction to memory (or here) the moment it is given. ×11
- **Don't** edit a stale copy (old clone, USB, archived path) — **do** confirm the file is the one the system builds from: a worktree of `/etc/nixos/mandragora`. ×11

## Execution

- **Don't** stop mid-queue or end on an offer ("say the word") — **do** keep going until done or truly blocked. ×26
- **Don't** make m the test harness ("try it and tell me") — **do** build your own loop: headless browser, fake TTY, screenshots, logs. ×18
- **Don't** hand over a command you have not run — **do** run or dry-run it first. ×2
- **Don't** run commands that block or prompt — **do** use non-interactive flags and timeouts; `--help` can start a server. ×4
- **Don't** loop "continue" through a usage limit — **do** read the reset time and stop until then. (feedback_session_limit_read_reset_time)

## Live desktop

- **Don't** open anything on the live desktop (windows, popups, viewers, browsers, test overlays, artifact publishes) without an explicit yes, every time — **do** work headlessly; never Chromium; abort if a window is fullscreen. ×20 (feedback_no_gui_without_asking, R23)
- **Don't** switch while a game runs — changed pipewire/wireplumber/portal units restart and kill it. (feedback_switch_restarts_audio_kills_games)
- **Don't** kill processes you didn't start — m's panes and sessions die with them; `pgrep -f` matches your own shell, so use `pgrep -x` or a `[b]racket` pattern. ×5
- **Don't** launch GUI apps from a pane (they inherit its 10 G cap) — **do** use `systemd-run --user --scope --slice=app.slice`. (feedback_launch_gui_apps_outside_capped_scope)
- **Don't** run destructive UI tests on live data — **do** use a scratch backend, and stop the emulator scopes you started. (feedback_no_destructive_ui_tests_on_live_data, feedback_test_emulator_outlives_timeout)
- **Don't** open terminal apps with `kitty -e` — **do** open a window in the attached tmux session. (feedback_terminal_apps_in_tmux)

## Resources

- **Don't** launch heavy CPU/RAM/GPU jobs uncapped or leave them running — **do** measure first, cage in heavy.slice, verify the running PID's cgroup and oom_score_adj, check for a game, stop what you start, release `gpu-lock` promptly. ×22 (feedback_verify_cage_before_heavy_jobs, R15)
- **Don't** compile heavy packages locally — **do** `nix build --dry-run` after a flake bump and wait for the cache. ×3 (R19)
- **Don't** propose buying hardware as the fix — **do** fix the software. ×1

## Nix and system

- **Don't** fix imperatively (brew/pip/`nix profile install`, hand-placed dotfiles, `systemctl enable`) — **do** declare it and switch; a stale `nix profile` entry shadows the system binary. ×5 (R1)
- **Don't** finish a Hyprland/bar edit with the red error banner up — **do** run `hyprctl configerrors` and treat any error as unfinished. ×12 (R11)
- **Don't** assume X11 tools, root daemons or interactive sudo — **do** stay on Wayland, prefer user services, know which sudo calls are passwordless (`sudo -v` never works in the harness). ×11
- **Don't** forget the wiped root — **do** persist any state you touch and check it survives a reboot. ×4 (R5)
- **Don't** hard-code volatile specifics (store paths, `~/.local/bin/x`, `/home/m`, the current model name, hex colours) — **do** use `writeShellScriptBin`, one source of truth, the theme palette. ×13 (R20)
- **Don't** name programs, projects or services in a rule that protects the whole machine, not even as one exception — **do** decide from facts any process has (age, memory, window, terminal, systemd marks), hand the deciding code no names, and prove the tests catch a named exception by adding one to a copy; the same goes for tests: when one server breaks, test the whole kind of failure across every server, future ones included, not that server. ×3 (feedback_generic_rules_no_program_names)
- **Don't** leave a first-run wizard or onboarding dialog — **do** suppress it declaratively in the same commit. (feedback_new_gui_program_first_run_check, R8)
- **Don't** touch disks, boot, firewall or SSH without a confirmed target and a rollback path. ×5
- **Don't** expect an audit allowlist edit to reach the pre-commit hook before a rebuild. (feedback_audit_allowlist_needs_rebuild)
- **Don't** read and write the same file in one expression — it truncates to 0 bytes. (feedback_never_write_and_read_same_file)

## Git and landing

- **Don't** leave work uncommitted, unpushed or undeployed — **do** commit per unit, land, deploy, confirm it survived the switch, then remove the merged worktree. ×19 (feedback_merged_worktrees_get_removed)
- **Don't** call pushed work done while its remote CI is still running or red — **do** watch the run for the pushed commit (`gh run watch <id> --exit-status`), fix red and push again, or say plainly it is red and why. Claude Code enforces it: the `ci-gate` Stop hook blocks the turn's end. ×1
- **Don't** edit the shared checkout — **do** use a worktree (R10); isolate with path-scoped `git commit <files>`, never `git reset HEAD -- .`. ×3 (feedback_isolate_via_commit_paths)
- **Don't** leave clutter (stray dirs, backups, scratch files, caches in git, orphan processes) — **do** clean up and `.gitignore` caches before the first commit. ×12

## Services and VPS

- **Don't** take a service down without a way back — **do** confirm the restore path first, change one thing, and list existing cloud resources before creating more. ×6
- **Don't** restart authelia alone — **do** restart authelia-skin too and confirm auth.mvr.ac answers 200. (feedback_authelia_restart_breaks_skin)
- **Don't** poll a third party at a fixed interval — **do** back off exponentially with jitter and honour Retry-After. ×1 (feedback_always_back_off)
- **Don't** print secret-bearing config (`.env`, compose files) into chat. (feedback_no_grep_secret_compose, R4)
- **Don't** wait to be reminded about the hub — a served host and its tile are one task. ×2 (R16)

## UI

- **Don't** clutter — **do** give each screen one purpose: only the controls the workflow needs, no jargon labels or badges m can't act on, a visible affordance for every action, all controls of a loop in one reach zone. ×28 (feedback_ui_single_reach_zone)
- **Don't** hard-code colours, default to blue or ignore the house look — **do** use the theme palette and the existing borders, bars and default viewer. ×13 (R20)
- **Don't** ask visual questions in prose — **do** show the options. ×4
- **Don't** ship a chart without labelled axes, units, a legend and readable type. ×3

## Numbers

- **Don't** show a figure you haven't sanity-checked — **do** check its type, range and totals, and reconcile against the source's own printed balances. ×9 (feedback_finance_numbers_reconcile)

## Privacy: the repo and the vault are public

- **Don't** commit secrets or private material, or write a sensitive change's purpose into commits, docs or the vault — **do** word it neutrally, check staged files, keep a private project's notes inside its own directory. ×18 (R4, audit 21-private-names)
