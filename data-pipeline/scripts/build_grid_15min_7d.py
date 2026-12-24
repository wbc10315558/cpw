#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the 7-day grid x 96 slot table (3,360,000 rows) from Hive map-only DWD exports.

Inputs:
  /data/cpw/export/power_7d.tsv    18.5M rows: dt(YYYYMMDD), grid_id, slot, charge_load, station_load, pv_gen
  /data/cpw/export/vehicle_7d.tsv  36.1M rows: dt(YYYYMMDD), grid_id, slot, num_vehicle, num_vehicle_c
  dim_pile_info.csv (5,000 pile grids + rated power)
Output:
  /data/cpw/export/grid_15min.tsv  (all 7 days; headerless; exact schema of exp_grid_15min)
The join/group-by over the already-projected DWD extracts is done in pandas because Hive 3.1.3's
3-way cross/left join with the multi-day aggregate silently dropped most power rows.
"""
import os
import numpy as np
import pandas as pd

EXP = "/data/cpw/export"
BACKUP = "/data/cpw/backup/20261225-grid7d/grid_15min.tsv.latest"
LATEST = "2026-09-07"
DATES = ["2026-09-01", "2026-09-02", "2026-09-03", "2026-09-04", "2026-09-05", "2026-09-06", "2026-09-07"]

pile = pd.read_csv("/data/cpw/dim/dim_pile_info.csv", dtype={"grid_id": str})
pile_ids = sorted(pile["grid_id"].unique().tolist())
assert len(pile_ids) == 5000, len(pile_ids)
pile_set = set(pile_ids)
cap = pile.groupby("grid_id")["rated_power_kw"].sum().astype(float)

print("read power 7d (chunked) ...", flush=True)
parts = []
for ch in pd.read_csv(os.path.join(EXP, "power_7d.tsv"), sep="\t", header=None, chunksize=1_500_000,
                      names=["dt", "grid_id", "slot", "charge_load", "station_load", "pv_gen"],
                      dtype={"dt": str, "grid_id": str, "slot": "int32", "charge_load": str, "station_load": str, "pv_gen": str},
                      na_values=["\\N", ""], keep_default_na=False):
    ch = ch[ch["grid_id"].isin(pile_set)].copy()
    for c in ["charge_load", "station_load", "pv_gen"]:
        ch[c] = pd.to_numeric(ch[c], errors="coerce")
    parts.append(ch)
pw = pd.concat(parts, ignore_index=True)
del parts
print("power pile rows", len(pw), flush=True)
pw["dt"] = pw["dt"].str.slice(0, 4) + "-" + pw["dt"].str.slice(4, 6) + "-" + pw["dt"].str.slice(6, 8)
pw = pw.groupby(["dt", "grid_id", "slot"], as_index=False).agg(charge_load_kw=("charge_load", "sum"),
                                                               station_load_kw=("station_load", "sum"),
                                                               pv_gen_kw=("pv_gen", "sum"))
print("power grouped", len(pw), "rows, days", sorted(pw.dt.unique().tolist()), flush=True)

print("read vehicle 7d (chunked) ...", flush=True)
parts = []
for ch in pd.read_csv(os.path.join(EXP, "vehicle_7d.tsv"), sep="\t", header=None, chunksize=1_500_000,
                      names=["dt", "grid_id", "slot", "num_vehicle", "num_vehicle_c"],
                      dtype={"dt": str, "grid_id": str, "slot": "int32", "num_vehicle": str, "num_vehicle_c": str},
                      na_values=["\\N", ""], keep_default_na=False):
    ch = ch[ch["grid_id"].isin(pile_set)].copy()
    for c in ["num_vehicle", "num_vehicle_c"]:
        ch[c] = pd.to_numeric(ch[c], errors="coerce")
    parts.append(ch)
ve = pd.concat(parts, ignore_index=True)
del parts
print("vehicle pile rows", len(ve), flush=True)
ve["dt"] = ve["dt"].str.slice(0, 4) + "-" + ve["dt"].str.slice(4, 6) + "-" + ve["dt"].str.slice(6, 8)
ve = ve.groupby(["dt", "grid_id", "slot"], as_index=False).agg(vehicle_count=("num_vehicle", "sum"),
                                                               charging_vehicle_count=("num_vehicle_c", "sum"))
print("vehicle grouped", len(ve), "rows, days", sorted(ve.dt.unique().tolist()), flush=True)

slots = list(range(1, 97))
keys = pd.MultiIndex.from_product([DATES, pile_ids, slots], names=["dt", "grid_id", "slot"]).to_frame(index=False)
out = keys.merge(pw, on=["dt", "grid_id", "slot"], how="left").merge(ve, on=["dt", "grid_id", "slot"], how="left")
out["load_rate"] = np.where(out["charge_load_kw"].notna() & (out["grid_id"].map(cap).to_numpy() > 0),
                            out["charge_load_kw"] / out["grid_id"].map(cap), np.nan)
out["is_fault_window"] = ((out["dt"] == LATEST) & out["slot"].between(69, 80)).astype(int)
COLS = ["dt", "slot", "grid_id", "charge_load_kw", "station_load_kw", "pv_gen_kw", "vehicle_count",
        "charging_vehicle_count", "load_rate", "is_fault_window"]
out = out[COLS].sort_values(["dt", "slot", "grid_id"], kind="stable").reset_index(drop=True)
assert len(out) == 7 * 480000, len(out)
assert out.groupby(["dt", "slot"]).size().eq(5000).all()
assert out.groupby("dt")["grid_id"].nunique().eq(5000).all()
assert out["slot"].between(1, 96).all()

# Cross-check city 15-min charge_load sum for all 7 days (pile grids carry the city charge_load).
city = pd.read_csv(os.path.join(EXP, "city_15min.tsv"), sep="\t", header=None,
                   names=["dt", "slot", "time_str", "charge_load_kw", "station_load_kw", "pv_gen_kw", "vehicle_count", "charging_vehicle_count", "is_fault_window"],
                   dtype={"dt": str})
city["dt"] = city["dt"].astype(str).str.slice(0, 10)
cs = out.groupby(["dt", "slot"])["charge_load_kw"].sum().reset_index()
c2 = cs.merge(city[["dt", "slot", "charge_load_kw"]], on=["dt", "slot"], how="left", suffixes=("_new", "_city"))
diff = (c2["charge_load_kw_new"] - c2["charge_load_kw_city"]).abs()
print("max daily-slot city charge diff", float(diff.max()), "null city", int(c2["charge_load_kw_city"].isna().sum()), flush=True)
assert c2["charge_load_kw_city"].notna().all() and float(diff.max()) <= 1e-2, float(diff.max())

# Cross-check latest day against the original pipeline output (all non-null measures).
if os.path.exists(BACKUP):
    old = pd.read_csv(BACKUP, sep="\t", header=None, names=COLS, na_values=["\\N", ""], keep_default_na=False,
                      dtype={"dt": str, "grid_id": str})
    old = old[old["dt"] == LATEST].sort_values(["slot", "grid_id"], kind="stable").reset_index(drop=True)
    new = out[out["dt"] == LATEST].sort_values(["slot", "grid_id"], kind="stable").reset_index(drop=True)
    assert len(old) == len(new) == 480000
    for c in ["charge_load_kw", "station_load_kw", "pv_gen_kw", "vehicle_count", "charging_vehicle_count", "load_rate"]:
        a = pd.to_numeric(new[c], errors="coerce").to_numpy(float)
        b = pd.to_numeric(old[c], errors="coerce").to_numpy(float)
        both = np.isfinite(a) & np.isfinite(b)
        nan_eq = bool(np.array_equal(np.isnan(a), np.isnan(b)))
        md = float(np.max(np.abs(a[both] - b[both]))) if both.any() else 0.0
        print(f"latest-vs-original {c}: maxdiff={md:.6g} nan_equal={nan_eq} nonnull={int(both.sum())}", flush=True)
        assert nan_eq and md < 1e-4, (c, md, nan_eq)

out.to_csv(os.path.join(EXP, "grid_15min.tsv"), sep="\t", header=False, index=False, na_rep="\\N", float_format="%.12g")
print("wrote grid_15min.tsv", os.path.getsize(os.path.join(EXP, "grid_15min.tsv")), "bytes")
print("energy by dt:", (out.groupby("dt")["charge_load_kw"].sum() * 0.25).round(2).to_dict())
print("null charge by dt:", out.groupby("dt")["charge_load_kw"].apply(lambda s: int(s.isna().sum())).to_dict())
