# 验收记录（可复现）

> 验收环境：`bigdata` 192.168.0.168，Tailscale 地址 `100.64.0.1`（`tailscale0`），公网 IP `116.63.111.56`；本地工作区 `F:\bd`；本机 `laptop-260728` 在 tailnet（`100.64.1.4`）。Web/防火墙沿革：`192.168.0.168:8000`（UFW 生效）→ `127.0.0.1:8000`（18:10）→ `100.64.0.1:8000`（18:54）→ `0.0.0.0:8000` + UFW 放行（22:25–22:26）→ **`0.0.0.0:8000` 且 UFW 停用、卸载、清理（22:34 起，当前无主机防火墙，用户最新要求）**；各阶段结果保留。  
> 验收时间：2026-12-24（+08:00）。证据文件：`docs/evidence/`、`ops/audit/`、`data-pipeline/reports/`、`frontend/screenshots/`。  
> 本文件只记录**实际执行并取得的结果**；未执行的项目明确标注为“未执行/局限”，不冒充通过。

## 1. 结论摘要

| 维度 | 结果 | 证据 |
|---|---|---|
| 环境与约束 | 单机原生部署；无 Docker；Hadoop 3.3.6 伪集群；Hive 3.1.3 / HBase 2.5.10-hadoop3 / MySQL 8.0.46；服务 systemd 化 | §2 |
| 数据构造与校验 | 原始数据 3,669 MB；`verify_data.py` 与基线一致（车侧 36,151,694 行、网侧 18,555,489 行等） | §3、`docs/evidence/dataset-validation.json` |
| Hive / MySQL / HBase | Hive ODS/DWD/DWS/ADS 真实执行；MySQL `cpw_app` **20 张表**；HBase `cpw` **3 张表**；服务层数字通过守恒/对账校验 | §4 |
| 后端/API | 169 项单元测试通过；20 个业务路径 + OpenAPI/docs；真实 MySQL/HBase/状态文件联调；7 日 API 验收 183/0 | §5、§11、`docs/evidence/api-acceptance.json` |
| 前端/大屏 | 三分辨率无滚动/等比缩放；28,110 点、区划聚合、96 帧播放、三级联动、口径浮层、容错；真实数据 E2E | §6、`docs/evidence/frontend-acceptance.json`、截图 |
| 安全 | **当前 UFW 已按用户要求卸载（无主机防火墙），Web 监听 `0.0.0.0:8000`；实测公网可直达 8000 以及 3306/8085/8086/8088/9870/16010/16030/10000/10002/9083/2181/9000/16000/16020 等后端端口；云侧防护未拦截；无登录/TLS。必须立即在云安全组或恢复主机防火墙收紧** | §7、§7.4 |
| 审计 | 远程操作自动留痕（本地 + 服务器副本；交付期 5 分钟计划任务镜像已清理）；日志密钥扫描 0 命中 | §8、`ops/audit/` |
| 已知差异 | 任务书示例 7.8%/15.68–15.91、郊区口径、部分资产行数；按实测与生成数据如实记录 | §9 |
| 未执行/新增 | D4 设计说明 PDF 已按 2026-12-25 用户要求生成（12 页，见 §15）；D5 录屏未生成；未执行整机 reboot（已完成 systemd 全停→启动冷启动验证） | §9、§15 |

## 2. 环境与约束

| 检查 | 实测 | 结论 |
|---|---|---|
| 单机 | `hostname=bigdata`，`192.168.0.168/24`；4 vCPU；30 GiB 内存（可用 30 GiB）；`/data` 40 GB 独立挂载 | 符合 |
| 数据盘 | `/data` 40G：已用 13G、可用 25G（35%）；`/` 9.8G：已用 5.2G、可用 4.1G（56%）；HDFS Remaining 23.69 GB；内存 30Gi 已用 7.3Gi | 符合（数据盘承载全部数据与组件） |
| Docker/容器 | `docker`/`podman`/`containerd` 命令均不存在，无容器运行时进程 | 禁止项未违反 |
| 版本 | Java `1.8.0_514`；Hadoop `3.3.6`；Hive `3.1.3`；HBase `2.5.10-hadoop3`；MySQL `8.0.46`；Python `3.10.15`（cpw 运行时）/`3.10.12`（系统）；Node 本地构建 `v26.15.0` | Hadoop 3 主版本；其余均为支持 Hadoop 3 的发行版 |
| HDFS 伪集群 | 单机部署 1 NameNode、1 DataNode、1 SecondaryNameNode、1 ResourceManager、1 NodeManager；`fs.defaultFS=hdfs://bigdata:9000`；`dfs.replication=1`；`Live datanodes (1)` | 符合“HDFS 伪集群” |
| 原生部署 | `/data/opt/{hadoop-3.3.6,hive,hbase}` 原生发行包；systemd 单元；MySQL 系统包；无容器 | 符合 |
| 服务管理 | `cpw-hdfs-*`、`cpw-yarn-*`、`cpw-hbase-*`、`cpw-hive-*`、`cpw-web` 全部 `active (running)` 且 `enabled`；`systemctl --failed` 0 项；MySQL enabled | 见 `docs/evidence/infra.txt` |
| 开机自启 | 所有 `cpw-*` 单元已 `systemctl enable`；依赖顺序见 `deploy/systemd/`；已执行一次完整的 systemd 冷启动（全部 `cpw-*` 停止后按依赖启动）验证；**未执行整机 reboot**（见 §9 局限） | 冷启动通过；整机重启未测 |

> 安装顺序与一次性步骤保存在 `ops/steps/`，systemd 单元在 `deploy/systemd/`。安装过程中发现并修复：YARN NodeManager 缺少 mapreduce_shuffle 辅助服务、Hive 3.1.3 的 Guava 19 与 Hadoop 3.3.6 冲突（替换为 Hadoop 的 Guava 27）、MySQL 8 元数据库索引宽度（latin1）、HBase REST 2.5.10 `-i` 信息端口与 REST 端口冲突（`-p 8085 -i 8086`）。

## 3. 原始数据构造与官方校验

执行：`cd /data/src/cpw && ./run_all.sh`（`SEED=20260905`；cpw 自带 Python 3.10.15 / numpy 2.2.6 / pandas 2.2.3 / shapely 2.1.1）；15:15 完成。官方校验输出保存为 `docs/evidence/dataset-validation.json`。

| 项 | 实测 | 任务书/参考基线 | 结论 |
|---|---|---|---|
| 网格主数据 | 28,110 行 × 18 列；16 区；226 街道；357 大网格 | 28,110 / 16 / 226 / 357 | 一致 |
| 有桩网格 / 桩 / 站 / 桩型 | 5,000 / 56,708 / 11,401 / 12 | 同 | 一致 |
| 充电桩状态 | 正常 54,987；故障 587；检修 572；离线 562 | 正常 54,987 | 一致 |
| 装机容量 | 全量 7,176,144 kW；正常 6,972,965 kW | 同 | 一致 |
| 车侧 | 36,151,694 行；车型 6；坏 `grid_id` 14,457 行（故意脏数据）；d+p+c≤num 违反 0 | 36,151,694；坏 14,457 | 一致 |
| 桩侧 | 3,265,025 行；55 列；`t=o+f` 违反 0；负功率 232 行（故意脏数据） | 约 327 万；55 列；负功率 232 | 一致（行数按实际 3,265,025） |
| 网侧 | 18,555,489 行 | 18,555,489 | 一致 |
| 三侧对账（源数据校验） | 中位差 0.000 kW；>1kW 0 条 / 18,555,489；`station_load≥charge_load` 违反 0；夜间光伏>0 0 行 | 同 | 一致 |
| 体量 | 3,669 MB；最大文件 `vehicle_15min.csv` 2,080 MB | 参考 JSON 写 3,728 MB / 2,116 MB（外部包 README 称约 3.7 GB） | 实测 3,669 MB，与参考 JSON 略有差异；行数/字段/校验项一致 |

> 数据构造按任务包原样执行，未修改生成脚本；坏 `grid_id`、负功率、重复行等“教学陷阱”保留在 ODS，用于清洗与数据质量展示。

### 3.1 DWD 清洗结果（Hive 真实执行）

