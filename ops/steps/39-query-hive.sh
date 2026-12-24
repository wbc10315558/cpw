#!/usr/bin/env bash
source /etc/profile.d/bd-env.sh
echo '== KPI =='
timeout 90 beeline -u 'jdbc:hive2://192.168.0.168:10000/default' -n root --silent=true --showHeader=true \
  -e "select dt,land_grids,pile_grids,stations,streets,districts,piles_total,piles_normal,capacity_total_kw,capacity_normal_kw,daily_energy_kwh,avg_load_rate,vehicles_total,charging_vehicles_total,vehicle_rows,pile_rows,power_rows from cpw_dws.dws_kpi order by dt;" 2>/dev/null | tail -12
echo '== city daily =='
timeout 90 beeline -u 'jdbc:hive2://192.168.0.168:10000/default' -n root --silent=true --showHeader=true \
  -e "select dt,energy_kwh,peak_load_kw,peak_slot,avg_load_kw,load_rate,vehicle_count,charging_vehicle_count,missing_rate from cpw_dws.dws_city_daily order by dt;" 2>/dev/null | tail -12
