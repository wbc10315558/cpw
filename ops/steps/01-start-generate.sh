#!/usr/bin/env bash
set -euo pipefail
cd /data/src/cpw
chmod 0755 run_all.sh check_env.sh
# generation may already be running; do not start a duplicate
if [ -f /data/logs/generate.pid ] && kill -0 "$(cat /data/logs/generate.pid)" 2>/dev/null; then
  echo "already running pid=$(cat /data/logs/generate.pid)"
else
  rm -f /data/logs/generate.log /data/logs/generate.pid
  nohup ./run_all.sh > /data/logs/generate.log 2>&1 < /dev/null &
  echo $! > /data/logs/generate.pid
  sleep 3
fi
echo "PID=$(cat /data/logs/generate.pid 2>/dev/null || true)"
echo "-- generate.log --"
head -20 /data/logs/generate.log 2>/dev/null || true
echo "-- process --"
ps -eo pid,ppid,etime,pcpu,pmem,cmd | grep -E 'run_all|build_[1-5]|verify_data' | grep -v grep || true
