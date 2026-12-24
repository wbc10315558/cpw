# CPW 大屏 · 指标口径与实值（Metrics）v1.1

> 数据范围：2026-09-01 ~ 2026-09-07（7 天，每天 96 个 15 分钟时段，`slot=1..96`）。最新 dt：**2026-09-07**。数据时间：`2026-09-07 23:45:00`。
> 权威实现：`data-pipeline/sql/hive/*.sql` + `data-pipeline/scripts/{score_and_format,forecast,quality}.py`；服务表 `cpw_app`（20 表）；校验：`data-pipeline/reports/validation.md`（**274 项检查 / 0 失败**）。
> 本文件所有数字均为当前数据（seed 20260905）**实测值**，不是任务书/契约示例值；与任务书示例不一致处见 §12。

## 1. 通用口径

- **时间**：`slot` 1..96；`slot=1` = 00:00–00:15 … `slot=96` = 23:45–24:00。`time_str=HH:MM` 为时段起点。`slot=0` 仅用于地图“全天快照”。
- **故障窗口**：仅 2026-09-07，`slot 69..80`（17:00–19:45，含端点）。`is_fault_window=1` 当且仅当 `dt=2026-09-07 AND slot BETWEEN 69 AND 80`。其它日期恒 0；`slot=0` 无故障标记。
- **日充电量 / 能量**：`energy_kwh = Σ charge_load × 0.25`（`charge_load` 为 15 分钟瞬时功率 kW，×0.25h → kWh）。**不插补缺测**；按原始观测（**含负功率与 ×10 异常放大脏值，不剔除**，城市/区/网格/街道一致）。
- **日均负载率**：`load_rate = energy_kwh / (capacity_kw × 24)`，容量为**全量**桩 `SUM(dim_pile_info.rated_power_kw)` = 7,176,144 kW；无容量 → NULL。KPI 主值用全量口径。
- **正常口径**：`dim_pile_info.status='正常'`（54,987 根；容量 6,972,965 kW）。
- **车流口径（清洗 DWD）**：城市/区/街道/网格 MySQL 聚合均使用 `dwd_vehicle_15min` = 有效 `grid_id`（剔除坏 grid 14,457 行）+ 8 列完全重复去重（剔除 14,445 行）；09-07 clean 42,798,841 辆（charging 965,207）。`vehicle_count` 为 `SUM(num_vehicle)`，`charging_vehicle_count` 为 `SUM(num_vehicle_c)`。
- **HBase 基线**：`cpw:street_15min`、`cpw:street_daily`、`cpw:grid_latest` 按 data-model §2 取导出 CSV 原始有效网格口径（车侧含 2,079 条重复行，09-07 42,815,050 辆，比 clean 多 16,209 辆 / +0.038%）；电量/负荷与 clean 完全一致；仅在 `/streets/{code}/intraday` 的 HBase 返回值中体现，见 §11。
- **街道码**：按 `(xzq_name, jd_name)` Unicode 升序 → `S001..S226`；`dim_street` 为唯一权威（HBase 导出 CSV 原 `street_id=STxxxxx` 随机值弃用）。`pile_cnt` 静态 = 该街道桩数（Σ=56,708）。
- **“日均车流”**：`avg_daily_traffic = 7 天日车流总量 / 7`（按日先聚合再均摊；缺测不补）。`vehicle_pile_ratio = vehicle_count / pile_cnt`（无桩 → NULL）。
- **数据日期与星期**：09-01 周二 … 09-07 周一；`is_weekend` = 09-05/09-06；`is_fault_day` = 09-07。

## 2. KPI（`GET /kpis`，`cpw_app.ads_kpi` 最新行）

| # | key | 标签 | 实值（2026-09-07） | 口径 / 公式 | 来源 |
|---:|---|---|---:|---|---|
| 1 | land_grids | 陆域网格 | **28,110** | `COUNT(dim_grid)`；16 区、226 街道、357 大网格 | `dim_grid` |
| 2 | pile_grids | 有桩网格 | **5,000** | `COUNT(DISTINCT dim_pile_info.grid_id)`（= `dim_pile_profile` 网格数） | `dim_pile_info` |
| 3 | stations | 充电站 | **11,401** | `COUNT(dim_station_info)`；V2G 站 3,995 座 | `dim_station_info` |
| 4 | piles | 充电桩 | **56,708** | `COUNT(dim_pile_info)`；正常 54,987（96.965%） | `dim_pile_info` |
| 5 | capacity | 装机容量 | **7,176,144 kW** | 全量 `SUM(rated_power_kw)`；正常口径 6,972,965 kW；正常占比 97.17% | `dim_pile_info` |
| 6 | daily_energy | 日充电量 | **2,465,487.45 kWh** | 09-07 `Σ charge_load × 0.25`（原始观测，不插补） | `ads_kpi` ← `dws_kpi` |
| 7 | avg_load_rate | 日均负载率 | **0.0143152985**（1.43%） | `2,465,487.45 / (7,176,144 × 24)` = 2,465,487.45/172,227,456；tone=warn | `ads_kpi` |
| 8 | streets | 街道/镇 | **226** | `COUNT(dim_street)`；16 个行政区 | `dim_street` |

- KPI 其余列：`vehicles_total=42,798,841`；`charging_vehicles_total=965,207`；`vehicle_rows=5,207,190`、`pile_rows=458,400`、`power_rows=2,606,433`（09-07 ODS 原始行数）。`ads_kpi` 共 7 行（每日一行；`daily_energy_kwh`、`avg_load_rate`、`vehicles_total` 为当日；静态计数/容量每日相同）。
- `GET /kpis` 的 `sub`：`piles` → “正常 54,987 根 · 96.97%”（实测 54,987/56,708 = 96.96515%，四舍五入到 2 位为 **96.97%**；`/supply-structure` 的 `normal_share` 返回 0.969652，百分比展示为 96.97%，两者一致；任务书按截断写作 96.96%）；`capacity` → “正常 697.3 万 kW”。

