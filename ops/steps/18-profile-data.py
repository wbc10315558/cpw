#!/usr/bin/env python3
# Quick profile of generated data to pin down KPI definitions.
import glob, os, json
import pandas as pd
import numpy as np

BASE = "/data/src/cpw/01-数据"
DIM = os.path.join(BASE, "dim")
print("== dimensions ==")
grid = pd.read_csv(os.path.join(DIM, "sh_grid_500m.csv"), dtype={"grid_id": str})
pile = pd.read_csv(os.path.join(DIM, "pile_info.csv"), dtype={"grid_id": str, "station_id": str, "pile_id": str})
station = pd.read_csv(os.path.join(DIM, "station_info.csv"), dtype={"grid_id": str, "station_id": str})
print("grid_rows", len(grid), "grid_cols", len(grid.columns), "districts", grid.xzq_name.nunique(), "streets", grid.jd_name.nunique())
print("grid_pile_rows", len(grid[grid.grid_id.isin(set(pile.grid_id))]))
print("piles", len(pile), "stations", len(station), "v2g_stations", int(station.v2g_capable.sum()))
print("status", pile.status.value_counts().to_dict())
print("capacity_all", float(pile.rated_power_kw.sum()), "capacity_normal", float(pile.loc[pile.status == "正常", "rated_power_kw"].sum()))
print("pile groups")
pile["group"] = np.where(pile.pile_type == "ac", "ac", np.where(pile.pile_type.str.startswith("v2g_") & (pile.pile_type != "v2g_inf"), "v2g", np.where(pile.pile_type.str.startswith("dc_") & (pile.pile_type != "dc_inf"), "dc", "unlimited")))
pt = pile.groupby("pile_type").agg(n=("pile_id", "size"), cap=("rated_power_kw", "sum")).reset_index()
pt["share_n"] = pt.n / pt.n.sum(); pt["share_cap"] = pt.cap / pt.cap.sum()
print(pt.sort_values("cap", ascending=False).to_string(index=False))
print("operators", pile.operator.value_counts(normalize=True).round(5).to_dict())
print("years", pile.build_year.value_counts().sort_index().to_dict())
print("status shares", pile.status.value_counts(normalize=True).round(5).to_dict())

print("== power daily ==")
daily = []
for f in sorted(glob.glob(os.path.join(BASE, "ods/power/dt=*/power_15min.csv"))):
    dt = f.split("dt=")[1][:8]
    df = pd.read_csv(f, usecols=["slot", "charge_load", "station_load", "pv_gen"])
    e = float(df.charge_load.sum() * 0.25)
    g = df.groupby("slot").charge_load.sum()
    daily.append({"dt": dt, "rows": len(df), "energy_kwh": round(e), "peak_slot": int(g.idxmax()), "peak_kw": round(float(g.max()), 1), "avg_kw": round(float(g.mean()), 1)})
    print(daily[-1])
print("avg_load_rate_0907", round(daily[-1]["energy_kwh"] / (float(pile.rated_power_kw.sum()) * 24), 6))
print("== vehicle daily ==")
for f in sorted(glob.glob(os.path.join(BASE, "ods/vehicle/dt=*/vehicle_15min.csv"))):
    dt = f.split("dt=")[1][:8]
    v = pd.read_csv(f, usecols=["num_vehicle", "num_vehicle_c"])
    print(dt, "rows", len(v), "veh_sum", int(v.num_vehicle.sum()), "chg_sum", int(v.num_vehicle_c.sum()), "ratio", round(float(v.num_vehicle_c.sum() / v.num_vehicle.sum()), 5))
