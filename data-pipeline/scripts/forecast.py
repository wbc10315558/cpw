#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Weekday-aware historical same-slot weighted forecast per docs/data-model.md 1.7 + metrics.

Model: for each grid_id, slot: weighted mean over available actual values among 2026-09-01..09-04
(weights by distance from 09-07: 09-04=0.35, 09-03=0.25, 09-02=0.25, 09-01=0.15), weights renormalised
over available days; NULL if all four missing. Baseline = 09-06 same grid_id+slot charge_load.
Actual = 09-07 charge_load. No imputation, no leakage (only days before 09-07 feed pred).

Inputs : /data/cpw/export/forecast_input.tsv  (grid_id, slot, l01,l02,l03,l04,l06,l07)
Outputs: /data/cpw/tsv/ads_forecast.tsv (MySQL), /data/cpw/stage/ads_forecast.tsv (Hive w/ header),
         /data/cpw/state/forecast_meta.json, /data/cpw/out/forecast_metrics.json
"""
import json, math, os
from datetime import datetime, timezone, timedelta
import numpy as np
import pandas as pd

TZ = timezone(timedelta(hours=8))
NOW = datetime.now(TZ).isoformat(timespec="seconds")
EXP = "/data/cpw/export"
DIM = "/data/cpw/dim"
TSV = "/data/cpw/tsv"
STAGE = "/data/cpw/stage"
STATE = "/data/cpw/state"
OUT = "/data/cpw/out"
for d in (TSV, STAGE, STATE, OUT):
    os.makedirs(d, exist_ok=True)

DATES = ["2026-09-01", "2026-09-02", "2026-09-03", "2026-09-04", "2026-09-05", "2026-09-06", "2026-09-07"]
# weights: 09-04 0.35, 09-03 0.25, 09-02 0.25, 09-01 0.15
W = {"l01": 0.15, "l02": 0.25, "l03": 0.25, "l04": 0.35}

fi = pd.read_csv(os.path.join(EXP, "forecast_input.tsv"), sep="\t", header=None,
                 names=["grid_id", "slot", "l01", "l02", "l03", "l04", "l06", "l07"],
                 na_values=["\\N", ""], keep_default_na=False, dtype={"grid_id": str})
fi["slot"] = fi["slot"].astype(int)
for c in ["l01", "l02", "l03", "l04", "l06", "l07"]:
    fi[c] = pd.to_numeric(fi[c], errors="coerce")
pile_grids = sorted(pd.read_csv(os.path.join(DIM, "dim_pile_profile.csv"), dtype={"grid_id": str})["grid_id"].unique())
assert len(pile_grids) == 5000
slots = list(range(1, 97))
# guarantee full candidate universe 5,000 x 96 = 480,000 (reindex; Hive input should already be complete)
idx = pd.MultiIndex.from_product([pile_grids, slots], names=["grid_id", "slot"])
before = len(fi)
fi = fi.drop_duplicates(["grid_id", "slot"]).set_index(["grid_id", "slot"]).reindex(idx)
assert len(fi) == 480000, len(fi)
n_input_rows = before
fi = fi.reset_index()

vals = fi[["l01", "l02", "l03", "l04"]].to_numpy(dtype=np.float64)
valid = ~np.isnan(vals)
w = np.array([W["l01"], W["l02"], W["l03"], W["l04"]], dtype=np.float64)
wsum = (valid * w).sum(axis=1)
num = np.where(valid, vals, 0.0) @ w
pred = np.where(wsum > 0, num / np.where(wsum > 0, wsum, 1.0), np.nan)
actual = fi["l07"].to_numpy(dtype=np.float64)
baseline = fi["l06"].to_numpy(dtype=np.float64)
slot_arr = fi["slot"].to_numpy(dtype=np.int64)
gid_arr = fi["grid_id"].to_numpy()

# ---------------- metrics (matched sample: actual & pred non-null)
m = ~np.isnan(actual) & ~np.isnan(pred)
err = pred[m] - actual[m]
n_grid_slot = int(m.sum())
wape = float(np.abs(err).sum() / actual[m].sum())
mae = float(np.abs(err).mean())
rmse = float(np.sqrt((err ** 2).mean()))
m3 = m & ~np.isnan(baseline)
berr = baseline[m3] - actual[m3]
n_baseline_pairs = int(m3.sum())
baseline_wape = float(np.abs(berr).sum() / actual[m3].sum())
baseline_mae = float(np.abs(berr).mean())
baseline_rmse = float(np.sqrt((berr ** 2).mean()))
wape_improvement_pp = float((baseline_wape - wape) * 100.0)

# ---------------- per-slot city curves
# actual/pred: sum over grid-slot rows where both actual & pred are non-null
# baseline: sum over rows where actual, pred, baseline are all non-null
slots_meta = []
act_city = np.full(96, np.nan)
pred_city = np.full(96, np.nan)
base_city = np.full(96, np.nan)
n_slot = np.zeros(96, dtype=np.int64)
n_base_slot = np.zeros(96, dtype=np.int64)
for s in range(1, 97):
    ms = m & (slot_arr == s)
    ms3 = m3 & (slot_arr == s)
    act_city[s - 1] = float(actual[ms].sum())
    pred_city[s - 1] = float(pred[ms].sum())
    n_slot[s - 1] = int(ms.sum())
    if ms3.any():
        base_city[s - 1] = float(baseline[ms3].sum())
    n_base_slot[s - 1] = int(ms3.sum())
assert not np.isnan(act_city).any() and not np.isnan(pred_city).any()
city_diff = pred_city - act_city
rmse_city_kw = float(np.sqrt(np.mean(city_diff ** 2)))
band_mult = 1.28
for i, s in enumerate(range(1, 97)):
    slots_meta.append({
        "slot": s, "time": f"{(s-1)//4:02d}:{((s-1)%4)*15:02d}",
        "actual_kw": float(act_city[i]), "pred_kw": float(pred_city[i]),
        "baseline_kw": (None if math.isnan(base_city[i]) else float(base_city[i])),
        "lower_kw": float(pred_city[i] - band_mult * rmse_city_kw),
        "upper_kw": float(pred_city[i] + band_mult * rmse_city_kw),
        "is_fault_window": bool(69 <= s <= 80),
        "n_matched": int(n_slot[i]), "n_baseline": int(n_base_slot[i]),
    })

metrics = {
    "wape": wape, "mae_kw": mae, "rmse_kw": rmse,
    "baseline_wape": baseline_wape, "baseline_mae_kw": baseline_mae, "baseline_rmse_kw": baseline_rmse,
    "wape_improvement_pp": wape_improvement_pp,
    "n_grid_slot": n_grid_slot, "n_baseline_pairs": n_baseline_pairs,
}
band = {"method": "±1.28 × 城市级残差 RMSE", "rmse_city_kw": rmse_city_kw}
meta = {
    "dt": "2026-09-07", "computed_at": NOW,
    "model": {
        "name": "星期感知的历史同时段加权模型",
        "formula": "pred = Σ w_d × load_{g,d,slot} / Σ w_d，仅对工作日；权重 0.35/0.25/0.25/0.15（按日距由近到远）",
        "description": "工作日 2026-09-01..09-04 同时段实际 charge_load 的加权平均，仅使用实际值非空的日期并对权重归一化；四天全缺测则 pred 为 NULL；09-05/06 周末不进入模型；09-07 不参与预测也不插补。",
        "weights": {"2026-09-04": 0.35, "2026-09-03": 0.25, "2026-09-02": 0.25, "2026-09-01": 0.15},
        "train_days": ["2026-09-01", "2026-09-02", "2026-09-03", "2026-09-04"],
    },
    "baseline": {"name": "前一日同时段", "description": "2026-09-06 同一 grid_id + slot 的 charge_load（缺测为 NULL）"},
    "metrics": metrics, "band": band, "slots": slots_meta,
    "counts": {
        "candidates": int(len(fi)), "input_rows": int(n_input_rows),
        "actual_nonnull": int((~np.isnan(actual)).sum()),
        "pred_nonnull": int((~np.isnan(pred)).sum()),
        "baseline_nonnull": int((~np.isnan(baseline)).sum()),
        "matched_actual_pred": n_grid_slot,
        "matched_actual_pred_baseline": n_baseline_pairs,
        "pred_null_all_workdays_missing": int((~np.isnan(actual)).sum() - int(((~np.isnan(actual)) & (~np.isnan(pred))).sum())),
    },
    "note": "WAPE/MAE/RMSE 在 5,000 有桩网格 × 96 时段的匹配样本上计算（actual 与 pred 均非空）；baseline_* 在 actual/pred/baseline 三者均非空的同一批样本上计算；城市曲线仅对匹配样本逐 slot 求和；误差带为 ±1.28 × 城市级残差 RMSE，仅作误差诊断，不是概率置信区间。",
}
with open(os.path.join(STATE, "forecast_meta.json"), "w", encoding="utf-8") as f:
    json.dump(meta, f, ensure_ascii=False, indent=1)
with open(os.path.join(OUT, "forecast_metrics.json"), "w", encoding="utf-8") as f:
    json.dump({"dt": "2026-09-07", "computed_at": NOW, "metrics": metrics, "band": band,
               "weights": meta["model"]["weights"], "counts": meta["counts"]}, f, ensure_ascii=False, indent=1)

# ---------------- write TSVs (dt, slot, grid_id, actual_kw, pred_kw, baseline_kw)
def fnum(x):
    if x is None:
        return "\\N"
    xf = float(x)
    if math.isnan(xf) or math.isinf(xf):
        return "\\N"
    return repr(xf)

order = np.lexsort((gid_arr, slot_arr))  # by slot then grid_id
p_tsv = os.path.join(TSV, "ads_forecast.tsv")
p_hive = os.path.join(STAGE, "ads_forecast.tsv")
with open(p_tsv, "w", encoding="utf-8", newline="\n") as f1, open(p_hive, "w", encoding="utf-8", newline="\n") as f2:
    f2.write("dt\tslot\tgrid_id\tactual_kw\tpred_kw\tbaseline_kw\n")
    for i in order:
        line = "\t".join(["2026-09-07", str(int(slot_arr[i])), str(gid_arr[i]),
                          fnum(actual[i]), fnum(pred[i]), fnum(baseline[i])])
        f1.write(line + "\n")
        f2.write(line + "\n")

print(json.dumps({"metrics": metrics, "band": band, "counts": meta["counts"],
                  "rows_written": int(len(order)), "pred_null": int(np.isnan(pred).sum()),
                  "city_peak_actual": float(act_city.max()), "city_peak_pred": float(pred_city.max())},
                 ensure_ascii=False, indent=1))
