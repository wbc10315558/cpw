#!/usr/bin/env bash
# Load street_daily and street_15min via local-mode ImportTsv (grid_latest already loaded).
set -o pipefail
source /etc/profile.d/bd-env.sh
run_import() {
  local table="$1" file="$2" columns="$3" log="/data/cpw/logs/hbase_import_${1//:/_}.log"
  rm -f "$log"
  echo "== import $table =="
  timeout 300 hbase org.apache.hadoop.hbase.mapreduce.ImportTsv \
    -Dmapreduce.framework.name=local \
    -Dimporttsv.separator=$'\t' \
    -Dimporttsv.columns="$columns" \
    "$table" "/cpw/hbase/input/$file" > "$log" 2>&1
  local rc=$?
  echo "rc=$rc"
  grep -E 'Map input records|Map output records|Bad Lines|Job .* completed|Exception|ERROR' "$log" | tail -8
  echo "count $table:"
  echo "count '$table', INTERVAL => 100000" | timeout 120 hbase shell -n 2>/dev/null | grep -E 'row\(s\)|Took' | tail -3
}
run_import cpw:street_daily street_daily.tsv 'HBASE_ROW_KEY,v:veh_day,v:chg_day,v:energy_kwh,v:load_peak,v:load_avg,v:piles,v:street,v:xzq_name'
run_import cpw:street_15min street_15min.tsv 'HBASE_ROW_KEY,v:veh,v:chg,v:load,v:station_load,v:pv,v:pile_cnt,v:occupied,v:street,v:xzq_name'
echo "== REST probe =="
curl -sS -m 8 -i http://192.168.0.168:8085/cpw:grid_latest/118_139 | head -20
