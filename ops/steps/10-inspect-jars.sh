#!/usr/bin/env bash
set -u
echo '== tez top =='
ls /data/opt/tez
echo '== tez jars =='
find /data/opt/tez -maxdepth 2 -name '*.jar' | head -30
echo '== hive libs (guava/mysql/hadoop/tez/log4j/slf4j) =='
ls /data/opt/hive/lib | grep -Ei 'guava|mysql|hadoop|tez|log4j|slf4j' | head -60
echo '== hbase hadoop/guava/zk libs =='
ls /data/opt/hbase/lib | grep -Ei 'hadoop|guava|zookeeper' | head -40
echo '== generation =='
tail -8 /data/logs/generate.log
df -h /data / | tail -3
