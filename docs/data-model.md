# CPW 服务层数据模型 v1.0

> 权威目标：MySQL `cpw_app` **恰好 20 张表**；HBase `cpw` 命名空间 3 张表；Hive `cpw_ods` / `cpw_dwd` / `cpw_dim` / `cpw_dws` / `cpw_ads`。  
> 字段名与 `docs/api-contract.md` 对齐；后端只读 `cpw_app`（用户 `cpw_api`），流水线用 `cpw_pipe` 写入。日期一律 `DATE`，`dt` 为业务日期；时间戳均为 +08:00。

## 1. MySQL `cpw_app`（20 张）

| # | 表 | 粒度 / 预期行数 | 主键 |
|---|---|---|---|
| 1 | `dim_grid` | 网格；28,110 | `grid_id` |
| 2 | `dim_district` | 区；16 | `xzq_name` |
| 3 | `dim_street` | 街道；226 | `street_code` |
| 4 | `dim_pile_info` | 桩；56,708 | `pile_id` |
| 5 | `dim_station_info` | 站；11,401 | `station_id` |
| 6 | `dim_pile_type` | 桩型；12 | `pile_type` |
| 7 | `dim_operator` | 运营商；6 | `operator` |
| 8 | `ads_kpi` | 日；7 | `dt` |
| 9 | `ads_daily_trend` | 日；7 | `dt` |
| 10 | `ads_city_15min` | 日×时段；672 | `(dt, slot)` |
| 11 | `ads_district_daily` | 日×区；112 | `(dt, xzq_name)` |
| 12 | `ads_district_15min` | 日×区×时段；10,752 | `(dt, slot, xzq_name)` |
| 13 | `ads_pile_type_stats` | 桩型；12 | `pile_type` |
| 14 | `ads_supply_structure` | 维度×项；18 | `(dimension, item_key)` |
| 15 | `ads_grid_snapshot` | 全 7 日网格；**196,770**（7×28,110） | `(dt, grid_id)` |
| 16 | `ads_grid_15min` | 全 7 日×有桩网格×时段；**3,360,000**（7×96×5,000） | `(dt, slot, grid_id)` |
| 17 | `ads_street_daily` | 日×街道；1,582 | `(dt, street_code)` |
| 18 | `ads_street_15min` | 日×街道×时段；151,872 | `(dt, slot, street_code)` |
| 19 | `ads_forecast` | 最新日×网格×时段；480,000 | `(dt, slot, grid_id)` |
| 20 | `ads_data_quality` | 指标键值；约 35 行 | `metric_key` |

`street_code` 生成规则：按 `(xzq_name, street)` 升序，`S001`…`S226`（全局唯一、稳定、跨表一致）。`street` 来自 `dim_grid.jd_name`；`xzq_name` 来自 `dim_grid.xzq_name`。`suburban` 五区：青浦区、松江区、奉贤区、金山区、崇明区。

### 1.1 维表

```sql
dim_grid(grid_id VARCHAR(16) PK, xzq_name VARCHAR(32), jd_name VARCHAR(64), street_code VARCHAR(8),
         lon DOUBLE, lat DOUBLE, x_row INT, y_row INT, big_grid_id VARCHAR(16))
dim_district(xzq_name VARCHAR(32) PK, adcode VARCHAR(8), is_suburban TINYINT, grid_cnt INT, street_cnt INT)
dim_street(street_code VARCHAR(8) PK, street VARCHAR(64), xzq_name VARCHAR(32), grid_cnt INT, pile_cnt INT,
           UNIQUE KEY uq_xzq_street(xzq_name, street))
dim_pile_info(pile_id VARCHAR(32) PK, station_id VARCHAR(32), grid_id VARCHAR(16), pile_type VARCHAR(16),
              rated_power_kw INT, operator VARCHAR(32), build_year INT, status VARCHAR(16),
              KEY idx_grid(grid_id), KEY idx_type(pile_type), KEY idx_status(status))
dim_station_info(station_id VARCHAR(32) PK, station_name VARCHAR(128), grid_id VARCHAR(16), xzq_name VARCHAR(32),
                 operator VARCHAR(32), pile_cnt INT, total_power_kw DOUBLE, build_year INT, v2g_capable TINYINT,
                 KEY idx_grid(grid_id))
dim_pile_type(pile_type VARCHAR(16) PK, label VARCHAR(32), group_key VARCHAR(16),
              rated_power_kw INT, sort_order INT)
dim_operator(operator VARCHAR(32) PK, sort_order INT)
```

