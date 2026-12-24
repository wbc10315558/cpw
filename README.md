# 上海市车桩网充电服务运行监测大屏

> 《大数据可视化》期末大作业 · 完整交付（数据构造 → Hadoop 3 伪集群 → Hive/HBase/MySQL → FastAPI → Vue 3 + ECharts 5）
>
> 交付环境：`bigdata`（4 vCPU / 31 GiB / 40 GB `/data` 数据盘 / 内网 `192.168.0.168`）  
> 数据时点：2026-09-07 23:45（范围 2026-09-01~09-07）  
> 代码与文档：本仓库；大屏服务：`0.0.0.0:8000` **所有网络接口**：公网 `http://116.63.111.56:8000/`、Tailscale `http://100.64.0.1:8000/`、内网 `http://192.168.0.168:8000/`、本机 `http://127.0.0.1:8000/` 均可达；API 文档同上 `/docs`。**2026-12-24 22:34 已按用户要求停用并卸载 UFW，当前没有主机防火墙；无登录/TLS；实测云侧防护未拦截 8085/3306 等后端端口（见 §2 警告）**。

## 1. 交付内容

| 交付物 | 位置 | 状态 |
|---|---|---|
| 可运行大屏（1920×1080 一屏不滚动） | `frontend/` → 部署 `/data/cpw/web/static` | 见 `docs/acceptance.md` |
| 后端服务（FastAPI，≥10 接口，Pydantic 契约，`/docs`） | `backend/` → `/data/cpw/web/backend`，systemd `cpw-web` | 20 个业务路径 + OpenAPI |
| 数据 SQL / 加工脚本（可复跑） | `data-pipeline/`（Hive DDL/DWD/DWS/ADS、评分、预测、MySQL 装载、HBase 装载） | 真实链路，见 `docs/data-lineage.md` |
| 设计说明（D4，8~12 页 PDF） | **`docs/CPW-D4-设计说明.pdf`**（2026-12-25，12 页）：计算原理、后端数据库操作、图形选型与口径声明表；源文件 `docs/d4/` | 已生成；可 PDF 检索 |
| 演示录屏（5 分钟） | **按用户要求不录制**；交互说明与可复现验收脚本见 `docs/acceptance.md`、`frontend/tests/` | 未生成视频 |
| 分工说明 | `docs/team.md`（实际交付角色与文件归属；课程签名栏保留） | 已提供 |
| 源码仓库 | 本目录 `git` 仓库；`.gitignore` 排除密钥/大数据/依赖/审计原文 | 见 `git log` |
| 运维与审计 | `docs/operations.md`、`docs/audit.md`、`ops/`、`deploy/`、`ops/audit/` 本地记录 | 审计网关自动落盘；交付期定时镜像已清理（脚本保留） |

> D4 已按用户 2026-12-25 的最新要求生成 12 页 PDF（`docs/CPW-D4-设计说明.pdf`，源文件可在 `docs/d4/` 重建）；D5 录屏仍不生成，交互与验收以可复跑脚本、实机截图和证据代替。

## 2. 现场访问

**当前（2026-12-24 22:26 起 Web 监听 `0.0.0.0:8000`；22:34 起 UFW 已停用、卸载并清理遗留链）。所有网络接口暴露，无需 SSH 隧道：**

| 网络 | 地址 |
|---|---|
| 公网 | `http://116.63.111.56:8000/`（实测 HTTP 200） |
| Tailscale | `http://100.64.0.1:8000/`（`tailscale0`，实测 200） |
| 内网 | `http://192.168.0.168:8000/`（服务器本机实测 200；同一内网/路由可达时可用） |
| 服务器本机/回环 | `http://127.0.0.1:8000/`（实测 200） |

