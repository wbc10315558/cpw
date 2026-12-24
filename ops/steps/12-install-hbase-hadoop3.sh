#!/usr/bin/env bash
set -euo pipefail
cd /data/src/downloads
if [ ! -s hbase-2.5.10-hadoop3-bin.tar.gz ]; then
  curl -fL --retry 3 --connect-timeout 20 -o hbase-2.5.10-hadoop3-bin.tar.gz.part 'https://repo.huaweicloud.com/apache/hbase/2.5.10/hbase-2.5.10-hadoop3-bin.tar.gz'
  mv hbase-2.5.10-hadoop3-bin.tar.gz.part hbase-2.5.10-hadoop3-bin.tar.gz
fi
ls -lh hbase-2.5.10-hadoop3-bin.tar.gz
rm -rf /data/opt/hbase /data/opt/hbase-2.5.10-hadoop3
tar -xzf hbase-2.5.10-hadoop3-bin.tar.gz -C /data/opt
mv /data/opt/hbase-2.5.10-hadoop3 /data/opt/hbase
echo "== hbase jars =="
ls /data/opt/hbase/lib | grep -Ei 'hadoop-common|hadoop-hdfs|hadoop-hdfs-client|hbase-server|guava|zookeeper' | head -20
/data/opt/hbase/bin/hbase version 2>&1 | head -8 || true
echo "== generation =="
tail -10 /data/logs/generate.log
df -h /data | tail -1
