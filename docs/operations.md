# 部署与运维手册

## 1. 访问入口

- **Tailscale 内直接访问（当前，无需隧道）**：`http://100.64.0.1:8000/`
- API 文档：`http://100.64.0.1:8000/docs`、`/openapi.json`
- 健康检查：`curl -s http://100.64.0.1:8000/api/v1/health`
- **Web 只监听服务器 Tailscale 地址 `100.64.0.1:8000`**（`tailscale0`），不监听 `192.168.0.168`、`127.0.0.1`、`0.0.0.0` 或 `[::]`。`100.64.0.1` 属于 Tailscale/CGNAT 网段，仅 tailnet 内设备可直接访问（你的笔记本 `100.64.1.4` 已在 tailnet）。内网直连、服务器回环、公网均不可达 8000。
- Tailscale 未启动/掉线时 `100.64.0.1` 不存在，`cpw-web` 会绑定失败并因 `Restart=on-failure` 每 5s 重试；unit 已配置 `After=tailscaled.service`、`Wants=tailscaled.service`。检查：`systemctl is-active tailscaled`、`tailscale status`。
- 非 tailnet 设备/临时访问才用 SSH 隧道：

```bash
ssh -N -L 8000:100.64.0.1:8000 bigdata
# 然后本机浏览器打开 http://127.0.0.1:8000/
```

- UFW 不变（默认 deny；仅 22/tcp 与 `192.168.0.0/24`）：Tailscale 的 `ts-input` 链在 UFW 之前对 `tailscale0` 放行（`iptables -S ts-input` 可见 `-i tailscale0 -j ACCEPT`），tailnet 访问 8000 不需要额外开 UFW；若你的环境改过 Tailscale 防火墙，再补 `ufw allow in on tailscale0 to 100.64.0.1 port 8000 proto tcp`（不要用无来源限制的 8000 放行）。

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
| `cpw-web` | Uvicorn 100.64.0.1:8000（Tailscale） | `journalctl -u cpw-web`、`/data/cpw/web/logs/` |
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
curl -s http://100.64.0.1:8000/api/v1/health | python3 -m json.tool | head -40
```

预期：HDFS `Live datanodes (1)`；HBase REST 返回 `2.5.10-hadoop3`；`cpw_app` 为 20；health 三源均 `up`。

## 4. 安全基线

```bash
ufw status verbose
# 默认 deny incoming; allow 22/tcp; allow from 192.168.0.0/24
ss -lntp | grep ':8000'        # 必须是 100.64.0.1:8000；不能是 192.168.0.168、127.0.0.1、0.0.0.0 或 [::]
curl -sS -m 4 http://192.168.0.168:8000/   # 预期 Connection refused（内网直连已关闭）
curl -sS -m 4 http://127.0.0.1:8000/       # 预期 Connection refused（回环也已关闭）
ip -4 -o addr show tailscale0               # 应为 100.64.0.1/32
iptables -S ts-input | grep tailscale0      # tailnet 入站放行
```

- 外部仅 SSH 22 开放；其余端口仅 `192.168.0.0/24` 可访问。
- Web 显式绑定 Tailscale 地址 `100.64.0.1:8000`，仅 tailnet 可达；内网/回环/公网均不能直连；无公网反向代理、无端口映射、无外部 CDN/瓦片。
- 数据库账户：`hive`（仅 `hive_metastore.*`）、`cpw_pipe`（仅 `cpw_app.*` 读写）、`cpw_api`（仅 `cpw_app.*` 只读）。所有账户使用独立随机口令；口令位于服务器 `/etc/cpw/secrets.env`（0600）与本地 `ops/secrets/secrets.env`（gitignore），不入库。
- 应用只读查询；HBase REST 为内部网关，UFW 拦截外部访问。未启用 TLS/登录认证，符合内部大屏演示定位；Web 的访问边界是 Tailscale tailnet/ACL，非 tailnet 访问只经 SSH 隧道。注意 Tailscale `ts-input` 对 `tailscale0` 整体放行（不仅 8000），其他监听 `*` 的服务在 tailnet 内也可能可达，必要时应通过 Tailscale ACL 或改绑回环收紧。
- Hive/HBase/MySQL 的后端依赖端口仍在 `192.168.0.168`（UFW 限制仅内网）；Web/API 已改为 `100.64.0.1:8000`（Tailscale），不改变后端数据访问地址。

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
| Web 无法从 tailnet 外访问 | 正常设计（绑定 `100.64.0.1`） | 确认 `tailscale status` 在线；非 tailnet 用隧道到 `100.64.0.1:8000`；勿放开 UFW 或改绑 `0.0.0.0` |
| tailnet 内打不开 8000 | `cpw-web` 可能未绑定/未启动 | `systemctl status cpw-web`；`ss -lntp \| grep ':8000'`；`iptables -S ts-input`；`journalctl -u cpw-web -n 50` |
| 页面部分面板报错 | 顶栏回落计数、`/api/v1/health`、`journalctl -u cpw-web` | 单接口失败会渲染错误/回落状态；按接口定位 |
| 开机后服务未起 | `systemctl --failed` | `systemctl start cpw-...`；检查 `/etc/cpw/services.env` 与 PID 文件 |

## 9. 重启与验证

```bash
# 只重启整套服务（不重启系统）
systemctl reboot   # 仅在维护窗口；本机无 HA，重启期间数据链路不可用
```

开机后自动启动顺序：MySQL（系统） → HDFS NameNode/DataNode → YARN → HBase ZK/Master/RS/REST → Hive Metastore/HS2 → Web。验证清单见 `docs/acceptance.md`。