- `dim_grid`: 来自 `sh_grid_500m.csv`；`lon/lat = centroid_x/centroid_y`；`street_code` 按上述规则补上。
- `dim_pile_type`: 12 行；`label` 同 `pile_type`；`group_key` ∈ `ac|dc|v2g|unlimited`；`rated_power_kw` 取 `cpw/config.py` 的 `PILE_RATED_KW`；`sort_order` 1..12 按额定功率升序（同档 `type` 字典序）：`ac, dc_30, v2g_30, dc_60, v2g_60, dc_120, v2g_120, v2g_inf, dc_250, dc_480, dc_inf, dc_1k`。
- `dim_operator`: 6 家；`operator` 原值（国网电动、特来电、星星充电、云快充、小桔充电、蔚来的）。
- 站/桩表保持源文件字段与语义；`status` 四态：正常/检修/离线/故障。

### 1.2 KPI 与趋势表

```sql
ads_kpi(dt DATE PK, land_grids INT, pile_grids INT, stations INT, streets INT, districts INT,
        piles_total INT, piles_normal INT, capacity_total_kw DECIMAL(16,2), capacity_normal_kw DECIMAL(16,2),
        daily_energy_kwh DECIMAL(16,2), avg_load_rate DOUBLE, vehicles_total BIGINT, charging_vehicles_total BIGINT,
        vehicle_rows BIGINT, pile_rows BIGINT, power_rows BIGINT)

ads_daily_trend(dt DATE PK, weekday VARCHAR(8), is_weekend TINYINT, is_fault_day TINYINT,
                energy_kwh DOUBLE, peak_load_kw DOUBLE, peak_slot TINYINT, avg_load_kw DOUBLE, load_rate DOUBLE,
                vehicle_count BIGINT, charging_vehicle_count BIGINT, missing_rate DOUBLE)

ads_city_15min(dt DATE, slot TINYINT, time_str CHAR(5), charge_load_kw DOUBLE, station_load_kw DOUBLE,
               pv_gen_kw DOUBLE, vehicle_count BIGINT, charging_vehicle_count BIGINT, is_fault_window TINYINT,
               PRIMARY KEY(dt, slot))
```

- `piles_total` = 56,708；`piles_normal` = 54,987（以实际数据为准）；`capacity_total_kw` = 全量桩 `SUM(rated_power_kw)`；`capacity_normal_kw` = 正常状态桩之和。
- `daily_energy_kwh` = `SUM(charge_load)*0.25`，最新 dt；`avg_load_rate = daily_energy_kwh/(capacity_total_kw*24)`。
- `avg_power_kw` = `energy_kwh/24`；`load_rate` 同公式。
- `ads_city_15min.vehicle_count` = 当日该 slot 全部有效 grid 的 `SUM(num_vehicle)`；`charging_vehicle_count` = `SUM(num_vehicle_c)`（清洗后：有效 grid、重复行只计一次）。
- `weekday` 用中文（周二…周一）；`is_weekend` 09-05/09-06=1；`is_fault_day` 09-07=1；`missing_rate` = 该日网侧缺测率（1-观测/(28,110×96)）。
- `ads_kpi` 7 行；KPI 端点取 `dt='2026-09-07'`（或请求 dt）。

### 1.3 区/街道表

