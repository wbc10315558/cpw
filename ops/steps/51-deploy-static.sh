#!/usr/bin/env bash
set -euo pipefail
rm -rf /data/cpw/web/static
mkdir -p /data/cpw/web/static
tar -xzf /data/src/frontend-dist.tar.gz -C /data/cpw/web/static
cd /data/cpw/web/static
sha256sum index.html assets/index-D7ZoZF49.js assets/index-BQreynE4.css
echo '-- root refs --'
curl -sS -m 8 http://192.168.0.168:8000/ | grep -o 'assets/index-[^" ]*' || true
echo '-- health --'
curl -sS -m 8 http://192.168.0.168:8000/api/v1/health | head -c 200; echo
