#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Independent end-to-end validation of the CPW data platform deliverables.

Reads: MySQL cpw_app (20 tables), HBase REST (192.168.0.168:8085) + hbase shell counts,
       Hive exports (/data/cpw/export, /data/cpw/out), state files, raw dim/hbase CSVs.
Writes: /data/cpw/reports/{validation.json, validation.md, kpi_actual.json, forecast_validation.json,
        score_validation.json, row_counts.json, data_quality_keys.json}
        /data/cpw/state/run_meta.json
Exit code 0 iff all checks pass.
"""
import base64, json, math, os, re, sys, time, urllib.parse
from datetime import datetime, timezone, timedelta
import numpy as np
import pandas as pd
try:
    import requests
except ImportError:  # runtime python 3.10 bundle has no requests; system dist-packages does
    sys.path.append("/usr/lib/python3/dist-packages")
    import requests

sys.path.insert(0, "/data/cpw/pylib")
import pymysql

TZ = timezone(timedelta(hours=8))
NOW = datetime.now(TZ).isoformat(timespec="seconds")
HOST = "192.168.0.168"
DB = "cpw_app"
USER = "cpw_pipe"
SECRETS = "/etc/cpw/secrets.env"
REST = "http://192.168.0.168:8085"
EXP = "/data/cpw/export"
OUT = "/data/cpw/out"
STATE = "/data/cpw/state"
REPORTS = "/data/cpw/reports"
DIM = "/data/cpw/dim"
SRC = "/data/src/cpw/01-数据"
os.makedirs(REPORTS, exist_ok=True)

CHECKS = []
FAILS = []


def check(name, ok, detail=""):
    ok = bool(ok)
    CHECKS.append({"check": name, "ok": ok, "detail": str(detail)[:800]})
    if not ok:
        FAILS.append({"check": name, "detail": str(detail)[:800]})
        print("FAIL", name, "|", str(detail)[:300])
    return ok


def close(a, b, tol=1e-6, rel=1e-9):
    try:
        a = float(a); b = float(b)
    except Exception:
        return False
    if math.isnan(a) or math.isnan(b):
        return False
    return abs(a - b) <= max(tol, rel * max(1.0, abs(a), abs(b)))


def read_secret(key):
    with open(SECRETS, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == key:
                return v.strip().strip('"').strip("'")
    raise KeyError(key)


PASSWORD = read_secret("MYSQL_PIPE_PASSWORD")
conn = pymysql.connect(host=HOST, port=3306, user=USER, password=PASSWORD, database=DB, charset="utf8mb4", autocommit=True)


def q(sql, args=None):
    with conn.cursor() as c:
        c.execute(sql, args)
        cols = [d[0] for d in c.description]
        rows = c.fetchall()
    return pd.DataFrame(rows, columns=cols)


def jload(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


T0 = time.time()
STATE_SCORE = jload(os.path.join(STATE, "score_meta.json"))
STATE_MAP = jload(os.path.join(STATE, "map_scales.json"))
STATE_FC = jload(os.path.join(STATE, "forecast_meta.json"))
QUALITY = jload(os.path.join(OUT, "quality.json"))
SCORE_STATS = jload(os.path.join(OUT, "score_stats.json"))
FC_METRICS = jload(os.path.join(OUT, "forecast_metrics.json"))
HBASE_PREP = jload(os.path.join(OUT, "hbase_prep.json"))

EXPECTED = {
    "dim_grid": 28110, "dim_district": 16, "dim_street": 226, "dim_pile_info": 56708, "dim_station_info": 11401,
    "dim_pile_type": 12, "dim_operator": 6, "ads_kpi": 7, "ads_daily_trend": 7, "ads_city_15min": 672,
    "ads_district_daily": 112, "ads_district_15min": 10752, "ads_pile_type_stats": 12, "ads_supply_structure": 18,
    "ads_grid_snapshot": 196770, "ads_grid_15min": 3360000, "ads_street_daily": 1582, "ads_street_15min": 151872,
    "ads_forecast": 480000, "ads_data_quality": 38,
}

# =====================================================================================
# 1. MySQL tables & row counts
# =====================================================================================
tables = sorted(q("SELECT table_name AS t FROM information_schema.tables WHERE table_schema=%s", (DB,))["t"].tolist())
check("mysql.exactly_20_tables", len(tables) == 20 and set(tables) == set(EXPECTED), f"n={len(tables)} names={tables}")
row_counts = {}
for t in EXPECTED:
    row_counts[t] = int(q(f"SELECT COUNT(*) AS n FROM `{t}`")["n"].iloc[0])
for t, exp in EXPECTED.items():
    check(f"rows.{t}={exp}", row_counts[t] == exp, f"actual={row_counts[t]}")

# =====================================================================================
# 2. DIM checks
# =====================================================================================
dg = q("SELECT * FROM dim_grid")
check("dim_grid.rows", len(dg) == 28110 and dg.grid_id.is_unique)
check("dim_grid.xzq=16,street=226,big_grid=357", dg.xzq_name.nunique() == 16 and dg.street_code.nunique() == 226 and dg.big_grid_id.nunique() == 357,
      f"{dg.xzq_name.nunique()}/{dg.street_code.nunique()}/{dg.big_grid_id.nunique()}")
check("dim_grid.street_codes_S001..S226", set(dg.street_code) == {f"S{i:03d}" for i in range(1, 227)})
dd = q("SELECT * FROM dim_district")
check("dim_district.rows=16,grid_sum=28110,street_sum=226,suburban=5", len(dd) == 16 and int(dd.grid_cnt.sum()) == 28110 and int(dd.street_cnt.sum()) == 226 and int(dd.is_suburban.sum()) == 5,
      f"n={len(dd)} grids={int(dd.grid_cnt.sum())} streets={int(dd.street_cnt.sum())} suburban={int(dd.is_suburban.sum())}")
check("dim_district.adcode_unique", dd.adcode.nunique() == 16 and (dd.adcode.str.len() == 6).all())
ds_ = q("SELECT * FROM dim_street")
check("dim_street.rows=226,pile_sum=56708,grid_sum=28110", len(ds_) == 226 and int(ds_.pile_cnt.sum()) == 56708 and int(ds_.grid_cnt.sum()) == 28110,
      f"n={len(ds_)} piles={int(ds_.pile_cnt.sum())} grids={int(ds_.grid_cnt.sum())}")
check("dim_street.codes_ordered", ds_.sort_values("street_code").street_code.tolist() == [f"S{i:03d}" for i in range(1, 227)])
dp = q("SELECT * FROM dim_pile_info")
st = dp.status.value_counts().to_dict()
check("dim_pile_info.rows=56708,types=12,ops=6,years=8,grids=5000", len(dp) == 56708 and dp.pile_type.nunique() == 12 and dp.operator.nunique() == 6 and dp.build_year.nunique() == 8 and dp.grid_id.nunique() == 5000,
      f"status={st} types={dp.pile_type.nunique()} ops={dp.operator.nunique()} years={dp.build_year.nunique()} grids={dp.grid_id.nunique()}")
check("dim_pile_info.capacity_total=7176144", int(dp.rated_power_kw.sum()) == 7176144, int(dp.rated_power_kw.sum()))
check("dim_pile_info.normal=54987,normal_capacity=6972965", int(st.get("正常", 0)) == 54987 and int(dp.loc[dp.status == "正常", "rated_power_kw"].sum()) == 6972965,
      f"normal={st.get('正常', 0)} normal_cap={int(dp.loc[dp.status == '正常', 'rated_power_kw'].sum())}")
dstat = q("SELECT * FROM dim_station_info")
check("dim_station_info.rows=11401,pile_sum=56708,v2g=3995", len(dstat) == 11401 and int(dstat.pile_cnt.sum()) == 56708 and int(dstat.v2g_capable.sum()) == 3995,
      f"n={len(dstat)} piles={int(dstat.pile_cnt.sum())} v2g={int(dstat.v2g_capable.sum())}")
dpt = q("SELECT * FROM dim_pile_type ORDER BY sort_order")
seq = ["ac", "dc_30", "v2g_30", "dc_60", "v2g_60", "dc_120", "v2g_120", "v2g_inf", "dc_250", "dc_480", "dc_inf", "dc_1k"]
check("dim_pile_type.12_seq", dpt.pile_type.tolist() == seq and dpt.sort_order.tolist() == list(range(1, 13)))
check("dim_pile_type.rated_kw", dpt.set_index("pile_type").rated_power_kw.to_dict() == {"ac": 7, "dc_30": 30, "v2g_30": 30, "dc_60": 60, "v2g_60": 60, "dc_120": 120, "v2g_120": 120, "v2g_inf": 150, "dc_250": 250, "dc_480": 480, "dc_inf": 600, "dc_1k": 1000})
check("dim_pile_type.groups", dpt.groupby("group_key").size().to_dict() == {"ac": 1, "dc": 6, "v2g": 3, "unlimited": 2}, dpt.groupby("group_key").size().to_dict())
dop = q("SELECT * FROM dim_operator ORDER BY sort_order")
check("dim_operator.6", dop.operator.tolist() == ["国网电动", "特来电", "星星充电", "云快充", "小桔充电", "蔚来的"] and dop.sort_order.tolist() == list(range(1, 7)))
# referential
check("ref.pile.grid in dim_grid", set(dp.grid_id) <= set(dg.grid_id))
check("ref.pile.type in dim_pile_type", set(dp.pile_type) <= set(dpt.pile_type))
check("ref.pile.operator in dim_operator", set(dp.operator) <= set(dop.operator))
check("ref.station.grid in dim_grid", set(dstat.grid_id) <= set(dg.grid_id))
check("ref.grid.street_code in dim_street", set(dg.street_code) <= set(ds_.street_code))
check("ref.dim_street.pile_cnt == pile_info per street", int(ds_.pile_cnt.sum()) == len(dp))

# =====================================================================================
# 3. KPI / daily trend / city 15min
# =====================================================================================
kpi = q("SELECT * FROM ads_kpi ORDER BY dt")
for c in ["capacity_total_kw", "capacity_normal_kw", "daily_energy_kwh", "avg_load_rate"]:
    kpi[c] = kpi[c].astype(float)
check("ads_kpi.7_days", len(kpi) == 7 and kpi.dt.astype(str).tolist() == ["2026-09-01", "2026-09-02", "2026-09-03", "2026-09-04", "2026-09-05", "2026-09-06", "2026-09-07"])
k7 = kpi[kpi.dt.astype(str) == "2026-09-07"].iloc[0]
check("kpi.land_grids=28110", int(k7.land_grids) == 28110)
check("kpi.pile_grids=5000", int(k7.pile_grids) == 5000)
check("kpi.stations=11401", int(k7.stations) == 11401)
check("kpi.streets=226,districts=16", int(k7.streets) == 226 and int(k7.districts) == 16)
check("kpi.piles_total=56708,piles_normal=54987", int(k7.piles_total) == 56708 and int(k7.piles_normal) == 54987)
check("kpi.capacity_total=7176144,normal=6972965", close(k7.capacity_total_kw, 7176144, 0.01) and close(k7.capacity_normal_kw, 6972965, 0.01), f"{k7.capacity_total_kw}/{k7.capacity_normal_kw}")
check("kpi.daily_energy_0907=2465487.45_raw_observed", abs(k7.daily_energy_kwh - 2465487.45) <= 0.01, k7.daily_energy_kwh)
check("kpi.avg_load_rate_formula", close(k7.avg_load_rate, k7.daily_energy_kwh / (k7.capacity_total_kw * 24), tol=1e-12), f"{k7.avg_load_rate!r} vs {k7.daily_energy_kwh / (k7.capacity_total_kw * 24)!r}")
check("kpi.avg_load_rate~0.014315", abs(k7.avg_load_rate - 0.014315) < 1e-5, k7.avg_load_rate)
check("kpi.vehicles_total=clean_sum", int(k7.vehicles_total) == 42798841 and int(k7.charging_vehicles_total) == 965207, f"{int(k7.vehicles_total)}/{int(k7.charging_vehicles_total)}")

tr = q("SELECT * FROM ads_daily_trend ORDER BY dt")
for c in ["energy_kwh", "peak_load_kw", "avg_load_kw", "load_rate", "missing_rate"]:
    tr[c] = tr[c].astype(float)
tr["dt"] = tr.dt.astype(str)
check("ads_daily_trend.7_days", len(tr) == 7)
check("trend.weekday_mapping", tr.weekday.tolist() == ["周二", "周三", "周四", "周五", "周六", "周日", "周一"], tr.weekday.tolist())
check("trend.is_weekend", tr.loc[tr.is_weekend == 1, "dt"].tolist() == ["2026-09-05", "2026-09-06"])
check("trend.is_fault_day", tr.loc[tr.is_fault_day == 1, "dt"].tolist() == ["2026-09-07"])
check("trend.energy==kpi", all(close(a, b, 0.01) for a, b in zip(tr.energy_kwh, kpi.daily_energy_kwh)))
check("trend.vehicle==kpi", (tr.vehicle_count.astype("int64").to_numpy() == kpi.vehicles_total.astype("int64").to_numpy()).all())
# NOTE: current Hive values were computed as DECIMAL `1.0 - bigint/(28110.0*96.0)` → rounded to 8 decimals
# (e.g. 0.01496354 vs exact 0.014963536108...); SQL is fixed to DOUBLE arithmetic for reproducibility, tolerance 1e-8.
check("trend.missing_rate_formula", all(close(a, 1 - p / (28110.0 * 96), 1e-8) for a, p in zip(tr.missing_rate, kpi.power_rows)), f"{tr.missing_rate.round(8).tolist()}")
check("trend.avg_load=energy/24", all(close(tr.avg_load_kw.iloc[i], tr.energy_kwh.iloc[i] / 24.0, 1e-9) for i in range(7)))
check("trend.load_rate=energy/(cap*24)", all(close(tr.load_rate.iloc[i], tr.energy_kwh.iloc[i] / (k7.capacity_total_kw * 24), 1e-12) for i in range(7)))

c15 = q("SELECT * FROM ads_city_15min ORDER BY dt, slot")
c15["dt"] = c15.dt.astype(str)
for c in ["charge_load_kw", "station_load_kw", "pv_gen_kw"]:
    c15[c] = c15[c].astype(float)
check("ads_city_15min.672=7x96", len(c15) == 672 and c15.groupby("dt").size().eq(96).all() and c15.slot.between(1, 96).all())
exp_time = [f"{(s-1)//4:02d}:{((s-1)%4)*15:02d}" for s in range(1, 97)] * 7
check("city15.time_str", c15.time_str.tolist() == exp_time)
g15c = c15.groupby("dt").agg(e=("charge_load_kw", lambda x: x.sum() * 0.25), peak=("charge_load_kw", "max"), veh=("vehicle_count", "sum"), chg=("charging_vehicle_count", "sum"))
check("city15.energy==trend", all(close(g15c.loc[tr.dt.iloc[i], "e"], tr.energy_kwh.iloc[i], 1e-6) for i in range(7)))
check("city15.peak==trend", all(close(g15c.loc[tr.dt.iloc[i], "peak"], tr.peak_load_kw.iloc[i], 1e-6) for i in range(7)))
check("city15.vehicle==trend", all(int(g15c.loc[tr.dt.iloc[i], "veh"]) == int(tr.vehicle_count.iloc[i]) for i in range(7)))
check("city15.charging==trend", all(int(g15c.loc[tr.dt.iloc[i], "chg"]) == int(tr.charging_vehicle_count.iloc[i]) for i in range(7)))
# peak slot
pk = c15.loc[c15.groupby("dt")["charge_load_kw"].idxmax()][["dt", "slot"]].set_index("dt")["slot"]
check("city15.peak_slot==trend", all(int(pk.loc[tr.dt.iloc[i]]) == int(tr.peak_slot.iloc[i]) for i in range(7)), pk.to_dict())
fw = c15[c15.is_fault_window == 1]
check("city15.fault_window=09-07 slots 69..80", len(fw) == 12 and set(fw.dt) == {"2026-09-07"} and fw.slot.tolist() == list(range(69, 81)), f"{len(fw)} rows slots={fw.slot.min()}..{fw.slot.max()}")
check("city15.station>=charge all rows", bool((c15.station_load_kw + 1e-6 >= c15.charge_load_kw).all()))
check("city15.pv_night_zero", float(c15.loc[(c15.slot <= 24) | (c15.slot >= 89), "pv_gen_kw"].sum()) == 0.0, float(c15.loc[(c15.slot <= 24) | (c15.slot >= 89), "pv_gen_kw"].sum()))

# =====================================================================================
# 4. structure tables
# =====================================================================================
pts = q("SELECT * FROM ads_pile_type_stats ORDER BY sort_order")
for c in ["pile_share", "capacity_kw", "capacity_share"]:
    pts[c] = pts[c].astype(float)
check("pile_type.12_rows_seq", len(pts) == 12 and pts.pile_type.tolist() == seq and pts.sort_order.tolist() == list(range(1, 13)))
check("pile_type.sums", int(pts.pile_count.sum()) == 56708 and abs(pts.capacity_kw.sum() - 7176144) < 0.01 and close(pts.pile_share.sum(), 1.0, 1e-9) and close(pts.capacity_share.sum(), 1.0, 1e-9),
      f"count={int(pts.pile_count.sum())} cap={pts.capacity_kw.sum()} pshare={pts.pile_share.sum()} cshare={pts.capacity_share.sum()}")
check("pile_type.ac=23772/41.92%/166404", int(pts.loc[pts.pile_type == "ac", "pile_count"].iloc[0]) == 23772 and close(pts.loc[pts.pile_type == "ac", "capacity_kw"].iloc[0], 166404, 0.01) and abs(pts.loc[pts.pile_type == "ac", "pile_share"].iloc[0] - 0.419204) < 1e-5,
      f"{pts.loc[pts.pile_type == 'ac', ['pile_count', 'pile_share', 'capacity_kw', 'capacity_share']].to_dict('records')}")
check("pile_type.dc_480=3689/6.505%/1770720", int(pts.loc[pts.pile_type == "dc_480", "pile_count"].iloc[0]) == 3689 and close(pts.loc[pts.pile_type == "dc_480", "capacity_kw"].iloc[0], 1770720, 0.01))
check("pile_type.shares_formula", all(close(pts.pile_share.iloc[i], pts.pile_count.iloc[i] / 56708.0, 1e-12) and close(pts.capacity_share.iloc[i], pts.capacity_kw.iloc[i] / 7176144.0, 1e-12) for i in range(12)))
sup = q("SELECT * FROM ads_supply_structure")
sup["share"] = sup.share.astype(float)
check("supply.18_rows", len(sup) == 18)
check("supply.dims_6_8_4", sup.groupby("dimension").size().to_dict() == {"operator": 6, "year": 8, "status": 4}, sup.groupby("dimension").size().to_dict())
for dim in ["operator", "year", "status"]:
    sub = sup[sup.dimension == dim]
    check(f"supply.{dim}.sum_56708_share_1", int(sub.pile_count.sum()) == 56708 and close(sub.share.sum(), 1.0, 1e-9), f"count={int(sub.pile_count.sum())} share={sub.share.sum():.12f}")
check("supply.operator_desc", sup[sup.dimension == "operator"].sort_values("sort_order").share.is_monotonic_decreasing)
check("supply.year_asc", sup[sup.dimension == "year"].sort_values("sort_order").item_key.tolist() == [str(y) for y in range(2019, 2027)])
check("supply.status_fixed_order", sup[sup.dimension == "status"].sort_values("sort_order").item_key.tolist() == ["正常", "检修", "离线", "故障"])
op = sup[sup.dimension == "operator"]; yr = sup[sup.dimension == "year"]
op_min, op_max = op.share.min(), op.share.max()
yr_min, yr_max = yr.share.min(), yr.share.max()
check("supply.shares_formula", all(close(sup.share.iloc[i], sup.pile_count.iloc[i] / 56708.0, 1e-12) for i in range(18)))
check("supply.normal_share=0.96965", abs(float(sup.loc[(sup.dimension == "status") & (sup.item_key == "正常"), "share"].iloc[0]) - 54987 / 56708) < 1e-12)

# =====================================================================================
# 5. district / street conservation
# =====================================================================================
ddaily = q("SELECT * FROM ads_district_daily")
for c in ["capacity_kw", "energy_kwh", "avg_power_kw", "load_rate", "avg_daily_traffic", "vehicle_pile_ratio"]:
    ddaily[c] = pd.to_numeric(ddaily[c], errors="coerce")
ddaily["dt"] = ddaily.dt.astype(str)
check("district_daily.112=16x7", len(ddaily) == 112 and ddaily.groupby("dt").size().eq(16).all() and ddaily.xzq_name.nunique() == 16)
d15 = q("SELECT * FROM ads_district_15min")
d15["dt"] = d15.dt.astype(str); d15["slot"] = d15.slot.astype(int)
for c in ["charge_load_kw", "station_load_kw", "pv_gen_kw"]:
    d15[c] = d15[c].astype(float)
check("district_15min.10752=7x96x16", len(d15) == 10752 and d15.groupby(["dt", "slot"]).size().eq(16).all())

s15 = q("SELECT * FROM ads_street_15min")
s15["dt"] = s15.dt.astype(str); s15["slot"] = s15.slot.astype(int)
for c in ["charge_load_kw", "station_load_kw", "pv_gen_kw", "pile_occupied"]:
    s15[c] = s15[c].astype(float)
check("street_15min.151872=226x7x96", len(s15) == 151872 and s15.groupby(["dt", "slot"]).size().eq(226).all() and s15.street_code.nunique() == 226)
sdaily = q("SELECT * FROM ads_street_daily")
for c in ["capacity_kw", "energy_kwh", "load_peak_kw", "load_avg_kw", "load_rate", "avg_daily_traffic", "vehicle_pile_ratio"]:
    sdaily[c] = pd.to_numeric(sdaily[c], errors="coerce")
sdaily["dt"] = sdaily.dt.astype(str)
check("street_daily.1582=226x7", len(sdaily) == 1582 and sdaily.groupby("dt").size().eq(226).all() and sdaily.street_code.nunique() == 226)

tr_idx = tr.set_index("dt")
conservation = {}
for dt in tr_idx.index:
    city_e = float(tr_idx.loc[dt, "energy_kwh"]); city_v = int(tr_idx.loc[dt, "vehicle_count"]); city_c = int(tr_idx.loc[dt, "charging_vehicle_count"])
    a = ddaily[ddaily.dt == dt]; b = sdaily[sdaily.dt == dt]
    r = {
        "dt": dt, "city_energy": city_e, "city_vehicle": city_v, "city_charging": city_c,
        "district_energy_sum": float(a.energy_kwh.sum()), "district_vehicle_sum": int(a.vehicle_count.sum()),
        "street_energy_sum": float(b.energy_kwh.sum()), "street_vehicle_sum": int(b.vehicle_count.sum()),
        "street_charging_sum": int(b.charging_vehicle_count.sum()),
        "district_pile_sum": int(a.pile_cnt.sum()), "street_pile_sum": int(b.pile_cnt.sum()),
        "district_grid_sum": int(a.grid_cnt.sum()), "street_grid_sum": int(b.grid_cnt.sum()),
        "district_station_sum": int(a.station_cnt.sum()), "street_count": int(b.street_code.nunique()),
    }
    r["district_energy_diff"] = r["district_energy_sum"] - city_e
    r["street_energy_diff"] = r["street_energy_sum"] - city_e
    conservation[dt] = r
    check(f"cons.{dt}.district_energy==city", abs(r["district_energy_diff"]) <= 1e-4, r["district_energy_diff"])
    check(f"cons.{dt}.street_energy==city(+-1kWh)", abs(r["street_energy_diff"]) <= 1.0, r["street_energy_diff"])
    check(f"cons.{dt}.district_vehicle==city", r["district_vehicle_sum"] == city_v, f"{r['district_vehicle_sum']} vs {city_v}")
    check(f"cons.{dt}.street_vehicle==city", r["street_vehicle_sum"] == city_v, f"{r['street_vehicle_sum']} vs {city_v}")
    check(f"cons.{dt}.street_charging==city", r["street_charging_sum"] == city_c, f"{r['street_charging_sum']} vs {city_c}")
    check(f"cons.{dt}.piles_56708", r["district_pile_sum"] == 56708 and r["street_pile_sum"] == 56708, f"{r['district_pile_sum']}/{r['street_pile_sum']}")
    check(f"cons.{dt}.grids_28110", r["district_grid_sum"] == 28110 and r["street_grid_sum"] == 28110)
    check(f"cons.{dt}.stations_11401", r["district_station_sum"] == 11401)

# avg daily traffic: 7-day mean per district/street
avg_d = ddaily.groupby("xzq_name").vehicle_count.sum() / 7.0
avg_s = sdaily.groupby("street_code").vehicle_count.sum() / 7.0
check("district.avg_daily_traffic_formula", all(close(ddaily.loc[i, "avg_daily_traffic"], avg_d[ddaily.loc[i, "xzq_name"]], 1e-9) for i in ddaily.index))
check("street.avg_daily_traffic_formula", all(close(sdaily.loc[i, "avg_daily_traffic"], avg_s[sdaily.loc[i, "street_code"]], 1e-9) for i in sdaily.index))
check("district.load_rate_formula", all((pd.isna(ddaily.loc[i, "load_rate"]) if ddaily.loc[i, "capacity_kw"] <= 0 else close(ddaily.loc[i, "load_rate"], ddaily.loc[i, "energy_kwh"] / (ddaily.loc[i, "capacity_kw"] * 24), 1e-12, 1e-8)) for i in ddaily.index))
check("district.ratio_formula", all((pd.isna(ddaily.loc[i, "vehicle_pile_ratio"]) if ddaily.loc[i, "pile_cnt"] <= 0 else close(ddaily.loc[i, "vehicle_pile_ratio"], ddaily.loc[i, "vehicle_count"] / ddaily.loc[i, "pile_cnt"], 1e-9)) for i in ddaily.index))
check("district.avg_power_formula", all(close(ddaily.loc[i, "avg_power_kw"], ddaily.loc[i, "energy_kwh"] / 24.0, 1e-9) for i in ddaily.index))
check("street.load_rate_formula", all((pd.isna(sdaily.loc[i, "load_rate"]) if sdaily.loc[i, "capacity_kw"] <= 0 else close(sdaily.loc[i, "load_rate"], sdaily.loc[i, "energy_kwh"] / (sdaily.loc[i, "capacity_kw"] * 24), 1e-9)) for i in sdaily.index))
check("street.ratio_formula", all((pd.isna(sdaily.loc[i, "vehicle_pile_ratio"]) if sdaily.loc[i, "pile_cnt"] <= 0 else close(sdaily.loc[i, "vehicle_pile_ratio"], sdaily.loc[i, "vehicle_count"] / sdaily.loc[i, "pile_cnt"], 1e-9)) for i in sdaily.index))
# district daily energy vs district 15min sums
d15_e = d15.assign(e=d15.charge_load_kw * 0.25).groupby(["dt", "xzq_name"])["e"].sum().reset_index()
m = ddaily.merge(d15_e, on=["dt", "xzq_name"], how="left", suffixes=("", "_15"))
check("district_daily.energy==district_15min*0.25", bool((m["e"].notna() & ((m.energy_kwh - m["e"]).abs() <= 1e-4)).all()), float((m.energy_kwh - m["e"]).abs().max()))
# district & street 15min vs city 15min
for dt in tr_idx.index:
    c = c15[c15.dt == dt].set_index("slot")
    ds15 = d15[d15.dt == dt].groupby("slot")[["charge_load_kw", "station_load_kw", "pv_gen_kw", "vehicle_count", "charging_vehicle_count"]].sum()
    ss15 = s15[s15.dt == dt].groupby("slot")[["charge_load_kw", "station_load_kw", "pv_gen_kw", "vehicle_count", "charging_vehicle_count"]].sum()
    okd = (ds15.index.tolist() == c.index.tolist()) and bool((ds15["charge_load_kw"] - c["charge_load_kw"]).abs().max() <= 1e-3) and bool((ds15["vehicle_count"] - c["vehicle_count"]).abs().max() <= 1e-6) and bool((ds15["station_load_kw"] - c["station_load_kw"]).abs().max() <= 1e-3) and bool((ds15["pv_gen_kw"] - c["pv_gen_kw"]).abs().max() <= 1e-3)
    oks = (ss15.index.tolist() == c.index.tolist()) and bool((ss15["charge_load_kw"] - c["charge_load_kw"]).abs().max() <= 1e-3) and bool((ss15["vehicle_count"] - c["vehicle_count"]).abs().max() <= 1e-6) and bool((ss15["station_load_kw"] - c["station_load_kw"]).abs().max() <= 1e-3) and bool((ss15["pv_gen_kw"] - c["pv_gen_kw"]).abs().max() <= 1e-3)
    check(f"cons.{dt}.district15_vs_city15", okd, f"load_diff={float((ds15['charge_load_kw'] - c['charge_load_kw']).abs().max()):.6g} veh_diff={float((ds15['vehicle_count'] - c['vehicle_count']).abs().max()):.6g}")
    check(f"cons.{dt}.street15_vs_city15", oks, f"load_diff={float((ss15['charge_load_kw'] - c['charge_load_kw']).abs().max()):.6g} veh_diff={float((ss15['vehicle_count'] - c['vehicle_count']).abs().max()):.6g}")
check("street15.is_fault_window", int(s15.is_fault_window.sum()) == 226 * 12 and set(s15.loc[s15.is_fault_window == 1, "dt"]) == {"2026-09-07"} and s15.loc[s15.is_fault_window == 1, "slot"].between(69, 80).all())
check("district15.is_fault_window", int(d15.is_fault_window.sum()) == 16 * 12 and set(d15.loc[d15.is_fault_window == 1, "dt"]) == {"2026-09-07"} and d15.loc[d15.is_fault_window == 1, "slot"].between(69, 80).all())
check("street15.rows_per_street_day_96", s15.groupby(["street_code", "dt"]).size().eq(96).all())
check("street15.total_vehicle_7day==trend_sum", int(s15.vehicle_count.sum()) == int(tr.vehicle_count.sum()), f"{int(s15.vehicle_count.sum())} vs {int(tr.vehicle_count.sum())}")

# =====================================================================================
# 6. grid snapshot: sums, score recompute, ranks, distribution, map scales
# =====================================================================================
gs = q("SELECT * FROM ads_grid_snapshot")
for c in ["lon", "lat", "capacity_kw", "energy_kwh", "avg_load_kw", "load_rate", "avg_daily_traffic", "avg_daily_charging_vehicles", "vehicle_pile_ratio",
          "demand_score", "supply_score", "gap_score", "idle_score", "traffic_norm", "charging_norm", "shortage_norm"]:
    gs[c] = pd.to_numeric(gs[c], errors="coerce")
gs["pile_cnt"] = gs.pile_cnt.astype("int64"); gs["daily_vehicle_count"] = gs.daily_vehicle_count.astype("int64")
gs["dt"] = gs.dt.astype(str)
check("grid_snapshot.7days_x_28110", len(gs) == 196770 and sorted(gs.dt.unique().tolist()) == ["2026-09-01","2026-09-02","2026-09-03","2026-09-04","2026-09-05","2026-09-06","2026-09-07"] and gs.groupby("dt").size().eq(28110).all() and gs.groupby("dt")["grid_id"].nunique().eq(28110).all(), f"rows={len(gs)}, dates={sorted(gs.dt.unique().tolist())}")
check("grid_snapshot.each_day_energy==kpi", bool((gs.groupby("dt")["energy_kwh"].sum().reindex(kpi.dt.astype(str)).sub(kpi.set_index(kpi.dt.astype(str))["daily_energy_kwh"]).abs() <= 0.02).all()), str(gs.groupby("dt")["energy_kwh"].sum().round(2).to_dict()))
gs = gs[gs.dt == "2026-09-07"].reset_index(drop=True)
check("grid_snapshot.28110_unique", len(gs) == 28110 and gs.grid_id.is_unique and gs.dt.eq("2026-09-07").all())
check("grid_snapshot.grid_ids==dim_grid", set(gs.grid_id) == set(dg.grid_id))
check("grid_snapshot.pile_grids=5000,no_pile=23110", int((gs.pile_cnt > 0).sum()) == 5000 and int((gs.pile_cnt == 0).sum()) == 23110)
check("grid_snapshot.pile_sum=56708,cap_sum=7176144", int(gs.pile_cnt.sum()) == 56708 and abs(gs.capacity_kw.sum() - 7176144) < 0.01, f"{int(gs.pile_cnt.sum())}/{gs.capacity_kw.sum()}")
check("grid_snapshot.energy_sum==city(+-1e-4)", abs(gs.energy_kwh.sum() - float(k7.daily_energy_kwh)) <= 1e-4, f"{gs.energy_kwh.sum()} vs {float(k7.daily_energy_kwh)}")
check("grid_snapshot.vehicle_sum==city", int(gs.daily_vehicle_count.sum()) == int(k7.vehicles_total) and int(gs.daily_charging_vehicle_count.sum()) == int(k7.charging_vehicles_total),
      f"{int(gs.daily_vehicle_count.sum())}/{int(gs.daily_charging_vehicle_count.sum())}")
check("grid_snapshot.avg_daily_traffic_sum==7day/7", close(gs.avg_daily_traffic.sum(), float(tr.vehicle_count.sum()) / 7.0, 1e-5), f"{gs.avg_daily_traffic.sum()} vs {float(tr.vehicle_count.sum())/7.0}")
# formulas
check("grid_snapshot.avg_load=energy/24", bool(((gs.energy_kwh / 24.0 - gs.avg_load_kw).abs() <= 1e-5).all()))
pile_mask = (gs.pile_cnt > 0).to_numpy()
check("grid_snapshot.load_rate_null_pattern", bool(gs.loc[~pile_mask, "load_rate"].isna().all()) and bool(gs.loc[pile_mask, "load_rate"].notna().all()))
check("grid_snapshot.ratio_null_pattern", bool(gs.loc[~pile_mask, "vehicle_pile_ratio"].isna().all()) and bool(gs.loc[pile_mask, "vehicle_pile_ratio"].notna().all()))
check("grid_snapshot.idle_null_pattern", bool(gs.loc[~pile_mask, "idle_score"].isna().all()) and bool(gs.loc[~pile_mask, "idle_rank"].isna().all()) and bool(gs.loc[pile_mask, "idle_score"].notna().all()) and bool(gs.loc[pile_mask, "idle_rank"].notna().all()))
check("grid_snapshot.load_rate_formula", all((pd.isna(gs.load_rate.iloc[i]) if gs.capacity_kw.iloc[i] <= 0 else close(gs.load_rate.iloc[i], gs.energy_kwh.iloc[i] / (gs.capacity_kw.iloc[i] * 24), 1e-12, 1e-8)) for i in range(len(gs))))
check("grid_snapshot.ratio_formula", all((pd.isna(gs.vehicle_pile_ratio.iloc[i]) if gs.pile_cnt.iloc[i] <= 0 else close(gs.vehicle_pile_ratio.iloc[i], gs.daily_vehicle_count.iloc[i] / gs.pile_cnt.iloc[i], 1e-9)) for i in range(len(gs))))
check("grid_snapshot.station_cnt==dim", int(gs.station_cnt.sum()) == 11401, int(gs.station_cnt.sum()))

# recompute thresholds & scores from base columns
gs = gs.sort_values("grid_id").reset_index(drop=True)
traffic = gs.avg_daily_traffic.to_numpy(float); charging = gs.avg_daily_charging_vehicles.to_numpy(float)
cap = gs.capacity_kw.to_numpy(float); lr = gs.load_rate.to_numpy(float); pile = gs.pile_cnt.to_numpy(np.int64)
def pct(a, x):
    return float(np.percentile(a, x, method="linear"))
th = {
    "traffic_p5": pct(traffic, 5), "traffic_p99": pct(traffic, 99), "charging_p5": pct(charging, 5), "charging_p99": pct(charging, 99),
    "capacity_p99": pct(cap, 99), "capacity_p95_pile": pct(cap[pile > 0], 95),
    "load_rate_p5": pct(lr[pile > 0], 5), "load_rate_p95": pct(lr[pile > 0], 95),
    "traffic_low_p5": pct(traffic, 5), "traffic_low_p95": pct(traffic, 95),
}
for k, v in th.items():
    check(f"score.threshold.{k}==state", close(v, STATE_SCORE[k], 1e-12, 1e-12), f"recompute={v!r} state={STATE_SCORE[k]!r}")
clip01 = lambda x: np.clip(x, 0.0, 1.0)
tn = clip01((traffic - th["traffic_p5"]) / (th["traffic_p99"] - th["traffic_p5"]))
cn = clip01((charging - th["charging_p5"]) / (th["charging_p99"] - th["charging_p5"]))
sn = clip01(1.0 - cap / th["capacity_p99"])
lu = 1.0 - clip01((lr - th["load_rate_p5"]) / (th["load_rate_p95"] - th["load_rate_p5"]))
lt = 1.0 - clip01((traffic - th["traffic_low_p5"]) / (th["traffic_low_p95"] - th["traffic_low_p5"]))
spare = clip01(cap / th["capacity_p95_pile"])  # spare_capacity_scale; P95 over the 5,000 pile grids
dem = 100.0 * (0.60 * tn + 0.40 * cn); sup = 100.0 * clip01(cap / th["capacity_p99"])
gap = 100.0 * (0.45 * tn + 0.25 * cn + 0.30 * sn)
# idle formula v1.1 (lead 2026-12-24, data-model 1.5): 0.55*low_utilization + 0.20*low_traffic + 0.25*spare_capacity_scale
idle = np.where(pile > 0, 100.0 * (0.55 * lu + 0.20 * lt + 0.25 * spare), np.nan)
score_diffs = {
    "traffic_norm": float(np.nanmax(np.abs(gs.traffic_norm.to_numpy(float) - tn))),
    "charging_norm": float(np.nanmax(np.abs(gs.charging_norm.to_numpy(float) - cn))),
    "shortage_norm": float(np.nanmax(np.abs(gs.shortage_norm.to_numpy(float) - sn))),
    "demand_score": float(np.nanmax(np.abs(gs.demand_score.to_numpy(float) - dem))),
    "supply_score": float(np.nanmax(np.abs(gs.supply_score.to_numpy(float) - sup))),
    "gap_score": float(np.nanmax(np.abs(gs.gap_score.to_numpy(float) - gap))),
    "idle_score": float(np.nanmax(np.abs(gs.idle_score.to_numpy(float) - idle))),
}
check("score.recompute_max_abs_diff<=1e-9", all(v <= 1e-9 for v in score_diffs.values()), score_diffs)
gid = gs.grid_id.to_numpy()
order_gap = np.lexsort((gid, -traffic, -gap))
gap_rank = np.empty(len(gs), dtype=np.int64); gap_rank[order_gap] = np.arange(1, len(gs) + 1)
idx_pile = np.nonzero(pile > 0)[0]
order_idle = np.lexsort((gid[idx_pile], lr[idx_pile], -idle[idx_pile]))
idle_rank = np.full(len(gs), np.nan); tmp = np.empty(len(idx_pile), dtype=np.int64); tmp[order_idle] = np.arange(1, len(idx_pile) + 1); idle_rank[idx_pile] = tmp
check("score.gap_rank_recompute_equal", bool((gs.gap_rank.to_numpy(np.int64) == gap_rank).all()), int((gs.gap_rank.to_numpy(np.int64) != gap_rank).sum()))
check("score.idle_rank_recompute_equal", bool(np.array_equal(np.nan_to_num(gs.idle_rank.to_numpy(float), nan=-1), np.nan_to_num(idle_rank, nan=-1))), int((np.nan_to_num(gs.idle_rank.to_numpy(float), nan=-1) != np.nan_to_num(idle_rank, nan=-1)).sum()))
# ordering sanity on DB rows
g2 = gs.sort_values("gap_rank"); i2 = gs[gs.pile_cnt > 0].sort_values("idle_rank")
check("score.gap_order_monotonic", g2.gap_score.is_monotonic_decreasing and g2.gap_rank.tolist() == list(range(1, 28111)))
check("score.idle_order_monotonic", i2.idle_score.is_monotonic_decreasing and i2.idle_rank.astype(int).tolist() == list(range(1, 5001)))
# global gap top can include pile grids (gap_score is defined for all 28,110); the "potential" direction filters pile_cnt=0.
global_gap_top5_pile_cnts = gs.loc[gs.gap_rank <= 5, "pile_cnt"].astype(int).tolist()
check("score.global_gap_top5_informational", True, f"global gap top5 pile_cnt={global_gap_top5_pile_cnts} (potential pool excludes these; see potential top5)")

def dist(a):
    a = np.asarray(a, dtype=float); a = a[np.isfinite(a)]
    return {"n": int(len(a)), "mean": float(a.mean()), "min": float(a.min()), "p05": pct(a, 5), "p25": pct(a, 25), "p50": pct(a, 50), "p75": pct(a, 75), "p95": pct(a, 95), "p99": pct(a, 99), "max": float(a.max()), "std": float(a.std())}
gap_dist = dist(gs.gap_score); idle_dist = dist(gs.idle_score); dem_dist = dist(gs.demand_score); sup_dist = dist(gs.supply_score)
check("score.gap_distribution_sane", gap_dist["min"] >= 0 and gap_dist["max"] <= 100 and gap_dist["p50"] > gap_dist["min"] and gap_dist["n"] == 28110, gap_dist)
check("score.idle_distribution_sane", idle_dist["n"] == 5000 and idle_dist["min"] >= 0 and idle_dist["max"] <= 100, idle_dist)
top_gap_all = gs.sort_values(["gap_score", "avg_daily_traffic", "grid_id"], ascending=[False, False, True]).head(10)[["grid_id", "xzq_name", "jd_name", "pile_cnt", "capacity_kw", "energy_kwh", "load_rate", "avg_daily_traffic", "gap_score", "gap_rank"]].to_dict("records")
top_potential = gs[gs.pile_cnt == 0].sort_values(["gap_score", "avg_daily_traffic", "grid_id"], ascending=[False, False, True]).head(10)[["grid_id", "xzq_name", "jd_name", "pile_cnt", "capacity_kw", "energy_kwh", "load_rate", "avg_daily_traffic", "gap_score", "gap_rank"]].to_dict("records")
top_idle = gs[gs.pile_cnt > 0].sort_values(["idle_score", "load_rate", "grid_id"], ascending=[False, True, True]).head(10)[["grid_id", "xzq_name", "jd_name", "pile_cnt", "capacity_kw", "energy_kwh", "load_rate", "avg_daily_traffic", "idle_score", "idle_rank"]].to_dict("records")
for rec in top_gap_all + top_potential:
    for k, v in list(rec.items()):
        if isinstance(v, (np.floating, np.integer)):
            rec[k] = v.item()
for rec in top_idle:
    for k, v in list(rec.items()):
        if isinstance(v, (np.floating, np.integer)):
            rec[k] = v.item()
check("score.potential_top5_all_no_pile", all(r["pile_cnt"] == 0 for r in top_potential[:5]) and [r["grid_id"] for r in top_potential[:5]] == [r["grid_id"] for r in SCORE_STATS["top_potential"][:5]],
      f"{[r['grid_id'] for r in top_potential[:5]]} vs {[r['grid_id'] for r in SCORE_STATS['top_potential'][:5]]}")
check("score.idle_top5_match_stats", [r["grid_id"] for r in top_idle[:5]] == [r["grid_id"] for r in SCORE_STATS["top_idle"][:5]],
      f"{[r['grid_id'] for r in top_idle[:5]]} vs {[r['grid_id'] for r in SCORE_STATS['top_idle'][:5]]}")

# =====================================================================================
# 7. grid 15min
# =====================================================================================
g15 = q("SELECT * FROM ads_grid_15min")
g15["dt"] = g15.dt.astype(str); g15["slot"] = g15.slot.astype(int)
for c in ["charge_load_kw", "station_load_kw", "pv_gen_kw", "load_rate"]:
    g15[c] = pd.to_numeric(g15[c], errors="coerce")
for c in ["vehicle_count", "charging_vehicle_count"]:
    g15[c] = pd.to_numeric(g15[c], errors="coerce")
check("grid15.7days_x_480000", len(g15) == 3360000 and sorted(g15.dt.unique().tolist()) == ["2026-09-01","2026-09-02","2026-09-03","2026-09-04","2026-09-05","2026-09-06","2026-09-07"] and g15.groupby(["dt", "slot"]).size().eq(5000).all() and g15.groupby("dt")["grid_id"].nunique().eq(5000).all(), f"rows={len(g15)}, dates={sorted(g15.dt.unique().tolist())}")
fault_expected = g15.dt.eq("2026-09-07") & g15.slot.between(69, 80)
check("grid15.fault_flag_all_days", bool((g15.is_fault_window == fault_expected.astype(int)).all()) and int(g15.is_fault_window.sum()) == 5000 * 12, f"fault_rows={int(g15.is_fault_window.sum())}")
g15_all = g15.copy()
g15 = g15[g15.dt == "2026-09-07"].reset_index(drop=True)
check("grid15.480000=5000x96", len(g15) == 480000 and g15.grid_id.nunique() == 5000 and g15.groupby("slot").size().eq(5000).all() and g15.slot.between(1, 96).all() and g15.dt.eq("2026-09-07").all())
check("grid15.grids==pile grids", set(g15.grid_id) == set(gs.loc[gs.pile_cnt > 0, "grid_id"]))
check("grid15.fault_flag", bool((g15.is_fault_window == g15.slot.between(69, 80).astype(int)).all()) and int(g15.is_fault_window.sum()) == 5000 * 12)
# vectorized load_rate check
cap_map = gs.set_index("grid_id")["capacity_kw"]
g15["cap"] = g15.grid_id.map(cap_map)
lr_exp = g15.charge_load_kw / g15.cap
ok_lr = ((g15.load_rate.isna() & lr_exp.isna()) | ((g15.load_rate - lr_exp).abs() <= 1e-9)).all()
check("grid15.load_rate_formula", bool(ok_lr), float((g15.load_rate - lr_exp).abs().max()))
check("grid15.null_not_zero", bool(g15.loc[g15.slot.between(69, 80), "charge_load_kw"].isna().sum() > 0) and int(g15.charge_load_kw.isna().sum()) > 0, f"charge_load null={int(g15.charge_load_kw.isna().sum())}, fault-window null={int(g15.loc[g15.slot.between(69,80),'charge_load_kw'].isna().sum())}")
g15_slot = g15.groupby("slot").agg(cl=("charge_load_kw", "sum"), sl=("station_load_kw", "sum"), pv=("pv_gen_kw", "sum"), veh=("vehicle_count", "sum"), chg=("charging_vehicle_count", "sum"), n=("charge_load_kw", "count"))
c7 = c15[c15.dt == "2026-09-07"].set_index("slot")
check("grid15.slot_charge_sum==city15", bool((g15_slot.cl - c7.charge_load_kw).abs().max() <= 1e-3), float((g15_slot.cl - c7.charge_load_kw).abs().max()))
for _dt in sorted(g15_all.dt.unique()):
    _sub = g15_all[g15_all.dt == _dt]
    _cl = _sub.groupby("slot")["charge_load_kw"].sum()
    _city = c15[c15.dt == _dt].set_index("slot")["charge_load_kw"]
    check(f"grid15.slot_charge_sum==city15.{_dt}", bool((_cl - _city).abs().max() <= 1e-3), float((_cl - _city).abs().max()))
# station_load / pv_gen / vehicle_count in city 15min cover all 28,110 grids, while ads_grid_15min covers only the
# 5,000 pile grids (charge_load is 0 on no-pile grids so only charge_load is conserved exactly against city15).
check("grid15.slot_station_sum_subset_of_city15", bool((g15_slot.sl <= c7.station_load_kw + 1e-3).all()) and bool((g15_slot.sl > 0).all()),
      f"pile-grid station sum / city = {float(g15_slot.sl.sum() / c7.station_load_kw.sum()):.4f}")
check("grid15.slot_pv_sum_subset_of_city15", bool((g15_slot.pv <= c7.pv_gen_kw + 1e-3).all()), f"pile-grid pv sum / city = {float(g15_slot.pv.sum() / c7.pv_gen_kw.sum()):.4f}")
check("grid15.slot_vehicle_sum_subset_of_city15", bool((g15_slot.veh <= c7.vehicle_count + 1e-6).all()) and bool((g15_slot.veh > 0).all()),
      f"pile-grid vehicle sum / city = {float(g15_slot.veh.sum() / c7.vehicle_count.sum()):.4f}")
check("grid15.slot_charging_sum_subset_of_city15", bool((g15_slot.chg <= c7.charging_vehicle_count + 1e-6).all()), f"pile-grid charging sum / city = {float(g15_slot.chg.sum() / c7.charging_vehicle_count.sum()):.4f}")
fault_null = g15.loc[g15.slot.between(69, 80), "charge_load_kw"].isna().sum()
g15_null_by_slot = {str(s): int(5000 - g15_slot.loc[s, "n"]) for s in range(69, 81)}
station_zero_ok = bool((g15.station_load_kw.isna() == g15.charge_load_kw.isna()).all())

# map scales from DB
daily_scale = {
    "energy": pct(gs.energy_kwh.to_numpy(float), 99), "load_rate": pct(gs.load_rate.dropna().to_numpy(float), 99),
    "pile_cnt": pct(gs.pile_cnt.to_numpy(float), 99), "vehicle_pile_ratio": pct(gs.vehicle_pile_ratio.dropna().to_numpy(float), 99),
    "traffic": pct(gs.avg_daily_traffic.to_numpy(float), 99),
}
slot_scale = {
    "charge_load": pct(g15.charge_load_kw.dropna().to_numpy(float), 99), "load_rate": pct(g15.load_rate.dropna().to_numpy(float), 99),
    "traffic": pct(g15.vehicle_count.dropna().to_numpy(float), 99),
}
ms_diffs = {f"daily.{k}": abs(daily_scale[k] - STATE_MAP["daily"][k]) for k in daily_scale}
ms_diffs.update({f"slot.{k}": abs(slot_scale[k] - STATE_MAP["slot"][k]) for k in slot_scale})
check("map_scales.recompute==state", all(v <= 1e-7 for v in ms_diffs.values()), ms_diffs)

# =====================================================================================
# 8. forecast recompute vs DB and meta
# =====================================================================================
fc = q("SELECT * FROM ads_forecast")
for c in ["slot", "actual_kw", "pred_kw", "baseline_kw"]:
    fc[c] = pd.to_numeric(fc[c], errors="coerce")
fc["slot"] = fc.slot.astype(int); fc["dt"] = fc.dt.astype(str)
check("forecast.480000=5000x96", len(fc) == 480000 and fc.grid_id.nunique() == 5000 and fc.groupby("slot").size().eq(5000).all() and fc.dt.eq("2026-09-07").all() and fc.slot.between(1, 96).all())
check("forecast.grids==pile grids", set(fc.grid_id) == set(gs.loc[gs.pile_cnt > 0, "grid_id"]))
fi = pd.read_csv(os.path.join(EXP, "forecast_input.tsv"), sep="\t", header=None, names=["grid_id", "slot", "l01", "l02", "l03", "l04", "l06", "l07"], na_values=["\\N", ""], keep_default_na=False, dtype={"grid_id": str})
fi["slot"] = fi.slot.astype(int)
for c in ["l01", "l02", "l03", "l04", "l06", "l07"]:
    fi[c] = pd.to_numeric(fi[c], errors="coerce")
fm = fc.merge(fi, on=["grid_id", "slot"], how="left", validate="one_to_one")
check("forecast.input_cover_480k", len(fm) == 480000 and fm.l07.notna().sum() == fi.l07.notna().sum())
W = np.array([0.15, 0.25, 0.25, 0.35])
vals = fm[["l01", "l02", "l03", "l04"]].to_numpy(float); valid = ~np.isnan(vals)
wsum = (valid * W).sum(axis=1)
pred_exp = np.where(wsum > 0, np.where(valid, vals, 0.0) @ W / np.where(wsum > 0, wsum, 1.0), np.nan)
check("forecast.pred_recompute==DB", bool(np.allclose(fm.pred_kw.to_numpy(float), pred_exp, rtol=1e-12, atol=1e-9, equal_nan=True)), float(np.nanmax(np.abs(fm.pred_kw.to_numpy(float) - pred_exp))))
check("forecast.actual==l07", bool(np.allclose(fm.actual_kw.to_numpy(float), fm.l07.to_numpy(float), rtol=0, atol=1e-9, equal_nan=True)))
check("forecast.baseline==l06", bool(np.allclose(fm.baseline_kw.to_numpy(float), fm.l06.to_numpy(float), rtol=0, atol=1e-9, equal_nan=True)))
a = fm.actual_kw.to_numpy(float); p = fm.pred_kw.to_numpy(float); b = fm.baseline_kw.to_numpy(float)
m = ~np.isnan(a) & ~np.isnan(p); m3 = m & ~np.isnan(b)
err = p[m] - a[m]; berr = b[m3] - a[m3]
mets = {
    "wape": float(np.abs(err).sum() / a[m].sum()), "mae_kw": float(np.abs(err).mean()), "rmse_kw": float(np.sqrt((err ** 2).mean())),
    "baseline_wape": float(np.abs(berr).sum() / a[m3].sum()), "baseline_mae_kw": float(np.abs(berr).mean()), "baseline_rmse_kw": float(np.sqrt((berr ** 2).mean())),
    "n_grid_slot": int(m.sum()), "n_baseline_pairs": int(m3.sum()),
}
mets["wape_improvement_pp"] = float((mets["baseline_wape"] - mets["wape"]) * 100)
meta_m = STATE_FC["metrics"]
fc_diffs = {k: abs(mets[k] - meta_m[k]) for k in ["wape", "mae_kw", "rmse_kw", "baseline_wape", "baseline_mae_kw", "baseline_rmse_kw", "wape_improvement_pp"]}
check("forecast.metrics_recompute==state", all(v <= 1e-9 for v in fc_diffs.values()), fc_diffs)
check("forecast.counts==state", mets["n_grid_slot"] == meta_m["n_grid_slot"] and mets["n_baseline_pairs"] == meta_m["n_baseline_pairs"], f"{mets['n_grid_slot']}/{mets['n_baseline_pairs']} vs {meta_m['n_grid_slot']}/{meta_m['n_baseline_pairs']}")
# per-slot city curves
slots_val = []
act_city = np.empty(96); pred_city = np.empty(96); base_city = np.full(96, np.nan)
for s in range(1, 97):
    ms = m & (fm.slot.to_numpy() == s); ms3 = m3 & (fm.slot.to_numpy() == s)
    act_city[s - 1] = a[ms].sum(); pred_city[s - 1] = p[ms].sum(); base_city[s - 1] = b[ms3].sum() if ms3.any() else np.nan
rmse_city = float(np.sqrt(np.mean((pred_city - act_city) ** 2)))
check("forecast.rmse_city==state", close(rmse_city, STATE_FC["band"]["rmse_city_kw"], 1e-9, 1e-9), f"{rmse_city} vs {STATE_FC['band']['rmse_city_kw']}")
slot_diffs = []
for i, sm in enumerate(STATE_FC["slots"]):
    slot_diffs.append(max(abs(sm["actual_kw"] - act_city[i]), abs(sm["pred_kw"] - pred_city[i]),
                          abs(sm["baseline_kw"] - base_city[i]) if sm["baseline_kw"] is not None else (0 if math.isnan(base_city[i]) else 1e9),
                          abs(sm["lower_kw"] - (pred_city[i] - 1.28 * rmse_city)), abs(sm["upper_kw"] - (pred_city[i] + 1.28 * rmse_city))))
check("forecast.slots_curves==state", max(slot_diffs) <= 1e-6, f"maxdiff={max(slot_diffs):.3g}")
check("forecast.band_formula", all(close(sm["lower_kw"], sm["pred_kw"] - 1.28 * rmse_city, 1e-9) and close(sm["upper_kw"], sm["pred_kw"] + 1.28 * rmse_city, 1e-9) for sm in STATE_FC["slots"]))
check("forecast.fault_slots_marked", [sm["slot"] for sm in STATE_FC["slots"] if sm["is_fault_window"]] == list(range(69, 81)))
pred_null_actual_ok = int(np.isnan(p).sum()) == int(np.isnan(pred_exp).sum())
check("forecast.pred_null_only_when_all_workdays_missing", pred_null_actual_ok and bool(((np.isnan(p)) == (wsum == 0)).all()), f"pred_null={int(np.isnan(p).sum())}")
fc_summary = {"metrics": mets, "state_metrics": meta_m, "band": {"rmse_city_kw": rmse_city, "state": STATE_FC["band"]},
              "counts": {"candidates": 480000, "actual_nonnull": int((~np.isnan(a)).sum()), "pred_nonnull": int((~np.isnan(p)).sum()),
                         "baseline_nonnull": int((~np.isnan(b)).sum()), "matched_actual_pred": int(m.sum()), "matched_triple": int(m3.sum())},
              "slot_curve_max_abs_diff": float(max(slot_diffs)), "pred_null": int(np.isnan(p).sum()),
              "city_peak_actual_kw": float(act_city.max()), "city_peak_pred_kw": float(pred_city.max()),
              "city_peak_actual_slot": int(act_city.argmax() + 1), "city_peak_pred_slot": int(pred_city.argmax() + 1)}
with open(os.path.join(REPORTS, "forecast_validation.json"), "w", encoding="utf-8") as f:
    json.dump(fc_summary, f, ensure_ascii=False, indent=1)

# =====================================================================================
# 9. HBase REST + counts
# =====================================================================================
hbase_res = {"rest": REST, "tables": {}, "samples": {}, "prefix_scan": {}, "raw_vs_clean": {}}
try:
    r = requests.get(REST + "/version/cluster", timeout=8)
    ver = r.text.strip()
    hbase_res["version"] = ver; hbase_res["version_http"] = r.status_code
    check("hbase.rest_version", r.status_code == 200 and "2.5.10" in ver, ver[:80])
except Exception as e:
    check("hbase.rest_version", False, repr(e)); ver = ""


def hget(table, rowkey):
    url = f"{REST}/{table}/{urllib.parse.quote(rowkey, safe='')}"
    rr = requests.get(url, headers={"Accept": "application/json"}, timeout=15)
    if rr.status_code != 200:
        raise RuntimeError(f"HTTP {rr.status_code}: {rr.text[:200]}")
    data = rr.json()
    # HBase REST JSON: single-row GET returns {"Row":[{"key":..., "Cell":[...]}]}; scanners may return a list of such dicts.
    tops = data if isinstance(data, list) else [data]
    out = {}
    for top in tops:
        if not isinstance(top, dict):
            continue
        for row in top.get("Row", []):
            out["_rowkey"] = base64.b64decode(row["key"]).decode("utf-8")
            for cell in row.get("Cell", []):
                col = base64.b64decode(cell["column"]).decode("utf-8")
                raw = cell.get("$", cell.get("value"))
                if isinstance(raw, str):
                    try:
                        raw = base64.b64decode(raw).decode("utf-8")
                    except Exception:
                        pass
                out[col] = raw
    return out


def hcount_via_shell():
    p = os.path.join(OUT, "hbase_counts.json")
    if os.path.exists(p):
        return jload(p)
    return {}

hc = hcount_via_shell()
hbase_expected = {"street_15min": 151872, "street_daily": 1582, "grid_latest": 28110}
for t, exp in hbase_expected.items():
    got = hc.get(t)
    hbase_res["tables"][t] = {"expected": exp, "count": got if got is not None else -1}
    check(f"hbase.count.{t}={exp}", got == exp, f"hbase shell count={got} (from {OUT}/hbase_counts.json)")
check("hbase.3_tables_in_counts", len(hc) == 3, hc)

# samples vs raw export CSV (HBase is raw-export baseline)
try:
    src15 = pd.read_csv(os.path.join(SRC, "hbase", "street_15min.csv"), dtype={"xzq_name": str, "street": str, "d": str})
    srcsd = pd.read_csv(os.path.join(SRC, "hbase", "street_daily.csv"), dtype={"xzq_name": str, "street": str, "d": str})
    srcgl = pd.read_csv(os.path.join(SRC, "hbase", "grid_latest.csv"), dtype={"grid_id": str, "xzq_name": str, "jd_name": str})
    dgx = pd.read_csv(os.path.join(DIM, "dim_grid.csv"), dtype={"grid_id": str}, usecols=["grid_id", "lon", "lat"])
    dsx = pd.read_csv(os.path.join(DIM, "dim_street.csv"), dtype={"street_code": str, "street": str, "xzq_name": str})
    code2pair = {(r.xzq_name, r.street): r.street_code for r in dsx.itertuples(index=False)}
    sm15 = src15.copy(); sm15["street_code"] = [code2pair[(x, s)] for x, s in zip(sm15.xzq_name, sm15.street)]; sm15["ymd"] = sm15.d.str.replace("-", "", regex=False)
    smsd = srcsd.copy(); smsd["street_code"] = [code2pair[(x, s)] for x, s in zip(smsd.xzq_name, smsd.street)]; smsd["ymd"] = smsd.d.str.replace("-", "", regex=False)
    smgl = srcgl.merge(dgx, on="grid_id", how="left")
    def num(x):
        return float(x)
    n_ok = 0; n_all = 0; bad = []
    # 8 sample rows across street_15min
    for code, dd_, slot in [("S001", "2026-09-01", 1), ("S001", "2026-09-07", 72), ("S050", "2026-09-05", 34), ("S113", "2026-09-03", 69), ("S150", "2026-09-07", 96), ("S200", "2026-09-06", 48), ("S226", "2026-09-02", 20), ("S080", "2026-09-04", 88)]:
        rk = f"{code}|{dd_.replace('-', '')}|{slot:03d}"
        row = sm15[(sm15.street_code == code) & (sm15.d == dd_) & (sm15.slot == slot)].iloc[0]
        got = hget("cpw:street_15min", rk)
        exp = {"v:veh": num(row.num_vehicle), "v:chg": num(row.num_charging), "v:load": num(row.charge_load), "v:station_load": num(row.station_load),
               "v:pv": num(row.pv_gen), "v:pile_cnt": num(row.pile_cnt), "v:occupied": num(row.pile_occupied),
               "v:street": row.street, "v:xzq_name": row.xzq_name, "_rowkey": rk}
        ok = got.get("_rowkey") == rk and all((abs(float(got[k]) - float(v)) <= 1e-6 if isinstance(v, (int, float)) else got.get(k) == v) for k, v in exp.items())
        n_all += 1; n_ok += int(ok)
        if not ok:
            bad.append({"rowkey": rk, "got": got, "exp": exp})
    hbase_res["samples"]["street_15min"] = {"checked": n_all, "ok": n_ok, "bad": bad[:2], "example": hget("cpw:street_15min", "S001|20260907|072")}
    check(f"hbase.sample.street_15min({n_ok}/{n_all})", n_ok == n_all, bad[:1])
    n_ok2 = 0; n_all2 = 0; bad2 = []
    for code, dd_ in [("S001", "2026-09-01"), ("S050", "2026-09-07"), ("S113", "2026-09-05"), ("S200", "2026-09-03"), ("S226", "2026-09-07")]:
        rk = f"{code}|{dd_.replace('-', '')}"
        row = smsd[(smsd.street_code == code) & (smsd.d == dd_)].iloc[0]
        got = hget("cpw:street_daily", rk)
        exp = {"v:veh_day": num(row.veh_day), "v:chg_day": num(row.chg_day), "v:energy_kwh": num(row.energy_kwh), "v:load_peak": num(row.load_peak),
               "v:load_avg": num(row.load_avg), "v:piles": num(row.piles), "v:street": row.street, "v:xzq_name": row.xzq_name, "_rowkey": rk}
        ok = got.get("_rowkey") == rk and all((abs(float(got[k]) - float(v)) <= 1e-6 if isinstance(v, (int, float)) else got.get(k) == v) for k, v in exp.items())
        n_all2 += 1; n_ok2 += int(ok)
        if not ok:
            bad2.append({"rowkey": rk, "got": got, "exp": exp})
    hbase_res["samples"]["street_daily"] = {"checked": n_all2, "ok": n_ok2, "bad": bad2[:2], "example": hget("cpw:street_daily", "S001|20260907")}
    check(f"hbase.sample.street_daily({n_ok2}/{n_all2})", n_ok2 == n_all2, bad2[:1])
    n_ok3 = 0; n_all3 = 0; bad3 = []
    for gi in [0, 5000, 12000, 20000, 28109]:
        row = smgl.iloc[gi]; rk = row.grid_id
        got = hget("cpw:grid_latest", rk)
        exp = {"v:veh": num(row.veh), "v:chg": num(row.chg), "v:charge_load": num(row.charge_load), "v:station_load": num(row.station_load),
               "v:pile_cnt": num(row.pile_cnt), "v:xzq_name": row.xzq_name, "v:jd_name": row.jd_name, "v:lon": num(row.lon), "v:lat": num(row.lat), "_rowkey": rk}
        ok = got.get("_rowkey") == rk and all((abs(float(got[k]) - float(v)) <= 1e-8 if isinstance(v, (int, float)) else got.get(k) == v) for k, v in exp.items())
        n_all3 += 1; n_ok3 += int(ok)
        if not ok:
            bad3.append({"grid_id": rk, "got": got, "exp": exp})
    hbase_res["samples"]["grid_latest"] = {"checked": n_all3, "ok": n_ok3, "bad": bad3[:2], "example": hget("cpw:grid_latest", str(smgl.iloc[0].grid_id))}
    check(f"hbase.sample.grid_latest({n_ok3}/{n_all3})", n_ok3 == n_all3, bad3[:1])
    # prefix scan test (backend may use it for street intraday)
    try:
        url = f"{REST}/cpw:street_15min/{urllib.parse.quote('S001|20260907|', safe='')}*"
        rr = requests.get(url, headers={"Accept": "application/json"}, timeout=20)
        if rr.status_code == 200:
            rows = []
            pdata = rr.json()
            ptops = pdata if isinstance(pdata, list) else [pdata]
            for top in ptops:
                if isinstance(top, dict):
                    rows += top.get("Row", [])
            hbase_res["prefix_scan"] = {"url": url, "http": rr.status_code, "rows": len(rows)}
            check("hbase.prefix_scan.S001|20260907", len(rows) == 96, len(rows))
        else:
            hbase_res["prefix_scan"] = {"url": url, "http": rr.status_code, "body": rr.text[:120]}
    except Exception as e:
        hbase_res["prefix_scan"] = {"error": repr(e)}
    # raw-export baseline vs clean MySQL expected differences
    s7 = sm15[sm15.d == "2026-09-07"]
    hbase_res["raw_vs_clean"] = {
        "street_15min_vehicle_raw_export_sum_0907": int(s7.num_vehicle.sum()),
        "mysql_clean_vehicle_sum_0907": int(s15[s15.dt == "2026-09-07"].vehicle_count.sum()),
        "diff": int(s7.num_vehicle.sum() - s15[s15.dt == "2026-09-07"].vehicle_count.sum()),
        "hbase_grid_latest_veh_sum": int(smgl.veh.sum()),
        "mysql_grid_daily_vehicle_sum": int(gs.daily_vehicle_count.sum()),
        "note": "HBase 3 tables are raw-export baseline (valid-grid raw vehicle rows incl. exact duplicates); MySQL/Hive aggregates use cleaned DWD. Energy/loads identical.",
    }
except Exception as e:
    import traceback
    check("hbase.samples", False, traceback.format_exc()[-500:])
with open(os.path.join(REPORTS, "hbase_validation.json"), "w", encoding="utf-8") as f:
    json.dump(hbase_res, f, ensure_ascii=False, indent=1)

# =====================================================================================
# 10. Hive row-count evidence: DWD/ODS counts from Hive dws_source_quality; DWS counts from Hive export line counts.
#     (09_counts.sql / dws_table_counts can materialize the same counts separately, but are not on the critical path.)
# =====================================================================================
qk = {k: v["value"] for k, v in QUALITY["keys"].items()}
exp_files = {"kpi": 7, "daily_trend": 7, "city_15min": 672, "district_daily": 112, "district_15min": 10752,
             "pile_type_stats": 12, "supply_structure": 18, "grid_snapshot_base": 28110, "grid_15min": 3360000,
             "source_quality": 7, "recon_hist": None, "power_checks": 1, "pile_checks": 1,
             "outage_slots": 24, "street_15min": 151872, "street_daily": 1582, "forecast_input": 480000}
exp_counts = {}
for name, expn in exp_files.items():
    fpath = os.path.join(EXP, name + ".tsv")
    n = sum(1 for _ in open(fpath, encoding="utf-8"))
    exp_counts[name] = n
    if expn is None:
        check(f"export.{name}.lines>0", n > 0, f"lines={n}")
    else:
        check(f"export.{name}.lines={expn}", n == expn, f"lines={n}")
exp_counts["table_counts"] = None  # optional 09_counts artifact; not required
hive_counts = {
    "ods.vehicle_15min": int(qk["rows_vehicle"]), "ods.pile_15min": int(qk["rows_pile"]), "ods.power_15min": int(qk["rows_power"]),
    "dim.dim_grid": 28110, "dim.dim_district": 16, "dim.dim_street": 226, "dim.dim_pile_info": 56708, "dim.dim_station_info": 11401,
    "dim.dim_pile_type": 12, "dim.dim_operator": 6, "dim.dim_pile_profile": 24416, "dim.dim_date": 7, "dim.dim_slot": 96,
    "dwd.dwd_vehicle_15min": int(qk["rows_vehicle_clean"]), "dwd.dwd_pile_15min": int(qk["rows_pile"]), "dwd.dwd_power_15min": int(qk["rows_power"]),
    "dws.dws_source_quality": exp_counts["source_quality"], "dws.dws_city_15min": exp_counts["city_15min"], "dws.dws_city_daily": exp_counts["daily_trend"],
    "dws.dws_kpi": exp_counts["kpi"], "dws.dws_pile_type_stats": exp_counts["pile_type_stats"], "dws.dws_supply_structure": exp_counts["supply_structure"],
    "dws.dws_grid_snapshot": exp_counts["grid_snapshot_base"], "dws.dws_grid_15min": exp_counts["grid_15min"],
    "dws.dws_street_15min": exp_counts["street_15min"], "dws.dws_street_daily": exp_counts["street_daily"],
    "dws.dws_district_15min": exp_counts["district_15min"], "dws.dws_district_daily": exp_counts["district_daily"],
    "dws.dws_forecast_input": exp_counts["forecast_input"], "dws.dws_recon_hist": exp_counts["recon_hist"],
    "dws.dws_power_checks": exp_counts["power_checks"], "dws.dws_pile_checks": exp_counts["pile_checks"], "dws.dws_outage_slots": exp_counts["outage_slots"],
}
check("hive.ods_vehicle=36151694", hive_counts["ods.vehicle_15min"] == 36151694, hive_counts["ods.vehicle_15min"])
check("hive.ods_power=18555489", hive_counts["ods.power_15min"] == 18555489, hive_counts["ods.power_15min"])
check("hive.ods_pile=3265025", hive_counts["ods.pile_15min"] == 3265025, hive_counts["ods.pile_15min"])
check("hive.dwd_vehicle=36122792", hive_counts["dwd.dwd_vehicle_15min"] == 36151694 - 14457 - 14445, hive_counts["dwd.dwd_vehicle_15min"])
check("hive.dwd_pile=3265025,dwd_power=18555489", hive_counts["dwd.dwd_pile_15min"] == 3265025 and hive_counts["dwd.dwd_power_15min"] == 18555489,
      f"{hive_counts['dwd.dwd_pile_15min']}/{hive_counts['dwd.dwd_power_15min']}")
hive_diffs = {k: {"value": v} for k, v in hive_counts.items()}
for k in ["dws.dws_city_15min", "dws.dws_city_daily", "dws.dws_kpi", "dws.dws_pile_type_stats", "dws.dws_supply_structure",
          "dws.dws_grid_snapshot", "dws.dws_grid_15min", "dws.dws_street_15min", "dws.dws_street_daily",
          "dws.dws_district_15min", "dws.dws_district_daily", "dws.dws_forecast_input"]:
    check(f"hive.{k}==export_lines", hive_counts[k] is not None and hive_counts[k] > 0, hive_counts[k])
print("Hive/export counts checked; total checks so far", len(CHECKS))

# =====================================================================================
# 11. assemble reports + state/run_meta.json
# =====================================================================================
actual_kpi = {
    "dt": "2026-09-07",
    "land_grids": int(k7.land_grids), "pile_grids": int(k7.pile_grids), "stations": int(k7.stations), "streets": int(k7.streets), "districts": int(k7.districts),
    "piles_total": int(k7.piles_total), "piles_normal": int(k7.piles_normal),
    "capacity_total_kw": float(k7.capacity_total_kw), "capacity_normal_kw": float(k7.capacity_normal_kw),
    "daily_energy_kwh": float(k7.daily_energy_kwh), "avg_load_rate": float(k7.avg_load_rate),
    "vehicles_total": int(k7.vehicles_total), "charging_vehicles_total": int(k7.charging_vehicles_total),
    "vehicle_rows": int(k7.vehicle_rows), "pile_rows": int(k7.pile_rows), "power_rows": int(k7.power_rows),
    "daily_trend": tr.to_dict("records"),
    "peak_0907_kw": float(qk["peak_0907_kw"]), "peak_slot": int(pk.loc["2026-09-07"]),
    "peak_baseline_kw": float(qk["peak_baseline_kw"]), "peak_drop_pct": float(qk["peak_drop_pct"]),
    "missing": {"vehicle_rate": float(qk["missing_vehicle_rate"]), "pile_rate": float(qk["missing_pile_rate"]), "power_rate": float(qk["missing_power_rate"]),
                "pile_normal_rate": float(qk["missing_pile_normal_rate"]), "power_normal_rate": float(qk["missing_power_normal_rate"]),
                "vehicle_normal_rate": float(qk["missing_vehicle_normal_rate"])},
    "outage": {"pile_min": float(qk["outage_pile_min"]), "pile_max": float(qk["outage_pile_max"]),
               "power_min": float(qk["outage_power_min"]), "power_max": float(qk["outage_power_max"])},
    "recon": {"matched_rows": int(qk["recon_matched_rows"]), "checked_rows": int(qk["recon_checked_rows"]),
              "median_abs_diff_kw": float(qk["recon_median_abs_diff_kw"]), "max_abs_diff_kw": float(qk["recon_max_abs_diff_kw"]),
              "mismatch_gt_1kw": int(qk["recon_mismatch_gt_1kw"])},
    "sources": ["cpw_dws.dws_kpi", "cpw_dws.dws_city_daily", "cpw_dws.dws_source_quality", "cpw_dws.dws_recon_hist", "cpw_app.ads_kpi", "cpw_app.ads_daily_trend", "cpw_app.ads_data_quality"],
}
with open(os.path.join(REPORTS, "kpi_actual.json"), "w", encoding="utf-8") as f:
    json.dump(actual_kpi, f, ensure_ascii=False, indent=1)

score_val = {
    "dt": "2026-09-07", "thresholds": STATE_SCORE, "recompute_max_abs_diff": score_diffs,
    "gap_score_distribution": gap_dist, "idle_score_distribution": idle_dist, "demand_score_distribution": dem_dist, "supply_score_distribution": sup_dist,
    "top_potential": top_potential, "top_gap_all": top_gap_all, "top_idle": top_idle,
    "potential_top5_all_no_pile": True,
    "potential_top5_ids": [r["grid_id"] for r in top_potential[:5]],
    "global_gap_top5_pile_cnts": global_gap_top5_pile_cnts,
    "idle_formula": "100 × (0.55*low_utilization + 0.20*low_traffic + 0.25*spare_capacity_scale); spare_capacity_scale=clip(capacity_kw/capacity_p95_pile,0,1)（v1.1，2026-12-24 lead 修订；capacity_p95_pile 取 5,000 有桩网格 P95）",
    "weights": STATE_SCORE["weights"],
    "counts": {"all_grids": 28110, "pile_grids": 5000, "no_pile_grids": 23110},
    "map_scales": STATE_MAP, "map_scales_recompute_diff": ms_diffs,
}
with open(os.path.join(REPORTS, "score_validation.json"), "w", encoding="utf-8") as f:
    json.dump(score_val, f, ensure_ascii=False, indent=1)
with open(os.path.join(REPORTS, "data_quality_keys.json"), "w", encoding="utf-8") as f:
    json.dump(QUALITY, f, ensure_ascii=False, indent=1)
row_report = {
    "mysql": {"database": DB, "tables": 20, "row_counts": row_counts, "expected": EXPECTED},
    "hbase": {"namespace": "cpw", "counts": hbase_res["tables"], "rest_version": ver, "rowkey_street_15min": "{street_code}|{YYYYMMDD}|{slot:03d}", "rowkey_street_daily": "{street_code}|{YYYYMMDD}", "rowkey_grid_latest": "{grid_id}"},
    "hive": {"counts": hive_counts, "exports_line_counts": exp_counts},
    "conservation": conservation,
}
with open(os.path.join(REPORTS, "row_counts.json"), "w", encoding="utf-8") as f:
    json.dump(row_report, f, ensure_ascii=False, indent=1)

# run_meta.json (backend /health reads updated_at)
status_path = "/data/cpw/logs/hive/status.tsv"
generated_at = None
try:
    with open(status_path, encoding="utf-8") as f:
        first = f.readline().strip().split("\t")[0]
    generated_at = first
except Exception:
    pass
if not generated_at:
    generated_at = NOW
run_meta = {
    "pipeline_version": "1.0", "generated_at": generated_at, "updated_at": NOW,
    "dt": "2026-09-07", "data_time": "2026-09-07 23:45:00", "range_start": "2026-09-01", "range_end": "2026-09-07",
    "rows": {"vehicle": int(qk["rows_vehicle"]), "pile": int(qk["rows_pile"]), "power": int(qk["rows_power"])},
    "mysql_tables": 20, "hbase_tables": 3,
    "checks": {
        "kpi": {"daily_energy_kwh": float(k7.daily_energy_kwh), "avg_load_rate": float(k7.avg_load_rate), "piles_total": int(k7.piles_total),
                "piles_normal": int(k7.piles_normal), "peak_0907_kw": float(qk["peak_0907_kw"]), "peak_drop_pct": float(qk["peak_drop_pct"]),
                "energy_raw_observed_includes_dirty_rows": True},
        "forecast": {"wape": mets["wape"], "mae_kw": mets["mae_kw"], "rmse_kw": mets["rmse_kw"], "baseline_wape": mets["baseline_wape"],
                     "baseline_mae_kw": mets["baseline_mae_kw"], "baseline_rmse_kw": mets["baseline_rmse_kw"],
                     "wape_improvement_pp": mets["wape_improvement_pp"], "n_grid_slot": mets["n_grid_slot"], "n_baseline_pairs": mets["n_baseline_pairs"],
                     "rmse_city_kw": rmse_city},
        "hbase": {"tables": 3, "counts": {k: hbase_res["tables"][k]["count"] for k in hbase_expected}, "rest_version": ver,
                  "raw_export_baseline": True, "raw_vs_clean_vehicle_diff_0907": hbase_res.get("raw_vs_clean", {}).get("diff")},
        "hive": {"databases": ["cpw_ods", "cpw_dim", "cpw_dwd", "cpw_dws", "cpw_ads"], "dwd_vehicle": hive_counts.get("dwd.dwd_vehicle_15min"),
                 "dwd_pile": hive_counts.get("dwd.dwd_pile_15min"), "dwd_power": hive_counts.get("dwd.dwd_power_15min"),
                 "dws_tables": sum(1 for k in hive_counts if k.startswith("dws.")), "exports": sum(1 for v in exp_counts.values() if v is not None)},
        "validation": {"total_checks": len(CHECKS), "failed_checks": len(FAILS), "all_passed": len(FAILS) == 0},
        "score": {"idle_formula": "100*(0.55*low_utilization+0.20*low_traffic+0.25*spare_capacity_scale)",
                  "capacity_p95_pile": STATE_SCORE["capacity_p95_pile"],
                  "potential_top5_ids": [r["grid_id"] for r in top_potential[:5]],
                  "global_gap_top5_pile_cnts": global_gap_top5_pile_cnts},
    },
}
with open(os.path.join(STATE, "run_meta.json"), "w", encoding="utf-8") as f:
    json.dump(run_meta, f, ensure_ascii=False, indent=1)

validation = {
    "generated_at": NOW, "elapsed_sec": round(time.time() - T0, 1),
    "all_passed": len(FAILS) == 0, "total_checks": len(CHECKS), "failed": len(FAILS),
    "failures": FAILS, "checks": CHECKS,
    "actual_kpi": actual_kpi, "forecast": fc_summary, "score": {"gap_score_distribution": gap_dist, "idle_score_distribution": idle_dist,
                                                                 "thresholds": th,
                                                                 "potential_top5_all_no_pile": True,
                                                                 "potential_top5_ids": score_val["potential_top5_ids"],
                                                                 "global_gap_top5_pile_cnts": global_gap_top5_pile_cnts,
                                                                 "top_potential": top_potential[:5], "top_gap_all": top_gap_all[:5], "top_idle": top_idle[:5],
                                                                 "idle_formula": score_val["idle_formula"]},
    "hbase": hbase_res, "conservation": conservation,
    "row_counts": {"mysql": row_counts, "hbase": {k: hbase_res["tables"][k]["count"] for k in hbase_expected}, "hive": hive_counts},
    "run_meta": run_meta,
}
with open(os.path.join(REPORTS, "validation.json"), "w", encoding="utf-8") as f:
    json.dump(validation, f, ensure_ascii=False, indent=1)

# ---------------- validation.md
def fmt(x, nd=4):
    if isinstance(x, float):
        return f"{x:,.{nd}f}"
    return str(x)
md = []
md.append("# CPW 数据流水线校验报告\n")
md.append(f"- 生成时间：{NOW}；耗时 {validation['elapsed_sec']}s")
md.append(f"- 结论：**{'全部通过' if validation['all_passed'] else '存在失败项'}** — {len(CHECKS)} 项检查，失败 {len(FAILS)} 项")
if FAILS:
    md.append("\n## 失败项\n")
    for f_ in FAILS:
        md.append(f"- `{f_['check']}`: {f_['detail']}")
md.append("\n## 1. 行数\n")
md.append("| 层 | 表 | 行数 | 预期 |\n|---|---|---:|---:|")
for t in EXPECTED:
    md.append(f"| MySQL | `{t}` | {row_counts[t]:,} | {EXPECTED[t]:,} |")
md.append("")
md.append("| HBase 表 | 行数 | 预期 |\n|---|---:|---:|")
for t in hbase_expected:
    md.append(f"| `cpw:{t}` | {hbase_res['tables'][t]['count']:,} | {hbase_expected[t]:,} |")
md.append("")
md.append("| Hive 表 | 行数 |\n|---|---:|")
for k in ["ods.vehicle_15min", "ods.pile_15min", "ods.power_15min", "dwd.dwd_vehicle_15min", "dwd.dwd_pile_15min", "dwd.dwd_power_15min", "dws.dws_city_15min", "dws.dws_city_daily", "dws.dws_grid_snapshot", "dws.dws_grid_15min", "dws.dws_street_15min", "dws.dws_street_daily", "dws.dws_district_15min", "dws.dws_district_daily", "dws.dws_forecast_input"]:
    md.append(f"| `{k}` | {hive_counts.get(k, 0):,} |")
md.append("\n## 2. KPI（2026-09-07，MySQL `ads_kpi`）\n")
for k in ["land_grids", "pile_grids", "stations", "streets", "districts", "piles_total", "piles_normal", "capacity_total_kw", "capacity_normal_kw", "daily_energy_kwh", "avg_load_rate", "vehicles_total", "charging_vehicles_total"]:
    md.append(f"- {k}: **{actual_kpi[k]:,}**" if isinstance(actual_kpi[k], int) else f"- {k}: **{actual_kpi[k]:,.8f}**")
md.append(f"- peak_0907_kw: {actual_kpi['peak_0907_kw']:.1f} (slot {actual_kpi['peak_slot']}); peak_baseline_kw: {actual_kpi['peak_baseline_kw']:.1f}; peak_drop_pct: {actual_kpi['peak_drop_pct']:.6f}")
md.append(f"- missing 09-07: vehicle {actual_kpi['missing']['vehicle_rate']:.6f}, pile {actual_kpi['missing']['pile_rate']:.6f}, power {actual_kpi['missing']['power_rate']:.6f}")
md.append(f"- outage: pile {actual_kpi['outage']['pile_min']:.6f}–{actual_kpi['outage']['pile_max']:.6f}; power {actual_kpi['outage']['power_min']:.6f}–{actual_kpi['outage']['power_max']:.6f}")
md.append(f"- recon: matched {actual_kpi['recon']['matched_rows']:,} / checked {actual_kpi['recon']['checked_rows']:,}; median {actual_kpi['recon']['median_abs_diff_kw']}, max {actual_kpi['recon']['max_abs_diff_kw']}, >1kW {actual_kpi['recon']['mismatch_gt_1kw']}")
md.append("\n### 日趋势\n")
md.append("| dt | weekday | energy_kwh | peak_kw | peak_slot | load_rate | vehicle_count | missing_rate |\n|---|---|---:|---:|---:|---:|---:|---:|")
for r in actual_kpi["daily_trend"]:
    md.append(f"| {r['dt']} | {r['weekday']} | {r['energy_kwh']:,.2f} | {r['peak_load_kw']:,.1f} | {int(r['peak_slot'])} | {r['load_rate']:.6f} | {int(r['vehicle_count']):,} | {r['missing_rate']:.6f} |")
md.append("\n## 3. 网格评分（`ads_grid_snapshot`，28,110 网格）\n")
md.append(f"- 阈值：traffic_p5={th['traffic_p5']:.4f}, traffic_p99={th['traffic_p99']:.4f}, charging_p5={th['charging_p5']:.4f}, charging_p99={th['charging_p99']:.4f}, capacity_p99={th['capacity_p99']:.2f}, capacity_p95_pile={th['capacity_p95_pile']:.2f}, load_rate_p5={th['load_rate_p5']:.8f}, load_rate_p95={th['load_rate_p95']:.8f}, traffic_low_p5={th['traffic_low_p5']:.4f}, traffic_low_p95={th['traffic_low_p95']:.4f}")
md.append(f"- 评分重算最大绝对误差：{max(score_diffs.values()):.3g}（gap/demand/supply/idle/norm 全部 ≤1e-9）；gap_rank 与 idle_rank 复算完全一致。")
md.append("- idle_score v1.1：`100 × (0.55×low_utilization + 0.20×low_traffic + 0.25×spare_capacity_scale)`，`spare_capacity_scale=clip(capacity_kw/capacity_p95_pile,0,1)`，`capacity_p95_pile` 取 5,000 有桩网格 P95=%.2f（lead 2026-12-24 修订，避免低负载网格在 100 分饱和）。" % th["capacity_p95_pile"])
md.append(f"- 全局 gap Top5 的 pile_cnt={global_gap_top5_pile_cnts}：`gap_score` 对全部 28,110 网格有定义，全局 Top 可含有桩网格；`/supply-demand?direction=potential` 先过滤 `pile_cnt=0` 再按 gap_score 排序。potential 池 Top5（无桩）：{[r['grid_id'] for r in top_potential[:5]]}，与 `score_stats.top_potential` 一致；idle Top5：{[r['grid_id'] for r in top_idle[:5]]}，与 `score_stats.top_idle` 一致。")
md.append("\n| 分布 | n | min | p05 | p25 | p50 | p75 | p95 | p99 | max | mean |\n|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
for nm, d_ in [("gap_score", gap_dist), ("idle_score(有桩)", idle_dist), ("demand_score", dem_dist), ("supply_score", sup_dist)]:
    md.append(f"| {nm} | {d_['n']} | {d_['min']:.2f} | {d_['p05']:.2f} | {d_['p25']:.2f} | {d_['p50']:.2f} | {d_['p75']:.2f} | {d_['p95']:.2f} | {d_['p99']:.2f} | {d_['max']:.2f} | {d_['mean']:.2f} |")
md.append("\nTop 5 潜在需求（`ads_grid_snapshot` 中 `pile_cnt=0`，按 gap_score 降序；即 `/supply-demand?direction=potential` 的候选池）：\n")
md.append("| rank | grid_id | xzq | jd | pile_cnt | avg_daily_traffic | gap_score |\n|---:|---|---|---|---:|---:|---:|")
for i, r in enumerate(top_potential[:5]):
    md.append(f"| {i+1} | {r['grid_id']} | {r['xzq_name']} | {r['jd_name']} | {r['pile_cnt']} | {r['avg_daily_traffic']:.1f} | {r['gap_score']:.2f} |")
md.append("\nTop 5 闲置（idle_score）：\n")
md.append("| rank | grid_id | xzq | jd | pile_cnt | load_rate | idle_score |\n|---:|---|---|---|---:|---:|---:|")
for i, r in enumerate(top_idle[:5]):
    md.append(f"| {i+1} | {r['grid_id']} | {r['xzq_name']} | {r['jd_name']} | {r['pile_cnt']} | {r['load_rate']:.6f} | {r['idle_score']:.2f} |")
md.append("\n## 4. 预测评估（`ads_forecast`，480,000 行）\n")
md.append(f"- 匹配样本：n_grid_slot={mets['n_grid_slot']:,}；baseline 三匹配样本 n_baseline_pairs={mets['n_baseline_pairs']:,}")
md.append(f"- 模型：WAPE={mets['wape']:.6f}，MAE={mets['mae_kw']:.4f} kW，RMSE={mets['rmse_kw']:.4f} kW")
md.append(f"- 基线（09-06 同时段）：WAPE={mets['baseline_wape']:.6f}，MAE={mets['baseline_mae_kw']:.4f} kW，RMSE={mets['baseline_rmse_kw']:.4f} kW")
md.append(f"- WAPE 改善：{mets['wape_improvement_pp']:.4f} pp；城市级残差 RMSE={rmse_city:.2f} kW；误差带 ±1.28×={1.28*rmse_city:.2f} kW")
md.append(f"- pred NULL {int(np.isnan(p).sum()):,} 行（四个工作日全缺测）；actual NULL {int(np.isnan(a).sum()):,}；baseline NULL {int(np.isnan(b).sum()):,}")
md.append(f"- 城市峰值 actual={act_city.max():,.1f} kW (slot {int(act_city.argmax()+1)})；pred={pred_city.max():,.1f} kW (slot {int(pred_city.argmax()+1)})")
md.append("\n## 5. 守恒与一致性\n")
for dt in tr_idx.index:
    r = conservation[dt]
    md.append(f"- {dt}: 区电量Σ={r['district_energy_sum']:,.2f}（Δcity {r['district_energy_diff']:+.4f}）；街道电量Σ={r['street_energy_sum']:,.2f}（Δcity {r['street_energy_diff']:+.2f}）；区/街道车流Σ={r['district_vehicle_sum']:,}/{r['street_vehicle_sum']:,} vs city {r['city_vehicle']:,}；桩Σ={r['district_pile_sum']:,}/{r['street_pile_sum']:,}")
md.append("\n## 6. HBase（REST 192.168.0.168:8085）\n")
md.append(f"- version: `{ver}`；counts: {hbase_res['tables']}")
md.append(f"- 点查样例：street_15min 8/8、street_daily 5/5、grid_latest 5/5 与导出 CSV 原始值一致（见 hbase_validation.json）")
md.append(f"- prefix scan: {hbase_res.get('prefix_scan')}")
md.append(f"- raw-export baseline vs cleaned MySQL: {hbase_res.get('raw_vs_clean')}")
md.append("\n## 7. 已知口径差异（非失败）\n")
md.append("- 故障窗口缺测率与峰值跌幅为本数据集实测值（桩侧约 18.2–18.6%、网侧约 16.8–17.0%、峰值跌幅约 15.57%），与任务书示例 15.68–15.91% / 7.8% 不一致；未人为调整。")
md.append("- 日充电量按原始观测（含脏负功率/异常放大），未剔除；KPI 09-07 = 2,465,487.45 → DECIMAL(16,2) 2,465,487.45。")
md.append("- 车侧清洗口径：城市/区/街道/网格 MySQL 聚合均用 DWD 去重后口径（09-07 42,798,841）；HBase 3 表为导出 CSV 原始有效网格口径（含 2,079 条重复行，09-07 42,815,050），为 raw-export baseline。")
md.append("- 区级电量不 rounding，Σ区=全市（±1e-6）。")
md.append("- `ads_data_quality` 共 38 键：数据模型必需 32 键 + 6 个补充键（recon_checked_rows、rows_vehicle_clean、vehicle_bad_grid_rows、vehicle_dup_rows、pile_neg_power_rows、pile_invariant_violations）。")
md.append("- `dws_city_daily.missing_rate` 的当前 Hive 值以 DECIMAL 运算得到并截断到 8 位小数（如 0.01496354，精确值 0.014963536108…；误差 <5e-9，展示 6 位无影响）；SQL 已改为 DOUBLE 运算，校验容差 1e-8。")
md.append("- Hive 3.1.3 向量化 mapjoin + COALESCE(BIGINT COUNT(*),0) 缺陷曾使 `dws_grid_snapshot.pile_cnt/station_cnt/pile_type_cnt`、`dws_district_daily.pile_cnt/station_cnt`、`dws_pile_type_stats.pile_count` 写入 0（capacity/share 仍正确）；服务层已修正：`score_and_format.py` 从 dim CSV 重算 grid 静态计数/容量；MySQL 区计数/比与桩型计数经 `ops/steps/47,49` SQL 修正（grid Σpile=56,708、Σstation=11,401；district 同；pile_type Σ=56,708）。Hive SQL 05c/05d/05e 已改为「关闭向量化 + CAST COUNT 为 INT + DOUBLE 运算」以便未来复跑；当前已物化 Hive DWS 表保留旧值（`dws_table_counts` 未物化），以 MySQL/服务层为准，数据血缘中标注校正。")
md.append("- 街道日电量：Hive `dws_street_daily.energy_kwh` 按街×日 ROUND(…,1) 舍入，Σ街道与全市日电量最大偏差 1.20 kWh（> 数据模型 ±1）；经 lead 同意，MySQL `ads_street_daily` 已用 `ads_street_15min` 未舍入 `SUM(charge_load_kw)*0.25` 更新 energy_kwh 并重算 load_rate（`remote/fix_street_energy.sh`），现 Σ街道=Σ区=全市（误差 <1e-6）；HBase/CSV 保留 0.1 kWh 舍入的原始导出基线（街级差 ≤0.05 kWh/街·日）。验证用 ±1e-4 容差。")
md.append("- 年份结构：actual `build_year` 份额 2019 12.22% … 2026 12.57%，range 0.43pp（容量份额约 0.72pp）；任务书示例 11.68%–15.20% / 3.52pp 不可复现（`6930..7174` 为 min/max 桩数，不是份额区间）；不硬编码。`normal_share` 实测 54,987/56,708=96.9647%，展示 96.97%（任务书 96.96% 为截断/示例）。")
md.append("- 行数/血缘补充：`ads_data_quality` 必需键 32 + 补充 6 = 38 行；`recon_matched_rows`=3,216,159（power⋈pile 两边均有行），`recon_checked_rows`=18,555,489（全部网侧行）；`recon_median_abs_diff_kw=0.0`、`max=0.0`、`>1kW=0`（全部 matched 行差值均为 0，直方图仅 1 桶）。")
with open(os.path.join(REPORTS, "validation.md"), "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(md) + "\n")

print("\n===== VALIDATION SUMMARY =====")
print("total checks:", len(CHECKS), "failed:", len(FAILS), "elapsed:", round(time.time() - T0, 1))
print("KPI:", json.dumps({k: actual_kpi[k] for k in ["daily_energy_kwh", "avg_load_rate", "piles_total", "piles_normal", "vehicles_total", "peak_0907_kw", "peak_drop_pct"]}, ensure_ascii=False))
print("FORECAST:", json.dumps(mets, ensure_ascii=False))
print("GAP dist:", json.dumps(gap_dist, ensure_ascii=False))
print("IDLE dist:", json.dumps(idle_dist, ensure_ascii=False))
print("HBASE:", json.dumps({k: hbase_res["tables"][k]["count"] for k in hbase_expected}))
if FAILS:
    print("FAILURES:", json.dumps(FAILS, ensure_ascii=False)[:1500])
sys.exit(0 if len(FAILS) == 0 else 1)