- 监听实测：`ss -lntp` → `LISTEN 0.0.0.0:8000`（Uvicorn pid 267348）；`iptables -S INPUT` → `-P INPUT ACCEPT` + 仅 Tailscale `ts-input`（UFW 相关链/跳转 0 条）；`command -v ufw` → not found，`/etc/ufw` 不存在。
- **严重安全警告（实测）**：按用户要求卸载 UFW 后，**不再有任何主机防火墙**。从本机经公网 `116.63.111.56` 实测，除 8000 外，**3306（MySQL）、8085/8086（HBase REST/信息）、8088（YARN）、9870（HDFS UI）、16010/16030（HBase Master/RS UI）、10000/10002（Hive）、9083（Metastore）、2181（ZK）、9000（HDFS RPC）、16000/16020、8042、13562** 等均 TCP OPEN；`http://116.63.111.56:8085/version/cluster` 返回 `2.5.10-hadoop3`。**云服务商当前的安全组/防护并未拦截这些端口**（至少对本机公网有效），不能假设“云侧已防护”。请立即在云控制台安全组只放行 22 与所需端口（如 8000），或恢复主机防火墙；在此之前这些服务处于公网可访问状态。
- 系统**没有登录、没有 TLS**；任何能访问 `http://116.63.111.56:8000/` 的人都能查看大屏和只读 API；数据为合成数据，但后端端口暴露风险更高（MySQL/HBase/Hive/YARN/HDFS）。建议立即收紧云安全组；若需要我可恢复主机防火墙（iptables/nftables 或重装 UFW）或把后端服务改绑 Tailscale/回环。
- 回滚到仅 Tailscale/回环：先恢复主机防火墙或在云安全组屏蔽 8000 与后端端口；再把 `/etc/cpw/cpw.env` 的 `CPW_HOST` 改回 `100.64.0.1` 或 `127.0.0.1`，`systemctl restart cpw-web`；仅 Tailscale 时 unit 还需恢复 `After/Wants=tailscaled.service`。步骤见 `docs/operations.md` 与 `docs/acceptance.md` §7.4。
- 详细运维命令见 `docs/operations.md`。

### 业务日期切换（2026-09-01 ~ 2026-09-07，7 天）

- **入口**：大屏顶栏右侧「业务日期」下拉（`data-testid="date-select"`），默认 `2026-09-07`；也可直接点击底部「7 日趋势」的柱形或折线切换到对应日期（当前日期有白色描边）。
- **随日期切换**：8 张 KPI、16 区排名（5 指标）、街道 Top10、地图（全天 28,110 网格 / 96 时段 5,000 有桩网格 / 区划聚合）、日内 96 点曲线（全市/区/街道）、供需匹配双榜、网格/区/街道详情。顶栏「数据时间」同步显示所选日期 23:45:00。
- **固定展示（不随日期）**：桩型结构、供给侧结构（全量静态结构口径）；数据质量（09-07 故障日诊断）；负荷预测（09-07，96 时段）。后两者标题已标注「固定 09-07」。
- **故障窗口按日期条件显示**：仅 `2026-09-07`（`is_fault_day=true`）在时间轴显示红色故障带与「故障窗口 slot 69–80」标签、日内曲线绘制故障窗口阴影；其它 6 天时间轴无故障带/无「故障窗口」字样，日内曲线不绘制故障窗口。**日内曲线以当日各 slot 的 `is_fault_window` 真实标记决定是否绘制阴影**（不是只看配置对象）；即使浏览器 `sessionStorage` 里还缓存着旧版接口响应（带 `fault_window` 配置但当日所有 slot=false），也不会绘制。API `/trends/intraday` 的 `fault_window` 在非故障日返回 `null`、所有 slot `is_fault_window=false`，09-07 仍返回窗口且 12 个 slot 为 true。右侧「数据质量与口径」面板固定 09-07 诊断，已明确标注“固定 09-07”。
- **供需匹配行定位地图（已实现）**：点击「潜在需求」或「设施闲置」任意一行后：① 切回网格散点、`slot=0` 全天快照、日充电量指标；② 地图以该网格经纬度为中心放大到 8 倍；③ 在目标网格绘制金色定位光环；④ 打开该网格详情浮层，行显示选中态。即使当时在区划模式或分时状态，也会切回网格快照并定位；点击「复位视图」清除定位并恢复全市视图。实测 12/0（含从区划模式点击闲置榜行），截图 `frontend/screenshots/live/supply-locate-135_166.png`、`supply-locate-155_102.png`。
- **供给侧结构：台账静态 + 分时运行 15 分钟**：运营商 6 家份额、投运年份 8 档、桩状态（正常 54,987 / 检修 572 / 离线 562 / 故障 587，来自 `dim_pile_info.status`）为静态台账，不随日期/时段变化——源数据没有分时故障/离线字段，`_f` 是空闲不是故障。**新增「分时运行 15min」实测行**：按所选业务日期 + 时间轴 slot 展示占用、空闲、观测总桩、充电功率（源 `cpw_dwd.dwd_pile_15min.pile_t/o/f/p_sum`，`t=o+f`）；slot=0 为当日 96 时段等权均值，slot=1..96 为该 15 分钟时段实测量。缺测不插补，按当刻实际观测行汇总（`observed_rows/expected_rows` 如实显示在悬停说明中）。API：`GET /api/v1/supply-structure/runtime?dt=&slot=`；7 天实际数据状态文件 `state/pile_ops_15min.json`（679 行）。实测 13/0。
- **数据覆盖**：`ads_grid_snapshot` 196,770 行（7×28,110）；`ads_grid_15min` 3,360,000 行（7×480,000）；`ads_forecast` 仍为 480,000 行（09-07）。区/街道/KPI/曲线的 7 天数据在扩展前已具备。
- **接口**：`/map/grid`、`/map/districts` 的 `dt` 支持全部 7 天（`slot=1..96` 也可查历史日期）；`/grids/{id}?dt=` 支持历史日期（历史日仅 MySQL 快照，无 HBase `cpw:grid_latest`）；`/supply-demand?dt=` 等 7 天可用。
- **实测**：7 天 API 验收 183/0（含每日 10 组联动检查）；真实 UI 日期切换 **33/0**（7 个不同日电量、7 天 KPI/排名/街道/曲线/地图/供需、历史日 slot72 地图、7 天故障窗口条件显示、无 console 错误）；供需行定位 **12/0**；全量数据校验 285/0；后端单测 168 passed；原有完整 live E2E 126/0 仍通过。

