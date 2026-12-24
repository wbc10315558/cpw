#!/usr/bin/env bash
set -e
rm -rf /data/src/deploy-check
mkdir -p /data/src/deploy-check
tar -xzf /data/src/deploy-check.tar.gz -C /data/src/deploy-check
for f in /data/src/deploy-check/*.sh /data/src/deploy-check/lib/common.sh; do
  bash -n "$f" || { echo "SYNTAX FAIL $f"; exit 1; }
done
echo 'all bash -n OK'
set +e
bash /data/src/deploy-check/01-preflight.sh
rc=$?
rm -rf /data/src/deploy-check /data/src/deploy-check.tar.gz
exit $rc
