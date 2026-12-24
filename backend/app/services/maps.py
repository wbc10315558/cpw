"""空间一张图服务：/map/grid、/map/districts、/grids/{grid_id}。"""

from __future__ import annotations

import logging
import math
from typing import Any

from ..cache import TTLCache
from ..catalog import (
    MAP_DAILY,
    MAP_DAILY_DEFAULT,
    MAP_SLOT,
    MAP_SLOT_DEFAULT,
    MapMetricSpec,
)
from ..config import Settings
from ..db import DBLike
from ..errors import NotFoundError, UnprocessableError
from ..formatting import fmt_map_district_display
from ..hbase import HBaseError
from ..helpers import (
    as_float,
    as_int,
    as_str,
    percentile,
    rnd,
    slot_time_label,
)
from ..state import default_data_time
from .scales import ScaleProvider

logger = logging.getLogger("cpw.services.maps")


# ==========================================================================
# 参数解析（metric / slot / dt 组合规则）
# ==========================================================================
def resolve_map_request(
    settings: Settings, dt: str, slot: int, metric: str | None
) -> tuple[str, str, MapMetricSpec]:
    """校验并解析 map 请求；返回 ``(mode, metric_key, spec)``。

    * slot=0 → daily，缺省 metric=energy，可用 energy|load_rate|pile_cnt|vehicle_pile_ratio|traffic；
    * slot=1..96 → slot，缺省 charge_load，可用 charge_load|load_rate|traffic；支持全部有数据的 dt。
    * 非法组合 → :class:`UnprocessableError`（422）。
    """
    mode = "daily" if int(slot) == 0 else "slot"
    allowed = MAP_DAILY if mode == "daily" else MAP_SLOT
    key = (metric or "").strip() or (MAP_DAILY_DEFAULT if mode == "daily" else MAP_SLOT_DEFAULT)
    if key not in allowed:
        options = "|".join(allowed.keys())
        scope_text = "全天快照(slot=0)" if mode == "daily" else f"分时(slot={slot})"
        raise UnprocessableError(
            f"非法 metric={key!r}：{scope_text} 可用指标为 {options}"
        )
    return mode, key, allowed[key]


# ==========================================================================
# 通用：色阶映射 / 原始值舍入
# ==========================================================================
def _t_value(raw: float, vmax: float) -> float:
    """t = sqrt(min(raw, vmax)/vmax)，0..1；负值钳到 0。"""
    if vmax <= 0:
        return 0.0
    clamped = min(max(float(raw), 0.0), float(vmax))
    return round(math.sqrt(clamped / float(vmax)), 4)


def _round_raw(spec: MapMetricSpec, mode: str, raw: float) -> int | float:
    """按指标控制 raw 的输出精度（保持量纲；压缩 JSON 体积）。"""
    if spec.key == "pile_cnt":
        return int(round(raw))
    if spec.key == "energy":
        return round(raw, 1)
    if spec.key == "charge_load":
        return round(raw, 2)
    if spec.key == "load_rate":
        return round(raw, 6)
    if spec.key == "vehicle_pile_ratio":
        return round(raw, 2)
    if spec.key == "traffic":
        return round(raw, 1) if mode == "daily" else int(round(raw))
    return round(raw, 4)


def _metric_ref(spec: MapMetricSpec, vmax: float) -> dict[str, Any]:
    return {
        "key": spec.key,
        "label": spec.label,
        "unit": spec.unit,
        "format": spec.fmt,
        "vmax": round(float(vmax), 6),
        "scale": "sqrt",
        "decimals": spec.decimals,
    }


def _time_label_for(settings: Settings, slot: int) -> str:
    return "全天快照" if int(slot) == 0 else slot_time_label(int(slot))


# ==========================================================================
# /map/grid
# ==========================================================================
_DAILY_GRID_SQL = """
SELECT grid_id, lon, lat, {column} AS v
FROM ads_grid_snapshot
WHERE dt = %s
ORDER BY grid_id ASC
"""

