# CPW 数据流水线校验报告

- 生成时间：2026-12-25T01:40:34+08:00；耗时 86.6s
- 结论：**全部通过** — 285 项检查，失败 0 项

## 1. 行数

| 层 | 表 | 行数 | 预期 |
|---|---|---:|---:|
| MySQL | `dim_grid` | 28,110 | 28,110 |
| MySQL | `dim_district` | 16 | 16 |
| MySQL | `dim_street` | 226 | 226 |
| MySQL | `dim_pile_info` | 56,708 | 56,708 |
| MySQL | `dim_station_info` | 11,401 | 11,401 |
| MySQL | `dim_pile_type` | 12 | 12 |
| MySQL | `dim_operator` | 6 | 6 |
| MySQL | `ads_kpi` | 7 | 7 |
| MySQL | `ads_daily_trend` | 7 | 7 |
| MySQL | `ads_city_15min` | 672 | 672 |
| MySQL | `ads_district_daily` | 112 | 112 |
| MySQL | `ads_district_15min` | 10,752 | 10,752 |
| MySQL | `ads_pile_type_stats` | 12 | 12 |
| MySQL | `ads_supply_structure` | 18 | 18 |
| MySQL | `ads_grid_snapshot` | 196,770 | 196,770 |
| MySQL | `ads_grid_15min` | 3,360,000 | 3,360,000 |
| MySQL | `ads_street_daily` | 1,582 | 1,582 |
| MySQL | `ads_street_15min` | 151,872 | 151,872 |
| MySQL | `ads_forecast` | 480,000 | 480,000 |
| MySQL | `ads_data_quality` | 38 | 38 |

| HBase 表 | 行数 | 预期 |
|---|---:|---:|
| `cpw:street_15min` | 151,872 | 151,872 |
| `cpw:street_daily` | 1,582 | 1,582 |
| `cpw:grid_latest` | 28,110 | 28,110 |

| Hive 表 | 行数 |
|---|---:|
| `ods.vehicle_15min` | 36,151,694 |
| `ods.pile_15min` | 3,265,025 |
| `ods.power_15min` | 18,555,489 |
| `dwd.dwd_vehicle_15min` | 36,122,792 |
| `dwd.dwd_pile_15min` | 3,265,025 |
| `dwd.dwd_power_15min` | 18,555,489 |
| `dws.dws_city_15min` | 672 |
| `dws.dws_city_daily` | 7 |
| `dws.dws_grid_snapshot` | 28,110 |
| `dws.dws_grid_15min` | 3,360,000 |
| `dws.dws_street_15min` | 151,872 |
| `dws.dws_street_daily` | 1,582 |
| `dws.dws_district_15min` | 10,752 |
| `dws.dws_district_daily` | 112 |
| `dws.dws_forecast_input` | 480,000 |

## 2. KPI（2026-09-07，MySQL `ads_kpi`）

- land_grids: **28,110**
- pile_grids: **5,000**
- stations: **11,401**
- streets: **226**
- districts: **16**
- piles_total: **56,708**
- piles_normal: **54,987**
- capacity_total_kw: **7,176,144.00000000**
- capacity_normal_kw: **6,972,965.00000000**
- daily_energy_kwh: **2,465,487.45000000**
- avg_load_rate: **0.01431530**
- vehicles_total: **42,798,841**
- charging_vehicles_total: **965,207**
- peak_0907_kw: 204550.6 (slot 72); peak_baseline_kw: 242283.4; peak_drop_pct: 0.155738
- missing 09-07: vehicle 0.063957, pile 0.045000, power 0.034139
- outage: pile 0.182400–0.186200; power 0.167805–0.170153
- recon: matched 3,216,159 / checked 18,555,489; median 0.0, max 0.0, >1kW 0

### 日趋势

