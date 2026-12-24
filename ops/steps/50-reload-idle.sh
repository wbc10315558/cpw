#!/usr/bin/env bash
# Recompute idle score with the revised formula, reload MySQL, reapply service-layer count corrections.
set -euo pipefail
PY=/data/src/cpw/runtime/python/bin/python3.10
echo "== score_and_format (new idle formula) =="
$PY /data/cpw/scripts/score_and_format.py > /data/cpw/logs/py/score_and_format.out 2>&1
echo "score_rc=$?"
$PY - <<'PY'
import json
s=json.load(open('/data/cpw/out/score_stats.json'))
print('idle dist', s['idle_score'])
print('top_idle', [(x['grid_id'], round(x['idle_score'],2), x['load_rate'], x['avg_daily_traffic'], x['capacity_kw']) for x in s['top_idle']])
print('top_potential', [(x['grid_id'], round(x['gap_score'],2), x['avg_daily_traffic']) for x in s['top_potential'][:5]])
PY
echo "== load mysql =="
$PY /data/cpw/scripts/load_mysql.py > /data/cpw/logs/load_mysql.out 2>&1
echo "load_rc=$?"
tail -3 /data/cpw/logs/load_mysql.out
source /etc/cpw/secrets.env
export MYSQL_PWD="$MYSQL_PIPE_PASSWORD"
echo "== reapply district counts =="
mysql -h192.168.0.168 -ucpw_pipe cpw_app <<'SQL'
UPDATE ads_district_daily d
JOIN (SELECT g.xzq_name, COUNT(*) AS pile_cnt FROM dim_pile_info p JOIN dim_grid g ON p.grid_id=g.grid_id GROUP BY g.xzq_name) x ON d.xzq_name=x.xzq_name
JOIN (SELECT xzq_name, COUNT(*) AS station_cnt FROM dim_station_info GROUP BY xzq_name) s ON d.xzq_name=s.xzq_name
SET d.pile_cnt=x.pile_cnt, d.station_cnt=s.station_cnt,
    d.vehicle_pile_ratio=CASE WHEN x.pile_cnt>0 THEN d.vehicle_count/x.pile_cnt ELSE NULL END;
UPDATE ads_pile_type_stats t JOIN (SELECT pile_type, COUNT(*) AS c FROM dim_pile_info GROUP BY pile_type) x ON t.pile_type=x.pile_type SET t.pile_count=x.c;
SQL
echo "== verify =="
mysql -h192.168.0.168 -ucpw_pipe cpw_app -N -e "select 'district',sum(pile_cnt),sum(station_cnt),sum(capacity_kw) from ads_district_daily where dt='2026-09-07'; select 'piletypes',sum(pile_count),sum(capacity_kw) from ads_pile_type_stats; select 'snapshot',sum(pile_cnt),sum(station_cnt),sum(capacity_kw),count(*) from ads_grid_snapshot; select 'idle top',grid_id,round(idle_score,2),capacity_kw from ads_grid_snapshot where idle_score is not null order by idle_score desc,load_rate asc,grid_id asc limit 5;"
echo "== restart web =="
systemctl restart cpw-web
sleep 3
curl -sS -m 8 http://192.168.0.168:8000/api/v1/health; echo
