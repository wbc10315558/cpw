#!/usr/bin/env bash
set -u
urls=(
  'https://repo.huaweicloud.com/apache/hadoop/common/hadoop-3.3.6/hadoop-3.3.6.tar.gz'
  'https://archive.apache.org/dist/hadoop/common/hadoop-3.3.6/hadoop-3.3.6.tar.gz'
  'https://repo.huaweicloud.com/apache/hive/hive-3.1.3/apache-hive-3.1.3-bin.tar.gz'
  'https://repo.huaweicloud.com/apache/hbase/2.4.18/hbase-2.4.18-bin.tar.gz'
  'https://repo.huaweicloud.com/apache/tez/0.10.2/apache-tez-0.10.2-bin.tar.gz'
  'https://repo.huaweicloud.com/repository/maven/com/mysql/mysql-connector-j/8.0.33/mysql-connector-j-8.0.33.jar'
  'https://repo1.maven.org/maven2/com/mysql/mysql-connector-j/8.0.33/mysql-connector-j-8.0.33.jar'
)
for u in "${urls[@]}"; do
  echo "== $u"
  curl -sSIL -m 15 "$u" | grep -Ei 'HTTP/|content-length|location' | tail -4 || true
done
echo '== progress =='
tail -8 /data/logs/generate.log
df -h /data | tail -1
ps -eo pid,etime,pcpu,pmem,cmd | grep -E 'build_[1-5]|verify_data' | grep -v grep || true
