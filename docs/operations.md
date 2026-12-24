# 部署与运维手册

## 1. 访问入口

- **当前（2026-12-24 22:26 起 Web 监听 `0.0.0.0:8000`；22:34 起 UFW 已按用户要求停用、卸载并清理遗留链，当前无主机防火墙）：所有网络接口暴露。** 无需 SSH 隧道：
  - 公网：`http://116.63.111.56:8000/`
  - Tailscale：`http://100.64.0.1:8000/`
  - 内网：`http://192.168.0.168:8000/`
  - 服务器本机：`http://127.0.0.1:8000/`
- API 文档：`http://116.63.111.56:8000/docs`、`/openapi.json`；健康检查：`curl -s http://127.0.0.1:8000/api/v1/health`（服务器本机）。
- **严重安全警告（实测，22:34–22:36）**：UFW 已完全卸载（`command -v ufw` 不存在、`/etc/ufw` 不存在、`iptables` 中 UFW 链/跳转 0 条、`INPUT` 策略 `ACCEPT`，仅保留 Tailscale `ts-input`）。**从本机经公网 `116.63.111.56` 实测，除 8000 外，3306、8085、8086、8088、9870、16010、16030、10000、10002、9083、2181、9000、16020、16000 等后端端口均为 OPEN；`http://116.63.111.56:8085/version/cluster` 返回 `2.5.10-hadoop3`。云服务商当前防护并未拦截这些端口。** 用户所说“云侧已有防护”与实测不符，请立即在云控制台安全组只放行 22 与所需端口（如 8000），或恢复主机防火墙；否则 MySQL/HBase/Hive/YARN/HDFS 等均处于公网可访问状态。系统无登录/TLS。
- 回滚/收紧：**UFW 已卸载，不能再执行 `ufw ...`**。先在云安全组屏蔽 8000 与 3000–65535 中不需要的后端端口（至少 3306/8085/8086/8088/9870/10000/10002/16010/16030/2181/9000/16000/16020/9083），或恢复主机防火墙；再把 `CPW_HOST` 改回 `100.64.0.1`（并恢复 `After/Wants=tailscaled.service`）或 `127.0.0.1` 并 `systemctl restart cpw-web`。如需恢复主机防火墙，可重装 ufw 或用 iptables/nftables；当前没有主机规则保护。

- 远程管理：`ssh bigdata`（root 仅密钥；`bigdata` 已解析为 `192.168.0.168`）。
- **所有远程操作请走审计网关**：在工作区根目录执行 `python ops/bd.py execf <脚本>`；不要直接手工 `ssh bigdata "..."`，否则该次交互不会进入本地审计。详见 `docs/audit.md`。

## 2. 服务管理（systemd）

所有组件已原生 systemd 化，开机自启；不要再用 `start-dfs.sh`、`start-hbase.sh`、`nohup hive ...` 手工拉起（会与 systemd 冲突）。

```bash
# 总览
systemctl list-units 'cpw-*' --all --no-pager
systemctl --failed --no-pager
ss -lntp

# 单服务
systemctl status  cpw-hdfs-namenode --no-pager
systemctl restart cpw-web
journalctl -u cpw-web -n 100 --no-pager

# 整套（按依赖顺序）
systemctl start cpw-hdfs-namenode cpw-hdfs-datanode cpw-hdfs-secondarynamenode \
  cpw-yarn-resourcemanager cpw-yarn-nodemanager \
  cpw-hbase-zookeeper cpw-hbase-master cpw-hbase-regionserver cpw-hbase-rest \
  cpw-hive-metastore cpw-hive-server2 cpw-web
systemctl stop cpw-web cpw-hive-server2 cpw-hive-metastore cpw-hbase-rest \
  cpw-hbase-regionserver cpw-hbase-master cpw-hbase-zookeeper \
  cpw-yarn-nodemanager cpw-yarn-resourcemanager \
  cpw-hdfs-secondarynamenode cpw-hdfs-datanode cpw-hdfs-namenode
```

