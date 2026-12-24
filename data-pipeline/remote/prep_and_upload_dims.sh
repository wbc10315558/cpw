#!/usr/bin/env bash
# Build dim CSVs from generator dims and upload them to HDFS /cpw/dim/<name>/<name>.csv
set +e
source /etc/profile.d/bd-env.sh 2>/dev/null
PY=/data/src/cpw/runtime/python/bin/python3.10
LOG=/data/cpw/logs
mkdir -p /data/cpw/dim "$LOG"
echo "== prep_dims.py =="
$PY /data/cpw/scripts/prep_dims.py > "$LOG/prep_dims.out" 2>&1
rc=$?
echo "prep rc=$rc"
tail -25 "$LOG/prep_dims.out"
if [ "$rc" -ne 0 ]; then echo "prep_dims failed"; exit 1; fi
echo "== upload to HDFS =="
for name in dim_grid dim_district dim_street dim_pile_info dim_station_info dim_pile_profile dim_pile_type dim_operator dim_date dim_slot; do
  hdfs dfs -mkdir -p /cpw/dim/$name
  hdfs dfs -put -f /data/cpw/dim/$name/$name.csv /cpw/dim/$name/$name.csv || { echo "put failed $name"; exit 2; }
done
hdfs dfs -ls /cpw/dim | head -15
hdfs dfs -du -h /cpw/dim | tail -3
