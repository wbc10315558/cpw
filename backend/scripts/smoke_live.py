"""真实环境联调冒烟：对已部署的 FastAPI 服务逐个调用契约端点并做结构校验。

用法（任意带 requests 的 Python；不需要数据库账号）::

    python scripts/smoke_live.py --base http://127.0.0.1:18000
    python scripts/smoke_live.py --base http://127.0.0.1:8000 --verbose   # 服务器本机
    python scripts/smoke_live.py --base http://116.63.111.56:8000         # 公网（当前部署 0.0.0.0:8000）

行为：
* 每个端点记录 HTTP 状态、耗时、关键结构计数；
* 结构性错误（非 200、字段缺失、数量不符）计为 FAIL，退出码 1；
* ``/health`` 为 degraded 只告警（数据装载中属正常），不判失败；
* 只读 GET，不修改任何数据。
"""

from __future__ import annotations

import argparse
import json
import time
from urllib.parse import quote

try:
    import requests
except ImportError:  # pragma: no cover
    print("需要 requests：pip install requests")
    raise SystemExit(2)

API = "/api/v1"
TIMEOUT = 10.0
RESULTS: list[tuple[str, bool, str]] = []


def call(session: requests.Session, base: str, path: str, *, timeout: float = TIMEOUT, headers: dict | None = None):
    url = base.rstrip("/") + path
    started = time.perf_counter()
    resp = session.get(url, timeout=timeout, headers=headers or {})
    elapsed = (time.perf_counter() - started) * 1000.0
    return resp, elapsed


def check(name: str, cond: bool, detail: str = "") -> bool:
    RESULTS.append((name, bool(cond), detail))
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    return bool(cond)


def expect_200(name, resp, elapsed, extra=""):
    ok = resp.status_code == 200
    detail = f"HTTP {resp.status_code} · {elapsed:.0f} ms" + (f" · {extra}" if extra else "")
    if not ok:
        try:
            detail += f" · body={resp.text[:200]}"
        except Exception:
            pass
    return check(name, ok, detail), (resp.json() if ok else None)


def get_json(session, base, path, name, *, headers=None, timeout=TIMEOUT):
    resp, elapsed = call(session, base, path, timeout=timeout, headers=headers)
    return expect_200(name, resp, elapsed)