| 单元 | 进程 / 端口 | 日志位置 |
|---|---|---|
| `cpw-hdfs-namenode` | NameNode 9000, Web 9870 | `/data/logs/hadoop/hadoop-root-namenode-*.log` |
| `cpw-hdfs-datanode` | DataNode 9866, Web 9864 | `/data/logs/hadoop/hadoop-root-datanode-*.log` |
| `cpw-hdfs-secondarynamenode` | SecondaryNameNode 9868 | `/data/logs/hadoop/hadoop-root-secondarynamenode-*.log` |
| `cpw-yarn-resourcemanager` | RM 8032, Web 8088 | `/data/logs/hadoop/hadoop-root-resourcemanager-*.log` |
| `cpw-yarn-nodemanager` | NM 8042/45454 | `/data/logs/hadoop/hadoop-root-nodemanager-*.log` |
| `cpw-hbase-zookeeper` | ZooKeeper 2181 | `/data/logs/hbase/hbase-root-zookeeper-bigdata.log` |
| `cpw-hbase-master` | HBase Master 16000/16010 | `/data/logs/hbase/hbase-root-master-bigdata.log` |
| `cpw-hbase-regionserver` | RegionServer 16020/16030 | `/data/logs/hbase/hbase-root-regionserver-bigdata.log` |
| `cpw-hbase-rest` | REST 8085（信息 UI 8086） | `journalctl -u cpw-hbase-rest` 或 `/data/logs/hbase/` |
| `cpw-hive-metastore` | Metastore 9083 | `/data/logs/hive/metastore.out`、`/data/logs/hive/hive.log` |
| `cpw-hive-server2` | HiveServer2 10000/10002 | `/data/logs/hive/hiveserver2.out`、`/data/logs/hive/hive.log` |
| `cpw-web` | Uvicorn 0.0.0.0:8000（所有接口） | `journalctl -u cpw-web`、`/data/cpw/web/logs/` |
| `mysql` | MySQL 192.168.0.168:3306 | `/var/log/mysql/error.log` |

> HBase REST 必须带 `-i 8086` 启动（`hbase rest start -p 8085 -i 8086`）；信息端口与 REST 端口不能相同，否则 HBase 2.5.10 原生启动会二次绑定失败。该参数已固化在 `cpw-hbase-rest.service`。
>
> Hive 元数据库在 MySQL 中固定为 `hive_metastore`（latin1）。不要用 root 直接 DROP；重初始化需先停 Hive 两个单元并清理元数据表，再 `schematool -dbType mysql -initSchema`。

## 3. 日常健康检查

```bash
# 系统与端口
systemctl --failed --no-pager
ss -lntp | grep -E ':(2181|3306|8000|8085|8088|9000|9083|10000|16010|16020)\b'

# HDFS
sudo -u root hdfs dfsadmin -report | grep -E 'Live datanodes|DFS Remaining|DFS Used%'
hdfs dfs -du -h /cpw

# YARN
yarn node -list 2>/dev/null | tail -5
curl -s http://192.168.0.168:8088/ws/v1/cluster/info | head -c 300

# HBase（REST 健康路径为 /version/cluster）
curl -s http://192.168.0.168:8085/version/cluster; echo
echo "list" | hbase shell -n | tail -10

# Hive
beeline -u 'jdbc:hive2://192.168.0.168:10000/default' -n root --silent=true -e 'show databases;'

# MySQL（业务只读账户；密码从受保护文件读取，不写入命令行历史）
source /etc/cpw/secrets.env
MYSQL_PWD="$MYSQL_API_PASSWORD" mysql -h192.168.0.168 -ucpw_api -N -e \
  "SELECT COUNT(*) AS tables_ FROM information_schema.tables WHERE table_schema='cpw_app';"

# 大屏
curl -s http://127.0.0.1:8000/api/v1/health | python3 -m json.tool | head -40
```

预期：HDFS `Live datanodes (1)`；HBase REST 返回 `2.5.10-hadoop3`；`cpw_app` 为 20；health 三源均 `up`。

## 4. 安全基线

```bash
command -v ufw || echo 'ufw: not installed'      # 已卸载
ls -ld /etc/ufw 2>&1 || true                     # 不存在
iptables -S INPUT | head -5                      # -P INPUT ACCEPT；仅 -j ts-input
iptables -S | grep -c ufw                         # 0（无 UFW 链/跳转）
ss -lntp | grep ':8000'                          # 0.0.0.0:8000（所有接口）
curl -sS -m 5 -o /dev/null -w 'public %{http_code}\n' http://116.63.111.56:8000/
```