| 项 | 数值 |
|---|---|
| DWD 车侧（有效网格 + 8 列完全重复去重） | **36,122,792 行**（7 天） |
| 剔除坏 `grid_id` | 14,457 行 |
| 剔除有效网格中的完全重复行 | 14,445 行 |
| DWD 桩侧（宽表，原始异常保留） | 3,265,025 行 |
| DWD 网侧（原始异常保留） | 18,555,489 行 |
| 09-07 车侧 clean 网格×时段覆盖 | 2,525,969 / 2,698,560 → 缺测 6.3957% |
| 09-04 车侧 clean 网格×时段覆盖 | 2,529,075 / 2,698,560 → 缺测 6.2806% |

> 车侧缺测率为“有效 `grid_id` 的网格×时段覆盖率”；不含坏 `grid_id`。桩/网侧保留全部观测与异常；不插补。

## 4. 数据链路与表装载

流水线最终校验（`validate.py`，`data-pipeline/reports/validation.md`）：**274 项检查 / 0 失败**；覆盖 20 张 MySQL 表精确行数、17 个 Hive 导出、HBase 3 表计数与样本/前缀扫描、KPI/守恒/评分/预测/质量/公式与重算一致性。

### 4.1 Hive

真实在 HDFS `/cpw/ods` 上执行：外部表 `cpw_ods` → 清洗 `cpw_dwd` → 维度 `cpw_dim` → 汇总 `cpw_dws` → 导出 `cpw_ads`。SQL 位于 `data-pipeline/sql/hive/`，逐表血缘见 `docs/data-lineage.md`。

| 层 | 表 / 行数（实测） |
|---|---|
| `cpw_ods`（外部表，21 个分区） | `vehicle_15min` 36,151,694；`pile_15min` 3,265,025；`power_15min` 18,555,489 |
| `cpw_dim` | `dim_grid` 28,110；`dim_pile_info` 56,708；`dim_station_info` 11,401；`dim_pile_profile` 24,416；`dim_street` 226；`dim_district` 16；`dim_pile_type` 12；`dim_operator` 6；`dim_date` 7；`dim_slot` 96 |
| `cpw_dwd`（ORC，按 dt 分区） | `dwd_vehicle_15min` **36,122,792**（坏网格 14,457 剔除；有效网格重复 14,445 去重）；`dwd_pile_15min` 3,265,025；`dwd_power_15min` 18,555,489 |
| `cpw_dws`（ORC） | `dws_city_15min` 672；`dws_city_daily` 7；`dws_kpi` 7；`dws_district_daily` 112；`dws_district_15min` 10,752；`dws_street_daily` 1,582；`dws_street_15min` 151,872；`dws_pile_type_stats` 12；`dws_supply_structure` 18；`dws_grid_snapshot` 28,110；`dws_grid_15min` 480,000；`dws_forecast_input` 480,000；`dws_source_quality` 7；`dws_outage_slots` 24；`dws_power_checks` 1；`dws_pile_checks` 1；`dws_recon_hist` 由 `dws_recon_hist` 导出（见质量对账） |

> 说明：Hive 实际执行中，MR 作业在 4 核单节点上有大量每作业固定开销；共完成 DDL/清洗/汇总/对账/导出多批次，关键步骤耗时见 `data-pipeline/reports/` 与 `ops/audit`。DWS 行数由 Hive 导出文件行数与校验脚本核对（`09_counts` 可选项未在关键路径执行，最终以导出/MySQL/HBase 实测为准）。

### 4.2 MySQL `cpw_app`（20 张表）

由 `data-pipeline/scripts/load_mysql.py` 使用 `cpw_pipe` 写入服务表；`LOAD DATA LOCAL INFILE`；逐表实际行数：

| 表 | 行数 | 表 | 行数 |
|---|---:|---|---:|
| `dim_grid` | 28,110 | `ads_district_15min` | 10,752 |
| `dim_district` | 16 | `ads_pile_type_stats` | 12 |
| `dim_street` | 226 | `ads_supply_structure` | 18 |
| `dim_pile_info` | 56,708 | `ads_grid_snapshot` | 28,110 |
| `dim_station_info` | 11,401 | `ads_grid_15min` | 480,000 |
| `dim_pile_type` | 12 | `ads_street_daily` | 1,582 |
| `dim_operator` | 6 | `ads_street_15min` | 151,872 |
| `ads_kpi` | 7 | `ads_forecast` | 480,000 |
| `ads_daily_trend` | 7 | `ads_data_quality` | 38 |
| `ads_city_15min` | 672 | | |
| `ads_district_daily` | 112 | **合计** | **20 张表** |

> 以 `load_mysql.py` 的逐表 `COUNT(*)` 输出为准（`data-pipeline/reports/mysql_load.json`），所有期望行数校验通过；20 张表集合与 `docs/data-model.md` 完全一致。`ads_data_quality` 38 行为键值指标（见 `docs/metrics.md`）。

### 4.3 HBase `cpw` 命名空间

| 表 | RowKey 规则 | 实测行数 | 装载 |
|---|---|---:|---|
| `cpw:grid_latest` | `{grid_id}` | **28,110** | ImportTsv 本地模式；Bad Lines=0；REST 点查 `118_139` 返回 9 列 |
| `cpw:street_daily` | `{street_code}\|{YYYYMMDD}` | **1,582** | 同上；Bad Lines=0 |
| `cpw:street_15min` | `{street_code}\|{YYYYMMDD}\|{slot:03d}` | **151,872** | 同上；Bad Lines=0 |

- HBase REST：`GET /version/cluster` → `2.5.10-hadoop3`；带 `Accept: application/json` 点查返回 base64 `Row/Cell`；前缀 glob `S001|20260907|*` 返回 96 行（200）；scanner PUT 返回 201。后端 `/streets/{code}/intraday` 走 HBase，`/grids/{id}` 读取 `cpw:grid_latest`。
- 数据来源：任务包 `01-数据/hbase/*.csv`（原始导出基线；街道车流含重复行，电量一致）；`street_code` 使用 `S001..S226` 映射（任务包 `street_dim` 的 `STxxxxx` 为进程随机 hash，不复用）。TSV 由 `build_street_hbase.py` 生成；`ImportTsv` 因 HBase hadoop3 自带 Hadoop 3.2.4 客户端与集群 3.3.6 的 YARN MRAppMaster protobuf 冲突，使用 `-Dmapreduce.framework.name=local` 完成（详见 `docs/data-lineage.md`、`docs/operations.md`）。

### 4.4 守恒与一致性

| 校验 | 实测 | 结论 |
|---|---|---|
| 全区桩数 / 容量 | `Σ ads_district_daily.pile_cnt=56,708`；`Σ capacity_kw=7,176,144`；`Σ station_cnt=11,401`（09-07） | 与全量一致 |
| 全区日充电量 | `Σ district.energy_kwh=2,465,487.45` = `ads_kpi.daily_energy_kwh` = 全市 15 分钟积分 | 一致 |
| 街道汇总 | `Σ ads_street_daily.pile_cnt=56,708`；`Σ capacity_kw=7,176,144`；`Σ energy_kwh=2,465,488.30`（各街道按 0.1 kWh 取整，较全市 +0.85 kWh） | 一致（容差 ±1 kWh） |
| 网格快照 | `Σ pile_cnt=56,708`；`Σ station_cnt=11,401`；`Σ capacity_kw=7,176,144`；`Σ energy_kwh=2,465,487.45`；28,110 唯一网格；5,000 有桩 / 23,110 无桩 | 一致 |
| 桩型结构 | `Σ pile_count=56,708`；`Σ capacity_kw=7,176,144`；`ac` 23,772 / 166,404；`dc_480` 3,689 / 1,770,720 | 与 `dim_pile_info` 一致 |
| 供给侧结构 | 运营商 6 行、年份 8 行、状态 4 行，各自 `Σ pile_count=56,708`；正常 54,987；年份极差 0.43pp；运营商极差 0.24pp | 一致；年份 3.52pp 不可复现 |
| 三侧对账 | 配对数 3,216,159 / 网侧 18,555,489；中位差 0.000 kW；最大差 0.000 kW；>1 kW 失配 0；`station_load≥charge_load` 违反 0；夜间光伏>0 0 行 | 通过 |
| 桩侧不变式 | `Σ_t = Σ_o + Σ_f` 违反 0 行（7 天）；负功率行 232（故意保留）；缺失行 0.00% | 与官方校验一致 |

