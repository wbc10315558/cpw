"""分时运行观测：按日期 + 15 分钟时段返回真实桩侧运行数据。

源数据 cpw_dwd.dwd_pile_15min 的聚合字段：
  pile_t_sum 总桩数；pile_o_sum 占用；pile_f_sum 空闲；pile_p_sum 充电功率（kW）。
注意：_f 是 FREE（空闲），不是 fault；源数据没有分时故障/离线/在线状态。
slot=0 为当日 96 个 slot 观测的等权均值（day_mean）；slot=1..96 为该 15 分钟时段的实际汇总。
"""
from __future__ import annotations

from typing import Any

from ..config import Settings
from ..errors import NotFoundError
from ..helpers import as_float, as_int, as_str, rnd, safe_ratio, slot_time_label
from ..state import read_json_file


def get_pile_runtime(settings: Settings, *, dt: str, slot: int) -> dict[str, Any]:
    data = read_json_file(settings.pile_ops_path)
    if not data or not isinstance(data.get("rows"), list):
        raise NotFoundError("桩分时运行观测尚未生成（缺少 /data/cpw/state/pile_ops_15min.json）")
    key = f"{dt}|{int(slot)}"
    row = next((r for r in data["rows"] if isinstance(r, dict) and r.get("key") == key), None)
    if row is None:
        raise NotFoundError(f"无 {dt} slot={slot} 的桩分时运行观测（slot=0 为全天均值，1..96 为 15 分钟时段）")
    total = as_float(row.get("total_piles"), 0.0) or 0.0
    occupied = as_float(row.get("occupied_piles"), 0.0) or 0.0
    free = as_float(row.get("free_piles"), 0.0) or 0.0
    granularity = as_str(row.get("granularity")) or ("day_mean" if int(slot) == 0 else "15min")
    return {
        "dt": dt,
        "slot": int(slot),
        "granularity": granularity,
        "time_label": as_str(row.get("time_label")) or ("全天均值（96 时段）" if int(slot) == 0 else slot_time_label(int(slot))),
        "total_piles": rnd(total, 2, 0.0) or 0.0,
        "occupied_piles": rnd(occupied, 2, 0.0) or 0.0,
        "free_piles": rnd(free, 2, 0.0) or 0.0,
        "charging_power_kw": rnd(row.get("charging_power_kw"), 2, 0.0) or 0.0,
        "occupancy_rate": rnd(safe_ratio(occupied, total, None), 6, None),
        "free_rate": rnd(safe_ratio(free, total, None), 6, None),
        "observed_rows": as_int(row.get("observed_rows")),
        "expected_rows": as_int(row.get("expected_rows")),
        "source": "cpw_dwd.dwd_pile_15min.pile_t_sum/pile_o_sum/pile_f_sum/pile_p_sum",
        "note": "占用/空闲/总桩/充电功率为分时实测量；_f 是空闲不是故障。故障/离线/检修为 dim_pile_info.status 静态台账，不随时间变化。",
    }


__all__ = ["get_pile_runtime"]
