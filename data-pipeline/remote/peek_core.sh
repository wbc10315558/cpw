#!/usr/bin/env bash
set +e
source /etc/profile.d/bd-env.sh 2>/dev/null
B="beeline -u jdbc:hive2://192.168.0.168:10000/default -n root --silent=true --showHeader=true --outputformat=tsv2"
for q in \
 "SELECT 'city15', COUNT(*) FROM cpw_dws.dws_city_15min" \
 "SELECT 'dimcounts', COUNT(*) FROM cpw_dws.tmp_dim_counts" \
 "SELECT 'dim_date', COUNT(*) FROM cpw_dim.dim_date" \
 "SELECT 'dim_pile', COUNT(*) FROM cpw_dim.dim_pile_info" \
 "SELECT 'city_daily', COUNT(*) FROM cpw_dws.dws_city_daily" \
 "SELECT 'kpi', COUNT(*) FROM cpw_dws.dws_kpi" \
 ; do
  echo "-- $q"
  timeout 120 $B -e "$q" 2>&1 | grep -vE 'SLF4J|^$' | tail -3
done
echo "-- tmp_dim_counts row"
timeout 120 $B -e "SELECT * FROM cpw_dws.tmp_dim_counts LIMIT 2" 2>&1 | grep -vE 'SLF4J|^$' | tail -3
echo "-- city_daily sample"
timeout 120 $B -e "SELECT dt, energy_kwh, peak_load_kw, peak_slot, load_rate, vehicle_count FROM cpw_dws.dws_city_daily LIMIT 8" 2>&1 | grep -vE 'SLF4J|^$' | tail -9
echo "-- status tail"
tail -4 /data/cpw/logs/hive/status.tsv
