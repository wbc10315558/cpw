"""系统级测试：/health、/meta、/docs、错误体、同源静态 SPA。"""

from __future__ import annotations

import re
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.errors import DBUnavailableError
from app.main import create_app
from conftest import RUN_META
from fakes import FakeProbe, make_app

ISO_TZ = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+08:00$")

# 契约端点全集（含 19 条）
CONTRACT_PATHS = {
    "/api/v1/health",
    "/api/v1/meta",
    "/api/v1/kpis",
    "/api/v1/trends/daily",
    "/api/v1/trends/intraday",
    "/api/v1/streets/{code}/intraday",
    "/api/v1/districts/ranking",
    "/api/v1/districts/{name}",
    "/api/v1/pile-types",
    "/api/v1/supply-structure",
    "/api/v1/supply-structure/runtime",
    "/api/v1/map/grid",
    "/api/v1/map/districts",
    "/api/v1/grids/{grid_id}",
    "/api/v1/streets/top",
    "/api/v1/supply-demand",
    "/api/v1/supply-demand/formula",
    "/api/v1/quality",
    "/api/v1/forecast",
    "/api/v1/streets/{code}",
}


# --------------------------------------------------------------------------
# /health
# --------------------------------------------------------------------------
def test_health_ok_contract_shape(client):
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == {"status", "service", "version", "server_time", "data", "sources"}
    assert body["status"] == "ok"
    assert body["service"] == "cpw-dashboard-api"
    assert body["version"] == "1.0.0"
    assert ISO_TZ.match(body["server_time"]), body["server_time"]
    # data 读取 run_meta.json
    assert body["data"] == {
        "dt": "2026-09-07",
        "range_start": "2026-09-01",
        "range_end": "2026-09-07",
        "data_time": "2026-09-07 23:45:00",
        "updated_at": "2026-12-24T15:55:00+08:00",
    }
    assert set(body["sources"]) == {"hive", "hbase", "mysql"}
    assert body["sources"]["mysql"] == {"status": "up", "target": "127.0.0.1:3306", "latency_ms": 1.5}
    assert body["sources"]["hbase"] == {"status": "up", "target": "127.0.0.1:8085", "latency_ms": 1.5}
    assert body["sources"]["hive"] == {"status": "up", "target": "127.0.0.1:10000", "latency_ms": 1.5}


