"""结构类服务：/pile-types、/supply-structure。"""

from __future__ import annotations

from typing import Any

from ..catalog import (
    PILE_GROUPS,
    PILE_GROUP_OF,
    PILE_RATED_KW,
    PILE_TYPE_SORT,
    STATUS_ORDER,
)
from ..config import Settings
from ..db import DBLike
from ..errors import DataUnavailableError
from ..helpers import as_float, as_int, as_str, rnd, safe_ratio


# ==========================================================================
# /pile-types
# ==========================================================================
_PILE_TYPES_SQL = """
SELECT pile_type, label, group_key, rated_power_kw, sort_order, pile_count,
       pile_share, capacity_kw, capacity_share
FROM ads_pile_type_stats
"""


def get_pile_types(session: DBLike, settings: Settings) -> dict[str, Any]:
    rows = session.query(_PILE_TYPES_SQL)
    if not rows:
        raise DataUnavailableError("ads_pile_type_stats 暂无数据（数据流水线尚未完成装载）")

    by_type: dict[str, dict[str, Any]] = {}
    for row in rows:
        pile_type = as_str(row.get("pile_type"))
        if pile_type:
            by_type[pile_type] = row
    if not by_type:
        raise DataUnavailableError("ads_pile_type_stats 暂无有效桩型数据")

    def order_of(row: dict[str, Any], pile_type: str) -> int:
        """排序序号：优先 DB ``sort_order``（data-model 约定 1..12），缺失时用 catalog 规范顺序。"""
        raw = row.get("sort_order")
        if raw is None:
            return PILE_TYPE_SORT.get(pile_type, 999)
        return as_int(raw, PILE_TYPE_SORT.get(pile_type, 999))

    def type_sort_key(pile_type: str) -> tuple[int, str]:
        return (order_of(by_type[pile_type], pile_type), pile_type)

    ordered_types = sorted(by_type.keys(), key=type_sort_key)

    total_piles = sum(as_int(by_type[t].get("pile_count")) for t in ordered_types)
    total_capacity = sum(as_float(by_type[t].get("capacity_kw"), 0.0) or 0.0 for t in ordered_types)

    items: list[dict[str, Any]] = []
    for pile_type in ordered_types:
        row = by_type[pile_type]
        count = as_int(row.get("pile_count"))
        capacity = rnd(row.get("capacity_kw"), 2, 0.0) or 0.0
        pile_share = as_float(row.get("pile_share"), None)
        if pile_share is None:
            pile_share = safe_ratio(count, total_piles, 0.0) or 0.0
        capacity_share = as_float(row.get("capacity_share"), None)
        if capacity_share is None:
            capacity_share = safe_ratio(capacity, total_capacity, 0.0) or 0.0
        group = PILE_GROUP_OF.get(pile_type) or as_str(row.get("group_key")) or "unlimited"
        label = as_str(row.get("label")) or pile_type
        rated = row.get("rated_power_kw")
        rated_kw = as_int(rated, PILE_RATED_KW.get(pile_type, 0)) if rated is not None else PILE_RATED_KW.get(pile_type, 0)
        sort_order = order_of(row, pile_type)
        items.append(
            {
                "type": pile_type,
                "label": label,
                "group": group,
                "rated_power_kw": rated_kw,
                "sort_order": sort_order,
                "pile_count": count,
                "pile_share": round(pile_share, 6),
                "capacity_kw": capacity,
                "capacity_share": round(capacity_share, 6),
            }
        )

    # 固定 4 组：ac / dc / v2g / unlimited（标签取自 catalog；数量/容量/份额按 items 汇总）
    groups: list[dict[str, Any]] = []
    for group_spec in PILE_GROUPS:
        key = group_spec["key"]
        types = list(group_spec["types"])
        group_items = [item for item in items if item["type"] in types]
        g_count = sum(item["pile_count"] for item in group_items)
        g_capacity = round(sum(item["capacity_kw"] for item in group_items), 2)
        groups.append(
            {
                "key": key,
                "label": group_spec["label"],
                "pile_count": g_count,
                "pile_share": round(safe_ratio(g_count, total_piles, 0.0) or 0.0, 6),
                "capacity_kw": g_capacity,
                "capacity_share": round(safe_ratio(g_capacity, total_capacity, 0.0) or 0.0, 6),
                "types": types,
            }
        )

    # callouts 必须包含 ac 与 dc_480；按实际 items 取值（缺失时补 0，保证结构稳定）
    item_by_type = {item["type"]: item for item in items}
    callouts: list[dict[str, Any]] = []
    for callout_type in ("ac", "dc_480"):
        item = item_by_type.get(callout_type)
        callouts.append(
            {
                "type": callout_type,
                "label": (item["label"] if item else callout_type),
                "pile_share": (item["pile_share"] if item else 0.0),
                "capacity_share": (item["capacity_share"] if item else 0.0),
            }
        )

    return {
        "total_piles": total_piles,
        "total_capacity_kw": round(total_capacity, 2),
        "groups": groups,
        "items": items,
        "callouts": callouts,
    }


