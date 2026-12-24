#!/usr/bin/env bash
set +e
source /etc/profile.d/bd-env.sh 2>/dev/null
echo "== $(date -Is) status =="
tail -5 /data/cpw/logs/hive/status.tsv
echo "== beeline procs =="
ps -eo pid,etime,pcpu,pmem,cmd | grep -E 'beeline.*sql/hive' | grep -v grep | sed -E 's/.*sql\/hive\/([^ ]+).*/\1/' | head -5
echo "== yarn apps =="
yarn application -list 2>/dev/null | grep -E 'application_|Total number' | tail -5 | cut -c1-170
echo "== hive.log tail =="
tail -6 /data/logs/hive/hive.log | cut -c1-230
echo "== 05d log / batch out =="
tail -3 /data/cpw/logs/hive/05d_grid.log
tail -4 /data/cpw/logs/hive/batch_03b_core_rest.out
tail -3 /data/cpw/logs/hive/batch_05b2_fix.out
