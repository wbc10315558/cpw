#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build/load MySQL cpw_app: exactly 20 tables, schema from sql/mysql/schema.sql, fast LOAD DATA LOCAL INFILE.

Runs on the server with the bundled runtime python + vendored pure-Python PyMySQL (/data/cpw/pylib).
Credentials read from /etc/cpw/secrets.env at runtime (never printed / never stored in code).
"""
import csv, json, os, sys, time, subprocess, re
sys.path.insert(0, "/data/cpw/pylib")
import pymysql

HOST = "192.168.0.168"
PORT = 3306
USER = "cpw_pipe"
DB = "cpw_app"
SECRETS = "/etc/cpw/secrets.env"
SCHEMA = "/data/cpw/sql/mysql/schema.sql"
DIM = "/data/cpw/dim"
EXP = "/data/cpw/export"
TSV = "/data/cpw/tsv"
LOG = "/data/cpw/logs"


def read_secret(key):
    with open(SECRETS, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == key:
                return v.strip().strip('"').strip("'")
    raise KeyError(key)


PASSWORD = read_secret("MYSQL_PIPE_PASSWORD")

# table -> (columns, source kind, source name, expected rows)
TABLES = [
    # ---------------- DIM
    ("dim_grid", ["grid_id", "xzq_name", "jd_name", "street_code", "lon", "lat", "x_row", "y_row", "big_grid_id"], "dim", "dim_grid", 28110),
    ("dim_district", ["xzq_name", "adcode", "is_suburban", "grid_cnt", "street_cnt"], "dim", "dim_district", 16),
    ("dim_street", ["street_code", "street", "xzq_name", "grid_cnt", "pile_cnt"], "dim", "dim_street", 226),
    ("dim_pile_info", ["pile_id", "station_id", "grid_id", "pile_type", "rated_power_kw", "operator", "build_year", "status"], "dim", "dim_pile_info", 56708),
    ("dim_station_info", ["station_id", "station_name", "grid_id", "xzq_name", "operator", "pile_cnt", "total_power_kw", "build_year", "v2g_capable"], "dim", "dim_station_info", 11401),
    ("dim_pile_type", ["pile_type", "label", "group_key", "rated_power_kw", "sort_order"], "dim", "dim_pile_type", 12),
    ("dim_operator", ["operator", "sort_order"], "dim", "dim_operator", 6),
    # ---------------- ADS
    ("ads_kpi", ["dt", "land_grids", "pile_grids", "stations", "streets", "districts", "piles_total", "piles_normal",
                 "capacity_total_kw", "capacity_normal_kw", "daily_energy_kwh", "avg_load_rate", "vehicles_total",
                 "charging_vehicles_total", "vehicle_rows", "pile_rows", "power_rows"], "exp", "exp_kpi", 7),
    ("ads_daily_trend", ["dt", "weekday", "is_weekend", "is_fault_day", "energy_kwh", "peak_load_kw", "peak_slot",
                         "avg_load_kw", "load_rate", "vehicle_count", "charging_vehicle_count", "missing_rate"], "exp", "exp_daily_trend", 7),
    ("ads_city_15min", ["dt", "slot", "time_str", "charge_load_kw", "station_load_kw", "pv_gen_kw", "vehicle_count",
                        "charging_vehicle_count", "is_fault_window"], "exp", "exp_city_15min", 672),
    ("ads_district_daily", ["dt", "xzq_name", "grid_cnt", "street_cnt", "pile_cnt", "station_cnt", "capacity_kw",
                            "energy_kwh", "avg_power_kw", "load_rate", "vehicle_count", "charging_vehicle_count",
                            "avg_daily_traffic", "vehicle_pile_ratio"], "exp", "exp_district_daily", 112),
    ("ads_district_15min", ["dt", "slot", "xzq_name", "charge_load_kw", "station_load_kw", "pv_gen_kw", "vehicle_count",
                            "charging_vehicle_count", "is_fault_window"], "exp", "exp_district_15min", 10752),
    ("ads_pile_type_stats", ["pile_type", "label", "group_key", "rated_power_kw", "sort_order", "pile_count",
                             "pile_share", "capacity_kw", "capacity_share"], "exp", "exp_pile_type_stats", 12),
    ("ads_supply_structure", ["dimension", "item_key", "label", "pile_count", "share", "sort_order"], "exp", "exp_supply_structure", 18),
    ("ads_grid_snapshot", ["dt", "grid_id", "xzq_name", "jd_name", "lon", "lat", "pile_cnt", "station_cnt", "capacity_kw",
                           "pile_type_cnt", "energy_kwh", "avg_load_kw", "load_rate", "daily_vehicle_count",
                           "daily_charging_vehicle_count", "avg_daily_traffic", "avg_daily_charging_vehicles",
                           "vehicle_pile_ratio", "demand_score", "supply_score", "gap_score", "idle_score",
                           "gap_rank", "idle_rank", "traffic_norm", "charging_norm", "shortage_norm"], "direct", "ads_grid_snapshot.tsv", 196770),
    ("ads_grid_15min", ["dt", "slot", "grid_id", "charge_load_kw", "station_load_kw", "pv_gen_kw", "vehicle_count",
                        "charging_vehicle_count", "load_rate", "is_fault_window"], "exp", "exp_grid_15min", 3360000),
    ("ads_street_daily", ["dt", "street_code", "street", "xzq_name", "grid_cnt", "pile_cnt", "capacity_kw", "energy_kwh",
                          "load_peak_kw", "load_avg_kw", "load_rate", "vehicle_count", "charging_vehicle_count",
                          "avg_daily_traffic", "vehicle_pile_ratio"], "exp", "exp_street_daily", 1582),
    ("ads_street_15min", ["dt", "slot", "street_code", "street", "xzq_name", "vehicle_count", "charging_vehicle_count",
                          "charge_load_kw", "station_load_kw", "pv_gen_kw", "pile_cnt", "pile_occupied", "is_fault_window"], "exp", "exp_street_15min", 151872),
    ("ads_forecast", ["dt", "slot", "grid_id", "actual_kw", "pred_kw", "baseline_kw"], "direct", "ads_forecast.tsv", 480000),
    ("ads_data_quality", ["metric_key", "metric_value", "note"], "direct", "ads_data_quality.tsv", 38),
]
TABLE_NAMES = [t[0] for t in TABLES]
EXPECTED_TABLES = set(TABLE_NAMES)


def csv_to_tsv(src, dst):
    with open(src, encoding="utf-8", newline="") as fi, open(dst, "w", encoding="utf-8", newline="\n") as fo:
        r = csv.reader(fi)
        for i, row in enumerate(r):
            if i == 0 and row and row[0] in ("grid_id", "xzq_name", "street_code", "pile_id", "station_id", "pile_type", "operator"):
                continue  # header
            fo.write("\t".join(("\\N" if v == "" else v.replace("\\", "\\\\").replace("\t", " ").replace("\n", " ")) for v in row) + "\n")


def connect():
    return pymysql.connect(host=HOST, port=PORT, user=USER, password=PASSWORD, database=DB,
                           charset="utf8mb4", local_infile=True, autocommit=True, connect_timeout=10)


def split_sql(text):
    stmts = []
    buf = []
    for line in text.splitlines():
        if line.strip().startswith("--"):
            continue
        buf.append(line)
    for part in "\n".join(buf).split(";"):
        s = part.strip()
        if s:
            stmts.append(s)
    return stmts


def cli_load(table, path, cols):
    sql = ("LOAD DATA LOCAL INFILE '%s' INTO TABLE `%s` CHARACTER SET utf8mb4 "
           "FIELDS TERMINATED BY '\\t' ESCAPED BY '\\\\' LINES TERMINATED BY '\\n' (%s)" % (path, table, ",".join("`%s`" % c for c in cols)))
    env = os.environ.copy()
    env["MYSQL_PWD"] = PASSWORD
    subprocess.run(["mysql", "--local-infile=1", "-h" + HOST, "-P", str(PORT), "-u" + USER, "-D", DB,
                    "--default-character-set=utf8mb4", "-e", sql], env=env, check=True, stdout=subprocess.DEVNULL)


def main():
    t_start = time.time()
    os.makedirs(TSV, exist_ok=True)
    os.makedirs(LOG, exist_ok=True)
    conn = connect()
    cur = conn.cursor()
    cur.execute("SELECT VERSION()")
    print("connected MySQL", cur.fetchone()[0], "as", USER)

    # 1) schema (drop + create 20 tables)
    stmts = split_sql(open(SCHEMA, encoding="utf-8").read())
    for s in stmts:
        cur.execute(s)
    cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema=%s", (DB,))
    created = sorted(r[0] for r in cur.fetchall())
    assert set(created) == EXPECTED_TABLES, (set(created) ^ EXPECTED_TABLES)
    print("schema applied: %d tables" % len(created))

    # 2) prepare TSVs for dims
    for table, cols, kind, src, exp_rows in TABLES:
        if kind == "dim":
            src_csv = os.path.join(DIM, src, src + ".csv")
            dst = os.path.join(TSV, table + ".tsv")
            csv_to_tsv(src_csv, dst)

    # 3) load
    counts = {}
    used_cli = []
    for table, cols, kind, src, exp_rows in TABLES:
        if kind == "dim":
            path = os.path.join(TSV, table + ".tsv")
        elif kind == "exp":
            path = os.path.join(EXP, (src[4:] if src.startswith("exp_") else src) + ".tsv")
        else:
            path = os.path.join(TSV, src)
        assert os.path.exists(path), path
        sz = os.path.getsize(path)
        t0 = time.time()
        sql = ("LOAD DATA LOCAL INFILE '%s' INTO TABLE `%s` CHARACTER SET utf8mb4 "
               "FIELDS TERMINATED BY '\\t' ESCAPED BY '\\\\' LINES TERMINATED BY '\\n' (%s)" % (path, table, ",".join("`%s`" % c for c in cols)))
        try:
            cur.execute(sql)
        except Exception as e:
            print("PyMySQL LOAD failed for %s (%s); fallback mysql CLI" % (table, str(e)[:160]))
            cli_load(table, path, cols)
            used_cli.append(table)
        cur.execute("SELECT COUNT(*) FROM `%s`" % table)
        cnt = int(cur.fetchone()[0])
        counts[table] = cnt
        ok = "OK" if cnt == exp_rows else "MISMATCH(expected %d)" % exp_rows
        print("%-22s rows=%-8d %-6s %.1fs  (%d bytes)" % (table, cnt, ok, time.time() - t0, sz))
        if cnt != exp_rows:
            raise AssertionError("%s count %d != expected %d" % (table, cnt, exp_rows))

    # 4) verify
    cur.execute("SELECT table_name, table_rows FROM information_schema.tables WHERE table_schema=%s ORDER BY table_name", (DB,))
    tbls = cur.fetchall()
    assert len(tbls) == 20, len(tbls)
    result = {
        "db": DB, "host": HOST, "user": USER, "mysql_version": cur.connection.get_server_info(),
        "tables": len(tbls), "table_names": [t[0] for t in tbls], "row_counts": counts,
        "expected_row_counts": {t[0]: t[4] for t in TABLES},
        "cli_fallback_tables": used_cli,
        "elapsed_sec": round(time.time() - t_start, 1),
        "loaded_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    with open(os.path.join(LOG, "mysql_load.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print("ALL 20 TABLES LOADED & COUNTED OK in %.1fs; fallback=%s" % (result["elapsed_sec"], used_cli))
    conn.close()


if __name__ == "__main__":
    main()
