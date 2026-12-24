# CPW 模块化部署指南（2026-12-25 版）

> 目标：把“在一台新 Ubuntu 22.04 机器上部署”拆成可独立执行、可重复执行的模块；能自动完成的不用用户指定参数，只有机器参数、密钥、外部归档/长流程需要用户参与。**不是单一 `one-click` 脚本**：见文末“未整合部分”。

## 1. 版本清单（以当前运行服务器为准）

| 组件 | 版本/来源 | 部署脚本中的位置 |
|---|---|---|
| OS | Ubuntu 22.04（`apt`） | `03-base.sh` |
| Java | OpenJDK 8（当前实测 `1.8.0_514`，`apt` `openjdk-8-jdk-headless`） | `CPW_JAVA_HOME=/usr/lib/jvm/java-8-openjdk-amd64` |
| Hadoop | **3.3.6**（HDFS + YARN，伪分布式） | `CPW_HADOOP_VERSION` / `05-hadoop.sh` |
| Hive | **3.1.3**（MR 引擎，未启用 Tez） | `CPW_HIVE_VERSION` / `07-hive.sh` |
| HBase | **2.5.10-hadoop3**（必须用 hadoop3 二进制；不是 2.4.18） | `CPW_HBASE_VERSION` / `06-hbase.sh` |
| MySQL | **8.0.46**（`apt` mysql-server；绑定内网 IP） | `04-mysql.sh` |
| MySQL Connector/J | **8.0.33** | `CPW_MYSQL_CONNECTOR_VERSION` / `07-hive.sh` |
| Hive Guava | 使用 Hadoop 的 **guava-27.0-jre**（替换 Hive 自带 guava-19） | `07-hive.sh` |
| Python（数据生成器） | 3.10（`apt python3.10-venv`）/ 独立 venv；numpy 2.2.6、pandas 2.2.3、shapely 2.1.1（`cpw/requirements.txt`） | `10-generate-data.sh` |
| Python（Web 后端） | 3.10 venv + `backend/requirements.txt`（FastAPI 0.115.6、Uvicorn 0.34.0、Pydantic 2.12.5、PyMySQL 1.1.2、requests 2.32.5 等） | `09-web.sh` |
| Node/npm | 仅**构建前端**时需要；版本按 `frontend/package-lock.json`；服务器部署不需要 Node | `build-artifacts.sh`、`frontend/package.json` |
| Tez | **不使用/不下载**（当前运行栈为 MR 引擎） | 全流程 |
| Docker/Podman | **不使用** | — |

> 旧文件 `ops/steps/05-download-components.sh` 的 HBase 2.4.18 / Tez 下载已纠正：HBase 改为上表的 **2.5.10-hadoop3**、移除 Tez。旧步骤仅作历史参考；新部署请走本目录模块。
>
> 版本说明：Hadoop/Hive/HBase/Connector/J 由 URL 精确锁定；Java、MySQL、Python 来自 Ubuntu 22.04 `apt`，主版本固定（OpenJDK 8 / MySQL 8.0 / Python 3.10），具体安全补丁小版本会随 apt 源变化；当前服务器实测为 Java `1.8.0_514`、MySQL `8.0.46`、Python `3.10.12`。

## 2. 文件与模块