## 3. 7 日趋势（`GET /trends/daily`，`ads_daily_trend`）

| dt | 星期 | 周末 | 故障日 | energy_kwh | peak_load_kw | peak_slot | avg_load_kw | load_rate | vehicle_count | charging_vehicle_count | missing_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2026-09-01 | 周二 | 0 | 0 | 2,566,769.075 | 239,976.1 | 73 | 106,948.71 | 0.014903 | 43,003,267 | 968,994 | 0.01496354 |
| 2026-09-02 | 周三 | 0 | 0 | 2,569,595.975 | 240,740.4 | 73 | 107,066.50 | 0.014920 | 42,934,533 | 967,198 | 0.01486830 |
| 2026-09-03 | 周四 | 0 | 0 | 2,545,088.125 | 245,745.9 | 74 | 106,045.34 | 0.014777 | 42,783,564 | 962,551 | 0.01494501 |
| 2026-09-04 | 周五 | 0 | 0 | 2,565,085.600 | 242,671.3 | 74 | 106,878.57 | 0.014894 | 42,874,630 | 968,468 | 0.01495650 |
| 2026-09-05 | 周六 | 1 | 0 | 2,100,236.150 | 205,379.0 | 72 | 87,509.84 | 0.012195 | 36,591,992 | 803,270 | 0.01503802 |
| 2026-09-06 | 周日 | 1 | 0 | 2,089,761.450 | 204,097.5 | 75 | 87,073.39 | 0.012134 | 36,403,230 | 794,742 | 0.01501875 |
| 2026-09-07 | 周一 | 0 | 1 | **2,465,487.450** | **204,550.6** | **72** | 102,728.64 | **0.014315** | **42,798,841** | **965,207** | **0.03413932** |

- `energy_kwh = Σ_slot charge_load_kw × 0.25`；`peak_load_kw = MAX_slot Σ_grid charge_load`；`peak_slot` 取峰值最小 slot（并列取小）；`avg_load_kw = energy_kwh/24 = mean_slot Σ charge_load`；`load_rate = energy_kwh/(7,176,144×24)`；`missing_rate = 1 - power_rows/(28,110×96)`。
- `ads_kpi.daily_energy_kwh` 为 `DECIMAL(16,2)`（如 2,566,769.08），与 `ads_daily_trend.energy_kwh` 的 DOUBLE 差 ≤0.005，属存储舍入。
- 09-07 为故障日：晚高峰 17:00–19:45 采集故障，网侧少 15% 左右观测，峰值/电量被低估，见 §10。

## 4. 分时曲线（`GET /trends/intraday`）

- **city** → `ads_city_15min`（672 行 = 7×96）：`charge_load_kw=Σ dwd_power.charge_load`；`station_load_kw=Σ station_load`；`pv_gen_kw=Σ pv_gen`；`vehicle_count=Σ dwd_vehicle.num_vehicle`（clean）；`charging_vehicle_count=Σ num_vehicle_c`（clean）；`time_str` 由 `dim_slot` 给出；`is_fault_window` 规则见 §1。
  - 校验：Σ_slot charge_load×0.25 = 日 energy；Σ vehicle = 日 vehicle_count；Σ charging = 日 charging_vehicle_count；峰值为 `ads_daily_trend.peak_load_kw/peak_slot`；`station_load >= charge_load` 全 672 行成立；夜间（slot 89..96、1..24）pv=0；故障窗口恰好 12 行。
- **district** → `ads_district_15min`（10,752 行 = 7×96×16）：由 `dws_street_15min` 按 `dt,slot,xzq_name` 求和（`pile_cnt` 不求和）；与 `ads_city_15min` 逐 slot 的 charge_load/station_load/pv/vehicle/charging 完全一致（误差 ≤1e-3 kW / ≤1e-6 辆）。
- **street** → HBase `cpw:street_15min`（优先）或 MySQL `ads_street_15min` 回落。`ads_street_15min`（151,872 行 = 7×96×226，全量零填充）：
  `vehicle_count←Σ clean num_vehicle`；`charging_vehicle_count←Σ clean num_vehicle_c`；`charge_load_kw/station_load_kw/pv_gen_kw←Σ 原始 power`；`pile_cnt` 静态；`pile_occupied=ROUND(charge_load_kw/30,1)`（30kW/桩近似）；`is_fault_window` 同规则。
  - 逐 dt、slot 的 Σ charge_load 与 city 一致（≤1e-3）；Σ vehicle 与 city 一致；station/pv 只覆盖有桩网格故 ≤ city（非桩网格也有台区/光伏/车流），不做相等断言。
- 时段语义：`slot=0` 全天快照（仅地图）；`slot=1..96` 分时（5,000 有桩网格）。

## 5. 区/街道指标

**区（`ads_district_daily`，112 行 = 16×7）**：`energy_kwh = Σ 区全部 power 行 charge_load × 0.25`（原始、不 rounding）；`avg_power_kw = energy_kwh/24`；`load_rate = energy_kwh/(capacity_kw×24)`；`vehicle_count/charging_vehicle_count` = 当日 Σ 街道 clean 车流；`avg_daily_traffic = 7 日车流均值`；`vehicle_pile_ratio = vehicle_count/pile_cnt`（无桩 NULL）；`grid_cnt/street_cnt/pile_cnt/station_cnt/capacity_kw` 为静态（来自 `dim_district` / `dim_pile_info` / `dim_station_info`，经 2026-12-24 服务层修正，见 §11）。
- 守恒：Σ区 pile=56,708、station=11,401、grid=28,110、street=226；Σ区 energy=全市 energy；Σ区 vehicle=全市 clean 车流（逐日，误差 0）。