### 实测 KPI（2026-09-07，全量口径）

| 指标 | 值 | 口径 |
|---|---|---|
| 陆域网格 | 28,110 格 | 500m 网格，16 区、226 街道 |
| 有桩网格 | 5,000 格 | 占陆域 17.79% |
| 充电站 | 11,401 座 | 其中 V2G 3,995 座 |
| 充电桩 | 56,708 根；正常 54,987 根（96.965%，界面显示 96.97%） | 主值全量，副行正常 |
| 装机容量 | 7,176,144 kW；正常 6,972,965 kW | 主值全量，副行正常 |
| 日充电量 | **2,465,487 kWh** | `Σ(charge_load)×0.25`，09-07 观测值，不插补 |
| 日均负载率 | **1.43%**（0.014315） | 日充电量 ÷（全量装机 × 24h） |
| 街道/镇 | 226 个 | 16 个行政区 |

数据体量：原始 CSV 3.67 GB；车侧 36,151,694 行（坏网格 14,457 行、重复行约 0.04%，清洗后进入 DWD）；桩侧 3,265,025 行（负功率 232 行，保留为质量证据）；网侧 18,555,489 行。

## 3. 架构速览

```text
cpw 生成 (SEED=20260905) → CSV 3.67GB
  → HDFS /cpw/ods（Hadoop 3.3.6 伪集群，副本 1）
  → Hive 3.1.3 (MR): cpw_ods → cpw_dwd → cpw_dws → cpw_ads
  → MySQL 8.0.46 cpw_app（20 张服务表） + HBase 2.5.10-hadoop3（3 张表，REST 8085）
  → FastAPI（只读 MySQL/HBase，19 路径，/docs）
  → Vue 3 + ECharts 5（1920×1080 固定舞台，无外部依赖）
```

- 原生部署：Java 8 / Hadoop 3.3.6 / Hive 3.1.3 / HBase 2.5.10-hadoop3 / MySQL 8.0.46；无 Docker。
- 服务由 systemd 管理并开机自启：`cpw-hdfs-*`、`cpw-yarn-*`、`cpw-hbase-*`、`cpw-hive-*`、`cpw-web`；MySQL 用系统单元。
- 完整取舍、端口、限制见 `docs/architecture.md`；服务列表 `systemctl list-units 'cpw-*'`。

