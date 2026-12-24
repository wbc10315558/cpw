#!/usr/bin/env bash
set -uo pipefail
source /etc/profile.d/bd-env.sh
HBASE_HOME=/data/opt/hbase
$HBASE_HOME/bin/hbase-daemon.sh stop rest >/dev/null 2>&1 || true
pkill -f 'org.apache.hadoop.hbase.rest.RESTServer' 2>/dev/null || true
sleep 2
cd $HBASE_HOME
rm -f /data/logs/hbase/rest-manual.out
setsid nohup $HBASE_HOME/bin/hbase rest start -p 8085 > /data/logs/hbase/rest-manual.out 2>&1 < /dev/null &
echo $! > /data/run/hbase/rest.pid
for i in $(seq 1 25); do
  if ss -lnt | grep -q ':8085\b'; then break; fi
  sleep 1
done
sleep 2
echo "== ps =="
ps -eo pid,ppid,etime,cmd | grep -E 'RESTServer' | grep -v grep || true
echo "== listening =="
ss -lntp | grep ':8085\b' || true
echo "== curl =="
curl -sS -m 5 -i http://192.168.0.168:8085/version/cluster | head -15 || true
echo "== curl status =="
curl -sS -m 5 http://192.168.0.168:8085/status/cluster | head -c 500 || true
echo
echo "== log grep =="
grep -n -E 'Starting rest|STARTING service|Jetty bound|Started ServerConnector|Failed to bind|Failed to start|ERROR' /data/logs/hbase/rest-manual.out /data/logs/hbase/hbase-root-rest-bigdata.log 2>/dev/null | tail -15
