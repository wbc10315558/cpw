"""供需匹配服务：/supply-demand 与 /supply-demand/formula。"""

from __future__ import annotations

from typing import Any

from ..catalog import SUPPLY_DEMAND_LABELS, supply_demand_formula as _formula_payload
from ..config import Settings
from ..db import DBLike
from ..errors import NotFoundError
from ..helpers import as_int, as_str, rnd

_ITEM_COLUMNS = """
grid_id, xzq_name, jd_name, lon, lat, pile_cnt, capacity_kw, load_rate, avg_daily_traffic,
gap_score, idle_score, demand_score, supply_score, traffic_norm, charging_norm, shortage_norm
"""

_POTENTIAL_SQL = f"""
SELECT {_ITEM_COLUMNS}
FROM ads_grid_snapshot
WHERE dt = %s AND pile_cnt = 0
ORDER BY gap_score IS NULL ASC, gap_score DESC, avg_daily_traffic DESC, grid_id ASC
LIMIT %s
"""

_IDLE_SQL = f"""
SELECT {_ITEM_COLUMNS}
FROM ads_grid_snapshot
WHERE dt = %s AND pile_cnt > 0
ORDER BY idle_score IS NULL ASC, idle_score DESC, load_rate IS NULL ASC, load_rate ASC, grid_id ASC
LIMIT %s
"""

_COUNT_SQL = """
SELECT COUNT(*) AS total,
       SUM(CASE WHEN pile_cnt = 0 THEN 1 ELSE 0 END) AS no_pile,
       SUM(CASE WHEN pile_cnt > 0 THEN 1 ELSE 0 END) AS with_pile
FROM ads_grid_snapshot
WHERE dt = %s
"""


def _build_item(row: dict[str, Any], rank: int, direction: str) -> dict[str, Any]:
    pile_cnt = as_int(row.get("pile_cnt"))
    gap_score = rnd(row.get("gap_score"), 4, 0.0) or 0.0
    idle_raw = rnd(row.get("idle_score"), 4, None)
    if direction == "potential":
        score: float | None = gap_score
    else:
        score = idle_raw
    return {
        "rank": rank,
        "grid_id": as_str(row.get("grid_id")),
        "xzq_name": as_str(row.get("xzq_name")),
        "jd_name": as_str(row.get("jd_name")),
        "lon": rnd(row.get("lon"), 6, 0.0) or 0.0,
        "lat": rnd(row.get("lat"), 6, 0.0) or 0.0,
        "pile_cnt": pile_cnt,
        "capacity_kw": rnd(row.get("capacity_kw"), 2, 0.0) or 0.0,
        "load_rate": rnd(row.get("load_rate"), 6, None),
        "avg_daily_traffic": rnd(row.get("avg_daily_traffic"), 2, 0.0) or 0.0,
        "gap_score": gap_score,
        "idle_score": idle_raw,
        "demand_score": rnd(row.get("demand_score"), 4, 0.0) or 0.0,
        "supply_score": rnd(row.get("supply_score"), 4, 0.0) or 0.0,
        "score": score,
        "traffic_norm": rnd(row.get("traffic_norm"), 4, 0.0) or 0.0,
        "charging_norm": rnd(row.get("charging_norm"), 4, 0.0) or 0.0,
        "shortage_norm": rnd(row.get("shortage_norm"), 4, 0.0) or 0.0,
        "is_pile_grid": pile_cnt > 0,
    }


def _build_callout(direction: str, items: list[dict[str, Any]], avg_load_rate: float | None) -> str:
    """根据实际返回榜单动态生成结论（不得写死与实际不符的结论）。"""
    n = len(items)
    top_n_no_pile = sum(1 for item in items if item["pile_cnt"] == 0)
    if n == 0:
        if direction == "potential":
            return "当前没有 pile_cnt=0 的候选网格，潜在需求榜单为空。"
        return "当前没有 pile_cnt>0 的候选网格，设施闲置榜单为空。"
    if direction == "potential":
        if top_n_no_pile == n:
            return (
                f"Top{n} 全部为无桩网格；按日均车流、充电需求与供给缺口综合排序"
                "（gap_score 降序，同分日均车流降序）。"
            )
        return (
            f"Top{n} 中 {top_n_no_pile} 个为无桩网格、{n - top_n_no_pile} 个为有桩网格；"
            "按缺口分 gap_score 降序（同分日均车流降序）。"
        )
    # idle
    avg_text = f"平均负载率 {avg_load_rate * 100:.2f}%；" if avg_load_rate is not None else "负载率暂无有效值；"
    if top_n_no_pile == 0:
        return f"Top{n} 全部为有桩网格；{avg_text}按闲置分 idle_score 降序（同分负载率升序）。"
    return (
        f"Top{n} 中 {top_n_no_pile} 个为无桩网格、{n - top_n_no_pile} 个为有桩网格；"
        f"{avg_text}按闲置分 idle_score 降序。"
    )


def get_supply_demand(
    session: DBLike, settings: Settings, *, dt: str, direction: str, limit: int
) -> dict[str, Any]:
    count_rows = session.query(_COUNT_SQL, (dt,))
    counts = count_rows[0] if count_rows else {}
    total_grids = as_int(counts.get("total"))
    if total_grids <= 0:
        raise NotFoundError(
            f"ads_grid_snapshot 中无 dt={dt} 的网格评分数据（当前仅保留最新数据日 {settings.latest_dt}）"
        )
    no_pile = as_int(counts.get("no_pile"))
    with_pile = as_int(counts.get("with_pile"))
    eligible_count = no_pile if direction == "potential" else with_pile

    sql = _POTENTIAL_SQL if direction == "potential" else _IDLE_SQL
    rows = session.query(sql, (dt, int(limit)))
    items = [_build_item(row, idx + 1, direction) for idx, row in enumerate(rows)]

    rates = [item["load_rate"] for item in items if item["load_rate"] is not None]
    avg_rate: float | None = None
    if rates:
        avg_rate = round(sum(rates) / len(rates), 6)
    top_n_no_pile = sum(1 for item in items if item["pile_cnt"] == 0)

    return {
        "dt": dt,
        "direction": direction,
        "label": SUPPLY_DEMAND_LABELS[direction],
        "total_grids": total_grids,
        "total_scored": total_grids,
        "eligible_count": eligible_count,
        "callout": _build_callout(direction, items, avg_rate),
        "summary": {
            "limit": int(limit),
            "top_n_no_pile": top_n_no_pile,
            "top_n_avg_load_rate": avg_rate,
            "pool_count": eligible_count,
            "total_grids": total_grids,
        },
        "items": items,
    }


def get_supply_demand_formula(settings: Settings, total_grids: int = 28110) -> dict[str, Any]:
    """静态评分公式（与 data-pipeline / docs/data-model.md 1.5 保持一致）。"""
    return _formula_payload(settings, total_grids)


__all__ = ["get_supply_demand", "get_supply_demand_formula"]
