"""应用工厂：FastAPI 实例、异常处理、缓存/依赖装配、同源静态 SPA。

启动（见 README）::

    uvicorn app.main:app --host 192.168.0.168 --port 8000

或 ``python run.py``（CPW_HOST / CPW_PORT 可覆盖）。
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import __version__
from .api import health_payload, router as api_router
from .cache import TTLCache
from .config import Settings, get_settings
from .db import LazySession
from .errors import ApiError
from .hbase import HBaseClient
from .schemas import HealthResponse
from .services.health import HealthProbe
from .services.scales import ScaleProvider

logger = logging.getLogger("cpw.main")

DESCRIPTION = """
上海市车桩网充电服务运行监测大屏 —— 只读数据服务（FastAPI + Pydantic v2）。

* 全部接口位于 `/api/v1`；`/docs`（Swagger UI）、`/redoc`、`/openapi.json` 同源提供；
* 数据来源：MySQL `cpw_app`（只读账号 `cpw_api`）、HBase REST（`cpw:grid_latest` / `cpw:street_15min`）、
  Hive TCP 探活、`/data/cpw/state/` 状态文件；
* 契约：`docs/api-contract.md`；数据模型：`docs/data-model.md`；
* 错误体统一 `{"detail": "..."}`：未知 dt/网格/街道/区 → 404，非法 metric/direction/scope/slot → 422，
  MySQL 不可用 → 503；HBase 失败仅降级 HBase 字段（`hbase=null` / 街道曲线回落 MySQL）。
