#!/usr/bin/env bash
set +e
source /etc/cpw/secrets.env 2>/dev/null
M="mysql -h192.168.0.168 -ucpw_pipe -D cpw_app --default-character-set=utf8mb4 -t"
export MYSQL_PWD="$MYSQL_PIPE_PASSWORD"
echo "== ads_pile_type_stats =="
$M -e "SELECT pile_type, pile_count, pile_share, capacity_kw, capacity_share FROM ads_pile_type_stats ORDER BY sort_order LIMIT 4" 2>&1 | tail -9
echo "== export pile_type_stats =="
head -3 /data/cpw/export/pile_type_stats.tsv
echo "== ads_kpi =="
$M -e "SELECT dt, power_rows, pile_rows, vehicle_rows, daily_energy_kwh FROM ads_kpi ORDER BY dt" 2>&1 | tail -10
echo "== ads_daily_trend =="
$M -e "SELECT dt, missing_rate FROM ads_daily_trend ORDER BY dt" 2>&1 | tail -10
echo "== ads_district_daily 嘉定 =="
$M -e "SELECT dt, xzq_name, grid_cnt, street_cnt, pile_cnt, station_cnt, capacity_kw, energy_kwh, vehicle_count FROM ads_district_daily WHERE xzq_name='嘉定区' ORDER BY dt LIMIT 3" 2>&1 | tail -7
echo "== ads_street_daily S001 =="
$M -e "SELECT dt, street_code, pile_cnt, energy_kwh, load_rate, vehicle_count FROM ads_street_daily WHERE street_code='S001' ORDER BY dt LIMIT 3" 2>&1 | tail -7
echo "== street energy sum vs city =="
$M -e "SELECT s.dt, ROUND(SUM(s.energy_kwh),3) street_sum, ROUND(k.daily_energy_kwh,3) city, ROUND(SUM(s.energy_kwh)-k.daily_energy_kwh,3) diff FROM ads_street_daily s JOIN ads_kpi k ON s.dt=k.dt GROUP BY s.dt, k.daily_energy_kwh ORDER BY s.dt" 2>&1 | tail -10
echo "== ads_grid_snapshot sample =="
$M -e "SELECT grid_id, pile_cnt, station_cnt, capacity_kw, pile_type_cnt, gap_score, idle_score, gap_rank, idle_rank FROM ads_grid_snapshot WHERE grid_id IN ('118_139','100_51','105_138')" 2>&1 | tail -7
echo "== score_meta =="
cat /data/cpw/state/score_meta.json | head -24
