#!/usr/bin/env bash
# Start a Hive batch in the background (detached) and return immediately.
# Usage: bash /data/cpw/scripts/start_batch.sh <batch-name>
set +e
source /etc/profile.d/bd-env.sh 2>/dev/null
BATCH="${1:?batch-name required}"
LOG=/data/cpw/logs/hive
mkdir -p "$LOG"
LIST="/data/cpw/sql/batches/${BATCH}.txt"
if [ ! -f "$LIST" ]; then echo "missing batch list $LIST"; exit 1; fi
nohup setsid bash /data/cpw/scripts/hive_batch.sh "$LIST" > "$LOG/batch_${BATCH}.out" 2>&1 < /dev/null &
echo "started batch=$BATCH pid=$! at $(date -Is)"
sleep 2
tail -5 "$LOG/batch_${BATCH}.out" 2>/dev/null
