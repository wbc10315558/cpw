# CPW 大屏 API 契约 v1.0

> 基准地址（当前，2026-12-24 22:34 起）：公网 `http://116.63.111.56:8000/api/v1`；同一服务监听 `0.0.0.0:8000` 所有接口，Tailscale `http://100.64.0.1:8000/api/v1`、内网 `http://192.168.0.168:8000/api/v1`、本机 `http://127.0.0.1:8000/api/v1` 均可用。**UFW 已按用户要求停用、卸载并清理（当前无主机防火墙）；无登录/TLS；实测云侧防护未拦截 8085/3306 等后端端口（见 acceptance §7.4）；演示后应在云安全组或恢复主机防火墙收紧。**
> 所有接口只读；UTF-8 JSON；时间戳 ISO-8601（+08:00）。`/docs` 与 `/openapi.json` 由 FastAPI 自动提供。
> 除特别说明外，`dt` 缺省为 `2026-09-07`；非法 `dt` 返回 404，非法 `metric`/`direction`/`scope` 返回 422。
> 错误体统一为 `{"detail": "..."}`。未知网格 / 街道 / 区返回 404。

## 0. 约定与数据口径

- 数据日期范围：`2026-09-01` ~ `2026-09-07`；每天 96 个 15 分钟时段，`slot=1..96` 对应 `00:00–00:15` … `23:45–24:00`。
- `slot=0` 表示 **全天快照**（28,110 个网格）；`slot=1..96` 表示 **分时**（5,000 个有桩网格；缺测网格不参与着色）。
- 故障窗口：`2026-09-07` 的 `slot 69..80`（17:00–19:45）；时间轴 0..96 中 `slot=0` 与 1..96 对应。
- 日均负载率：`日充电量 / (全量装机容量 × 24h)`；全量装机容量为 `Σ dim_pile_info.rated_power_kw`。
- 日充电量：`Σ(charge_load) × 0.25`（`charge_load` 是 15 分钟瞬时功率 kW，×0.25 h 得 kWh），不插补缺测。
- 车桩比：`日车流（辆/日）/ 桩数`；无桩网格无定义（`null`），不参与着色。
- 日均车流：`avg_daily_traffic` = 7 天日车流总量 / 7（辆/日）；用于地图“日均车流”与缺口评分。
- 全量 vs 正常口径：KPI 主值使用 **全量**；副行同时声明 `正常` 口径，不混用。`正常` = `dim_pile_info.status='正常'`。
- 金额/数量格式化由后端返回 `display`，前端只做兜底；数值字段保持原始量纲。

## 1. `GET /health`

```json
{
  "status": "ok",
  "service": "cpw-dashboard-api",
  "version": "1.0.0",
  "server_time": "2026-12-24T16:00:00+08:00",
  "data": {
    "dt": "2026-09-07",
    "range_start": "2026-09-01",
    "range_end": "2026-09-07",
    "data_time": "2026-09-07 23:45:00",
    "updated_at": "2026-12-24T15:55:00+08:00"
  },
  "sources": {
    "hive": {"status": "up", "target": "192.168.0.168:10000", "latency_ms": 2.1},
    "hbase": {"status": "up", "target": "192.168.0.168:8085", "latency_ms": 5.2},
    "mysql": {"status": "up", "target": "192.168.0.168:3306", "latency_ms": 1.1}
  }
}
```

- `status`: 三者均 up 为 `ok`，否则 `degraded`；接口本身仍返回 200，超时 ≤1.5s。
- `.data.updated_at` 读取 `/data/cpw/state/run_meta.json`（流水线写入）；缺失时退回当前时间并保持 `degraded` 语义。
- `data_time` 为数据最大业务时间 `2026-09-07 23:45:00`。

## 2. `GET /meta`

返回指标目录、故障窗口与口径定义（前端用于渲染切换器和浮层）。