- **当前没有主机防火墙**：UFW 已于 2026-12-24 22:34 按用户要求停用、`apt-get purge` 并清理残留 iptables 链；`INPUT` 策略 `ACCEPT`，仅 Tailscale `ts-input`（`tailscale0` 放行、非 tailscale 的 `100.64.0.0/10` 丢弃）保留。访问控制完全依赖云服务商安全组——**但实测其未拦截 3306/8085/8088/9870/16010/16030/10000/10002 等后端端口**。
- **Web 当前显式绑定 `0.0.0.0:8000`：公网、Tailscale、内网、回环全部可达。** 无登录、无 TLS；无反向代理/外部 CDN/在线瓦片。演示后应在云安全组收紧并考虑恢复主机防火墙。
- 数据库账户：`hive`（仅 `hive_metastore.*`）、`cpw_pipe`（仅 `cpw_app.*` 读写）、`cpw_api`（仅 `cpw_app.*` 只读）。所有账户使用独立随机口令；口令位于服务器 `/etc/cpw/secrets.env`（0600）与本地 `ops/secrets/secrets.env`（gitignore），不入库。
- 应用只读查询；**但 HBase REST（8085/8086）、Hive（10000/10002/9083）、YARN（8088）、HDFS UI（9870）、HBase UI（16010/16030）、ZooKeeper（2181）、HDFS RPC（9000）、MySQL（3306）等当前均经公网可达**（实测，UFW 移除后）。这是高风险状态：HBase REST 等接口不一定有认证，HDFS/YARN UI 亦可被访问。应立即由云安全组或恢复主机防火墙限制。
- Hive/HBase/MySQL 的后端依赖端口仍在 `192.168.0.168`；Web/API 为 `0.0.0.0:8000`，不改变后端数据访问地址，但 UFW 移除后 NAT 公网 IP 可直达这些后端端口。

## 5. 日志与审计

- 应用/组件日志：`/data/logs/{hadoop,hbase,hive}`、`/data/cpw/web/logs`、`journalctl -u <unit>`。
- 远程操作审计：`ops/audit/audit.jsonl`（结构化）、`ops/audit/raw/`（原文）、`ops/audit/remote/bd-ops/`（服务器端镜像）、`ops/audit/sync.log`（交付期镜像运行记录；计划任务已清理）。设计见 `docs/audit.md`。
- 审计网关：`python ops/bd.py execf ops/steps/27-status.sh`。查看摘要：`python ops/show_audit.py --limit 20`。
- 日志轮转：`/etc/logrotate.d/bd-ops`（60 天）；Hadoop/Hive/HBase 原生日志由组件滚动；应用日志由 Uvicorn/journald 管理。

## 6. 数据流水线重建

> 重建会覆盖 `cpw_app` 20 张表、Hive 库表、HBase 3 张表及 `state/*.json`。先确认没有正在运行的 Hive/YARN 作业和播放流量。

```bash
# 1) 原始数据已生成于 /data/src/cpw/01-数据（若需重生成：cd /data/src/cpw && ./run_all.sh）
# 2) 上传原始 ODS 到 HDFS（`ops/steps/25-upload-hdfs.sh`，幂等；约 1 分钟）
python ops/bd.py execf ops/steps/25-upload-hdfs.sh

# 3) 依次执行数据流水线（具体脚本与顺序见 data-pipeline/README.md）
python ops/bd.py execf <data-pipeline/remote/...>
#    或直接按 data-pipeline/README.md 的 run_pipeline.sh 执行

# 4) 校验
python ops/bd.py execf <data-pipeline/remote/verify_all.sh>
```

流水线阶段：维度预处理 → HDFS → Hive `cpw_ods/cpw_dim/cpw_dwd/cpw_dws/cpw_ads` → 导出/评分/预测/质量 → MySQL `cpw_app` → HBase 3 表 → 状态文件 → 校验报告。逐表来源、SQL 文件与复跑命令见 `docs/data-lineage.md`；指标口径见 `docs/metrics.md`。

### 仅重载 HBase 或 MySQL

- 只重建 HBase：运行 `data-pipeline` 的 HBase 准备/装载脚本（见 `data-pipeline/README.md`）；表 `cpw:*` 可删后重建，不影响 MySQL。
- 只重建 MySQL 服务表：运行 MySQL 建表/装载脚本；`cpw_app` 20 张表会重建；Hive/HBase 无需变动。
- 仅重启大屏：`systemctl restart cpw-web`，不触碰数据链路。

### HBase 重载注意事项（实测）

本环境 HBase 2.5.10-hadoop3 自带 Hadoop 3.2.4 客户端；若用默认 YARN 模式运行 `ImportTsv`，MRAppMaster 会因 protobuf 版本冲突失败（`GetFileInfoRequestProto cannot be cast to com.google.protobuf.Message`）。必须使用本地模式：

