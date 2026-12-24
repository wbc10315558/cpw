#!/usr/bin/env bash
source /etc/profile.d/bd-env.sh
B="timeout 90 beeline -u jdbc:hive2://192.168.0.168:10000/default -n root --silent=true --showHeader=true"
Q="select g.grid_id, p.pile_cnt, p.capacity_kw, p.pile_type_cnt, st.station_cnt from cpw_dim.dim_grid g left join (select grid_id, count(*) as pile_cnt, sum(rated_power_kw) as capacity_kw, count(distinct pile_type) as pile_type_cnt from cpw_dim.dim_pile_info group by grid_id) p on g.grid_id=p.grid_id left join (select grid_id, count(*) as station_cnt from cpw_dim.dim_station_info group by grid_id) st on g.grid_id=st.grid_id where g.grid_id='118_139';"
echo '== default vectorized =='
$B -e "set hive.vectorized.execution.enabled=true; $Q" 2>&1 | grep -vE 'SLF4J|^$' | tail -6
echo '== vectorization off =='
$B -e "set hive.vectorized.execution.enabled=false; set hive.vectorized.execution.reduce.enabled=false; $Q" 2>&1 | grep -vE 'SLF4J|^$' | tail -6
echo '== sum(1) alternative =='
$B -e "set hive.vectorized.execution.enabled=true; select g.grid_id, p.pile_cnt, p.capacity_kw, p.pile_type_cnt, st.station_cnt from cpw_dim.dim_grid g left join (select grid_id, sum(1) as pile_cnt, sum(rated_power_kw) as capacity_kw, count(distinct pile_type) as pile_type_cnt from cpw_dim.dim_pile_info group by grid_id) p on g.grid_id=p.grid_id left join (select grid_id, sum(1) as station_cnt from cpw_dim.dim_station_info group by grid_id) st on g.grid_id=st.grid_id where g.grid_id='118_139';" 2>&1 | grep -vE 'SLF4J|^$' | tail -6
