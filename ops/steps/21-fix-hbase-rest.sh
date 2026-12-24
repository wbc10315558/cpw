#!/usr/bin/env bash
set -uo pipefail
source /etc/profile.d/bd-env.sh
HBASE_HOME=/data/opt/hbase
python3 - <<'PY'
from pathlib import Path
p = Path('/data/opt/hbase/conf/hbase-site.xml')
lines = p.read_text(encoding='utf-8').splitlines(keepends=True)
out = []
for line in lines:
    if 'hbase.rest.port' in line or 'hbase.rest.host' in line:
        continue
    out.append(line)
p.write_text(''.join(out), encoding='utf-8')
print('removed hbase.rest.port/host from hbase-site.xml')
PY
$HBASE_HOME/bin/hbase-daemon.sh stop rest >/dev/null 2>&1 || true
pkill -f 'org.apache.hadoop.hbase.rest.RESTServer' 2>/dev/null || true
sleep 2
$HBASE_HOME/bin/hbase-daemon.sh start rest -p 8085 2>&1 || true
for i in $(seq 1 20); do
  if ss -lnt | grep -q ':8085\b'; then break; fi
  sleep 1
done
echo "== rest proc =="
ps -eo pid,etime,cmd | grep -E 'RESTServer' | grep -v grep || true
echo "== listening =="
ss -lntp | grep ':8085\b' || true
echo "== curl =="
curl -sS -m 5 -i http://192.168.0.168:8085/version | head -12 || true
echo "== log tail =="
tail -12 /data/logs/hbase/hbase-root-rest-bigdata.log
