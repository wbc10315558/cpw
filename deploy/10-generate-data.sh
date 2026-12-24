#!/usr/bin/env bash
# 10: 用仓库自带的 cpw 数据构造脚本生成原始数据（不需要下载/提供 CSV）。
# 生成约 3.4GB、6 个阶段，预计 20~40 分钟；请用 /data 所在磁盘有 ≥10GB 可用空间。
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/common.sh"
need_root; need_cmd python3.10; need_cmd tar
GEN_HOME="$CPW_SRC_DIR"
SRC="$CPW_REPO_ROOT/cpw"
[[ -x "$SRC/run_all.sh" && -d "$SRC/00-数据构造" ]] || die "仓库缺少生成器 $SRC/run_all.sh 或 $SRC/00-数据构造"
install -d -m 0755 "$GEN_HOME"
if [[ "$(realpath -m "$SRC")" != "$(realpath -m "$GEN_HOME")" ]]; then
  log "把仓库里的生成器源码复制到 $GEN_HOME（不复制任何未入库 CSV/runtime）"
  cp -a "$SRC/run_all.sh" "$GEN_HOME/run_all.sh"
  cp -a "$SRC/requirements.txt" "$GEN_HOME/requirements.txt"
  rm -rf "$GEN_HOME/00-数据构造"
  cp -a "$SRC/00-数据构造" "$GEN_HOME/00-数据构造"
fi
chmod +x "$GEN_HOME/run_all.sh"

PY="$GEN_HOME/runtime/python/bin/python3.10"
if [[ ! -x "$PY" ]]; then
  log "创建生成器 Python 3.10 venv（$GEN_HOME/runtime/python）并安装 cpw/requirements.txt"
  python3.10 -m venv "$GEN_HOME/runtime/python"
  ln -sfn python "$GEN_HOME/runtime/python/bin/python3.10"
  "$GEN_HOME/runtime/python/bin/python" -m pip install --disable-pip-version-check -q \
    -i "$CPW_PIP_INDEX_URL" --trusted-host "$CPW_PIP_TRUSTED_HOST" -r "$GEN_HOME/requirements.txt" || die "生成器依赖安装失败（检查网络/CPW_PIP_INDEX_URL）"
fi
"$PY" -c 'import numpy, pandas, shapely; print("generator deps:", numpy.__version__, pandas.__version__, shapely.__version__)' || die "生成器运行时缺少 numpy/pandas/shapely"

STAMP="$GEN_HOME/01-数据/ods/vehicle/dt=20260907/vehicle_15min.csv"
if [[ -s "$STAMP" && -f "$GEN_HOME/00-数据构造/校验结果.json" && "${CPW_FORCE_GENERATE:-0}" != "1" ]]; then
  log "检测到已生成完整数据（$STAMP 与校验结果.json）；跳过生成。需要重生成请设置 CPW_FORCE_GENERATE=1。"
  exit 0
fi
log "开始生成数据（无 CSV 输入；约 20~40 分钟）→ 日志 $GEN_HOME/generate-$(date +%Y%m%d-%H%M%S).log"
LOG="$GEN_HOME/generate-$(date +%Y%m%d-%H%M%S).log"
bash "$GEN_HOME/run_all.sh" 2>&1 | tee "$LOG"
[[ -s "$STAMP" ]] || die "生成完成后未找到 $STAMP；请检查日志 $LOG"
log "数据生成完成: $GEN_HOME/01-数据；校验基线: $GEN_HOME/00-数据构造/校验结果.json"
log "下一步：按 data-pipeline/README 把生成的 CSV 上传 HDFS 并执行 Hive/MySQL/HBase 数据装载；本仓库的 deploy/ 模块当前整合到基础设施/配置/systemd/Web/数据生成，未把长时间 data-pipeline 全流程并入单一脚本。"
