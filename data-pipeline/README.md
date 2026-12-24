# CPW 上海充电大屏 · 数据流水线（data-pipeline）

> 版本 1.0 · 数据日期 2026-09-01 ~ 2026-09-07 · 最新 dt 2026-09-07
> 权威口径：`docs/data-model.md`、`docs/api-contract.md`；指标实值见 `docs/metrics.md`，血缘见 `docs/data-lineage.md`，校验见 `reports/validation.md`。

## 1. 架构

```
/data/src/cpw/01-数据/ods/{vehicle,pile,power}/dt=YYYYMMDD/*.csv   (原始 CSV, 3.4GB)
        │  hdfs dfs -put (HDFS /cpw/ods/...)
        ▼
Hive cpw_ods.*  (EXTERNAL TEXTFILE, 分区 dt=YYYYMMDD, skip.header.line.count=1)
        │  Hive SQL (MR engine, 4 vcores / 24GB YARN)
        ▼
Hive cpw_dwd.*  (ORC): dwd_vehicle_15min (valid grid + 8列完全重复去重), dwd_pile_15min (55列+汇总), dwd_power_15min
        │  Hive SQL (真实 HDFS 数据上的核心聚合)
        ▼
Hive cpw_dws.*  (ORC): city 15min/daily, kpi, district daily/15min, street daily/15min,
                        pile_type_stats, supply_structure, grid_snapshot, grid_15min,
                        forecast_input, source_quality, recon_hist, power/pile checks, outage_slots
        │  INSERT OVERWRITE DIRECTORY → /cpw/export/exp_* → hdfs getmerge → /data/cpw/export/*.tsv
        ▼
Python 3.10 (runtime, numpy/pandas; 仅做评分/预测/质量键/格式化/HBase 输入整理)
        │  score_and_format.py → ads_grid_snapshot + score_meta/map_scales
        │  forecast.py        → ads_forecast + forecast_meta
        │  quality.py         → ads_data_quality (38 键)
        │  build_street_hbase.py → HBase ImportTsv 输入（原始导出 CSV 基线）
        ▼
MySQL cpw_app (恰好 20 表, cpw_pipe, PyMySQL LOAD DATA LOCAL INFILE)
HBase cpw 命名空间 3 表 (ImportTsv, REST 192.168.0.168:8085)
        │
        ▼
FastAPI 后端 (/api/v1, cpw_api 只读) → 大屏
```

## 2. 目录

```
data-pipeline/
├── README.md
├── remote/                       # 在 bigdata 上执行的脚本（经 python ops/bd.py execf 调用）
│   ├── prep_dims.py              # 生成 10 个 dim CSV（street_code S001..S226 等）
│   ├── prep_and_upload_dims.sh   # prep_dims + hdfs put /cpw/dim
│   ├── deploy_pkg.sh             # 解包 /data/cpw/pkg/pipeline.tar.gz → scripts/sql/pylib
│   ├── hive_batch.sh             # beeline 顺序执行 SQL 列表；写 status.tsv + 每步日志
│   ├── start_batch.sh / run_hive_0{1..4}_*.sh   # 后台启动各批次
│   ├── hive_status.sh            # 轮询：status.tsv、YARN app、HDFS du、最新日志
│   ├── fetch_exports.sh          # /cpw/export/exp_* → /data/cpw/export/*.tsv
│   ├── run_python_prep.sh        # 依次运行 4 个 Python 预处理脚本
│   ├── upload_stage.sh           # HBase 输入 + ADS TSV 上传 HDFS
│   ├── hbase_load.sh             # 建 namespace/tables + ImportTsv + count + REST 探测
│   ├── run_load_mysql.sh         # 应用 schema + LOAD DATA 20 表
│   ├── run_validate.sh           # 独立校验 + run_meta
│   └── diag_*.sh / probe*.sh     # 只读诊断
├── scripts/
│   ├── gen_sql.py                # 生成 ODS 分区、DWD 逐日 INSERT、07_export、07b、08
│   ├── score_and_format.py       # §1.5 评分 + 分位阈值 + map_scales + TSV
│   ├── forecast.py               # §1.7 预测 + 指标 + forecast_meta + TSV
│   ├── quality.py                # §1.8 数据质量键（缺测/对账/峰值/行数）
│   ├── build_street_hbase.py     # HBase 3 表 ImportTsv TSV（export CSV 原始基线）
│   ├── load_mysql.py             # schema + 20 表 LOAD DATA LOCAL INFILE + 行数断言
│   └── validate.py               # 端到端独立校验 + run_meta.json + 报告
├── sql/hive/                     # Hive DDL/DML（见 §4）
├── sql/mysql/schema.sql          # cpw_app 20 表 DDL（DROP+CREATE，幂等）
├── sql/batches/*.txt             # Hive 批次列表
├── vendor/PyMySQL-1.1.1...       # 纯 Python PyMySQL wheel（上传到 /data/cpw/pylib）
├── pkg/pipeline.tar.gz           # 本地打包产物（sql+remote+scripts+vendor）
├── reports/                      # 校验 JSON/MD、KPI、预测/评分/质量/行数报告（从服务器同步）
└── logs/                         # 本地留存的阶段日志（可选）
```

