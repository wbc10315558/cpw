#!/usr/bin/env bash
set -uo pipefail
source /etc/profile.d/bd-env.sh
HBASE_HOME=/data/opt/hbase
echo "== rest help =="
$HBASE_HOME/bin/hbase rest --help 2>&1 | head -30 || true
echo "== stop old rest =="
$HBASE_HOME/bin/hbase-daemon.sh stop rest >/dev/null 2>&1 || true
pkill -f 'org.apache.hadoop.hbase.rest.RESTServer' 2>/dev/null || true
sleep 1
echo "== start rest via hbase-daemon =="
HBASE_REST_OPTS="" $HBASE_HOME/bin/hbase-daemon.sh start rest -p 8085 2>&1 || true
sleep 8
echo "== processes =="
ps -eo pid,etime,pcpu,pmem,cmd | grep -E 'RESTServer|rest.RESTServer' | grep -v grep || true
echo "== listening =="
ss -lntp | grep ':8085\b' || true
echo "== curl version/status =="
curl -sS -m 5 -i http://192.168.0.168:8085/version | head -12 || true
echo "== rest log =="
ls -lt /data/logs/hbase/*rest* 2>/dev/null | head -5
for f in /data/logs/hbase/*rest*.log /data/logs/hbase/*rest*.out; do [ -f "$f" ] || continue; echo "-- $f"; tail -8 "$f"; done
