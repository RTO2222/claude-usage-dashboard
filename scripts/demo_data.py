#!/usr/bin/env python3
"""Generate realistic sample data in data/usage.json so the dashboard can be
previewed before real usage is collected. Run collect.py to replace it."""
import json
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from collect import cost_usd  # noqa: E402

random.seed(7)
MODELS = [("claude-opus-5-5", "Opus 5.5", 0.55), ("claude-sonnet-5-5", "Sonnet 5.5", 0.35), ("claude-haiku-5-5", "Haiku 5.5", 0.10)]
PROJECTS = [("website-redesign", 0.35), ("client-portal", 0.25), ("data-pipeline", 0.2), ("blog-automation", 0.12), ("experiments", 0.08)]
HOUR_W = [0.1, 0.05, 0.02, 0.02, 0.02, 0.05, 0.2, 0.5, 0.9, 1.0, 1.0, 0.9, 0.6, 0.8, 1.0, 1.0, 0.9, 0.7, 0.5, 0.6, 0.7, 0.6, 0.4, 0.2]


def pick(items):
    return random.choices(items, weights=[w for *_, w in items])[0]


rows, sessions = {}, []
today = datetime.now().replace(minute=0, second=0, microsecond=0)
for day_ago in range(150, -1, -1):
    day = today - timedelta(days=day_ago)
    weekend = day.weekday() >= 5
    growth = 0.6 + (150 - day_ago) / 150 * 0.8
    n_sessions = max(0, int(random.gauss(2.5 if weekend else 6, 2) * growth))
    for _ in range(n_sessions):
        hour = random.choices(range(24), weights=HOUR_W)[0]
        model_id, model, _ = pick(MODELS)
        project, _ = pick(PROJECTS)
        n_msgs = random.randint(6, 80)
        minutes = round(n_msgs * random.uniform(0.6, 2.2), 1)
        tot_tok = tot_cost = 0
        for i in range(n_msgs):
            h = min(23, hour + int(i * minutes / n_msgs / 60))
            inp = random.randint(5, 400)
            out = random.randint(150, 2500)
            cw = random.randint(0, 6000) if random.random() < 0.3 else 0
            cr = random.randint(8000, 60000) + i * 1500
            c = cost_usd(model_id, inp, out, cw, cr)
            key = (day.strftime("%Y-%m-%d"), h, model, project)
            r = rows.setdefault(key, [0, 0, 0, 0, 0, 0.0])
            for j, v in enumerate((inp, out, cw, cr, 1, c)):
                r[j] += v
            tot_tok += inp + out + cw + cr
            tot_cost += c
        start = day.replace(hour=hour, minute=random.randint(0, 59))
        if start <= datetime.now():
            sessions.append([start.strftime("%Y-%m-%dT%H:%M"), minutes, project, model, tot_tok, n_msgs, round(tot_cost, 4)])

data = {
    "name": "Claude Usage (demo data)",
    "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    "timezone": "local",
    "source": "demo",
    "columns": ["date", "hour", "model", "project", "input", "output", "cache_write", "cache_read", "messages", "cost"],
    "rows": [[d, h, m, p, *v[:5], round(v[5], 6)] for (d, h, m, p), v in sorted(rows.items())],
    "session_columns": ["start", "minutes", "project", "model", "tokens", "messages", "cost"],
    "sessions": sorted(sessions),
}
out = Path(__file__).resolve().parent.parent / "data" / "usage.json"
out.write_text(json.dumps(data, separators=(",", ":")))
print(f"Wrote demo data: {len(data['rows'])} rows, {len(sessions)} sessions -> {out}")
