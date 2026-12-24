# CPW 大屏 · 数据血缘（Data Lineage）v1.0

> 数据日期 2026-09-01 ~ 2026-09-07；最新 dt `2026-09-07`。
> 权威模型：`docs/data-model.md`；接口映射：`docs/api-contract.md`；指标口径与实值：`docs/metrics.md`；校验结果：`data-pipeline/reports/validation.md`。
> 所有路径均为 bigdata 主机路径；仓库内脚本位于 `data-pipeline/`。远程执行一律 `python ops/bd.py execf <local-script>`。

## 1. 端到端总览

```
┌─ 源数据 /data/src/cpw/01-数据/ (由 cpw/00-数据构造 build_1..5 生成，seed 20260905) ─────────────┐
│ dim/sh_grid_500m.csv 28,110        dim/pile_info.csv 56,708       dim/station_info.csv 11,401   │
│ dim/grid_pile_profile.csv 24,416   ods/vehicle/dt=YYYYMMDD/vehicle_15min.csv 36,151,694         │
│ ods/pile/dt=YYYYMMDD/charge_15min.csv 3,265,025 (55 列)            ods/power/dt=YYYYMMDD/power_15min.csv 18,555,489 │
│ hbase/{street_dim,street_15min,street_daily,grid_latest}.csv                                    │
└────────────────────────────────────────────────────────────────────────────────────────────────┘
        │  hdfs dfs -put（lead 执行；/cpw/ods/... 原样；/cpw/dim 由 prep_and_upload_dims.sh 上传）
        ▼
HDFS /cpw/ods/{vehicle,pile,power}/dt=YYYYMMDD/*.csv    /cpw/dim/<name>/<name>.csv
        │  Hive cpw_ods.* EXTERNAL TABLE（CSV, skip.header.line.count=1, 分区 dt=YYYYMMDD）
        ▼
Hive cpw_dwd.*（ORC/SNAPPY, 分区 dt=YYYYMMDD）
  dwd_vehicle_15min 36,122,792  ← 有效 grid_id（JOIN dim_grid）+ 8 列完全重复 DISTINCT + slot
  dwd_pile_15min    3,265,025   ← 55 列宽表 + pile_t/o/f/p_sum（原始脏值保留）
  dwd_power_15min   18,555,489  ← 原始 9 列（原始脏值保留）
        │  Hive SQL（MR engine；核心聚合全部在真实 HDFS 数据上执行）
        ▼
Hive cpw_dws.*（ORC）: city/daily/kpi/district/street/pile-type/supply/grid-snapshot/grid-15min/forecast-input/quality-checks
        │  INSERT OVERWRITE DIRECTORY '/cpw/export/exp_*' → hdfs getmerge → /data/cpw/export/*.tsv
        ▼
Python 3.10 预处理（仅评分/预测/质量键/格式化；见 §6）
  score_and_format.py  forecast.py  quality.py  build_street_hbase.py
        │
        ├─► /data/cpw/tsv/ads_grid_snapshot.tsv, ads_forecast.tsv, ads_data_quality.tsv ─┐
        ├─► /data/cpw/stage/ads_*.tsv (header+TSV) → HDFS /cpw/ads/* → Hive cpw_ads 外部表 │
└─► /data/cpw/stage/hbase/*.tsv → HDFS /cpw/hbase/* → ImportTsv(local mode) → HBase cpw:* │
        ▼                                                                                   ▼
MySQL cpw_app（恰好 20 表；PyMySQL LOAD DATA LOCAL INFILE）                    HBase cpw 命名空间 3 表（REST 8085）
        │                                                                                   │
        └──────────────────────────► FastAPI 后端 (/api/v1, cpw_api 只读) ◄────────────────┘
```

## 2. 源数据清单与 HDFS 布局

| 源文件（/data/src/cpw/01-数据/...） | 行数 | HDFS 路径 | 说明 |
|---|---:|---|---|
| `dim/sh_grid_500m.csv` | 28,110 | `/cpw/dim/dim_grid/dim_grid.csv` | 18 列原始 dim → 重排 9 列 dim_grid + street_code |
| `dim/pile_info.csv` | 56,708 | `/cpw/dim/dim_pile_info/dim_pile_info.csv` | 原样列序 |
| `dim/station_info.csv` | 11,401 | `/cpw/dim/dim_station_info/dim_station_info.csv` | 原样列序 |
| `dim/grid_pile_profile.csv` | 24,416 | `/cpw/dim/dim_pile_profile/dim_pile_profile.csv` | 实际 24,416 行（旧文档 21,709）；pile_cnt 合计 56,708 |
| `ods/vehicle/dt=YYYYMMDD/vehicle_15min.csv` | 36,151,694 | `/cpw/ods/vehicle/dt=YYYYMMDD/vehicle_15min.csv` | 8 列 CSV 带表头；~2.1GB |
| `ods/pile/dt=YYYYMMDD/charge_15min.csv` | 3,265,025 | `/cpw/ods/pile/dt=YYYYMMDD/charge_15min.csv` | 55 列 CSV 带表头；~636MB |
| `ods/power/dt=YYYYMMDD/power_15min.csv` | 18,555,489 | `/cpw/ods/power/dt=YYYYMMDD/power_15min.csv` | 9 列 CSV 带表头；~856MB |
| `hbase/street_15min.csv` | 151,872 | 不直接入 HDFS（Python 读本地生成 ImportTsv TSV） | HBase 原始导出基线 |
| `hbase/street_daily.csv` | 1,582 | 同上 | HBase 原始导出基线 |
| `hbase/grid_latest.csv` | 28,110 | 同上 | HBase 原始导出基线 |
| `hbase/street_dim.csv` | 226 | 不加载（其 street_id=STxxxxx 为随机 id，不用于大屏；统一用 S001..S226） | — |

