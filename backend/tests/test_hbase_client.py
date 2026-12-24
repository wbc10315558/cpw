"""HBase REST 客户端测试：本地仿真 HBase REST 服务（base64 / 前缀扫描 / scanner / 逐行兜底 / 健康探活）。

不依赖真实 HBase；仿真服务实现 HBase 2.5 Stargate REST 的响应格式：
``{"Row":[{"key":<b64>,"Cell":[{"column":<b64>,"timestamp":...,"$":<b64>}]}]}``。
"""

from __future__ import annotations

import base64
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

import pytest

from app.config import Settings
from app.hbase import HBaseClient, HBaseUnavailable, parse_rest_rows

SLOTS = 96


def b64(value) -> str:
    return base64.b64encode(str(value).encode("utf-8")).decode("ascii")


def row_entry(key: str, cells: dict) -> dict:
    return {
        "key": b64(key),
        "Cell": [
            {"column": b64("v:" + name), "timestamp": 1700000000000, "$": b64(value)}
            for name, value in cells.items()
        ],
    }


def row_payload(key: str, cells: dict) -> dict:
    return {"Row": [row_entry(key, cells)]}


def make_street_store(code: str = "S001", dt_hbase: str = "20260907") -> dict[str, dict]:
    store: dict[str, dict] = {}
    for slot in range(1, SLOTS + 1):
        key = f"{code}|{dt_hbase}|{slot:03d}"
        store[key] = {
            "veh": 1000 + 10 * slot,
            "chg": 100 + slot,
            "load": 50 + 0.5 * slot,
            "station_load": 80 + slot,
            "pv": 0,
            "pile_cnt": 40,
            "occupied": 20,
            "street": "桃浦镇",
            "xzq_name": "普陀区",
        }
    return store