def test_health_alias_without_prefix(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_health_degraded_when_a_source_down(conn, settings):
    probe = FakeProbe(settings, {"hbase": "down"})
    app = make_app(settings, conn, probe=probe)
    with TestClient(app) as c:
        resp = c.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "degraded"
    assert body["sources"]["hbase"]["status"] == "down"
    assert body["sources"]["mysql"]["status"] == "up"


def test_health_degraded_when_run_meta_missing(conn, settings, tmp_path):
    missing = replace(settings, meta_path=str(tmp_path / "no_such_run_meta.json"))
    app = make_app(missing, conn)
    with TestClient(app) as c:
        resp = c.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    # run_meta 缺失 → degraded 语义；updated_at 退回当前时间（+08:00 ISO）
    assert body["status"] == "degraded"
    assert ISO_TZ.match(body["data"]["updated_at"]), body["data"]["updated_at"]
    assert body["data"]["updated_at"] != RUN_META["updated_at"]
    assert body["data"]["dt"] == "2026-09-07"
    assert body["data"]["data_time"] == "2026-09-07 23:45:00"
    assert body["data"]["range_start"] == "2026-09-01"
    assert body["data"]["range_end"] == "2026-09-07"
    assert all(src["status"] == "up" for src in body["sources"].values())


def test_health_degraded_when_run_meta_corrupt(conn, settings, tmp_path):
    bad = tmp_path / "bad_meta.json"
    bad.write_text("{not json", encoding="utf-8")
    app = make_app(replace(settings, meta_path=str(bad)), conn)
    with TestClient(app) as c:
        body = c.get("/api/v1/health").json()
    assert body["status"] == "degraded"
    assert ISO_TZ.match(body["data"]["updated_at"])


def test_health_never_raises_and_within_budget_with_unreachable_sources(conn, tmp_path):
    """真实探针指向不可达端口：≤1.5s 返回 200 degraded，三源 down。"""
    import time

    settings = Settings(
        db_host="127.0.0.1", db_port=1, hbase_url="http://127.0.0.1:1", hive_host="127.0.0.1", hive_port=1,
        meta_path=str(tmp_path / "none.json"), map_scales_path=str(tmp_path / "none2.json"),
        static_dir=str(tmp_path / "dist"),
        db_connect_timeout=0.3, db_read_timeout=0.4, health_check_timeout=0.3, health_timeout=0.8,
    )
    app = create_app(settings)
    app.state.session_factory = lambda: None  # 本测试不触碰业务查询
    with TestClient(app) as c:
        started = time.perf_counter()
        resp = c.get("/api/v1/health")
        elapsed = time.perf_counter() - started
    assert resp.status_code == 200
    assert elapsed < 1.5, f"health took {elapsed:.3f}s"
    body = resp.json()
    assert body["status"] == "degraded"
    for src in body["sources"].values():
        assert src["status"] == "down"
        assert src["latency_ms"] >= 0


# --------------------------------------------------------------------------
# /meta
# --------------------------------------------------------------------------
def test_meta_contract_shape(client):
    resp = client.get("/api/v1/meta")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == {"data", "map_metrics", "district_metrics", "street_metrics", "definitions"}
    assert body["data"] == {
        "dates": ["2026-09-01", "2026-09-07"],
        "latest_dt": "2026-09-07",
        "slots": 96,
        "fault_window": {"start_slot": 69, "end_slot": 80, "start_time": "17:00", "end_time": "19:45"},
    }
    assert body["map_metrics"]["daily"] == [
        {"key": "energy", "label": "日充电量", "unit": "kWh"},
        {"key": "load_rate", "label": "平均负载率", "unit": "%"},
        {"key": "pile_cnt", "label": "桩数", "unit": "根"},
        {"key": "vehicle_pile_ratio", "label": "车桩比", "unit": "辆/根"},
        {"key": "traffic", "label": "日均车流", "unit": "辆/日"},
    ]
    assert body["map_metrics"]["slot"] == [
        {"key": "charge_load", "label": "充电负荷", "unit": "kW"},
        {"key": "load_rate", "label": "负载率", "unit": "%"},
        {"key": "traffic", "label": "车流", "unit": "辆"},
    ]
    assert body["district_metrics"] == [
        {"key": "energy", "label": "日充电量", "unit": "kWh"},
        {"key": "avg_power", "label": "日均功率", "unit": "kW"},
        {"key": "load_rate", "label": "平均负载率", "unit": "%"},
        {"key": "piles", "label": "桩数", "unit": "根"},
        {"key": "vehicle_pile_ratio", "label": "车桩比", "unit": "辆/根"},
    ]
    assert body["street_metrics"] == [
        {"key": "energy", "label": "日充电量", "unit": "kWh"},
        {"key": "peak_load", "label": "峰值负荷", "unit": "kW"},
        {"key": "pile_cnt", "label": "桩数", "unit": "根"},
        {"key": "vehicle_count", "label": "车次", "unit": "辆/日"},
    ]
    assert list(body["definitions"].keys()) == [
        "kpi", "district_rank", "pile_types", "supply_structure", "map",
        "street_top", "supply_demand", "quality", "intraday", "weekly", "forecast",
    ]
    for key, definition in body["definitions"].items():
        assert set(definition) == {"title", "formula", "source", "note"}, key
        assert all(isinstance(value, str) and value.strip() for value in definition.values()), key
    assert "cpw_ods.power_15min" in body["definitions"]["kpi"]["source"] or "cpw_app.ads_kpi" in body["definitions"]["kpi"]["source"]
    assert "cpw_app.ads_forecast" in body["definitions"]["forecast"]["source"]
    assert "cpw:street_15min" in body["definitions"]["intraday"]["source"]


def test_meta_does_not_touch_db(conn, settings):
    """meta 完全静态：即使数据库不可用也应 200。"""
    app = make_app(settings, conn)
    app.state.session_factory = lambda: (_ for _ in ()).throw(DBUnavailableError("db down"))
    with TestClient(app) as c:
        resp = c.get("/api/v1/meta")
    assert resp.status_code == 200
    assert len(resp.json()["definitions"]) == 11


# --------------------------------------------------------------------------
# OpenAPI / docs / 根路径
# --------------------------------------------------------------------------
def test_openapi_has_all_19_contract_paths(client):
    resp = client.get("/openapi.json")
    assert resp.status_code == 200
    spec = resp.json()
    assert spec["info"]["title"].startswith("CPW")
    assert spec["info"]["version"] == "1.0.0"
    paths = spec["paths"]
    assert CONTRACT_PATHS.issubset(set(paths.keys()))
    assert len(paths) == 20, sorted(paths)
    for path in CONTRACT_PATHS:
        assert "get" in paths[path], path
        assert "responses" in paths[path]["get"]
        assert "200" in paths[path]["get"]["responses"]
    # 关键响应模型进入 components
    schemas = spec["components"]["schemas"]
    for model in ("HealthResponse", "MetaResponse", "KpisResponse", "MapGridResponse", "ForecastResponse", "QualityResponse"):
        assert model in schemas, model
    # 查询参数枚举进入 OpenAPI
    ranking = paths["/api/v1/districts/ranking"]["get"]["parameters"]
    metric_param = next(p for p in ranking if p["name"] == "metric")
    assert set(metric_param["schema"]["enum"]) == {"energy", "avg_power", "load_rate", "piles", "vehicle_pile_ratio"}


def test_docs_and_redoc(client, app):
    with TestClient(app) as c:
        docs = c.get("/docs")
        redoc = c.get("/redoc")
    assert docs.status_code == 200
    assert "text/html" in docs.headers["content-type"]
    assert "swagger" in docs.text.lower()
    assert redoc.status_code == 200


def test_root_returns_service_info_without_frontend(client):
    resp = client.get("/")
    assert resp.status_code == 200
    body = resp.json()
    assert body["service"] == "cpw-dashboard-api"
    assert body["docs"] == "/docs"
    assert body["api_base"] == "/api/v1"
    assert body["frontend"] == "not deployed"


# --------------------------------------------------------------------------
# 错误体：统一 {"detail": "..."}（字符串）
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    "url,expected",
    [
        ("/api/v1/supply-demand?direction=bogus", 422),
        ("/api/v1/trends/intraday?scope=planet", 422),
        ("/api/v1/map/grid?slot=97", 422),
        ("/api/v1/map/grid?slot=-1", 422),
        ("/api/v1/streets/top?limit=0", 422),
        ("/api/v1/streets/top?limit=51", 422),
        ("/api/v1/supply-demand?limit=51", 422),
        ("/api/v1/districts/ranking?metric=bogus", 422),
        ("/api/v1/streets/top?metric=bogus", 422),
    ],
)
def test_validation_errors_are_422_string_detail(client, url, expected):
    resp = client.get(url)
    assert resp.status_code == expected, resp.text
    body = resp.json()
    assert set(body) == {"detail"}
    assert isinstance(body["detail"], str) and body["detail"]
    assert resp.headers["content-type"].startswith("application/json")


