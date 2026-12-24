#!/usr/bin/env bash
# 自检：解释器、依赖、glibc 与磁盘空间。
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$HERE/runtime/python/bin/python3.10"
fail=0

echo "包目录: $HERE"
echo "系统:   $(uname -srm)"

# glibc 版本（不同发行版输出位置不一，多路兜底）
GLIBC="$( (ldd --version 2>/dev/null || getconf GNU_LIBC_VERSION 2>/dev/null) | head -1)"
echo "glibc:  ${GLIBC:-未知}"

if [ ! -x "$PY" ]; then
  echo "错误: 运行时不存在或不可执行 → $PY" >&2
  exit 1
fi
echo "Python: $("$PY" -V 2>&1)"

if ! "$PY" -c "import numpy, pandas, shapely" 2>/dev/null; then
  echo "错误: 依赖缺失（numpy/pandas/shapely）" >&2
  exit 1
fi
"$PY" -c "import numpy, pandas, shapely; print('依赖:   numpy', numpy.__version__, '| pandas', pandas.__version__, '| shapely', shapely.__version__)"

"$PY" -c "import numpy as np; print('自检:   numpy', np.arange(5).sum() == 10)"
"$PY" -c "import pandas as pd; print('自检:   pandas', pd.DataFrame({'a':[1,2]}).a.sum() == 3)"
"$PY" -c "import shapely; print('自检:   shapely', shapely.geometry.Point(0,0).buffer(1).area > 3)"

# 磁盘空间：输出约 3.7 GB，要求 ≥ 6 GB
avail_gb=$(df -Pk "$HERE" | awk 'NR==2 {print int($4/1024/1024)}')
if [ "$avail_gb" -ge 6 ]; then
  echo "磁盘:   可用 ${avail_gb} GB（需要 ≥ 6 GB）OK"
else
  echo "磁盘:   可用 ${avail_gb} GB，不足 6 GB" >&2
  fail=1
fi

echo
if [ "$fail" -eq 0 ]; then
  echo "自检通过，可以执行 ./run_all.sh"
else
  echo "自检未通过，请先解决上述问题" >&2
fi
exit "$fail"
