#!/usr/bin/env bash
# Convert the manually-started stack to native systemd units and enable boot start.
set -euo pipefail
source /etc/profile.d/bd-env.sh

echo "== stop manually-started daemons =="
pkill -f 'org.apache.hadoop.hbase.rest.RESTServer' 2>/dev/null || true
pkill -f 'org.apache.hive.service.server.HiveServer2' 2>/dev/null || true
pkill -f 'org.apache.hadoop.hive.metastore.HiveMetaStore' 2>/dev/null || true
sleep 2
/data/opt/hbase/bin/hbase-daemon.sh stop regionserver >/dev/null 2>&1 || true
/data/opt/hbase/bin/hbase-daemon.sh stop master >/dev/null 2>&1 || true
/data/opt/hbase/bin/hbase-daemon.sh stop zookeeper >/dev/null 2>&1 || true
sleep 2
/data/opt/hadoop/sbin/stop-yarn.sh >/dev/null 2>&1 || true
/data/opt/hadoop/sbin/stop-dfs.sh >/dev/null 2>&1 || true
# wait for java daemons to exit
for i in $(seq 1 20); do
  if ! /usr/lib/jvm/java-8-openjdk-amd64/bin/jps -l | grep -qE 'NameNode|DataNode|ResourceManager|NodeManager|HMaster|HRegionServer|HQuorumPeer|HiveMetaStore|HiveServer2|RESTServer'; then break; fi
  sleep 1
done
echo "-- remaining java --"
/usr/lib/jvm/java-8-openjdk-amd64/bin/jps -l || true

echo "== install env + units =="
install -d -m 0755 /etc/cpw
cat > /etc/cpw/services.env <<'ENV'
JAVA_HOME=/usr/lib/jvm/java-8-openjdk-amd64
HADOOP_HOME=/data/opt/hadoop
HADOOP_CONF_DIR=/data/opt/hadoop/etc/hadoop
HADOOP_LOG_DIR=/data/logs/hadoop
HADOOP_PID_DIR=/data/run/hadoop
HIVE_HOME=/data/opt/hive
HIVE_CONF_DIR=/data/opt/hive/conf
HIVE_LOG_DIR=/data/logs/hive
HBASE_HOME=/data/opt/hbase
HBASE_CONF_DIR=/data/opt/hbase/conf
HBASE_LOG_DIR=/data/logs/hbase
HBASE_PID_DIR=/data/run/hbase
HBASE_MANAGES_ZK=true
HBASE_DISABLE_HADOOP_CLASSPATH_LOOKUP=true
PATH=/usr/lib/jvm/java-8-openjdk-amd64/bin:/data/opt/hadoop/bin:/data/opt/hadoop/sbin:/data/opt/hive/bin:/data/opt/hbase/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
ENV
chmod 0644 /etc/cpw/services.env
rm -rf /tmp/cpw-systemd && mkdir -p /tmp/cpw-systemd
tar -xzf /data/src/cpw-systemd.tar.gz -C /tmp/cpw-systemd
install -m 0644 /tmp/cpw-systemd/*.service /etc/systemd/system/
systemctl daemon-reload

UNITS="cpw-hdfs-namenode cpw-hdfs-datanode cpw-hdfs-secondarynamenode cpw-yarn-resourcemanager cpw-yarn-nodemanager cpw-hbase-zookeeper cpw-hbase-master cpw-hbase-regionserver cpw-hbase-rest cpw-hive-metastore cpw-hive-server2"
systemctl enable $UNITS >/tmp/systemd-enable.log 2>&1 || { cat /tmp/systemd-enable.log; exit 1; }
systemctl reset-failed $UNITS 2>/dev/null || true

wait_port() {
  local port="$1" name="$2" n="${3:-60}"
  for i in $(seq 1 "$n"); do
    if ss -lnt | grep -q ":$port\b"; then echo "  up: $name :$port"; return 0; fi
    sleep 2
  done
  echo "  TIMEOUT: $name :$port"; return 1
}

echo "== start HDFS =="
systemctl start cpw-hdfs-namenode
wait_port 9870 namenode 40
systemctl start cpw-hdfs-datanode cpw-hdfs-secondarynamenode
wait_port 9866 datanode 40
echo "== start YARN =="
systemctl start cpw-yarn-resourcemanager
wait_port 8088 resourcemanager 40
systemctl start cpw-yarn-nodemanager
wait_port 8042 nodemanager 40
echo "== start HBase =="
systemctl start cpw-hbase-zookeeper
wait_port 2181 zookeeper 40
systemctl start cpw-hbase-master
wait_port 16010 hbase-master 60
systemctl start cpw-hbase-regionserver
wait_port 16020 hbase-regionserver 60
systemctl start cpw-hbase-rest
wait_port 8085 hbase-rest 40
echo "== start Hive =="
systemctl start cpw-hive-metastore
wait_port 9083 hive-metastore 60
systemctl start cpw-hive-server2
wait_port 10000 hiveserver2 60

echo "== unit status =="
systemctl --no-pager --plain status $UNITS | grep -E '^●|Active:|Loaded:' || true
echo "== failed units =="
systemctl --failed --no-pager || true
echo "== listeners =="
ss -lntp | grep -E ':(2181|3306|8085|8086|8088|9000|9083|9870|9866|10000|10002|16010|16020|16030)\b' | sort -k4 || true
echo "== hdfs report =="
hdfs dfsadmin -report | grep -E 'Live datanodes|DFS Used%|DFS Remaining' | head -5
echo "== hbase rest =="
curl -sS -m 5 http://192.168.0.168:8085/version/cluster; echo
echo "== jps =="
/usr/lib/jvm/java-8-openjdk-amd64/bin/jps -l || true
