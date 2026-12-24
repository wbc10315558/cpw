#!/usr/bin/env bash
# 08: 用仓库 deploy/systemd/ 下的单元接管已配置好的 Hadoop/YARN/HBase/Hive，并安装 cpw-web 单元（Web 由 09-web.sh 启用）。
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/common.sh"
need_root; need_cmd systemctl
for f in "$CPW_JAVA_HOME/bin/java" "$CPW_HADOOP_HOME/bin/hdfs" "$CPW_HBASE_HOME/bin/hbase" "$CPW_HIVE_HOME/bin/hive"; do
  [[ -e "$f" ]] || die "缺少已安装组件: $f；请先完成 03-base → 04-mysql → 05-hadoop → 06-hbase → 07-hive。"
done

log "停止原生/旧进程，准备交给 systemd"
pkill -f 'org.apache.hadoop.hbase.rest.RESTServer' 2>/dev/null || true
pkill -f 'org.apache.hive.service.server.HiveServer2' 2>/dev/null || true
pkill -f 'org.apache.hadoop.hive.metastore.HiveMetaStore' 2>/dev/null || true
"$CPW_HBASE_HOME/bin/hbase-daemon.sh" stop regionserver >/dev/null 2>&1 || true
"$CPW_HBASE_HOME/bin/hbase-daemon.sh" stop master >/dev/null 2>&1 || true
"$CPW_HBASE_HOME/bin/hbase-daemon.sh" stop zookeeper >/dev/null 2>&1 || true
"$CPW_HADOOP_HOME/sbin/stop-yarn.sh" >/dev/null 2>&1 || true
"$CPW_HADOOP_HOME/sbin/stop-dfs.sh" >/dev/null 2>&1 || true
sleep 3

log "写入 /etc/cpw/services.env 与 /etc/profile.d/bd-env.sh（使用同一组 deploy 参数）"
install -d -m 0755 "$CPW_ETC_DIR"
cat > "$CPW_ETC_DIR/services.env" <<ENV
JAVA_HOME=$CPW_JAVA_HOME
HADOOP_HOME=$CPW_HADOOP_HOME
HADOOP_CONF_DIR=$CPW_HADOOP_HOME/etc/hadoop
HADOOP_LOG_DIR=$CPW_DATA_ROOT/logs/hadoop
HADOOP_PID_DIR=$CPW_DATA_ROOT/run/hadoop
HIVE_HOME=$CPW_HIVE_HOME
HIVE_CONF_DIR=$CPW_HIVE_HOME/conf
HIVE_LOG_DIR=$CPW_DATA_ROOT/logs/hive
HBASE_HOME=$CPW_HBASE_HOME
HBASE_CONF_DIR=$CPW_HBASE_HOME/conf
HBASE_LOG_DIR=$CPW_DATA_ROOT/logs/hbase
HBASE_PID_DIR=$CPW_DATA_ROOT/run/hbase
HBASE_MANAGES_ZK=true
HBASE_DISABLE_HADOOP_CLASSPATH_LOOKUP=true
PATH=$CPW_JAVA_HOME/bin:$CPW_HADOOP_HOME/bin:$CPW_HADOOP_HOME/sbin:$CPW_HIVE_HOME/bin:$CPW_HBASE_HOME/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
ENV
chmod 0644 "$CPW_ETC_DIR/services.env"
write_profile_env

log "安装仓库 deploy/systemd/ 的 12 个单元（不再依赖 /data/src/cpw-systemd.tar.gz）"
install -d -m 0755 /etc/systemd/system
install -m 0644 "$CPW_DEPLOY_DIR"/systemd/*.service /etc/systemd/system/
systemctl daemon-reload
UNITS="cpw-hdfs-namenode cpw-hdfs-datanode cpw-hdfs-secondarynamenode cpw-yarn-resourcemanager cpw-yarn-nodemanager cpw-hbase-zookeeper cpw-hbase-master cpw-hbase-regionserver cpw-hbase-rest cpw-hive-metastore cpw-hive-server2"
systemctl enable $UNITS >/tmp/cpw-systemd-enable.log 2>&1 || { cat /tmp/cpw-systemd-enable.log; die "systemctl enable 失败"; }
systemctl reset-failed $UNITS 2>/dev/null || true

wait_port() { local port="$1" name="$2" n="${3:-60}"; for _ in $(seq 1 "$n"); do ss -lnt | grep -q ":${port}\b" && { log "  up: $name :$port"; return 0; }; sleep 2; done; die "TIMEOUT: $name :$port"; }
log "启动 HDFS"; systemctl start cpw-hdfs-namenode; wait_port 9870 namenode 30
systemctl start cpw-hdfs-datanode cpw-hdfs-secondarynamenode; wait_port 9866 datanode 30
log "启动 YARN"; systemctl start cpw-yarn-resourcemanager; wait_port 8088 resourcemanager 30
systemctl start cpw-yarn-nodemanager; wait_port 8042 nodemanager 30
log "启动 HBase"; systemctl start cpw-hbase-zookeeper; wait_port 2181 zookeeper 30
systemctl start cpw-hbase-master; wait_port 16010 hbase-master 40
systemctl start cpw-hbase-regionserver; wait_port 16020 hbase-regionserver 40
systemctl start cpw-hbase-rest; wait_port 8085 hbase-rest 30
log "启动 Hive"; systemctl start cpw-hive-metastore; wait_port 9083 hive-metastore 40
systemctl start cpw-hive-server2; wait_port 10000 hiveserver2 50
systemctl --failed --no-pager || true
log "systemd 基础服务已生效：$UNITS；cpw-web.service 已安装但由 09-web.sh 启用。"
