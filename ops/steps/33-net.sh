#!/usr/bin/env bash
for u in https://pypi.org/simple/fastapi/ https://repo.huaweicloud.com/repository/pypi/simple/fastapi/; do
  echo "$u"
  curl -sS -m 10 -o /dev/null -w 'HTTP %{http_code} in %{time_total}s\n' "$u" || true
done
