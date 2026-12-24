# 正式环境操作审计方案

> 目标：对 `bigdata` 的所有操作，命令输入与输出自动转存到本地工作区；只设置一次，之后无需人为维护。

## 1. 机制总览

```text
本地工作区 F:\bd
  │  python ops/bd.py execf <script> / exec / put / get
  ▼
SSH (BatchMode, 仅密钥)
  │  stdin: 脚本或命令文本
  ▼
bigdata:/usr/local/sbin/bd-audit-run      ← 一次性安装的服务端网关
  ├─ 写 /var/log/bd-ops/<id>.cmd          命令原文（含脚本全文）
  ├─ 写 /var/log/bd-ops/<id>.log          命令 + 输出 + exit_code + 起止时间
  └─ 执行 bash <cmd>，stdout/stderr 汇入 tee 并返回
  ▼
ops/bd.py 本地网关
  ├─ 实时回显
  ├─ ops/audit/audit.jsonl                结构化索引：id / 起止时间 / 操作 / 命令 / argv / exit_code / stdout / stderr
  ├─ ops/audit/raw/YYYYMMDD/HHMMSS-<id>-<op>.log   单次操作原文记录
  └─ put/get：记录本地/远程路径、字节数、文件数、sha256（不记录文件内容）
  ▼
Windows 计划任务 CPW-BD-Audit-Mirror       交付期每 5 分钟（交付后已清理）
  └─ ops/sync_audit.ps1 → scp 服务器 /var/log/bd-ops → ops/audit/remote/bd-ops/
      运行结果追加 ops/audit/sync.log
```

- **一次性设置**：已执行 `ops/steps/00-bootstrap-audit.sh` 安装服务端网关、`/etc/logrotate.d/bd-ops` 与 `/etc/cpw` 权限；之后只要经 `ops/bd.py` 访问服务器，转存全自动。交付期间曾注册 Windows 计划任务做持续镜像；**该计划任务已于 2026-12-24 17:09 按用户要求清理**，仓库保留 `ops/sync_audit.ps1` 以便按需重建。
- **本地为主、服务端为副本**：`audit.jsonl` 与 `raw/` 由本地网关在每次调用结束时立即落盘，不依赖网络回传；服务端 `/var/log/bd-ops` 保留独立原件；交付期计划任务负责持续镜像到本地，断网期间也不丢本地记录。任务清理后，可用 `python ops/bd.py sync-audit` 手工补齐服务端副本。
- **适用操作**：`exec`（内联命令）、`execf`（脚本文件）、`put`/`get`（传输元数据与哈希）、`sync-audit`。`exec`/`execf` 全部经服务端 `bd-audit-run`；`put/get` 为 scp 传输，服务端网关无法记录文件字节，本地记录路径/大小/sha256。
- **不记录**：通过其他通道（非 `ops/bd.py`）直接建立的 SSH/控制台操作、SCP 文件内容、二进制传输内容。交付期间所有正式环境操作均走网关；初始化前仅做过一次只读环境探测（未改动机器），其命令与结果见本节附录/对话记录。

## 2. 目录

| 路径 | 内容 | 是否入库 |
|---|---|---|
| `ops/audit/audit.jsonl` | 每次调用一行 JSON，结构化、可 grep/jq/脚本解析 | 否（保留在工作区） |
| `ops/audit/raw/YYYYMMDD/*.log` | 人类可读的单次操作全文（含脚本原文与输出） | 否 |
| `ops/audit/remote/bd-ops/*.cmd` | 服务端保存的命令脚本 | 否（本地镜像） |
| `ops/audit/remote/bd-ops/*.log` | 服务端保存的完整输出 | 否 |
| `ops/audit/sync.log` | 定时镜像运行时间、scp 返回码、文件数 | 否 |
| `ops/steps/*.sh|*.py` | 本项目的远程配置/构建脚本（审计记录的输入来源，可复跑） | 是 |
| `ops/bd.py`、`ops/sync_audit.ps1` | 审计网关与镜像脚本 | 是 |
| `ops/secrets/` | 服务口令（本地，仅用于上传/本地脚本；已 `.gitignore`） | 否 |

`audit.jsonl` 字段：

```json
{"id":"a1b2c3d4e5f6","ts_start":"2026-12-24T15:01:18+08:00","ts_end":"...","host":"bigdata","actor":"dsh-agent/root",
 "op":"exec","command":"#!/usr/bin/env bash\n...","argv":["ssh","bigdata","..."],"exit_code":0,"stdout":"...","stderr":"...","extra":{"label":"execf:06-install-hadoop.sh"}}
```

## 3. 计划任务（交付期启用，已清理）

交付期间注册过当前用户计划任务 `CPW-BD-Audit-Mirror`（每 5 分钟，执行 `ops/sync_audit.ps1`）；交付结束后的清理动作：

```powershell
schtasks /Delete /TN "CPW-BD-Audit-Mirror" /F
# 已验证：schtasks /Query /TN "CPW-BD-Audit-Mirror" 返回“系统找不到指定的文件”，计划任务列表无 CPW/sync_audit 残留
```

历史记录：任务在 15:23–17:09 期间每 5 分钟运行，`ops/audit/sync.log` 最后一条为 17:08:02（`mirror_rc=0 files=616`）；`ops/audit/remote/bd-ops/` 保留 332 组服务端副本（含交付后 Web 回环/Tailscale/0.0.0.0/UFW 卸载变更的手工 sync）。任务清理后**不会再有后台 PowerShell/schtasks 运行**；`ops/bd.py` 本地落盘逻辑不受影响，服务端副本可随时手工 `python ops/bd.py sync-audit`。