```sql
ads_district_daily(dt DATE, xzq_name VARCHAR(32), grid_cnt INT, street_cnt INT, pile_cnt INT, station_cnt INT,
                   capacity_kw DOUBLE, energy_kwh DOUBLE, avg_power_kw DOUBLE, load_rate DOUBLE NULL,
                   vehicle_count BIGINT, charging_vehicle_count BIGINT, avg_daily_traffic DOUBLE,
                   vehicle_pile_ratio DOUBLE NULL, PRIMARY KEY(dt, xzq_name))

ads_district_15min(dt DATE, slot TINYINT, xzq_name VARCHAR(32), charge_load_kw DOUBLE, station_load_kw DOUBLE,
                   pv_gen_kw DOUBLE, vehicle_count BIGINT, charging_vehicle_count BIGINT, is_fault_window TINYINT,
                   PRIMARY KEY(dt, slot, xzq_name))

ads_street_daily(dt DATE, street_code VARCHAR(8), street VARCHAR(64), xzq_name VARCHAR(32), grid_cnt INT,
                 pile_cnt INT, capacity_kw DOUBLE, energy_kwh DOUBLE, load_peak_kw DOUBLE, load_avg_kw DOUBLE,
                 load_rate DOUBLE NULL, vehicle_count BIGINT, charging_vehicle_count BIGINT,
                 avg_daily_traffic DOUBLE, vehicle_pile_ratio DOUBLE NULL, PRIMARY KEY(dt, street_code))

ads_street_15min(dt DATE, slot TINYINT, street_code VARCHAR(8), street VARCHAR(64), xzq_name VARCHAR(32),
                 vehicle_count BIGINT, charging_vehicle_count BIGINT, charge_load_kw DOUBLE, station_load_kw DOUBLE,
                 pv_gen_kw DOUBLE, pile_cnt INT, pile_occupied DOUBLE, is_fault_window TINYINT,
                 PRIMARY KEY(dt, slot, street_code))
```

- 区级 `energy_kwh` = 该区所有功率行 `SUM(charge_load)*0.25`；`capacity_kw` = 该区全量桩额定容量；`load_rate = energy_kwh/(capacity_kw*24)`（`capacity=0` → NULL）。
- 区级 `vehicle_count` = 最新日车流总量；`avg_daily_traffic` = 7 天日车流总量均值；`vehicle_pile_ratio = vehicle_count/pile_cnt`（`pile_cnt=0` → NULL）。街道同上。
- `ads_street_daily` 的 `energy_kwh`/`load_peak_kw`/`load_avg_kw`/`vehicle_count`/`charging_vehicle_count` 来自 `street_daily.csv` 的 `energy_kwh/load_peak/load_avg/veh_day/chg_day`；`load_rate = energy_kwh/(capacity_kw*24)`；`energy_kwh` 已是 `Σ(charge_load)*0.25`。
- `ads_street_15min` 来自 `street_15min.csv`：`vehicle_count←num_vehicle`，`charging_vehicle_count←num_charging`，`charge_load_kw←charge_load`，`station_load_kw←station_load`，`pv_gen_kw←pv_gen`，`pile_cnt←pile_cnt`，`pile_occupied←pile_occupied`。226×7×96 = 151,872（全量）。
- `ads_district_15min` 由 `ads_street_15min` 按 `xzq_name, dt, slot` 求和（`pile_cnt` 不求）；16×7×96 = 10,752。
- 街道码映射固定，所有表/HBase/接口共享。

### 1.4 结构统计表

```sql
ads_pile_type_stats(pile_type VARCHAR(16) PK, label VARCHAR(32), group_key VARCHAR(16), rated_power_kw INT,
                    sort_order INT, pile_count INT, pile_share DOUBLE, capacity_kw DOUBLE, capacity_share DOUBLE)

ads_supply_structure(dimension VARCHAR(16), item_key VARCHAR(32), label VARCHAR(64), pile_count INT, share DOUBLE,
                     sort_order INT, PRIMARY KEY(dimension, item_key))
```

