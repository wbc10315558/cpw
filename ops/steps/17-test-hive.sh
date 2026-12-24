#!/usr/bin/env bash
set -uo pipefail
source /etc/profile.d/bd-env.sh
echo "== hdfs root =="
hdfs dfs -ls / 2>&1 | head -20
echo "== beeline show databases =="
timeout 180 beeline -u 'jdbc:hive2://192.168.0.168:10000/default' -n root --silent=true --showHeader=true -e 'show databases;' 2>&1 | tail -25
echo "beeline_rc=${PIPESTATUS[0]}"
echo "== generation =="
tail -12 /data/logs/generate.log
df -h /data | tail -1
ps -eo pid,etime,pcpu,pmem,cmd | grep -E 'build_[1-5]|verify_data' | grep -v grep || true
