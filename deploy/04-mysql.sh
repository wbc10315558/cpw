#!/usr/bin/env bash
# 04: MySQL 8 原生服务：绑定内网地址，创建 hive_metastore / cpw_app 与最小权限用户。
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/common.sh"
need_root; need_cmd mysql; need_cmd systemctl
load_secrets

cat > /etc/mysql/mysql.conf.d/zz-cpw.cnf <<CNF
[mysqld]
bind-address = ${CPW_HOST_IP}
port = 3306
mysqlx = 0
skip-name-resolve
character-set-server = utf8mb4
collation-server = utf8mb4_0900_ai_ci
disable_log_bin
local_infile = 1
max_connections = 200
innodb_buffer_pool_size = 4G
innodb_flush_log_at_trx_commit = 2
CNF
chmod 0644 /etc/mysql/mysql.conf.d/zz-cpw.cnf

systemctl enable mysql >/dev/null 2>&1 || true
systemctl restart mysql
for _ in $(seq 1 30); do mysqladmin --protocol=socket -uroot ping >/dev/null 2>&1 && break; sleep 1; done
mysqladmin --protocol=socket -uroot ping >/dev/null 2>&1 || die "MySQL 未启动；查看 journalctl -u mysql 与 /var/log/mysql/error.log"

mysql --protocol=socket -uroot <<SQL
CREATE DATABASE IF NOT EXISTS hive_metastore CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE DATABASE IF NOT EXISTS cpw_app CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE USER IF NOT EXISTS 'hive'@'${CPW_HOST_IP}' IDENTIFIED WITH mysql_native_password BY '${MYSQL_HIVE_PASSWORD}';
ALTER USER 'hive'@'${CPW_HOST_IP}' IDENTIFIED WITH mysql_native_password BY '${MYSQL_HIVE_PASSWORD}';
CREATE USER IF NOT EXISTS 'cpw_pipe'@'${CPW_HOST_IP}' IDENTIFIED WITH mysql_native_password BY '${MYSQL_PIPE_PASSWORD}';
ALTER USER 'cpw_pipe'@'${CPW_HOST_IP}' IDENTIFIED WITH mysql_native_password BY '${MYSQL_PIPE_PASSWORD}';
CREATE USER IF NOT EXISTS 'cpw_api'@'${CPW_HOST_IP}' IDENTIFIED WITH mysql_native_password BY '${MYSQL_API_PASSWORD}';
ALTER USER 'cpw_api'@'${CPW_HOST_IP}' IDENTIFIED WITH mysql_native_password BY '${MYSQL_API_PASSWORD}';
GRANT ALL PRIVILEGES ON hive_metastore.* TO 'hive'@'${CPW_HOST_IP}';
GRANT ALL PRIVILEGES ON cpw_app.* TO 'cpw_pipe'@'${CPW_HOST_IP}';
GRANT SELECT ON cpw_app.* TO 'cpw_api'@'${CPW_HOST_IP}';
FLUSH PRIVILEGES;
SQL

log "MySQL 服务: $(systemctl is-active mysql); 监听: $(ss -lnt | awk '$4 ~ ":3306$" {print $4}' | tr '\n' ' ')"
log "已创建库/用户（密码不显示）。TCP 自检:"
MYSQL_PWD="$MYSQL_HIVE_PASSWORD" mysql -h"$CPW_HOST_IP" -uhive -N -e "SELECT 'hive-ok'" || die "hive TCP 认证失败"
MYSQL_PWD="$MYSQL_PIPE_PASSWORD" mysql -h"$CPW_HOST_IP" -ucpw_pipe -N -e "SELECT 'pipe-ok'" || die "cpw_pipe TCP 认证失败"
MYSQL_PWD="$MYSQL_API_PASSWORD" mysql -h"$CPW_HOST_IP" -ucpw_api -N -e "SELECT 'api-ok'" || die "cpw_api TCP 认证失败"
log "完成。下一步: 05-hadoop。"
