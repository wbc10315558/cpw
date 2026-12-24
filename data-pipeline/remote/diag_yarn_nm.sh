#!/usr/bin/env bash
set +e
echo "== yarn-site aux services =="
grep -nE 'aux-services|shuffle|nodemanager.env|resource.memory|resource.cpu' /data/opt/hadoop/etc/hadoop/yarn-site.xml | sed 's/<[^>]*>//g' | tr -s ' '
echo "== mapred-site =="
grep -nE 'framework|shuffle|mapreduce' /data/opt/hadoop/etc/hadoop/mapred-site.xml | sed 's/<[^>]*>//g' | tr -s ' ' | head -12
echo "== systemd units =="
systemctl list-units 'cpw-*' --no-pager 2>/dev/null | head -20
systemctl cat cpw-yarn-nodemanager 2>/dev/null | head -40
echo "== NM log around job failure =="
grep -nE '15:27:5|15:28:|mapreduce_shuffle|aux|Aux|Shuffle|SIGTERM|STARTING|Stopping' /data/logs/hadoop/hadoop-root-nodemanager-bigdata.log | tail -30 | cut -c1-260
echo "== yarn node list =="
source /etc/profile.d/bd-env.sh 2>/dev/null
yarn node -list 2>&1 | tail -4
echo "== env of NM process =="
PID=$(pgrep -f 'yarn.server.nodemanager.NodeManager' | head -1); echo "pid=$PID"
if [ -n "$PID" ]; then tr '\0' '\n' < /proc/$PID/environ | grep -E 'HADOOP|YARN|JAVA|CLASSPATH' | cut -c1-200; fi
