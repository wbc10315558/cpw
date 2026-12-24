#!/usr/bin/env bash
# Run a list of Hive SQL files sequentially through beeline (MR engine). Logs + status under /data/cpw/logs/hive.
# Usage: bash /data/cpw/scripts/hive_batch.sh /data/cpw/sql/batches/<name>.txt
set +e
source /etc/profile.d/bd-env.sh 2>/dev/null
LIST="${1:?batch list required}"
LOG=/data/cpw/logs/hive
STATUS="$LOG/status.tsv"
BEELINE=/data/opt/hive/bin/beeline
mkdir -p "$LOG"
while IFS= read -r line; do
  step=$(printf '%s' "$line" | sed 's/#.*//' | tr -d '[:space:]')
  [ -z "$step" ] && continue
  sql="/data/cpw/sql/hive/${step}.sql"
  log="$LOG/${step}.log"
  if [ ! -f "$sql" ]; then
    printf '%s\t%s\tMISSING\t-\n' "$(date -Is)" "$step" >> "$STATUS"
    echo "MISSING SQL: $sql"
    break
  fi
  t0=$(date +%s)
  echo "=== [$(date -Is)] START $step ==="
  timeout 1740 "$BEELINE" -u 'jdbc:hive2://192.168.0.168:10000/default' -n root --silent=true --showHeader=false --outputformat=tsv2 -f "$sql" > "$log" 2>&1
  rc=$?
  if [ "$rc" -eq 0 ] && grep -qE '^Error: |FAILED: Execution Error|Error while compiling statement|Error while processing statement|FAILED: SemanticException|FAILED: ParseException|FAILED: RuntimeException' "$log"; then
    rc=99
  fi
  t1=$(date +%s)
  printf '%s\t%s\t%s\t%ss\n' "$(date -Is)" "$step" "$rc" "$((t1-t0))" >> "$STATUS"
  echo "=== [$(date -Is)] END $step rc=$rc elapsed=$((t1-t0))s ==="
  if [ "$rc" -ne 0 ]; then
    echo "STOP on failure at $step"
    tail -30 "$log"
    break
  fi
done < "$LIST"
echo "=== BATCH DONE $(date -Is) ==="
