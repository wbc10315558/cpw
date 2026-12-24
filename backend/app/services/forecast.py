"""负荷预测服务：/forecast。

``ads_forecast`` 为 5,000 有桩网格 × 96 时段（480,000 行）。为满足首屏/6s 超时要求，
指标与城市曲线在 MySQL 端用条件聚合一次性算出（单条 GROUP BY slot 查询），结果整包
缓存（TTL 1800s，可配），避免把 48 万行拉进 Python 逐行聚合。

口径（与 docs/api-contract.md §18、docs/data-model.md 1.7 一致）
----------------------------------------------------------------------
* 匹配样本：``actual_kw`` 与 ``pred_kw`` 均非空 的 grid×slot 对；
* ``wape = Σ|pred−actual| / Σactual``；``mae = mean|pred−actual|``；
  ``rmse = sqrt(mean((pred−actual)²))``；
* ``baseline_*`` 在 ``actual``、``pred``、``baseline`` 三者均非空的同一批样本上计算；
  ``n_baseline_pairs`` 为该批样本数；
* ``wape_improvement_pp = (baseline_wape − wape) × 100``（按契约字面公式）；
* 城市曲线 ``actual_kw``/``pred_kw`` 为同批匹配网格的逐 slot 求和；``baseline_kw`` 仅对
  基线可得的匹配样本（actual/pred/baseline 均非空）求和，无样本时为 null；
* ``lower_kw = pred_kw − 1.28 × rmse_city_kw``，``upper_kw = pred_kw + 1.28 × rmse_city_kw``，
  ``rmse_city_kw = sqrt(mean((Σpred − Σactual)²))``，按 96 个 slot 计算（分母 96）。
"""

from __future__ import annotations

import logging
import math
from typing import Any

from ..cache import TTLCache
from ..config import Settings
from ..db import DBLike
from ..errors import NotFoundError
from ..helpers import as_float, as_int, is_fault_window, slot_time

logger = logging.getLogger("cpw.services.forecast")

SLOTS = 96
BAND_FACTOR = 1.28

_MODEL = {
    "name": "星期感知的历史同时段加权模型",
    "formula": "pred = Σ w_d × load_{g,d,slot} / Σ w_d，仅对工作日；权重 0.35/0.25/0.25/0.15（按日距由近到远）",
    "description": (
        "对每个 grid_id+slot，取 09-01..09-04 四个工作日中 actual 非空的日期，按日距 09-07 由近到远"
        "的权重 0.35/0.25/0.25/0.15 归一化后加权平均；若四个工作日全缺测则 pred 为空；"
        "不做跨网格填补、不做缺测插补，不使用 09-07 当日信息。"
    ),
}
_BASELINE = {
    "name": "前一日同时段",
    "description": "09-06 同一 grid_id + slot 的 charge_load",
}
_NOTE = (
    "WAPE/MAE/RMSE 在 5,000 有桩网格 × 96 时段的匹配样本上计算；"
    "气候化仅为误差诊断带，不是概率置信区间。"
)

# 单条 SQL 完成 96 个 slot 的匹配样本/误差聚合；CASE 条件保证三组口径互不污染
_AGG_SQL = """
SELECT slot,
       COUNT(CASE WHEN actual_kw IS NOT NULL AND pred_kw IS NOT NULL THEN 1 END) AS n,
       SUM(CASE WHEN actual_kw IS NOT NULL AND pred_kw IS NOT NULL THEN actual_kw ELSE 0 END) AS actual_sum,
       SUM(CASE WHEN actual_kw IS NOT NULL AND pred_kw IS NOT NULL THEN pred_kw ELSE 0 END) AS pred_sum,
       SUM(CASE WHEN actual_kw IS NOT NULL AND pred_kw IS NOT NULL THEN ABS(pred_kw - actual_kw) ELSE 0 END) AS abs_err,
       SUM(CASE WHEN actual_kw IS NOT NULL AND pred_kw IS NOT NULL THEN (pred_kw - actual_kw) * (pred_kw - actual_kw) ELSE 0 END) AS sq_err,
       COUNT(CASE WHEN actual_kw IS NOT NULL AND pred_kw IS NOT NULL AND baseline_kw IS NOT NULL THEN 1 END) AS n_base,
       SUM(CASE WHEN actual_kw IS NOT NULL AND pred_kw IS NOT NULL AND baseline_kw IS NOT NULL THEN actual_kw ELSE 0 END) AS base_actual_sum,
       SUM(CASE WHEN actual_kw IS NOT NULL AND pred_kw IS NOT NULL AND baseline_kw IS NOT NULL THEN baseline_kw ELSE 0 END) AS base_sum,
       SUM(CASE WHEN actual_kw IS NOT NULL AND pred_kw IS NOT NULL AND baseline_kw IS NOT NULL THEN ABS(baseline_kw - actual_kw) ELSE 0 END) AS base_abs_err,
       SUM(CASE WHEN actual_kw IS NOT NULL AND pred_kw IS NOT NULL AND baseline_kw IS NOT NULL THEN (baseline_kw - actual_kw) * (baseline_kw - actual_kw) ELSE 0 END) AS base_sq_err
FROM ads_forecast
WHERE dt = %s
GROUP BY slot
ORDER BY slot ASC
"""


