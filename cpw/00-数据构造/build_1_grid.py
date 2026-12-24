# -*- coding: utf-8 -*-
"""网格主数据表生成器 (对应 grid表结构.json, 18 列)

口径:
  * 500m x 500m 网格, 214 列(x_row, 自西向东) x 264 行(y_row, 自北向南);
  * 原点 = 上海行政边界西南角 (120.8568, 30.67559), 覆盖上海陆域范围;
  * 陆域掩膜 = 行政区边界(高德/DataV, GCJ-02) 与 Natural Earth 10m 陆地(外扩约1.1km 近岸带) 求交;
  * 每格与掩膜的相交比例(3x3 子采样)排序, 取前 28110 个 -> 恰好覆盖 49.76%, 海面/边界碎片剔除;
  * 顶点 ln1..la5 为闭合环: 西南 -> 东南 -> 东北 -> 西北 -> 西南;
  * jd_name 因街道级边界无权威公开数据源, 以 "行政区NN片区" 替代 (对每个行政区做中位切割分块);
  * big_grid_id = 10x10 大网格 "行_列"。

用法: python build_1_grid.py (Windows 未装 shapely 时: PYTHONPATH=./_lib)
输出: 01-数据/dim/sh_grid_500m.csv (28110 行)
"""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shapely
from shapely.geometry import shape
from shapely.ops import unary_union
from shapely import STRtree

import config as C

HERE = C.GEO_DIR
OUT = C.GRID_DIM_FILE
STRUCT = os.path.join(C.GEO_DIR, "..", "..", "数据结构对接包", "网格grid_info", "grid表结构.json")
if not os.path.exists(STRUCT):
    STRUCT = os.path.join(C.GEO_DIR, "grid表结构.json")


def meters_per_deg(lat):
    return 111320.0 * math.cos(math.radians(lat)), 110574.0


def load_city():
    with open(os.path.join(HERE, "geo_shanghai_districts.geojson"), encoding="utf-8") as f:
        feats = json.load(f)["features"]
    geoms = [(x["properties"]["name"], shape(x["geometry"])) for x in feats]
    return geoms, unary_union([g for _, g in geoms])


def load_land():
    with open(os.path.join(HERE, "ne_land.json"), encoding="utf-8") as f:
        feats = json.load(f)["features"]
    return unary_union([shape(x["geometry"]) for x in feats])


def median_cut(cells, depth, out):
    """对一格子集合做中位切割, 产出连续矩形片区 (近似街道分块)"""
    if depth == 0 or len(cells) <= 140:
        out.append(cells)
        return
    xs, ys = cells[:, 0], cells[:, 1]
    if xs.max() - xs.min() >= ys.max() - ys.min():
        key, med = xs, np.median(xs)
    else:
        key, med = ys, np.median(ys)
    left = cells[key <= med]
    right = cells[key > med]
    if len(left) == 0 or len(right) == 0:
        out.append(cells)
        return
    median_cut(left, depth - 1, out)
    median_cut(right, depth - 1, out)


