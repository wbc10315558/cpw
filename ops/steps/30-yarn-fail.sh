#!/usr/bin/env bash
source /etc/profile.d/bd-env.sh
echo '== failed apps =='
yarn application -list -appStates FAILED 2>/dev/null | tail -8
echo '== app attempt diagnostics from RM log =='
grep -E 'Application failed|FAILED|failed to launch|Exception|Error' /data/logs/hadoop/hadoop-root-resourcemanager-*.log | tail -20
echo '== latest yarn containers =='
ls -dt /data/hadoop/yarn/logs/application_* 2>/dev/null | head -3
for d in $(ls -dt /data/hadoop/yarn/logs/application_* 2>/dev/null | head -1); do
  echo "-- $d"
  find "$d" -type f | head -10
  for f in $(find "$d" -type f -name 'stderr' -o -name 'syslog' | head -3); do echo "--- $f"; tail -30 "$f"; done
done
echo '== NM log errors =='
grep -E 'ERROR|Exception|OutOfMemory|killed|Killing|failed' /data/logs/hadoop/hadoop-root-nodemanager-*.log | tail -25