如需恢复自动镜像（可选，交付后默认不再启用）：

```powershell
schtasks /Create /TN "CPW-BD-Audit-Mirror" /SC MINUTE /MO 5 /TR 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "F:\bd\ops\sync_audit.ps1"' /F
```

脚本只做 `scp -r -q bigdata:/var/log/bd-ops F:\bd\ops\audit\remote` 并将 `mirror_rc`/文件数追加到 `sync.log`；不会向 `audit.jsonl` 写入额外噪声。

## 4. 检查方式

```powershell
# 最近 N 次操作（时间、op、脚本标签/首行、exit_code）
python .\ops\show_audit.py --limit 20

# 查看某次操作全文
python .\ops\show_audit.py --id <audit_id> --raw

# 直接解析 JSONL（PowerShell）
Get-Content .\ops\audit\audit.jsonl | ForEach-Object { $e = $_ | ConvertFrom-Json; "{0}  {1,-3}  {2}" -f $e.ts_start, $e.exit_code, $e.extra.label }
```

原始记录示例：`ops/audit/raw/20261224/150118-*.log`。服务端副本示例：`ops/audit/remote/bd-ops/20261224-*.log`。

## 5. 密钥与隐私

- 口令仅存在于服务器 `/etc/cpw/secrets.env`（0600，root）与本地 `ops/secrets/secrets.env`（`.gitignore`）；通过 `ops/bd.py put` 上传，审计只记录文件路径、大小与 sha256，**不记录文件内容**。
- 安装脚本通过 `source /etc/cpw/secrets.env` 引用变量（`$MYSQL_*_PASSWORD`），审计保存的是变量引用，不是口令明文；MySQL 建用户通过 stdin heredoc，不出现在 `ps` 命令行。
- 不记录任何账号密码、SSH 私钥或带口令的连接串；仓库不含 `.env`/secrets。
- 交付前已用脚本扫描 `audit.jsonl` 与 `raw`，确认不含三个 MySQL 口令明文（仅报告匹配数，不打印口令）。

## 6. 初始化记录

| 时间（+08:00） | 事项 |
|---|---|
| 14:52–14:55 | 只读环境探测（直接 SSH，改动前；输出见对话记录） |
| 14:55:40 | `ops/steps/00-bootstrap-audit.sh`：安装 `/usr/local/sbin/bd-audit-run`、`/etc/logrotate.d/bd-ops`、日志目录；自此次起所有后续远程操作走网关 |
| 14:55:46 | 首次经网关执行并生成服务端 `.cmd/.log`；本地 `audit.jsonl` 同步开始 |
| 15:23 | 注册 Windows 计划任务 `CPW-BD-Audit-Mirror`（每 5 分钟）并首次拉取 |
| 交付前 | 全量 `sync-audit`，核对本地/服务端记录数与密钥扫描 |
| 17:09 | 按用户要求删除 `CPW-BD-Audit-Mirror`；验证无相关计划任务残留；保留 `sync_audit.ps1` 作为可选重建脚本 |
| 18:10–18:18 | Web 绑定由 `192.168.0.168:8000` 改为回环 `127.0.0.1:8000` 并重部署；API/E2E/基础设施复核；操作仍全部经 `ops/bd.py` 自动落盘，另做一次手工 `sync-audit` |
| 18:54–18:58 | 按用户要求把 Web 绑定改为 Tailscale `100.64.0.1:8000` 并启动；增加 `tailscaled` 启动顺序；经 Tailscale 直连复跑 API(120/0)、E2E(126/0) 与基础设施采集；UFW 未改，操作仍全部审计 |
| 22:25–22:29 | 按用户最新要求把 Web 改为 `0.0.0.0:8000` 所有接口，并 `ufw allow 8000/tcp` 对 Anywhere 放行；公网直连复跑 API(120/0)、E2E(126/0)、基础设施采集；8085 等后端端口未开放；操作仍全部经 `ops/bd.py` 审计 |
| 22:33–22:36 | 按用户要求停用、`apt-get purge` 卸载 UFW 并清理残留 iptables 链；复核无主机防火墙（INPUT ACCEPT，仅 ts-input）；实测公网 8000 与 3306/8085/8088/9870/16010/16030/10000/10002/9083/2181/9000/16000/16020 等均 OPEN（云侧防护未拦截）；API 120/0 复核；操作全程审计 |

## 7. 已知边界

- 交付后已清理计划任务，不再有后台定时镜像；本地 `ops/audit/audit.jsonl`、`ops/audit/raw/` 与已同步的 `ops/audit/remote/bd-ops/` 保留。新增操作仍由 `ops/bd.py` 自动写入本地；服务端副本可用 `python ops/bd.py sync-audit` 手工补齐。真正“离开本机也自动”的异地归档不在本任务范围（本机为唯一工作区）。
- 审计记录包含命令输出，可能含路径、表名、验收数字等运行信息；不含口令。审计日志不纳入 Git，避免随源码分发；工作区目录保留供检查。
- 服务端 `bd-audit-run` 只覆盖经 SSH 送入的 `exec/execf` 流；若有人绕过网关直接登录服务器，其操作不在本方案内。当前仅 root 密钥持有者可登录；交付后建议改为堡垒机/强制命令（ForceCommand）以强制全量审计。
