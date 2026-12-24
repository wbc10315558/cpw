#!/usr/bin/env bash
set -uo pipefail
source /etc/profile.d/bd-env.sh
HBASE_HOME=/data/opt/hbase
pkill -f 'org.apache.hadoop.hbase.rest.RESTServer' 2>/dev/null || true
sleep 1
cd $HBASE_HOME
rm -f /data/logs/hbase/rest-manual.out
setsid nohup $HBASE_HOME/bin/hbase rest start -p 8085 -i 8086 > /data/logs/hbase/rest-manual.out 2>&1 < /dev/null &
echo $! > /data/run/hbase/rest.pid
for i in $(seq 1 15); do
  if ss -lnt | grep -q ':8085\b'; then break; fi
  sleep 1
done
sleep 3
echo "== ps =="
ps -eo pid,etime,cmd | grep -E 'RESTServer' | grep -v grep || true
echo "== listening =="
ss -lntp | grep -E ':(8085|8086)\b' || true
echo "== curl 8085 =="
curl -sS -m 5 -i http://192.168.0.168:8085/version/cluster | head -15 || true
echo "== curl 8086 =="
curl -sS -m 5 -i http://192.168.0.168:8086/ | head -8 || true
echo "== errors =="
grep -n -E 'Failed|ERROR|Started ServerConnector|Jetty bound|Started @|STARTING' /data/logs/hbase/rest-manual.out | tail -15
