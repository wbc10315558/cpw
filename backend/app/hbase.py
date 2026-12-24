"""HBase REST 客户端（HBase 2.5.x Stargate REST，默认 http://192.168.0.168:8085）。

支持的点查/扫描：
* ``cpw:grid_latest``：``GET /cpw:grid_latest/{grid_id}`` 单行点查（/grids/{id} 用）；
* ``cpw:street_15min``：``{street_code}|{YYYYMMDD}|{slot:03d}``，优先使用
  ``GET /cpw:street_15min/{prefix}*`` 前缀扫描；若该 build 不支持前缀 glob，则退回
  scanner API（``PUT /cpw:street_15min/scanner`` → ``GET`` → ``DELETE``）；再不行则逐行
  GET（并发 8）。任一策略拿到行即返回，全部拿不到则由服务层回落 MySQL。
* 健康检查：``GET /version/cluster``（本集群可用；``/version`` 返回 404，作为旧版本兜底）。

REST 返回的 row key / 列名 / 值均为 base64（UTF-8），本模块负责解码与数值还原。
所有网络异常统一转为 :class:`HBaseUnavailable`，由调用方降级（`hbase=null` /
`hbase_status="unavailable"`，或街道曲线回落 MySQL）。
"""

from __future__ import annotations

import base64
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any
from urllib.parse import quote, urljoin, urlsplit

import requests

from .config import Settings

logger = logging.getLogger("cpw.hbase")

GRID_LATEST_TABLE = "cpw:grid_latest"
STREET_15MIN_TABLE = "cpw:street_15min"
ROWS_PER_DAY = 96


class HBaseError(Exception):
    """HBase 访问异常基类。"""


class HBaseUnavailable(HBaseError):
    """连接失败 / 超时 / 5xx：调用方应降级并标记 unavailable。"""


class HBaseUnsupported(HBaseError):
    """当前 REST build 不支持该访问方式（如前缀 glob / scanner）→ 尝试下一种策略。"""


# --------------------------------------------------------------------------
# base64 / 数值解码
# --------------------------------------------------------------------------
def _b64_text(raw: Any) -> str | None:
    """解码 HBase REST 的 base64 文本；不是合法 base64/UTF-8 时返回 None。"""
    if raw is None:
        return None
    text = str(raw).strip()
    if text == "":
        return ""
    try:
        decoded = base64.b64decode(text, validate=True)
        return decoded.decode("utf-8")
    except Exception:
        return None


def _cell_text(raw: Any) -> str:
    """尽量把 cell 的值还原为字符串：优先 base64 解码，失败则按原文。"""
    decoded = _b64_text(raw)
    if decoded is not None:
        return decoded
    if raw is None:
        return ""
    return str(raw)


def _to_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if text == "" or text.lower() in ("null", "none", "nan"):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def parse_rest_rows(payload: Any) -> list[dict[str, Any]]:
    """把 HBase REST JSON（``{"Row": [{"key": b64, "Cell": [{"column": b64, "$": b64}]}]}``）
    解析为 ``[{"row_key": str, "cells": {col: str}}]``。

    同时兼容未 base64 的 key/column/value（部分 RestClient 版本或代理会返回明文）。
    """
    if not isinstance(payload, dict):
        return []
    raw_rows = payload.get("Row")
    if raw_rows is None:
        # 某些 build 的 JSON 使用小写 "row" 或直接返回数组
        raw_rows = payload.get("row")
    if raw_rows is None:
        if isinstance(payload, list):
            raw_rows = payload
        else:
            return []
    if isinstance(raw_rows, dict):
        raw_rows = [raw_rows]
    rows: list[dict[str, Any]] = []
    for raw in raw_rows:
        if not isinstance(raw, dict):
            continue
        raw_key = raw.get("key", raw.get("row", ""))
        key = _b64_text(raw_key)
        if key is None:
            key = str(raw_key)
        cells: dict[str, str] = {}
        raw_cells = raw.get("Cell")
        if raw_cells is None:
            raw_cells = raw.get("cell") or []
        if isinstance(raw_cells, dict):
            raw_cells = [raw_cells]
        for cell in raw_cells or []:
            if not isinstance(cell, dict):
                continue
            column_raw = cell.get("column", cell.get("name", ""))
            column = _b64_text(column_raw)
            if column is None:
                column = str(column_raw)
            value_raw = cell.get("$", cell.get("value", ""))
            cells[column] = _cell_text(value_raw)
        rows.append({"row_key": key, "cells": cells})
    return rows