- `pile_share = pile_count/SUM(pile_count)`；`capacity_share = capacity_kw/SUM(capacity_kw)`；容量按全量桩 `rated_power_kw` 求和；12 类行序同 `dim_pile_type.sort_order`。
- `ads_supply_structure`：`dimension='operator'`（6 行，`item_key=operator`，按 `share` 降序；`sort_order` 1..6）、`dimension='year'`（8 行，`item_key=YYYY`，年份升序）、`dimension='status'`（4 行，`item_key=status`，按 `share` 降序或固定：正常、检修、离线、故障）。
- 表共 18 行。

### 1.5 网格快照 + 供需评分（核心）

```sql
ads_grid_snapshot(dt DATE, grid_id VARCHAR(16), xzq_name VARCHAR(32), jd_name VARCHAR(64), lon DOUBLE, lat DOUBLE,
                  pile_cnt INT, station_cnt INT, capacity_kw DOUBLE, pile_type_cnt INT,
                  energy_kwh DOUBLE, avg_load_kw DOUBLE, load_rate DOUBLE NULL,
                  daily_vehicle_count BIGINT, daily_charging_vehicle_count BIGINT,
                  avg_daily_traffic DOUBLE, avg_daily_charging_vehicles DOUBLE,
                  vehicle_pile_ratio DOUBLE NULL,
                  demand_score DOUBLE, supply_score DOUBLE, gap_score DOUBLE, idle_score DOUBLE NULL,
                  gap_rank INT, idle_rank INT NULL,
                  traffic_norm DOUBLE, charging_norm DOUBLE, shortage_norm DOUBLE,
                  PRIMARY KEY(dt, grid_id),
                  KEY idx_gap(dt, gap_score), KEY idx_idle(dt, idle_score), KEY idx_xzq(dt, xzq_name))
```

计算域：`dt=2026-09-07`，全部 **28,110** 个网格（含 23,110 无桩网格）。

- 静态：`pile_cnt`=该 grid 桩数；`station_cnt`=该 grid 站数；`capacity_kw`=全量桩 `SUM(rated_power_kw)`；`pile_type_cnt`=有桩型数（无桩=0）。
- `energy_kwh`=该 grid 当日 `SUM(charge_load)*0.25`（含 0；缺测不补）；`avg_load_kw=energy_kwh/24`；`load_rate=energy_kwh/(capacity_kw*24)`（capacity=0 → NULL）。
- `daily_vehicle_count`=该 grid 09-07 清洗后 `SUM(num_vehicle)`；`daily_charging_vehicle_count`=`SUM(num_vehicle_c)`；`avg_daily_traffic`=7 天各日 `SUM(num_vehicle)` 的均值（7 天总和/7）；`avg_daily_charging_vehicles`=7 天各日 `SUM(num_vehicle_c)` 的均值；`vehicle_pile_ratio=daily_vehicle_count/pile_cnt`（无桩 NULL）。
- 清洗：车侧剔除 `grid_id` 不在 `dim_grid` 的行，并去重（8 列完全重复只保留一行）；数值 `num_*` 按数值汇总。桩/网侧保留原始异常作为数据质量证据；KPI/电量按原始观测（不插补、不剔除负功率/异常放大）——**需在文档明确**。若业务口径改为清洗后电量，须同步全站并记录在 `docs/metrics.md`。
- 分位数（`numpy.percentile` 线性插值；P5/P95/P99 为 5/95/99 百分位）：
  - `traffic_p5, traffic_p99`：全部 28,110 网格的 `avg_daily_traffic`
  - `charging_p5, charging_p99`：全部 28,110 网格的 `avg_daily_charging_vehicles`
  - `capacity_p99`：全部 28,110 网格的 `capacity_kw`
  - 有桩网格（5,000）的 `load_rate_p5, load_rate_p95` 与 `capacity_p95_pile`
  - 全部 28,110 的 `traffic_low_p5, traffic_low_p95`（与上面同一 `avg_daily_traffic` 分位）
