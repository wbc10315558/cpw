#!/usr/bin/env bash
# 02: 准备纯文本秘密文件 /etc/cpw/secrets.env（不会覆盖已有文件，不会把密码打印到屏幕）。
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/common.sh"
need_root
install -d -m 0755 "$CPW_ETC_DIR"

if [[ ! -f "$CPW_SECRETS_FILE" ]]; then
  install -m 0600 "$CPW_DEPLOY_DIR/secrets.env.example" "$CPW_SECRETS_FILE"
  cat <<EOF

[cpw-deploy] 已创建纯文本模板: $CPW_SECRETS_FILE
请立即编辑它，把三个值改成你自己的随机口令：
  MYSQL_HIVE_PASSWORD=<至少8位，仅字母/数字/._~->
  MYSQL_PIPE_PASSWORD=<至少8位，仅字母/数字/._~->
  MYSQL_API_PASSWORD=<至少8位，仅字母/数字/._~->
文件格式就是文本 KEY=VALUE（不要加引号、空格、export、\$()、反引号；不要写二进制）。
修改后保持权限 600，例如: chmod 600 $CPW_SECRETS_FILE
也请同步保留一份到你的密码管理器；本脚本不会显示或提交这些值。
完成后重新运行: bash deploy/02-secrets.sh
EOF
  exit 2
fi

chmod 600 "$CPW_SECRETS_FILE" 2>/dev/null || true
load_secrets
log "secrets 文件就绪: $CPW_SECRETS_FILE（已校验 3 个 KEY；值未显示）"
log "注意: 三个口令应为独立随机值；部署脚本/MySQL/Hive/Web 都读取同一文本文件。"
