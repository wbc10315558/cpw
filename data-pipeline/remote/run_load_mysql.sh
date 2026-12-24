#!/usr/bin/env bash
# Apply cpw_app schema (exactly 20 tables) and load all tables via PyMySQL LOAD DATA LOCAL INFILE.
set +e
PY=/data/src/cpw/runtime/python/bin/python3.10
LOG=/data/cpw/logs
mkdir -p "$LOG"
echo "== [$(date -Is)] load_mysql.py =="
$PY /data/cpw/scripts/load_mysql.py > "$LOG/load_mysql.out" 2>&1
rc=$?
echo "rc=$rc"
cat "$LOG/load_mysql.out" | tail -32
if [ "$rc" -ne 0 ]; then echo "tail:"; tail -25 "$LOG/load_mysql.out"; fi