> 说明：Hive 3.1.3 的 vectorized mapjoin/`COALESCE(BIGINT COUNT, 0)` 在 05c/05d/05e 中使部分计数列返回 0（容量/电量/份额正常）。服务层已在 Python 评分前用维度表重算网格静态计数、并在 MySQL 中重算区/桩型计数（`ops/steps/47`、`49`、`50`）；网格、区、桩型计数之和均与 56,708/11,401/7,176,144 对齐。该 Hive 缺陷及修复记录于 `docs/metrics.md` 与 `data-lineage.md`。

### 4.5 KPI / 结构 / 质量 / 预测 / 评分实测

- **KPI（09-07）**：陆域网格 28,110；有桩网格 5,000；充电站 11,401（V2G 3,995）；桩 56,708 / 正常 54,987（96.965%）；容量 7,176,144 / 正常 6,972,965 kW；日充电量 2,465,487.45 kWh（显示 246.5 万）；日均负载率 1.4315%（1.43%）；街道 226。`ads_kpi` 7 行。
- **结构**：`ac` 数量占 41.92%、容量占 2.32%；`dc_480` 数量占 6.51%、容量占 24.68%；组份额 AC 41.92%/2.32%，DC 51.39%/88.47%，V2G 4.63%/2.78%，不限档 2.07%/6.43%。运营商份额 16.525%~16.768%（极差 0.243pp）；投运年份 12.220%~12.651%（极差 0.430pp）；状态：正常 96.965%、故障 1.035%、检修 1.009%、离线 0.991%。
- **质量**：09-07 三侧缺测 车 6.3957%、桩 4.5000%、网 3.4139%；09-04 正常日 6.2806% / 2.6262% / 1.4957%。故障窗口逐 slot：桩侧 18.24%~18.62%、网侧 16.78%~17.02%。09-07 峰值 204,550.6 kW，前 4 工作日均值 242,283.425 kW，`peak_drop_pct=15.57%`。对账：配对 3,216,159 / 18,555,489；中位/最大差 0.000 kW、>1kW 0 条；station≥charge 违反 0；夜间光伏违反 0。
- **预测**：WAPE **46.86%**、MAE **9.9757 kW**、RMSE **30.4731 kW**（按格×时段，n=463,209）；基线 WAPE **53.53%**、MAE 11.3941、RMSE 35.4976（n=456,297）；WAPE 改善 **+6.68pp**。城市曲线实际峰值 204,550.6 kW、预测峰值 205,311.3 kW；误差带 ±1.28×城市级 RMSE（RMSE_city=4,425.23 kW）。`ads_forecast` 480,000 行，actual 非空 463,209、baseline 非空 472,828、pred 全非空。
- **供需评分**：全部 28,110 网格均有 `gap_score`；5,000 有桩网格有 `idle_score`。潜在需求池 23,110（全无桩）；Top5 gap=39.7428/39.4067/39.4050/39.3403/39.3398（135_166 浦东周浦镇、97_126 宝山大场镇、88_132 嘉定江桥镇、74_138 闵行华漕镇、112_171 闵行吴泾镇），Top50 分数去重 50 个。闲置池 5,000；Top5 idle=98.27/98.24/98.02/97.90/97.77（155_102、152_99、155_101 崇明长兴镇；89_247 金山山阳镇；87_242 金山张堰镇），Top50 分数去重 49 个。闲置分采用 `0.55·low_utilization + 0.20·low_traffic + 0.25·spare_capacity_scale`，避免大量 0 负载网格在 100 分饱和。
- **完整 20 表行数**：见 §4.2；`ads_data_quality` 38 键；`ads_forecast`/`ads_grid_15min` 各 480,000 行。

## 5. 后端与 API 验收

### 5.1 实现与测试

- FastAPI 应用：`backend/app/main.py`（工厂、统一错误 `{"detail": ...}`、GZip、CORS、同源静态 SPA）、`app/api.py`（**20 个 `/api/v1` 路径**，含 2026-12-25 新增 `/supply-structure/runtime`）、Pydantic v2 response models、`/docs` + `/redoc` + `/openapi.json`。
- 数据访问：`cpw_api` 只读 MySQL（PyMySQL）；HBase REST（`/version/cluster` 健康检查；`cpw:grid_latest` 点查、`cpw:street_15min` 前缀扫描→scanner→逐行 GET，96 行完整才采用，否则回落 `ads_street_15min`）；Hive 仅 TCP 探活；状态文件读取 `run_meta.json` / `map_scales.json` / `score_meta.json`。
- 单元测试：`pytest` **169 passed**（SQLite 伪库覆盖全部 20 表 + 本地 HBase REST 模拟；20 个端点、错误语义、HBase 各状态、静态 SPA、预测独立复算、质量动态文案、分时运行观测）；`compileall`、pyflakes 通过。
- 真实环境接口验收：`python ops/acceptance_api.py` → `docs/evidence/api-acceptance.json`：**183 项检查通过 / 0 失败**（20 个路径、7 日 KPI/排行/结构/地图/时段/详情/街道/供需/质量/预测/公式/404/422/降级；2026-12-25 01:38 更新）。
- 响应耗时（本机经 Tailscale 直连 + 服务端 1 worker；含网络/GZip；非严格基准，单位 ms，最新报告 `docs/evidence/api-acceptance.json`）：`health 99`、`kpis 100`、`districts/ranking 53`、`map/grid energy 532`、`map/grid traffic 648`、`map/grid load_rate 374`、`map/grid slot≈120`、`map/districts 250`、`grid detail 97`、`streets/top 103`、`street intraday(HBase) 91`、`supply-demand 129/132`、`quality 124`、`forecast（冷）650`；全部 <1s。GZip 后 28,110 点地图约 250KB 线传输；地图帧有 TTL/LRU 缓存。
- 关键实测见 §4.5。

### 5.2 错误语义与降级

- 非法 `metric`/`direction`/`scope`/`slot` 组合/非法 limit → **422**（字符串 `detail`）；未知 `grid_id`/街道/区/日期、快照接口非最新 dt → **404**；MySQL 不可用 → **503**；HBase 失败仅降级 `hbase=null` 或街道曲线回落 MySQL（`source=mysql-fallback`），不导致整页白屏；所有接口不使用伪造数据填充。
- HBase 真实读取已实测：`/grids/{id}` 返回 `hbase_status=ok` 且 `sources` 含 `cpw:grid_latest`；`/streets/{code}/intraday` 返回 `source=hbase`（前缀扫描 96 行）且电量与 MySQL 街道日表一致。
- `/health` 三源均 `up`，`status=ok`；`data.updated_at` 来自真实流水线 `run_meta.json`。

## 6. 前端与大屏验收

### 6.1 自动化与真实数据 E2E

- **真实后端 + 真实数据**（`http://127.0.0.1:18000/`，最终 dist `index-D7ZoZF49.js`/`index-BQreynE4.css`，index sha `b6688239…`）：**126 项检查全部通过 / 0 失败**；报告 `docs/evidence/frontend-acceptance.json`、日志 `docs/evidence/frontend-e2e-live.log`、截图 `frontend/screenshots/live/`（15 张，含 3 分辨率 + 交互 + 回落/错误态）。
- 同一套 E2E 在契约 mock 上为 124/0；真实数据运行新增校验动态公式条、`fmtScore` 4 位小数与真实数值；不修改生产数据。

### 6.2 版式与缩放

- 1920×1080：`scrollHeight==1080`，`scrollWidth==1920`，无滚动条；五区：顶栏 56px / KPI 88px / 主体 686px / 底部 200px；左 400px / 中自适应 / 右 400px；`#stage` 坐标 0,0,1920,1080。
- 1366×768：`scrollHeight==768`；舞台等比缩放 1366×768（scale≈0.7114），无重排、无裁切、无溢出面板；2560×1440：`scrollHeight==1440`，舞台 2560×1440（scale≈1.3333），无重排、无裁切。三档均无 `<11px` 计算字号文本（DOM 遍历）。
- 一屏 8 KPI、16 行区排名、10 行街道、5 行供需全部显示；无面板内容裁切（E2E 滚动/尺寸检测）。

### 6.3 交互与真实链路（E2E 实测）