_SLOT_GRID_SQL = """
SELECT g.grid_id AS grid_id, s.lon AS lon, s.lat AS lat, g.{column} AS v
FROM ads_grid_15min g
JOIN ads_grid_snapshot s ON s.dt = g.dt AND s.grid_id = g.grid_id
WHERE g.dt = %s AND g.slot = %s
ORDER BY g.grid_id ASC
"""


def _fetch_map_rows(
    session: DBLike, mode: str, dt: str, slot: int, spec: MapMetricSpec
) -> list[dict[str, Any]]:
    # 列名来自 catalog 白名单（非用户输入）
    column = spec.column
    if mode == "daily":
        rows = session.query(_DAILY_GRID_SQL.format(column=column), (dt,))
        if not rows:
            raise NotFoundError(
                f"ads_grid_snapshot 中无 dt={dt} 的网格快照数据（请确认日期在 2026-09-01~2026-09-07 内）"
            )
        return rows
    rows = session.query(_SLOT_GRID_SQL.format(column=column), (dt, slot))
    if not rows:
        raise NotFoundError(f"ads_grid_15min 中无 dt={dt} slot={slot} 的分时网格数据")
    return rows


def build_map_grid(
    session: DBLike,
    settings: Settings,
    scales: ScaleProvider,
    *,
    dt: str,
    slot: int,
    metric: str | None,
) -> dict[str, Any]:
    """构建 /map/grid 响应体（未缓存时调用一次）。"""
    mode, key, spec = resolve_map_request(settings, dt, slot, metric)
    vmax = scales.get_vmax(session, dt, mode, key)
    rows = _fetch_map_rows(session, mode, dt, slot, spec)

    points: list[list[Any]] = []
    undefined = 0
    zero = 0
    for row in rows:
        raw = as_float(row.get("v"), None)
        if raw is None:
            undefined += 1
            continue
        raw_out = _round_raw(spec, mode, raw)
        if raw_out == 0:
            zero += 1
        grid_id = as_str(row.get("grid_id"))
        lon = rnd(row.get("lon"), 5, 0.0) or 0.0
        lat = rnd(row.get("lat"), 5, 0.0) or 0.0
        points.append([lon, lat, _t_value(raw, vmax), raw_out, grid_id])

    universe = len(rows)
    metric_ref: dict[str, Any] = _metric_ref(spec, vmax)
    metric_ref.update({"zero_count": zero, "undefined_count": undefined, "universe": universe})
    return {
        "dt": dt,
        "slot": int(slot),
        "mode": mode,
        "time_label": _time_label_for(settings, slot),
        "metric": metric_ref,
        "points": points,
        "stats": {"universe": universe, "colored": len(points), "undefined": undefined, "zero": zero},
    }


def get_map_grid_bytes(
    session: DBLike,
    settings: Settings,
    scales: ScaleProvider,
    cache: TTLCache,
    *,
    dt: str,
    slot: int,
    metric: str | None,
) -> bytes:
    """返回缓存后的紧凑 JSON 字节（缓存键：dt + slot + metric + vmax）。"""
    from ..schemas import MapGridResponse

    mode, key, spec = resolve_map_request(settings, dt, slot, metric)
    # 先取 vmax（map_scales 有文件时几乎零成本；缺失时由 DB 计算并缓存）
    vmax = scales.get_vmax(session, dt, mode, key)
    cache_key = ("map_grid", dt, int(slot), key, round(float(vmax), 6))
    cached = cache.get(cache_key)
    if isinstance(cached, (bytes, bytearray)):
        return bytes(cached)

    payload = build_map_grid(session, settings, scales, dt=dt, slot=slot, metric=metric)
    # 用 Pydantic 模型校验字段完整性后序列化为紧凑 JSON（缓存序列化结果）
    model = MapGridResponse.model_validate(payload)
    data = model.model_dump_json().encode("utf-8")
    cache.set(cache_key, data, ttl=settings.map_cache_ttl)
    return data