- 归一化（`clip(x,a,b)=min(max(x,a),b)`）：
  - `traffic_norm = clip((avg_daily_traffic - traffic_p5)/(traffic_p99 - traffic_p5), 0, 1)`
  - `charging_norm = clip((avg_daily_charging_vehicles - charging_p5)/(charging_p99 - charging_p5), 0, 1)`
  - `shortage_norm = clip(1 - capacity_kw/capacity_p99, 0, 1)`（capacity_p99>0；无桩=1）
  - `low_utilization = 1 - clip((load_rate - load_rate_p5)/(load_rate_p95 - load_rate_p5), 0, 1)`（仅对 `pile_cnt>0` 且 `load_rate` 非空）
  - `low_traffic = 1 - clip((avg_daily_traffic - traffic_low_p5)/(traffic_low_p95 - traffic_low_p5), 0, 1)`
  - `spare_capacity_scale = clip(capacity_kw/capacity_p95_pile, 0, 1)`（有桩网格；闲置容量越大越高）
- 评分：
  - `demand_score = 100 × (0.60×traffic_norm + 0.40×charging_norm)`
  - `supply_score = 100 × clip(capacity_kw/capacity_p99, 0, 1)`
  - `gap_score = 100 × (0.45×traffic_norm + 0.25×charging_norm + 0.30×shortage_norm)`（全部 28,110 有定义）
  - `idle_score = 100 × (0.55×low_utilization + 0.20×low_traffic + 0.25×spare_capacity_scale)`（仅 `pile_cnt>0`；否则 NULL；引入闲置容量项避免大量 0 负载网格在 100 分饱和、失去区分度）
- `gap_rank`：按 `gap_score DESC, avg_daily_traffic DESC, grid_id ASC` 在 28,110 中排名 1..28110。
- `idle_rank`：按 `idle_score DESC, load_rate ASC, grid_id ASC` 在 5,000 有桩网格中排名 1..5000。
- 分位阈值写入 `/data/cpw/state/score_meta.json`（供文档/复算）：`traffic_p5, traffic_p99, charging_p5, charging_p99, capacity_p99, capacity_p95_pile, load_rate_p5, load_rate_p95, traffic_low_p5, traffic_low_p95` 及计数。`/supply-demand/formula` 文案须与此一致。

### 1.6 分时网格（2026-12-25 起全 7 日）

> `ads_grid_snapshot` / `ads_grid_15min` 已扩展为 7 个业务日期。`gap_score` 使用 7 天日均车流/充电车流和静态容量，同一网格 7 日同分；`idle_score` 的负载率按当天计算，`idle_rank` 每日独立排名；阈值统一锚定 2026-09-07，便于跨日比较。`ads_forecast`、`ads_data_quality`、`ads_pile_type_stats`、`ads_supply_structure` 仍为固定/最新口径。

```sql
ads_grid_15min(dt DATE, slot TINYINT, grid_id VARCHAR(16),
               charge_load_kw DOUBLE NULL, station_load_kw DOUBLE NULL, pv_gen_kw DOUBLE NULL,
               vehicle_count BIGINT NULL, charging_vehicle_count BIGINT NULL,
               load_rate DOUBLE NULL, is_fault_window TINYINT,
               PRIMARY KEY(dt, slot, grid_id), KEY idx_grid(dt, grid_id))
```

- 固定 `dt=2026-09-07`；笛卡尔积 5,000 有桩网格 × 96 = **480,000** 行。
- `charge_load_kw`/`station_load_kw`/`pv_gen_kw`：该 grid+slot 的网侧行存在时填值，缺测为 NULL（不得填 0）。
- `vehicle_count`/`charging_vehicle_count`：该 grid+slot 车侧清洗后有行时求 `SUM(num_vehicle)`/`SUM(num_vehicle_c)`；无行为 NULL；有行且为 0 时保留 0。
- `load_rate = charge_load_kw / capacity_kw`（`capacity_kw>0` 且 load 非空；否则 NULL）；瞬时负载率不是日均。
- `is_fault_window=1` 当且仅当 `slot in (69..80)`。
- 分时地图 `points` 只包含该指标非 NULL 的网格；`stats.universe=5000`，`undefined = 5000 - colored`。