- 地图：默认 28,110 个中心点散点（`stats.universe=28110, colored=28110, zero=23383`）；5 个全天指标切换；`load_rate` 5,000 着色 / 23,110 无定义不参与着色；区划模式 16 区 choropleth；滚轮缩放后切换指标/时段/排名选中/清除，zoom/center 保留；复位回到 zoom=1；地图切区划 `notMerge` 重建。
- 点选：散点 → `/grids/{id}` 详情浮层（真实 HBase `cpw:grid_latest` 返回 `hbase_status=ok`，来源表可查；示例 108_148 徐汇徐家汇街道：桩42、容量…、HBase veh=15056 等）；区划点黄浦 → 区详情 + Top10 过滤 10 条 + 96 点曲线切区；点街道 → 曲线切街道（HBase 前缀扫描 `source=hbase`，96 行）→ 可返区级/全市。
- 供需：潜在需求 Top5 全部无桩，分数 39.7428/39.4067/39.4050/39.3403/39.3398（4 位小数可区分）；设施闲置 Top5 全部有桩，98.2719/98.2426/98.0195/97.9013/97.7691；Top50 原始分数去重 50 / 49；公式条与弹窗权重来自 `/supply-demand/formula`（新 0.55/0.20/0.25）；点击行切回网格模式 slot0 并定位详情。
- 时间轴：0=全天快照；1..96 分时；播放实测应用间隔 802/801/802ms；人为延迟帧时严格顺序 1→2→3、停留旧帧等待、不跳帧不堆叠；暂停保持；故障窗口 69–80 在时间轴/地图/曲线标注；回快照恢复 28,110 点与日指标。
- 口径/弹窗：8 张 KPI 卡 + 10 个面板定义均含公式 + 真实来源表 + 备注（来源含 `cpw_app.*`、`cpw:grid_latest`、`cpw_ods.*` 等）；质量弹窗含三侧缺测（09-07/09-04）、故障窗口、对账（配对 3,216,159 / 网侧 18,555,489，不混淆）、峰值降幅；预测弹窗含模型/基线/误差带/指标/免责声明；供需弹窗含 gap/idle 公式、权重、归一化、方向规则。
- 容错：注入 `/kpis`、`/pile-types`、`/map/grid` 失败后面板显示错误态+重试，其余面板正常，重试恢复；刷新时 `/trends/daily` 失败回落 sessionStorage 缓存（周图仍 7 柱）、顶栏回落徽标与明细弹窗、恢复后清除；无空白面板、无 console error/warning（正常流程与处理后的失败流程）。首屏数据加载中/失败均不裁剪布局。
- 安全：生产 dist 只含本地 `./assets`；仅请求相对 `/api/v1`；无 mock 数据/探针值/外部 CDN/字体/瓦片烘入（E2E 扫描 dist）。

### 6.4 性能实测（headless Edge，软件 Canvas，真实数据）

- 首屏核心就绪约 0.82–1.06s、全部就绪约 1.15–1.55s（mock 环境；真实环境 E2E 各页面加载正常）；地图 5,000 点分时帧约 72ms；指标/时段切换 <1s；800ms 播放节奏稳定。
- **已知缺口**：28,110 点单次 `setOption` 在 headless 约 0.5s（首次约 0.75s），未达任务书建议的 <100ms；`large:true` 会使 `visualMap` 失效，未采用；改为 GZip（线传输约 250KB）+ 帧缓存 + 无动画，切换体验 <1s。如实记录，不宣称达标。
- 地图 28,110 点用中心点散点，不渲染多边形；无 3D 图、无 >5 类饼图、坐标轴不从非零截断；排名不用彩虹色；全屏唯一顺序色带（色域 p99 + sqrt 映射）与 8 类分类色；零值/无定义区分、缺测不伪装为 0。

## 7. 安全与网络

| 检查 | 实测 | 结论 |
|---|---|---|
| Web 监听 | `ss -lntp`：`0.0.0.0:8000`（Uvicorn，pid 267348）— 所有网络接口 | 公网/Tailscale/内网/回环全部可达（最新要求） |
| 主机防火墙 | **UFW 已按用户要求停用、卸载（`apt-get purge ufw`）并清理遗留链**：`command -v ufw` 不存在、`/etc/ufw` 不存在、`iptables -S | grep -c ufw` → 0；`INPUT` 策略 `ACCEPT`，仅 Tailscale `ts-input` | **当前没有主机防火墙**；访问控制只能依赖云安全组/ACL |
| 公网可达 | 本机直接 `Invoke-WebRequest http://116.63.111.56:8000/` → 200/900B；服务器上同 URL → 200；API 120/0、E2E 126/0 均经公网 URL 复跑 | **Web 公网可访问，无登录/TLS** |
| 后端端口（关键） | 本机经公网实测：**3306、8085、8086、8088、9870、16010、16030、10000、10002、9083、2181、9000、16000、16020、8042 等全部 TCP OPEN**；`http://116.63.111.56:8085/version/cluster` → `2.5.10-hadoop3`；`8088/9870/16010` 等 HTTP 也可达 | **高风险：UFW 移除后后端直接暴露公网；云侧防护实测未拦截**；需立即收紧 |
| Tailscale/内网/回环 | 本机经 `http://100.64.0.1:8000/` → 200；服务器上 `http://192.168.0.168:8000/`、`http://127.0.0.1:8000/` → 200 | 所有接口均可达 |
| Tailscale 链路 | `ip -4 addr show tailscale0` → `100.64.0.1/32`；`tailscale status` 显示 `bigdata-1` 与本机 `laptop-260728` 在线；`iptables -S ts-input` → `-i tailscale0 -j ACCEPT` | 仍可用；但不再是 Web 的唯一入口 |
| 账户权限 | `cpw_api` 仅 SELECT on `cpw_app.*`；`cpw_pipe` 仅 `cpw_app.*`；`hive` 仅 `hive_metastore.*`；口令随机 32 字符 | 最小权限 |
| 密钥入库 | `git ls-files` 无 `.env`/secrets/`.venv`/`node_modules`/大数据；本地 secrets 在 `.gitignore`；审计日志密钥扫描 0 命中 | 符合 |
| Web 认证/TLS | **未实现登录与 TLS；Web 公网可访问（0.0.0.0，无主机防火墙）**；数据为合成数据 | **高风险/临时演示状态**；需云安全组/恢复主机防火墙或加认证/TLS |

> 说明：Hive Metastore/HiveServer2/HBase REST 等原生组件监听通配地址；**UFW 已于 2026-12-24 22:34 按用户要求停用、卸载并清理遗留链，当前没有主机防火墙**。Web/API 监听 `0.0.0.0:8000`（所有接口），公网、Tailscale、内网、回环均可达；**实测后端 3306/8085/8086/8088/9870/16010/16030/10000/10002/9083/2181/9000/16000/16020 等也经公网可达**。系统无登录/TLS；演示结束（或立即）应在云安全组收紧或恢复主机防火墙。

### 7.1 Web 回环绑定变更（2026-12-24 18:10，历史阶段）

- 变更内容：`/etc/cpw/cpw.env` 的 `CPW_HOST=192.168.0.168` → `CPW_HOST=127.0.0.1`；`cpw-web.service` 描述同步更新；`systemctl restart cpw-web`。后端 MySQL/HBase/Hive 连接地址不变（仍为 `192.168.0.168`），前端 dist 与数据未改。
- 复核结果（`ops/steps/53-web-loopback.sh`，`docs/evidence/infra.txt` 重新采集）：
- `ss -lntp`: `LISTEN 127.0.0.1:8000`，pid 214725（最终后端重部署后；18:10 首次切换时为 pid 211187）；无 `192.168.0.168:8000`、`0.0.0.0:8000`、`[::]:8000` 监听。`cpw-web.service` 描述为 `loopback 127.0.0.1:8000`，`active`，`CPW_HOST=127.0.0.1`。
  - 服务器上 `curl http://127.0.0.1:8000/` → HTTP 200，900 bytes，引用 `assets/index-D7ZoZF49.js`；`/docs` 200；`/openapi.json` 19 paths；`/api/v1/health` → `ok`，三源 up。
  - `curl http://192.168.0.168:8000/` → Connection refused；公网 `116.63.111.56:8000` → HTTP 000（超时）；`ss` 无 LAN 监听。
