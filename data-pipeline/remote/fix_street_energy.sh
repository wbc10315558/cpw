#!/usr/bin/env bash
# Lead-approved correction (A): set ads_street_daily.energy_kwh to unrounded SUM(ads_street_15min.charge_load_kw)*0.25
# and recompute load_rate, so SUM(street)=SUM(district)=city exactly. HBase/CSV export kept as rounded 0.1 baseline.
set +e
source /etc/cpw/secrets.env 2>/dev/null
M="mysql -h192.168.0.168 -ucpw_pipe -D cpw_app --default-character-set=utf8mb4 -N"
export MYSQL_PWD="$MYSQL_PIPE_PASSWORD"
echo "== before (rounded Hive street_daily) =="
$M -e "SELECT s.dt, ROUND(SUM(s.energy_kwh),3), ROUND(SUM(s.energy_kwh)-MAX(k.daily_energy_kwh),3) FROM ads_street_daily s JOIN ads_kpi k ON s.dt=k.dt GROUP BY s.dt ORDER BY s.dt" 2>&1
echo "== UPDATE =="
$M -e "UPDATE ads_street_daily s JOIN (SELECT dt, street_code, SUM(charge_load_kw)*0.25 AS e FROM ads_street_15min GROUP BY dt, street_code) t ON s.dt=t.dt AND s.street_code=t.street_code SET s.energy_kwh=t.e, s.load_rate=CASE WHEN s.capacity_kw>0 THEN t.e/(s.capacity_kw*24) ELSE NULL END" 2>&1
echo "update_rc=$?"
echo "== after: street vs district vs city =="
$M -e "SELECT s.dt, ROUND(SUM(s.energy_kwh),6) street_sum, ROUND(d.dsum,6) district_sum, ROUND(k.daily_energy_kwh,2) city, ROUND(SUM(s.energy_kwh)-k.daily_energy_kwh,9) street_minus_city, ROUND(d.dsum-k.daily_energy_kwh,9) district_minus_city FROM ads_street_daily s JOIN ads_kpi k ON s.dt=k.dt JOIN (SELECT dt, SUM(energy_kwh) dsum FROM ads_district_daily GROUP BY dt) d ON s.dt=d.dt GROUP BY s.dt,d.dsum,k.daily_energy_kwh ORDER BY s.dt" 2>&1
echo "== load_rate formula mismatches =="
$M -e "SELECT SUM(CASE WHEN capacity_kw>0 AND ABS(load_rate - energy_kwh/(capacity_kw*24))>1e-9 THEN 1 ELSE 0 END) bad_rate, SUM(CASE WHEN capacity_kw=0 AND load_rate IS NOT NULL THEN 1 ELSE 0 END) bad_null, COUNT(*) n FROM ads_street_daily" 2>&1
echo "== sample changed rows =="
$M -e "SELECT dt, street_code, ROUND(energy_kwh,4) e, ROUND(load_rate,10) r FROM ads_street_daily WHERE street_code IN ('S001','S050','S226') AND dt='2026-09-07'" 2>&1
echo "== restart cpw-web (cache clear) =="
systemctl list-units 'cpw-*' --no-pager 2>/dev/null | grep -E 'cpw-web|cpw-api' | head -4
systemctl restart cpw-web 2>&1; echo "restart_rc=$?"
sleep 2
systemctl is-active cpw-web 2>&1
curl -s -m 5 -o /dev/null -w 'health_http=%{http_code}\n' http://192.168.0.168:8000/api/v1/health
