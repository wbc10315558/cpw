#!/usr/bin/env bash
# HBase 2.5.10 (hadoop3 binary) on HDFS 3.3.6. HBase manages its own ZooKeeper.
set -euo pipefail
source /etc/profile.d/bd-env.sh
HBASE_HOME=/data/opt/hbase
install -d -m 0755 /data/hbase/{zookeeper,tmp} /data/logs/hbase /data/run/hbase
# make the Hadoop cluster configs visible to HBase and its MapReduce tools
for f in core-site.xml hdfs-site.xml yarn-site.xml mapred-site.xml; do
  cp -f /data/opt/hadoop/etc/hadoop/$f $HBASE_HOME/conf/$f
done

cat > $HBASE_HOME/conf/hbase-site.xml <<'XML'
<?xml version="1.0" encoding="UTF-8"?>
<configuration>
  <property><name>hbase.cluster.distributed</name><value>true</value></property>
  <property><name>hbase.rootdir</name><value>hdfs://bigdata:9000/hbase</value></property>
  <property><name>hbase.tmp.dir</name><value>/data/hbase/tmp</value></property>
  <property><name>hbase.local.dir</name><value>/data/hbase/tmp/local</value></property>
  <property><name>hbase.zookeeper.quorum</name><value>bigdata</value></property>
  <property><name>hbase.zookeeper.property.clientPort</name><value>2181</value></property>
  <property><name>hbase.zookeeper.property.dataDir</name><value>/data/hbase/zookeeper</value></property>
  <property><name>hbase.zookeeper.property.clientPortAddress</name><value>192.168.0.168</value></property>
  <property><name>hbase.master.hostname</name><value>bigdata</value></property>
  <property><name>hbase.master.ipc.address</name><value>192.168.0.168</value></property>
  <property><name>hbase.master.info.port</name><value>16010</value></property>
  <property><name>hbase.master.info.bindDns</name><value>bigdata</value></property>
  <property><name>hbase.regionserver.hostname</name><value>bigdata</value></property>
  <property><name>hbase.regionserver.ipc.address</name><value>192.168.0.168</value></property>
  <property><name>hbase.regionserver.info.port</name><value>16030</value></property>
  <property><name>hbase.regionserver.info.bindDns</name><value>bigdata</value></property>
  <property><name>hbase.unsafe.stream.capability.enforce</name><value>false</value></property>
  <property><name>hbase.wal.provider</name><value>filesystem</value></property>
  <property><name>hbase.regionserver.global.memstore.size</name><value>0.35</value></property>
  <property><name>hbase.regionserver.handler.count</name><value>30</value></property>
  <property><name>hbase.client.scanner.caching</name><value>1000</value></property>
  <property><name>hbase.rpc.timeout</name><value>120000</value></property>
  <property><name>hbase.client.operation.timeout</name><value>180000</value></property>
  <property><name>hbase.client.scanner.timeout.period</name><value>120000</value></property>
  <property><name>hbase.rest.port</name><value>8085</value></property>
  <property><name>hbase.rest.host</name><value>192.168.0.168</value></property>
</configuration>
XML
echo bigdata > $HBASE_HOME/conf/regionservers

cat > $HBASE_HOME/conf/hbase-env.sh <<'ENV'
export JAVA_HOME=/usr/lib/jvm/java-8-openjdk-amd64
export HBASE_HOME=/data/opt/hbase
export HBASE_CONF_DIR=/data/opt/hbase/conf
export HBASE_LOG_DIR=/data/logs/hbase
export HBASE_PID_DIR=/data/run/hbase
export HBASE_MANAGES_ZK=true
# bin/hbase selects the collector itself for Java 8; do not add a conflicting GC flag.
export HBASE_MASTER_OPTS="-Xmx1024m"
export HBASE_REGIONSERVER_OPTS="-Xmx2048m"
export HBASE_DISABLE_HADOOP_CLASSPATH_LOOKUP=true
ENV
# Hadoop env for forked tools
export HADOOP_HOME=/data/opt/hadoop
export HADOOP_CONF_DIR=/data/opt/hadoop/etc/hadoop
export HBASE_LOG_DIR=/data/logs/hbase
export HBASE_PID_DIR=/data/run/hbase

echo "== stop any previous =="
$HBASE_HOME/bin/hbase-daemon.sh stop regionserver >/dev/null 2>&1 || true
$HBASE_HOME/bin/hbase-daemon.sh stop master >/dev/null 2>&1 || true
$HBASE_HOME/bin/hbase-daemon.sh stop zookeeper >/dev/null 2>&1 || true
sleep 1
echo "== start zookeeper =="
$HBASE_HOME/bin/hbase-daemon.sh --config $HBASE_HOME/conf start zookeeper || true
for i in $(seq 1 30); do
  if ss -lnt | grep -q ':2181\b'; then break; fi
  sleep 2
done
echo "== start master + regionserver =="
$HBASE_HOME/bin/hbase-daemon.sh --config $HBASE_HOME/conf start master || true
for i in $(seq 1 20); do
  if ss -lnt | grep -q ':16010\b'; then break; fi
  sleep 2
done
$HBASE_HOME/bin/hbase-daemon.sh --config $HBASE_HOME/conf start regionserver || true
sleep 15
echo "== jps =="
/usr/lib/jvm/java-8-openjdk-amd64/bin/jps -l | grep -E 'HMaster|HRegionServer|HQuorumPeer' || true
echo "== listening =="
ss -lntp | grep -E ':(2181|16010|16030|16020|16000)\b' || true
echo "== hbase shell status =="
timeout 60 $HBASE_HOME/bin/hbase shell -n <<'SHELL' || true
status 'simple'
list
SHELL
echo "== logs =="
for f in /data/logs/hbase/*.log; do echo "-- $f"; tail -8 "$f"; done
