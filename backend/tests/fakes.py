"""测试替身：SQLite 会话、假 HBase 客户端、假健康探针、应用装配辅助。"""

from __future__ import annotations

import sqlite3
from typing import Any
from urllib.parse import urlsplit

from app.config import Settings
from app.hbase import HBaseUnavailable
from app.main import create_app
from app.services.health import SourceStatus

SLOTS = 96


class SQLiteSession:
    """把服务层的 ``%s`` 占位 SQL 翻译为 SQLite ``?`` 并在内存库上执行。"""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def query(self, sql: str, params: Any = None) -> list[dict[str, Any]]:
        translated = sql.replace("%s", "?")
        cursor = self._conn.execute(translated, tuple(params or ()))
        columns = [desc[0] for desc in cursor.description] if cursor.description else []
        return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def query_one(self, sql: str, params: Any = None) -> dict[str, Any] | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def close(self) -> None:  # 共享内存库，不真正关闭
        return None


class FakeHBase:
    """可控的 HBase 替身。

    * ``street_mode``: ok | unavailable | empty | partial
    * ``grid_mode``: ok | unavailable | not_found
    """

    def __init__(
        self,
        *,
        street_mode: str = "ok",
        grid_mode: str = "ok",
        street_rows: list[dict[str, Any]] | None = None,
        grid_data: dict[str, dict[str, Any]] | None = None,
    ) -> None:
        self.street_mode = street_mode
        self.grid_mode = grid_mode
        self.street_rows = street_rows
        self.grid_data = grid_data
        self.calls: list[tuple[Any, ...]] = []

    @staticmethod
    def default_street_rows() -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for slot in range(1, SLOTS + 1):
            rows.append(
                {
                    "slot": slot,
                    "vehicle_count": float(1000 + 10 * slot),
                    "charging_vehicle_count": float(100 + slot),
                    "charge_load_kw": 50.0 + 0.5 * slot,
                    "station_load_kw": 80.0 + slot,
                    "pv_gen_kw": 0.0,
                    "pile_cnt": 40.0,
                    "pile_occupied": 20.0,
                    "street": "HBase街道",
                    "xzq_name": "HBase区",
                }
            )
        return rows

    def get_street_intraday(self, street_code: str, dt: str) -> list[dict[str, Any]]:
        self.calls.append(("street", street_code, dt))
        if self.street_mode == "unavailable":
            raise HBaseUnavailable("simulated HBase down")
        rows = self.street_rows if self.street_rows is not None else self.default_street_rows()
        rows = [dict(row) for row in rows]
        if self.street_mode == "empty":
            return []
        if self.street_mode == "partial":
            return rows[:90]
        return rows

    def get_grid_latest(self, grid_id: str) -> dict[str, Any] | None:
        self.calls.append(("grid", grid_id))
        if self.grid_mode == "unavailable":
            raise HBaseUnavailable("simulated HBase down")
        if self.grid_mode == "not_found":
            return None
        if self.grid_data is not None:
            data = self.grid_data.get(grid_id)
            return dict(data) if data is not None else None
        return {
            "row_key": grid_id,
            "veh": 12345.0,
            "chg": 678.0,
            "charge_load_sum": 9000.0,
            "station_load_sum": 12000.0,
            "pile_cnt": 30.0,
            "xzq_name": "黄浦区",
            "jd_name": "黄浦区第一街道",
            "lon": 121.4,
            "lat": 31.1,
        }

    def ping(self, timeout: float | None = None) -> bool:
        return self.grid_mode != "unavailable"


class FakeProbe:
    """假健康探针：默认三源全部 up；可按源覆盖为 down。"""

    def __init__(self, settings: Settings, statuses: dict[str, str] | None = None, latency_ms: float = 1.5) -> None:
        self.settings = settings
        self.statuses = {"mysql": "up", "hbase": "up", "hive": "up", **(statuses or {})}
        self.latency_ms = latency_ms

    def probe_all(self) -> dict[str, SourceStatus]:
        s = self.settings
        targets = {
            "mysql": f"{s.db_host}:{s.db_port}",
            "hbase": urlsplit(s.hbase_url).netloc or s.hbase_url,
            "hive": f"{s.hive_host}:{s.hive_port}",
        }
        return {
            name: SourceStatus(status=self.statuses.get(name, "up"), target=targets[name], latency_ms=self.latency_ms)
            for name in ("mysql", "hbase", "hive")
        }


def make_app(
    settings: Settings,
    conn: sqlite3.Connection,
    *,
    hbase: FakeHBase | None = None,
    probe: FakeProbe | None = None,
):
    """按测试配置装配应用：替换会话工厂 / HBase / 探针。"""
    application = create_app(settings)
    application.state.session_factory = lambda: SQLiteSession(conn)
    application.state.hbase = hbase if hbase is not None else FakeHBase()
    application.state.health_probe = probe if probe is not None else FakeProbe(settings)
    return application


__all__ = ["FakeHBase", "FakeProbe", "SQLiteSession", "make_app"]
