#!/usr/bin/env bash
# persona-forge :: SessionStart nudge.
# Prints ONE quiet line iff the personalized skill is stale (>7 days since last
# /personalize or /evolve). Always exits 0 and never blocks the session.
# To disable: remove the SessionStart hook from this plugin's hooks/hooks.json.
set -e
STATE="$HOME/.claude/persona-forge/state.json"
[ -f "$STATE" ] || exit 0

python3 - "$STATE" <<'PY' 2>/dev/null || true
import json, sys, datetime
try:
    s = json.load(open(sys.argv[1]))
    last = s.get("last_run")
    if not last:
        sys.exit(0)
    dt = datetime.datetime.fromisoformat(last.replace("Z", "+00:00"))
    now = datetime.datetime.now(dt.tzinfo) if dt.tzinfo else datetime.datetime.now()
    days = (now - dt).days
    if days >= 7:
        name = s.get("skill_name", "your personalized skill")
        print(f"persona-forge: {days} days since '{name}' last learned from your sessions — run /persona-forge:evolve to keep it current.")
except Exception:
    pass
PY
exit 0
