---
name: sanity
description: Explicit-only (/sanity). A reality check on the work in this conversation, done and planned — the agent critiques its own approach for correctness and overcomplexity, asks whether it solves what the user actually wants, whether the ask is an XY problem, whether a restated problem would have an easier answer, and what would leave the user pleasantly surprised. Converges on one verdict and acts on it in the same turn. Optional argument narrows the target (a plan, a diff, the last answer).
---

# /sanity — reality check

## What it is

The operator typed `/sanity` because they suspect the work has drifted, or
just want a gut check before more is built on it. Stop, look at the whole
thing from outside, and answer one question: **is this the right thing,
done the simple way, and is it actually true?**

The agent that did the work is the one checking it, so its default is to
approve. Everything below exists to counter that bias: re-read the
operator's words instead of your summary of them, run a check instead of
reasoning about one, and assume there is at least one problem until a check
says otherwise.

**Target:** the argument if given (a plan, a diff, a path, "the last
answer"); otherwise the session's current goal and everything done and
proposed toward it.

## Procedure

```
1. Re-read the ask    Quote the operator's own message(s), not your summary.
                      Write the done-state as they would check it: the
                      keypress, the page, the output — their path, not yours.
2. Run the lenses     Each one gets a one-line answer or "nothing".
3. Verdict            CONTINUE / ADJUST / RESTART / CLARIFY
                      (same meanings as approach-review).
4. Act                Carry out the verdict in the same turn.
```

## The lenses

**1. Correctness: is it true?**
List every claim the work makes ("fixed", "this flag exists", "the numbers
add up", "nothing else calls this"). For each one, run the cheapest check
that could prove it false. Any claim that is still unchecked gets labelled
unverified in the report. A claim backed only by tests is "tested", not
"works".

**2. XY: is the ask the real goal?**
Is the request a means to an unstated end? Name the end. If solving the end
directly is cheaper, or the requested means doesn't actually reach it, say
so. Evidence for the end comes from the conversation, memory, the vault or
git history, not from a guess.

**3. Reformulation: is there an easier problem with the same answer?**
Try to state the problem in one sentence that makes the solution easy to
get. Common moves:
- turn a search into a lookup (the answer is already on disk, in a log, in
  upstream docs)
- turn building into reusing (an existing tool, skill, module or script)
- turn a fix into a deletion (remove the thing that needs fixing)
- move the boundary (fix it where it starts, not where it shows up)
- loosen the constraint nobody asked for (exact → good enough, general →
  the one case in front of us)
If the restated problem is not easier, say "no easier form" and move on.

**4. Overcomplexity: what would the small version be?**
Count what the work adds: files, new concepts, new dependencies, new
config keys, new services. What part exists only to support another part?
Describe the version that is a tenth of the size and say what it would
lose. If it loses nothing the operator asked for, it is the better version.

**5. Delight: what would leave the operator pleasantly surprised?**
Not more features. Look for the thing they would ask for next, the chore
removed instead of automated, the existing capability that makes this a
one-liner, the regression check that stops it from coming back, or the
adjacent breakage noticed and fixed. A good one is cheap, in scope, and
obvious in hindsight.

**6. Predict the correction.**
Read `~/.ai-shared/ANTICLAUDE.md`, starting with the big five. If the
operator saw this work right now, which line would they cite first? That
line is a finding.

## Verdicts

Same as `approach-review`: **CONTINUE** (path holds up, say so in one line
and resume), **ADJUST** (right goal, wrong route; change it now),
**RESTART** (wrong problem; say what was wrong, park or discard, start the
right one), **CLARIFY** (the goal itself is ambiguous; hand off to
`confused` or `elicit`).

ADJUST and RESTART are carried out in the same turn when the change is
reversible and in scope. Anything one-way, outward-facing or outside the
original ask gets reported instead and waits for a yes.

## Output

```
Sanity — <target>

Ask         <the operator's words, quoted or tightly paraphrased>
Findings    <only lenses that found something, one line each, with the
             evidence: a command's output, a file, a contradiction>
Checked     <what was run that could have found more, in one line>
Verdict     CONTINUE | ADJUST | RESTART | CLARIFY
Now         <what is already being done about it>
```

A sanity check that finds nothing is allowed, but `Checked` must name a
check that could have found something. "Looks fine" with no check is a
rubber stamp.

## Rules

1. **Evidence or drop it.** A finding with nothing checkable behind it is a
   vibe; leave it out.
2. **Plain words.** No invented terms, no lens names in the report; the
   operator reads outcomes.
3. **Don't reopen what is settled.** Non-negotiables and decisions the
   operator already made are not up for review here. A rejected option does
   not come back as a "finding".
4. **Converge.** One verdict, not an options menu. Never end on "want me
   to…?" unless the verdict is CLARIFY.
5. **One pass.** Don't sanity-check the sanity check.

## Relation to the other skills

- `approach-review` — the agent pulls it on its own, mid-task, to check the
  route. `/sanity` is what the operator calls, and it is wider: it also
  questions the goal, how the problem is framed, the claims already made,
  and what would delight. Don't run both in one turn; `/sanity` includes
  the route check.
- `hallucinate` — goes wide: many ideas, a ledger, ranking. `/sanity` goes
  narrow: one verdict on the work in front of it. If lens 3 turns up
  several promising reformulations and none clearly wins, say so and
  suggest `/hallucinate`.
- `devil` — structure only, behaviour stays identical, read-only, one
  reply. `/sanity` may change behaviour and acts on its verdict.
- `minify` — when lens 4 finds the complexity spread across the project,
  not just this session's work, name `/minify` as the follow-up.
- `confused` / `elicit` — where CLARIFY goes.
