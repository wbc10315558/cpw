"""进程内 TTL + LRU 缓存。

用于：
* ``/map/grid`` 的序列化 JSON 字节（每 dt + slot + metric 一份）；
* ``/map/districts`` 的响应；
* ``/forecast`` 的重聚合结果；
* 缺省 ``map_scales.json`` 时由 DB 计算的 p99 上限。

线程安全（FastAPI 同步端点运行在线程池中，可能并发访问）。
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from typing import Any, Hashable

_MISSING = object()


class TTLCache:
    """有界 TTL + LRU 缓存；过期条目在读取时惰性淘汰。"""

    def __init__(self, max_entries: int = 128, default_ttl: float = 300.0) -> None:
        self._max_entries = max(1, int(max_entries))
        self._default_ttl = float(default_ttl)
        self._data: "OrderedDict[Hashable, tuple[float, Any]]" = OrderedDict()
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    def get(self, key: Hashable, default: Any = None) -> Any:
        now = time.monotonic()
        with self._lock:
            item = self._data.get(key, _MISSING)
            if item is _MISSING:
                self.misses += 1
                return default
            expires_at, value = item  # type: ignore[misc]
            if expires_at <= now:
                self._data.pop(key, None)
                self.misses += 1
                return default
            self._data.move_to_end(key)
            self.hits += 1
            return value

    def set(self, key: Hashable, value: Any, ttl: float | None = None) -> None:
        expires_at = time.monotonic() + (self._default_ttl if ttl is None else float(ttl))
        with self._lock:
            self._data[key] = (expires_at, value)
            self._data.move_to_end(key)
            while len(self._data) > self._max_entries:
                self._data.popitem(last=False)

    def delete(self, key: Hashable) -> None:
        with self._lock:
            self._data.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._data)

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {"entries": len(self._data), "max_entries": self._max_entries,
                    "hits": self.hits, "misses": self.misses}
