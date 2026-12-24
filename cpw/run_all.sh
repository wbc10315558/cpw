#!/usr/bin/env bash
# 一键生成车桩网一周全量数据。解压后执行: ./run_all.sh
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$HERE/runtime/python/bin/python3.10"
WORK="$HERE/00-数据构造"

if [ ! -x "$PY" ]; then
  echo "运行时不存在或不可执行: $PY" >&2
  exit 1
fi

avail_gb=$(df -Pk "$HERE" | awk 'NR==2 {print int($4 / 1024 / 1024)}')
if [ "$avail_gb" -lt 6 ]; then
  echo "磁盘可用空间 ${avail_gb}GB，生成数据至少需要 6GB。" >&2
  exit 1
fi

echo "Python: $("$PY" -V 2>&1)"
"$PY" -c "import numpy, pandas, shapely; print('numpy', numpy.__version__, '| pandas', pandas.__version__, '| shapely', shapely.__version__)"

mkdir -p "$HERE/01-数据"
cd "$WORK"

echo "== 1/6 网格主数据 =="
"$PY" build_1_grid.py
echo "== 2/6 充电站与充电桩 =="
"$PY" build_2_pile.py
echo "== 3/6 车侧 15 分钟宽表 =="
"$PY" build_3_vehicle.py
echo "== 4/6 桩侧/网侧 15 分钟宽表 =="
"$PY" build_4_power.py
echo "== 5/6 HBase 导出 =="
"$PY" build_5_hbase.py
echo "== 6/6 全量校验 =="
"$PY" verify_data.py

echo
echo "完成。数据目录: $HERE/01-数据"
echo "校验结果: $WORK/校验结果.json"
echo "基线对照: $WORK/校验结果.reference.json"