```bash
# 1) 生成 TSV（可重复；输出 /data/cpw/stage/hbase 三文件）
/data/src/cpw/runtime/python/bin/python3.10 /data/cpw/scripts/build_street_hbase.py
# 2) 上传到 HDFS（/cpw/hbase/input/）
# 3) 每张表依次执行（已封装在 ops/steps/36-hbase-import-local.sh、37-hbase-import-rest.sh）
hbase org.apache.hadoop.hbase.mapreduce.ImportTsv \
  -Dmapreduce.framework.name=local -Dimporttsv.separator=$'\t' \
  -Dimporttsv.columns='HBASE_ROW_KEY,v:veh,v:chg,v:load,v:station_load,v:pv,v:pile_cnt,v:occupied,v:street,v:xzq_name' \
  cpw:street_15min /cpw/hbase/input/street_15min.tsv
```

三表实测行数：`grid_latest=28,110`、`street_daily=1,582`、`street_15min=151,872`；`Bad Lines=0`。REST 健康路径 `/version/cluster`；点查需 `Accept: application/json`；前缀 glob 与 scanner 均可用。

## 7. 备份与恢复

```bash
# MySQL 服务层
mkdir -p /data/cpw/backup
mysqldump --protocol=socket -uroot --single-transaction --routines --triggers \
  cpw_app | gzip > /data/cpw/backup/cpw_app_$(date +%Y%m%d_%H%M%S).sql.gz

# Hive 元数据（结构；数据在 HDFS）
mysqldump --protocol=socket -uroot --single-transaction hive_metastore | gzip \
  > /data/cpw/backup/hive_metastore_$(date +%Y%m%d_%H%M%S).sql.gz

# HBase 导出（作业级）
hbase org.apache.hadoop.hbase.mapreduce.Export cpw:grid_latest /cpw/backup/grid_latest

# 状态文件
tar -czf /data/cpw/backup/state_$(date +%Y%m%d_%H%M%S).tar.gz -C /data/cpw state
```

恢复：MySQL 导入 dump；Hive 重新建库/建表并 `MSCK REPAIR TABLE`；HBase `Import` 或流水线重载；大屏服务重启即可。**备份文件不放仓库**；生产环境应额外做异地备份。

## 8. 常见故障

| 现象 | 排查 | 处理 |
|---|---|---|
| `/api/v1/health` 某源 down | `systemctl status <unit>`、`journalctl -u <unit> -n 100` | 重启对应单元；HBase 先查 Rest 8085、ZK 2181 |
| HBase REST 启动失败 `Address already in use` | 是否手工 `hbase rest start` 未带 `-i` 或重复启动 | 只用 `cpw-hbase-rest.service`；确认 8086 未被占用 |
| Hive 查询卡住 | `yarn application -list`、RM UI `http://192.168.0.168:8088` | 等队列释放；必要时 `yarn application -kill <app>`；单作业串行 |
| DataNode 磁盘满 | `df -h /data`、`hdfs dfsadmin -report` | 清理旧日志/临时目录；保持 `/data` 使用率 <85% |
| 公网/内网/tailnet 打不开 8000 | 检查监听与云安全组 | `systemctl status cpw-web`；`ss -lntp \| grep ':8000'`（应 0.0.0.0:8000）；`iptables -S INPUT`（当前 ACCEPT，无 UFW）；云安全组是否放行 8000；`journalctl -u cpw-web -n 50` |
| 想停止公网暴露但保留大屏 | 云安全组/绑定 | 当前 UFW 已卸载；在云安全组限制来源/端口，或恢复主机防火墙；把 `CPW_HOST` 改回 `100.64.0.1`/`127.0.0.1` 并重启 |
| 后端端口（8085/3306/8088 等）公网可达 | **高风险，实测存在** | 在云安全组屏蔽或恢复主机防火墙；不要假设云侧已拦截 |
| 页面部分面板报错 | 顶栏回落计数、`/api/v1/health`、`journalctl -u cpw-web` | 单接口失败会渲染错误/回落状态；按接口定位 |
| 开机后服务未起 | `systemctl --failed` | `systemctl start cpw-...`；检查 `/etc/cpw/services.env` 与 PID 文件 |

## 9. 重启与验证

```bash
# 只重启整套服务（不重启系统）
systemctl reboot   # 仅在维护窗口；本机无 HA，重启期间数据链路不可用
```

开机后自动启动顺序：MySQL（系统） → HDFS NameNode/DataNode → YARN → HBase ZK/Master/RS/REST → Hive Metastore/HS2 → Web。验证清单见 `docs/acceptance.md`。

## 10. 全新机器克隆后的部署现状（2026-12-25 核对：未达到一键式）

