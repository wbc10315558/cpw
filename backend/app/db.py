"""MySQL 只读访问层（PyMySQL）。

设计要点
--------
* **只读**：连接初始化执行 ``SET SESSION TRANSACTION READ ONLY``，业务代码只发 SELECT；
* **按请求连接**：FastAPI 依赖 :func:`get_session` 在每个请求内打开/关闭连接（同一请求
  多次查询复用同一连接），避免长连接失效与线程安全问题；
* **可注入**：依赖从 ``app.state.session_factory`` 获取会话工厂；测试可替换为
  SQLite 假库 / 内存 mock，无需真实 MySQL；
* **错误语义**：连接/查询失败统一抛 :class:`DBUnavailableError` → 503 JSON。
"""

from __future__ import annotations

import logging
import time
from typing import Any, Iterator, Protocol, Sequence, runtime_checkable

import pymysql
from fastapi import Request

from .config import Settings
from .errors import DBUnavailableError

logger = logging.getLogger("cpw.db")

_SLOW_QUERY_MS = 500.0


@runtime_checkable
class DBLike(Protocol):
    """服务层依赖的最小数据库接口（真实 Session 与测试 FakeSession 均实现）。"""

    def query(self, sql: str, params: Sequence[Any] | None = None) -> list[dict[str, Any]]: ...

    def query_one(self, sql: str, params: Sequence[Any] | None = None) -> dict[str, Any] | None: ...

    def close(self) -> None: ...


class Session:
    """对 PyMySQL 连接的薄封装：返回 ``list[dict]``，异常转 503。"""

    def __init__(self, connection: Any) -> None:
        self._conn = connection
        self._closed = False

    # -- 查询 --------------------------------------------------------------
    def query(self, sql: str, params: Sequence[Any] | None = None) -> list[dict[str, Any]]:
        started = time.perf_counter()
        try:
            with self._conn.cursor() as cursor:
                cursor.execute(sql, tuple(params) if params else ())
                rows = cursor.fetchall()
        except pymysql.MySQLError as exc:
            # 不记录密码；只记录错误码与查询首段，便于定位
            logger.warning("MySQL query failed: %s | sql=%s", exc, " ".join(sql.split())[:160])
            raise DBUnavailableError(f"MySQL 查询失败: {_short_error(exc)}") from exc
        except Exception as exc:  # 连接被服务端断开等非 MySQLError 情况
            logger.warning("MySQL query error: %r | sql=%s", exc, " ".join(sql.split())[:160])
            raise DBUnavailableError(f"MySQL 查询失败: {_short_error(exc)}") from exc
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        if elapsed_ms >= _SLOW_QUERY_MS:
            logger.info("slow query %.0f ms: %s", elapsed_ms, " ".join(sql.split())[:160])
        return list(rows)

    def query_one(self, sql: str, params: Sequence[Any] | None = None) -> dict[str, Any] | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._conn.close()
        except Exception:  # pragma: no cover - 关闭失败无需影响响应
            pass


def _short_error(exc: BaseException) -> str:
    text = str(exc).strip().replace("\n", " ")
    return text[:180] if text else exc.__class__.__name__


def create_connection(
    settings: Settings,
    *,
    connect_timeout: float | None = None,
    read_timeout: float | None = None,
    init_command: str | None = "SET SESSION TRANSACTION READ ONLY",
) -> Any:
    """建立只读 MySQL 连接；失败抛 :class:`DBUnavailableError`。"""
    c_timeout = max(0.2, float(settings.db_connect_timeout if connect_timeout is None else connect_timeout))
    r_timeout = max(0.2, float(settings.db_read_timeout if read_timeout is None else read_timeout))
    w_timeout = max(0.2, float(settings.db_write_timeout))
    try:
        return pymysql.connect(
            host=settings.db_host,
            port=int(settings.db_port),
            user=settings.db_user,
            password=settings.db_password,
            database=settings.db_name,
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=True,
            connect_timeout=c_timeout,
            read_timeout=r_timeout,
            write_timeout=w_timeout,
            init_command=init_command,
        )
    except pymysql.MySQLError as exc:
        logger.warning("MySQL connect failed (%s:%s): %s", settings.db_host, settings.db_port, _short_error(exc))
        raise DBUnavailableError(f"MySQL 连接失败: {_short_error(exc)}") from exc
    except Exception as exc:
        logger.warning("MySQL connect error (%s:%s): %r", settings.db_host, settings.db_port, exc)
        raise DBUnavailableError(f"MySQL 连接失败: {_short_error(exc)}") from exc


def open_session(settings: Settings, *, attempt: int = 2) -> Session:
    """创建会话；对瞬时连接失败做一次快速重试（总耗时仍受前端超时约束）。"""
    last_exc: DBUnavailableError | None = None
    for idx in range(max(1, attempt)):
        try:
            return Session(create_connection(settings))
        except DBUnavailableError as exc:
            last_exc = exc
            if idx + 1 < attempt:
                time.sleep(0.08)
    raise last_exc or DBUnavailableError("MySQL 连接失败")


class LazySession:
    """延迟建立连接的会话：直到第一次 ``query`` 才连接 MySQL。

    这样 FastAPI 的查询参数校验（422）、路径/日期校验（404）与 ``/map`` 组合校验会在
    触碰 MySQL 之前完成，即使数据库暂时不可用也能返回正确的 4xx 语义；同时一个请求内
    多次查询仍复用同一连接。
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._session: Session | None = None

    def _get(self) -> Session:
        if self._session is None:
            self._session = open_session(self._settings)
        return self._session

    def query(self, sql: str, params: Sequence[Any] | None = None) -> list[dict[str, Any]]:
        return self._get().query(sql, params)

    def query_one(self, sql: str, params: Sequence[Any] | None = None) -> dict[str, Any] | None:
        return self._get().query_one(sql, params)

    def close(self) -> None:
        if self._session is not None:
            self._session.close()
            self._session = None


def get_session(request: Request) -> Iterator[DBLike]:
    """FastAPI 依赖：每个请求一个会话（读取 ``app.state.session_factory``）。

    * 生产默认工厂返回 :class:`LazySession`（延迟连接 → 校验优先、DB 仅在实际查询时触碰）；
    * 测试可把 ``app.state.session_factory`` 替换为 FakeSession 工厂；
    * 工厂/查询抛出的 :class:`DBUnavailableError` 由全局异常处理器转为 503。
    """
    factory = request.app.state.session_factory
    session = factory()
    try:
        yield session
    finally:
        close = getattr(session, "close", None)
        if callable(close):
            try:
                close()
            except Exception:  # pragma: no cover
                pass


__all__ = ["DBLike", "LazySession", "Session", "create_connection", "get_session", "open_session"]
