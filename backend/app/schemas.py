"""Pydantic v2 响应模型（与 docs/api-contract.md 字段一一对应）。

约定：
* 所有模型 ``extra="forbid"``，服务层拼装出的 dict 多一个/少一个字段都会在
  FastAPI 响应校验阶段暴露（测试亦直接 ``model_validate``）；
* 数值字段保持原始量纲（load_rate 为 0–1 小数），展示字符串放在 ``display``/``sub``；
* 可空字段仅限契约明确允许的（无桩网格的 load_rate、vehicle_pile_ratio、idle_score 等）。
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ==========================================================================
# /health
# ==========================================================================
class SourceStatusOut(StrictModel):
    status: Literal["up", "down"]
    target: str
    latency_ms: float


class HealthSources(StrictModel):
    hive: SourceStatusOut
    hbase: SourceStatusOut
    mysql: SourceStatusOut


class HealthData(StrictModel):
    dt: str
    range_start: str
    range_end: str
    data_time: str
    updated_at: str


class HealthResponse(StrictModel):
    status: Literal["ok", "degraded"]
    service: str
    version: str
    server_time: str
    data: HealthData
    sources: HealthSources


# ==========================================================================
# /meta
# ==========================================================================
class FaultWindow(StrictModel):
    start_slot: int
    end_slot: int
    start_time: str
    end_time: str


class FaultWindowLabeled(FaultWindow):
    label: str


class MetricBrief(StrictModel):
    key: str
    label: str
    unit: str


class MetricRef(StrictModel):
    key: str
    label: str
    unit: str
    format: str
    vmax: float
    scale: str
    decimals: int


class MapMetricRef(MetricRef):
    zero_count: int
    undefined_count: int
    universe: int


class Definition(StrictModel):
    title: str
    formula: str
    source: str
    note: str


class MetaData(StrictModel):
    dates: list[str]
    latest_dt: str
    slots: int
    fault_window: FaultWindow


class MapMetrics(StrictModel):
    daily: list[MetricBrief]
    slot: list[MetricBrief]


class MetaResponse(StrictModel):
    data: MetaData
    map_metrics: MapMetrics
    district_metrics: list[MetricBrief]
    street_metrics: list[MetricBrief]
    definitions: dict[str, Definition]


# ==========================================================================
# /kpis
# ==========================================================================
class KpiDefinition(StrictModel):
    formula: str
    source: str
    note: str


class KpiItem(StrictModel):
    key: str
    label: str
    value: int | float
    display: str
    unit: str
    sub: str
    tone: Literal["default", "accent", "warn", "bad"]
    definition: KpiDefinition


class KpisResponse(StrictModel):
    dt: str
    items: list[KpiItem]


# ==========================================================================
# /trends/daily
# ==========================================================================
class DailyTrendItem(StrictModel):
    dt: str
    weekday: str
    is_weekend: bool
    is_fault_day: bool
    energy_kwh: float
    peak_load_kw: float
    avg_load_kw: float
    load_rate: float
    vehicle_count: int
    charging_vehicle_count: int
    missing_rate: float


class DailyTrendResponse(StrictModel):
    dt: str
    items: list[DailyTrendItem]


# ==========================================================================
# /trends/intraday & /streets/{code}/intraday
# ==========================================================================
class ScopeOut(StrictModel):
    type: Literal["city", "district", "street"]
    id: str | None
    label: str


class IntradaySlot(StrictModel):
    slot: int
    time: str
    time_end: str
    charge_load_kw: float
    vehicle_count: int
    charging_vehicle_count: int
    station_load_kw: float
    pv_gen_kw: float
    is_fault_window: bool


class IntradaySummary(StrictModel):
    energy_kwh: float
    peak_load_kw: float
    peak_slot: int
    vehicle_count: int
    charging_vehicle_count: int


class IntradayResponse(StrictModel):
    scope: ScopeOut
    dt: str
    fault_window: FaultWindow | None = None
    slots: list[IntradaySlot]
    summary: IntradaySummary
    source: str | None = None


# ==========================================================================
# /districts/ranking & /districts/{name}
# ==========================================================================
class DistrictRankItem(StrictModel):
    rank: int
    name: str
    # 无桩区的 load_rate / vehicle_pile_ratio 在 ads_district_daily 为 NULL，此时 value 为 null、排最后
    value: float | None
    display: str
    share: float | None
    xzq_name: str
    grid_cnt: int
    pile_cnt: int
    capacity_kw: float
    energy_kwh: float
    avg_power_kw: float
    load_rate: float | None
    vehicle_pile_ratio: float | None
    vehicle_count: int
    is_top3: bool


class DistrictRankingSummary(StrictModel):
    suburban_areas: list[str]
    suburban_energy_share: float
    suburban_pile_share: float
    total_energy_kwh: float
    total_piles: int


class DistrictRankingResponse(StrictModel):
    dt: str
    metric: MetricBrief
    items: list[DistrictRankItem]
    summary: DistrictRankingSummary


class DistrictDetailResponse(StrictModel):
    name: str
    dt: str
    grid_cnt: int
    street_cnt: int
    pile_cnt: int
    station_cnt: int
    capacity_kw: float
    energy_kwh: float
    avg_power_kw: float
    load_rate: float | None
    vehicle_count: int
    avg_daily_traffic: float
    vehicle_pile_ratio: float | None
    sources: list[str]


# ==========================================================================
# /pile-types
# ==========================================================================
class PileTypeGroup(StrictModel):
    key: str
    label: str
    pile_count: int
    pile_share: float
    capacity_kw: float
    capacity_share: float
    types: list[str]


class PileTypeItem(StrictModel):
    type: str
    label: str
    group: str
    rated_power_kw: int
    sort_order: int
    pile_count: int
    pile_share: float
    capacity_kw: float
    capacity_share: float


class PileTypeCallout(StrictModel):
    type: str
    label: str
    pile_share: float
    capacity_share: float


class PileTypesResponse(StrictModel):
    total_piles: int
    total_capacity_kw: float
    groups: list[PileTypeGroup]
    items: list[PileTypeItem]
    callouts: list[PileTypeCallout]


# ==========================================================================
# /supply-structure
# ==========================================================================
class OperatorShare(StrictModel):
    name: str
    pile_count: int
    share: float


class YearShare(StrictModel):
    year: int
    pile_count: int
    share: float


class StatusShare(StrictModel):
    status: str
    pile_count: int
    share: float


class SupplyStructureSummary(StrictModel):
    operator_min_share: float
    operator_max_share: float
    operator_range_pp: float
    year_min_share: float
    year_max_share: float
    year_range_pct: float
    normal_share: float


class SupplyStructureResponse(StrictModel):
    operators: list[OperatorShare]
    years: list[YearShare]
    statuses: list[StatusShare]
    summary: SupplyStructureSummary


class PileRuntimeResponse(StrictModel):
    dt: str
    slot: int
    granularity: Literal["day_mean", "15min"]
    time_label: str
    total_piles: float
    occupied_piles: float
    free_piles: float
    charging_power_kw: float
    occupancy_rate: float | None
    free_rate: float | None
    observed_rows: int
    expected_rows: int
    source: str
    note: str


# ==========================================================================
# /map/grid & /map/districts
# ==========================================================================
class MapStats(StrictModel):
    universe: int
    colored: int
    undefined: int
    zero: int


class MapGridResponse(StrictModel):
    dt: str
    slot: int
    mode: Literal["daily", "slot"]
    time_label: str
    metric: MapMetricRef
    points: list[list[float | str]]
    stats: MapStats


class MapDistrictItem(StrictModel):
    name: str
    value: float | None
    t: float | None
    display: str
    is_undefined: bool


class MapDistrictsResponse(StrictModel):
    dt: str
    slot: int
    mode: Literal["daily", "slot"]
    time_label: str
    metric: MetricRef
    items: list[MapDistrictItem]
    stats: MapStats


# ==========================================================================
# /grids/{grid_id}
# ==========================================================================
class HBaseGridLatest(StrictModel):
    row_key: str
    veh: float | None
    chg: float | None
    charge_load_sum: float | None
    station_load_sum: float | None
    pile_cnt: float | None
    xzq_name: str | None
    jd_name: str | None
    lon: float | None
    lat: float | None


class GridDetailResponse(StrictModel):
    grid_id: str
    xzq_name: str | None
    jd_name: str | None
    lon: float | None
    lat: float | None
    pile_cnt: int
    station_cnt: int
    capacity_kw: float
    pile_type_cnt: int
    energy_kwh: float
    avg_load_kw: float
    load_rate: float | None
    daily_vehicle_count: int
    daily_charging_vehicle_count: int
    avg_daily_traffic: float
    vehicle_pile_ratio: float | None
    gap_score: float | None
    demand_score: float | None
    supply_score: float | None
    idle_score: float | None
    gap_rank: int | None
    idle_rank: int | None
    hbase: HBaseGridLatest | None
    sources: list[str]
    hbase_status: Literal["ok", "unavailable", "not_found"]
    data_time: str


# ==========================================================================
# /streets/top & /streets/{code}
# ==========================================================================
class StreetTopItem(StrictModel):
    rank: int
    street_code: str
    street: str
    xzq_name: str
    value: float
    display: str
    pile_cnt: int
    load_rate: float | None
    energy_kwh: float
    load_peak_kw: float
    vehicle_count: int


class StreetScope(StrictModel):
    xzq: str | None
    label: str


class StreetsTopResponse(StrictModel):
    dt: str
    metric: MetricBrief
    scope: StreetScope
    total: int
    items: list[StreetTopItem]


class StreetDetailResponse(StrictModel):
    street_code: str
    street: str
    xzq_name: str
    grid_cnt: int
    pile_cnt: int
    capacity_kw: float
    energy_kwh: float
    load_peak_kw: float
    load_rate: float | None
    vehicle_count: int
    dt: str


# ==========================================================================
# /supply-demand & /supply-demand/formula
# ==========================================================================
class SupplyDemandItem(StrictModel):
    rank: int
    grid_id: str
    xzq_name: str
    jd_name: str
    lon: float
    lat: float
    pile_cnt: int
    capacity_kw: float
    load_rate: float | None
    avg_daily_traffic: float
    gap_score: float
    idle_score: float | None
    demand_score: float
    supply_score: float
    score: float | None
    traffic_norm: float
    charging_norm: float
    shortage_norm: float
    is_pile_grid: bool


class SupplyDemandSummary(StrictModel):
    limit: int
    top_n_no_pile: int
    top_n_avg_load_rate: float | None
    pool_count: int
    total_grids: int


class SupplyDemandResponse(StrictModel):
    dt: str
    direction: Literal["potential", "idle"]
    label: str
    total_grids: int
    total_scored: int
    eligible_count: int
    callout: str
    summary: SupplyDemandSummary
    items: list[SupplyDemandItem]


class ScoreFormulaBlock(StrictModel):
    name: str
    expression: str
    weights: dict[str, float]
    normalization: dict[str, str]


class DirectionRules(StrictModel):
    potential: str
    idle: str


class SupplyDemandFormulaResponse(StrictModel):
    version: str
    universe: str
    gap_score: ScoreFormulaBlock
    idle_score: ScoreFormulaBlock
    demand_score: ScoreFormulaBlock | None = None
    supply_score: ScoreFormulaBlock | None = None
    direction_rules: DirectionRules
    notes: list[str]


# ==========================================================================
# /quality
# ==========================================================================
class QualityOutage(StrictModel):
    pile_missing_min: float
    pile_missing_max: float
    power_missing_min: float
    power_missing_max: float
    peak_drop_pct: float
    peak_0907_kw: float
    peak_baseline_kw: float
    baseline_days: list[str]


class QualityMissingItem(StrictModel):
    side: Literal["vehicle", "pile", "power"]
    label: str
    rate: float
    normal_rate: float
    expected: int
    observed: int
    definition: str


class LoadVsPile(StrictModel):
    checked_rows: int
    matched_rows: int
    median_abs_diff_kw: float
    max_abs_diff_kw: float
    mismatch_gt_1kw: int


class StationGeCharge(StrictModel):
    violations: int
    checked_rows: int


class NightPv(StrictModel):
    violations: int
    definition: str


class QualityReconciliation(StrictModel):
    load_vs_pile: LoadVsPile
    station_ge_charge: StationGeCharge
    night_pv: NightPv


class Highlight(StrictModel):
    tone: Literal["bad", "info"]
    text: str


class QualityResponse(StrictModel):
    dt: str
    fault_window: FaultWindowLabeled
    outage: QualityOutage
    missing: list[QualityMissingItem]
    reconciliation: QualityReconciliation
    highlights: list[Highlight]
    sources: list[str]


# ==========================================================================
# /forecast
# ==========================================================================
class ForecastModelInfo(StrictModel):
    name: str
    formula: str
    description: str


class ForecastBaselineInfo(StrictModel):
    name: str
    description: str


class ForecastMetrics(StrictModel):
    wape: float
    mae_kw: float
    rmse_kw: float
    baseline_wape: float
    baseline_mae_kw: float
    baseline_rmse_kw: float
    wape_improvement_pp: float
    n_grid_slot: int
    n_baseline_pairs: int


class ForecastSlot(StrictModel):
    slot: int
    time: str
    actual_kw: float
    pred_kw: float
    baseline_kw: float | None
    lower_kw: float
    upper_kw: float
    is_fault_window: bool


class ForecastBand(StrictModel):
    method: str
    rmse_city_kw: float


class ForecastResponse(StrictModel):
    dt: str
    model: ForecastModelInfo
    baseline: ForecastBaselineInfo
    metrics: ForecastMetrics
    slots: list[ForecastSlot]
    band: ForecastBand
    note: str


__all__ = [
    "DailyTrendItem", "DailyTrendResponse", "Definition", "DirectionRules", "DistrictDetailResponse",
    "DistrictRankItem", "DistrictRankingResponse", "DistrictRankingSummary", "FaultWindow",
    "FaultWindowLabeled", "ForecastBand", "ForecastBaselineInfo", "ForecastMetrics", "ForecastModelInfo",
    "ForecastResponse", "ForecastSlot", "GridDetailResponse", "HBaseGridLatest", "HealthData",
    "HealthResponse", "HealthSources", "Highlight", "IntradayResponse", "IntradaySlot", "IntradaySummary",
    "KpiDefinition", "KpiItem", "KpisResponse", "LoadVsPile", "MapDistrictItem", "MapDistrictsResponse",
    "MapGridResponse", "MapMetricRef", "MapMetrics", "MapStats", "MetaData", "MetaResponse", "MetricBrief",
    "MetricRef", "NightPv", "OperatorShare", "PileTypeCallout", "PileTypeGroup", "PileTypeItem",
    "PileTypesResponse", "QualityMissingItem", "QualityOutage", "QualityReconciliation", "QualityResponse",
    "PileRuntimeResponse", "ScopeOut", "ScoreFormulaBlock", "SourceStatusOut", "StationGeCharge", "StatusShare", "StreetDetailResponse",
    "StreetScope", "StreetTopItem", "StreetsTopResponse", "StrictModel", "SupplyDemandFormulaResponse",
    "SupplyDemandItem", "SupplyDemandResponse", "SupplyDemandSummary", "SupplyStructureResponse",
    "SupplyStructureSummary", "YearShare",
]
