#!/usr/bin/env bash
# Service-layer correction for Hive 3.1.3 vectorized-mapjoin COUNT bug in 05e.
# District static counts & vehicle/pile ratio are recomputed from authoritative dims.
set -euo pipefail
source /etc/cpw/secrets.env
export MYSQL_PWD="$MYSQL_PIPE_PASSWORD"
mysql -h192.168.0.168 -ucpw_pipe cpw_app <<'SQL'
UPDATE ads_district_daily d
JOIN (
  SELECT g.xzq_name, COUNT(*) AS pile_cnt
  FROM dim_pile_info p JOIN dim_grid g ON p.grid_id = g.grid_id
  GROUP BY g.xzq_name
) x ON d.xzq_name = x.xzq_name
JOIN (
  SELECT xzq_name, COUNT(*) AS station_cnt
  FROM dim_station_info GROUP BY xzq_name
) s ON d.xzq_name = s.xzq_name
SET d.pile_cnt = x.pile_cnt,
    d.station_cnt = s.station_cnt,
    d.vehicle_pile_ratio = CASE WHEN x.pile_cnt > 0 THEN d.vehicle_count / x.pile_cnt ELSE NULL END;
SQL
echo '== verify district =='
mysql -h192.168.0.168 -ucpw_pipe cpw_app -N -e "select sum(pile_cnt),sum(station_cnt),sum(capacity_kw),sum(energy_kwh),min(vehicle_pile_ratio),max(vehicle_pile_ratio) from ads_district_daily where dt='2026-09-07'; select xzq_name,pile_cnt,station_cnt,vehicle_pile_ratio from ads_district_daily where dt='2026-09-07' order by energy_kwh desc limit 4;"
echo '== verify grid snapshot counts =='
mysql -h192.168.0.168 -ucpw_pipe cpw_app -N -e "select sum(pile_cnt),sum(station_cnt),sum(capacity_kw),sum(energy_kwh) from ads_grid_snapshot; select grid_id,pile_cnt,station_cnt,capacity_kw,pile_type_cnt,load_rate from ads_grid_snapshot where grid_id='118_139';"
