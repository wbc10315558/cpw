#!/usr/bin/env bash
# MySQL 8 native service: bind to the private address, create least-privilege users.
set -euo pipefail
source /etc/cpw/secrets.env

cat > /etc/mysql/mysql.conf.d/zz-cpw.cnf <<'CNF'
[mysqld]
bind-address = 192.168.0.168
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
for i in $(seq 1 30); do mysqladmin --protocol=socket -uroot ping >/dev/null 2>&1 && break; sleep 1; done

mysql --protocol=socket -uroot <<SQL
CREATE DATABASE IF NOT EXISTS hive_metastore CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE DATABASE IF NOT EXISTS cpw_app CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE USER IF NOT EXISTS 'hive'@'192.168.0.168' IDENTIFIED WITH mysql_native_password BY '${MYSQL_HIVE_PASSWORD}';
ALTER USER 'hive'@'192.168.0.168' IDENTIFIED WITH mysql_native_password BY '${MYSQL_HIVE_PASSWORD}';
CREATE USER IF NOT EXISTS 'cpw_pipe'@'192.168.0.168' IDENTIFIED WITH mysql_native_password BY '${MYSQL_PIPE_PASSWORD}';
ALTER USER 'cpw_pipe'@'192.168.0.168' IDENTIFIED WITH mysql_native_password BY '${MYSQL_PIPE_PASSWORD}';
CREATE USER IF NOT EXISTS 'cpw_api'@'192.168.0.168' IDENTIFIED WITH mysql_native_password BY '${MYSQL_API_PASSWORD}';
ALTER USER 'cpw_api'@'192.168.0.168' IDENTIFIED WITH mysql_native_password BY '${MYSQL_API_PASSWORD}';
GRANT ALL PRIVILEGES ON hive_metastore.* TO 'hive'@'192.168.0.168';
GRANT ALL PRIVILEGES ON cpw_app.* TO 'cpw_pipe'@'192.168.0.168';
GRANT SELECT ON cpw_app.* TO 'cpw_api'@'192.168.0.168';
FLUSH PRIVILEGES;
SQL

echo "== mysql status =="
systemctl is-active mysql
mysql --protocol=socket -uroot -N -e "SELECT VERSION(); SHOW DATABASES;"
echo "== users =="
mysql --protocol=socket -uroot -N -e "SELECT user,host,plugin FROM mysql.user WHERE user IN ('hive','cpw_pipe','cpw_api');"
echo "== tcp auth test =="
MYSQL_PWD="$MYSQL_HIVE_PASSWORD" mysql -h192.168.0.168 -uhive -N -e "SELECT 'hive-ok';" 2>/dev/null || echo "hive TCP auth failed"
MYSQL_PWD="$MYSQL_PIPE_PASSWORD" mysql -h192.168.0.168 -ucpw_pipe -N -e "SELECT 'pipe-ok';" 2>/dev/null || echo "pipe TCP auth failed"
MYSQL_PWD="$MYSQL_API_PASSWORD" mysql -h192.168.0.168 -ucpw_api -N -e "SELECT 'api-ok';" 2>/dev/null || echo "api TCP auth failed"
echo "== listening =="
ss -lntp | grep -E ':(3306|33060)\b' || true