| 顺序 | 模块 | 做什么 / 前置 |
|---|---|---|
| 0 | `01-preflight.sh` | 只读预检：root、Ubuntu、磁盘 ≥10GB、基础命令、secrets 现状、归档缺失提醒 |
| 1 | `02-secrets.sh` | 创建/校验纯文本 `/etc/cpw/secrets.env`（首次生成模板后暂停，等用户编辑） |
| 2 | `03-base.sh` | apt 安装 Java 8、MySQL、Python 3.10 venv/pip、curl、jq 等 |
| 3 | `04-mysql.sh` | 写 `/etc/mysql/mysql.conf.d/zz-cpw.cnf`，启动 MySQL，建 `hive_metastore`/`cpw_app` 及 `hive`/`cpw_pipe`/`cpw_api` 用户（读 secrets） |
| 4 | `05-hadoop.sh` | 下载/解压 Hadoop 3.3.6 → 配置 core/hdfs/yarn/mapred（含 MapReduce ShuffleHandler）→ `bd-env.sh` → root 自免密 → 首次格式化 NameNode → 启动 HDFS/YARN 自检 |
| 5 | `06-hbase.sh` | 下载/解压 **HBase 2.5.10-hadoop3** → 写 HBase 配置（HDFS/ZK/REST 8085）→ 启动 ZK/Master/RegionServer 自检 |
| 6 | `07-hive.sh` | 下载 Hive/Connector/J → Guava 27 对齐 → 写 `hive-site.xml`（密码来自 secrets）→ MySQL metastore schema 初始化（仅首次）→ 启动 Metastore/HS2 自检 |
| 7 | `08-systemd.sh` | 停止手工进程 → 写 `/etc/cpw/services.env` → 直接从 **本仓库 `deploy/systemd/`** 安装 12 个单元 → 启用并启动 11 个基础单元（web 由下一步启用） |
| 8 | `09-web.sh` | **检查两个归档**（缺失给出明确提示）→ 解包 backend/frontend → 创建 `/data/cpw/web/venv` → 写 `/etc/cpw/cpw.env` → 安装并启动 `cpw-web.service` → `/api/v1/health` 自检 |
| 9 | `10-generate-data.sh` | **不需要 CSV**：把仓库 `cpw/` 生成器复制到 `/data/src/cpw` → 自建 venv 并 `pip install cpw/requirements.txt` → 运行 `cpw/run_all.sh`（已生成则跳过，`CPW_FORCE_GENERATE=1` 可重生成） |
| 构建 | `build-artifacts.sh` | 在仓库源码机（有 tar；前端需要 Node/npm）生成 `deploy/dist/{backend.tar.gz,frontend-dist.tar.gz,pipeline.tar.gz}`，打印 scp 命令 |

## 3. 推荐执行顺序（服务器 root）

```bash
# 1) 获取代码（任意目录，例如 /opt/cpw-platform）
sudo -i
cd /opt/cpw-platform

# 2) 机器参数：只改这一处（deploy.env 不入库）
cp deploy/deploy.env.example deploy/deploy.env
vi deploy/deploy.env       # 必改：CPW_HOSTNAME、CPW_HOST_IP；路径/镜像按需

# 3) 预检 + 纯文本密钥（首次会创建模板并提示填写格式）
bash deploy/01-preflight.sh
bash deploy/02-secrets.sh  # 首次生成模板并退出；按提示编辑 /etc/cpw/secrets.env 后重跑
bash deploy/02-secrets.sh

# 4) 基础软件 + 数据库 + Hadoop + HBase + Hive + systemd
bash deploy/03-base.sh
bash deploy/04-mysql.sh
bash deploy/05-hadoop.sh
bash deploy/06-hbase.sh
bash deploy/07-hive.sh
bash deploy/08-systemd.sh

# 5) 在构建机（有源码/Node/npm）生成归档，再上传到服务器
bash deploy/build-artifacts.sh
# 按脚本输出的 scp 命令把 backend.tar.gz / frontend-dist.tar.gz 上传到 /data/src/
# （pipeline.tar.gz 可选，供 data-pipeline/README 的长流程单独使用）

# 6) 服务器部署 Web
bash deploy/09-web.sh

# 7) 生成原始数据（无需 CSV，约 20~40 分钟）
bash deploy/10-generate-data.sh
```

**模块顺序理由**：`04` 必须早于 `07`（Hive metastore 使用 MySQL）；`05` 必须早于 `06/07`（两者复制 Hadoop 配置并依赖 HDFS/YARN）；`08` 必须在 `05/06/07` 之后（接管已配置服务）；`09` 需要 `04` 的 `cpw_api` 与 secrets；`10` 只依赖 `03`（Python 3.10），但上传/装载 HDFS 需要 `05` 已就绪。模块可重复运行；已下载/已解压/已生成/已初始化会跳过对应破坏性步骤。