# ==========================================================================
# /map/districts（16 区聚合）
# ==========================================================================
_DISTRICT_DAILY_AGG_SQL = """
SELECT xzq_name,
       COUNT(*) AS grid_cnt,
       SUM(CASE WHEN energy_kwh IS NOT NULL THEN 1 ELSE 0 END) AS energy_cnt,
       SUM(CASE WHEN energy_kwh IS NOT NULL THEN energy_kwh ELSE 0 END) AS energy_sum,
       SUM(CASE WHEN capacity_kw IS NOT NULL THEN capacity_kw ELSE 0 END) AS capacity_sum,
       SUM(CASE WHEN pile_cnt IS NOT NULL THEN 1 ELSE 0 END) AS pile_cnt_defined,
       SUM(CASE WHEN pile_cnt IS NOT NULL THEN pile_cnt ELSE 0 END) AS pile_sum,
       SUM(CASE WHEN daily_vehicle_count IS NOT NULL THEN daily_vehicle_count ELSE 0 END) AS veh_sum,
       SUM(CASE WHEN avg_daily_traffic IS NOT NULL THEN 1 ELSE 0 END) AS traffic_cnt,
       SUM(CASE WHEN avg_daily_traffic IS NOT NULL THEN avg_daily_traffic ELSE 0 END) AS traffic_sum,
       SUM(CASE WHEN load_rate IS NOT NULL THEN 1 ELSE 0 END) AS load_rate_cnt
FROM ads_grid_snapshot
WHERE dt = %s
GROUP BY xzq_name
"""

_DISTRICT_SLOT_AGG_SQL = """
SELECT s.xzq_name AS xzq_name,
       COUNT(*) AS grid_cnt,
       SUM(CASE WHEN g.charge_load_kw IS NOT NULL THEN 1 ELSE 0 END) AS load_cnt,
       SUM(CASE WHEN g.charge_load_kw IS NOT NULL THEN g.charge_load_kw ELSE 0 END) AS load_sum,
       SUM(CASE WHEN g.vehicle_count IS NOT NULL THEN 1 ELSE 0 END) AS traffic_cnt,
       SUM(CASE WHEN g.vehicle_count IS NOT NULL THEN g.vehicle_count ELSE 0 END) AS traffic_sum,
       SUM(CASE WHEN g.load_rate IS NOT NULL THEN 1 ELSE 0 END) AS load_rate_cnt,
       SUM(CASE WHEN s.capacity_kw IS NOT NULL THEN s.capacity_kw ELSE 0 END) AS capacity_sum
FROM ads_grid_15min g
JOIN ads_grid_snapshot s ON s.dt = g.dt AND s.grid_id = g.grid_id
WHERE g.dt = %s AND g.slot = %s
GROUP BY s.xzq_name
"""