## 3. 复跑步骤（从原始 CSV 到服务表）

所有远程操作在 `F:\bd` 下通过审计网关执行；脚本内 `source /etc/profile.d/bd-env.sh`，凭据只在服务器 `/etc/cpw/secrets.env` 读取，不落盘、不打印。

```powershell
# 0) 前置：原始 CSV 已生成于 /data/src/cpw/01-数据；HDFS 原始数据已上传到 /cpw/ods/{vehicle,pile,power}/dt=YYYYMMDD/
#    Hadoop/Hive(HS2 10000, MR)/HBase(REST 8085)/MySQL 3306 已就绪；cpw_app 已建库、cpw_pipe 已授权。

# 1) 打包并上传部署（本地）
tar -czf data-pipeline\pkg\pipeline.tar.gz -C data-pipeline sql remote scripts vendor
python ops/bd.py exec "mkdir -p /data/cpw/pkg /data/cpw/reports /data/cpw/tsv /data/cpw/ads"
python ops/bd.py put data-pipeline\pkg\pipeline.tar.gz /data/cpw/pkg/pipeline.tar.gz
python ops/bd.py execf data-pipeline\remote\deploy_pkg.sh

# 2) 维表：生成 dim CSV 并上传 HDFS /cpw/dim
python ops/bd.py execf data-pipeline\remote\prep_and_upload_dims.sh --timeout 180

# 3) Hive 批次（后台 + 轮询）
python ops/bd.py execf data-pipeline\remote\run_hive_01_ddl.sh      # 约 15s
python ops/bd.py execf data-pipeline\remote\hive_status.sh
python ops/bd.py execf data-pipeline\remote\run_hive_02_dwd.sh      # 约 13min（power 165s + pile 158s + vehicle 444s）
python ops/bd.py execf data-pipeline\remote\hive_status.sh
python ops/bd.py execf data-pipeline\remote\run_hive_03_core.sh     # 约 10-18min
python ops/bd.py execf data-pipeline\remote\hive_status.sh
python ops/bd.py execf data-pipeline\remote\run_hive_04_recon.sh    # 约 6-10min（对账 join + 33 counts + 18 exports）

# 4) 拉取 Hive 导出 → Python 评分/预测/质量键/HBase 输入
python ops/bd.py execf data-pipeline\remote\fetch_exports.sh --timeout 300
python ops/bd.py execf data-pipeline\remote\run_python_prep.sh --timeout 600
python ops/bd.py execf data-pipeline\remote\upload_stage.sh --timeout 300

# 5) HBase 3 表建表 + ImportTsv + count + REST 探测（约 2-4min）
python ops/bd.py execf data-pipeline\remote\hbase_load.sh --timeout 1200

# 6) MySQL 20 表 schema + LOAD DATA（约 20-40s）
python ops/bd.py execf data-pipeline\remote\run_load_mysql.sh --timeout 300

# 7) 独立校验 + run_meta.json（约 20-40s）
python ops/bd.py execf data-pipeline\remote\run_validate.sh --timeout 300

# 8) 回传报告/状态到本地
powershell -File data-pipeline\local_get_reports.ps1
```

### 3.1 在服务器上手动查看

```bash
cat /data/cpw/logs/hive/status.tsv        # 每步 rc/耗时
tail -20 /data/cpw/logs/hive/<step>.log   # beeline 输出（错误在此）
cat /data/cpw/logs/load_mysql.out         # 20 表行数
cat /data/cpw/reports/validation.md       # 校验摘要
cat /data/cpw/state/run_meta.json         # /health 读取
```

## 4. Hive SQL 批次