```json
{
  "data": {
    "dates": ["2026-09-01", "2026-09-07"],
    "latest_dt": "2026-09-07",
    "slots": 96,
    "fault_window": {"start_slot": 69, "end_slot": 80, "start_time": "17:00", "end_time": "19:45"}
  },
  "map_metrics": {
    "daily": [
      {"key": "energy", "label": "日充电量", "unit": "kWh"},
      {"key": "load_rate", "label": "平均负载率", "unit": "%"},
      {"key": "pile_cnt", "label": "桩数", "unit": "根"},
      {"key": "vehicle_pile_ratio", "label": "车桩比", "unit": "辆/根"},
      {"key": "traffic", "label": "日均车流", "unit": "辆/日"}
    ],
    "slot": [
      {"key": "charge_load", "label": "充电负荷", "unit": "kW"},
      {"key": "load_rate", "label": "负载率", "unit": "%"},
      {"key": "traffic", "label": "车流", "unit": "辆"}
    ]
  },
  "district_metrics": [
    {"key": "energy", "label": "日充电量", "unit": "kWh"},
    {"key": "avg_power", "label": "日均功率", "unit": "kW"},
    {"key": "load_rate", "label": "平均负载率", "unit": "%"},
    {"key": "piles", "label": "桩数", "unit": "根"},
    {"key": "vehicle_pile_ratio", "label": "车桩比", "unit": "辆/根"}
  ],
  "street_metrics": [
    {"key": "energy", "label": "日充电量", "unit": "kWh"},
    {"key": "peak_load", "label": "峰值负荷", "unit": "kW"},
    {"key": "pile_cnt", "label": "桩数", "unit": "根"},
    {"key": "vehicle_count", "label": "车次", "unit": "辆/日"}
  ],
  "definitions": {
    "kpi": {"title": "KPI 口径", "formula": "...", "source": "cpw_app.ads_kpi; cpw_dim.dim_pile_info", "note": "..."},
    "district_rank": {"title": "16 区排名", "formula": "...", "source": "...", "note": "..."},
    "pile_types": {"title": "桩型结构", "formula": "...", "source": "...", "note": "..."},
    "supply_structure": {"title": "供给侧结构", "formula": "...", "source": "...", "note": "..."},
    "map": {"title": "空间一张图", "formula": "...", "source": "...", "note": "..."},
    "street_top": {"title": "街道 Top10", "formula": "...", "source": "...", "note": "..."},
    "supply_demand": {"title": "供需匹配", "formula": "...", "source": "...", "note": "..."},
    "quality": {"title": "数据质量与口径", "formula": "...", "source": "...", "note": "..."},
    "intraday": {"title": "日内 96 点曲线", "formula": "...", "source": "...", "note": "..."},
    "weekly": {"title": "7 日趋势", "formula": "...", "source": "...", "note": "..."},
    "forecast": {"title": "负荷预测", "formula": "...", "source": "...", "note": "..."}
  }
}
```

`definitions` 的每个条目必须包含 `title/formula/source/note`，`source` 必须出现真实库表名（如 `cpw_ods.power_15min`、`cpw:grid_latest`、`cpw_app.ads_forecast`）。前端 `?` 浮层直接展示。

## 3. `GET /kpis?dt=2026-09-07`

```json
{
  "dt": "2026-09-07",
  "items": [
    {"key": "land_grids", "label": "陆域网格", "value": 28110, "display": "28,110", "unit": "格", "sub": "16 区 · 226 街道", "tone": "default", "definition": {"formula": "COUNT(*)", "source": "cpw_dim.dim_grid", "note": "..."}},
    {"key": "pile_grids", "label": "有桩网格", "value": 5000, "display": "5,000", "unit": "格", "sub": "占陆域网格 17.79%", "tone": "default", "definition": {}},
    {"key": "stations", "label": "充电站", "value": 11401, "display": "11,401", "unit": "座", "sub": "V2G 站 3,995 座", "tone": "default", "definition": {}},
    {"key": "piles", "label": "充电桩", "value": 56708, "display": "56,708", "unit": "根", "sub": "正常 54,987 根 · 96.97%", "tone": "default", "definition": {}},
    {"key": "capacity", "label": "装机容量", "value": 7176144, "display": "717.6 万", "unit": "kW", "sub": "正常 697.3 万 kW", "tone": "default", "definition": {}},
    {"key": "daily_energy", "label": "日充电量", "value": 2465487, "display": "246.5 万", "unit": "kWh", "sub": "2026-09-07 · 96 时段积分", "tone": "default", "definition": {}},
    {"key": "avg_load_rate", "label": "日均负载率", "value": 0.014316, "display": "1.43%", "unit": "%", "sub": "全量装机口径 · 峰值 3.46%", "tone": "warn", "definition": {}},
    {"key": "streets", "label": "街道/镇", "value": 226, "display": "226", "unit": "个", "sub": "16 个行政区", "tone": "default", "definition": {}}
  ]
}
```

- 固定 8 张、顺序固定；`value` 为原始数值（`avg_load_rate` 为 0–1 小数；其余按 `unit`）。
- `sub` 必须声明口径（尤其充电桩/装机容量的全量与正常口径）。
- 卡片值必须来自 `cpw_app.ads_kpi` 最新 dt 行，`definition` 来自后端注册表。
- `tone` ∈ `default|accent|warn|bad`；只有 `avg_load_rate` 建议 `warn`。

## 4. `GET /trends/daily`

```json
{
  "dt": "2026-09-07",
  "items": [
    {"dt": "2026-09-01", "weekday": "周二", "is_weekend": false, "is_fault_day": false,
     "energy_kwh": 2465487, "peak_load_kw": 142000.0, "avg_load_kw": 102000.0, "load_rate": 0.0143,
     "vehicle_count": 30000000, "charging_vehicle_count": 200000, "missing_rate": 0.017}
  ]
}
```

7 行，按 `dt` 升序。`is_weekend`：09-05/06 为 true；`is_fault_day`：09-07 为 true。

## 5. `GET /trends/intraday?scope=city&id=&dt=2026-09-07`

`scope` ∈ `city|district|street`；`district` 时 `id` 为区名（如 `黄浦区`）；`street` 时 `id` 为街道代码（如 `S001`）。非法/未知 → 422/404。

