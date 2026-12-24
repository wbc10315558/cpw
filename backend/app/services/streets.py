"""街道服务：/streets/top（Top N）与 /streets/{code}（下钻静态 + 最新日汇总）。"""

from __future__ import annotations

from typing import Any

from ..catalog import STREET_METRICS, STREET_METRIC_FIELD
from ..config import Settings
from ..db import DBLike
from ..errors import NotFoundError
from ..formatting import fmt_street_metric
from ..helpers import as_int, as_str, rnd

_STREET_COLUMNS = """
street_code, street, xzq_name, grid_cnt, pile_cnt, capacity_kw, energy_kwh,
load_peak_kw, load_avg_kw, load_rate, vehicle_count, charging_vehicle_count
"""


def _district_exists(session: DBLike, xzq: str) -> bool:
    rows = session.query("SELECT xzq_name FROM dim_district WHERE xzq_name = %s", (xzq,))
    return bool(rows)


def get_streets_top(
    session: DBLike,
    settings: Settings,
    *,
    dt: str,
    metric: str,
    xzq: str | None,
    limit: int,
) -> dict[str, Any]:
    """按 metric 降序、同分 street_code 升序取前 limit；total 为过滤后街道总数。"""
    field = STREET_METRIC_FIELD[metric]
    xzq_clean = xzq.strip() if isinstance(xzq, str) else ""
    scope_filter = bool(xzq_clean)

    # 契约备注：“不存在的区返回空列表更合适（200 items=[]）”
    if scope_filter and not _district_exists(session, xzq_clean):
        return {
            "dt": dt,
            "metric": dict(STREET_METRICS[metric]),
            "scope": {"xzq": xzq_clean, "label": xzq_clean},
            "total": 0,
            "items": [],
        }

    where = "dt = %s"
    params: list[Any] = [dt]
    if scope_filter:
        where += " AND xzq_name = %s"
        params.append(xzq_clean)

    count_rows = session.query(f"SELECT COUNT(*) AS c FROM ads_street_daily WHERE {where}", params)
    total = as_int(count_rows[0].get("c")) if count_rows else 0
    if total == 0 and not scope_filter:
        raise NotFoundError(f"ads_street_daily 中无 dt={dt} 的街道数据")

    # field 来自静态白名单（catalog），非用户输入；仍显式校验一次
    if field not in {"energy_kwh", "load_peak_kw", "pile_cnt", "vehicle_count"}:
        raise NotFoundError(f"非法 metric={metric!r}")
    order_clause = f"{field} IS NULL ASC, {field} DESC, street_code ASC"
    sql = (
        f"SELECT {_STREET_COLUMNS} FROM ads_street_daily WHERE {where} "
        f"ORDER BY {order_clause} LIMIT %s"
    )
    rows = session.query(sql, [*params, int(limit)])

    items: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        energy = rnd(row.get("energy_kwh"), 2, 0.0) or 0.0
        peak = rnd(row.get("load_peak_kw"), 2, 0.0) or 0.0
        pile_cnt = as_int(row.get("pile_cnt"))
        vehicle_count = as_int(row.get("vehicle_count"))
        if metric == "energy":
            value: float = energy
        elif metric == "peak_load":
            value = peak
        elif metric == "pile_cnt":
            value = float(pile_cnt)
        else:
            value = float(vehicle_count)
        items.append(
            {
                "rank": index + 1,
                "street_code": as_str(row.get("street_code")),
                "street": as_str(row.get("street")),
                "xzq_name": as_str(row.get("xzq_name")),
                "value": round(float(value), 2),
                "display": fmt_street_metric(metric, value),
                "pile_cnt": pile_cnt,
                "load_rate": rnd(row.get("load_rate"), 6, None),
                "energy_kwh": energy,
                "load_peak_kw": peak,
                "vehicle_count": vehicle_count,
            }
        )

    return {
        "dt": dt,
        "metric": dict(STREET_METRICS[metric]),
        "scope": {"xzq": xzq_clean if scope_filter else None, "label": xzq_clean if scope_filter else "全市"},
        "total": total,
        "items": items,
    }


_STREET_DETAIL_SQL = """
SELECT street_code, street, xzq_name, grid_cnt, pile_cnt, capacity_kw, energy_kwh,
       load_peak_kw, load_rate, vehicle_count
FROM ads_street_daily
WHERE dt = %s AND street_code = %s
LIMIT 1
"""


def get_street_detail(session: DBLike, settings: Settings, code: str, dt: str) -> dict[str, Any]:
    rows = session.query(_STREET_DETAIL_SQL, (dt, code))
    if not rows:
        exists = session.query("SELECT street_code FROM dim_street WHERE street_code = %s", (code,))
        if not exists:
            raise NotFoundError(f"未知街道代码: {code}")
        raise NotFoundError(f"街道 {code} 在 dt={dt} 无汇总数据")
    row = rows[0]
    return {
        "street_code": as_str(row.get("street_code")) or code,
        "street": as_str(row.get("street")),
        "xzq_name": as_str(row.get("xzq_name")),
        "grid_cnt": as_int(row.get("grid_cnt")),
        "pile_cnt": as_int(row.get("pile_cnt")),
        "capacity_kw": rnd(row.get("capacity_kw"), 2, 0.0) or 0.0,
        "energy_kwh": rnd(row.get("energy_kwh"), 2, 0.0) or 0.0,
        "load_peak_kw": rnd(row.get("load_peak_kw"), 2, 0.0) or 0.0,
        "load_rate": rnd(row.get("load_rate"), 6, None),
        "vehicle_count": as_int(row.get("vehicle_count")),
        "dt": dt,
    }


__all__ = ["get_street_detail", "get_streets_top"]
