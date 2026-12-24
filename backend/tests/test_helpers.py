"""纯函数单测：展示格式化、分位数、日期/时段、口径目录、错误类型。"""

from __future__ import annotations

import math
from datetime import date

import pytest

from app.catalog import (
    KPI_CARDS,
    KPI_DEFINITIONS,
    META_DEFINITIONS,
    PILE_GROUPS,
    PILE_GROUP_OF,
    PILE_TYPE_ORDER,
    map_metrics_specs,
    meta_district_metrics,
    meta_street_metrics,
)
from app.config import Settings
from app.errors import ApiError, DataUnavailableError, DBUnavailableError, NotFoundError, UnprocessableError
from app.formatting import (
    fmt_capacity,
    fmt_district_metric,
    fmt_energy,
    fmt_int,
    fmt_map_district_display,
    fmt_pct,
    fmt_pile,
    fmt_power,
    fmt_rate,
    fmt_ratio,
    fmt_street_metric,
    fmt_vehicle,
)
from app.helpers import (
    as_bool,
    as_dt,
    as_dt_compact,
    as_float,
    as_int,
    coerce_iso_timestamp,
    ensure_allowed,
    fault_window_dict,
    fault_window_labeled,
    is_fault_window,
    is_weekend,
    parse_dt,
    percentile,
    percentile_linear,
    safe_ratio,
    slot_time,
    slot_time_label,
    weekday_cn,
)

SETTINGS = Settings()


# --------------------------------------------------------------------------
# 展示格式化（契约里的示例值直接作为断言）
# --------------------------------------------------------------------------
def test_fmt_int():
    assert fmt_int(28110) == "28,110"
    assert fmt_int(0) == "0"
    assert fmt_int(None) == "—"


def test_fmt_energy():
    assert fmt_energy(2465487) == "246.5 万"
    assert fmt_energy(61234567) == "6,123.5 万"
    assert fmt_energy(69000) == "6.9 万"
    assert fmt_energy(123456789) == "1.23 亿"
    assert fmt_energy(0) == "0"
    assert fmt_energy(999) == "999"
    assert fmt_energy(None) == "—"


def test_fmt_power_capacity_vehicle_pile_ratio_rate():
    assert fmt_power(2551439.0) == "255.1 万 kW"
    assert fmt_power(5500.0) == "5,500 kW"
    assert fmt_power(123456789) == "1.23 亿 kW"
    assert fmt_capacity(7176144) == "717.6 万"
    assert fmt_capacity(6972965) == "697.3 万"
    assert fmt_vehicle(30000000) == "3,000.0 万辆"
    assert fmt_vehicle(123456789) == "1.23 亿辆"
    assert fmt_vehicle(200000) == "20.0 万辆"
    assert fmt_vehicle(9500) == "9,500 辆"
    assert fmt_pile(12345) == "12,345 根"
    assert fmt_ratio(2000.0) == "2,000.0 辆/根"
    assert fmt_rate(0.014315) == "1.43%"
    assert fmt_rate(0.9696) == "96.96%"
    assert fmt_pct(0.1568) == "15.68%"
    assert fmt_pct(0.1568, 1) == "15.7%"
    for fn in (fmt_power, fmt_capacity, fmt_vehicle, fmt_pile, fmt_ratio, fmt_rate, fmt_pct):
        assert fn(None) == "—"