HDFS 其它目录：`/cpw/export/exp_*`（Hive 导出，**17 个**）、`/cpw/hbase/*.tsv`（ImportTsv 输入 3 个）、`/cpw/ads/<table>/<table>.tsv`（cpw_ads 外部表数据 5 个）、`/cpw/warehouse`（Hive 托管表，ORC 约 719MB）。

## 3. Hive 库表与 SQL 血缘

引擎 `mr`（4 vcores / 24GB YARN，单节点）；ODS/DIM 为 TEXTFILE，DWD/DWS 为 ORC+SNAPPY。所有 SQL 位于 `data-pipeline/sql/hive/`，批次列表 `sql/batches/`。

### 3.1 ODS（cpw_ods，EXTERNAL，分区 dt=YYYYMMDD）

| 表 | 行数 | 位置 | 列 | SQL |
|---|---:|---|---|---|
| `vehicle_15min` | 36,151,694 | `/cpw/ods/vehicle` | start_time_15min, grid_id, vehicle_type, num_vehicle, num_vehicle_d, num_vehicle_p, num_vehicle_c, avg_soc | `01_ods.sql` |
| `pile_15min` | 3,265,025 | `/cpw/ods/pile` | grid_id,d,p96,slot,time_idx,horizon + 12 桩型×(_t,_o,_f,_p) 48 列 + swap_orders（55 列） | `01_ods.sql` |
| `power_15min` | 18,555,489 | `/cpw/ods/power` | grid_id,data_date,p96,slot,time_idx,horizon,charge_load,pv_gen,station_load | `01_ods.sql` |

分区值 `dt` = `YYYYMMDD`（与 HDFS `dt=YYYYMMDD` 一致）；`ALTER TABLE ... ADD PARTITION` 在 `01_ods.sql` 中显式 7 天。

### 3.2 DIM（cpw_dim，EXTERNAL over `/cpw/dim/<name>`，由 `prep_dims.py` 生成）

| 表 | 行数 | 来源 / 生成规则 | SQL |
|---|---:|---|---|
| `dim_grid` | 28,110 | sh_grid_500m.csv → grid_id, xzq_name, jd_name, street_code, lon=centroid_x, lat=centroid_y, x_row, y_row, big_grid_id | `02_dim.sql` |
| `dim_district` | 16 | dim_grid 聚合 + adcode 标准区划码 + is_suburban（青浦/松江/奉贤/金山/崇明=1） | 同上 |
| `dim_street` | 226 | (xzq_name, jd_name) 升序 → `S001..S226`；grid_cnt；pile_cnt=该街道桩数（Σ=56,708） | 同上 |
| `dim_pile_info` | 56,708 | pile_info.csv 原样 | 同上 |
| `dim_station_info` | 11,401 | station_info.csv 原样 | 同上 |
| `dim_pile_profile` | 24,416 | grid_pile_profile.csv 原样（用于 pile grids / forecast 候选集） | 同上 |
| `dim_pile_type` | 12 | config.PILE_RATED_KW；group_key ac/dc/v2g/unlimited；sort_order 1..12 = ac, dc_30, v2g_30, dc_60, v2g_60, dc_120, v2g_120, v2g_inf, dc_250, dc_480, dc_inf, dc_1k | 同上 |
| `dim_operator` | 6 | 国网电动, 特来电, 星星充电, 云快充, 小桔充电, 蔚来的（sort_order 1..6） | 同上 |
| `dim_date` | 7 | dt, ymd, weekday(周二..周一), is_weekend(09-05/06), is_fault_day(09-07) | 同上 |
| `dim_slot` | 96 | slot 1..96, time_str HH:MM | 同上 |

`street_code` 规则：按 `(xzq_name, jd_name)` Unicode 升序编号 `S001..S226`，全局唯一、跨 Hive/MySQL/HBase/接口一致（`dim_street` 为唯一权威；HBase 导出 CSV 原 street_id 弃用）。

### 3.3 DWD（cpw_dwd，托管 ORC，分区 dt=YYYYMMDD）

| 表 | 行数 | 构建 SQL | 规则 |
|---|---:|---|---|
| `dwd_vehicle_15min` | **36,122,792** | `03d_dwd_vehicle.sql` | 逐日：`JOIN dim_grid`（MAPJOIN）仅保留有效 grid_id；`SELECT DISTINCT` 8 列完全重复（含 avg_soc）去重；新增 `slot = hour*4 + minute/15 + 1`。剔除：坏 grid **14,457** 行、重复 **14,445** 行。每日 clean：5,221,975 / 5,210,620 / 5,194,004 / 5,197,389 / 5,063,679 / 5,032,096 / 5,203,029。 |
| `dwd_pile_15min` | **3,265,025** | `03c_dwd_pile.sql` | 逐日 map-only 复制 55 列 + 派生 `pile_t_sum/pile_o_sum/pile_f_sum/pile_p_sum`（12 桩型求和，原始脏值保留） |
| `dwd_power_15min` | **18,555,489** | `03b_dwd_power.sql` | 逐日 map-only 复制 9 列（原始脏值保留；负功率/×10 异常不剔除） |

### 3.4 DWS（cpw_dws，托管 ORC）

