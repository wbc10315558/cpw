"""数据质量服务：/quality。

* 所有数值来自 ``cpw_app.ads_data_quality`` 指标键（缺键 → 503 并列出缺失键）；
* ``baseline_days`` 与 7 日缺测趋势来自 ``cpw_app.ads_daily_trend``；
* ``highlights`` 完全按实际数值动态拼装（不写死 7.8% / 15.68% 等任务书示例数字）。
"""

from __future__ import annotations

import logging
import re
from typing import Any

from ..config import Settings
from ..db import DBLike
from ..errors import DataUnavailableError
from ..helpers import as_bool, as_dt, as_float, slot_time

logger = logging.getLogger("cpw.services.quality")

QUALITY_SOURCES = [
    "cpw_ods.vehicle_15min",
    "cpw_ods.pile_15min",
    "cpw_ods.power_15min",
    "cpw_app.ads_data_quality",
]

# 必须存在的 ads_data_quality 指标键（data-model 1.8）；fault_*_slot 与 peak_baseline_days 可缺省回退
_REQUIRED_KEYS = [
    "missing_vehicle_rate",
    "missing_vehicle_normal_rate",
    "missing_vehicle_expected",
    "missing_vehicle_observed",
    "missing_pile_rate",
    "missing_pile_normal_rate",
    "missing_pile_expected",
    "missing_pile_observed",
    "missing_power_rate",
    "missing_power_normal_rate",
    "missing_power_expected",
    "missing_power_observed",
    "outage_pile_min",
    "outage_pile_max",
    "outage_power_min",
    "outage_power_max",
    "peak_0907_kw",
    "peak_baseline_kw",
    "peak_drop_pct",
    "recon_median_abs_diff_kw",
    "recon_max_abs_diff_kw",
    "recon_mismatch_gt_1kw",
    "station_ge_charge_violations",
    "station_ge_charge_checked",
    "night_pv_violations",
]


def _load_quality_keys(session: DBLike) -> tuple[dict[str, float], dict[str, str]]:
    rows = session.query("SELECT metric_key, metric_value, note FROM ads_data_quality")
    if not rows:
        raise DataUnavailableError("ads_data_quality 暂无数据（数据流水线尚未完成装载）")
    values: dict[str, float] = {}
    notes: dict[str, str] = {}
    for row in rows:
        key = str(row.get("metric_key") or "").strip()
        if not key:
            continue
        number = as_float(row.get("metric_value"), None)
        if number is not None:
            values[key] = number
        note = row.get("note")
        if note is not None:
            notes[key] = str(note)
    return values, notes


def _baseline_days(
    settings: Settings,
    trend_rows: list[dict[str, Any]],
    values: dict[str, float],
    notes: dict[str, str],
) -> list[str]:
    """基线工作日：优先取 ads_daily_trend 中故障日之前的工作日；再退回 note / 配置推算。"""
    fault_day = settings.fault_day
    days: list[str] = []
    for row in trend_rows:
        dt = as_dt(row.get("dt"))
        if not dt or dt >= fault_day:
            continue
        weekend = row.get("is_weekend")
        fault = row.get("is_fault_day")
        is_wknd = as_bool(weekend) if weekend is not None else False
        is_fault = as_bool(fault) if fault is not None else False
        if not is_wknd and not is_fault:
            days.append(dt)
    if days:
        return sorted(dict.fromkeys(days))
    # note 中写有日期（data-model: peak_baseline_days 的 note 写日期）
    note = notes.get("peak_baseline_days", "")
    found = re.findall(r"\d{4}-\d{2}-\d{2}", note)
    if found:
        return sorted(dict.fromkeys(found))
    # 最后兜底：按 peak_baseline_days 数值取故障日之前最近的 n 个工作日（配置范围内）
    count = int(round(values.get("peak_baseline_days", 0.0) or 0.0))
    if count > 0:
        try:
            from datetime import date, timedelta

            cursor = date.fromisoformat(fault_day)
            start = date.fromisoformat(settings.range_start)
            picked: list[str] = []
            while cursor > start and len(picked) < count:
                cursor -= timedelta(days=1)
                if cursor.weekday() < 5:
                    picked.append(cursor.isoformat())
            return sorted(picked)
        except ValueError:
            return []
    return []


