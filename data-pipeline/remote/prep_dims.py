#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build pipeline dim CSVs from generator dims (server-side, runtime python 3.10 + pandas).

Outputs: /data/cpw/dim/<name>/<name>.csv  (also copied to /data/cpw/dim/<name>.csv)
- dim_grid, dim_district, dim_street, dim_pile_info, dim_station_info,
  dim_pile_profile, dim_pile_type, dim_operator, dim_date, dim_slot
Deterministic: street_code = S001..S226 sorted by (xzq_name, jd_name) ascending (Unicode code point).
"""
import json, os, shutil
import pandas as pd

SRC = "/data/src/cpw/01-数据/dim"
OUT = "/data/cpw/dim"
os.makedirs(OUT, exist_ok=True)

DATES = ["2026-09-01", "2026-09-02", "2026-09-03", "2026-09-04", "2026-09-05", "2026-09-06", "2026-09-07"]
PILE_ORDER = ["ac", "dc_30", "v2g_30", "dc_60", "v2g_60", "dc_120", "v2g_120", "v2g_inf", "dc_250", "dc_480", "dc_inf", "dc_1k"]
GROUP = {"ac": "ac", "dc_30": "dc", "dc_60": "dc", "dc_120": "dc", "dc_250": "dc", "dc_480": "dc", "dc_1k": "dc",
         "v2g_30": "v2g", "v2g_60": "v2g", "v2g_120": "v2g", "v2g_inf": "unlimited", "dc_inf": "unlimited"}
RATED = {"ac": 7, "dc_30": 30, "v2g_30": 30, "dc_60": 60, "v2g_60": 60, "dc_120": 120, "v2g_120": 120,
         "v2g_inf": 150, "dc_250": 250, "dc_480": 480, "dc_inf": 600, "dc_1k": 1000}
OPERATORS = ["国网电动", "特来电", "星星充电", "云快充", "小桔充电", "蔚来的"]
SUBURBAN = {"青浦区", "松江区", "奉贤区", "金山区", "崇明区"}
ADCODE = {"黄浦区": "310101", "徐汇区": "310104", "长宁区": "310105", "静安区": "310106", "普陀区": "310107",
          "虹口区": "310109", "杨浦区": "310110", "闵行区": "310112", "宝山区": "310113", "嘉定区": "310114",
          "浦东新区": "310115", "金山区": "310116", "松江区": "310117", "青浦区": "310118", "奉贤区": "310120",
          "崇明区": "310151"}
WEEKDAY = {"2026-09-01": "周二", "2026-09-02": "周三", "2026-09-03": "周四", "2026-09-04": "周五",
           "2026-09-05": "周六", "2026-09-06": "周日", "2026-09-07": "周一"}


def save(name, df, cols):
    df = df[cols].copy()
    d = os.path.join(OUT, name)
    os.makedirs(d, exist_ok=True)
    fp = os.path.join(d, name + ".csv")
    df.to_csv(fp, index=False, encoding="utf-8", lineterminator="\n")
    shutil.copyfile(fp, os.path.join(OUT, name + ".csv"))
    return fp


g = pd.read_csv(os.path.join(SRC, "sh_grid_500m.csv"), dtype={"grid_id": str, "jd_name": str, "xzq_name": str, "big_grid_id": str})
assert len(g) == 28110 and g.grid_id.is_unique

# street dimension: sorted (xzq_name, jd_name), stable S001..S226
pairs = sorted(set(zip(g["xzq_name"].tolist(), g["jd_name"].tolist())))
assert len(pairs) == 226, len(pairs)
code = {p: f"S{i:03d}" for i, p in enumerate(pairs, 1)}
g["street_code"] = [code[(x, j)] for x, j in zip(g["xzq_name"], g["jd_name"])]
dim_grid = pd.DataFrame({
    "grid_id": g["grid_id"], "xzq_name": g["xzq_name"], "jd_name": g["jd_name"], "street_code": g["street_code"],
    "lon": g["centroid_x"], "lat": g["centroid_y"], "x_row": g["x_row"].astype(int), "y_row": g["y_row"].astype(int),
    "big_grid_id": g["big_grid_id"]})

pile = pd.read_csv(os.path.join(SRC, "pile_info.csv"), dtype={"pile_id": str, "station_id": str, "grid_id": str,
                                                               "pile_type": str, "operator": str, "status": str})
station = pd.read_csv(os.path.join(SRC, "station_info.csv"), dtype={"station_id": str, "grid_id": str, "xzq_name": str,
                                                                     "operator": str, "station_name": str})
prof = pd.read_csv(os.path.join(SRC, "grid_pile_profile.csv"), dtype={"grid_id": str, "pile_type": str})
assert len(pile) == 56708 and len(station) == 11401, (len(pile), len(station))
assert len(prof) == 24416 and int(prof["pile_cnt"].sum()) == 56708 and prof["grid_id"].nunique() == 5000, (len(prof), prof["pile_cnt"].sum())

# grid -> street_code / xzq
gm = g.set_index("grid_id")[["street_code", "xzq_name", "jd_name"]]
assert pile["grid_id"].isin(gm.index).all(), "pile grid not in dim_grid"
pile_street = gm.loc[pile["grid_id"], "street_code"].values
pile_xzq = gm.loc[pile["grid_id"], "xzq_name"].values

# dim_street
gs = g.groupby(["street_code", "jd_name", "xzq_name"], as_index=False).size().rename(columns={"size": "grid_cnt"})
pc = pd.DataFrame({"street_code": pile_street, "rated_power_kw": pile["rated_power_kw"].astype(float)}).groupby("street_code", as_index=False).agg(pile_cnt=("rated_power_kw", "size"), capacity_kw=("rated_power_kw", "sum"))
gs = gs.merge(pc, on="street_code", how="left")
gs["pile_cnt"] = gs["pile_cnt"].fillna(0).astype(int)
dim_street = gs.rename(columns={"jd_name": "street"})[["street_code", "street", "xzq_name", "grid_cnt", "pile_cnt"]]
dim_street = dim_street.sort_values("street_code").reset_index(drop=True)

# dim_district
gd = g.groupby("xzq_name", as_index=False).agg(grid_cnt=("grid_id", "size"), street_cnt=("street_code", "nunique"))
assert set(gd["xzq_name"]) == set(ADCODE), set(gd["xzq_name"]) ^ set(ADCODE)
dim_district = pd.DataFrame({
    "xzq_name": gd["xzq_name"], "adcode": gd["xzq_name"].map(ADCODE),
    "is_suburban": gd["xzq_name"].map(lambda x: 1 if x in SUBURBAN else 0),
    "grid_cnt": gd["grid_cnt"].astype(int), "street_cnt": gd["street_cnt"].astype(int)})

dim_pile_type = pd.DataFrame({
    "pile_type": PILE_ORDER, "label": PILE_ORDER, "group_key": [GROUP[t] for t in PILE_ORDER],
    "rated_power_kw": [RATED[t] for t in PILE_ORDER], "sort_order": list(range(1, 13))})
dim_operator = pd.DataFrame({"operator": OPERATORS, "sort_order": list(range(1, 7))})
dim_date = pd.DataFrame({
    "dt": DATES, "ymd": [d.replace("-", "") for d in DATES], "weekday": [WEEKDAY[d] for d in DATES],
    "is_weekend": [1 if d in ("2026-09-05", "2026-09-06") else 0 for d in DATES],
    "is_fault_day": [1 if d == "2026-09-07" else 0 for d in DATES]})
slots = list(range(1, 97))
dim_slot = pd.DataFrame({"slot": slots, "time_str": [f"{(s-1)//4:02d}:{((s-1)%4)*15:02d}" for s in slots]})

save("dim_grid", dim_grid, ["grid_id", "xzq_name", "jd_name", "street_code", "lon", "lat", "x_row", "y_row", "big_grid_id"])
save("dim_district", dim_district, ["xzq_name", "adcode", "is_suburban", "grid_cnt", "street_cnt"])
save("dim_street", dim_street, ["street_code", "street", "xzq_name", "grid_cnt", "pile_cnt"])
save("dim_pile_info", pile, ["pile_id", "station_id", "grid_id", "pile_type", "rated_power_kw", "operator", "build_year", "status"])
save("dim_station_info", station, ["station_id", "station_name", "grid_id", "xzq_name", "operator", "pile_cnt", "total_power_kw", "build_year", "v2g_capable"])
save("dim_pile_profile", prof, ["grid_id", "pile_type", "pile_cnt", "swap_station"])
save("dim_pile_type", dim_pile_type, ["pile_type", "label", "group_key", "rated_power_kw", "sort_order"])
save("dim_operator", dim_operator, ["operator", "sort_order"])
save("dim_date", dim_date, ["dt", "ymd", "weekday", "is_weekend", "is_fault_day"])
save("dim_slot", dim_slot, ["slot", "time_str"])

summary = {
    "dim_grid": len(dim_grid), "dim_district": len(dim_district), "dim_street": len(dim_street),
    "dim_pile_info": len(pile), "dim_station_info": len(station), "dim_pile_profile": len(prof),
    "dim_pile_type": len(dim_pile_type), "dim_operator": len(dim_operator), "dim_date": len(dim_date), "dim_slot": len(dim_slot),
    "piles_normal": int((pile["status"] == "正常").sum()),
    "capacity_total_kw": float(pile["rated_power_kw"].sum()),
    "capacity_normal_kw": float(pile.loc[pile["status"] == "正常", "rated_power_kw"].sum()),
    "pile_grids": int(pile["grid_id"].nunique()), "station_pile_sum": int(station["pile_cnt"].sum()),
    "street_pile_sum": int(dim_street["pile_cnt"].sum()),
    "xzq": dim_district["xzq_name"].tolist(),
    "street_first": dim_street.head(3).to_dict("records"), "street_last": dim_street.tail(2).to_dict("records"),
    "pile_types": dim_pile_type.to_dict("records"),
    "xingzheng": g["xzq_name"].unique().tolist(),
}
with open("/data/cpw/logs/prep_dims.json", "w", encoding="utf-8") as f:
    json.dump(summary, f, ensure_ascii=False, indent=1)
print(json.dumps({k: v for k, v in summary.items() if k not in ("pile_types", "xingzheng")}, ensure_ascii=False, indent=1))
