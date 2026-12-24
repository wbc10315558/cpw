#!/usr/bin/env bash
set +e
source /etc/profile.d/bd-env.sh 2>/dev/null
echo "== runtime python candidates =="
ls -la /data/src/cpw/runtime/python/bin 2>&1 | head -15
for P in /data/src/cpw/runtime/python/bin/python3.10 /data/src/cpw/runtime/python/bin/python3 /usr/bin/python3; do
  if [ -x "$P" ]; then
    echo "-- $P"
    $P - <<'PY' 2>&1
import sys
print(sys.version)
for m in ('pandas','numpy','pymysql'):
    try:
        mod=__import__(m); print(m, getattr(mod,'__version__','ok'))
    except Exception as e:
        print(m, 'MISSING')
PY
  fi
done
echo "== pip / network =="
which pip3 pip 2>&1
ls /data/src/cpw/00-数据构造 2>&1 | head
echo "== head of files =="
head -2 /data/src/cpw/01-数据/dim/sh_grid_500m.csv | cut -c1-300
head -2 /data/src/cpw/01-数据/hbase/street_dim.csv
head -2 /data/src/cpw/01-数据/hbase/street_15min.csv
head -2 /data/src/cpw/01-数据/hbase/street_daily.csv
head -2 /data/src/cpw/01-数据/hbase/grid_latest.csv
head -2 /data/src/cpw/01-数据/ods/pile/dt=20260901/charge_15min.csv | cut -c1-500
head -2 /data/src/cpw/01-数据/ods/power/dt=20260901/power_15min.csv
head -2 /data/src/cpw/01-数据/ods/vehicle/dt=20260901/vehicle_15min.csv
echo "== hbase rest try status =="
ls /data/opt/hbase/bin | grep -i rest
echo "== yarn apps =="
yarn application -list 2>&1 | tail -5
echo "== hive scratch/warehouse dirs =="
hdfs dfs -ls /tmp 2>&1 | head -8
hdfs dfs -ls /user 2>&1 | head
echo "== local platform python =="
ls -la /data/src/cpw/runtime/python/lib/python3.10/site-packages 2>/dev/null | head -20