def _build_highlights(
    settings: Settings,
    values: dict[str, float],
    notes: dict[str, str],
    trend_rows: list[dict[str, Any]],
    baseline_days: list[str],
    fault_start: int,
    fault_end: int,
) -> list[dict[str, str]]:
    def q(key: str) -> float:
        return float(values.get(key, 0.0))

    highlights: list[dict[str, str]] = []

    # ---- 1. 故障窗口 + 峰值（动态，不写死 7.8% / 15.68%） ----
    pile_min, pile_max = q("outage_pile_min"), q("outage_pile_max")
    power_min, power_max = q("outage_power_min"), q("outage_power_max")
    peak_drop, peak_0907, peak_base = q("peak_drop_pct"), q("peak_0907_kw"), q("peak_baseline_kw")
    n_base = len(baseline_days) or int(round(values.get("peak_baseline_days", 0.0) or 0.0))
    base_desc = f"前 {n_base} 个工作日均值" if n_base else "基线均值"
    if peak_drop > 0.0005:
        peak_phrase = f"09-07 观测峰值较{base_desc}低估 {peak_drop * 100:.1f}%"
    elif peak_drop < -0.0005:
        peak_phrase = f"09-07 观测峰值较{base_desc}高估 {abs(peak_drop) * 100:.1f}%"
    else:
        peak_phrase = f"09-07 观测峰值与{base_desc}基本持平（差 {peak_drop * 100:+.1f}%）"
    fault_text = (
        f"slot {fault_start}–{fault_end} 桩侧缺测 {pile_min * 100:.2f}%–{pile_max * 100:.2f}%、"
        f"网侧缺测 {power_min * 100:.2f}%–{power_max * 100:.2f}%，覆盖晚高峰；{peak_phrase}"
    )
    fault_bad = max(pile_max, power_max) >= 0.05 or abs(peak_drop) >= 0.05
    highlights.append({"tone": "bad" if fault_bad else "info", "text": fault_text})

    # ---- 2. 峰值绝对值（可与基线对比追溯） ----
    if baseline_days:
        base_span = f"{baseline_days[0]}…{baseline_days[-1]}"
    else:
        base_span = f"前 {n_base} 个工作日" if n_base else "基线日"
    highlights.append(
        {
            "tone": "info",
            "text": (
                f"09-07 观测峰值 {peak_0907:,.0f} kW，基线峰值均值 {peak_base:,.0f} kW（{base_span}）；"
                f"peak_drop_pct = ({peak_base:,.0f} − {peak_0907:,.0f}) / {peak_base:,.0f} = {peak_drop * 100:.2f}%"
            ),
        }
    )

    # ---- 3. 电量口径与桩/网对账（checked_rows = 网侧全部行；matched_rows = 两表都有的配对数） ----
    checked_all = _checked_power_rows(values)
    matched = int(round(values.get("recon_matched_rows", 0.0) or 0.0))
    median_diff = q("recon_median_abs_diff_kw")
    max_diff = q("recon_max_abs_diff_kw")
    mismatch = int(round(q("recon_mismatch_gt_1kw")))
    recon_text = (
        "charge_load 为 15 分钟瞬时功率（kW）；日充电量 = Σ(charge_load)×0.25；"
        f"桩侧 Σ_p 与网侧对账：配对 {matched:,} / 网侧 {checked_all:,} 行，"
        f"中位差 {median_diff:.3f} kW、最大差 {max_diff:.3f} kW，"
        f">1 kW 失配 {mismatch:,} 行"
    )
    highlights.append({"tone": "bad" if mismatch > 0 else "info", "text": recon_text})

    # ---- 4. 不变式：station_load >= charge_load 与夜间光伏 ----
    checked = int(round(q("station_ge_charge_checked")))
    violations = int(round(q("station_ge_charge_violations")))
    night_pv = int(round(q("night_pv_violations")))
    inv_text = (
        f"station_load ≥ charge_load 校验 {checked:,} 行，违反 {violations:,} 行；"
        f"夜间 22:00–06:00 光伏 pv_gen>0 违反 {night_pv:,} 行"
    )
    highlights.append({"tone": "bad" if (violations > 0 or night_pv > 0) else "info", "text": inv_text})

    # ---- 5. 三侧缺测率（09-07 vs 09-04 正常工作日） ----
    highlights.append(
        {
            "tone": "info",
            "text": (
                f"09-07 三侧缺测率：车侧 {q('missing_vehicle_rate') * 100:.2f}%、"
                f"桩侧 {q('missing_pile_rate') * 100:.2f}%、网侧 {q('missing_power_rate') * 100:.2f}%；"
                f"09-04 正常工作日：车侧 {q('missing_vehicle_normal_rate') * 100:.2f}%、"
                f"桩侧 {q('missing_pile_normal_rate') * 100:.2f}%、网侧 {q('missing_power_normal_rate') * 100:.2f}%"
            ),
        }
    )

    # ---- 6. 7 日网侧缺测趋势（ads_daily_trend.missing_rate） ----
    trend_vals: list[tuple[str, float]] = []
    for row in trend_rows:
        dt = as_dt(row.get("dt"))
        rate = as_float(row.get("missing_rate"), None)
        if dt and rate is not None:
            trend_vals.append((dt, float(rate)))
    if trend_vals:
        rates = [r for _, r in trend_vals]
        fault_rate = next((r for d, r in trend_vals if d == settings.fault_day), None)
        others = [r for d, r in trend_vals if d != settings.fault_day]
        other_max = max(others) if others else None
        parts = [f"7 日网侧缺测率区间 {min(rates) * 100:.2f}%–{max(rates) * 100:.2f}%"]
        if fault_rate is not None:
            parts.append(f"{settings.fault_day} 为 {fault_rate * 100:.2f}%（含故障窗口）")
        if other_max is not None:
            parts.append(f"其余日期最高 {other_max * 100:.2f}%")
        highlights.append({"tone": "info", "text": "；".join(parts)})

    return highlights


