---
name: vaccinate
description: "Use when the user types /vaccinate, or asks for a test or check so that something never happens again (\"add a test so it doesn't happen again\", \"this keeps coming back\"). Turns a problem that was just fixed, or one named in the argument, into a test that runs by itself, is proven to fail on the old problem, and stops it before it reaches the user. Works for system config, code, web pages, PDFs and other files: anything a test can catch. Not for adding general test coverage, and not something to start unasked after every fix."
argument-hint: "[the problem; default: the one just fixed in this session]"
---

# /vaccinate: make sure it never comes back

A vaccine is a test that meets three conditions:

1. **It has seen the disease.** It was run against the broken version and
   failed there.
2. **It runs by itself**, at a point the problem has to pass through before
   it reaches the operator.
3. **It leaves healthy work alone.** No false alarms, no side effects.

A test that misses one of these is not finished.

**Target:** the argument if given (a description, a commit, an incident
note); otherwise the problem this session just fixed. If there are several
candidates and the words don't settle it, take the latest one and say so.

## Procedure

### 1. Diagnose

- Write the problem as the operator met it: "a beep when I switch tmux
  windows", not "wrong `activity-action`".
- Know the cause, by reproducing it. If it is still broken, fix it first. A
  test written on a guessed cause guards the wrong door.
- Look for earlier cases: `vault-search`, `git log -S`, memory. An earlier
  case with a *different* cause means the test must catch the symptom, not
  just today's cause.

### 2. Choose what to test

Test **what the operator noticed**, on the path they use, so that any cause
trips it. Only when that can't run unattended, test the **cause** (two
programs reading one pipe), and cover the other known causes too.

Never test for **the fix**. Searching the config for the line you just added
passes while a different line brings the problem back.

### 3. Choose where it runs

Take the first row that fits. Use what the project already has before adding
anything.

| The problem shows up in | The test goes in | It stops |
|---|---|---|
| mandragora, and can be run without a screen | a build input of the module that owns it (`nix/modules/user/tmux.nix`, `bewareTested` in `nix/modules/user/skills.nix`) | the switch |
| mandragora, and is visible in the repo's files | an audit check, `docs/audits.md` → "Adding a check" | the commit and the switch |
| the running machine only (memory, disk, a device) | a health check in `nix/modules/audits/` | nothing; it warns early |
| a project with tests | that test suite, if CI or a hook runs it | the push or the merge |
| a deployed page or service | the deploy script, against the live address, after deploying | the deploy, or it rolls back |
| a PDF, document, image or export | the command that produces the file: write to a temporary name, check, and only then move it into place | the bad file |
| how an agent behaves | a hook, if a program can detect it | the action |

If nothing would run it automatically, build that link first or say it is
missing. A script someone has to remember is not a vaccine.

**Files such as PDFs.** Check the finished file, not the code that made it.
Pick the checks the problem calls for:

- page count and page size (`pdfinfo`), text still there and selectable
  (`pdftotext`), fonts embedded (`pdffonts`), file structure intact
  (`qpdf --check`)
- **nothing else changed:** render before and after (`pdftoppm`) and compare
  the images; every difference must fall inside the area that was meant to
  change
- keep one input that used to break as the test file. If it is private, make
  a fake one that breaks the same way; never commit the real one.

Tools: `nix shell nixpkgs#poppler-utils nixpkgs#qpdf`. Declare them where the
test runs.

### 4. Prove it

Do this in a worktree or a copy, never on the live system, and run it through
the real gate (the build, the audit, the CI command), not only by hand.

1. **Sick:** put the old problem back. It must fail, and for the right
   reason: read the message, since a setup error also counts as "failed".
   Repeat for each cause you claim to cover.
2. **Healthy:** restore the fix. It must pass.
3. **Not deaf:** when passing means "nothing was seen", the test must also
   cause the thing on purpose and see it. Zero beeps means nothing until a
   deliberate beep is heard.
4. **Steady:** if it involves time, processes or a network, run about ten
   copies at once. One failure means it is not ready.

### 5. Check for side effects

- It uses its own server, home folder, ports and temporary files, and leaves
  nothing running. It never touches live data.
- It works on every machine whose gate runs it, or is limited to the ones
  where it does. A Linux-only test in shared config stops the Mac's switch.
- It takes seconds. If it can't, put it somewhere that runs less often.
- Its failure message says what broke in plain words and where to look.

### 6. Land it

Commit, switch or push by the repo's own rules, then confirm the gate now
includes the test. Add to the incident's vault note (or the commit message,
outside mandragora) what is guarded and what is not.

## When a test can't prevent it

Say so in one line and do the closest thing that works:

- **Someone else's software or service:** pin the version, or check for the
  problem when it updates.
- **Hardware, or something that only shows over days:** a warning, not a gate.
- **It takes judgment** (taste, wording): a line in `ANTICLAUDE.md` or the
  project's docs. That is a reminder; don't call it a vaccine.
- **The cause can be removed altogether:** remove it. Nothing left to test
  beats a test.

## Report

At most five lines, in the operator's words:

- what can't come back, and what stops it (the switch, the push, the file)
- the proof: failed with the old problem, passed with the fix
- what it does **not** catch
- anything not landed or not run

## Two that worked (2026-12-29)

- **tmux beeped on every window switch.** The test starts a private tmux with
  the real config, switches windows and counts beeps, then turns the beep on
  deliberately and must hear it. It is a build input, so a config that beeps
  can't be switched to. Source: `.config/tmux/test_window_switch_is_silent.py`.
- **The ncmpcpp visualizer went blank**, and not for the first time. A second
  program was reading its audio pipe. An audit check fails on a second reader,
  a mismatched pipe name, or a build without the visualizer; each was planted
  and caught. Source: `.local/share/mandragora-audit/checks/25-ncmpcpp-visualizer.sh`.

One that hurt (2026-12-28): `beware`'s test read `/proc`, which macOS doesn't
have, so every case failed on the Mac and stopped its switch.
