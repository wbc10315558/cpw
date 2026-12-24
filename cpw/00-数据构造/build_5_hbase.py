# -*- coding: utf-8 -*-
"""街道级聚合导出 (供 HBase 实训使用)

产出 (01-数据/hbase/):
  street_dim.csv      街道维度: street_id, street, xzq_name, grid_cnt, pile_cnt
  street_15min.csv    街道 x 时刻: 车(总/充电) + 网(充电负荷/台区/光伏) + 桩(桩数/占用)
  street_daily.csv    街道 x 日: 车流量/充电量/晚高峰负荷等
  grid_latest.csv     网格最新快照 (大屏点查用)

用法: python build_5_hbase.py   (需先完成 build_3/build_4)
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C


def main():
    g = pd.read_csv(C.GRID_DIM_FILE, dtype={"grid_id": str})
    g = g[["grid_id", "xzq_name", "jd_name"]]
    prof = pd.read_csv(os.path.join(C.OUT_DIM, "grid_pile_profile.csv"), dtype={"grid_id": str})
    pile_cnt = prof.groupby("grid_id").pile_cnt.sum()

    # ---- 街道维度 ----
    sd = g.groupby(["xzq_name", "jd_name"]).size().rename("grid_cnt").reset_index()
    sd["pile_cnt"] = sd.jd_name.map(
        g.assign(pc=g.grid_id.map(pile_cnt)).groupby("jd_name").pc.sum().fillna(0)).astype(int)
    sd = sd.sort_values(["xzq_name", "jd_name"]).reset_index(drop=True)
    sd["street_id"] = [f"ST{hash((r, s)) % 100000:05d}" for r, s in zip(sd.xzq_name, sd.jd_name)]
    os.makedirs(os.path.join(C.DATA_DIR, "hbase"), exist_ok=True)
    sd.to_csv(os.path.join(C.DATA_DIR, "hbase", "street_dim.csv"), index=False, encoding="utf-8")
    print(f"街道 {len(sd)} 个 -> street_dim.csv")

    # ---- 车侧街道聚合 ----
    veh = []
    for d in C.DATES:
        v = pd.read_csv(os.path.join(C.OUT_VEHICLE, f"dt={d.replace('-', '')}", "vehicle_15min.csv"),
                        dtype={"grid_id": str})
        v = v.merge(g, on="grid_id", how="inner")
        v["slot"] = (v.start_time_15min.str[11:13].astype(int) * 4
                     + v.start_time_15min.str[14:16].astype(int) // 15) + 1   # 对齐 1~96 口径
        veh.append(v.groupby(["xzq_name", "jd_name", "slot"]).agg(
            veh=("num_vehicle", "sum"), chg=("num_vehicle_c", "sum")).reset_index().assign(d=d))
    veh = pd.concat(veh, ignore_index=True)

    # ---- 网侧街道聚合 ----
    pw = []
    for d in C.DATES:
        p = pd.read_csv(os.path.join(C.OUT_POWER, f"dt={d.replace('-', '')}", "power_15min.csv"),
                        dtype={"grid_id": str})
        p = p.merge(g, on="grid_id", how="inner")
        pw.append(p.groupby(["xzq_name", "jd_name", "slot"]).agg(
            charge_load=("charge_load", "sum"), station_load=("station_load", "sum"),
            pv_gen=("pv_gen", "sum")).reset_index().assign(d=d))
    pw = pd.concat(pw, ignore_index=True)

    m = veh.merge(pw, on=["xzq_name", "jd_name", "d", "slot"], how="outer").fillna(0)
    m["pile_cnt"] = m.set_index(["xzq_name","jd_name"]).index.map(sd.set_index(["xzq_name","jd_name"]).pile_cnt)
    m["occupied"] = (m.charge_load / 30).round(1)     # 折算占用桩数 (30kW/桩 口径, 桩侧明细更准)
    m["p96"] = m.slot.map(lambda s: f"{(s - 1) // 4:02d}:{((s - 1) % 4) * 15:02d}")
    m["time_idx"] = m.d.map(lambda x: C.DATES.index(x) * 96) + m.slot - 1
    m = m[["xzq_name", "jd_name", "d", "p96", "slot", "time_idx",
           "veh", "chg", "charge_load", "station_load", "pv_gen", "pile_cnt", "occupied"]]
    m.columns = ["xzq_name", "street", "d", "p96", "slot", "time_idx",
                 "num_vehicle", "num_charging", "charge_load", "station_load", "pv_gen",
                 "pile_cnt", "pile_occupied"]
    m.to_csv(os.path.join(C.DATA_DIR, "hbase", "street_15min.csv"), index=False, encoding="utf-8")
    print(f"街道×时刻 {len(m):,} 行 -> street_15min.csv")

    daily = m.groupby(["xzq_name", "street", "d"]).agg(
        veh_day=("num_vehicle", "sum"), chg_day=("num_charging", "sum"),
        energy_kwh=("charge_load", lambda x: round(x.sum() * 0.25, 1)),
        load_peak=("charge_load", "max"), load_avg=("charge_load", "mean"),
        piles=("pile_cnt", "max")).reset_index()
    daily.to_csv(os.path.join(C.DATA_DIR, "hbase", "street_daily.csv"), index=False, encoding="utf-8")
    print(f"街道×日 {len(daily):,} 行 -> street_daily.csv")

    # ---- 网格最新快照 (每个网格最后 4 个时刻均值) ----
    vv = pd.read_csv(os.path.join(C.OUT_VEHICLE, f"dt={C.DATES[-1].replace('-', '')}", "vehicle_15min.csv"),
                     dtype={"grid_id": str}).groupby("grid_id").agg(
        veh=("num_vehicle", "sum"), chg=("num_vehicle_c", "sum")).reset_index()
    pp = pd.read_csv(os.path.join(C.OUT_POWER, f"dt={C.DATES[-1].replace('-', '')}", "power_15min.csv"),
                     dtype={"grid_id": str}).groupby("grid_id").agg(
        charge_load=("charge_load", "sum"), station_load=("station_load", "sum")).reset_index()
    last = vv.merge(pp, on="grid_id", how="outer").fillna(0)
    last = last.merge(g, on="grid_id", how="inner")   # 剔除脏 grid_id
    last["pile_cnt"] = last.grid_id.map(pile_cnt).fillna(0).astype(int)
    last = last[last.veh > 0]     # 仅保留最后一天有车流上报的网格
    last.to_csv(os.path.join(C.DATA_DIR, "hbase", "grid_latest.csv"), index=False, encoding="utf-8")
    print(f"网格最新快照 {len(last):,} 行 -> grid_latest.csv")


if __name__ == "__main__":
    main()
