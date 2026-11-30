#!/usr/bin/env python3
"""
Collect Claude Code usage from local session logs and write data/usage.json.

Claude Code stores every session as JSONL under ~/.claude/projects/ (or
$CLAUDE_CONFIG_DIR/projects, or ~/.config/claude/projects). Each assistant
message carries the model name and exact token usage. This script reads those
logs, aggregates them by hour/model/project, estimates API-equivalent cost,
and writes a compact JSON file the dashboard reads.

No third-party packages required.

Each computer writes its own file, data/machines/<machine>.json, and the list
of machines in data/machines.json. The dashboard adds them together, so a PC
and a laptop can both publish without overwriting each other.

Usage:
    python3 scripts/collect.py                       # write data/machines/<hostname>.json
    python3 scripts/collect.py --machine Laptop      # choose the name shown on the dashboard
    python3 scripts/collect.py --hide-projects       # replace project names with stable codes, e.g. "Project 3fa2"
    python3 scripts/collect.py --aliases aliases.json  # {"real-folder": "Public name"}
    python3 scripts/collect.py --days 365            # only keep the last N days
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import re
import socket
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

# ---------------------------------------------------------------------------
# Pricing, USD per million tokens: (input, output, cache_read).
# Cache writes are billed at 1.25x input (5-minute TTL).
# Pro / Max subscribers do not pay these rates; the dashboard labels the
# figure as "API-equivalent cost". Edit this table if prices change.
# Matched by prefix, longest first.
# ---------------------------------------------------------------------------
PRICING = {
    "claude-fable-5-2":   (8.00, 40.00, 0.20),
    "claude-mythos-5-2":  (8.00, 40.00, 0.20),
    "claude-fable-5-1":   (10.00, 50.00, 0.25),
    "claude-mythos-5-1":  (10.00, 50.00, 0.25),
    "claude-fable-5":     (10.00, 50.00, 1.00),
    "claude-mythos-5":    (10.00, 50.00, 1.00),
    "claude-opus-5-5":    (4.00, 20.00, 0.20),
    "claude-opus-5":      (5.00, 25.00, 0.50),
    "claude-opus-4":      (5.00, 25.00, 0.50),
    "claude-sonnet-5-5":  (2.00, 10.00, 0.10),
    "claude-sonnet-5":    (2.00, 10.00, 0.20),
    "claude-sonnet-4":    (3.00, 15.00, 0.30),
    "claude-haiku-5-5":   (0.10, 0.50, 0.01),
    "claude-haiku-4":     (1.00, 5.00, 0.10),
}
CACHE_WRITE_MULT = 1.25
_PRICE_KEYS = sorted(PRICING, key=len, reverse=True)


def price_for(model: str):
    for key in _PRICE_KEYS:
        if model.startswith(key):
            return PRICING[key]
    return None


def cost_usd(model, inp, out, cw, cr) -> float:
    p = price_for(model)
    if not p:
        return 0.0
    pin, pout, pcr = p
    return (inp * pin + out * pout + cw * pin * CACHE_WRITE_MULT + cr * pcr) / 1_000_000


def pretty_model(model: str) -> str:
    """claude-opus-5-5 -> Opus 5.5 ; claude-sonnet-4-5-20250929 -> Sonnet 4.5"""
    parts = model.replace("claude-", "").split("-")
    family = parts[0].capitalize() if parts else model
    nums = [p for p in parts[1:] if p.isdigit() and len(p) <= 2]
    return f"{family} {'.'.join(nums)}".strip() if nums else family


def log_dirs(extra: list[str]) -> list[Path]:
    cands = [Path(p).expanduser() for p in extra]
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        for d in os.environ["CLAUDE_CONFIG_DIR"].split(","):
            cands.append(Path(d).expanduser() / "projects")
    cands += [Path("~/.claude/projects").expanduser(),
              Path("~/.config/claude/projects").expanduser()]
    seen, out = set(), []
    for c in cands:
        r = c.resolve()
        if r.is_dir() and r not in seen:
            seen.add(r)
            out.append(r)
    return out


def parse_ts(s: str) -> datetime | None:
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--machine", default=socket.gethostname(), help="computer name shown on the dashboard (default: hostname)")
    ap.add_argument("--out", help="write a single file here instead of data/machines/<machine>.json")
    ap.add_argument("--logs", action="append", default=[], help="extra log directory (repeatable)")
    ap.add_argument("--days", type=int, default=0, help="keep only the last N days (0 = all)")
    ap.add_argument("--hide-projects", action="store_true", help="anonymise project names")
    ap.add_argument("--aliases", help="JSON file mapping folder name -> display name")
    ap.add_argument("--name", default="Claude Usage", help="dashboard title stored in the data")
    args = ap.parse_args()

    dirs = log_dirs(args.logs)
    if not dirs:
        print("No Claude Code log directory found (looked in ~/.claude/projects and ~/.config/claude/projects).", file=sys.stderr)
        return 1

    aliases = {}
    if args.aliases:
        aliases = json.loads(Path(args.aliases).read_text())

    local_tz = datetime.now().astimezone().tzinfo
    cutoff = datetime.now(timezone.utc) - timedelta(days=args.days) if args.days else None

    seen_msgs: set[str] = set()
    # (date, hour, model, project) -> [in, out, cw, cr, msgs]
    buckets: dict[tuple, list] = defaultdict(lambda: [0, 0, 0, 0, 0, 0.0])
    sessions: dict[str, dict] = {}

    def project_name(cwd: str | None, folder: str) -> str:
        raw = Path(cwd).name if cwd else folder
        if raw in aliases:
            return aliases[raw]
        if args.hide_projects:
            # Same folder name -> same code on every computer.
            return "Project " + hashlib.sha1(raw.lower().encode()).hexdigest()[:4]
        return raw

    files = []
    for d in dirs:
        files += glob.glob(str(d / "**" / "*.jsonl"), recursive=True)

    for fp in files:
        folder = Path(fp).parent.name
        try:
            fh = open(fp, encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                if '"usage"' not in line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if rec.get("type") != "assistant":
                    continue
                msg = rec.get("message") or {}
                usage = msg.get("usage") or {}
                model = msg.get("model") or ""
                if not usage or not model or model.startswith("<"):
                    continue
                key = f"{msg.get('id')}:{rec.get('requestId')}"
                if key in seen_msgs:
                    continue
                seen_msgs.add(key)
                ts = parse_ts(rec.get("timestamp", ""))
                if not ts or (cutoff and ts < cutoff):
                    continue
                lt = ts.astimezone(local_tz)
                proj = project_name(rec.get("cwd"), folder)
                m = pretty_model(model)
                inp = int(usage.get("input_tokens") or 0)
                out = int(usage.get("output_tokens") or 0)
                cw = int(usage.get("cache_creation_input_tokens") or 0)
                cr = int(usage.get("cache_read_input_tokens") or 0)
                b = buckets[(lt.strftime("%Y-%m-%d"), lt.hour, m, proj)]
                c = cost_usd(model, inp, out, cw, cr)
                b[0] += inp; b[1] += out; b[2] += cw; b[3] += cr; b[4] += 1; b[5] += c

                sid = rec.get("sessionId") or fp
                s = sessions.setdefault(sid, {"start": ts, "end": ts, "project": proj,
                                              "models": defaultdict(int), "tokens": 0, "cost": 0.0, "msgs": 0})
                s["start"] = min(s["start"], ts)
                s["end"] = max(s["end"], ts)
                s["models"][m] += inp + out + cw + cr
                s["tokens"] += inp + out + cw + cr
                s["cost"] += c
                s["msgs"] += 1

    rows = []
    for (d, h, m, p), v in sorted(buckets.items()):
        rows.append([d, h, m, p, v[0], v[1], v[2], v[3], v[4], round(v[5], 6)])

    sess_rows = []
    for sid, s in sorted(sessions.items(), key=lambda kv: kv[1]["start"]):
        top_model = max(s["models"].items(), key=lambda kv: kv[1])[0]
        start_local = s["start"].astimezone(local_tz)
        sess_rows.append([
            start_local.strftime("%Y-%m-%dT%H:%M"),
            round((s["end"] - s["start"]).total_seconds() / 60, 1),
            s["project"], top_model, s["tokens"], s["msgs"], round(s["cost"], 4),
        ])

    data = {
        "name": args.name,
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "timezone": str(local_tz),
        "source": "claude-code",
        "machine": args.machine,
        "columns": ["date", "hour", "model", "project", "input", "output", "cache_write", "cache_read", "messages", "cost"],
        "rows": rows,
        "session_columns": ["start", "minutes", "project", "model", "tokens", "messages", "cost"],
        "sessions": sess_rows,
    }
    data_dir = Path(__file__).resolve().parent.parent / "data"
    if args.out:
        out = Path(args.out)
    else:
        slug = re.sub(r"[^a-z0-9]+", "-", args.machine.lower()).strip("-") or "computer"
        out = data_dir / "machines" / f"{slug}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, separators=(",", ":")))
    if not args.out:
        # Sorted list of every machine file, so both computers write identical content.
        ids = sorted(f.stem for f in (data_dir / "machines").glob("*.json"))
        (data_dir / "machines.json").write_text(json.dumps({"machines": ids}, indent=1) + "\n")
    total = sum(r[4] + r[5] + r[6] + r[7] for r in rows)
    print(f"Wrote {out} ({args.machine}) - {len(files)} log files, {len(sess_rows)} sessions, {total:,} tokens, "
          f"${sum(r[9] for r in rows):,.2f} API-equivalent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