| dt | weekday | energy_kwh | peak_kw | peak_slot | load_rate | vehicle_count | missing_rate |
|---|---|---:|---:|---:|---:|---:|---:|
| 2026-09-01 | 周二 | 2,566,769.07 | 239,976.1 | 73 | 0.014903 | 43,003,267 | 0.014964 |
| 2026-09-02 | 周三 | 2,569,595.97 | 240,740.4 | 73 | 0.014920 | 42,934,533 | 0.014868 |
| 2026-09-03 | 周四 | 2,545,088.13 | 245,745.9 | 74 | 0.014777 | 42,783,564 | 0.014945 |
| 2026-09-04 | 周五 | 2,565,085.60 | 242,671.3 | 74 | 0.014894 | 42,874,630 | 0.014956 |
| 2026-09-05 | 周六 | 2,100,236.15 | 205,379.0 | 72 | 0.012195 | 36,591,992 | 0.015038 |
| 2026-09-06 | 周日 | 2,089,761.45 | 204,097.5 | 75 | 0.012134 | 36,403,230 | 0.015019 |
| 2026-09-07 | 周一 | 2,465,487.45 | 204,550.6 | 72 | 0.014315 | 42,798,841 | 0.034139 |

## 3. 网格评分（`ads_grid_snapshot`，28,110 网格）

- 阈值：traffic_p5=164.4286, traffic_p99=11697.5986, charging_p5=0.0000, charging_p99=571.4029, capacity_p99=3657.82, capacity_p95_pile=3750.25, load_rate_p5=0.00000000, load_rate_p95=0.10496253, traffic_low_p5=164.4286, traffic_low_p95=2956.3143
- 评分重算最大绝对误差：0（gap/demand/supply/idle/norm 全部 ≤1e-9）；gap_rank 与 idle_rank 复算完全一致。
- idle_score v1.1：`100 × (0.55×low_utilization + 0.20×low_traffic + 0.25×spare_capacity_scale)`，`spare_capacity_scale=clip(capacity_kw/capacity_p95_pile,0,1)`，`capacity_p95_pile` 取 5,000 有桩网格 P95=3750.25（lead 2026-12-24 修订，避免低负载网格在 100 分饱和）。
- 全局 gap Top5 的 pile_cnt=[25, 25, 17, 18, 12]：`gap_score` 对全部 28,110 网格有定义，全局 Top 可含有桩网格；`/supply-demand?direction=potential` 先过滤 `pile_cnt=0` 再按 gap_score 排序。potential 池 Top5（无桩）：['135_166', '97_126', '88_132', '74_138', '112_171']，与 `score_stats.top_potential` 一致；idle Top5：['155_102', '152_99', '155_101', '89_247', '87_242']，与 `score_stats.top_idle` 一致。

| 分布 | n | min | p05 | p25 | p50 | p75 | p95 | p99 | max | mean |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| gap_score | 28110 | 1.39 | 28.10 | 30.04 | 31.23 | 37.33 | 41.58 | 83.49 | 96.42 | 34.41 |
| idle_score(有桩) | 5000 | 0.19 | 6.22 | 51.20 | 62.73 | 73.62 | 82.87 | 90.76 | 98.27 | 58.93 |
| demand_score | 28110 | 0.00 | 0.00 | 1.43 | 1.72 | 10.16 | 23.90 | 99.78 | 100.00 | 8.94 |
| supply_score | 28110 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 52.25 | 100.00 | 100.00 | 6.72 |

Top 5 潜在需求（`ads_grid_snapshot` 中 `pile_cnt=0`，按 gap_score 降序；即 `/supply-demand?direction=potential` 的候选池）：

| rank | grid_id | xzq | jd | pile_cnt | avg_daily_traffic | gap_score |
|---:|---|---|---|---:|---:|---:|
| 1 | 135_166 | 浦东新区 | 周浦镇 | 0 | 2661.4 | 39.74 |
| 2 | 97_126 | 宝山区 | 大场镇 | 0 | 2575.3 | 39.41 |
| 3 | 88_132 | 嘉定区 | 江桥镇 | 0 | 2574.9 | 39.40 |
| 4 | 74_138 | 闵行区 | 华漕镇 | 0 | 2558.3 | 39.34 |
| 5 | 112_171 | 闵行区 | 吴泾镇 | 0 | 2558.1 | 39.34 |

Top 5 闲置（idle_score）：