| 表 | 行数 | SQL | 粒度 / 来源与口径 |
|---|---:|---|---|
| `dws_source_quality` | 7 | `05a_source_quality.sql` | 日：ODS 行数、有效 grid 原始行（vehicle_valid_raw）、DWD clean 行、distinct 有效(grid,slot)、坏 grid、重复行；来源 ODS/DWD/dim_grid |
| `tmp_ods_counts` / `tmp_vehicle_valid_raw` / `tmp_vehicle_coverage` | 7 / 7 / 7 | 同上 | 中间表 |
| `dws_city_15min` | 672 | `05b_city.sql` | dt×slot：power 原始 SUM(charge_load/station_load/pv_gen) FULL OUTER JOIN DWD 清洗 SUM(num_vehicle/num_vehicle_c)（7×96） |
| `tmp_dim_counts` | 1 | `05b_city.sql` | 静态计数/容量（dim_grid/pile_info/station_info/street/district） |
| `dws_city_daily` | 7 | `05b_city.sql` | 日：energy=Σcharge*0.25；peak/peak_slot；avg_load=energy/24；load_rate=energy/(capacity_total*24)；vehicle/charging；missing_rate=1-power_rows/(28,110×96)；原始行数；容量 |
| `dws_kpi` | 7 | `05b_city.sql` | 日 KPI：dim 静态计数 + dws_city_daily + dws_source_quality |
| `dws_pile_type_stats` | 12 | `05c_structure.sql` | dim_pile_type LEFT JOIN dim_pile_info 聚合；容量=全量桩 SUM(rated_power_kw) |
| `dws_supply_structure` | 18 | `05c_structure.sql` | operator 6（share 降序）、year 8（升序）、status 4（正常/检修/离线/故障） |
| `dws_grid_snapshot` | 28,110 | `05d_grid.sql` | dt=09-07 全网格基础指标：静态 dim + power 当日 Σ*0.25 + DWD 当日车流 + DWD 7 日车流/7；评分由 Python 追加 |
| `dws_grid_15min` | 480,000 | `05d_grid.sql` | 5,000 有桩网格 × 96 slot：power 当日按 grid,slot SUM（缺测 NULL，不填 0）+ DWD 车流 SUM（无行 NULL）；load_rate=charge_load/capacity；is_fault_window=slot 69..80 |
| `tmp_street_power_15min` / `tmp_street_vehicle_15min` | 151,872 / 151,872 | `05e_street.sql` | ODS power/DWD vehicle JOIN dim_grid 按 ymd,slot,street_code 聚合（车流用清洗 DWD） |
| `dws_street_15min` | 151,872 | `05e_street.sql` | 226×7×96 全量零填充：车流/充电车流来自 DWD（clean）；负荷/台区/光伏来自 power 原始；pile_cnt 静态；pile_occupied=ROUND(charge_load/30,1)；is_fault_window |
| `dws_street_daily` | 1,582 | `05e_street.sql` | 226×7 最终 ads_street_daily 列：车流 SUM(clean)；energy=ROUND(Σcharge*0.25,1)（Hive 物化值，服务表已修正为未舍入，见 §9）；peak=max；avg=AVG(96 slots)；capacity=桩容量；load_rate=energy/(cap*24)；avg_daily_traffic=7 日车流/7；ratio=日车流/pile_cnt |
| `dws_district_15min` | 10,752 | `05e_street.sql` | 由 `dws_street_15min` 按 dt,slot,xzq_name 求和（data-model §1.3） |
| `tmp_district_*` | 16 / 112 / 112 / 16 | `05e_street.sql` | 区静态、区日电量（由 tmp_street_power 汇总，不 rounding）、区日车流、7 日均车流 |
| `dws_district_daily` | 112 | `05e_street.sql` | 16×7：energy=Σpower*0.25（原始、不 rounding）；capacity/pile/station 静态；load_rate；vehicle=Σ街道 clean 车流；avg_daily_traffic=7 日均；ratio |
| `dws_forecast_input` | 480,000 | `05f_forecast_input.sql` | 5,000 有桩网格×96：l01,l02,l03,l04,l06,l07 = 各日 charge_load（缺测 NULL）；仅取 DWD power 中 pile grids |
| `dws_recon_hist` | 见 `reports/row_counts.json` | `05g_recon_checks.sql` | 全 7 天 power ⋈ dwd_pile（dt,grid_id,slot）的 `ROUND(ABS(charge_load - pile_p_sum),3)` 直方图（桶, 计数）；matched=Σn |
| `dws_power_checks` | 1 | `05g_recon_checks.sql` | 网侧全行：checked_rows、station<charge-0.01 违反、夜间 pv>0.01（slot 89..96/1..24）违反 |
| `dws_pile_checks` | 1 | `05g_recon_checks.sql` | 桩侧：rows、含负 _p 行数、负 _p 单元格数、t≠o+f 行数 |
| `dws_outage_slots` | 24 | `05g_recon_checks.sql` | 09-07 slot 69..80 逐 slot 桩侧/网侧观测行数（用于 outage min/max） |
| `dws_table_counts` | 可选（本次未物化） | `09_counts.sql` | 所有 Hive 表 `COUNT(*)`；为省 ~10min 关键路径未执行，行数证据由 `dws_source_quality`（Hive COUNT）+ 17 个导出文件行数提供；`09_counts.sql`/`10_export_counts.sql` 保留供审计复跑 |

### 3.5 ADS（cpw_ads）

