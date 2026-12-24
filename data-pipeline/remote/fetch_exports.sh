#!/usr/bin/env bash
# Fetch Hive export directories (TSV) from HDFS to /data/cpw/export/<name>.tsv via getmerge.
set +e
source /etc/profile.d/bd-env.sh 2>/dev/null
mkdir -p /data/cpw/export
LOG=/data/cpw/logs/fetch_exports.out
: > "$LOG"
NAMES="kpi daily_trend city_15min district_daily district_15min pile_type_stats supply_structure grid_snapshot_base grid_15min source_quality recon_hist power_checks pile_checks outage_slots street_15min street_daily forecast_input table_counts"
for n in $NAMES; do
  out="/data/cpw/export/$n.tsv"
  hdfs dfs -getmerge "/cpw/export/exp_$n" "$out" > /dev/null 2>>"$LOG"
  rc=$?
  lines=$(wc -l < "$out" 2>/dev/null)
  bytes=$(stat -c %s "$out" 2>/dev/null)
  echo -e "$n\trc=$rc\tlines=$lines\tbytes=$bytes" | tee -a "$LOG"
done
echo "== export dir sizes =="
hdfs dfs -du -h /cpw/export 2>/dev/null | tail -20
