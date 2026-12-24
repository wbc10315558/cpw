#!/usr/bin/env bash
set +e
source /etc/profile.d/bd-env.sh 2>/dev/null
echo "== status tail =="
tail -6 /data/cpw/logs/hive/status.tsv
echo "== hive.log ERROR/FAILED last 8 =="
grep -nE 'ERROR|FAILED|Exception' /data/logs/hive/hive.log | tail -8 | cut -c1-260
echo "== recent YARN apps (all states, tail 12) =="
yarn application -list -appStates ALL 2>/dev/null | grep -E 'application_|Total number' | tail -12 | cut -c1-200
echo "== 05c log tail =="
tail -6 /data/cpw/logs/hive/05c_structure.log
echo "== batch out =="
tail -6 /data/cpw/logs/hive/batch_03b_core_rest.out