def _compute_district_value(metric: str, mode: str, agg: dict[str, Any]) -> float | None:
    """按区级口径从聚合和求值；无定义返回 None。

    * 日快照：energy=Σenergy_kwh；load_rate=Σenergy/(Σcapacity×24)（capacity=0 → None）；
      pile_cnt=Σpile_cnt；vehicle_pile_ratio=Σdaily_vehicle_count/Σpile_cnt（无桩 → None）；
      traffic=Σavg_daily_traffic。
    * 分时：charge_load=Σcharge_load_kw（全缺测 → None）；load_rate=Σcharge_load/Σcapacity；
      traffic=Σvehicle_count（全缺测 → None）。
    """
    grid_cnt = as_int(agg.get("grid_cnt"))
    if grid_cnt <= 0:
        return None
    if mode == "daily":
        if metric == "energy":
            return as_float(agg.get("energy_sum"), 0.0) if as_int(agg.get("energy_cnt")) > 0 else None
        if metric == "load_rate":
            capacity = as_float(agg.get("capacity_sum"), 0.0) or 0.0
            if capacity <= 0 or as_int(agg.get("load_rate_cnt")) <= 0:
                return None
            return (as_float(agg.get("energy_sum"), 0.0) or 0.0) / (capacity * 24.0)
        if metric == "pile_cnt":
            if as_int(agg.get("pile_cnt_defined")) <= 0:
                return None
            return float(as_int(agg.get("pile_sum")))
        if metric == "vehicle_pile_ratio":
            pile_sum = as_int(agg.get("pile_sum"))
            if pile_sum <= 0 or as_int(agg.get("pile_cnt_defined")) <= 0:
                return None
            return (as_float(agg.get("veh_sum"), 0.0) or 0.0) / float(pile_sum)
        if metric == "traffic":
            if as_int(agg.get("traffic_cnt")) <= 0:
                return None
            return as_float(agg.get("traffic_sum"), 0.0) or 0.0
        return None
    # ---- slot ----
    if metric == "charge_load":
        if as_int(agg.get("load_cnt")) <= 0:
            return None
        return as_float(agg.get("load_sum"), 0.0) or 0.0
    if metric == "load_rate":
        capacity = as_float(agg.get("capacity_sum"), 0.0) or 0.0
        if capacity <= 0 or as_int(agg.get("load_cnt")) <= 0:
            return None
        return (as_float(agg.get("load_sum"), 0.0) or 0.0) / capacity
    if metric == "traffic":
        if as_int(agg.get("traffic_cnt")) <= 0:
            return None
        return as_float(agg.get("traffic_sum"), 0.0) or 0.0
    return None


def _round_district_value(metric: str, mode: str, value: float) -> int | float:
    if metric == "pile_cnt":
        return int(round(value))
    if metric == "energy":
        return round(value, 2)
    if metric == "charge_load":
        return round(value, 2)
    if metric == "load_rate":
        return round(value, 6)
    if metric == "vehicle_pile_ratio":
        return round(value, 2)
    if metric == "traffic":
        return round(value, 1) if mode == "daily" else int(round(value))
    return round(value, 4)


def build_map_districts(
    session: DBLike,
    settings: Settings,
    *,
    dt: str,
    slot: int,
    metric: str | None,
) -> dict[str, Any]:
    mode, key, spec = resolve_map_request(settings, dt, slot, metric)

    # 16 区名单以 dim_district 为准（即使某区聚合为空也返回，标 is_undefined）
    district_rows = session.query("SELECT xzq_name FROM dim_district ORDER BY xzq_name ASC")
    names = [as_str(r.get("xzq_name")) for r in district_rows if as_str(r.get("xzq_name"))]

    if mode == "daily":
        agg_rows = session.query(_DISTRICT_DAILY_AGG_SQL, (dt,))
        if not agg_rows:
            raise NotFoundError(
            f"ads_grid_snapshot 中无 dt={dt} 的区级聚合数据"
            )
    else:
        agg_rows = session.query(_DISTRICT_SLOT_AGG_SQL, (dt, slot))
        if not agg_rows:
            raise NotFoundError(f"ads_grid_15min 中无 dt={dt} slot={slot} 的区级聚合数据")

    agg_by_name: dict[str, dict[str, Any]] = {}
    for row in agg_rows:
        name = as_str(row.get("xzq_name"))
        if name:
            agg_by_name[name] = row
    if not names:
        names = sorted(agg_by_name.keys())

    computed: list[dict[str, Any]] = []
    for name in names:
        agg = agg_by_name.get(name, {"grid_cnt": 0})
        raw = _compute_district_value(key, mode, agg)
        computed.append({"name": name, "raw": raw})

    defined_values = [float(item["raw"]) for item in computed if item["raw"] is not None]
    p99 = percentile(defined_values, 99)
    if p99 is None or p99 <= 0:
        positive_max = max(defined_values) if defined_values else 0.0
        vmax = float(positive_max) if positive_max > 0 else 1.0
    else:
        vmax = float(p99)

    zero = 0
    items: list[dict[str, Any]] = []
    for item in computed:
        raw = item["raw"]
        if raw is None:
            items.append(
                {
                    "name": item["name"],
                    "value": None,
                    "t": None,
                    "display": "—",
                    "is_undefined": True,
                }
            )
            continue
        value_out = _round_district_value(key, mode, raw)
        if value_out == 0:
            zero += 1
        items.append(
            {
                "name": item["name"],
                "value": value_out,
                "t": _t_value(raw, vmax),
                "display": fmt_map_district_display(key, value_out, mode=mode),
                "is_undefined": False,
            }
        )

    # 已定义按值降序（undefined 在后，同值按区名升序）
    items.sort(key=lambda it: (1, 0.0, it["name"]) if it["is_undefined"] else (0, -float(it["value"]), it["name"]))
    colored = len(defined_values)
    universe = len(items)
    return {
        "dt": dt,
        "slot": int(slot),
        "mode": mode,
        "time_label": _time_label_for(settings, slot),
        "metric": _metric_ref(spec, vmax),
        "items": items,
        "stats": {
            "universe": universe,
            "colored": colored,
            "undefined": universe - colored,
            "zero": zero,
        },
    }


