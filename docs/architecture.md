# 系统架构与部署说明

## 1. 目标与环境约束

| 约束 | 落实方式 |
|---|---|
| 仅使用 `bigdata` 一台云服务器 | 4 vCPU / 31 GiB 内存 / 系统盘 10 GB / 数据盘 40 GB，`/data` 独立挂载并写入 `/etc/fstab` |
| HDFS 必须伪集群 | Hadoop 3.3.6：一个 NameNode、一个 DataNode、一个 SecondaryNameNode、一个 ResourceManager、一个 NodeManager；`fs.defaultFS=hdfs://bigdata:9000`，副本数 1 |
| 禁止 Docker | 全部组件原生安装于 `/data/opt`，systemd 管理；无容器运行时 |
| 工具原生部署 | Hadoop / Hive / HBase / MySQL / Python / Node 构建产物均宿主机原生运行 |
| 跟随 Hadoop 3 的版本 | Hadoop 3.3.6、Hive 3.1.3、HBase 2.5.10-hadoop3、MySQL 8.0.46、OpenJDK 8；Hive 使用 MR 执行引擎（原生 Hive 3.1.3 兼容组合） |
| 服务暴露 | **UFW 已于 2026-12-24 22:34 按用户要求停用、卸载并清理遗留链，当前没有主机防火墙。** 后端依赖地址仍为 `192.168.0.168`（MySQL/HDFS/YARN/REST 等）；Web 按 22:25 要求监听 `0.0.0.0:8000`。用户称云服务商有防护，但实测公网 `116.63.111.56` 可直达 3306/8085/8086/8088/9870/16010/16030/10000/10002/9083/2181/9000/16000/16020 等端口 |
| Web 访问边界 | **当前：Uvicorn 绑定 `0.0.0.0:8000`（所有网络接口），无主机防火墙；公网 `http://116.63.111.56:8000/`、Tailscale `100.64.0.1:8000`、内网 `192.168.0.168:8000`、回环 `127.0.0.1:8000` 均可达**；无登录/TLS；无 Nginx 公网入口、无外部 CDN/在线瓦片。早期“Web 不得直接暴露公网/UFW 限制内网”的约束已被用户最新要求覆盖；**当前云安全组实测未拦截后端端口，需立即在云侧或恢复主机防火墙收紧** |
| 可复跑 | `data-pipeline/` 提供 HDFS→Hive→MySQL/HBase 全链路脚本；systemd 单元、部署脚本、校验脚本均入库 |

## 2. 技术栈与版本

| 层 | 组件 | 版本 | 部署路径 / 说明 |
|---|---|---|---|
| 运行时 | OpenJDK | 8u514 (`openjdk-8-jdk-headless`) | `/usr/lib/jvm/java-8-openjdk-amd64` |
| 分布式存储 | Hadoop HDFS | 3.3.6 | `/data/opt/hadoop`；NameNode 元数据 `/data/hadoop/hdfs/name`，DataNode 数据 `/data/hadoop/hdfs/data` |
| 资源调度 | Hadoop YARN | 3.3.6 | RM `192.168.0.168:8032`，Web `:8088`；NM `:8042` |
| 数据仓库 | Apache Hive | 3.1.3 | `/data/opt/hive`；Metastore `:9083`，HiveServer2 `:10000`，Web UI `:10002`；执行引擎 MR |
| 宽表数据库 | Apache HBase | 2.5.10-hadoop3 | `/data/opt/hbase`；Master `:16010`，RegionServer `:16030`，REST `:8085`，内置 ZooKeeper `:2181` |
| 关系数据库 | MySQL | 8.0.46 | 系统包；`bind-address=192.168.0.168`；库 `cpw_app`、`hive_metastore` |
| 数据构造 | Python runtime（任务包内置） | 3.10.15 | `/data/src/cpw/runtime/python`；numpy 2.2.6 / pandas 2.2.3 / shapely 2.1.1 |
| 服务层 | FastAPI + Uvicorn | 见 `backend/requirements.txt` | `/data/cpw/web/venv`；只读 MySQL + HBase REST |
| 前端 | Vue 3 + Vite + ECharts 5 | 见 `frontend/package.json` | 构建为静态文件，由 FastAPI 同源托管；无外部 CDN/瓦片/字体 |
| 运维 | systemd + 审计网关（UFW 已按用户要求卸载） | 系统原生 | 开机自启；审计见 `docs/audit.md`；无主机防火墙，依赖云安全组 |