- 经隧道 `127.0.0.1:18000 → 127.0.0.1:8000` 复核：`ops/acceptance_api.py` **120 项 / 0 失败**（最终重部署后 18:15 复跑）；真实数据前端 E2E **126 项 / 0 失败**（最终重部署后 18:16:51 复跑，报告 `docs/evidence/frontend-acceptance.json`，15 张 live 截图刷新）；`docs/evidence/infra.txt` 18:18 重新采集，见 `127.0.0.1:8000`、LAN `HTTP 000`、公网 `HTTP 000`。
- 说明：18:10 切换后，18:14:56 将后端包（`run.py` 默认 host 亦改为 `127.0.0.1`）与更新后的 `cpw-web.service` 重新部署；部署脚本写入的 `CPW_HOST` 仍为 `127.0.0.1`，未改变任何数据或前端静态文件，复核全部通过。
  - 未新增防火墙规则、未改动 UFW、未新增任何计划任务。当时为便于本机直接打开 `http://127.0.0.1:8000/` 曾保留临时 SSH 本地转发进程；**该隧道与回环绑定均已被 18:54 的 Tailscale 切换取代，当前无任何本地隧道/本地 8000 监听**。

### 7.2 Web 绑定 Tailscale `100.64.0.1`（2026-12-24 18:54，历史阶段）

- 变更内容：`/etc/cpw/cpw.env` 的 `CPW_HOST=127.0.0.1` → `CPW_HOST=100.64.0.1`；`cpw-web.service` 更新为 `Description=... Tailscale 100.64.0.1:8000`，并增加 `After=tailscaled.service`、`Wants=tailscaled.service`；`systemctl daemon-reload && systemctl start cpw-web`（此前为用户手动停止的 `inactive` 状态）。`ops/steps/55-web-tailscale.sh`、`ops/steps/54-check-deploy.sh` 记录步骤；`ops/steps/53-web-loopback.sh` 已标注为历史步骤、勿重跑。
- 实测（18:54–18:58，`docs/evidence/infra.txt` 最终版）：
  - `CPW_HOST=100.64.0.1`、`CPW_PORT=8000`；`ip -4 addr show tailscale0` → `100.64.0.1/32`；`ss -lntp` → `LISTEN 100.64.0.1:8000`（pid 224962）；`systemctl is-active` → `active`；`is-enabled` → `enabled`；无 `192.168.0.168:8000`、`127.0.0.1:8000`、`0.0.0.0:8000`、`[::]:8000`。
  - 服务器上 `http://100.64.0.1:8000/` → HTTP 200（900B，引用 `assets/index-D7ZoZF49.js`）、`/docs` 200、`/openapi.json` 19 paths、`/api/v1/health` → `ok`、三源 up。
  - 本机（`laptop-260728`，`100.64.1.4`，tailnet 内；**未建立 SSH 隧道**、本机 8000 无监听）直接访问 `http://100.64.0.1:8000/` → 200/900B；`/api/v1/health` → `ok`。浏览器可直接打开同一 URL。
  - 隔离：服务器上 `http://192.168.0.168:8000/` → Connection refused；`http://127.0.0.1:8000/` → Connection refused；`http://116.63.111.56:8000/` → HTTP 000 超时。UFW 仍为默认 deny + 22/tcp + `192.168.0.0/24`，未新增 8000 规则；`iptables -S ts-input` 显示 `-i tailscale0 -j ACCEPT` 在 UFW 之前，tailnet 入站由 Tailscale 放行。
  - 直连复验：`python ops/acceptance_api.py`（默认 base `http://100.64.0.1:8000`）**120 项 / 0 失败**；`DASH_URL=http://100.64.0.1:8000/` 真实数据前端 E2E **126 项 / 0 失败**（`when=2026-12-24T18:56:32+08:00`，`docs/evidence/frontend-acceptance.json`，15 张 live 截图刷新为 Tailscale 直连版本）。
  - 安全边界：`100.64.0.1` 是 Tailscale/CGNAT 地址（RFC 6598），不是公网 IP；只有 tailnet 内设备可访问，访问控制由 Tailscale ACL/设备授权承担。UFW 未放开 8000；无公网入口。
  - 注意：`ts-input` 对 `tailscale0` 整体放行（不限 8000）；tailnet 内其他监听通配地址的后端端口也可能可达，必要时用 Tailscale ACL 收紧。`cpw-web` 依赖 `tailscaled` 先就绪；若 Tailscale 停用，`100.64.0.1` 消失，服务会失败并按 `Restart=on-failure` 重试。

### 7.3 Web 绑定 `0.0.0.0` 全接口 + UFW 放行（2026-12-24 22:25–22:34，历史阶段）

- 用户最新要求：“把前端的地址开在 0.0.0.0 上，也就是所有网络接口都暴露”。操作（`ops/steps/56-web-all-interfaces.sh` 保留；当时的 UFW 放行脚本 `57-allow-web-8000.sh` 已按要求从 Git 删除，操作记录见 `ops/audit`）：
  - `/etc/cpw/cpw.env`：`CPW_HOST=100.64.0.1` → `CPW_HOST=0.0.0.0`；`cpw-web.service` 描述改为 `all interfaces 0.0.0.0:8000`，移除 `After/Wants=tailscaled.service` 的绑定依赖（保留 mysql/hbase-rest 等）；`daemon-reload && restart`。
  - `ufw allow 8000/tcp comment 'CPW web 0.0.0.0 all interfaces (user request 2026-12-24)'`：新增 `[3] 8000/tcp ALLOW IN Anywhere` 与 `[5] 8000/tcp (v6) ALLOW IN Anywhere (v6)`；其余规则不变。
- 实测（22:25–22:29）：
  - `CPW_HOST=0.0.0.0`、`CPW_PORT=8000`；`systemctl is-active cpw-web` → `active`；`is-enabled` → `enabled`；`ss -lntp` → `LISTEN 0.0.0.0:8000`（pid 267348）。
  - 服务器上 `http://127.0.0.1:8000/`、`http://192.168.0.168:8000/`、`http://100.64.0.1:8000/`、`http://116.63.111.56:8000/` → 全部 **HTTP 200 / 900B**（`assets/index-D7ZoZF49.js`）；`/api/v1/health` → `ok`，三源 up；`/docs` 200；`/openapi.json` 19 paths。
  - 本机 `laptop-260728` 直连：`http://100.64.0.1:8000/` → 200；**`http://116.63.111.56:8000/` → 200/900B**（无隧道、无本地 8000 监听）。
  - 公网复验：`python ops/acceptance_api.py --base http://116.63.111.56:8000` → **120 项 / 0 失败**，报告 `base=http://116.63.111.56:8000`；`DASH_URL=http://116.63.111.56:8000/` 真实数据前端 E2E → **126 项 / 0 失败**（`when=2026-12-24T22:28:31+08:00`，`docs/evidence/frontend-acceptance.json`；15 张 live 截图刷新为公网直连版本）。
  - `docs/evidence/infra.txt` 22:29 重新采集：`0.0.0.0:8000`；loopback/LAN/Tailscale/public 全部 200；`public 8085 HTTP 000`；UFW 含 8000 v4/v6 放行。**8085 等后端端口仍未对公网开放。**
- **安全影响（必须知悉）**：此变更推翻任务最初的“最终 Web 服务不得直接暴露到公网”约束；当前任何能访问 `116.63.111.56:8000` 的人无需认证即可查看大屏与只读 API。系统无登录、无 TLS、无 WAF/限流；数据为合成数据。演示结束后建议立即：`ufw delete allow 8000/tcp`（保留 Tailscale `ts-input` 与内网），并把 `CPW_HOST` 改回 `100.64.0.1`（恢复 `After/Wants=tailscaled.service`）或 `127.0.0.1`。
- 该阶段的 `deploy/remote/deploy-web.sh` 曾自动确保 UFW `8000/tcp`；22:34 后已移除 UFW 逻辑（见 §7.4）。

### 7.4 UFW 停用、卸载与当前公网暴露（2026-12-24 22:33–22:36，当前）

- 用户要求：“ufw 是你装的防火墙是吗？请你把这部分全部去掉，我在云服务商有相关防护措施了。”
- 事实核对（审计日志）：UFW 软件包是 Ubuntu 预装（`ufw 0.36.1`）；**但“默认拒绝 + 仅 22/tcp 与 192.168.0.0/24”的规则和启用是我们在 15:20:58 通过 `ops/steps/26-enable-firewall.sh` 配置并 `ufw --force enable` 的**，并非云厂商自带。**该部署脚本已按要求从 Git 删除**（历史提交与 `ops/audit` 仍可追溯，见提交 `b6baf7e` 及之后的清理提交）。
- 执行（`ops/steps/58-remove-ufw.sh`、`59-clean-ufw-iptables.sh`，均经审计网关）：
  - `ufw --force disable`、`systemctl disable --now ufw`、`DEBIAN_FRONTEND=noninteractive apt-get purge -y ufw`、删除 `/etc/ufw`；
  - 清理残留的空 UFW iptables/ip6tables 链与跳转（备份 `/root/iptables-before-ufw-cleanup.rules`、`/root/ip6tables-before-ufw-cleanup.rules`）；保留 Tailscale `ts-input` 与 SSH。
