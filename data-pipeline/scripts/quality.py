#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Data quality keys per docs/data-model.md 1.8 (from Hive exports of source counts / recon / checks).

Outputs: /data/cpw/tsv/ads_data_quality.tsv, /data/cpw/stage/ads_data_quality.tsv (header),
         /data/cpw/out/quality.json
Definitions:
- missing_*_rate = 1 - observed/expected for 09-07; normal = 09-04.
  * vehicle observed = distinct valid (grid_id, slot) pairs in cleaned DWD; expected 28,110 x 96 = 2,698,560.
  * pile observed = raw pile rows; expected 5,000 x 96 = 480,000.
  * power observed = raw power rows; expected 28,110 x 96 = 2,698,560.
- outage_* = min/max over slots 69..80 of (1 - observed rows / candidates).
- peak: peak_0907 = max slot SUM(charge_load) on 09-07; baseline = mean of daily peaks 09-01..09-04.
- recon_*: matched = power rows joined to pile row on (dt, grid_id, slot) (both present), NOT all power rows.
  recon_checked_rows = all power rows (18,555,489 denominator). No-pile / pile-missing power rows excluded from diff stats.
"""
import json, math, os
from datetime import datetime, timezone, timedelta
import numpy as np
import pandas as pd

TZ = timezone(timedelta(hours=8))
NOW = datetime.now(TZ).isoformat(timespec="seconds")
EXP = "/data/cpw/export"
TSV = "/data/cpw/tsv"
STAGE = "/data/cpw/stage"
OUT = "/data/cpw/out"
for d in (TSV, STAGE, OUT):
    os.makedirs(d, exist_ok=True)

sq = pd.read_csv(os.path.join(EXP, "source_quality.tsv"), sep="\t", header=None,
                 names=["dt", "rows_vehicle", "rows_pile", "rows_power", "vehicle_valid_raw", "vehicle_clean",
                        "vehicle_grid_slots", "vehicle_bad_grid", "vehicle_dup_rows"],
                 dtype={"dt": str})
for c in sq.columns[1:]:
    sq[c] = sq[c].astype("int64")
sq = sq.set_index("dt")
assert len(sq) == 7 and set(sq.index) == {"20260901", "20260902", "20260903", "20260904", "20260905", "20260906", "20260907"}, sq.index.tolist()
q7 = sq.loc["20260907"]
q4 = sq.loc["20260904"]

EXPECTED_VEH = 28110 * 96
EXPECTED_PILE = 5000 * 96
EXPECTED_POWER = 28110 * 96

# ---------------- outage slots
os_ = pd.read_csv(os.path.join(EXP, "outage_slots.tsv"), sep="\t", header=None, names=["side", "slot", "rows"])
os_["slot"] = os_["slot"].astype(int); os_["rows"] = os_["rows"].astype(int)
assert set(os_["side"]) == {"pile", "power"} and len(os_) == 24, (set(os_["side"]), len(os_))
pile_slots = os_[os_.side == "pile"].set_index("slot")["rows"]
power_slots = os_[os_.side == "power"].set_index("slot")["rows"]
assert list(pile_slots.index) == list(range(69, 81)) and list(power_slots.index) == list(range(69, 81))
outage_pile_rate = 1.0 - pile_slots / 5000.0
outage_power_rate = 1.0 - power_slots / 28110.0

# ---------------- peaks from city 15min
c15 = pd.read_csv(os.path.join(EXP, "city_15min.tsv"), sep="\t", header=None,
                  names=["dt", "slot", "time_str", "charge_load_kw", "station_load_kw", "pv_gen_kw",
                         "vehicle_count", "charging_vehicle_count", "is_fault_window"],
                  dtype={"dt": str, "time_str": str})
assert len(c15) == 672 and c15["dt"].nunique() == 7
peak_by_day = c15.groupby("dt")["charge_load_kw"].max()
peak_0907 = float(peak_by_day.loc["2026-09-07"])
base_days = ["2026-09-01", "2026-09-02", "2026-09-03", "2026-09-04"]
peak_baseline = float(peak_by_day.loc[base_days].mean())
peak_drop_pct = float((peak_baseline - peak_0907) / peak_baseline)

# ---------------- reconciliation (weighted histogram)
rh = pd.read_csv(os.path.join(EXP, "recon_hist.tsv"), sep="\t", header=None, names=["diff_kw", "n"],
                 na_values=["\\N", ""], keep_default_na=False)
rh["diff_kw"] = rh["diff_kw"].astype(float); rh["n"] = rh["n"].astype("int64")
rh = rh.sort_values("diff_kw").reset_index(drop=True)
matched = int(rh["n"].sum())
max_diff = float(rh["diff_kw"].max())
mismatch = int(rh.loc[rh["diff_kw"] > 1.0, "n"].sum())


def wmedian(d, c):
    cum = np.cumsum(c)
    total = int(cum[-1])

    def at(k):
        i = int(np.searchsorted(cum, k, side="left"))
        return float(d[i])

    if total == 0:
        return None
    if total % 2 == 1:
        return at((total + 1) // 2)
    return (at(total // 2) + at(total // 2 + 1)) / 2.0


median_diff = wmedian(rh["diff_kw"].to_numpy(float), rh["n"].to_numpy("int64"))
# guard: verify counts around median by direct cumulative sum (sanity)
cum0 = int(rh.loc[rh["diff_kw"] <= (median_diff or 0.0), "n"].sum())
assert cum0 * 2 >= matched, (cum0, matched)

pc = pd.read_csv(os.path.join(EXP, "power_checks.tsv"), sep="\t", header=None,
                 names=["checked_rows", "station_ge_charge_violations", "night_pv_violations"])
pc = pc.astype("int64").iloc[0]
pileck = pd.read_csv(os.path.join(EXP, "pile_checks.tsv"), sep="\t", header=None,
                     names=["rows_total", "neg_rows", "neg_cells", "inv_violations"]).astype("int64").iloc[0]

assert int(pc["checked_rows"]) == int(sq["rows_power"].sum()), (int(pc["checked_rows"]), int(sq["rows_power"].sum()))
assert int(pileck["rows_total"]) == int(sq["rows_pile"].sum())
int_rows_vehicle = int(sq["rows_vehicle"].sum()); int_rows_pile = int(sq["rows_pile"].sum()); int_rows_power = int(sq["rows_power"].sum())

# ---------------- assemble quality keys
K = []  # (key, value, note)
K += [("fault_start_slot", 69.0, "09-07 平台采集故障窗口起始 slot（17:00，含）"),
      ("fault_end_slot", 80.0, "09-07 平台采集故障窗口结束 slot（19:45，含）")]
K += [("missing_vehicle_rate", 1.0 - q7["vehicle_grid_slots"] / EXPECTED_VEH,
       "09-07 车侧缺测率 = 1 - 有效 grid_id 的去重 (grid_id,slot) 数 / (28,110×96)；observed 来自清洗后 DWD"),
      ("missing_pile_rate", 1.0 - q7["rows_pile"] / EXPECTED_PILE,
       "09-07 桩侧缺测率 = 1 - 桩侧观测行数 / (5,000×96)；原始观测量，含故障窗口"),
      ("missing_power_rate", 1.0 - q7["rows_power"] / EXPECTED_POWER,
       "09-07 网侧缺测率 = 1 - 网侧观测行数 / (28,110×96)；原始观测量，含故障窗口"),
      ("missing_vehicle_expected", float(EXPECTED_VEH), "09-07 车侧期望网格×时段数 = 28,110×96"),
      ("missing_vehicle_observed", float(q7["vehicle_grid_slots"]), "09-07 车侧有效 grid_id 且至少一行记录的 distinct (grid_id,slot) 数（清洗去重后不影响 distinct）"),
      ("missing_pile_expected", float(EXPECTED_PILE), "09-07 桩侧期望行数 = 5,000×96"),
      ("missing_pile_observed", float(q7["rows_pile"]), "09-07 桩侧原始观测行数"),
      ("missing_power_expected", float(EXPECTED_POWER), "09-07 网侧期望行数 = 28,110×96"),
      ("missing_power_observed", float(q7["rows_power"]), "09-07 网侧原始观测行数")]
K += [("missing_vehicle_normal_rate", 1.0 - q4["vehicle_grid_slots"] / EXPECTED_VEH,
       "09-04（最近正常工作日）车侧缺测率 = 1 - 有效 grid_id 的 distinct (grid_id,slot) 数 / (28,110×96)"),
      ("missing_pile_normal_rate", 1.0 - q4["rows_pile"] / EXPECTED_PILE, "09-04 桩侧缺测率 = 1 - 桩侧行数 / (5,000×96)"),
      ("missing_power_normal_rate", 1.0 - q4["rows_power"] / EXPECTED_POWER, "09-04 网侧缺测率 = 1 - 网侧行数 / (28,110×96)")]
K += [("outage_pile_min", float(outage_pile_rate.min()), "09-07 slot 69..80 逐 slot 桩侧缺测率 1 - 桩侧行数/5,000 的最小值"),
      ("outage_pile_max", float(outage_pile_rate.max()), "09-07 slot 69..80 逐 slot 桩侧缺测率 1 - 桩侧行数/5,000 的最大值"),
      ("outage_power_min", float(outage_power_rate.min()), "09-07 slot 69..80 逐 slot 网侧缺测率 1 - 网侧行数/28,110 的最小值"),
      ("outage_power_max", float(outage_power_rate.max()), "09-07 slot 69..80 逐 slot 网侧缺测率 1 - 网侧行数/28,110 的最大值")]
K += [("peak_0907_kw", peak_0907, "09-07 逐 slot 全市 SUM(charge_load) 的最大值（原始观测，不插补；峰值 slot=" + str(int(c15.loc[c15.dt == '2026-09-07'].set_index('slot')['charge_load_kw'].idxmax())) + "）"),
      ("peak_baseline_kw", peak_baseline, "09-01..09-04 各日峰值（逐 slot 全市 SUM(charge_load) 的最大值）的均值"),
      ("peak_drop_pct", peak_drop_pct, "(peak_baseline_kw - peak_0907_kw) / peak_baseline_kw；工作日基线 09-01..09-04；实际值非参考手册的 7.8%"),
      ("peak_baseline_days", 4.0, "峰值基线工作日数 = 4；日期 2026-09-01, 2026-09-02, 2026-09-03, 2026-09-04")]
K += [("recon_matched_rows", float(matched), "全 7 天按 (dt,grid_id,slot) 内连接配对：网侧与桩侧宽表两边均有行的配对数 = Σ直方图计数；非全部网侧行"),
      ("recon_checked_rows", float(int(pc["checked_rows"])), "对账检查的网侧总行数（全 7 天 18,555,489）；其中 matched 行参与 |charge_load-Σ_p| 统计，无桩/桩侧缺测行不按 0 计"),
      ("recon_median_abs_diff_kw", float(median_diff), "matched 样本上 ABS(charge_load - Σ48桩型_p) 的精确加权中位数（0.001 kW 直方图桶）"),
      ("recon_max_abs_diff_kw", max_diff, "matched 样本上 ABS(charge_load - Σ48桩型_p) 的最大值"),
      ("recon_mismatch_gt_1kw", float(mismatch), "matched 样本上 ABS(charge_load - Σ48桩型_p) > 1 kW 的配对数"),
      ("station_ge_charge_violations", float(pc["station_ge_charge_violations"]), "网侧全行中 station_load < charge_load - 0.01 的行数（全 7 天）"),
      ("station_ge_charge_checked", float(pc["checked_rows"]), "station_load>=charge_load 检查的网侧总行数（全 7 天）"),
      ("night_pv_violations", float(pc["night_pv_violations"]), "pv_gen > 0.01 且 slot 属于 22:00–06:00（slot 89..96 与 1..24）的网侧行数（全 7 天）")]
K += [("rows_vehicle", float(int_rows_vehicle), "7 天车侧原始 CSV 行数（含坏 grid_id 与重复行；不含表头）"),
      ("rows_pile", float(int_rows_pile), "7 天桩侧原始 CSV 行数（55 列宽表；不含表头）"),
      ("rows_power", float(int_rows_power), "7 天网侧原始 CSV 行数（不含表头）"),
      ("rows_vehicle_clean", float(int(sq["vehicle_clean"].sum())), "7 天清洗后 DWD 车侧行数（有效 grid_id + 8 列完全重复去重）"),
      ("vehicle_bad_grid_rows", float(int(sq["vehicle_bad_grid"].sum())), "7 天车侧 grid_id 不在 dim_grid 的坏行数（清洗剔除）"),
      ("vehicle_dup_rows", float(int(sq["vehicle_dup_rows"].sum())), "7 天有效 grid 车侧行中 8 列完全重复的多余行数（去重剔除）"),
      ("pile_neg_power_rows", float(pileck["neg_rows"]), "7 天桩侧含至少一个负 _p 的行数（原始脏数据保留、不剔除）"),
      ("pile_invariant_violations", float(pileck["inv_violations"]), "7 天桩侧非缺测行中 Σ_t ≠ Σ_o + Σ_f 的行数（按 12 桩型汇总校验）")]

keys = [k for k, _, _ in K]
assert len(keys) == len(set(keys))
for k, v, note in K:
    assert v is not None and math.isfinite(float(v)), k
    assert "\t" not in note and "\n" not in note and len(note) <= 512, k

out = {k: {"value": float(v), "note": note} for k, v, note in K}
with open(os.path.join(OUT, "quality.json"), "w", encoding="utf-8") as f:
    json.dump({"dt": "2026-09-07", "computed_at": NOW, "count": len(K), "keys": out,
               "outage_by_slot": {"pile": {str(s): float(outage_pile_rate.loc[s]) for s in range(69, 81)},
                                  "power": {str(s): float(outage_power_rate.loc[s]) for s in range(69, 81)}},
               "peak_by_day": {k: float(v) for k, v in peak_by_day.items()},
               "recon_hist": {"buckets": int(len(rh)), "matched": matched, "max": max_diff,
                              "gt_1kw": mismatch, "median": median_diff},
               "cleaning_by_day": {k: {c: int(v) for c, v in row.items()} for k, row in sq.iterrows()}},
              f, ensure_ascii=False, indent=1)

p_tsv = os.path.join(TSV, "ads_data_quality.tsv")
p_hive = os.path.join(STAGE, "ads_data_quality.tsv")
with open(p_tsv, "w", encoding="utf-8", newline="\n") as f1, open(p_hive, "w", encoding="utf-8", newline="\n") as f2:
    f2.write("metric_key\tmetric_value\tnote\n")
    for k, v, note in K:
        line = f"{k}\t{repr(float(v))}\t{note}"
        f1.write(line + "\n")
        f2.write(line + "\n")

print(json.dumps({"rows": len(K), "values": {k: float(v) for k, v, _ in K},
                  "peak_by_day": {k: float(v) for k, v in peak_by_day.items()},
                  "outage_pile_min": float(outage_pile_rate.min()), "outage_pile_max": float(outage_pile_rate.max()),
                  "outage_power_min": float(outage_power_rate.min()), "outage_power_max": float(outage_power_rate.max()),
                  "recon": {"matched": matched, "checked": int(pc["checked_rows"]), "median": median_diff,
                            "max": max_diff, "gt1": mismatch}}, ensure_ascii=False, indent=1))