### 1.7 预测表

```sql
ads_forecast(dt DATE, slot TINYINT, grid_id VARCHAR(16),
             actual_kw DOUBLE NULL, pred_kw DOUBLE NULL, baseline_kw DOUBLE NULL,
             PRIMARY KEY(dt, slot, grid_id), KEY idx_slot(dt, slot))
```

- 固定 `dt=2026-09-07`，5,000 有桩网格 × 96 = **480,000** 行（候选全集）。
- `actual_kw`：09-07 该 grid+slot 的 `charge_load`（缺测 NULL，不填 0）。
- `baseline_kw`：09-06 同一 grid+slot 的 `charge_load`（缺测 NULL）。
- `pred_kw`：星期感知历史同时段加权模型，使用 09-01..09-04 四个工作日（09-05/06 周末不进入模型，避免周末低负荷拖低周一预测）：
  - 对每个 `grid_id, slot`，优先取 4 个工作日中 **实际值非空** 的日期；权重按日距 09-07 由近到远：`09-04:0.35, 09-03:0.25, 09-02:0.25, 09-01:0.15`，对可用日期的权重归一化后加权平均。
  - 若该 grid+slot 四个工作日全缺测，则 `pred_kw=NULL`。
  - 不做跨 grid 填补、不做缺测插补、不对故障日 09-07 做任何校正（预测必须只使用 09-07 之前的信息）。
- 模型/基线评估由后端在匹配样本上计算；`baseline` 只用于对比，不进入模型权重。
- 预测生成脚本需写出 `metrics` 供校验（WAPE/MAE/RMSE/基线、匹配数）；后端独立复算并返回。

### 1.8 数据质量键值

```sql
ads_data_quality(metric_key VARCHAR(64) PK, metric_value DOUBLE, note VARCHAR(512))
```

必须有下列键（值为原始数量/比率，0–1 比率；`note` 写明口径）：

| 分组 | 键 |
|---|---|
| 故障窗口 | `fault_start_slot`, `fault_end_slot` |
| 09-07 缺测 | `missing_vehicle_rate`, `missing_pile_rate`, `missing_power_rate`, `missing_vehicle_expected`, `missing_vehicle_observed`, `missing_pile_expected`, `missing_pile_observed`, `missing_power_expected`, `missing_power_observed` |
| 09-04 正常日缺测 | `missing_vehicle_normal_rate`, `missing_pile_normal_rate`, `missing_power_normal_rate` |
| 故障窗口缺测率 | `outage_pile_min`, `outage_pile_max`, `outage_power_min`, `outage_power_max` |
| 峰值 | `peak_0907_kw`, `peak_baseline_kw`, `peak_drop_pct`, `peak_baseline_days`（值 4.0，note 写日期） |
| 对账 | `recon_matched_rows`, `recon_median_abs_diff_kw`, `recon_max_abs_diff_kw`, `recon_mismatch_gt_1kw`, `station_ge_charge_violations`, `station_ge_charge_checked`, `night_pv_violations` |
| 行数 | `rows_vehicle`, `rows_pile`, `rows_power` |

口径：