"""

OPENAPI_TAGS = [
    {"name": "系统与健康", "description": "健康检查、指标目录与口径定义"},
    {"name": "KPI 与趋势", "description": "KPI 卡片、7 日趋势、日内 96 点曲线"},
    {"name": "行政区", "description": "16 区排名与区详情"},
    {"name": "桩型与供给侧", "description": "12 类桩型结构、运营商/年份/状态结构"},
    {"name": "空间一张图", "description": "网格散点帧、16 区聚合、网格详情"},
    {"name": "街道下钻", "description": "街道 Top N、街道日内曲线、街道详情"},
    {"name": "供需匹配", "description": "潜在需求 / 设施闲置榜单与评分公式"},
    {"name": "数据质量", "description": "缺测、故障窗口、对账与动态 highlights"},
    {"name": "负荷预测", "description": "预测指标、城市曲线与误差带"},
]


# --------------------------------------------------------------------------
# 静态文件目录
# --------------------------------------------------------------------------
def resolve_static_dir(settings: Settings) -> Path:
    """前端构建产物目录。

    优先 ``CPW_STATIC_DIR``；否则依次尝试 ``<repo>/frontend/dist``、``<repo>/static``
    （服务器部署常见布局：backend 在 ``/data/cpw/web/backend``，前端产物在
    ``/data/cpw/web/static``）。都不存在时返回 ``<repo>/frontend/dist``（根路径退化为
    服务信息 JSON）。
    """
    raw = (settings.static_dir or "").strip()
    if raw:
        return Path(raw).expanduser()
    repo_root = Path(__file__).resolve().parents[2]  # app/main.py → backend → repo root
    candidates = [repo_root / "frontend" / "dist", repo_root / "static"]
    for candidate in candidates:
        try:
            if candidate.is_dir():
                return candidate
        except OSError:  # pragma: no cover - 权限/路径异常时继续尝试下一个
            continue
    return candidates[0]


# --------------------------------------------------------------------------
# 异常处理：统一 {"detail": "..."}
# --------------------------------------------------------------------------
def _register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error_handler(request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    @app.exception_handler(RequestValidationError)
    async def _validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        parts: list[str] = []
        for err in exc.errors()[:4]:
            loc = [str(p) for p in err.get("loc", ()) if p not in ("query", "path", "body", "header")]
            msg = str(err.get("msg", "参数不合法"))
            parts.append(f"{'.'.join(loc)}: {msg}" if loc else msg)
        return JSONResponse(
            status_code=422,
            content={"detail": "参数校验失败：" + "；".join(parts) if parts else "参数校验失败"},
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else "请求失败"
        headers = getattr(exc, "headers", None)
        return JSONResponse(status_code=exc.status_code, content={"detail": detail}, headers=headers)

    @app.exception_handler(Exception)
    async def _unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "服务器内部错误"})


# --------------------------------------------------------------------------
# 同源静态 SPA（/ 与未知非 API 路径）
# --------------------------------------------------------------------------
def _register_static_routes(app: FastAPI, settings: Settings) -> None:
    static_dir = resolve_static_dir(settings)

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_or_service_info(full_path: str):  # type: ignore[no-untyped-def]
        norm = full_path.strip("/")
        # API 命名空间下的未知路径：保持 JSON 404，不能被 SPA fallback 成 index.html
        if norm == "api" or norm.startswith("api/"):
            raise StarletteHTTPException(status_code=404, detail="Not Found")

        root: Path | None = None
        try:
            if static_dir.is_dir():
                root = static_dir.resolve()
        except OSError:
            root = None

        if root is not None:
            index = root / "index.html"
            if norm:
                try:
                    candidate = (root / norm).resolve()
                    inside = candidate == root or root in candidate.parents
                except (OSError, ValueError):
                    inside = False
                if inside and candidate.is_file():
                    cache_control = "no-cache" if candidate.name == "index.html" else "public, max-age=3600"
                    return FileResponse(candidate, headers={"Cache-Control": cache_control})
                # 带扩展名的资源缺失 → 404（不要把 /favicon.ico 等回退成 HTML）
                last_segment = norm.rsplit("/", 1)[-1]
                if "." in last_segment:
                    raise StarletteHTTPException(status_code=404, detail="Not Found")
            if index.is_file():
                return FileResponse(
                    index, media_type="text/html; charset=utf-8", headers={"Cache-Control": "no-cache"}
                )

        if not norm:
            # 前端尚未部署时的根路径：返回服务自描述 JSON（不报错，便于探活/验收）
            return JSONResponse(
                {
                    "service": settings.service_name,
                    "version": __version__,
                    "api_base": settings.api_prefix_normalized,
                    "health": f"{settings.api_prefix_normalized}/health",
                    "docs": "/docs",
                    "openapi": "/openapi.json",
                    "frontend": "not deployed" if root is None else "missing index.html",
                }
            )
        raise StarletteHTTPException(status_code=404, detail="Not Found")


# --------------------------------------------------------------------------
# 应用工厂
# --------------------------------------------------------------------------
def create_app(settings: Settings | None = None) -> FastAPI:
    """创建 FastAPI 应用（测试可传入自定义 Settings；每个实例拥有独立缓存/依赖状态）。"""
    settings = settings or get_settings()
    logging.getLogger("cpw").setLevel(os.environ.get("CPW_LOG_LEVEL", "INFO").upper())

    app = FastAPI(
        title="CPW 上海充电服务运行监测大屏 API",
        description=DESCRIPTION,
        version=settings.version,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        openapi_tags=OPENAPI_TAGS,
    )

    # ---- 依赖状态（测试可替换 session_factory / hbase / health_probe / scales） ----
    app.state.settings = settings
    app.state.cache = TTLCache(max_entries=max(64, int(settings.map_cache_max) + 48), default_ttl=settings.map_cache_ttl)
    app.state.hbase = HBaseClient(settings)
    app.state.scales = ScaleProvider(settings, app.state.cache)
    app.state.session_factory = lambda: LazySession(settings)
    app.state.health_probe = HealthProbe(settings, app.state.hbase)

    # ---- 中间件：GZip 压缩地图大响应（约 1MB → 200~350KB 线上传输）；CORS 供 Vite 开发 ----
    app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=6)
    origins = [o.strip() for o in (settings.cors_origins or "*").split(",") if o.strip()] or ["*"]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=False,
        allow_methods=["GET", "OPTIONS"],
        allow_headers=["*"],
    )

    _register_exception_handlers(app)

    # ---- 19 个契约端点（/api/v1） ----
    app.include_router(api_router, prefix=settings.api_prefix_normalized)

    # ---- /health 别名（不带前缀，便于负载均衡/运维探活；契约路径仍为 /api/v1/health） ----
    @app.get("/health", response_model=HealthResponse, include_in_schema=False)
    def health_alias(request: Request):
        return health_payload(request)

    # ---- 同源静态 SPA / 根路径信息（必须最后注册） ----
    _register_static_routes(app, settings)
    return app


app = create_app()


__all__ = ["app", "create_app", "resolve_static_dir"]
