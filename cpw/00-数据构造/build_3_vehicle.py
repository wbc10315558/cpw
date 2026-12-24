# -*- coding: utf-8 -*-
"""车侧 15 分钟宽表生成器 (对应 vehicle表结构.json, 8 列)

口径:
  * 活动网格 ~9500 个 (5000 个有桩网格全部包含 + 其余出行热点);
  * 6 种车型, 每车型有独立的日变曲线与空间分布;
  * num_vehicle = 总数, _d=行驶中, _p=停放, _c=充电中 (d+p+c <= num, 其余为未识别);
  * 有桩网格的 _c 显著更高 -> 车/桩/网三表可通过 (grid_id, 时刻) 对账;
  * 缺失: 夜间约 11%、白天约 4.5% 的 (网格,时刻) 整组缺测, 另有少量车型级缺测;
  * 脏数据: 重复行、grid_id 不在主数据中 (用于数据质量实验)。

用法: python build_3_vehicle.py
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C

# 日变曲线 (96 slot, 峰值归一)
def prof_peaks(peaks, base=0.08, width=3.2):
    s = np.full(96, base)
    h = np.arange(96) / 4.0
    for ph, amp, w in peaks:
        dh = np.minimum(np.abs(h - ph), 24 - np.abs(h - ph))
        s += amp * np.exp(-(dh / w) ** 2)
    return s / s.max()

PROF = {
    "出租车": prof_peaks([(8.5, .9, 2.2), (18.0, 1.0, 2.6), (13.0, .5, 3.0)], .30),
    "网约车": prof_peaks([(9.0, .7, 2.4), (18.5, 1.0, 2.8), (22.0, .6, 2.4)], .22),
    "私家车": prof_peaks([(8.0, .8, 1.8), (18.0, 1.0, 2.2)], .45),
    "重型卡车": prof_peaks([(10.0, 1.0, 3.2), (15.0, .8, 3.0)], .05),
    "轻重型卡车": prof_peaks([(9.5, .9, 3.0), (16.0, .7, 3.0)], .10),
    "公交车": prof_peaks([(7.5, 1.0, 2.0), (17.5, .9, 2.2)], .35),
}
TYPE_W = {"出租车": 1.0, "网约车": 1.15, "私家车": 2.2, "重型卡车": 0.22, "轻重型卡车": 0.5, "公交车": 0.35}
PRESENCE = {"出租车": [.88, .45, .12, .04], "网约车": [.92, .55, .18, .07], "私家车": [.99, .99, .98, .97],
            "重型卡车": [.18, .30, .35, .20], "轻重型卡车": [.30, .40, .38, .22], "公交车": [.62, .45, .25, .12]}
DRIVE = {"出租车": .68, "网约车": .62, "私家车": .28, "重型卡车": .55, "轻重型卡车": .5, "公交车": .48}
SOC = {"出租车": (38, 14), "网约车": (33, 13), "私家车": (66, 16), "重型卡车": (52, 14),
       "轻重型卡车": (50, 14), "公交车": (45, 12)}
CHARGE_P = {"出租车": .10, "网约车": .12, "私家车": .05, "重型卡车": .06, "轻重型卡车": .05, "公交车": .08}
CHARGE_P_NIGHT = {"出租车": .05, "网约车": .06, "私家车": .16, "重型卡车": .10, "轻重型卡车": .08, "公交车": .20}

URBAN_SCALE = {1: 46.0, 2: 17.0, 3: 5.2, 4: 1.4}


def main():
    rng = np.random.default_rng(C.SEED + 2)
    g = pd.read_csv(C.GRID_DIM_FILE, dtype={"grid_id": str})
    g = g[["grid_id", "xzq_name", "centroid_x", "centroid_y", "x_row", "y_row"]]
    import build_2_pile as B
    g["urban"] = g["xzq_name"].map(B.URBAN)
    lon, lat = g["centroid_x"].values, g["centroid_y"].values
    grav = np.zeros(len(g))
    for _, clon, clat, w, lam in B.CENTERS:
        grav += w * np.exp(-B.haversine_km(clon, clat, lon, lat) / lam)
    act = g["xzq_name"].map(B.DISTRICT_W).values * grav * rng.uniform(0.7, 1.3, len(g))
    pile_ids = set(pd.read_csv(os.path.join(C.OUT_DIM, "grid_pile_profile.csv"),
                               usecols=["grid_id"], dtype={"grid_id": str})["grid_id"].unique())
    active = g.reset_index(drop=True)                   # 全量 28110 网格 (缺测由 missing 控制)
    a_act = act
    has_pile = active["grid_id"].isin(pile_ids).values
    scale = active["urban"].map(URBAN_SCALE).values * (0.6 + 0.8 * (a_act / a_act.max()))
    print(f"活动网格 {len(active)} (全量, 有桩 {int(has_pile.sum())})")

    urban = active["urban"].values
    n = len(active)
    grid_noise = rng.lognormal(0, 0.35, (n, 96))

    total_rows = 0
    for di, date in enumerate(C.DATES):
        ymd = date.replace("-", "")
        dow = pd.Timestamp(date).dayofweek
        dayf = 1.08 if dow < 5 else 0.92
        rows = []
        for slot in range(96):
            hour = slot // 4
            night = hour < 6 or hour >= 23
            miss_p = C.MISS_VEHICLE_ROW_NIGHT if night else C.MISS_VEHICLE_ROW_DAY
            for vt in C.VEHICLE_TYPES:
                pres = (rng.random(n) < np.array(PRESENCE[vt])[urban - 1])
                if not pres.any():
                    continue
                lam = (TYPE_W[vt] * scale * PROF[vt][slot] * dayf * grid_noise[:, slot])
                if vt == "私家车":
                    lam = np.maximum(lam, 1.6)          # 停放保底, 保证全域覆盖
                num = rng.poisson(np.maximum(lam, 1e-6))
                keep = pres & (num >= 1)
                if rng.random() < miss_p and keep.any():
                    drop = rng.random(keep.sum()) < 0.35
                    idx = np.nonzero(keep)[0][drop]
                    keep[idx] = False
                if not keep.any():
                    continue
                idx = np.nonzero(keep)[0]
                num_k = num[idx]
                drv = np.minimum(np.round(num_k * DRIVE[vt] * rng.uniform(.75, 1.25, len(idx))), num_k)
                rest = num_k - drv
                cp = CHARGE_P_NIGHT[vt] if night else CHARGE_P[vt]
                cp_g = np.where(has_pile[idx], cp * rng.uniform(.7, 1.6, len(idx)), 0.004)
                chg = np.minimum(np.round(rest * cp_g), rest)
                park = rest - chg
                soc = np.clip(rng.normal(SOC[vt][0], SOC[vt][1], len(idx))
                              + (6 if not night else -8) - chg * 0.08, 8, 98)
                t0 = f"{date} {hour:02d}:{(slot % 4) * 15:02d}"
                for k, gi in enumerate(idx):
                    rows.append((t0, active["grid_id"].iloc[gi], vt, float(num_k[k]),
                                 float(drv[k]), float(park[k]), float(chg[k]), round(float(soc[k]), 2)))
        df = pd.DataFrame(rows, columns=["start_time_15min", "grid_id", "vehicle_type",
                                         "num_vehicle", "num_vehicle_d", "num_vehicle_p",
                                         "num_vehicle_c", "avg_soc"])
        # 脏数据: 重复行 + 坏 grid_id
        nd = int(len(df) * C.DIRTY_DUP_VEHICLE)
        if nd:
            df = pd.concat([df, df.sample(nd, random_state=int(rng.integers(1e9)))], ignore_index=True)
        nb = int(len(df) * C.DIRTY_BAD_GRID)
        if nb:
            pos = rng.choice(len(df), nb, replace=False)
            df.loc[pos, "grid_id"] = [f"{rng.integers(300, 999)}_{rng.integers(300, 999)}" for _ in range(nb)]
        out = os.path.join(C.OUT_VEHICLE, f"dt={ymd}")
        os.makedirs(out, exist_ok=True)
        df.to_csv(os.path.join(out, "vehicle_15min.csv"), index=False, encoding="utf-8")
        total_rows += len(df)
        print(f"  {date}: {len(df):,} 行  (充电中占比 {df['num_vehicle_c'].sum() / df['num_vehicle'].sum():.2%},"
              f" 坏grid_id {nb})")
    print(f"车侧宽表合计 {total_rows:,} 行 -> {C.OUT_VEHICLE}")


if __name__ == "__main__":
    main()
