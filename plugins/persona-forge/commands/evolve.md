---
description: Pragmatically update your personalized skill from your newest Claude Code sessions — learn from recent corrections and habits to become a better agent for you over time.
allowed-tools: Bash, Read, Write, Edit, Task, Glob
argument-hint: "[--days N]"
---

You are running **persona-forge :: evolve** — the learning loop. Read only what's NEW since the last build, distil what changed about this user, and surgically update their personalized skill. The goal is a skill that gets better the longer they use Claude Code.

Apply the **`engagement-design`** skill's principles throughout. Be terse, minimal-diff, and evidence-grounded — same bar as `/personalize`.

## Step 1 — Load state

Read `~/.claude/persona-forge/state.json`. If it's missing, tell the user to run **`/persona-forge:personalize`** first (there's no skill to evolve yet) and stop. Note the `skill_name`, `skill_path`, `version`, `last_run`, and `baseline_stats`.

## Step 2 — Extract only what's new

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/extract_corpus.py" --out ~/.claude/persona-forge/evolve --since "<last_run from state>" $ARGUMENTS
```
(`$ARGUMENTS` may override with `--days N`.) Read the summary, `stats.json`, and `manifest.json` in `~/.claude/persona-forge/evolve/`.

**Cheap exit:** if there's little new signal — e.g. fewer than ~8 new substantive turns AND zero corrections/frustration in the new corpus — report "no significant new signal since `<last_run>`; skill unchanged," bump `last_run` to now in `state.json`, and stop. Don't churn the skill for noise.

## Step 3 — Mine the learning signals

Analyze the NEW corpus (spawn `Task` subagents if it's large; otherwise inline). Hunt specifically for what should change the skill — in priority order:

1. **New corrections / frustrations** — every "no, do X instead", repeated instruction, "why are you…", or profanity spike is a durable rule the current skill is missing or getting wrong. These are the highest-value signal. Quote them.
2. **New explicit preferences** — formatting, tools, workflow asks they stated.
3. **New context** — new projects, repos, languages, frameworks, services, models, or collaborators that the skill doesn't mention.
4. **Behavioral drift** — compare the new `stats.json` to `baseline_stats`: meaningfully shorter/longer messages, higher/lower interrupt rate, shifted active hours or top projects. Adjust the response-shape and ask-vs-act calibration if it really moved.

Produce a short list of candidate changes, each tied to a specific recent quote or stat.

## Step 4 — Surgically update the skill

Read the current skill at `skill_path`. Apply **minimal, targeted edits** (prefer `Edit` over rewrite):
- **Add** newly-learned rules where they belong.
- **Refine** any rule the new evidence contradicts (the new behavior wins — people change).
- **Remove** anything the new evidence shows is stale or wrong.
- Preserve the existing structure, voice, and the honest-engagement guardrails.

Re-run the self-critique before saving: every change grounded in a real recent signal; no dark patterns; nothing generic; no invented number/identifier; STOP-list still safe and complete.

## Step 5 — Version, back up, log

- Back up the pre-edit skill to `~/.claude/persona-forge/history/<name>.v<old>.SKILL.md`.
- Bump `version` and update `last_run` (→ now) in `state.json`; append a `runs[]` entry (`kind: "evolve"`, the change summary, new stats snapshot).
- Append a dated entry to `~/.claude/persona-forge/CHANGELOG.md`: version, what was learned, and the quote/stat behind each change.

## Step 6 — Report

Show the user, terse:
- the **N changes** applied, each as `+ added / ~ refined / - removed: <one line>  ← "<recent quote or stat>"`;
- new version number and that the change is live on their next task;
- how to revert (the backup path).

If nothing changed, just say so and give them the next move. End with one next move (e.g. `re-run after your next big session? (y)` or `revert v<old>? (1)`).
