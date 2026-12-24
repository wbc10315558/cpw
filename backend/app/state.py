"""状态文件读取（/data/cpw/state/）。

* ``run_meta.json``：流水线写入的元信息（/health.data 与 /grids/{id}.data_time 用）；
* ``score_meta.json``：评分分位阈值（/supply-demand/formula 暂为静态文案，可选交叉校验）；
* ``map_scales.json`` 由 :mod:`app.services.scales` 负责读取/缓存。

所有读取均为只读、容错：文件缺失/损坏不抛异常，返回 ``None`` 或回退值。
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from typing import Any

from .config import Settings
from .helpers import as_dt, as_str, coerce_iso_timestamp, iso_now

logger = logging.getLogger("cpw.state")


def read_json_file(path: str) -> dict[str, Any] | None:
    """读取 JSON 对象文件；不存在/无法解析/非 dict 时返回 None。"""
    if not path:
        return None
    try:
        if not os.path.isfile(path):
            return None
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            return data
        logger.warning("state file %s is not a JSON object; ignored", path)
        return None
    except (OSError, ValueError) as exc:
        logger.warning("failed to read state file %s: %s", path, exc)
        return None


@dataclass
class RunMeta:
    """``run_meta.json`` 的规范化视图（缺失时 present=False 并回退缺省值）。"""

    present: bool
    dt: str
    range_start: str
    range_end: str
    data_time: str
    updated_at: str
    raw: dict[str, Any] | None = None


def load_run_meta(settings: Settings) -> RunMeta:
    """读取 run_meta.json；缺失/损坏时回退到当前时间与配置缺省，``present=False``。"""
    raw = read_json_file(settings.meta_path)
    if raw is None:
        return RunMeta(
            present=False,
            dt=settings.latest_dt,
            range_start=settings.range_start,
            range_end=settings.range_end,
            data_time=f"{settings.latest_dt} 23:45:00",
            updated_at=iso_now(),
            raw=None,
        )
    dt = as_dt(raw.get("dt")) or settings.latest_dt
    range_start = as_dt(raw.get("range_start")) or settings.range_start
    range_end = as_dt(raw.get("range_end")) or settings.range_end
    data_time = as_str(raw.get("data_time")).strip() or f"{dt} 23:45:00"
    updated_at = coerce_iso_timestamp(raw.get("updated_at")) or coerce_iso_timestamp(raw.get("generated_at")) or iso_now()
    return RunMeta(
        present=True,
        dt=dt,
        range_start=range_start,
        range_end=range_end,
        data_time=data_time,
        updated_at=updated_at,
        raw=raw,
    )


def default_data_time(settings: Settings, dt: str) -> str:
    """给定 dt 的业务最大时间（最后一个 15 分钟时段的开始时间）。"""
    meta = load_run_meta(settings)
    if meta.present and meta.dt == dt and meta.data_time:
        return meta.data_time
    return f"{dt} 23:45:00"


def load_score_meta(settings: Settings) -> dict[str, Any] | None:
    """读取评分分位阈值（可选，用于 /supply-demand/formula 交叉校验/排障）。"""
    return read_json_file(settings.score_meta_path)


__all__ = ["RunMeta", "default_data_time", "load_run_meta", "load_score_meta", "read_json_file"]
