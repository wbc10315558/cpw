"""环境变量配置。

所有配置都有合理缺省值，仓库中不保存任何密码；数据库密码只从 ``CPW_DB_PASSWORD``
读取。测试可直接构造 :class:`Settings` 或调用 :meth:`Settings.from_env`。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

_ENV_PREFIX = "CPW_"


def _env(name: str, default: str) -> str:
    """读取字符串环境变量；空串视为未设置。"""
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip()


def _env_int(name: str, default: int) -> int:
    raw = _env(name, "")
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = _env(name, "")
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on", "y")


@dataclass(frozen=True)
class Settings:
    """运行时配置（不可变）。"""

    service_name: str = "cpw-dashboard-api"
    version: str = "1.0.0"
    api_prefix: str = "/api/v1"

    # ---- MySQL（只读账号 cpw_api） ----
    db_host: str = "192.168.0.168"
    db_port: int = 3306
    db_user: str = "cpw_api"
    db_password: str = ""
    db_name: str = "cpw_app"
    db_connect_timeout: float = 2.0
    db_read_timeout: float = 5.5
    db_write_timeout: float = 5.5

    # ---- HBase REST ----
    hbase_url: str = "http://192.168.0.168:8085"
    hbase_timeout: float = 1.2
    hbase_connect_timeout: float = 0.5
    hbase_max_rows: int = 200
    # 街道日内曲线是否优先 HBase；若 HBase 为原始基线值、与清洗后 MySQL 不一致，可设 false 强制回落
    street_prefer_hbase: bool = True

    # ---- Hive TCP（仅 /health 探活） ----
    hive_host: str = "192.168.0.168"
    hive_port: int = 10000
    hive_timeout: float = 0.8

    # ---- 健康检查 ----
    health_timeout: float = 1.4
    health_check_timeout: float = 0.8

    # ---- 状态文件 ----
    meta_path: str = "/data/cpw/state/run_meta.json"
    map_scales_path: str = "/data/cpw/state/map_scales.json"
    score_meta_path: str = "/data/cpw/state/score_meta.json"
    pile_ops_path: str = "/data/cpw/state/pile_ops_15min.json"

    # ---- 数据日期口径（数据集固定 2026-09-01 ~ 2026-09-07） ----
    range_start: str = "2026-09-01"
    range_end: str = "2026-09-07"
    latest_dt: str = "2026-09-07"
    default_dt: str = "2026-09-07"
    fault_day: str = "2026-09-07"
    fault_start_slot: int = 69
    fault_end_slot: int = 80

    # ---- 缓存 ----
    map_cache_max: int = 24
    map_cache_ttl: float = 600.0
    map_district_cache_ttl: float = 120.0
    forecast_cache_ttl: float = 1800.0
    vmax_cache_ttl: float = 3600.0
    scales_file_ttl: float = 10.0

    # ---- CORS（同源部署时无影响；Vite 开发服务器可用） ----
    cors_origins: str = "*"

    # ---- 前端静态文件（同源 SPA）；空则默认 <repo>/frontend/dist ----
    static_dir: str = ""

    @classmethod
    def from_env(cls) -> "Settings":
        """从 ``CPW_*`` 环境变量构造配置。"""
        range_end = _env("CPW_RANGE_END", "2026-09-07")
        latest_dt = _env("CPW_LATEST_DT", range_end)
        return cls(
            api_prefix=_env("CPW_API_PREFIX", "/api/v1"),
            db_host=_env("CPW_DB_HOST", "192.168.0.168"),
            db_port=_env_int("CPW_DB_PORT", 3306),
            db_user=_env("CPW_DB_USER", "cpw_api"),
            # 密码允许为空（本地 mock / 无密码测试库）；生产由 systemd EnvironmentFile 注入
            db_password=os.environ.get("CPW_DB_PASSWORD", ""),
            db_name=_env("CPW_DB_NAME", "cpw_app"),
            db_connect_timeout=_env_float("CPW_DB_CONNECT_TIMEOUT", 2.0),
            db_read_timeout=_env_float("CPW_DB_READ_TIMEOUT", 5.5),
            db_write_timeout=_env_float("CPW_DB_WRITE_TIMEOUT", 5.5),
            hbase_url=_env("CPW_HBASE_URL", "http://192.168.0.168:8085"),
            hbase_timeout=_env_float("CPW_HBASE_TIMEOUT", 1.2),
            hbase_connect_timeout=_env_float("CPW_HBASE_CONNECT_TIMEOUT", 0.5),
            hbase_max_rows=_env_int("CPW_HBASE_MAX_ROWS", 200),
            street_prefer_hbase=_env_bool("CPW_STREET_PREFER_HBASE", True),
            hive_host=_env("CPW_HIVE_HOST", "192.168.0.168"),
            hive_port=_env_int("CPW_HIVE_PORT", 10000),
            hive_timeout=_env_float("CPW_HIVE_TIMEOUT", 0.8),
            health_timeout=_env_float("CPW_HEALTH_TIMEOUT", 1.4),
            health_check_timeout=_env_float("CPW_HEALTH_CHECK_TIMEOUT", 0.8),
            meta_path=_env("CPW_META_PATH", "/data/cpw/state/run_meta.json"),
            map_scales_path=_env("CPW_MAP_SCALES_PATH", "/data/cpw/state/map_scales.json"),
            score_meta_path=_env("CPW_SCORE_META_PATH", "/data/cpw/state/score_meta.json"),
            pile_ops_path=_env("CPW_PILE_OPS_PATH", "/data/cpw/state/pile_ops_15min.json"),
            range_start=_env("CPW_RANGE_START", "2026-09-01"),
            range_end=range_end,
            latest_dt=latest_dt,
            default_dt=_env("CPW_DEFAULT_DT", latest_dt),
            fault_day=_env("CPW_FAULT_DAY", latest_dt),
            fault_start_slot=_env_int("CPW_FAULT_START_SLOT", 69),
            fault_end_slot=_env_int("CPW_FAULT_END_SLOT", 80),
            map_cache_max=_env_int("CPW_MAP_CACHE_MAX", 24),
            map_cache_ttl=_env_float("CPW_MAP_CACHE_TTL", 600.0),
            map_district_cache_ttl=_env_float("CPW_MAP_DISTRICT_CACHE_TTL", 120.0),
            forecast_cache_ttl=_env_float("CPW_FORECAST_CACHE_TTL", 1800.0),
            vmax_cache_ttl=_env_float("CPW_VMAX_CACHE_TTL", 3600.0),
            scales_file_ttl=_env_float("CPW_SCALES_FILE_TTL", 10.0),
            cors_origins=_env("CPW_CORS_ORIGINS", "*"),
            static_dir=_env("CPW_STATIC_DIR", ""),
        )

    @property
    def api_prefix_normalized(self) -> str:
        prefix = self.api_prefix or "/api/v1"
        if not prefix.startswith("/"):
            prefix = "/" + prefix
        return prefix.rstrip("/")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """进程级缓存的配置（测试可调用 ``get_settings.cache_clear()``）。"""
    return Settings.from_env()