**街道（`ads_street_daily`，1,582 行 = 226×7；`ads_street_15min` 151,872 行）**：
- `vehicle_count/charging_vehicle_count/avg_daily_traffic` 同 clean 口径（由 `dws_street_15min` 聚合）；`capacity_kw` = 该街道全量桩容量；`load_rate = energy_kwh/(capacity_kw×24)`（无容量 NULL）；`vehicle_pile_ratio = vehicle_count/pile_cnt`（无桩 NULL）；`pile_cnt` = 静态桩数。
- `energy_kwh`：**MySQL 最终值 = `SUM(ads_street_15min.charge_load_kw)*0.25`（不四舍五入）**，`load_rate` 随之重算 — 经 lead 同意于 2026-12-24 修正（`remote/fix_street_energy.sh`），使 Σ街道=Σ区=全市（误差 <1e-6）。Hive `dws_street_daily.energy_kwh` 原按街×日 ROUND(…,1) 舍入、Σ街道最大偏差 1.20 kWh（>数据模型 ±1），已弃用于服务表；HBase/CSV 导出保留 0.1 kWh 舍入的原始基线（每街·日差 ≤0.05 kWh）。
- 2026-09-07 街道 Top5（energy）：S074 桃浦镇 普陀区 70,192.02 kWh；S091 长海路街道 杨浦区 70,058.35；S174 新泾镇 长宁区 62,874.40；S089 殷行街道 杨浦区 58,089.98；S084 定海路街道 杨浦区 55,026.60。
- 2026-09-07 区 Top5（energy）：杨浦区 392,410.67；浦东新区 366,101.82；徐汇区 344,831.50；普陀区 307,903.80；静安区 243,160.22 kWh。郊区 5 区（青浦/松江/奉贤/金山/崇明）合计 10,412.58 kWh，占全市 0.42%（供 `/districts/ranking.summary` 用；桩数合计 5,433 根，占 9.58%）。

## 6. 结构指标

**桩型（`GET /pile-types`，`ads_pile_type_stats`，12 行按 `sort_order`）** — 容量按全量桩 `SUM(rated_power_kw)`：

| sort | type | group | kW | pile_count | pile_share | capacity_kw | capacity_share |
|---:|---|---|---:|---:|---:|---:|---:|
| 1 | ac | ac | 7 | 23,772 | 41.920% | 166,404 | 2.319% |
| 2 | dc_30 | dc | 30 | 3,366 | 5.936% | 100,980 | 1.407% |
| 3 | v2g_30 | v2g | 30 | 757 | 1.335% | 22,710 | 0.316% |
| 4 | dc_60 | dc | 60 | 6,455 | 11.383% | 387,300 | 5.397% |
| 5 | v2g_60 | v2g | 60 | 789 | 1.391% | 47,340 | 0.660% |
| 6 | dc_120 | dc | 120 | 7,714 | 13.603% | 925,680 | 12.899% |
| 7 | v2g_120 | v2g | 120 | 1,078 | 1.901% | 129,360 | 1.803% |
| 8 | v2g_inf | unlimited | 150 | 536 | 0.945% | 80,400 | 1.120% |
| 9 | dc_250 | dc | 250 | 6,337 | 11.175% | 1,584,250 | 22.077% |
| 10 | dc_480 | dc | 480 | 3,689 | 6.505% | 1,770,720 | 24.675% |
| 11 | dc_inf | unlimited | 600 | 635 | 1.120% | 381,000 | 5.309% |
| 12 | dc_1k | dc | 1000 | 1,580 | 2.786% | 1,580,000 | 22.017% |

- 分组固定 4 组：ac {ac}；dc {dc_30,dc_60,dc_120,dc_250,dc_480,dc_1k}；v2g {v2g_30,v2g_60,v2g_120}；unlimited {v2g_inf,dc_inf}。`v2g_inf` 归 unlimited。
- Σ pile_count=56,708；Σ capacity_kw=7,176,144；share 合计=1。callouts 必含 `ac`（41.92% / 2.32%）与 `dc_480`（6.51% / 24.68%）。`/pile-types` 的 `groups` 由上述 items 聚合。

**供给侧（`GET /supply-structure`，`ads_supply_structure`，18 行）** — share = count/56,708：

| dimension | item | pile_count | share |
|---|---|---:|---:|
| operator | 云快充 | 9,509 | 16.768% |
| operator | 特来电 | 9,485 | 16.726% |
| operator | 蔚来的 | 9,474 | 16.707% |
| operator | 星星充电 | 9,459 | 16.680% |
| operator | 国网电动 | 9,410 | 16.594% |
| operator | 小桔充电 | 9,371 | 16.525% |
| status | 正常 | 54,987 | 96.965% |
| status | 检修 | 572 | 1.009% |
| status | 离线 | 562 | 0.991% |
| status | 故障 | 587 | 1.035% |
| year | 2019 | 6,930 | 12.220% |
| year | 2020 | 7,055 | 12.441% |
| year | 2021 | 7,114 | 12.545% |
| year | 2022 | 7,060 | 12.450% |
| year | 2023 | 7,134 | 12.580% |
| year | 2024 | 7,174 | 12.651% |
| year | 2025 | 7,114 | 12.545% |
| year | 2026 | 7,127 | 12.568% |

- `operator_range_pp = (max-min)×100 = (0.167684-0.165250)×100 = 0.2434 pp`；`year_range_pct = (0.126508-0.122205)×100 = 0.4303 pp`；`normal_share = 0.969652`。
- **注意**：`year_range_pct` 实测 **0.43 pp**（容量份额区间约 0.72 pp），任务书 L3 的 11.68%–15.20% / 3.52pp 在给定数据上不可复现（`6930..7174` 是桩数 min/max，不是份额）；`/supply-structure` 返回真实值，不硬编码。`operator_range_pp` 0.24pp、`normal_share` 96.96% 与任务书一致（96.9647% 四舍五入为 96.96%；若展示 2 位小数四舍五入为 96.96%/96.97% 取决于实现，实值以 0.969652 为准）。
- status 固定顺序 正常→检修→离线→故障（`sort_order` 1..4）；operator 按 share 降序；year 按年份升序。

