#!/usr/bin/env python3
"""Inspect the local audited SSH operation log (ops/audit/audit.jsonl)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "ops" / "audit" / "audit.jsonl"


def main() -> int:
    ap = argparse.ArgumentParser(description="Show CPW audit entries")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--id", dest="eid")
    ap.add_argument("--raw", action="store_true")
    ap.add_argument("--json", action="store_true", help="emit selected entries as JSON")
    args = ap.parse_args()
    if not INDEX.exists():
        print(f"no audit index at {INDEX}", file=sys.stderr)
        return 1
    entries = []
    with INDEX.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    if args.eid:
        entries = [e for e in entries if e.get("id") == args.eid]
        if not entries:
            print(f"audit id not found: {args.eid}", file=sys.stderr)
            return 2
        for e in entries:
            if args.json:
                print(json.dumps(e, ensure_ascii=False, indent=2))
                continue
            print(f"id: {e.get('id')}  time: {e.get('ts_start')} -> {e.get('ts_end')}  exit: {e.get('exit_code')}  op: {e.get('op')}")
            print("--- command ---")
            print(e.get("command", ""))
            if args.raw:
                print("--- stdout ---")
                print(e.get("stdout", ""))
                if e.get("stderr"):
                    print("--- stderr ---")
                    print(e.get("stderr", ""))
        return 0
    entries = entries[-args.limit:]
    if args.json:
        print(json.dumps(entries, ensure_ascii=False, indent=2))
        return 0
    for e in entries:
        label = (e.get("extra") or {}).get("label") or ""
        cmd = (e.get("command") or "").strip().splitlines()
        first = cmd[-1][:90] if cmd else ""
        if not label and len(cmd) > 1:
            first = cmd[0][:60] + " ..."
        print(f"{e.get('ts_start','')}  rc={e.get('exit_code')}  {e.get('op'):<10} {e.get('id')}  {label or first}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