## 4. `secrets.env` 是纯文本，不是二进制

- 文件路径：`/etc/cpw/secrets.env`（可用 `CPW_SECRETS_FILE` 覆盖）。
- 模板：`deploy/secrets.env.example`；`02-secrets.sh` 首次只复制模板并退出，不会自动生成/打印密码。
- 格式：每行 `KEY=VALUE`，恰好三个变量：

```text
MYSQL_HIVE_PASSWORD=your_hive_password
MYSQL_PIPE_PASSWORD=your_pipe_password
MYSQL_API_PASSWORD=your_api_password
```

- 要求：三个值各自独立随机、至少 8 位、仅字母/数字/`._~-`；不要加引号/空格/`$`/反引号/`export`；`chmod 600 /etc/cpw/secrets.env`；不要提交到 git。
- **本项目不需要把 secrets 转成二进制**。若你的密码管理器只导出二进制/加密文件，需先在密码管理器中查看并手工抄成以上纯文本格式；不存在把 `.bin` 直接当 secrets 使用的路径。
- `02-secrets.sh` 只校验格式/占位符，不打印值；`04-mysql.sh`、`07-hive.sh`、`09-web.sh` 读取同一文件。

## 5. 硬编码参数怎么定位修改

### 5.1 新部署模块（推荐）：集中在两处

| 参数 | 默认位置 | 说明 |
|---|---|---|
| 全部默认值（hostname/内网 IP/路径/版本/URL/归档路径/PyPI 镜像） | `deploy/lib/common.sh` 中 `: "${CPW_*:=...}"` 行 | 一般**不要直接改**；复制 `deploy/deploy.env.example` 为 `deploy/deploy.env` 后覆盖 |
| 机器/路径/版本/URL/归档路径 | `deploy/deploy.env.example` | 用户实际应编辑 `deploy/deploy.env`（已 `.gitignore`） |
| 密钥 | `/etc/cpw/secrets.env`（模板 `deploy/secrets.env.example`） | 纯文本 |

关键变量名：`CPW_HOSTNAME, CPW_HOST_IP, CPW_DATA_ROOT, CPW_OPT_DIR, CPW_SRC_DIR, CPW_DOWNLOAD_DIR, CPW_WEB_DIR, CPW_ETC_DIR, CPW_SECRETS_FILE, CPW_JAVA_HOME, CPW_HADOOP_VERSION, CPW_HIVE_VERSION, CPW_HBASE_VERSION, CPW_MYSQL_CONNECTOR_VERSION, CPW_*_URL, CPW_BACKEND_ARCHIVE, CPW_FRONTEND_ARCHIVE, CPW_PIPELINE_ARCHIVE, CPW_WEB_HOST, CPW_WEB_PORT, CPW_WEB_WORKERS`。

> 模块内不再散落 `192.168.0.168` / `bigdata` / `/data/...`；它们由 `common.sh` 统一注入（systemd 的 `services.env` / `cpw.env` 也由变量生成）。若需要换 IP/hostname，只改 `deploy/deploy.env`，然后重跑对应模块（建议顺序：05→06→07→08→09）。

### 5.2 旧脚本（仅作参考；新流程不需要运行）中仍存在的硬编码

用下面命令可精确定位到文件/行号：

```bash
# 主机/IP/端口/路径
grep -RnE '192\.168\.0\.168|bigdata|/data/(opt|src|cpw|hadoop|hbase|hive|logs|run)' ops/steps deploy/remote data-pipeline/remote | less
# HBase 旧版本/Tez 引用（已纠正下载/解压脚本，但历史文档/注释可能仍出现）
grep -RnE 'hbase-2\.4\.18|tez-0\.10\.2|TEZ_HOME' ops/steps deploy data-pipeline | less
# 预打包 tar / 运行时的硬编码
grep -RnE 'cpw-systemd\.tar\.gz|cpw/runtime|/data/src/backend\.tar\.gz|/data/src/frontend-dist\.tar\.gz|pipeline\.tar\.gz' deploy data-pipeline ops/steps | less
```

