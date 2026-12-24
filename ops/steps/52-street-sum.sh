#!/usr/bin/env bash
source /etc/cpw/secrets.env
export MYSQL_PWD="$MYSQL_PIPE_PASSWORD"
echo '-- street sums --'
mysql -h192.168.0.168 -ucpw_pipe cpw_app -N -e "select dt,round(sum(energy_kwh),2) from ads_street_daily group by dt order by dt; select round(sum(energy_kwh),2) from ads_district_daily where dt='2026-09-07'; select round(sum(energy_kwh),2) from ads_grid_snapshot;"
echo '-- state --'
ls -lh /data/cpw/state
echo '-- reports --'
ls -lh /data/cpw/reports 2>/dev/null
echo '-- newest scripts/docs --'
ls -lt /data/cpw/scripts/*.py /data/cpw/reports/*.md 2>/dev/null | head -6
