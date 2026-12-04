# Per-Agent Policy Variances

Explicit policy differences between agents (kept so a human can audit them):

- **Gemini CLI** — must run `mandragora-switch` after every file
  modification; autonomous commit explicitly authorized for that purpose.
  See `GEMINI.md`.
- **Claude Code** — must run `mandragora-switch` itself after edits; never
  asks the user to rebuild. Autonomous-commit authorization is scoped to the
  rebuild path; unrelated `git commit`/`push` still needs explicit
  instruction. Leans into the "Decision discipline" paragraph: when in doubt
  between asking and acting on a reversible, in-scope choice, act and report
  it. Has a memory system at `~/.claude/projects/-home-m/memory/`. See
  `CLAUDE.md`.
- **Other agents** use `~/.ai-shared/handoffs/` for explicit baton-passes
  (`/handoff` write, `/pickup` read). See `~/.ai-shared/rules/handoff.md`.
