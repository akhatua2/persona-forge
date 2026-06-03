#!/usr/bin/env python3
"""
persona-forge :: extract_corpus.py

Deterministic engine shared by the /personalize, /persona and /insights commands.
Reads the LOCAL Claude Code transcripts under ~/.claude/projects, distils each
session down to just the USER's own typed messages, and emits:

  <out>/corpus__<project>.txt   one cleaned message stream per project
  <out>/stats.json              full analytics (totals, per-day, per-hour, ...)
  <out>/manifest.json           list of corpus files + sizes for the agents

Everything stays on the user's machine. No network, no external deps
(tiktoken is used for exact token counts if present, else a char/4 estimate).

Usage:
  python3 extract_corpus.py [--out DIR] [--days N] [--root DIR]
                            [--name NAME] [--max-msg-chars N]
"""
import argparse, json, os, re, glob, collections, datetime, sys

def parse_args():
    p = argparse.ArgumentParser(description="Extract a personal corpus + stats from local Claude Code sessions.")
    p.add_argument("--out", default=os.path.expanduser("~/.claude/persona-forge/latest"),
                   help="output directory (default: ~/.claude/persona-forge/latest)")
    p.add_argument("--root", default=os.path.expanduser("~/.claude/projects"),
                   help="Claude Code projects dir (default: ~/.claude/projects)")
    p.add_argument("--days", type=int, default=0,
                   help="only include messages from the last N days (0 = all history)")
    p.add_argument("--since", default=None,
                   help="only include messages at/after this ISO timestamp (for incremental 'evolve' runs)")
    p.add_argument("--name", default=os.environ.get("USER") or "You",
                   help="display name for reports")
    p.add_argument("--max-msg-chars", type=int, default=4000,
                   help="truncate any single message longer than this many chars")
    return p.parse_args()

# ----- token counting (exact if tiktoken available, else estimate) -----
def make_tokenizer():
    try:
        import tiktoken
        enc = tiktoken.get_encoding("cl100k_base")
        return (lambda s: len(enc.encode(s))), "tiktoken/cl100k_base"
    except Exception:
        return (lambda s: max(1, round(len(s) / 4))), "estimate(chars/4)"

# ----- helpers -----
def project_label(path, root):
    """Turn an encoded session-dir name back into a readable project label."""
    rel = os.path.relpath(path, root)
    top = rel.split(os.sep)[0]
    home_enc = os.path.expanduser("~").replace(os.sep, "-")  # e.g. -Users-arpan
    name = top
    if name.startswith(home_enc):
        name = name[len(home_enc):]
    name = name.replace("-Users-", "").strip("-") or "home"
    # collapse SWE-bench-style task dirs (…-task-task1234-f1-f2) into one bucket
    if re.search(r"task-task\d+", name):
        name = re.sub(r"-task-task.*$", "", name) + " (task)"
    return name

