#!/usr/bin/env python3
"""API acceptance checks against the deployed backend (through local SSH tunnel).

Usage: python ops/acceptance_api.py [--base http://116.63.111.56:8000]
Writes docs/evidence/api-acceptance.json; exits non-zero if any hard check fails.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
EVID = ROOT / "docs" / "evidence"
EVID.mkdir(parents=True, exist_ok=True)
TZ = timezone(timedelta(hours=8))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://116.63.111.56:8000")
    args = ap.parse_args()
    base = args.base.rstrip("/")
    api = base + "/api/v1"
    s = requests.Session()
    results: list[dict] = []
    failures: list[str] = []
    notes: list[str] = []

    def check(name: str, cond: bool, detail: str = "") -> bool:
        results.append({"check": name, "ok": bool(cond), "detail": detail})
        if not cond:
            failures.append(f"{name}: {detail}")
        print(("PASS " if cond else "FAIL ") + name + ((" — " + detail) if detail else ""))
        return bool(cond)

    def get(path: str, *, timeout: float = 20, expect: int = 200):
        t0 = time.perf_counter()
        r = s.get(api + path, timeout=timeout)
        ms = (time.perf_counter() - t0) * 1000
        if r.status_code != expect:
            raise AssertionError(f"GET {path} -> {r.status_code} (expected {expect}): {r.text[:300]}")
        try:
            data = r.json()
        except Exception:
            data = None
        return data, ms, r

    report = {"started_at": datetime.now(TZ).isoformat(timespec="seconds"), "base": args.base, "checks": results,
              "timings_ms": {}, "notes": notes, "failures": failures}
    try:
        health, ms, _ = get("/health", timeout=10)
        report["timings_ms"]["health"] = round(ms, 1)
        check("health 200/ok", health.get("status") == "ok", f"status={health.get('status')} sources={ {k: v.get('status') for k, v in health.get('sources', {}).items()} }")
        check("health data updated_at present", bool(health.get("data", {}).get("updated_at")) and bool(health.get("data", {}).get("data_time")), str(health.get("data")))
        check("health sources 3 up", all(v.get("status") == "up" for v in health.get("sources", {}).values()))
        # updated_at is the real pipeline run time; it can legitimately be within the current minute,
        # so only assert that it is present and not in the future (run_meta.json existence is checked remotely).
        _ua = str(health.get("data", {}).get("updated_at", ""))
        check("health updated_at plausible", bool(_ua) and _ua <= datetime.now(TZ).isoformat(timespec="seconds"), _ua)

        meta, ms, _ = get("/meta")
        report["timings_ms"]["meta"] = round(ms, 1)
        check("meta definitions 11", len(meta.get("definitions", {})) >= 11, f"n={len(meta.get('definitions', {}))}")
        check("meta map metrics 5 daily / 3 slot", len(meta.get("map_metrics", {}).get("daily", [])) == 5 and len(meta.get("map_metrics", {}).get("slot", [])) == 3)
        check("meta def sources contain real tables", all(any(t in d.get("source", "") for t in ("cpw_", "cpw:", "ads_")) for d in meta.get("definitions", {}).values()), str([d.get("source") for d in list(meta.get("definitions", {}).values())[:3]]))

        kpis, ms, _ = get("/kpis")
        report["timings_ms"]["kpis"] = round(ms, 1)
        items = {i["key"]: i for i in kpis.get("items", [])}
        report["kpis"] = {k: {"value": v.get("value"), "display": v.get("display"), "unit": v.get("unit"), "sub": v.get("sub")} for k, v in items.items()}
        check("kpis 8 items", len(kpis.get("items", [])) == 8, str(len(kpis.get("items", []))))
        check("kpis expected keys", set(items) == {"land_grids", "pile_grids", "stations", "piles", "capacity", "daily_energy", "avg_load_rate", "streets"}, str(sorted(items)))
        def near(a, b, tol=0.5):
            return a is not None and abs(float(a) - float(b)) <= tol
        check("KPI land_grids=28110", near(items.get("land_grids", {}).get("value"), 28110, 0))
        check("KPI pile_grids=5000", near(items.get("pile_grids", {}).get("value"), 5000, 0))
        check("KPI stations=11401", near(items.get("stations", {}).get("value"), 11401, 0))
        check("KPI piles=56708", near(items.get("piles", {}).get("value"), 56708, 0))
        check("KPI capacity=7176144", near(items.get("capacity", {}).get("value"), 7176144, 1))
        check("KPI daily_energy=2465487", near(items.get("daily_energy", {}).get("value"), 2465487, 2), f"actual={items.get('daily_energy', {}).get('value')}")
        check("KPI avg_load_rate~0.014315", near(items.get("avg_load_rate", {}).get("value"), 0.014315, 0.0001), f"display={items.get('avg_load_rate', {}).get('display')}")
        check("KPI streets=226", near(items.get("streets", {}).get("value"), 226, 0))
        check("KPI definitions present", all("formula" in i.get("definition", {}) and "source" in i.get("definition", {}) for i in kpis.get("items", [])))
        check("KPI sub declares normal pile/capacity", "正常" in items.get("piles", {}).get("sub", "") and "正常" in items.get("capacity", {}).get("sub", ""), str(items.get("piles", {}).get("sub")) + " | " + str(items.get("capacity", {}).get("sub")))

        daily, ms, _ = get("/trends/daily")
        report["timings_ms"]["daily"] = round(ms, 1)
        report["daily"] = daily.get("items")
        d7 = daily.get("items", [])
        check("daily 7 items", len(d7) == 7)
        check("daily order and flags", [x["dt"] for x in d7] == ["2026-09-01", "2026-09-02", "2026-09-03", "2026-09-04", "2026-09-05", "2026-09-06", "2026-09-07"] and [x["is_weekend"] for x in d7] == [False, False, False, False, True, True, False] and d7[-1]["is_fault_day"] is True)
        check("daily 09-07 energy=2465487", near(d7[-1]["energy_kwh"], 2465487, 1.5), f"{d7[-1]['energy_kwh']}")
        check("daily peak 09-07=204550.6", near(d7[-1]["peak_load_kw"], 204550.6, 1.0), f"{d7[-1]['peak_load_kw']}")

        intra, ms, _ = get("/trends/intraday?scope=city")
        report["timings_ms"]["intraday_city"] = round(ms, 1)
        report["city_intraday_summary"] = intra.get("summary")
        sl = intra.get("slots", [])
        check("intraday city 96 slots", len(sl) == 96 and [x["slot"] for x in sl] == list(range(1, 97)))
        check("intraday city fault slots 69..80", [x["slot"] for x in sl if x["is_fault_window"]] == list(range(69, 81)))
        check("intraday city energy reconciles", near(sum(x["charge_load_kw"] for x in sl) * 0.25, d7[-1]["energy_kwh"], 2.0), f"sum*0.25={sum(x['charge_load_kw'] for x in sl)*0.25:.1f}")
        check("intraday city vehicle sum=cleaned 09-07", near(sum(x["vehicle_count"] for x in sl), 42798841, 5), f"{sum(x['vehicle_count'] for x in sl)}")

        rank, ms, _ = get("/districts/ranking?metric=energy")
        report["timings_ms"]["districts_ranking"] = round(ms, 1)
        items = rank.get("items", [])
        report["district_energy"] = [(x["name"], x["value"], round(x.get("load_rate") or 0, 5)) for x in items]
        check("district ranking 16", len(items) == 16 and [x["rank"] for x in items] == list(range(1, 17)))
        check("district energy top 杨浦", items[0]["name"] == "杨浦区", str(items[0]["name"]))
        check("district energy sorted desc", all(items[i]["value"] >= items[i + 1]["value"] for i in range(15)))
        check("district energy sum=city", near(sum(x["energy_kwh"] for x in items), d7[-1]["energy_kwh"], 2.0), f"{sum(x['energy_kwh'] for x in items):.1f}")
        summ = rank.get("summary", {})
        report["district_summary"] = summ
        check("suburban energy share ~0.0042", near(summ.get("suburban_energy_share", -1), 0.00422, 0.0005), str(summ.get("suburban_energy_share")))
        check("suburban pile share ~0.0958", near(summ.get("suburban_pile_share", -1), 0.09581, 0.001), str(summ.get("suburban_pile_share")))
        check("ranking top3 highlighted", [x["is_top3"] for x in items[:3]] == [True, True, True] and not items[3]["is_top3"])
        for m in ("avg_power", "load_rate", "piles", "vehicle_pile_ratio"):
            rr, _, _ = get(f"/districts/ranking?metric={m}")
            ok = len(rr.get("items", [])) == 16
            check(f"district ranking metric {m}", ok)

        dist, ms, _ = get("/districts/" + requests.utils.quote("普陀区"))
        report["timings_ms"]["district_detail"] = round(ms, 1)
        check("district detail 普陀", dist.get("name") == "普陀区" and near(dist.get("load_rate", 0), 0.0391, 0.0005), f"load_rate={dist.get('load_rate')} energy={dist.get('energy_kwh')}")

        pt, ms, _ = get("/pile-types")
        report["timings_ms"]["pile_types"] = round(ms, 1)
        report["pile_types"] = {"n_items": len(pt.get("items", [])), "groups": [(g["key"], g["pile_share"], g["capacity_share"]) for g in pt.get("groups", [])], "callouts": pt.get("callouts")}
        check("pile types 12", len(pt.get("items", [])) == 12 and len(pt.get("groups", [])) == 4)
        check("pile types sum 56708", sum(x["pile_count"] for x in pt.get("items", [])) == 56708)
        ci = {c["type"]: c for c in pt.get("callouts", [])}
        check("pile callout ac shares", near(ci.get("ac", {}).get("pile_share", -1), 0.4192, 0.001) and near(ci.get("ac", {}).get("capacity_share", -1), 0.0232, 0.001), str(ci.get("ac")))
        check("pile callout dc_480 shares", near(ci.get("dc_480", {}).get("pile_share", -1), 0.06505, 0.001) and near(ci.get("dc_480", {}).get("capacity_share", -1), 0.24675, 0.001), str(ci.get("dc_480")))
        check("pile items sorted by power order", [x["type"] for x in pt.get("items", [])] == ["ac", "dc_30", "v2g_30", "dc_60", "v2g_60", "dc_120", "v2g_120", "v2g_inf", "dc_250", "dc_480", "dc_inf", "dc_1k"], str([x["type"] for x in pt.get("items", [])]))

        ss, ms, _ = get("/supply-structure")
        report["timings_ms"]["supply_structure"] = round(ms, 1)
        report["supply_structure"] = {"operators": len(ss.get("operators", [])), "years": len(ss.get("years", [])), "statuses": len(ss.get("statuses", [])), "summary": ss.get("summary")}
        check("supply structure 6/8/4", len(ss.get("operators", [])) == 6 and len(ss.get("years", [])) == 8 and len(ss.get("statuses", [])) == 4)
        check("operator range 0.243pp", near(ss.get("summary", {}).get("operator_range_pp", -1), 0.243, 0.02), str(ss.get("summary", {}).get("operator_range_pp")))
        check("year range actual ~0.43pp", near(ss.get("summary", {}).get("year_range_pct", -1), 0.43, 0.06), str(ss.get("summary", {}).get("year_range_pct")))
        check("normal share 0.96965", near(ss.get("summary", {}).get("normal_share", -1), 0.96965, 0.0005), str(ss.get("summary", {}).get("normal_share")))
        check("statuses sum 56708", sum(x["pile_count"] for x in ss.get("statuses", [])) == 56708)

        mg, ms, _ = get("/map/grid?metric=energy")
        report["timings_ms"]["map_grid_energy"] = round(ms, 1)
        report["map_energy_stats"] = {"points": len(mg.get("points", [])), "stats": mg.get("stats"), "metric": {k: mg.get("metric", {}).get(k) for k in ("key", "vmax", "scale", "zero_count", "undefined_count", "universe")}}
        pts = mg.get("points", [])
        check("map energy 28110 points", len(pts) == 28110 and mg.get("stats", {}).get("colored") == 28110)
        check("map energy point shape", len(pts[0]) == 5 and all(0.0 <= p[2] <= 1.0000001 for p in pts[:1000]))
        check("map energy zero count", mg.get("metric", {}).get("zero_count", 0) >= 23110, str(mg.get("metric", {}).get("zero_count")))
        vmax_energy = mg.get("metric", {}).get("vmax")
        report["map_vmax"] = {"energy": vmax_energy}

        for metric in ("load_rate", "pile_cnt", "vehicle_pile_ratio", "traffic"):
            mm, ms, _ = get(f"/map/grid?metric={metric}")
            report["timings_ms"][f"map_grid_{metric}"] = round(ms, 1)
            check(f"map {metric} points", len(mm.get("points", [])) == (5000 if metric in ("load_rate", "vehicle_pile_ratio") else 28110), f"n={len(mm.get('points', []))} stats={mm.get('stats')}")
            if metric in ("load_rate", "vehicle_pile_ratio"):
                check(f"map {metric} undefined count", mm.get("stats", {}).get("undefined") == 23110, str(mm.get("stats")))
                check(f"map {metric} zeros not injected for no-pile", mm.get("stats", {}).get("zero", 0) == 0 or metric == "load_rate", str(mm.get("stats")))

        frames = {}
        for slot in (1, 72, 96):
            mm, ms, _ = get(f"/map/grid?metric=charge_load&slot={slot}")
            report["timings_ms"][f"map_slot_{slot}"] = round(ms, 1)
            frames[slot] = mm
            check(f"map slot {slot} mode/fault", mm.get("mode") == "slot" and mm.get("slot") == slot and mm.get("metric", {}).get("key") == "charge_load")
            check(f"map slot {slot} colored<=5000", 0 < mm.get("stats", {}).get("colored", 0) <= 5000 and mm.get("stats", {}).get("universe") == 5000, str(mm.get("stats")))
        report["map_vmax"]["slot_charge_load"] = [frames[s].get("metric", {}).get("vmax") for s in (1, 72, 96)]
        check("map slot vmax stable across frames", len({round(frames[s].get("metric", {}).get("vmax", -1), 4) for s in frames}) == 1, str(report["map_vmax"]["slot_charge_load"]))
        check("map slot 72 has more undefined than slot 1", frames[72].get("stats", {}).get("undefined", 0) > frames[1].get("stats", {}).get("undefined", 0), f"slot1={frames[1].get('stats')} slot72={frames[72].get('stats')}")
        check("map slot 72 fault window", frames[72].get("time_label") in ("18:00–18:15", "18:00-18:15") or "18:00" in str(frames[72].get("time_label")), str(frames[72].get("time_label")))

        md, ms, _ = get("/map/districts?metric=energy")
        report["timings_ms"]["map_districts"] = round(ms, 1)
        check("map districts 16", len(md.get("items", [])) == 16 and md.get("stats", {}).get("universe") == 16)
        check("map districts energy sum=city", near(sum(x["value"] for x in md.get("items", [])), d7[-1]["energy_kwh"], 2.0), str(sum(x["value"] for x in md.get("items", []))))
        check("map districts t in 0..1", all(0 <= x["t"] <= 1.0000001 for x in md.get("items", [])))
        for slot in (1, 72):
            mds, _, _ = get(f"/map/districts?metric=charge_load&slot={slot}")
            check(f"map districts slot {slot} 16", len(mds.get("items", [])) == 16, str(mds.get("stats")))

        # find pile grid with high energy from map points (sort by raw desc) for HBase point lookup
        pile_grid = max(pts, key=lambda p: p[3])[4]
        gd, ms, _ = get("/grids/" + pile_grid)
        report["timings_ms"]["grid_detail"] = round(ms, 1)
        report["grid_detail_sample"] = {"grid_id": gd.get("grid_id"), "xzq": gd.get("xzq_name"), "pile_cnt": gd.get("pile_cnt"), "energy": gd.get("energy_kwh"), "hbase_status": gd.get("hbase_status"), "sources": gd.get("sources"), "hbase": gd.get("hbase")}
        check("grid detail fields", gd.get("grid_id") == pile_grid and gd.get("pile_cnt", 0) > 0 and gd.get("hbase_status") == "ok" and gd.get("hbase") is not None, f"grid={pile_grid} hbase_status={gd.get('hbase_status')} hbase={gd.get('hbase')}")
        check("grid detail HBase numeric", gd.get("hbase") is not None and gd["hbase"].get("pile_cnt") is not None and gd["hbase"].get("veh") is not None, str(gd.get("hbase")))

        st, ms, _ = get("/streets/top?metric=energy&limit=10")
        report["timings_ms"]["streets_top"] = round(ms, 1)
        report["street_top"] = [(x["street_code"], x["street"], x["xzq_name"], x["value"]) for x in st.get("items", [])[:10]]
        check("street top 10", len(st.get("items", [])) == 10 and st.get("total") == 226)
        check("street top sorted desc", all(st["items"][i]["value"] >= st["items"][i + 1]["value"] for i in range(9)))
        for m in ("peak_load", "pile_cnt", "vehicle_count"):
            x, _, _ = get(f"/streets/top?metric={m}&limit=10")
            check(f"street top metric {m}", len(x.get("items", [])) == 10)
        xz, _, _ = get("/streets/top?xzq=" + requests.utils.quote("浦东新区"))
        report["street_top_pudong_count"] = len(xz.get("items", []))
        check("street top xzq filter", 0 < len(xz.get("items", [])) <= 10 and all(i["xzq_name"] == "浦东新区" for i in xz.get("items", [])), str(len(xz.get("items", []))))

        top_street = st["items"][0]
        si, ms, _ = get(f"/streets/{top_street['street_code']}/intraday")
        report["timings_ms"]["street_intraday_hbase"] = round(ms, 1)
        report["street_intraday_sample"] = {"code": top_street["street_code"], "source": si.get("source"), "n_slots": len(si.get("slots", [])), "summary": si.get("summary")}
        check("street intraday 96 slots", len(si.get("slots", [])) == 96)
        check("street intraday via HBase", si.get("source") == "hbase", f"source={si.get('source')}")
        check("street intraday energy matches street daily", near(si.get("summary", {}).get("energy_kwh", 0), top_street["energy_kwh"], 2.0), f"{si.get('summary')} vs {top_street['energy_kwh']}")

        sd, _, _ = get("/streets/" + top_street["street_code"])
        check("street detail", sd.get("street_code") == top_street["street_code"] and sd.get("street") == top_street["street"])

        pot, ms, _ = get("/supply-demand?direction=potential&limit=5")
        report["timings_ms"]["supply_potential"] = round(ms, 1)
        report["potential_top"] = [(x["grid_id"], x["xzq_name"], x["jd_name"], round(x["gap_score"], 2), round(x["avg_daily_traffic"], 1)) for x in pot.get("items", [])]
        report["potential_summary"] = {"callout": pot.get("callout"), "summary": pot.get("summary"), "eligible": pot.get("eligible_count"), "total_scored": pot.get("total_scored")}
        pitems = pot.get("items", [])
        check("potential 5 items", len(pitems) == 5)
        check("potential all no-pile", all(x["pile_cnt"] == 0 for x in pitems))
        check("potential scored 28110 / eligible 23110", pot.get("total_scored") == 28110 and pot.get("eligible_count") == 23110)
        check("potential sorted gap desc", all(pitems[i]["gap_score"] >= pitems[i + 1]["gap_score"] for i in range(4)))
        check("potential scores distinct", len({round(x["gap_score"], 4) for x in pitems}) == 5, str([round(x["gap_score"], 2) for x in pitems]))
        idle, ms, _ = get("/supply-demand?direction=idle&limit=5")
        report["timings_ms"]["supply_idle"] = round(ms, 1)
        report["idle_top"] = [(x["grid_id"], x["xzq_name"], x["jd_name"], round(x["idle_score"], 2), x["load_rate"], x["pile_cnt"]) for x in idle.get("items", [])]
        report["idle_summary"] = {"callout": idle.get("callout"), "summary": idle.get("summary"), "eligible": idle.get("eligible_count")}
        iitems = idle.get("items", [])
        check("idle 5 items", len(iitems) == 5)
        check("idle all pile>0", all(x["pile_cnt"] > 0 for x in iitems))
        check("idle eligible 5000", idle.get("eligible_count") == 5000 and idle.get("total_scored") == 28110)
        check("idle sorted desc", all(iitems[i]["idle_score"] >= iitems[i + 1]["idle_score"] for i in range(4)))
        check("idle scores distinct", len({round(x["idle_score"], 4) for x in iitems}) == 5, str([round(x["idle_score"], 2) for x in iitems]))
        allp, _, _ = get("/supply-demand?direction=potential&limit=50")
        report["potential_top50_distinct"] = len({round(x["gap_score"], 6) for x in allp.get("items", [])})
        report["potential_top50_all_nopile"] = all(x["pile_cnt"] == 0 for x in allp.get("items", []))
        report["potential_top20"] = [(x["grid_id"], x["xzq_name"], x["jd_name"], x["avg_daily_traffic"], x["gap_score"]) for x in allp.get("items", [])[:20]]
        check("potential top50 all no-pile", report["potential_top50_all_nopile"])
        check("potential top50 distinct scores", report["potential_top50_distinct"] >= 45, str(report["potential_top50_distinct"]))
        alli, _, _ = get("/supply-demand?direction=idle&limit=50")
        report["idle_top50_distinct"] = len({round(x["idle_score"], 6) for x in alli.get("items", [])})
        report["idle_top20"] = [(x["grid_id"], x["xzq_name"], x["jd_name"], round(x["load_rate"], 4), round(x["idle_score"], 2)) for x in alli.get("items", [])[:20]]
        check("idle top50 distinct scores", report["idle_top50_distinct"] >= 45, str(report["idle_top50_distinct"]))

        frm, ms, _ = get("/supply-demand/formula")
        report["timings_ms"]["formula"] = round(ms, 1)
        check("formula weights", frm.get("gap_score", {}).get("weights") == {"traffic_norm": 0.45, "charging_norm": 0.25, "shortage_norm": 0.30} and frm.get("idle_score", {}).get("weights") == {"low_utilization": 0.55, "low_traffic": 0.20, "spare_capacity_scale": 0.25}, str(frm.get("idle_score", {}).get("weights")))

        q, ms, _ = get("/quality")
        report["timings_ms"]["quality"] = round(ms, 1)
        report["quality"] = {"outage": q.get("outage"), "missing": q.get("missing"), "reconciliation": q.get("reconciliation"), "highlights": q.get("highlights")}
        check("quality 3 missing sides", [x["side"] for x in q.get("missing", [])] == ["vehicle", "pile", "power"])
        check("quality outage actual ranges", 0.17 <= q.get("outage", {}).get("pile_missing_min", 0) <= 0.20 and 0.17 <= q.get("outage", {}).get("pile_missing_max", 0) <= 0.21 and 0.16 <= q.get("outage", {}).get("power_missing_min", 0) <= 0.18, str(q.get("outage")))
        check("quality peak drop actual ~15.57%", near(q.get("outage", {}).get("peak_drop_pct", -1), 0.1557, 0.005), str(q.get("outage", {}).get("peak_drop_pct")))
        rec = q.get("reconciliation", {})
        report["recon"] = rec
        check("quality recon mismatch=0", rec.get("load_vs_pile", {}).get("mismatch_gt_1kw") == 0 and near(rec.get("load_vs_pile", {}).get("median_abs_diff_kw", -1), 0.0, 0.001), str(rec.get("load_vs_pile")))
        check("quality recon checked_rows", rec.get("load_vs_pile", {}).get("checked_rows") == 18555489, str(rec.get("load_vs_pile")))
        hints = [h.get("text", "") for h in q.get("highlights", [])]
        check("quality highlights dynamic actual", any(("15.6" in h or "15.57" in h) and "18.24" in h for h in hints), str(hints))

        f, ms, _ = get("/forecast", timeout=25)
        report["timings_ms"]["forecast"] = round(ms, 1)
        report["forecast"] = {"metrics": f.get("metrics"), "band": f.get("band"), "n_slots": len(f.get("slots", [])), "model": f.get("model", {}).get("name"), "baseline": f.get("baseline", {}).get("name")}
        m = f.get("metrics", {})
        fsl = f.get("slots", [])
        check("forecast 96 slots", len(fsl) == 96)
        check("forecast metrics valid", 0 < m.get("wape", 0) < 1 and m.get("mae_kw", 0) > 0 and m.get("rmse_kw", 0) > 0 and m.get("baseline_wape", 0) > 0, str(m))
        check("forecast model beats baseline", m.get("wape", 1) < m.get("baseline_wape", 0), f"wape={m.get('wape')} baseline={m.get('baseline_wape')}")
        report["forecast_actual_peak"] = max(x["actual_kw"] for x in fsl)
        report["forecast_pred_peak"] = max(x["pred_kw"] for x in fsl)
        check("forecast city peaks plausible", 190000 <= max(x["actual_kw"] for x in fsl) <= 210000 and 190000 <= max(x["pred_kw"] for x in fsl) <= 280000, f"actual={max(x['actual_kw'] for x in fsl)} pred={max(x['pred_kw'] for x in fsl)}")
        check("forecast band monotonic", all(x["lower_kw"] <= x["pred_kw"] <= x["upper_kw"] for x in fsl))
        check("forecast actual energy near city energy", near(sum(x["actual_kw"] for x in fsl) * 0.25, d7[-1]["energy_kwh"], 5.0), f"{sum(x['actual_kw'] for x in fsl)*0.25:.1f}")

        # All 7 business dates: KPI, ranking, street top, city intraday, map daily/slot, district map, supply-demand.
        dates7 = ["2026-09-01", "2026-09-02", "2026-09-03", "2026-09-04", "2026-09-05", "2026-09-06", "2026-09-07"]
        trend_by_dt = {x["dt"]: x for x in d7}
        report["seven_day"] = {}
        for dt in dates7:
            kd, _, _ = get(f"/kpis?dt={dt}")
            kv = {x["key"]: x["value"] for x in kd.get("items", [])}
            check(f"7d {dt} kpi dt/energy", kd.get("dt") == dt and near(kv.get("daily_energy", -1), trend_by_dt[dt]["energy_kwh"], 0.02), f"dt={kd.get('dt')} energy={kv.get('daily_energy')} trend={trend_by_dt[dt]['energy_kwh']}")
            rkd, _, _ = get(f"/districts/ranking?metric=energy&dt={dt}")
            check(f"7d {dt} district ranking 16", len(rkd.get("items", [])) == 16, str(len(rkd.get("items", []))))
            std, _, _ = get(f"/streets/top?metric=energy&limit=10&dt={dt}")
            check(f"7d {dt} street top 10", len(std.get("items", [])) == 10, str(len(std.get("items", []))))
            ind, _, _ = get(f"/trends/intraday?scope=city&dt={dt}")
            check(f"7d {dt} city intraday 96", len(ind.get("slots", [])) == 96, str(len(ind.get("slots", []))))
            mgd, _, _ = get(f"/map/grid?metric=energy&slot=0&dt={dt}", timeout=25)
            e_sum = sum(p[3] for p in mgd.get("points", []))
            # map energy is rounded to 0.1 kWh per grid for compact JSON; sum of rounded values may drift a few kWh from KPI
            check(f"7d {dt} map daily 28110 & energy sum", len(mgd.get("points", [])) == 28110 and mgd.get("dt") == dt and near(e_sum, kv.get("daily_energy", -1), 10.0), f"points={len(mgd.get('points', []))} sum={e_sum:.2f}")
            msgd, _, _ = get(f"/map/grid?metric=charge_load&slot=72&dt={dt}", timeout=25)
            # undefined values (missing power rows) are intentionally omitted from points; universe must still be 5,000 pile grids
            mst = msgd.get("stats", {})
            check(f"7d {dt} map slot72 universe 5000", msgd.get("dt") == dt and msgd.get("slot") == 72 and mst.get("universe") == 5000 and len(msgd.get("points", [])) > 0 and len(msgd.get("points", [])) + mst.get("undefined", 0) == 5000, f"points={len(msgd.get('points', []))} stats={mst}")
            mdd, _, _ = get(f"/map/districts?metric=charge_load&slot=72&dt={dt}")
            check(f"7d {dt} district map slot72 16", len(mdd.get("items", [])) == 16, str(len(mdd.get("items", []))))
            pd, _, _ = get(f"/supply-demand?direction=potential&limit=5&dt={dt}")
            idd, _, _ = get(f"/supply-demand?direction=idle&limit=5&dt={dt}")
            check(f"7d {dt} supply both directions", pd.get("dt") == dt and len(pd.get("items", [])) == 5 and idd.get("dt") == dt and len(idd.get("items", [])) == 5 and all(x["pile_cnt"] == 0 for x in pd.get("items", [])) and all(x["pile_cnt"] > 0 for x in idd.get("items", [])))
            gdh, _, _ = get(f"/grids/{pile_grid}?dt={dt}")
            check(f"7d {dt} grid detail (MySQL only for history)", gdh.get("grid_id") == pile_grid and gdh.get("pile_cnt", 0) > 0 and (gdh.get("hbase_status") == "ok" if dt == dates7[-1] else gdh.get("hbase_status") == "unavailable" and gdh.get("hbase") is None), f"hbase_status={gdh.get('hbase_status')}")
            report["seven_day"][dt] = {"kpi_energy": kv.get("daily_energy"), "map_daily_points": len(mgd.get("points", [])), "map_slot72_points": len(msgd.get("points", [])), "potential_top": [x["grid_id"] for x in pd.get("items", [])], "idle_top": [x["grid_id"] for x in idd.get("items", [])]}

        # error semantics
        for path, code, label in [
            ("/map/grid?metric=nope", 422, "invalid metric 422"),
            ("/map/grid?metric=charge_load&slot=0", 422, "slot metric on snapshot 422"),
            ("/map/grid?metric=energy&dt=2026-09-08", 404, "out-of-range snapshot dt 404"),
            ("/grids/not_a_grid", 404, "unknown grid 404"),
            ("/districts/" + requests.utils.quote("不存在区"), 404, "unknown district 404"),
            ("/streets/S999/intraday", 404, "unknown street 404"),
            ("/supply-demand?direction=bad", 422, "bad direction 422"),
            ("/kpis?dt=2026-09-08", 404, "bad dt 404"),
        ]:
            r = s.get(api + path, timeout=10)
            body = None
            try:
                body = r.json().get("detail")
            except Exception:
                pass
            check(label, r.status_code == code and isinstance(body, str), f"status={r.status_code} detail={str(body)[:90]}")

    except Exception as exc:  # noqa: BLE001
        failures.append("EXCEPTION: " + repr(exc))
        print("EXCEPTION", repr(exc))

    report["finished_at"] = datetime.now(TZ).isoformat(timespec="seconds")
    report["failures"] = failures
    report["passed"] = sum(1 for r in results if r["ok"])
    report["failed"] = sum(1 for r in results if not r["ok"])
    out = EVID / "api-acceptance.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nAPI acceptance: {report['passed']} passed, {report['failed']} failed; report -> {out}")
    if failures:
        print("FAILURES:")
        for f in failures:
            print(" - " + f)
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