| 对象 | 类型 | 行数 | 位置 / 来源 |
|---|---|---:|---|
| `ads_kpi` | VIEW | 7 | `dws_kpi` |
| `ads_daily_trend` | VIEW | 7 | `dws_city_daily` 12 列 |
| `ads_city_15min` | VIEW | 672 | `dws_city_15min` + `dim_slot.time_str` + is_fault_window |
| `ads_district_daily` | VIEW | 112 | `dws_district_daily` |
| `ads_district_15min` | VIEW | 10,752 | `dws_district_15min` |
| `ads_pile_type_stats` | VIEW | 12 | `dws_pile_type_stats` |
| `ads_supply_structure` | VIEW | 18 | `dws_supply_structure` |
| `ads_grid_15min` | VIEW | 480,000 | `dws_grid_15min` |
| `ads_grid_snapshot_base` | VIEW | 28,110 | `dws_grid_snapshot`（未评分基础列） |
| `ads_grid_snapshot` | EXTERNAL TEXT | 28,110 | `/cpw/ads/ads_grid_snapshot/ads_grid_snapshot.tsv`（score_and_format.py 产出，含评分/排名） |
| `ads_forecast` | EXTERNAL TEXT | 480,000 | `/cpw/ads/ads_forecast/ads_forecast.tsv`（forecast.py 产出） |
| `ads_data_quality` | EXTERNAL TEXT | 38 | `/cpw/ads/ads_data_quality/ads_data_quality.tsv`（quality.py 产出） |
| `ads_street_15min` | EXTERNAL TEXT | 151,872 | `/cpw/ads/ads_street_15min/ads_street_15min.tsv`（Hive export 头部+数据） |
| `ads_street_daily` | EXTERNAL TEXT | 1,582 | `/cpw/ads/ads_street_daily/ads_street_daily.tsv` |

视图/外部表 DDL：`08_ads_views.sql` / `07b_ads_external.sql`。`07_export.sql` 中 `exp_grid_snapshot_base` 即 `dws_grid_snapshot` 的 TSV 导出。

## 4. MySQL `cpw_app`（20 表）逐表血缘

DDL：`data-pipeline/sql/mysql/schema.sql`；装载：`scripts/load_mysql.py`（`cpw_pipe`，`LOAD DATA LOCAL INFILE`，每表 load 后 `COUNT(*)` 断言，`information_schema` 断言 20 表）。行数以 `reports/row_counts.json` 为准。

| # | 表 | 行数 | 上游（Hive / 文件） | 装载文件 | 生成/变换 | 下游 API |
|---:|---|---:|---|---|---|---|
| 1 | `dim_grid` | 28,110 | sh_grid_500m.csv → `cpw_dim.dim_grid` | `/data/cpw/tsv/dim_grid.tsv` | `prep_dims.py`：重命名 lon/lat、补 street_code | `/map/grid` 坐标、`/grids/{id}`、`/streets/top`、`/supply-demand` |
| 2 | `dim_district` | 16 | `cpw_dim.dim_district` | `dim_district.tsv` | prep_dims：adcode/is_suburban/grid_cnt/street_cnt | `/districts/ranking` summary、`/districts/{name}` |
| 3 | `dim_street` | 226 | `cpw_dim.dim_street` | `dim_street.tsv` | prep_dims：S001..S226、grid_cnt、pile_cnt | `/streets/top`、`/streets/{code}`、`/districts/{name}` |
| 4 | `dim_pile_info` | 56,708 | pile_info.csv → `cpw_dim.dim_pile_info` | `dim_pile_info.tsv` | prep_dims 原样 | KPI/pile-types/supply/grid snapshot 的静态来源 |
| 5 | `dim_station_info` | 11,401 | station_info.csv → `cpw_dim.dim_station_info` | `dim_station_info.tsv` | prep_dims 原样 | KPI stations；grid snapshot station_cnt |
| 6 | `dim_pile_type` | 12 | `cpw_dim.dim_pile_type` | `dim_pile_type.tsv` | prep_dims（PILE_RATED_KW/分组/排序） | `/pile-types` |
| 7 | `dim_operator` | 6 | `cpw_dim.dim_operator` | `dim_operator.tsv` | prep_dims | `/supply-structure` |
| 8 | `ads_kpi` | 7 | `exp_kpi` ← `dws_kpi` | `export/kpi.tsv` | Hive 直接导出 | `/kpis` |
| 9 | `ads_daily_trend` | 7 | `exp_daily_trend` ← `dws_city_daily` | `export/daily_trend.tsv` | Hive 直接导出 | `/trends/daily` |
| 10 | `ads_city_15min` | 672 | `exp_city_15min` ← `dws_city_15min`+dim_slot | `export/city_15min.tsv` | Hive 导出（time_str、is_fault_window） | `/trends/intraday?scope=city` |
| 11 | `ads_district_daily` | 112 | `exp_district_daily` ← `dws_district_daily` | `export/district_daily.tsv` | Hive 直接导出 | `/districts/ranking`、`/districts/{name}` |
| 12 | `ads_district_15min` | 10,752 | `exp_district_15min` ← `dws_district_15min` | `export/district_15min.tsv` | Hive 直接导出 | `/trends/intraday?scope=district` |
| 13 | `ads_pile_type_stats` | 12 | `exp_pile_type_stats` ← `dws_pile_type_stats` | `export/pile_type_stats.tsv` | Hive 导出（sort_order） | `/pile-types` |
| 14 | `ads_supply_structure` | 18 | `exp_supply_structure` ← `dws_supply_structure` | `export/supply_structure.tsv` | Hive 导出 | `/supply-structure` |
| 15 | `ads_grid_snapshot` | 28,110 | `exp_grid_snapshot_base` ← `dws_grid_snapshot` | `/data/cpw/tsv/ads_grid_snapshot.tsv` | `score_and_format.py`：9 分位阈值→3 归一化→demand/supply/gap/idle→gap_rank/idle_rank | `/map/grid?slot=0`、`/map/districts`、`/grids/{id}`、`/supply-demand`、`/supply-demand/formula` |
| 16 | `ads_grid_15min` | 480,000 | `exp_grid_15min` ← `dws_grid_15min` | `export/grid_15min.tsv` | Hive 直接导出（load_rate、is_fault_window 在 Hive 算） | `/map/grid?slot>0`、`/map/districts?slot>0` |
| 17 | `ads_street_daily` | 1,582 | `exp_street_daily` ← `dws_street_daily` | `export/street_daily.tsv` | Hive 导出（clean 车流 + 原始负荷 + 静态容量） | `/streets/top`、`/streets/{code}`（可选） |
| 18 | `ads_street_15min` | 151,872 | `exp_street_15min` ← `dws_street_15min` | `export/street_15min.tsv` | Hive 导出（clean 车流；功率原始） | `/trends/intraday?scope=street` 的 MySQL 回落 |
| 19 | `ads_forecast` | 480,000 | `exp_forecast_input` ← `dws_forecast_input` | `/data/cpw/tsv/ads_forecast.tsv` | `forecast.py`：工作日加权 pred；actual=09-07；baseline=09-06 | `/forecast` |
| 20 | `ads_data_quality` | 38 | `exp_source_quality` + `exp_city_15min` + `exp_recon_hist` + `exp_power_checks` + `exp_pile_checks` + `exp_outage_slots` | `/data/cpw/tsv/ads_data_quality.tsv` | `quality.py`：缺测/故障窗口/峰值/对账/行数 38 键 | `/quality` |

