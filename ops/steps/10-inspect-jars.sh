#!/usr/bin/env bash
set -u
echo '== hive libs (guava/mysql/hadoop/log4j/slf4j) =='
ls /data/opt/hive/lib | grep -Ei 'guava|mysql|hadoop|tez|log4j|slf4j' | head -60
echo '== hbase hadoop/guava/zk libs =='
ls /data/opt/hbase/lib | grep -Ei 'hadoop|guava|zookeeper' | head -40
echo '== generation =='
tail -8 /data/logs/generate.log
df -h /data / | tail -3