## 7. 地图指标与 p99 刻度（`/map/grid`、`/map/districts`、`/map/scales`）

`map_scales.json`（`dt=2026-09-07`）：
- **daily**（p99，原始量纲）：`energy=1928.46875 kWh`；`load_rate=0.3297131904`；`pile_cnt=26.0`；`vehicle_pile_ratio=1255.00125`；`traffic=11697.5985714`。
- **slot**（`ads_grid_15min` 全 96 帧非 NULL 值合并 p99）：`charge_load=228.0 kW`；`load_rate=0.4610152613`；`traffic=269.0`。
- 映射：`t = sqrt(min(raw, vmax)/vmax)`，0..1；`vmax` 取对应 p99（`daily` 取 `ads_grid_snapshot` 有定义值；`slot` 取全 96 帧非 NULL 合并值，播放中固定）。

| 模式 | 指标 | 定义 | 无定义情况 |
|---|---|---|---|
| daily | energy | `ads_grid_snapshot.energy_kwh`（kWh，0 有效） | 无 |
| daily | load_rate | `energy_kwh/(capacity_kw×24)`（0–1） | 无桩网格（23,110）→ NULL，不进 points |
| daily | pile_cnt | 静态桩数（0 有效） | 无 |
| daily | vehicle_pile_ratio | `daily_vehicle_count/pile_cnt` | 无桩网格 → NULL |
| daily | traffic | `avg_daily_traffic`（辆/日，0 有效） | 无 |
| slot | charge_load | `ads_grid_15min.charge_load_kw`（kW） | 缺测 → NULL（不填 0） |
| slot | load_rate | `charge_load_kw/capacity_kw`（瞬时 0–1） | 缺测 → NULL |
| slot | traffic | `ads_grid_15min.vehicle_count`（辆/时段） | 无车侧行 → NULL |

- 网格评分口径与 `/supply-demand/formula` 一致：见 §8 与 `score_meta.json`。
- `ads_grid_15min`：480,000 行 = 5,000 有桩网格 × 96；`charge_load_kw/station_load_kw/pv_gen_kw` 缺测为 NULL（不填 0）；`vehicle_count` 无行 NULL、有行 0 保留；`load_rate = charge_load_kw/capacity_kw`（capacity>0 且 load 非空，否则 NULL）；`is_fault_window` 同 §1。缺失：`charge_load_kw` NULL **16,791** 行（非空 463,209 行；`load_rate` NULL 同为 16,791）；故障窗口 69..80 内 NULL **10,519** 行（逐 slot 864–892）；`vehicle_count` NULL 7,163 行；by-slot 见 `reports/server/out/score_stats.json` 的 `slot_missing`。

## 8. 网格评分（`ads_grid_snapshot`，28,110 网格；`GET /supply-demand`、`/supply-demand/formula`）

**分位阈值**（`numpy.percentile` 线性插值；`score_meta.json`；`capacity_p95_pile` 取 5,000 有桩网格 P95）：

| 阈值 | 实值 | 样本 |
|---|---:|---|
| traffic_p5 / traffic_p99 | 164.428571 / 11,697.598571 | 28,110 网格 `avg_daily_traffic` |
| charging_p5 / charging_p99 | 0.0 / 571.402857 | 28,110 网格 `avg_daily_charging_vehicles` |
| capacity_p99 | 3,657.82 | 28,110 网格 `capacity_kw` |
| capacity_p95_pile | **3,750.25** | 5,000 有桩网格 `capacity_kw`（idle v1.1 新增） |
| load_rate_p5 / load_rate_p95 | 0.0 / 0.1049625303 | 5,000 有桩网格 `load_rate` |
| traffic_low_p5 / traffic_low_p95 | 164.428571 / 2,956.314286 | 28,110 网格 `avg_daily_traffic` |

**归一化**（`clip(x,a,b)=min(max(x,a),b)`）：
- `traffic_norm = clip((avg_daily_traffic - traffic_p5)/(traffic_p99 - traffic_p5), 0, 1)`
- `charging_norm = clip((avg_daily_charging_vehicles - charging_p5)/(charging_p99 - charging_p5), 0, 1)`
- `shortage_norm = clip(1 - capacity_kw/capacity_p99, 0, 1)`（无桩=1）
- `low_utilization = 1 - clip((load_rate - load_rate_p5)/(load_rate_p95 - load_rate_p5), 0, 1)`（仅 pile_cnt>0）
- `low_traffic = 1 - clip((avg_daily_traffic - traffic_low_p5)/(traffic_low_p95 - traffic_low_p5), 0, 1)`
- `spare_capacity_scale = clip(capacity_kw/capacity_p95_pile, 0, 1)`（仅 pile_cnt>0；闲置容量越大越高）

**评分**：
- `demand_score = 100 × (0.60×traffic_norm + 0.40×charging_norm)`（全部 28,110）
- `supply_score = 100 × clip(capacity_kw/capacity_p99, 0, 1)`（全部）
- `gap_score = 100 × (0.45×traffic_norm + 0.25×charging_norm + 0.30×shortage_norm)`（全部 28,110；**不按 pile_cnt 过滤**）
- `idle_score = 100 × (0.55×low_utilization + 0.20×low_traffic + 0.25×spare_capacity_scale)`（仅 pile_cnt>0；否则 NULL）— **v1.1（2026-12-24 lead 修订；旧式 0.70/0.30 会让大量 0 负载网格在 100 分饱和；新增闲置容量项后 Top5 为 98.27/98.24/98.02/97.90/97.77）**
- 排名：`gap_rank` 全网格按 `(gap_score DESC, avg_daily_traffic DESC, grid_id ASC)` → 1..28,110；`idle_rank` 有桩网格按 `(idle_score DESC, load_rate ASC, grid_id ASC)` → 1..5,000。
- `/supply-demand` 方向：`potential` = `pile_cnt=0` 按 gap_score 降序（同分 traffic 降序）；`idle` = `pile_cnt>0` 按 idle_score 降序（同分 load_rate 升序）。`score` 取当前方向排序分；`eligible_count`：potential 23,110 / idle 5,000；`total_scored=28,110`。

