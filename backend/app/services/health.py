"""/health 服务：并发探测 MySQL / HBase / Hive，总耗时受 ``health_timeout`` 约束（≤1.5s）。"""

from __future__ import annotations

import logging
import socket
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from dataclasses import dataclass
from typing import Any, Callable

from ..config import Settings
from ..helpers import iso_now
from ..hbase import HBaseClient
from ..state import load_run_meta

logger = logging.getLogger("cpw.health")


@dataclass
class SourceStatus:
    status: str  # "up" | "down"
    target: str
    latency_ms: float

    def as_dict(self) -> dict[str, Any]:
        return {"status": self.status, "target": self.target, "latency_ms": self.latency_ms}


class HealthProbe:
    """真实探测实现；测试通过替换 ``app.state.health_probe`` 注入假探针。"""

    def __init__(self, settings: Settings, hbase: HBaseClient | None = None) -> None:
        self._settings = settings
        self._hbase = hbase or HBaseClient(settings)
        self._timeout = max(0.1, float(settings.health_check_timeout))

    # -- 三个数据源 --------------------------------------------------------
    def _timed(self, target: str, fn: Callable[[], bool]) -> SourceStatus:
        started = time.perf_counter()
        try:
            ok = bool(fn())
        except Exception as exc:  # 探测永不向外抛异常
            logger.info("health probe %s failed: %r", target, exc)
            ok = False
        latency = round((time.perf_counter() - started) * 1000.0, 2)
        return SourceStatus(status="up" if ok else "down", target=target, latency_ms=latency)

    def check_mysql(self) -> SourceStatus:
        from ..db import create_connection  # 延迟导入，避免循环依赖

        settings = self._settings
        target = f"{settings.db_host}:{settings.db_port}"

        def probe() -> bool:
            conn = None
            try:
                conn = create_connection(
                    settings,
                    connect_timeout=self._timeout,
                    read_timeout=self._timeout,
                    init_command=None,
                )
                with conn.cursor() as cursor:
                    cursor.execute("SELECT 1")
                    cursor.fetchone()
                return True
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass

        return self._timed(target, probe)

    def check_hbase(self) -> SourceStatus:
        target = self._hbase.target
        return self._timed(target, lambda: self._hbase.ping(timeout=self._timeout))

    def check_hive(self) -> SourceStatus:
        settings = self._settings
        target = f"{settings.hive_host}:{settings.hive_port}"
        timeout = max(0.1, min(self._timeout, float(settings.hive_timeout)))

        def probe() -> bool:
            sock = socket.create_connection((settings.hive_host, int(settings.hive_port)), timeout=timeout)
            try:
                return True
            finally:
                try:
                    sock.close()
                except Exception:
                    pass

        return self._timed(target, probe)

    # -- 并发探测 ----------------------------------------------------------
    def probe_all(self) -> dict[str, SourceStatus]:
        """并发探测三源；超出 ``health_timeout`` 未返回的源标记 down。"""
        settings = self._settings
        checks: dict[str, Callable[[], SourceStatus]] = {
            "mysql": self.check_mysql,
            "hbase": self.check_hbase,
            "hive": self.check_hive,
        }
        results: dict[str, SourceStatus] = {}
        targets = {
            "mysql": f"{settings.db_host}:{settings.db_port}",
            "hbase": self._hbase.target,
            "hive": f"{settings.hive_host}:{settings.hive_port}",
        }
        started = time.perf_counter()
        deadline = started + max(0.2, float(settings.health_timeout) - 0.05)
        pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="cpw-health")
        try:
            futures = {name: pool.submit(fn) for name, fn in checks.items()}
            for name, future in futures.items():
                remaining = max(0.0, deadline - time.perf_counter())
                try:
                    results[name] = future.result(timeout=remaining)
                except FuturesTimeoutError:
                    elapsed = round((time.perf_counter() - started) * 1000.0, 2)
                    results[name] = SourceStatus(status="down", target=targets[name], latency_ms=elapsed)
                    logger.info("health probe %s timed out after %.0f ms", name, elapsed)
                except Exception as exc:  # pragma: no cover - 防御
                    elapsed = round((time.perf_counter() - started) * 1000.0, 2)
                    logger.info("health probe %s error: %r", name, exc)
                    results[name] = SourceStatus(status="down", target=targets[name], latency_ms=elapsed)
        finally:
            # 不等待仍在阻塞的探测线程（其自身 socket/requests 超时会在 1s 左右结束）
            pool.shutdown(wait=False, cancel_futures=True)
        return results


def build_health(settings: Settings, probe: Any) -> dict[str, Any]:
    """组装 /health 响应体。

    * 三源均 up 且 run_meta.json 存在/可读 → ``ok``；
    * 任一源 down，或 run_meta.json 缺失（``updated_at`` 退回当前时间）→ ``degraded``；
    * 接口本身始终返回 200（探测异常在这里被吞掉）。
    """
    raw_sources: dict[str, SourceStatus]
    try:
        raw_sources = probe.probe_all()
    except Exception as exc:  # pragma: no cover - 防御：假探针/实现异常
        logger.warning("health probe_all failed: %r", exc)
        raw_sources = {}

    def _source(name: str, target: str) -> SourceStatus:
        value = raw_sources.get(name)
        if isinstance(value, SourceStatus):
            return value
        if isinstance(value, dict):
            return SourceStatus(
                status=str(value.get("status", "down")),
                target=str(value.get("target", target)),
                latency_ms=float(value.get("latency_ms", 0.0)),
            )
        return SourceStatus(status="down", target=target, latency_ms=0.0)

    sources = {
        "hive": _source("hive", f"{settings.hive_host}:{settings.hive_port}"),
        "hbase": _source("hbase", "unconfigured"),
        "mysql": _source("mysql", f"{settings.db_host}:{settings.db_port}"),
    }
    meta = load_run_meta(settings)
    all_up = all(src.status == "up" for src in sources.values())
    status = "ok" if (all_up and meta.present) else "degraded"
    return {
        "status": status,
        "service": settings.service_name,
        "version": settings.version,
        "server_time": iso_now(),
        "data": {
            "dt": meta.dt,
            "range_start": meta.range_start,
            "range_end": meta.range_end,
            "data_time": meta.data_time,
            "updated_at": meta.updated_at,
        },
        "sources": {name: src.as_dict() for name, src in sources.items()},
    }


__all__ = ["HealthProbe", "SourceStatus", "build_health"]
