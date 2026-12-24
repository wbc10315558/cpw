#!/usr/bin/env python3
"""Refresh the candidate table in docs/business-answers.md with 4-decimal distinct scores."""
import json
from collections import Counter
from pathlib import Path

root = Path(__file__).resolve().parents[1]
r = json.loads((root / "docs/evidence/api-acceptance.json").read_text(encoding="utf-8"))
top = r["potential_top20"]
rows = ["| # | 网格 | 区 | 街道/镇 | 7 天日均车流（辆/日） | 缺口分 |", "|---:|---|---|---|---:|---:|"]
for i, (g, xz, jd, traffic, score) in enumerate(top, 1):
    rows.append(f"| {i} | `{g}` | {xz} | {jd} | {traffic:,.0f} | {score:.4f} |")
p = root / "docs/business-answers.md"
lines = p.read_text(encoding="utf-8").splitlines()
start = next(i for i, l in enumerate(lines) if l.startswith("| # | 网格"))
end = start
while end < len(lines) and lines[end].startswith("|"):
    end += 1
lines[start:end] = rows
p.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
print("refreshed", len(rows) - 2, "candidate rows")
