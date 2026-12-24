"""FastAPI 依赖：从 ``app.state`` 取配置/缓存/HBase/色域提供器。

（数据库会话依赖 ``get_session`` 定义在 :mod:`app.db`，同样读取 ``app.state.session_factory``。）
"""

from __future__ import annotations

from fastapi import Request

from .cache import TTLCache
from .config import Settings
from .hbase import HBaseClient
from .services.scales import ScaleProvider


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_cache(request: Request) -> TTLCache:
    return request.app.state.cache


def get_hbase(request: Request) -> HBaseClient:
    return request.app.state.hbase


def get_scales(request: Request) -> ScaleProvider:
    return request.app.state.scales


__all__ = ["get_app_settings", "get_cache", "get_hbase", "get_scales"]