- 复核（22:34–22:36）：
  - `command -v ufw` → not found；`/etc/ufw` 不存在；`dpkg -l ufw` → `un`（已卸载）；`systemctl is-active ufw` → inactive / unit not found；`iptables -S | grep -c ufw` → **0**；`ip6tables` 同样 0；`iptables -S INPUT` → `-P INPUT ACCEPT` + 仅 `-j ts-input`。
  - `ss -lntp` 不变：Web `0.0.0.0:8000`（pid 267348）；22/3306/8085/8086/8088/9870/16010/16030/10000/10002/9083/2181/9000/16000/16020 等按原有监听继续运行；`http://127.0.0.1:8000/api/v1/health` → ok。
  - **从本机经公网 `116.63.111.56` 逐端口实测（`TcpClient`，1.8s 超时）**：22、8000、3306、8085、8086、8088、8080、9870、16010、16030、10000、10002、9083、2181、9000、16020、16000 全部 **OPEN**；`http://116.63.111.56:8085/version/cluster` → `2.5.10-hadoop3`。服务器侧同样探测：public 8000 HTTP 200、public 8085 HTTP 200、8088/9870/16010/3306/10000/2181 OPEN（`docs/evidence/infra.txt` 22:36）。
  - **结论：云服务商当前的安全组/防护并未拦截这些端口**；UFW 移除后主机无任何入站过滤（只有 Tailscale `ts-input` 对 `100.64.0.0/10` 的规则），MySQL、HBase REST、Hive、YARN、HDFS、ZooKeeper、HBase UI 等均处于公网可访问状态。这与用户“云侧已有防护”的预期不符，属于高风险。
  - 22:36 复跑 API 验收（公网 base）：**120 项 / 0 失败**；E2E 仍为 22:28 的公网 126/0（服务未变；UFW 移除只影响访问控制，不影响页面）。`deploy/remote/deploy-web.sh` 已移除 UFW 逻辑；`ops/steps/26-enable-firewall.sh`、`57-allow-web-8000.sh` 已从 Git 删除（操作记录保留在 `ops/audit`）。
- **处置建议（需云侧或用户决定）**：立即在云控制台安全组只放行 22 与 8000（或所需来源 IP），屏蔽 3306/8085/8086/8088/9870/16010/16030/10000/10002/9083/2181/9000/16000/16020 等；或恢复主机防火墙（重装 ufw/iptables/nftables）。本次仅按用户要求移除 UFW，未擅自恢复主机防火墙或改绑后端服务；如需我恢复/改绑，请告知。

## 8. 操作审计

| 项 | 实测 |
|---|---|
| 本地结构化索引 | `ops/audit/audit.jsonl`：424 条（404 成功、20 非零；非零为已诊断的失败/探测尝试，如 YARN shuffle、05g 配置、HBase ImportTsv YARN 冲突、UFW 清理后的检索无匹配等） |
| 本地原文 | `ops/audit/raw/`：424 份单次操作全文（命令原文 + stdout/stderr + exit_code） |
| 服务端副本 | `/var/log/bd-ops` 同步到 `ops/audit/remote/bd-ops/`：332 个 `.cmd` + 332 个 `.log`（服务端网关建立后的全部 exec；bootstrap 自身的本地记录在 raw；最新手工 sync 含 22:33–22:36 的 UFW 卸载/清理与公网暴露探测操作） |
| 交付期自动镜像 | Windows 计划任务 `CPW-BD-Audit-Mirror` 每 5 分钟执行；`ops/audit/sync.log` 最新 `mirror_rc=0`（17:08:02，files=616）；交付后 **17:09 已删除**，`schtasks /Query` 确认无残留；`sync_audit.ps1` 保留为可选重建脚本 |
| 密钥扫描 | 对 `ops/audit/**` 及同步日志 1,090 个文件扫描 3 个 MySQL 口令明文：**0 命中**；`git ls-files` 无密钥/环境文件 |
| 覆盖范围 | 所有正式环境操作（安装、配置、数据生成/上传、Hive/HBase/MySQL、前端/后端部署、验证、安全加固）均经 `python ops/bd.py` 执行；SCP 传输记录路径/字节数/sha256，不记录内容；初始化前只读探测未改动机器 |

## 9. 已知差异、局限与未执行项

1. **任务书示例值差异**（不伪造、不硬编码）：见 `docs/business-answers.md` 第 3 节与 `docs/metrics.md`。实测 09-07 峰值降幅 15.57%、故障窗口桩侧缺测 18.24%~18.62%、网侧 16.78%~17.02%；任务书示例写 7.8%、15.68%~15.91%。投运年份实测 12.22%~12.65%、极差 0.43pp；任务书示例写 11.68%~15.20%、极差 3.52pp。差异原因：参考值与本次按给定生成脚本/SEED 实测结果不一致；所有页面/接口展示可复算的实测值，并保留正常日基线。运营商极差 0.24pp 与任务书一致；正常桩占比精确 96.965%（四舍五入显示 96.97%，任务书截断写 96.96%）。
2. **郊区口径**：实测郊区 5 区桩占 9.58%、充电量占 0.42%（不是相反）；页面页脚按实测方向展示。
3. **体量/行数差异**：原始 CSV 3,669 MB（参考 JSON 3,728 MB）；`grid_pile_profile` 实际 24,416 行（旧文档 21,709）；`ads_forecast` 按 480,000 行装载（任务书资产清单 479,872）。服务层关键 KPI 与任务书一致（日充电量 2,465,487；负载率 1.43%；全量/正常桩数、容量一致）。
4. **HBase 街道车流口径**：`cpw:street_15min`/`street_daily` 来自任务包 HBase 导出 CSV（原始有效车侧行含重复；09-07 车流 42,815,050），作为“原始导出基线”；MySQL 服务表来自清洗 DWD（09-07 42,798,841）。电量/负荷完全一致；街道车流差约 0.04%。`/streets/{code}/intraday` 优先 HBase，回落 MySQL 时返回 `source=mysql-fallback`；`cpw:grid_latest` 点查用于网格详情。
5. **D4/D5**：D4 设计说明 PDF 已按用户 2026-12-25 要求生成（**`docs/CPW-D4-设计说明.pdf`，12 页**；见 §15）；D5 5 分钟录屏仍未生成（原用户指示），验收以可复跑脚本与证据代替视频。D6 分工见 `docs/team.md`。
6. **高可用/扩展**：单节点、副本 1、无 NameNode HA / HBase 多 RS / MySQL 主从；Hive 使用 MR（未启用 Tez/LLAP）；适用于课程/演示，不作为生产高可用方案。
7. **安全边界（最新状态）**：**Web 当前监听 `0.0.0.0:8000`，UFW 已按用户要求停用、卸载并清理（无主机防火墙），公网 `http://116.63.111.56:8000/` 可直接访问，无登录/TLS/限流；且实测 3306/8085/8086/8088/9870/16010/16030/10000/10002/9083/2181/9000/16000/16020 等后端端口也公网可达，云侧防护未拦截。** 这已覆盖最初“Web 不得直接暴露公网”的约束；仅建议用于合成数据演示。**应立即在云安全组只放行 22/8000 并屏蔽后端端口，或恢复主机防火墙**；UFW 已卸载，不能再执行 `ufw delete`。
8. **PDF 范围**：D4 设计说明 PDF 中引用了实机截图与实测指标用于解释原理/口径；未制作以打印或静态图片替代运行监控的产物；`cpw/02-大屏任务书/图/` 为任务包原始参考图，保留不动。
9. **性能缺口**：28,110 点单次 `setOption` 在 headless 软件 Canvas 下约 0.5s，未达任务书建议的 <100ms；指标切换仍 <1s，首屏核心 <1.5s，5k 分时帧约 72ms/800ms 节奏。为保留 `visualMap` 正确着色未开启 `large:true`。
10. **整机重启未执行**：已将所有 `cpw-*` 单元 `enable` 并完成一次“全停→按依赖启动”的 systemd 冷启动验证；未做整机 `reboot`（避免在交付窗口引入不必要中断）。MySQL 系统单元为 enabled。
11. **UFW 移除与公网暴露（最新状态）**：`CPW_HOST=0.0.0.0`、**UFW 已卸载（无主机防火墙，iptables INPUT policy ACCEPT，仅 Tailscale ts-input）**；公网可访问 8000 及多个后端端口（见 §7.4 实测），无认证/TLS。`cpw-web.service` 已不依赖 `tailscaled`。**不能再用 `ufw` 命令回滚**；需要在云安全组收紧或恢复主机防火墙（重装 ufw/iptables/nftables）。若改回 `CPW_HOST=100.64.0.1`，需恢复 `After/Wants=tailscaled.service`；若改回 `127.0.0.1`，用 SSH 隧道。操作见 `docs/operations.md`。

