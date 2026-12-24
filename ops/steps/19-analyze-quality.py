#!/usr/bin/env python3
import glob, os
import pandas as pd
import numpy as np
BASE = "/data/src/cpw/01-数据"
print("== city peaks by day (charge_load vs station_load) ==")
peaks = {}
for f in sorted(glob.glob(BASE + "/ods/power/dt=*/power_15min.csv")):
    dt = f.split("dt=")[1][:8]
    df = pd.read_csv(f, usecols=["slot", "charge_load", "station_load", "pv_gen"])
    g = df.groupby("slot").agg(charge=("charge_load", "sum"), station=("station_load", "sum"))
    top = g.sort_values("charge", ascending=False).head(4)
    peaks[dt] = (float(g.charge.max()), int(g.charge.idxmax()), float(g.station.max()), int(g.station.idxmax()))
    print(dt, "charge_peak", round(float(g.charge.max()),1), "at", int(g.charge.idxmax()), "station_peak", round(float(g.station.max()),1), "at", int(g.station.idxmax()), "top4", [(int(i), round(float(v),1)) for i,v in top.charge.items()])
base = np.mean([peaks[d][0] for d in ["20260901","20260902","20260903","20260904"]])
print("charge peak baseline", round(float(base),1), "0907", peaks["20260907"][0], "drop", round((base-peaks["20260907"][0])/base*100,2), "%")
base_s = np.mean([peaks[d][2] for d in ["20260901","20260902","20260903","20260904"]])
print("station peak baseline", round(float(base_s),1), "0907", peaks["20260907"][2], "drop", round((base_s-peaks["20260907"][2])/base_s*100,2), "%")
# exclude fault slots for 0907
f = BASE + "/ods/power/dt=20260907/power_15min.csv"
df = pd.read_csv(f, usecols=["slot", "charge_load", "station_load"])
g = df.groupby("slot").charge_load.sum()
print("0907 non-fault peak", round(float(g.drop(index=range(69,81)).max()),1), "slot", int(g.drop(index=range(69,81)).idxmax()))
print("0907 fault slots sums:", [(i, round(float(g.get(i,0)),1)) for i in range(64,85)])

print("== missing rates ==")
for dt in ["20260904","20260907"]:
    p = pd.read_csv(BASE + f"/ods/power/dt={dt}/power_15min.csv", usecols=["slot"])
    pile = pd.read_csv(BASE + f"/ods/pile/dt={dt}/charge_15min.csv", usecols=["grid_id","slot"])
    v = pd.read_csv(BASE + f"/ods/vehicle/dt={dt}/vehicle_15min.csv", usecols=["start_time_15min","grid_id"])
    v["slot"] = (v.start_time_15min.str[11:13].astype(int) * 4 + v.start_time_15min.str[14:16].astype(int)//15) + 1
    print(dt, "power rows", len(p), "rate", round(1-len(p)/(28110*96),5), "pile rows", len(pile), "rate", round(1-len(pile)/(5000*96),5))
    valid = v[~v.grid_id.str.match(r'^(\d+)_(\d+)$') == False] if False else v
    # distinct valid grid-slot
    vv = v.drop_duplicates(["grid_id", "slot"])
    print(dt, "vehicle distinct grid-slot", len(vv), "rate", round(1-len(vv)/(28110*96),5))
    if dt == "20260907":
        pg = p.groupby("slot").size(); plg = pile.groupby("slot").size(); vg = vv.groupby("slot").size()
        print("outage power missing:", [(s, round(1-pg.get(s,0)/28110,4)) for s in range(69,81)])
        print("outage pile missing:", [(s, round(1-plg.get(s,0)/5000,4)) for s in range(69,81)])
        print("outage vehicle missing:", [(s, round(1-vg.get(s,0)/28110,4)) for s in range(69,81)])
