#!/usr/bin/env bash
set -euo pipefail
install -d -m 0755 /data/cpw/{scripts,sql/hive,sql/mysql,logs,export,state,dim,stage,out,pylib,reports}
ls -ld /data/cpw/scripts /data/cpw/sql /data/cpw/logs /data/cpw/export /data/cpw/state /data/cpw/dim /data/cpw/stage /data/cpw/reports
echo "date: $(date -Is)"
