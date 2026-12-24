#!/usr/bin/env bash
# 07: Hive 3.1.3（MR 引擎）+ MySQL 8 metastore。对齐 Guava 27、使用 MySQL Connector/J 8.0.33，不启用 Tez。
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/common.sh"
need_root; need_cmd java; need_cmd mysql; need_cmd curl
load_secrets
[[ -d "$CPW_HADOOP_HOME/etc/hadoop" ]] || die "请先运行 05-hadoop.sh"
fetch "$CPW_HIVE_URL" "$CPW_HIVE_TAR"
fetch "$CPW_MYSQL_CONNECTOR_URL" "$CPW_MYSQL_CONNECTOR_JAR"
log "解压 Hive $CPW_HIVE_VERSION 到 $CPW_OPT_DIR"
[[ -d "$CPW_OPT_DIR/apache-hive-${CPW_HIVE_VERSION}-bin" ]] || tar -xzf "$CPW_HIVE_TAR" -C "$CPW_OPT_DIR"
ln -sfn "$CPW_OPT_DIR/apache-hive-${CPW_HIVE_VERSION}-bin" "$CPW_HIVE_HOME"
install -d -m 0755 "$CPW_DATA_ROOT/logs/hive" "$CPW_DATA_ROOT/run/hive" "$CPW_DATA_ROOT/hive/tmp" "$CPW_DATA_ROOT/hive/resources" "$CPW_DATA_ROOT/cpw/state"

# Hive 3.1.3 自带 Guava 19 与 Hadoop 3.3.6 的 Guava 27 冲突；替换为 Hadoop 自带的 guava-27。
if [[ -f "$CPW_HIVE_HOME/lib/guava-19.0.jar" && ! -f "$CPW_HIVE_HOME/lib/guava-19.0.jar.disabled" ]]; then
  cp -f "$CPW_HADOOP_HOME/share/hadoop/common/lib/guava-27.0-jre.jar" "$CPW_HIVE_HOME/lib/guava-27.0-jre.jar"
  mv "$CPW_HIVE_HOME/lib/guava-19.0.jar" "$CPW_HIVE_HOME/lib/guava-19.0.jar.disabled"
fi
cp -f "$CPW_MYSQL_CONNECTOR_JAR" "$CPW_HIVE_HOME/lib/mysql-connector-j-${CPW_MYSQL_CONNECTOR_VERSION}.jar"
for f in core-site.xml hdfs-site.xml yarn-site.xml mapred-site.xml; do
  cp -f "$CPW_HADOOP_HOME/etc/hadoop/$f" "$CPW_HIVE_HOME/conf/$f"
done

mysql --protocol=socket -uroot -e "ALTER DATABASE hive_metastore CHARACTER SET latin1 COLLATE latin1_bin;" || die "无法调整 hive_metastore 字符集（请确认 04-mysql 已执行且本地 root socket 可登录）"
cat > "$CPW_HIVE_HOME/conf/hive-site.xml" <<XML
<?xml version="1.0" encoding="UTF-8"?>
<configuration>
  <property><name>javax.jdo.option.ConnectionURL</name><value>jdbc:mysql://${CPW_HOST_IP}:3306/hive_metastore?useSSL=false&amp;allowPublicKeyRetrieval=true&amp;serverTimezone=Asia/Shanghai&amp;characterEncoding=UTF-8</value></property>
  <property><name>javax.jdo.option.ConnectionDriverName</name><value>com.mysql.cj.jdbc.Driver</value></property>
  <property><name>javax.jdo.option.ConnectionUserName</name><value>hive</value></property>
  <property><name>javax.jdo.option.ConnectionPassword</name><value>${MYSQL_HIVE_PASSWORD}</value></property>
  <property><name>hive.metastore.uris</name><value>thrift://${CPW_HOST_IP}:9083</value></property>
  <property><name>hive.metastore.warehouse.dir</name><value>/cpw/warehouse</value></property>
  <property><name>hive.metastore.schema.verification</name><value>false</value></property>
  <property><name>hive.metastore.event.db.notification.api.auth</name><value>false</value></property>
  <property><name>hive.server2.thrift.bind.host</name><value>${CPW_HOST_IP}</value></property>
  <property><name>hive.server2.thrift.port</name><value>10000</value></property>
  <property><name>hive.server2.enable.doAs</name><value>false</value></property>
  <property><name>hive.server2.authentication</name><value>NONE</value></property>
  <property><name>hive.server2.webui.host</name><value>${CPW_HOST_IP}</value></property>
  <property><name>hive.server2.webui.port</name><value>10002</value></property>
  <property><name>hive.execution.engine</name><value>mr</value></property>
  <property><name>hive.exec.scratchdir</name><value>/tmp/hive</value></property>
  <property><name>hive.exec.local.scratchdir</name><value>${CPW_DATA_ROOT}/hive/tmp</value></property>
  <property><name>hive.downloaded.resources.dir</name><value>${CPW_DATA_ROOT}/hive/resources</value></property>
  <property><name>hive.querylog.location</name><value>${CPW_DATA_ROOT}/logs/hive</value></property>
  <property><name>hive.exec.dynamic.partition</name><value>true</value></property>
  <property><name>hive.exec.dynamic.partition.mode</name><value>nonstrict</value></property>
  <property><name>hive.exec.max.dynamic.partitions</name><value>1000</value></property>
  <property><name>hive.exec.max.dynamic.partitions.pernode</name><value>1000</value></property>
  <property><name>hive.exec.max.created.files</name><value>10000</value></property>
  <property><name>hive.exec.reducers.bytes.per.reducer</name><value>268435456</value></property>
  <property><name>hive.exec.reducers.max</name><value>4</value></property>
  <property><name>hive.mapred.reduce.tasks.speculative.execution</name><value>false</value></property>
  <property><name>hive.mapreduce.input.files2memory</name><value>false</value></property>
  <property><name>hive.vectorized.execution.enabled</name><value>true</value></property>
  <property><name>hive.vectorized.execution.reduce.enabled</name><value>true</value></property>
  <property><name>hive.compute.query.using.stats</name><value>false</value></property>
  <property><name>hive.stats.fetch.column.stats</name><value>false</value></property>
  <property><name>hive.stats.autogather</name><value>false</value></property>
  <property><name>hive.auto.convert.join</name><value>true</value></property>
  <property><name>hive.auto.convert.join.noconditionaltask.size</name><value>67108864</value></property>
  <property><name>hive.exec.parallel</name><value>false</value></property>
  <property><name>hive.support.concurrency</name><value>false</value></property>
  <property><name>hive.server2.session.check.interval</name><value>60000</value></property>
  <property><name>hive.server2.idle.session.timeout</name><value>28800000</value></property>
  <property><name>hive.server2.idle.operation.timeout</name><value>3600000</value></property>
  <property><name>hive.query.timeout.seconds</name><value>1800</value></property>
  <property><name>hive.metastore.client.socket.timeout</name><value>600</value></property>
  <property><name>hive.exec.submitviachild</name><value>false</value></property>