> 说明：Hive 3.1.3 以 Hadoop 3.3.6 的 classpath 运行；已用 Hadoop 的 Guava 27.0-jre 替换 Hive 自带的 Guava 19，并加入 MySQL Connector/J 8.0.33。Hive 元数据库使用拉丁字符集以规避 MySQL 8 的索引宽度限制。Metastore、HiveServer2、HBase 等部分原生组件本身监听通配地址，安全边界由 UFW 的“仅内网网段”规则承担，业务访问地址始终为 `192.168.0.168`。

## 3. 逻辑架构

```text
cpw 数据构造 (固定 seed=20260905)
        │ 01-数据/dim, ods, hbase (CSV, 3.67 GB)
        ▼
HDFS /cpw/ods/{vehicle,pile,power}/dt=YYYYMMDD   (Hadoop 3.3.6 伪集群, 副本 1)
        │ Hive 3.1.3 MR
        ▼
cpw_ods (外部表, 分区 dt)
        │ 清洗: 车侧坏 grid_id 剔除 + 重复行去重; 桩/网保留异常证据
        ▼
cpw_dwd / cpw_dim / cpw_dws / cpw_ads
        │ Hive 聚合导出 (TSV) + Python 评分/预测/质量
        ├──────────────► HBase  cpw:street_15min / street_daily / grid_latest
        │                         │ HBase REST :8085  (点查/区间扫描)
        ▼                         ▼
MySQL cpw_app (20 张服务表) ◄── FastAPI (只读, /api/v1, Pydantic 契约)
                                      │ 同源托管静态资源
                                      ▼
                         Vue 3 + ECharts 5 大屏 (1920×1080 固定舞台)
```

- **数据源真实性**：大屏所有数字均来自 FastAPI 对 MySQL/HBase 的实时查询；无硬编码数据、无静态 JSON 冒充。
- **服务层**：MySQL 承载 20 张查询表；HBase 承载街道分时和网格最新快照，`/api/v1/grids/{grid_id}` 直接点查 `cpw:grid_latest`，`/api/v1/streets/{code}/intraday` 优先扫描 `cpw:street_15min`，不可用时回落 MySQL 镜像表并在响应中声明 `source=mysql-fallback`。
- **前端**：Vite 打包后由 FastAPI 的静态文件挂载提供，接口同源 `/api/v1`，不依赖公网资源。

## 4. 服务与端口

| 服务 | systemd 单元 | 业务监听 | 访问范围 |
|---|---|---|---|
| HDFS NameNode | `cpw-hdfs-namenode` | `192.168.0.168:9000` / Web `:9870` | 内网 |
| HDFS DataNode | `cpw-hdfs-datanode` | `192.168.0.168:9866` / Web `:9864` | 内网 |
| SecondaryNameNode | `cpw-hdfs-secondarynamenode` | `192.168.0.168:9868` | 内网 |
| YARN RM / NM | `cpw-yarn-resourcemanager` / `cpw-yarn-nodemanager` | `192.168.0.168:8032,8088` / `:8042,45454`；NM ShuffleHandler `*:13562` | **实测公网可达（UFW 已移除；云侧未拦截）** |
| HBase ZooKeeper | `cpw-hbase-zookeeper` | `192.168.0.168:2181` | 内网 |
| HBase Master / RS | `cpw-hbase-master` / `cpw-hbase-regionserver` | `192.168.0.168:16000,16010` / `:16020,16030` | 内网 |
| HBase REST | `cpw-hbase-rest` | `*:8085`（信息页 `:8086`） | **实测公网可达（UFW 已移除；云侧未拦截）** |
| Hive Metastore | `cpw-hive-metastore` | `*:9083` | **实测公网可达（UFW 已移除；云侧未拦截）** |
| HiveServer2 | `cpw-hive-server2` | `*:10000,10002` | **实测公网可达（UFW 已移除；云侧未拦截）** |
| MySQL | `mysql`（系统单元） | `192.168.0.168:3306` | **实测公网可达（UFW 已移除；云侧未拦截）** |
| 大屏 Web / API | `cpw-web` | `0.0.0.0:8000`（所有接口） | 公网、Tailscale、内网、回环均可达；无主机防火墙（UFW 已卸载）；无认证/TLS |

**当前没有主机防火墙（UFW 已卸载，iptables INPUT policy ACCEPT，仅保留 Tailscale `ts-input`）**：公网 EIP `116.63.111.56` 不仅可达 8000，实测 3306/8085/8086/8088/9870/16010/16030/10000/10002/9083/2181/9000/16000/16020 等后端端口也 TCP OPEN；`8085/version/cluster` 返回 `2.5.10-hadoop3`。端口与进程可用 `ss -lntp` 核对；完整命令见 `docs/operations.md`。**应尽快由云安全组或恢复主机防火墙限制。**