- `missing_pile_rate = 1 - observed/480000`；`missing_power_rate = 1 - observed/2698560`；`missing_vehicle_rate = 1 - observed/2698560`，其中 `observed` = 当日 `grid_id` 有效且该时段至少一行车侧记录的 distinct `(grid_id, slot)` 数（清洗去重后不影响 distinct）；`expected` 为分母。`normal_*` 用 09-04 同日口径。
- `outage_pile_min/max`：09-07 slots 69..80 逐 slot `1 - pile_rows/5000` 的最小/最大；`outage_power_*`：逐 slot `1 - power_rows/28110`。
- 峰值：`peak_0907_kw` = 09-07 逐 slot 全市 `SUM(charge_load)` 的最大值；`peak_baseline_kw` = 09-01..09-04 各日峰值的均值；`peak_drop_pct = (peak_baseline_kw - peak_0907_kw)/peak_baseline_kw`。
- 对账（全 7 天，按 `grid_id + dt + slot` 配对）：
  - 桩侧聚合 `pile_p_sum = SUM(48 个桩型 _p 列)`；
  - 与网侧 `charge_load` 全外连接/匹配；`matched_rows`=两边都有行的配对数；`median_abs_diff_kw`=ABS(charge_load - pile_p_sum) 中位数；`max_abs_diff_kw`=最大值；`mismatch_gt_1kw`=差 >1 kW 的配对数；
  - `station_ge_charge_checked`=所有网侧行数；`station_ge_charge_violations`=`station_load < charge_load - 0.01` 的行数；
  - `night_pv_violations`=`pv_gen > 0.01` 且 `slot` 对应 22:00–06:00（即 slot 89..96 与 1..24）的行数。注：该时段检查以 `slot` 为准；实际若发现 06:00 之前/22:00 之后为 0 应得 0。
- 行数统计：`rows_vehicle`=36,151,694；`rows_pile`=7 天桩侧行数之和；`rows_power`=18,555,489。

## 2. HBase（命名空间 `cpw`）

| 表 | RowKey | 列族:列限定符 | 行数 |
|---|---|---|---|
| `cpw:street_15min` | `{street_code}\|{dt}\|{slot:03d}` | `v:veh`, `v:chg`, `v:load`, `v:station_load`, `v:pv`, `v:pile_cnt`, `v:occupied`, `v:street`, `v:xzq_name` | 151,872 |
| `cpw:street_daily` | `{street_code}\|{dt}` | `v:veh_day`, `v:chg_day`, `v:energy_kwh`, `v:load_peak`, `v:load_avg`, `v:energy_kwh`, `v:piles`, `v:load_kw`?（见下） | 1,582 |
| `cpw:grid_latest` | `{grid_id}` | `v:veh`, `v:chg`, `v:charge_load`, `v:station_load`, `v:pile_cnt`, `v:xzq_name`, `v:jd_name`, `v:lon`, `v:lat` | 28,110 |

- `cpw:street_15min`：`load` 为 `charge_load_kw`；`slot` 3 位补零；`dt` 为 `YYYYMMDD`；`street`/`xzq_name` 可冗余存储便于点查。**后端 `streets/{code}/intraday` 依赖此表**，必须真实装载。
- `cpw:street_daily`：由 `street_daily.csv` 补充 `street_code`/`street`/`xzq_name` 后写入；至少含 `veh_day,chg_day,energy_kwh,load_peak,load_avg,piles`；不要求后端主路径使用。
- `cpw:grid_latest`：来自 `grid_latest.csv`（28,110）；数值列原样写入字符串；`charge_load`/`station_load` 是 96 时段求和（非 kWh）。后端 `/grids/{id}` 必须读取该表。
- 所有 HBase 值按 UTF-8 存储；REST 返回的 base64 值由后端解码。表需 `COMPRESSION=SNAPPY` 可不启用（保持默认可读）。
- HBase 装载用 ImportTsv / MapReduce 或等价可复跑方式；需先 `create_namespace 'cpw'` 和建表（列族 `v`）。

## 3. 状态文件 `/data/cpw/state/`