| 批次 | 文件 | 作用 |
|---|---|---|
| 01_ddl | `00_databases.sql` | 建 cpw_ods / cpw_dim / cpw_dwd / cpw_dws / cpw_ads |
| | `01_ods.sql` | 3 张 EXTERNAL ODS 表（CSV、`skip.header.line.count=1`）+ 7 天分区（dt=YYYYMMDD） |
| | `02_dim.sql` | 10 张 DIM 外部表（/cpw/dim/<name>） |
| | `03a_dwd_ddl.sql` | DWD 3 表 DDL（ORC/SNAPPY，分区 dt） |
| 02_dwd | `03b_dwd_power.sql` | 7 天逐日 map-only 复制 ODS→DWD（原始异常保留） |
| | `03c_dwd_pile.sql` | 7 天逐日 ODS→DWD 55 列宽表 + pile_t/o/f/p_sum |
| | `03d_dwd_vehicle.sql` | 7 天逐日：JOIN dim_grid 过滤坏 grid + 8 列 DISTINCT 去重 + 计算 slot |
| 03_core | `05a_source_quality.sql` | ODS 行数、有效 grid 原始行、DWD 覆盖 distinct(grid,slot) → dws_source_quality |
| | `05b_city.sql` | dws_city_15min、tmp_dim_counts、dws_city_daily、dws_kpi |
| | `05c_structure.sql` | dws_pile_type_stats、dws_supply_structure（operator/year/status） |
| | `05d_grid.sql` | dws_grid_snapshot（28,110 基础指标）、dws_grid_15min（480,000） |
| | `05e_street.sql` | dws_street_15min/daily（清洗 DWD 车流 + 原始功率）、dws_district_15min/daily |
| | `05f_forecast_input.sql` | dws_forecast_input：5,000×96 的 09-01..04/06/07 charge_load 宽表 |
| 04_recon | `05g_recon_checks.sql` | dws_recon_hist（18.5M×3.2M 对账直方图）、dws_power_checks、dws_pile_checks、dws_outage_slots |
| | `09_counts.sql` | dws_table_counts：全部 Hive 表物化行数（33 项） |
| | `07_export.sql` | 18 个 `INSERT OVERWRITE DIRECTORY` TSV 导出（/cpw/export/exp_*） |
| | `08_ads_views.sql` | cpw_ads 视图：ads_kpi / ads_daily_trend / ads_city_15min / ads_district_daily / ads_district_15min / ads_pile_type_stats / ads_supply_structure / ads_grid_15min / ads_grid_snapshot_base |
| | `07b_ads_external.sql` | cpw_ads 外部表：ads_grid_snapshot / ads_forecast / ads_data_quality / ads_street_15min / ads_street_daily（/cpw/ads/*，Python 上传） |

Hive 引擎固定 `mr`（未安装/未启用 Tez）；MR 关键调优：8 reducers、map 1.5GB / reduce 3GB、ORC+SNAPPY、map-side 聚合、dim/小表 `MAPJOIN`、按天分区裁剪、`hive.compute.query.using.stats=false`。核心聚合全部由 Hive SQL 在 HDFS 真实数据上完成；Python 仅做评分/预测/质量键/格式化/MySQL-HBase 装载。

## 5. MySQL `cpw_app`（恰好 20 表）

`sql/mysql/schema.sql`（DROP+CREATE）→ `scripts/load_mysql.py`：
- 维度 7 表：`dim_grid`(28,110)、`dim_district`(16)、`dim_street`(226)、`dim_pile_info`(56,708)、`dim_station_info`(11,401)、`dim_pile_type`(12)、`dim_operator`(6)。
- 服务 13 表：`ads_kpi`(7)、`ads_daily_trend`(7)、`ads_city_15min`(672)、`ads_district_daily`(112)、`ads_district_15min`(10,752)、`ads_pile_type_stats`(12)、`ads_supply_structure`(18)、`ads_grid_snapshot`(28,110)、`ads_grid_15min`(480,000)、`ads_street_daily`(1,582)、`ads_street_15min`(151,872)、`ads_forecast`(480,000)、`ads_data_quality`(38)。
- 装载：PyMySQL（vendored 1.1.1，`/data/cpw/pylib`）+ `LOAD DATA LOCAL INFILE`（TSV，`\N`→NULL）；每表 load 后 `COUNT(*)` 与预期断言一致，失败即退出；`information_schema` 断言恰好 20 表。凭据运行时读 `/etc/cpw/secrets.env`。

## 6. HBase `cpw` 命名空间

| 表 | RowKey | 列族:列 | 行数 | 来源 |
|---|---|---|---:|---|
| `cpw:street_15min` | `{street_code}\|{YYYYMMDD}\|{slot:03d}` | `v:veh,v:chg,v:load,v:station_load,v:pv,v:pile_cnt,v:occupied,v:street,v:xzq_name` | 151,872 | HBase 导出 CSV（原始基线） |
| `cpw:street_daily` | `{street_code}\|{YYYYMMDD}` | `v:veh_day,v:chg_day,v:energy_kwh,v:load_peak,v:load_avg,v:piles,v:street,v:xzq_name` | 1,582 | HBase 导出 CSV（原始基线） |
| `cpw:grid_latest` | `{grid_id}` | `v:veh,v:chg,v:charge_load,v:station_load,v:pile_cnt,v:xzq_name,v:jd_name,v:lon,v:lat` | 28,110 | grid_latest.csv + dim_grid lon/lat |

- 装载：`/data/cpw/scripts/build_street_hbase.py` 生成 `street_15min.tsv / street_daily.tsv / grid_latest.tsv`（tab 分隔、无表头）→ HDFS `/cpw/hbase/` → `hbase org.apache.hadoop.hbase.mapreduce.ImportTsv -Dimporttsv.columns=HBASE_ROW_KEY,...`；`hbase_load.sh` 可复跑（disable/drop/create + 重新导入）。
- 注意：HBase 三表按 data-model §2 取 **导出 CSV 原始基线**（有效 grid、含车侧 2,079 条重复行的原始车流）；MySQL/Hive 所有车流聚合使用 **DWD 清洗口径**。两者电量/负荷完全一致，车流差 0.04%（见 docs/metrics.md §7）。

## 7. 状态文件 `/data/cpw/state/`

- `run_meta.json`：`/health` 读取；`generated_at`=首个 Hive 批次时间，`updated_at`=校验完成时刻（+08:00）。
- `map_scales.json`：日/分时各指标 p99（原始量纲），由 `score_and_format.py` 写入。
- `score_meta.json`：9 个分位阈值 + 计数 + 权重 + 方法。
- `forecast_meta.json`：模型、权重、指标、城市逐 slot 曲线、误差带。

## 8. 校验与报告

`reports/`（服务器 `/data/cpw/reports/` 同步）：
- `validation.md` / `validation.json`：全部检查项（行数、守恒、KPI、评分复算、预测复算、HBase 点查、Hive 行数）。
- `kpi_actual.json`：KPI 与 7 日趋势实际值、缺测/对账/峰值。
- `score_validation.json`：阈值、评分分布、Top 榜、map_scales 复算。
- `forecast_validation.json`：WAPE/MAE/RMSE/基线/城市曲线复算。
- `hbase_validation.json`：REST 版本、点查样例（含 base64 解码）、prefix scan、raw-vs-clean 差异。
- `row_counts.json`：MySQL 20 表 / HBase 3 表 / Hive / 守恒。
- `data_quality_keys.json`：38 个质量键与口径 note。
- `reports/server/`：回传的 state/out/Hive 批次状态/各脚本输出原始快照。

## 9. 已知口径差异（非缺陷）

1. 故障窗口缺测率实测 **桩侧 18.24%–18.62%、网侧 16.78%–17.02%**，峰值跌幅实测 **15.57%**；任务书示例值 15.68–15.91% / 7.8% 在给定 seed 数据上不可复现，按实际值入库并记录。
2. 日充电量使用 **原始观测**（含脏负功率/×10 异常放大，未剔除、不插补）：09-07 = 2,465,487.45 kWh（KPI 表 DECIMAL(16,2) 2,465,487.45）。
3. 车流口径：MySQL/Hive 全部使用 DWD 清洗（坏 grid 剔除 + 8 列完全重复去重）；HBase 三表为导出 CSV 原始基线，含 2,079 条重复行（09-07 42,815,050 vs 清洗 42,798,841，+0.038%）——电量/负荷不受影响。
4. 街道日电量按街×日四舍五入到 0.1 kWh（与导出 CSV 一致），Σ街道与全市日电量差实测在 ±0.4 kWh 内（校验容差 ±1 kWh）；区级电量不 rounding，Σ区 = 全市。
5. `grid_pile_profile.csv` 实际 24,416 行（任务书旧文档写 21,709）；`dim_pile_profile` 24,416 行，pile_cnt 合计 56,708，与 pile_info 一致。
6. `ads_data_quality` 38 键 = 数据模型必需 32 键 + 6 个补充键（`recon_checked_rows`, `rows_vehicle_clean`, `vehicle_bad_grid_rows`, `vehicle_dup_rows`, `pile_neg_power_rows`, `pile_invariant_violations`）。
7. 对账 `recon_matched_rows` 为网侧与桩侧宽表 inner join 的配对数；`recon_checked_rows` = 全部网侧行（18,555,489）。无桩网格/桩侧缺测行不按 0 参与差值统计。

## 10. 最终交付修订（v1.1，2026-12-24 16:50 校验通过）

- **当前状态**：MySQL `cpw_app` 20 表已装载；HBase `cpw` 3 表已装载（151,872 / 1,582 / 28,110）；`/api/v1/health=ok`；独立校验 `reports/validation.md` **274 项检查 / 0 失败**；`run_meta.updated_at` = 校验完成时间（`/data/cpw/state/run_meta.json`，同时回传 `reports/server/state/`）。
- **HBase ImportTsv 本地模式**：本集群 HBase 2.5.10 自带 Hadoop 3.2.4/protobuf 与集群 Hadoop 3.3.6 YARN MRAppMaster 不兼容，走 YARN 会 `ClassCastException`；实际由 lead 以 `-Dmapreduce.framework.name=local` 的 ImportTsv 装载成功（`ops/steps/36,37`），不经 YARN。`remote/hbase_load.sh` 已带该参数与注释，**不要重载 HBase**。`hbase_counts.sh` 只读 count + REST 探测。
- **Hive 3.1.3 向量化 COUNT 缺陷**：`05c/05d/05e` 物化时 `pile_count/pile_cnt/station_cnt/pile_type_cnt` 被写成 0（capacity/share 正确）。服务层修正：`score_and_format.py` 从 dim CSV 重算 grid 静态计数/容量；MySQL district 计数/比、pile_type 计数由 lead `ops/steps/47,49` SQL 修正。`05c_structure.sql`/`05d_grid.sql`/`05e_street.sql` 已改为**关闭向量化 + CAST COUNT INT + DOUBLE 运算**以便复跑；已物化 Hive DWS 的该 3 处计数保留旧值，以 MySQL 为准（详见 `docs/metrics.md §11`）。
- **闲置分 v1.1**：`idle_score=100×(0.55×low_utilization+0.20×low_traffic+0.25×spare_capacity_scale)`，`spare_capacity_scale=clip(capacity_kw/capacity_p95_pile,0,1)`（`capacity_p95_pile=3750.25`）；`score_meta.json`/`formula`/`data-model`/`api-contract` 已同步；`plot` 阈值新增 `capacity_p95_pile`。
- **街道日电量**：经 lead 同意，`remote/fix_street_energy.sh` 将 MySQL `ads_street_daily.energy_kwh` 置为 `SUM(ads_street_15min.charge_load_kw)×0.25`（未舍入）并重算 `load_rate`，Σ街道=Σ区=全市（误差<1e-6）；HBase/CSV 保留 0.1 kWh 舍入基线；已重启 `cpw-web` 清缓存。`ads_street_daily` 的 Hive 导出（`exp_street_daily`）仍为 ROUND(…,1) 版本，服务表以修正后 MySQL 为准。
- **missing_rate**：当前趋势表值为 Hive DECIMAL 8 位截断（误差<5e-9）；SQL 已改 DOUBLE；校验容差 1e-8。`ads_data_quality` 的车侧缺测用 valid-grid distinct（6.3957%/6.2806%）。
- **行数证据**：17 个 Hive 导出 + `dws_source_quality`（Hive COUNT）+ MySQL `COUNT(*)` 断言；`09_counts.sql`/`10_export_counts.sql` 为可选审计脚本，未在关键路径执行（`dws_table_counts` 未物化）。
- **导出/报告**：`reports/`（validation.*、kpi_actual、score_validation、forecast_validation、hbase_validation、row_counts、data_quality_keys）；`reports/server/{reports,state,out,logs,hive_status.tsv}` 为服务器快照。
- **最终实测摘要**：KPI 09-07 energy 2,465,487.45 kWh；avg_load_rate 0.0143153；vehicles 42,798,841；capacity 7,176,144；peak 204,550.6 kW；peak_drop 15.57%；recon matched 3,216,159 / checked 18,555,489（全 0 差）；forecast WAPE 0.468551 vs baseline 0.535324（+6.6773pp），MAE 9.9757 vs 11.3941，RMSE 30.4731 vs 35.4976，n=463,209/456,297；gap P50 31.23 / P99 83.49 / max 96.42；idle P50 62.73 / max 98.27；year_range 0.43pp；normal_share 0.969652。
