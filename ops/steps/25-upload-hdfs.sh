#!/usr/bin/env bash
# Upload raw CSV partitions to HDFS for Hive ODS external tables.
set -euo pipefail
source /etc/profile.d/bd-env.sh
echo "== hdfs prepare =="
hdfs dfs -mkdir -p /cpw/ods/vehicle /cpw/ods/pile /cpw/ods/power /cpw/warehouse /cpw/export /cpw/hbase /cpw/dim
for side in vehicle pile power; do
  for d in /data/src/cpw/01-数据/ods/$side/dt=*; do
    [ -d "$d" ] || continue
    dt=$(basename "$d")
    hdfs dfs -mkdir -p "/cpw/ods/$side/$dt"
    echo "put $side/$dt"
    hdfs dfs -put -f "$d"/*.csv "/cpw/ods/$side/$dt/"
  done
done
echo "== hdfs du =="
hdfs dfs -du -h /cpw/ods
echo "== counts =="
for side in vehicle pile power; do
  printf '%s files: ' "$side"
  hdfs dfs -ls -R "/cpw/ods/$side" | grep -c '\.csv$' || true
done
echo "== hdfs health =="
hdfs dfsadmin -report | grep -E 'Live datanodes|DFS Used%|DFS Remaining' | head -5
