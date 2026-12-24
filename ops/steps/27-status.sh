#!/usr/bin/env bash
source /etc/profile.d/bd-env.sh
echo '== hive/yarn procs =='
ps -eo pid,etime,pcpu,pmem,cmd | grep -E 'RunJar|hive|Hive|tez|DAG|MRAppMaster' | grep -v grep | head -12
echo '== hdfs /cpw =='
hdfs dfs -ls /cpw
echo '== hbase tables =='
echo 'list' | timeout 20 hbase shell -n 2>/dev/null | tail -8
echo '== mysql tables =='
mysql --protocol=socket -uroot -N -e 'SELECT COUNT(*) FROM information_schema.tables WHERE table_schema="cpw_app";'
echo '== state =='
ls -la /data/cpw/state 2>/dev/null || true
df -h /data | tail -1