def main():
    rng = np.random.default_rng(C.SEED)
    districts, city = load_city()
    land = load_land()
    lon0, lat0 = C.BBOX["lon0"], C.BBOX["lat0"]
    mx, my = meters_per_deg((lat0 + 31.873) / 2)
    dlon, dlat = C.CELL_METERS / mx, C.CELL_METERS / my

    gx = lon0 + (np.arange(C.NCOL) + 0.5) * dlon          # 自西向东
    gy = lat0 + (C.NROW - np.arange(C.NROW) - 0.5) * dlat  # y_row 0 = 最北
    GX, GY = np.meshgrid(gx, gy)

    mask = city.intersection(land.buffer(C.LAND_BUFFER_DEG))
    cnt = np.zeros(GX.shape)
    for a in (-1 / 3, 0, 1 / 3):
        for b in (-1 / 3, 0, 1 / 3):
            cnt += shapely.contains_xy(mask, GX + a * dlon, GY + b * dlat)
    frac = cnt / 9.0

    order = np.argsort(-frac.ravel(), kind="stable")
    keep = np.zeros(frac.size, bool)
    keep[order[: C.N_GRIDS]] = True
    keep = keep.reshape(GX.shape)
    assert keep.sum() == C.N_GRIDS

    # 区县归属: 中心点 within, 否则最近
    tree = STRtree([g for _, g in districts])
    names = [n for n, _ in districts]
    rr, cc = np.nonzero(keep)
    xzq = []
    for r, c in zip(rr, cc):
        i = tree.query(shapely.points(gx[c], gy[r]), predicate="within")
        xzq.append(names[int(i[0])] if len(i) else names[int(tree.nearest(shapely.points(gx[c], gy[r])))])
    xzq = np.array(xzq)

    # 街道归属: 优先用 OSM 街道级真实边界 (streets_polys.json), 否则退化为片区编号
    street_file = os.path.join(HERE, "streets_polys.json")
    if os.path.exists(street_file):
        spolys = [(n, shape(gj)) for n, gj in json.load(open(street_file, encoding="utf-8"))]
        stree = STRtree([g for _, g in spolys])
        snames = [n for n, _ in spolys]
        home = {}                                   # 每个街道的主属行政区 (按相交面积)
        for i, (n, gp) in enumerate(spolys):
            best, ba = None, 0.0
            for k, (dn, dg) in enumerate(districts):
                a = gp.intersection(dg).area
                if a > ba:
                    best, ba = dn, a
            home[i] = best
        pos = 0
        jd = []
        for r, c in zip(rr, cc):
            p = shapely.points(gx[c], gy[r])
            dname = xzq[pos]
            i = stree.query(p, predicate="within")
            cand = [int(k) for k in i if home[int(k)] == dname]
            if not cand:
                dists = [spolys[k][1].distance(p) for k, nm in enumerate(snames) if home[k] == dname]
                cand = [k for k, nm in enumerate(snames) if home[k] == dname][int(np.argmin(dists))]
            jd.append(snames[cand[0] if isinstance(cand, list) else cand])
            pos += 1
        jd = np.array(jd, dtype=object)
        src = "OSM 街道级真实边界 (区-街道一致性已约束)"
    else:
        jd = np.empty(len(xzq), dtype=object)
        cell2pos = {(int(x), int(y)): i for i, (x, y) in enumerate(zip(cc, rr))}
        for dname in np.unique(xzq):
            cells = np.column_stack([cc[xzq == dname], rr[xzq == dname]])
            blocks = []
            median_cut(cells, 4, blocks)
            blocks.sort(key=lambda b: (b[:, 1].min(), b[:, 0].min()))
            for i, b in enumerate(blocks, 1):
                for x, y in b:
                    jd[cell2pos[(int(x), int(y))]] = f"{dname}{i:02d}片区"
        src = "行政区NN片区 (无街道边界文件时的退化方案)"

    rows = []
    for k, (r, c) in enumerate(zip(rr, cc)):
        cx, cy = gx[c], gy[r]
        w, e = cx - dlon / 2, cx + dlon / 2
        s, n = cy - dlat / 2, cy + dlat / 2
        rows.append((
            jd[k], xzq[k],
            round(cx, 6), round(cy, 6),
            int(c), int(r), f"{c}_{r}",
            round(e, 6), round(s, 6), round(e, 6), round(n, 6),
            round(w, 6), round(n, 6), round(w, 6), round(s, 6),
            round(w, 6), round(s, 6),
            f"{c // 10}_{r // 10}",
        ))

    fields = [x["fieldName"] for x in json.load(open(STRUCT, encoding="utf-8"))]
    os.makedirs(C.OUT_DIM, exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        f.write(",".join(fields) + "\n")
        for row in rows:
            f.write(",".join(str(v) for v in row) + "\n")

    print(f"网格主数据: {OUT}")
    print(f"  {len(rows)} 行 x {len(fields)} 列  (掩膜候选 {int((frac>0).sum())} 格, 保留比例 {len(rows)/(C.NCOL*C.NROW):.4f})")
    import collections
    print("  行政区分布:", dict(collections.Counter(xzq).most_common(4)), "...")
    print(f"  纬度范围 {gy.min():.4f}~{gy.max():.4f}  经度范围 {gx.min():.4f}~{gx.max():.4f}")
    print(f"  街道/镇数 {len(set(jd))}  ({src})")


if __name__ == "__main__":
    main()
