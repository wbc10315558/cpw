#!/usr/bin/env bash
# Start the 7-day grid x slot Hive build detached (survives the audit shell).
set +e
source /etc/profile.d/bd-env.sh
LOG=/data/cpw/logs/hive
mkdir -p "$LOG"
STEP="$1"
BEELINE=/data/opt/hive/bin/beeline
nohup setsid bash -c "timeout 5400 $BEELINE -u 'jdbc:hive2://192.168.0.168:10000/default' -n root --silent=true --showHeader=false --outputformat=tsv2 -f /data/cpw/sql/hive/${STEP}.sql > $LOG/${STEP}.log 2>&1; echo \$? > $LOG/${STEP}.rc" >/dev/null 2>&1 < /dev/null &
echo "started $STEP pid=$! at $(date -Is)"
sleep 2
tail -3 "$LOG/${STEP}.log" 2>/dev/null || true