def build_forecast(session: DBLike, settings: Settings) -> dict[str, Any]:
    dt = settings.latest_dt
    rows = session.query(_AGG_SQL, (dt,))
    if not rows:
        raise NotFoundError(f"ads_forecast 中无 dt={dt} 的预测数据（数据流水线尚未完成装载）")

    by_slot: dict[int, dict[str, Any]] = {}
    for row in rows:
        try:
            slot = int(row.get("slot"))
        except (TypeError, ValueError):
            continue
        if 1 <= slot <= SLOTS:
            by_slot[slot] = row

    # ---- 全局聚合 ----
    n_total = 0
    actual_total = 0.0
    pred_total = 0.0
    abs_err_total = 0.0
    sq_err_total = 0.0
    n_base_total = 0
    base_actual_total = 0.0
    base_abs_err_total = 0.0
    base_sq_err_total = 0.0
    for row in by_slot.values():
        n_total += as_int(row.get("n"))
        actual_total += as_float(row.get("actual_sum"), 0.0) or 0.0
        pred_total += as_float(row.get("pred_sum"), 0.0) or 0.0
        abs_err_total += as_float(row.get("abs_err"), 0.0) or 0.0
        sq_err_total += as_float(row.get("sq_err"), 0.0) or 0.0
        n_base_total += as_int(row.get("n_base"))
        base_actual_total += as_float(row.get("base_actual_sum"), 0.0) or 0.0
        base_abs_err_total += as_float(row.get("base_abs_err"), 0.0) or 0.0
        base_sq_err_total += as_float(row.get("base_sq_err"), 0.0) or 0.0

    wape = abs_err_total / actual_total if actual_total > 0 else 0.0
    mae = abs_err_total / n_total if n_total > 0 else 0.0
    rmse = math.sqrt(sq_err_total / n_total) if n_total > 0 else 0.0
    baseline_wape = base_abs_err_total / base_actual_total if base_actual_total > 0 else 0.0
    baseline_mae = base_abs_err_total / n_base_total if n_base_total > 0 else 0.0
    baseline_rmse = math.sqrt(base_sq_err_total / n_base_total) if n_base_total > 0 else 0.0
    wape_improvement_pp = (baseline_wape - wape) * 100.0

    # ---- 逐 slot 城市曲线与 rmse_city ----
    slot_sums: list[tuple[int, float, float, float | None]] = []
    city_sq_err = 0.0
    for slot in range(1, SLOTS + 1):
        row = by_slot.get(slot)
        if row is None:
            actual_sum, pred_sum, baseline_sum = 0.0, 0.0, None
        else:
            n = as_int(row.get("n"))
            actual_sum = as_float(row.get("actual_sum"), 0.0) or 0.0 if n > 0 else 0.0
            pred_sum = as_float(row.get("pred_sum"), 0.0) or 0.0 if n > 0 else 0.0
            n_base = as_int(row.get("n_base"))
            baseline_sum = (as_float(row.get("base_sum"), 0.0) or 0.0) if n_base > 0 else None
        slot_sums.append((slot, actual_sum, pred_sum, baseline_sum))
        diff = pred_sum - actual_sum
        city_sq_err += diff * diff

    rmse_city = math.sqrt(city_sq_err / SLOTS)
    band_offset = BAND_FACTOR * rmse_city

    slots: list[dict[str, Any]] = []
    for slot, actual_sum, pred_sum, baseline_sum in slot_sums:
        start, _ = slot_time(slot)
        pred_out = round(pred_sum, 2)
        slots.append(
            {
                "slot": slot,
                "time": start,
                "actual_kw": round(actual_sum, 2),
                "pred_kw": pred_out,
                "baseline_kw": round(baseline_sum, 2) if baseline_sum is not None else None,
                "lower_kw": round(pred_sum - band_offset, 2),
                "upper_kw": round(pred_sum + band_offset, 2),
                "is_fault_window": is_fault_window(settings, dt, slot),
            }
        )

    metrics = {
        "wape": round(wape, 6),
        "mae_kw": round(mae, 4),
        "rmse_kw": round(rmse, 4),
        "baseline_wape": round(baseline_wape, 6),
        "baseline_mae_kw": round(baseline_mae, 4),
        "baseline_rmse_kw": round(baseline_rmse, 4),
        "wape_improvement_pp": round(wape_improvement_pp, 4),
        "n_grid_slot": int(n_total),
        "n_baseline_pairs": int(n_base_total),
    }
    return {
        "dt": dt,
        "model": dict(_MODEL),
        "baseline": dict(_BASELINE),
        "metrics": metrics,
        "slots": slots,
        "band": {"method": "±1.28 × 城市级残差 RMSE", "rmse_city_kw": round(rmse_city, 4)},
        "note": _NOTE,
    }


def get_forecast(session: DBLike, settings: Settings, cache: TTLCache) -> dict[str, Any]:
    cache_key = ("forecast", settings.latest_dt)
    cached = cache.get(cache_key)
    if isinstance(cached, dict):
        return cached
    payload = build_forecast(session, settings)
    cache.set(cache_key, payload, ttl=settings.forecast_cache_ttl)
    return payload


__all__ = ["build_forecast", "get_forecast"]
