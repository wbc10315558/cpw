#!/usr/bin/env bash
source /etc/cpw/secrets.env
export MYSQL_PWD="$MYSQL_API_PASSWORD"
echo '-- ads_kpi piles/normal by day --'
mysql -h192.168.0.168 -ucpw_api cpw_app -N -e "select dt,piles_total,piles_normal,capacity_total_kw,capacity_normal_kw from ads_kpi order by dt;"
echo '-- dim status counts --'
mysql -h192.168.0.168 -ucpw_api cpw_app -N -e "select status,count(*) from dim_pile_info group by status order by count(*) desc;"
echo '-- ads_supply_structure status --'
mysql -h192.168.0.168 -ucpw_api cpw_app -N -e "select item_key,pile_count,share from ads_supply_structure where dimension='status' order by sort_order;"
echo '-- columns in ads_grid_15min --'
mysql -h192.168.0.168 -ucpw_api cpw_app -N -e "select column_name from information_schema.columns where table_schema='cpw_app' and table_name='ads_grid_15min' order by ordinal_position;"