### 4.1 关键列血缘

**`ads_kpi`**（每 dt 一行）：`land_grids=COUNT(dim_grid)`；`pile_grids=COUNT(DISTINCT dim_pile_info.grid_id)`；`stations=COUNT(dim_station_info)`；`streets=COUNT(dim_street)`；`districts=COUNT(dim_district)`；`piles_total=COUNT(dim_pile_info)`；`piles_normal=SUM(status='正常')`；`capacity_total_kw=SUM(dim_pile_info.rated_power_kw)`；`capacity_normal_kw=SUM(正常桩 rated_power_kw)`；`daily_energy_kwh=dws_city_daily.energy_kwh`（=Σ raw charge_load×0.25）；`avg_load_rate=energy/(capacity_total_kw×24)`；`vehicles_total=dws_city_daily.vehicle_count`（DWD clean Σnum_vehicle）；`charging_vehicles_total`（DWD clean Σnum_vehicle_c）；`vehicle_rows/pile_rows/power_rows`=当日 ODS 原始行数（7 日合计见 `ads_data_quality.rows_*`）。

**`ads_grid_snapshot`**：
- 静态：`pile_cnt=COUNT(dim_pile_info by grid)`；`station_cnt=COUNT(dim_station_info by grid)`；`capacity_kw=SUM(rated_power_kw)`；`pile_type_cnt=COUNT(DISTINCT pile_type)`。
- 电量：`energy_kwh=Σ dwd_power_15min.charge_load × 0.25`（09-07，缺测不补，含负/异常放大原始值；无行→0）；`avg_load_kw=energy_kwh/24`；`load_rate=energy_kwh/(capacity_kw×24)`（capacity=0→NULL）。
- 车流：`daily_vehicle_count=Σ dwd_vehicle_15min.num_vehicle`（09-07 clean）；`daily_charging_vehicle_count=Σ num_vehicle_c`；`avg_daily_traffic=7 日Σnum_vehicle/7`；`avg_daily_charging_vehicles=7 日Σnum_vehicle_c/7`；`vehicle_pile_ratio=daily_vehicle_count/pile_cnt`（无桩→NULL）。
- 评分列（`score_and_format.py`，与 `score_meta.json` 阈值一致）：
  `traffic_norm=clip((avg_daily_traffic-traffic_p5)/(traffic_p99-traffic_p5),0,1)`；
  `charging_norm=clip((avg_daily_charging_vehicles-charging_p5)/(charging_p99-charging_p5),0,1)`；
  `shortage_norm=clip(1-capacity_kw/capacity_p99,0,1)`；
  `demand_score=100×(0.60×traffic_norm+0.40×charging_norm)`；
  `supply_score=100×clip(capacity_kw/capacity_p99,0,1)`；
  `gap_score=100×(0.45×traffic_norm+0.25×charging_norm+0.30×shortage_norm)`（全 28,110）；
`idle_score=100×(0.55×low_utilization+0.20×low_traffic+0.25×spare_capacity_scale)`（v1.1，2026-12-24 修订），`low_utilization=1-clip((load_rate-load_rate_p5)/(load_rate_p95-load_rate_p5),0,1)`，`low_traffic=1-clip((avg_daily_traffic-traffic_low_p5)/(traffic_low_p95-traffic_low_p5),0,1)`，`spare_capacity_scale=clip(capacity_kw/capacity_p95_pile,0,1)`（`capacity_p95_pile`=5,000 有桩网格 P95=3750.25）；仅 pile_cnt>0（5,000），否则 NULL；
  `gap_rank`：全网格按 (gap_score DESC, avg_daily_traffic DESC, grid_id ASC) 1..28,110；`idle_rank`：有桩网格按 (idle_score DESC, load_rate ASC, grid_id ASC) 1..5,000。

**`ads_grid_15min`**：5,000 有桩网格×96 slot 笛卡尔；`charge_load_kw/station_load_kw/pv_gen_kw`=09-07 该 grid+slot 的 power SUM（缺测 NULL，不填 0）；`vehicle_count/charging_vehicle_count`=该 grid+slot 的 DWD clean SUM（无行 NULL，0 保留）；`load_rate=charge_load_kw/capacity_kw`（load 非空且 capacity>0，否则 NULL）；`is_fault_window=1 iff slot∈[69,80]`。

