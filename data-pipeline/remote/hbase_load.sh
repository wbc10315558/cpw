#!/usr/bin/env bash
# Create HBase namespace cpw + 3 tables, load via ImportTsv from HDFS TSVs, count, REST probe.
# Rerunnable: disables/drops/recreates the 3 tables each run.
set +e
source /etc/profile.d/bd-env.sh 2>/dev/null
HB=/data/opt/hbase/bin/hbase
LOG=/data/cpw/logs/hbase
mkdir -p "$LOG" /data/cpw/out
echo "== [$(date -Is)] create namespace + tables =="
$HB shell -n > "$LOG/create.out" 2>&1 <<'SHELL'
create_namespace 'cpw'
disable 'cpw:street_15min'
drop 'cpw:street_15min'
create 'cpw:street_15min', 'v'
disable 'cpw:street_daily'
drop 'cpw:street_daily'
create 'cpw:street_daily', 'v'
disable 'cpw:grid_latest'
drop 'cpw:grid_latest'
create 'cpw:grid_latest', 'v'
list
SHELL
grep -E '^TABLE|cpw:|ERROR|Created|Namespace' "$LOG/create.out" | tail -12

import_one() {
  local tbl="$1" file="$2" cols="$3" name
  name="${tbl#cpw:}"
  echo "-- [$(date -Is)] ImportTsv $tbl <- $file"
  local t0; t0=$(date +%s)
  # NOTE (2026-12-24): on this cluster ImportTsv via YARN fails with HBase's bundled Hadoop 3.2.4 / protobuf
  # vs cluster Hadoop 3.3.6 MRAppMaster ClassCastException. Local-mode mapreduce works reliably (ops/steps/36,37).
  # HBase was actually loaded by lead using this local-mode variant; this script is kept for reproducibility.
  timeout 900 $HB org.apache.hadoop.hbase.mapreduce.ImportTsv \
      -Dmapreduce.framework.name=local \
      -Dimporttsv.columns="$cols" \
      -Dimporttsv.skip.bad.lines=false \
      "$tbl" "$file" > "$LOG/import_${name}.log" 2>&1
  local rc=$?
  echo "   rc=$rc elapsed=$(( $(date +%s) - t0 ))s"
  grep -E 'Job Finished|completed successfully|ImportTsv|Exception|ERROR|Error|FAILED|bad lines|Bad lines' "$LOG/import_${name}.log" | tail -4 | cut -c1-220
  return $rc
}

# smallest first as smoke test
if import_one "cpw:street_daily" "/cpw/hbase/street_daily.tsv" "HBASE_ROW_KEY,v:veh_day,v:chg_day,v:energy_kwh,v:load_peak,v:load_avg,v:piles,v:street,v:xzq_name"; then
  import_one "cpw:grid_latest" "/cpw/hbase/grid_latest.tsv" "HBASE_ROW_KEY,v:veh,v:chg,v:charge_load,v:station_load,v:pile_cnt,v:xzq_name,v:jd_name,v:lon,v:lat"
  import_one "cpw:street_15min" "/cpw/hbase/street_15min.tsv" "HBASE_ROW_KEY,v:veh,v:chg,v:load,v:station_load,v:pv,v:pile_cnt,v:occupied,v:street,v:xzq_name"
else
  echo "street_daily import failed; skipping remaining imports"
fi

echo "== [$(date -Is)] counts =="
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
echo "-- street_15min sample JSON:"
curl -s -m 10 -H 'Accept: application/json' 'http://192.168.0.168:8085/cpw:street_15min/S001%7C20260907%7C072' | head -c 1400; echo
echo "-- grid_latest sample JSON:"
curl -s -m 10 -H 'Accept: application/json' 'http://192.168.0.168:8085/cpw:grid_latest/76_4' | head -c 900; echo
echo "== [$(date -Is)] done =="
