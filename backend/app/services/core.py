"""基础服务：/meta、/kpis、/trends/daily、/trends/intraday、/streets/{code}/intraday。"""

from __future__ import annotations

import logging
from typing import Any

from ..catalog import (
    KPI_CARDS,
    KPI_DEFINITIONS,
    META_DEFINITIONS,
    meta_district_metrics,
    meta_map_metrics,
    meta_street_metrics,
)
from ..config import Settings
from ..errors import NotFoundError, UnprocessableError
from ..formatting import (
    fmt_capacity,
    fmt_energy,
    fmt_int,
    fmt_rate,
)
from ..helpers import (
    as_bool,
    as_dt,
    as_float,
    as_int,
    as_str,
    fault_window_dict,
    is_fault_window,
    is_weekend,
    safe_ratio,
    slot_time,
    weekday_cn,
)
from ..hbase import HBaseError
from ..db import DBLike

logger = logging.getLogger("cpw.services.core")

SLOTS = 96
KPI_FIXED_ORDER = [card["key"] for card in KPI_CARDS]


# ==========================================================================
# /meta
# ==========================================================================
def get_meta(settings: Settings) -> dict[str, Any]:
    return {
        "data": {
            "dates": [settings.range_start, settings.range_end],
            "latest_dt": settings.latest_dt,
            "slots": SLOTS,
            "fault_window": fault_window_dict(settings),
        },
        "map_metrics": meta_map_metrics(),
        "district_metrics": meta_district_metrics(),
        "street_metrics": meta_street_metrics(),
        "definitions": {key: dict(value) for key, value in META_DEFINITIONS.items()},
    }


# ==========================================================================
# /kpis
# ==========================================================================
_KPI_SQL = """
SELECT dt, land_grids, pile_grids, stations, streets, districts,
       piles_total, piles_normal, capacity_total_kw, capacity_normal_kw,
       daily_energy_kwh, avg_load_rate
FROM ads_kpi
WHERE dt = %s
LIMIT 1
"""