## 5. 关键设计取舍

1. **单机伪集群、副本 1**：满足“HDFS 伪集群”和单台服务器约束；换取最大可用容量。代价是无高可用，NameNode/DataNode 为本机单点。
2. **Hive 使用 MR 而非 Tez**：当前 4 vCPU 单节点上，MR 的部署复杂度与稳定性更优；清洗/聚合以顺序批处理为主。未启用 Tez 运行时，下载的 Tez 发行包仅作候选组件，不在服务依赖中。
3. **MySQL 作为服务层主查询库**：20 张表按“大屏一屏查询”反范式组织，API 单表/两表查询为主；Hive/HBase 保留真实链路与明细证据。HBase 用 REST 网关供 Python 服务调用，避免引入 Thrift 客户端版本耦合。
   - HBase 使用 2.5.10 的 hadoop3 发行包（自带 Hadoop 3.2.4 客户端）；ImportTsv 在 YARN 上会因 HBase 自带 protobuf 与集群 Hadoop 3.3.6 MRAppMaster 冲突报 `ClassCastException ... GetFileInfoRequestProto cannot be cast to com.google.protobuf.Message`。因此 HBase 装载改用 **ImportTsv 本地模式**（`-Dmapreduce.framework.name=local`，不提交 YARN），由 HBase 自身客户端写 RegionServer；已实测 28,110 / 1,582 / 151,872 行全部成功、REST 可读。该差异与复跑命令记录在 `docs/data-lineage.md`。
4. **只读 API 账户**：`cpw_api@192.168.0.168` 仅 `SELECT ON cpw_app.*`；流水线使用 `cpw_pipe`；Hive 元数据使用独立 `hive` 账户。
5. **对外暴露（最新状态）**：未安装公网反向代理；**Web 按用户要求监听 `0.0.0.0:8000`，UFW 已卸载（无主机防火墙）；实测 Web 与后端多端口均公网可达**；云侧防护未拦截。请立即在云安全组或恢复主机防火墙收紧（见 `docs/operations.md`）。
6. **固定大屏而非响应式网页**：1920×1080 舞台 `transform: scale(min(w/1920,h/1080))`；不做重排，保证 1366×768 / 2560×1440 等比缩放。

## 6. 目录结构

```text
F:\bd
├─ cpw/                      任务包（数据构造代码、任务书、参考图；runtime 与大数据不入库）
├─ docs/                     架构、API 契约、数据模型、口径、业务回答、运维、审计、验收
├─ data-pipeline/            Hive SQL、Python 评分/预测/装载、HBase 准备、校验报告
├─ backend/                  FastAPI 源码、Pydantic 模型、测试、requirements
├─ frontend/                 Vue 3 + ECharts 源码、构建产物、交互测试
├─ deploy/                   systemd 单元、远程安装脚本、配置模板
├─ ops/                      SSH 审计网关、一次性操作脚本、审计日志（本地）
└─ README.md                 交付索引与快速开始
```

远程目录：

```text
/data/opt/{hadoop-3.3.6,hive,hbase}     原生组件
/data/hadoop/{hdfs,yarn}                HDFS / YARN 数据
/data/hbase, /data/logs, /data/run       HBase 数据、日志、PID
/data/src/cpw                            数据构造运行时与生成结果
/data/cpw/{web,state,logs}               大屏服务、流水线状态、应用日志
/cpw/{ods,dim,warehouse,export,hbase}    HDFS 数据与中间结果
```

## 7. 容量与限制

- 数据量：车侧 36,151,694 行（含重复/坏网格）；桩侧约 326.5 万行（7 天 × 55 列）；网侧 18,555,489 行；原始 CSV 3.67 GB。HDFS 副本 1，磁盘余量在部署后记录于 `docs/acceptance.md`。
- 单节点 4 核：大规模 Hive 作业串行执行；大屏 API 以预聚合表为前提，不在请求期扫明细。
- 数据仅 7 天：预测采用星期感知历史同时段加权均值，仅用于方法演示与误差评估，不能支撑全年规划。
- 高可用：未部署 NameNode HA、HBase 多 RegionServer、MySQL 主从；作为课程/演示环境。
- 安全：SSH 仅密钥登录；**UFW 已移除，当前无主机防火墙；Web 与多个后端端口（3306/8085/8088/9870/16010/16030/10000/2181/9000 等）经公网实测可达，云侧防护未拦截。** 无 TLS/登录，仅适用于合成数据的临时演示；必须立即在云安全组或恢复主机防火墙收紧。Tailscale/ACL 仅对 Tailscale 路径生效，不是公网路径的边界。