def _checked_power_rows(values: dict[str, float]) -> int:
    """网侧参与对账的总行数：优先 recon_checked_rows，其次 station_ge_charge_checked / rows_power。"""
    for key in ("recon_checked_rows", "station_ge_charge_checked", "rows_power"):
        raw = values.get(key)
        if raw is not None:
            return int(round(float(raw)))
    # 兜底：数据规模基线（仅当流水线未写任何行数键时）
    return 18555489


def get_quality(session: DBLike, settings: Settings) -> dict[str, Any]:
    values, notes = _load_quality_keys(session)

    def q(key: str) -> float:
        if key not in values:
            raise DataUnavailableError(f"ads_data_quality 缺少指标键: {key}")
        return float(values[key])

    missing_keys = [key for key in _REQUIRED_KEYS if key not in values]
    if missing_keys:
        raise DataUnavailableError(
            "ads_data_quality 缺少指标键: " + ", ".join(missing_keys)
        )

    # 日趋势（可选：缺失时 highlights 自动省略趋势相关条目）
    trend_rows: list[dict[str, Any]] = []
    try:
        trend_rows = session.query(
            "SELECT dt, is_weekend, is_fault_day, energy_kwh, peak_load_kw, missing_rate "
            "FROM ads_daily_trend ORDER BY dt ASC"
        )
    except Exception as exc:  # noqa: BLE001 - 趋势仅用于 highlights 补充
        logger.warning("ads_daily_trend unavailable for /quality highlights: %r", exc)

    fault_start = int(round(values.get("fault_start_slot", settings.fault_start_slot)))
    fault_end = int(round(values.get("fault_end_slot", settings.fault_end_slot)))
    # 防御：slot 越界时回退配置
    if not (1 <= fault_start <= 96) or not (1 <= fault_end <= 96) or fault_start > fault_end:
        fault_start, fault_end = settings.fault_start_slot, settings.fault_end_slot

    baseline_days = _baseline_days(settings, trend_rows, values, notes)
    highlights = _build_highlights(settings, values, notes, trend_rows, baseline_days, fault_start, fault_end)

    def rate(key: str) -> float:
        value = q(key)
        return round(value, 6)

    def fnum(key: str) -> float:
        return round(q(key), 6)

    def inum(key: str) -> int:
        return int(round(q(key)))

    return {
        "dt": settings.latest_dt,
        "fault_window": {
            "start_slot": fault_start,
            "end_slot": fault_end,
            "start_time": slot_time(fault_start)[0],
            "end_time": slot_time(fault_end)[0],
            "label": "平台采集故障",
        },
        "outage": {
            "pile_missing_min": fnum("outage_pile_min"),
            "pile_missing_max": fnum("outage_pile_max"),
            "power_missing_min": fnum("outage_power_min"),
            "power_missing_max": fnum("outage_power_max"),
            "peak_drop_pct": fnum("peak_drop_pct"),
            "peak_0907_kw": round(q("peak_0907_kw"), 2),
            "peak_baseline_kw": round(q("peak_baseline_kw"), 2),
            "baseline_days": baseline_days,
        },
        "missing": [
            {
                "side": "vehicle",
                "label": "车侧",
                "rate": rate("missing_vehicle_rate"),
                "normal_rate": rate("missing_vehicle_normal_rate"),
                "expected": inum("missing_vehicle_expected"),
                "observed": inum("missing_vehicle_observed"),
                "definition": "有效 grid_id 的 网格×时段 覆盖率：1 - 实际网格时段数/(28,110×96)",
            },
            {
                "side": "pile",
                "label": "桩侧",
                "rate": rate("missing_pile_rate"),
                "normal_rate": rate("missing_pile_normal_rate"),
                "expected": inum("missing_pile_expected"),
                "observed": inum("missing_pile_observed"),
                "definition": "1 - 实际行数/(5,000×96)，09-07 含故障窗口",
            },
            {
                "side": "power",
                "label": "网侧",
                "rate": rate("missing_power_rate"),
                "normal_rate": rate("missing_power_normal_rate"),
                "expected": inum("missing_power_expected"),
                "observed": inum("missing_power_observed"),
                "definition": "1 - 实际行数/(28,110×96)，09-07 含故障窗口",
            },
        ],
        "reconciliation": {
            "load_vs_pile": {
                "checked_rows": _checked_power_rows(values),
                "matched_rows": int(round(values.get("recon_matched_rows", 0.0) or 0.0)),
                "median_abs_diff_kw": round(q("recon_median_abs_diff_kw"), 4),
                "max_abs_diff_kw": round(q("recon_max_abs_diff_kw"), 4),
                "mismatch_gt_1kw": inum("recon_mismatch_gt_1kw"),
            },
            "station_ge_charge": {
                "violations": inum("station_ge_charge_violations"),
                "checked_rows": inum("station_ge_charge_checked"),
            },
            "night_pv": {
                "violations": inum("night_pv_violations"),
                "definition": "22:00–06:00 pv_gen>0 的行数",
            },
        },
        "highlights": highlights,
        "sources": list(QUALITY_SOURCES),
    }


__all__ = ["QUALITY_SOURCES", "get_quality"]
