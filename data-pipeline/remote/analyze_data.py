#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only cross-check of export CSVs vs raw ODS for one day (pipeline agent)."""
import json, os, sys
import pandas as pd, numpy as np
SRC = "/data/src/cpw/01-数据"
HB = os.path.join(SRC, "hbase")
g = pd.read_csv(os.path.join(SRC, "dim", "sh_grid_500m.csv"), dtype={"grid_id": str, "jd_name": str, "xzq_name": str})
g["key"] = g["xzq_name"] + "\x1f" + g["jd_name"]
sd = pd.read_csv(os.path.join(HB, "street_daily.csv"), dtype={"d": str})
s15 = pd.read_csv(os.path.join(HB, "street_15min.csv"), dtype={"d": str})
out = {}
out["street_daily_rows"] = len(sd); out["street_15min_rows"] = len(s15)
out["sd_energy_by_day"] = sd.groupby("d")["energy_kwh"].sum().round(4).to_dict()
s15 = s15.copy(); s15["e"] = s15["charge_load"] * 0.25
out["s15_energy_by_day"] = s15.groupby("d")["e"].sum().round(4).to_dict()
out["s15_veh_by_day"] = s15.groupby("d")["num_vehicle"].sum().round(1).to_dict()
out["s15_chg_by_day"] = s15.groupby("d")["num_charging"].sum().round(1).to_dict()
out["sd_veh_by_day"] = sd.groupby("d")["veh_day"].sum().round(1).to_dict()
out["sd_piles_sum_latest"] = float(sd[sd.d == "2026-09-07"]["piles"].sum())
out["street_daily_neg_energy"] = int((sd["energy_kwh"] < 0).sum())
out["street_daily_neg_peak"] = int((sd["load_peak"] < 0).sum())
# full raw day cross-check
d = "20260907"
v = pd.read_csv(os.path.join(SRC, "ods", "vehicle", f"dt={d}", "vehicle_15min.csv"), dtype={"grid_id": str})
out["raw_veh_rows"] = int(len(v)); out["raw_veh_sum"] = float(v["num_vehicle"].sum()); out["raw_chg_sum"] = float(v["num_vehicle_c"].sum())
valid = v["grid_id"].isin(set(g["grid_id"]))
out["bad_grid_rows"] = int((~valid).sum())
vv = v[valid]
out["valid_raw_rows"] = int(len(vv))
dup = vv.duplicated()
out["dup_rows_on_valid"] = int(dup.sum())
out["clean_veh_sum"] = float(vv.loc[~dup, "num_vehicle"].sum()); out["clean_chg_sum"] = float(vv.loc[~dup, "num_vehicle_c"].sum())
out["valid_raw_veh_sum"] = float(vv["num_vehicle"].sum())
out["valid_raw_chg_sum"] = float(vv["num_vehicle_c"].sum())
p = pd.read_csv(os.path.join(SRC, "ods", "power", f"dt={d}", "power_15min.csv"), dtype={"grid_id": str})
out["raw_power_rows"] = int(len(p)); out["raw_power_energy"] = float(p["charge_load"].sum() * 0.25)
out["raw_power_peak"] = float(p.groupby("slot")["charge_load"].sum().max())
out["raw_power_peak_slot"] = int(p.groupby("slot")["charge_load"].sum().idxmax())
pl = pd.read_csv(os.path.join(SRC, "ods", "pile", f"dt={d}", "charge_15min.csv"), dtype={"grid_id": str})
out["raw_pile_rows"] = int(len(pl)); out["raw_pile_neg_rows"] = int((pl["ac_p"] < 0).sum())
# compare street 15min for 09-07 with raw valid sums
a = vv.assign(street=g.set_index("grid_id").loc[vv["grid_id"], "key"].values)
a["slot"] = a["start_time_15min"].str[11:13].astype(int) * 4 + a["start_time_15min"].str[14:16].astype(int) // 15 + 1
ra = a.groupby(["street", "slot"], as_index=False).agg(veh=("num_vehicle", "sum"), chg=("num_vehicle_c", "sum"))
s7 = s15[s15.d == "2026-09-07"].copy()
s7["key"] = s7["xzq_name"] + "\x1f" + s7["street"]
m = s7.merge(ra, on=["street", "slot"], how="left")
out["s15_vs_raw_veh_abs_max"] = float((m["num_vehicle"].fillna(0) - m["veh"].fillna(0)).abs().max())
out["s15_vs_raw_veh_diff_sum"] = float(m["num_vehicle"].sum() - m["veh"].fillna(0).sum())
# power
b = p.assign(street=g.set_index("grid_id").loc[p["grid_id"], "key"].values)
rb = b.groupby(["street", "slot"], as_index=False).agg(cl=("charge_load", "sum"), sl=("station_load", "sum"), pv=("pv_gen", "sum"))
mb = s7.merge(rb, on=["street", "slot"], how="left")
out["s15_vs_raw_load_abs_max"] = float((mb["charge_load"].fillna(0) - mb["cl"].fillna(0)).abs().max())
out["s15_vs_raw_load_sum_diff"] = float(mb["charge_load"].sum() - mb["cl"].fillna(0).sum())
# district aggregation from s15 vs raw city
dist = s7.groupby("xzq_name")["e"].sum()
out["s15_district_sum"] = float(dist.sum())
print(json.dumps(out, ensure_ascii=False, indent=1))
with open("/data/cpw/logs/analyze_data.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
