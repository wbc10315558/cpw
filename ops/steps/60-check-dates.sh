#!/usr/bin/env bash
source /etc/cpw/secrets.env
export MYSQL_PWD="$MYSQL_API_PASSWORD"
mysql -h192.168.0.168 -ucpw_api cpw_app -N -e "
select 'kpi',count(distinct dt),min(dt),max(dt) from ads_kpi;
select 'district_daily',count(distinct dt),count(*) from ads_district_daily;
select 'district_15min',count(distinct dt),count(*) from ads_district_15min;
select 'street_daily',count(distinct dt),count(*) from ads_street_daily;
select 'street_15min',count(distinct dt),count(*) from ads_street_15min;
select 'snapshot',count(distinct dt),count(*) from ads_grid_snapshot;
select 'grid15',count(distinct dt),count(*) from ads_grid_15min;
select 'daily_trend',count(*),min(dt),max(dt) from ads_daily_trend;
select 'forecast',count(distinct dt),min(dt),max(dt) from ads_forecast;
select 'supply',count(*),min(dt),max(dt) from ads_supply_structure;
select 'quality',count(*),min(dt),max(dt) from ads_data_quality;
select 'piletype',count(*),min(dt),max(dt) from ads_pile_type_stats;
"
date -Is