## 10. 复验命令（本地）

```powershell
# 1) 当前所有接口均可达，无需隧道：浏览器直接打开 http://116.63.111.56:8000/（公网）
#    Tailscale http://100.64.0.1:8000/、内网 http://192.168.0.168:8000/ 同样可用

# 2) API 验收（写入 docs/evidence/api-acceptance.json；2026-12-25 7 天增量报告 base 为本地 SSH 隧道 http://127.0.0.1:18000，同一服务）
python ops/acceptance_api.py --base http://116.63.111.56:8000

# 3) 前端真数据 E2E（先确保已部署最终 dist；前端测试脚本见 frontend/tests）
cd frontend; $env:DASH_URL='http://116.63.111.56:8000/'; $env:RUN_TAG='live'; node tests/e2e.mjs

# 4) 审计查看 / 手工同步（计划任务 CPW-BD-Audit-Mirror 已在交付后清理）
python ops/show_audit.py --limit 20
python ops/bd.py sync-audit
Get-Content ops/audit/sync.log -Tail 5
```

远程只读证据采集：`python ops/bd.py execf ops/acceptance_infra.sh`。

## 11. 2026-12-25 增量：7 天业务日期切换

- **功能**：顶栏「业务日期」下拉（7 个日期）与「7 日趋势」柱/线点击切换；切换后 KPI、区排名、街道 Top10、地图（全天/分时/区划）、96 点曲线、供需榜和网格/区/街道详情按所选日期加载；结构/质量/预测为固定口径并有「固定 09-07」标识。旧日期数据不回落为 09-07；缺失值保留 undefined/NULL。
- **数据扩展**：`ads_grid_snapshot` 28,110 → **196,770** 行（7×28,110）；`ads_grid_15min` 480,000 → **3,360,000** 行（7×480,000）。所有日期逐日校验：
  - 每日 28,110 个快照网格、5,000 有桩；`Σ energy_kwh` 与 `ads_kpi.daily_energy_kwh` 一致（按 0.1 kWh 取整误差 <0.02 kWh）；daily vehicle totals = 43,003,267 / 42,934,533 / 42,783,564 / 42,874,630 / 36,591,992 / 36,403,230 / 42,798,841。
  - 每日 96 slot × 5,000 有桩网格 = 480,000 行；逐日逐 slot `Σ charge_load_kw` 与 `ads_city_15min` 一致（最大差 <1e-9 kW）；09-07 与扩展前原表逐行对比 `charge_load/station_load/pv/vehicle/charging/load_rate` 最大差 0（load_rate 8.9e-16），NaN 模式一致。
  - 日期间的日充电量（kWh）：256.68 万 / 256.96 万 / 254.51 万 / 256.51 万 / 210.02 万 / 208.98 万 / 246.55 万；切换时 KPI、排名、街道、曲线、地图、供需均实际变化。
- **生成说明**：曾尝试用 Hive 三路 cross/left join 直接生成 7 天 DWS，但 Hive 3.1.3 MR 下出现仅 11/92 行匹配的错误结果，已弃用并清理错误表/导出目录；**不保留错误的 Hive DWS 7 天表**。最终 7 天 `ads_grid_15min` 来自 **Hive map-only 投影 DWD power/vehicle（`05k/05l`）+ pandas 分组/拼接**（`build_grid_15min_7d.py`），与原始 09-07 数据逐行对账一致；再以 Hive `05i` 的日车流汇总生成 `grid_snapshot_base_7d.tsv` 并由 `score_and_format.py` 重算评分。每日全量验证通过后入库。原 `cpw_dws.dws_grid_15min`（09-07）保留为对照；Hive 层 7 天网格表未物化，服务层 7 天 ADS 已在 MySQL 中完整验证。
- **实测**：真实 API 验收 **183 passed / 0 failed**（含每日 KPI→能源、16 区排名、街道 Top10、96 点、地图日快照 28,110、历史 slot72 5,000 universe、区划 16、供需双榜、历史网格详情）；`docs/evidence/api-acceptance.json`。真实 UI 日期切换 **33 passed / 0 failed**（`frontend/tests/date-switch.mjs`，截图 `frontend/screenshots/live/date-*.png`，证据 `docs/evidence/frontend-date-switch.json`）。完整 live E2E 复跑 **126/0**；后端单测 **168 passed**；数据校验 **285 项 / 0 失败**（`data-pipeline/reports/validation.md`，2026-12-25 01:40:34）。
- **故障窗口显示条件修正（2026-12-25）**：仅 09-07 显示；其它 6 天时间轴不渲染 `.fault` 红带与 `[data-testid="fault-chip"]`「故障窗口」标签，`IntradayChart` 不设置 `markArea`。日内曲线改为**按当日各 slot 的 `is_fault_window` 真实标记**决定是否绘制阴影与窗口起止（`d.fault_window` 仅作为辅助配置）；如果浏览器 `sessionStorage` 仍缓存旧响应（非故障日也带 `fault_window` 对象，但 slots 全 false），新前端仍不会绘制。后端 `/trends/intraday` 在非故障日 `fault_window=null` 且全部 `is_fault_window=false`；09-07 仍为 69–80 窗口、12 个 slot 为 true。Date-switch 测试逐日断言（7 项，并实际读取 ECharts `series[0].markArea`）全部通过；另用注入旧缓存的 Playwright 检查验证：`fault_window` 非空但 faultSlots=0 → `markArea=false`、`faultChip=false`。见截图 `frontend/screenshots/live/date-2026-09-05.png`（无故障字样/红带）、`_stale-cache-0905.png` 与默认 09-07（保留）。
- **明确固定项**：桩型结构/供给侧结构是全量静态结构；数据质量为 09-07 故障日诊断（09-04 正常日对照）；负荷预测仅 09-07 的 96 时段（480,000 行）。没有为其他日期伪造预测/质量值。
- **Hive 7 天说明**：Hive 侧保留 ODS/DWD 全 7 天事实与 DWS 城市/区/街道 7 天汇总；网格×时段 7 天层由上述 map-only 提取 + pandas 生成后进入 ADS/MySQL，Hive 只保留原始 09-07 `dws_grid_15min`（480,000 行）。

## 12. 2026-12-25 增量：供需匹配行点击定位地图

- **此前缺口**：供需行有 `@click`，旧实现仅切换 `slot=0/mapMode=grid`、加载详情并高亮行；没有让地图中心/缩放移动到目标网格，也没有地图上的目标标记，所以用户感觉“找不到行定位地图”。现已在 `store/dashboard.js` 新增 `mapLocate{grid_id,lon,lat,seq}`，在 `SpaceMap.vue` 中实现定位。
- **点击后行为**：① 切回网格散点、`slot=0`、日充电量 `energy` 指标（保证无桩候选也包含在 28,110 个点中）；② `geo.center=[lon,lat]`、`geo.zoom=8`（在 `scaleLimit.max=8` 内）；③ 第二个散点系列「定位网格」在目标坐标绘制金色光环；④ 打开 `/grids/{id}` 详情浮层；⑤ 供需行显示 `.is-selected` 选中态。目标点 `convertToPixel` 落在图表的 `layoutCenter`（横向 39.5%、纵向 51%）。
- **边界**：从区划模式或分时状态点击供需行，会切回网格快照并重新放大定位（修复了切换模式后 geo 组件被旧 series 合并覆盖的问题）；点击「复位视图」清除定位并恢复全市视图；切换日期后选中网格/定位保持并按新日期重新加载详情；点击地图散点仍可打开详情但不强制重置全景视角（仅行点击触发 center/zoom）；快照 slot0 下被点选的散点也会显示光环，分时状态不显示光环。
- **实测**：新增 `frontend/tests/supply-locate.mjs`，真实后端 **12 passed / 0 failed**：潜在需求行 135_166（无桩）与设施闲置行 155_102（有桩，且先切换到区划模式再点击）均验证：详情浮层、选中行、切回 grid/slot0/energy、geo center 等于目标经纬度、zoom=8、定位系列恰有 1 个目标点、目标投影在图内中心；无 console error/warning。证据 `docs/evidence/frontend-supply-locate.json`，截图 `frontend/screenshots/live/supply-locate-135_166.png`、`supply-locate-155_102.png`。完整 live E2E 复跑 **126/0**（E2E 的散点系列断言更新为允许多个 scatter 系列：主散点 + 定位光环），日期切换仍 **33/0**。