**`ads_forecast`**：`actual_kw`=09-07 charge_load；`baseline_kw`=09-06 charge_load；`pred_kw=Σ w_d×charge_load_{g,d,slot}/Σw_d`，d∈{09-04:0.35, 09-03:0.25, 09-02:0.25, 09-01:0.15}，仅对实际值非空的日期并归一化权重，四天全缺测→NULL；不使用 09-05/06/07 预测，不插补。
- 指标（`forecast.py`，`forecast_meta.json`）：`WAPE=Σ|pred-actual|/Σactual`、`MAE=mean|pred-actual|`、`RMSE=sqrt(mean((pred-actual)^2))`，样本 = actual&pred 均非空（n_grid_slot）；`baseline_*` 在 actual/pred/baseline 三者均非空同一批（n_baseline_pairs）；`wape_improvement_pp=(baseline_wape-wape)×100`；城市曲线：每 slot 对匹配样本求和；`rmse_city_kw=sqrt(mean((Σpred-Σactual)^2))`（96 slot）；`lower/upper=pred±1.28×rmse_city_kw`。

**`ads_street_daily` / `ads_street_15min` / `ads_district_*`**：见 §3.4 与 §6；区 15min 由街道 15min 聚合；区日电量 = 区全部 power 行×0.25（不 rounding）；街道日电量 MySQL 最终 = `SUM(ads_street_15min.charge_load_kw)×0.25`（未舍入，2026-12-24 修正，见 §9）；车流全部使用 DWD clean（坏 grid 剔除、重复行去重）。

**`ads_data_quality`**（38 键）：
- 缺测：`missing_vehicle_rate=1-vehicle_grid_slots/(28,110×96)`（distinct 有效 grid+slot；09-07 observed=2,525,969 / 09-04=2,529,075）；`missing_pile_rate=1-pile_rows/(5,000×96)`；`missing_power_rate=1-power_rows/(28,110×96)`；`normal_*` 用 09-04；expected/observed 同源。
- 故障窗口：`outage_pile_min/max`、`outage_power_min/max` = 09-07 slot 69..80 逐 slot `1-rows/候选数` 的 min/max（桩 5,000；网 28,110）。
- 峰值：`peak_0907_kw=max_slot Σcharge_load`；`peak_baseline_kw=mean(09-01..04 各日峰值)`；`peak_drop_pct=(baseline-peak0907)/baseline`；`peak_baseline_days=4`。
- 对账：`recon_matched_rows=Σ dws_recon_hist.n`（power ⋈ pile 两边均有的配对数）；`recon_checked_rows`=全部网侧行（18,555,489）；`recon_median_abs_diff_kw`=matched 上 |charge_load-Σ_p| 的加权中位数；`recon_max_abs_diff_kw`；`recon_mismatch_gt_1kw`；`station_ge_charge_violations/checked`；`night_pv_violations`。无桩/桩缺测行不作为 0 参与差值。
- 行数：`rows_vehicle/pile/power`（7 日 ODS 原始行）；补充 `rows_vehicle_clean`、`vehicle_bad_grid_rows`、`vehicle_dup_rows`、`pile_neg_power_rows`、`pile_invariant_violations`。

## 5. HBase `cpw` 命名空间

| 表 | 行数 | RowKey | 列族:列（v:） | 来源 |
|---|---:|---|---|---|
| `cpw:street_15min` | 151,872 | `{street_code}\|{YYYYMMDD}\|{slot:03d}` 例 `S001\|20260907\|072` | `veh, chg, load, station_load, pv, pile_cnt, occupied, street, xzq_name` | `hbase/street_15min.csv` + `dim_street` 映射 street_code（原始导出基线） |
| `cpw:street_daily` | 1,582 | `{street_code}\|{YYYYMMDD}` 例 `S001\|20260907` | `veh_day, chg_day, energy_kwh, load_peak, load_avg, piles, street, xzq_name` | `hbase/street_daily.csv` + `dim_street` |
| `cpw:grid_latest` | 28,110 | `{grid_id}` 例 `76_4` | `veh, chg, charge_load, station_load, pile_cnt, xzq_name, jd_name, lon, lat` | `hbase/grid_latest.csv` + `dim_grid` 的 lon/lat |

- 生成：`scripts/build_street_hbase.py` → `/data/cpw/stage/hbase/{street_15min,street_daily,grid_latest}.tsv`（tab 分隔、无表头、UTF-8 字符串数值）→ `remote/upload_stage.sh` 上传 `/cpw/hbase/` → `remote/hbase_load.sh`：`create_namespace 'cpw'`，重建表（列族 `v`），`hbase org.apache.hadoop.hbase.mapreduce.ImportTsv -Dimporttsv.columns=HBASE_ROW_KEY,v:... <table> /cpw/hbase/<name>.tsv`（默认 tab 分隔；可复跑：disable/drop/create + 重导），`count` 写入 `/data/cpw/out/hbase_counts.json`。
- 语义：三表均为 **raw-export baseline**（有效 grid_id、原始车流含重复行；负荷/电量原始观测）；MySQL/Hive 为 DWD clean。差异仅车侧约 0.04%（见 `docs/metrics.md` §7）。
- 查询（已实测）：`GET http://192.168.0.168:8085/version/cluster` → `2.5.10-hadoop3`；`GET /cpw:street_15min/S001%7C20260907%7C072`（`Accept: application/json`）→ `[{"Row":[{"key":"<base64 rowkey>","Cell":[{"column":"<base64 v:veh>","timestamp":...,"$":"<base64 value>"},...]}]}]`（value/column/key 均 base64；后端解码后得到 `v:veh` 等键）；`GET /cpw:grid_latest/76_4` 同构。
- API 使用：`/streets/{code}/intraday`、`/trends/intraday?scope=street` 读 `cpw:street_15min`（按 rowkey prefix 扫描 `S001|20260907|*`；不可用时回落 MySQL `ads_street_15min`）；`/grids/{id}` 用 `cpw:grid_latest` 做真实点查，`hbase` 字段映射：`veh→veh`、`chg→chg`、`charge_load→charge_load_sum`、`station_load→station_load_sum`、`pile_cnt→pile_cnt`、`xzq_name/jd_name/lon/lat` 同名。

