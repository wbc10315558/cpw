"""供需匹配 / 评分公式 / 数据质量 / 负荷预测 端点测试（期望值独立暴力计算）。"""

from __future__ import annotations

import math

import pytest
from fastapi.testclient import TestClient

from app.helpers import slot_time
from fake_db import LATEST, SLOTS, build_fake_db
from fakes import make_app


def rows(conn, sql: str, params=()):
    cursor = conn.execute(sql, tuple(params))
    columns = [d[0] for d in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def one(conn, sql: str, params=()):
    data = rows(conn, sql, params)
    return data[0] if data else None


# ==========================================================================
# /supply-demand
# ==========================================================================
SD_ITEM_KEYS = {
    "rank", "grid_id", "xzq_name", "jd_name", "lon", "lat", "pile_cnt", "capacity_kw", "load_rate",
    "avg_daily_traffic", "gap_score", "idle_score", "demand_score", "supply_score", "score",
    "traffic_norm", "charging_norm", "shortage_norm", "is_pile_grid",
}


def _expected_sd(conn, direction, limit):
    snap = rows(conn, "SELECT * FROM ads_grid_snapshot WHERE dt = ?", (LATEST,))
    if direction == "potential":
        pool = [r for r in snap if r["pile_cnt"] == 0]
        pool.sort(key=lambda r: (-r["gap_score"], -r["avg_daily_traffic"], r["grid_id"]))
    else:
        pool = [r for r in snap if r["pile_cnt"] > 0]
        pool.sort(
            key=lambda r: (
                r["idle_score"] is None,
                -(r["idle_score"] if r["idle_score"] is not None else 0.0),
                r["load_rate"] is None,
                r["load_rate"] if r["load_rate"] is not None else 0.0,
                r["grid_id"],
            )
        )
    chosen = pool[:limit]
    items = []
    for idx, r in enumerate(chosen, start=1):
        gap = round(r["gap_score"], 4)
        idle = round(r["idle_score"], 4) if r["idle_score"] is not None else None
        items.append(
            {
                "rank": idx,
                "grid_id": r["grid_id"],
                "xzq_name": r["xzq_name"],
                "jd_name": r["jd_name"],
                "lon": round(r["lon"], 6),
                "lat": round(r["lat"], 6),
                "pile_cnt": r["pile_cnt"],
                "capacity_kw": round(r["capacity_kw"], 2),
                "load_rate": round(r["load_rate"], 6) if r["load_rate"] is not None else None,
                "avg_daily_traffic": round(r["avg_daily_traffic"], 2),
                "gap_score": gap,
                "idle_score": idle,
                "demand_score": round(r["demand_score"], 4),
                "supply_score": round(r["supply_score"], 4),
                "score": gap if direction == "potential" else idle,
                "traffic_norm": round(r["traffic_norm"], 4),
                "charging_norm": round(r["charging_norm"], 4),
                "shortage_norm": round(r["shortage_norm"], 4),
                "is_pile_grid": r["pile_cnt"] > 0,
            }
        )
    rates = [round(r["load_rate"], 6) for r in chosen if r["load_rate"] is not None]
    avg_rate = round(sum(rates) / len(rates), 6) if rates else None
    no_pile = sum(1 for r in chosen if r["pile_cnt"] == 0)
    return {
        "items": items,
        "pool": len(pool),
        "total": len(snap),
        "top_n_no_pile": no_pile,
        "avg_rate": avg_rate,
    }


def test_supply_demand_potential_default(client, conn):
    resp = client.get("/api/v1/supply-demand")
    assert resp.status_code == 200
    body = resp.json()
    assert body["dt"] == LATEST
    assert body["direction"] == "potential"
    assert body["label"] == "潜在需求"
    assert body["total_grids"] == 80
    assert body["total_scored"] == 80
    assert body["eligible_count"] == 50
    exp = _expected_sd(conn, "potential", 5)
    assert body["items"] == exp["items"]
    assert len(body["items"]) == 5
    for item in body["items"]:
        assert set(item) == SD_ITEM_KEYS
        assert item["pile_cnt"] == 0
        assert item["is_pile_grid"] is False
        assert item["load_rate"] is None
        assert item["idle_score"] is None
        assert item["score"] == item["gap_score"]
        assert item["capacity_kw"] == 0.0
    # 同分（gap=98.0）按日均车流降序：100_204（19296 辆）在 100_202（19104 辆）之前
    assert [i["grid_id"] for i in body["items"][:2]] == ["100_204", "100_202"]
    assert body["items"][0]["gap_score"] == body["items"][1]["gap_score"] == 98.0
    assert body["items"][0]["avg_daily_traffic"] > body["items"][1]["avg_daily_traffic"]
    assert [i["grid_id"] for i in body["items"]] == ["100_204", "100_202", "100_203", "101_202", "101_203"]
    # 得分有区分度（非全部相同）
    assert len({i["gap_score"] for i in body["items"]}) >= 4

    summary = body["summary"]
    assert summary == {
        "limit": 5,
        "top_n_no_pile": 5,
        "top_n_avg_load_rate": None,
        "pool_count": 50,
        "total_grids": 80,
    }
    callout = body["callout"]
    assert "Top5 全部为无桩网格" in callout
    assert "日均车流" in callout and "gap_score" in callout
    assert "平均负载率" not in callout


def test_supply_demand_potential_limit(client, conn):
    resp = client.get("/api/v1/supply-demand", params={"direction": "potential", "limit": 50})
    assert resp.status_code == 200
    body = resp.json()
    exp = _expected_sd(conn, "potential", 50)
    assert body["items"] == exp["items"]
    assert len(body["items"]) == 50
    assert body["eligible_count"] == 50
    assert body["summary"]["top_n_no_pile"] == 50
    assert "Top50 全部为无桩网格" in body["callout"]
    # 榜单覆盖全部 50 个无桩候选网格
    assert len({i["grid_id"] for i in body["items"]}) == 50


def test_supply_demand_idle_default(client, conn):
    resp = client.get("/api/v1/supply-demand", params={"direction": "idle"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["direction"] == "idle"
    assert body["label"] == "设施闲置"
    assert body["eligible_count"] == 30
    assert body["total_grids"] == 80 and body["total_scored"] == 80
    exp = _expected_sd(conn, "idle", 5)
    assert body["items"] == exp["items"]
    for item in body["items"]:
        assert set(item) == SD_ITEM_KEYS
        assert item["pile_cnt"] > 0
        assert item["is_pile_grid"] is True
        assert item["idle_score"] is not None
        assert item["score"] == item["idle_score"]
        assert item["load_rate"] is not None
    # 同分（idle_score=67.0）按 load_rate 升序：S 先 104_201(4.85%) → 114_201 → 109_201
    top3 = body["items"][:3]
    assert [i["grid_id"] for i in top3] == ["104_201", "114_201", "109_201"]
    assert all(i["idle_score"] == 67.0 for i in top3)
    rates = [i["load_rate"] for i in top3]
    assert rates == sorted(rates)
    # Top5 期望（含 64 分组）
    assert [i["grid_id"] for i in body["items"]] == ["104_201", "114_201", "109_201", "104_200", "114_200"]

    summary = body["summary"]
    assert summary["limit"] == 5
    assert summary["top_n_no_pile"] == 0
    assert summary["pool_count"] == 30
    assert summary["total_grids"] == 80
    assert summary["top_n_avg_load_rate"] == pytest.approx(exp["avg_rate"], abs=1e-9)
    assert summary["top_n_avg_load_rate"] is not None
    callout = body["callout"]
    assert "Top5 全部为有桩网格" in callout
    assert f"平均负载率 {exp['avg_rate'] * 100:.2f}%" in callout
    assert "idle_score" in callout
    assert "全部为无桩" not in callout


def test_supply_demand_idle_limit_and_other_dt(client):
    body = client.get("/api/v1/supply-demand?direction=idle&limit=30").json()
    assert len(body["items"]) == 30
    assert body["summary"]["top_n_no_pile"] == 0
    assert body["summary"]["pool_count"] == 30
    assert body["items"][0]["rank"] == 1 and body["items"][-1]["rank"] == 30
    # 非最新 dt：ads_grid_snapshot 仅保留最新日 → 404
    resp = client.get("/api/v1/supply-demand?dt=2026-09-06")
    assert resp.status_code == 404
    assert "ads_grid_snapshot" in resp.json()["detail"]
    assert client.get("/api/v1/supply-demand?direction=bogus").status_code == 422
    assert client.get("/api/v1/supply-demand?limit=0").status_code == 422
    assert client.get("/api/v1/supply-demand?limit=51").status_code == 422
    assert client.get("/api/v1/supply-demand?dt=bad").status_code == 404


def test_supply_demand_callout_reflects_limit_and_data(client):
    """callout 由实际返回结果生成：不同 limit 文案中的 TopN 随之变化。"""
    for limit in (1, 3, 10):
        body = client.get("/api/v1/supply-demand", params={"direction": "potential", "limit": limit}).json()
        assert f"Top{limit}" in body["callout"]
        assert body["summary"]["limit"] == limit
    # 构造混合结果：把 100_204（无桩）改成有桩但仍在 potential 榜？potential 过滤 pile_cnt=0，不可能混合；
    # 验证 idle 在 pool 为空时 callout 不写死：把全部 pile_cnt 改 0 → idle 候选池为空
    # （使用独立假库连接，避免污染其他测试）


def test_supply_demand_empty_pool_callout(settings):
    conn = build_fake_db()
    try:
        conn.execute("UPDATE ads_grid_snapshot SET pile_cnt = 0, idle_score = NULL")
        conn.commit()
        app = make_app(settings, conn)
        with TestClient(app) as c:
            body = c.get("/api/v1/supply-demand?direction=idle").json()
        assert body["eligible_count"] == 0
        assert body["items"] == []
        assert "没有" in body["callout"] and "pile_cnt>0" in body["callout"]
        assert body["summary"]["top_n_avg_load_rate"] is None
        assert body["summary"]["top_n_no_pile"] == 0
    finally:
        conn.close()


# ==========================================================================
# /supply-demand/formula
# ==========================================================================
def test_supply_demand_formula(client):
    resp = client.get("/api/v1/supply-demand/formula")
    assert resp.status_code == 200
    body = resp.json()
    assert body["version"] == "1.0"
    assert body["universe"] == "2026-09-07 全部 28,110 个网格"
    gap = body["gap_score"]
    assert gap["name"] == "缺口分"
    assert gap["expression"] == "gap_score = 100 × (0.45 × traffic_norm + 0.25 × charging_norm + 0.30 × shortage_norm)"
    assert gap["weights"] == {"traffic_norm": 0.45, "charging_norm": 0.25, "shortage_norm": 0.30}
    assert set(gap["normalization"]) == {"traffic_norm", "charging_norm", "shortage_norm"}
    assert "P5" in gap["normalization"]["traffic_norm"] and "P99" in gap["normalization"]["traffic_norm"]
    assert "28,110" in gap["normalization"]["traffic_norm"]
    assert "5,000" in gap["normalization"]["traffic_norm"] or "28,110" in gap["normalization"]["traffic_norm"]
    assert "capacity=0 → 1" in gap["normalization"]["shortage_norm"]

    idle = body["idle_score"]
    assert idle["name"] == "闲置分"
    assert idle["expression"] == "idle_score = 100 × (0.55 × low_utilization + 0.20 × low_traffic + 0.25 × spare_capacity_scale)"
    assert idle["weights"] == {"low_utilization": 0.55, "low_traffic": 0.20, "spare_capacity_scale": 0.25}
    assert set(idle["normalization"]) == {"low_utilization", "low_traffic", "spare_capacity_scale"}
    assert "5,000 个有桩网格" in idle["normalization"]["low_utilization"]
    assert "28,110" in idle["normalization"]["low_traffic"]
    assert "P95" in idle["normalization"]["spare_capacity_scale"]

    rules = body["direction_rules"]
    assert "pile_cnt = 0" in rules["potential"] and "gap_score 降序" in rules["potential"]
    assert "pile_cnt > 0" in rules["idle"] and "idle_score 降序" in rules["idle"]
    assert "load_rate 升序" in rules["idle"]

    assert len(body["notes"]) == 2
    assert "规划筛查信号" in body["notes"][0]
    assert "7 天日均车流" in body["notes"][1]

    # 额外提供 demand_score / supply_score 公式（与 docs/data-model.md 1.5 一致）
    demand = body["demand_score"]
    assert demand["weights"] == {"traffic_norm": 0.60, "charging_norm": 0.40}
    assert "0.60 × traffic_norm + 0.40 × charging_norm" in demand["expression"]
    supply = body["supply_score"]
    assert supply["weights"] == {"capacity_kw": 1.0}
    assert "clip(capacity_kw/capacity_p99, 0, 1)" in supply["expression"]


def test_supply_demand_formula_does_not_need_db(conn, settings):
    app = make_app(settings, conn)
    app.state.session_factory = lambda: (_ for _ in ()).throw(RuntimeError("db must not be touched"))
    with TestClient(app) as c:
        resp = c.get("/api/v1/supply-demand/formula")
    assert resp.status_code == 200
    assert resp.json()["gap_score"]["weights"]["traffic_norm"] == 0.45


# ==========================================================================
# /quality
# ==========================================================================
QUALITY_KEYS = [
    "fault_start_slot", "fault_end_slot",
    "missing_vehicle_rate", "missing_pile_rate", "missing_power_rate",
    "missing_vehicle_expected", "missing_vehicle_observed",
    "missing_pile_expected", "missing_pile_observed",
    "missing_power_expected", "missing_power_observed",
    "missing_vehicle_normal_rate", "missing_pile_normal_rate", "missing_power_normal_rate",
    "outage_pile_min", "outage_pile_max", "outage_power_min", "outage_power_max",
    "peak_0907_kw", "peak_baseline_kw", "peak_drop_pct", "peak_baseline_days",
    "recon_matched_rows", "recon_checked_rows", "recon_median_abs_diff_kw", "recon_max_abs_diff_kw",
    "recon_mismatch_gt_1kw", "station_ge_charge_violations", "station_ge_charge_checked",
    "night_pv_violations", "rows_vehicle", "rows_pile", "rows_power",
]


def test_quality_contract_shape_and_values(client, conn):
    resp = client.get("/api/v1/quality")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == {"dt", "fault_window", "outage", "missing", "reconciliation", "highlights", "sources"}
    assert body["dt"] == LATEST
    q = {r["metric_key"]: r["metric_value"] for r in rows(conn, "SELECT * FROM ads_data_quality")}

    assert body["fault_window"] == {
        "start_slot": 69, "end_slot": 80, "start_time": "17:00", "end_time": "19:45", "label": "平台采集故障",
    }
    outage = body["outage"]
    assert set(outage) == {
        "pile_missing_min", "pile_missing_max", "power_missing_min", "power_missing_max",
        "peak_drop_pct", "peak_0907_kw", "peak_baseline_kw", "baseline_days",
    }
    assert outage["pile_missing_min"] == pytest.approx(q["outage_pile_min"], abs=1e-6)
    assert outage["pile_missing_max"] == pytest.approx(q["outage_pile_max"], abs=1e-6)
    assert outage["power_missing_min"] == pytest.approx(q["outage_power_min"], abs=1e-6)
    assert outage["power_missing_max"] == pytest.approx(q["outage_power_max"], abs=1e-6)
    assert outage["peak_drop_pct"] == pytest.approx(q["peak_drop_pct"], abs=1e-6)
    assert outage["peak_0907_kw"] == pytest.approx(q["peak_0907_kw"])
    assert outage["peak_baseline_kw"] == pytest.approx(q["peak_baseline_kw"])
    assert outage["baseline_days"] == ["2026-09-01", "2026-09-02", "2026-09-03", "2026-09-04"]

    missing = body["missing"]
    assert [m["side"] for m in missing] == ["vehicle", "pile", "power"]
    assert [m["label"] for m in missing] == ["车侧", "桩侧", "网侧"]
    for item, side in zip(missing, ("vehicle", "pile", "power")):
        assert set(item) == {"side", "label", "rate", "normal_rate", "expected", "observed", "definition"}
        assert item["rate"] == pytest.approx(round(q[f"missing_{side}_rate"], 6), abs=1e-9)
        assert item["normal_rate"] == pytest.approx(round(q[f"missing_{side}_normal_rate"], 6), abs=1e-9)
        assert item["expected"] == int(q[f"missing_{side}_expected"])
        assert item["observed"] == int(q[f"missing_{side}_observed"])
        # 缺测率口径自洽：rate = 1 - observed/expected
        assert item["rate"] == pytest.approx(1 - item["observed"] / item["expected"], abs=1e-6)
        assert item["definition"]
    assert missing[0]["expected"] == 2698560
    assert missing[1]["expected"] == 480000
    assert missing[2]["expected"] == 2698560
    assert "28,110×96" in missing[0]["definition"]
    assert "5,000×96" in missing[1]["definition"]
    assert "28,110×96" in missing[2]["definition"]

    recon = body["reconciliation"]
    assert set(recon) == {"load_vs_pile", "station_ge_charge", "night_pv"}
    lvp = recon["load_vs_pile"]
    assert set(lvp) == {"checked_rows", "matched_rows", "median_abs_diff_kw", "max_abs_diff_kw", "mismatch_gt_1kw"}
    assert lvp["checked_rows"] == 18555489
    assert lvp["matched_rows"] == 3123456
    assert lvp["median_abs_diff_kw"] == pytest.approx(0.0)
    assert lvp["max_abs_diff_kw"] == pytest.approx(0.2)
    assert lvp["mismatch_gt_1kw"] == 0
    assert recon["station_ge_charge"] == {"violations": 0, "checked_rows": 18555489}
    assert recon["night_pv"] == {"violations": 0, "definition": "22:00–06:00 pv_gen>0 的行数"}

    assert body["sources"] == [
        "cpw_ods.vehicle_15min", "cpw_ods.pile_15min", "cpw_ods.power_15min", "cpw_app.ads_data_quality",
    ]


def test_quality_highlights_are_dynamic_and_consistent(client, conn):
    body = client.get("/api/v1/quality").json()
    highlights = body["highlights"]
    assert len(highlights) >= 4
    for h in highlights:
        assert set(h) == {"tone", "text"}
        assert h["tone"] in ("bad", "info")
        assert h["text"].strip()
    texts = [h["text"] for h in highlights]
    joined = "\n".join(texts)

    # 1) 故障窗口 + 峰值：使用实际值 18.24–18.62 / 16.78–17.02 / 9.5%，而非任务书示例 15.68 / 7.8
    assert "slot 69–80" in texts[0]
    assert "18.24%–18.62%" in texts[0]
    assert "16.78%–17.02%" in texts[0]
    assert "低估 9.5%" in texts[0]
    assert highlights[0]["tone"] == "bad"
    assert "15.68" not in joined
    assert "7.8%" not in joined
    assert "3.46" not in joined

    # 2) 峰值绝对值 + 公式
    assert "2,535 kW" in texts[1] and "2,800 kW" in texts[1]
    assert "2026-09-01…2026-09-04" in texts[1]
    assert "9.46%" in texts[1]
    assert highlights[1]["tone"] == "info"

    # 3) 对账：checked_rows / matched_rows 区分
    assert "配对 3,123,456 / 网侧 18,555,489 行" in texts[2]
    assert "中位差 0.000 kW" in texts[2] and "最大差 0.200 kW" in texts[2]
    assert ">1 kW 失配 0 行" in texts[2]
    assert highlights[2]["tone"] == "info"

    # 4) 不变式
    assert "校验 18,555,489 行，违反 0 行" in texts[3]
    assert "夜间 22:00–06:00 光伏 pv_gen>0 违反 0 行" in texts[3]

    # 5) 三侧缺测率（09-07 vs 09-04）
    assert "09-07 三侧缺测率" in texts[4]
    assert "车侧 6.32%、桩侧 4.50%、网侧 3.41%" in texts[4]
    assert "09-04 正常工作日：车侧 0.40%、桩侧 0.30%、网侧 0.40%" in texts[4]

    # 6) 7 日网侧缺测趋势（ads_daily_trend.missing_rate）
    assert "7 日网侧缺测率区间 0.40%–3.41%" in texts[5]
    assert "2026-09-07 为 3.41%" in texts[5]
    assert "其余日期最高 0.60%" in texts[5]


def test_quality_highlights_react_to_data_changes(client, conn):
    """修改指标键 → highlights 文案与 tone 跟随变化（证明非写死）。"""
    assert client.get("/api/v1/quality").json()["highlights"][0]["tone"] == "bad"
    conn.execute("UPDATE ads_data_quality SET metric_value = ? WHERE metric_key = ?", (0.0, "outage_pile_min"))
    conn.execute("UPDATE ads_data_quality SET metric_value = ? WHERE metric_key = ?", (0.0, "outage_pile_max"))
    conn.execute("UPDATE ads_data_quality SET metric_value = ? WHERE metric_key = ?", (0.0, "outage_power_min"))
    conn.execute("UPDATE ads_data_quality SET metric_value = ? WHERE metric_key = ?", (0.0, "outage_power_max"))
    conn.execute("UPDATE ads_data_quality SET metric_value = ? WHERE metric_key = ?", (-0.02, "peak_drop_pct"))
    conn.execute("UPDATE ads_data_quality SET metric_value = ? WHERE metric_key = ?", (5.0, "recon_mismatch_gt_1kw"))
    conn.commit()

    body = client.get("/api/v1/quality").json()
    texts = [h["text"] for h in body["highlights"]]
    assert "桩侧缺测 0.00%–0.00%" in texts[0]
    assert "网侧缺测 0.00%–0.00%" in texts[0]
    assert "高估 2.0%" in texts[0]
    assert "低估 9.5%" not in "\n".join(texts)
    # 缺测率为 0 且峰值仅高估 2% → 第一条不再是 bad
    assert body["highlights"][0]["tone"] == "info"
    # >1kW 失配 5 行 → 对账条目变 bad 且文案跟随
    recon_hl = next(h for h in body["highlights"] if "失配" in h["text"] and "对账" in h["text"])
    assert ">1 kW 失配 5 行" in recon_hl["text"]
    assert recon_hl["tone"] == "bad"


def test_quality_missing_key_returns_503(settings):
    conn = build_fake_db(quality_overrides={"outage_pile_min": None})
    try:
        app = make_app(settings, conn)
        with TestClient(app) as c:
            resp = c.get("/api/v1/quality")
        assert resp.status_code == 503
        assert "outage_pile_min" in resp.json()["detail"]
        assert "ads_data_quality" in resp.json()["detail"]
    finally:
        conn.close()


def test_quality_recon_matched_rows_optional_falls_back(settings):
    """recon_matched_rows / recon_checked_rows 缺失时不 503：matched=0，checked 回退 station_ge_charge_checked。"""
    conn = build_fake_db(quality_overrides={"recon_matched_rows": None, "recon_checked_rows": None})
    try:
        app = make_app(settings, conn)
        with TestClient(app) as c:
            resp = c.get("/api/v1/quality")
        assert resp.status_code == 200
        body = resp.json()
        lvp = body["reconciliation"]["load_vs_pile"]
        assert lvp["matched_rows"] == 0
        assert lvp["checked_rows"] == 18555489
        assert "配对数 0" in "\n".join(h["text"] for h in body["highlights"]) or "配对 0 / 网侧 18,555,489 行" in "\n".join(
            h["text"] for h in body["highlights"]
        )
    finally:
        conn.close()


def test_quality_baseline_days_fallback_without_trend(client, conn):
    conn.execute("DELETE FROM ads_daily_trend")
    conn.commit()
    resp = client.get("/api/v1/quality")
    assert resp.status_code == 200
    body = resp.json()
    # 趋势缺失时从 peak_baseline_days.note 里的日期解析基线日
    assert body["outage"]["baseline_days"] == ["2026-09-01", "2026-09-02", "2026-09-03", "2026-09-04"]
    texts = [h["text"] for h in body["highlights"]]
    assert "2026-09-01…2026-09-04" in texts[1]
    # 趋势相关 highlight 自动省略（不报错、不编造）
    assert not any("7 日网侧缺测率区间" in t for t in texts)


def test_quality_empty_table_503(client, conn):
    conn.execute("DELETE FROM ads_data_quality")
    conn.commit()
    resp = client.get("/api/v1/quality")
    assert resp.status_code == 503
    assert "ads_data_quality" in resp.json()["detail"]


# ==========================================================================
# /forecast
# ==========================================================================
def _expected_forecast(conn):
    data = rows(conn, "SELECT * FROM ads_forecast WHERE dt = ? ORDER BY slot ASC, grid_id ASC", (LATEST,))
    assert len(data) == 30 * 96
    matched = [r for r in data if r["actual_kw"] is not None and r["pred_kw"] is not None]
    triple = [r for r in matched if r["baseline_kw"] is not None]
    n = len(matched)
    nb = len(triple)

    abs_err = sum(abs(r["pred_kw"] - r["actual_kw"]) for r in matched)
    actual_sum = sum(r["actual_kw"] for r in matched)
    sq_err = sum((r["pred_kw"] - r["actual_kw"]) ** 2 for r in matched)
    wape = abs_err / actual_sum
    mae = abs_err / n
    rmse = math.sqrt(sq_err / n)

    b_abs = sum(abs(r["baseline_kw"] - r["actual_kw"]) for r in triple)
    b_actual = sum(r["actual_kw"] for r in triple)
    b_sq = sum((r["baseline_kw"] - r["actual_kw"]) ** 2 for r in triple)
    b_wape = b_abs / b_actual
    b_mae = b_abs / nb
    b_rmse = math.sqrt(b_sq / nb)
    imp = (b_wape - wape) * 100.0

    by_slot = {}
    for r in data:
        s = by_slot.setdefault(r["slot"], {"actual": 0.0, "pred": 0.0, "base": 0.0, "n_base": 0})
        if r["actual_kw"] is not None and r["pred_kw"] is not None:
            s["actual"] += r["actual_kw"]
            s["pred"] += r["pred_kw"]
            if r["baseline_kw"] is not None:
                s["base"] += r["baseline_kw"]
                s["n_base"] += 1
    city_sq = 0.0
    for slot in range(1, SLOTS + 1):
        s = by_slot.get(slot, {"actual": 0.0, "pred": 0.0})
        diff = s["pred"] - s["actual"]
        city_sq += diff * diff
    rmse_city = math.sqrt(city_sq / SLOTS)

    metrics = {
        "wape": round(wape, 6),
        "mae_kw": round(mae, 4),
        "rmse_kw": round(rmse, 4),
        "baseline_wape": round(b_wape, 6),
        "baseline_mae_kw": round(b_mae, 4),
        "baseline_rmse_kw": round(b_rmse, 4),
        "wape_improvement_pp": round(imp, 4),
        "n_grid_slot": n,
        "n_baseline_pairs": nb,
    }
    slots = []
    for slot in range(1, SLOTS + 1):
        s = by_slot.get(slot, {"actual": 0.0, "pred": 0.0, "base": 0.0, "n_base": 0})
        pred = s["pred"]
        slots.append(
            {
                "slot": slot,
                "time": slot_time(slot)[0],
                "actual_kw": round(s["actual"], 2),
                "pred_kw": round(pred, 2),
                "baseline_kw": round(s["base"], 2) if s["n_base"] > 0 else None,
                "lower_kw": round(pred - 1.28 * rmse_city, 2),
                "upper_kw": round(pred + 1.28 * rmse_city, 2),
                "is_fault_window": 69 <= slot <= 80,
            }
        )
    return {"metrics": metrics, "slots": slots, "rmse_city": round(rmse_city, 4), "n": n, "nb": nb}


def test_forecast_metrics_and_slots(client, conn):
    resp = client.get("/api/v1/forecast")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == {"dt", "model", "baseline", "metrics", "slots", "band", "note"}
    assert body["dt"] == LATEST
    exp = _expected_forecast(conn)

    # ---- model / baseline / band / note（契约文案） ----
    assert body["model"]["name"] == "星期感知的历史同时段加权模型"
    assert body["model"]["formula"] == "pred = Σ w_d × load_{g,d,slot} / Σ w_d，仅对工作日；权重 0.35/0.25/0.25/0.15（按日距由近到远）"
    assert body["model"]["description"]
    assert "09-01..09-04" in body["model"]["description"]
    assert "不使用 09-07 当日信息" in body["model"]["description"]
    assert body["baseline"] == {"name": "前一日同时段", "description": "09-06 同一 grid_id + slot 的 charge_load"}
    assert body["band"] == {"method": "±1.28 × 城市级残差 RMSE", "rmse_city_kw": exp["rmse_city"]}
    assert body["note"] == (
        "WAPE/MAE/RMSE 在 5,000 有桩网格 × 96 时段的匹配样本上计算；"
        "气候化仅为误差诊断带，不是概率置信区间。"
    )

    # ---- metrics：独立暴力复算 ----
    metrics = body["metrics"]
    assert set(metrics) == {
        "wape", "mae_kw", "rmse_kw", "baseline_wape", "baseline_mae_kw", "baseline_rmse_kw",
        "wape_improvement_pp", "n_grid_slot", "n_baseline_pairs",
    }
    assert metrics == exp["metrics"]
    assert metrics["n_grid_slot"] == exp["n"] == 2304
    assert metrics["n_baseline_pairs"] == exp["nb"]
    assert metrics["n_baseline_pairs"] < metrics["n_grid_slot"]  # 基线有额外缺测
    assert metrics["n_grid_slot"] > 0
    # wape_improvement_pp 严格按契约字面公式 (baseline_wape - wape) * 100
    assert metrics["wape_improvement_pp"] == pytest.approx(
        round((metrics["baseline_wape"] - metrics["wape"]) * 100.0, 4), abs=1e-4
    )
    assert metrics["wape"] > 0 and metrics["mae_kw"] > 0 and metrics["rmse_kw"] > 0
    assert metrics["baseline_wape"] > metrics["wape"]  # 模型优于基线
    assert metrics["wape_improvement_pp"] > 0
    # WAPE / MAE / RMSE 量纲自洽（合成数据误差绝对值 0.5 → MAE=0.5）
    assert metrics["mae_kw"] == pytest.approx(0.5, abs=1e-4)
    assert metrics["rmse_kw"] == pytest.approx(0.5, abs=1e-4)
    assert metrics["baseline_mae_kw"] == pytest.approx(2.0, abs=1e-4)
    assert metrics["baseline_rmse_kw"] == pytest.approx(2.0, abs=1e-4)

    # ---- slots：96 项，逐项与暴力计算一致 ----
    slots = body["slots"]
    assert len(slots) == 96
    assert [s["slot"] for s in slots] == list(range(1, 97))
    assert slots == exp["slots"]
    assert slots[0]["time"] == "00:00" and slots[95]["time"] == "23:45"
    assert [s["slot"] for s in slots if s["is_fault_window"]] == list(range(69, 81))
    # 误差带上下界 = pred ± 1.28 × rmse_city；宽度恒定
    rmse_city = body["band"]["rmse_city_kw"]
    for s in slots:
        assert s["upper_kw"] - s["lower_kw"] == pytest.approx(2 * 1.28 * rmse_city, abs=0.02)
        assert s["lower_kw"] <= s["pred_kw"] <= s["upper_kw"]
        assert isinstance(s["actual_kw"], (int, float)) and isinstance(s["pred_kw"], (int, float))
    # 故障窗口内 actual 仍来自有观测的匹配网格求和；baseline 仍按可得样本求和
    fault_slot = slots[68]
    assert fault_slot["is_fault_window"] is True
    assert fault_slot["baseline_kw"] is not None
    # 城市曲线 = 匹配网格求和（不是均值；合成数据 30 网格单时段约 600+ kW）
    assert slots[0]["actual_kw"] > 500
    assert slots[0]["actual_kw"] == exp["slots"][0]["actual_kw"]


def test_forecast_cache(client, app):
    first = client.get("/api/v1/forecast")
    mid = app.state.cache.stats()
    second = client.get("/api/v1/forecast")
    after = app.state.cache.stats()
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert after["hits"] > mid["hits"]
    assert app.state.cache.get(("forecast", LATEST)) is not None
    assert after["entries"] >= 1


def test_forecast_empty_404(client, conn):
    conn.execute("DELETE FROM ads_forecast")
    conn.commit()
    resp = client.get("/api/v1/forecast")
    assert resp.status_code == 404
    assert "ads_forecast" in resp.json()["detail"]