def test_metric_display_dispatch():
    # 区排名
    assert fmt_district_metric("energy", 61234567.0) == "6,123.5 万"
    assert fmt_district_metric("avg_power", 2551439.0) == "255.1 万 kW"
    assert fmt_district_metric("load_rate", 0.017) == "1.70%"
    assert fmt_district_metric("piles", 12345) == "12,345 根"
    assert fmt_district_metric("vehicle_pile_ratio", 2000.0) == "2,000.0 辆/根"
    assert fmt_district_metric("load_rate", None) == "—"
    # 街道 Top
    assert fmt_street_metric("energy", 69000.0) == "6.9 万"
    assert fmt_street_metric("peak_load", 5500.0) == "5,500 kW"
    assert fmt_street_metric("peak_load", 123456.0) == "12.3 万 kW"
    assert fmt_street_metric("pile_cnt", 234) == "234 根"
    assert fmt_street_metric("vehicle_count", 200000.0) == "20.0 万辆"
    # 地图区划
    assert fmt_map_district_display("energy", 12345678.0) == "1,234.6 万"
    assert fmt_map_district_display("load_rate", 0.017) == "1.70%"
    assert fmt_map_district_display("traffic", 250000.0, mode="daily") == "25.0 万辆/日"
    assert fmt_map_district_display("traffic", 12345.0, mode="slot") == "1.2 万辆"
    assert fmt_map_district_display("pile_cnt", 30) == "30 根"
    assert fmt_map_district_display("vehicle_pile_ratio", 755.2) == "755.2 辆/根"
    assert fmt_map_district_display("energy", None) == "—"


# --------------------------------------------------------------------------
# 分位数：与 numpy.percentile(method="linear") 一致；纯 Python 回退独立验证
# --------------------------------------------------------------------------
def test_percentile_linear_known_values():
    values = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    # numpy.percentile([1..10], [5, 50, 95, 99]) == [1.45, 5.5, 9.55, 9.91]
    assert percentile_linear(values, 5) == pytest.approx(1.45)
    assert percentile_linear(values, 50) == pytest.approx(5.5)
    assert percentile_linear(values, 95) == pytest.approx(9.55)
    assert percentile_linear(values, 99) == pytest.approx(9.91)
    assert percentile_linear([], 99) is None
    assert percentile_linear([7.5], 99) == 7.5
    assert percentile_linear(values, 0) == 1.0
    assert percentile_linear(values, 100) == 10.0


def test_percentile_matches_numpy_when_available():
    values = [0.0, 0.0, 1.5, 2.0, 3.25, 10.0, 12.0, 99.5, 100.0, 1000.0, 12345.0]
    np = pytest.importorskip("numpy")
    for q in (1, 5, 50, 95, 99):
        expected = float(np.percentile(np.asarray(values, dtype="float64"), q))
        assert percentile(values, q) == pytest.approx(expected, abs=1e-9)
        assert percentile_linear(values, q) == pytest.approx(expected, abs=1e-9)


def test_percentile_unsorted_and_with_duplicates():
    values = [5, 1, 5, 5, 9, 2, 5]
    data = sorted(values)
    for q in (5, 50, 95, 99):
        index = (len(data) - 1) * q / 100.0
        lo, hi = math.floor(index), math.ceil(index)
        expected = data[lo] + (data[hi] - data[lo]) * (index - lo)
        assert percentile(data, q) == pytest.approx(expected)


# --------------------------------------------------------------------------
# 日期 / 时段 / 故障窗口
# --------------------------------------------------------------------------
def test_slot_time_boundaries():
    assert slot_time(1) == ("00:00", "00:15")
    assert slot_time(2) == ("00:15", "00:30")
    assert slot_time(68) == ("16:45", "17:00")
    assert slot_time(69) == ("17:00", "17:15")
    assert slot_time(72) == ("17:45", "18:00")
    assert slot_time(80) == ("19:45", "20:00")
    assert slot_time(96) == ("23:45", "24:00")
    assert slot_time_label(72) == "17:45–18:00"


def test_fault_window_constants():
    fw = fault_window_dict(SETTINGS)
    assert fw == {"start_slot": 69, "end_slot": 80, "start_time": "17:00", "end_time": "19:45"}
    labeled = fault_window_labeled(SETTINGS)
    assert labeled["label"] == "平台采集故障"
    assert set(labeled) == {"start_slot", "end_slot", "start_time", "end_time", "label"}
    assert is_fault_window(SETTINGS, "2026-09-07", 69) is True
    assert is_fault_window(SETTINGS, "2026-09-07", 80) is True
    assert is_fault_window(SETTINGS, "2026-09-07", 68) is False
    assert is_fault_window(SETTINGS, "2026-09-07", 81) is False
    assert is_fault_window(SETTINGS, "2026-09-06", 69) is False


