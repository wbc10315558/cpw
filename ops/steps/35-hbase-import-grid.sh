#!/usr/bin/env bash
# ImportTsv load for cpw:grid_latest (smallest table) as a canary.
set -o pipefail
source /etc/profile.d/bd-env.sh
LOG=/data/cpw/logs/hbase_import_grid_latest.log
rm -f "$LOG"
timeout 300 hbase org.apache.hadoop.hbase.mapreduce.ImportTsv \
  -Dimporttsv.separator=$'\t' \
  -Dimporttsv.columns='HBASE_ROW_KEY,v:veh,v:chg,v:charge_load,v:station_load,v:pile_cnt,v:xzq_name,v:jd_name,v:lon,v:lat' \
  cpw:grid_latest /cpw/hbase/input/grid_latest.tsv > "$LOG" 2>&1
rc=$?
echo "import_rc=$rc"
grep -E 'ImportTsv|Submitted|Running job|Job .* completed|Map input records|Map output records|Bad lines|ERROR|Exception|Caused by|Finished|Elapsed' "$LOG" | tail -25
echo '-- log tail --'
tail -15 "$LOG"
echo '-- count --'
echo "count 'cpw:grid_latest', INTERVAL => 100000" | timeout 90 hbase shell -n 2>/dev/null | grep -E 'Current count|row\(s\)|Took' | tail -5
