# -*- coding: utf-8 -*-
"""桩侧 55 列预测特征表 + 网侧 9 列负荷表 生成器 (v2: 全量网格 + 一周)

口径:
  * 网侧 power_15min: 覆盖全部 28110 网格 (每格都有台区负荷; 非有桩格 charge_load=0),
    每时刻缺测约 1.5% (整行缺失), 第 7 天 17:00-20:00 平台故障 15% 网格缺测;
  * 桩侧 charge_15min: 严格 55 列契约, 仅 5000 个有桩网格, 每时刻缺测约 1.5%;
  * 一致性: charge_load == 当刻全部桩型 _p 之和; station_load = 基础负荷 + charge_load; 夜间 pv_gen=0。

用法: python build_4_power.py
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C

PV_CAP = (60, 380)
PV_DAY = [1.00, 0.55, 0.90, 0.95, 1.00, 0.55, 0.90]   # 逐日天气因子


def solar(slot):
    h = slot / 4.0
    return max(0.0, np.sin(np.pi * (h - 6.0) / 13.0)) if 6.0 <= h <= 19.0 else 0.0


def main():
    rng = np.random.default_rng(C.SEED + 3)
    import build_2_pile as B
    gdim = pd.read_csv(C.GRID_DIM_FILE, dtype={"grid_id": str})
    gdim["urban"] = gdim["xzq_name"].map(B.URBAN)
    urban = dict(zip(gdim["grid_id"], gdim["urban"]))
    _lon, _lat = gdim["centroid_x"].values, gdim["centroid_y"].values
    _grav = np.zeros(len(gdim))
    for _, clon, clat, w, lam in B.CENTERS:
        _grav += w * np.exp(-B.haversine_km(clon, clat, _lon, _lat) / lam)
    _act = gdim["xzq_name"].map(B.DISTRICT_W).values * _grav
    _af = np.clip(_act / max(np.percentile(_act, 75), 1e-9), 0.15, 1.3)   # 网格活跃度因子

    prof = pd.read_csv(os.path.join(C.OUT_DIM, "grid_pile_profile.csv"), dtype={"grid_id": str})
    all_grids = list(gdim["grid_id"])                       # 28110
    pile_grids = sorted(prof["grid_id"].unique())           # 5000
    pidx = {g: i for i, g in enumerate(pile_grids)}
    np_ = len(pile_grids)

    T = np.zeros((12, np_), dtype=np.int32)
    SWAP = np.zeros(np_, bool)
    for gid, pt, c, sw in prof.itertuples(index=False):
        T[C.PILE_TYPES.index(pt), pidx[gid]] = c
        SWAP[pidx[gid]] = bool(sw)
    T_eff = np.maximum(0, T - (rng.random(T.shape) < 0.03) * (T > 0))
    RATED = np.array([C.PILE_RATED_KW[t] for t in C.PILE_TYPES])[:, None]
    cap_kw = (T_eff * RATED * 0.65).sum(axis=0) + 1.0
    has_pile_all = np.array([g in pidx for g in all_grids])
    urban_all = gdim["urban"].values
    base_scale = np.array([{1: 2600, 2: 1500, 3: 700, 4: 260}[u] for u in urban_all]) * _af
    pv_prob = np.array([0.10, 0.22, 0.34, 0.28])[urban_all - 1]
    pv_cap = np.where(rng.random(len(all_grids)) < pv_prob, rng.uniform(*PV_CAP, len(all_grids)), 0.0)
    print(f"有桩网格 {np_} / 全量网格 {len(all_grids)}")

    # 车侧充电数聚合 (供充电负荷驱动)
    vc = np.zeros((len(C.DATES), 96, len(all_grids)))
    vn = np.zeros_like(vc)
    for di, date in enumerate(C.DATES):
        v = pd.read_csv(os.path.join(C.OUT_VEHICLE, f"dt={date.replace('-', '')}", "vehicle_15min.csv"),
                        dtype={"grid_id": str},
                        usecols=["start_time_15min", "grid_id", "num_vehicle", "num_vehicle_c"])
        v["slot"] = (v["start_time_15min"].str[11:13].astype(int) * 4
                     + v["start_time_15min"].str[14:16].astype(int) // 15)
        gmap = pd.Series(np.arange(len(all_grids)), index=all_grids)
        v = v[v["grid_id"].isin(gmap.index)]
        np.add.at(vc[di], (v["slot"].values, v["grid_id"].map(gmap).values), v["num_vehicle_c"].values)
        np.add.at(vn[di], (v["slot"].values, v["grid_id"].map(gmap).values), v["num_vehicle"].values)
        print(f"  聚合车侧 {date}: {len(v):,} 行")
    c_rate = np.where(vn > 0, vc / np.maximum(vn, 1), 0.0)
    print(f"车侧充电率: 均值 {c_rate.mean():.3%}, 峰值 {c_rate.max():.2%}")

    pile_cols = ["grid_id", "d", "p96", "slot", "time_idx", "horizon"]
    for pt in C.PILE_TYPES:
        pile_cols += [f"{pt}_t", f"{pt}_o", f"{pt}_f", f"{pt}_p"]
    pile_cols += ["swap_orders"]
    share_w = np.zeros((12, np_))
    for k, pt in enumerate(C.PILE_TYPES):
        if pt == "ac":
            share_w[k] = 0.9
        elif pt.startswith("dc"):
            share_w[k] = 0.45
        else:
            share_w[k] = 0.2

    gcol = np.array(pile_grids)
    agcol = np.array(all_grids)
    pidx_in_all = np.array([all_grids.index(g) for g in pile_grids])

    for di, date in enumerate(C.DATES):
        ymd = date.replace("-", "")
        outage = (rng.random(len(all_grids)) < C.OUTAGE_RATIO) if di == C.OUTAGE_DAY_IDX else np.zeros(len(all_grids), bool)
        offline_day = rng.random(np_) < C.MISS_PILE_DAY
        outage_pile = outage[pidx_in_all]
        os.makedirs(os.path.join(C.OUT_POWER, f"dt={ymd}"), exist_ok=True)
        os.makedirs(os.path.join(C.OUT_PILE, f"dt={ymd}"), exist_ok=True)
        w_frames, p_frames = [], []
        for slot in range(96):
            hh, mm = slot // 4, (slot % 4) * 15
            t0 = f"{hh:02d}:{mm:02d}"
            tid = di * 96 + slot
            night = hh < 6 or hh >= 23
            # slot 为循环下标 0..95；C.OUTAGE_SLOT=(68,79) 对应写盘后的 69..80（17:00~19:45）
            inwin = C.OUTAGE_SLOT[0] <= slot <= C.OUTAGE_SLOT[1]
            # ---------- 网侧 (全量网格, 向量化) ----------
            miss_w = (rng.random(len(all_grids)) < C.MISS_POWER_ROW) | (outage if inwin else np.zeros(len(all_grids), bool))
            keep_w = ~miss_w
            base = base_scale * (0.55 * (0.9 + 0.5 * np.exp(-(((slot / 4.0) - 20.5) / 2.6) ** 2))
                                 + 0.45 * (0.8 + 0.6 * np.exp(-(((slot / 4.0) - 14.0) / 3.5) ** 2) * (1 if hh > 6 else 0.2)))
            pv = pv_cap * solar(slot) * PV_DAY[di] * (0.9 + 0.1 * rng.random(len(all_grids)))
            # charge_load: 有桩格按桩侧功率聚合 (下方计算), 无桩格为 0 —— 先占位, 桩侧算完回填
            w_frames.append(pd.DataFrame({
                "grid_id": agcol[keep_w], "data_date": date, "p96": t0,
                "slot": slot + 1, "time_idx": tid, "horizon": 1,
                "charge_load": 0.0, "pv_gen": np.round(pv[keep_w], 2),
                "station_load": 0.0}))
            # ---------- 桩侧 (5000 有桩格) ----------
            if inwin:
                miss_p = ((rng.random(np_) < C.MISS_PILE_ROW) | offline_day | outage_pile)
            else:
                miss_p = (rng.random(np_) < C.MISS_PILE_ROW) | offline_day
            keep_p = ~miss_p
            c = vc[di, slot][pidx_in_all]              # 有桩网格的充电中车辆数
            kw_per_veh = np.where(night, rng.uniform(7, 13, np_), rng.uniform(24, 46, np_))
            load = np.minimum(kw_per_veh * c, cap_kw * 0.96)
            share = share_w * (T_eff > 0)
            share = share / np.maximum(share.sum(axis=0, keepdims=True), 1e-9)
            p_kw = load[None, :] * share
            o = np.minimum(T_eff, np.round(p_kw / (RATED * 0.82)))
            o = np.maximum(np.where((rng.random(o.shape) < 0.06) & (o > 0), o - 1, o), 0)
            f = T_eff - o
            lf = rng.uniform(0.62, 0.95, o.shape) * np.where(night, 0.8, 1.0)
            p_kw = np.round(o * RATED * lf, 1)
            dirty_neg = rng.random(np_) < C.DIRTY_NEG_POWER
            dirty_out = rng.random(np_) < C.DIRTY_OUTLIER
            for k in (5, 6, 7):
                p_kw[k, dirty_neg] = -np.abs(p_kw[k, dirty_neg])
            m_out = dirty_out & (o.sum(axis=0) > 0)
            p_kw[:, m_out] = np.round(p_kw[:, m_out] * 10, 1)
            charge_load_p = p_kw.sum(axis=0)
            frame = {"grid_id": gcol[keep_p], "d": date, "p96": t0,
                     "slot": slot + 1, "time_idx": tid, "horizon": 1}
            for k, pt in enumerate(C.PILE_TYPES):
                frame[f"{pt}_t"] = T_eff[k, keep_p]
                frame[f"{pt}_o"] = o[k, keep_p]
                frame[f"{pt}_f"] = f[k, keep_p]
                frame[f"{pt}_p"] = p_kw[k, keep_p]
            so = np.where(SWAP & ~night, rng.poisson(2.4, np_), 0)
            frame["swap_orders"] = so[keep_p]
            p_frames.append(pd.DataFrame(frame))
            # 回填网侧 charge_load / station_load (仅充电负荷来自桩侧)
            cl = np.zeros(len(all_grids))
            cl[pidx_in_all] = charge_load_p
            wf = w_frames[-1]
            wf["charge_load"] = np.round(cl[keep_w], 2)
            wf["station_load"] = np.round(base[keep_w] + cl[keep_w], 2)
        pw = pd.concat(w_frames, ignore_index=True)
        pl = pd.concat(p_frames, ignore_index=True)
        pl.to_csv(os.path.join(C.OUT_PILE, f"dt={ymd}", "charge_15min.csv"), index=False, encoding="utf-8")
        pw.to_csv(os.path.join(C.OUT_POWER, f"dt={ymd}", "power_15min.csv"), index=False, encoding="utf-8")
        print(f"  {date}: 桩侧 {len(pl):,} 行 / 网侧 {len(pw):,} 行 (网侧覆盖 {pw.grid_id.nunique()} 格)")
    print("完成 -> ods/pile, ods/power")


if __name__ == "__main__":
    main()
