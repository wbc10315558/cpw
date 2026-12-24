#!/usr/bin/env bash
set +e
source /etc/profile.d/bd-env.sh 2>/dev/null
B="timeout 180 beeline -u jdbc:hive2://192.168.0.168:10000/default -n root --silent=true --showHeader=true --outputformat=tsv2"
Q="SELECT g.grid_id, p.pile_cnt, p.capacity_kw, p.pile_type_cnt, st.station_cnt FROM cpw_dim.dim_grid g LEFT JOIN (SELECT grid_id, COUNT(*) AS pile_cnt, SUM(rated_power_kw) AS capacity_kw, COUNT(DISTINCT pile_type) AS pile_type_cnt FROM cpw_dim.dim_pile_info GROUP BY grid_id) p ON g.grid_id=p.grid_id LEFT JOIN (SELECT grid_id, COUNT(*) AS station_cnt FROM cpw_dim.dim_station_info GROUP BY grid_id) st ON g.grid_id=st.grid_id WHERE p.capacity_kw > 0 LIMIT 4"
echo "== A: default settings (vectorized + mapjoin) =="
$B -e "set hive.vectorized.execution.enabled=true; set hive.auto.convert.join=true; $Q" 2>&1 | grep -vE 'SLF4J|^$' | tail -6
echo "== B: vectorized off =="
$B -e "set hive.vectorized.execution.enabled=false; set hive.vectorized.execution.reduce.enabled=false; set hive.auto.convert.join=true; $Q" 2>&1 | grep -vE 'SLF4J|^$' | tail -6
echo "== C: mapjoin off =="
$B -e "set hive.auto.convert.join=false; $Q" 2>&1 | grep -vE 'SLF4J|^$' | tail -6
echo "== D: p subquery alone =="
$B -e "SELECT grid_id, COUNT(*) AS pile_cnt, SUM(rated_power_kw) AS cap, COUNT(DISTINCT pile_type) AS t FROM cpw_dim.dim_pile_info GROUP BY grid_id LIMIT 4" 2>&1 | grep -vE 'SLF4J|^$' | tail -6