```json
{
  "scope": {"type": "city", "id": null, "label": "全市"},
  "dt": "2026-09-07",
  "fault_window": {"start_slot": 69, "end_slot": 80, "start_time": "17:00", "end_time": "19:45"},
  "slots": [
    {"slot": 1, "time": "00:00", "time_end": "00:15", "charge_load_kw": 60000.0, "vehicle_count": 800000,
     "charging_vehicle_count": 5000, "station_load_kw": 95000.0, "pv_gen_kw": 0.0, "is_fault_window": false}
  ],
  "summary": {"energy_kwh": 2465487, "peak_load_kw": 142000.0, "peak_slot": 72, "vehicle_count": 30000000, "charging_vehicle_count": 200000}
}
```

- 恰好 96 项；`slot` 1..96；`is_fault_window` 对 09-07 的 69..80 为 true，其余 false。
- `fault_window` 为**日期条件字段**：仅 `dt=2026-09-07` 返回 `{start_slot:69,end_slot:80,start_time:"17:00",end_time:"19:45"}`；其它业务日期返回 `null`（且全部 slot 的 `is_fault_window=false`）。前端仅在非空时绘制故障窗口阴影/标签；`/meta.data.fault_window` 仍是窗口配置，不表示所选日期存在故障。
- 数据来源：city → `ads_city_15min`；district → `ads_district_15min`；street → HBase `cpw:street_15min`，HBase 不可用时回落 `ads_street_15min` 并返回 `"source": "mysql-fallback"`，正常返回 `"source": "hbase"`（可选字段）。
- 市/区/街道曲线用于底部“日内 96 点曲线”；街道下钻必须走此接口（或 `/streets/{code}/intraday`，同构）。

## 6. `GET /streets/{code}/intraday?dt=2026-09-07`

与 `/trends/intraday?scope=street&id={code}` 同构；`scope.type="street"`。优先读取 HBase `cpw:street_15min`，失败回落 MySQL。必要字段：`slots`、`summary`、`fault_window`、`source`。未知 street code → 404。

## 7. `GET /districts/ranking?metric=energy&dt=2026-09-07`

`metric` ∈ `energy|avg_power|load_rate|piles|vehicle_pile_ratio`，缺省 `energy`。

```json
{
  "dt": "2026-09-07",
  "metric": {"key": "energy", "label": "日充电量", "unit": "kWh"},
  "items": [
    {"rank": 1, "name": "浦东新区", "value": 61234567.0, "display": "6,123.5 万", "share": 0.23,
     "xzq_name": "浦东新区", "grid_cnt": 5740, "pile_cnt": 12345, "capacity_kw": 1500000.0,
     "energy_kwh": 61234567.0, "avg_power_kw": 2551439.0, "load_rate": 0.017, "vehicle_pile_ratio": 2000.0,
     "vehicle_count": 30000000, "is_top3": true}
  ],
  "summary": {
    "suburban_areas": ["青浦区", "松江区", "奉贤区", "金山区", "崇明区"],
    "suburban_energy_share": 0.0042, "suburban_pile_share": 0.0958,
    "total_energy_kwh": 2465487, "total_piles": 56708
  }
}
```

- 16 项全部返回，按 `metric` 降序；`rank` 1..16；`display` 与 `metric` 对应（energy：万/亿；avg_power：万 kW；load_rate：%；piles：根；ratio：辆/根）。
- `is_top3` 表示前三；前三高亮但不用彩虹色。
- `share` 为占全市该指标总量的比例（仅 volume 指标有；ratio/load_rate 可为 null）。
- `summary.suburban_*` 来自最新 dt，用于左栏页脚（郊区 5 区：青浦、松江、奉贤、金山、崇明）。实测：郊区 5 区持有 **9.58% 的桩**，却只贡献 **0.42% 的日充电量**（不要写反；页脚应表达“桩 9.6% · 充电量 0.42%”）。

## 8. `GET /districts/{name}?dt=2026-09-07`

```json
{
  "name": "浦东新区", "dt": "2026-09-07",
  "grid_cnt": 5740, "street_cnt": 36, "pile_cnt": 12345, "station_cnt": 2500, "capacity_kw": 1500000.0,
  "energy_kwh": 61234567.0, "avg_power_kw": 2551439.0, "load_rate": 0.017,
  "vehicle_count": 30000000, "avg_daily_traffic": 25000000.0, "vehicle_pile_ratio": 2000.0,
  "sources": ["cpw_app.ads_district_daily", "cpw_dim.dim_street"]
}
```

未知区名 → 404。用于点选区排名/区划聚合后的详情浮层。

## 9. `GET /pile-types`

