#!/usr/bin/env bash
# 09: 部署 Web（FastAPI + 构建后的前端静态文件），安装/启用 cpw-web.service。
# 需要两个已构建归档（缺失时本脚本给出明确的构建/上传提示，不会静默失败）。
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/common.sh"
need_root; need_cmd systemctl; need_cmd python3; need_cmd tar
load_secrets
require_archive_with_hint "$CPW_BACKEND_ARCHIVE" "后端源码包" "后端包由仓库 backend/ 目录构包（build-artifacts.sh 会做），不是二进制秘密文件。"
require_archive_with_hint "$CPW_FRONTEND_ARCHIVE" "前端构建产物包" "需要先 npm run build（需要 Node/npm）后打包 frontend/dist；build-artifacts.sh 可生成。"

WEB="$CPW_WEB_DIR"
install -d -m 0755 "$WEB/backend" "$WEB/static" "$WEB/logs" "$CPW_ETC_DIR" "$CPW_DATA_ROOT/cpw/state"
systemctl stop cpw-web >/dev/null 2>&1 || true
rm -rf "$WEB/backend" "$WEB/static"; mkdir -p "$WEB/backend" "$WEB/static"
tar -xzf "$CPW_BACKEND_ARCHIVE" -C "$WEB/backend"
test -f "$WEB/backend/run.py" && test -f "$WEB/backend/app/main.py" || die "后端包结构不正确（需含 run.py 与 app/main.py）: $CPW_BACKEND_ARCHIVE"
tar -xzf "$CPW_FRONTEND_ARCHIVE" -C "$WEB/static"
test -s "$WEB/static/index.html" || die "前端包缺少 index.html: $CPW_FRONTEND_ARCHIVE"

log "创建/更新 Web venv 并安装 backend/requirements.txt"
if [[ ! -x "$WEB/venv/bin/python" ]]; then python3 -m venv "$WEB/venv"; fi
"$WEB/venv/bin/python" -m pip install --disable-pip-version-check --no-cache-dir -q \
  -i "$CPW_PIP_INDEX_URL" --trusted-host "$CPW_PIP_TRUSTED_HOST" -r "$WEB/backend/requirements.txt" || die "Web 依赖安装失败（检查网络/CPW_PIP_INDEX_URL）"
"$WEB/venv/bin/python" -c 'import fastapi, uvicorn, pymysql, requests, pydantic, numpy; print("deps ok", fastapi.__version__, uvicorn.__version__)'

cat > "$CPW_ETC_DIR/cpw.env" <<ENV
CPW_HOST=$CPW_WEB_HOST
CPW_PORT=$CPW_WEB_PORT
CPW_WORKERS=$CPW_WEB_WORKERS
CPW_LOG_LEVEL=INFO
CPW_DB_HOST=$CPW_HOST_IP
CPW_DB_PORT=3306
CPW_DB_USER=cpw_api
CPW_DB_PASSWORD=$MYSQL_API_PASSWORD
CPW_DB_NAME=cpw_app
CPW_HBASE_URL=http://${CPW_HOST_IP}:8085
CPW_HIVE_HOST=$CPW_HOST_IP
CPW_HIVE_PORT=10000
CPW_META_PATH=$CPW_DATA_ROOT/cpw/state/run_meta.json
CPW_MAP_SCALES_PATH=$CPW_DATA_ROOT/cpw/state/map_scales.json
CPW_SCORE_META_PATH=$CPW_DATA_ROOT/cpw/state/score_meta.json
CPW_PILE_OPS_PATH=$CPW_DATA_ROOT/cpw/state/pile_ops_15min.json
CPW_STATIC_DIR=$WEB/static
CPW_STREET_PREFER_HBASE=true
ENV
chmod 0600 "$CPW_ETC_DIR/cpw.env"
install -m 0644 "$CPW_DEPLOY_DIR/systemd/cpw-web.service" /etc/systemd/system/cpw-web.service
systemctl daemon-reload
systemctl enable cpw-web >/dev/null 2>&1 || true
systemctl restart cpw-web
for _ in $(seq 1 30); do ss -lnt | grep -q ":${CPW_WEB_PORT}\b" && break; sleep 1; done
sleep 2
systemctl is-active --quiet cpw-web || { journalctl -u cpw-web -n 40 --no-pager; die "cpw-web 未启动"; }
log "cpw-web 已启动: $(systemctl is-active cpw-web)，监听 :$CPW_WEB_PORT"
curl -sS -m 8 -o /dev/null -w "GET / HTTP %{http_code} bytes=%{size_download}\n" "http://127.0.0.1:${CPW_WEB_PORT}/" || true
curl -sS -m 10 "http://127.0.0.1:${CPW_WEB_PORT}/api/v1/health" | head -c 500; echo
log "完成。注意：若数据 pipeline 尚未装载，/health 会是 degraded；这不是 Web 安装失败。数据生成见 10-generate-data.sh，长流程 data-pipeline 见 data-pipeline/README。"
