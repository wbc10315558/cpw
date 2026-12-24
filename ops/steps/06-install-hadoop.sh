#!/usr/bin/env bash
# Hadoop 3.3.6 native pseudo-distributed install (HDFS + YARN), all on /data.
set -euo pipefail
export JAVA_HOME=/usr/lib/jvm/java-8-openjdk-amd64
HADOOP_VER=3.3.6
BASE=/data/opt/hadoop-${HADOOP_VER}
LINK=/data/opt/hadoop

echo "== hosts =="
if ! grep -qE '^192\.168\.0\.168[[:space:]]+bigdata([[:space:]]|$)' /etc/hosts; then
  sed -i '/[[:space:]]bigdata\([[:space:]]\|$\)/d' /etc/hosts || true
  echo '192.168.0.168 bigdata' >> /etc/hosts
fi
grep -E 'bigdata' /etc/hosts

echo "== extract =="
if [ ! -d "$BASE" ]; then
  tar -xzf /data/src/downloads/hadoop-${HADOOP_VER}.tar.gz -C /data/opt
fi
ln -sfn "$BASE" "$LINK"
install -d -m 0755 /data/hadoop/{tmp,hdfs/name,hdfs/data,yarn/local,yarn/logs} /data/logs/hadoop /data/run/hadoop
# root self-SSH for start-dfs.sh workers (single host)
install -d -m 0700 /root/.ssh
if [ ! -f /root/.ssh/id_ed25519 ]; then
  ssh-keygen -q -t ed25519 -N '' -f /root/.ssh/id_ed25519
fi
touch /root/.ssh/authorized_keys
chmod 0600 /root/.ssh/authorized_keys
grep -qF "$(cat /root/.ssh/id_ed25519.pub)" /root/.ssh/authorized_keys || cat /root/.ssh/id_ed25519.pub >> /root/.ssh/authorized_keys
ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o ConnectTimeout=5 root@bigdata 'echo self-ssh-ok' >/dev/null

CONF=$BASE/etc/hadoop
cat > $LINK/etc/hadoop/core-site.xml <<'XML'
<?xml version="1.0" encoding="UTF-8"?>
<configuration>
  <property><name>fs.defaultFS</name><value>hdfs://bigdata:9000</value></property>
  <property><name>hadoop.tmp.dir</name><value>/data/hadoop/tmp</value></property>
  <property><name>io.file.buffer.size</name><value>131072</value></property>
  <property><name>hadoop.http.staticuser.user</name><value>root</value></property>
  <property><name>hadoop.proxyuser.root.hosts</name><value>*</value></property>
  <property><name>hadoop.proxyuser.root.groups</name><value>*</value></property>
</configuration>
XML

cat > $LINK/etc/hadoop/hdfs-site.xml <<'XML'
<?xml version="1.0" encoding="UTF-8"?>
<configuration>
  <property><name>dfs.replication</name><value>1</value></property>
  <property><name>dfs.namenode.name.dir</name><value>file:///data/hadoop/hdfs/name</value></property>
  <property><name>dfs.datanode.data.dir</name><value>file:///data/hadoop/hdfs/data</value></property>
  <property><name>dfs.namenode.http-address</name><value>192.168.0.168:9870</value></property>
  <property><name>dfs.namenode.secondary.http-address</name><value>192.168.0.168:9868</value></property>
  <property><name>dfs.datanode.address</name><value>192.168.0.168:9866</value></property>
  <property><name>dfs.datanode.http.address</name><value>192.168.0.168:9864</value></property>
  <property><name>dfs.datanode.ipc.address</name><value>192.168.0.168:9867</value></property>
  <property><name>dfs.namenode.datanode.registration.ip-hostname-check</name><value>false</value></property>
  <property><name>dfs.webhdfs.enabled</name><value>true</value></property>
  <property><name>dfs.permissions.enabled</name><value>true</value></property>
  <property><name>dfs.namenode.handler.count</name><value>40</value></property>
</configuration>
XML

cat > $LINK/etc/hadoop/yarn-site.xml <<'XML'
<?xml version="1.0" encoding="UTF-8"?>
<configuration>
  <property><name>yarn.resourcemanager.hostname</name><value>bigdata</value></property>
  <property><name>yarn.resourcemanager.bind-host</name><value>192.168.0.168</value></property>
  <property><name>yarn.resourcemanager.address</name><value>192.168.0.168:8032</value></property>
  <property><name>yarn.resourcemanager.scheduler.address</name><value>192.168.0.168:8030</value></property>
  <property><name>yarn.resourcemanager.resource-tracker.address</name><value>192.168.0.168:8031</value></property>
  <property><name>yarn.resourcemanager.admin.address</name><value>192.168.0.168:8033</value></property>
  <property><name>yarn.resourcemanager.webapp.address</name><value>192.168.0.168:8088</value></property>
  <property><name>yarn.nodemanager.hostname</name><value>bigdata</value></property>
  <property><name>yarn.nodemanager.bind-host</name><value>192.168.0.168</value></property>
  <property><name>yarn.nodemanager.aux-services</name><value>mapreduce_shuffle</value></property>
  <property><name>yarn.nodemanager.aux-services.mapreduce_shuffle.class</name><value>org.apache.hadoop.mapred.ShuffleHandler</value></property>
  <property><name>yarn.nodemanager.address</name><value>192.168.0.168:45454</value></property>
  <property><name>yarn.nodemanager.webapp.address</name><value>192.168.0.168:8042</value></property>
  <property><name>yarn.nodemanager.local-dirs</name><value>/data/hadoop/yarn/local</value></property>
  <property><name>yarn.nodemanager.log-dirs</name><value>/data/hadoop/yarn/logs</value></property>
  <property><name>yarn.nodemanager.resource.memory-mb</name><value>24576</value></property>
  <property><name>yarn.nodemanager.resource.cpu-vcores</name><value>4</value></property>
  <property><name>yarn.scheduler.minimum-allocation-mb</name><value>512</value></property>
  <property><name>yarn.scheduler.maximum-allocation-mb</name><value>8192</value></property>
  <property><name>yarn.scheduler.minimum-allocation-vcores</name><value>1</value></property>
  <property><name>yarn.scheduler.maximum-allocation-vcores</name><value>4</value></property>
  <property><name>yarn.nodemanager.vmem-check-enabled</name><value>false</value></property>
  <property><name>yarn.nodemanager.pmem-check-enabled</name><value>false</value></property>
  <property><name>yarn.log-aggregation-enable</name><value>true</value></property>
  <property><name>yarn.log-aggregation.retain-seconds</name><value>604800</value></property>
  <property><name>yarn.nodemanager.disk-health-checker.max-disk-utilization-per-disk-percentage</name><value>92.0</value></property>
