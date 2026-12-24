#!/usr/bin/env bash
set -euo pipefail
mkdir -p /data/src/downloads /data/opt /data/logs
cd /data/src/downloads
fetch() {
  local url="$1" out="$2"
  if [ -s "$out" ]; then echo "cached $out"; return; fi
  echo "downloading $out"
  curl -fL --retry 3 --connect-timeout 20 --speed-time 60 --speed-limit 1024 -o "$out.part" "$url"
  mv "$out.part" "$out"
  ls -lh "$out"
}
fetch 'https://repo.huaweicloud.com/apache/hadoop/common/hadoop-3.3.6/hadoop-3.3.6.tar.gz' 'hadoop-3.3.6.tar.gz'
fetch 'https://repo.huaweicloud.com/apache/hive/hive-3.1.3/apache-hive-3.1.3-bin.tar.gz' 'apache-hive-3.1.3-bin.tar.gz'
# 2026-12-25: 以实际服务器版本清单为准：HBase 2.5.10-hadoop3；不使用 Tez（MR 引擎）。
fetch 'https://repo.huaweicloud.com/apache/hbase/2.5.10/hbase-2.5.10-hadoop3-bin.tar.gz' 'hbase-2.5.10-hadoop3-bin.tar.gz'
fetch 'https://repo.huaweicloud.com/repository/maven/com/mysql/mysql-connector-j/8.0.33/mysql-connector-j-8.0.33.jar' 'mysql-connector-j-8.0.33.jar'
echo '== downloaded =='
ls -lh