# ==========================================================================
# /supply-structure
# ==========================================================================
_SUPPLY_SQL = """
SELECT dimension, item_key, label, pile_count, share, sort_order
FROM ads_supply_structure
"""


def get_supply_structure(session: DBLike, settings: Settings) -> dict[str, Any]:
    rows = session.query(_SUPPLY_SQL)
    if not rows:
        raise DataUnavailableError("ads_supply_structure 暂无数据（数据流水线尚未完成装载）")

    by_dimension: dict[str, list[dict[str, Any]]] = {"operator": [], "year": [], "status": []}
    for row in rows:
        dimension = as_str(row.get("dimension")).strip().lower()
        if dimension not in by_dimension:
            continue
        by_dimension[dimension].append(row)

    def parse_share(row: dict[str, Any], total: float) -> tuple[int, float, float]:
        count = as_int(row.get("pile_count"))
        share = as_float(row.get("share"), None)
        if share is None:
            share = safe_ratio(count, total, 0.0) or 0.0
        return count, round(share, 6), as_float(row.get("sort_order"), 0.0) or 0.0

    # ---- 运营商：6 行，按份额降序（同分按 sort_order） ----
    operator_rows = by_dimension["operator"]
    operator_total = sum(as_int(r.get("pile_count")) for r in operator_rows)
    parsed_ops = []
    for row in operator_rows:
        count, share, order = parse_share(row, operator_total)
        parsed_ops.append(
            {
                "name": as_str(row.get("label")) or as_str(row.get("item_key")),
                "pile_count": count,
                "share": share,
                "_order": order,
            }
        )
    parsed_ops.sort(key=lambda item: (-item["share"], item["_order"], item["name"]))
    operators = [{"name": o["name"], "pile_count": o["pile_count"], "share": o["share"]} for o in parsed_ops]

    # ---- 投运年份：8 行（2019–2026 升序） ----
    year_rows = by_dimension["year"]
    year_total = sum(as_int(r.get("pile_count")) for r in year_rows)
    parsed_years: list[dict[str, Any]] = []
    for row in year_rows:
        count, share, _ = parse_share(row, year_total)
        key = as_str(row.get("item_key"))
        try:
            year = int(key)
        except ValueError:
            year = as_int(key, 0)
        parsed_years.append({"year": year, "pile_count": count, "share": share})
    parsed_years.sort(key=lambda item: item["year"])
    years = parsed_years

    # ---- 桩状态：4 行（正常/检修/离线/故障固定顺序；未知状态追加在后） ----
    status_rows = by_dimension["status"]
    status_total = sum(as_int(r.get("pile_count")) for r in status_rows)
    status_map: dict[str, dict[str, Any]] = {}
    for row in status_rows:
        count, share, _ = parse_share(row, status_total)
        status_name = as_str(row.get("item_key")) or as_str(row.get("label"))
        status_map[status_name] = {"status": status_name, "pile_count": count, "share": share}
    statuses: list[dict[str, Any]] = []
    for status_name in STATUS_ORDER:
        if status_name in status_map:
            statuses.append(status_map.pop(status_name))
    for status_name in sorted(status_map, key=lambda name: -status_map[name]["share"]):
        statuses.append(status_map[status_name])

    # ---- summary：如实计算极差（百分点） ----
    op_shares = [o["share"] for o in operators] or [0.0]
    year_shares = [y["share"] for y in years] or [0.0]
    op_min, op_max = min(op_shares), max(op_shares)
    year_min, year_max = min(year_shares), max(year_shares)
    normal_share = next((s["share"] for s in statuses if s["status"] == "正常"), 0.0)

    summary = {
        "operator_min_share": round(op_min, 6),
        "operator_max_share": round(op_max, 6),
        "operator_range_pp": round((op_max - op_min) * 100.0, 2),
        "year_min_share": round(year_min, 6),
        "year_max_share": round(year_max, 6),
        "year_range_pct": round((year_max - year_min) * 100.0, 2),
        "normal_share": round(normal_share, 6),
    }
    return {
        "operators": operators,
        "years": years,
        "statuses": statuses,
        "summary": summary,
    }


__all__ = ["get_pile_types", "get_supply_structure"]
