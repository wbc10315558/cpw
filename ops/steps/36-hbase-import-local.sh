#!/usr/bin/env bash
# ImportTsv in local MR mode: avoids YARN MRAppMaster classpath mixing HBase's protobuf with HDFS 3.3.6 jars.
set -o pipefail
source /etc/profile.d/bd-env.sh
LOG=/data/cpw/logs/hbase_import_grid_local.log
rm -f "$LOG"
timeout 240 hbase org.apache.hadoop.hbase.mapreduce.ImportTsv \
  -Dmapreduce.framework.name=local \
  -Dimporttsv.separator=$'\t' \
  -Dimporttsv.columns='HBASE_ROW_KEY,v:veh,v:chg,v:charge_load,v:station_load,v:pile_cnt,v:xzq_name,v:jd_name,v:lon,v:lat' \
  cpw:grid_latest /cpw/hbase/input/grid_latest.tsv > "$LOG" 2>&1
rc=$?
echo "import_rc=$rc"
grep -E 'ImportTsv|Submitted|Running job|Job .* completed|Map input records|Map output records|Bad lines|ERROR|Exception|Caused by|Finished|Elapsed|rows' "$LOG" | tail -20
echo '-- log tail --'
tail -10 "$LOG"
echo '-- count --'
echo "count 'cpw:grid_latest', INTERVAL => 100000" | timeout 90 hbase shell -n 2>/dev/null | grep -E 'Current count|row\(s\)|Took' | tail -5