```json
{
  "total_piles": 56708,
  "total_capacity_kw": 7176144.0,
  "groups": [
    {"key": "ac", "label": "交流 AC", "pile_count": 23755, "pile_share": 0.419, "capacity_kw": 166285.0, "capacity_share": 0.023,
     "types": ["ac"]},
    {"key": "dc", "label": "直流 DC", "pile_count": 0, "pile_share": 0.0, "capacity_kw": 0.0, "capacity_share": 0.0, "types": ["dc_30", "dc_60", "dc_120", "dc_250", "dc_480", "dc_1k"]},
    {"key": "v2g", "label": "V2G", "pile_count": 0, "pile_share": 0.0, "capacity_kw": 0.0, "capacity_share": 0.0, "types": ["v2g_30", "v2g_60", "v2g_120"]},
    {"key": "unlimited", "label": "不限档", "pile_count": 0, "pile_share": 0.0, "capacity_kw": 0.0, "capacity_share": 0.0, "types": ["v2g_inf", "dc_inf"]}
  ],
  "items": [
    {"type": "ac", "label": "ac", "group": "ac", "rated_power_kw": 7, "sort_order": 1,
     "pile_count": 23755, "pile_share": 0.419, "capacity_kw": 166285.0, "capacity_share": 0.023}
  ],
  "callouts": [
    {"type": "ac", "label": "ac", "pile_share": 0.419, "capacity_share": 0.023},
    {"type": "dc_480", "label": "dc_480", "pile_share": 0.065, "capacity_share": 0.247}
  ]
}
```

- `groups` 固定 4 组，`items` 固定 12 条并按 `sort_order` 升序（按额定功率档：ac 7 → dc_30/v2g_30 30 → dc_60/v2g_60 60 → dc_120/v2g_120 120 → v2g_inf 150 → dc_250 250 → dc_480 480 → dc_inf 600 → dc_1k 1000；同档按 `type` 字典序）。
- 组映射：`ac={ac}`；`dc={dc_30,dc_60,dc_120,dc_250,dc_480,dc_1k}`；`v2g={v2g_30,v2g_60,v2g_120}`；`unlimited={v2g_inf,dc_inf}`。`v2g_inf` 归入不限档。
- `capacity_share` 用全量桩的额定功率之和（`SUM(rated_power_kw)`），不是“正常”口径。
- `callouts` 必须包含 `ac` 与 `dc_480`；前端需展示 12 类的数量/容量占比及两个 callout。

## 10. `GET /supply-structure`

```json
{
  "operators": [
    {"name": "国网电动", "pile_count": 9450, "share": 0.1667}
  ],
  "years": [
    {"year": 2019, "pile_count": 6930, "share": 0.1222}
  ],
  "statuses": [
    {"status": "正常", "pile_count": 54987, "share": 0.9696}
  ],
  "summary": {"operator_min_share": 0.16525, "operator_max_share": 0.16768, "operator_range_pp": 0.24,
              "year_min_share": 0.1222, "year_max_share": 0.1265, "year_range_pct": 0.43,
              "normal_share": 0.9696}
}
```

- `operators` 6 行（按份额降序）；`years` 8 行（2019–2026 升序）；`statuses` 4 行（正常/检修/离线/故障，按份额降序或固定顺序均可，前端按给定顺序）。
- `share` 为 0–1；`operator_range_pp` 为百分点（max-min 再 ×100）；`year_range_pct` 同为百分点。数值区间须如实反映数据，不做视觉夸大。实测投运年份占比 12.22%~12.65%，极差 **0.43pp**（任务书示例 3.52pp 在当前生成数据上不可复现；不得硬编码）。

## 11. `GET /map/grid?metric=energy&dt=2026-09-07&slot=0`

`slot=0`（或省略）为全天快照；`1..96` 为分时。`metric` 缺省：slot=0 → `energy`；slot>0 → `charge_load`。非法组合 → 422。
- 全天可用 metric：`energy|load_rate|pile_cnt|vehicle_pile_ratio|traffic`。
- 分时可用 metric：`charge_load|load_rate|traffic`。
- 分时支持全部 7 个业务日期（`dt=2026-09-01..2026-09-07`，`slot=1..96`）；无数据的 `dt`/`slot` → 404（由数据层返回，不再限制为 422）。`ads_grid_15min` 已扩展为 3,360,000 行（7×96×5,000）；`ads_grid_snapshot` 为 196,770 行（7×28,110）。
- 无定义值（无桩网格的 `load_rate`/`vehicle_pile_ratio`；分时缺测的 `charge_load`/`load_rate`/`traffic`）**不放进 points**，仅计入 `stats.undefined`；`energy`/`pile_cnt`/`traffic` 的 0 是有效值，必须保留并着最低色。

```json
{
  "dt": "2026-09-07", "slot": 0, "mode": "daily", "time_label": "全天快照",
  "metric": {
    "key": "energy", "label": "日充电量", "unit": "kWh", "format": "energy",
    "vmax": 123456.0, "scale": "sqrt", "decimals": 0,
    "zero_count": 23110, "undefined_count": 0, "universe": 28110
  },
  "points": [[121.49, 31.23, 0.42, 12345.0, "118_139"]],
  "stats": {"universe": 28110, "colored": 28110, "undefined": 0, "zero": 23110}
}
```

- 每个 point = `[lon, lat, t, raw_value, grid_id]`；`t = sqrt(min(raw,vmax)/vmax)`，0..1；`raw` 为原始值；`vmax` 为当前指标 p99 稳健上限。
- `points` 必须包含 universe（全天 28,110；分时 5,000）中所有有定义网格；`colored = len(points)`。
- `vmax` 在分时播放中固定为 **该 dt 该指标全 96 帧有效值的 p99**；切换时段不得改变图例刻度。
- `format` ∈ `energy|rate|ratio|count|traffic|power`；前端按此格式化 tooltip。
- 面积：全天 `energy` 单位 kWh；`load_rate` 为 0–1 小数（显示 %）；`vehicle_pile_ratio` 辆/根；`traffic` 辆/日；分时 `charge_load` kW、`load_rate` 0–1、`traffic` 辆/时段。
- 后端应对每 dt+slot+metric 缓存序列化结果；响应 ≤ 600KB（gzip 前）。

