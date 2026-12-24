#!/usr/bin/env bash
set +e
source /etc/profile.d/bd-env.sh 2>/dev/null
echo "== failed apps =="
yarn application -list -appStates FAILED,KILLED 2>&1 | tail -8
APP=$(yarn application -list -appStates FAILED 2>/dev/null | grep -oE 'application_[0-9]+_[0-9]+' | tail -1)
echo "APP=$APP"
if [ -n "$APP" ]; then
  echo "== app logs errors =="
  yarn logs -applicationId "$APP" 2>&1 | grep -E 'Error|Exception|Caused by|FAILED|FATAL|WARN.*(Container|Local|Disk)|No space|out of memory|Killed' | head -40
fi
echo "== hive logs dir =="
ls -lt /data/logs/hive | head -8
echo "== hadoop logs =="
ls -lt /data/logs 2>/dev/null | head -12
ls -lt /data/opt/hadoop/logs 2>/dev/null | head -8
echo "== disk =="
df -h /data / | head -5
echo "== container logs dir =="
ls -lt /data/opt/hadoop/logs/userlogs 2>/dev/null | head -5