**结论：目前 git 仓库不是“克隆后运行一个脚本即可完整部署”的状态。** 仓库包含生产环境实际用过的安装步骤、配置文件与 systemd 单元，但它们是一次次手工按场景执行的脚本集合，且依赖若干未入库的输入。不能把当前服务器可运行当作全新机器可一键重现。

已知阻断项：

1. **没有总入口/顺序编排**：`ops/steps/` 混有探测、失败诊断、临时修复（如 10/15/20–24/30–38/41–44/56/58/71 等），没有 `install-all.sh`/`bootstrap.sh` 按依赖串起安装、初始化、数据装载、启动与验收。需手工按经验顺序执行，且未在干净虚机验证。
2. **密钥文件不会生成**：`/etc/cpw/secrets.env`（`MYSQL_HIVE_PASSWORD`, `MYSQL_PIPE_PASSWORD`, `MYSQL_API_PASSWORD`）被 `07-install-mysql.sh`、`14-install-hive.sh`、`deploy-web.sh` 等直接 `source`，但仓库没有任何脚本创建该文件；本地 `ops/secrets/secrets.env` 也被 `.gitignore` 排除。新机器第一步即失败。
3. **原始数据与运行时不入库**：3.4 GB 原始 CSV 不入库；`cpw/00-数据构造` 生成脚本在库中，但 `cpw/run_all.sh` 依赖未入库的 `cpw/runtime/python/bin/python3.10`（含 numpy/pandas/shapely）。`data-pipeline` 的多个 remote 脚本硬编码 `/data/src/cpw/runtime/python/bin/python3.10`；没有任何 tracked 脚本安装该运行时或其 Python 依赖。
4. **软件下载脚本版本已过期且相互覆盖**：`05-download-components.sh` 下载 HBase 2.4.18 和未使用的 Tez；实际使用的是 `12-install-hbase-hadoop3.sh` 另行下载的 HBase 2.5.10-hadoop3；`08-extract-hive-tez-hbase.sh` 仍解压 2.4.18。没有统一版本清单/校验和/重试入口；Huawei 镜像可用性也未在干净网络复验。
5. **预打包产物需手工生成/上传**：`install-systemd.sh` 需要先上传 `/data/src/cpw-systemd.tar.gz`；`deploy-web.sh` 需要先上传 `/data/src/backend.tar.gz`、`/data/src/frontend-dist.tar.gz`；`deploy_pkg.sh` 需要先手工打 `data-pipeline/pkg/pipeline.tar.gz`（README 给的是手工 tar 命令）。这些 tar 均被 `.gitignore` 忽略，没有一个发布脚本从仓库一键构建并上传全部产物。
6. **硬编码环境**：本机名/地址假定 `bigdata`、`192.168.0.168`、`/data`、`/data/opt`、`/data/cpw`、Ubuntu 22.04 + apt；`ops/bd.py` 假定 SSH 别名 `bigdata` 与免密；`deploy-web.sh` 还硬编码公网/Tailscale 检查地址。换机器需先改这些或建立同名环境，没有参数化/预检脚本。
7. **配置初始化依赖执行顺序且含手工修补**：Hadoop/Hive/HBase 的配置、HDFS 目录/格式化、MySQL 用户与 metastore schema、HBase 的 `-Dmapreduce.framework.name=local` ImportTsv、05c/05d/05e 的 Hive 3.1.3 COUNT 缺陷修正、服务层计数修正（`47/49/fix_street_energy`）等散落在步骤脚本与文档记录中；没有可重复的幂等“新机→验证通过”路径。
8. **systemd 单元入库不等于自动安装全部服务**：`deploy/systemd/` 的单元存在，但 `install-systemd.sh` 只安装/启用 11 个 Hadoop/YARN/HBase/Hive 单元（且依赖 `/data/src/cpw-systemd.tar.gz` 和 `bd-env.sh`）；`cpw-web.service` 由 `deploy-web.sh` 另行安装，MySQL 由 apt 系统单元管理，Hive metastore schema 初始化不在该脚本中。

若要达到真正的一键式，需要新增并实际在**干净虚机**验证一个 `deploy/bootstrap.sh`（加参数化 host/IP/密码）负责：预检→生成 secrets→统一下载/校验/安装 Java/MySQL/Hadoop/Hive/HBase→生成配置与目录/格式化→初始化 metastore/服务用户→安装并启用全部 systemd→准备/生成数据→按序跑 pipeline 并装载→构建上传 Web→健康/验收。当前仓库尚未提供这条路径，也未在干净机器验证。
