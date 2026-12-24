"""服务端展示字符串（display）格式化。

契约要求“金额/数量格式化由后端返回 display，前端只做兜底；数值字段保持原始量纲”。
所有规则集中在此处，便于单测与统一口径。
"""

from __future__ import annotations

from typing import Any

from .helpers import as_float

EM_DASH = "—"


def _num(value: Any) -> float | None:
    return as_float(value, None)


def fmt_int(value: Any) -> str:
    """整数千分位：28110 → ``28,110``。"""
    number = _num(value)
    if number is None:
        return EM_DASH
    return f"{int(round(number)):,}"


def fmt_energy(value: Any) -> str:
    """电量（kWh）：万/亿；例 2465487 → ``246.5 万``，61234567 → ``6,123.5 万``。"""
    number = _num(value)
    if number is None:
        return EM_DASH
    sign = "-" if number < 0 else ""
    magnitude = abs(number)
    if magnitude >= 1e8:
        return f"{sign}{magnitude / 1e8:,.2f} 亿"
    if magnitude >= 1e4:
        return f"{sign}{magnitude / 1e4:,.1f} 万"
    return f"{sign}{magnitude:,.0f}"


def fmt_power(value: Any) -> str:
    """功率（kW）：万 kW / 亿 kW；例 2551439 → ``255.1 万 kW``。"""
    number = _num(value)
    if number is None:
        return EM_DASH
    sign = "-" if number < 0 else ""
    magnitude = abs(number)
    if magnitude >= 1e8:
        return f"{sign}{magnitude / 1e8:,.2f} 亿 kW"
    if magnitude >= 1e4:
        return f"{sign}{magnitude / 1e4:,.1f} 万 kW"
    return f"{sign}{magnitude:,.0f} kW"


def fmt_capacity(value: Any) -> str:
    """装机容量（kW）KPI 口径：``717.6 万``（单位由 unit 字段声明）。"""
    number = _num(value)
    if number is None:
        return EM_DASH
    return f"{number / 1e4:,.1f} 万"


def fmt_vehicle(value: Any) -> str:
    """车流/车次（辆）：万/亿；例 30000000 → ``3,000.0 万辆``。"""
    number = _num(value)
    if number is None:
        return EM_DASH
    sign = "-" if number < 0 else ""
    magnitude = abs(number)
    if magnitude >= 1e8:
        return f"{sign}{magnitude / 1e8:,.2f} 亿辆"
    if magnitude >= 1e4:
        return f"{sign}{magnitude / 1e4:,.1f} 万辆"
    return f"{sign}{magnitude:,.0f} 辆"


def fmt_pile(value: Any) -> str:
    """桩数：``12,345 根``。"""
    number = _num(value)
    if number is None:
        return EM_DASH
    return f"{int(round(number)):,} 根"


def fmt_ratio(value: Any) -> str:
    """车桩比：``2,000.0 辆/根``。"""
    number = _num(value)
    if number is None:
        return EM_DASH
    return f"{number:,.1f} 辆/根"


def fmt_rate(value: Any) -> str:
    """0–1 比率 → 百分比：0.014315 → ``1.43%``。"""
    number = _num(value)
    if number is None:
        return EM_DASH
    return f"{number * 100:.2f}%"


def fmt_pct(value: Any, digits: int = 2) -> str:
    """0–1 比率 → 百分比（可指定小数位）。"""
    number = _num(value)
    if number is None:
        return EM_DASH
    return f"{number * 100:.{digits}f}%"


# --------------------------------------------------------------------------
# 按指标 key 的展示格式化（区排名 / 街道 Top / 地图区划）
# --------------------------------------------------------------------------
def fmt_district_metric(metric: str, value: Any) -> str:
    """区排名 display：energy 万/亿；avg_power 万 kW；load_rate %；piles 根；ratio 辆/根。"""
    if value is None:
        return EM_DASH
    if metric == "energy":
        return fmt_energy(value)
    if metric == "avg_power":
        return fmt_power(value)
    if metric == "load_rate":
        return fmt_rate(value)
    if metric == "piles":
        return fmt_pile(value)
    if metric == "vehicle_pile_ratio":
        return fmt_ratio(value)
    return str(value)


def fmt_street_metric(metric: str, value: Any) -> str:
    """街道 Top display：energy 万/亿；peak_load 万 kW；pile_cnt 根；vehicle_count 万辆。"""
    if value is None:
        return EM_DASH
    if metric == "energy":
        return fmt_energy(value)
    if metric == "peak_load":
        return fmt_power(value)
    if metric == "pile_cnt":
        return fmt_pile(value)
    if metric == "vehicle_count":
        return fmt_vehicle(value)
    return str(value)


def fmt_map_district_display(metric: str, value: Any, *, mode: str = "daily") -> str:
    """区划聚合地图 item.display。"""
    if value is None:
        return EM_DASH
    if metric == "energy":
        return fmt_energy(value)
    if metric == "load_rate":
        return fmt_rate(value)
    if metric == "pile_cnt":
        return fmt_pile(value)
    if metric == "vehicle_pile_ratio":
        return fmt_ratio(value)
    if metric == "traffic":
        return f"{fmt_vehicle(value)}/日" if mode == "daily" else fmt_vehicle(value)
    return str(value)


__all__ = [
    "EM_DASH",
    "fmt_capacity",
    "fmt_district_metric",
    "fmt_energy",
    "fmt_int",
    "fmt_map_district_display",
    "fmt_pct",
    "fmt_pile",
    "fmt_power",
    "fmt_rate",
    "fmt_ratio",
    "fmt_street_metric",
    "fmt_vehicle",
]