## 12. `GET /map/districts?metric=energy&dt=2026-09-07&slot=0`

与 `/map/grid` 同指标集合/规则，返回 16 个区聚合值（供区划聚合模式）。

```json
{
  "dt": "2026-09-07", "slot": 0, "mode": "daily", "time_label": "全天快照",
  "metric": {"key": "energy", "label": "日充电量", "unit": "kWh", "format": "energy", "vmax": 123456.0, "scale": "sqrt", "decimals": 0},
  "items": [{"name": "浦东新区", "value": 12345678.0, "t": 0.71, "display": "1,234.6 万", "is_undefined": false}],
  "stats": {"universe": 16, "colored": 16, "undefined": 0, "zero": 0}
}
```

- `value` 为区聚合原始值；`t` 按区级 p99 映射；区级 `load_rate = Σenergy / (Σcapacity × 24)`；区级车桩比 = Σ日车流 / Σ桩数；无桩区（若有）为 undefined，不参与着色。
- 前端在区划模式下用 `items` 驱动 ECharts map；点击区名 → 选中区。

## 13. `GET /grids/{grid_id}?dt=2026-09-07`

```json
{
  "grid_id": "118_139", "xzq_name": "黄浦区", "jd_name": "外滩街道", "lon": 121.49, "lat": 31.23,
  "pile_cnt": 30, "station_cnt": 3, "capacity_kw": 18000.0, "pile_type_cnt": 5,
  "energy_kwh": 25000.0, "avg_load_kw": 1041.7, "load_rate": 0.1098,
  "daily_vehicle_count": 35000, "daily_charging_vehicle_count": 1200,
  "avg_daily_traffic": 32000.0, "vehicle_pile_ratio": 1166.7,
  "gap_score": 67.9, "demand_score": 75.2, "supply_score": 30.0, "idle_score": 12.3,
  "gap_rank": 123, "idle_rank": 456,
  "hbase": {"row_key": "118_139", "veh": 35000.0, "chg": 1200.0, "charge_load_sum": 100000.0, "station_load_sum": 200000.0, "pile_cnt": 30.0,
            "xzq_name": "黄浦区", "jd_name": "外滩街道", "lon": 121.49, "lat": 31.23},
  "sources": ["cpw_app.ads_grid_snapshot", "cpw:grid_latest"], "hbase_status": "ok",
  "data_time": "2026-09-07 23:45:00"
}
```

- 数据主体来自 MySQL `ads_grid_snapshot`；`hbase` 通过 HBase REST 读取 `cpw:grid_latest` 行 `grid_id`（真实点查）。
- `dt` 缺省 `2026-09-07`；支持 `2026-09-01..2026-09-07` 历史日期。**历史日期仅返回 MySQL 快照**：`hbase=null`、`hbase_status="unavailable"`、`sources=["cpw_app.ads_grid_snapshot"]`，`hbase.*` 仍仅代表 09-07 基线。
- HBase 失败/无行：主体仍返回，`hbase=null`，`hbase_status="unavailable"|"not_found"`；主体不存在且 HBase 无行 → 404。
- 无桩网格：`load_rate=null`、`vehicle_pile_ratio=null`；其余字段（含 `gap_score`）存在。
- `hbase.*` 值还原为数字；`veh`/`chg` 为 09-07 全天汇总，`charge_load_sum`/`station_load_sum` 为 96 时段 kW 值之和（非 kWh）。

## 14. `GET /streets/top?metric=energy&dt=2026-09-07&xzq=&limit=10`

`metric` ∈ `energy|peak_load|pile_cnt|vehicle_count`，缺省 `energy`；`xzq` 可选区名；`limit` 1..50，缺省 10。

```json
{
  "dt": "2026-09-07",
  "metric": {"key": "energy", "label": "日充电量", "unit": "kWh"},
  "scope": {"xzq": null, "label": "全市"},
  "total": 226,
  "items": [
    {"rank": 1, "street_code": "S001", "street": "桃浦镇", "xzq_name": "普陀区", "value": 69000.0,
     "display": "6.9 万", "pile_cnt": 234, "load_rate": 0.02, "energy_kwh": 69000.0, "load_peak_kw": 5500.0, "vehicle_count": 200000}
  ]
}
```

- 排序：`metric` 降序，同分 `street_code` 升序；`total` 为过滤后街道总数（全市 226；指定区时为该区街道数）。
- `display` 按 metric 格式化（energy → 万/亿；power → 万 kW；pile → 根；vehicle → 万/亿 辆）。
- `xzq` 非法/不存在 → 422/404；不存在的区返回空列表更合适（200 items=[]）。

## 15. `GET /supply-demand?direction=potential&limit=5&dt=2026-09-07`

`direction` ∈ `potential|idle`；`limit` 1..50，缺省 5。

