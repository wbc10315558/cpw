#!/usr/bin/env bash
source /etc/cpw/secrets.env
export MYSQL_PWD="$MYSQL_PIPE_PASSWORD"
mysql -h192.168.0.168 -ucpw_pipe cpw_app -e "select pile_type,pile_count,pile_share,capacity_kw,capacity_share from ads_pile_type_stats limit 4; select dimension,count(*) n,sum(pile_count) s from ads_supply_structure group by dimension;"
echo '-- export file --'
cat /data/cpw/export/pile_type_stats.tsv
echo '-- supply file --'
cat /data/cpw/export/supply_structure.tsv
