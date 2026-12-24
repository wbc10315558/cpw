#!/usr/bin/env bash
set +e
source /etc/profile.d/bd-env.sh 2>/dev/null
B="timeout 180 beeline -u jdbc:hive2://192.168.0.168:10000/default -n root --silent=true --showHeader=true --outputformat=tsv2"
echo "== dws_pile_type_stats =="
$B -e "SELECT pile_type, pile_count, pile_share, capacity_kw FROM cpw_dws.dws_pile_type_stats ORDER BY sort_order LIMIT 3" 2>&1 | grep -vE 'SLF4J|^$' | tail -5
echo "== dws_city_daily =="
$B -e "SELECT dt, missing_rate, power_rows FROM cpw_dws.dws_city_daily ORDER BY dt LIMIT 3" 2>&1 | grep -vE 'SLF4J|^$' | tail -5
echo "== standalone pile type query (vec on) =="
$B -e "SELECT t.pile_type, COALESCE(p.pile_count, 0) AS pc, COALESCE(p.pile_count, 0)/tot.total_cnt AS sh, COALESCE(p.cap,0.0) AS cap FROM cpw_dim.dim_pile_type t LEFT JOIN (SELECT pile_type, COUNT(*) AS pile_count, SUM(rated_power_kw) AS cap FROM cpw_dim.dim_pile_info GROUP BY pile_type) p ON t.pile_type=p.pile_type CROSS JOIN (SELECT COUNT(*) AS total_cnt, SUM(rated_power_kw) AS total_cap FROM cpw_dim.dim_pile_info) tot ORDER BY t.sort_order LIMIT 3" 2>&1 | grep -vE 'SLF4J|^$' | tail -6
echo "== source_quality export raw =="
cat /data/cpw/export/source_quality.tsv | head -2
