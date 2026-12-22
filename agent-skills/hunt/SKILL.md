---
name: hunt
description: Use when the user types /hunt or asks for new cellular automaton rules, what the hunt found, to start, pause or schedule the rule hunt, or why a rule scored as it did. Reports the standing hunt behind http://localhost:6694, plays the newest unseen find in Golly, and explains it. Arguments - now [cores], pause, schedule, why RULE.
---

# /hunt — the standing hunt for cool cellular automaton rules

A background service searches two-colour 2D rules on the desktop's spare cores and keeps only
the rare ones. This skill reads it and drives it with the `hunt` command. The definition of
"cool", the engine and the portal live in `~/Projects/ca-hunt`; read its `README.md` before
answering questions about the definition or changing anything.

## `/hunt`

1. Run `hunt status`.
2. Lines starting with `NEW` are finds the user has not seen, newest first. If there are any,
   run `hunt open <id>` for the newest: typing /hunt is the user's yes to that one window. If it
   says a fullscreen window is up, leave it and say so.
3. Reply in at most four lines: the rule, what to watch for (from the `NEW` line, in plain
   words), how rare it is, and how many others are waiting at http://localhost:6694.
4. No `NEW` line: say nothing new turned up and how many rules have been tried. Open nothing,
   and never offer a runner-up: the user asked to see nothing unless it is great.
5. If status says the definition is wrong, say that first. It means the user's gems do not
   outscore what they called boring, and the fix is in `src/judge.rs`, not in more searching.

## Arguments

| Typed | Run |
|---|---|
| `/hunt now` or `/hunt now 16` | `hunt now [cores]` — runs until paused or put back on schedule |
| `/hunt pause` | `hunt pause` — also holds back scheduled hours |
| `/hunt schedule` | `hunt schedule` — back to the painted hours; edit them at http://localhost:6694 |
| `/hunt why <rule>` | `hunt why <rule>`, then say it in plain words; any B/S rule works |

## Rules

- Never lower the bar to have something to show. "Nothing yet" is a normal answer.
- Verdicts test the score. Never fit the score to them.
- A find is absent from Catagolue's list. Say "not on Catagolue", never "nobody has seen it".
- The hunt waits while a game runs. Do not work around that.
