"""测试用 SQLite 假库：完整 20 张表 + 合成数据（不依赖真实 MySQL）。

数据规模刻意缩小（16 区 / 32 街道 / 80 网格 / 30 有桩网格 / 600 根桩），但保留真实
数据的关键结构特征：
* 16 个区、5 个郊区（青浦/松江/奉贤/金山/崇明）；
* 30 个有桩网格 + 50 个无桩网格（其中崇明区 5 个网格全部无桩 → 区级 load_rate / 车桩比 null）；
* 故障窗口 slot 69..80：偶数区有桩网格的 charge_load 缺测（NULL），其余有效；
* 09-07 为故障日，09-05/06 周末；
* 一个 gap_score 同分对（按 avg_daily_traffic 降序打破）与 idle_score 同分组（按 load_rate 升序打破）；
* 预测表 actual / pred / baseline 各有缺测，用于验证匹配样本口径。

测试期望值均由测试直接对同一 SQLite 连接做独立 SQL/暴力计算得到，不写死魔数。
"""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any

# --------------------------------------------------------------------------
# 维度常量
# --------------------------------------------------------------------------
DISTRICTS: list[str] = [
    "黄浦区", "徐汇区", "长宁区", "静安区", "普陀区", "虹口区", "杨浦区", "闵行区",
    "宝山区", "嘉定区", "浦东新区", "金山区", "松江区", "青浦区", "奉贤区", "崇明区",
]
SUBURBAN: list[str] = ["青浦区", "松江区", "奉贤区", "金山区", "崇明区"]
DATES: list[str] = [f"2026-09-0{d}" for d in range(1, 8)]
LATEST = "2026-09-07"
FAULT_DAY = "2026-09-07"
FAULT_START, FAULT_END = 69, 80
SLOTS = 96
N_DISTRICTS = 16
N_STREETS_PER_DISTRICT = 2
N_GRIDS_PER_DISTRICT = 5
PILE_DISTRICTS = 15  # 崇明区（index 15）无桩
STREET_A_GRIDS = 3
STREET_B_GRIDS = 2

WEEKDAYS_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

# 每日相对系数：09-01..09-07（09-07=1.0）
DAY_FACTOR: list[float] = [0.90, 0.915, 0.93, 0.945, 0.96, 0.975, 1.0]

# 12 类桩型：type -> (group, rated_kw, sort_order, pile_count)
PILE_TYPES: list[tuple[str, str, int, int, int]] = [
    ("ac", "ac", 7, 1, 351),
    ("dc_30", "dc", 30, 2, 40),
    ("v2g_30", "v2g", 30, 3, 10),
    ("dc_60", "dc", 60, 4, 30),
    ("v2g_60", "v2g", 60, 5, 8),
    ("dc_120", "dc", 120, 6, 40),
    ("v2g_120", "v2g", 120, 7, 12),
    ("v2g_inf", "unlimited", 150, 8, 10),
    ("dc_250", "dc", 250, 9, 20),
    ("dc_480", "dc", 480, 10, 39),
    ("dc_inf", "unlimited", 600, 11, 20),
    ("dc_1k", "dc", 1000, 12, 20),
]
OPERATORS: list[tuple[str, int]] = [
    ("国网电动", 110), ("特来电", 105), ("星星充电", 100), ("云快充", 98), ("小桔充电", 95), ("蔚来的", 92),
]
YEAR_COUNTS: list[tuple[int, int]] = [
    (2019, 70), (2020, 75), (2021, 80), (2022, 85), (2023, 70), (2024, 60), (2025, 80), (2026, 80),
]
STATUS_COUNTS: list[tuple[str, int]] = [("正常", 580), ("检修", 10), ("离线", 6), ("故障", 4)]


def district_has_piles(i: int) -> bool:
    return i < PILE_DISTRICTS


def street_ids(i: int) -> tuple[str, str]:
    return f"S{2 * i + 1:03d}", f"S{2 * i + 2:03d}"


def street_names(i: int) -> tuple[str, str]:
    return f"{DISTRICTS[i]}第一街道", f"{DISTRICTS[i]}第二街道"


def grid_id(i: int, j: int) -> str:
    return f"{100 + i}_{200 + j}"


def grid_coords(i: int, j: int) -> tuple[float, float]:
    return round(121.40 + 0.02 * i + 0.001 * j, 4), round(31.10 + 0.02 * i + 0.001 * j, 4)


# --------------------------------------------------------------------------
# 时间序列公式（seed 与测试共用，测试不依赖这些函数而以 SQL/暴力计算为准）
# --------------------------------------------------------------------------
def grid_load(i: int, j: int, slot: int) -> float | None:
    """有桩网格 (i<15, j∈{0,1}) 的 15min 充电负荷；故障窗口内偶数区缺测（NULL）。"""
    if i >= PILE_DISTRICTS or j not in (0, 1):
        return None
    if FAULT_START <= slot <= FAULT_END and i % 2 == 0:
        return None
    base = 20 + 2 * i if j == 0 else 25 + 2 * i
    return base + 0.5 * slot