| 旧文件/位置 | 硬编码内容 | 新模块对应项 |
|---|---|---|
| `ops/steps/06-install-hadoop.sh` | `/etc/hosts` 的 `192.168.0.168 bigdata`、XML 中 `hdfs://bigdata:9000`、各绑定地址、`/data/opt/hadoop`、`/data/hadoop`、`/etc/profile.d/bd-env.sh` | `05-hadoop.sh` + `CPW_HOSTNAME/HOST_IP/DATA_ROOT/OPT_DIR` |
| `ops/steps/07-install-mysql.sh` | `bind-address = 192.168.0.168`、路径/用户 host | `04-mysql.sh` + `CPW_HOST_IP` |
| `ops/steps/12-install-hbase-hadoop3.sh` / `13-install-hbase.sh` | `/data/src/downloads`、`/data/opt/hbase`、`hdfs://bigdata:9000`、所有 HBase XML 主机/IP/端口 | `06-hbase.sh` + `CPW_*` |
| `ops/steps/14-install-hive.sh` | MySQL JDBC URL 的 `192.168.0.168`、thrift/HS2 绑定地址、`/data/opt/hive`、`/data/hive`、`/data/logs/hive` | `07-hive.sh` + `CPW_*` |
| `ops/steps/32-fix-yarn-aux.sh` | `/data/opt/hadoop/etc/hadoop/yarn-site.xml` | 已并入 `05-hadoop.sh` 的 `yarn-site.xml`（`mapreduce_shuffle` + ShuffleHandler） |
| `ops/steps/05-download-components.sh` / `04-probe-downloads.sh` | 下载 URL（HBase/Tez） | 已改为 HBase 2.5.10-hadoop3、无 Tez；新流程用 `CPW_*_URL` |
| `deploy/remote/install-systemd.sh` | `/data/src/cpw-systemd.tar.gz`、`/etc/cpw/services.env` 内的绝对路径、unit 列表（不含 web） | `08-systemd.sh` 直接安装仓库 `deploy/systemd/` 单元，env 路径由变量生成 |
| `deploy/remote/deploy-web.sh` | `/data/src/backend.tar.gz`、`/data/src/frontend-dist.tar.gz`、`CPW_HOST=0.0.0.0`、`192.168.0.168`、公网/Tailscale 自检地址 | `09-web.sh` + `CPW_BACKEND_ARCHIVE/FRONTEND_ARCHIVE`、`CPW_WEB_HOST/PORT`、`CPW_HOST_IP` |
| `ops/bd.py` | 本地 SSH 别名 `bigdata`（`--host` 默认） | 仅审计/远程执行网关使用；换机时 `--host` 或 SSH config 别名；不是安装脚本依赖 |
| `data-pipeline/remote/*.sh` / `data-pipeline/scripts/*.py` | `/data/src/cpw/runtime/python/bin/python3.10`、`/data/cpw/...`、MySQL host `192.168.0.168`、`/etc/cpw/secrets.env` | 长流程单独模块（见下）；迁移时用 `grep` 命令定位，或使用 `CPW_SRC_DIR` 同名环境 |

> 行号会随文件修改变化，因此用上面的 `grep -RnE` 精确到当前行；新模块变量集中在 `deploy/lib/common.sh` 与 `deploy/deploy.env`。

## 6. 资源/归档缺失时脚本会怎么提示

