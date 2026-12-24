"""通用小工具：类型归一化、日期/时段、分位数、错误转换。"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Iterable, Sequence

from .config import Settings
from .errors import ApiError, NotFoundError, UnprocessableError

TZ_SHANGHAI = timezone(timedelta(hours=8), name="Asia/Shanghai")

_WEEKDAYS_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


# --------------------------------------------------------------------------
# 数值 / 字符串归一化（PyMySQL 的 DECIMAL / DATE / TINYINT 等 → JSON 友好类型）
# --------------------------------------------------------------------------
def as_float(value: Any, default: float | None = None) -> float | None:
    if value is None:
        return default
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float, Decimal)):
        result = float(value)
        return default if math.isnan(result) or math.isinf(result) else result
    if isinstance(value, str):
        text = value.strip()
        if text == "" or text.lower() in ("null", "none", "nan"):
            return default
        try:
            result = float(text)
        except ValueError:
            return default
        return default if math.isnan(result) or math.isinf(result) else result
    return default


def as_int(value: Any, default: int = 0) -> int:
    number = as_float(value, None)
    if number is None:
        return default
    return int(round(number))


def as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float, Decimal)):
        return float(value) != 0.0
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "y", "t")
    return bool(value)


def as_str(value: Any, default: str = "") -> str:
    if value is None:
        return default
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value)


def as_dt(value: Any) -> str:
    """把 DATE / DATETIME / 字符串统一为 ``YYYY-MM-DD``。"""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    text = str(value).strip()
    return text[:10]


def as_dt_compact(value: Any) -> str:
    """``2026-09-07`` → ``20260907``（HBase 行键日期格式）。"""
    return as_dt(value).replace("-", "")


def rnd(value: Any, digits: int = 4, default: float | None = None) -> float | None:
    number = as_float(value, None)
    if number is None:
        return default
    return round(number, digits)


# --------------------------------------------------------------------------
# 日期 / 时段
# --------------------------------------------------------------------------
def parse_dt(raw: str | None, settings: Settings) -> str:
    """校验 ``dt`` 参数：格式非法或超出数据范围 → 404（契约：非法 dt 返回 404）。"""
    if raw is None or str(raw).strip() == "":
        return settings.default_dt
    text = str(raw).strip()
    try:
        if len(text) != 10 or text[4] != "-" or text[7] != "-":
            raise ValueError("bad date format")
        parsed = date.fromisoformat(text)
    except ValueError:
        raise NotFoundError(
            f"非法日期 dt={raw!r}：应为 YYYY-MM-DD（数据范围 {settings.range_start} ~ {settings.range_end}）"
        ) from None
    start = date.fromisoformat(settings.range_start)
    end = date.fromisoformat(settings.range_end)
    if not (start <= parsed <= end):
        raise NotFoundError(
            f"日期 dt={text} 超出数据范围 {settings.range_start} ~ {settings.range_end}"
        )
    return parsed.isoformat()


def weekday_cn(dt: str) -> str:
    """返回中文星期（周一…周日）。"""
    return _WEEKDAYS_CN[date.fromisoformat(dt).weekday()]


def is_weekend(dt: str) -> bool:
    return date.fromisoformat(dt).weekday() >= 5


def slot_time(slot: int) -> tuple[str, str]:
    """slot 1..96 → (开始时间, 结束时间)，如 slot 1 → ('00:00', '00:15')。"""
    start_minutes = (slot - 1) * 15
    end_minutes = slot * 15
    start = f"{start_minutes // 60:02d}:{start_minutes % 60:02d}"
    end = f"{end_minutes // 60:02d}:{end_minutes % 60:02d}"
    return start, end


def slot_time_label(slot: int) -> str:
    """时段展示标签，如 ``18:00–18:15``。"""
    start, end = slot_time(slot)
    return f"{start}–{end}"


def is_fault_window(settings: Settings, dt: str, slot: int) -> bool:
    return dt == settings.fault_day and settings.fault_start_slot <= slot <= settings.fault_end_slot


def fault_window_dict(settings: Settings) -> dict[str, Any]:
    """契约统一的故障窗口结构（4 字段）。"""
    start = settings.fault_start_slot
    end = settings.fault_end_slot
    return {
        "start_slot": start,
        "end_slot": end,
        "start_time": slot_time(start)[0],
        "end_time": slot_time(end)[0],
    }


def fault_window_labeled(settings: Settings) -> dict[str, Any]:
    data = fault_window_dict(settings)
    data["label"] = "平台采集故障"
    return data


def iso_now() -> str:
    """当前时间（+08:00，秒级 ISO-8601）。"""
    return datetime.now(TZ_SHANGHAI).isoformat(timespec="seconds")


def coerce_iso_timestamp(value: Any) -> str | None:
    """把 run_meta 中的时间戳规范为带时区的 ISO-8601（+08:00）。"""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z") or text.endswith("z"):
        return text[:-1] + "+00:00"
    # 已带时区（+08:00 / +0800 / -05:00）
    if len(text) > 19 and (text[19] in "+-" or "T" in text and ("+" in text[10:] or text.endswith("Z"))):
        return text
    # 纯日期时间：按 Asia/Shanghai 解释
    if len(text) == 19 and text[10] in ("T", " "):
        return text.replace(" ", "T") + "+08:00"
    if len(text) == 10:
        return text + "T00:00:00+08:00"
    return text


# --------------------------------------------------------------------------
# 分位数（与 numpy.percentile(method="linear") 完全一致；无 numpy 也可运行）
# --------------------------------------------------------------------------
def percentile_linear(values: Sequence[float], q: float) -> float | None:
    """线性插值分位数，口径同 ``numpy.percentile(values, q)``。

    ``q`` 取 0..100。空序列返回 ``None``。
    """
    data = [float(v) for v in values if v is not None and not (isinstance(v, float) and math.isnan(v))]
    if not data:
        return None
    if len(data) == 1:
        return data[0]
    data.sort()
    q = min(100.0, max(0.0, float(q)))
    index = (len(data) - 1) * q / 100.0
    lower = int(math.floor(index))
    upper = int(math.ceil(index))
    if lower == upper:
        return data[lower]
    fraction = index - lower
    return data[lower] + (data[upper] - data[lower]) * fraction


def percentile(values: Sequence[float], q: float) -> float | None:
    """优先使用 numpy.percentile（口径基准），不可用时退回纯 Python 实现。"""
    data = [float(v) for v in values if v is not None]
    if not data:
        return None
    try:  # pragma: no cover - 环境相关；纯 Python 分支有独立单测
        import numpy as np  # type: ignore

        return float(np.percentile(np.asarray(data, dtype="float64"), q))
    except Exception:
        return percentile_linear(data, q)


def safe_ratio(numerator: float, denominator: float, default: float | None = None) -> float | None:
    """安全除法：分母为 0 / 非有限数时返回 default。"""
    try:
        num = float(numerator)
        den = float(denominator)
    except (TypeError, ValueError):
        return default
    if den == 0 or not math.isfinite(den) or not math.isfinite(num):
        return default
    return num / den


# --------------------------------------------------------------------------
# 校验辅助
# --------------------------------------------------------------------------
def ensure_allowed(value: str, allowed: Iterable[str], *, param: str, message: str | None = None) -> str:
    """枚举校验；非法 → 422。"""
    allowed_list = list(allowed)
    if value not in allowed_list:
        options = "|".join(allowed_list)
        raise UnprocessableError(message or f"非法 {param}={value!r}，可选值: {options}")
    return value


__all__ = [
    "TZ_SHANGHAI",
    "ApiError",
    "as_bool",
    "as_dt",
    "as_dt_compact",
    "as_float",
    "as_int",
    "as_str",
    "coerce_iso_timestamp",
    "ensure_allowed",
    "fault_window_dict",
    "fault_window_labeled",
    "is_fault_window",
    "iso_now",
    "is_weekend",
    "parse_dt",
    "percentile",
    "percentile_linear",
    "rnd",
    "safe_ratio",
    "slot_time",
    "slot_time_label",
    "weekday_cn",
]
