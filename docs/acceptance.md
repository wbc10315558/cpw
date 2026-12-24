# 验收记录（可复现）

> 验收环境：`bigdata` 192.168.0.168；本地工作区 `F:\bd`；SSH 隧道 `127.0.0.1:18000 → 192.168.0.168:8000`。  
> 验收时间：2026-12-24（+08:00）。证据文件：`docs/evidence/`、`ops/audit/`、`data-pipeline/reports/`、`frontend/screenshots/`。  
> 本文件只记录**实际执行并取得的结果**；未执行的项目明确标注为“未执行/局限”，不冒充通过。

## 1. 结论摘要

| 维度 | 结果 | 证据 |
|---|---|---|
| 环境与约束 | 单机原生部署；无 Docker；Hadoop 3.3.6 伪集群；Hive 3.1.3 / HBase 2.5.10-hadoop3 / MySQL 8.0.46；服务 systemd 化 | §2 |
| 数据构造与校验 | 原始数据 3,669 MB；`verify_data.py` 与基线一致（车侧 36,151,694 行、网侧 18,555,489 行等） | §3、`docs/evidence/dataset-validation.json` |
| Hive / MySQL / HBase | Hive ODS/DWD/DWS/ADS 真实执行；MySQL `cpw_app` **20 张表**；HBase `cpw` **3 张表**；服务层数字通过守恒/对账校验 | §4 |
| 后端/API | 168 项单元测试通过；19 个业务路径 + OpenAPI/docs；真实 MySQL/HBase/状态文件联调 | §5、`docs/evidence/api-acceptance.json` |
| 前端/大屏 | 三分辨率无滚动/等比缩放；28,110 点、区划聚合、96 帧播放、三级联动、口径浮层、容错；真实数据 E2E | §6、`docs/evidence/frontend-acceptance.json`、截图 |
| 安全 | 仅私网/SSH 隧道访问；UFW 默认拒绝；公网 8000/8085 探测超时；无密钥入库 | §7 |
| 审计 | 远程操作自动留痕（本地 + 服务器副本 + 5 分钟计划任务镜像）；日志密钥扫描 0 命中 | §8、`ops/audit/` |
| 已知差异 | 任务书示例 7.8%/15.68–15.91、郊区口径、部分资产行数；按实测与生成数据如实记录 | §9 |
| 未执行 | 未生成 PDF/录屏（用户明确指示）；@@REBOOT_LINE@@ | §9 |

## 2. 环境与约束

| 检查 | 实测 | 结论 |
|---|---|---|
| 单机 | `hostname=bigdata`，`192.168.0.168/24`；4 vCPU；30 GiB 内存（可用 30 GiB）；`/data` 40 GB 独立挂载 | 符合 |
| 数据盘 | `@@DISK_STATS@@` | 符合 |
| Docker/容器 | `docker`/`podman`/`containerd` 命令均不存在，无容器运行时进程 | 禁止项未违反 |
| 版本 | Java `1.8.0_514`；Hadoop `3.3.6`；Hive `3.1.3`；HBase `2.5.10-hadoop3`；MySQL `8.0.46`；Python `3.10.15`（cpw 运行时）/`3.10.12`（系统）；Node 本地构建 `v26.15.0` | Hadoop 3 主版本；其余均为支持 Hadoop 3 的发行版 |
| HDFS 伪集群 | 单机部署 1 NameNode、1 DataNode、1 SecondaryNameNode、1 ResourceManager、1 NodeManager；`fs.defaultFS=hdfs://bigdata:9000`；`dfs.replication=1`；`Live datanodes (1)` | 符合“HDFS 伪集群” |
| 原生部署 | `/data/opt/{hadoop-3.3.6,hive,hbase}` 原生发行包；systemd 单元；MySQL 系统包；无容器 | 符合 |
| 服务管理 | `cpw-hdfs-*`、`cpw-yarn-*`、`cpw-hbase-*`、`cpw-hive-*`、`cpw-web` 全部 `active (running)` 且 `enabled`；`systemctl --failed` 0 项；MySQL enabled | 见 `docs/evidence/infra.txt` |
| 开机自启 | 所有 `cpw-*` 单元已 `systemctl enable`；依赖顺序见 `deploy/systemd/`；@@REBOOT_LINE@@ | @@REBOOT_RESULT@@ |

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

### 4.1 Hive

真实在 HDFS `/cpw/ods` 上执行：外部表 `cpw_ods` → 清洗 `cpw_dwd` → 维度 `cpw_dim` → 汇总 `cpw_dws` → 导出 `cpw_ads`。SQL 位于 `data-pipeline/sql/hive/`，逐表血缘见 `docs/data-lineage.md`。@@HIVE_COUNTS@@

### 4.2 MySQL `cpw_app`（20 张表）

由 `data-pipeline/scripts/load_mysql.py` 使用 `cpw_pipe` 写入服务表；`LOAD DATA LOCAL INFILE`；逐表实际行数：

@@MYSQL_COUNTS@@

### 4.3 HBase `cpw` 命名空间

@@HBASE_COUNTS@@

### 4.4 守恒与一致性

@@CONSERVATION@@

### 4.5 KPI / 结构 / 质量 / 预测 / 评分实测

