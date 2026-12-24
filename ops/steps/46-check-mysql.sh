#!/usr/bin/env bash
source /etc/cpw/secrets.env
export MYSQL_PWD="$MYSQL_PIPE_PASSWORD"
Q() { mysql -h192.168.0.168 -ucpw_pipe cpw_app -N -e "$1"; }
echo '== district latest =='
Q "select xzq_name,pile_cnt,station_cnt,capacity_kw,energy_kwh,load_rate,vehicle_pile_ratio from ads_district_daily where dt='2026-09-07' order by energy_kwh desc limit 4;"
echo '== sum district counts =='
Q "select sum(pile_cnt),sum(station_cnt),sum(capacity_kw),sum(energy_kwh) from ads_district_daily where dt='2026-09-07';"
echo '== street latest sample =='
Q "select street, pile_cnt, grid_cnt, capacity_kw, vehicle_pile_ratio from ads_street_daily where dt='2026-09-07' order by energy_kwh desc limit 4;"
echo '== sum street =='
Q "select sum(pile_cnt),sum(capacity_kw),sum(energy_kwh) from ads_street_daily where dt='2026-09-07';"
echo '== ads_kpi =='
Q "select dt,piles_total,piles_normal,capacity_total_kw,vehicles_total from ads_kpi order by dt desc limit 2;"
echo '== supply structure year =='
Q "select item_key,pile_count,share from ads_supply_structure where dimension='year' order by sort_order;"
echo '== quality recon =='
Q "select metric_key,metric_value from ads_data_quality where metric_key like 'recon_%' or metric_key like 'peak_%' or metric_key like 'outage_%';"
echo '== health =='
curl -sS -m 8 http://192.168.0.168:8000/api/v1/health
echo