| rank | grid_id | xzq | jd | pile_cnt | load_rate | idle_score |
|---:|---|---|---|---:|---:|---:|
| 1 | 155_102 | 崇明区 | 长兴镇 | 7 | 0.000014 | 98.27 |
| 2 | 152_99 | 崇明区 | 长兴镇 | 6 | 0.000000 | 98.24 |
| 3 | 155_101 | 崇明区 | 长兴镇 | 8 | 0.000000 | 98.02 |
| 4 | 89_247 | 金山区 | 山阳镇 | 10 | 0.000179 | 97.90 |
| 5 | 87_242 | 金山区 | 张堰镇 | 11 | 0.000086 | 97.77 |

## 4. 预测评估（`ads_forecast`，480,000 行）

- 匹配样本：n_grid_slot=463,209；baseline 三匹配样本 n_baseline_pairs=456,297
- 模型：WAPE=0.468551，MAE=9.9757 kW，RMSE=30.4731 kW
- 基线（09-06 同时段）：WAPE=0.535324，MAE=11.3941 kW，RMSE=35.4976 kW
- WAPE 改善：6.6773 pp；城市级残差 RMSE=4425.23 kW；误差带 ±1.28×=5664.29 kW
- pred NULL 0 行（四个工作日全缺测）；actual NULL 16,791；baseline NULL 7,172
- 城市峰值 actual=204,550.6 kW (slot 72)；pred=205,311.3 kW (slot 73)

## 5. 守恒与一致性

- 2026-09-01: 区电量Σ=2,566,769.08（Δcity +0.0000）；街道电量Σ=2,566,769.08（Δcity +0.00）；区/街道车流Σ=43,003,267/43,003,267 vs city 43,003,267；桩Σ=56,708/56,708
- 2026-09-02: 区电量Σ=2,569,595.98（Δcity +0.0000）；街道电量Σ=2,569,595.97（Δcity +0.00）；区/街道车流Σ=42,934,533/42,934,533 vs city 42,934,533；桩Σ=56,708/56,708
- 2026-09-03: 区电量Σ=2,545,088.12（Δcity -0.0000）；街道电量Σ=2,545,088.12（Δcity -0.00）；区/街道车流Σ=42,783,564/42,783,564 vs city 42,783,564；桩Σ=56,708/56,708
- 2026-09-04: 区电量Σ=2,565,085.60（Δcity +0.0000）；街道电量Σ=2,565,085.60（Δcity +0.00）；区/街道车流Σ=42,874,630/42,874,630 vs city 42,874,630；桩Σ=56,708/56,708
- 2026-09-05: 区电量Σ=2,100,236.15（Δcity +0.0000）；街道电量Σ=2,100,236.15（Δcity +0.00）；区/街道车流Σ=36,591,992/36,591,992 vs city 36,591,992；桩Σ=56,708/56,708
- 2026-09-06: 区电量Σ=2,089,761.45（Δcity +0.0000）；街道电量Σ=2,089,761.45（Δcity -0.00）；区/街道车流Σ=36,403,230/36,403,230 vs city 36,403,230；桩Σ=56,708/56,708
- 2026-09-07: 区电量Σ=2,465,487.45（Δcity -0.0000）；街道电量Σ=2,465,487.45（Δcity -0.00）；区/街道车流Σ=42,798,841/42,798,841 vs city 42,798,841；桩Σ=56,708/56,708

## 6. HBase（REST 192.168.0.168:8085）

- version: `2.5.10-hadoop3`；counts: {'street_15min': {'expected': 151872, 'count': 151872}, 'street_daily': {'expected': 1582, 'count': 1582}, 'grid_latest': {'expected': 28110, 'count': 28110}}
- 点查样例：street_15min 8/8、street_daily 5/5、grid_latest 5/5 与导出 CSV 原始值一致（见 hbase_validation.json）
- prefix scan: {'url': 'http://192.168.0.168:8085/cpw:street_15min/S001%7C20260907%7C*', 'http': 200, 'rows': 96}
- raw-export baseline vs cleaned MySQL: {'street_15min_vehicle_raw_export_sum_0907': 42815050, 'mysql_clean_vehicle_sum_0907': 42798841, 'diff': 16209, 'hbase_grid_latest_veh_sum': 42815050, 'mysql_grid_daily_vehicle_sum': 42798841, 'note': 'HBase 3 tables are raw-export baseline (valid-grid raw vehicle rows incl. exact duplicates); MySQL/Hive aggregates use cleaned DWD. Energy/loads identical.'}