## 4. 仓库导航

| 路径 | 内容 |
|---|---|
| `docs/api-contract.md` | API 契约（字段、单位、错误语义、上限、轮询/回落约定） |
| `docs/data-model.md` | 20 张 MySQL 表、HBase RowKey、Hive 层级、状态文件、评分/预测权威定义 |
| `docs/architecture.md` | 版本、端口、安全边界、设计取舍、目录 |
| `docs/metrics.md` | 指标口径、实测阈值、预测公式与评估、任务书数值差异说明（数据流水线维护） |
| `docs/data-lineage.md` | 逐表来源：CSV → HDFS → Hive → MySQL/HBase → API；复跑命令 |
| `docs/business-answers.md` | 五个业务问题的结论、证据、口径与局限 |
| `docs/operations.md` | 启停、健康检查、备份恢复、常见故障、安全基线 |
| `docs/audit.md` | 操作审计方案与检查方法 |
| `docs/acceptance.md` | 验收结果：环境/数据/API/前端/安全/审计/重启/性能 |
| `docs/team.md` | 分工与交接 |
| `docs/CPW-D4-设计说明.pdf` / `docs/d4/` | D4 设计说明 PDF（12 页）与可重建源文件（HTML/CSS/构建脚本/实机截图） |
| `backend/` | FastAPI 源码、测试、requirements、README |
| `frontend/` | Vue 3 + Vite + ECharts 源码、构建产物、交互自测 |
| `data-pipeline/` | Hive SQL、Python 评分/预测/质量/装载、校验报告、复跑说明 |
| `deploy/` | **模块化新机部署脚本（README/参数/版本表）**、systemd 单元、旧远程参考脚本 |
| `ops/` | 审计网关 `bd.py`、一次性安装步骤、验收脚本、本地审计记录（`ops/audit/`，不入库） |
| `cpw/` | 原始任务包（数据构造、任务书、参考图；runtime/大数据不入库） |

## 5. 本地开发与测试

```powershell
# 后端（Python 3.10+，需可访问 MySQL；本地可先跑单测）
cd backend
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
$env:CPW_DB_PASSWORD='...'; .\.venv\Scripts\python -m pytest -q
# 启动：$env:CPW_DB_PASSWORD='...'; .\.venv\Scripts\python run.py   (run.py 默认 0.0.0.0；本部署由 /etc/cpw/cpw.env 设 CPW_HOST=0.0.0.0)

# 前端
cd frontend
npm ci
npm run build        # 产出 dist/
npm run dev          # 本地开发，/api 默认代理到 http://127.0.0.1:18000；当前可直接用 VITE_API_TARGET=http://100.64.0.1:8000 或 http://116.63.111.56:8000
```

- 生产构建不含任何 mock 数据；所有数字来自相对路径 `/api/v1`。
- 前端交互验收脚本与截图见 `frontend/tests/`、`frontend/screenshots/`；API 验收：`python ops/acceptance_api.py`（默认 `http://100.64.0.1:8000`；公网验证用 `--base http://116.63.111.56:8000`）。
- 远程部署/重建见 `docs/operations.md`、`data-pipeline/README.md`。

## 6. 与任务书示例的差异（必须阅读）

详见 `docs/metrics.md` 的“与任务书参考值差异”与 `docs/acceptance.md`。要点：

