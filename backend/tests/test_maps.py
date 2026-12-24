"""空间一张图测试：/map/grid、/map/districts、/grids/{grid_id}、缓存/色域/降级。"""

from __future__ import annotations

import json
import math
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.formatting import fmt_map_district_display
from app.helpers import percentile, slot_time_label
from conftest import MAP_SCALES
from fake_db import DISTRICTS, LATEST
from fakes import FakeHBase, make_app


def rows(conn, sql: str, params=()):
    cursor = conn.execute(sql, tuple(params))
    columns = [d[0] for d in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def one(conn, sql: str, params=()):
    data = rows(conn, sql, params)
    return data[0] if data else None


def t_of(raw, vmax):
    return round(math.sqrt(min(max(float(raw), 0.0), vmax) / vmax), 4)


SNAP_SQL = "SELECT * FROM ads_grid_snapshot WHERE dt = ? ORDER BY grid_id ASC"
SLOT_SQL = """
SELECT g.grid_id AS grid_id, g.charge_load_kw AS charge_load_kw, g.load_rate AS load_rate,
       g.vehicle_count AS vehicle_count, s.lon AS lon, s.lat AS lat
FROM ads_grid_15min g
JOIN ads_grid_snapshot s ON s.dt = g.dt AND s.grid_id = g.grid_id
WHERE g.dt = ? AND g.slot = ?
ORDER BY g.grid_id ASC
"""


def expected_points(conn, *, slot, metric):
    """独立暴力计算 /map/grid 的 points / stats（vmax 取 MAP_SCALES 文件值）。"""
    daily_col = {
        "energy": "energy_kwh", "load_rate": "load_rate", "pile_cnt": "pile_cnt",
        "vehicle_pile_ratio": "vehicle_pile_ratio", "traffic": "avg_daily_traffic",
    }
    slot_col = {"charge_load": "charge_load_kw", "load_rate": "load_rate", "traffic": "vehicle_count"}
    if slot == 0:
        raw_rows = rows(conn, SNAP_SQL, (LATEST,))
        mode = "daily"
        column = daily_col[metric]
        vmax = MAP_SCALES["daily"][metric]
    else:
        raw_rows = rows(conn, SLOT_SQL, (LATEST, slot))
        mode = "slot"
        column = slot_col[metric]
        vmax = MAP_SCALES["slot"][metric]

    points = []
    undefined = 0
    zero = 0
    for row in raw_rows:
        raw = row[column]
        if raw is None:
            undefined += 1
            continue
        if metric == "pile_cnt":
            raw_out = int(round(raw))
        elif metric == "energy":
            raw_out = round(raw, 1)
        elif metric == "charge_load":
            raw_out = round(raw, 2)
        elif metric == "load_rate":
            raw_out = round(raw, 6)
        elif metric == "vehicle_pile_ratio":
            raw_out = round(raw, 2)
        elif metric == "traffic":
            raw_out = round(raw, 1) if mode == "daily" else int(round(raw))
        else:  # pragma: no cover
            raise AssertionError(metric)
        if raw_out == 0:
            zero += 1
        lon = round(row["lon"], 5)
        lat = round(row["lat"], 5)
        points.append([lon, lat, t_of(raw, vmax), raw_out, row["grid_id"]])
    return {
        "points": points,
        "stats": {"universe": len(raw_rows), "colored": len(points), "undefined": undefined, "zero": zero},
        "vmax": vmax,
        "mode": mode,
    }


# ==========================================================================
# /map/grid — daily 各指标
# ==========================================================================
@pytest.mark.parametrize(
    "metric,expected_key,expected_label,expected_unit,expected_format,expected_decimals",
    [
        ("energy", "energy", "日充电量", "kWh", "energy", 0),
        ("load_rate", "load_rate", "平均负载率", "%", "rate", 2),
        ("pile_cnt", "pile_cnt", "桩数", "根", "count", 0),
        ("vehicle_pile_ratio", "vehicle_pile_ratio", "车桩比", "辆/根", "ratio", 1),
        ("traffic", "traffic", "日均车流", "辆/日", "traffic", 0),
    ],
)
def test_map_grid_daily_all_metrics(client, conn, metric, expected_key, expected_label, expected_unit, expected_format, expected_decimals):
    resp = client.get("/api/v1/map/grid", params={"slot": 0, "metric": metric, "dt": LATEST})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == {"dt", "slot", "mode", "time_label", "metric", "points", "stats"}
    assert body["dt"] == LATEST
    assert body["slot"] == 0
    assert body["mode"] == "daily"
    assert body["time_label"] == "全天快照"
    assert body["stats"]["universe"] == 80
    assert body["stats"]["colored"] == len(body["points"])

    exp = expected_points(conn, slot=0, metric=metric)
    assert body["points"] == exp["points"]
    assert body["stats"] == exp["stats"]
    assert len(body["points"]) == body["stats"]["colored"]
    assert body["stats"]["universe"] == body["stats"]["colored"] + body["stats"]["undefined"]

    m = body["metric"]
    assert set(m) == {
        "key", "label", "unit", "format", "vmax", "scale", "decimals",
        "zero_count", "undefined_count", "universe",
    }
    assert m["key"] == expected_key
    assert m["label"] == expected_label
    assert m["unit"] == expected_unit
    assert m["format"] == expected_format
    assert m["decimals"] == expected_decimals
    assert m["scale"] == "sqrt"
    assert m["vmax"] == pytest.approx(exp["vmax"])
    assert m["zero_count"] == exp["stats"]["zero"]
    assert m["undefined_count"] == exp["stats"]["undefined"]
    assert m["universe"] == 80

    # 每个 point 结构 [lon, lat, t, raw, grid_id]；t ∈ [0,1]，raw 为原始量纲
    for point in body["points"]:
        assert len(point) == 5
        assert isinstance(point[0], (int, float)) and isinstance(point[1], (int, float))
        assert 0.0 <= point[2] <= 1.0
        assert isinstance(point[4], str) and "_" in point[4]
    # 点按 grid_id 升序、universe 全覆盖无重复
    ids = [p[4] for p in body["points"]]
    assert ids == sorted(ids)
    assert len(set(ids)) == len(ids)


def test_map_grid_daily_energy_zero_and_clamp(client, conn):
    body = client.get("/api/v1/map/grid?metric=energy").json()
    stats = body["stats"]
    # 无桩网格 energy=0 是有效值：保留在 points 中并着最低色（t=0）
    assert stats["universe"] == 80
    assert stats["colored"] == 80
    assert stats["undefined"] == 0
    assert stats["zero"] == 50
    assert body["metric"]["zero_count"] == 50
    assert body["metric"]["undefined_count"] == 0
    zero_points = [p for p in body["points"] if p[3] == 0]
    assert len(zero_points) == 50
    assert all(p[2] == 0.0 for p in zero_points)
    # 超出 vmax 的值钳至 t=1（原 raw 保留）
    clamped = [p for p in body["points"] if p[3] > 1000.0]
    assert len(clamped) > 0
    assert all(p[2] == 1.0 for p in clamped)
    assert all(p[3] > 1000.0 for p in clamped)


def test_map_grid_daily_load_rate_omits_undefined(client, conn):
    body = client.get("/api/v1/map/grid?metric=load_rate").json()
    stats = body["stats"]
    # 无桩网格 load_rate 无定义 → 不进 points，仅计入 undefined
    assert stats["universe"] == 80
    assert stats["undefined"] == 50
    assert stats["colored"] == 30
    assert len(body["points"]) == 30
    assert stats["zero"] == 0
    assert body["metric"]["undefined_count"] == 50
    # 只包含有桩网格
    pile_ids = {r["grid_id"] for r in rows(conn, "SELECT grid_id FROM ads_grid_snapshot WHERE dt = ? AND pile_cnt > 0", (LATEST,))}
    assert {p[4] for p in body["points"]} == pile_ids


def test_map_grid_daily_ratio_and_traffic(client, conn):
    ratio = client.get("/api/v1/map/grid?metric=vehicle_pile_ratio").json()
    assert ratio["stats"] == {"universe": 80, "colored": 30, "undefined": 50, "zero": 0}
    assert ratio["metric"]["undefined_count"] == 50

    traffic = client.get("/api/v1/map/grid?metric=traffic").json()
    assert traffic["stats"] == {"universe": 80, "colored": 80, "undefined": 0, "zero": 0}
    assert traffic["metric"]["label"] == "日均车流"
    assert traffic["metric"]["unit"] == "辆/日"


# ==========================================================================
# /map/grid — slot 分时
# ==========================================================================
def test_map_grid_slot_default_metric_charge_load(client, conn):
    resp = client.get("/api/v1/map/grid", params={"slot": 6})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["slot"] == 6
    assert body["mode"] == "slot"
    assert body["time_label"] == slot_time_label(6) == "01:15–01:30"
    assert body["dt"] == LATEST
    assert body["metric"]["key"] == "charge_load"
    assert body["metric"]["label"] == "充电负荷"
    assert body["metric"]["unit"] == "kW"
    assert body["metric"]["format"] == "power"
    assert body["metric"]["decimals"] == 1
    assert body["metric"]["vmax"] == pytest.approx(40.0)
    assert body["metric"]["universe"] == 30
    exp = expected_points(conn, slot=6, metric="charge_load")
    assert body["points"] == exp["points"]
    assert body["stats"] == exp["stats"]
    # 分时 universe=5,000 口径在合成数据中为 30 个有桩网格
    assert body["stats"]["universe"] == 30
    assert body["stats"]["colored"] == 30


def test_map_grid_slot_fault_window_undefined(client):
    """slot 69（故障窗口）：偶数区有桩网格 charge_load/load_rate 缺测 → 不进 points。"""
    for metric in ("charge_load", "load_rate"):
        body = client.get("/api/v1/map/grid", params={"slot": 69, "metric": metric}).json()
        stats = body["stats"]
        assert stats["universe"] == 30
        assert stats["undefined"] == 16
        assert stats["colored"] == 14
        assert len(body["points"]) == 14
        assert body["metric"]["undefined_count"] == 16
        assert body["metric"]["universe"] == 30
        assert stats["colored"] + stats["undefined"] == stats["universe"]
        assert body["time_label"] == "17:00–17:15"
        assert body["points"] and all(0.0 <= p[2] <= 1.0 for p in body["points"])


def test_map_grid_slot_traffic_vehicle_count(client, conn):
    body = client.get("/api/v1/map/grid", params={"slot": 69, "metric": "traffic"}).json()
    exp = expected_points(conn, slot=69, metric="traffic")
    assert body["metric"]["label"] == "车流"
    assert body["metric"]["unit"] == "辆"
    assert body["metric"]["format"] == "traffic"
    assert body["points"] == exp["points"]
    # 车流在故障窗口仍有值（车侧缺测与网侧缺测独立）；0 为有效值
    assert body["stats"] == {"universe": 30, "colored": 30, "undefined": 0, "zero": 0}


def test_map_grid_slot_load_rate_uses_instantaneous_values(client, conn):
    body = client.get("/api/v1/map/grid", params={"slot": 1, "metric": "load_rate"}).json()
    exp = expected_points(conn, slot=1, metric="load_rate")
    assert body["metric"]["label"] == "负载率"
    assert body["points"] == exp["points"]
    assert body["metric"]["vmax"] == pytest.approx(0.02)
    # 瞬时负载率量级为 charge_load/capacity，不是日均
    raws = [p[3] for p in body["points"]]
    assert max(raws) > 0.05


# ==========================================================================
# /map/grid — 口径/参数组合校验
# ==========================================================================
def test_map_grid_defaults_and_legacy_metric_combinations(client):
    daily = client.get("/api/v1/map/grid").json()
    assert daily["mode"] == "daily" and daily["slot"] == 0
    assert daily["metric"]["key"] == "energy"
    # 非法组合 → 422
    for query in (
        "slot=0&metric=charge_load",
        "slot=5&metric=energy",
        "slot=5&metric=pile_cnt",
        "slot=0&metric=bogus",
        "slot=5&metric=bogus",
    ):
        resp = client.get("/api/v1/map/grid?" + query)
        assert resp.status_code == 422, query
        assert isinstance(resp.json()["detail"], str)
    # 分时支持历史 dt；测试夹具仅保留最新日，因此缺数据返回 404（不再是“仅最新 dt”的 422）
    resp = client.get("/api/v1/map/grid?slot=5&dt=2026-09-06")
    assert resp.status_code == 404
    assert "ads_grid_15min" in resp.json()["detail"]
    # 日快照非最新 dt：测试夹具仅保留最新日 → 404
    resp = client.get("/api/v1/map/grid?slot=0&dt=2026-09-06")
    assert resp.status_code == 404
    assert "ads_grid_snapshot" in resp.json()["detail"]
    # slot 越界 → 422
    assert client.get("/api/v1/map/grid?slot=97").status_code == 422
    assert client.get("/api/v1/map/grid?slot=-1").status_code == 422
    # 非法 dt → 404（slot 本身合法时）
    assert client.get("/api/v1/map/grid?dt=bad&slot=0").status_code == 404
    assert client.get("/api/v1/map/grid?dt=bad&slot=5").status_code == 404
    # 越界 slot 由 FastAPI Query 校验先行 → 422（与非法 dt 同时出现时）
    assert client.get("/api/v1/map/grid?dt=bad&slot=97").status_code == 422


# ==========================================================================
# 缓存 / 压缩 / 色域回退
# ==========================================================================
def test_map_grid_serialized_cache_and_gzip(client, app):
    url = "/api/v1/map/grid?slot=0&metric=energy"
    before = app.state.cache.stats()
    first = client.get(url)
    after_first = app.state.cache.stats()
    second = client.get(url)
    after_second = app.state.cache.stats()
    assert first.status_code == second.status_code == 200
    assert first.content == second.content
    assert after_first["entries"] > before["entries"]
    assert after_second["hits"] > after_first["hits"]  # 第二次命中缓存（未重建序列化结果）
    assert first.headers.get("content-encoding") == "gzip"
    # 缓存键包含 dt + slot + metric + vmax
    vmax = first.json()["metric"]["vmax"]
    assert app.state.cache.get(("map_grid", LATEST, 0, "energy", round(vmax, 6))) is not None
    # identity 请求拿到未压缩的原始 JSON
    plain = client.get(url, headers={"Accept-Encoding": "identity"})
    assert plain.status_code == 200
    assert "content-encoding" not in plain.headers
    assert plain.json()["stats"]["universe"] == 80
    # 不同 slot / metric 使用不同缓存键
    client.get("/api/v1/map/grid?slot=1&metric=charge_load")
    client.get("/api/v1/map/grid?slot=2&metric=charge_load")
    assert len(app.state.cache) >= 4


def test_map_grid_slot_vmax_fixed_across_frames(client, conn):
    """分时 vmax 固定为全 96 帧有效值 p99：切换 slot 图例刻度不变。"""
    a = client.get("/api/v1/map/grid?slot=1&metric=charge_load").json()["metric"]["vmax"]
    b = client.get("/api/v1/map/grid?slot=69&metric=charge_load").json()["metric"]["vmax"]
    c = client.get("/api/v1/map/grid?slot=96&metric=charge_load").json()["metric"]["vmax"]
    assert a == b == c
    values = [r["charge_load_kw"] for r in rows(conn, "SELECT charge_load_kw FROM ads_grid_15min WHERE dt = ? AND charge_load_kw IS NOT NULL", (LATEST,))]
    assert len(values) == 2688  # 30 网格 × 96 − 16 缺测网格 × 12 故障时段
    # 文件值 40.0 生效（不是 p99 实算值）
    assert a == pytest.approx(40.0)


def test_map_districts_vmax_is_district_p99_not_file(client, conn):
    """区划聚合 t 按 16 区聚合值 p99 映射，与网格级 map_scales 无关。"""
    body = client.get("/api/v1/map/districts?metric=energy").json()
    raw = rows(conn, "SELECT xzq_name, SUM(energy_kwh) AS e FROM ads_grid_snapshot WHERE dt = ? GROUP BY xzq_name", (LATEST,))
    values = sorted(round(r["e"], 2) for r in raw)
    expected_vmax = percentile(values, 99)
    assert body["metric"]["vmax"] == pytest.approx(round(expected_vmax, 6), abs=1e-6)
    assert body["metric"]["vmax"] != pytest.approx(MAP_SCALES["daily"]["energy"])


def _write_scales(tmp_path, payload):
    path = tmp_path / "scales_custom.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return str(path)


def test_map_grid_vmax_fallback_computes_p99_from_db(conn, settings, tmp_path):
    """map_scales.json 缺失 → 从 DB 按同口径计算 p99 并缓存。"""
    p99_file = _write_scales(tmp_path, {"dt": "2026-09-06", "daily": {"energy": 0.0}, "slot": {}})
    app = make_app(replace(settings, map_scales_path=str(tmp_path / "no_such_scales.json")), conn)
    with TestClient(app) as c:
        daily = c.get("/api/v1/map/grid?metric=energy").json()
        snap_values = [r["energy_kwh"] for r in rows(conn, "SELECT energy_kwh FROM ads_grid_snapshot WHERE dt = ?", (LATEST,))]
        expected_daily = percentile(snap_values, 99)
        assert daily["metric"]["vmax"] == pytest.approx(round(expected_daily, 6), abs=1e-6)
        # 预期 p99 位于高值区（合成数据最大值 1806.0，p99 线性插值为 1730.16）
        assert 1500.0 <= daily["metric"]["vmax"] <= 1806.0
        assert daily["metric"]["vmax"] == pytest.approx(1730.16, abs=0.01)

        frame1 = c.get("/api/v1/map/grid?slot=1&metric=charge_load").json()
        frame69 = c.get("/api/v1/map/grid?slot=69&metric=charge_load").json()
        all_loads = [r["charge_load_kw"] for r in rows(conn, "SELECT charge_load_kw FROM ads_grid_15min WHERE dt = ? AND charge_load_kw IS NOT NULL", (LATEST,))]
        expected_slot = percentile(all_loads, 99)
        assert frame1["metric"]["vmax"] == pytest.approx(round(expected_slot, 6), abs=1e-6)
        # 固定于该 dt 该指标全 96 帧 p99：切换时段不变
        assert frame1["metric"]["vmax"] == frame69["metric"]["vmax"]
        # p99 值已写入缓存
        cached = app.state.cache.get(("vmax", LATEST, "slot", "charge_load"))
        assert cached == pytest.approx(expected_slot)
        assert app.state.cache.get(("vmax", LATEST, "daily", "energy")) == pytest.approx(expected_daily)

        # 文件 dt 不匹配 / 值为 0 → 同样回退计算（而不是使用 0 或旧 dt 的值）
        app.state.cache.clear()
        app.state.scales._settings = replace(settings, map_scales_path=p99_file)  # type: ignore[attr-defined]
        fallback = c.get("/api/v1/map/grid?metric=energy").json()
        assert fallback["metric"]["vmax"] == pytest.approx(round(expected_daily, 6), abs=1e-6)

        # 文件 dt 匹配且值 > 0 → 采用文件值
        app.state.cache.clear()
        good_file = _write_scales(tmp_path, {"dt": LATEST, "daily": {"energy": 1234.5}, "slot": {}})
        app.state.scales._settings = replace(settings, map_scales_path=good_file)  # type: ignore[attr-defined]
        from_file = c.get("/api/v1/map/grid?metric=energy").json()
        assert from_file["metric"]["vmax"] == pytest.approx(1234.5)


# ==========================================================================
# /map/districts
# ==========================================================================
def _district_values(conn, *, slot, metric):
    """按契约口径独立计算 16 区聚合值（未定义 → None）。"""
    dims = [r["xzq_name"] for r in rows(conn, "SELECT xzq_name FROM dim_district ORDER BY xzq_name ASC")]
    if slot == 0:
        agg = rows(
            conn,
            """
            SELECT xzq_name, SUM(energy_kwh) AS energy_sum, SUM(capacity_kw) AS cap_sum,
                   SUM(pile_cnt) AS pile_sum, SUM(daily_vehicle_count) AS veh_sum,
                   SUM(avg_daily_traffic) AS traffic_sum,
                   SUM(CASE WHEN load_rate IS NOT NULL THEN 1 ELSE 0 END) AS lr_cnt
            FROM ads_grid_snapshot WHERE dt = ? GROUP BY xzq_name
            """,
            (LATEST,),
        )
    else:
        agg = rows(
            conn,
            """
            SELECT s.xzq_name AS xzq_name, SUM(g.charge_load_kw) AS load_sum,
                   SUM(CASE WHEN g.charge_load_kw IS NOT NULL THEN 1 ELSE 0 END) AS load_cnt,
                   SUM(g.vehicle_count) AS veh_sum,
                   SUM(CASE WHEN g.vehicle_count IS NOT NULL THEN 1 ELSE 0 END) AS veh_cnt,
                   SUM(s.capacity_kw) AS cap_sum
            FROM ads_grid_15min g JOIN ads_grid_snapshot s ON s.dt = g.dt AND s.grid_id = g.grid_id
            WHERE g.dt = ? AND g.slot = ? GROUP BY s.xzq_name
            """,
            (LATEST, slot),
        )
    by_name = {r["xzq_name"]: r for r in agg}

    def value_for(name):
        a = by_name.get(name)
        if not a:
            return None
        if slot == 0:
            if metric == "energy":
                return round(a["energy_sum"], 2)
            if metric == "load_rate":
                cap = a["cap_sum"] or 0.0
                if cap <= 0 or a["lr_cnt"] <= 0:
                    return None
                return round(a["energy_sum"] / (cap * 24.0), 6)
            if metric == "pile_cnt":
                return float(int(a["pile_sum"]))
            if metric == "vehicle_pile_ratio":
                pile = int(a["pile_sum"])
                if pile <= 0:
                    return None
                return round(a["veh_sum"] / pile, 2)
            if metric == "traffic":
                return round(a["traffic_sum"], 1)
        else:
            if metric == "charge_load":
                if a["load_cnt"] <= 0:
                    return None
                return round(a["load_sum"], 2)
            if metric == "load_rate":
                cap = a["cap_sum"] or 0.0
                if cap <= 0 or a["load_cnt"] <= 0:
                    return None
                return round(a["load_sum"] / cap, 6)
            if metric == "traffic":
                if a["veh_cnt"] <= 0:
                    return None
                return float(int(a["veh_sum"]))
        raise AssertionError((slot, metric))

    vals = [(name, value_for(name)) for name in dims]
    return vals


@pytest.mark.parametrize(
    "slot,metric,expected_defined,expected_undefined",
    [
        (0, "energy", 16, 0),
        (0, "load_rate", 15, 1),
        (0, "pile_cnt", 16, 0),
        (0, "vehicle_pile_ratio", 15, 1),
        (0, "traffic", 16, 0),
        (1, "charge_load", 15, 1),
        (1, "load_rate", 15, 1),
        (1, "traffic", 15, 1),
        (69, "charge_load", 7, 9),
        (69, "load_rate", 7, 9),
        (69, "traffic", 15, 1),
    ],
)
def test_map_districts_daily_and_slot(client, conn, slot, metric, expected_defined, expected_undefined):
    resp = client.get("/api/v1/map/districts", params={"slot": slot, "metric": metric})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == {"dt", "slot", "mode", "time_label", "metric", "items", "stats"}
    assert body["dt"] == LATEST
    assert body["slot"] == slot
    assert body["mode"] == ("daily" if slot == 0 else "slot")
    assert body["time_label"] == ("全天快照" if slot == 0 else slot_time_label(slot))
    m = body["metric"]
    assert set(m) == {"key", "label", "unit", "format", "vmax", "scale", "decimals"}
    assert m["key"] == metric
    assert m["scale"] == "sqrt"

    vals = _district_values(conn, slot=slot, metric=metric)
    defined = [v for _, v in vals if v is not None]
    assert len(defined) == expected_defined
    assert len(vals) - len(defined) == expected_undefined
    vmax = percentile(defined, 99)

    items = body["items"]
    assert len(items) == 16
    assert {i["name"] for i in items} == set(DISTRICTS)
    # 已定义按值降序；undefined 在最后
    expected_order = sorted([(n, v) for n, v in vals if v is not None], key=lambda x: (-x[1], x[0])) + sorted(
        [(n, v) for n, v in vals if v is None], key=lambda x: x[0]
    )
    assert [i["name"] for i in items] == [n for n, _ in expected_order]
    for item, (name, value) in zip(items, expected_order):
        assert set(item) == {"name", "value", "t", "display", "is_undefined"}
        assert item["name"] == name
        if value is None:
            assert item["is_undefined"] is True
            assert item["value"] is None
            assert item["t"] is None
            assert item["display"] == "—"
        else:
            assert item["is_undefined"] is False
            assert item["value"] == pytest.approx(value)
            assert item["t"] == pytest.approx(t_of(value, vmax), abs=1e-9)
            assert 0.0 <= item["t"] <= 1.0
            assert item["display"] == fmt_map_district_display(metric, value, mode=("daily" if slot == 0 else "slot"))
    assert m["vmax"] == pytest.approx(round(vmax, 6), abs=1e-6)

    stats = body["stats"]
    assert stats["universe"] == 16
    assert stats["colored"] == expected_defined
    assert stats["undefined"] == expected_undefined
    assert stats["zero"] == sum(1 for v in defined if v == 0)
    assert stats["colored"] + stats["undefined"] == stats["universe"] == len(items)


def test_map_districts_undefined_and_zero_semantics(client):
    # 日快照 energy：崇明区 0 kWh 是有效值（着最低色），不是 undefined
    body = client.get("/api/v1/map/districts?metric=energy").json()
    chongming = next(i for i in body["items"] if i["name"] == "崇明区")
    assert chongming["is_undefined"] is False
    assert chongming["value"] == 0.0
    assert chongming["t"] == 0.0
    assert chongming["display"] == "0"
    assert body["stats"] == {"universe": 16, "colored": 16, "undefined": 0, "zero": 1}

    # 日快照 load_rate：崇明区无桩 → undefined，不参与着色
    body = client.get("/api/v1/map/districts?metric=load_rate").json()
    chongming = next(i for i in body["items"] if i["name"] == "崇明区")
    assert chongming["is_undefined"] is True
    assert chongming["value"] is None and chongming["t"] is None
    assert chongming["display"] == "—"
    assert body["items"][-1]["name"] == "崇明区"
    assert body["stats"] == {"universe": 16, "colored": 15, "undefined": 1, "zero": 0}

    # 分时 slot 69 charge_load：偶数区全缺测 → undefined；奇数区有值
    body = client.get("/api/v1/map/districts?slot=69&metric=charge_load").json()
    assert body["stats"] == {"universe": 16, "colored": 7, "undefined": 9, "zero": 0}
    undefined_names = {i["name"] for i in body["items"] if i["is_undefined"]}
    # 偶数区 + 崇明（无有桩网格）缺测
    assert "黄浦区" in undefined_names and "徐汇区" not in undefined_names
    assert "崇明区" in undefined_names
    assert len(undefined_names) == 9


def test_map_districts_validation_and_cache(client, app):
    for query in ("slot=0&metric=charge_load", "slot=5&metric=energy", "slot=0&metric=bogus"):
        assert client.get("/api/v1/map/districts?" + query).status_code == 422, query
    # 分时支持历史 dt；夹具仅含最新日 → 404（不再限制为 422）
    r = client.get("/api/v1/map/districts?slot=5&dt=2026-09-06")
    assert r.status_code == 404 and "ads_grid_15min" in r.json()["detail"]
    assert client.get("/api/v1/map/districts?slot=0&dt=2026-09-06").status_code == 404
    assert client.get("/api/v1/map/districts?slot=97").status_code == 422
    assert client.get("/api/v1/map/districts?dt=bad").status_code == 404

    url = "/api/v1/map/districts?metric=energy"
    first = client.get(url)
    mid = app.state.cache.stats()
    second = client.get(url)
    after = app.state.cache.stats()
    assert first.json() == second.json()
    assert after["hits"] > mid["hits"]
    assert app.state.cache.get(("map_districts", LATEST, 0, "energy")) is not None


# ==========================================================================
# /grids/{grid_id}
# ==========================================================================
GRID_FIELDS = {
    "grid_id", "xzq_name", "jd_name", "lon", "lat", "pile_cnt", "station_cnt", "capacity_kw",
    "pile_type_cnt", "energy_kwh", "avg_load_kw", "load_rate", "daily_vehicle_count",
    "daily_charging_vehicle_count", "avg_daily_traffic", "vehicle_pile_ratio", "gap_score",
    "demand_score", "supply_score", "idle_score", "gap_rank", "idle_rank", "hbase", "sources",
    "hbase_status", "data_time",
}


def test_grid_detail_with_hbase(client, app, conn):
    resp = client.get("/api/v1/grids/100_200")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == GRID_FIELDS
    exp = one(conn, "SELECT * FROM ads_grid_snapshot WHERE dt = ? AND grid_id = ?", (LATEST, "100_200"))
    assert body["grid_id"] == "100_200"
    assert body["xzq_name"] == "黄浦区"
    assert body["jd_name"] == "黄浦区第一街道"
    assert body["lon"] == pytest.approx(121.4)
    assert body["lat"] == pytest.approx(31.1)
    assert body["pile_cnt"] == exp["pile_cnt"] == 30
    assert body["station_cnt"] == exp["station_cnt"] == 2
    assert body["capacity_kw"] == pytest.approx(exp["capacity_kw"]) == 3000.0
    assert body["pile_type_cnt"] == exp["pile_type_cnt"] == 3
    assert body["energy_kwh"] == pytest.approx(round(exp["energy_kwh"], 2))
    assert body["avg_load_kw"] == pytest.approx(round(exp["avg_load_kw"], 2))
    assert body["load_rate"] == pytest.approx(round(exp["load_rate"], 6), abs=1e-9)
    assert body["daily_vehicle_count"] == exp["daily_vehicle_count"]
    assert body["daily_charging_vehicle_count"] == exp["daily_charging_vehicle_count"]
    assert body["avg_daily_traffic"] == pytest.approx(round(exp["avg_daily_traffic"], 2))
    assert body["vehicle_pile_ratio"] == pytest.approx(round(exp["vehicle_pile_ratio"], 2))
    assert body["gap_score"] == pytest.approx(round(exp["gap_score"], 4))
    assert body["demand_score"] == pytest.approx(round(exp["demand_score"], 4))
    assert body["supply_score"] == pytest.approx(round(exp["supply_score"], 4))
    assert body["idle_score"] == pytest.approx(round(exp["idle_score"], 4))
    assert body["gap_rank"] == exp["gap_rank"]
    assert body["idle_rank"] == exp["idle_rank"]

    # HBase 真实点查结果（假客户端返回的固定行）
    hb = body["hbase"]
    assert hb == {
        "row_key": "100_200", "veh": 12345.0, "chg": 678.0, "charge_load_sum": 9000.0,
        "station_load_sum": 12000.0, "pile_cnt": 30.0, "xzq_name": "黄浦区",
        "jd_name": "黄浦区第一街道", "lon": 121.4, "lat": 31.1,
    }
    assert body["hbase_status"] == "ok"
    assert body["sources"] == ["cpw_app.ads_grid_snapshot", "cpw:grid_latest"]
    assert body["data_time"] == "2026-09-07 23:45:00"
    assert ("grid", "100_200") in app.state.hbase.calls


def test_grid_detail_no_pile_grid_nulls(client, conn):
    resp = client.get("/api/v1/grids/100_202")
    assert resp.status_code == 200
    body = resp.json()
    exp = one(conn, "SELECT * FROM ads_grid_snapshot WHERE dt = ? AND grid_id = ?", (LATEST, "100_202"))
    assert body["pile_cnt"] == 0
    assert body["capacity_kw"] == 0.0
    assert body["load_rate"] is None
    assert body["vehicle_pile_ratio"] is None
    assert body["idle_score"] is None
    assert body["idle_rank"] is None
    # 无桩网格仍有 gap_score / gap_rank / 需求分 / 供给分
    assert body["gap_score"] is not None and body["gap_score"] == pytest.approx(round(exp["gap_score"], 4))
    assert body["gap_rank"] is not None
    assert body["demand_score"] is not None
    assert body["supply_score"] is not None
    assert body["hbase_status"] == "ok"


def test_grid_detail_hbase_not_found_and_unavailable(conn, settings):
    # 主体存在、HBase 无行 → 200，hbase=null，hbase_status="not_found"
    app = make_app(settings, conn, hbase=FakeHBase(grid_mode="not_found"))
    with TestClient(app) as c:
        body = c.get("/api/v1/grids/100_200").json()
    assert body["grid_id"] == "100_200"
    assert body["hbase"] is None
    assert body["hbase_status"] == "not_found"
    assert body["pile_cnt"] == 30
    assert body["gap_score"] is not None

    # 主体存在、HBase 不可用 → 200，hbase=null，hbase_status="unavailable"，主体字段仍完整
    app = make_app(settings, conn, hbase=FakeHBase(grid_mode="unavailable"))
    with TestClient(app) as c:
        resp = c.get("/api/v1/grids/100_200")
    assert resp.status_code == 200
    body = resp.json()
    assert body["hbase"] is None
    assert body["hbase_status"] == "unavailable"
    assert body["pile_cnt"] == 30
    assert body["energy_kwh"] > 0
    assert body["gap_rank"] is not None


def test_grid_detail_unknown_grid(conn, settings):
    # 未知网格 + HBase 无行 → 404
    app = make_app(settings, conn, hbase=FakeHBase(grid_mode="not_found"))
    with TestClient(app) as c:
        resp = c.get("/api/v1/grids/999_999")
        assert resp.status_code == 404
        assert "999_999" in resp.json()["detail"]
    # 未知网格 + HBase 不可用 → 404（无法证明存在）
    app = make_app(settings, conn, hbase=FakeHBase(grid_mode="unavailable"))
    with TestClient(app) as c:
        assert c.get("/api/v1/grids/999_999").status_code == 404


def test_grid_detail_hbase_only_fallback(conn, settings):
    """MySQL 快照无主体但 HBase 有点查行 → 200，从 HBase 还原可得字段；评分不臆造。"""
    hbase = FakeHBase(
        grid_data={
            "999_999": {
                "row_key": "999_999", "veh": 35000.0, "chg": 1200.0, "charge_load_sum": 9000.0,
                "station_load_sum": 12000.0, "pile_cnt": 30.0, "xzq_name": "测试区",
                "jd_name": "测试街道", "lon": 121.5, "lat": 31.2,
            }
        }
    )
    app = make_app(settings, conn, hbase=hbase)
    with TestClient(app) as c:
        resp = c.get("/api/v1/grids/999_999")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == GRID_FIELDS
    assert body["grid_id"] == "999_999"
    assert body["xzq_name"] == "测试区"
    assert body["jd_name"] == "测试街道"
    assert body["lon"] == pytest.approx(121.5)
    assert body["lat"] == pytest.approx(31.2)
    assert body["hbase_status"] == "ok"
    assert body["hbase"]["row_key"] == "999_999"
    assert body["pile_cnt"] == 30
    # charge_load_sum 为 96 时段 kW 之和 → energy = sum × 0.25
    assert body["energy_kwh"] == pytest.approx(9000.0 * 0.25)
    assert body["avg_load_kw"] == pytest.approx(9000.0 * 0.25 / 24.0)
    assert body["daily_vehicle_count"] == 35000
    assert body["daily_charging_vehicle_count"] == 1200
    assert body["avg_daily_traffic"] == pytest.approx(35000.0)
    assert body["vehicle_pile_ratio"] == pytest.approx(35000.0 / 30.0, abs=0.01)
    # 不臆造评分
    assert body["gap_score"] is None and body["demand_score"] is None and body["supply_score"] is None
    assert body["gap_rank"] is None and body["idle_rank"] is None
    assert body["sources"] == ["cpw:grid_latest"]
    assert body["data_time"] == "2026-09-07 23:45:00"