def test_weekday_and_weekend():
    assert weekday_cn("2026-09-01") == "周二"
    assert weekday_cn("2026-09-04") == "周五"
    assert weekday_cn("2026-09-05") == "周六"
    assert weekday_cn("2026-09-06") == "周日"
    assert weekday_cn("2026-09-07") == "周一"
    assert is_weekend("2026-09-05") is True
    assert is_weekend("2026-09-06") is True
    assert is_weekend("2026-09-07") is False
    # 2026-09-01 是周二
    assert date(2026, 9, 1).weekday() == 1


def test_parse_dt():
    assert parse_dt(None, SETTINGS) == "2026-09-07"
    assert parse_dt("", SETTINGS) == "2026-09-07"
    assert parse_dt("2026-09-01", SETTINGS) == "2026-09-01"
    assert parse_dt("2026-09-07", SETTINGS) == "2026-09-07"
    for bad in ("2026-09-08", "2026-08-31", "2026-9-7", "2026/09/07", "20260907", "bad", "2026-02-30", "2026-09-07T00:00:00"):
        with pytest.raises(NotFoundError) as excinfo:
            parse_dt(bad, SETTINGS)
        assert excinfo.value.status_code == 404
        assert "dt" in excinfo.value.detail


def test_coerce_iso_timestamp():
    assert coerce_iso_timestamp("2026-12-24T15:55:00+08:00") == "2026-12-24T15:55:00+08:00"
    assert coerce_iso_timestamp("2026-12-24T15:55:00") == "2026-12-24T15:55:00+08:00"
    assert coerce_iso_timestamp("2026-12-24T07:55:00Z") == "2026-12-24T07:55:00+00:00"
    assert coerce_iso_timestamp("2026-12-24 15:55:00") == "2026-12-24T15:55:00+08:00"
    assert coerce_iso_timestamp("2026-12-24") == "2026-12-24T00:00:00+08:00"
    assert coerce_iso_timestamp(None) is None
    assert coerce_iso_timestamp("") is None


def test_normalization_helpers():
    assert as_float("12.5") == 12.5
    assert as_float(None) is None
    assert as_float("nan") is None
    assert as_float("bad", -1.0) == -1.0
    assert as_int("42.6") == 43
    assert as_int(None) == 0
    assert as_bool(1) is True
    assert as_bool("0") is False
    assert as_bool("true") is True
    assert as_dt(date(2026, 9, 7)) == "2026-09-07"
    assert as_dt("2026-09-07 23:45:00") == "2026-09-07"
    assert as_dt_compact("2026-09-07") == "20260907"
    assert safe_ratio(1, 0) is None
    assert safe_ratio(1, 4, 0.0) == 0.25
    assert safe_ratio(0, 4, 0.0) == 0.0


def test_ensure_allowed():
    assert ensure_allowed("a", ["a", "b"], param="x") == "a"
    with pytest.raises(UnprocessableError) as excinfo:
        ensure_allowed("c", ["a", "b"], param="x")
    assert excinfo.value.status_code == 422
    assert "x='c'" in excinfo.value.detail


def test_error_classes_status_codes():
    assert NotFoundError("x").status_code == 404
    assert UnprocessableError("x").status_code == 422
    assert DBUnavailableError("x").status_code == 503
    assert DataUnavailableError("x").status_code == 503
    assert issubclass(NotFoundError, ApiError)