1. **峰值降幅/缺测率**：任务书示例写“低 7.8%”“缺测 15.68%~15.91%”；用给定生成脚本与 `SEED=20260905` 实测：09-07 观测峰值较 09-01~04 均值低 **15.57%**；故障窗口桩侧缺测 **18.24%~18.62%**、网侧 **16.78%~17.02%**。页面与接口一律使用可复算的实测值，不硬编码示例值；原因同为采集故障缺测。KPI 日充电量仍为任务书值 2,465,487 kWh。
2. **郊区口径**：实测郊区 5 区持有 **9.58% 的桩**、贡献 **0.42% 的日充电量**；任务书参考图文字顺序易被误读为“电量 9.6%、桩 0.42%”，页面按实际方向展示。
3. **投运年份极差**：任务书示例写“11.68%~15.20%、极差 3.52pp”；由生成脚本实际输出 `dim_pile_info.build_year` 计算，8 年占比 **12.22%~12.65%、极差 0.43pp**（桩数口径；容量口径 12.06%~12.78%、极差 0.72pp）。页面/接口展示实测 0.43pp，不硬编码 3.52pp。运营商极差 0.24pp 与任务书一致；正常桩占比精确 96.965%（显示 96.97%；任务书截断写 96.96%）。
4. **`grid_pile_profile` 行数**：任务包 README/数据字典写 21,709 行，生成脚本实际输出 **24,416 行**（`Σ pile_cnt=56,708`，有桩网格仍为 5,000）；服务层 KPI/结构以 `dim_pile_info` 为准，不依赖该行数。
5. **`ads_forecast` 行数**：任务书资产清单写 479,872；本实现按 5,000 有桩网格 × 96 时段完整候选集装载 **480,000 行**（actual/pred 可为 NULL，评估按匹配样本）。
6. **HBase 街道车流**：`cpw:street_15min`/`street_daily` 按任务包 HBase 导出 CSV 装载（含对应日重复行，车流比清洗后高约 0.04%）；MySQL `ads_street_*` 使用清洗后 DWD，电量一致。`/streets/{code}/intraday` 优先 HBase；回落 MySQL 时 `source=mysql-fallback`。详见 `docs/metrics.md`。
7. **性能**：首屏/指标切换/播放 5k 帧满足目标；28,110 点单次 `setOption` 在 headless 软件 Canvas 下约 0.5s，未达到任务书建议的 <100ms（`large:true` 会破坏 `visualMap`，未采用）；如实记录于 `docs/acceptance.md`、`frontend/README.md`。
8. **D4/D5**：D4 设计说明 PDF 已生成（12 页，`docs/CPW-D4-设计说明.pdf`）；D5 录屏未生成（原用户指示）；D6 见 `docs/team.md`。

## 7. 审计与可追溯

- 所有远程操作经 `ops/bd.py` 自动落盘：`ops/audit/audit.jsonl`、`ops/audit/raw/`；服务器 `/var/log/bd-ops` 独立副本；交付期 Windows 计划任务 `CPW-BD-Audit-Mirror` 每 5 分钟拉取到 `ops/audit/remote/`，**已在交付后清理**（`sync_audit.ps1` 保留以便按需重建）。详见 `docs/audit.md`。
- 每个页面数字可按 `ads_*` → Hive `dws_*`/`dwd_*` → `cpw_ods` → `/cpw/ods/dt=...` 倒查；每个口径浮层包含来源表名。
- 旧版参考截图仅作为任务书输入保存在 `cpw/02-大屏任务书/图/`，不参与运行时。

## 8. 已知限制

- 单节点伪集群、副本 1、无 HA；仅适用于课程/演示与单机容量内使用。
- **全新机器部署：已提供模块化脚本，但仍不是单一 one-click**。新增 `deploy/` 模块（预检、纯文本 secrets 模板/校验、apt 基础包、MySQL、Hadoop、HBase 2.5.10-hadoop3、Hive、systemd、Web、无 CSV 的数据生成、构建归档），参数集中到 `deploy/deploy.env`，旧下载脚本已纠正为 HBase 2.5.10-hadoop3 并移除 Tez；详见 `deploy/README.md`。仍未整合：data-pipeline 长流程（按 `data-pipeline/README` 单独执行）、需 Node/npm 的前端构建、仍需用户填写的机器参数/密钥/上传归档；**未在干净虚机端到端验证**。详见 `docs/operations.md` §10。
- Hive 使用 MR（4 核），大批量作业为分钟级；未启用 Tez/LLAP。
- 数据仅一周且 09-07 故障；预测为星期感知历史加权模型，不能支撑全年规划（见 `docs/business-answers.md` 第 5 节）。
- 系统未提供登录认证/TLS；**当前 Web 位于 `0.0.0.0:8000`，UFW 已按用户要求卸载（22:34），没有主机防火墙；实测公网可访问 8000 及 3306/8085/8088/9870/16010 等后端端口，云侧防护未拦截。** 只适合合成数据临时演示，请勿放入敏感数据；应立即在云安全组收紧或恢复主机防火墙/加认证反向代理与 TLS。