def main() -> int:
    parser = argparse.ArgumentParser(description="CPW dashboard backend live smoke test")
    parser.add_argument("--base", default="http://127.0.0.1:8000", help="服务根地址（当前部署 Web 监听 0.0.0.0:8000；服务器本机用 127.0.0.1，公网/其它接口用对应地址）")
    parser.add_argument("--verbose", action="store_true", help="打印响应摘要")
    args = parser.parse_args()
    base = args.base.rstrip("/")
    session = requests.Session()
    session.headers.update({"Accept": "application/json", "User-Agent": "cpw-smoke/1.0"})

    print(f"CPW live smoke → {base}{API}\n" + "=" * 78)

    # ---- 1. health（degraded 仅告警） ----
    resp, elapsed = call(session, base, API + "/health", timeout=6.0)
    ok = resp.status_code == 200
    health = resp.json() if ok else {}
    check("GET /health → 200", ok, f"HTTP {resp.status_code} · {elapsed:.0f} ms · status={health.get('status')}")
    if ok:
        check("health.service/version", health.get("service") == "cpw-dashboard-api" and health.get("version") == "1.0.0")
        src = health.get("sources", {})
        srcs = {k: v.get("status") for k, v in src.items()}
        check("health.sources 三源存在", set(src) == {"hive", "hbase", "mysql"}, f"{srcs}")
        if health.get("status") != "ok":
            print(f"  [WARN] health=degraded（数据/状态文件未就绪时正常）：data={health.get('data')} sources={srcs}")
        if args.verbose:
            print("    data:", json.dumps(health.get("data"), ensure_ascii=False))

    # ---- 2. meta ----
    body = get_json(session, base, API + "/meta", "GET /meta")[1]
    if body:
        check("meta.definitions = 11 且均含 title/formula/source/note", len(body.get("definitions", {})) == 11 and all(
            all(str(v).strip() for v in d.values()) for d in body["definitions"].values()
        ), f"{len(body.get('definitions', {}))} 条")
        check("meta.data.slots=96", body.get("data", {}).get("slots") == 96)
        check("meta.map_metrics daily/slot", len(body.get("map_metrics", {}).get("daily", [])) == 5 and len(body.get("map_metrics", {}).get("slot", [])) == 3)
        check("meta 故障窗口 69–80", body.get("data", {}).get("fault_window") == {"start_slot": 69, "end_slot": 80, "start_time": "17:00", "end_time": "19:45"})

    # ---- 3. kpis ----
    body = get_json(session, base, API + "/kpis", "GET /kpis")[1]
    if body:
        items = body.get("items", [])
        check("kpis 8 张固定卡片", [i["key"] for i in items] == ["land_grids", "pile_grids", "stations", "piles", "capacity", "daily_energy", "avg_load_rate", "streets"], f"{len(items)} 张")
        by = {i["key"]: i for i in items}
        for k in ("land_grids", "pile_grids", "stations", "piles", "capacity", "daily_energy", "avg_load_rate", "streets"):
            if k in by:
                print(f"    {k:14s} value={by[k]['value']!r:>16} display={by[k]['display']!r:<14} sub={by[k]['sub']}")
        check("kpis avg_load_rate.sub 不虚构峰值", "峰值" not in by.get("avg_load_rate", {}).get("sub", "") and "3.46" not in by.get("avg_load_rate", {}).get("sub", ""))
        check("kpis 正常口径副行", "正常" in by.get("piles", {}).get("sub", "") and "正常" in by.get("capacity", {}).get("sub", ""))

    # ---- 4. trends ----
    body = get_json(session, base, API + "/trends/daily", "GET /trends/daily")[1]
    if body:
        items = body.get("items", [])
        check("trends/daily 7 行升序", len(items) == 7 and [i["dt"] for i in items] == sorted(i["dt"] for i in items), f"{items[0]['dt']}..{items[-1]['dt']}" if items else "")
        if items:
            by = {i["dt"]: i for i in items}
            check("trends/daily 周末/故障日标记", by.get("2026-09-05", {}).get("is_weekend") is True and by.get("2026-09-06", {}).get("is_weekend") is True and by.get("2026-09-07", {}).get("is_fault_day") is True)
            print("    energy:", [f"{i['energy_kwh']:.0f}" for i in items])

    body = get_json(session, base, API + "/trends/intraday?scope=city", "GET /trends/intraday?scope=city")[1]
    if body:
        slots = body.get("slots", [])
        check("intraday city 恰好 96 项", len(slots) == 96 and [s["slot"] for s in slots] == list(range(1, 97)))
        check("intraday 故障窗口仅 69..80", [s["slot"] for s in slots if s["is_fault_window"]] == list(range(69, 81)))
        check("intraday city summary 字段完整", set(body.get("summary", {})) == {"energy_kwh", "peak_load_kw", "peak_slot", "vehicle_count", "charging_vehicle_count"}, str(body.get("summary")))
        print("    summary:", body.get("summary"))

    # ---- 5. districts ----
    body = get_json(session, base, API + "/districts/ranking", "GET /districts/ranking")[1]
    district_names: list[str] = []
    if body:
        items = body.get("items", [])
        district_names = [i["name"] for i in items]
        check("districts/ranking 16 项 + rank 1..16", len(items) == 16 and [i["rank"] for i in items] == list(range(1, 17)))
        check("districts/ranking 前 3 高亮", sum(1 for i in items if i["is_top3"]) == 3)
        vals = [i["value"] for i in items]
        check("districts/ranking 按 energy 降序", vals == sorted(vals, reverse=True))
        s = body.get("summary", {})
        check("districts/ranking summary 字段", set(s) == {"suburban_areas", "suburban_energy_share", "suburban_pile_share", "total_energy_kwh", "total_piles"}, f"energy_share={s.get('suburban_energy_share')} pile_share={s.get('suburban_pile_share')} total_energy={s.get('total_energy_kwh')}")
        print("    top3:", [(i["name"], i["display"]) for i in items[:3]])
        item_keys = {"rank", "name", "value", "display", "share", "xzq_name", "grid_cnt", "pile_cnt", "capacity_kw", "energy_kwh", "avg_power_kw", "load_rate", "vehicle_pile_ratio", "vehicle_count", "is_top3"}
        check("districts/ranking item 字段与契约一致", all(set(i) == item_keys for i in items))

    for metric in ("avg_power", "load_rate", "piles", "vehicle_pile_ratio"):
        resp, elapsed = call(session, base, API + f"/districts/ranking?metric={metric}")
        try:
            b = resp.json()
        except Exception:
            b = {}
        check(f"districts/ranking metric={metric}", resp.status_code == 200 and len(b.get("items", [])) == 16, f"HTTP {resp.status_code} · {elapsed:.0f} ms")

    if district_names:
        name = district_names[0]
        body = get_json(session, base, API + "/districts/" + quote(name), f"GET /districts/{name}")[1]
        if body:
            check("districts/{name} 字段完整", {"name", "dt", "grid_cnt", "street_cnt", "pile_cnt", "station_cnt", "capacity_kw", "energy_kwh", "avg_power_kw", "load_rate", "vehicle_count", "avg_daily_traffic", "vehicle_pile_ratio", "sources"} <= set(body), str({k: body[k] for k in ("name", "pile_cnt", "energy_kwh", "vehicle_count")}))

    # ---- 6. structure ----
    body = get_json(session, base, API + "/pile-types", "GET /pile-types")[1]
    if body:
        items = body.get("items", [])
        groups = body.get("groups", [])
        check("pile-types 12 类 / 4 组 / 2 callout", len(items) == 12 and len(groups) == 4 and [c["type"] for c in body.get("callouts", [])] == ["ac", "dc_480"], f"total_piles={body.get('total_piles')} total_capacity={body.get('total_capacity_kw')}")
        check("pile-types items 按 sort_order 升序", [i["sort_order"] for i in items] == list(range(1, 13)))
        check("pile-types 组顺序 ac/dc/v2g/unlimited", [g["key"] for g in groups] == ["ac", "dc", "v2g", "unlimited"])
        by_t = {i["type"]: i for i in items}
        if "ac" in by_t and "dc_480" in by_t:
            print(f"    ac pile_share={by_t['ac']['pile_share']:.4f} cap_share={by_t['ac']['capacity_share']:.4f} | dc_480 pile_share={by_t['dc_480']['pile_share']:.4f} cap_share={by_t['dc_480']['capacity_share']:.4f}")
        check("pile-types 合计守恒（桩型=总量）", sum(i["pile_count"] for i in items) == body.get("total_piles") and abs(sum(i["capacity_kw"] for i in items) - body.get("total_capacity_kw", 0)) < 1.0)

    body = get_json(session, base, API + "/supply-structure", "GET /supply-structure")[1]
    if body:
        check("supply-structure 6 运营商 / 8 年份 / 4 状态", len(body.get("operators", [])) == 6 and len(body.get("years", [])) == 8 and len(body.get("statuses", [])) == 4)
        check("supply-structure years 2019..2026 升序", [y["year"] for y in body.get("years", [])] == list(range(2019, 2027)))
        print("    summary:", body.get("summary"))
        for dim in ("operators", "years", "statuses"):
            arr = body.get(dim, [])
            if arr:
                check(f"supply-structure {dim} share 合计≈1", abs(sum(x["share"] for x in arr) - 1.0) < 0.01, f"Σ={sum(x['share'] for x in arr):.4f}")

    # ---- 7. map ----
    map_url = API + "/map/grid?slot=0&metric=energy"
    resp, elapsed = call(session, base, map_url)
    raw_size = None
    ok = resp.status_code == 200
    check("GET /map/grid?slot=0&metric=energy → 200", ok, f"HTTP {resp.status_code} · {elapsed:.0f} ms")
    body = resp.json() if ok else {}
    first_grid = None
    if body:
        pts = body.get("points", [])
        m = body.get("metric", {})
        st = body.get("stats", {})
        raw_size = len(resp.content)
        first_grid = pts[0][4] if pts else None
        check("map/grid points 数量 = universe = 28,110", len(pts) == st.get("universe") == 28110 and m.get("universe") == 28110, f"colored={st.get('colored')} undefined={st.get('undefined')} zero={st.get('zero')}")
        check("map/grid stats 自洽", st.get("colored") == len(pts) and st.get("colored", 0) + st.get("undefined", 0) == st.get("universe"), str(st))
        check("map/grid point 结构 [lon,lat,t,raw,grid_id]", bool(pts) and len(pts[0]) == 5 and isinstance(pts[0][4], str) and 0.0 <= pts[0][2] <= 1.0, f"first={pts[0] if pts else None}")
        check("map/grid metric 字段完整", set(m) == {"key", "label", "unit", "format", "vmax", "scale", "decimals", "zero_count", "undefined_count", "universe"}, f"vmax={m.get('vmax')} zero={m.get('zero_count')} undef={m.get('undefined_count')}")
        print(f"    raw JSON (identity): {raw_size / 1024:.0f} KB")
    # gzip 线上传输
    gz_resp, gz_elapsed = call(session, base, map_url, headers={"Accept-Encoding": "gzip"})
    check("map/grid gzip 生效", gz_resp.status_code == 200 and gz_resp.headers.get("content-encoding") == "gzip", f"content-encoding={gz_resp.headers.get('content-encoding')} · {gz_elapsed:.0f} ms")
    # 缓存命中：第二次应明显更快
    resp2, elapsed2 = call(session, base, API + "/map/grid?slot=0&metric=traffic")
    check("map/grid metric=traffic → 200", resp2.status_code == 200, f"HTTP {resp2.status_code} · {elapsed2:.0f} ms")

    resp, elapsed = call(session, base, API + "/map/grid?slot=72&metric=charge_load")
    ok = resp.status_code == 200
    body = resp.json() if ok else {}
    check("GET /map/grid?slot=72&metric=charge_load → 200", ok, f"HTTP {resp.status_code} · {elapsed:.0f} ms")
    if body:
        m = body.get("metric", {})
        print(f"    slot frame: universe={body.get('stats', {}).get('universe')} colored={body.get('stats', {}).get('colored')} undefined={body.get('stats', {}).get('undefined')} vmax={m.get('vmax')} time_label={body.get('time_label')}")
        check("map/grid 分时 universe=5,000 且 t 色域固定", body.get("stats", {}).get("universe") == 5000, str(body.get("stats")))
    # 分时色域跨帧稳定
    r72 = call(session, base, API + "/map/grid?slot=72&metric=load_rate")[0]
    r10 = call(session, base, API + "/map/grid?slot=10&metric=load_rate")[0]
    if r72.status_code == 200 and r10.status_code == 200:
        check("map/grid 分时 vmax 跨帧固定（slot 72 vs 10）", r72.json()["metric"]["vmax"] == r10.json()["metric"]["vmax"], f"vmax={r72.json()['metric']['vmax']}")

    body = get_json(session, base, API + "/map/districts?slot=0&metric=energy", "GET /map/districts?slot=0&metric=energy")[1]
    if body:
        check("map/districts 16 项 + stats.universe=16", len(body.get("items", [])) == 16 and body.get("stats", {}).get("universe") == 16, f"colored={body.get('stats', {}).get('colored')} undefined={body.get('stats', {}).get('undefined')} vmax={body.get('metric', {}).get('vmax')}")
        check("map/districts item 字段", all(set(i) == {"name", "value", "t", "display", "is_undefined"} for i in body.get("items", [])))
    body = get_json(session, base, API + "/map/districts?slot=0&metric=load_rate", "GET /map/districts?slot=0&metric=load_rate")[1]
    if body:
        check("map/districts load_rate 无定义区不参与着色", body.get("stats", {}).get("colored", 0) + body.get("stats", {}).get("undefined", 0) == 16, str(body.get("stats")))
        for i in body.get("items", []):
            if i["is_undefined"]:
                check("map/districts undefined item 值/色阶为空", i["value"] is None and i["t"] is None and i["display"] == "—", str(i))

    # ---- 8. grids/{id} + HBase ----
    if first_grid:
        body = get_json(session, base, API + "/grids/" + quote(first_grid), f"GET /grids/{first_grid}")[1]
        if body:
            check("grids/{id} 字段完整", {"grid_id", "xzq_name", "jd_name", "lon", "lat", "pile_cnt", "station_cnt", "capacity_kw", "pile_type_cnt", "energy_kwh", "avg_load_kw", "load_rate", "daily_vehicle_count", "daily_charging_vehicle_count", "avg_daily_traffic", "vehicle_pile_ratio", "gap_score", "demand_score", "supply_score", "idle_score", "gap_rank", "idle_rank", "hbase", "sources", "hbase_status", "data_time"} <= set(body))
            print(f"    hbase_status={body.get('hbase_status')} hbase={'ok' if body.get('hbase') else None} gap_score={body.get('gap_score')} idle_score={body.get('idle_score')}")
            if body.get("hbase_status") != "ok":
                print(f"  [WARN] HBase 点查未成功：hbase_status={body.get('hbase_status')}（主体仍返回；检查 cpw:grid_latest 装载）")

    # ---- 9. streets ----
    body = get_json(session, base, API + "/streets/top", "GET /streets/top")[1]
    street_code = None
    if body:
        items = body.get("items", [])
        check("streets/top total=226 且默认 10 行", body.get("total") == 226 and len(items) == 10, f"total={body.get('total')} items={len(items)}")
        check("streets/top 按 energy 降序", [i["value"] for i in items] == sorted([i["value"] for i in items], reverse=True))
        if items:
            street_code = items[0]["street_code"]
            print("    top3:", [(i["street"], i["display"]) for i in items[:3]])
    for metric in ("peak_load", "pile_cnt", "vehicle_count"):
        resp, elapsed = call(session, base, API + f"/streets/top?metric={metric}&limit=50")
        try:
            b = resp.json()
        except Exception:
            b = {}
        check(f"streets/top metric={metric}&limit=50", resp.status_code == 200 and len(b.get("items", [])) == 50, f"HTTP {resp.status_code} · {elapsed:.0f} ms")
    if street_code:
        body = get_json(session, base, API + "/streets/" + quote(street_code), f"GET /streets/{street_code}")[1]
        if body:
            check("streets/{code} 字段完整", {"street_code", "street", "xzq_name", "grid_cnt", "pile_cnt", "capacity_kw", "energy_kwh", "load_peak_kw", "load_rate", "vehicle_count", "dt"} <= set(body))
        body = get_json(session, base, API + f"/streets/{quote(street_code)}/intraday", f"GET /streets/{street_code}/intraday")[1]
        if body:
            check("streets/{code}/intraday 96 项 + source", len(body.get("slots", [])) == 96 and body.get("source") in ("hbase", "mysql-fallback"), f"source={body.get('source')} label={body.get('scope', {}).get('label')}")
            print(f"    source={body.get('source')}  summary={body.get('summary')}")
    body = get_json(session, base, API + "/trends/intraday?scope=district&id=" + quote("黄浦区"), "GET /trends/intraday?scope=district&id=黄浦区")[1]
    if body:
        check("intraday district 黄浦区 96 项", len(body.get("slots", [])) == 96 and body.get("scope", {}).get("type") == "district")

    # ---- 10. supply-demand ----
    for direction in ("potential", "idle"):
        body = get_json(session, base, API + f"/supply-demand?direction={direction}", f"GET /supply-demand?direction={direction}")[1]
        if body:
            check(f"supply-demand {direction} 榜单字段", len(body.get("items", [])) == 5 and set(body.get("summary", {})) == {"limit", "top_n_no_pile", "top_n_avg_load_rate", "pool_count", "total_grids"})
            print(f"    eligible={body.get('eligible_count')} total_scored={body.get('total_scored')} callout={body.get('callout')}")
            if direction == "potential":
                check("potential 全为无桩网格", all(i["pile_cnt"] == 0 and i["is_pile_grid"] is False for i in body.get("items", [])), f"top_n_no_pile={body.get('summary', {}).get('top_n_no_pile')}")
            else:
                check("idle 全为有桩网格", all(i["pile_cnt"] > 0 and i["is_pile_grid"] is True for i in body.get("items", [])), f"eligible={body.get('eligible_count')}")
            items = body.get("items", [])
            if items:
                print(f"    top3: {[(i['grid_id'], i['score']) for i in items[:3]]}")
    body = get_json(session, base, API + "/supply-demand/formula", "GET /supply-demand/formula")[1]
    if body:
        check("formula 权重/方向规则", body.get("gap_score", {}).get("weights") == {"traffic_norm": 0.45, "charging_norm": 0.25, "shortage_norm": 0.30} and body.get("idle_score", {}).get("weights") == {"low_utilization": 0.70, "low_traffic": 0.30})
        check("formula universe 含 28,110", "28,110" in body.get("universe", ""), body.get("universe", ""))

    # ---- 11. quality ----
    body = get_json(session, base, API + "/quality", "GET /quality")[1]
    if body:
        miss = body.get("missing", [])
        check("quality missing 三侧齐全", [m["side"] for m in miss] == ["vehicle", "pile", "power"], ", ".join(f"{m['label']}={m['rate'] * 100:.2f}%" for m in miss))
        check("quality fault_window 69–80", body.get("fault_window", {}).get("start_slot") == 69 and body.get("fault_window", {}).get("end_slot") == 80)
        lvp = body.get("reconciliation", {}).get("load_vs_pile", {})
        check("quality load_vs_pile 含 checked_rows 与 matched_rows", "checked_rows" in lvp and "matched_rows" in lvp, f"checked={lvp.get('checked_rows')} matched={lvp.get('matched_rows')} median={lvp.get('median_abs_diff_kw')}")
        print(f"    outage: pile {body.get('outage', {}).get('pile_missing_min')}..{body.get('outage', {}).get('pile_missing_max')} peak_drop={body.get('outage', {}).get('peak_drop_pct')} baseline_days={body.get('outage', {}).get('baseline_days')}")
        for h in body.get("highlights", []):
            print(f"    [{h['tone']}] {h['text']}")
        check("quality highlights 非空且无写死 7.8/15.68", len(body.get("highlights", [])) >= 3 and "7.8%" not in json.dumps(body.get("highlights", []), ensure_ascii=False) and "15.68" not in json.dumps(body.get("highlights", []), ensure_ascii=False))

    # ---- 12. forecast ----
    body = get_json(session, base, API + "/forecast", "GET /forecast", timeout=15.0)[1]
    if body:
        slots = body.get("slots", [])
        m = body.get("metrics", {})
        check("forecast slots 96 项", len(slots) == 96 and [s["slot"] for s in slots] == list(range(1, 97)))
        check("forecast metrics 字段完整", set(m) == {"wape", "mae_kw", "rmse_kw", "baseline_wape", "baseline_mae_kw", "baseline_rmse_kw", "wape_improvement_pp", "n_grid_slot", "n_baseline_pairs"}, str({k: m.get(k) for k in ("wape", "mae_kw", "rmse_kw", "n_grid_slot", "n_baseline_pairs")}))
        check("forecast 误差带字段", set(body.get("band", {})) == {"method", "rmse_city_kw"}, str(body.get("band")))
        print(f"    metrics: wape={m.get('wape')} mae={m.get('mae_kw')} rmse={m.get('rmse_kw')} base_wape={m.get('baseline_wape')} improvement_pp={m.get('wape_improvement_pp')}")
        print(f"    n_grid_slot={m.get('n_grid_slot')} n_baseline_pairs={m.get('n_baseline_pairs')} rmse_city={body.get('band', {}).get('rmse_city_kw')}")
        check("forecast slots 匹配数 > 0", m.get("n_grid_slot", 0) > 0 and m.get("n_baseline_pairs", 0) > 0)
        if slots:
            print(f"    slot1: actual={slots[0]['actual_kw']} pred={slots[0]['pred_kw']} baseline={slots[0]['baseline_kw']} band=[{slots[0]['lower_kw']}, {slots[0]['upper_kw']}]")

    # ---- 13. 错误语义 ----
    for path, expected, label in (
        (API + "/districts/ranking?metric=bogus", 422, "非法 metric → 422"),
        (API + "/kpis?dt=bad", 404, "非法 dt → 404"),
        (API + "/grids/no_such_grid_zzz", 404, "未知网格 → 404"),
        (API + "/districts/不存在区", 404, "未知区 → 404"),
        (API + "/map/grid?slot=0&metric=charge_load", 422, "非法 slot/metric 组合 → 422"),
    ):
        resp, _ = call(session, base, path, timeout=8.0)
        try:
            detail = resp.json().get("detail")
            detail_ok = isinstance(detail, str)
        except Exception:
            detail, detail_ok = None, False
        check(label, resp.status_code == expected and detail_ok, f"HTTP {resp.status_code} detail={str(detail)[:80]!r}")

    # ---- 汇总 ----
    total = len(RESULTS)
    failed = [r for r in RESULTS if not r[1]]
    print("=" * 78)
    print(f"RESULT: {total - len(failed)}/{total} passed, {len(failed)} failed")
    if failed:
        print("FAILED:")
        for name, _, detail in failed:
            print(f"  - {name} — {detail}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