DEFAULT_GRID_ROWS = {
    "118_139": {
        "veh": 35000, "chg": 1200, "charge_load": 100000, "station_load": 200000,
        "pile_cnt": 30, "xzq_name": "黄浦区", "jd_name": "外滩街道", "lon": 121.49, "lat": 31.23,
    },
    "118_140": {"veh": 100, "chg": 10},
}


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # 静默
        return None

    @property
    def emu(self) -> "HBaseEmulator":
        return self.server.emu  # type: ignore[attr-defined]

    def _send(self, status: int, body=b"", content_type: str = "application/json", headers: dict | None = None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if body and status != 204:
            self.wfile.write(body)

    # -- GET ---------------------------------------------------------------
    def do_GET(self):
        emu = self.emu
        path = urlsplit(self.path).path
        emu.requests.append(("GET", path))

        if path == "/version/cluster":
            if emu.version_mode == "cluster":
                self._send(200, "2.5.10-hadoop3", "text/plain")
            else:
                self._send(404, "not found", "text/plain")
            return
        if path == "/version":
            if emu.version_mode == "legacy":
                self._send(200, "2.5.10", "text/plain")
            else:
                self._send(404, "not found", "text/plain")
            return

        if path.startswith("/cpw:grid_latest/"):
            row = unquote(path[len("/cpw:grid_latest/"):])
            if emu.grid_error:
                self._send(500, "internal error", "text/plain")
                return
            cells = emu.grid_rows.get(row)
            if cells is None:
                self._send(404, "not found", "text/plain")
                return
            self._send(200, row_payload(row, cells))
            return

        if path.startswith("/cpw:street_15min/"):
            rest = unquote(path[len("/cpw:street_15min/"):])
            if rest.startswith("scanner/"):
                sid = rest[len("scanner/"):]
                if emu.scanner_mode == "unsupported" or sid != emu.scanner_id:
                    self._send(404, "no scanner", "text/plain")
                    return
                if emu.scanner_gets == 0:
                    emu.scanner_gets += 1
                    rows = [row_entry(key, emu.store[key]) for key in emu.scanner_keys]
                    self._send(200, {"Row": rows})
                else:
                    self._send(204)
                return
            if rest.endswith("*"):
                prefix = rest[:-1]
                mode = emu.prefix_mode
                if mode == "not_supported":
                    self._send(404, "not supported", "text/plain")
                    return
                keys = sorted(key for key in emu.store if key.startswith(prefix))
                if mode == "empty":
                    keys = []
                elif mode == "partial":
                    keys = keys[:10]
                self._send(200, {"Row": [row_entry(key, emu.store[key]) for key in keys]})
                return
            cells = emu.store.get(rest)
            if cells is None:
                self._send(404, "not found", "text/plain")
                return
            self._send(200, row_payload(rest, cells))
            return

        self._send(404, "not found", "text/plain")

    # -- PUT ---------------------------------------------------------------
    def do_PUT(self):
        emu = self.emu
        path = urlsplit(self.path).path
        emu.requests.append(("PUT", path))
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        if path != "/cpw:street_15min/scanner":
            self._send(404, "not found", "text/plain")
            return
        if emu.scanner_mode == "unsupported":
            self._send(405, "scanner unsupported", "text/plain")
            return
        try:
            spec = json.loads(raw.decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            spec = {}
        start = base64.b64decode(spec["startRow"]).decode("utf-8") if spec.get("startRow") else ""
        end = base64.b64decode(spec["endRow"]).decode("utf-8") if spec.get("endRow") else ""
        emu.scanner_keys = sorted(key for key in emu.store if key >= start and key < end)
        emu.scanner_gets = 0
        host = self.headers.get("Host") or f"127.0.0.1:{emu.port}"
        location = f"http://{host}/cpw:street_15min/scanner/{emu.scanner_id}"
        self._send(201, {"Scanner": {"id": emu.scanner_id}}, headers={"Location": location})

    # -- DELETE ------------------------------------------------------------
    def do_DELETE(self):
        emu = self.emu
        path = urlsplit(self.path).path
        emu.requests.append(("DELETE", path))
        self._send(200, "deleted", "text/plain")


class HBaseEmulator:
    def __init__(
        self,
        *,
        store: dict[str, dict] | None = None,
        grid_rows: dict[str, dict] | None = None,
        prefix_mode: str = "ok",
        scanner_mode: str = "ok",
        version_mode: str = "cluster",
        grid_error: bool = False,
    ) -> None:
        self.store = store if store is not None else make_street_store()
        self.grid_rows = grid_rows if grid_rows is not None else DEFAULT_GRID_ROWS
        self.prefix_mode = prefix_mode
        self.scanner_mode = scanner_mode
        self.version_mode = version_mode
        self.grid_error = grid_error
        self.requests: list[tuple[str, str]] = []
        self.scanner_id = "scan-1"
        self.scanner_keys: list[str] = []
        self.scanner_gets = 0
        self.port = 0
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def __enter__(self) -> "HBaseEmulator":
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self._server.daemon_threads = True
        self._server.emu = self  # type: ignore[attr-defined]
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=3)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"


def make_client(base_url: str, **overrides) -> HBaseClient:
    settings = Settings(hbase_url=base_url, hbase_timeout=2.0, hbase_connect_timeout=1.0, **overrides)
    return HBaseClient(settings)


def closed_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


# ==========================================================================
# REST JSON 解析（纯函数）
# ==========================================================================
def test_parse_rest_rows_base64():
    payload = {
        "Row": [
            {
                "key": b64("118_139"),
                "Cell": [
                    {"column": b64("v:veh"), "timestamp": 1, "$": b64("35000.0")},
                    {"column": b64("v:xzq_name"), "timestamp": 1, "$": b64("黄浦区")},
                ],
            }
        ]
    }
    rows = parse_rest_rows(payload)
    assert rows == [{"row_key": "118_139", "cells": {"v:veh": "35000.0", "v:xzq_name": "黄浦区"}}]


def test_parse_rest_rows_plain_and_malformed():
    plain = {"Row": [{"key": "118_139", "Cell": [{"column": "v:veh", "$": "35000.0"}]}]}
    assert parse_rest_rows(plain) == [{"row_key": "118_139", "cells": {"v:veh": "35000.0"}}]
    # 空值也保留为 ""
    assert parse_rest_rows({"Row": [{"key": b64("k"), "Cell": [{"column": b64("v:x"), "$": ""}]}]}) == [
        {"row_key": "k", "cells": {"v:x": ""}}
    ]
    assert parse_rest_rows({}) == []
    assert parse_rest_rows({"Row": []}) == []
    assert parse_rest_rows(None) == []
    assert parse_rest_rows("garbage") == []
    assert parse_rest_rows({"Row": [{"key": b64("k"), "Cell": []}]}) == [{"row_key": "k", "cells": {}}]


# ==========================================================================
# cpw:grid_latest 点查
# ==========================================================================
def test_get_grid_latest_decodes_cells():
    with HBaseEmulator() as emu:
        client = make_client(emu.url)
        data = client.get_grid_latest("118_139")
    assert data == {
        "row_key": "118_139",
        "veh": 35000.0,
        "chg": 1200.0,
        "charge_load_sum": 100000.0,
        "station_load_sum": 200000.0,
        "pile_cnt": 30.0,
        "xzq_name": "黄浦区",
        "jd_name": "外滩街道",
        "lon": 121.49,
        "lat": 31.23,
    }
    # 真实点查路径（URL 编码）
    assert ("GET", "/cpw:grid_latest/118_139") in emu.requests


def test_get_grid_latest_missing_cells_and_missing_row_and_error():
    with HBaseEmulator() as emu:
        client = make_client(emu.url)
        partial = client.get_grid_latest("118_140")
        assert partial is not None
        assert partial["row_key"] == "118_140"
        assert partial["veh"] == 100.0 and partial["chg"] == 10.0
        for field in ("charge_load_sum", "station_load_sum", "pile_cnt", "xzq_name", "jd_name", "lon", "lat"):
            assert partial[field] is None, field
        assert client.get_grid_latest("不存在_999") is None
    with HBaseEmulator(grid_error=True) as emu:
        client = make_client(emu.url)
        with pytest.raises(HBaseUnavailable):
            client.get_grid_latest("118_139")


# ==========================================================================
# cpw:street_15min：前缀扫描 / scanner / 逐行
# ==========================================================================
def test_street_prefix_scan_ok():
    with HBaseEmulator() as emu:
        client = make_client(emu.url)
        rows = client.get_street_intraday("S001", "2026-09-07")
    assert len(rows) == 96
    assert [r["slot"] for r in rows] == list(range(1, 97))
    first = rows[0]
    assert first["vehicle_count"] == 1010.0
    assert first["charging_vehicle_count"] == 101.0
    assert first["charge_load_kw"] == pytest.approx(50.5)
    assert first["station_load_kw"] == pytest.approx(81.0)
    assert first["pv_gen_kw"] == pytest.approx(0.0)
    assert first["pile_cnt"] == 40.0
    assert first["pile_occupied"] == 20.0
    assert first["street"] == "桃浦镇"
    assert first["xzq_name"] == "普陀区"
    last = rows[-1]
    assert last["slot"] == 96 and last["charge_load_kw"] == pytest.approx(98.0)
    # 只发了一次前缀 GET（没有 PUT scanner / 没有逐行）
    assert len(emu.requests) == 1
    method, path = emu.requests[0]
    assert method == "GET" and path.startswith("/cpw:street_15min/S001") and path.endswith("*")
    assert "20260907" in unquote(path)


def test_street_scanner_fallback_when_prefix_unsupported():
    with HBaseEmulator(prefix_mode="not_supported", scanner_mode="ok") as emu:
        client = make_client(emu.url)
        rows = client.get_street_intraday("S001", "2026-09-07")
    assert len(rows) == 96
    assert rows[0]["charge_load_kw"] == pytest.approx(50.5)
    methods = [m for m, _ in emu.requests]
    assert "PUT" in methods and "DELETE" in methods
    put_paths = [p for m, p in emu.requests if m == "PUT"]
    assert put_paths == ["/cpw:street_15min/scanner"]
    # scanner 第一页返回 96 行，随后再取一次得到 204 结束，最后 DELETE 释放 scanner
    scanner_gets = [p for m, p in emu.requests if m == "GET" and "/scanner/" in p]
    assert len(scanner_gets) == 2
    assert emu.requests[-1][0] == "DELETE"


def test_street_row_by_row_fallback_when_prefix_and_scanner_unsupported():
    with HBaseEmulator(prefix_mode="not_supported", scanner_mode="unsupported") as emu:
        client = make_client(emu.url)
        rows = client.get_street_intraday("S001", "2026-09-07")
    assert len(rows) == 96
    assert rows[0]["slot"] == 1 and rows[0]["vehicle_count"] == 1010.0
    assert rows[-1]["slot"] == 96 and rows[-1]["charge_load_kw"] == pytest.approx(98.0)
    row_gets = [p for m, p in emu.requests if m == "GET" and p.startswith("/cpw:street_15min/S001") and not p.endswith("*")]
    # 先探测 slot 1，再并发取其余 95；均为单行 GET（无 *）
    assert len(row_gets) == 96
    assert all(not p.endswith("*") for p in row_gets)
    assert "/cpw:street_15min/S001%7C20260907%7C001" in row_gets


def test_street_partial_prefix_falls_through_to_row_by_row():
    with HBaseEmulator(prefix_mode="partial", scanner_mode="unsupported") as emu:
        client = make_client(emu.url)
        rows = client.get_street_intraday("S001", "2026-09-07")
    assert len(rows) == 96
    assert [r["slot"] for r in rows] == list(range(1, 97))
    row_gets = [p for m, p in emu.requests if m == "GET" and p.startswith("/cpw:street_15min/S001") and not p.endswith("*")]
    assert len(row_gets) == 96


def test_street_unknown_returns_empty_list():
    with HBaseEmulator() as emu:
        client = make_client(emu.url)
        rows = client.get_street_intraday("S999", "2026-09-07")
    assert rows == []
    # 尝试了前缀 → 第一行探测 → 返回空（不抛异常），由服务层回落 MySQL
    assert any(p.startswith("/cpw:street_15min/S999") for _, p in emu.requests)


def test_street_dashed_date_fallback():
    store = make_street_store("S001", "2026-09-07")
    with HBaseEmulator(store=store, scanner_mode="unsupported") as emu:
        client = make_client(emu.url)
        rows = client.get_street_intraday("S001", "2026-09-07")
    assert len(rows) == 96
    assert rows[0]["charge_load_kw"] == pytest.approx(50.5)
    prefix_gets = [p for m, p in emu.requests if m == "GET" and p.endswith("*")]
    assert len(prefix_gets) >= 2
    assert "20260907" in unquote(prefix_gets[0])
    assert "2026-09-07" in unquote(prefix_gets[1])


def test_street_scanner_returns_empty_then_row_fallback():
    """scanner 可用但区间内无行（日期格式不符），应继续尝试下一日期/逐行。"""
    store = make_street_store("S001", "2026-09-07")
    with HBaseEmulator(store=store, scanner_mode="ok", prefix_mode="empty") as emu:
        client = make_client(emu.url)
        rows = client.get_street_intraday("S001", "2026-09-07")
    assert len(rows) == 96
    # 紧凑日期：前缀 empty、scanner 空、逐行 404 → 换 dashed 日期成功
    assert any("2026-09-07" in unquote(p) for _, p in emu.requests)


# ==========================================================================
# 不可达 / 失败 → HBaseUnavailable（服务层据此降级）
# ==========================================================================
def test_unreachable_raises_hbase_unavailable():
    port = closed_port()
    settings = Settings(hbase_url=f"http://127.0.0.1:{port}", hbase_timeout=0.4, hbase_connect_timeout=0.2)
    client = HBaseClient(settings)
    with pytest.raises(HBaseUnavailable):
        client.get_grid_latest("118_139")
    with pytest.raises(HBaseUnavailable):
        client.get_street_intraday("S001", "2026-09-07")
    assert client.ping(timeout=0.3) is False


def test_target_property():
    client = make_client("http://192.168.0.168:8085/")
    assert client.target == "192.168.0.168:8085"
    unconfigured = HBaseClient(Settings(hbase_url=""))
    assert unconfigured.configured is False
    with pytest.raises(HBaseUnavailable):
        unconfigured.get_grid_latest("x")
    assert unconfigured.ping() is False


# ==========================================================================
# 健康探活：/version/cluster 优先，/version 兜底
# ==========================================================================
def test_ping_version_cluster():
    with HBaseEmulator(version_mode="cluster") as emu:
        client = make_client(emu.url)
        assert client.ping(timeout=1.0) is True
        paths = [p for m, p in emu.requests if m == "GET"]
        assert paths[0] == "/version/cluster"


def test_ping_legacy_version_fallback():
    with HBaseEmulator(version_mode="legacy") as emu:
        client = make_client(emu.url)
        assert client.ping(timeout=1.0) is True
        paths = [p for m, p in emu.requests if m == "GET"]
        assert paths == ["/version/cluster", "/version"]


def test_ping_no_version_endpoint():
    with HBaseEmulator(version_mode="none") as emu:
        client = make_client(emu.url)
        assert client.ping(timeout=1.0) is False
        paths = [p for m, p in emu.requests if m == "GET"]
        assert paths == ["/version/cluster", "/version"]


def test_health_uses_hbase_ping(conn, settings):
    """真实 HBaseClient.ping 接入 /health：仿真服务 up → sources.hbase up；不可达 → down。"""
    from fastapi.testclient import TestClient

    from app.main import create_app

    with HBaseEmulator() as emu:
        base = Settings(
            db_host="127.0.0.1", db_port=3306, hbase_url=emu.url, hive_host="127.0.0.1", hive_port=10000,
            meta_path=str(settings.meta_path), map_scales_path=str(settings.map_scales_path),
            static_dir=str(settings.static_dir), health_check_timeout=0.5, health_timeout=1.0,
        )
        app = create_app(base)
        app.state.session_factory = lambda: None
        app.state.health_probe = __import__("app.services.health", fromlist=["HealthProbe"]).HealthProbe(base, app.state.hbase)
        with TestClient(app) as c:
            resp = c.get("/api/v1/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["sources"]["hbase"]["status"] == "up"
        assert body["sources"]["hbase"]["target"] == f"127.0.0.1:{emu.port}"
        assert any(p == "/version/cluster" for _, p in emu.requests)
