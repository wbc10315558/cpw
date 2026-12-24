#!/usr/bin/env bash
set +e
echo "== rows with capacity>0 (first 3) =="
awk -F'\t' '$9+0>0 {print; n++} n>=3 {exit}' /data/cpw/export/grid_snapshot_base.tsv | cut -c1-260
echo "== agg where col9>0 =="
awk -F'\t' '$9+0>0 {n++; s7+=$7; s8+=$8; s10+=$10; s9+=$9} END {print "n="n" sum_pile="s7" sum_station="s8" sum_type="s10" sum_cap="s9}' /data/cpw/export/grid_snapshot_base.tsv
echo "== distinct values col7, col8, col10 =="
awk -F'\t' '{a[$7]++; b[$8]++; c[$10]++} END {for(k in a) printf "pile_cnt[%s]=%d ", k, a[k]; print ""; for(k in b) printf "st[%s]=%d ", k, b[k]; print ""; for(k in c) printf "type[%s]=%d ", k, c[k]; print ""}' /data/cpw/export/grid_snapshot_base.tsv
echo "== Hive direct sample =="
source /etc/profile.d/bd-env.sh 2>/dev/null
timeout 150 beeline -u 'jdbc:hive2://192.168.0.168:10000/default' -n root --silent=true --showHeader=true --outputformat=tsv2 -e "SELECT grid_id, pile_cnt, station_cnt, capacity_kw, pile_type_cnt, energy_kwh FROM cpw_dws.dws_grid_snapshot WHERE capacity_kw > 0 LIMIT 3" 2>&1 | grep -vE 'SLF4J|^$' | tail -5
echo "== dim_pile_info sample =="
timeout 150 beeline -u 'jdbc:hive2://192.168.0.168:10000/default' -n root --silent=true --showHeader=true --outputformat=tsv2 -e "SELECT grid_id, COUNT(*) c, SUM(rated_power_kw) cap FROM cpw_dim.dim_pile_info GROUP BY grid_id ORDER BY c DESC LIMIT 3" 2>&1 | grep -vE 'SLF4J|^$' | tail -5