| 资源 | 期望路径（默认） | 缺失时由谁提示/怎么办 |
|---|---|---|
| Hadoop 3.3.6 tar | `/data/src/downloads/hadoop-3.3.6.tar.gz` | `05-hadoop.sh` 自动下载；失败时报错并给出 URL/手工放置路径 |
| Hive 3.1.3 tar | `/data/src/downloads/apache-hive-3.1.3-bin.tar.gz` | `07-hive.sh` 自动下载；失败提示同上 |
| HBase 2.5.10-hadoop3 tar | `/data/src/downloads/hbase-2.5.10-hadoop3-bin.tar.gz` | `06-hbase.sh` 自动下载；失败提示同上 |
| MySQL Connector/J 8.0.33 | `/data/src/downloads/mysql-connector-j-8.0.33.jar` | `07-hive.sh` 自动下载；失败提示同上 |
| Web 后端包 | `/data/src/backend.tar.gz` | `09-web.sh` **不会静默跳过**：打印明确错误 + `build-artifacts.sh` 生成方法 + `scp` 命令 + `CPW_BACKEND_ARCHIVE` 覆盖方法 |
| 前端构建包 | `/data/src/frontend-dist.tar.gz` | 同上；前端需要 Node/npm 构建，仓库不混入 `dist`（`.gitignore`），可先上传已有构建产物 |
| data-pipeline 包 | `/data/cpw/pkg/pipeline.tar.gz` | 由 `build-artifacts.sh` 生成；**本版本不自动运行长流程**；`data-pipeline/README` 单独说明（缺包时按同样方式上传） |
| 原始 CSV | **不需要** | `10-generate-data.sh` 从仓库 `cpw/00-数据构造` 生成；不下载/不提供 CSV |
| 生成器运行时 | `/data/src/cpw/runtime/python/bin/python3.10` | `10-generate-data.sh` 自动用 `python3.10 -m venv` 重建并安装 `cpw/requirements.txt`（需要网络/镜像或可用缓存） |

## 7. 未整合部分（为什么不是一键）

- **data-pipeline 长流程**：Hive MR DDL/DWD/核心聚合/对账/导出 + HBase ImportTsv（local mode）+ MySQL 装载 + 校验是长时间批处理；本版本只提供 `10-generate-data.sh`（生成 CSV）和 `build-artifacts.sh`（打 `pipeline.tar.gz`），仍按 `data-pipeline/README` 的复跑步骤单独执行。没有把其全部阶段合入 `deploy/` 一门脚本；也未在干净机器端到端验证该长流程。
- **前端构建依赖 Node/npm**：`build-artifacts.sh` 在构建机执行；服务器部署只消费构建好的 `frontend-dist.tar.gz`。没有 Node 的机器不会自动装 Node。
- **机器/网络参数**：hostname/IP、镜像可用性、SSH 免密、云安全组/防火墙策略需用户按自身环境决定；脚本给出 `deploy.env` 与预检提示，不替用户改云网络。
- **验证边界**：新模块已做 shell 语法检查与公共库逻辑核对，并在当前服务器按既有生产配置对照（版本/路径/配置项）；**尚未在一台全新虚拟机上完整跑过全流程**。首次在新机器使用请按模块保留日志，先 `01-preflight` 再逐模块执行。
- **安全默认**：`09-web.sh` 默认 `CPW_WEB_HOST=0.0.0.0`（沿用当前演示环境）；生产请改 `deploy.env` 的 `CPW_WEB_HOST` 并自行配置云安全组/防火墙/认证/TLS。旧 `56-web-all-interfaces.sh`、UFW 清理脚本不属于新部署模块。

## 8. 验证与排障

- 所有脚本 `bash -n` 通过；`deploy/lib/common.sh` 的 `fetch`/`load_secrets`/`require_archive_with_hint` 在缺失时返回明确的信息。
- 日志：`journalctl -u cpw-*`、`/data/logs/{hadoop,hbase,hive}/`、`/data/cpw/web/logs/`。
- 检查：`systemctl --failed`；`ss -lntp | grep -E ':(8000|3306|8085|8088|9000|9083|10000|16010|16020|2181)\b'`；`curl -fsS http://127.0.0.1:8000/api/v1/health`。
- 重复执行模块：已存在的下载/解压/目录/NameNode 格式/secrets/venv 会复用，不会重复格式化或覆盖已有 secrets；`CPW_FORCE_GENERATE=1` 才会强制重新生成数据。
