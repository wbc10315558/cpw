#!/usr/bin/env bash
set +e
source /etc/profile.d/bd-env.sh 2>/dev/null
echo "== /cpw du =="
hdfs dfs -du -h /cpw/ods /cpw/dim /cpw/hbase /cpw/export 2>&1 | head -30
echo "== listing =="
hdfs dfs -ls /cpw/ods/vehicle /cpw/ods/power /cpw/ods/pile /cpw/dim /cpw/hbase 2>&1 | head -60
echo "== hbase rest =="
ss -lnt | grep -E ':8085\b' || echo "rest not listening"
curl -s -m 4 -o /dev/null -w 'rest_http=%{http_code}\n' http://192.168.0.168:8085/version
