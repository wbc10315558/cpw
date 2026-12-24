#!/usr/bin/env python3
"""Fill the candidate-site section of docs/business-answers.md from live API acceptance output."""
import json
from collections import Counter
from pathlib import Path

root = Path(__file__).resolve().parents[1]
report = json.loads((root / "docs/evidence/api-acceptance.json").read_text(encoding="utf-8"))
top = report.get("potential_top20") or []
if len(top) < 20:
    raise SystemExit(f"potential_top20 missing/short: {len(top)}")
# tuples: grid_id, xzq, jd, avg_daily_traffic, gap_score
rows = ["| # | 网格 | 区 | 街道/镇 | 7 天日均车流（辆/日） | 缺口分 |", "|---:|---|---|---|---:|---:|"]
for i, (g, xz, jd, traffic, score) in enumerate(top, 1):
    rows.append(f"| {i} | `{g}` | {xz} | {jd} | {traffic:,.0f} | {score:.4f} |")
counts = Counter(x[2] for x in top)
streets = "、".join(f"{s}（{c} 个候选网格）" for s, c in counts.most_common(5))
districts = Counter(x[1] for x in top)
district_txt = "、".join(f"{d}（{c} 个）" for d, c in districts.most_common())
p = root / "docs/business-answers.md"
t = p.read_text(encoding="utf-8")
assert "<!-- CANDIDATES_TABLE -->" in t and "<!-- CANDIDATE_STREETS -->" in t
t = t.replace("<!-- CANDIDATES_TABLE -->", "\n".join(rows))
t = t.replace("<!-- CANDIDATE_STREETS -->", f"{streets}；按区分布：{district_txt}")
p.write_text(t, encoding="utf-8", newline="\n")
print("filled candidate table:", len(top), "rows; streets:", streets[:180])
