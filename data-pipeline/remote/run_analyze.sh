#!/usr/bin/env bash
set +e
source /etc/profile.d/bd-env.sh 2>/dev/null
echo "== yarn nodes =="
yarn node -list 2>&1 | tail -4
echo "== yarn conf =="
grep -E 'resource.memory-mb|resource.cpu-vcores|maximum-allocation-mb|minimum-allocation-mb|maximum-allocation-vcores' /data/opt/hadoop/etc/hadoop/yarn-site.xml 2>/dev/null | sed 's/<[^>]*>//g' | tr -s ' '
echo "== analyze =="
/data/src/cpw/runtime/python/bin/python3.10 /data/cpw/scripts/analyze_data.py 2>&1 | tail -60
echo "rc=$?"
echo "== hdfs /cpw now =="
hdfs dfs -ls /cpw 2>&1 | head
