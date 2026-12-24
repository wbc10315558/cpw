#!/usr/bin/env bash
set -euo pipefail
source /etc/cpw/secrets.env
export MYSQL_PWD="$MYSQL_PIPE_PASSWORD"
mysql -h192.168.0.168 -ucpw_pipe cpw_app <<'SQL'
UPDATE ads_pile_type_stats t
JOIN (SELECT pile_type, COUNT(*) AS c FROM dim_pile_info GROUP BY pile_type) x ON t.pile_type = x.pile_type
SET t.pile_count = x.c;
SQL
mysql -h192.168.0.168 -ucpw_pipe cpw_app -N -e "select sum(pile_count),sum(capacity_kw) from ads_pile_type_stats; select pile_type,pile_count,pile_share from ads_pile_type_stats order by sort_order limit 3;"