def get_map_districts(
    session: DBLike,
    settings: Settings,
    cache: TTLCache,
    *,
    dt: str,
    slot: int,
    metric: str | None,
) -> dict[str, Any]:
    mode, key, _spec = resolve_map_request(settings, dt, slot, metric)
    cache_key = ("map_districts", dt, int(slot), key)
    cached = cache.get(cache_key)
    if isinstance(cached, dict):
        return cached
    payload = build_map_districts(session, settings, dt=dt, slot=slot, metric=metric)
    cache.set(cache_key, payload, ttl=settings.map_district_cache_ttl)
    return payload


# ==========================================================================
# /grids/{grid_id}
# ==========================================================================
_GRID_SQL = """
SELECT grid_id, xzq_name, jd_name, lon, lat, pile_cnt, station_cnt, capacity_kw, pile_type_cnt,
       energy_kwh, avg_load_kw, load_rate, daily_vehicle_count, daily_charging_vehicle_count,
       avg_daily_traffic, vehicle_pile_ratio, gap_score, demand_score, supply_score, idle_score,
       gap_rank, idle_rank
FROM ads_grid_snapshot
WHERE dt = %s AND grid_id = %s
LIMIT 1
"""


def _opt_int(value: Any) -> int | None:
    number = as_float(value, None)
    if number is None:
        return None
    return int(round(number))


def _read_hbase_grid(hbase: Any, grid_id: str) -> tuple[dict[str, Any] | None, str]:
    """读取 HBase grid_latest；返回 (hbase 数据或 None, hbase_status)。"""
    if hbase is None:
        return None, "unavailable"
    try:
        data = hbase.get_grid_latest(grid_id)
    except HBaseError as exc:
        logger.info("HBase grid_latest unavailable for %s: %s", grid_id, exc)
        return None, "unavailable"
    except Exception as exc:  # noqa: BLE001 - HBase 异常仅降级 hbase 字段
        logger.warning("HBase grid_latest error for %s: %r", grid_id, exc)
        return None, "unavailable"
    if not data:
        return None, "not_found"
    return data, "ok"


