#!/usr/bin/env bash
set -euo pipefail
chmod 0600 /etc/cpw/secrets.env
source /etc/cpw/secrets.env
echo "pw_lengths: hive=${#MYSQL_HIVE_PASSWORD} pipe=${#MYSQL_PIPE_PASSWORD} api=${#MYSQL_API_PASSWORD}"
mysql --protocol=socket -uroot <<SQL
ALTER USER 'hive'@'192.168.0.168' IDENTIFIED WITH mysql_native_password BY '${MYSQL_HIVE_PASSWORD}';
ALTER USER 'cpw_pipe'@'192.168.0.168' IDENTIFIED WITH mysql_native_password BY '${MYSQL_PIPE_PASSWORD}';
ALTER USER 'cpw_api'@'192.168.0.168' IDENTIFIED WITH mysql_native_password BY '${MYSQL_API_PASSWORD}';
FLUSH PRIVILEGES;
SQL
for u in hive cpw_pipe cpw_api; do
  case $u in
    hive) pw="$MYSQL_HIVE_PASSWORD" ;;
    cpw_pipe) pw="$MYSQL_PIPE_PASSWORD" ;;
    cpw_api) pw="$MYSQL_API_PASSWORD" ;;
  esac
  if MYSQL_PWD="$pw" mysql -h192.168.0.168 -u"$u" -N -e "SELECT 'ok';" >/dev/null 2>&1; then echo "$u TCP auth ok"; else echo "$u TCP auth FAILED"; fi
done
