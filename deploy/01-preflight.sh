#!/usr/bin/env bash
# 01: 只读预检（不会修改系统）。检查 root/磁盘/基础命令/源码与资源就绪情况。
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/common.sh"
need_root
log "CPW 部署预检；仓库: $CPW_REPO_ROOT"
log "目标: host=$CPW_HOSTNAME ($CPW_HOST_IP), /data=$CPW_DATA_ROOT, 版本 Hadoop=$CPW_HADOOP_VERSION Hive=$CPW_HIVE_VERSION HBase=$CPW_HBASE_VERSION"

[[ -r /etc/os-release ]] && { . /etc/os-release; log "OS: ${PRETTY_NAME:-unknown}"; [[ "${ID:-}" == "ubuntu" && "${VERSION_ID:-}" == "22.04" ]] || warn "脚本按 Ubuntu 22.04 验证；其它发行版请确认 apt 包名/MySQL 配置路径。"; }
for c in bash curl tar ssh-keygen systemctl apt-get; do command -v "$c" >/dev/null 2>&1 || warn "基础命令 $c 尚未安装（03-base.sh 会安装其中的 curl 等；ssh-keygen/systemctl/apt-get 需系统自带）"; done
[[ -d "$CPW_REPO_ROOT/cpw/00-数据构造" && -x "$CPW_REPO_ROOT/cpw/run_all.sh" ]] || warn "仓库缺少数据生成脚本 cpw/00-数据构造 或 cpw/run_all.sh（10-generate-data.sh 需要）"

# 磁盘：选 /data（若不存在则看其最近的已存在父目录），要求 ≥10GB 可用（数据约需 6GB，另需软件/日志/MySQL）。
probe="$CPW_DATA_ROOT"; while [[ ! -d "$probe" && "$probe" != "/" ]]; do probe="$(dirname "$probe")"; done
avail_kb="$(df -Pk "$probe" | awk 'NR==2{print $4}')"
avail_gb="$((avail_kb / 1024 / 1024))"
log "磁盘可用: ${avail_gb}GB（探测路径 $probe；要求 ≥10GB）"
[[ "$avail_gb" -ge 10 ]] || die "磁盘可用不足 10GB；请挂载/扩容 $CPW_DATA_ROOT 后重试（当前 ${avail_gb}GB）。"
log "内存: $(free -g 2>/dev/null | awk '/^Mem:/{print $2"GB total, "$7"GB available"}')（建议 ≥16GB；当前单机调优按 30GB/4 核）"

if [[ -f "$CPW_SECRETS_FILE" ]]; then
  if ( set -a; source "$CPW_SECRETS_FILE"; set +a; for k in MYSQL_HIVE_PASSWORD MYSQL_PIPE_PASSWORD MYSQL_API_PASSWORD; do v="${!k:-}"; [[ -n "$v" && "$v" != *CHANGE_ME* && "$v" != *替换* ]]; done ); then
    log "secrets: $CPW_SECRETS_FILE 已存在且不是占位符（只检查三个 KEY，不打印值）"
  else
    warn "secrets: $CPW_SECRETS_FILE 存在但仍含占位/缺键；请按 deploy/secrets.env.example 编辑。"
  fi
else
  warn "secrets: $CPW_SECRETS_FILE 不存在；下一步请运行 deploy/02-secrets.sh（会生成纯文本模板并提示填写格式）。"
fi

for pair in "$CPW_BACKEND_ARCHIVE:Web 后端包（backend.tar.gz）" "$CPW_FRONTEND_ARCHIVE:前端静态构建包（frontend-dist.tar.gz）" "$CPW_PIPELINE_ARCHIVE:data-pipeline 包（pipeline.tar.gz；可选，长流程按 data-pipeline/README 单独执行）"; do
  f="${pair%%:*}"; label="${pair#*:}"
  if [[ -s "$f" ]]; then log "资源存在: $f（$label）"; else warn "资源缺失（不阻止基础安装）: $f（$label）。用 deploy/build-artifacts.sh 生成或 scp 上传；对应模块会再次检查并给出提示。"; fi
done

log "预检完成。建议顺序: 02-secrets → 03-base → 04-mysql → 05-hadoop → 06-hbase → 07-hive → 08-systemd → 09-web → 10-generate-data；数据 pipeline 见 deploy/README.md。"