## 6. Python 预处理与状态文件

| 脚本 | 输入 | 输出 |
|---|---|---|
| `score_and_format.py` | `export/grid_snapshot_base.tsv`(28,110×18), `export/grid_15min.tsv`(480,000×10) | `tsv/ads_grid_snapshot.tsv`(MySQL)、`stage/ads_grid_snapshot.tsv`(Hive header)、`state/score_meta.json`、`state/map_scales.json`、`out/score_stats.json` |
| `forecast.py` | `export/forecast_input.tsv`(480,000×8) | `tsv/ads_forecast.tsv`、`stage/ads_forecast.tsv`、`state/forecast_meta.json`、`out/forecast_metrics.json` |
| `quality.py` | `export/{source_quality,recon_hist,power_checks,pile_checks,outage_slots,city_15min}.tsv` | `tsv/ads_data_quality.tsv`、`stage/ads_data_quality.tsv`、`out/quality.json` |
| `build_street_hbase.py` | `hbase/{street_15min,street_daily,grid_latest}.csv`, `dim/dim_street.csv`, `dim/dim_grid.csv` | `stage/hbase/{street_15min,street_daily,grid_latest}.tsv`、`out/hbase_prep.json` |
| `load_mysql.py` | `sql/mysql/schema.sql`, dim CSV, `export/*.tsv`, `tsv/ads_*.tsv` | MySQL 20 表、`logs/mysql_load.json` |
| `validate.py` | MySQL + HBase REST + HBase counts + `export/table_counts.tsv` + state/out JSON + raw CSV 样本 | `reports/*`、`state/run_meta.json` |

状态文件（`/data/cpw/state/`）：
- `run_meta.json`：`updated_at`=校验完成时间；`generated_at`=首个 Hive 批次时间；`rows.vehicle=36,151,694`、`rows.pile=3,265,025`、`rows.power=18,555,489`；`mysql_tables=20`、`hbase_tables=3`；`checks.{kpi,forecast,hbase,hive,validation}`。后端 `/health` 读取 `updated_at`。
- `score_meta.json`：9 阈值（traffic_p5/p99、charging_p5/p99、capacity_p99、load_rate_p5/p95、traffic_low_p5/p95）+ counts + weights + percentile method；`map_scales.json`：`daily.{energy,load_rate,pile_cnt,vehicle_pile_ratio,traffic}`、`slot.{charge_load,load_rate,traffic}` p99（原始量纲）。
- `forecast_meta.json`：模型/权重/指标/误差带/96 slot 曲线/计数（与 `ads_forecast` 复算一致）。

## 7. 运行命令（完整顺序）

见 `data-pipeline/README.md` §3。核心顺序：`prep_and_upload_dims.sh` → `run_hive_01_ddl.sh` → `run_hive_02_dwd.sh` → `run_hive_03_core.sh` → `run_hive_04_recon.sh` → `fetch_exports.sh` → `run_python_prep.sh` → `upload_stage.sh` → `hbase_load.sh` → `run_load_mysql.sh` → `run_validate.sh` → `local_get_reports.ps1`。每个远程脚本经 `python ops/bd.py execf data-pipeline/remote/<script>` 执行，审计记录在 `ops/audit/`。

Hive 批次日志：`/data/cpw/logs/hive/status.tsv`（每步 rc/耗时）、`<step>.log`；Python：`/data/cpw/logs/py/<script>.out`；MySQL：`/data/cpw/logs/load_mysql.out`；校验：`/data/cpw/logs/validate.out`。

## 8. 口径偏差与决策记录

1. **车辆清洗一致性**（lead 2026-12-24 决策）：城市/区/街道/网格 MySQL 聚合全部基于 DWD clean 车流；HBase 三表保留导出 CSV 原始基线（含重复行）。因此 `Σ区=Σ街道=Σ网格=city clean=42,798,841`（09-07）；HBase 车流汇总 42,815,050（+16,209，+0.038%）。电量/负荷两侧一致。
2. **街道来源**：data-model §1.3 原写"来自 street_*.csv"；因导出 CSV 车流含重复行，实际由 Hive 从 DWD clean 重算 `dws_street_15min/daily` 并装载 MySQL（CSV 仅作 HBase 基线与对账）。`ads_street_daily.energy_kwh` 仍按街×日 ROUND(…,1)，Σ街道与全市差在 ±0.4 kWh 内（允许 ±1）。详见 `reports/validation.md`。
3. **故障窗口/峰值跌幅**：实测值入库（桩侧 18.24–18.62%、网侧 16.78–17.02%、跌幅约 15.57%），不采用任务书示例 15.68–15.91% / 7.8%。见 `docs/metrics.md`。
4. **车侧缺测 observed**：按 data-model 仅统计有效 grid_id 的 distinct(grid,slot)（09-07 2,525,969；09-04 2,529,075），较 lead 初始探针（含坏 grid 的 2,528,051 / 2,531,155）少坏 grid 对；已与 lead 确认采用 valid-grid 口径。
5. **日电量**：原始观测含脏负功率/异常放大；09-07 = 2,465,487.45 kWh；不剔除、不插补；KPI 以 DECIMAL(16,2) 存储。
6. **ads_data_quality 行数 38**：必需 32 键 + 6 补充键（`recon_checked_rows`、`rows_vehicle_clean`、`vehicle_bad_grid_rows`、`vehicle_dup_rows`、`pile_neg_power_rows`、`pile_invariant_violations`）。
7. `grid_pile_profile` 实际 24,416 行（旧文档 21,709）；`dim_street` 的 pile_cnt 合计 56,708。

