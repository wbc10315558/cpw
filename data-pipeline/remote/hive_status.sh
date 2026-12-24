#!/usr/bin/env bash
# Read-only poll of Hive batch progress.
set +e
source /etc/profile.d/bd-env.sh 2>/dev/null
LOG=/data/cpw/logs/hive
echo "== $(date -Is) status.tsv =="
cat "$LOG/status.tsv" 2>/dev/null | tail -40
echo "== batch out tails =="
for f in "$LOG"/batch_*.out; do [ -f "$f" ] && { echo "-- $(basename "$f")"; tail -3 "$f"; }; done
echo "== running runners =="
ps -eo pid,etime,pcpu,pmem,cmd | grep -E 'hive_batch|beeline|RunJar|start_batch' | grep -v grep | cut -c1-200 | head -8
echo "== yarn apps =="
yarn application -list 2>/dev/null | grep -E 'APPLICATION|application_|RUNNING|ACCEPTED|SUBMITTED' | tail -6
echo "== newest step log tail =="
newest=$(ls -t "$LOG"/*.log 2>/dev/null | head -1)
echo "-- $newest"
tail -6 "$newest" 2>/dev/null
echo "== hdfs /cpw du =="
hdfs dfs -du -h /cpw 2>/dev/null | tail -12
echo "== hdfs /tmp/hive du =="
hdfs dfs -du -h /tmp/hive 2>/dev/null | sort -h | tail -5
echo "== hdfs remaining =="
hdfs dfsadmin -report 2>/dev/null | grep -E 'DFS Remaining:' | head -2