def _cell(cells: dict[str, str], *names: str) -> str | None:
    """按 ``v:name`` / ``name`` 两种列名取值。"""
    for name in names:
        if f"v:{name}" in cells:
            return cells[f"v:{name}"]
        if name in cells:
            return cells[name]
        # 兼容 "cpw:v:name" 之类带命名空间前缀的列名
        for key, value in cells.items():
            if key.endswith(":" + name) or key.endswith(":" + f"v:{name}"):
                return value
    return None


# --------------------------------------------------------------------------
# 客户端
# --------------------------------------------------------------------------
class HBaseClient:
    """同步 HBase REST 客户端；应用内单例，线程安全（requests.Session 连接池）。"""

    def __init__(self, settings: Settings, http: requests.Session | None = None) -> None:
        self._settings = settings
        self._base = (settings.hbase_url or "").strip().rstrip("/")
        self._timeout = (max(0.05, float(settings.hbase_connect_timeout)), max(0.05, float(settings.hbase_timeout)))
        self._http = http or requests.Session()
        # 内网直连：不读取环境变量代理（避免服务器设置了 http_proxy 时把 HBase 请求带偏）
        self._http.trust_env = False
        self._http.headers.update({"Accept": "application/json", "User-Agent": "cpw-dashboard-api/1.0"})
        self._max_rows = max(ROWS_PER_DAY, int(settings.hbase_max_rows))

    # -- 基础信息 ----------------------------------------------------------
    @property
    def base_url(self) -> str:
        return self._base

    @property
    def target(self) -> str:
        """``host:port`` 形式，用于 /health.sources.hbase.target。"""
        netloc = urlsplit(self._base).netloc
        return netloc or self._base or "unconfigured"

    @property
    def configured(self) -> bool:
        return bool(self._base)

    def _table_url(self, table: str, row: str) -> str:
        return f"{self._base}/{quote(table, safe=':')}/{row}"

    def _get(self, url: str, *, timeout: tuple[float, float] | None = None) -> requests.Response | None:
        """发 GET；连接/超时/5xx → HBaseUnavailable；正常返回 Response（含 404）。"""
        try:
            return self._http.get(url, timeout=timeout or self._timeout)
        except requests.RequestException as exc:
            raise HBaseUnavailable(f"HBase 请求失败: {exc.__class__.__name__}") from exc

    # -- 健康检查 ----------------------------------------------------------
    def ping(self, timeout: float | None = None) -> bool:
        """探活：``/version/cluster``（HBase 2.5 可用），404 时退回 ``/version``。"""
        if not self.configured:
            return False
        t = max(0.05, float(timeout or self._settings.health_check_timeout))
        http_timeout = (min(0.6, t), t)
        for path in ("/version/cluster", "/version"):
            try:
                resp = self._http.get(self._base + path, timeout=http_timeout)
            except requests.RequestException:
                return False  # 连接层失败：换路径也无意义
            if resp.status_code == 200:
                return True
            if resp.status_code == 404:
                continue
            return False
        return False

    # -- 单行读取 ----------------------------------------------------------
    def _fetch_row(self, table: str, row_key: str, *, timeout: tuple[float, float] | None = None) -> dict[str, Any] | None:
        url = self._table_url(table, quote(row_key, safe=""))
        resp = self._get(url, timeout=timeout)
        if resp is None:  # pragma: no cover - _get 要么返回要么抛
            return None
        if resp.status_code == 404:
            return None
        if resp.status_code >= 500:
            raise HBaseUnavailable(f"HBase {resp.status_code} (table={table})")
        if resp.status_code != 200:
            raise HBaseUnsupported(f"HBase {resp.status_code} (table={table}, row={row_key})")
        try:
            payload = resp.json()
        except ValueError as exc:
            raise HBaseUnavailable("HBase 响应不是合法 JSON") from exc
        rows = parse_rest_rows(payload)
        return rows[0] if rows else None

    def get_grid_latest(self, grid_id: str) -> dict[str, Any] | None:
        """读取 ``cpw:grid_latest`` 的 ``grid_id`` 行。

        返回契约 ``hbase`` 对象（数值已还原为 float；字符串保持原值）；无行返回 ``None``；
        网络/服务错误抛 :class:`HBaseUnavailable`。
        """
        if not self.configured:
            raise HBaseUnavailable("HBase 未配置")
        row = self._fetch_row(GRID_LATEST_TABLE, grid_id)
        if row is None or not row.get("cells"):
            return None
        cells = row["cells"]
        charge_raw = _cell(cells, "charge_load", "load")
        return {
            "row_key": row.get("row_key") or grid_id,
            "veh": _to_float(_cell(cells, "veh")),
            "chg": _to_float(_cell(cells, "chg")),
            "charge_load_sum": _to_float(charge_raw),
            "station_load_sum": _to_float(_cell(cells, "station_load")),
            "pile_cnt": _to_float(_cell(cells, "pile_cnt", "piles")),
            "xzq_name": _cell(cells, "xzq_name"),
            "jd_name": _cell(cells, "jd_name", "street"),
            "lon": _to_float(_cell(cells, "lon")),
            "lat": _to_float(_cell(cells, "lat")),
        }

    # -- 街道分时 ----------------------------------------------------------
    @staticmethod
    def _prefix_keys(street_code: str, dt_hbase: str) -> tuple[str, str]:
        prefix = f"{street_code}|{dt_hbase}|"
        # 行键为 3 位 slot；'|' 的下一个 ASCII 字符 '}' 作为开区间上界（前缀扫描 / scanner 通用）
        return prefix, prefix[:-1] + "}"

    def _prefix_scan(self, table: str, prefix: str) -> list[dict[str, Any]]:
        """``GET /table/{prefix}*`` 前缀扫描（HBase REST stateless scan）。"""
        url = f"{self._base}/{quote(table, safe=':')}/{quote(prefix, safe='')}*"
        resp = self._get(url)
        if resp is None:  # pragma: no cover
            return []
        if resp.status_code == 404:
            return []  # 无匹配行或表不存在 → 交由后续策略/回落
        if resp.status_code >= 500:
            raise HBaseUnavailable(f"HBase {resp.status_code} (prefix scan)")
        if resp.status_code != 200:
            raise HBaseUnsupported(f"prefix scan HTTP {resp.status_code}")
        try:
            payload = resp.json()
        except ValueError as exc:
            raise HBaseUnsupported("prefix scan 响应不是 JSON") from exc
        return parse_rest_rows(payload)

    def _scanner_scan(self, table: str, start_key: str, end_key: str) -> list[dict[str, Any]]:
        """stateful scanner：``PUT /table/scanner``（JSON，startRow/endRow base64）。"""
        scanner_url = f"{self._base}/{quote(table, safe=':')}/scanner"
        body = {
            "startRow": base64.b64encode(start_key.encode("utf-8")).decode("ascii"),
            "endRow": base64.b64encode(end_key.encode("utf-8")).decode("ascii"),
            "batch": 200,
        }
        try:
            resp = self._http.put(
                scanner_url,
                json=body,
                headers={"Accept": "application/json", "Content-Type": "application/json"},
                timeout=self._timeout,
            )
        except requests.RequestException as exc:
            raise HBaseUnavailable(f"HBase scanner PUT 失败: {exc.__class__.__name__}") from exc
        if resp.status_code >= 500:
            raise HBaseUnavailable(f"HBase scanner HTTP {resp.status_code}")
        if resp.status_code not in (200, 201):
            raise HBaseUnsupported(f"scanner PUT HTTP {resp.status_code}")
        location = resp.headers.get("Location") or resp.headers.get("location")
        if not location:
            raise HBaseUnsupported("scanner 响应缺少 Location")
        if not location.startswith("http"):
            location = urljoin(self._base + "/", location.lstrip("/"))
        rows: list[dict[str, Any]] = []
        try:
            for _ in range(8):  # 96 行 / batch 200 → 一般 1 次即取完
                try:
                    page = self._http.get(location, headers={"Accept": "application/json"}, timeout=self._timeout)
                except requests.RequestException as exc:
                    raise HBaseUnavailable(f"HBase scanner GET 失败: {exc.__class__.__name__}") from exc
                if page.status_code == 204:
                    break
                if page.status_code == 404:
                    break
                if page.status_code >= 500:
                    raise HBaseUnavailable(f"HBase scanner GET HTTP {page.status_code}")
                if page.status_code != 200:
                    raise HBaseUnsupported(f"scanner GET HTTP {page.status_code}")
                try:
                    page_rows = parse_rest_rows(page.json())
                except ValueError:
                    break
                if not page_rows:
                    break
                rows.extend(page_rows)
                if len(rows) >= self._max_rows:
                    break
        finally:
            try:
                self._http.delete(location, timeout=(min(0.3, self._timeout[0]), min(0.5, self._timeout[1])))
            except requests.RequestException:
                pass
        return rows

    def _row_by_row(self, table: str, street_code: str, dt_hbase: str, max_slot: int = ROWS_PER_DAY) -> list[dict[str, Any]]:
        """逐行 GET 兜底：先探测 slot 1（快速失败），再并发取其余时段。"""
        prefix, _ = self._prefix_keys(street_code, dt_hbase)

        def key(slot: int) -> str:
            return f"{prefix}{slot:03d}"

        first = self._fetch_row(table, key(1))
        if first is None:
            return []
        rows = [first]
        if max_slot > 1:
            with ThreadPoolExecutor(max_workers=8, thread_name_prefix="hbase-row") as pool:
                futures = {pool.submit(self._fetch_row, table, key(slot)): slot for slot in range(2, max_slot + 1)}
                for future in as_completed(futures):
                    try:
                        row = future.result()
                    except HBaseUnavailable:
                        row = None
                    except HBaseError:
                        row = None
                    if row is not None:
                        rows.append(row)
        return rows

    @staticmethod
    def _parse_street_rows(raw_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """把 ``cpw:street_15min`` 行解析为按 slot 升序的数值行（不含 96 项补齐）。"""
        parsed: dict[int, dict[str, Any]] = {}
        for row in raw_rows:
            row_key = str(row.get("row_key", ""))
            parts = row_key.split("|")
            if len(parts) < 3:
                continue
            try:
                slot = int(parts[-1])
            except ValueError:
                continue
            if not 1 <= slot <= ROWS_PER_DAY or slot in parsed:
                continue
            cells = row.get("cells", {}) or {}
            parsed[slot] = {
                "slot": slot,
                "vehicle_count": _to_float(_cell(cells, "veh", "num_vehicle")),
                "charging_vehicle_count": _to_float(_cell(cells, "chg", "num_vehicle_c")),
                "charge_load_kw": _to_float(_cell(cells, "load", "charge_load")),
                "station_load_kw": _to_float(_cell(cells, "station_load")),
                "pv_gen_kw": _to_float(_cell(cells, "pv", "pv_gen")),
                "pile_cnt": _to_float(_cell(cells, "pile_cnt")),
                "pile_occupied": _to_float(_cell(cells, "occupied", "pile_occupied")),
                "street": _cell(cells, "street") or "",
                "xzq_name": _cell(cells, "xzq_name") or "",
            }
        return [parsed[slot] for slot in sorted(parsed)]

    def get_street_intraday(self, street_code: str, dt: str) -> list[dict[str, Any]]:
        """读取某街道某日 96 个时段的 HBase 行（按 slot 升序）。

        行键日期优先 ``YYYYMMDD``（data-model 约定），无结果时再尝试 ``YYYY-MM-DD``。
        返回可能不足 96 行（表未加载完整），由服务层决定是否回落 MySQL；
        连接失败/超时抛 :class:`HBaseUnavailable`。
        """
        if not self.configured:
            raise HBaseUnavailable("HBase 未配置")
        compact = dt.replace("-", "")
        date_variants = [compact]
        if compact != dt:
            date_variants.append(dt)
        for dt_hbase in date_variants:
            prefix, end_key = self._prefix_keys(street_code, dt_hbase)
            rows: list[dict[str, Any]] = []
            # 1) 前缀扫描
            try:
                raw = self._prefix_scan(STREET_15MIN_TABLE, prefix)
                rows = self._parse_street_rows(raw)
                if len(rows) >= ROWS_PER_DAY:
                    return rows
            except HBaseUnsupported as exc:
                logger.info("HBase prefix scan unsupported (%s); trying scanner", exc)
            # 2) scanner API
            if len(rows) < ROWS_PER_DAY:
                try:
                    scanner_raw = self._scanner_scan(STREET_15MIN_TABLE, prefix, end_key)
                    parsed = self._parse_street_rows(scanner_raw)
                    if len(parsed) > len(rows):
                        rows = parsed
                    if len(rows) >= ROWS_PER_DAY:
                        return rows
                except HBaseUnsupported as exc:
                    logger.info("HBase scanner unsupported (%s); trying row-by-row", exc)
            # 3) 逐行 GET
            if len(rows) < ROWS_PER_DAY:
                try:
                    raw = self._row_by_row(STREET_15MIN_TABLE, street_code, dt_hbase)
                    parsed = self._parse_street_rows(raw)
                    if len(parsed) > len(rows):
                        rows = parsed
                except HBaseUnavailable:
                    raise
            if rows:
                return rows
        return []


__all__ = [
    "GRID_LATEST_TABLE",
    "HBaseClient",
    "HBaseError",
    "HBaseUnavailable",
    "HBaseUnsupported",
    "STREET_15MIN_TABLE",
    "parse_rest_rows",
]