def get_kpis(session: DBLike, settings: Settings, dt: str) -> dict[str, Any]:
    row = session.query_one(_KPI_SQL, (dt,)) if hasattr(session, "query_one") else None
    if row is None:
        rows = session.query(_KPI_SQL, (dt,))
        row = rows[0] if rows else None
    if row is None:
        raise NotFoundError(f"ads_kpi 中无 dt={dt} 的 KPI 数据（数据流水线可能尚未完成装载）")

    land_grids = as_int(row.get("land_grids"))
    pile_grids = as_int(row.get("pile_grids"))
    stations = as_int(row.get("stations"))
    streets = as_int(row.get("streets"))
    districts = as_int(row.get("districts"))
    piles_total = as_int(row.get("piles_total"))
    piles_normal = as_int(row.get("piles_normal"))
    cap_total = as_float(row.get("capacity_total_kw"), 0.0) or 0.0
    cap_normal = as_float(row.get("capacity_normal_kw"), 0.0) or 0.0
    energy = as_float(row.get("daily_energy_kwh"), 0.0) or 0.0
    avg_rate = as_float(row.get("avg_load_rate"), 0.0) or 0.0

    # V2G 站数不在 ads_kpi 中：从 dim_station_info 补全（仅用于副行声明）；该辅助查询失败不拖垮 KPI
    v2g_stations: int | None = None
    try:
        v2g_row = session.query_one(
            "SELECT COUNT(*) AS c FROM dim_station_info WHERE v2g_capable = 1"
        )
        if v2g_row is not None:
            v2g_stations = as_int(v2g_row.get("c"))
    except Exception as exc:  # noqa: BLE001 - 辅助口径失败可降级
        logger.warning("V2G station count unavailable: %r", exc)

    pile_grid_share = safe_ratio(pile_grids, land_grids, 0.0) or 0.0
    normal_pile_share = safe_ratio(piles_normal, piles_total, 0.0) or 0.0
    if v2g_stations is None:
        v2g_sub = "V2G 站数据暂不可用"
    else:
        v2g_sub = f"V2G 站 {v2g_stations:,} 座"

    subs: dict[str, str] = {
        "land_grids": f"{districts} 区 · {streets} 街道",
        "pile_grids": f"占陆域网格 {pile_grid_share * 100:.2f}%",
        "stations": v2g_sub,
        "piles": f"正常 {piles_normal:,} 根 · {normal_pile_share * 100:.2f}%",
        "capacity": f"正常 {fmt_capacity(cap_normal)} kW",
        "daily_energy": f"{dt} · 96 时段积分",
        # 按 lead 口径：不虚构峰值负载率，副行仅声明全量装机口径与公式
        "avg_load_rate": "全量装机口径 · 日充电量/(装机×24h)",
        "streets": f"{districts} 个行政区",
    }
    values: dict[str, int | float] = {
        "land_grids": land_grids,
        "pile_grids": pile_grids,
        "stations": stations,
        "piles": piles_total,
        "capacity": cap_total,
        "daily_energy": energy,
        "avg_load_rate": avg_rate,
        "streets": streets,
    }
    displays: dict[str, str] = {
        "land_grids": fmt_int(land_grids),
        "pile_grids": fmt_int(pile_grids),
        "stations": fmt_int(stations),
        "piles": fmt_int(piles_total),
        "capacity": fmt_capacity(cap_total),
        "daily_energy": fmt_energy(energy),
        "avg_load_rate": fmt_rate(avg_rate),
        "streets": fmt_int(streets),
    }

    items: list[dict[str, Any]] = []
    for card in KPI_CARDS:
        key = card["key"]
        definition = KPI_DEFINITIONS[key]
        items.append(
            {
                "key": key,
                "label": card["label"],
                "value": values[key],
                "display": displays[key],
                "unit": card["unit"],
                "sub": subs[key],
                "tone": "warn" if key == "avg_load_rate" else "default",
                "definition": {
                    "formula": definition["formula"],
                    "source": definition["source"],
                    "note": definition["note"],
                },
            }
        )
    return {"dt": dt, "items": items}


# ==========================================================================
# /trends/daily
# ==========================================================================
_DAILY_SQL = """
SELECT dt, weekday, is_weekend, is_fault_day, energy_kwh, peak_load_kw, avg_load_kw,
       load_rate, vehicle_count, charging_vehicle_count, missing_rate
FROM ads_daily_trend
WHERE dt BETWEEN %s AND %s
ORDER BY dt ASC
"""


def get_daily_trend(session: DBLike, settings: Settings) -> dict[str, Any]:
    rows = session.query(_DAILY_SQL, (settings.range_start, settings.range_end))
    if not rows:
        raise NotFoundError("ads_daily_trend 暂无数据（数据流水线可能尚未完成装载）")
    items: list[dict[str, Any]] = []
    for row in rows:
        dt = as_dt(row.get("dt"))
        weekend_raw = row.get("is_weekend")
        fault_raw = row.get("is_fault_day")
        weekday = as_str(row.get("weekday")).strip() or weekday_cn(dt)
        items.append(
            {
                "dt": dt,
                "weekday": weekday,
                "is_weekend": as_bool(weekend_raw) if weekend_raw is not None else is_weekend(dt),
                "is_fault_day": as_bool(fault_raw) if fault_raw is not None else (dt == settings.fault_day),
                "energy_kwh": as_float(row.get("energy_kwh"), 0.0) or 0.0,
                "peak_load_kw": as_float(row.get("peak_load_kw"), 0.0) or 0.0,
                "avg_load_kw": as_float(row.get("avg_load_kw"), 0.0) or 0.0,
                "load_rate": as_float(row.get("load_rate"), 0.0) or 0.0,
                "vehicle_count": as_int(row.get("vehicle_count")),
                "charging_vehicle_count": as_int(row.get("charging_vehicle_count")),
                "missing_rate": as_float(row.get("missing_rate"), 0.0) or 0.0,
            }
        )
    return {"dt": settings.latest_dt, "items": items}


