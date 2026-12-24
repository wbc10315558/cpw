# -*- coding: utf-8 -*-
"""充电桩静态主数据生成器 (网格 -> 充电站 -> 充电桩)

口径:
  * 恰好 5000 个网格配有充电桩 (N_PILE_GRIDS 固定契约);
  * 选址得分 = 行政区权重 x 多中心引力 (人民广场/徐家汇/张江/临港/崇明城桥等 14 个中心) x 噪声;
  * 每网格 2~60 根桩, 共约 5 万根, 桩型分布随城市化等级变化 (中心城区交流多, 郊区快充多);
  * 产出: dim/station_info.csv, dim/pile_info.csv, dim/grid_pile_profile.csv (网格桩型画像)。

用法: python build_2_pile.py
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C

# 多中心引力模型: (名称, 经度, 纬度, 权重, 影响半径km)
CENTERS = [
    ("人民广场", 121.475, 31.230, 1.00, 6.0), ("徐家汇", 121.437, 31.197, 0.90, 5.0),
    ("五角场", 121.513, 31.304, 0.80, 5.0), ("张江", 121.587, 31.204, 0.85, 6.0),
    ("虹桥", 121.323, 31.195, 0.85, 5.0), ("外高桥", 121.580, 31.350, 0.60, 5.0),
    ("嘉定新城", 121.266, 31.375, 0.50, 6.0), ("安亭", 121.160, 31.290, 0.45, 5.0),
    ("松江新城", 121.224, 31.033, 0.45, 6.0), ("青浦新城", 121.124, 31.150, 0.45, 6.0),
    ("南桥", 121.469, 30.918, 0.40, 6.0), ("金山石化", 121.342, 30.738, 0.35, 5.0),
    ("临港", 121.900, 30.880, 0.50, 5.0), ("崇明城桥", 121.397, 31.623, 0.15, 4.0),
]
DISTRICT_W = {"黄浦区": 1.0, "静安区": 1.0, "虹口区": 1.0, "徐汇区": .95, "长宁区": .95,
              "普陀区": .95, "杨浦区": .95, "浦东新区": .80, "闵行区": .70, "宝山区": .60,
              "嘉定区": .55, "松江区": .40, "青浦区": .35, "奉贤区": .30, "金山区": .25, "崇明区": .06}
URBAN = {"黄浦区": 1, "静安区": 1, "虹口区": 1, "徐汇区": 1, "长宁区": 1, "普陀区": 1, "杨浦区": 1,
         "浦东新区": 2, "闵行区": 2, "宝山区": 2, "嘉定区": 2, "松江区": 3, "青浦区": 3,
         "奉贤区": 3, "金山区": 3, "崇明区": 4}
# 桩型权重 (按城市化等级 1~4), 与 PILE_TYPES 顺序一致
TYPE_W = {
    1: [0.02, 0.02, 0.02, 0.01, 0.50, 0.06, 0.10, 0.12, 0.08, 0.04, 0.02, 0.01],
    2: [0.01, 0.01, 0.02, 0.01, 0.38, 0.06, 0.12, 0.15, 0.13, 0.07, 0.03, 0.01],
    3: [0.01, 0.01, 0.01, 0.00, 0.28, 0.05, 0.12, 0.16, 0.18, 0.12, 0.05, 0.02],
    4: [0.00, 0.01, 0.01, 0.00, 0.30, 0.04, 0.10, 0.14, 0.16, 0.15, 0.06, 0.03],
}


def haversine_km(lon1, lat1, lon2, lat2):
    p = np.pi / 180
    a = (np.sin((lat2 - lat1) * p / 2) ** 2
         + np.cos(lat1 * p) * np.cos(lat2 * p) * np.sin((lon2 - lon1) * p / 2) ** 2)
    return 2 * 6371 * np.arcsin(np.sqrt(a))


# 分区保底配额率: 保证每个行政区都有真实存在的充电设施覆盖 (崇明集中在城桥镇)
QUOTA = {"黄浦区": 1.0, "静安区": 1.0, "虹口区": 1.0, "徐汇区": 1.0, "长宁区": 1.0,
         "普陀区": 1.0, "杨浦区": 1.0, "浦东新区": .25, "闵行区": .25, "宝山区": .22,
         "嘉定区": .25, "松江区": .10, "青浦区": .10, "奉贤区": .08, "金山区": .08, "崇明区": .02}


def main():
    rng = np.random.default_rng(C.SEED + 1)
    g = pd.read_csv(C.GRID_DIM_FILE, dtype={"grid_id": str})
    g["urban"] = g["xzq_name"].map(URBAN)
    lon, lat = g["centroid_x"].values, g["centroid_y"].values

    gravity = np.zeros(len(g))
    for _, clon, clat, w, lam in CENTERS:
        d = haversine_km(clon, clat, lon, lat)
        gravity += w * np.exp(-d / lam)
    score = g["xzq_name"].map(DISTRICT_W).values * gravity * rng.uniform(0.75, 1.25, len(g))
    g["pile_score"] = score

    g["quota"] = (g["xzq_name"].map(QUOTA).fillna(0) * g.groupby("xzq_name")["grid_id"].transform("size")).apply(np.ceil)
    forced = (g.sort_values("pile_score", ascending=False)
                .groupby("xzq_name", group_keys=False).head(1000))          # 候选池
    picked = set()
    for name, k in g.groupby("xzq_name")["quota"].first().items():
        sub = g[(g.xzq_name == name)].nlargest(int(k), "pile_score")
        picked.update(sub["grid_id"])
    rest = g[~g.grid_id.isin(picked)].nlargest(C.N_PILE_GRIDS - len(picked), "pile_score")
    top = g[g.grid_id.isin(picked) | g.grid_id.isin(set(rest.grid_id))].reset_index(drop=True)
    assert len(top) == C.N_PILE_GRIDS, len(top)
    s = top["pile_score"].values
    sn = (s - s.min()) / (s.max() - s.min())
    n_piles = np.clip(4 + np.round(sn ** 1.4 * 46 + rng.normal(0, 3, len(top))), 2, 60).astype(int)
    top["n_piles"] = n_piles
    print(f"充电桩网格 {len(top)} 个, 桩总数 {n_piles.sum()}, "
          f"均值 {n_piles.mean():.1f}, 中心城区占比 "
          f"{(top['urban'] == 1).mean():.1%}")

    # ---- 桩型画像 (静态 12 桩型 x 4 指标中的 t; 其余 o/f/p 在时序表里) ----
    prof_rows = []
    for i, row in top.iterrows():
        w = np.array(TYPE_W[row["urban"]])
        w = w / w.sum()
        cnt = rng.multinomial(row["n_piles"], w)
        has_swap = rng.random() < 0.08
        for t, ptype in zip(cnt, C.PILE_TYPES):
            if t == 0:
                continue
            prof_rows.append((row["grid_id"], ptype, int(t),
                              1 if (ptype.startswith("v2g") or ptype == "dc_inf") and has_swap else 0))
    prof = pd.DataFrame(prof_rows, columns=["grid_id", "pile_type", "pile_cnt", "swap_station"])
    prof.to_csv(os.path.join(C.OUT_DIM, "grid_pile_profile.csv"), index=False, encoding="utf-8")

    # ---- 充电站 ----
    st_rows, pl_rows = [], []
    sid, pid = 0, 0
    for i, row in top.iterrows():
        n_st = int(min(np.clip(rng.poisson(1.4) + 1, 1, 4), row["n_piles"]))
        cut = np.sort(rng.choice(np.arange(1, row["n_piles"]), n_st - 1, replace=False)) if n_st > 1 else []
        chunks = np.split(np.arange(row["n_piles"]), cut)
        for k, chunk in enumerate(chunks, 1):
            sid += 1
            sub = prof[prof["grid_id"] == row["grid_id"]]
            kw = sum(C.PILE_RATED_KW[t] * c for t, c in zip(sub["pile_type"], sub["pile_cnt"])) / max(1, len(chunks))
            st_rows.append((f"ST{sid:06d}", f"{row['jd_name']}充电站{k:02d}", row["grid_id"],
                            row["xzq_name"], C.OPERATORS[int(rng.integers(len(C.OPERATORS)))],
                            len(chunk), int(round(kw)), int(rng.integers(2019, 2027)),
                            int(rng.random() < 0.35)))
            types = sub["pile_type"].values if len(sub) else ["ac"]
            cnts = sub["pile_cnt"].values if len(sub) else [1]
            for j in chunk:
                pid += 1
                pt = types[int(rng.choice(len(types), p=cnts / cnts.sum()))] if len(sub) else "ac"
                pl_rows.append((f"CP{pid:07d}", f"ST{sid:06d}", row["grid_id"], pt,
                                C.PILE_RATED_KW[pt],
                                C.OPERATORS[int(rng.integers(len(C.OPERATORS)))],
                                int(rng.integers(2019, 2027)),
                                "正常" if rng.random() > 0.03 else rng.choice(["检修", "离线", "故障"])))
    st = pd.DataFrame(st_rows, columns=["station_id", "station_name", "grid_id", "xzq_name",
                                        "operator", "pile_cnt", "total_power_kw", "build_year", "v2g_capable"])
    pl = pd.DataFrame(pl_rows, columns=["pile_id", "station_id", "grid_id", "pile_type",
                                        "rated_power_kw", "operator", "build_year", "status"])
    st.to_csv(os.path.join(C.OUT_DIM, "station_info.csv"), index=False, encoding="utf-8")
    pl.to_csv(os.path.join(C.OUT_DIM, "pile_info.csv"), index=False, encoding="utf-8")
    print(f"充电站 {len(st)} 座 -> dim/station_info.csv")
    print(f"充电桩 {len(pl)} 根 -> dim/pile_info.csv  (状态分布: {dict(pl['status'].value_counts())})")
    print(f"网格桩型画像 {len(prof)} 行 -> dim/grid_pile_profile.csv")


if __name__ == "__main__":
    main()
