"""/api/v1 路由层：20 个端点（19 个原契约 + 桩分时运行观测）。

每个处理函数只做参数校验/依赖装配，业务与 SQL 在 ``app.services`` 中；
响应统一经 ``response_model`` 校验（/map/grid 返回缓存字节以降低 CPU 与体积）。
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Path, Query, Request, Response

from .cache import TTLCache
from .config import Settings
from .db import DBLike, get_session
from .deps import get_app_settings, get_cache, get_hbase, get_scales
from .hbase import HBaseClient
from .helpers import parse_dt
from .schemas import (
    DailyTrendResponse,
    DistrictDetailResponse,
    DistrictRankingResponse,
    ForecastResponse,
    GridDetailResponse,
    HealthResponse,
    IntradayResponse,
    KpisResponse,
    MapDistrictsResponse,
    MapGridResponse,
    MetaResponse,
    PileRuntimeResponse,
    PileTypesResponse,
    QualityResponse,
    StreetsTopResponse,
    StreetDetailResponse,
    SupplyDemandFormulaResponse,
    SupplyDemandResponse,
    SupplyStructureResponse,
)
from .services import core, districts, forecast, maps, pile_runtime, quality, streets, structure, supply_demand
from .services.health import build_health
from .services.scales import ScaleProvider

router = APIRouter()

TAG_SYSTEM = "系统与健康"
TAG_CORE = "KPI 与趋势"
TAG_DISTRICT = "行政区"
TAG_STRUCTURE = "桩型与供给侧"
TAG_MAP = "空间一张图"
TAG_STREET = "街道下钻"
TAG_SUPPLY = "供需匹配"
TAG_QUALITY = "数据质量"
TAG_FORECAST = "负荷预测"


def health_payload(request: Request) -> dict:
    """健康检查响应体（/api/v1/health 与 /health 别名共用）。"""
    settings: Settings = request.app.state.settings
    probe = request.app.state.health_probe
    return build_health(settings, probe)


# ==========================================================================
# 1. /health
# ==========================================================================
@router.get("/health", response_model=HealthResponse, tags=[TAG_SYSTEM], summary="健康检查：MySQL / HBase / Hive + run_meta")
def get_health(request: Request):
    """三源并发探活（总耗时 ≤1.5s）；三源均 up 且 run_meta.json 可读为 ok，否则 degraded（仍返回 200）。"""
    return health_payload(request)


# ==========================================================================
# 2. /meta
# ==========================================================================
@router.get("/meta", response_model=MetaResponse, tags=[TAG_SYSTEM], summary="指标目录、故障窗口与口径定义")
def get_meta(settings: Settings = Depends(get_app_settings)):
    return core.get_meta(settings)


# ==========================================================================
# 3. /kpis
# ==========================================================================
@router.get("/kpis", response_model=KpisResponse, tags=[TAG_CORE], summary="8 张 KPI 卡片（全量口径 + 正常口径声明）")
def get_kpis(
    dt: str | None = Query(None, description="业务日期 YYYY-MM-DD，缺省 2026-09-07"),
    session: DBLike = Depends(get_session),
    settings: Settings = Depends(get_app_settings),
):
    dt_val = parse_dt(dt, settings)
    return core.get_kpis(session, settings, dt_val)


# ==========================================================================
# 4. /trends/daily
# ==========================================================================
@router.get("/trends/daily", response_model=DailyTrendResponse, tags=[TAG_CORE], summary="7 日趋势（按 dt 升序）")
def get_trends_daily(
    session: DBLike = Depends(get_session),
    settings: Settings = Depends(get_app_settings),
):
    return core.get_daily_trend(session, settings)


# ==========================================================================
# 5. /trends/intraday
# ==========================================================================
@router.get("/trends/intraday", response_model=IntradayResponse, tags=[TAG_CORE], summary="日内 96 点曲线（city / district / street）")
def get_trends_intraday(
    scope: Literal["city", "district", "street"] = Query("city", description="city | district | street"),
    id: str | None = Query(None, description="scope=district 时为区名；scope=street 时为街道代码"),
    dt: str | None = Query(None, description="业务日期 YYYY-MM-DD，缺省 2026-09-07"),
    session: DBLike = Depends(get_session),
    settings: Settings = Depends(get_app_settings),
    hbase: HBaseClient = Depends(get_hbase),
):
    dt_val = parse_dt(dt, settings)
    return core.get_intraday(session, settings, hbase, scope=scope, scope_id=id, dt=dt_val)


# ==========================================================================
# 6. /streets/top   （必须注册在 /streets/{code} 之前）
# ==========================================================================
@router.get("/streets/top", response_model=StreetsTopResponse, tags=[TAG_STREET], summary="街道 Top N（可按区过滤）")
def get_streets_top(
    metric: Literal["energy", "peak_load", "pile_cnt", "vehicle_count"] = Query("energy"),
    dt: str | None = Query(None, description="业务日期 YYYY-MM-DD，缺省 2026-09-07"),
    xzq: str | None = Query(None, description="可选区名，如 浦东新区"),
    limit: int = Query(10, ge=1, le=50),
    session: DBLike = Depends(get_session),
    settings: Settings = Depends(get_app_settings),
):
    dt_val = parse_dt(dt, settings)
    return streets.get_streets_top(session, settings, dt=dt_val, metric=metric, xzq=xzq, limit=limit)


# ==========================================================================
# 7. /streets/{code}/intraday
# ==========================================================================
@router.get("/streets/{code}/intraday", response_model=IntradayResponse, tags=[TAG_STREET], summary="街道日内 96 点曲线（HBase 优先，失败回落 MySQL）")
def get_street_intraday(
    code: str = Path(..., description="街道代码，如 S001"),
    dt: str | None = Query(None, description="业务日期 YYYY-MM-DD，缺省 2026-09-07"),
    session: DBLike = Depends(get_session),
    settings: Settings = Depends(get_app_settings),
    hbase: HBaseClient = Depends(get_hbase),
):
    dt_val = parse_dt(dt, settings)
    return core.get_street_intraday_by_code(session, settings, hbase, code, dt_val)


# ==========================================================================
# 19. /streets/{code}（可选下钻说明；注册在 /streets/top 与 /streets/{code}/intraday 之后）
# ==========================================================================
@router.get("/streets/{code}", response_model=StreetDetailResponse, tags=[TAG_STREET], summary="街道静态 + 最新日汇总")
def get_street_detail(
    code: str = Path(..., description="街道代码，如 S001"),
    dt: str | None = Query(None, description="业务日期 YYYY-MM-DD，缺省 2026-09-07"),
    session: DBLike = Depends(get_session),
    settings: Settings = Depends(get_app_settings),
):
    dt_val = parse_dt(dt, settings)
    return streets.get_street_detail(session, settings, code, dt_val)


# ==========================================================================
# 7. /districts/ranking   （必须注册在 /districts/{name} 之前）
# ==========================================================================
@router.get("/districts/ranking", response_model=DistrictRankingResponse, tags=[TAG_DISTRICT], summary="16 区排名（5 指标可切换）")
def get_districts_ranking(
    metric: Literal["energy", "avg_power", "load_rate", "piles", "vehicle_pile_ratio"] = Query("energy"),
    dt: str | None = Query(None, description="业务日期 YYYY-MM-DD，缺省 2026-09-07"),
    session: DBLike = Depends(get_session),
    settings: Settings = Depends(get_app_settings),
):
    dt_val = parse_dt(dt, settings)
    return districts.get_district_ranking(session, settings, dt_val, metric)


# ==========================================================================
# 8. /districts/{name}
# ==========================================================================
@router.get("/districts/{name}", response_model=DistrictDetailResponse, tags=[TAG_DISTRICT], summary="区详情（排名/区划聚合浮层）")
def get_district_detail(
    name: str = Path(..., description="区名，如 浦东新区"),
    dt: str | None = Query(None, description="业务日期 YYYY-MM-DD，缺省 2026-09-07"),
    session: DBLike = Depends(get_session),
    settings: Settings = Depends(get_app_settings),
):
    dt_val = parse_dt(dt, settings)
    return districts.get_district_detail(session, settings, name, dt_val)


# ==========================================================================
# 9. /pile-types
# ==========================================================================
@router.get("/pile-types", response_model=PileTypesResponse, tags=[TAG_STRUCTURE], summary="12 类桩型结构（数量占比 vs 容量占比）")
def get_pile_types(
    session: DBLike = Depends(get_session),
    settings: Settings = Depends(get_app_settings),
):
    return structure.get_pile_types(session, settings)


# ==========================================================================
# 10. /supply-structure
# ==========================================================================
@router.get("/supply-structure", response_model=SupplyStructureResponse, tags=[TAG_STRUCTURE], summary="供给侧结构：运营商 / 投运年份 / 桩状态")
def get_supply_structure(
    session: DBLike = Depends(get_session),
    settings: Settings = Depends(get_app_settings),
):
    return structure.get_supply_structure(session, settings)


@router.get("/supply-structure/runtime", response_model=PileRuntimeResponse, tags=[TAG_STRUCTURE], summary="桩分时运行观测：占用/空闲/总桩/充电功率（15 分钟粒度；含当日均值）")
def get_pile_runtime(
    dt: str | None = Query(None, description="业务日期 YYYY-MM-DD，缺省 2026-09-07"),
    slot: int = Query(0, ge=0, le=96, description="0=当日 96 时段等权均值；1..96=15 分钟时段"),
    settings: Settings = Depends(get_app_settings),
):
    dt_val = parse_dt(dt, settings)
    return pile_runtime.get_pile_runtime(settings, dt=dt_val, slot=slot)


# ==========================================================================
# 11. /map/grid
# ==========================================================================
@router.get(
    "/map/grid",
    response_model=MapGridResponse,
    tags=[TAG_MAP],
    summary="网格散点帧（全天快照 / 分时 96 帧；缓存序列化 JSON）",
    responses={200: {"content": {"application/json": {}}, "description": "points = [lon, lat, t, raw, grid_id]"}},
)
def get_map_grid(
    metric: str | None = Query(None, description="slot=0: energy|load_rate|pile_cnt|vehicle_pile_ratio|traffic；slot>0: charge_load|load_rate|traffic"),
    dt: str | None = Query(None, description="业务日期 YYYY-MM-DD，缺省 2026-09-07"),
    slot: int = Query(0, ge=0, le=96, description="0=全天快照；1..96=分时"),
    session: DBLike = Depends(get_session),
    settings: Settings = Depends(get_app_settings),
    scales: ScaleProvider = Depends(get_scales),
    cache: TTLCache = Depends(get_cache),
):
    dt_val = parse_dt(dt, settings)
    data = maps.get_map_grid_bytes(session, settings, scales, cache, dt=dt_val, slot=slot, metric=metric)
    return Response(content=data, media_type="application/json")


# ==========================================================================
# 12. /map/districts
# ==========================================================================
@router.get("/map/districts", response_model=MapDistrictsResponse, tags=[TAG_MAP], summary="16 区聚合地图（同一套指标规则）")
def get_map_districts(
    metric: str | None = Query(None, description="slot=0: energy|load_rate|pile_cnt|vehicle_pile_ratio|traffic；slot>0: charge_load|load_rate|traffic"),
    dt: str | None = Query(None, description="业务日期 YYYY-MM-DD，缺省 2026-09-07"),
    slot: int = Query(0, ge=0, le=96, description="0=全天快照；1..96=分时"),
    session: DBLike = Depends(get_session),
    settings: Settings = Depends(get_app_settings),
    cache: TTLCache = Depends(get_cache),
):
    dt_val = parse_dt(dt, settings)
    return maps.get_map_districts(session, settings, cache, dt=dt_val, slot=slot, metric=metric)


# ==========================================================================
# 13. /grids/{grid_id}
# ==========================================================================
@router.get("/grids/{grid_id}", response_model=GridDetailResponse, tags=[TAG_MAP], summary="网格详情（MySQL ads_grid_snapshot + HBase cpw:grid_latest 点查）")
def get_grid_detail(
    grid_id: str = Path(..., description="网格 ID，如 118_139"),
    dt: str | None = Query(None, description="业务日期 YYYY-MM-DD，缺省 2026-09-07；历史日期仅 MySQL 快照"),
    session: DBLike = Depends(get_session),
    settings: Settings = Depends(get_app_settings),
    hbase: HBaseClient = Depends(get_hbase),
):
    dt_val = parse_dt(dt, settings)
    return maps.get_grid_detail(session, settings, hbase, grid_id, dt_val)


# ==========================================================================
# 16. /supply-demand/formula   （静态公式；注册在 /supply-demand 之前）
# ==========================================================================
@router.get("/supply-demand/formula", response_model=SupplyDemandFormulaResponse, tags=[TAG_SUPPLY], summary="供需评分公式、权重与归一化口径")
def get_supply_demand_formula(settings: Settings = Depends(get_app_settings)):
    return supply_demand.get_supply_demand_formula(settings, 28110)


# ==========================================================================
# 15. /supply-demand
# ==========================================================================
@router.get("/supply-demand", response_model=SupplyDemandResponse, tags=[TAG_SUPPLY], summary="供需匹配榜单：potential（潜在需求）/ idle（设施闲置）")
def get_supply_demand(
    direction: Literal["potential", "idle"] = Query("potential"),
    limit: int = Query(5, ge=1, le=50),
    dt: str | None = Query(None, description="业务日期 YYYY-MM-DD，缺省 2026-09-07"),
    session: DBLike = Depends(get_session),
    settings: Settings = Depends(get_app_settings),
):
    dt_val = parse_dt(dt, settings)
    return supply_demand.get_supply_demand(session, settings, dt=dt_val, direction=direction, limit=limit)


# ==========================================================================
# 17. /quality
# ==========================================================================
@router.get("/quality", response_model=QualityResponse, tags=[TAG_QUALITY], summary="数据质量与口径（缺测 / 故障窗口 / 对账 / 动态 highlights）")
def get_quality(
    session: DBLike = Depends(get_session),
    settings: Settings = Depends(get_app_settings),
):
    return quality.get_quality(session, settings)


# ==========================================================================
# 18. /forecast
# ==========================================================================
@router.get("/forecast", response_model=ForecastResponse, tags=[TAG_FORECAST], summary="负荷预测：指标 + 96 点城市曲线 + 误差带（聚合缓存）")
def get_forecast(
    session: DBLike = Depends(get_session),
    settings: Settings = Depends(get_app_settings),
    cache: TTLCache = Depends(get_cache),
):
    return forecast.get_forecast(session, settings, cache)


__all__ = ["health_payload", "router"]