- `run_meta.json`：
```json
{"pipeline_version":"1.0","generated_at":"2026-12-24T16:00:00+08:00","updated_at":"2026-12-24T16:00:00+08:00",
 "dt":"2026-09-07","data_time":"2026-09-07 23:45:00","range_start":"2026-09-01","range_end":"2026-09-07",
 "rows":{"vehicle":36151694,"pile":0,"power":18555489},
 "mysql_tables":20,"hbase_tables":3,
 "checks":{"kpi":{},"forecast":{},"hbase":{},"hive":{}}}
```
> `updated_at` 为真实流水线完成时间；`generated_at` 为流水线启动时间。`rows` 为 7 天原始行数（pile 以实际为准）。
- `map_scales.json`：
```json
{"dt":"2026-09-07",
 "daily":{"energy":0.0,"load_rate":0.0,"pile_cnt":0.0,"vehicle_pile_ratio":0.0,"traffic":0.0},
 "slot":{"charge_load":0.0,"load_rate":0.0,"traffic":0.0}}
```
数值为 p99 上限（原始量纲）；`slot` 的 p99 取 `ads_grid_15min` 全 96 帧对应非 NULL 值合并后的 p99；`daily` 取 `ads_grid_snapshot` 对应有定义值的 p99。若后端读取不到该文件，应按同口径从 MySQL 自行计算并缓存。
- `score_meta.json`：评分分位阈值与计数（见 1.5）。
- `forecast_meta.json`（可选）：预测脚本评估指标与匹配数，供交叉校验；后端仍以 SQL 复算为准。

## 4. Hive 库表（最小要求）

- `cpw_ods`：`vehicle_15min`、`pile_15min`、`power_15min`，按 `dt STRING` 分区；外部表指向 `/cpw/ods/...`；CSV 含表头（`skip.header.line.count=1`）。
- `cpw_dim`：`dim_grid`、`dim_pile_info`、`dim_station_info`、`dim_pile_profile`、`dim_street`（等价外部/托管表）。
- `cpw_dwd`：`dwd_vehicle_15min`（有效 grid + 去重清洗）、`dwd_pile_15min`（宽表，至少校验 48 列 `_p`）、`dwd_power_15min`；可加 `dwd_pile_long`（39M 行）。DWD 须为真实 Hive 表且有 SQL 可复跑；如行数过大可分区。
- `cpw_dws`：`dws_city_15min`、`dws_city_daily`、`dws_district_daily`、`dws_district_15min`、`dws_pile_type_stats`、`dws_supply_structure`、`dws_grid_snapshot` 等（可由 Hive SQL 产出核心聚合，再由 Python 补齐评分/预测）。
- `cpw_ads`：`ads_forecast` 或关键 ADS 镜像（推荐保留与 MySQL 对应的核心 ADS 表/视图）。

> 关键要求：核心聚合（车/桩/网清洗、日/时段/区/街道/桩型/结构）至少主体由 Hive SQL 在真实 HDFS 数据上执行，不得绕过 Hive/HDFS 直接用 pandas 读全部 CSV 生成所有服务表。允许：① Hive 产出的中间结果由 Python 做评分/预测/格式化；② 对 HBase 导出 CSV（街道/网格快照）做轻量加工。每张表的来源和 SQL 文件写入 `docs/data-lineage.md`。

## 5. 校验基线（验收必需）

- 静态：网格 28,110（16 区、226 街道、357 大网格）；有桩网格 5,000；桩 56,708；正常 54,987；站 11,401；桩型 12；运营商 6。
- 原始行数：车侧 36,151,694；网侧 18,555,489；桩侧以实际为准（7 天）。
- 桩侧不变式 `_t = _o + _f` 违反 0 行（非缺测）；三侧对账中位差 0.000 kW、>1kW 失配 0；`station_load >= charge_load` 违反 0；夜间光伏 0。
- 车侧坏 `grid_id` 14,457 行（故意脏数据）；桩侧负功率 232 行（故意脏数据）。DWD 清洗应剔除坏网格、去重；桩/网原始异常保留并在质量面板说明。
- 各区/街道/桩型合计守恒：Σ区桩数=56,708；Σ区电量=全市日电量；Σ街道日电量=全市日电量（允许浮点 ±1 kWh）；Σ桩型数量=56,708；Σ运营商=56,708；Σ年份=56,708；Σ状态=56,708。
- 预测/评分口径见上；`ads_forecast` 行数 480,000；`ads_grid_15min` 480,000。
