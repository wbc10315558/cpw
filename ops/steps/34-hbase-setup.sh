#!/usr/bin/env bash
# Create HBase cpw namespace/tables and upload ImportTsv inputs to HDFS.
set -euo pipefail
source /etc/profile.d/bd-env.sh
echo "== create namespace and tables =="
hbase shell -n <<'EOF' 2>&1 | grep -E 'Namespace|Created|ERROR|NameError|Table|row\(s\)|Took' | tail -20 || true
create_namespace 'cpw'
create 'cpw:street_15min', 'v'
create 'cpw:street_daily', 'v'
create 'cpw:grid_latest', 'v'
list
EOF
echo "== hdfs upload =="
hdfs dfs -mkdir -p /cpw/hbase/input
hdfs dfs -put -f /data/cpw/stage/hbase/street_15min.tsv /cpw/hbase/input/
hdfs dfs -put -f /data/cpw/stage/hbase/street_daily.tsv /cpw/hbase/input/
hdfs dfs -put -f /data/cpw/stage/hbase/grid_latest.tsv /cpw/hbase/input/
hdfs dfs -ls -h /cpw/hbase/input
echo "== list =="
echo "list" | hbase shell -n 2>/dev/null | tail -8
