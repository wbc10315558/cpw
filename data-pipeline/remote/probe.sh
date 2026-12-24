#!/usr/bin/env bash
# Read-only environment probe (pipeline agent). No service/config changes, no secrets printed.
set +e
source /etc/profile.d/bd-env.sh 2>/dev/null
echo "== whoami / date / uptime =="
whoami; date -Is; uptime
echo "== cpu/mem/disk =="
nproc; free -g | head -2; df -h /data /tmp / 2>/dev/null | sed -n '1,6p'
echo "== data files =="
ls -la /data/src/cpw/01-数据/ 2>&1 | head -20
for k in vehicle pile power; do
  echo "-- $k"
  find /data/src/cpw/01-数据/ods/$k -maxdepth 2 -type f -printf '%p %s\n' 2>/dev/null | sort
done
echo "-- dim/hbase"
ls -la /data/src/cpw/01-数据/dim/ 2>&1
ls -la /data/src/cpw/01-数据/hbase/ 2>&1
echo "== generation log tail / procs =="
tail -6 /data/logs/generate.log 2>&1
ps -eo pid,etime,pcpu,pmem,cmd | grep -E 'build_[1-5]|verify_data|run_all' | grep -v grep
echo "== java/hadoop procs =="
JAVA_HOME=/usr/lib/jvm/java-8-openjdk-amd64 /usr/lib/jvm/java-8-openjdk-amd64/bin/jps -l 2>&1 | head -20
echo "== ports =="
ss -lnt 2>/dev/null | grep -E ':(9000|8088|9083|10000|10002|2181|16010|16030|16020|8085|3306)\b'
echo "== hdfs =="
hdfs dfs -ls / 2>&1 | head -20
hdfs dfs -ls /cpw 2>&1 | head -20
hdfs dfsadmin -report 2>&1 | grep -E 'Live datanodes|Configured Capacity|DFS Remaining|DFS Used%' | head -8
echo "== beeline databases =="
timeout 120 beeline -u 'jdbc:hive2://192.168.0.168:10000/default' -n root --silent=true --showHeader=false -e 'show databases;' 2>&1 | tail -12
echo "== hbase shell quick =="
timeout 60 /data/opt/hbase/bin/hbase shell -n <<'SHELL' 2>&1 | tail -12
list
SHELL
echo "== hbase rest processes =="
ps -eo pid,etime,cmd | grep -E 'hbase.*rest|RESTServer' | grep -v grep | head -5
curl -s -m 4 -o /dev/null -w 'rest_http=%{http_code}\n' http://192.168.0.168:8085/version 2>&1
echo "== mysql cpw_app =="
source /etc/cpw/secrets.env 2>/dev/null
MYSQL_PWD="$MYSQL_PIPE_PASSWORD" mysql -h192.168.0.168 -ucpw_pipe -N -e "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='cpw_app'; SELECT VERSION(); SELECT NOW();" 2>&1 | head -6
echo "== python env =="
python3 --version 2>&1
python3 - <<'PY' 2>&1
import importlib
for m in ('pandas','numpy','pymysql','requests'):
    try:
        mod=importlib.import_module(m); print(m, getattr(mod,'__version__','ok'))
    except Exception as e:
        print(m, 'MISSING', type(e).__name__)
PY
echo "== /data/cpw state =="
ls -la /data/cpw /data/cpw/state 2>&1 | head -30
echo "== env script =="
cat /etc/profile.d/bd-env.sh 2>&1 | head -40
