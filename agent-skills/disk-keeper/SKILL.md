---
name: disk-keeper
description: Use when the disk is filling up, when the operator asks what is using space or what can be shaved off, when a disk-keeper notification names something (over its expected size, growing fast, unexplained, unused for 90+ days), or before an agent downloads or creates anything over about 5 GB (models, VM images, datasets, game installs). Loads the disk ledger — what each big thing is, why it is kept, how big it should be — and the rules for proposing removals.
---

# disk-keeper — why every big thing on disk exists

The desktop has one 2 TB disk shared by the system, games, projects, models
and caches. It filled to 90% once (2026-12-06) without anyone noticing what
grew. `disk-keeper` keeps a **ledger** of everything over about 5 GB: what it
is, why it is kept, how big it is expected to be, and how to tell when it was
last used. A timer measures the ledger and notifies the operator when:

- an entry is over its expected size (again only after 10% more growth);
- an entry grew 20 GB or more between two scans;
- a folder of 5 GB or more is not explained by any ledger entry;
- weekly (Sunday): entries untouched for 90+ days, with sizes.

It never deletes anything.

## Commands

```
disk-keeper report [--fresh]     # the table: size, expected, flags (OVER, WHY?, UNUSED), what, why
disk-keeper scan                 # measure now and notify (the hourly timer does this when needed)
disk-keeper unused --quiet       # what has gone untouched for 90+ days, without notifying
disk-keeper set PATH --what "…" --why "…" --expected-gb N [--used steam:APPID]
disk-keeper forget PATH          # the thing is gone or no longer worth tracking
```

`--used steam:APPID` reads Steam's own last-played date; otherwise "last used"
is the newest file access or change in the folder, which is a day-granular
approximation.

## The ledger is private

The ledger lives in `~/.local/share/disk-keeper/ledger.json`, the state and
the last report in `~/.local/state/disk-keeper/`. Paths and purposes name
private projects. Never copy ledger entries into this repo, the vault, a
commit message, or anything published. Describe the mechanism, never the
contents.

## When the operator asks "what can we shave off?"

1. `disk-keeper report --fresh` and `disk-keeper unused --quiet`.
2. Propose candidates biggest first, each with its size, what it is, when it
   was last used, and what it costs to get back (re-download time, lost data,
   lost saves). Separate "comes back by itself" (caches, games, model
   downloads, old system versions) from "gone for good" (backups, archives,
   project data).
3. Before calling a backup or archive removable, check whether anything still
   reads it (services, scripts, the project's own docs) and say what it is the
   last copy of.
4. Delete only what the operator ticked, one path at a time, and `disk-keeper
   forget` it afterwards. Close the owning program first (Steam for games).

## When you create or download something big

Before writing anything that will exceed about 5 GB, record it:

```
disk-keeper set ~/path --what "what it is" --why "who needs it, for what" --expected-gb N
```

An unexplained big folder pages the operator, so recording it first is the
difference between silence and a "what is this?" notification.

## When a notification fires

- **Over expected / grew fast**: find out what is writing (newest files,
  running services, other agents' sessions), then either raise
  `--expected-gb` with the reason or report the runaway to the operator.
- **Not explained**: work out what it is, then `disk-keeper set` it with the
  operator's answer for anything you cannot tell.
- **Unused 90+ days**: a list for the operator, not a deletion order.
