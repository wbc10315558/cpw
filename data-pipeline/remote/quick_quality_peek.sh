#!/usr/bin/env bash
set +e
source /etc/profile.d/bd-env.sh 2>/dev/null
echo "== status.tsv tail =="
tail -8 /data/cpw/logs/hive/status.tsv
echo "== dws_source_quality =="
timeout 120 beeline -u 'jdbc:hive2://192.168.0.168:10000/default' -n root --silent=true --showHeader=true --outputformat=tsv2 -e "SELECT * FROM cpw_dws.dws_source_quality ORDER BY dt;" 2>&1 | grep -vE 'SLF4J|^$' | tail -12
echo "== dws_city_daily (if ready) =="
timeout 120 beeline -u 'jdbc:hive2://192.168.0.168:10000/default' -n root --silent=true --showHeader=true --outputformat=tsv2 -e "SELECT dt, energy_kwh, peak_load_kw, peak_slot, load_rate, vehicle_count, charging_vehicle_count, missing_rate FROM cpw_dws.dws_city_daily ORDER BY dt;" 2>&1 | grep -vE 'SLF4J|^$' | tail -12