## 13. 2026-12-25 口径澄清：供给侧结构的故障/离线状态不随时间变化

- **原因**：`ads_supply_structure` 的 `status` 4 行来自 `dim_pile_info.status`（56,708 根桩的资产静态台账：正常 54,987、故障 587、离线 562、检修 572），源表没有日期/时段字段；`ads_kpi.piles_normal` 7 天均为 54,987，因此按日期或 slot 切换不会、也不应改变这些数量。
- **原始分时数据也不含设备状态**：`cpw_ods.pile_15min`（原始 `charge_15min.csv` 55 列）只有每个桩型的 `_t`（总桩数）、`_o`（占用）、`_f`（**空闲**）、`_p`（充电功率），且 `t = o + f`；**`_f` 不是故障**，也没有故障/离线/在线状态列。`dwd_power_15min` 只有 charge_load/pv_gen/station_load；`ads_grid_15min` 只有电量/车辆/负载率等。将静态故障/离线数按日期或 slot 人为变化属于伪造数据，因此未实现。
- **已做的界面澄清**：供给侧结构面板的桩状态行明确标注「静态台账」，页脚改为“桩状态为静态台账，不随日期/时段变化”，悬停说明写明 `_f` 是空闲不是故障；`/meta.definitions.supply_structure.note` 同步说明。属口径标注，不改静态数值。
- **可选的诚实扩展**：源数据支持按日期+slot 展示真实的 **占用/空闲/总桩数/充电功率** 分时变化（`_o/_f/_t/_p`），但这不是故障/离线状态；需用户确认是否要新增该分时运行观测，不能替代或改写设备故障台账。
- **回归**：完整 live E2E **126/0**（含三档字号、裁切检查；新标注 11px 合规），其余测试不受影响。提交后部署 dist `index-k0KsNDdP.js` / `index-Do7bBxDK.css`。

## 14. 2026-12-25 增量：供给侧结构增加 15 分钟分时运行观测

- **口径边界**：运营商/投运年份/桩故障·离线·检修·正常仍为静态台账（`dim_pile_info.status` 等，不变）；源数据能按日期+15 分钟变化的真实量只有桩侧 `_t` 总桩、`_o` 占用、`_f` 空闲、`_p` 充电功率（`t=o+f`）。新增行明确命名“分时运行”，不把 `_f` 当故障。
- **数据**：Hive `05m_pile_ops_15min.sql` 对 `cpw_dwd.dwd_pile_15min` 按 `dt,slot` 汇总 `SUM(pile_t_sum/pile_o_sum/pile_f_sum/pile_p_sum)` 与 `COUNT(*)`；导出 `pile_ops_15min.tsv` 672 行（7×96）→ `build_pile_ops_state.py` 生成 `/data/cpw/state/pile_ops_15min.json`：672 个 15 分钟行 + 7 个 slot=0 当日等权均值行 = **679 行**。校验 `max|t-o-f|=0`，观测行数 4,069~4,898/时段（缺测/故障窗口减少，不插补）。
- **接口**：新增 `GET /api/v1/supply-structure/runtime?dt=YYYY-MM-DD&slot=0..96`（第 20 个路径；`slot=0` 返回 `day_mean` 全天均值，1..96 返回 15 分钟实测量；缺数据 404、越界 422）。字段：`total_piles, occupied_piles, free_piles, charging_power_kw, occupancy_rate, free_rate, observed_rows, expected_rows, time_label, granularity, source, note`。后端单测 **169 passed**（新增 runtime 测试及 20 路径断言）。
- **前端**：`store/dashboard.js` 新增 `pileOpsCache` / `ensurePileOps` 并用 `watch(date|slot)` 自动加载；`SupplyStructure.vue` 新增「分时运行 15min」行（占用/空闲占比条 + 占用、空闲、观测总桩、充电功率 + 时段标签），`slot=0` 标注「全天均值（96 时段）」，随 15 分钟时间轴/播放逐帧更新。实测样例：2026-09-07 slot72（17:45–18:00）占用 17,786、空闲 27,930、观测总桩 45,716、充电 202,092.8 kW（观测 4,073/5,000 行，处于故障窗口）；2026-09-06 slot72 占用 19,075、充电 197,923.7 kW；2026-09-06 slot0 日均占用 10,339.4、充电 86,278.4 kW。静态台账在切换前后保持正常 54,987 / 检修 572 / 离线 562 / 故障 587。
- **测试**：新增 `frontend/tests/supply-runtime.mjs`，真实后端 **13 passed / 0 failed**（默认 slot0 日均、切日期、切 slot72、切回日期、复位快照、静态台账不变、数值≠日均、面板不裁切、无 console 错误）；证据 `docs/evidence/frontend-supply-runtime.json`，截图 `frontend/screenshots/live/supply-runtime-2026-09-06-slot72.png`、`supply-runtime-2026-09-07-slot72.png`。完整 live E2E **126/0**，日期切换 33/0，供需定位 12/0。

## 15. 2026-12-25 新增：D4 设计说明 PDF（12 页）

- **交付文件**：`docs/CPW-D4-设计说明.pdf`（A4，12 页，约 2.93 MB，PDF 文本可检索、中文字体已嵌入；标题元数据 `CPW · D4 设计说明 · 计算原理与后端数据库操作`）。
- **内容结构**：封面；目录与设计原则；总体架构与数据流；Hive 加工原理（DWD 清洗、可加性聚合、DWS 公式与 SQL 摘录）；服务层 MySQL 20 表 + HBase 3 表（RowKey、索引、装载与 state）；读路径/API 操作（20 条路径 → 数据库操作、SQL 下推、缓存、降级）；前端数据计算（一）（KPI、7 日趋势、96 点、区排名、街道、桩型、供给侧、15 分钟运行观测）；前端数据计算（二）（地图 SQL/p99+sqrt、NULL/0、区划聚合、网格 HBase 点查、街道前缀扫描/MySQL 回落、7 日 3.36M 网格的 Hive map-only + pandas 重建）；评分/质量/预测（公式、表、条件聚合与实值）；可视化设计（实机截图、图形选型理由、颜色/交互/性能取舍）；**口径声明表**；验证、差异与边界。
- **源文件与重建**：`docs/d4/d4.html`、`docs/d4/d4.css`、`docs/d4/assets/overview.png`（实机截图副本）、`docs/d4/build_d4.cjs`（Playwright + Edge 打印 A4 PDF）。重建：`node docs/d4/build_d4.cjs`；布局 QA 日志见 `docs/d4/build.log`（页 2–12 无溢出；封面装饰性伪元素被裁剪，不计内容溢出）。
- **QA 工具与结果**：`docs/d4/check_pdf.py`（pypdf，bundled Python 运行）验证页数 = **12**、每页 A4（595×841.9 pt）、每页页脚页码、文本可提取、含关键值（20 张 MySQL / 3 张 HBase / 57,972,208 / 4,298,321 / 36,122,792 / 15.57 / 0.4303 / 3,216,159 / 3,360,000 等）、字体嵌入（Microsoft YaHei、Segoe UI、Consolas 等）。另以 LibreOffice 渲染抽查第 1/10/12 页，视觉无裁切/重叠。
- **状态变化**：此前交付说明中“不生成 PDF”的条目已由本条覆盖：D4 PDF 现已生成；D5 录屏仍未生成（用户仅要求生成 D4）。任务书原始参考图不变，系统运行数据与部署状态未因生成 PDF 发生修改（仅生成本地文档与静态截图副本）。
