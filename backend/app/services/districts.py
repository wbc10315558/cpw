"""区级服务：/districts/ranking、/districts/{name}。"""

from __future__ import annotations

from typing import Any

from ..catalog import (
    DISTRICT_METRICS,
    DISTRICT_METRIC_FIELD,
    DISTRICT_SHARE_METRICS,
    SUBURBAN_AREAS,
)
from ..config import Settings
from ..db import DBLike
from ..errors import NotFoundError
from ..formatting import fmt_district_metric
from ..helpers import as_int, as_str, rnd, safe_ratio


def _read_ranking_rows(session: DBLike, dt: str) -> list[dict[str, Any]]:
    rows = session.query(
        """
        SELECT xzq_name, grid_cnt, street_cnt, pile_cnt, station_cnt, capacity_kw, energy_kwh,
               avg_power_kw, load_rate, vehicle_count, avg_daily_traffic, vehicle_pile_ratio
        FROM ads_district_daily
        WHERE dt = %s
        ORDER BY xzq_name ASC
        """,
        (dt,),
    )
    if not rows:
        raise NotFoundError(f"ads_district_daily 中无 dt={dt} 的区级数据")
    records: list[dict[str, Any]] = []
    for row in rows:
        name = as_str(row.get("xzq_name"))
        if not name:
            continue
        records.append(
            {
                "name": name,
                "grid_cnt": as_int(row.get("grid_cnt")),
                "pile_cnt": as_int(row.get("pile_cnt")),
                "capacity_kw": rnd(row.get("capacity_kw"), 2, 0.0) or 0.0,
                "energy_kwh": rnd(row.get("energy_kwh"), 2, 0.0) or 0.0,
                "avg_power_kw": rnd(row.get("avg_power_kw"), 2, 0.0) or 0.0,
                "load_rate": rnd(row.get("load_rate"), 6, None),
                "vehicle_pile_ratio": rnd(row.get("vehicle_pile_ratio"), 2, None),
                "vehicle_count": as_int(row.get("vehicle_count")),
            }
        )
    if not records:
        raise NotFoundError(f"ads_district_daily 中无 dt={dt} 的区级数据")
    return records


def get_district_ranking(session: DBLike, settings: Settings, dt: str, metric: str) -> dict[str, Any]:
    if metric not in DISTRICT_METRICS:
        # 路由层已用 Literal 校验；此处为服务层防御
        raise NotFoundError(f"非法 metric={metric!r}")
    field = DISTRICT_METRIC_FIELD[metric]
    records = _read_ranking_rows(session, dt)

    # 排序：指标降序；null 排最后；同分按区名升序，保证稳定
    def sort_key(rec: dict[str, Any]) -> tuple[Any, ...]:
        raw = rec.get(field)
        if raw is None:
            return (1, 0.0, rec["name"])
        return (0, -float(raw), rec["name"])

    ordered = sorted(records, key=sort_key)

    total_energy = sum(rec["energy_kwh"] for rec in records)
    total_piles = sum(rec["pile_cnt"] for rec in records)
    total_avg_power = sum(rec["avg_power_kw"] for rec in records)
    totals = {"energy": total_energy, "avg_power": total_avg_power, "piles": float(total_piles)}

    items: list[dict[str, Any]] = []
    for index, rec in enumerate(ordered):
        value = rec.get(field)
        share: float | None
        if metric in DISTRICT_SHARE_METRICS and value is not None:
            share = safe_ratio(float(value), totals.get(metric, 0.0), None)
            share = round(share, 6) if share is not None else None
        else:
            share = None
        items.append(
            {
                "rank": index + 1,
                "name": rec["name"],
                "value": value,
                "display": fmt_district_metric(metric, value),
                "share": share,
                "xzq_name": rec["name"],
                "grid_cnt": rec["grid_cnt"],
                "pile_cnt": rec["pile_cnt"],
                "capacity_kw": rec["capacity_kw"],
                "energy_kwh": rec["energy_kwh"],
                "avg_power_kw": rec["avg_power_kw"],
                "load_rate": rec["load_rate"],
                "vehicle_pile_ratio": rec["vehicle_pile_ratio"],
                "vehicle_count": rec["vehicle_count"],
                "is_top3": index < 3,
            }
        )

    suburban_set = set(SUBURBAN_AREAS)
    suburban_energy = sum(rec["energy_kwh"] for rec in records if rec["name"] in suburban_set)
    suburban_piles = sum(rec["pile_cnt"] for rec in records if rec["name"] in suburban_set)
    summary = {
        "suburban_areas": list(SUBURBAN_AREAS),
        "suburban_energy_share": round(safe_ratio(suburban_energy, total_energy, 0.0) or 0.0, 6),
        "suburban_pile_share": round(safe_ratio(suburban_piles, total_piles, 0.0) or 0.0, 6),
        "total_energy_kwh": round(total_energy, 2),
        "total_piles": int(total_piles),
    }
    return {
        "dt": dt,
        "metric": dict(DISTRICT_METRICS[metric]),
        "items": items,
        "summary": summary,
    }


_DISTRICT_DETAIL_SQL = """
SELECT xzq_name, grid_cnt, street_cnt, pile_cnt, station_cnt, capacity_kw, energy_kwh,
       avg_power_kw, load_rate, vehicle_count, avg_daily_traffic, vehicle_pile_ratio
FROM ads_district_daily
WHERE dt = %s AND xzq_name = %s
LIMIT 1
"""


def get_district_detail(session: DBLike, settings: Settings, name: str, dt: str) -> dict[str, Any]:
    rows = session.query(_DISTRICT_DETAIL_SQL, (dt, name))
    if not rows:
        raise NotFoundError(f"未知区名或该区无 dt={dt} 数据: {name}")
    row = rows[0]

    # street_cnt 以 dim_street 实测为准（ads_district_daily.street_cnt 为快照值）
    street_cnt = as_int(row.get("street_cnt"))
    try:
        count_row = session.query_one(
            "SELECT COUNT(*) AS c FROM dim_street WHERE xzq_name = %s", (name,)
        )
        if count_row is not None and count_row.get("c") is not None:
            street_cnt = as_int(count_row.get("c"))
    except Exception:  # noqa: BLE001 - 辅助查询失败沿用快照字段
        pass

    grid_cnt = as_int(row.get("grid_cnt"))
    return {
        "name": as_str(row.get("xzq_name")) or name,
        "dt": dt,
        "grid_cnt": grid_cnt,
        "street_cnt": street_cnt,
        "pile_cnt": as_int(row.get("pile_cnt")),
        "station_cnt": as_int(row.get("station_cnt")),
        "capacity_kw": rnd(row.get("capacity_kw"), 2, 0.0) or 0.0,
        "energy_kwh": rnd(row.get("energy_kwh"), 2, 0.0) or 0.0,
        "avg_power_kw": rnd(row.get("avg_power_kw"), 2, 0.0) or 0.0,
        "load_rate": rnd(row.get("load_rate"), 6, None),
        "vehicle_count": as_int(row.get("vehicle_count")),
        "avg_daily_traffic": rnd(row.get("avg_daily_traffic"), 2, 0.0) or 0.0,
        "vehicle_pile_ratio": rnd(row.get("vehicle_pile_ratio"), 2, None),
        "sources": ["cpw_app.ads_district_daily", "cpw_dim.dim_street"],
    }


__all__ = ["get_district_detail", "get_district_ranking"]
