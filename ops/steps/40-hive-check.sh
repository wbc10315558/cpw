#!/usr/bin/env bash
source /etc/profile.d/bd-env.sh
B="timeout 90 beeline -u jdbc:hive2://192.168.0.168:10000/default -n root --silent=true --showHeader=true"
echo '== tables cpw_dws =='
$B -e 'show tables in cpw_dws;' 2>&1 | grep -vE 'SLF4J|^$' | tail -20
echo '== counts =='
$B -e 'select count(*) as kpi_rows from cpw_dws.dws_kpi;' 2>&1 | grep -vE 'SLF4J|^$' | tail -8
$B -e 'describe cpw_dws.dws_kpi;' 2>&1 | grep -vE 'SLF4J|^$' | tail -25
echo '== kpi rows =='
$B -e 'select * from cpw_dws.dws_kpi limit 3;' 2>&1 | grep -vE 'SLF4J|^$' | tail -12
echo '== city daily count =='
$B -e 'select count(*) from cpw_dws.dws_city_daily;' 2>&1 | grep -vE 'SLF4J|^$' | tail -8
echo '== process =='
tail -5 /data/cpw/logs/hive/status.tsv