</configuration>
XML
cat > "$CPW_HIVE_HOME/conf/hive-env.sh" <<ENV
export JAVA_HOME=${CPW_JAVA_HOME}
export HADOOP_HOME=${CPW_HADOOP_HOME}
export HADOOP_CONF_DIR=${CPW_HADOOP_HOME}/etc/hadoop
export HIVE_HOME=${CPW_HIVE_HOME}
export HIVE_CONF_DIR=${CPW_HIVE_HOME}/conf
export HIVE_LOG_DIR=${CPW_DATA_ROOT}/logs/hive
export HADOOP_CLIENT_OPTS="-Xmx2048m"
export HADOOP_HEAPSIZE=2048
ENV
if [[ -f "$CPW_HIVE_HOME/conf/hive-log4j2.properties.template" ]]; then
  sed -e "s#^property.hive.log.dir = .*#property.hive.log.dir = ${CPW_DATA_ROOT}/logs/hive#" \
      -e 's#^property.hive.log.level = .*#property.hive.log.level = INFO#' \
      "$CPW_HIVE_HOME/conf/hive-log4j2.properties.template" > "$CPW_HIVE_HOME/conf/hive-log4j2.properties"
fi
export JAVA_HOME="$CPW_JAVA_HOME" HADOOP_HOME="$CPW_HADOOP_HOME" HADOOP_CONF_DIR="$CPW_HADOOP_HOME/etc/hadoop" HIVE_HOME="$CPW_HIVE_HOME" HIVE_CONF_DIR="$CPW_HIVE_HOME/conf" HIVE_LOG_DIR="$CPW_DATA_ROOT/logs/hive" HADOOP_CLIENT_OPTS="-Xmx2048m" HADOOP_HEAPSIZE=2048

log "初始化 Hive metastore schema（仅首次）"
if ! mysql --protocol=socket -uroot -N -e "USE hive_metastore; SHOW TABLES LIKE 'VERSION';" | grep -q VERSION; then
  "$CPW_HIVE_HOME/bin/schematool" -dbType mysql -initSchema > "$CPW_DATA_ROOT/logs/hive/schematool.log" 2>&1 || { tail -40 "$CPW_DATA_ROOT/logs/hive/schematool.log"; die "Hive schematool 初始化失败"; }
fi
log "metastore 表数: $(mysql --protocol=socket -uroot -N -e "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='hive_metastore';")"

pkill -f 'org.apache.hadoop.hive.metastore.HiveMetaStore' 2>/dev/null || true
nohup "$CPW_HIVE_HOME/bin/hive" --service metastore > "$CPW_DATA_ROOT/logs/hive/metastore.out" 2>&1 < /dev/null &
for _ in $(seq 1 60); do ss -lnt | grep -q ':9083\b' && break; sleep 2; done
ss -lnt | grep -q ':9083\b' || { tail -30 "$CPW_DATA_ROOT/logs/hive/metastore.out"; die "Hive Metastore 未监听 9083"; }
pkill -f 'org.apache.hadoop.hive.service.server.HiveServer2' 2>/dev/null || true
nohup "$CPW_HIVE_HOME/bin/hive" --service hiveserver2 > "$CPW_DATA_ROOT/logs/hive/hiveserver2.out" 2>&1 < /dev/null &
for _ in $(seq 1 70); do ss -lnt | grep -q ':10000\b' && break; sleep 2; done
ss -lnt | grep -q ':10000\b' || { tail -30 "$CPW_DATA_ROOT/logs/hive/hiveserver2.out"; die "HiveServer2 未监听 10000"; }
log "Hive: $("$CPW_HIVE_HOME/bin/hive" --version 2>&1 | grep -m1 -E 'Hive [0-9]' || true)"
log "完成。下一步: 08-systemd（会停掉本模块的原生进程并用 systemd 管理）。"
