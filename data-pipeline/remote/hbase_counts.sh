#!/usr/bin/env bash
# Read-only: HBase shell row counts for the 3 cpw tables → /data/cpw/out/hbase_counts.json, plus REST probes.
# (Run after lead/HBase load; does not create/drop/import anything.)
set +e
source /etc/profile.d/bd-env.sh 2>/dev/null
HB=/data/opt/hbase/bin/hbase
LOG=/data/cpw/logs/hbase
mkdir -p "$LOG" /data/cpw/out
echo "== [$(date -Is)] hbase counts =="
for t in street_15min street_daily grid_latest; do
  echo "count 'cpw:$t', INTERVAL => 50000" | timeout 900 $HB shell -n > "$LOG/count_${t}.out" 2>&1
  echo "-- $t: $(grep -E 'row\(s\)|=>|Took' "$LOG/count_${t}.out" | tail -3 | tr '\n' ' ' | cut -c1-160)"
done
/usr/bin/python3 - <<'PY'
import re, json
out={}
for t in ("street_15min","street_daily","grid_latest"):
    txt=open(f"/data/cpw/logs/hbase/count_{t}.out",encoding="utf-8",errors="replace").read()
    m=re.findall(r'(\d+)\s+row\(s\)', txt) or re.findall(r'=>\s*(\d+)', txt)
    out[t]=int(m[-1]) if m else None
    print(t, out[t])
json.dump(out, open("/data/cpw/out/hbase_counts.json","w"), indent=1)
PY
echo "== REST probes =="
echo -n "version: "; curl -s -m 5 http://192.168.0.168:8085/version/cluster; echo
echo "-- street_15min sample:"
curl -s -m 10 -H 'Accept: application/json' 'http://192.168.0.168:8085/cpw:street_15min/S001%7C20260907%7C072' | head -c 1200; echo
echo "-- grid_latest sample:"
curl -s -m 10 -H 'Accept: application/json' 'http://192.168.0.168:8085/cpw:grid_latest/76_4' | head -c 700; echo