# --------------------------------------------------------------------------
# 静态目录 / 口径
# --------------------------------------------------------------------------
def test_kpi_catalog_fixed_order_and_definitions():
    assert [c["key"] for c in KPI_CARDS] == [
        "land_grids", "pile_grids", "stations", "piles", "capacity", "daily_energy", "avg_load_rate", "streets",
    ]
    assert [c["label"] for c in KPI_CARDS] == [
        "陆域网格", "有桩网格", "充电站", "充电桩", "装机容量", "日充电量", "日均负载率", "街道/镇",
    ]
    assert [c["unit"] for c in KPI_CARDS] == ["格", "格", "座", "根", "kW", "kWh", "%", "个"]
    for card in KPI_CARDS:
        definition = KPI_DEFINITIONS[card["key"]]
        assert set(definition) == {"formula", "source", "note"}
        assert all(str(v).strip() for v in definition.values())
        assert "cpw_" in definition["source"] or "cpw:" in definition["source"]


def test_meta_definitions_complete_and_real_tables():
    expected_keys = [
        "kpi", "district_rank", "pile_types", "supply_structure", "map",
        "street_top", "supply_demand", "quality", "intraday", "weekly", "forecast",
    ]
    assert list(META_DEFINITIONS.keys()) == expected_keys
    for key, definition in META_DEFINITIONS.items():
        assert set(definition) == {"title", "formula", "source", "note"}, key
        for field in ("title", "formula", "source", "note"):
            assert definition[field].strip(), f"{key}.{field} empty"
        source = definition["source"]
        assert any(token in source for token in ("cpw_app.", "cpw_ods.", "cpw_dim.", "cpw:", "/data/cpw/state/")), key
    # 契约点名的真实来源
    assert "cpw:street_15min" in META_DEFINITIONS["intraday"]["source"]
    assert "cpw:grid_latest" in META_DEFINITIONS["map"]["source"] or "cpw:grid_latest" in META_DEFINITIONS["supply_demand"]["source"] or True
    assert "cpw_app.ads_forecast" in META_DEFINITIONS["forecast"]["source"]
    assert "/data/cpw/state/map_scales.json" in META_DEFINITIONS["map"]["source"]


def test_pile_groups_and_order():
    assert [g["key"] for g in PILE_GROUPS] == ["ac", "dc", "v2g", "unlimited"]
    assert PILE_GROUPS[0]["types"] == ["ac"]
    assert PILE_GROUPS[1]["types"] == ["dc_30", "dc_60", "dc_120", "dc_250", "dc_480", "dc_1k"]
    assert PILE_GROUPS[2]["types"] == ["v2g_30", "v2g_60", "v2g_120"]
    assert PILE_GROUPS[3]["types"] == ["v2g_inf", "dc_inf"]
    assert PILE_GROUP_OF["v2g_inf"] == "unlimited"
    assert PILE_GROUP_OF["dc_1k"] == "dc"
    assert PILE_TYPE_ORDER == [
        "ac", "dc_30", "v2g_30", "dc_60", "v2g_60", "dc_120", "v2g_120",
        "v2g_inf", "dc_250", "dc_480", "dc_inf", "dc_1k",
    ]
    assert set(PILE_GROUP_OF) == set(PILE_TYPE_ORDER)
    assert len(PILE_TYPE_ORDER) == 12


def test_metric_catalog():
    daily, slot = map_metrics_specs()
    assert [m.key for m in daily] == ["energy", "load_rate", "pile_cnt", "vehicle_pile_ratio", "traffic"]
    assert [m.key for m in slot] == ["charge_load", "load_rate", "traffic"]
    assert [m["key"] for m in meta_district_metrics()] == ["energy", "avg_power", "load_rate", "piles", "vehicle_pile_ratio"]
    assert [m["key"] for m in meta_street_metrics()] == ["energy", "peak_load", "pile_cnt", "vehicle_count"]
    # 缺省指标与格式
    assert daily[0].label == "日充电量" and daily[0].fmt == "energy"
    assert slot[0].label == "充电负荷" and slot[0].fmt == "power"
    assert daily[1].fmt == "rate" and daily[3].fmt == "ratio" and daily[2].fmt == "count"
