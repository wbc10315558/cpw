#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build /data/cpw/state/pile_ops_15min.json from the Hive aggregate export.

Input:  /data/cpw/export/pile_ops_15min.tsv
        dt(YYYYMMDD), slot(1..96), SUM(pile_t_sum), SUM(pile_o_sum), SUM(pile_f_sum), SUM(pile_p_sum), COUNT(*)
Output: /data/cpw/state/pile_ops_15min.json  (7*96 slot rows + 7 day-mean slot=0 rows)
Semantics: t=总桩, o=占用, f=空闲, p=充电功率(kW); _f is FREE, not fault. No time-varying fault/offline data exists.
"""
import json
import os
from datetime import datetime, timezone, timedelta
import numpy as np
import pandas as pd

EXP = "/data/cpw/export/pile_ops_15min.tsv"
OUT = "/data/cpw/state/pile_ops_15min.json"
DATES = ["2026-09-01", "2026-09-02", "2026-09-03", "2026-09-04", "2026-09-05", "2026-09-06", "2026-09-07"]
NOW = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")

df = pd.read_csv(EXP, sep="\t", header=None, na_values=["\\N", ""], keep_default_na=False,
                 names=["ymd", "slot", "total_piles", "occupied_piles", "free_piles", "charging_power_kw", "observed_rows"],
                 dtype={"ymd": str, "slot": str})
for c in ["slot", "total_piles", "occupied_piles", "free_piles", "charging_power_kw", "observed_rows"]:
    df[c] = pd.to_numeric(df[c], errors="coerce")
assert len(df) == 7 * 96, len(df)
assert df["slot"].between(1, 96).all()
df["dt"] = df["ymd"].map(lambda s: f"{s[:4]}-{s[4:6]}-{s[6:8]}")
assert sorted(df.dt.unique().tolist()) == DATES
assert df.groupby("dt").size().eq(96).all() and df.groupby("dt")["slot"].nunique().eq(96).all()
df["observed_rows"] = df["observed_rows"].astype("int64")
df["total_piles"] = df["total_piles"].astype(float)
df["occupied_piles"] = df["occupied_piles"].astype(float)
df["free_piles"] = df["free_piles"].astype(float)
df["charging_power_kw"] = df["charging_power_kw"].astype(float)
# Raw invariant t=o+f holds per grid row; allow tiny float drift.
diff = (df["total_piles"] - df["occupied_piles"] - df["free_piles"]).abs()
print("max |t-o-f|", float(diff.max()), "observed_rows min/max", int(df.observed_rows.min()), int(df.observed_rows.max()))
assert float(diff.max()) <= 0.5, float(diff.max())
assert df["observed_rows"].between(1, 5000).all()
assert df["total_piles"].gt(0).all()


def slot_label(slot: int) -> str:
    s = (int(slot) - 1) * 15
    e = int(slot) * 15
    return f"{s // 60:02d}:{s % 60:02d}–{e // 60:02d}:{e % 60:02d}"


rows = []
for dt in DATES:
    part = df[df.dt == dt].sort_values("slot")
    # slot=0: equal-weight mean of the 96 slot aggregates (day snapshot), sums for coverage.
    mean = part[["total_piles", "occupied_piles", "free_piles", "charging_power_kw"]].mean()
    rows.append({
        "key": f"{dt}|0", "dt": dt, "slot": 0, "granularity": "day_mean", "time_label": "全天均值（96 时段）",
        "total_piles": round(float(mean.total_piles), 3), "occupied_piles": round(float(mean.occupied_piles), 3),
        "free_piles": round(float(mean.free_piles), 3), "charging_power_kw": round(float(mean.charging_power_kw), 2),
        "observed_rows": int(part.observed_rows.sum()), "expected_rows": 480000,
    })
    for r in part.itertuples(index=False):
        rows.append({
            "key": f"{dt}|{int(r.slot)}", "dt": dt, "slot": int(r.slot), "granularity": "15min", "time_label": slot_label(int(r.slot)),
            "total_piles": round(float(r.total_piles), 3), "occupied_piles": round(float(r.occupied_piles), 3),
            "free_piles": round(float(r.free_piles), 3), "charging_power_kw": round(float(r.charging_power_kw), 2),
            "observed_rows": int(r.observed_rows), "expected_rows": 5000,
        })
payload = {
    "generated_at": NOW,
    "source": "cpw_dwd.dwd_pile_15min (SUM pile_t_sum / pile_o_sum / pile_f_sum / pile_p_sum, COUNT(*) per dt,slot)",
    "definition": "t=总桩数, o=占用, f=空闲, p=充电功率(kW), t=o+f；_f 是空闲，不是故障。slot=0 为当日 96 个 slot 的等权均值；slot=1..96 为该 15 分钟时段实测量。故障/离线/检修为 dim_pile_info.status 静态台账，不随时间变化。",
    "dates": DATES,
    "rows": rows,
}
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(payload, f, ensure_ascii=False, indent=1)
print("wrote", OUT, os.path.getsize(OUT), "bytes; rows", len(rows))
print("slot0 day means:")
for r in rows:
    if r["slot"] == 0:
        print(r["dt"], "total", r["total_piles"], "occ", r["occupied_piles"], "free", r["free_piles"], "power", r["charging_power_kw"], "obs", r["observed_rows"])
print("09-07 sample slots:")
for r in rows:
    if r["dt"] == "2026-09-07" and r["slot"] in (1, 24, 48, 72, 80, 96):
        print(r["slot"], r["time_label"], r["occupied_piles"], r["free_piles"], r["total_piles"], r["charging_power_kw"], r["observed_rows"])