def user_text(content):
    """Return the user's typed text, or None if this entry is a tool result."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        if any(isinstance(c, dict) and c.get("type") == "tool_result" for c in content):
            return None
        parts = [c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text"]
        return "\n".join(parts) if parts else None
    return None

def strip_meta(t):
    t = re.sub(r"<system-reminder>.*?</system-reminder>", "", t, flags=re.S)
    t = re.sub(r"<local-command-[^>]*>.*?</local-command-[^>]*>", "", t, flags=re.S)
    t = re.sub(r"<command-[^>]*>.*?</command-[^>]*>", "", t, flags=re.S)
    t = re.sub(r"Caveat: The messages below.*?explicitly asks you to\.", "", t, flags=re.S)
    return t.strip()

NOISE = re.compile(r"^\s*(\[Request interrupted.*\]|<local-command-caveat>)")

def parse_ts(ts):
    try:
        return datetime.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except Exception:
        return None

def main():
    a = parse_args()
    tok, tok_mode = make_tokenizer()
    os.makedirs(a.out, exist_ok=True)

    if not os.path.isdir(a.root):
        print(f"ERROR: projects dir not found: {a.root}", file=sys.stderr)
        sys.exit(2)

    files = sorted(glob.glob(os.path.join(a.root, "**", "*.jsonl"), recursive=True))
    sessions = [f for f in files if "/subagents/" not in f and os.sep + "subagents" + os.sep not in f]

    local_tz = datetime.datetime.now().astimezone().tzinfo
    cutoff = None
    if a.days and a.days > 0:
        cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=a.days)
    if a.since:
        since_dt = parse_ts(a.since)
        if since_dt is None:
            print(f"ERROR: could not parse --since '{a.since}' (use ISO 8601)", file=sys.stderr); sys.exit(2)
        if since_dt.tzinfo is None:
            since_dt = since_dt.replace(tzinfo=local_tz)
        cutoff = max(cutoff, since_dt) if cutoff else since_dt

    by_project = collections.defaultdict(list)
    per_day = collections.Counter(); tok_day = collections.Counter()
    per_hour = collections.Counter(); per_wdhr = collections.Counter()
    per_proj = collections.Counter(); proj_tok = collections.Counter()
    sess_per_day = collections.defaultdict(set)
    sess_turns = collections.Counter()
    slash = collections.Counter()
    lengths = []
    interrupts = raw_turns = subst_turns = subst_tokens = 0
    sessions_with_user = set()
    all_ts = []

    for f in sessions:
        proj = project_label(f, a.root)
        with open(f, errors="ignore") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    o = json.loads(line)
                except Exception:
                    continue
                if o.get("type") != "user":
                    continue
                msg = o.get("message")
                if not isinstance(msg, dict):
                    continue
                raw = user_text(msg.get("content"))
                if raw is None:
                    continue
                ts = o.get("timestamp", "")
                dt = parse_ts(ts)
                if cutoff and dt and dt < cutoff:
                    continue
                for m in re.findall(r"<command-name>(/[^<]+)</command-name>", raw):
                    slash[m.strip()] += 1
                raw_turns += 1
                if "[Request interrupted" in raw:
                    interrupts += 1
                clean = strip_meta(raw)
                if not clean or NOISE.match(raw.strip()) or len(clean) < 2:
                    continue
                subst_turns += 1
                n = tok(clean); subst_tokens += n; lengths.append(n)   # count the FULL message
                # truncate only the copy written to the corpus file on disk
                disk = clean if len(clean) <= a.max_msg_chars else clean[:a.max_msg_chars] + f"\n…[truncated {len(clean)-a.max_msg_chars} chars]"
                sessions_with_user.add(f); sess_turns[f] += 1
                per_proj[proj] += 1; proj_tok[proj] += n
                by_project[proj].append((ts, disk))
                if dt:
                    loc = dt.astimezone()  # convert to the machine's local timezone
                    d = loc.date().isoformat()
                    per_day[d] += 1; tok_day[d] += n
                    per_hour[loc.hour] += 1; per_wdhr[(loc.weekday(), loc.hour)] += 1
                    sess_per_day[d].add(f); all_ts.append(loc.date().isoformat())

    # ---- write per-project corpus files ----
    manifest = []
    for proj, msgs in sorted(by_project.items(), key=lambda kv: -len(kv[1])):
        fn = "corpus__" + re.sub(r"[^A-Za-z0-9_.-]", "_", proj) + ".txt"
        outp = os.path.join(a.out, fn)
        with open(outp, "w") as w:
            w.write(f"# PROJECT: {proj}\n# user messages: {len(msgs)}\n")
            for i, (ts, txt) in enumerate(msgs):
                w.write(f"\n----- msg {i+1} [{ts}] -----\n{txt}\n")
        manifest.append({"project": proj, "file": fn, "messages": len(msgs), "bytes": os.path.getsize(outp)})

    # ---- length histogram ----
    buckets = [("1-20",0,20),("21-60",21,60),("61-150",61,150),("151-400",151,400),("401-1k",401,1000),("1k+",1001,10**9)]
    length_hist = [{"bucket":lab,"count":sum(1 for x in lengths if lo<=x<=hi)} for lab,lo,hi in buckets]

    days_sorted = sorted(per_day)
    daily = []
    if days_sorted:
        d0 = datetime.date.fromisoformat(days_sorted[0]); d1 = datetime.date.fromisoformat(days_sorted[-1])
        for i in range((d1 - d0).days + 1):
            d = (d0 + datetime.timedelta(days=i)).isoformat()
            daily.append({"date": d, "turns": per_day.get(d,0), "tokens": tok_day.get(d,0), "sessions": len(sess_per_day.get(d,set()))})

    busiest = max(per_day.items(), key=lambda kv: kv[1]) if per_day else ("", 0)
    longest = max(sess_turns.items(), key=lambda kv: kv[1])[1] if sess_turns else 0
    median = sorted(lengths)[len(lengths)//2] if lengths else 0

    stats = {
        "meta": {
            "name": a.name,
            "generated_local": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
            "timezone": str(datetime.datetime.now().astimezone().tzinfo),
            "token_mode": tok_mode,
            "lookback_days": a.days or None,
            "window": {"start": days_sorted[0] if days_sorted else None,
                        "end": days_sorted[-1] if days_sorted else None,
                        "span_days": (datetime.date.fromisoformat(days_sorted[-1]) - datetime.date.fromisoformat(days_sorted[0])).days + 1 if days_sorted else 0},
        },
        "totals": {
            "sessions": len(sessions), "sessions_with_user": len(sessions_with_user),
            "turns_raw": raw_turns, "turns": subst_turns, "tokens": subst_tokens,
            "interrupts": interrupts, "days_active": len(per_day),
            "projects": len(per_proj),
            "avg_turn_tokens": round(subst_tokens / max(1, subst_turns), 1),
            "median_turn_tokens": median,
        },
        "daily": daily,
        "hours": [{"hour": h, "turns": per_hour.get(h, 0)} for h in range(24)],
        "weekday_hour": [{"wd": wd, "hour": h, "turns": per_wdhr.get((wd, h), 0)} for wd in range(7) for h in range(24)],
        "projects": [{"name": k, "turns": v, "tokens": proj_tok.get(k, 0)} for k, v in per_proj.most_common()],
        "length_hist": length_hist,
        "slash": [{"cmd": k, "n": v} for k, v in slash.most_common(12)],
        "highlights": {"busiest_day": {"date": busiest[0], "turns": busiest[1]},
                        "longest_session_turns": longest,
                        "max_turn_tokens": max(lengths) if lengths else 0},
    }
    with open(os.path.join(a.out, "stats.json"), "w") as w:
        json.dump(stats, w, indent=1)
    with open(os.path.join(a.out, "manifest.json"), "w") as w:
        json.dump({"out": a.out, "corpus_files": manifest}, w, indent=1)

    # ---- human summary to stdout ----
    t = stats["totals"]; win = stats["meta"]["window"]
    print(f"persona-forge :: extracted to {a.out}")
    print(f"  window      : {win['start']} -> {win['end']}  ({win['span_days']} days, {t['days_active']} active)")
    print(f"  sessions    : {t['sessions']}  ({t['sessions_with_user']} with user turns)")
    print(f"  user turns  : {t['turns']} substantive ({t['turns_raw']} raw)")
    print(f"  tokens typed: {t['tokens']:,}  [{tok_mode}]")
    print(f"  median/avg  : {t['median_turn_tokens']} / {t['avg_turn_tokens']} tokens per message")
    print(f"  interrupts  : {t['interrupts']}  (~1 in {round(t['turns']/t['interrupts']) if t['interrupts'] else 0} turns)")
    print(f"  projects    : {t['projects']}")
    print(f"  corpus files: {len(manifest)}")
    for m in manifest:
        print(f"    {m['messages']:5d} msgs  {m['bytes']:8d}B  {m['file']}")
    print(f"  -> stats.json, manifest.json written")

if __name__ == "__main__":
    main()
