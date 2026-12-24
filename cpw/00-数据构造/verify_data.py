# -*- coding: utf-8 -*-
"""数据校验: 一致性 / 稀疏度 / 契约对齐 全量体检, 输出校验报告用数字"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C

PCT = lambda x: f"{x:.2%}"


def main():
    r = {}
    gdim = pd.read_csv(C.GRID_DIM_FILE, dtype={"grid_id": str})
    r["网格主数据"] = f"{len(gdim)} 行 x {gdim.shape[1]} 列;  跨度 {gdim.y_row.nunique()}x{gdim.x_row.nunique()};  " \
                    f"大网格 {gdim.big_grid_id.nunique()} 个;  行政区 {gdim.xzq_name.nunique()} 个;  片区 {gdim.jd_name.nunique()} 个"
    prof = pd.read_csv(os.path.join(C.OUT_DIM, "grid_pile_profile.csv"), dtype={"grid_id": str})
    pl = pd.read_csv(os.path.join(C.OUT_DIM, "pile_info.csv"), dtype={"grid_id": str})
    st = pd.read_csv(os.path.join(C.OUT_DIM, "station_info.csv"), dtype={"grid_id": str})
    r["空间契约"] = f"有桩网格 {prof.grid_id.nunique()} (契约 5000);  桩 {len(pl)} 根;  站 {len(st)} 座;  " \
                  f"桩型 {pl.pile_type.nunique()} 种;  有桩网格均不在海面: {prof.grid_id.isin(gdim.grid_id).all()}"

    stat = {}
    for name, sub, cols in [("桩侧", C.OUT_PILE, None), ("车侧", C.OUT_VEHICLE, None), ("网侧", C.OUT_POWER, None)]:
        days = []
        for d in sorted(os.listdir(sub)):
            fp = os.path.join(sub, d, os.listdir(os.path.join(sub, d))[0])
            df = pd.read_csv(fp, dtype={"grid_id": str})
            days.append((d, df, os.path.getsize(fp)))
        stat[name] = days

    # 桩侧: 55列契约 + t=o+f + charge_load 对账
    pile0 = stat["桩侧"][0][1]
    expect = ["grid_id", "d", "p96", "slot", "time_idx", "horizon"] + \
             [f"{t}_{s}" for t in C.PILE_TYPES for s in ("t", "o", "f", "p")] + ["swap_orders"]
    r["桩侧契约"] = f"列数 {pile0.shape[1]} (契约 55);  列序一致: {list(pile0.columns) == expect}"
    all_p = pd.concat([d[1] for d in stat["桩侧"]], ignore_index=True)
    tsum = sum(all_p[f"{t}_t"] for t in C.PILE_TYPES)
    osum = sum(all_p[f"{t}_o"] for t in C.PILE_TYPES)
    fsum = sum(all_p[f"{t}_f"] for t in C.PILE_TYPES)
    psum = sum(all_p[f"{t}_p"] for t in C.PILE_TYPES)
    r["桩侧不变式"] = f"t=o+f 违反 {(tsum != osum + fsum).sum()} 行;  占用率 {PCT(osum.sum() / max(tsum.sum(),1))};  " \
                    f"负功率 {(psum < 0).sum()} 行(脏数据);  缺失行 {PCT(psum.isna().mean())}"
    valid = all_p[psum.notna()]
    bad_inv = (valid[[f"{t}_t" for t in C.PILE_TYPES]].values !=
               valid[[f"{t}_o" for t in C.PILE_TYPES]].values + valid[[f"{t}_f" for t in C.PILE_TYPES]].values).any(axis=1).sum()

    # 车侧
    veh = pd.concat([d[1] for d in stat["车侧"]], ignore_index=True)
    r["车侧"] = f"{len(veh):,} 行;  车型 {veh.vehicle_type.nunique()} 种;  覆盖网格 {veh.grid_id.nunique()} 个;  " \
               f"d+p+c<=num 违反 {((veh.num_vehicle_d + veh.num_vehicle_p + veh.num_vehicle_c) > veh.num_vehicle + 1e-6).sum()} 行;  " \
               f"grid_id 不在主数据 {int((~veh.grid_id.isin(set(gdim.grid_id))).sum())} 行(脏数据);  " \
               f"充电占比 {PCT(veh.num_vehicle_c.sum() / veh.num_vehicle.sum())}"

    # 网侧
    pw = pd.concat([d[1] for d in stat["网侧"]], ignore_index=True)
    pwk = pw.dropna(subset=["charge_load"]).copy()
    pwk["key"] = pwk.grid_id + "|" + pwk.data_date + "|" + pwk.p96
    all_p2 = all_p.copy()
    all_p2["key"] = all_p2.grid_id + "|" + all_p2.d + "|" + all_p2.p96
    psum_full = psum.copy(); psum_full.index = all_p2.key
    merged = pwk.join(psum_full.rename("pile_p"), on="key")
    diff = (merged.charge_load - merged.pile_p).abs()
    r["车桩网对账"] = f"charge_load vs Σ桩侧_p: 中位差 {diff.median():.3f} kW, >1kW 的刻 {int((diff>1).sum())} / {len(merged):,};  " \
                    f"station_load>=charge_load 违反 {int((pwk.station_load < pwk.charge_load - 1e-6).sum())} 行;  " \
                    f"夜间光伏>0 {int(((pwk.pv_gen>0) & ((pwk.slot<=24) | (pwk.slot>=80))).sum())} 行"

    # 稀疏度
    for name in ("桩侧", "车侧", "网侧"):
        d0 = stat[name][0][1]
        key = "d" if name == "桩侧" else ("data_date" if name == "网侧" else "start_time_15min")
        sl = "slot" if name != "车侧" else d0.start_time_15min.str[11:16]
        per_slot = d0.assign(s=sl).groupby("s")[ "grid_id"].nunique()
        r[f"稀疏度-{name}"] = (f"第1天每时刻网格数: 最小 {per_slot.min()} / 中位 {int(per_slot.median())} / 最大 {per_slot.max()} "
                             f"(有桩网格 5000, 全量 28110)")
    r["桩侧不变式"] += f";  t=o+f 校验(非缺失行) 违反 {bad_inv}"

    sizes = {}
    for root, _, files in os.walk(C.DATA_DIR):
        for f in files:
            sizes[f] = sizes.get(f, 0) + os.path.getsize(os.path.join(root, f))
    total = sum(sizes.values())
    r["体量"] = f"合计 {total/1e6:.0f} MB;  最大文件 {max(sizes, key=sizes.get)} ({max(sizes.values())/1e6:.0f} MB)"

    for k, v in r.items():
        print(f"[{k}] {v}")
    with open(os.path.join(C.GEO_DIR, "校验结果.json"), "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
