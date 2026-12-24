#!/usr/bin/env bash
# Hive 3.1.3 with MySQL 8 metastore, on Hadoop 3.3.6. MR engine first; Tez enabled after validation.
set -euo pipefail
source /etc/profile.d/bd-env.sh
source /etc/cpw/secrets.env
HIVE_HOME=/data/opt/hive
install -d -m 0755 /data/logs/hive /data/run/hive /data/hive/{tmp,resources} /data/cpw/state
export HADOOP_HOME=/data/opt/hadoop
export HADOOP_CONF_DIR=/data/opt/hadoop/etc/hadoop

echo "== Hive libs / Guava alignment =="
# Hive 3.1.3 ships Guava 19; Hadoop 3.3.6 uses Guava 27. Replace with Hadoop's Guava.
if [ -f $HIVE_HOME/lib/guava-19.0.jar ] && [ ! -f $HIVE_HOME/lib/guava-19.0.jar.disabled ]; then
  cp -f /data/opt/hadoop/share/hadoop/common/lib/guava-27.0-jre.jar $HIVE_HOME/lib/guava-27.0-jre.jar
  mv $HIVE_HOME/lib/guava-19.0.jar $HIVE_HOME/lib/guava-19.0.jar.disabled
fi
cp -f /data/src/downloads/mysql-connector-j-8.0.33.jar $HIVE_HOME/lib/mysql-connector-j-8.0.33.jar
for f in core-site.xml hdfs-site.xml yarn-site.xml mapred-site.xml; do
  cp -f /data/opt/hadoop/etc/hadoop/$f $HIVE_HOME/conf/$f
done

# Metastore DB uses latin1 to avoid MySQL 8 index-width limits in the Hive 3.1 schema.
mysql --protocol=socket -uroot -e "ALTER DATABASE hive_metastore CHARACTER SET latin1 COLLATE latin1_bin;"

cat > $HIVE_HOME/conf/hive-site.xml <<XML
<?xml version="1.0" encoding="UTF-8"?>
<configuration>
  <property><name>javax.jdo.option.ConnectionURL</name><value>jdbc:mysql://192.168.0.168:3306/hive_metastore?useSSL=false&amp;allowPublicKeyRetrieval=true&amp;serverTimezone=Asia/Shanghai&amp;characterEncoding=UTF-8</value></property>
  <property><name>javax.jdo.option.ConnectionDriverName</name><value>com.mysql.cj.jdbc.Driver</value></property>
  <property><name>javax.jdo.option.ConnectionUserName</name><value>hive</value></property>
  <property><name>javax.jdo.option.ConnectionPassword</name><value>${MYSQL_HIVE_PASSWORD}</value></property>
  <property><name>hive.metastore.uris</name><value>thrift://192.168.0.168:9083</value></property>
  <property><name>hive.metastore.warehouse.dir</name><value>/cpw/warehouse</value></property>
  <property><name>hive.metastore.schema.verification</name><value>false</value></property>
  <property><name>hive.metastore.event.db.notification.api.auth</name><value>false</value></property>
  <property><name>hive.server2.thrift.bind.host</name><value>192.168.0.168</value></property>
  <property><name>hive.server2.thrift.port</name><value>10000</value></property>
  <property><name>hive.server2.enable.doAs</name><value>false</value></property>
  <property><name>hive.server2.authentication</name><value>NONE</value></property>
  <property><name>hive.server2.webui.host</name><value>192.168.0.168</value></property>
  <property><name>hive.server2.webui.port</name><value>10002</value></property>
  <property><name>hive.execution.engine</name><value>mr</value></property>
  <property><name>hive.exec.scratchdir</name><value>/tmp/hive</value></property>
  <property><name>hive.exec.local.scratchdir</name><value>/data/hive/tmp</value></property>
  <property><name>hive.downloaded.resources.dir</name><value>/data/hive/resources</value></property>
  <property><name>hive.querylog.location</name><value>/data/logs/hive</value></property>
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
  <property><name>hive.tez.initialize.default.sessions</name><value>false</value></property>
</configuration>
XML

cat > $HIVE_HOME/conf/hive-env.sh <<'ENV'
export JAVA_HOME=/usr/lib/jvm/java-8-openjdk-amd64
export HADOOP_HOME=/data/opt/hadoop
export HADOOP_CONF_DIR=/data/opt/hadoop/etc/hadoop
export HIVE_HOME=/data/opt/hive
export HIVE_CONF_DIR=/data/opt/hive/conf
export HIVE_LOG_DIR=/data/logs/hive
export HADOOP_CLIENT_OPTS="-Xmx2048m"
export HADOOP_HEAPSIZE=2048
ENV

# log4j2 configuration from the bundled template, writing to /data/logs/hive
if [ -f $HIVE_HOME/conf/hive-log4j2.properties.template ]; then
  sed -e 's#^property.hive.log.dir = .*#property.hive.log.dir = /data/logs/hive#' \
      -e 's#^property.hive.log.level = .*#property.hive.log.level = INFO#' \
      $HIVE_HOME/conf/hive-log4j2.properties.template > $HIVE_HOME/conf/hive-log4j2.properties
  grep -E '^property.hive.log' $HIVE_HOME/conf/hive-log4j2.properties || true
fi

echo "== init Hive metastore schema =="
if ! mysql --protocol=socket -uroot -N -e "USE hive_metastore; SHOW TABLES LIKE 'VERSION';" | grep -q VERSION; then
  $HIVE_HOME/bin/schematool -dbType mysql -initSchema > /data/logs/hive/schematool.log 2>&1 || { tail -40 /data/logs/hive/schematool.log; exit 1; }
fi
tail -5 /data/logs/hive/schematool.log 2>/dev/null || true
mysql --protocol=socket -uroot -N -e "USE hive_metastore; SELECT COUNT(*) AS metastore_tables FROM information_schema.tables WHERE table_schema='hive_metastore';"

echo "== start metastore =="
pkill -f 'org.apache.hadoop.hive.metastore.HiveMetaStore' 2>/dev/null || true
nohup $HIVE_HOME/bin/hive --service metastore > /data/logs/hive/metastore.out 2>&1 < /dev/null &
echo $! > /data/run/hive/metastore.pid
for i in $(seq 1 45); do
  if ss -lnt | grep -q ':9083\b'; then break; fi
  sleep 2
done
ss -lntp | grep ':9083\b' || { echo 'metastore did not bind'; tail -40 /data/logs/hive/metastore.out; exit 1; }

echo "== start hiveserver2 =="
pkill -f 'org.apache.hive.service.server.HiveServer2' 2>/dev/null || true
nohup $HIVE_HOME/bin/hive --service hiveserver2 > /data/logs/hive/hiveserver2.out 2>&1 < /dev/null &
echo $! > /data/run/hive/hiveserver2.pid
for i in $(seq 1 60); do
  if ss -lnt | grep -q ':10000\b'; then break; fi
  sleep 2
done
ss -lntp | grep -E ':(9083|10000|10002)\b' || true
echo "== processes =="
ps -eo pid,etime,pcpu,pmem,cmd | grep -E 'HiveMetaStore|HiveServer2' | grep -v grep || true
echo "== log tails =="
tail -5 /data/logs/hive/metastore.out 2>/dev/null || true
tail -8 /data/logs/hive/hiveserver2.out 2>/dev/null || true