def grid_capacity(i: int, j: int) -> float:
    if i >= PILE_DISTRICTS:
        return 0.0
    return 3000.0 if j == 0 else (1000.0 if j == 1 else 0.0)


def grid_pile_cnt(i: int, j: int) -> int:
    if i >= PILE_DISTRICTS:
        return 0
    return 30 if j == 0 else (10 if j == 1 else 0)


def grid_energy(i: int, j: int) -> float:
    """由分时负荷积分得到（0.25 × Σ非空 charge_load）；无桩网格为 0.0。"""
    total = 0.0
    for slot in range(1, SLOTS + 1):
        load = grid_load(i, j, slot)
        if load is not None:
            total += load
    return round(total * 0.25, 4)


def grid_daily_vehicle(i: int, j: int) -> int:
    return 96 * (100 + 3 * i + j) + 2 * (SLOTS * (SLOTS + 1) // 2)


def grid_daily_charging(i: int, j: int) -> int:
    return 96 * (10 + i + j)


def grid_slot_vehicle(i: int, j: int, slot: int) -> int:
    return 100 + 2 * slot + 3 * i + j


def grid_slot_charging(i: int, j: int, slot: int) -> int:
    return 10 + i + j


def street_slot_values(i: int, street_part: int, slot: int) -> dict[str, float]:
    """街道 A（网格 j=0,1,2）/ B（j=3,4）的 15min 聚合。"""
    if street_part == 0:
        load = 0.0
        for j in (0, 1, 2):
            value = grid_load(i, j, slot)
            if value is not None:
                load += value
        veh = sum(grid_slot_vehicle(i, j, slot) for j in (0, 1, 2))
        chg = sum(grid_slot_charging(i, j, slot) for j in (0, 1, 2))
    else:
        load = 0.0
        veh = sum(grid_slot_vehicle(i, j, slot) for j in (3, 4))
        chg = sum(grid_slot_charging(i, j, slot) for j in (3, 4))
    return {"veh": veh, "chg": chg, "load": round(load, 4), "station_load": round(load * 1.5, 4), "pv": 0.0}


# --------------------------------------------------------------------------
# DDL
# --------------------------------------------------------------------------
DDL = """
CREATE TABLE dim_grid (
    grid_id TEXT PRIMARY KEY, xzq_name TEXT, jd_name TEXT, street_code TEXT,
    lon REAL, lat REAL, x_row INTEGER, y_row INTEGER, big_grid_id TEXT
);
CREATE TABLE dim_district (
    xzq_name TEXT PRIMARY KEY, adcode TEXT, is_suburban INTEGER, grid_cnt INTEGER, street_cnt INTEGER
);
CREATE TABLE dim_street (
    street_code TEXT PRIMARY KEY, street TEXT, xzq_name TEXT, grid_cnt INTEGER, pile_cnt INTEGER
);
CREATE TABLE dim_pile_info (
    pile_id TEXT PRIMARY KEY, station_id TEXT, grid_id TEXT, pile_type TEXT,
    rated_power_kw INTEGER, operator TEXT, build_year INTEGER, status TEXT
);
CREATE TABLE dim_station_info (
    station_id TEXT PRIMARY KEY, station_name TEXT, grid_id TEXT, xzq_name TEXT,
    operator TEXT, pile_cnt INTEGER, total_power_kw REAL, build_year INTEGER, v2g_capable INTEGER
);
CREATE TABLE dim_pile_type (
    pile_type TEXT PRIMARY KEY, label TEXT, group_key TEXT, rated_power_kw INTEGER, sort_order INTEGER
);
CREATE TABLE dim_operator (operator TEXT PRIMARY KEY, sort_order INTEGER);
CREATE TABLE ads_kpi (
    dt TEXT PRIMARY KEY, land_grids INTEGER, pile_grids INTEGER, stations INTEGER, streets INTEGER,
    districts INTEGER, piles_total INTEGER, piles_normal INTEGER,
    capacity_total_kw REAL, capacity_normal_kw REAL, daily_energy_kwh REAL,
    avg_load_rate REAL, vehicles_total INTEGER, charging_vehicles_total INTEGER,
    vehicle_rows INTEGER, pile_rows INTEGER, power_rows INTEGER
);
CREATE TABLE ads_daily_trend (
    dt TEXT PRIMARY KEY, weekday TEXT, is_weekend INTEGER, is_fault_day INTEGER,
    energy_kwh REAL, peak_load_kw REAL, peak_slot INTEGER, avg_load_kw REAL, load_rate REAL,
    vehicle_count INTEGER, charging_vehicle_count INTEGER, missing_rate REAL
);
CREATE TABLE ads_city_15min (
    dt TEXT, slot INTEGER, time_str TEXT, charge_load_kw REAL, station_load_kw REAL,
    pv_gen_kw REAL, vehicle_count INTEGER, charging_vehicle_count INTEGER,
    is_fault_window INTEGER, PRIMARY KEY (dt, slot)
);
CREATE TABLE ads_district_daily (
    dt TEXT, xzq_name TEXT, grid_cnt INTEGER, street_cnt INTEGER, pile_cnt INTEGER,
    station_cnt INTEGER, capacity_kw REAL, energy_kwh REAL, avg_power_kw REAL, load_rate REAL,
    vehicle_count INTEGER, charging_vehicle_count INTEGER, avg_daily_traffic REAL,
    vehicle_pile_ratio REAL, PRIMARY KEY (dt, xzq_name)
);
CREATE TABLE ads_district_15min (
    dt TEXT, slot INTEGER, xzq_name TEXT, charge_load_kw REAL, station_load_kw REAL,
    pv_gen_kw REAL, vehicle_count INTEGER, charging_vehicle_count INTEGER,
    is_fault_window INTEGER, PRIMARY KEY (dt, slot, xzq_name)
);
CREATE TABLE ads_pile_type_stats (
    pile_type TEXT PRIMARY KEY, label TEXT, group_key TEXT, rated_power_kw INTEGER,
    sort_order INTEGER, pile_count INTEGER, pile_share REAL, capacity_kw REAL, capacity_share REAL
);
CREATE TABLE ads_supply_structure (
    dimension TEXT, item_key TEXT, label TEXT, pile_count INTEGER, share REAL,
    sort_order INTEGER, PRIMARY KEY (dimension, item_key)
);
CREATE TABLE ads_grid_snapshot (
    dt TEXT, grid_id TEXT, xzq_name TEXT, jd_name TEXT, lon REAL, lat REAL,
    pile_cnt INTEGER, station_cnt INTEGER, capacity_kw REAL, pile_type_cnt INTEGER,
    energy_kwh REAL, avg_load_kw REAL, load_rate REAL,
    daily_vehicle_count INTEGER, daily_charging_vehicle_count INTEGER,
    avg_daily_traffic REAL, avg_daily_charging_vehicles REAL, vehicle_pile_ratio REAL,
    demand_score REAL, supply_score REAL, gap_score REAL, idle_score REAL,
    gap_rank INTEGER, idle_rank INTEGER,
    traffic_norm REAL, charging_norm REAL, shortage_norm REAL,
    PRIMARY KEY (dt, grid_id)
);
CREATE TABLE ads_grid_15min (
    dt TEXT, slot INTEGER, grid_id TEXT,
    charge_load_kw REAL, station_load_kw REAL, pv_gen_kw REAL,
    vehicle_count INTEGER, charging_vehicle_count INTEGER, load_rate REAL,
    is_fault_window INTEGER, PRIMARY KEY (dt, slot, grid_id)
);
CREATE TABLE ads_street_daily (
    dt TEXT, street_code TEXT, street TEXT, xzq_name TEXT, grid_cnt INTEGER,
    pile_cnt INTEGER, capacity_kw REAL, energy_kwh REAL, load_peak_kw REAL, load_avg_kw REAL,
    load_rate REAL, vehicle_count INTEGER, charging_vehicle_count INTEGER,
    avg_daily_traffic REAL, vehicle_pile_ratio REAL, PRIMARY KEY (dt, street_code)
);
CREATE TABLE ads_street_15min (
    dt TEXT, slot INTEGER, street_code TEXT, street TEXT, xzq_name TEXT,
    vehicle_count INTEGER, charging_vehicle_count INTEGER, charge_load_kw REAL,
    station_load_kw REAL, pv_gen_kw REAL, pile_cnt INTEGER, pile_occupied REAL,
    is_fault_window INTEGER, PRIMARY KEY (dt, slot, street_code)
);
CREATE TABLE ads_forecast (
    dt TEXT, slot INTEGER, grid_id TEXT, actual_kw REAL, pred_kw REAL, baseline_kw REAL,
    PRIMARY KEY (dt, slot, grid_id)
);
CREATE TABLE ads_data_quality (
    metric_key TEXT PRIMARY KEY, metric_value REAL, note TEXT
);
"""


def _insert_many(conn: sqlite3.Connection, table: str, columns: list[str], rows: list[tuple[Any, ...]]) -> None:
    if not rows:
        return
    placeholders = ",".join("?" for _ in columns)
    sql = f"INSERT INTO {table} ({','.join(columns)}) VALUES ({placeholders})"
    conn.executemany(sql, rows)


def _weekday_cn(dt: str) -> str:
    return WEEKDAYS_CN[date.fromisoformat(dt).weekday()]


def build_fake_db(*, quality_overrides: dict[str, float | None] | None = None) -> sqlite3.Connection:
    """构建并返回内存 SQLite 假库（已提交）。

    ``quality_overrides``：{metric_key: value}，value=None 表示删除该质量指标键（用于缺键测试）。
    """
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(DDL)

    # ------------------------------------------------------------------
    # 维度
    # ------------------------------------------------------------------
    district_rows = []
    street_rows = []
    grid_rows = []
    for i, district in enumerate(DISTRICTS):
        district_rows.append((district, f"3101{i:02d}", 1 if district in SUBURBAN else 0, 5, 2))
        sids = street_ids(i)
        snames = street_names(i)
        for part in (0, 1):
            street_rows.append((sids[part], snames[part], district, 3 if part == 0 else 2, 40 if (part == 0 and district_has_piles(i)) else 0))
        for j in range(5):
            lon, lat = grid_coords(i, j)
            grid_rows.append(
                (
                    grid_id(i, j), district, snames[0] if j <= 2 else snames[1],
                    sids[0] if j <= 2 else sids[1], lon, lat, i + 1, j + 1, f"B{i:02d}",
                )
            )
    _insert_many(conn, "dim_district", ["xzq_name", "adcode", "is_suburban", "grid_cnt", "street_cnt"], district_rows)
    _insert_many(conn, "dim_street", ["street_code", "street", "xzq_name", "grid_cnt", "pile_cnt"], street_rows)
    _insert_many(conn, "dim_grid", ["grid_id", "xzq_name", "jd_name", "street_code", "lon", "lat", "x_row", "y_row", "big_grid_id"], grid_rows)

    # 桩型
    _insert_many(
        conn, "dim_pile_type", ["pile_type", "label", "group_key", "rated_power_kw", "sort_order"],
        [(t, t, g, kw, order) for t, g, kw, order, _ in PILE_TYPES],
    )
    _insert_many(conn, "dim_operator", ["operator", "sort_order"], [(op, idx + 1) for idx, (op, _) in enumerate(OPERATORS)])

    # 站（每有桩区 3 座；V2G 站 10 座）
    stations = []
    v2g_left = 10
    for i in range(PILE_DISTRICTS):
        for k in range(3):
            sid = f"ST{i:02d}{k}"
            stations.append((sid, f"{DISTRICTS[i]}充电站{k + 1}", grid_id(i, 0 if k < 2 else 1), DISTRICTS[i], "国网电动", 20, 3000.0, 2020 + (k % 5), 1 if v2g_left > 0 else 0))
            if v2g_left > 0:
                v2g_left -= 1
    _insert_many(
        conn, "dim_station_info",
        ["station_id", "station_name", "grid_id", "xzq_name", "operator", "pile_cnt", "total_power_kw", "build_year", "v2g_capable"],
        stations,
    )

    # 桩明细（600 根，仅用于表齐全；后端接口不读该表）
    pile_rows = []
    pile_seq = 0
    for i in range(PILE_DISTRICTS):
        for j in range(2):
            for n in range(grid_pile_cnt(i, j)):
                ptype = PILE_TYPES[pile_seq % len(PILE_TYPES)][0]
                pile_rows.append(
                    (f"P{pile_seq:06d}", f"ST{i:02d}{j}", grid_id(i, j), ptype, 7, "国网电动", 2020 + (pile_seq % 6),
                     "正常" if pile_seq % 20 != 0 else "检修")
                )
                pile_seq += 1
    _insert_many(
        conn, "dim_pile_info", ["pile_id", "station_id", "grid_id", "pile_type", "rated_power_kw", "operator", "build_year", "status"],
        pile_rows,
    )

    # ------------------------------------------------------------------
    # 网格快照（80 网格）
    # ------------------------------------------------------------------
    snapshot_rows: list[dict[str, Any]] = []
    for i in range(N_DISTRICTS):
        for j in range(5):
            gid = grid_id(i, j)
            lon, lat = grid_coords(i, j)
            pile = grid_pile_cnt(i, j)
            cap = grid_capacity(i, j)
            energy = round(grid_energy(i, j), 2) if pile > 0 else 0.0
            daily_veh = grid_daily_vehicle(i, j)
            daily_chg = grid_daily_charging(i, j)
            idx = i * 5 + j
            gap = round(100.0 - idx * 0.8, 2)
            if idx in (2, 4):
                gap = 98.0  # 人为制造同分：按 avg_daily_traffic 降序打破（idx4 的日均车流更大）
            idle = (40.0 + 3 * ((i * 2 + j) % 10)) if pile > 0 else None
            snapshot_rows.append(
                {
                    "dt": LATEST,
                    "grid_id": gid,
                    "xzq_name": DISTRICTS[i],
                    "jd_name": street_names(i)[0] if j <= 2 else street_names(i)[1],
                    "lon": lon,
                    "lat": lat,
                    "pile_cnt": pile,
                    "station_cnt": 2 if (j == 0 and i < PILE_DISTRICTS) else (1 if (j == 1 and i < PILE_DISTRICTS) else 0),
                    "capacity_kw": cap,
                    "pile_type_cnt": 3 if (j == 0 and i < PILE_DISTRICTS) else (1 if (j == 1 and i < PILE_DISTRICTS) else 0),
                    "energy_kwh": energy,
                    "avg_load_kw": round(energy / 24.0, 4),
                    "load_rate": round(energy / (cap * 24.0), 8) if cap > 0 else None,
                    "daily_vehicle_count": daily_veh,
                    "daily_charging_vehicle_count": daily_chg,
                    "avg_daily_traffic": float(daily_veh),
                    "avg_daily_charging_vehicles": float(daily_chg),
                    "vehicle_pile_ratio": round(daily_veh / pile, 4) if pile > 0 else None,
                    "demand_score": round(60.0 - i + j, 2),
                    "supply_score": round(30.0 + i, 2),
                    "gap_score": gap,
                    "idle_score": idle,
                    "traffic_norm": round(0.1 * (i % 5) + 0.05 * j, 4),
                    "charging_norm": round(0.05 * (j + 1) + 0.01 * i, 4),
                    "shortage_norm": 1.0 if pile == 0 else 0.5,
                }
            )
    # 排名：gap 全 80 网格；idle 仅有桩 30 网格
    gap_sorted = sorted(snapshot_rows, key=lambda r: (-r["gap_score"], -r["avg_daily_traffic"], r["grid_id"]))
    for rank, row in enumerate(gap_sorted, start=1):
        row["gap_rank"] = rank
    idle_sorted = sorted(
        [r for r in snapshot_rows if r["pile_cnt"] > 0],
        key=lambda r: (-r["idle_score"], r["load_rate"] if r["load_rate"] is not None else float("inf"), r["grid_id"]),
    )
    for rank, row in enumerate(idle_sorted, start=1):
        row["idle_rank"] = rank
    for row in snapshot_rows:
        row.setdefault("idle_rank", None)
    snapshot_cols = [
        "dt", "grid_id", "xzq_name", "jd_name", "lon", "lat", "pile_cnt", "station_cnt", "capacity_kw",
        "pile_type_cnt", "energy_kwh", "avg_load_kw", "load_rate", "daily_vehicle_count",
        "daily_charging_vehicle_count", "avg_daily_traffic", "avg_daily_charging_vehicles",
        "vehicle_pile_ratio", "demand_score", "supply_score", "gap_score", "idle_score", "gap_rank",
        "idle_rank", "traffic_norm", "charging_norm", "shortage_norm",
    ]
    _insert_many(conn, "ads_grid_snapshot", snapshot_cols, [tuple(r[c] for c in snapshot_cols) for r in snapshot_rows])

    # ------------------------------------------------------------------
    # 网格分时（30 有桩网格 × 96）
    # ------------------------------------------------------------------
    grid15_rows = []
    for i in range(PILE_DISTRICTS):
        for j in (0, 1):
            gid = grid_id(i, j)
            cap = grid_capacity(i, j)
            for slot in range(1, SLOTS + 1):
                load = grid_load(i, j, slot)
                fault = 1 if FAULT_START <= slot <= FAULT_END else 0
                if load is None:
                    grid15_rows.append((LATEST, slot, gid, None, None, None, grid_slot_vehicle(i, j, slot), grid_slot_charging(i, j, slot), None, fault))
                else:
                    grid15_rows.append(
                        (LATEST, slot, gid, round(load, 4), round(load * 1.5, 4), 0.0,
                         grid_slot_vehicle(i, j, slot), grid_slot_charging(i, j, slot), round(load / cap, 8), fault)
                    )
    _insert_many(
        conn, "ads_grid_15min",
        ["dt", "slot", "grid_id", "charge_load_kw", "station_load_kw", "pv_gen_kw", "vehicle_count", "charging_vehicle_count", "load_rate", "is_fault_window"],
        grid15_rows,
    )

    # ------------------------------------------------------------------
    # 区日表 / 街道日表（7 天）
    # ------------------------------------------------------------------
    district_daily_rows = []
    street_daily_rows = []
    for d_idx, dt in enumerate(DATES):
        factor = DAY_FACTOR[d_idx]
        for i in range(N_DISTRICTS):
            has_piles = district_has_piles(i)
            # 区日聚合 = 街道 A + 街道 B
            part_energy = []
            for part in (0, 1):
                base_energy = 0.0
                for slot in range(1, SLOTS + 1):
                    base_energy += street_slot_values(i, part, slot)["load"] * 0.25
                part_energy.append(base_energy)
            energy_a = round(part_energy[0] * factor, 2)
            energy_b = round(part_energy[1] * factor, 2)
            energy = round(energy_a + energy_b, 2)
            capacity = 4000.0 if has_piles else 0.0
            load_rate = round(energy / (capacity * 24.0), 8) if capacity > 0 else None

            # 街道
            for part in (0, 1):
                sids = street_ids(i)
                snames = street_names(i)
                p_energy = energy_a if part == 0 else energy_b
                p_cap = 4000.0 if (part == 0 and has_piles) else 0.0
                p_peak = (73.0 + 2.0 * i) * factor if (part == 0 and has_piles) else 0.0
                p_veh = 0
                p_chg = 0
                for slot in range(1, SLOTS + 1):
                    vals = street_slot_values(i, part, slot)
                    p_veh += int(vals["veh"])
                    p_chg += int(vals["chg"])
                street_daily_rows.append(
                    (
                        dt, sids[part], snames[part], DISTRICTS[i], STREET_A_GRIDS if part == 0 else STREET_B_GRIDS,
                        40 if (part == 0 and has_piles) else 0, p_cap, p_energy, round(p_peak, 2), round(p_energy / 24.0, 4),
                        round(p_energy / (p_cap * 24.0), 8) if p_cap > 0 else None,
                        p_veh, p_chg, float(p_veh), round(p_veh / 40.0, 4) if (part == 0 and has_piles) else None,
                    )
                )
            d_veh = 0
            d_chg = 0
            for slot in range(1, SLOTS + 1):
                for part in (0, 1):
                    vals = street_slot_values(i, part, slot)
                    d_veh += int(vals["veh"])
                    d_chg += int(vals["chg"])
            district_daily_rows.append(
                (
                    dt, DISTRICTS[i], 5, 2, 40 if has_piles else 0, 3 if has_piles else 0, capacity, energy,
                    round(energy / 24.0, 4), load_rate, d_veh, d_chg, float(d_veh),
                    round(d_veh / 40.0, 4) if has_piles else None,
                )
            )
    _insert_many(
        conn, "ads_district_daily",
        ["dt", "xzq_name", "grid_cnt", "street_cnt", "pile_cnt", "station_cnt", "capacity_kw", "energy_kwh", "avg_power_kw", "load_rate", "vehicle_count", "charging_vehicle_count", "avg_daily_traffic", "vehicle_pile_ratio"],
        district_daily_rows,
    )
    _insert_many(
        conn, "ads_street_daily",
        ["dt", "street_code", "street", "xzq_name", "grid_cnt", "pile_cnt", "capacity_kw", "energy_kwh", "load_peak_kw", "load_avg_kw", "load_rate", "vehicle_count", "charging_vehicle_count", "avg_daily_traffic", "vehicle_pile_ratio"],
        street_daily_rows,
    )

    # ------------------------------------------------------------------
    # 区 15min（09-07）/ 街道 15min（09-07）/ 城市 15min（7 天）
    # ------------------------------------------------------------------
    district15_rows = []
    for i in range(N_DISTRICTS):
        for slot in range(1, SLOTS + 1):
            load = 0.0
            for j in (0, 1):
                value = grid_load(i, j, slot)
                if value is not None:
                    load += value
            veh = sum(grid_slot_vehicle(i, j, slot) for j in range(5))
            chg = sum(grid_slot_charging(i, j, slot) for j in range(5))
            district15_rows.append(
                (LATEST, slot, DISTRICTS[i], round(load, 4), round(load * 1.5, 4), 0.0, veh, chg,
                 1 if FAULT_START <= slot <= FAULT_END else 0)
            )
    _insert_many(
        conn, "ads_district_15min",
        ["dt", "slot", "xzq_name", "charge_load_kw", "station_load_kw", "pv_gen_kw", "vehicle_count", "charging_vehicle_count", "is_fault_window"],
        district15_rows,
    )

    street15_rows = []
    for i in range(N_DISTRICTS):
        sids = street_ids(i)
        snames = street_names(i)
        for part in (0, 1):
            for slot in range(1, SLOTS + 1):
                vals = street_slot_values(i, part, slot)
                street15_rows.append(
                    (LATEST, slot, sids[part], snames[part], DISTRICTS[i], int(vals["veh"]), int(vals["chg"]),
                     round(vals["load"], 4), round(vals["station_load"], 4), 0.0,
                     40 if (part == 0 and district_has_piles(i)) else 0, 0.0,
                     1 if FAULT_START <= slot <= FAULT_END else 0)
                )
    _insert_many(
        conn, "ads_street_15min",
        ["dt", "slot", "street_code", "street", "xzq_name", "vehicle_count", "charging_vehicle_count", "charge_load_kw", "station_load_kw", "pv_gen_kw", "pile_cnt", "pile_occupied", "is_fault_window"],
        street15_rows,
    )

    city15_rows = []
    for d_idx, dt in enumerate(DATES):
        for slot in range(1, SLOTS + 1):
            if dt == LATEST:
                load = 0.0
                for i in range(N_DISTRICTS):
                    for j in (0, 1):
                        value = grid_load(i, j, slot)
                        if value is not None:
                            load += value
            else:
                load = 1095.0 + 15.0 * slot  # 无故障时的全市负荷
            veh = sum(grid_slot_vehicle(i, j, slot) for i in range(N_DISTRICTS) for j in range(5))
            chg = sum(grid_slot_charging(i, j, slot) for i in range(N_DISTRICTS) for j in range(5))
            city15_rows.append(
                (dt, slot, f"{(slot - 1) // 4:02d}:{((slot - 1) % 4) * 15:02d}", round(load, 4), round(load * 1.5, 4),
                 0.0, veh, chg, 1 if (dt == LATEST and FAULT_START <= slot <= FAULT_END) else 0)
            )
    _insert_many(
        conn, "ads_city_15min",
        ["dt", "slot", "time_str", "charge_load_kw", "station_load_kw", "pv_gen_kw", "vehicle_count", "charging_vehicle_count", "is_fault_window"],
        city15_rows,
    )

    # ------------------------------------------------------------------
    # KPI / 日趋势
    # ------------------------------------------------------------------
    kpi_rows = []
    trend_rows = []
    peak_by_day = [2800.0, 2820.0, 2780.0, 2800.0, 2400.0, 2380.0, 2535.0]
    missing_by_day = [0.004, 0.004, 0.005, 0.004, 0.006, 0.005, None]  # 09-07 由质量口径计算
    expected_power = 2698560
    observed_power = 2606433
    latest_missing_power = 1.0 - observed_power / expected_power
    missing_by_day[6] = latest_missing_power
    for d_idx, dt in enumerate(DATES):
        energy = round(40200.0 * DAY_FACTOR[d_idx], 2)
        avg_rate = round(energy / (60000.0 * 24.0), 10)
        kpi_rows.append(
            (dt, 80, 30, 45, 32, 16, 600, 580, 60000.0, 5800.0, energy, avg_rate, 1701120, 149760, 36151694, 3270000, 18555489)
        )
        total_veh = sum(
            sum(grid_slot_vehicle(i, j, slot) for i in range(N_DISTRICTS) for j in range(5))
            for slot in range(1, SLOTS + 1)
        )
        total_chg = sum(
            sum(grid_slot_charging(i, j, slot) for i in range(N_DISTRICTS) for j in range(5))
            for slot in range(1, SLOTS + 1)
        )
        weekday = _weekday_cn(dt)
        is_weekend = 1 if date.fromisoformat(dt).weekday() >= 5 else 0
        is_fault = 1 if dt == FAULT_DAY else 0
        trend_rows.append(
            (dt, weekday, is_weekend, is_fault, energy, peak_by_day[d_idx], 78 if d_idx < 4 else (96 if dt == LATEST else 60),
             round(energy / 24.0, 4), avg_rate, total_veh, total_chg, missing_by_day[d_idx])
        )
    _insert_many(
        conn, "ads_kpi",
        ["dt", "land_grids", "pile_grids", "stations", "streets", "districts", "piles_total", "piles_normal", "capacity_total_kw", "capacity_normal_kw", "daily_energy_kwh", "avg_load_rate", "vehicles_total", "charging_vehicles_total", "vehicle_rows", "pile_rows", "power_rows"],
        kpi_rows,
    )
    _insert_many(
        conn, "ads_daily_trend",
        ["dt", "weekday", "is_weekend", "is_fault_day", "energy_kwh", "peak_load_kw", "peak_slot", "avg_load_kw", "load_rate", "vehicle_count", "charging_vehicle_count", "missing_rate"],
        trend_rows,
    )

    # ------------------------------------------------------------------
    # 桩型 / 供给侧结构
    # ------------------------------------------------------------------
    total_piles = sum(c for *_, c in PILE_TYPES)
    total_cap = sum(c * kw for _, _, kw, _, c in PILE_TYPES)
    pile_stats_rows = []
    for ptype, group, kw, order, count in PILE_TYPES:
        cap = float(count * kw)
        pile_stats_rows.append(
            (ptype, ptype, group, kw, order, count, round(count / total_piles, 6), cap, round(cap / total_cap, 6))
        )
    _insert_many(
        conn, "ads_pile_type_stats",
        ["pile_type", "label", "group_key", "rated_power_kw", "sort_order", "pile_count", "pile_share", "capacity_kw", "capacity_share"],
        pile_stats_rows,
    )

    supply_rows: list[tuple[Any, ...]] = []
    op_total = sum(c for _, c in OPERATORS)
    for idx, (op, count) in enumerate(OPERATORS):
        supply_rows.append(("operator", op, op, count, round(count / op_total, 6), idx + 1))
    year_total = sum(c for _, c in YEAR_COUNTS)
    for idx, (year, count) in enumerate(YEAR_COUNTS):
        supply_rows.append(("year", str(year), str(year), count, round(count / year_total, 6), idx + 1))
    status_total = sum(c for _, c in STATUS_COUNTS)
    for idx, (status, count) in enumerate(STATUS_COUNTS):
        supply_rows.append(("status", status, status, count, round(count / status_total, 6), idx + 1))
    _insert_many(
        conn, "ads_supply_structure",
        ["dimension", "item_key", "label", "pile_count", "share", "sort_order"],
        supply_rows,
    )

    # ------------------------------------------------------------------
    # 预测（30 有桩网格 × 96 = 2,880 行）
    # ------------------------------------------------------------------
    forecast_rows = []
    for i in range(PILE_DISTRICTS):
        for j in (0, 1):
            gid = grid_id(i, j)
            p = i * 2 + j
            for slot in range(1, SLOTS + 1):
                base = 10.0 + p + 0.25 * slot
                actual: float | None = base
                if p % 7 == 0:
                    actual = None
                if FAULT_START <= slot <= FAULT_END and p % 3 == 0:
                    actual = None
                pred = base + (0.5 if (p + slot) % 2 == 0 else -0.5)
                baseline: float | None = None if p % 4 == 0 else base - 2.0
                forecast_rows.append((LATEST, slot, gid, actual, pred, baseline))
    _insert_many(conn, "ads_forecast", ["dt", "slot", "grid_id", "actual_kw", "pred_kw", "baseline_kw"], forecast_rows)

    # ------------------------------------------------------------------
    # 数据质量指标键（数值参照 lead 提供的真实量级；与合成分时表不必逐项相等）
    # ------------------------------------------------------------------
    expected_vehicle = 2698560
    observed_vehicle = 2528000
    expected_pile = 480000
    observed_pile = 458400
    peak_0907, peak_baseline = 2535.0, 2800.0
    quality: dict[str, tuple[float, str]] = {
        "fault_start_slot": (69.0, "09-07 故障窗口起始 slot"),
        "fault_end_slot": (80.0, "09-07 故障窗口结束 slot"),
        "missing_vehicle_rate": (1 - observed_vehicle / expected_vehicle, "09-07 车侧缺测率（有效 grid 去重后）"),
        "missing_pile_rate": (1 - observed_pile / expected_pile, "09-07 桩侧缺测率"),
        "missing_power_rate": (1 - observed_power / expected_power, "09-07 网侧缺测率"),
        "missing_vehicle_expected": (float(expected_vehicle), "28,110×96"),
        "missing_vehicle_observed": (float(observed_vehicle), "有效车侧网格时段数"),
        "missing_pile_expected": (float(expected_pile), "5,000×96"),
        "missing_pile_observed": (float(observed_pile), "桩侧实际行数"),
        "missing_power_expected": (float(expected_power), "28,110×96"),
        "missing_power_observed": (float(observed_power), "网侧实际行数"),
        "missing_vehicle_normal_rate": (0.004, "09-04 正常日车侧缺测率"),
        "missing_pile_normal_rate": (0.003, "09-04 正常日桩侧缺测率"),
        "missing_power_normal_rate": (0.004, "09-04 正常日网侧缺测率"),
        "outage_pile_min": (0.1824, "故障窗口桩侧逐 slot 缺测率最小值"),
        "outage_pile_max": (0.1862, "故障窗口桩侧逐 slot 缺测率最大值"),
        "outage_power_min": (0.1678, "故障窗口网侧逐 slot 缺测率最小值"),
        "outage_power_max": (0.1702, "故障窗口网侧逐 slot 缺测率最大值"),
        "peak_0907_kw": (peak_0907, "09-07 逐 slot 全市 SUM(charge_load) 最大值"),
        "peak_baseline_kw": (peak_baseline, "09-01..09-04 各日峰值均值"),
        "peak_drop_pct": ((peak_baseline - peak_0907) / peak_baseline, "(基线峰值均值 − 09-07 峰值)/基线峰值均值"),
        "peak_baseline_days": (4.0, "2026-09-01, 2026-09-02, 2026-09-03, 2026-09-04"),
        "recon_checked_rows": (18555489.0, "网侧全部行数"),
        "recon_matched_rows": (3123456.0, "网侧与桩侧聚合都有的配对数"),
        "recon_median_abs_diff_kw": (0.0, "|charge_load − pile_p_sum| 中位数"),
        "recon_max_abs_diff_kw": (0.2, "|charge_load − pile_p_sum| 最大值"),
        "recon_mismatch_gt_1kw": (0.0, "差 >1 kW 的配对数"),
        "station_ge_charge_violations": (0.0, "station_load < charge_load − 0.01 的行数"),
        "station_ge_charge_checked": (18555489.0, "全部网侧行数"),
        "night_pv_violations": (0.0, "22:00–06:00 pv_gen>0.01 的行数"),
        "rows_vehicle": (36151694.0, "7 天车侧原始行数"),
        "rows_pile": (3270000.0, "7 天桩侧行数（合成值）"),
        "rows_power": (18555489.0, "7 天网侧原始行数"),
    }
    if quality_overrides:
        for key, value in quality_overrides.items():
            if value is None:
                quality.pop(key, None)
            else:
                quality[key] = (float(value), quality.get(key, (0.0, ""))[1] or "override")
    _insert_many(
        conn, "ads_data_quality", ["metric_key", "metric_value", "note"],
        [(key, value, note) for key, (value, note) in quality.items()],
    )

    conn.commit()
    return conn


__all__ = [
    "DATES", "DISTRICTS", "FAULT_DAY", "FAULT_END", "FAULT_START", "LATEST", "PILE_TYPES", "SLOTS",
    "SUBURBAN", "build_fake_db", "district_has_piles", "grid_capacity", "grid_coords", "grid_daily_charging",
    "grid_daily_vehicle", "grid_energy", "grid_id", "grid_load", "grid_pile_cnt", "grid_slot_charging",
    "grid_slot_vehicle", "street_ids", "street_names", "street_slot_values",
]
