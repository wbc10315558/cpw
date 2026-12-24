"""便捷启动入口：``python run.py``。

默认监听回环地址 ``127.0.0.1:8000``（仅本机/SSH 隧道可达，不暴露到内网或公网）；可用环境变量覆盖::

    CPW_HOST=192.168.0.168 CPW_PORT=8000 python run.py   # 仅显式需要内网直连时

等价命令::

    python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

环境变量：CPW_HOST / CPW_PORT / CPW_WORKERS / CPW_RELOAD / CPW_LOG_LEVEL。
配置项（CPW_DB_PASSWORD 等）见 app/config.py 与 README.md。
"""

from __future__ import annotations

import os
import sys


def main() -> int:
    try:
        import uvicorn
    except ImportError:  # pragma: no cover
        print("缺少依赖：请先执行  pip install -r requirements.txt", file=sys.stderr)
        return 1

    host = os.environ.get("CPW_HOST", "127.0.0.1").strip() or "127.0.0.1"
    try:
        port = int(os.environ.get("CPW_PORT", "8000"))
    except ValueError:
        port = 8000
    log_level = os.environ.get("CPW_LOG_LEVEL", "info").strip().lower() or "info"
    reload_flag = os.environ.get("CPW_RELOAD", "0").strip().lower() in ("1", "true", "yes", "on")
    try:
        workers = int(os.environ.get("CPW_WORKERS", "1"))
    except ValueError:
        workers = 1
    if reload_flag:
        workers = 1

    print(f"[cpw] starting {host}:{port} (workers={workers}, reload={reload_flag}, log_level={log_level})")
    uvicorn.run(
        "app.main:app",
        host=host,
        port=port,
        workers=workers,
        reload=reload_flag,
        log_level=log_level,
        access_log=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
