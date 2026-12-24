#!/usr/bin/env bash
source /etc/profile.d/bd-env.sh
B="timeout 90 beeline -u jdbc:hive2://192.168.0.168:10000/default -n root --silent=true --showHeader=true"
echo '== dim pile for 118_139 =='
$B -e "select grid_id, count(*) as pile_cnt, sum(rated_power_kw) as cap, count(distinct pile_type) as types from cpw_dim.dim_pile_info where grid_id='118_139' group by grid_id;" 2>&1 | grep -vE 'SLF4J|^$' | tail -6
echo '== dws snapshot row =='
$B -e "select dt,grid_id,pile_cnt,station_cnt,capacity_kw,pile_type_cnt,energy_kwh,load_rate from cpw_dws.dws_grid_snapshot where grid_id='118_139';" 2>&1 | grep -vE 'SLF4J|^$' | tail -6
echo '== dim station count for 118_139 =='
$B -e "select count(*) as st from cpw_dim.dim_station_info where grid_id='118_139';" 2>&1 | grep -vE 'SLF4J|^$' | tail -6
