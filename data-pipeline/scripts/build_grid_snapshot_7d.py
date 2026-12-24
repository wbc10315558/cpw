#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the 7-day grid snapshot base (196,770 rows) from Hive exports.

Inputs (all produced by Hive on bigdata):
  /data/cpw/export/grid_15min.tsv               3,360,000 rows: dt x 96 x 5,000 pile grids
  /data/cpw/export/grid_daily_vehicle_7d.tsv    196,770 rows: dt(YYYYMMDD), grid_id, dv, dcv
  /data/cpw/export/grid_snapshot_base.tsv       latest-day 28,110 rows (names/lon/lat/static sanity)
  /data/cpw/dim/dim_pile_info.csv, dim_station_info.csv  static counts/capacity
Output:
  /data/cpw/export/grid_snapshot_base_7d.tsv   18 cols, headerless, same column order as 05d output.
"""
import os
import numpy as np
import pandas as pd

EXP = "/data/cpw/export"
LATEST = "2026-09-07"
COLS = ["dt", "grid_id", "xzq_name", "jd_name", "lon", "lat", "pile_cnt", "station_cnt", "capacity_kw", "pile_type_cnt",
        "energy_kwh", "avg_load_kw", "load_rate", "daily_vehicle_count", "daily_charging_vehicle_count",
        "avg_daily_traffic", "avg_daily_charging_vehicles", "vehicle_pile_ratio"]

print("read grid_15min ...", flush=True)
g15 = pd.read_csv(os.path.join(EXP, "grid_15min.tsv"), sep="\t", header=None, na_values=["\\N", ""], keep_default_na=False,
                  names=["dt", "slot", "grid_id", "charge_load_kw", "station_load_kw", "pv_gen_kw",
                         "vehicle_count", "charging_vehicle_count", "load_rate", "is_fault_window"],
                  dtype={"dt": str, "grid_id": str})
g15["slot"] = pd.to_numeric(g15["slot"], errors="coerce")
g15["charge_load_kw"] = pd.to_numeric(g15["charge_load_kw"], errors="coerce")
dates = sorted(g15["dt"].dropna().unique().tolist())
print("grid_15min rows", len(g15), "dates", dates, flush=True)
assert dates == ["2026-09-01", "2026-09-02", "2026-09-03", "2026-09-04", "2026-09-05", "2026-09-06", "2026-09-07"], dates
assert len(g15) == 7 * 480000, len(g15)
assert g15.groupby(["dt", "slot"]).size().eq(5000).all()
assert g15.groupby("dt")["grid_id"].nunique().eq(5000).all()

# Daily energy per pile grid; SUM over an all-NULL group becomes 0 (same COALESCE semantics as the Hive snapshot).
de = g15.groupby(["dt", "grid_id"], as_index=False)["charge_load_kw"].sum(min_count=1)
de["energy_kwh"] = de["charge_load_kw"].fillna(0.0) * 0.25
de = de[["dt", "grid_id", "energy_kwh"]]
print("daily energy rows", len(de), flush=True)
del g15

# Daily vehicle counts for all grids from DWD (Hive aggregate).
dv = pd.read_csv(os.path.join(EXP, "grid_daily_vehicle_7d.tsv"), sep="\t", header=None,
                 names=["ymd", "grid_id", "dv", "dcv"], dtype={"ymd": str, "grid_id": str})
dv["dt"] = dv["ymd"].map(lambda s: f"{s[:4]}-{s[4:6]}-{s[6:8]}")
dv["dv"] = pd.to_numeric(dv["dv"], errors="coerce").fillna(0).astype("int64")
dv["dcv"] = pd.to_numeric(dv["dcv"], errors="coerce").fillna(0).astype("int64")
print("daily vehicle rows", len(dv), "dates", sorted(dv.dt.unique().tolist()), flush=True)
assert len(dv) == 7 * 28110 and set(dv.dt) == set(dates) and dv.groupby("dt").size().eq(28110).all()

# Static grid attributes from the latest base (grid_id/lon/lat/names); counts/capacity recomputed from dims.
base = pd.read_csv(os.path.join(EXP, "grid_snapshot_base.tsv"), sep="\t", header=None, names=COLS,
                   na_values=["\\N", ""], keep_default_na=False,
                   dtype={"dt": str, "grid_id": str, "xzq_name": str, "jd_name": str})
assert len(base) == 28110 and base["grid_id"].is_unique
static = base[["grid_id", "xzq_name", "jd_name", "lon", "lat"]].copy()
pile_dim = pd.read_csv("/data/cpw/dim/dim_pile_info.csv", dtype={"grid_id": str})
page = pile_dim.groupby("grid_id").agg(pile_cnt=("pile_id", "size"), capacity_kw=("rated_power_kw", "sum"),
                                      pile_type_cnt=("pile_type", "nunique")).reset_index()
station_dim = pd.read_csv("/data/cpw/dim/dim_station_info.csv", dtype={"grid_id": str})
sage = station_dim.groupby("grid_id").size().rename("station_cnt").reset_index()
static = static.merge(page, on="grid_id", how="left").merge(sage, on="grid_id", how="left")
static[["pile_cnt", "station_cnt", "pile_type_cnt"]] = static[["pile_cnt", "station_cnt", "pile_type_cnt"]].fillna(0).astype("int64")
static["capacity_kw"] = static["capacity_kw"].fillna(0.0).astype(float)

# 7 x 28,110 assembled rows.
frames = []
for dt in dates:
    part = static.copy()
    part.insert(0, "dt", dt)
    frames.append(part)
out = pd.concat(frames, ignore_index=True)
out = out.merge(de, on=["dt", "grid_id"], how="left").merge(dv[["dt", "grid_id", "dv", "dcv"]], on=["dt", "grid_id"], how="left")
out["energy_kwh"] = out["energy_kwh"].fillna(0.0)
out["daily_vehicle_count"] = out["dv"].fillna(0).astype("int64")
out["daily_charging_vehicle_count"] = out["dcv"].fillna(0).astype("int64")
# 7-day average daily traffic (same across dates), from Hive daily vehicle counts.
tot = dv.groupby("grid_id").agg(tdv=("dv", "sum"), tdcv=("dcv", "sum")).reset_index()
tot["avg_daily_traffic"] = tot["tdv"] / 7.0
tot["avg_daily_charging_vehicles"] = tot["tdcv"] / 7.0
out = out.merge(tot[["grid_id", "avg_daily_traffic", "avg_daily_charging_vehicles"]], on="grid_id", how="left")
out["avg_load_kw"] = out["energy_kwh"] / 24.0
out["load_rate"] = np.where(out["capacity_kw"] > 0, out["energy_kwh"] / (out["capacity_kw"] * 24.0), np.nan)
out["vehicle_pile_ratio"] = np.where(out["pile_cnt"] > 0, out["daily_vehicle_count"] / out["pile_cnt"], np.nan)
out = out[COLS].sort_values(["dt", "grid_id"], kind="stable").reset_index(drop=True)
assert len(out) == 7 * 28110, len(out)
assert out.groupby("dt").size().eq(28110).all()
assert out["grid_id"].nunique() == 28110
assert int((out["pile_cnt"] > 0).sum()) == 7 * 5000

# Cross-check the latest day against the Hive original base on all non-count measures.
old = base.copy()
old["dt"] = old["dt"].astype(str)
new7 = out[out["dt"] == LATEST].set_index("grid_id").sort_index()
oldi = old.set_index("grid_id").sort_index()
for c in ["energy_kwh", "avg_load_kw", "load_rate", "daily_vehicle_count", "daily_charging_vehicle_count",
          "avg_daily_traffic", "avg_daily_charging_vehicles", "vehicle_pile_ratio"]:
    a = pd.to_numeric(new7[c], errors="coerce").to_numpy(float)
    b = pd.to_numeric(oldi[c], errors="coerce").to_numpy(float)
    both = np.isfinite(a) & np.isfinite(b)
    diff = float(np.max(np.abs(a[both] - b[both]))) if both.any() else 0.0
    nan_eq = bool(np.array_equal(np.isnan(a), np.isnan(b)))
    print(f"latest diff {c}: {diff:.6g} nan_equal={nan_eq}", flush=True)
    assert diff < 1e-4 and nan_eq, (c, diff, nan_eq)

p = os.path.join(EXP, "grid_snapshot_base_7d.tsv")
out.to_csv(p, sep="\t", header=False, index=False, na_rep="\\N", float_format="%.10g")
print("wrote", p, os.path.getsize(p), "bytes")
print("rows by dt:", out.groupby("dt").size().to_dict())
print("energy by dt:", out.groupby("dt")["energy_kwh"].sum().round(2).to_dict())
print("vehicle by dt:", out.groupby("dt")["daily_vehicle_count"].sum().to_dict())
