#!/usr/bin/env bash
set -euo pipefail
# Two accidental launches were observed. Stop all generator processes, remove
# partial output, and start exactly one clean run.
for pat in 'bash ./run_all.sh' 'build_1_grid.py' 'build_2_pile.py' 'build_3_vehicle.py' 'build_4_power.py' 'build_5_hbase.py' 'verify_data.py'; do
  pkill -TERM -f "$pat" 2>/dev/null || true
done
sleep 2
for pat in 'bash ./run_all.sh' 'build_1_grid.py' 'build_2_pile.py' 'build_3_vehicle.py' 'build_4_power.py' 'build_5_hbase.py' 'verify_data.py'; do
  pkill -KILL -f "$pat" 2>/dev/null || true
done
cd /data/src/cpw
rm -rf /data/src/cpw/01-数据 /data/logs/generate.log /data/logs/generate.pid
nohup ./run_all.sh > /data/logs/generate.log 2>&1 < /dev/null &
echo $! > /data/logs/generate.pid
sleep 3
echo "single PID=$(cat /data/logs/generate.pid)"
echo "-- running --"
ps -eo pid,ppid,etime,pcpu,pmem,cmd | grep -E 'run_all|build_[1-5]|verify_data' | grep -v grep || true
echo "-- log --"
head -12 /data/logs/generate.log
