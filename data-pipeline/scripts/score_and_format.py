#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Grid scoring per docs/data-model.md 1.5 + map_scales.json / score_meta.json + ads_grid_snapshot TSVs.

Inputs (Hive exports, already fetched):
  /data/cpw/export/grid_snapshot_base_7d.tsv  (18 cols, 7 x 28,110 rows)
  /data/cpw/export/grid_15min.tsv             (10 cols, 7 x 480,000 rows)
Outputs:
  /data/cpw/tsv/ads_grid_snapshot.tsv      MySQL LOAD DATA TSV (backslash-N for NULL)
  /data/cpw/stage/ads_grid_snapshot.tsv    Hive external TSV with header
  /data/cpw/state/score_meta.json
  /data/cpw/state/map_scales.json
  /data/cpw/out/score_stats.json
"""
import json, math, os
from datetime import datetime, timezone, timedelta
import numpy as np
import pandas as pd

TZ = timezone(timedelta(hours=8))
NOW = datetime.now(TZ).isoformat(timespec="seconds")
EXP = "/data/cpw/export"
TSV = "/data/cpw/tsv"
STAGE = "/data/cpw/stage"
STATE = "/data/cpw/state"
OUT = "/data/cpw/out"
for d in (TSV, STAGE, STATE, OUT):
    os.makedirs(d, exist_ok=True)

COLS = ["dt", "grid_id", "xzq_name", "jd_name", "lon", "lat", "pile_cnt", "station_cnt", "capacity_kw", "pile_type_cnt",
        "energy_kwh", "avg_load_kw", "load_rate", "daily_vehicle_count", "daily_charging_vehicle_count",
        "avg_daily_traffic", "avg_daily_charging_vehicles", "vehicle_pile_ratio"]
df = pd.read_csv(os.path.join(EXP, "grid_snapshot_base_7d.tsv"), sep="\t", header=None, names=COLS,
                 na_values=["\\N", ""], keep_default_na=False,
                 dtype={"dt": str, "grid_id": str, "xzq_name": str, "jd_name": str})
# Hive 3.1.3 vectorized mapjoin returned 0/NULL for the BIGINT COUNT columns in 05d
# (pile_cnt / station_cnt / pile_type_cnt) while SUM(capacity) was correct. Recompute the
# static count/capacity columns from the authoritative dimension CSVs before scoring.
_pile_dim = pd.read_csv("/data/cpw/dim/dim_pile_info.csv", dtype={"grid_id": str})
_page = _pile_dim.groupby("grid_id").agg(
    pile_cnt=("pile_id", "size"), capacity_kw=("rated_power_kw", "sum"),
    pile_type_cnt=("pile_type", "nunique")).reset_index()
_station_dim = pd.read_csv("/data/cpw/dim/dim_station_info.csv", dtype={"grid_id": str})
_sage = _station_dim.groupby("grid_id").size().rename("station_cnt").reset_index()
df = df.drop(columns=["pile_cnt", "station_cnt", "capacity_kw", "pile_type_cnt"])
df = df.merge(_page, on="grid_id", how="left").merge(_sage, on="grid_id", how="left")
df[["pile_cnt", "station_cnt", "pile_type_cnt"]] = df[["pile_cnt", "station_cnt", "pile_type_cnt"]].fillna(0).astype("int64")
df["capacity_kw"] = df["capacity_kw"].fillna(0.0)
df = df[COLS]
LATEST = "2026-09-07"
DATES = ["2026-09-01", "2026-09-02", "2026-09-03", "2026-09-04", "2026-09-05", "2026-09-06", "2026-09-07"]
assert len(df) == 7 * 28110, len(df)
assert sorted(df["dt"].unique().tolist()) == DATES
assert df.groupby("dt").size().eq(28110).all()
assert df.groupby("dt")["grid_id"].nunique().eq(28110).all()
for c in ["pile_cnt", "station_cnt", "pile_type_cnt", "daily_vehicle_count", "daily_charging_vehicle_count"]:
    assert df[c].notna().all(), c
    df[c] = df[c].astype("int64")

pile = df["pile_cnt"].to_numpy(dtype=np.int64)
traffic = df["avg_daily_traffic"].to_numpy(dtype=np.float64)
charging = df["avg_daily_charging_vehicles"].to_numpy(dtype=np.float64)
cap = df["capacity_kw"].to_numpy(dtype=np.float64)
lr = df["load_rate"].to_numpy(dtype=np.float64)
energy = df["energy_kwh"].to_numpy(dtype=np.float64)
ratio = df["vehicle_pile_ratio"].to_numpy(dtype=np.float64)
n = len(df)
pile_mask = pile > 0
assert int(pile_mask.sum()) == 7 * 5000, int(pile_mask.sum())
assert int((~pile_mask).sum()) == 7 * 23110
assert np.isfinite(traffic).all() and np.isfinite(charging).all() and np.isfinite(cap).all() and np.isfinite(energy).all()
assert np.isfinite(lr[pile_mask]).all() and np.isfinite(ratio[pile_mask]).all()
assert np.isnan(lr[~pile_mask]).all() and np.isnan(ratio[~pile_mask]).all()
LATEST_MASK = (df["dt"].to_numpy() == LATEST)
assert int(LATEST_MASK.sum()) == 28110 and int((pile_mask & LATEST_MASK).sum()) == 5000

# ---------------- percentile thresholds (numpy linear interpolation; data-model 1.5)
def pct(a, q):
    return float(np.percentile(a, q, method="linear"))

traffic_p5, traffic_p99 = pct(traffic[LATEST_MASK], 5), pct(traffic[LATEST_MASK], 99)
charging_p5, charging_p99 = pct(charging[LATEST_MASK], 5), pct(charging[LATEST_MASK], 99)
capacity_p99 = pct(cap[LATEST_MASK], 99)
capacity_p95_pile = pct(cap[pile_mask & LATEST_MASK], 95)
load_rate_p5, load_rate_p95 = pct(lr[pile_mask & LATEST_MASK], 5), pct(lr[pile_mask & LATEST_MASK], 95)
traffic_low_p5, traffic_low_p95 = pct(traffic[LATEST_MASK], 5), pct(traffic[LATEST_MASK], 95)
for name, v in [("traffic_p5", traffic_p5), ("traffic_p99", traffic_p99), ("charging_p5", charging_p5),
                ("charging_p99", charging_p99), ("capacity_p99", capacity_p99), ("load_rate_p5", load_rate_p5),
                ("load_rate_p95", load_rate_p95), ("traffic_low_p5", traffic_low_p5), ("traffic_low_p95", traffic_low_p95)]:
    assert math.isfinite(v), name

def clip01(x):
    return np.clip(x, 0.0, 1.0)

traffic_norm = clip01((traffic - traffic_p5) / (traffic_p99 - traffic_p5))
charging_norm = clip01((charging - charging_p5) / (charging_p99 - charging_p5))
shortage_norm = clip01(1.0 - cap / capacity_p99)
low_utilization = 1.0 - clip01((lr - load_rate_p5) / (load_rate_p95 - load_rate_p5))
low_traffic = 1.0 - clip01((traffic - traffic_low_p5) / (traffic_low_p95 - traffic_low_p5))
spare_capacity_scale = clip01(cap / capacity_p95_pile)

demand_score = 100.0 * (0.60 * traffic_norm + 0.40 * charging_norm)
supply_score = 100.0 * clip01(cap / capacity_p99)
gap_score = 100.0 * (0.45 * traffic_norm + 0.25 * charging_norm + 0.30 * shortage_norm)
idle_score = np.where(pile_mask, 100.0 * (0.55 * low_utilization + 0.20 * low_traffic + 0.25 * spare_capacity_scale), np.nan)

# ---------------- ranks
gid = df["grid_id"].to_numpy()
gap_rank = np.empty(n, dtype=np.int64)
idle_rank = np.full(n, np.nan)
for dt in DATES:
    pos = np.nonzero(df["dt"].to_numpy() == dt)[0]
    assert len(pos) == 28110
    order_gap = np.lexsort((gid[pos], -traffic[pos], -gap_score[pos]))  # gap desc, traffic desc, grid_id asc
    gap_rank[pos[order_gap]] = np.arange(1, len(pos) + 1)
    idx_pile = pos[pile_mask[pos]]
    assert len(idx_pile) == 5000
    order_idle = np.lexsort((gid[idx_pile], lr[idx_pile], -idle_score[idx_pile]))  # idle desc, load_rate asc, grid_id asc
    tmp = np.empty(len(idx_pile), dtype=np.int64)
    tmp[order_idle] = np.arange(1, len(idx_pile) + 1)
    idle_rank[idx_pile] = tmp
    # sanity per date: ranks 1..N unique + rank-1 consistency
    assert len(np.unique(gap_rank[pos])) == 28110 and gap_rank[pos].min() == 1 and gap_rank[pos].max() == 28110
    assert len(np.unique(idle_rank[idx_pile])) == 5000 and np.nanmin(idle_rank[idx_pile]) == 1 and np.nanmax(idle_rank[idx_pile]) == 5000
    assert int(pos[np.argmax(gap_score[pos])]) == int(pos[np.argmin(gap_rank[pos])])
    assert int(pos[np.nanargmax(idle_score[pos])]) == int(idx_pile[np.argmin(idle_rank[idx_pile])])
# expose score columns for the stats block below
df["demand_score"] = demand_score
df["supply_score"] = supply_score
df["gap_score"] = gap_score
df["idle_score"] = idle_score

# ---------------- write MySQL TSV (DDL column order) + Hive TSV with header
DB_COLS = ["dt", "grid_id", "xzq_name", "jd_name", "lon", "lat", "pile_cnt", "station_cnt", "capacity_kw", "pile_type_cnt",
           "energy_kwh", "avg_load_kw", "load_rate", "daily_vehicle_count", "daily_charging_vehicle_count",
           "avg_daily_traffic", "avg_daily_charging_vehicles", "vehicle_pile_ratio",
           "demand_score", "supply_score", "gap_score", "idle_score", "gap_rank", "idle_rank",
           "traffic_norm", "charging_norm", "shortage_norm"]


def fnum(x):
    if x is None:
        return "\\N"
    xf = float(x)
    if math.isnan(xf) or math.isinf(xf):
        return "\\N"
    return repr(xf)


def inum(x):
    if x is None:
        return "\\N"
    if isinstance(x, float) and math.isnan(x):
        return "\\N"
    return str(int(x))


def row_iter():
    z = zip(df["dt"], df["grid_id"], df["xzq_name"], df["jd_name"], df["lon"].to_numpy(float), df["lat"].to_numpy(float),
             pile, df["station_cnt"].to_numpy(np.int64), cap, df["pile_type_cnt"].to_numpy(np.int64), energy,
             df["avg_load_kw"].to_numpy(float), lr, df["daily_vehicle_count"].to_numpy(np.int64),
             df["daily_charging_vehicle_count"].to_numpy(np.int64), traffic, charging, ratio,
             demand_score, supply_score, gap_score, idle_score, gap_rank, idle_rank,
             traffic_norm, charging_norm, shortage_norm)
    for i, (dt, g, xz, jd, lon, lat, pc, sc, cp, ptc, en, al, lrr, dvc, dcvc, adt, adcv, vpr,
            ds, ss, gs, isc, gr, ir, tn, cn, sn) in enumerate(z):
        yield "\t".join([dt, g, xz, jd, fnum(lon), fnum(lat), inum(pc), inum(sc), fnum(cp), inum(ptc),
                         fnum(en), fnum(al), fnum(lrr), inum(dvc), inum(dcvc), fnum(adt), fnum(adcv), fnum(vpr),
                         fnum(ds), fnum(ss), fnum(gs), fnum(isc), inum(gr), inum(ir), fnum(tn), fnum(cn), fnum(sn)])


p_tsv = os.path.join(TSV, "ads_grid_snapshot.tsv")
p_hive = os.path.join(STAGE, "ads_grid_snapshot.tsv")
with open(p_tsv, "w", encoding="utf-8", newline="\n") as f1, open(p_hive, "w", encoding="utf-8", newline="\n") as f2:
    f2.write("\t".join(DB_COLS) + "\n")
    for line in row_iter():
        f1.write(line + "\n")
        f2.write(line + "\n")

# ---------------- map_scales.json (p99 raw scale; daily from snapshot defined values; slot from 96 frames non-null)
daily_scale = {
    "energy": pct(energy[LATEST_MASK], 99),
    "load_rate": pct(lr[pile_mask & LATEST_MASK], 99),
    "pile_cnt": pct(pile[LATEST_MASK].astype(float), 99),
    "vehicle_pile_ratio": pct(ratio[pile_mask & LATEST_MASK], 99),
    "traffic": pct(traffic[LATEST_MASK], 99),
}
g15 = pd.read_csv(os.path.join(EXP, "grid_15min.tsv"), sep="\t", header=None, na_values=["\\N", ""],
                  keep_default_na=False,
                  names=["dt", "slot", "grid_id", "charge_load_kw", "station_load_kw", "pv_gen_kw",
                         "vehicle_count", "charging_vehicle_count", "load_rate", "is_fault_window"],
                  dtype={"dt": str, "grid_id": str})
assert len(g15) == 7 * 480000, len(g15)
assert sorted(g15["dt"].unique().tolist()) == DATES
assert g15["slot"].nunique() == 96 and g15["grid_id"].nunique() == 5000
g15["slot"] = g15["slot"].astype(int)
g15["is_fault_window"] = g15["is_fault_window"].astype(int)
for c in ["charge_load_kw", "station_load_kw", "pv_gen_kw", "vehicle_count", "charging_vehicle_count", "load_rate"]:
    g15[c] = pd.to_numeric(g15[c], errors="coerce")
assert g15.groupby(["dt", "slot"]).size().eq(5000).all()
g15 = g15[g15["dt"] == LATEST].reset_index(drop=True)
assert len(g15) == 480000
slot_scale = {
    "charge_load": pct(g15["charge_load_kw"].dropna().to_numpy(float), 99),
    "load_rate": pct(g15["load_rate"].dropna().to_numpy(float), 99),
    "traffic": pct(g15["vehicle_count"].dropna().to_numpy(float), 99),
}
map_scales = {"dt": LATEST, "daily": daily_scale, "slot": slot_scale}
with open(os.path.join(STATE, "map_scales.json"), "w", encoding="utf-8") as f:
    json.dump(map_scales, f, ensure_ascii=False, indent=1)

# ---------------- score_meta.json
counts = {"all_grids": int(n), "pile_grids": int(pile_mask.sum()), "no_pile_grids": int((~pile_mask).sum()),
          "gap_ranked": int(len(np.unique(gap_rank))), "idle_ranked": int(len(np.unique(idle_rank[pile_mask])))}
score_meta = {
    "version": "1.1", "dt": LATEST, "dates": DATES, "row_count_total": n, "latest_row_count": int(LATEST_MASK.sum()),
    "percentile_method": "numpy.percentile linear interpolation; thresholds anchored on latest day 2026-09-07",
    "traffic_p5": traffic_p5, "traffic_p99": traffic_p99, "charging_p5": charging_p5, "charging_p99": charging_p99,
    "capacity_p99": capacity_p99, "capacity_p95_pile": capacity_p95_pile, "load_rate_p5": load_rate_p5, "load_rate_p95": load_rate_p95,
    "traffic_low_p5": traffic_low_p5, "traffic_low_p95": traffic_low_p95,
    "counts": counts,
    "weights": {"demand_score": {"traffic_norm": 0.60, "charging_norm": 0.40},
                "supply_score": {"capacity_ratio": 1.0},
                "gap_score": {"traffic_norm": 0.45, "charging_norm": 0.25, "shortage_norm": 0.30},
                "idle_score": {"low_utilization": 0.55, "low_traffic": 0.20, "spare_capacity_scale": 0.25}},
    "notes": ["P5/P95/P99 are linear-interpolated sample percentiles (numpy.percentile).",
              "idle_score / idle_rank are defined only for pile_cnt>0 (5,000 grids per date); gap_score for all 28,110 per date.",
              "Idle ranks are computed independently for each of the 7 dates; thresholds are anchored on the latest date so daily scores are comparable."],
    "computed_at": NOW,
}
with open(os.path.join(STATE, "score_meta.json"), "w", encoding="utf-8") as f:
    json.dump(score_meta, f, ensure_ascii=False, indent=1)


def dist(a):
    a = np.asarray(a, dtype=float)
    a = a[np.isfinite(a)]
    return {"n": int(len(a)), "min": float(a.min()), "p05": pct(a, 5), "p25": pct(a, 25), "p50": pct(a, 50),
            "p75": pct(a, 75), "p95": pct(a, 95), "p99": pct(a, 99), "max": float(a.max()), "mean": float(a.mean()),
            "std": float(a.std())}


# latest-day view for the existing API/docs statistics (the full table has 7 dates)
ldf = df.loc[LATEST_MASK].reset_index(drop=True)
ldf["gap_rank"] = gap_rank[LATEST_MASK]
ldf["idle_rank"] = idle_rank[LATEST_MASK]
lpile = pile[LATEST_MASK]
lgr = gap_rank[LATEST_MASK]
lgap = gap_score[LATEST_MASK]
lidle = idle_score[LATEST_MASK]
ldemand = demand_score[LATEST_MASK]
lsupply = supply_score[LATEST_MASK]


def top_rows(mask, score_col, k=10):
    sub = ldf.loc[mask, ["grid_id", "xzq_name", "jd_name", "pile_cnt", "capacity_kw", "energy_kwh", "load_rate",
                        "avg_daily_traffic", "gap_score", "idle_score", "gap_rank", "idle_rank"]].copy()
    sub = sub.sort_values(["gap_score", "avg_daily_traffic", "grid_id"], ascending=[False, False, True]) if score_col == "gap_score" \
        else sub.sort_values(["idle_score", "load_rate", "grid_id"], ascending=[False, True, True])
    out = []
    for r in sub.head(k).itertuples(index=False):
        d = {}
        for c, v in zip(r._fields, r):
            if isinstance(v, (float, np.floating)):
                if math.isnan(float(v)):
                    d[c] = None
                elif c in ("pile_cnt", "gap_rank", "idle_rank"):
                    d[c] = int(v)
                else:
                    d[c] = float(v)
            elif hasattr(v, "item"):
                d[c] = v.item()
            else:
                d[c] = v
        out.append(d)
    return out


stats = {
    "computed_at": NOW, "thresholds": {k: score_meta[k] for k in score_meta if k.endswith(("_p5", "_p95", "_p99"))},
    "counts": counts,
    "gap_score": dist(lgap), "idle_score": dist(lidle), "demand_score": dist(ldemand),
    "supply_score": dist(lsupply),
    "top_potential": top_rows((lpile == 0), "gap_score", 10),
    "top_potential_unfiltered_top10": top_rows((lgr <= 10), "gap_score", 10),
    "top_idle": top_rows((lpile > 0) & (ldf["idle_rank"].to_numpy() <= 10), "idle_score", 10),
    "gap_top5_all_no_pile": bool((lpile[lgr <= 5] == 0).all()),
    "slot_missing": {
        "charge_load_null": int(g15["charge_load_kw"].isna().sum()),
        "load_rate_null": int(g15["load_rate"].isna().sum()),
        "vehicle_count_null": int(g15["vehicle_count"].isna().sum()),
        "by_slot_fault": {str(s): int(g15.loc[g15.slot == s, "charge_load_kw"].isna().sum()) for s in range(69, 81)},
    },
}
with open(os.path.join(OUT, "score_stats.json"), "w", encoding="utf-8") as f:
    json.dump(stats, f, ensure_ascii=False, indent=1)

print(json.dumps({"rows": n, "pile_grids": int(pile_mask.sum()), "thresholds": stats["thresholds"],
                  "gap": stats["gap_score"], "idle": stats["idle_score"],
                  "gap_top5_all_no_pile": stats["gap_top5_all_no_pile"],
                  "top1_gap": stats["top_potential"][0], "top1_idle": stats["top_idle"][0],
                  "map_scales": map_scales}, ensure_ascii=False, indent=1))
