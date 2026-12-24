#!/usr/bin/env bash
source /etc/profile.d/bd-env.sh
B="timeout 120 /data/opt/hive/bin/beeline -u jdbc:hive2://192.168.0.168:10000/default -n root --silent=true --showHeader=true"
$B -e "select 'new7d' as t, dt, count(*) n, count(charge_load_kw) nn, sum(charge_load_kw) s from cpw_dws.dws_grid_15min_7d where grid_id='108_148' group by dt; select 'orig' as t, dt, count(*) n, count(charge_load_kw) nn, sum(charge_load_kw) s from cpw_dws.dws_grid_15min where grid_id='108_148' group by dt; select 'dwd_power' as t, dt, count(*) n, sum(charge_load) s from cpw_dwd.dwd_power_15min where grid_id='108_148' group by dt; select 'profile' as t, count(*) n from cpw_dim.dim_pile_profile where grid_id='108_148';" 2>&1 | grep -vE 'SLF4J|^$' | tail -24