**评分分布（实测，`reports/score_validation.json`）**：

| 指标 | n | min | p05 | p25 | p50 | p75 | p95 | p99 | max | mean |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| gap_score | 28,110 | 1.39 | 28.10 | 30.04 | 31.23 | 37.33 | 41.58 | 83.49 | 96.42 | 34.41 |
| idle_score（有桩） | 5,000 | 0.19 | 6.22 | 51.20 | 62.73 | 73.62 | 82.87 | 90.76 | 98.27 | 58.93 |
| demand_score | 28,110 | 0.00 | 0.00 | 1.43 | 1.72 | 10.16 | 23.90 | 99.78 | 100.00 | 8.94 |
| supply_score | 28,110 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 52.25 | 100.00 | 100.00 | 6.72 |

- **全局 gap Top5 均为有桩网格**（pile_cnt 25,25,17,18,12；gap_score 96.42/96.29/96.00/95.98/95.65）——`gap_score` 对全部网格有定义，这是合法结果；`potential` 方向先过滤 `pile_cnt=0`，其 Top5（`score=gap_score`）为：`135_166` 浦东新区 周浦镇 39.74、`97_126` 宝山区 大场镇 39.41、`88_132` 嘉定区 江桥镇 39.40、`74_138` 闵行区 华漕镇 39.34、`112_171` 闵行区 吴泾镇 39.34（avg_daily_traffic 2661.4/2575.3/2574.9/2558.3/2558.1）。后端 callout 应基于实际返回（potential TopN 均为无桩网格）；不要写死“全局 gap Top5 全为无桩”。
- **idle Top5**：`155_102` 崇明区 长兴镇（7 桩，load_rate 0.000014，98.27）、`152_99` 崇明区 长兴镇（6，0，98.24）、`155_101` 崇明区 长兴镇（8，0，98.02）、`89_247` 金山区 山阳镇（10，0.000179，97.90）、`87_242` 金山区 张堰镇（11，0.000086，97.77）。
- 校验：从 `ads_grid_snapshot` 基础列独立复算 9 个阈值 + 全部 norm/score/rank，最大绝对误差 **0**（≤1e-9）；`gap_rank`、`idle_rank` 完全一致；`map_scales` 重算差 ≤1e-7。
- 解释：评分为规划筛查信号，不等同建站可行性；缺测不插补进观测电量；gap 使用 7 天日均车流降低单日故障影响。

## 9. 预测（`GET /forecast`，`ads_forecast` 480,000 行；`forecast_meta.json`）

- 候选全集：5,000 有桩网格 × 96 slot × dt=2026-09-07 = **480,000** 行；`actual_kw`=09-07 `charge_load`（缺测 NULL，16,791 行）；`baseline_kw`=09-06 同时段 `charge_load`（缺测 NULL，7,172 行）；`pred_kw` 无 NULL（0 行）。
- **模型**：`pred = Σ w_d × load_{g,d,slot} / Σ w_d`，仅对 09-01..09-04 四个工作日中**实际值非空**的日期，按日距 09-07 由近到远权重 `09-04:0.35, 09-03:0.25, 09-02:0.25, 09-01:0.15`，可用日期权重归一化；四天全缺测 → NULL。09-05/06 周末不参与；09-07 不参与预测、不插补。
- **基线**：09-06 同一 `grid_id+slot` 的 `charge_load`（仅用于对比，不进入模型）。
- **评估样本**：`actual & pred` 均非空 **n_grid_slot = 463,209**；`actual & pred & baseline` 均非空 **n_baseline_pairs = 456,297**。

| 指标 | 模型 | 基线（09-06 同时段） |
|---|---:|---:|
| WAPE = Σ\|pred−actual\|/Σactual | **0.468551** | 0.535324 |
| MAE = mean\|pred−actual\| | **9.9757 kW** | 11.3941 kW |
| RMSE = sqrt(mean((pred−actual)²)) | **30.4731 kW** | 35.4976 kW |

- `wape_improvement_pp = (0.535324 − 0.468551) × 100 = **6.6773 pp**`（正=优于基线；预测为 09-07 前信息的历史模型，在故障日仍低于误差）。
- 城市曲线：仅对匹配样本按 slot 求和；`actual_kw=Σactual`、`pred_kw=Σpred`；`baseline_kw` 对 actual/pred/baseline 三匹配样本求和；`rmse_city_kw = sqrt(mean((Σpred−Σactual)²))`（96 slot）= **4,425.23 kW**；`lower/upper = pred_kw ∓ 1.28×rmse_city_kw`（±5,664.29 kW）；误差带仅为误差诊断，不是概率置信区间。
- 城市峰值：actual 204,550.6 kW @slot 72；pred 205,311.3 kW @slot 73。`is_fault_window` 对 slot 69..80 = true（12 项）。
- 校验：predict 从 `forecast_input` 独立复算与 DB 完全一致（≤1e-9）；`actual==l07`、`baseline==l06`；指标/曲线与 `forecast_meta` 复算差 ≤1e-9；`pred` NULL 当且仅当四个工作日全缺测（0 行）。

## 10. 数据质量（`GET /quality`，`ads_data_quality` 38 键）

**缺测（09-07 故障日 / 09-04 最近正常工作日）**：