```json
{
  "dt": "2026-09-07", "direction": "potential", "label": "潜在需求",
  "total_grids": 28110, "total_scored": 28110, "eligible_count": 23110,
  "callout": "Top5 全部为无桩网格；按日均车流、充电需求与供给缺口综合排序。",
  "summary": {"limit": 5, "top_n_no_pile": 5, "top_n_avg_load_rate": null, "pool_count": 23110, "total_grids": 28110},
  "items": [
    {"rank": 1, "grid_id": "118_139", "xzq_name": "黄浦区", "jd_name": "外滩街道", "lon": 121.49, "lat": 31.23,
     "pile_cnt": 0, "capacity_kw": 0.0, "load_rate": null, "avg_daily_traffic": 50000.0,
     "gap_score": 78.6, "idle_score": null, "demand_score": 0.0, "supply_score": 0.0, "score": 78.6,
     "traffic_norm": 1.0, "charging_norm": 0.7, "shortage_norm": 1.0,
     "is_pile_grid": false}
  ]
}
```

- `potential`：`pile_cnt=0`，按 `gap_score` 降序（同分 traffic 降序）；`idle`：`pile_cnt>0`，按 `idle_score` 降序（同分 `load_rate` 升序）。
- `score` = 当前方向排序分（potential → gap_score，idle → idle_score）。`total_scored` 恒 28,110，`eligible_count` 为当前方向候选池大小（potential 23,110 / idle 5,000）。
- `callout` 由后端按实际返回结果生成（Top N 是否有桩、平均负载率等），不得写死与实际不符的结论。
- 榜单底层 `ads_grid_snapshot` 对全部 28,110 网格评分；`gap_score` 对全部网格有定义，`idle_score` 仅对有桩网格有定义。
- 点击行 → 前端切回网格模式、slot=0、选中该网格并打开详情。

## 16. `GET /supply-demand/formula`

返回评分公式、权重、归一化方式（前端“评分口径”展开层）。

```json
{
  "version": "1.0",
  "universe": "2026-09-07 全部 28,110 个网格",
  "gap_score": {
    "name": "缺口分", "expression": "gap_score = 100 × (0.45 × traffic_norm + 0.25 × charging_norm + 0.30 × shortage_norm)",
    "weights": {"traffic_norm": 0.45, "charging_norm": 0.25, "shortage_norm": 0.30},
    "normalization": {
      "traffic_norm": "clip((avg_daily_traffic - P5)/(P99 - P5), 0, 1)，P5/P99 取全部 28,110 网格",
      "charging_norm": "clip((avg_daily_charging_vehicles - P5)/(P99 - P5), 0, 1)，P5/P99 取全部 28,110 网格",
      "shortage_norm": "clip(1 - capacity_kw/P99(capacity_kw), 0, 1)，P99 取全部 28,110 网格；无桩网格 capacity=0 → 1"
    }
  },
  "idle_score": {
    "name": "闲置分", "expression": "idle_score = 100 × (0.55 × low_utilization + 0.20 × low_traffic + 0.25 × spare_capacity_scale)",
    "weights": {"low_utilization": 0.55, "low_traffic": 0.20, "spare_capacity_scale": 0.25},
    "normalization": {
      "low_utilization": "1 - clip((load_rate - P5)/(P95 - P5), 0, 1)，P5/P95 取 5,000 个有桩网格",
      "low_traffic": "1 - clip((avg_daily_traffic - P5)/(P95 - P5), 0, 1)，P5/P95 取全部 28,110 网格",
      "spare_capacity_scale": "clip(capacity_kw / P95(capacity_kw), 0, 1)，P95 取 5,000 个有桩网格"
    }
  },
  "direction_rules": {
    "potential": "pile_cnt = 0；按 gap_score 降序；同分按 avg_daily_traffic 降序",
    "idle": "pile_cnt > 0；按 idle_score 降序；同分按 load_rate 升序"
  },
  "notes": ["P5/P95/P99 采样本数据集线性插值分位数；评分是规划筛查信号，不等同于建站可行性结论。", "缺测行不插补进观测电量；缺口分使用 7 天日均车流以降低单日故障影响。"]
}
```

> 本公式为数据流水线 `ads_grid_snapshot` 的权威定义；后端公式端点与流水线实现必须一致。权重/归一化常数如调整，需同步更新 `data-pipeline`、`/formula` 与 `docs/metrics.md`。

## 17. `GET /quality`

