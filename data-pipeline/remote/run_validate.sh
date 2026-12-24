#!/usr/bin/env bash
# Run independent validation (MySQL + Hive exports + HBase REST + state) and print summary.
set +e
PY=/data/src/cpw/runtime/python/bin/python3.10
LOG=/data/cpw/logs
mkdir -p "$LOG" /data/cpw/reports
echo "== [$(date -Is)] validate.py =="
$PY /data/cpw/scripts/validate.py > "$LOG/validate.out" 2>&1
rc=$?
echo "rc=$rc"
tail -45 "$LOG/validate.out"
echo "== reports =="
ls -la /data/cpw/reports
echo "== run_meta =="
cat /data/cpw/state/run_meta.json 2>/dev/null | head -40