def _grid_from_hbase_only(grid_id: str, hb: dict[str, Any], data_time: str) -> dict[str, Any]:
    """MySQL 无主体但 HBase 有点查行时的降级结构（不臆造评分，评分字段为 null）。"""
    veh = as_float(hb.get("veh"), 0.0) or 0.0
    chg = as_float(hb.get("chg"), 0.0) or 0.0
    charge_sum = as_float(hb.get("charge_load_sum"), 0.0) or 0.0
    pile_cnt = as_int(hb.get("pile_cnt"), 0)
    energy = round(charge_sum * 0.25, 2)
    ratio = round(veh / pile_cnt, 2) if pile_cnt > 0 else None
    return {
        "grid_id": grid_id,
        "xzq_name": hb.get("xzq_name") or None,
        "jd_name": hb.get("jd_name") or None,
        "lon": rnd(hb.get("lon"), 6, None),
        "lat": rnd(hb.get("lat"), 6, None),
        "pile_cnt": pile_cnt,
        "station_cnt": 0,
        "capacity_kw": 0.0,
        "pile_type_cnt": 0,
        "energy_kwh": energy,
        "avg_load_kw": round(energy / 24.0, 2),
        "load_rate": None,
        "daily_vehicle_count": int(round(veh)),
        "daily_charging_vehicle_count": int(round(chg)),
        "avg_daily_traffic": round(veh, 2),
        "vehicle_pile_ratio": ratio,
        "gap_score": None,
        "demand_score": None,
        "supply_score": None,
        "idle_score": None,
        "gap_rank": None,
        "idle_rank": None,
        "hbase": hb,
        "sources": ["cpw:grid_latest"],
        "hbase_status": "ok",
        "data_time": data_time,
    }


def get_grid_detail(
    session: DBLike, settings: Settings, hbase: Any, grid_id: str, dt: str | None = None
) -> dict[str, Any]:
    dt = dt or settings.latest_dt
    data_time = default_data_time(settings, dt)
    rows = session.query(_GRID_SQL, (dt, grid_id))
    row = rows[0] if rows else None

    # cpw:grid_latest is the 2026-09-07 baseline only; historical dates are served from MySQL alone.
    if dt == settings.latest_dt:
        hb, hbase_status = _read_hbase_grid(hbase, grid_id)
    else:
        hb, hbase_status = None, "unavailable"

    if row is None:
        if hb is None:
            raise NotFoundError(f"未知网格: {grid_id}（dt={dt}）")
        return _grid_from_hbase_only(grid_id, hb, data_time)

    lon = rnd(row.get("lon"), 6, 0.0)
    lat = rnd(row.get("lat"), 6, 0.0)
    sources = ["cpw_app.ads_grid_snapshot"] + (["cpw:grid_latest"] if hb is not None else [])
    return {
        "grid_id": as_str(row.get("grid_id")) or grid_id,
        "xzq_name": as_str(row.get("xzq_name")) or None,
        "jd_name": as_str(row.get("jd_name")) or None,
        "lon": lon,
        "lat": lat,
        "pile_cnt": as_int(row.get("pile_cnt")),
        "station_cnt": as_int(row.get("station_cnt")),
        "capacity_kw": rnd(row.get("capacity_kw"), 2, 0.0) or 0.0,
        "pile_type_cnt": as_int(row.get("pile_type_cnt")),
        "energy_kwh": rnd(row.get("energy_kwh"), 2, 0.0) or 0.0,
        "avg_load_kw": rnd(row.get("avg_load_kw"), 2, 0.0) or 0.0,
        "load_rate": rnd(row.get("load_rate"), 6, None),
        "daily_vehicle_count": as_int(row.get("daily_vehicle_count")),
        "daily_charging_vehicle_count": as_int(row.get("daily_charging_vehicle_count")),
        "avg_daily_traffic": rnd(row.get("avg_daily_traffic"), 2, 0.0) or 0.0,
        "vehicle_pile_ratio": rnd(row.get("vehicle_pile_ratio"), 2, None),
        "gap_score": rnd(row.get("gap_score"), 4, None),
        "demand_score": rnd(row.get("demand_score"), 4, None),
        "supply_score": rnd(row.get("supply_score"), 4, None),
        "idle_score": rnd(row.get("idle_score"), 4, None),
        "gap_rank": _opt_int(row.get("gap_rank")),
        "idle_rank": _opt_int(row.get("idle_rank")),
        "hbase": hb if hbase_status == "ok" else None,
        "sources": sources,
        "hbase_status": hbase_status,
        "data_time": data_time,
    }


__all__ = [
    "build_map_districts",
    "build_map_grid",
    "get_grid_detail",
    "get_map_districts",
    "get_map_grid_bytes",
    "resolve_map_request",
]
