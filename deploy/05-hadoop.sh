#!/usr/bin/env bash
# 05: Hadoop 3.3.6 原生伪分布式（HDFS + YARN），含正确的 MapReduce ShuffleHandler 配置。
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/common.sh"
need_root; need_cmd java; need_cmd curl
[[ -x "$CPW_JAVA_HOME/bin/java" ]] || die "JAVA_HOME 不存在: $CPW_JAVA_HOME"
fetch "$CPW_HADOOP_URL" "$CPW_HADOOP_TAR"

log "配置 hosts: $CPW_HOST_IP $CPW_HOSTNAME"
if ! grep -qE "^${CPW_HOST_IP//./\\.}[[:space:]]+${CPW_HOSTNAME}([[:space:]]|$)" /etc/hosts; then
  sed -i "/[[:space:]]${CPW_HOSTNAME}\([[:space:]]\|$\)/d" /etc/hosts || true
  printf '%s %s\n' "$CPW_HOST_IP" "$CPW_HOSTNAME" >> /etc/hosts
fi

log "解压 Hadoop $CPW_HADOOP_VERSION 到 $CPW_OPT_DIR"
install -d -m 0755 "$CPW_OPT_DIR" "$CPW_DATA_ROOT/hadoop/hdfs/name" "$CPW_DATA_ROOT/hadoop/hdfs/data" "$CPW_DATA_ROOT/hadoop/tmp" "$CPW_DATA_ROOT/hadoop/yarn/local" "$CPW_DATA_ROOT/hadoop/yarn/logs" "$CPW_DATA_ROOT/logs/hadoop" "$CPW_DATA_ROOT/run/hadoop"
[[ -d "$CPW_OPT_DIR/hadoop-${CPW_HADOOP_VERSION}" ]] || tar -xzf "$CPW_HADOOP_TAR" -C "$CPW_OPT_DIR"
ln -sfn "$CPW_OPT_DIR/hadoop-${CPW_HADOOP_VERSION}" "$CPW_HADOOP_HOME"

# root 自免密（HDFS/YARN 的 daemon 启动脚本会 ssh 到 worker 主机名）
install -d -m 0700 /root/.ssh
[[ -f /root/.ssh/id_ed25519 ]] || ssh-keygen -q -t ed25519 -N '' -f /root/.ssh/id_ed25519
touch /root/.ssh/authorized_keys; chmod 0600 /root/.ssh/authorized_keys
grep -qF "$(cat /root/.ssh/id_ed25519.pub)" /root/.ssh/authorized_keys || cat /root/.ssh/id_ed25519.pub >> /root/.ssh/authorized_keys
ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o ConnectTimeout=5 "root@${CPW_HOSTNAME}" 'echo self-ssh-ok' >/dev/null || die "root@${CPW_HOSTNAME} 自免密 SSH 失败；请确认 sshd 运行、/etc/hosts 与 authorized_keys。"

CONF="$CPW_HADOOP_HOME/etc/hadoop"
cat > "$CONF/core-site.xml" <<XML
<?xml version="1.0" encoding="UTF-8"?>
<configuration>
  <property><name>fs.defaultFS</name><value>hdfs://${CPW_HOSTNAME}:9000</value></property>
  <property><name>hadoop.tmp.dir</name><value>${CPW_DATA_ROOT}/hadoop/tmp</value></property>
  <property><name>io.file.buffer.size</name><value>131072</value></property>
  <property><name>hadoop.http.staticuser.user</name><value>root</value></property>
  <property><name>hadoop.proxyuser.root.hosts</name><value>*</value></property>
  <property><name>hadoop.proxyuser.root.groups</name><value>*</value></property>
</configuration>
XML
cat > "$CONF/hdfs-site.xml" <<XML
<?xml version="1.0" encoding="UTF-8"?>
<configuration>
  <property><name>dfs.replication</name><value>1</value></property>
  <property><name>dfs.namenode.name.dir</name><value>file://${CPW_DATA_ROOT}/hadoop/hdfs/name</value></property>
  <property><name>dfs.datanode.data.dir</name><value>file://${CPW_DATA_ROOT}/hadoop/hdfs/data</value></property>
  <property><name>dfs.namenode.http-address</name><value>${CPW_HOST_IP}:9870</value></property>
  <property><name>dfs.namenode.secondary.http-address</name><value>${CPW_HOST_IP}:9868</value></property>
  <property><name>dfs.datanode.address</name><value>${CPW_HOST_IP}:9866</value></property>
  <property><name>dfs.datanode.http.address</name><value>${CPW_HOST_IP}:9864</value></property>
  <property><name>dfs.datanode.ipc.address</name><value>${CPW_HOST_IP}:9867</value></property>
  <property><name>dfs.namenode.datanode.registration.ip-hostname-check</name><value>false</value></property>
  <property><name>dfs.webhdfs.enabled</name><value>true</value></property>
  <property><name>dfs.permissions.enabled</name><value>true</value></property>
  <property><name>dfs.namenode.handler.count</name><value>40</value></property>
