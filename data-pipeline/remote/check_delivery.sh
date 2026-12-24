#!/usr/bin/env bash
set +e
source /etc/cpw/secrets.env 2>/dev/null
echo "== $(date -Is) tsv/out/state =="
ls -lt /data/cpw/tsv 2>/dev/null | head -8
ls -lt /data/cpw/out 2>/dev/null | head -10
ls -lt /data/cpw/state 2>/dev/null | head -8
echo "== py logs =="
for f in score_and_format forecast quality build_street_hbase; do echo "-- $f"; tail -4 /data/cpw/logs/py/$f.out 2>/dev/null | cut -c1-240; done
echo "== mysql tables/rows =="
MYSQL_PWD="$MYSQL_PIPE_PASSWORD" mysql -h192.168.0.168 -ucpw_pipe -N -e "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='cpw_app';" 2>&1 | head -2
MYSQL_PWD="$MYSQL_PIPE_PASSWORD" mysql -h192.168.0.168 -ucpw_pipe -N -e "SELECT table_name, table_rows FROM information_schema.tables WHERE table_schema='cpw_app' ORDER BY table_name;" 2>&1 | head -25
echo "== mysql load log =="
tail -8 /data/cpw/logs/load_mysql.out 2>/dev/null