@pytest.mark.parametrize(
    "url",
    [
        "/api/v1/kpis?dt=bad",
        "/api/v1/kpis?dt=2026-09-08",
        "/api/v1/trends/intraday?dt=2026-08-31",
        "/api/v1/districts/ranking?dt=2026-9-7",
        "/api/v1/districts/%E9%BB%84%E6%B5%A6%E5%8C%BA?dt=2026-13-01",
        "/api/v1/map/grid?dt=2026-09-00",
        "/api/v1/map/districts?dt=2026-09-08",
        "/api/v1/streets/top?dt=20260907",
        "/api/v1/supply-demand?dt=2026-09-09",
        "/api/v1/streets/S001?dt=bad",
        "/api/v1/streets/S001/intraday?dt=bad",
    ],
)
def test_invalid_dt_returns_404_before_db(client, url):
    resp = client.get(url)
    assert resp.status_code == 404, resp.text
    body = resp.json()
    assert set(body) == {"detail"}
    assert isinstance(body["detail"], str) and "dt" in body["detail"]


def test_unknown_api_route_returns_json_404_not_spa(client):
    resp = client.get("/api/v1/does-not-exist")
    assert resp.status_code == 404
    assert resp.json() == {"detail": "Not Found"}
    resp = client.get("/api/v2/kpis")
    assert resp.status_code == 404
    assert resp.json() == {"detail": "Not Found"}


def test_unknown_district_street_grid_404(client):
    assert client.get("/api/v1/districts/不存在区").status_code == 404
    assert client.get("/api/v1/streets/S999/intraday").status_code == 404
    assert client.get("/api/v1/streets/S999").status_code == 404
    # 未知网格：默认假 HBase 对任意 grid 都有行 → 走 HBase-only 降级；见 test_maps.py


