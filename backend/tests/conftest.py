"""pytest 公共夹具：内存 SQLite 假库 + 临时状态文件 + TestClient。

不依赖真实 MySQL/HBase/网络；测试里所有接口都通过 TestClient 走完整 FastAPI 栈
（含 Pydantic 响应校验、异常处理、GZip 中间件与静态 SPA fallback）。
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from fake_db import LATEST, build_fake_db
from fakes import FakeHBase, FakeProbe, make_app

# run_meta.json 样例（流水线写入；时间戳 +08:00）
RUN_META = {
    "pipeline_version": "1.0",
    "generated_at": "2026-12-24T15:53:00+08:00",
    "updated_at": "2026-12-24T15:55:00+08:00",
    "dt": LATEST,
    "data_time": "2026-09-07 23:45:00",
    "range_start": "2026-09-01",
    "range_end": "2026-09-07",
    "rows": {"vehicle": 36151694, "pile": 3270000, "power": 18555489},
    "mysql_tables": 20,
    "hbase_tables": 3,
    "checks": {},
}

# 固定色域上限（测试 /map/grid 使用文件值；另有测试验证缺失时按 DB p99 回退计算）
MAP_SCALES = {
    "dt": LATEST,
    "daily": {
        "energy": 1000.0,
        "load_rate": 0.05,
        "pile_cnt": 30.0,
        "vehicle_pile_ratio": 700.0,
        "traffic": 20000.0,
    },
    "slot": {"charge_load": 40.0, "load_rate": 0.02, "traffic": 500.0},
}


@pytest.fixture()
def conn():
    """每个测试独立的内存 SQLite 假库。"""
    connection = build_fake_db()
    try:
        yield connection
    finally:
        connection.close()


@pytest.fixture()
def state_files(tmp_path):
    meta = tmp_path / "run_meta.json"
    meta.write_text(json.dumps(RUN_META, ensure_ascii=False), encoding="utf-8")
    scales = tmp_path / "map_scales.json"
    scales.write_text(json.dumps(MAP_SCALES), encoding="utf-8")
    pile_ops = tmp_path / "pile_ops_15min.json"
    pile_ops.write_text(json.dumps({"rows": [
        {"key": "2026-09-07|0", "dt": "2026-09-07", "slot": 0, "granularity": "day_mean", "time_label": "全天均值（96 时段）",
         "total_piles": 100.0, "occupied_piles": 30.0, "free_piles": 70.0, "charging_power_kw": 120.0, "observed_rows": 4800, "expected_rows": 480000},
        {"key": "2026-09-07|72", "dt": "2026-09-07", "slot": 72, "granularity": "15min", "time_label": "17:45–18:00",
         "total_piles": 100.0, "occupied_piles": 40.0, "free_piles": 60.0, "charging_power_kw": 250.0, "observed_rows": 90, "expected_rows": 5000},
        {"key": "2026-09-06|72", "dt": "2026-09-06", "slot": 72, "granularity": "15min", "time_label": "17:45–18:00",
         "total_piles": 100.0, "occupied_piles": 20.0, "free_piles": 80.0, "charging_power_kw": 80.0, "observed_rows": 96, "expected_rows": 5000},
    ]}, ensure_ascii=False), encoding="utf-8")
    return {"meta": meta, "scales": scales, "dir": tmp_path, "pile_ops": pile_ops}


@pytest.fixture()
def settings(state_files):
    """指向临时状态文件的测试配置（不读真实 /data/cpw/state）。"""
    return Settings(
        db_host="127.0.0.1",
        db_port=3306,
        db_user="cpw_api",
        db_password="",
        db_name="cpw_app",
        hbase_url="http://127.0.0.1:8085",
        hive_host="127.0.0.1",
        hive_port=10000,
        meta_path=str(state_files["meta"]),
        map_scales_path=str(state_files["scales"]),
        pile_ops_path=str(state_files["pile_ops"]),
        static_dir=str(state_files["dir"] / "dist"),
        health_check_timeout=0.2,
        health_timeout=0.6,
    )


@pytest.fixture()
def app(conn, settings):
    """默认应用：SQLite 假库 + 假 HBase（全部 up）+ 假三源探针（全 up）。"""
    return make_app(settings, conn, hbase=FakeHBase(), probe=FakeProbe(settings))


@pytest.fixture()
def client(app):
    with TestClient(app) as test_client:
        yield test_client


__all__ = ["FakeHBase", "FakeProbe", "MAP_SCALES", "RUN_META", "make_app"]