</configuration>
XML
cat > "$CONF/yarn-site.xml" <<XML
<?xml version="1.0" encoding="UTF-8"?>
<configuration>
  <property><name>yarn.resourcemanager.hostname</name><value>${CPW_HOSTNAME}</value></property>
  <property><name>yarn.resourcemanager.bind-host</name><value>${CPW_HOST_IP}</value></property>
  <property><name>yarn.resourcemanager.address</name><value>${CPW_HOST_IP}:8032</value></property>
  <property><name>yarn.resourcemanager.scheduler.address</name><value>${CPW_HOST_IP}:8030</value></property>
  <property><name>yarn.resourcemanager.resource-tracker.address</name><value>${CPW_HOST_IP}:8031</value></property>
  <property><name>yarn.resourcemanager.admin.address</name><value>${CPW_HOST_IP}:8033</value></property>
  <property><name>yarn.resourcemanager.webapp.address</name><value>${CPW_HOST_IP}:8088</value></property>
  <property><name>yarn.nodemanager.hostname</name><value>${CPW_HOSTNAME}</value></property>
  <property><name>yarn.nodemanager.bind-host</name><value>${CPW_HOST_IP}</value></property>
  <property><name>yarn.nodemanager.aux-services</name><value>mapreduce_shuffle</value></property>
  <property><name>yarn.nodemanager.aux-services.mapreduce_shuffle.class</name><value>org.apache.hadoop.mapred.ShuffleHandler</value></property>
  <property><name>yarn.nodemanager.address</name><value>${CPW_HOST_IP}:45454</value></property>
  <property><name>yarn.nodemanager.webapp.address</name><value>${CPW_HOST_IP}:8042</value></property>
  <property><name>yarn.nodemanager.local-dirs</name><value>${CPW_DATA_ROOT}/hadoop/yarn/local</value></property>
  <property><name>yarn.nodemanager.log-dirs</name><value>${CPW_DATA_ROOT}/hadoop/yarn/logs</value></property>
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
cat > "$CONF/mapred-site.xml" <<XML
<?xml version="1.0" encoding="UTF-8"?>
<configuration>
  <property><name>mapreduce.framework.name</name><value>yarn</value></property>
  <property><name>yarn.app.mapreduce.am.env</name><value>HADOOP_MAPRED_HOME=${CPW_HADOOP_HOME}</value></property>
  <property><name>mapreduce.map.env</name><value>HADOOP_MAPRED_HOME=${CPW_HADOOP_HOME}</value></property>
  <property><name>mapreduce.reduce.env</name><value>HADOOP_MAPRED_HOME=${CPW_HADOOP_HOME}</value></property>
  <property><name>mapreduce.child.java.opts</name><value>-Xmx1024m</value></property>
  <property><name>mapreduce.task.io.sort.mb</name><value>256</value></property>
  <property><name>mapreduce.map.sort.spill.percent</name><value>0.85</value></property>
</configuration>
XML
echo "$CPW_HOSTNAME" > "$CONF/workers"
cat > "$CONF/hadoop-env.sh" <<ENV
export JAVA_HOME=${CPW_JAVA_HOME}
export HADOOP_HOME=${CPW_HADOOP_HOME}
export HADOOP_CONF_DIR=${CPW_HADOOP_HOME}/etc/hadoop
export HADOOP_LOG_DIR=${CPW_DATA_ROOT}/logs/hadoop
export HADOOP_PID_DIR=${CPW_DATA_ROOT}/run/hadoop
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
write_profile_env
export JAVA_HOME="$CPW_JAVA_HOME" HADOOP_HOME="$CPW_HADOOP_HOME" HADOOP_CONF_DIR="$CONF" HADOOP_LOG_DIR="$CPW_DATA_ROOT/logs/hadoop" HADOOP_PID_DIR="$CPW_DATA_ROOT/run/hadoop"

if [[ ! -f "$CPW_DATA_ROOT/hadoop/hdfs/name/current/VERSION" ]]; then
  log "首次格式化 NameNode（只执行一次；已有 VERSION 会跳过）"
  "$CPW_HADOOP_HOME/bin/hdfs" namenode -format -force -nonInteractive > "$CPW_DATA_ROOT/logs/hadoop/format.log" 2>&1 || { tail -30 "$CPW_DATA_ROOT/logs/hadoop/format.log"; die "NameNode 格式化失败"; }
fi
log "启动 HDFS/YARN（本模块用原生脚本做启动自检；08-systemd 会改为 systemd 管理）"
"$CPW_HADOOP_HOME/sbin/start-dfs.sh" > /tmp/cpw-start-hdfs.log 2>&1 || { tail -30 /tmp/cpw-start-hdfs.log; die "start-dfs.sh 失败"; }
for _ in $(seq 1 30); do "$CPW_HADOOP_HOME/bin/hdfs" dfsadmin -report > /tmp/cpw-hdfs-report.txt 2>/dev/null && grep -q 'Live datanodes (1)' /tmp/cpw-hdfs-report.txt && break; sleep 2; done
"$CPW_HADOOP_HOME/sbin/start-yarn.sh" > /tmp/cpw-start-yarn.log 2>&1 || { tail -30 /tmp/cpw-start-yarn.log; die "start-yarn.sh 失败"; }
for _ in $(seq 1 30); do ss -lnt | grep -q ':8088\b' && break; sleep 2; done
grep -E 'Live datanodes|DFS Remaining' /tmp/cpw-hdfs-report.txt | head -5 || true
ss -lnt | awk '$4 ~ /:(9000|9870|8032|8088|8042|13562)$/ {print "listen " $4}' || true
log "完成。下一步: 06-hbase。"