## 9. 最终修订记录（v1.1，2026-12-24 16:50；以 MySQL 服务表 + 本报告为准）

1. **HBase 装载方式（实际执行）**：本集群 HBase 2.5.10 内置 Hadoop 3.2.4/protobuf 与集群 Hadoop 3.3.6 YARN MRAppMaster 不兼容，`ImportTsv` 走 YARN 会 `ClassCastException`。实际由 lead 以本地模式 `-Dmapreduce.framework.name=local` 成功导入（`ops/steps/36,37`），三表行数 151,872 / 1,582 / 28,110，经 HBase shell `count` 与 REST 点查/prefix scan 验证（`reports/hbase_validation.json`）；`remote/hbase_load.sh` 已加入该参数，**不要经 YARN 重载**。HBase 内容为导出 CSV 原始基线（raw-export baseline）。
2. **Hive 3.1.3 COUNT 缺陷与服务层修正**：物化 `dws_grid_snapshot.pile_cnt/station_cnt/pile_type_cnt`、`dws_district_daily.pile_cnt/station_cnt`（来自 `tmp_district_static`）、`dws_pile_type_stats.pile_count` 时为 0（capacity/share 正确）。`score_and_format.py` 从 `dim_pile_info.csv`/`dim_station_info.csv` 重算 grid 静态计数/容量；`ads_district_daily` 计数与比、`ads_pile_type_stats.pile_count` 由 lead 的 `ops/steps/47,49` SQL 修正。现 MySQL：grid Σpile=56,708、Σstation=11,401；district 同；pile_type Σ=56,708（ac=23,772、dc_480=3,689）。**已物化 Hive DWS 的三处计数列保留旧值**，重跑 `05c/05d/05e`（已改为关闭向量化 + `CAST(COUNT AS INT)` + DOUBLE）可修正；服务层/接口/校验以 MySQL 为准。
3. **idle_score v1.1**：`100×(0.55×low_utilization + 0.20×low_traffic + 0.25×spare_capacity_scale)`，`spare_capacity_scale=clip(capacity_kw/capacity_p95_pile,0,1)`，`capacity_p95_pile=3750.25`；`score_meta.json`、`/supply-demand/formula`、`data-model.md`、`api-contract.md` 已同步。`idle_score`/`idle_rank` 仅 5,000 有桩网格；排序同前（idle DESC, load_rate ASC, grid_id ASC）。旧 0.70/0.30 公式作废。
4. **街道日电量修正**：`remote/fix_street_energy.sh`（lead 同意）把 `ads_street_daily.energy_kwh` 更新为 `SUM(ads_street_15min.charge_load_kw)*0.25`（未舍入），并重算 `load_rate`；校验 Σ街道=Σ区=全市（误差<1e-6）。Hive `dws_street_daily`/HBase `cpw:street_daily` 保留街×日 0.1 kWh 舍入基线（旧 Σ 偏差最大 1.20 kWh）；服务表以 MySQL 修正值为准。已 `systemctl restart cpw-web` 清缓存。
5. **missing_rate**：现物化值来自 Hive DECIMAL 运算（8 位截断，如 0.01496354 vs 精确 0.014963536108…，误差<5e-9）；`05b/05b2` 已改 CAST DOUBLE；校验容差 1e-8。`ads_data_quality.missing_*_rate` 不受影响（Python 计算）。
6. **车侧缺测 observed**：valid-grid distinct 口径（09-07 2,525,969 → 6.3957%；09-04 2,529,075 → 6.2806%）；含坏 grid 的 6.32% 口径作废。
7. **对账**：`recon_matched_rows=3,216,159`（power⋈pile 两边均有行，直方图仅 `0.0→3,216,159` 一桶），`recon_checked_rows=18,555,489`（全部网侧行），`recon_median_abs_diff_kw=0.0`、`recon_max_abs_diff_kw=0.0`、`recon_mismatch_gt_1kw=0`；`station_ge_charge_violations=0/18,555,489`；`night_pv_violations=0`；`pile_invariant_violations=0`；`pile_neg_power_rows=386`（含任一负 `_p` 的行，546 个负单元格；旧 README 232 为 `Σ_p<0` 行口径）。
8. **结构实值**：year share 2019 12.2205% … 2026 12.5679% → `year_range_pct=0.4303pp`（任务书 3.52pp 不可复现；`6930..7174` 是桩数）；operator range 0.2434pp；normal 0.969652（54,987/56,708=96.9647%）；ac 23,772/41.920%/166,404kW/2.319%；dc_480 3,689/6.505%/1,770,720kW/24.675%。
9. **可达性/校验**：`reports/validation.md` 274 项全部通过（0 失败）；`run_meta.updated_at` 为校验完成时间；`ads_data_quality` 38 键 = 必需 32 + 补充 6（recon_checked_rows、rows_vehicle_clean、vehicle_bad_grid_rows、vehicle_dup_rows、pile_neg_power_rows、pile_invariant_violations）。
10. **导出数量**：`07_export.sql` 实际 17 个导出（不含可选 `exp_table_counts`）；`09_counts.sql`/`10_export_counts.sql` 未在关键路径执行。
