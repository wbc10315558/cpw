#!/usr/bin/env bash
# Smoke-test vendored PyMySQL + LOAD DATA LOCAL INFILE using a TEMPORARY table (does not touch cpw_app schema).
set +e
PY=/data/src/cpw/runtime/python/bin/python3.10
$PY - <<'PY'
import sys, os
sys.path.insert(0, "/data/cpw/pylib")
import pymysql
sec = {}
for line in open("/etc/cpw/secrets.env", encoding="utf-8"):
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1); sec[k.strip()] = v.strip().strip('"').strip("'")
conn = pymysql.connect(host="192.168.0.168", port=3306, user="cpw_pipe", password=sec["MYSQL_PIPE_PASSWORD"], database="cpw_app", charset="utf8mb4", local_infile=True, autocommit=True)
cur = conn.cursor()
cur.execute("CREATE TEMPORARY TABLE t_smoke (a VARCHAR(10), b DOUBLE NULL, c VARCHAR(50)) CHARACTER SET utf8mb4")
with open("/tmp/pymysql_smoke.tsv", "w", encoding="utf-8", newline="\n") as f:
    f.write("x\t1.5\t中文\n")
    f.write("y\t\\N\t正常\n")
cur.execute("LOAD DATA LOCAL INFILE '/tmp/pymysql_smoke.tsv' INTO TABLE t_smoke CHARACTER SET utf8mb4 FIELDS TERMINATED BY '\\t' ESCAPED BY '\\\\' LINES TERMINATED BY '\\n' (a,b,c)")
cur.execute("SELECT a,b,c FROM t_smoke ORDER BY a")
print("rows:", cur.fetchall())
cur.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='cpw_app'")
print("permanent tables in cpw_app:", cur.fetchone()[0])
conn.close()
PY
