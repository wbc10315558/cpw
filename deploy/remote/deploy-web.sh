#!/usr/bin/env bash
# Deploy FastAPI backend + built frontend to /data/cpw/web, install cpw-web.service.
# Inputs (uploaded by ops/bd.py put): /data/src/backend.tar.gz, /data/src/frontend-dist.tar.gz
# Optional: /data/src/cpw-web.service (otherwise copied from deploy/systemd).
set -euo pipefail
source /etc/cpw/secrets.env
WEB=/data/cpw/web
install -d -m 0755 "$WEB/backend" "$WEB/static" "$WEB/logs" /etc/cpw

echo "== stop old web =="
systemctl stop cpw-web >/dev/null 2>&1 || true
sleep 1

echo "== extract backend =="
rm -rf "$WEB/backend" && mkdir -p "$WEB/backend"
tar -xzf /data/src/backend.tar.gz -C "$WEB/backend"
test -f "$WEB/backend/run.py"
test -f "$WEB/backend/app/main.py"

echo "== static =="
if [ -s /data/src/frontend-dist.tar.gz ]; then
  rm -rf "$WEB/static" && mkdir -p "$WEB/static"
  tar -xzf /data/src/frontend-dist.tar.gz -C "$WEB/static"
  echo "static files: $(find "$WEB/static" -type f | wc -l); index: $(test -f "$WEB/static/index.html" && echo yes || echo no)"
else
  echo "no frontend dist uploaded yet; backend only"
fi

echo "== venv =="
if [ ! -x "$WEB/venv/bin/python" ]; then
  python3 -m venv "$WEB/venv"
fi
"$WEB/venv/bin/python" -m pip install --disable-pip-version-check --no-cache-dir -q \
  -i https://repo.huaweicloud.com/repository/pypi/simple --trusted-host repo.huaweicloud.com \
  -r "$WEB/backend/requirements.txt"
"$WEB/venv/bin/python" -c 'import fastapi, uvicorn, pymysql, requests, pydantic, numpy; print("deps ok", fastapi.__version__, uvicorn.__version__)'

echo "== environment =="
cat > /etc/cpw/cpw.env <<ENV
CPW_HOST=0.0.0.0
CPW_PORT=8000
CPW_WORKERS=1
CPW_LOG_LEVEL=INFO
CPW_DB_HOST=192.168.0.168
CPW_DB_PORT=3306
CPW_DB_USER=cpw_api
CPW_DB_PASSWORD=$MYSQL_API_PASSWORD
CPW_DB_NAME=cpw_app
CPW_HBASE_URL=http://192.168.0.168:8085
CPW_HIVE_HOST=192.168.0.168
CPW_HIVE_PORT=10000
CPW_META_PATH=/data/cpw/state/run_meta.json
CPW_MAP_SCALES_PATH=/data/cpw/state/map_scales.json
CPW_SCORE_META_PATH=/data/cpw/state/score_meta.json
CPW_STATIC_DIR=$WEB/static
CPW_STREET_PREFER_HBASE=true
ENV
chmod 0600 /etc/cpw/cpw.env

echo "== UFW: allow TCP 8000 for 0.0.0.0 exposure (latest user request) =="
if ! ufw status | grep -qE '^8000/tcp'; then
  ufw allow 8000/tcp comment 'CPW web 0.0.0.0 all interfaces (user request)'
fi
ufw status | grep -E 'Status:|8000/tcp' || true

echo "== install service =="
if [ -f /data/src/cpw-web.service ]; then
  install -m 0644 /data/src/cpw-web.service /etc/systemd/system/cpw-web.service
fi
systemctl daemon-reload
systemctl enable cpw-web >/dev/null 2>&1 || true
systemctl restart cpw-web
for i in $(seq 1 30); do
  if ss -lnt | grep -q '0\.0\.0\.0:8000'; then break; fi
  sleep 1
done
sleep 2
echo "== status =="
systemctl status cpw-web --no-pager | grep -E 'Active:|Main PID|Loaded:' || true
ss -lntp | grep ':8000\b' || true
echo "== root =="
curl -sS -m 8 -o /tmp/web-root.out -w 'HTTP %{http_code} bytes=%{size_download}\n' http://127.0.0.1:8000/ || true
head -c 200 /tmp/web-root.out; echo
echo "== health =="
curl -sS -m 10 http://127.0.0.1:8000/api/v1/health || true
echo
echo "== openapi =="
curl -sS -m 10 http://127.0.0.1:8000/openapi.json | python3 -c 'import sys,json; d=json.load(sys.stdin); print("paths",len(d.get("paths",{}))); print("title",d["info"]["title"])' || true
echo "== LAN bind check (expect 200: all interfaces 0.0.0.0) =="
curl -sS -m 4 -o /dev/null -w 'LAN 192.168.0.168:8000 HTTP %{http_code}\n' http://192.168.0.168:8000/ || echo "LAN 192.168.0.168:8000 refused"
echo "== public check (expect 200 after UFW allow; may still be blocked by cloud security group) =="
curl -sS -m 4 -o /dev/null -w 'PUBLIC 116.63.111.56:8000 HTTP %{http_code}\n' http://116.63.111.56:8000/ || echo "public 116.63.111.56:8000 blocked (check cloud security group)"
echo "== recent web log =="
tail -15 "$WEB/logs/web.err.log" 2>/dev/null || true
tail -8 "$WEB/logs/web.out.log" 2>/dev/null || true
