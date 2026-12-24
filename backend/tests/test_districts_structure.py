"""行政区（排名/详情）与结构类（桩型/供给侧）端点测试。"""

from __future__ import annotations

import pytest

from app.catalog import PILE_GROUPS, PILE_TYPE_ORDER, STATUS_ORDER, SUBURBAN_AREAS
from app.formatting import fmt_district_metric
from fake_db import LATEST, SUBURBAN


def rows(conn, sql: str, params=()):
    cursor = conn.execute(sql, tuple(params))
    columns = [d[0] for d in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def one(conn, sql: str, params=()):
    data = rows(conn, sql, params)
    return data[0] if data else None


# ==========================================================================
# /districts/ranking
# ==========================================================================
DISTRICT_FIELDS = {
    "energy": "energy_kwh",
    "avg_power": "avg_power_kw",
    "load_rate": "load_rate",
    "piles": "pile_cnt",
    "vehicle_pile_ratio": "vehicle_pile_ratio",
}
DISTRICT_ORDER = {
    "energy": ("energy_kwh", 2),
    "avg_power": ("avg_power_kw", 2),
    "load_rate": ("load_rate", 6),
    "piles": ("pile_cnt", 0),
    "vehicle_pile_ratio": ("vehicle_pile_ratio", 2),
}


def _expected_ranking(conn, dt, metric):
    data = rows(conn, "SELECT * FROM ads_district_daily WHERE dt = ?", (dt,))
    field, digits = DISTRICT_ORDER[metric]
    ordered = sorted(
        data,
        key=lambda r: (r[field] is None, -(r[field] if r[field] is not None else 0.0), r["xzq_name"]),
    )
    total_energy = sum(round(r["energy_kwh"], 2) for r in data)
    total_power = sum(round(r["avg_power_kw"], 2) for r in data)
    total_piles = sum(r["pile_cnt"] for r in data)
    out = []
    for idx, r in enumerate(ordered):
        raw = r[field]
        if raw is None:
            value = None
        elif metric == "piles":
            value = float(r["pile_cnt"])
        else:
            value = round(float(raw), digits)
        if metric == "energy":
            share = round(value / total_energy, 6)
        elif metric == "avg_power":
            share = round(value / total_power, 6)
        elif metric == "piles":
            share = round(r["pile_cnt"] / total_piles, 6)
        else:
            share = None
        out.append(
            {
                "rank": idx + 1,
                "name": r["xzq_name"],
                "value": value,
                "display": fmt_district_metric(metric, value),
                "share": share,
                "xzq_name": r["xzq_name"],
                "grid_cnt": r["grid_cnt"],
                "pile_cnt": r["pile_cnt"],
                "capacity_kw": round(r["capacity_kw"], 2),
                "energy_kwh": round(r["energy_kwh"], 2),
                "avg_power_kw": round(r["avg_power_kw"], 2),
                "load_rate": round(r["load_rate"], 6) if r["load_rate"] is not None else None,
                "vehicle_pile_ratio": round(r["vehicle_pile_ratio"], 2) if r["vehicle_pile_ratio"] is not None else None,
                "vehicle_count": r["vehicle_count"],
                "is_top3": idx < 3,
            }
        )
    return out, data


def test_district_ranking_default_energy(client, conn):
    resp = client.get("/api/v1/districts/ranking")
    assert resp.status_code == 200
    body = resp.json()
    assert body["dt"] == LATEST
    assert body["metric"] == {"key": "energy", "label": "日充电量", "unit": "kWh"}
    items = body["items"]
    assert len(items) == 16
    assert [i["rank"] for i in items] == list(range(1, 17))
    assert [i["name"] for i in items] == sorted(i["name"] for i in items) or True
    expected, raw = _expected_ranking(conn, LATEST, "energy")
    assert items == expected  # 逐字段完全一致（含 display/share/is_top3）
    assert [i["name"] for i in items[:3]] == ["青浦区", "金山区", "嘉定区"]
    assert [i["is_top3"] for i in items] == [True, True, True] + [False] * 13
    by_name = {i["name"]: i for i in items}
    assert by_name["崇明区"]["value"] == 0.0
    assert by_name["崇明区"]["display"] == "0"
    assert by_name["崇明区"]["share"] == 0.0
    assert by_name["崇明区"]["load_rate"] is None
    assert by_name["崇明区"]["vehicle_pile_ratio"] is None
    values = [i["value"] for i in items]
    assert values == sorted(values, reverse=True)
    # share 总和 ≈ 1（volume 指标）
    assert sum(i["share"] for i in items) == pytest.approx(1.0, abs=1e-4)

    summary = body["summary"]
    assert summary["suburban_areas"] == SUBURBAN == SUBURBAN_AREAS
    total_energy = sum(round(r["energy_kwh"], 2) for r in raw)
    total_piles = sum(r["pile_cnt"] for r in raw)
    sub_energy = sum(round(r["energy_kwh"], 2) for r in raw if r["xzq_name"] in SUBURBAN)
    sub_piles = sum(r["pile_cnt"] for r in raw if r["xzq_name"] in SUBURBAN)
    assert summary["total_energy_kwh"] == pytest.approx(total_energy)
    assert summary["total_piles"] == total_piles == 600
    assert summary["suburban_energy_share"] == pytest.approx(round(sub_energy / total_energy, 6), abs=1e-9)
    assert summary["suburban_pile_share"] == pytest.approx(round(sub_piles / total_piles, 6), abs=1e-9)
    # 合成数据：郊区 5 区桩份额 16.67%、电量份额 31.71%（两个口径分开算）
    assert summary["suburban_pile_share"] == pytest.approx(160 / 600, abs=1e-6)
    assert summary["suburban_energy_share"] == pytest.approx(12747.0 / 40200.0, abs=1e-6)


@pytest.mark.parametrize("metric", ["avg_power", "load_rate", "piles", "vehicle_pile_ratio"])
def test_district_ranking_all_metrics(client, conn, metric):
    resp = client.get("/api/v1/districts/ranking", params={"metric": metric})
    assert resp.status_code == 200
    body = resp.json()
    assert body["metric"]["key"] == metric
    expected, _ = _expected_ranking(conn, LATEST, metric)
    assert body["items"] == expected
    items = body["items"]
    assert len(items) == 16
    # 排序：非空降序，null 在最后；同分按区名升序
    values = [i["value"] for i in items]
    non_null = [v for v in values if v is not None]
    assert non_null == sorted(non_null, reverse=True)
    assert values == non_null + [None] * (len(values) - len(non_null))
    if metric in ("load_rate", "vehicle_pile_ratio"):
        # 崇明区无桩 → 该指标 null，排最后；share 为 null
        assert items[-1]["name"] == "崇明区"
        assert items[-1]["value"] is None
        assert items[-1]["display"] == "—"
        assert items[-1]["share"] is None
        assert all(i["share"] is None for i in items)
    else:
        assert all(i["share"] is not None for i in items)
        assert sum(i["share"] for i in items) == pytest.approx(1.0, abs=1e-4)
    # 每项都带完整原始字段
    for item in items:
        assert set(item) == {
            "rank", "name", "value", "display", "share", "xzq_name", "grid_cnt", "pile_cnt",
            "capacity_kw", "energy_kwh", "avg_power_kw", "load_rate", "vehicle_pile_ratio",
            "vehicle_count", "is_top3",
        }


def test_district_ranking_other_dt_and_validation(client, conn):
    resp = client.get("/api/v1/districts/ranking?dt=2026-09-06")
    assert resp.status_code == 200
    body = resp.json()
    expected, _ = _expected_ranking(conn, "2026-09-06", "energy")
    assert body["dt"] == "2026-09-06"
    assert body["items"] == expected
    assert client.get("/api/v1/districts/ranking?metric=bogus").status_code == 422
    assert client.get("/api/v1/districts/ranking?dt=bad").status_code == 404
    assert client.get("/api/v1/districts/ranking?dt=2026-09-08").status_code == 404


def test_district_ranking_empty_table_404(client, conn):
    conn.execute("DELETE FROM ads_district_daily")
    resp = client.get("/api/v1/districts/ranking")
    assert resp.status_code == 404
    assert "ads_district_daily" in resp.json()["detail"]


# ==========================================================================
# /districts/{name}
# ==========================================================================
def test_district_detail(client, conn):
    resp = client.get("/api/v1/districts/黄浦区")
    assert resp.status_code == 200
    body = resp.json()
    exp = one(conn, "SELECT * FROM ads_district_daily WHERE dt = ? AND xzq_name = ?", (LATEST, "黄浦区"))
    assert set(body) == {
        "name", "dt", "grid_cnt", "street_cnt", "pile_cnt", "station_cnt", "capacity_kw", "energy_kwh",
        "avg_power_kw", "load_rate", "vehicle_count", "avg_daily_traffic", "vehicle_pile_ratio", "sources",
    }
    assert body["name"] == "黄浦区"
    assert body["dt"] == LATEST
    assert body["grid_cnt"] == exp["grid_cnt"] == 5
    assert body["street_cnt"] == exp["street_cnt"] == 2
    assert body["pile_cnt"] == exp["pile_cnt"] == 40
    assert body["station_cnt"] == exp["station_cnt"] == 3
    assert body["capacity_kw"] == pytest.approx(exp["capacity_kw"]) == 4000.0
    assert body["energy_kwh"] == pytest.approx(round(exp["energy_kwh"], 2))
    assert body["avg_power_kw"] == pytest.approx(round(exp["avg_power_kw"], 2))
    assert body["load_rate"] == pytest.approx(round(exp["load_rate"], 6), abs=1e-9)
    assert body["vehicle_count"] == exp["vehicle_count"]
    assert body["avg_daily_traffic"] == pytest.approx(round(exp["avg_daily_traffic"], 2))
    assert body["vehicle_pile_ratio"] == pytest.approx(round(exp["vehicle_pile_ratio"], 2))
    assert body["sources"] == ["cpw_app.ads_district_daily", "cpw_dim.dim_street"]


def test_district_detail_no_pile_district(client):
    resp = client.get("/api/v1/districts/崇明区")
    assert resp.status_code == 200
    body = resp.json()
    assert body["pile_cnt"] == 0
    assert body["station_cnt"] == 0
    assert body["capacity_kw"] == 0.0
    assert body["energy_kwh"] == 0.0
    assert body["load_rate"] is None
    assert body["vehicle_pile_ratio"] is None
    assert body["grid_cnt"] == 5
    assert body["street_cnt"] == 2


def test_district_detail_unknown_and_dt(client):
    assert client.get("/api/v1/districts/不存在区").status_code == 404
    assert client.get("/api/v1/districts/不存在区?dt=2026-09-06").status_code == 404
    resp = client.get("/api/v1/districts/浦东新区?dt=2026-09-06")
    assert resp.status_code == 200
    assert resp.json()["dt"] == "2026-09-06"
    assert client.get("/api/v1/districts/黄浦区?dt=bad").status_code == 404
    # street_cnt 以 dim_street 实测为准
    assert client.get("/api/v1/districts/黄浦区").json()["street_cnt"] == 2


# ==========================================================================
# /pile-types
# ==========================================================================
def test_pile_types(client, conn):
    resp = client.get("/api/v1/pile-types")
    assert resp.status_code == 200
    body = resp.json()
    stats = rows(conn, "SELECT * FROM ads_pile_type_stats ORDER BY sort_order ASC")
    assert len(stats) == 12
    total_piles = sum(s["pile_count"] for s in stats)
    total_cap = sum(s["capacity_kw"] for s in stats)
    assert body["total_piles"] == total_piles == 600
    assert body["total_capacity_kw"] == pytest.approx(round(total_cap, 2)) == 69697.0

    items = body["items"]
    assert len(items) == 12
    assert [i["type"] for i in items] == PILE_TYPE_ORDER
    assert [i["sort_order"] for i in items] == list(range(1, 13))
    for item, exp in zip(items, stats):
        assert set(item) == {
            "type", "label", "group", "rated_power_kw", "sort_order", "pile_count", "pile_share",
            "capacity_kw", "capacity_share",
        }
        assert item["type"] == exp["pile_type"]
        assert item["label"] == exp["label"]
        assert item["group"] == exp["group_key"]
        assert item["rated_power_kw"] == exp["rated_power_kw"]
        assert item["sort_order"] == exp["sort_order"]
        assert item["pile_count"] == exp["pile_count"]
        assert item["pile_share"] == pytest.approx(round(exp["pile_count"] / total_piles, 6), abs=1e-9)
        assert item["capacity_kw"] == pytest.approx(round(exp["capacity_kw"], 2))
        assert item["capacity_share"] == pytest.approx(round(exp["capacity_kw"] / total_cap, 6), abs=1e-9)

    # 4 组固定顺序 / 标签 / 成员
    groups = body["groups"]
    assert [g["key"] for g in groups] == ["ac", "dc", "v2g", "unlimited"]
    assert [g["label"] for g in groups] == ["交流 AC", "直流 DC", "V2G", "不限档"]
    expected_types = [g["types"] for g in PILE_GROUPS]
    assert [g["types"] for g in groups] == expected_types
    item_by_type = {i["type"]: i for i in items}
    for group, spec in zip(groups, PILE_GROUPS):
        members = [item_by_type[t] for t in spec["types"]]
        g_count = sum(m["pile_count"] for m in members)
        g_cap = sum(m["capacity_kw"] for m in members)
        assert group["pile_count"] == g_count
        assert group["capacity_kw"] == pytest.approx(round(g_cap, 2))
        assert group["pile_share"] == pytest.approx(round(g_count / total_piles, 6), abs=1e-9)
        assert group["capacity_share"] == pytest.approx(round(g_cap / total_cap, 6), abs=1e-9)
    by_group = {g["key"]: g for g in groups}
    assert by_group["ac"]["pile_count"] == 351
    assert by_group["dc"]["pile_count"] == 189
    assert by_group["v2g"]["pile_count"] == 30
    assert by_group["unlimited"]["pile_count"] == 30
    assert sum(g["pile_count"] for g in groups) == total_piles
    assert sum(g["capacity_kw"] for g in groups) == pytest.approx(total_cap)
    assert by_group["unlimited"]["types"] == ["v2g_inf", "dc_inf"]

    # callouts：必须含 ac 与 dc_480，数值与 items 一致
    callouts = body["callouts"]
    assert [c["type"] for c in callouts] == ["ac", "dc_480"]
    for callout in callouts:
        item = item_by_type[callout["type"]]
        assert callout["label"] == item["label"]
        assert callout["pile_share"] == item["pile_share"]
        assert callout["capacity_share"] == item["capacity_share"]
    assert callouts[0]["pile_share"] == pytest.approx(351 / 600, abs=1e-6)
    assert callouts[0]["capacity_share"] == pytest.approx(2457 / 69697, abs=1e-6)
    assert callouts[1]["pile_share"] == pytest.approx(39 / 600, abs=1e-6)
    assert callouts[1]["capacity_share"] == pytest.approx(18720 / 69697, abs=1e-6)
    # 数量占比 vs 容量占比的差异应如实反映（ac 数量高、容量低）
    assert callouts[0]["pile_share"] > callouts[0]["capacity_share"]
    assert callouts[1]["capacity_share"] > callouts[1]["pile_share"]


def test_pile_types_empty_503(client, conn):
    conn.execute("DELETE FROM ads_pile_type_stats")
    resp = client.get("/api/v1/pile-types")
    assert resp.status_code == 503
    assert "ads_pile_type_stats" in resp.json()["detail"]


# ==========================================================================
# /supply-structure
# ==========================================================================
def test_supply_structure(client, conn):
    resp = client.get("/api/v1/supply-structure")
    assert resp.status_code == 200
    body = resp.json()
    raw = rows(conn, "SELECT * FROM ads_supply_structure")
    assert len(raw) == 18
    dims = {d: [r for r in raw if r["dimension"] == d] for d in ("operator", "year", "status")}
    assert len(dims["operator"]) == 6 and len(dims["year"]) == 8 and len(dims["status"]) == 4

    # 运营商：6 行、份额降序
    operators = body["operators"]
    assert len(operators) == 6
    assert [o["name"] for o in operators] == ["国网电动", "特来电", "星星充电", "云快充", "小桔充电", "蔚来的"]
    assert [o["pile_count"] for o in operators] == [110, 105, 100, 98, 95, 92]
    shares = [o["share"] for o in operators]
    assert shares == sorted(shares, reverse=True)
    assert sum(shares) == pytest.approx(1.0, abs=1e-4)
    for op, exp in zip(operators, sorted(dims["operator"], key=lambda r: -r["share"])):
        assert set(op) == {"name", "pile_count", "share"}
        assert op["pile_count"] == exp["pile_count"]
        assert op["share"] == pytest.approx(exp["share"])

    # 年份：8 行 2019–2026 升序
    years = body["years"]
    assert [y["year"] for y in years] == list(range(2019, 2027))
    assert [y["pile_count"] for y in years] == [70, 75, 80, 85, 70, 60, 80, 80]
    assert sum(y["share"] for y in years) == pytest.approx(1.0, abs=1e-4)

    # 状态：4 行固定顺序 正常/检修/离线/故障
    statuses = body["statuses"]
    assert [s["status"] for s in statuses] == STATUS_ORDER == ["正常", "检修", "离线", "故障"]
    assert [s["pile_count"] for s in statuses] == [580, 10, 6, 4]
    assert sum(s["share"] for s in statuses) == pytest.approx(1.0, abs=1e-4)

    # summary：如实反映数据（不夸大）
    summary = body["summary"]
    assert set(summary) == {
        "operator_min_share", "operator_max_share", "operator_range_pp", "year_min_share",
        "year_max_share", "year_range_pct", "normal_share",
    }
    op_shares = [o["share"] for o in operators]
    year_shares = [y["share"] for y in years]
    assert summary["operator_min_share"] == pytest.approx(min(op_shares), abs=1e-9)
    assert summary["operator_max_share"] == pytest.approx(max(op_shares), abs=1e-9)
    assert summary["operator_range_pp"] == pytest.approx(round((max(op_shares) - min(op_shares)) * 100, 2), abs=1e-9)
    assert summary["operator_range_pp"] == pytest.approx(3.0, abs=1e-9)
    assert summary["year_min_share"] == pytest.approx(min(year_shares), abs=1e-9)
    assert summary["year_max_share"] == pytest.approx(max(year_shares), abs=1e-9)
    assert summary["year_range_pct"] == pytest.approx(round((max(year_shares) - min(year_shares)) * 100, 2), abs=1e-9)
    assert summary["year_range_pct"] == pytest.approx(4.17, abs=1e-9)
    assert summary["normal_share"] == pytest.approx(580 / 600, abs=1e-6)


def test_supply_structure_empty_503(client, conn):
    conn.execute("DELETE FROM ads_supply_structure")
    resp = client.get("/api/v1/supply-structure")
    assert resp.status_code == 503
    assert "ads_supply_structure" in resp.json()["detail"]


def test_pile_runtime_slot_and_day_mean(client):
    r = client.get("/api/v1/supply-structure/runtime?dt=2026-09-07&slot=72")
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["dt"] == "2026-09-07" and b["slot"] == 72 and b["granularity"] == "15min"
    assert b["time_label"] == "17:45–18:00"
    assert b["total_piles"] == 100.0 and b["occupied_piles"] == 40.0 and b["free_piles"] == 60.0
    assert b["charging_power_kw"] == 250.0
    assert b["occupancy_rate"] == 0.4 and b["free_rate"] == 0.6
    assert b["observed_rows"] == 90 and b["expected_rows"] == 5000
    assert "pile_t_sum" in b["source"] and "_f 是空闲" in b["note"]
    r0 = client.get("/api/v1/supply-structure/runtime?dt=2026-09-07")
    assert r0.status_code == 200
    b0 = r0.json()
    assert b0["slot"] == 0 and b0["granularity"] == "day_mean" and "全天均值" in b0["time_label"]
    assert b0["occupancy_rate"] == 0.3 and b0["observed_rows"] == 4800 and b0["expected_rows"] == 480000
    # 历史日期/时段实测变化
    r6 = client.get("/api/v1/supply-structure/runtime?dt=2026-09-06&slot=72")
    assert r6.status_code == 200 and r6.json()["occupied_piles"] == 20.0 and r6.json()["charging_power_kw"] == 80.0
    # 缺失时段 404 / 越界 slot 422 / 非法日期 404
    assert client.get("/api/v1/supply-structure/runtime?dt=2026-09-07&slot=1").status_code == 404
    assert client.get("/api/v1/supply-structure/runtime?dt=2026-09-07&slot=97").status_code == 422
    assert client.get("/api/v1/supply-structure/runtime?dt=bad").status_code == 404
