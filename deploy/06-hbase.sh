#!/usr/bin/env bash
# 06: HBase 2.5.10-hadoop3（使用 hadoop3 二进制；不下载 2.4.18、不安装 Tez）。
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/common.sh"
need_root; need_cmd java; need_cmd curl
[[ -d "$CPW_HADOOP_HOME/etc/hadoop" ]] || die "请先运行 05-hadoop.sh（需要 $CPW_HADOOP_HOME/etc/hadoop 配置）"
fetch "$CPW_HBASE_URL" "$CPW_HBASE_TAR"

log "解压 HBase $CPW_HBASE_VERSION 到 $CPW_OPT_DIR"
[[ -d "$CPW_OPT_DIR/hbase-${CPW_HBASE_VERSION}" ]] || tar -xzf "$CPW_HBASE_TAR" -C "$CPW_OPT_DIR"
ln -sfn "$CPW_OPT_DIR/hbase-${CPW_HBASE_VERSION}" "$CPW_HBASE_HOME"
install -d -m 0755 "$CPW_DATA_ROOT/hbase/zookeeper" "$CPW_DATA_ROOT/hbase/tmp" "$CPW_DATA_ROOT/logs/hbase" "$CPW_DATA_ROOT/run/hbase"

for f in core-site.xml hdfs-site.xml yarn-site.xml mapred-site.xml; do
  cp -f "$CPW_HADOOP_HOME/etc/hadoop/$f" "$CPW_HBASE_HOME/conf/$f"
done
cat > "$CPW_HBASE_HOME/conf/hbase-site.xml" <<XML
<?xml version="1.0" encoding="UTF-8"?>
<configuration>
  <property><name>hbase.cluster.distributed</name><value>true</value></property>
  <property><name>hbase.rootdir</name><value>hdfs://${CPW_HOSTNAME}:9000/hbase</value></property>
  <property><name>hbase.tmp.dir</name><value>${CPW_DATA_ROOT}/hbase/tmp</value></property>
  <property><name>hbase.local.dir</name><value>${CPW_DATA_ROOT}/hbase/tmp/local</value></property>
  <property><name>hbase.zookeeper.quorum</name><value>${CPW_HOSTNAME}</value></property>
  <property><name>hbase.zookeeper.property.clientPort</name><value>2181</value></property>
  <property><name>hbase.zookeeper.property.dataDir</name><value>${CPW_DATA_ROOT}/hbase/zookeeper</value></property>
  <property><name>hbase.zookeeper.property.clientPortAddress</name><value>${CPW_HOST_IP}</value></property>
  <property><name>hbase.master.hostname</name><value>${CPW_HOSTNAME}</value></property>
  <property><name>hbase.master.ipc.address</name><value>${CPW_HOST_IP}</value></property>
  <property><name>hbase.master.info.port</name><value>16010</value></property>
  <property><name>hbase.master.info.bindDns</name><value>${CPW_HOSTNAME}</value></property>
  <property><name>hbase.regionserver.hostname</name><value>${CPW_HOSTNAME}</value></property>
  <property><name>hbase.regionserver.ipc.address</name><value>${CPW_HOST_IP}</value></property>
  <property><name>hbase.regionserver.info.port</name><value>16030</value></property>
  <property><name>hbase.regionserver.info.bindDns</name><value>${CPW_HOSTNAME}</value></property>
  <property><name>hbase.unsafe.stream.capability.enforce</name><value>false</value></property>
  <property><name>hbase.wal.provider</name><value>filesystem</value></property>
  <property><name>hbase.regionserver.global.memstore.size</name><value>0.35</value></property>
  <property><name>hbase.regionserver.handler.count</name><value>30</value></property>
  <property><name>hbase.client.scanner.caching</name><value>1000</value></property>
  <property><name>hbase.rpc.timeout</name><value>120000</value></property>
  <property><name>hbase.client.operation.timeout</name><value>180000</value></property>
  <property><name>hbase.client.scanner.timeout.period</name><value>120000</value></property>
  <property><name>hbase.rest.port</name><value>8085</value></property>
  <property><name>hbase.rest.host</name><value>${CPW_HOST_IP}</value></property>
</configuration>
XML
echo "$CPW_HOSTNAME" > "$CPW_HBASE_HOME/conf/regionservers"
cat > "$CPW_HBASE_HOME/conf/hbase-env.sh" <<ENV
export JAVA_HOME=${CPW_JAVA_HOME}
export HBASE_HOME=${CPW_HBASE_HOME}
export HBASE_CONF_DIR=${CPW_HBASE_HOME}/conf
export HBASE_LOG_DIR=${CPW_DATA_ROOT}/logs/hbase
export HBASE_PID_DIR=${CPW_DATA_ROOT}/run/hbase
export HBASE_MANAGES_ZK=true
export HBASE_MASTER_OPTS="-Xmx1024m"
export HBASE_REGIONSERVER_OPTS="-Xmx2048m"
export HBASE_DISABLE_HADOOP_CLASSPATH_LOOKUP=true
ENV
export JAVA_HOME="$CPW_JAVA_HOME" HADOOP_HOME="$CPW_HADOOP_HOME" HADOOP_CONF_DIR="$CPW_HADOOP_HOME/etc/hadoop" HBASE_HOME="$CPW_HBASE_HOME" HBASE_CONF_DIR="$CPW_HBASE_HOME/conf" HBASE_LOG_DIR="$CPW_DATA_ROOT/logs/hbase" HBASE_PID_DIR="$CPW_DATA_ROOT/run/hbase" HBASE_MANAGES_ZK=true HBASE_DISABLE_HADOOP_CLASSPATH_LOOKUP=true

log "HBase 版本自检:"
"$CPW_HBASE_HOME/bin/hbase" version 2>&1 | grep -E 'HBase|hadoop' | head -4 || true
# 停掉可能存在的旧手工进程，再启动本模块配置的 HBase
"$CPW_HBASE_HOME/bin/hbase-daemon.sh" --config "$CPW_HBASE_HOME/conf" stop regionserver >/dev/null 2>&1 || true
"$CPW_HBASE_HOME/bin/hbase-daemon.sh" --config "$CPW_HBASE_HOME/conf" stop master >/dev/null 2>&1 || true
"$CPW_HBASE_HOME/bin/hbase-daemon.sh" --config "$CPW_HBASE_HOME/conf" stop zookeeper >/dev/null 2>&1 || true
sleep 1
"$CPW_HBASE_HOME/bin/hbase-daemon.sh" --config "$CPW_HBASE_HOME/conf" start zookeeper || die "HBase ZooKeeper 启动失败"
for _ in $(seq 1 30); do ss -lnt | grep -q ':2181\b' && break; sleep 2; done
"$CPW_HBASE_HOME/bin/hbase-daemon.sh" --config "$CPW_HBASE_HOME/conf" start master || die "HBase Master 启动失败"
for _ in $(seq 1 40); do ss -lnt | grep -q ':16010\b' && break; sleep 2; done
"$CPW_HBASE_HOME/bin/hbase-daemon.sh" --config "$CPW_HBASE_HOME/conf" start regionserver || die "HBase RegionServer 启动失败"
for _ in $(seq 1 30); do ss -lnt | grep -q ':16030\b' && break; sleep 2; done
ss -lnt | awk '$4 ~ /:(2181|16010|16030|16020|16000)$/ {print "listen " $4}' || true
log "完成。HBase REST 由 08-systemd 的 cpw-hbase-rest.service 启动在 8085（-i 8086）；真实数据装载见 data-pipeline/README 的 HBase 章节（ImportTsv 需 -Dmapreduce.framework.name=local）。"
