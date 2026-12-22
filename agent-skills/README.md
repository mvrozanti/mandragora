# Agent Skills

Specialized procedures defined in `agent-skills/`, exposed to agents via
`activate_skill` or similar.

- **nrp** — Split & commit a large diff by topic (one concern per commit). Use before `mandragora-switch` when changes are non-atomic.
- **gpu-lock** — Coordinate GPU/VRAM usage across agents.
- **hotkeys** — Audit and update system-wide keybindings.
- **handoff / pickup** — Pass task context between agents.
- **confused** — Resolve an ambiguous request via multiple-choice questions: stems are objectives, options are consequences. Also pulled when a rebuild+switch aborts on a judgement call.
- **devil** — For one reply, the technical devil's advocate: hard, specific critique where every charge carries a better way that keeps behaviour absolutely identical. Critique only; triggered via `/devil [target]`.
- **convince** — Explicit-only (`/convince [claim] [for audience]`): the shortest self-contained argument that justifies a claim — short complete sentences, plain words, every one literally true, built on the one reason that carries it. Argues the true version when the claim is overstated.
- **minify** — When a small change keeps turning into a sprawling plan: find where one idea lives in several disagreeing places, give it one home with a check that keeps it there, then make the change. Behaviour stays identical.
- **approach-review** — Pause and critically evaluate the current approach before continuing: when a task is consequential or ambiguous, keeps failing, or new information may invalidate the plan.
- **chat** — Toggle chat mode (`/chat on|off`): replies become two people talking, not a report. Commits, code and docs are unaffected.
- **elicit-ui** — For decisions made by looking (UI, layout, visual identity): ship several working directions as one published interactive artifact on real data, then build the chosen one. Triggered via `/elicit-ui`.
- **elicit** — Before consequential work, find out what the user wants with behavior → consequence checks (multi-select): each check is an observable outcome plus its cost; ticks become the contract and the acceptance tests, unticked is out of scope. Questions only, never an artifact (that is elicit-ui). Triggered via `/elicit`.
- **hunt** — The standing hunt for rare cellular automaton rules: what it found, play the newest find in Golly, start, pause, or explain a rule. Triggered via `/hunt`.
- **sanity** — Explicit-only (`/sanity [target]`): a reality check on this session's work, done and planned — correctness, overcomplexity, XY problems, an easier restatement of the problem, what would pleasantly surprise the user. One verdict, acted on in the same turn.
- **hallucinate** — Explicit-only (`/hallucinate`): divergent ideation and meta-analysis of the goal itself; generates, filters and ranks ideas, and keeps an append-only ledger so no idea repeats.
- **disk-keeper** — What each big thing on disk is for and how big it should be: the private ledger, the `disk-keeper` report, and the rules for proposing removals and recording big downloads. Use when the disk fills, a disk notification fires, or before creating anything over ~5 GB.
- **nb-vault-sync** — Refresh Open Notebook (nb.mvr.ac) from the knowledge vault with the `nb-vault-sync` CLI. Manual trigger only.