| 侧 | 09-07 缺测率 | 09-07 observed / expected | 正常日 09-04 缺测率 | 口径 |
|---|---:|---|---:|---|
| vehicle（车侧） | **0.0639567**（6.396%） | 2,525,969 / 2,698,560 | **0.0628057**（6.281%） | `1 - 有效 grid 的 distinct(grid_id,slot)/(28,110×96)`；observed 来自 clean DWD |
| pile（桩侧） | **0.045000**（4.500%） | 458,400 / 480,000 | **0.0262625**（2.626%） | `1 - 原始桩侧行数/(5,000×96)` |
| power（网侧） | **0.03413932**（3.414%） | 2,606,433 / 2,698,560 | **0.01495650**（1.496%） | `1 - 原始网侧行数/(28,110×96)` |

- **车侧口径说明**：data-model §1.8 要求 observed 仅统计**有效 grid_id** 的 distinct(grid_id, slot)。09-07 = 2,525,969 → 6.3957%；09-04 = 2,529,075 → 6.2806%。若把 2,082 / 2,080 条坏 grid 行也算入 distinct，则得 2,528,051 / 2,531,155 → 6.319%/6.203%（部分早期探针/前端 mock 的 6.32% 即此口径）；**最终以 valid-grid 口径为准（已与 lead 确认）**。
- `missing_rate` 在 `ads_city_15min`/trend 中使用网侧口径（power）；`ads_daily_trend.missing_rate` 当前值因 Hive DECIMAL 运算截断至 8 位小数（如 0.01496354，精确值 0.014963536108…），误差 <5e-9；SQL 已改为 DOUBLE 运算，校验容差 1e-8。

**故障窗口（09-07 slot 69..80 逐 slot min/max）**：
- 桩侧 `outage_pile_min = 0.182400`、`outage_pile_max = 0.186200`（18.24%–18.62%；逐 slot 观测行 4,077–4,088 / 5,000）。
- 网侧 `outage_power_min = 0.16780505`、`outage_power_max = 0.17015297`（16.78%–17.02%）。
- 任务书示例 15.68%–15.91% 在给定 seed 数据上不可复现（生成器实际故障比例 ~15% 叠加基础缺测 1.5% + 网格日离线 1%，实测约 18.2%–18.6%）；**按实际值入库，不写死、不修饰**。