@@DATA_METRICS@@

## 5. 后端与 API 验收

@@API_ACCEPTANCE@@

## 6. 前端与大屏验收

@@UI_ACCEPTANCE@@

## 7. 安全与网络

| 检查 | 实测 | 结论 |
|---|---|---|
| Web 监听 | `ss -lntp`：`192.168.0.168:8000`（Uvicorn），非 `0.0.0.0`、非 `[::]` | 仅内网 |
| 防火墙 | `ufw status verbose`：默认 `deny (incoming)`；仅放行 `22/tcp` 与 `192.168.0.0/24`；active + enabled | 符合 |
| 公网探测 | 从本地与服务器访问 `http://116.63.111.56:8000/`、`:8085/version/cluster`，均 4–6s 超时（HTTP 000） | 未暴露公网 |
| 内网可达 | `curl http://192.168.0.168:8000/api/v1/health` 200；HBase REST `:8085/version/cluster` 200；Hive/HDFS/MySQL 内网检查通过 | 符合 |
| 账户权限 | `cpw_api` 仅 SELECT on `cpw_app.*`；`cpw_pipe` 仅 `cpw_app.*`；`hive` 仅 `hive_metastore.*`；口令随机 32 字符 | 最小权限 |
| 密钥入库 | `git ls-files` 无 `.env`/secrets/`.venv`/`node_modules`/大数据；本地 secrets 在 `.gitignore`；审计日志密钥扫描 0 命中 | 符合 |
| Web 认证/TLS | 未实现登录与 TLS；内网大屏定位，外部经 SSH 隧道/私网访问 | 已知边界 |

> 说明：Hive Metastore/HiveServer2/HBase REST 等原生组件监听通配地址；UFW 仅允许内网网段访问，外部不可达；业务目标地址统一为 `192.168.0.168`。Web 显式绑定私网地址。

## 8. 操作审计

@@AUDIT_STATS@@

## 9. 已知差异、局限与未执行项

1. **任务书示例值差异**（不伪造、不硬编码）：见 `docs/business-answers.md` 第 3 节与 `docs/metrics.md`。实测 09-07 峰值降幅 15.57%、故障窗口桩侧缺测 18.24%~18.62%、网侧 16.78%~17.02%；任务书示例写 7.8%、15.68%~15.91%。差异原因：参考值与本次按给定生成脚本/SEED 实测结果不一致；所有页面/接口展示可复算的实测值，并保留正常日基线。
2. **郊区口径**：实测郊区 5 区桩占 9.58%、充电量占 0.42%（不是相反）；页面页脚按实测方向展示。
3. **体量/行数差异**：原始 CSV 3,669 MB（参考 JSON 3,728 MB）；`grid_pile_profile` 实际 24,416 行（旧文档 21,709）；`ads_forecast` 按 480,000 行装载（任务书资产清单 479,872）。服务层关键 KPI 与任务书一致（日充电量 2,465,487；负载率 1.43%；全量/正常桩数、容量一致）。
4. **HBase 街道车流口径**：`cpw:street_15min`/`street_daily` 来自任务包 HBase 导出 CSV（原始有效车侧行含重复；09-07 车流 42,815,050），作为“原始导出基线”；MySQL 服务表来自清洗 DWD（09-07 42,798,841）。电量/负荷完全一致；街道车流差约 0.04%。`/streets/{code}/intraday` 优先 HBase，回落 MySQL 时返回 `source=mysql-fallback`；`cpw:grid_latest` 点查用于网格详情。
5. **D4/D5**：按用户“只关注代码和文档，不需要 PDF/图片等仅提高观赏性操作”，未生成 8–12 页 PDF 与 5 分钟录屏；设计说明以 Markdown 交付（`docs/architecture.md`、`docs/metrics.md`、`docs/business-answers.md`），验收以可复跑脚本与证据代替视频。D6 分工见 `docs/team.md`。
6. **高可用/扩展**：单节点、副本 1、无 NameNode HA / HBase 多 RS / MySQL 主从；Hive 使用 MR（未启用 Tez/LLAP）；适用于课程/演示，不作为生产高可用方案。
7. **安全边界**：无 TLS/登录；仅适合内网；跨网请使用 VPN/SSH 隧道与前置认证代理。
8. **PDF 展示图**：未将任何运行信息打印为 PDF；`cpw/02-大屏任务书/图/` 为任务包原始参考图，保留不动。

## 10. 复验命令（本地）

```powershell
# 1) 隧道（若未建立）
ssh -N -L 18000:192.168.0.168:8000 bigdata

# 2) API 验收（写入 docs/evidence/api-acceptance.json）
python ops/acceptance_api.py

# 3) 前端真数据 E2E（先确保已部署最终 dist；前端测试脚本见 frontend/tests）
cd frontend; $env:DASH_URL='http://127.0.0.1:18000/'; node tests/e2e.mjs

# 4) 审计查看 / 镜像
python ops/show_audit.py --limit 20
schtasks /Run /TN "CPW-BD-Audit-Mirror"
Get-Content ops/audit/sync.log -Tail 5
```

远程只读证据采集：`python ops/bd.py execf ops/acceptance_infra.sh`。
