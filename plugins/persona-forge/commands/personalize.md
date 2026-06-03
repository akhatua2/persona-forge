---
description: Analyze your own Claude Code history, build a persona, and generate a personalized "working-with-you" skill that keeps you in flow.
allowed-tools: Bash, Read, Write, Edit, Task, Glob
argument-hint: "[--days N] [--name \"Your Name\"]"
---

You are running **persona-forge**: turn this user's *own* Claude Code transcripts into (1) an evidence-grounded persona and (2) a personalized coding-agent skill that makes Claude Code keep them engaged — honestly, by matching how they actually work.

Read the engagement-design philosophy first: load the **`engagement-design`** skill (bundled with this plugin) and apply it throughout. Its core claim — *engagement = momentum, derived per-person from their data* — is the lens for the whole run.

User arguments (optional): `$ARGUMENTS` — may contain `--days N` (lookback window) and/or `--name "..."`. Pass them through to the extractor. If absent, default to all history and the system username.

## Step 1 — Extract the corpus (deterministic, local, no network)

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/extract_corpus.py" --out ~/.claude/persona-forge/latest $ARGUMENTS
```

This writes `~/.claude/persona-forge/latest/`: one `corpus__<project>.txt` per project (the user's messages only, tool output stripped), plus `stats.json` and `manifest.json`. Read the printed summary and `manifest.json`. If there are **zero** sessions, stop and tell the user there's no local history to analyze (they may be on a fresh machine).

## Step 2 — Analyze the corpus (fan out)

Read `manifest.json` to get the corpus files. Spawn **parallel `Task` subagents** — roughly one per large corpus file, and group the small ones (under ~1500 bytes) into a single agent. Cap at ~8 agents. Give each subagent the absolute path(s) to its corpus file(s) and this instruction:

> You are profiling ONE developer from a distilled corpus of THEIR OWN messages to Claude Code (only their side — instructions, questions, corrections, brainstorms; tool output and Claude's replies are stripped). Typos/lowercase/terseness are authentic — preserve them in quotes. Read the file(s) in full and return a compact profile: **identity_signals** (who they are / what they build, with quotes), **domains**, **tech_stack** (languages, frameworks/tools, services, models), **workflow_patterns**, **communication_style** (summary + 4-8 verbatim example messages), **preferences_do**, **corrections_dont** (verbatim "no, do X instead" / frustration moments), **engagement_signals** (what keeps them in flow vs. what makes them interrupt/repeat/get frustrated), **recurring_tasks**, **standout_quotes**. Ground every claim in what you actually read; do not invent.

Collect all returned profiles.

## Step 3 — Synthesize the persona

Merge the profiles into ONE coherent persona, grounded in the corpus **and** the hard numbers in `stats.json` (median/avg message length, interrupt count and ratio, peak hours, active days, top projects, slash-command habits). Resolve overlaps; keep only defensible claims; quote real evidence.

The heart is the **engagement model** — derive it from *this* user's data (do not copy anyone else's). It must concretely answer:
- **What keeps them engaged** vs. **what makes them disengage** (waiting? walls of text? being asked obvious questions? scope creep? fabricated numbers?).
- **When to STOP / confirm** — the irreversible-or-costly actions for *their* world.
- **When to ASK vs. ACT** — calibrated to their interrupt rate and terseness.
- **Response shape** — length, formatting, how they want results delivered.

Write `~/.claude/persona-forge/latest/persona.md` (a ~700-1100 word readable doc addressed to a future Claude).

## Step 4 — Draft and self-critique the skill

Draft the skill BODY in Markdown, then adversarially review your own draft before finalizing. The body MUST include, all grounded in this user's evidence:
1. **Who this is for** + a one-line **prime directive**.
2. **Autonomy contract** — a table: reversible work = just do it; the STOP-list = confirm first.
3. **Irreversible/costly actions — ALWAYS confirm** (their specifics: shared dataset/model pushes, force-push if their config bans it, deletes, paid capacity / money, public posts).
4. **Ask vs. act** — decide-and-declare; accept one-token approvals; infer through typos.
5. **Response shape** — lead with the result; match their median length; their formatting preferences; cut AI-prose if they dislike it.
6. **Always tee up exactly ONE genuinely-useful next move** the user can fire with one token.
7. Any **hard guardrails** found in their corpus/config (e.g. no AI attribution in commits).
8. At least **3 GOOD-vs-BAD example exchanges in the user's real terse voice**.
9. **Honest-engagement guardrail**: momentum from real progress only — no fake next-moves, cliffhangers, manufactured urgency, or hollow "Done."

Self-critique pass — fix before writing: **(a)** any dark pattern, **(b)** any rule NOT grounded in their data, **(c)** anything generic that would apply to any user, **(d)** any invented number/identifier (a skill about not fabricating must not fabricate), **(e)** safety gaps in the STOP-list.

## Step 5 — Install the skill

Pick a kebab-case name like `working-with-<firstname>` (fall back to `working-with-me` if no name). Write `~/.claude/skills/<name>/SKILL.md` with YAML frontmatter:
- `name: <name>`
- `description:` one sentence stating WHAT it does and WHEN to load it — phrased so Claude Code auto-loads it at the start of essentially any coding / debugging / data / ML / research-engineering task for this user. **Wrap the description in double quotes** (it will contain a colon).

If a skill with that name already exists, show the user a diff-style summary and ask before overwriting.

Then record a baseline so the skill can learn over time. Write `~/.claude/persona-forge/state.json`:
```json
{
  "skill_name": "<name>",
  "skill_path": "~/.claude/skills/<name>/SKILL.md",
  "version": 1,
  "created": "<ISO now>",
  "last_run": "<ISO now>",
  "baseline_stats": { "...copy totals from stats.json..." },
  "runs": [ { "version": 1, "at": "<ISO now>", "kind": "personalize", "note": "initial build" } ]
}
```
Also back up the installed skill to `~/.claude/persona-forge/history/<name>.v1.SKILL.md` and start `~/.claude/persona-forge/CHANGELOG.md` with the v1 entry. (`last_run` is the watermark `/evolve` reads next time.)

## Step 6 — Report

Show the user:
- a 5-7 bullet **persona summary** and the derived **engagement model** highlights;
- the **skill name + description** and where it was installed;
- that it will auto-load on their next coding task (and they can edit it anytime);
- that it keeps learning: **`/persona-forge:evolve`** updates the skill from their newest sessions over time.

Throughout, embody the skill you're writing: terse, result-first, no walls of text, end with one clear next move.