**峰值与跌幅**：
- `peak_0907_kw = 204,550.6`（09-07 逐 slot Σcharge_load 最大值，slot 72；原始观测，不插补）。
- `peak_baseline_kw = 242,283.425`（09-01..09-04 各日峰值 239,976.1 / 240,740.4 / 245,745.9 / 242,671.3 的均值）；`peak_baseline_days=4`（日期 09-01..09-04）。
- `peak_drop_pct = (242,283.425 − 204,550.6)/242,283.425 = **0.15573837**（15.57%）**。任务书/契约示例 7.8% 不可复现（故障窗口覆盖晚高峰 17:00–19:45，实际低估约 15.6%）；按数据模型实际公式计算并入库，前端证据文案由后端按实际值拼装。**若验收要求页面出现“7.8%”示例值，应以实值 15.57% 为准并记录差异**。

**对账（全 7 天，按 dt+grid_id+slot 内连接）**：
- `recon_matched_rows = **3,216,159**`（网侧 × 桩侧宽表两边均有的配对数；`dws_recon_hist` 仅 1 个桶：`0.0 → 3,216,159`）。
- `recon_checked_rows = **18,555,489**`（全部网侧行，即对账检查分母；无桩网格 23,110 个及桩侧缺测行不按 0 参与差值）。
- `recon_median_abs_diff_kw = 0.0`；`recon_max_abs_diff_kw = 0.0`；`recon_mismatch_gt_1kw = 0`（matched 样本全部精确相等；`charge_load` 等于 48 个 `_p` 之和，含负值/异常放大同样一致）。
- `station_ge_charge_violations = 0` / `station_ge_charge_checked = 18,555,489`；`night_pv_violations = 0`（pv_gen>0.01 且 slot∈89..96 ∪ 1..24；等价 22:00–06:00）。
- 桩侧不变式：`pile_invariant_violations = 0`（Σ_t = Σ_o + Σ_f 逐行）；`pile_neg_power_rows = 386`（含至少一个负 `_p` 的行；546 个负 `_p` 单元格）。注：旧 README 的“负功率 232 行”是 `Σ_p < 0` 的行口径；两者定义不同，均为原始脏数据保留，不剔除。

**行数**：`rows_vehicle = 36,151,694`；`rows_pile = 3,265,025`；`rows_power = 18,555,489`（7 日 ODS 原始行数，不含表头）；`rows_vehicle_clean = 36,122,792`；`vehicle_bad_grid_rows = 14,457`；`vehicle_dup_rows = 14,445`。

**38 键清单**（数据模型必需 32 键 + 6 补充）：
- 故障窗口：`fault_start_slot=69`、`fault_end_slot=80`
- 09-07 缺测：`missing_vehicle_rate`、`missing_pile_rate`、`missing_power_rate`、`missing_vehicle_expected=2,698,560`、`missing_vehicle_observed=2,525,969`、`missing_pile_expected=480,000`、`missing_pile_observed=458,400`、`missing_power_expected=2,698,560`、`missing_power_observed=2,606,433`
- 09-04 正常日：`missing_vehicle_normal_rate`、`missing_pile_normal_rate`、`missing_power_normal_rate`
- 故障窗口：`outage_pile_min/max`、`outage_power_min/max`
- 峰值：`peak_0907_kw`、`peak_baseline_kw`、`peak_drop_pct`、`peak_baseline_days=4.0`
- 对账：`recon_matched_rows`、`recon_checked_rows`、`recon_median_abs_diff_kw`、`recon_max_abs_diff_kw`、`recon_mismatch_gt_1kw`、`station_ge_charge_violations`、`station_ge_charge_checked`、`night_pv_violations`
- 行数：`rows_vehicle`、`rows_pile`、`rows_power`、`rows_vehicle_clean`、`vehicle_bad_grid_rows`、`vehicle_dup_rows`、`pile_neg_power_rows`、`pile_invariant_violations`
- 每个键的 `note` 写明口径（`ads_data_quality.note` / `reports/data_quality_keys.json`）。

## 11. 服务层修正与一致性（2026-12-24 重要记录）

1. **Hive 3.1.3 向量化 mapjoin + `COALESCE(BIGINT COUNT(*),0)` 缺陷**：物化 `dws_grid_snapshot.pile_cnt/station_cnt/pile_type_cnt`、`dws_district_daily.pile_cnt/station_cnt`（源自 `tmp_district_static`）、`dws_pile_type_stats.pile_count` 时被写成 0，而 `capacity_kw`/`capacity_share`/`pile_share` 正确。**修正**：
   - `score_and_format.py`：从 `/data/cpw/dim/dim_pile_info.csv`、`dim_station_info.csv` 重算 28,110 网格的 `pile_cnt/station_cnt/capacity_kw/pile_type_cnt` 后覆盖写入 `ads_grid_snapshot`（现 Σpile=56,708、Σstation=11,401、Σcapacity=7,176,144；`118_139`: 31 桩/3 站/1327 kW/5 桩型；`100_51`: 4/2/514/2）。
   - MySQL `ads_district_daily` 的 `pile_cnt/station_cnt`（及 `vehicle_pile_ratio/load_rate` 相关）由 lead 的 `ops/steps/47` SQL 修正；`ads_pile_type_stats.pile_count` 由 `ops/steps/49` 修正（现 ac=23,772、Σ=56,708；share 原本正确）。校验确认 Σ区/Σ街道=56,708、Σstation=11,401、Σ pile_type=56,708。
   - Hive SQL `05c_structure.sql`、`05d_grid.sql`、`05e_street.sql` 已改为**关闭向量化** + `CAST(COUNT(...) AS INT)` + `SUM(...) AS DOUBLE`，供未来复跑；本次已物化的 Hive DWS 表保留旧计数，**以 MySQL 服务表（修正后）为准**。
2. **闲置分 v1.1**：`idle_score = 100×(0.55×low_utilization + 0.20×low_traffic + 0.25×spare_capacity_scale)`，`spare_capacity_scale=clip(capacity_kw/capacity_p95_pile,0,1)`，`capacity_p95_pile=3750.25`；`score_meta.json`/`/supply-demand/formula`/`docs/data-model.md`/`docs/api-contract.md` 已同步（lead 2026-12-24）。旧 0.70/0.30 版本作废。
3. **街道日电量**：经 lead 同意，MySQL `ads_street_daily.energy_kwh = SUM(ads_street_15min.charge_load_kw)×0.25`（未舍入），`load_rate` 重算；Σ街道=Σ区=全市（误差 <1e-6）。HBase/CSV 保留 0.1 kWh 舍入的原始基线。脚本 `remote/fix_street_energy.sh`；已重启 `cpw-web` 清缓存。
4. **缺失率精度**：`missing_rate` 8 位小数截断说明见 §10；SQL 已改为 DOUBLE。
5. **HBase 本地模式 ImportTsv**：本集群 HBase 2.5.10 自带 Hadoop 3.2.4/protobuf 与集群 Hadoop 3.3.6 YARN MRAppMaster 不兼容（`ClassCastException`），ImportTsv 通过 YARN 失败。Lead 用 `-Dmapreduce.framework.name=local` 的 ImportTsv 成功装载（映射任务在 HBase 客户端本地执行，不经 YARN；`ops/steps/36,37`）；`remote/hbase_load.sh` 已记录该参数，勿再经 YARN 重载。
6. **HBase 原始基线 vs MySQL clean**：见 §1/§12；raw 42,815,050 vs clean 42,798,841（+16,209，+0.038%）；`/streets/{code}/intraday` 优先读 HBase（raw export baseline），MySQL 回落为 clean；电量/负荷两者一致。

## 12. 与任务书/契约示例的差异（实测为准）

| 项 | 任务书/示例 | 实测（seed 20260905） | 处理 |
|---|---|---|---|
| 故障窗口桩侧缺测 | 15.68%–15.91% | **18.24%–18.62%** | 实际值入库；文档说明 |
| 故障窗口网侧缺测 | ~15.6%–15.9% | **16.78%–17.02%** | 实际值入库 |
| 09-07 峰值跌幅 | 7.8% | **15.57%**（baseline 242,283.4 → 204,550.6） | 按实际公式计算；不写死 7.8% |
| 年份份额区间 | 11.68%–15.20%，3.52pp | **12.22%–12.65%，0.43pp**（容量份额 ~0.72pp） | 真实值；3.52 不可复现（min/max 桩数被误读为份额） |
| 正常桩占比 | 96.96% | 54,987/56,708 = **96.96515%**（0.969652）；页面两位小数显示 96.97% | 以 0.969652 为准；任务书为截断显示，页面为四舍五入显示 |
| 车侧 09-07 缺测 | 示例/探针 6.32% | **valid-grid 口径 6.3957%**（2,525,969/2,698,560）；含坏 grid 口径 6.319% | 采用 data-model valid-grid 口径（lead 确认） |
| 日均负载率 | 示例 1.43% / 0.014316 | **0.0143152985（1.43%）** | 实际值 |
| 负功率行数 | README 232 行（Σ_p<0 口径） | 含任一负 `_p` 的行 **386**、负单元格 546；Σ_p<0 行=232（旧口径） | 两者定义不同；`pile_neg_power_rows`=386 并注明 |
| `grid_pile_profile` 行数 | 旧文档 21,709 | **24,416**（Σpile_cnt=56,708） | 以实际为准 |
| 对账 matched | 示例 18,555,489 | **3,216,159** matched / 18,555,489 checked | matched 为 power⋈pile 两边均有行；checked 为全部网侧行 |
| 全局 gap Top5 | 示例“全部无桩” | 全局 Top5 有桩（gap 定义全网格）；potential 池 Top5 无桩 | `/supply-demand?direction=potential` 先过滤无桩；callout 按实际生成 |
| 闲置分公式 | 旧 0.70/0.30 | **v1.1 0.55/0.20/0.25 + spare_capacity_scale** | 已同步 score_meta/data-model/contract/backend |

## 13. 复算入口

- `data-pipeline/reports/validation.md` / `validation.json`（274 检查全部通过；含 KPI、阈值、评分复算、预测复算、守恒、HBase 点查、Hive 计数）。
- `data-pipeline/reports/{kpi_actual,score_validation,forecast_validation,hbase_validation,row_counts,data_quality_keys}.json`。
- 服务器：`/data/cpw/state/{run_meta,map_scales,score_meta,forecast_meta}.json`；`/data/cpw/reports/*`；`/data/cpw/out/{quality,score_stats,forecast_metrics,hbase_counts,hbase_prep}.json`。
- 运行顺序与命令：`data-pipeline/README.md`；血缘：`docs/data-lineage.md`。

## 14. 2026-12-25 增量：全 7 日网格与日期切换

- **行数更新**：`ads_grid_snapshot` 196,770 行（7×28,110）；`ads_grid_15min` 3,360,000 行（7×96×5,000）；`ads_forecast` 仍为 480,000（仅 09-07）；其余表不变。20 张服务表数量不变。
- **评分口径**：阈值仍锚定 09-07（`capacity_p95_pile=3750.25` 等）；`gap_score` 在所有日期相同（输入为 7 天平均车流/充电车流与静态容量）；`idle_score` 的 `low_utilization` 使用当日 `load_rate`，`idle_rank` 每日独立重排（5,000 个有桩网格/日）。09-07 的 Top5 与旧结果一致（potential 135_166…；idle 155_102…）。
- **生成与对账**：Hive map-only 导出 DWD power（18,555,489 行）与 vehicle（36,122,792 行）→ `build_grid_15min_7d.py` 在 pandas 中筛选 5,000 有桩网格并分组拼接 → `build_grid_snapshot_7d.py` 生成日快照基数 → `score_and_format.py` 评分。曾尝试的 Hive 三路 join 在 Hive 3.1.3 下出现匹配率错误（仅约 12%），已弃用并删除错误表/导出目录；Hive 层不保留 7 天网格 DWS，仅保留原始 09-07 `dws_grid_15min`（480,000 行）作为对照，7 天 ADS 在 MySQL 中。最终表与 09-07 原表逐行对账：charge/station/pv/vehicle/charging 最大差 0，load_rate 最大差 8.9e-16；每日逐 slot `Σ charge_load_kw` 与 `ads_city_15min` 最大差 <1e-9 kW；每日快照能量与 KPI 一致（取整误差 <0.02 kWh）。
- **验证**：`validate.py` 285 项 / 0 失败（2026-12-25 01:40:34）；新增 7 日行数、逐日能量、逐日 `grid15.slot_charge_sum==city15` 检查。API 验收 183/0，UI 日期切换 26/0，完整 live E2E 126/0，后端单测 168 passed。
- **固定口径**：桩型结构、供给侧结构为全量静态结构；数据质量为 09-07 故障日诊断（含 09-04 正常日对照）；负荷预测仅 09-07。前端已在质量/预测面板标注“固定 09-07”；历史日期的网格详情无 HBase 行（`hbase_status="unavailable"`），只读 MySQL 快照。

## 15. 2026-12-25 口径澄清：桩故障/离线状态不是分时指标

- `ads_supply_structure` 的 `status` 四态来自 `dim_pile_info.status` 静态台账：正常 54,987、故障 587、离线 562、检修 572；`ads_kpi.piles_normal` 7 天均为 54,987，`dim_pile_info` 没有日期/时段列。`/supply-structure` 无 `dt/slot` 参数，按日期/时段变化没有数据依据。
- 原始桩侧分时 `charge_15min.csv` 的 12 桩型 × `_t/_o/_f/_p`：`_t` 总桩、`_o` 占用、`_f` **空闲**、`_p` 充电功率，`t=o+f`；没有故障/离线/心跳状态字段。将 `_f` 当故障或按缺失行推断离线都会混淆“空闲”“缺测”与“设备故障”，不做此推断。若需时间维观测，仅能展示 `_t/_o/_f/_p` 的分时汇总并明确命名占用/空闲/充电功率。

## 16. 2026-12-25 增量：15 分钟分时运行观测（已实现）

- **指标**：`total_piles=Σ pile_t_sum`（当前时段有观测的网格行合计，非静态全量 56,708）、`occupied_piles=Σ pile_o_sum`、`free_piles=Σ pile_f_sum`、`charging_power_kw=Σ pile_p_sum`；`occupancy_rate=occupied/total`、`free_rate=free/total`。逐行 `t=o+f`（校验最大偏差 0）。`observed_rows=COUNT(*)`（每 15 分钟 4,069~4,898 行，期望 5,000）；**缺测不插补**，所以故障窗口时段总桩/占用会下降（如 09-07 slot72 观测 4,073 行、总桩 45,716；slot0 日均总桩 53,282.6）。
- **日期/时段口径**：slot=1..96 为实际 15 分钟时段汇总；slot=0 为当日 96 个时段聚合值的等权均值（`day_mean`），不是“全天累计”。`ads_street_daily`/`ads_grid_15min` 等既有指标不变；分时运行仅新增数据文件 `state/pile_ops_15min.json`（679 行）与 API `/supply-structure/runtime`。
- **仍为静态**：运营商份额、投运年份、正常/检修/离线/故障台账均不随时间变化；分时 `_f` 是空闲，不能当作故障/离线。页面已用“台账静态 · 分时运行 15min”、行内「静态台账」标签及 tooltip 明确区分。
- **验证**：`max|t-o-f|=0`；后端单测 169 passed；真实 UI `supply-runtime.mjs` 13/0；完整 live E2E 126/0、日期切换 33/0、供需定位 12/0。
