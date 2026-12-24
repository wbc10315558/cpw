#!/usr/bin/env bash
# Run Python prep/formatting: scoring + map_scales, forecast, quality keys, HBase input prep.
set +e
PY=/data/src/cpw/runtime/python/bin/python3.10
LOG=/data/cpw/logs/py
mkdir -p "$LOG" /data/cpw/tsv /data/cpw/stage /data/cpw/out /data/cpw/state
for s in score_and_format forecast quality build_street_hbase; do
  echo "== [$(date -Is)] $s =="
  t0=$(date +%s)
  $PY /data/cpw/scripts/$s.py > "$LOG/$s.out" 2>&1
  rc=$?
  echo "$s rc=$rc elapsed=$(( $(date +%s) - t0 ))s"
  tail -5 "$LOG/$s.out" | cut -c1-260
  if [ "$rc" -ne 0 ]; then echo "STOP at $s"; tail -25 "$LOG/$s.out"; exit 1; fi
done
echo "== outputs =="
ls -la /data/cpw/tsv /data/cpw/stage /data/cpw/stage/hbase /data/cpw/state /data/cpw/out | grep -E 'tsv|json' | head -40
