"""静态目录：指标元数据、口径定义、桩型分组、供需评分公式文案。

这些内容与 ``docs/api-contract.md`` / ``docs/data-model.md`` 对齐；数字阈值（权重、
分组、映射）集中在这里，便于与流水线/文档同步。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .config import Settings

# --------------------------------------------------------------------------
# 地域常量
# --------------------------------------------------------------------------
SUBURBAN_AREAS: list[str] = ["青浦区", "松江区", "奉贤区", "金山区", "崇明区"]
DISTRICT_COUNT = 16
STREET_COUNT = 226
GRID_COUNT = 28110
PILE_GRID_COUNT = 5000
SLOTS_PER_DAY = 96

# --------------------------------------------------------------------------
# 桩型分组（固定 4 组；v2g_inf 归入不限档）
# --------------------------------------------------------------------------
PILE_GROUPS: list[dict[str, Any]] = [
    {"key": "ac", "label": "交流 AC", "types": ["ac"]},
    {"key": "dc", "label": "直流 DC", "types": ["dc_30", "dc_60", "dc_120", "dc_250", "dc_480", "dc_1k"]},
    {"key": "v2g", "label": "V2G", "types": ["v2g_30", "v2g_60", "v2g_120"]},
    {"key": "unlimited", "label": "不限档", "types": ["v2g_inf", "dc_inf"]},
]
PILE_GROUP_BY_KEY: dict[str, dict[str, Any]] = {g["key"]: g for g in PILE_GROUPS}
PILE_GROUP_OF: dict[str, str] = {
    pile_type: group["key"] for group in PILE_GROUPS for pile_type in group["types"]
}
# 额定功率档升序（同档按 type 字典序）——与 dim_pile_type.sort_order 一致
PILE_TYPE_ORDER: list[str] = [
    "ac", "dc_30", "v2g_30", "dc_60", "v2g_60", "dc_120", "v2g_120",
    "v2g_inf", "dc_250", "dc_480", "dc_inf", "dc_1k",
]
PILE_TYPE_SORT: dict[str, int] = {pile_type: idx + 1 for idx, pile_type in enumerate(PILE_TYPE_ORDER)}
# 已知桩型额定功率（仅当 ads_pile_type_stats 缺行/缺字段时兜底展示）
PILE_RATED_KW: dict[str, int] = {
    "ac": 7, "dc_30": 30, "v2g_30": 30, "dc_60": 60, "v2g_60": 60,
    "dc_120": 120, "v2g_120": 120, "v2g_inf": 150, "dc_250": 250,
    "dc_480": 480, "dc_inf": 600, "dc_1k": 1000,
}
STATUS_ORDER: list[str] = ["正常", "检修", "离线", "故障"]
SUPPLY_YEARS: list[int] = list(range(2019, 2027))


# --------------------------------------------------------------------------
# 指标目录
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class MapMetricSpec:
    key: str
    label: str
    unit: str
    fmt: str
    decimals: int
    column: str
    undefined_when_null: bool = True


# 全天快照（ads_grid_snapshot）
MAP_DAILY: dict[str, MapMetricSpec] = {
    "energy": MapMetricSpec("energy", "日充电量", "kWh", "energy", 0, "energy_kwh"),
    "load_rate": MapMetricSpec("load_rate", "平均负载率", "%", "rate", 2, "load_rate"),
    "pile_cnt": MapMetricSpec("pile_cnt", "桩数", "根", "count", 0, "pile_cnt"),
    "vehicle_pile_ratio": MapMetricSpec("vehicle_pile_ratio", "车桩比", "辆/根", "ratio", 1, "vehicle_pile_ratio"),
    "traffic": MapMetricSpec("traffic", "日均车流", "辆/日", "traffic", 0, "avg_daily_traffic"),
}
# 分时（ads_grid_15min）
MAP_SLOT: dict[str, MapMetricSpec] = {
    "charge_load": MapMetricSpec("charge_load", "充电负荷", "kW", "power", 1, "charge_load_kw"),
    "load_rate": MapMetricSpec("load_rate", "负载率", "%", "rate", 2, "load_rate"),
    "traffic": MapMetricSpec("traffic", "车流", "辆", "traffic", 0, "vehicle_count"),
}
MAP_DAILY_DEFAULT = "energy"
MAP_SLOT_DEFAULT = "charge_load"

# 区排名指标（ads_district_daily）
DISTRICT_METRICS: dict[str, dict[str, str]] = {
    "energy": {"key": "energy", "label": "日充电量", "unit": "kWh"},
    "avg_power": {"key": "avg_power", "label": "日均功率", "unit": "kW"},
    "load_rate": {"key": "load_rate", "label": "平均负载率", "unit": "%"},
    "piles": {"key": "piles", "label": "桩数", "unit": "根"},
    "vehicle_pile_ratio": {"key": "vehicle_pile_ratio", "label": "车桩比", "unit": "辆/根"},
}
DISTRICT_METRIC_FIELD: dict[str, str] = {
    "energy": "energy_kwh",
    "avg_power": "avg_power_kw",
    "load_rate": "load_rate",
    "piles": "pile_cnt",
    "vehicle_pile_ratio": "vehicle_pile_ratio",
}
# 仅 volume 指标计算 share（占全市该指标总量比例）；比率类为 null
DISTRICT_SHARE_METRICS: set[str] = {"energy", "avg_power", "piles"}

# 街道 Top 指标（ads_street_daily）
STREET_METRICS: dict[str, dict[str, str]] = {
    "energy": {"key": "energy", "label": "日充电量", "unit": "kWh"},
    "peak_load": {"key": "peak_load", "label": "峰值负荷", "unit": "kW"},
    "pile_cnt": {"key": "pile_cnt", "label": "桩数", "unit": "根"},
    "vehicle_count": {"key": "vehicle_count", "label": "车次", "unit": "辆/日"},
}
STREET_METRIC_FIELD: dict[str, str] = {
    "energy": "energy_kwh",
    "peak_load": "load_peak_kw",
    "pile_cnt": "pile_cnt",
    "vehicle_count": "vehicle_count",
}

# 供需方向
SUPPLY_DEMAND_LABELS: dict[str, str] = {"potential": "潜在需求", "idle": "设施闲置"}


def _briefs(specs: dict[str, MapMetricSpec]) -> list[dict[str, str]]:
    return [{"key": s.key, "label": s.label, "unit": s.unit} for s in specs.values()]


def map_metrics_specs() -> tuple[list[MapMetricSpec], list[MapMetricSpec]]:
    """返回 (daily_specs, slot_specs)，供 /meta 与单测使用。"""
    return list(MAP_DAILY.values()), list(MAP_SLOT.values())


def meta_map_metrics() -> dict[str, list[dict[str, str]]]:
    return {"daily": _briefs(MAP_DAILY), "slot": _briefs(MAP_SLOT)}


def meta_district_metrics() -> list[dict[str, str]]:
    return [dict(item) for item in DISTRICT_METRICS.values()]


def meta_street_metrics() -> list[dict[str, str]]:
    return [dict(item) for item in STREET_METRICS.values()]


# --------------------------------------------------------------------------
# KPI 卡片定义（固定 8 张、顺序固定）
# --------------------------------------------------------------------------
KPI_CARDS: list[dict[str, str]] = [
    {"key": "land_grids", "label": "陆域网格", "unit": "格"},
    {"key": "pile_grids", "label": "有桩网格", "unit": "格"},
    {"key": "stations", "label": "充电站", "unit": "座"},
    {"key": "piles", "label": "充电桩", "unit": "根"},
    {"key": "capacity", "label": "装机容量", "unit": "kW"},
    {"key": "daily_energy", "label": "日充电量", "unit": "kWh"},
    {"key": "avg_load_rate", "label": "日均负载率", "unit": "%"},
    {"key": "streets", "label": "街道/镇", "unit": "个"},
]

KPI_DEFINITIONS: dict[str, dict[str, str]] = {
    "land_grids": {
        "formula": "COUNT(*)（dim_grid 全部陆域网格）",
        "source": "cpw_app.ads_kpi; cpw_dim.dim_grid",
        "note": "陆域 500m×500m 网格总数，含无桩网格；全部空间口径的分母。",
    },
    "pile_grids": {
        "formula": "COUNT(DISTINCT grid_id)（dim_pile_info 中至少 1 根桩的网格）",
        "source": "cpw_app.ads_kpi; cpw_dim.dim_pile_info; cpw_dim.dim_grid",
        "note": "有桩网格数；副行占比 = pile_grids / land_grids。分时地图与供需评分仅覆盖这些网格。",
    },
    "stations": {
        "formula": "COUNT(*)（dim_station_info）；V2G 站 = SUM(v2g_capable=1)",
        "source": "cpw_app.ads_kpi; cpw_dim.dim_station_info",
        "note": "充电站总数；副行 V2G 站数取自 dim_station_info.v2g_capable。",
    },
    "piles": {
        "formula": "COUNT(*)（全量）；COUNT(*) WHERE status='正常'（正常口径）",
        "source": "cpw_app.ads_kpi; cpw_dim.dim_pile_info",
        "note": "主值为全量桩数；副行同时声明正常口径（status='正常'）及占全量比例，两种口径不混用。",
    },
    "capacity": {
        "formula": "SUM(rated_power_kw)（全量桩）；SUM(rated_power_kw) WHERE status='正常'（正常口径）",
        "source": "cpw_app.ads_kpi; cpw_dim.dim_pile_info",
        "note": "全量装机容量 = 全部桩额定功率之和；副行正常口径为正常状态桩的额定功率之和，不使用“仅正常”替换主值。",
    },
    "daily_energy": {
        "formula": "SUM(charge_load) × 0.25 kWh（15 分钟瞬时功率对时间积分）",
        "source": "cpw_app.ads_kpi; cpw_app.ads_city_15min; cpw_ods.power_15min",
        "note": "按原始观测积分，缺测不插补、不剔除异常；charge_load 为 15 分钟瞬时功率（kW），×0.25h 得 kWh。",
    },
    "avg_load_rate": {
        "formula": "daily_energy_kwh / (capacity_total_kw × 24h)",
        "source": "cpw_app.ads_kpi; cpw_app.ads_daily_trend; cpw_dim.dim_pile_info",
        "note": "全量装机口径的日均负载率（0–1 小数）；分子为当日观测电量，分母为全量桩额定容量×24h；峰值瞬时负载率会显著高于日均。",
    },
    "streets": {
        "formula": "COUNT(*)（dim_street）",
        "source": "cpw_app.ads_kpi; cpw_dim.dim_street",
        "note": "街道/镇总数；street_code 按 (xzq_name, street) 升序生成 S001…S226，跨表一致。",
    },
}

# --------------------------------------------------------------------------
# /meta definitions（11 个条目，每个必须含 title/formula/source/note）
# --------------------------------------------------------------------------
META_DEFINITIONS: dict[str, dict[str, str]] = {
    "kpi": {
        "title": "KPI 口径",
        "formula": "日充电量 = Σ(charge_load)×0.25；日均负载率 = 日充电量/(全量装机容量×24h)；装机容量 = Σ dim_pile_info.rated_power_kw；桩数/容量主值为全量口径，副行声明正常口径（status='正常'）",
        "source": "cpw_app.ads_kpi; cpw_app.ads_daily_trend; cpw_dim.dim_pile_info; cpw_dim.dim_grid; cpw_dim.dim_street",
        "note": "KPI 主值使用全量口径；正常口径仅用于副行声明（正常桩数/正常容量及占比），两者不混用。",
    },
    "district_rank": {
        "title": "16 区排名",
        "formula": "按所选指标降序排序；share = 区指标值/全市该指标总量（仅 energy、avg_power、piles 等 volume 指标，load_rate 与车桩比为 null）；load_rate = energy_kwh/(capacity_kw×24)；车桩比 = vehicle_count/pile_cnt",
        "source": "cpw_app.ads_district_daily; cpw_dim.dim_district",
        "note": "16 区全部返回；前 3 名 is_top3=true（高亮但不使用彩虹色）；郊区 5 区：青浦、松江、奉贤、金山、崇明；无桩区 load_rate/车桩比为 null。",
    },
    "pile_types": {
        "title": "桩型结构",
        "formula": "pile_share = pile_count/Σpile_count；capacity_share = capacity_kw/Σcapacity_kw，容量 = Σ dim_pile_info.rated_power_kw（全量桩，非正常口径）",
        "source": "cpw_app.ads_pile_type_stats; cpw_dim.dim_pile_type; cpw_dim.dim_pile_info",
        "note": "12 类桩型按额定功率档升序（同档按 type 字典序）；组映射 ac={ac}、dc={dc_30…dc_1k}、v2g={v2g_30,v2g_60,v2g_120}、unlimited={v2g_inf,dc_inf}；callouts 固定包含 ac 与 dc_480。",
    },
    "supply_structure": {
        "title": "供给侧结构",
        "formula": "share = 该项桩数/Σ桩数；operator_range_pp = (max−min)×100；year_range_pct = (max−min)×100；normal_share = 正常状态桩数/Σ桩数",
        "source": "cpw_app.ads_supply_structure; cpw_dim.dim_operator; cpw_dim.dim_pile_info",
            "note": "运营商 6 行按份额降序、投运年份 8 行升序（2019–2026）、状态 4 行（正常/检修/离线/故障）；份额与极差如实返回，不做视觉夸大。桩状态是 dim_pile_info.status 静态台账（资产登记状态），源数据没有按日期/时段变化的故障、离线状态，故不随业务日期/时间轴变化；分时桩侧字段 _f 表示空闲、_o 表示占用，均不是故障/离线。",
    },
    "map": {
        "title": "空间一张图",
        "formula": "point = [lon, lat, t, raw, grid_id]；t = sqrt(min(raw, vmax)/vmax)；vmax 为当前指标 p99 稳健上限（日快照取该 dt 有定义值 p99；分时固定取该 dt 全 96 帧有定义值 p99）；无定义值不进入 points，仅计入 stats.undefined",
        "source": "cpw_app.ads_grid_snapshot; cpw_app.ads_grid_15min; cpw_dim.dim_grid; cpw:grid_latest; /data/cpw/state/map_scales.json",
        "note": "全天快照覆盖全部 28,110 个网格；分时仅覆盖 5,000 个有桩网格，缺测网格不参与着色；energy/pile_cnt/traffic 的 0 为有效值，保留并着最低色；区划聚合的 t 按 16 区聚合值 p99 映射；网格详情浮层的 HBase 字段来自 cpw:grid_latest 点查（失败仅降级该字段）。",
    },
    "street_top": {
        "title": "街道 Top10",
        "formula": "按 metric 降序，同分 street_code 升序；energy_kwh、load_peak_kw、pile_cnt、vehicle_count 取自 ads_street_daily；total 为过滤后街道总数",
        "source": "cpw_app.ads_street_daily; cpw_dim.dim_street",
        "note": "全市 226 个街道/镇；可选 xzq 过滤；limit 1..50（缺省 10）；load_rate 为 null 时如实返回。",
    },
    "supply_demand": {
        "title": "供需匹配",
            "formula": "gap_score = 100×(0.45×traffic_norm + 0.25×charging_norm + 0.30×shortage_norm)；idle_score = 100×(0.55×low_utilization + 0.20×low_traffic + 0.25×spare_capacity_scale)；完整公式见 /supply-demand/formula",
        "source": "cpw_app.ads_grid_snapshot; /data/cpw/state/score_meta.json",
        "note": "potential：pile_cnt=0 按 gap_score 降序（同分 avg_daily_traffic 降序）；idle：pile_cnt>0 按 idle_score 降序（同分 load_rate 升序）；gap_score 对全部 28,110 网格有定义，idle_score 仅对有桩网格有定义；评分是规划筛查信号，不等同于建站可行性结论。",
    },
    "quality": {
        "title": "数据质量与口径",
        "formula": "missing_rate = 1 − observed/expected；故障窗口缺测率 = 1 − 该 slot 观测行数/候选网格数（桩侧 5,000、网侧 28,110）逐 slot 取 min/max；peak_drop_pct = (前 4 个工作日峰值均值 − 09-07 峰值)/前 4 个工作日峰值均值",
        "source": "cpw_app.ads_data_quality; cpw_app.ads_daily_trend; cpw_ods.vehicle_15min; cpw_ods.pile_15min; cpw_ods.power_15min",
        "note": "质量数值全部取自 ads_data_quality 指标键；highlights 由后端按实际值动态拼装，不写死结论；故障窗口为 09-07 slot 69–80（17:00–19:45）；正常日缺测率取 09-04。",
    },
    "intraday": {
        "title": "日内 96 点曲线",
        "formula": "slot=1..96 对应 00:00–00:15 … 23:45–24:00；日电量 = Σ(charge_load_kw)×0.25；峰值 = max(charge_load_kw)；市级/区级取自 ads_city_15min / ads_district_15min，街道优先 HBase cpw:street_15min，失败回落 ads_street_15min",
        "source": "cpw_app.ads_city_15min; cpw_app.ads_district_15min; cpw:street_15min; cpw_app.ads_street_15min",
        "note": "恰好返回 96 项；故障窗口 09-07 slot 69–80 由 is_fault_window 标记；街道下钻返回 source（hbase / mysql-fallback）。",
    },
    "weekly": {
        "title": "7 日趋势",
        "formula": "7 行按 dt 升序；日充电量 = Σ(charge_load)×0.25；peak_load_kw = 当日逐 slot 全市 SUM(charge_load) 的最大值；avg_load_kw = 日电量/24；load_rate = 日电量/(全量装机容量×24h)；missing_rate = 网侧缺测率",
        "source": "cpw_app.ads_daily_trend; cpw_ods.power_15min",
        "note": "09-05、09-06 为周末（is_weekend=true），09-07 为故障日（is_fault_day=true）；故障日数据保留、不插补。",
    },
    "forecast": {
        "title": "负荷预测",
        "formula": "pred = Σ w_d × load_{g,d,slot} / Σ w_d，仅取 09-01..09-04 四个工作日中 actual 非空的日期，权重按日距由近到远 0.35/0.25/0.25/0.15；WAPE=Σ|pred−actual|/Σactual；MAE=mean|pred−actual|；RMSE=sqrt(mean((pred−actual)²))；baseline 为 09-06 同 grid_id+slot 的 charge_load",
        "source": "cpw_app.ads_forecast; cpw_app.ads_grid_15min",
        "note": "WAPE/MAE/RMSE 在 actual 与 pred 均非空的网格-时段对计算；baseline_* 在 actual、pred、baseline 三者均非空的同一批样本上计算；误差带 = ±1.28 × 城市级残差 RMSE，仅为误差诊断带，不是概率置信区间；不做缺测插补，不使用 09-07 当日信息。",
    },
}


# --------------------------------------------------------------------------
# /supply-demand/formula（与 docs/data-model.md 1.5 及流水线 ads_grid_snapshot 一致）
# --------------------------------------------------------------------------
def supply_demand_formula(settings: Settings, total_grids: int = GRID_COUNT) -> dict[str, Any]:
    return {
        "version": "1.0",
        "universe": f"{settings.latest_dt} 全部 {total_grids:,} 个网格",
        "gap_score": {
            "name": "缺口分",
            "expression": "gap_score = 100 × (0.45 × traffic_norm + 0.25 × charging_norm + 0.30 × shortage_norm)",
            "weights": {"traffic_norm": 0.45, "charging_norm": 0.25, "shortage_norm": 0.30},
            "normalization": {
                "traffic_norm": "clip((avg_daily_traffic - P5)/(P99 - P5), 0, 1)，P5/P99 取全部 28,110 网格",
                "charging_norm": "clip((avg_daily_charging_vehicles - P5)/(P99 - P5), 0, 1)，P5/P99 取全部 28,110 网格",
                "shortage_norm": "clip(1 - capacity_kw/P99(capacity_kw), 0, 1)，P99 取全部 28,110 网格；无桩网格 capacity=0 → 1",
            },
        },
        "idle_score": {
            "name": "闲置分",
            "expression": "idle_score = 100 × (0.55 × low_utilization + 0.20 × low_traffic + 0.25 × spare_capacity_scale)",
            "weights": {"low_utilization": 0.55, "low_traffic": 0.20, "spare_capacity_scale": 0.25},
            "normalization": {
                "low_utilization": "1 - clip((load_rate - P5)/(P95 - P5), 0, 1)，P5/P95 取 5,000 个有桩网格",
                "low_traffic": "1 - clip((avg_daily_traffic - P5)/(P95 - P5), 0, 1)，P5/P95 取全部 28,110 网格",
                "spare_capacity_scale": "clip(capacity_kw / P95(capacity_kw), 0, 1)，P95 取 5,000 个有桩网格；闲置容量越大得分越高",
            },
        },
        "demand_score": {
            "name": "需求分",
            "expression": "demand_score = 100 × (0.60 × traffic_norm + 0.40 × charging_norm)",
            "weights": {"traffic_norm": 0.60, "charging_norm": 0.40},
            "normalization": {
                "traffic_norm": "clip((avg_daily_traffic - P5)/(P99 - P5), 0, 1)，P5/P99 取全部 28,110 网格",
                "charging_norm": "clip((avg_daily_charging_vehicles - P5)/(P99 - P5), 0, 1)，P5/P99 取全部 28,110 网格",
            },
        },
        "supply_score": {
            "name": "供给分",
            "expression": "supply_score = 100 × clip(capacity_kw/capacity_p99, 0, 1)",
            "weights": {"capacity_kw": 1.0},
            "normalization": {
                "capacity": "clip(capacity_kw/P99(capacity_kw), 0, 1)，P99 取全部 28,110 网格",
            },
        },
        "direction_rules": {
            "potential": "pile_cnt = 0；按 gap_score 降序；同分按 avg_daily_traffic 降序",
            "idle": "pile_cnt > 0；按 idle_score 降序；同分按 load_rate 升序",
        },
        "notes": [
            "P5/P95/P99 采样本数据集线性插值分位数；评分是规划筛查信号，不等同于建站可行性结论。",
            "缺测行不插补进观测电量；缺口分使用 7 天日均车流以降低单日故障影响。",
        ],
    }


__all__ = [
    "DISTRICT_COUNT",
    "DISTRICT_METRICS",
    "DISTRICT_METRIC_FIELD",
    "DISTRICT_SHARE_METRICS",
    "GRID_COUNT",
    "KPI_CARDS",
    "KPI_DEFINITIONS",
    "MAP_DAILY",
    "MAP_DAILY_DEFAULT",
    "MAP_SLOT",
    "MAP_SLOT_DEFAULT",
    "META_DEFINITIONS",
    "PILE_GROUPS",
    "PILE_GROUP_BY_KEY",
    "PILE_GROUP_OF",
    "PILE_GRID_COUNT",
    "PILE_RATED_KW",
    "PILE_TYPE_ORDER",
    "PILE_TYPE_SORT",
    "SLOTS_PER_DAY",
    "STATUS_ORDER",
    "STREET_COUNT",
    "STREET_METRICS",
    "STREET_METRIC_FIELD",
    "SUBURBAN_AREAS",
    "SUPPLY_DEMAND_LABELS",
    "SUPPLY_YEARS",
    "MapMetricSpec",
    "map_metrics_specs",
    "meta_district_metrics",
    "meta_map_metrics",
    "meta_street_metrics",
    "supply_demand_formula",
]
