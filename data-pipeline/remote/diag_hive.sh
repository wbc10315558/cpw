#!/usr/bin/env bash
set +e
source /etc/profile.d/bd-env.sh 2>/dev/null
echo "== hive.log ERROR lines (last 20) =="
grep -nE 'ERROR|FATAL|Exception|Caused by' /data/logs/hive/hive.log | tail -25 | cut -c1-350
echo "== hadoop logs dir =="
ls -lt /data/logs/hadoop | head -10
echo "== recent yarn/hadoop errors =="
for f in $(ls -t /data/logs/hadoop/* 2>/dev/null | head -3); do echo "-- $f"; grep -nE 'ERROR|FATAL|Exception|Caused by' "$f" | tail -10 | cut -c1-300; done
echo "== hiveserver2 out =="
cat /data/logs/hive/hiveserver2.out 2>/dev/null | tail -10
echo "== beeline log full tail =="
tail -40 /data/cpw/logs/hive/03b_dwd_power.log
