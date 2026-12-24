#!/usr/bin/env bash
# 在有源码的仓库根目录运行：构建并打包 09-web.sh / data-pipeline 需要的资源归档。
# 生成 deploy/dist/{backend.tar.gz,frontend-dist.tar.gz,pipeline.tar.gz}；不生成隐藏秘密。
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${CPW_ARTIFACT_OUT:-$REPO/deploy/dist}"
mkdir -p "$OUT"
need() { command -v "$1" >/dev/null 2>&1 || { echo "缺少命令 $1；$2" >&2; exit 1; }; }
need tar "请安装 tar"; need npm "前端构建需要 Node/npm；没有 npm 时可把已构建的 frontend/dist 放到仓库后重新运行本脚本。"

if [[ ! -s "$REPO/frontend/dist/index.html" || "${CPW_FORCE_FRONTEND_BUILD:-0}" == "1" ]]; then
  echo "[build] 前端 npm build（需要 Node/npm）"
  ( cd "$REPO/frontend"; if [[ ! -d node_modules ]]; then npm ci; fi; npm run build )
fi
[[ -s "$REPO/frontend/dist/index.html" ]] || { echo "前端构建产物缺失: $REPO/frontend/dist/index.html" >&2; exit 1; }

echo "[build] backend.tar.gz"
tar -czf "$OUT/backend.tar.gz" -C "$REPO/backend" --exclude='.venv' --exclude='__pycache__' --exclude='.pytest_cache' app run.py requirements.txt .env.example scripts tests pytest.ini README.md
echo "[build] frontend-dist.tar.gz"
tar -czf "$OUT/frontend-dist.tar.gz" -C "$REPO/frontend/dist" .
echo "[build] pipeline.tar.gz（data-pipeline 长流程单独使用）"
tar -czf "$OUT/pipeline.tar.gz" -C "$REPO/data-pipeline" sql remote scripts vendor
ls -lh "$OUT"
cat <<EOF

构建完成。把归档上传到服务器（目标路径可由 deploy/deploy.env 覆盖）:
  scp "$OUT/backend.tar.gz" root@bigdata:/data/src/backend.tar.gz
  scp "$OUT/frontend-dist.tar.gz" root@bigdata:/data/src/frontend-dist.tar.gz
  # data-pipeline 可选（按 data-pipeline/README 单独执行）:
  ssh root@bigdata 'mkdir -p /data/cpw/pkg'
  scp "$OUT/pipeline.tar.gz" root@bigdata:/data/cpw/pkg/pipeline.tar.gz

说明: 本脚本只打包前端静态构建产物/后端源码/data-pipeline 脚本；不包含任何 secrets 或原始 CSV。
frontend/dist 若不存在，需在装有 Node/npm 的机器执行本脚本（或手工 npm ci && npm run build）。
EOF