</configuration>
XML

cat > $LINK/etc/hadoop/mapred-site.xml <<'XML'
<?xml version="1.0" encoding="UTF-8"?>
<configuration>
  <property><name>mapreduce.framework.name</name><value>yarn</value></property>
  <property><name>yarn.app.mapreduce.am.env</name><value>HADOOP_MAPRED_HOME=/data/opt/hadoop-3.3.6</value></property>
  <property><name>mapreduce.map.env</name><value>HADOOP_MAPRED_HOME=/data/opt/hadoop-3.3.6</value></property>
  <property><name>mapreduce.reduce.env</name><value>HADOOP_MAPRED_HOME=/data/opt/hadoop-3.3.6</value></property>
  <property><name>mapreduce.child.java.opts</name><value>-Xmx1024m</value></property>
  <property><name>mapreduce.task.io.sort.mb</name><value>256</value></property>
  <property><name>mapreduce.map.sort.spill.percent</name><value>0.85</value></property>
</configuration>
XML

echo bigdata > $LINK/etc/hadoop/workers

cat > $LINK/etc/hadoop/hadoop-env.sh <<'ENV'
# Managed by cpw-platform; Java 8 for the Hadoop 3.3.6 / Hive 3.1.3 / HBase 2.4.18 stack.
export JAVA_HOME=/usr/lib/jvm/java-8-openjdk-amd64
export HADOOP_HOME=/data/opt/hadoop
export HADOOP_CONF_DIR=/data/opt/hadoop/etc/hadoop
export HADOOP_LOG_DIR=/data/logs/hadoop
export HADOOP_PID_DIR=/data/run/hadoop
export HADOOP_HEAPSIZE_MAX=1536
export HADOOP_NAMENODE_OPTS="-Xmx1536m"
export HADOOP_DATANODE_OPTS="-Xmx1024m"
export HADOOP_SECONDARYNAMENODE_OPTS="-Xmx512m"
export YARN_RESOURCEMANAGER_OPTS="-Xmx1024m"
export YARN_NODEMANAGER_OPTS="-Xmx1024m"
export HDFS_NAMENODE_USER=root
export HDFS_DATANODE_USER=root
export HDFS_SECONDARYNAMENODE_USER=root
export YARN_RESOURCEMANAGER_USER=root
export YARN_NODEMANAGER_USER=root
ENV

cat > /etc/profile.d/bd-env.sh <<'ENV'
export JAVA_HOME=/usr/lib/jvm/java-8-openjdk-amd64
export HADOOP_HOME=/data/opt/hadoop
export HADOOP_CONF_DIR=/data/opt/hadoop/etc/hadoop
export HIVE_HOME=/data/opt/hive
export HBASE_HOME=/data/opt/hbase
export TEZ_HOME=/data/opt/tez
export PATH=$JAVA_HOME/bin:$HADOOP_HOME/bin:$HADOOP_HOME/sbin:$HIVE_HOME/bin:$HBASE_HOME/bin:$PATH
ENV
chmod 0644 /etc/profile.d/bd-env.sh

echo "== format namenode =="
if [ ! -f /data/hadoop/hdfs/name/current/VERSION ]; then
  "$LINK/bin/hdfs" namenode -format -force -nonInteractive > /data/logs/hadoop/format.log 2>&1
fi
tail -3 /data/logs/hadoop/format.log

echo "== start hdfs =="
"$LINK/sbin/start-dfs.sh" >/tmp/start-hdfs.log 2>&1 || { cat /tmp/start-hdfs.log; exit 1; }
for i in $(seq 1 30); do
  if "$LINK/bin/hdfs" dfsadmin -report >/tmp/hdfs-report.txt 2>/dev/null && grep -q 'Live datanodes (1)' /tmp/hdfs-report.txt; then break; fi
  sleep 2
done
echo "== start yarn =="
"$LINK/sbin/start-yarn.sh" >/tmp/start-yarn.log 2>&1 || { cat /tmp/start-yarn.log; exit 1; }
sleep 5
echo "== jps =="
"$JAVA_HOME/bin/jps" -l || true
echo "== hdfs report =="
grep -E 'Live datanodes|Configured Capacity|DFS Used|NameNode|Dead datanodes' /tmp/hdfs-report.txt | head -10 || true
echo "== listening =="
ss -lntp | grep -E ':(9000|9870|9866|9864|8032|8088|8042|45454)\b' || true
echo "== logs tail =="
for f in /data/logs/hadoop/*.log; do [ -f "$f" ] || continue; echo "-- $f"; tail -3 "$f"; done
