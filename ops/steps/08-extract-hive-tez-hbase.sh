#!/usr/bin/env bash
set -euo pipefail
echo "== extract to /data/opt =="
for pair in 'apache-hive-3.1.3-bin:apache-hive-3.1.3-bin:/data/opt/hive' 'apache-tez-0.10.2-bin:apache-tez-0.10.2-bin:/data/opt/tez' 'hbase-2.4.18-bin:hbase-2.4.18:/data/opt/hbase'; do
  archive="${pair%%:*}"
  rest="${pair#*:}"
  top="${rest%%:*}"
  dest="${rest##*:}"
  if [ ! -d "$dest/lib" ]; then
    rm -rf "$dest"
    tar -xzf "/data/src/downloads/${archive}.tar.gz" -C /data/opt
    mv "/data/opt/${top}" "$dest"
  fi
  echo "$dest: $(du -sh "$dest" | cut -f1)"
done
echo "== version markers =="
ls /data/opt/hive/lib/hive-exec-*.jar /data/opt/tez/lib/tez-api-*.jar /data/opt/hbase/lib/hbase-server-*.jar
echo "== relevant jars =="
ls /data/opt/hive/lib | grep -Ei 'guava|mysql|hadoop|tez|log4j|slf4j' | head -40
echo "== hbase hadoop libs =="
ls /data/opt/hbase/lib | grep -Ei 'hadoop|guava|zookeeper' | head -30
echo "== generation progress =="
tail -8 /data/logs/generate.log
df -h /data / | tail -3
