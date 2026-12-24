"""KPI / 趋势 / 日内曲线 / 街道 Top 与详情的端到端测试（TestClient + SQLite 假库）。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.formatting import fmt_energy, fmt_rate, fmt_vehicle
from app.helpers import slot_time
from fake_db import DATES, FAULT_END, FAULT_START, LATEST, SLOTS, street_ids
from fakes import FakeHBase, make_app

KPI_EXPECTED_KEYS = [
    "land_grids", "pile_grids", "stations", "piles", "capacity", "daily_energy", "avg_load_rate", "streets",
]


def rows(conn, sql: str, params=()):
    cursor = conn.execute(sql, tuple(params))
    columns = [d[0] for d in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def one(conn, sql: str, params=()):
    data = rows(conn, sql, params)
    return data[0] if data else None


# ==========================================================================
# /kpis
# ==========================================================================
def test_kpis_values_from_ads_kpi(client, conn):
    resp = client.get("/api/v1/kpis")
    assert resp.status_code == 200
    body = resp.json()
    assert body["dt"] == "2026-09-07"
    items = body["items"]
    assert [item["key"] for item in items] == KPI_EXPECTED_KEYS
    assert [item["label"] for item in items] == [
        "陆域网格", "有桩网格", "充电站", "充电桩", "装机容量", "日充电量", "日均负载率", "街道/镇",
    ]
    assert [item["unit"] for item in items] == ["格", "格", "座", "根", "kW", "kWh", "%", "个"]
    by_key = {item["key"]: item for item in items}

    kpi = one(conn, "SELECT * FROM ads_kpi WHERE dt = ?", (LATEST,))
    v2g = one(conn, "SELECT COUNT(*) AS c FROM dim_station_info WHERE v2g_capable = 1")["c"]
    assert v2g == 10

    assert by_key["land_grids"]["value"] == kpi["land_grids"] == 80
    assert by_key["pile_grids"]["value"] == kpi["pile_grids"] == 30
    assert by_key["stations"]["value"] == kpi["stations"] == 45
    assert by_key["piles"]["value"] == kpi["piles_total"] == 600
    assert by_key["capacity"]["value"] == pytest.approx(kpi["capacity_total_kw"]) == 60000.0
    assert by_key["daily_energy"]["value"] == pytest.approx(kpi["daily_energy_kwh"]) == 40200.0
    assert by_key["avg_load_rate"]["value"] == pytest.approx(kpi["avg_load_rate"])
    assert by_key["avg_load_rate"]["value"] == pytest.approx(40200.0 / (60000.0 * 24.0))
    assert by_key["streets"]["value"] == kpi["streets"] == 32

    # display（服务端格式化）
    assert by_key["land_grids"]["display"] == "80"
    assert by_key["pile_grids"]["display"] == "30"
    assert by_key["stations"]["display"] == "45"
    assert by_key["piles"]["display"] == "600"
    assert by_key["capacity"]["display"] == "6.0 万"
    assert by_key["daily_energy"]["display"] == "4.0 万"
    assert by_key["avg_load_rate"]["display"] == "2.79%"
    assert by_key["streets"]["display"] == "32"

    # 副行必须声明口径（全量 vs 正常）；avg_load_rate 不得虚构峰值
    assert by_key["land_grids"]["sub"] == "16 区 · 32 街道"
    assert by_key["pile_grids"]["sub"] == "占陆域网格 37.50%"
    assert by_key["stations"]["sub"] == "V2G 站 10 座"
    assert by_key["piles"]["sub"] == "正常 580 根 · 96.67%"
    assert by_key["capacity"]["sub"] == "正常 0.6 万 kW"
    assert by_key["daily_energy"]["sub"] == "2026-09-07 · 96 时段积分"
    assert by_key["avg_load_rate"]["sub"] == "全量装机口径 · 日充电量/(装机×24h)"
    assert by_key["streets"]["sub"] == "16 个行政区"
    for item in items:
        assert "3.46" not in item["sub"]
        if item["key"] == "avg_load_rate":
            assert "峰值" not in item["sub"]

    # tone：仅 avg_load_rate 为 warn
    for item in items:
        assert item["tone"] == ("warn" if item["key"] == "avg_load_rate" else "default")

    # definition 来自后端注册表（formula/source/note）
    for item in items:
        definition = item["definition"]
        assert set(definition) == {"formula", "source", "note"}
        assert all(isinstance(value, str) and value.strip() for value in definition.values())
        assert "cpw_" in definition["source"] or "cpw:" in definition["source"]
    assert "全量" in by_key["piles"]["definition"]["note"]
    assert "正常" in by_key["capacity"]["definition"]["note"]
    assert "0.25" in by_key["daily_energy"]["definition"]["formula"]


def test_kpis_other_dt(client, conn):
    resp = client.get("/api/v1/kpis?dt=2026-09-06")
    assert resp.status_code == 200
    body = resp.json()
    assert body["dt"] == "2026-09-06"
    kpi = one(conn, "SELECT * FROM ads_kpi WHERE dt = ?", ("2026-09-06",))
    by_key = {item["key"]: item for item in body["items"]}
    assert by_key["daily_energy"]["value"] == pytest.approx(kpi["daily_energy_kwh"])
    assert by_key["avg_load_rate"]["display"] == fmt_rate(kpi["avg_load_rate"])
    assert by_key["daily_energy"]["sub"] == "2026-09-06 · 96 时段积分"


def test_kpis_missing_row_404(client, conn):
    conn.execute("DELETE FROM ads_kpi WHERE dt = ?", ("2026-09-06",))
    resp = client.get("/api/v1/kpis?dt=2026-09-06")
    assert resp.status_code == 404
    assert isinstance(resp.json()["detail"], str)


# ==========================================================================
# /trends/daily
# ==========================================================================
def test_trends_daily(client, conn):
    resp = client.get("/api/v1/trends/daily")
    assert resp.status_code == 200
    body = resp.json()
    assert body["dt"] == "2026-09-07"
    items = body["items"]
    assert [item["dt"] for item in items] == DATES
    assert len(items) == 7
    expected = rows(conn, "SELECT * FROM ads_daily_trend ORDER BY dt ASC")
    for item, exp in zip(items, expected):
        assert set(item) == {
            "dt", "weekday", "is_weekend", "is_fault_day", "energy_kwh", "peak_load_kw", "avg_load_kw",
            "load_rate", "vehicle_count", "charging_vehicle_count", "missing_rate",
        }
        assert item["weekday"] == exp["weekday"]
        assert item["is_weekend"] == bool(exp["is_weekend"])
        assert item["is_fault_day"] == bool(exp["is_fault_day"])
        assert item["energy_kwh"] == pytest.approx(exp["energy_kwh"])
        assert item["peak_load_kw"] == pytest.approx(exp["peak_load_kw"])
        assert item["avg_load_kw"] == pytest.approx(exp["avg_load_kw"])
        assert item["load_rate"] == pytest.approx(exp["load_rate"])
        assert item["vehicle_count"] == exp["vehicle_count"]
        assert item["charging_vehicle_count"] == exp["charging_vehicle_count"]
        assert item["missing_rate"] == pytest.approx(exp["missing_rate"])

    by_dt = {item["dt"]: item for item in items}
    assert by_dt["2026-09-01"]["weekday"] == "周二"
    assert by_dt["2026-09-01"]["is_weekend"] is False
    assert by_dt["2026-09-05"]["is_weekend"] is True
    assert by_dt["2026-09-06"]["is_weekend"] is True
    assert by_dt["2026-09-07"]["is_weekend"] is False
    assert by_dt["2026-09-07"]["is_fault_day"] is True
    assert by_dt["2026-09-06"]["is_fault_day"] is False
    assert by_dt["2026-09-07"]["weekday"] == "周一"
    # 故障日电量应低于前几个工作日（合成数据：09-07 为 40200，09-04 为 37989）
    assert by_dt["2026-09-07"]["energy_kwh"] == pytest.approx(40200.0)


def test_trends_daily_empty_404(client, conn):
    conn.execute("DELETE FROM ads_daily_trend")
    resp = client.get("/api/v1/trends/daily")
    assert resp.status_code == 404
    assert "ads_daily_trend" in resp.json()["detail"]


# ==========================================================================
# /trends/intraday — city
# ==========================================================================
def _expected_city_slots(conn, dt):
    raw = rows(conn, "SELECT * FROM ads_city_15min WHERE dt = ? ORDER BY slot ASC", (dt,))
    return raw


def test_intraday_city_default(client, conn):
    resp = client.get("/api/v1/trends/intraday")
    assert resp.status_code == 200
    body = resp.json()
    assert body["scope"] == {"type": "city", "id": None, "label": "全市"}
    assert body["dt"] == LATEST
    assert body["fault_window"] == {"start_slot": 69, "end_slot": 80, "start_time": "17:00", "end_time": "19:45"}
    slots = body["slots"]
    assert len(slots) == SLOTS
    assert [s["slot"] for s in slots] == list(range(1, 97))

    raw = _expected_city_slots(conn, LATEST)
    assert len(raw) == 96
    for slot_item, raw_row in zip(slots, raw):
        assert set(slot_item) == {
            "slot", "time", "time_end", "charge_load_kw", "vehicle_count", "charging_vehicle_count",
            "station_load_kw", "pv_gen_kw", "is_fault_window",
        }
        assert slot_item["slot"] == raw_row["slot"]
        start, end = slot_time(raw_row["slot"])
        assert slot_item["time"] == start
        assert slot_item["time_end"] == end
        assert slot_item["charge_load_kw"] == pytest.approx(round(raw_row["charge_load_kw"], 2))
        assert slot_item["vehicle_count"] == raw_row["vehicle_count"]
        assert slot_item["charging_vehicle_count"] == raw_row["charging_vehicle_count"]
        assert slot_item["station_load_kw"] == pytest.approx(round(raw_row["station_load_kw"], 2))
        assert slot_item["pv_gen_kw"] == pytest.approx(0.0)
        expected_fault = FAULT_START <= raw_row["slot"] <= FAULT_END
        assert slot_item["is_fault_window"] is expected_fault
    assert slots[0]["time"] == "00:00" and slots[0]["time_end"] == "00:15"
    assert slots[68]["time"] == "17:00" and slots[68]["is_fault_window"] is True
    assert slots[79]["time"] == "19:45" and slots[79]["is_fault_window"] is True
    assert slots[80]["time"] == "20:00" and slots[80]["is_fault_window"] is False
    assert slots[95]["time"] == "23:45" and slots[95]["time_end"] == "24:00"

    loads = [r["charge_load_kw"] for r in raw]
    summary = body["summary"]
    assert summary["energy_kwh"] == pytest.approx(round(sum(loads) * 0.25, 2))
    peak = max(loads)
    assert summary["peak_load_kw"] == pytest.approx(round(peak, 2))
    assert summary["peak_slot"] == loads.index(peak) + 1
    assert summary["vehicle_count"] == sum(r["vehicle_count"] for r in raw)
    assert summary["charging_vehicle_count"] == sum(r["charging_vehicle_count"] for r in raw)
    assert body["source"] == "mysql"


def test_intraday_city_other_dt_has_no_fault_flag(client, conn):
    resp = client.get("/api/v1/trends/intraday?scope=city&dt=2026-09-06")
    assert resp.status_code == 200
    body = resp.json()
    assert body["dt"] == "2026-09-06"
    assert len(body["slots"]) == 96
    assert body["fault_window"] is None
    assert all(s["is_fault_window"] is False for s in body["slots"])
    raw = _expected_city_slots(conn, "2026-09-06")
    assert body["summary"]["energy_kwh"] == pytest.approx(round(sum(r["charge_load_kw"] for r in raw) * 0.25, 2))


def test_intraday_city_ignores_id(client):
    resp = client.get("/api/v1/trends/intraday?scope=city&id=whatever")
    assert resp.status_code == 200
    assert resp.json()["scope"] == {"type": "city", "id": None, "label": "全市"}


# ==========================================================================
# /trends/intraday — district
# ==========================================================================
def test_intraday_district(client, conn):
    resp = client.get("/api/v1/trends/intraday", params={"scope": "district", "id": "黄浦区"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["scope"] == {"type": "district", "id": "黄浦区", "label": "黄浦区"}
    assert len(body["slots"]) == 96
    raw = rows(conn, "SELECT * FROM ads_district_15min WHERE dt = ? AND xzq_name = ? ORDER BY slot ASC", (LATEST, "黄浦区"))
    assert len(raw) == 96
    for slot_item, raw_row in zip(body["slots"], raw):
        assert slot_item["charge_load_kw"] == pytest.approx(round(raw_row["charge_load_kw"], 2))
        assert slot_item["vehicle_count"] == raw_row["vehicle_count"]
        assert slot_item["is_fault_window"] is (FAULT_START <= raw_row["slot"] <= FAULT_END)
    loads = [r["charge_load_kw"] for r in raw]
    assert body["summary"]["energy_kwh"] == pytest.approx(round(sum(loads) * 0.25, 2))
    assert body["summary"]["vehicle_count"] == sum(r["vehicle_count"] for r in raw)


def test_intraday_district_without_piles_district(client, conn):
    """崇明区全部网格无桩：load 全 0（有效值），仍有 96 项。"""
    resp = client.get("/api/v1/trends/intraday", params={"scope": "district", "id": "崇明区"})
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["slots"]) == 96
    assert all(s["charge_load_kw"] == 0.0 for s in body["slots"])
    # 车流仍存在
    assert sum(s["vehicle_count"] for s in body["slots"]) > 0
    assert body["summary"]["energy_kwh"] == 0.0
    assert body["summary"]["peak_load_kw"] == 0.0


def test_intraday_district_missing_unknown(client):
    resp = client.get("/api/v1/trends/intraday?scope=district")
    assert resp.status_code == 422
    assert isinstance(resp.json()["detail"], str)
    resp = client.get("/api/v1/trends/intraday?scope=district&id=")
    assert resp.status_code == 422
    resp = client.get("/api/v1/trends/intraday", params={"scope": "district", "id": "不存在区"})
    assert resp.status_code == 404
    assert "不存在区" in resp.json()["detail"]


# ==========================================================================
# /trends/intraday — street（HBase 优先 / MySQL 回落）
# ==========================================================================
def test_intraday_street_uses_hbase(client, app, conn):
    resp = client.get("/api/v1/trends/intraday", params={"scope": "street", "id": "S001"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["scope"] == {"type": "street", "id": "S001", "label": "黄浦区第一街道"}
    assert body["source"] == "hbase"
    assert len(body["slots"]) == 96
    # 假 HBase 的固定序列：load=50+0.5*slot, veh=1000+10*slot, chg=100+slot, station=80+slot
    assert body["slots"][0]["charge_load_kw"] == pytest.approx(50.5)
    assert body["slots"][0]["vehicle_count"] == 1010
    assert body["slots"][0]["charging_vehicle_count"] == 101
    assert body["slots"][0]["station_load_kw"] == pytest.approx(81.0)
    loads = [50.0 + 0.5 * s for s in range(1, 97)]
    assert body["summary"]["energy_kwh"] == pytest.approx(round(sum(loads) * 0.25, 2))
    assert body["summary"]["peak_load_kw"] == pytest.approx(98.0)
    assert body["summary"]["peak_slot"] == 96
    assert body["summary"]["vehicle_count"] == sum(1000 + 10 * s for s in range(1, 97))
    assert body["summary"]["charging_vehicle_count"] == sum(100 + s for s in range(1, 97))
    # 故障窗口标记与来源无关，按 dt/slot 计算
    assert [s["slot"] for s in body["slots"] if s["is_fault_window"]] == list(range(FAULT_START, FAULT_END + 1))
    # 确实调用了 HBase
    assert ("street", "S001", LATEST) in app.state.hbase.calls


@pytest.mark.parametrize("mode", ["unavailable", "empty", "partial"])
def test_intraday_street_fallback_to_mysql(conn, settings, mode):
    hbase = FakeHBase(street_mode=mode)
    app = make_app(settings, conn, hbase=hbase)
    with TestClient(app) as c:
        resp = c.get("/api/v1/trends/intraday", params={"scope": "street", "id": "S001"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["source"] == "mysql-fallback"
        assert body["scope"] == {"type": "street", "id": "S001", "label": "黄浦区第一街道"}
        assert len(body["slots"]) == 96
        raw = rows(conn, "SELECT * FROM ads_street_15min WHERE dt = ? AND street_code = ? ORDER BY slot ASC", (LATEST, "S001"))
        loads = [r["charge_load_kw"] for r in raw]
        assert body["summary"]["energy_kwh"] == pytest.approx(round(sum(loads) * 0.25, 2))
        assert body["slots"][0]["charge_load_kw"] == pytest.approx(round(raw[0]["charge_load_kw"], 2))
        assert body["slots"][0]["vehicle_count"] == raw[0]["vehicle_count"]
        assert body["summary"]["vehicle_count"] == sum(r["vehicle_count"] for r in raw)


def test_intraday_street_prefer_hbase_false_forces_mysql(conn, settings):
    from dataclasses import replace

    hbase = FakeHBase()
    app = make_app(replace(settings, street_prefer_hbase=False), conn, hbase=hbase)
    with TestClient(app) as c:
        body = c.get("/api/v1/trends/intraday?scope=street&id=S001").json()
    assert body["source"] == "mysql-fallback"
    assert hbase.calls == []


def test_intraday_street_unknown_code_404(client):
    resp = client.get("/api/v1/trends/intraday", params={"scope": "street", "id": "S999"})
    assert resp.status_code == 404
    assert "S999" in resp.json()["detail"]
    resp = client.get("/api/v1/trends/intraday?scope=street")
    assert resp.status_code == 422


# ==========================================================================
# /streets/{code}/intraday
# ==========================================================================
def test_street_intraday_endpoint_matches_scope_street(client):
    direct = client.get("/api/v1/streets/S001/intraday")
    scoped = client.get("/api/v1/trends/intraday?scope=street&id=S001")
    assert direct.status_code == 200
    assert scoped.status_code == 200
    assert direct.json() == scoped.json()
    body = direct.json()
    assert body["scope"]["type"] == "street"
    assert body["source"] == "hbase"
    for key in ("slots", "summary", "fault_window"):
        assert key in body


def test_street_intraday_unknown_404(client):
    assert client.get("/api/v1/streets/S999/intraday").status_code == 404
    assert client.get("/api/v1/streets/S999/intraday?dt=bad").status_code == 404


# ==========================================================================
# /streets/top
# ==========================================================================
def _expected_streets(conn, dt=LATEST, field="energy_kwh", xzq=None):
    where = "dt = ?"
    params = [dt]
    if xzq:
        where += " AND xzq_name = ?"
        params.append(xzq)
    data = rows(conn, f"SELECT * FROM ads_street_daily WHERE {where}", params)
    data.sort(key=lambda r: (r[field] is None, -(r[field] or 0.0), r["street_code"]))
    return data


def test_streets_top_default_energy(client, conn):
    resp = client.get("/api/v1/streets/top")
    assert resp.status_code == 200
    body = resp.json()
    assert body["dt"] == LATEST
    assert body["metric"] == {"key": "energy", "label": "日充电量", "unit": "kWh"}
    assert body["scope"] == {"xzq": None, "label": "全市"}
    assert body["total"] == 32
    assert len(body["items"]) == 10
    expected = _expected_streets(conn, LATEST, "energy_kwh")[:10]
    for idx, (item, exp) in enumerate(zip(body["items"], expected), start=1):
        assert item["rank"] == idx
        assert item["street_code"] == exp["street_code"]
        assert item["street"] == exp["street"]
        assert item["xzq_name"] == exp["xzq_name"]
        assert item["value"] == pytest.approx(round(exp["energy_kwh"], 2))
        assert item["display"] == fmt_energy(exp["energy_kwh"])
        assert item["pile_cnt"] == exp["pile_cnt"]
        assert item["energy_kwh"] == pytest.approx(round(exp["energy_kwh"], 2))
        assert item["load_peak_kw"] == pytest.approx(round(exp["load_peak_kw"], 2))
        assert item["vehicle_count"] == exp["vehicle_count"]
        if exp["load_rate"] is None:
            assert item["load_rate"] is None
        else:
            assert item["load_rate"] == pytest.approx(round(exp["load_rate"], 6), abs=1e-9)
    # 降序（含 0 值街道）
    values = [item["value"] for item in body["items"]]
    assert values == sorted(values, reverse=True)
    # 第一名街道 A 位于青浦区（i=13，奇数区能量最高）
    assert body["items"][0]["street_code"] == street_ids(13)[0]
    assert body["items"][0]["xzq_name"] == "青浦区"


def test_streets_top_all_metrics(client, conn):
    cases = [
        ("peak_load", "load_peak_kw"),
        ("pile_cnt", "pile_cnt"),
        ("vehicle_count", "vehicle_count"),
    ]
    for metric, field in cases:
        resp = client.get("/api/v1/streets/top", params={"metric": metric, "limit": 50})
        assert resp.status_code == 200, metric
        body = resp.json()
        assert body["metric"]["key"] == metric
        assert body["total"] == 32
        assert len(body["items"]) == 32
        expected = _expected_streets(conn, LATEST, field)
        for item, exp in zip(body["items"], expected):
            assert item["street_code"] == exp["street_code"], metric
            assert item["value"] == pytest.approx(round(float(exp[field]), 2)), metric
        values = [item["value"] for item in body["items"]]
        assert values == sorted(values, reverse=True), metric
        # 同分时 street_code 升序
        for a, b in zip(body["items"], body["items"][1:]):
            if a["value"] == b["value"]:
                assert a["street_code"] < b["street_code"], metric

    # pile_cnt 同分（40 根）→ 按 street_code 升序
    body = client.get("/api/v1/streets/top?metric=pile_cnt&limit=5").json()
    assert [item["street_code"] for item in body["items"]] == ["S001", "S003", "S005", "S007", "S009"]
    assert body["items"][0]["display"] == "40 根"
    # vehicle_count 第一名：崇明区第一街道（S031）
    body = client.get("/api/v1/streets/top?metric=vehicle_count&limit=1").json()
    assert body["items"][0]["street_code"] == street_ids(15)[0]
    assert body["items"][0]["xzq_name"] == "崇明区"
    assert body["items"][0]["display"] == fmt_vehicle(body["items"][0]["value"])
    # peak_load 第一名：奉贤区第一街道，display 为 kW 档
    body = client.get("/api/v1/streets/top?metric=peak_load&limit=1").json()
    assert body["items"][0]["street_code"] == street_ids(14)[0]
    assert body["items"][0]["display"] == "101 kW"


def test_streets_top_xzq_filter(client, conn):
    resp = client.get("/api/v1/streets/top", params={"xzq": "浦东新区", "metric": "energy"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["scope"] == {"xzq": "浦东新区", "label": "浦东新区"}
    assert body["total"] == 2
    assert len(body["items"]) == 2
    assert all(item["xzq_name"] == "浦东新区" for item in body["items"])
    expected = _expected_streets(conn, LATEST, "energy_kwh", xzq="浦东新区")
    assert [i["street_code"] for i in body["items"]] == [e["street_code"] for e in expected]
    # 指定区 + limit
    body = client.get("/api/v1/streets/top", params={"xzq": "黄浦区", "limit": 1}).json()
    assert body["total"] == 2 and len(body["items"]) == 1


def test_streets_top_unknown_xzq_returns_200_empty(client):
    """契约备注：不存在的区返回空列表更合适（200 items=[]）。"""
    resp = client.get("/api/v1/streets/top", params={"xzq": "不存在区"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["items"] == []
    assert body["total"] == 0
    assert body["scope"] == {"xzq": "不存在区", "label": "不存在区"}


def test_streets_top_other_dt_and_validation(client):
    resp = client.get("/api/v1/streets/top?dt=2026-09-06&limit=50")
    assert resp.status_code == 200
    assert len(resp.json()["items"]) == 32
    assert client.get("/api/v1/streets/top?metric=bogus").status_code == 422
    assert client.get("/api/v1/streets/top?limit=51").status_code == 422
    assert client.get("/api/v1/streets/top?limit=0").status_code == 422


# ==========================================================================
# /streets/{code}
# ==========================================================================
def test_street_detail(client, conn):
    resp = client.get("/api/v1/streets/S001")
    assert resp.status_code == 200
    body = resp.json()
    exp = one(conn, "SELECT * FROM ads_street_daily WHERE dt = ? AND street_code = ?", (LATEST, "S001"))
    assert set(body) == {
        "street_code", "street", "xzq_name", "grid_cnt", "pile_cnt", "capacity_kw", "energy_kwh",
        "load_peak_kw", "load_rate", "vehicle_count", "dt",
    }
    assert body["street_code"] == "S001"
    assert body["street"] == "黄浦区第一街道"
    assert body["xzq_name"] == "黄浦区"
    assert body["dt"] == LATEST
    assert body["grid_cnt"] == exp["grid_cnt"] == 3
    assert body["pile_cnt"] == exp["pile_cnt"] == 40
    assert body["capacity_kw"] == pytest.approx(exp["capacity_kw"]) == 4000.0
    assert body["energy_kwh"] == pytest.approx(round(exp["energy_kwh"], 2))
    assert body["load_peak_kw"] == pytest.approx(round(exp["load_peak_kw"], 2))
    assert body["load_rate"] == pytest.approx(round(exp["load_rate"], 6), abs=1e-9)
    assert body["vehicle_count"] == exp["vehicle_count"]


def test_street_detail_no_pile_street(client):
    resp = client.get("/api/v1/streets/S002")
    assert resp.status_code == 200
    body = resp.json()
    assert body["street"] == "黄浦区第二街道"
    assert body["pile_cnt"] == 0
    assert body["capacity_kw"] == 0.0
    assert body["load_rate"] is None
    assert body["energy_kwh"] == 0.0
    assert body["grid_cnt"] == 2


def test_street_detail_unknown_and_dt(client):
    assert client.get("/api/v1/streets/S999").status_code == 404
    assert client.get("/api/v1/streets/S001?dt=2026-09-06").status_code == 200
    assert client.get("/api/v1/streets/S001?dt=2026-09-06").json()["dt"] == "2026-09-06"
    assert client.get("/api/v1/streets/S001?dt=bad").status_code == 404
    # 09-01 也存在（7 天都种了街道日表）
    assert client.get("/api/v1/streets/S001?dt=2026-09-01").status_code == 200
