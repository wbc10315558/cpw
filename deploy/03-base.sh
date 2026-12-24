#!/usr/bin/env bash
# 03: 系统基础软件包（Ubuntu 22.04）。版本口径：系统 apt 的 OpenJDK 8、MySQL 8；Python 3.10；不安装 Docker。
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/common.sh"
need_root
export DEBIAN_FRONTEND=noninteractive
log "安装基础包: openjdk-8-jdk-headless mysql-server python3.10-venv python3-pip ca-certificates jq curl openssh-client openssh-server"
apt-get update -qq
apt-get install -y -qq --no-install-recommends openjdk-8-jdk-headless mysql-server python3.10-venv python3-pip ca-certificates jq curl openssh-client openssh-server
need_cmd java; need_cmd javac; need_cmd mysql; need_cmd python3.10; need_cmd curl
log "java: $(java -version 2>&1 | head -1)"
log "javac: $(javac -version 2>&1 | head -1)"
log "mysql: $(mysql --version)"
log "python3.10: $(python3.10 --version 2>&1)"
[[ -x "$CPW_JAVA_HOME/bin/java" ]] || die "未找到 JAVA_HOME=$CPW_JAVA_HOME；请检查 openjdk-8 安装或修改 deploy/deploy.env 的 CPW_JAVA_HOME。"
log "基础包安装完成。下一步: 02-secrets（若未做）→ 04-mysql。"
