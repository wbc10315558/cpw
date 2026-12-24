#!/usr/bin/env python3
"""Read-only analysis to support business answers and docs (raw CSVs; pipeline is authoritative)."""
import pandas as pd
import numpy as np
BASE = "/data/src/cpw/01-数据"
g = pd.read_csv(BASE + "/dim/sh_grid_500m.csv", dtype={"grid_id": str})[["grid_id", "xzq_name", "jd_name"]]
pile = pd.read_csv(BASE + "/dim/pile_info.csv", dtype={"grid_id": str})
p = pd.read_csv(BASE + "/ods/power/dt=20260907/power_15min.csv", usecols=["grid_id", "slot", "charge_load", "station_load", "pv_gen"], dtype={"grid_id": str})
p = p.merge(g, on="grid_id", how="left")
pm = p.groupby("xzq_name").agg(energy_kwh=("charge_load", lambda x: x.sum() * 0.25), peak_kw=("charge_load", "sum"), avg_kw=("charge_load", "mean")).reset_index()
# recompute peak properly per district
ps = p.groupby(["xzq_name", "slot"]).charge_load.sum().groupby("xzq_name").max().rename("peak_kw").reset_index()
pm = pm.drop(columns=["peak_kw"]).merge(ps, on="xzq_name")
pcap = pile.groupby("grid_id").agg(pile_cnt=("pile_id", "size"), capacity_kw=("rated_power_kw", "sum")).reset_index()
g2 = g.merge(pcap, on="grid_id", how="left").fillna({"pile_cnt": 0, "capacity_kw": 0})
gc = g2.groupby("xzq_name").agg(pile_cnt=("pile_cnt", "sum"), capacity_kw=("capacity_kw", "sum"), grid_cnt=("grid_id", "size")).reset_index()
# raw valid vehicles, dedup exact
v = pd.read_csv(BASE + "/ods/vehicle/dt=20260907/vehicle_15min.csv", usecols=["start_time_15min", "grid_id", "vehicle_type", "num_vehicle", "num_vehicle_c"], dtype={"grid_id": str})
bad = ~v.grid_id.isin(set(g.grid_id)); v = v[~bad].drop_duplicates()
v = v.merge(g, on="grid_id", how="left")
vm = v.groupby("xzq_name").agg(vehicle_count=("num_vehicle", "sum"), charging_vehicle_count=("num_vehicle_c", "sum")).reset_index()
d = pm.merge(gc, on="xzq_name").merge(vm, on="xzq_name")
d["load_rate"] = d.energy_kwh / (d.capacity_kw * 24)
d["avg_daily_power_kw"] = d.energy_kwh / 24
d["vehicle_pile_ratio"] = d.vehicle_count / d.pile_cnt
d = d.sort_values("energy_kwh", ascending=False).reset_index(drop=True)
print("== district 2026-09-07 ==")
print(d[["xzq_name", "energy_kwh", "avg_daily_power_kw", "load_rate", "peak_kw", "pile_cnt", "capacity_kw", "vehicle_count", "vehicle_pile_ratio"]].to_string(index=False, float_format=lambda x: f"{x:.3f}"))
print("\n== rank by load_rate desc ==")
print(d.sort_values("load_rate", ascending=False)[["xzq_name", "load_rate", "vehicle_pile_ratio", "vehicle_count", "pile_cnt"]].to_string(index=False, float_format=lambda x: f"{x:.4f}"))
print("\n== rank by vehicle_pile_ratio desc ==")
print(d.sort_values("vehicle_pile_ratio", ascending=False)[["xzq_name", "vehicle_pile_ratio", "load_rate", "vehicle_count", "pile_cnt"]].to_string(index=False, float_format=lambda x: f"{x:.1f}"))
sub = ["青浦区", "松江区", "奉贤区", "金山区", "崇明区"]
print("\nsuburban energy share", d[d.xzq_name.isin(sub)].energy_kwh.sum() / d.energy_kwh.sum())
print("suburban pile share", d[d.xzq_name.isin(sub)].pile_cnt.sum() / d.pile_cnt.sum())
# grid-level load rate distribution among pile grids, latest day
gp = p.groupby("grid_id").charge_load.sum().mul(0.25).rename("energy").reset_index()
gs = g.merge(pcap, on="grid_id", how="left").fillna({"pile_cnt": 0, "capacity_kw": 0}).merge(gp, on="grid_id", how="left").fillna({"energy": 0})
gs["load_rate"] = np.where(gs.capacity_kw > 0, gs.energy / (gs.capacity_kw * 24), np.nan)
piled = gs[gs.pile_cnt > 0]
print("\npile grids", len(piled), "load_rate<1%", int((piled.load_rate < 0.01).sum()), "share", float((piled.load_rate < 0.01).mean()))
print("load_rate quantiles pile grids", piled.load_rate.quantile([0.05, 0.25, 0.5, 0.75, 0.95, 0.99]).round(4).to_dict())
print("capacity-weighted avg load rate (piled)", float(piled.energy.sum() / (piled.capacity_kw.sum() * 24)))
print("p95 of pile grid load_rate", float(piled.load_rate.quantile(0.95)))
# top energy districts share
print("top3 district energy share", d.energy_kwh.head(3).sum() / d.energy_kwh.sum())