```json
{
  "dt": "2026-09-07",
  "fault_window": {"start_slot": 69, "end_slot": 80, "start_time": "17:00", "end_time": "19:45", "label": "平台采集故障"},
  "outage": {"pile_missing_min": 0.1824, "pile_missing_max": 0.1862, "power_missing_min": 0.167805, "power_missing_max": 0.170153,
             "peak_drop_pct": 0.155738, "peak_0907_kw": 204550.6, "peak_baseline_kw": 242283.425, "baseline_days": ["2026-09-01", "2026-09-02", "2026-09-03", "2026-09-04"]},
  "missing": [
    {"side": "vehicle", "label": "车侧", "rate": 0.0, "normal_rate": 0.0, "expected": 0, "observed": 0, "definition": "有效 grid_id 的 网格×时段 覆盖率：1 - 实际网格时段数/(28,110×96)"},
    {"side": "pile", "label": "桩侧", "rate": 0.0, "normal_rate": 0.0, "expected": 480000, "observed": 458400, "definition": "1 - 实际行数/(5,000×96)，09-07 含故障窗口"},
    {"side": "power", "label": "网侧", "rate": 0.0, "normal_rate": 0.0, "expected": 2698560, "observed": 2606433, "definition": "1 - 实际行数/(28,110×96)，09-07 含故障窗口"}
  ],
  "reconciliation": {
    "load_vs_pile": {"checked_rows": 18555489, "matched_rows": 3216159, "median_abs_diff_kw": 0.0, "max_abs_diff_kw": 0.0, "mismatch_gt_1kw": 0},
    "station_ge_charge": {"violations": 0, "checked_rows": 18555489},
    "night_pv": {"violations": 0, "definition": "22:00–06:00 pv_gen>0 的行数"}
  },
  "highlights": [
    {"tone": "bad", "text": "slot 69–80 桩侧缺测 18.24%–18.62%、网侧缺测 16.78%–17.02%，覆盖晚高峰；09-07 观测峰值较前 4 个工作日均值低估 15.6%"},
    {"tone": "info", "text": "charge_load 为 15 分钟瞬时功率（kW）；日充电量 = Σ(charge_load)×0.25；与桩侧 Σ_p 对账中位差 0.000 kW"}
  ],
  "sources": ["cpw_ods.vehicle_15min", "cpw_ods.pile_15min", "cpw_ods.power_15min", "cpw_app.ads_data_quality"]
}
```

- 数值全部由 `ads_data_quality` 的指标键读取；`highlights` 由后端按实际值拼装，不得写死。`checked_rows` = 全部网侧观测行数（18,555,489）；`matched_rows` = 与桩侧同键可配对的样本数（实际值以 `ads_data_quality.recon_matched_rows` 为准）；`median_abs_diff_kw`/`max_abs_diff_kw`/`mismatch_gt_1kw` 在配对样本上计算。页面文案应写明“配对 X / 网侧 18,555,489 行”。
- `missing.rate` 为 09-07 全天口径；`normal_rate` 为 09-04（最近正常工作日）口径。
- `peak_drop_pct` 定义：`(前 4 个工作日峰值均值 − 09-07 峰值)/前 4 个工作日峰值均值`，工作日为 09-01..09-04。缺失/异常值不为此处重算。
- 故障窗口缺测率：`1 - 09-07 该 slot 观测行数/候选网格数`（桩侧 5,000；网侧 28,110），逐 slot 取 min/max。

## 18. `GET /forecast`

```json
{
  "dt": "2026-09-07",
  "model": {"name": "星期感知的历史同时段加权模型", "formula": "pred = Σ w_d × load_{g,d,slot} / Σ w_d，仅对工作日；权重 0.35/0.25/0.25/0.15（按日距由近到远）", "description": "..."},
  "baseline": {"name": "前一日同时段", "description": "09-06 同一 grid_id + slot 的 charge_load"},
  "metrics": {"wape": 0.0, "mae_kw": 0.0, "rmse_kw": 0.0, "baseline_wape": 0.0, "baseline_mae_kw": 0.0, "baseline_rmse_kw": 0.0,
              "wape_improvement_pp": 0.0, "n_grid_slot": 0, "n_baseline_pairs": 0},
  "slots": [
    {"slot": 1, "time": "00:00", "actual_kw": 0.0, "pred_kw": 0.0, "baseline_kw": 0.0, "lower_kw": 0.0, "upper_kw": 0.0, "is_fault_window": false}
  ],
  "band": {"method": "±1.28 × 城市级残差 RMSE", "rmse_city_kw": 0.0},
  "note": "WAPE/MAE/RMSE 在 5,000 有桩网格 × 96 时段的匹配样本上计算；气候化仅为误差诊断带，不是概率置信区间。"
}
```

- `slots` 96 项；只对 `actual_kw` 与 `pred_kw` 均非空的网格求和；`baseline_kw` 仅对基线可得的匹配样本求和（可能为 null）。
- `metrics` 在 `actual,pred` 均非空的网格-时段对计算：WAPE=Σ|pred−actual|/Σ actual；MAE=mean|pred−actual|；RMSE=sqrt(mean((pred−actual)²))；单位均为 kW/格·时段；`baseline_*` 在 `actual,pred,baseline` 三者均非空的同一批样本上计算，`n_baseline_pairs` 为样本数；`wape_improvement_pp=(baseline_wape-wape)*100`。
- 城市曲线 `actual_kw`/`pred_kw` 为同批匹配网格的逐 slot 求和；`lower_kw=pred_kw−1.28×rmse_city_kw`，`upper_kw=pred_kw+1.28×rmse_city_kw`，`rmse_city_kw=sqrt(mean((Σpred−Σactual)²))` 按 96 个 slot 计算。
- 数据来自 `cpw_app.ads_forecast`（每行一个 grid×slot；共 480,000 行候选，实际以表为准）。

