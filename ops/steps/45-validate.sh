#!/usr/bin/env bash
set +e
PY=/data/src/cpw/runtime/python/bin/python3.10
$PY -m pip install -q --disable-pip-version-check -i https://repo.huaweicloud.com/repository/pypi/simple --trusted-host repo.huaweicloud.com requests 2>&1 | tail -4
$PY -c 'import requests; print("requests", requests.__version__)'
$PY /data/cpw/scripts/validate.py > /data/cpw/logs/validate.out 2>&1
echo "validate_rc=$?"
tail -30 /data/cpw/logs/validate.out | cut -c1-280
echo '-- reports --'
ls -lh /data/cpw/reports 2>/dev/null
echo '-- state --'
ls -lh /data/cpw/state