def test_db_failure_returns_503_json(conn, settings):
    class BrokenSession:
        def query(self, sql, params=None):
            raise DBUnavailableError("MySQL 查询失败: (2003, simulated)")

        def query_one(self, sql, params=None):
            raise DBUnavailableError("MySQL 查询失败: (2003, simulated)")

        def close(self):
            return None

    app = make_app(settings, conn)
    app.state.session_factory = lambda: BrokenSession()
    with TestClient(app) as c:
        resp = c.get("/api/v1/kpis")
        assert resp.status_code == 503
        body = resp.json()
        assert set(body) == {"detail"}
        assert "MySQL" in body["detail"]
        # 校验优先：非法参数仍返回 422 而不是 503（延迟连接）
        assert c.get("/api/v1/districts/ranking?metric=bogus").status_code == 422
        assert c.get("/api/v1/kpis?dt=bad").status_code == 404
        # 静态 /meta 与 /health 不受 DB 故障影响
        assert c.get("/api/v1/meta").status_code == 200
        assert c.get("/api/v1/supply-demand/formula").status_code == 200
        health = c.get("/api/v1/health")
        assert health.status_code == 200


def test_cors_headers_for_development_origin(client):
    resp = client.get("/api/v1/meta", headers={"Origin": "http://127.0.0.1:5173"})
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") in ("*", "http://127.0.0.1:5173")


# --------------------------------------------------------------------------
# 同源静态 SPA
# --------------------------------------------------------------------------
def _build_static_dist(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True, exist_ok=True)
    (dist / "index.html").write_text("<!doctype html><html><body><div id=app>CPW-DASH</div></body></html>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log('cpw');", encoding="utf-8")
    (dist / "favicon.ico").write_bytes(b"ICO")
    return dist


def test_static_spa_served_same_origin(conn, settings, tmp_path):
    dist = _build_static_dist(tmp_path)
    app = make_app(replace(settings, static_dir=str(dist)), conn)
    with TestClient(app) as c:
        root = c.get("/")
        assert root.status_code == 200
        assert "CPW-DASH" in root.text
        assert "text/html" in root.headers["content-type"]
        assert root.headers.get("cache-control") == "no-cache"
        js = c.get("/assets/app.js")
        assert js.status_code == 200
        assert "console.log" in js.text
        assert js.headers.get("cache-control") == "public, max-age=3600"
        assert c.get("/favicon.ico").content == b"ICO"
        # 前端 history 路由回退 index.html
        spa = c.get("/dashboard/street/S001")
        assert spa.status_code == 200
        assert "CPW-DASH" in spa.text
        # 缺失的带扩展名资源 → 404 JSON（不能回退 HTML）
        missing = c.get("/assets/missing.js")
        assert missing.status_code == 404
        assert missing.json() == {"detail": "Not Found"}
        # API / docs 不被 SPA 抢占
        assert c.get("/api/v1/meta").json()["data"]["latest_dt"] == "2026-09-07"
        assert c.get("/api/v1/unknown").status_code == 404
        assert c.get("/api/v1/unknown").json() == {"detail": "Not Found"}
        assert c.get("/docs").status_code == 200
        assert c.get("/openapi.json").status_code == 200
        # 路径穿越不能读出目录外文件
        traversal = c.get("/..%2f..%2frun_meta.json")
        assert traversal.status_code == 404
        assert "updated_at" not in traversal.text


def test_static_fallback_to_repo_static_layout(conn, settings, tmp_path):
    """CPW_STATIC_DIR 为空时：依次尝试 <repo>/frontend/dist、<repo>/static。"""
    import app.main as main_module

    fake_repo = tmp_path / "repo"
    (fake_repo / "backend" / "app").mkdir(parents=True)
    static_dir = fake_repo / "static"
    static_dir.mkdir()
    (static_dir / "index.html").write_text("STATIC-LAYOUT", encoding="utf-8")
    original = main_module.__file__
    try:
        main_module.__file__ = str(fake_repo / "backend" / "app" / "main.py")
        resolved = main_module.resolve_static_dir(replace(settings, static_dir=""))
    finally:
        main_module.__file__ = original
    assert resolved == static_dir

    # CPW_STATIC_DIR 显式设置优先
    explicit = main_module.resolve_static_dir(replace(settings, static_dir=str(static_dir)))
    assert explicit == static_dir


def test_static_missing_dist_root_still_ok(client):
    """dist 不存在：根路径退化为服务信息 JSON，不 500。"""
    resp = client.get("/")
    assert resp.status_code == 200
    assert resp.json()["service"] == "cpw-dashboard-api"
    assert client.get("/some/spa/path").status_code == 404