## 19. `GET /streets/{code}`（可选但建议）

返回街道静态 + 最新日汇总，供下钻说明：
```json
{"street_code": "S001", "street": "桃浦镇", "xzq_name": "普陀区", "grid_cnt": 0, "pile_cnt": 0, "capacity_kw": 0.0,
 "energy_kwh": 0.0, "load_peak_kw": 0.0, "load_rate": 0.0, "vehicle_count": 0, "dt": "2026-09-07"}
```
未知 code → 404。

## 20. 数据表/口径映射（后端实现依据）

| 端点 | 主表 |
|---|---|
| `/kpis` | `cpw_app.ads_kpi` |
| `/trends/daily` | `cpw_app.ads_daily_trend` |
| `/trends/intraday` city/district | `cpw_app.ads_city_15min` / `ads_district_15min` |
| `/streets/{code}/intraday` | HBase `cpw:street_15min`（回落 `ads_street_15min`） |
| `/districts/ranking` | `cpw_app.ads_district_daily` + `dim_district` |
| `/districts/{name}` | `ads_district_daily` + `dim_street` |
| `/pile-types` | `ads_pile_type_stats` |
| `/supply-structure` | `ads_supply_structure` |
| `/map/grid` slot=0 | `ads_grid_snapshot` |
| `/map/grid` slot>0 | `ads_grid_15min` |
| `/map/districts` | 聚合 `ads_grid_snapshot` / `ads_grid_15min` |
| `/grids/{id}` | `ads_grid_snapshot` + HBase `cpw:grid_latest` |
| `/streets/top` | `ads_street_daily` + `dim_street` |
| `/supply-demand` | `ads_grid_snapshot` |
| `/quality` | `ads_data_quality` + `ads_daily_trend` |
| `/forecast` | `ads_forecast` |

## 21. 缓存、超时与容错（前端行为契约）

- 前端每个请求 `AbortController` 超时 6000ms（地图/播放帧 4000ms）；单接口失败不阻塞其它面板。
- 成功响应写入 `sessionStorage`（或内存 LRU）作为同会话缓存；失败时回落到缓存并计入顶栏“N 个接口回落”，无缓存则面板展示错误状态（禁止空白）。
- 首屏核心优先：`/health`、`/meta`、`/kpis`、`/map/grid?slot=0`、`/districts/ranking`；其余并行后台加载。
- 顶栏「数据时间」：所选日期为最新日时来自 `/health.data.data_time`；历史日期显示所选日期 `23:45:00`（业务日期切换，非实时）。`updated_at` 始终显示更新时间（真实流水线运行时间，不是浏览器当前时间）。
- 最终 Web 监听 `0.0.0.0:8000`（所有接口），**UFW 已卸载（无主机防火墙）**；公网 `116.63.111.56:8000`、Tailscale `100.64.0.1:8000`、内网 `192.168.0.168:8000`、回环 `127.0.0.1:8000` 均可达；`/docs`、`/openapi.json`、静态文件同源提供；不要引入外部 CDN/字体/瓦片。当前无登录/TLS，属临时公网演示状态；后端端口也实测公网可达，需云安全组/恢复主机防火墙收紧。

## 22. `GET /supply-structure/runtime?dt=2026-09-07&slot=72`（2026-12-25 新增，第 20 个端点）

桩侧分时运行观测（真实 `_t/_o/_f/_p` 汇总），用于供给侧结构面板的分时行。`slot=0` 为当日 96 个时段的等权均值 `granularity="day_mean"`；`slot=1..96` 为 15 分钟时段 `granularity="15min"`。缺数据 404，slot 越界 422，非法日期 404。

```json
{
  "dt": "2026-09-07", "slot": 72, "granularity": "15min", "time_label": "17:45–18:00",
  "total_piles": 45716.0, "occupied_piles": 17786.0, "free_piles": 27930.0,
  "charging_power_kw": 202092.8, "occupancy_rate": 0.389054, "free_rate": 0.610946,
  "observed_rows": 4073, "expected_rows": 5000,
  "source": "cpw_dwd.dwd_pile_15min.pile_t_sum/pile_o_sum/pile_f_sum/pile_p_sum",
  "note": "占用/空闲/总桩/充电功率为分时实测量；_f 是空闲不是故障。故障/离线/检修为 dim_pile_info.status 静态台账，不随时间变化。"
}
```

- `total_piles = Σ pile_t_sum`（有观测网格行合计，缺测不插补，故不等于静态全量 56,708；故障窗口会下降）；`occupied_piles = Σ pile_o_sum`、`free_piles = Σ pile_f_sum`、`charging_power_kw = Σ pile_p_sum`；`occupancy_rate=occupied/total`、`free_rate=free/total`；`observed_rows=COUNT(*)`。`slot=0` 各量为 96 个 slot 聚合值的等权均值，`observed_rows` 为当日合计。
- 源：Hive `05m_pile_ops_15min.sql` → `state/pile_ops_15min.json`（679 行 = 672 时段 + 7 日均）。**运营商/投运年份/正常·检修·离线·故障台账仍为静态，不随日期/时段变化；`_f` 为空闲，不是故障。**