## 7. 已知口径差异（非失败）

- 故障窗口缺测率与峰值跌幅为本数据集实测值（桩侧约 18.2–18.6%、网侧约 16.8–17.0%、峰值跌幅约 15.57%），与任务书示例 15.68–15.91% / 7.8% 不一致；未人为调整。
- 日充电量按原始观测（含脏负功率/异常放大），未剔除；KPI 09-07 = 2,465,487.45 → DECIMAL(16,2) 2,465,487.45。
- 车侧清洗口径：城市/区/街道/网格 MySQL 聚合均用 DWD 去重后口径（09-07 42,798,841）；HBase 3 表为导出 CSV 原始有效网格口径（含 2,079 条重复行，09-07 42,815,050），为 raw-export baseline。
- 区级电量不 rounding，Σ区=全市（±1e-6）。
- `ads_data_quality` 共 38 键：数据模型必需 32 键 + 6 个补充键（recon_checked_rows、rows_vehicle_clean、vehicle_bad_grid_rows、vehicle_dup_rows、pile_neg_power_rows、pile_invariant_violations）。
- `dws_city_daily.missing_rate` 的当前 Hive 值以 DECIMAL 运算得到并截断到 8 位小数（如 0.01496354，精确值 0.014963536108…；误差 <5e-9，展示 6 位无影响）；SQL 已改为 DOUBLE 运算，校验容差 1e-8。
- Hive 3.1.3 向量化 mapjoin + COALESCE(BIGINT COUNT(*),0) 缺陷曾使 `dws_grid_snapshot.pile_cnt/station_cnt/pile_type_cnt`、`dws_district_daily.pile_cnt/station_cnt`、`dws_pile_type_stats.pile_count` 写入 0（capacity/share 仍正确）；服务层已修正：`score_and_format.py` 从 dim CSV 重算 grid 静态计数/容量；MySQL 区计数/比与桩型计数经 `ops/steps/47,49` SQL 修正（grid Σpile=56,708、Σstation=11,401；district 同；pile_type Σ=56,708）。Hive SQL 05c/05d/05e 已改为「关闭向量化 + CAST COUNT 为 INT + DOUBLE 运算」以便未来复跑；当前已物化 Hive DWS 表保留旧值（`dws_table_counts` 未物化），以 MySQL/服务层为准，数据血缘中标注校正。
- 街道日电量：Hive `dws_street_daily.energy_kwh` 按街×日 ROUND(…,1) 舍入，Σ街道与全市日电量最大偏差 1.20 kWh（> 数据模型 ±1）；经 lead 同意，MySQL `ads_street_daily` 已用 `ads_street_15min` 未舍入 `SUM(charge_load_kw)*0.25` 更新 energy_kwh 并重算 load_rate（`remote/fix_street_energy.sh`），现 Σ街道=Σ区=全市（误差 <1e-6）；HBase/CSV 保留 0.1 kWh 舍入的原始导出基线（街级差 ≤0.05 kWh/街·日）。验证用 ±1e-4 容差。
- 年份结构：actual `build_year` 份额 2019 12.22% … 2026 12.57%，range 0.43pp（容量份额约 0.72pp）；任务书示例 11.68%–15.20% / 3.52pp 不可复现（`6930..7174` 为 min/max 桩数，不是份额区间）；不硬编码。`normal_share` 实测 54,987/56,708=96.9647%，展示 96.97%（任务书 96.96% 为截断/示例）。
- 行数/血缘补充：`ads_data_quality` 必需键 32 + 补充 6 = 38 行；`recon_matched_rows`=3,216,159（power⋈pile 两边均有行），`recon_checked_rows`=18,555,489（全部网侧行）；`recon_median_abs_diff_kw=0.0`、`max=0.0`、`>1kW=0`（全部 matched 行差值均为 0，直方图仅 1 桶）。
