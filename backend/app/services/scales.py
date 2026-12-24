"""地图色域上限（vmax = p99 稳健上限）解析。

优先级：
1. ``map_scales.json``（流水线写入；按 dt 匹配、值为正数时采用）；
2. 文件缺失/缺键 → 按同口径从 MySQL 计算并用 TTLCache 缓存：
   * 日快照：``ads_grid_snapshot`` 当前 dt 对应列的非 NULL 值 p99；
   * 分时：``ads_grid_15min`` 当前 dt 全部 96 帧对应列的非 NULL 值合并 p99（全 dt 固定，
     切换时段不改变图例刻度）。
"""

from __future__ import annotations

import logging
from typing import Any

from ..cache import TTLCache
from ..catalog import MAP_DAILY, MAP_SLOT
from ..config import Settings
from ..helpers import as_dt, as_float, percentile
from ..state import read_json_file

logger = logging.getLogger("cpw.scales")

_MISSING = object()


class ScaleProvider:
    def __init__(self, settings: Settings, cache: TTLCache) -> None:
        self._settings = settings
        self._cache = cache

    # -- 文件 --------------------------------------------------------------
    def _scales_file(self) -> dict[str, Any] | None:
        key = ("map_scales_file", self._settings.map_scales_path)
        cached = self._cache.get(key, _MISSING)
        if cached is not _MISSING:
            return cached  # type: ignore[return-value]
        data = read_json_file(self._settings.map_scales_path)
        self._cache.set(key, data, ttl=self._settings.scales_file_ttl)
        return data

    def _from_file(self, file_data: dict[str, Any] | None, dt: str, mode: str, metric: str) -> float | None:
        if not file_data:
            return None
        file_dt = as_dt(file_data.get("dt")) if file_data.get("dt") else ""
        if file_dt and file_dt != dt:
            return None
        section = file_data.get(mode)
        if not isinstance(section, dict):
            return None
        value = as_float(section.get(metric), None)
        if value is None or value <= 0:
            return None
        return float(value)

    # -- 计算 / 缓存 -------------------------------------------------------
    def _compute(self, session: Any, dt: str, mode: str, metric: str) -> float:
        cache_key = ("vmax", dt, mode, metric)
        cached = self._cache.get(cache_key, _MISSING)
        if cached is not _MISSING:
            return float(cached)  # type: ignore[arg-type]
        if mode == "daily":
            spec = MAP_DAILY[metric]
            table = "ads_grid_snapshot"
        else:
            spec = MAP_SLOT[metric]
            table = "ads_grid_15min"
        # 列名来自静态白名单（catalog），非用户输入
        column = spec.column
        rows = session.query(
            f"SELECT {column} AS v FROM {table} WHERE dt = %s AND {column} IS NOT NULL",
            (dt,),
        )
        values = [float(row["v"]) for row in rows if row.get("v") is not None]
        p99 = percentile(values, 99)
        vmax: float
        if p99 is not None and p99 > 0:
            vmax = float(p99)
        elif values and max(values) > 0:
            vmax = float(max(values))
        else:
            vmax = 1.0
        logger.info("computed vmax for %s/%s/%s from %s: %d values → %.6f", dt, mode, metric, table, len(values), vmax)
        self._cache.set(cache_key, vmax, ttl=self._settings.vmax_cache_ttl)
        return vmax

    def get_vmax(self, session: Any, dt: str, mode: str, metric: str) -> float:
        """返回 dt + mode(daily|slot) + metric 的色域上限。"""
        file_data = self._scales_file()
        value = self._from_file(file_data, dt, mode, metric)
        if value is not None:
            return value
        return self._compute(session, dt, mode, metric)


__all__ = ["ScaleProvider"]
