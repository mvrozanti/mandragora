---
name: vaccinate
description: "Use when the user types /vaccinate, or asks for a test or check so that something never happens again (\"add a test so it doesn't happen again\", \"this keeps coming back\"). Turns a problem that was just fixed, or one named in the argument, into a test that runs by itself, is proven to fail on the old problem, and stops it before it reaches the user. Works for system config, code, web pages, PDFs and other files: anything a test can catch. Not for adding general test coverage, and not something to start unasked after every fix."
argument-hint: "[the problem; default: the one just fixed in this session]"
---

# /vaccinate: make sure it never comes back

A vaccine is a test that is **automatic**, **proven** and **harmless** (steps
3, 4 and 5). A test that misses one of these is not finished.

**Target:** the argument if given (a description, a commit, an incident
note); otherwise the problem this session just fixed. If there are several
candidates and the words don't settle it, take the latest one and say so.

## 1. Know the problem

- Write it as the operator met it: "a beep when I switch tmux windows", not
  "wrong `activity-action`".
- Know the cause, by reproducing it. If it is still broken, fix it first. A
  test written on a guessed cause guards the wrong door.
- Look for earlier cases: `vault-search`, `git log -S`, memory. An earlier
  case with a *different* cause means the test must catch the symptom, not
  just today's cause.

## 2. Choose what to test

Test **what the operator noticed**, on the path they use, so that any cause
trips it. Only when that can't run unattended, test the **cause**, and cover
the other known causes too.

Never test for **the fix**. Searching the config for the line you just added
passes while a different line brings the problem back.

If the problem is in a finished file (a PDF, a document, an image, an
export), read [files.md](files.md) first.

## 3. Automatic: choose where it runs

It must run by itself, at a point the problem has to pass through before it
reaches the operator. Use what the project already has before adding
anything.

| The problem shows up in | The test goes in | It stops |
|---|---|---|
| mandragora | the first row that fits in its `docs/audits.md`, "Where a test goes" | see there |
| a project with tests | that test suite, if CI or a hook runs it | the push or the merge |
| a deployed page or service | the deploy script: on the build before it goes out, or on the live address right after | the deploy, or it reports it at once |
| a finished file | the command that produces it | the bad file |
| how an agent behaves | a hook, if a program can detect it | the action |

If nothing would run it, build that link first or say it is missing. A script
someone has to remember is not a vaccine.

## 4. Proven: watch it fail

Work in a worktree or a copy, never on the live system, and go through the
real gate (the build, the audit, the CI command), not only by hand.

1. **Sick:** put the old problem back. It must fail, and for the right
   reason: read the message, since a setup error also counts as "failed".
   Repeat for each cause you claim to cover.
2. **Healthy:** restore the fix. It must pass.
3. **Not deaf:** when passing means "nothing was seen", the test must also
   cause the thing on purpose and see it. Zero beeps means nothing until a
   deliberate beep is heard.
4. **Steady:** if it involves time, processes or a network, run about ten
   copies at once. One failure means it is not ready.

## 5. Harmless: leave healthy work alone

- No false alarms. Feed it something innocent that looks like the problem,
  such as a comment that mentions it; it must pass.
- It uses its own server, home folder, ports and temporary files, and leaves
  nothing running. It never touches live data.
- It works on every machine whose gate runs it, or is limited to the ones
  where it does.
- It takes seconds. If it can't, put it somewhere that runs less often.
- Its failure message says what broke in plain words and where to look.

## 6. Land it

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

## The one to copy

**tmux beeped on every window switch.** The test starts a private tmux with
the real config, switches windows and counts beeps, then turns the beep on
deliberately and must hear it. It is a build input, so a config that beeps
can't be switched to. It tests the beep, not the setting, so any cause trips
it: `.config/tmux/test_window_switch_is_silent.py`.

Two that went wrong:

- **The ncmpcpp visualizer check** looks for a second program on the same
  audio pipe by searching the repo's files. That is step 2's fallback: it
  can't see programs outside the repo or a blank screen with a new cause. Its
  first version also took a comment for a program.
- **`beware`'s test** read `/proc`, which macOS doesn't have, so every case
  failed on the Mac and stopped its switch.
