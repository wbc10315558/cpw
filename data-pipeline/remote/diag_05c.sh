#!/usr/bin/env bash
set +e
echo "== jobs in hive.log 0050-0075 =="
grep -oE 'job_1798096952628_00(5[0-9]|6[0-9]|7[0-5])[^ ]*' /data/logs/hive/hive.log | sort | uniq -c | tail -20
echo "== Ended Job lines 15:56-16:06 =="
grep -E '16:0[0-5]:.*(Ended Job|FAILED|KILLED|SUCCEEDED|Completed|Submitting)' /data/logs/hive/hive.log | grep -E 'job_1798096952628_00(5[0-9]|6[0-9]|7[0-5])|Ended Job' | tail -20 | cut -c1-230
echo "== recent lines with 05c / supply =="
grep -nE 'supply_structure|Stage-[0-9]+' /data/logs/hive/hive.log | tail -10 | cut -c1-230
echo "== current date =="
date -Is
echo "== apps 0050-0075 states =="
source /etc/profile.d/bd-env.sh 2>/dev/null
for n in 0052 0066 0070 0071 0072; do
  yarn application -status application_1798096952628_$n 2>/dev/null | grep -E 'Application-Id|Application-State|Final-State|Start-Time|Finish-Time|Progress|Diagnostics' | tr '\n' ' ' | cut -c1-260; echo
done