# ==========================================================================
# 96 点日内曲线
# ==========================================================================
def _normalize_slot_rows(rows: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    by_slot: dict[int, dict[str, Any]] = {}
    for row in rows:
        try:
            slot = int(row.get("slot"))
        except (TypeError, ValueError):
            continue
        if 1 <= slot <= SLOTS:
            by_slot[slot] = row
    return by_slot


def build_intraday_payload(
    settings: Settings,
    *,
    dt: str,
    scope_type: str,
    scope_id: str | None,
    label: str,
    rows: list[dict[str, Any]],
    source: str | None,
) -> dict[str, Any]:
    """把任意来源的 96 时段行规范为契约结构（恰好 96 项；缺行以 0 补齐并保持时间轴完整）。"""
    by_slot = _normalize_slot_rows(rows)
    slots: list[dict[str, Any]] = []
    loads: list[float] = []
    v_total = 0
    cv_total = 0
    for slot in range(1, SLOTS + 1):
        row = by_slot.get(slot, {})
        load = as_float(row.get("charge_load_kw"), 0.0) or 0.0
        station_load = as_float(row.get("station_load_kw"), 0.0) or 0.0
        pv = as_float(row.get("pv_gen_kw"), 0.0) or 0.0
        vehicle = as_int(row.get("vehicle_count"), 0)
        charging_vehicle = as_int(row.get("charging_vehicle_count"), 0)
        start, end = slot_time(slot)
        loads.append(load)
        v_total += vehicle
        cv_total += charging_vehicle
        slots.append(
            {
                "slot": slot,
                "time": start,
                "time_end": end,
                "charge_load_kw": round(load, 2),
                "vehicle_count": vehicle,
                "charging_vehicle_count": charging_vehicle,
                "station_load_kw": round(station_load, 2),
                "pv_gen_kw": round(pv, 2),
                "is_fault_window": is_fault_window(settings, dt, slot),
            }
        )
    energy = round(sum(loads) * 0.25, 2)
    peak_load = max(loads) if loads else 0.0
    peak_slot = (loads.index(peak_load) + 1) if loads else 1
    summary = {
        "energy_kwh": energy,
        "peak_load_kw": round(peak_load, 2),
        "peak_slot": peak_slot,
        "vehicle_count": v_total,
        "charging_vehicle_count": cv_total,
    }
    payload: dict[str, Any] = {
        "scope": {"type": scope_type, "id": scope_id, "label": label},
        "dt": dt,
        "fault_window": fault_window_dict(settings) if dt == settings.fault_day else None,
        "slots": slots,
        "summary": summary,
    }
    if source is not None:
        payload["source"] = source
    return payload


_CITY_SQL = """
SELECT slot, charge_load_kw, station_load_kw, pv_gen_kw, vehicle_count, charging_vehicle_count
FROM ads_city_15min
WHERE dt = %s
ORDER BY slot ASC
"""
_DISTRICT_SQL = """
SELECT slot, charge_load_kw, station_load_kw, pv_gen_kw, vehicle_count, charging_vehicle_count
FROM ads_district_15min
WHERE dt = %s AND xzq_name = %s
ORDER BY slot ASC
"""
_STREET_SQL = """
SELECT slot, vehicle_count, charging_vehicle_count, charge_load_kw, station_load_kw, pv_gen_kw
FROM ads_street_15min
WHERE dt = %s AND street_code = %s
ORDER BY slot ASC
"""


def _district_label(session: DBLike, name: str) -> str:
    rows = session.query("SELECT xzq_name FROM dim_district WHERE xzq_name = %s", (name,))
    if not rows:
        raise NotFoundError(f"未知区名: {name}")
    return as_str(rows[0].get("xzq_name")) or name


def _street_info(session: DBLike, code: str) -> dict[str, str]:
    rows = session.query(
        "SELECT street_code, street, xzq_name FROM dim_street WHERE street_code = %s", (code,)
    )
    if not rows:
        raise NotFoundError(f"未知街道代码: {code}")
    row = rows[0]
    return {
        "street_code": as_str(row.get("street_code")) or code,
        "street": as_str(row.get("street")),
        "xzq_name": as_str(row.get("xzq_name")),
    }


def _hbase_street_rows(
    hbase: Any, street_code: str, dt: str, *, prefer_hbase: bool = True
) -> list[dict[str, Any]] | None:
    """尝试 HBase；仅当拿到完整 96 行时采用，否则返回 None（回落 MySQL）。"""
    if hbase is None or not prefer_hbase:
        return None
    try:
        raw = hbase.get_street_intraday(street_code, dt)
    except HBaseError as exc:
        logger.info("HBase street intraday unavailable for %s/%s: %s", street_code, dt, exc)
        return None
    except Exception as exc:  # noqa: BLE001 - 任何 HBase 异常都只降级该字段
        logger.warning("HBase street intraday error for %s/%s: %r", street_code, dt, exc)
        return None
    if not raw:
        return None
    by_slot = _normalize_slot_rows(raw)
    if len(by_slot) < SLOTS:
        logger.info(
            "HBase street intraday incomplete for %s/%s: %d/96 rows → MySQL fallback",
            street_code, dt, len(by_slot),
        )
        return None
    return list(by_slot.values())


def get_intraday(
    session: DBLike,
    settings: Settings,
    hbase: Any,
    *,
    scope: str,
    scope_id: str | None,
    dt: str,
) -> dict[str, Any]:
    """``/trends/intraday``：city / district / street 三口径。"""
    raw_id = "" if scope_id is None else str(scope_id).strip()

    if scope == "city":
        rows = session.query(_CITY_SQL, (dt,))
        return build_intraday_payload(
            settings, dt=dt, scope_type="city", scope_id=None, label="全市", rows=rows, source="mysql"
        )

    if scope == "district":
        if not raw_id:
            raise UnprocessableError("scope=district 时必须提供 id（区名，如 黄浦区）")
        label = _district_label(session, raw_id)
        rows = session.query(_DISTRICT_SQL, (dt, raw_id))
        return build_intraday_payload(
            settings, dt=dt, scope_type="district", scope_id=raw_id, label=label, rows=rows, source="mysql"
        )

    if scope == "street":
        if not raw_id:
            raise UnprocessableError("scope=street 时必须提供 id（街道代码，如 S001）")
        info = _street_info(session, raw_id)
        return get_street_intraday_by_code(session, settings, hbase, raw_id, dt, info=info)

    raise UnprocessableError(f"非法 scope={scope!r}，可选值: city|district|street")


def get_street_intraday_by_code(
    session: DBLike,
    settings: Settings,
    hbase: Any,
    code: str,
    dt: str,
    *,
    info: dict[str, str] | None = None,
) -> dict[str, Any]:
    """``/streets/{code}/intraday`` 与 ``scope=street`` 共用：HBase 优先，失败回落 MySQL。"""
    street = info or _street_info(session, code)
    hbase_rows = _hbase_street_rows(hbase, code, dt, prefer_hbase=settings.street_prefer_hbase)
    if hbase_rows is not None:
        rows = hbase_rows
        source = "hbase"
    else:
        rows = session.query(_STREET_SQL, (dt, code))
        source = "mysql-fallback"
    return build_intraday_payload(
        settings,
        dt=dt,
        scope_type="street",
        scope_id=street["street_code"],
        label=street["street"] or street["street_code"],
        rows=rows,
        source=source,
    )


__all__ = [
    "build_intraday_payload",
    "get_daily_trend",
    "get_intraday",
    "get_kpis",
    "get_meta",
    "get_street_intraday_by_code",
]
