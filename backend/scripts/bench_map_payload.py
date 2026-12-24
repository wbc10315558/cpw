"""地图帧负载基准：用真实 build_map_grid + Pydantic 校验/序列化，量化 28,110 点帧的体积与耗时。

用法（在 backend 目录）::

    python scripts/bench_map_payload.py

不依赖 MySQL/HBase；使用合成数据（28,110 网格 / 5,000 有桩网格），仅用于评估契约
“响应 ≤600KB（gzip 前）”与缓存设计的现实约束。
"""

from __future__ import annotations

import gzip
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import Settings  # noqa: E402
from app.schemas import MapGridResponse  # noqa: E402
from app.services.maps import build_map_grid  # noqa: E402

N_DAILY = 28110
N_SLOT = 5000
SLOTS = 96


class StubSession:
    def __init__(self, rows):
        self.rows = rows
        self.calls = 0

    def query(self, sql, params=None):
        self.calls += 1
        return self.rows

    def query_one(self, sql, params=None):
        rows = self.query(sql, params)
        return rows[0] if rows else None


class StubScales:
    def __init__(self, vmax):
        self.vmax = vmax
        self.calls = 0

    def get_vmax(self, session, dt, mode, metric):
        self.calls += 1
        return self.vmax


def make_daily_rows():
    rng = random.Random(42)
    rows = []
    for i in range(N_DAILY):
        lon = round(121.10 + (i % 420) * 0.0021, 5)
        lat = round(30.70 + (i // 420) * 0.012, 5)
        # 约 60% 网格为 0（无桩/无电量），其余近似指数分布（长尾）
        energy = 0.0 if i % 5 < 3 else round(rng.expovariate(1.0 / 3500.0), 2)
        # build_map_grid 的查询把指标列别名为 v
        rows.append({"grid_id": f"{100 + i % 300}_{100 + i // 300}", "lon": lon, "lat": lat, "v": energy})
    rows.sort(key=lambda r: r["grid_id"])
    return rows


def make_slot_rows():
    rng = random.Random(7)
    rows = []
    for i in range(N_SLOT):
        lon = round(121.10 + (i % 100) * 0.0021, 5)
        lat = round(30.70 + (i // 100) * 0.012, 5)
        load = None if i % 9 == 0 else round(rng.uniform(5.0, 600.0), 2)
        rows.append({"grid_id": f"{200 + i % 100}_{300 + i // 100}", "lon": lon, "lat": lat, "v": load})
    rows.sort(key=lambda r: r["grid_id"])
    return rows


def bench(label, rows, metric, vmax, slot=0):
    settings = Settings()
    session = StubSession(rows)
    scales = StubScales(vmax)
    t0 = time.perf_counter()
    payload = build_map_grid(session, settings, scales, dt=settings.latest_dt, slot=slot, metric=metric)
    t_build = (time.perf_counter() - t0) * 1000.0

    t1 = time.perf_counter()
    model = MapGridResponse.model_validate(payload)
    raw = model.model_dump_json().encode("utf-8")
    t_ser = (time.perf_counter() - t1) * 1000.0
    gz = gzip.compress(raw, compresslevel=6)
    gz1 = gzip.compress(raw, compresslevel=1)

    stats = payload["stats"]
    print(f"\n[{label}] metric={metric} slot={slot} vmax={vmax}")
    print(f"  points={len(payload['points'])} stats={stats}")
    print(f"  build_map_grid: {t_build:.1f} ms | pydantic validate+serialize: {t_ser:.1f} ms")
    print(f"  raw JSON: {len(raw) / 1024:.1f} KB ({len(raw):,} bytes) | avg {len(raw) / max(1, len(payload['points'])):.1f} B/point")
    print(f"  gzip-6:   {len(gz) / 1024:.1f} KB ({len(gz):,} bytes) | gzip-1: {len(gz1) / 1024:.1f} KB | ratio {len(raw) / len(gz):.2f}x")
    return {"points": len(payload["points"]), "raw_kb": len(raw) / 1024, "gzip_kb": len(gz) / 1024,
            "build_ms": t_build, "ser_ms": t_ser}


def main():
    print("=" * 78)
    print("CPW /map/grid payload benchmark — synthetic data, real service+model code")
    print("=" * 78)
    daily = bench("daily 28,110 grids", make_daily_rows(), "energy", 50000.0, slot=0)
    slots = bench("slot 5,000 pile grids", make_slot_rows(), "charge_load", 400.0, slot=72)
    print("\n--- notes ---")
    print("contract target: <= 600 KB (pre-gzip) for /map/grid.")
    print(f"daily raw JSON = {daily['raw_kb']:.0f} KB (>600 KB); gzip-6 = {daily['gzip_kb']:.0f} KB on the wire.")
    print("28,110 points x 5 fields cannot fit 600 KB pre-gzip (~21 B/point budget); gzip + server-side")
    print("serialized-frame cache is the practical mitigation. See backend/README.md '性能与已知取舍'.")
    print(f"slot frame: raw {slots['raw_kb']:.0f} KB, gzip-6 {slots['gzip_kb']:.0f} KB, build {slots['build_ms']:.1f} ms.")


if __name__ == "__main__":
    main()
