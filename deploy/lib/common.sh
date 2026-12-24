#!/usr/bin/env bash
# CPW 模块化部署公共库。所有新部署脚本 source 本文件；参数集中在 deploy/deploy.env（可选）与 deploy/deploy.env.example。
# shellcheck shell=bash

CPW_DEPLOY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CPW_REPO_ROOT="$(cd "$CPW_DEPLOY_DIR/.." && pwd)"
if [[ -f "$CPW_DEPLOY_DIR/deploy.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$CPW_DEPLOY_DIR/deploy.env"
  set +a
fi

# ---- 默认值：仅在此处集中维护；覆盖请改 deploy/deploy.env（或运行前 export 同名变量）----
: "${CPW_HOSTNAME:=bigdata}"
: "${CPW_HOST_IP:=192.168.0.168}"
: "${CPW_DATA_ROOT:=/data}"
: "${CPW_OPT_DIR:=$CPW_DATA_ROOT/opt}"
: "${CPW_SRC_DIR:=$CPW_DATA_ROOT/src/cpw}"
: "${CPW_DOWNLOAD_DIR:=$CPW_DATA_ROOT/src/downloads}"
: "${CPW_WEB_DIR:=$CPW_DATA_ROOT/cpw/web}"
: "${CPW_ETC_DIR:=/etc/cpw}"
: "${CPW_SECRETS_FILE:=$CPW_ETC_DIR/secrets.env}"
: "${CPW_JAVA_HOME:=/usr/lib/jvm/java-8-openjdk-amd64}"
: "${CPW_PIP_INDEX_URL:=https://repo.huaweicloud.com/repository/pypi/simple}"
: "${CPW_PIP_TRUSTED_HOST:=repo.huaweicloud.com}"
: "${CPW_HADOOP_VERSION:=3.3.6}"
: "${CPW_HIVE_VERSION:=3.1.3}"
: "${CPW_HBASE_VERSION:=2.5.10-hadoop3}"
: "${CPW_MYSQL_CONNECTOR_VERSION:=8.0.33}"
: "${CPW_HADOOP_URL:=https://repo.huaweicloud.com/apache/hadoop/common/hadoop-${CPW_HADOOP_VERSION}/hadoop-${CPW_HADOOP_VERSION}.tar.gz}"
: "${CPW_HIVE_URL:=https://repo.huaweicloud.com/apache/hive/hive-${CPW_HIVE_VERSION}/apache-hive-${CPW_HIVE_VERSION}-bin.tar.gz}"
: "${CPW_HBASE_URL:=https://repo.huaweicloud.com/apache/hbase/2.5.10/hbase-${CPW_HBASE_VERSION}-bin.tar.gz}"
: "${CPW_MYSQL_CONNECTOR_URL:=https://repo.huaweicloud.com/repository/maven/com/mysql/mysql-connector-j/${CPW_MYSQL_CONNECTOR_VERSION}/mysql-connector-j-${CPW_MYSQL_CONNECTOR_VERSION}.jar}"
: "${CPW_BACKEND_ARCHIVE:=$CPW_DATA_ROOT/src/backend.tar.gz}"
: "${CPW_FRONTEND_ARCHIVE:=$CPW_DATA_ROOT/src/frontend-dist.tar.gz}"
: "${CPW_PIPELINE_ARCHIVE:=$CPW_DATA_ROOT/cpw/pkg/pipeline.tar.gz}"
: "${CPW_WEB_HOST:=0.0.0.0}"
: "${CPW_WEB_PORT:=8000}"
: "${CPW_WEB_WORKERS:=1}"

CPW_HADOOP_HOME="$CPW_OPT_DIR/hadoop"
CPW_HIVE_HOME="$CPW_OPT_DIR/hive"
CPW_HBASE_HOME="$CPW_OPT_DIR/hbase"
CPW_HADOOP_TAR="$CPW_DOWNLOAD_DIR/hadoop-${CPW_HADOOP_VERSION}.tar.gz"
CPW_HIVE_TAR="$CPW_DOWNLOAD_DIR/apache-hive-${CPW_HIVE_VERSION}-bin.tar.gz"
CPW_HBASE_TAR="$CPW_DOWNLOAD_DIR/hbase-${CPW_HBASE_VERSION}-bin.tar.gz"
CPW_MYSQL_CONNECTOR_JAR="$CPW_DOWNLOAD_DIR/mysql-connector-j-${CPW_MYSQL_CONNECTOR_VERSION}.jar"
export CPW_HADOOP_HOME CPW_HIVE_HOME CPW_HBASE_HOME CPW_JAVA_HOME

log()  { printf '\n[cpw-deploy %s] %s\n' "$(date +%H:%M:%S)" "$*"; }
warn() { printf '\n[cpw-deploy WARN] %s\n' "$*" >&2; }
die()  { printf '\n[cpw-deploy ERROR] %s\n' "$*" >&2; exit 1; }

need_root() { [[ "${EUID:-$(id -u)}" -eq 0 ]] || die "请以 root 运行（sudo bash $0）"; }
need_cmd() { command -v "$1" >/dev/null 2>&1 || die "缺少命令: $1；请先运行 deploy/03-base.sh 或安装对应软件包"; }
need_file() { local f="$1" hint="${2:-}"; [[ -s "$f" ]] || die "缺少资源: $f${hint:+；$hint}"; }

# 下载单个文件；已存在且非空则复用。失败时给出明确的手工下载/放置提示（不会静默跳过）。
fetch() {
  local url="$1" out="$2"
  if [[ -s "$out" ]]; then log "使用已缓存文件: $out"; return 0; fi
  need_cmd curl
  mkdir -p "$(dirname "$out")"
  log "下载: $url -> $out"
  if ! curl -fL --retry 3 --connect-timeout 20 --speed-time 60 --speed-limit 1024 -o "${out}.part" "$url"; then
    rm -f "${out}.part"
    die "资源下载失败: $out。请检查网络/镜像，或手工下载该文件放到 $out 后重新运行本模块。URL: $url"
  fi
  mv "${out}.part" "$out"
  [[ -s "$out" ]] || die "下载结果为空: $out"
}

# 读取并校验纯文本 /etc/cpw/secrets.env。该文件不是二进制；格式见 deploy/secrets.env.example。
load_secrets() {
  [[ -f "$CPW_SECRETS_FILE" ]] || die "缺少秘密配置文件 $CPW_SECRETS_FILE。请先运行 deploy/02-secrets.sh 生成模板，再按 deploy/secrets.env.example 的 KEY=VALUE 格式填写三个口令（纯文本，chmod 600）。"
  chmod 600 "$CPW_SECRETS_FILE" 2>/dev/null || true
  set -a
  # shellcheck disable=SC1090
  source "$CPW_SECRETS_FILE"
  set +a
  local k v
  for k in MYSQL_HIVE_PASSWORD MYSQL_PIPE_PASSWORD MYSQL_API_PASSWORD; do
    v="${!k:-}"
    [[ -n "$v" ]] || die "$CPW_SECRETS_FILE 缺少 $k。请按 deploy/secrets.env.example 写: $k=你的口令"
    [[ "$v" != *CHANGE_ME* && "$v" != *替换* ]] || die "$CPW_SECRETS_FILE 的 $k 仍是模板占位符。请改成你自己的随机口令（chmod 600 保持）。"
    [[ "$v" =~ ^[A-Za-z0-9._~-]{8,}$ ]] || die "$CPW_SECRETS_FILE 的 $k 格式不合规：至少 8 位，仅字母/数字/._~-（不要引号、空格、$、分号）。"
  done
}

# 统一的缺失归档提示：由 build-artifacts.sh 或手工打包后 scp 到目标路径。
require_archive_with_hint() {
  local path="$1" name="$2" hint="$3"
  if [[ ! -s "$path" ]]; then
    cat >&2 <<EOF

[cpw-deploy ERROR] 缺少部署资源: $path
  $hint
  可在有源码/构建工具的机器上运行仓库根目录的 deploy/build-artifacts.sh 生成 deploy/dist/ 下的 tar.gz，
  然后执行: scp <生成的文件> root@${CPW_HOSTNAME}:$(dirname "$path")/
  也可以在 deploy/deploy.env 中把对应的 *_ARCHIVE 路径改到你已经上传的位置。
EOF
    exit 1
  fi
}

# 写入 /etc/profile.d/bd-env.sh（兼容旧 ops 步骤；新模块与 systemd 都使用同一组路径）
write_profile_env() {
  install -d -m 0755 "$CPW_ETC_DIR"
  cat > /etc/profile.d/bd-env.sh <<ENV
export JAVA_HOME=$CPW_JAVA_HOME
export HADOOP_HOME=$CPW_HADOOP_HOME
export HADOOP_CONF_DIR=$CPW_HADOOP_HOME/etc/hadoop
export HIVE_HOME=$CPW_HIVE_HOME
export HIVE_CONF_DIR=$CPW_HIVE_HOME/conf
export HBASE_HOME=$CPW_HBASE_HOME
export HBASE_CONF_DIR=$CPW_HBASE_HOME/conf
export PATH=$CPW_JAVA_HOME/bin:$CPW_HADOOP_HOME/bin:$CPW_HADOOP_HOME/sbin:$CPW_HIVE_HOME/bin:$CPW_HBASE_HOME/bin:\$PATH
ENV
  chmod 0644 /etc/profile.d/bd-env.sh
}
