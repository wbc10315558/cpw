#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Prepare HBase ImportTsv inputs from the generator's HBase export CSVs (raw-export baseline).

Outputs (/data/cpw/stage/hbase):
  street_15min.tsv : rowkey {street_code}|{YYYYMMDD}|{slot:03d}  + 9 v: qualifiers  (151,872 rows)
  street_daily.tsv : rowkey {street_code}|{YYYYMMDD}            + 8 v: qualifiers  (1,582 rows)
  grid_latest.tsv  : rowkey {grid_id}                           + 9 v: qualifiers  (28,110 rows)
The export CSVs are the raw-export baseline: valid grid only, raw vehicle rows (incl. 2,079 exact duplicates),
raw power (incl. dirty rows). MySQL/Hive street/grid aggregates use cleaned DWD; HBase keeps export baseline
by design (see docs/data-lineage.md).
"""
import json, os
import pandas as pd

SRC = "/data/src/cpw/01-数据/hbase"
DIM = "/data/cpw/dim"
OUT = "/data/cpw/stage/hbase"
os.makedirs(OUT, exist_ok=True)
os.makedirs("/data/cpw/out", exist_ok=True)


def clean_num(x):
    """Format numeric as concise string; ints without .0, floats via repr."""
    if isinstance(x, (int,)) and not isinstance(x, bool):
        return str(int(x))
    xf = float(x)
    if xf.is_integer():
        return str(int(xf))
    return repr(xf)


ds = pd.read_csv(os.path.join(DIM, "dim_street.csv"), dtype={"street_code": str, "street": str, "xzq_name": str})
code = {(r.xzq_name, r.street): r.street_code for r in ds.itertuples(index=False)}
assert len(code) == 226

# ---------------------------------------------------------------- street_15min
s15 = pd.read_csv(os.path.join(SRC, "street_15min.csv"), dtype={"xzq_name": str, "street": str, "d": str})
assert len(s15) == 151872, len(s15)
s15["street_code"] = [code[(x, s)] for x, s in zip(s15.xzq_name, s15.street)]
assert s15["street_code"].notna().all()
s15["ymd"] = s15["d"].str.replace("-", "", regex=False)
assert s15.groupby(["street_code", "d"]).size().eq(96).all()
p15 = os.path.join(OUT, "street_15min.tsv")
with open(p15, "w", encoding="utf-8", newline="\n") as f:
    for r in s15.itertuples(index=False):
        row = [
            f"{r.street_code}|{r.ymd}|{int(r.slot):03d}",
            clean_num(r.num_vehicle), clean_num(r.num_charging),
            clean_num(r.charge_load), clean_num(r.station_load), clean_num(r.pv_gen),
            clean_num(r.pile_cnt), clean_num(r.pile_occupied), r.street, r.xzq_name,
        ]
        f.write("\t".join(row) + "\n")

# ---------------------------------------------------------------- street_daily
sd = pd.read_csv(os.path.join(SRC, "street_daily.csv"), dtype={"xzq_name": str, "street": str, "d": str})
assert len(sd) == 1582, len(sd)
sd["street_code"] = [code[(x, s)] for x, s in zip(sd.xzq_name, sd.street)]
sd["ymd"] = sd["d"].str.replace("-", "", regex=False)
pdaily = os.path.join(OUT, "street_daily.tsv")
with open(pdaily, "w", encoding="utf-8", newline="\n") as f:
    for r in sd.itertuples(index=False):
        row = [
            f"{r.street_code}|{r.ymd}",
            clean_num(r.veh_day), clean_num(r.chg_day), clean_num(r.energy_kwh),
            clean_num(r.load_peak), clean_num(r.load_avg), clean_num(r.piles),
            r.street, r.xzq_name,
        ]
        f.write("\t".join(row) + "\n")

# ---------------------------------------------------------------- grid_latest (+ lon/lat from dim_grid)
gl = pd.read_csv(os.path.join(SRC, "grid_latest.csv"), dtype={"grid_id": str, "xzq_name": str, "jd_name": str})
assert len(gl) == 28110, len(gl)
dg = pd.read_csv(os.path.join(DIM, "dim_grid.csv"), dtype={"grid_id": str}, usecols=["grid_id", "lon", "lat"])
gl = gl.merge(dg, on="grid_id", how="left", validate="one_to_one")
assert gl["lon"].notna().all() and len(gl) == 28110
pgrid = os.path.join(OUT, "grid_latest.tsv")
with open(pgrid, "w", encoding="utf-8", newline="\n") as f:
    for r in gl.itertuples(index=False):
        row = [
            r.grid_id, clean_num(r.veh), clean_num(r.chg), clean_num(r.charge_load), clean_num(r.station_load),
            clean_num(r.pile_cnt), r.xzq_name, r.jd_name, clean_num(r.lon), clean_num(r.lat),
        ]
        f.write("\t".join(row) + "\n")

summary = {
    "street_15min_rows": len(s15), "street_daily_rows": len(sd), "grid_latest_rows": len(gl),
    "street_15min_energy_by_day": (s15.groupby("d")["charge_load"].sum() * 0.25).round(4).to_dict(),
    "street_15min_veh_by_day": s15.groupby("d")["num_vehicle"].sum().astype("int64").to_dict(),
    "street_daily_energy_by_day": sd.groupby("d")["energy_kwh"].sum().round(4).to_dict(),
    "street_daily_veh_by_day": sd.groupby("d")["veh_day"].sum().astype("int64").to_dict(),
    "grid_latest_pile_sum": int(gl["pile_cnt"].sum()),
    "grid_latest_veh_sum": float(gl["veh"].sum()),
    "grid_codes": f"{s15.street_code.min()}..{s15.street_code.max()}",
    "files": {"street_15min": p15, "street_daily": pdaily, "grid_latest": pgrid},
}
with open("/data/cpw/out/hbase_prep.json", "w", encoding="utf-8") as f:
    json.dump(summary, f, ensure_ascii=False, indent=1)
print(json.dumps(summary, ensure_ascii=False, indent=1))
