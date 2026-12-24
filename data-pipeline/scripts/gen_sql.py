#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate day-specific Hive SQL files (ODS partitions, DWD inserts, exports) into sql/hive/."""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "sql", "hive"))
os.makedirs(OUT, exist_ok=True)

DATES = [("2026-09-01", "20260901"), ("2026-09-02", "20260902"), ("2026-09-03", "20260903"),
         ("2026-09-04", "20260904"), ("2026-09-05", "20260905"), ("2026-09-06", "20260906"),
         ("2026-09-07", "20260907")]
PILE_TYPES = ["v2g_30", "v2g_60", "v2g_120", "v2g_inf", "ac", "dc_30", "dc_60", "dc_120", "dc_250", "dc_480", "dc_1k", "dc_inf"]
PILE_P = [f"{t}_p" for t in PILE_TYPES]
PILE_T = [f"{t}_t" for t in PILE_TYPES]
PILE_O = [f"{t}_o" for t in PILE_TYPES]
PILE_F = [f"{t}_f" for t in PILE_TYPES]
PILE_COLS = []
for t in PILE_TYPES:
    PILE_COLS += [f"{t}_t", f"{t}_o", f"{t}_f", f"{t}_p"]
PILE_DEF = [f"{c} DOUBLE" for c in PILE_COLS]

SETTINGS = """-- CPW pipeline Hive settings (MR engine; 4 vcores / 24GB YARN node).
set hive.execution.engine=mr;
set hive.exec.dynamic.partition=true;
set hive.exec.dynamic.partition.mode=nonstrict;
set hive.auto.convert.join=true;
set hive.auto.convert.join.noconditionaltask=true;
set hive.auto.convert.join.noconditionaltask.size=268435456;
set hive.mapjoin.smalltable.filesize=268435456;
set hive.exec.parallel=false;
set hive.exec.reducers.bytes.per.reducer=134217728;
set hive.exec.reducers.max=8;
set hive.map.aggr=true;
set hive.compute.query.using.stats=false;
set hive.stats.autogather=false;
set hive.fetch.task.conversion=more;
set hive.strict.checks.cartesian.product=false;
set hive.strict.checks.bucketing=false;
set hive.vectorized.execution.enabled=true;
set hive.vectorized.execution.reduce.enabled=true;
set hive.vectorized.execution.reduce.groupby.enabled=true;
set hive.merge.mapfiles=true;
set hive.merge.mapredfiles=false;
set hive.merge.size.per.task=268435456;
set mapreduce.map.memory.mb=1536;
set mapreduce.reduce.memory.mb=3072;
set mapreduce.map.java.opts=-Xmx1126m;
set mapreduce.reduce.java.opts=-Xmx2457m;
set mapreduce.task.io.sort.mb=256;
set mapreduce.reduce.shuffle.parallelcopies=5;
"""


def w(name, text):
    with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("wrote", name)


# ------------------------------------------------------------------ 01_ods.sql
s = [SETTINGS, "-- ODS: external tables over HDFS raw CSV; dt partition value = YYYYMMDD (matches path dt=YYYYMMDD).\n",
     "CREATE EXTERNAL TABLE IF NOT EXISTS cpw_ods.vehicle_15min (\n"
     "  start_time_15min STRING, grid_id STRING, vehicle_type STRING,\n"
     "  num_vehicle DOUBLE, num_vehicle_d DOUBLE, num_vehicle_p DOUBLE, num_vehicle_c DOUBLE, avg_soc DOUBLE\n"
     ") PARTITIONED BY (dt STRING) ROW FORMAT DELIMITED FIELDS TERMINATED BY ',' STORED AS TEXTFILE\n"
     "LOCATION '/cpw/ods/vehicle' TBLPROPERTIES ('skip.header.line.count'='1');\n"]
s.append("CREATE EXTERNAL TABLE IF NOT EXISTS cpw_ods.pile_15min (\n"
         "  grid_id STRING, d STRING, p96 STRING, slot INT, time_idx INT, horizon INT,\n  "
         + ",\n  ".join(PILE_DEF) + ",\n  swap_orders INT\n"
         ") PARTITIONED BY (dt STRING) ROW FORMAT DELIMITED FIELDS TERMINATED BY ',' STORED AS TEXTFILE\n"
         "LOCATION '/cpw/ods/pile' TBLPROPERTIES ('skip.header.line.count'='1');\n")
s.append("CREATE EXTERNAL TABLE IF NOT EXISTS cpw_ods.power_15min (\n"
         "  grid_id STRING, data_date STRING, p96 STRING, slot INT, time_idx INT, horizon INT,\n"
         "  charge_load DOUBLE, pv_gen DOUBLE, station_load DOUBLE\n"
         ") PARTITIONED BY (dt STRING) ROW FORMAT DELIMITED FIELDS TERMINATED BY ',' STORED AS TEXTFILE\n"
         "LOCATION '/cpw/ods/power' TBLPROPERTIES ('skip.header.line.count'='1');\n")
for _, ymd in DATES:
    s.append(f"ALTER TABLE cpw_ods.vehicle_15min ADD IF NOT EXISTS PARTITION (dt='{ymd}') LOCATION '/cpw/ods/vehicle/dt={ymd}';\n")
for _, ymd in DATES:
    s.append(f"ALTER TABLE cpw_ods.pile_15min ADD IF NOT EXISTS PARTITION (dt='{ymd}') LOCATION '/cpw/ods/pile/dt={ymd}';\n")
for _, ymd in DATES:
    s.append(f"ALTER TABLE cpw_ods.power_15min ADD IF NOT EXISTS PARTITION (dt='{ymd}') LOCATION '/cpw/ods/power/dt={ymd}';\n")
w("01_ods.sql", "".join(s))

# ------------------------------------------------------------------ 03a_dwd_ddl.sql
s = [SETTINGS, """-- DWD tables (ORC, partitioned by dt=YYYYMMDD). Real managed Hive tables built from ODS via SQL.
CREATE TABLE IF NOT EXISTS cpw_dwd.dwd_vehicle_15min (
  start_time_15min STRING, grid_id STRING, vehicle_type STRING,
  num_vehicle DOUBLE, num_vehicle_d DOUBLE, num_vehicle_p DOUBLE, num_vehicle_c DOUBLE, avg_soc DOUBLE,
  slot INT
) PARTITIONED BY (dt STRING) STORED AS ORC TBLPROPERTIES ('orc.compress'='SNAPPY');

CREATE TABLE IF NOT EXISTS cpw_dwd.dwd_pile_15min (
  grid_id STRING, d STRING, p96 STRING, slot INT, time_idx INT, horizon INT,
  """ + ",\n  ".join(PILE_DEF) + """,
  swap_orders INT,
  pile_t_sum DOUBLE, pile_o_sum DOUBLE, pile_f_sum DOUBLE, pile_p_sum DOUBLE
) PARTITIONED BY (dt STRING) STORED AS ORC TBLPROPERTIES ('orc.compress'='SNAPPY');

CREATE TABLE IF NOT EXISTS cpw_dwd.dwd_power_15min (
  grid_id STRING, data_date STRING, p96 STRING, slot INT, time_idx INT, horizon INT,
  charge_load DOUBLE, pv_gen DOUBLE, station_load DOUBLE
) PARTITIONED BY (dt STRING) STORED AS ORC TBLPROPERTIES ('orc.compress'='SNAPPY');
"""]
w("03a_dwd_ddl.sql", "".join(s))

# ------------------------------------------------------------------ 03b_dwd_power.sql
s = [SETTINGS, "-- DWD power: copy ODS raw rows (no cleaning: raw anomalies are evidence).\n"]
for iso, ymd in DATES:
    s.append(f"INSERT OVERWRITE TABLE cpw_dwd.dwd_power_15min PARTITION (dt='{ymd}')\n"
             f"SELECT grid_id, data_date, p96, slot, time_idx, horizon, charge_load, pv_gen, station_load\n"
             f"FROM cpw_ods.power_15min WHERE dt='{ymd}';\n")
w("03b_dwd_power.sql", "".join(s))

# ------------------------------------------------------------------ 03c_dwd_pile.sql
s = [SETTINGS, "-- DWD pile: wide 55-col table + rolled-up t/o/f/p sums (raw anomalies preserved).\n"]
for iso, ymd in DATES:
    s.append(f"INSERT OVERWRITE TABLE cpw_dwd.dwd_pile_15min PARTITION (dt='{ymd}')\n"
             "SELECT grid_id, d, p96, slot, time_idx, horizon,\n  " + ",\n  ".join(PILE_COLS) + ",\n  swap_orders,\n  "
             + " + ".join(PILE_T) + ",\n  " + " + ".join(PILE_O) + ",\n  " + " + ".join(PILE_F) + ",\n  " + " + ".join(PILE_P) + "\n"
             f"FROM cpw_ods.pile_15min WHERE dt='{ymd}';\n")
w("03c_dwd_pile.sql", "".join(s))

# ------------------------------------------------------------------ 03d_dwd_vehicle.sql
s = [SETTINGS, "-- DWD vehicle: valid grid only (mapjoin dim_grid) + exact 8-column duplicate removal (DISTINCT).\n"
     "-- slot computed from start_time_15min: hour*4 + minute/15 + 1 (1..96).\n"]
for iso, ymd in DATES:
    s.append(f"INSERT OVERWRITE TABLE cpw_dwd.dwd_vehicle_15min PARTITION (dt='{ymd}')\n"
             "SELECT DISTINCT start_time_15min, grid_id, vehicle_type, num_vehicle, num_vehicle_d, num_vehicle_p, num_vehicle_c, avg_soc, slot\n"
             "FROM (\n"
             "  SELECT /*+ MAPJOIN(g) */\n"
             "    v.start_time_15min, v.grid_id, v.vehicle_type, v.num_vehicle, v.num_vehicle_d, v.num_vehicle_p, v.num_vehicle_c, v.avg_soc,\n"
             "    CAST(substr(v.start_time_15min,12,2) AS INT) * 4 + CAST(CAST(substr(v.start_time_15min,15,2) AS INT) / 15 AS INT) + 1 AS slot\n"
             "  FROM cpw_ods.vehicle_15min v\n"
             "  JOIN cpw_dim.dim_grid g ON v.grid_id = g.grid_id\n"
             f"  WHERE v.dt='{ymd}'\n"
             ") t;\n")
w("03d_dwd_vehicle.sql", "".join(s))

# ------------------------------------------------------------------ 07_export.sql
EXP = {
 "exp_kpi": "SELECT dt, land_grids, pile_grids, stations, streets, districts, piles_total, piles_normal, capacity_total_kw, capacity_normal_kw, daily_energy_kwh, avg_load_rate, vehicles_total, charging_vehicles_total, vehicle_rows, pile_rows, power_rows FROM cpw_dws.dws_kpi",
 "exp_daily_trend": "SELECT dt, weekday, is_weekend, is_fault_day, energy_kwh, peak_load_kw, peak_slot, avg_load_kw, load_rate, vehicle_count, charging_vehicle_count, missing_rate FROM cpw_dws.dws_city_daily",
 "exp_city_15min": "SELECT c.dt, c.slot, s.time_str, c.charge_load_kw, c.station_load_kw, c.pv_gen_kw, c.vehicle_count, c.charging_vehicle_count, CASE WHEN c.dt='2026-09-07' AND c.slot BETWEEN 69 AND 80 THEN 1 ELSE 0 END AS is_fault_window FROM cpw_dws.dws_city_15min c JOIN cpw_dim.dim_slot s ON c.slot=s.slot",
 "exp_district_daily": "SELECT dt, xzq_name, grid_cnt, street_cnt, pile_cnt, station_cnt, capacity_kw, energy_kwh, avg_power_kw, load_rate, vehicle_count, charging_vehicle_count, avg_daily_traffic, vehicle_pile_ratio FROM cpw_dws.dws_district_daily",
 "exp_district_15min": "SELECT dt, slot, xzq_name, charge_load_kw, station_load_kw, pv_gen_kw, vehicle_count, charging_vehicle_count, is_fault_window FROM cpw_dws.dws_district_15min",
 "exp_pile_type_stats": "SELECT pile_type, label, group_key, rated_power_kw, sort_order, pile_count, pile_share, capacity_kw, capacity_share FROM cpw_dws.dws_pile_type_stats",
 "exp_supply_structure": "SELECT dimension, item_key, label, pile_count, share, sort_order FROM cpw_dws.dws_supply_structure",
 "exp_grid_snapshot_base": "SELECT dt, grid_id, xzq_name, jd_name, lon, lat, pile_cnt, station_cnt, capacity_kw, pile_type_cnt, energy_kwh, avg_load_kw, load_rate, daily_vehicle_count, daily_charging_vehicle_count, avg_daily_traffic, avg_daily_charging_vehicles, vehicle_pile_ratio FROM cpw_dws.dws_grid_snapshot",
 "exp_grid_15min": "SELECT dt, slot, grid_id, charge_load_kw, station_load_kw, pv_gen_kw, vehicle_count, charging_vehicle_count, load_rate, is_fault_window FROM cpw_dws.dws_grid_15min",
 "exp_source_quality": "SELECT dt, rows_vehicle, rows_pile, rows_power, vehicle_valid_raw, vehicle_clean, vehicle_grid_slots, vehicle_bad_grid, vehicle_dup_rows FROM cpw_dws.dws_source_quality",
 "exp_recon_hist": "SELECT diff_kw, n FROM cpw_dws.dws_recon_hist",
 "exp_power_checks": "SELECT checked_rows, station_ge_charge_violations, night_pv_violations FROM cpw_dws.dws_power_checks",
 "exp_pile_checks": "SELECT rows_total, neg_rows, neg_cells, inv_violations FROM cpw_dws.dws_pile_checks",
 "exp_outage_slots": "SELECT side, slot, row_cnt FROM cpw_dws.dws_outage_slots",
 "exp_street_15min": "SELECT dt, slot, street_code, street, xzq_name, vehicle_count, charging_vehicle_count, charge_load_kw, station_load_kw, pv_gen_kw, pile_cnt, pile_occupied, is_fault_window FROM cpw_dws.dws_street_15min",
 "exp_street_daily": "SELECT dt, street_code, street, xzq_name, grid_cnt, pile_cnt, capacity_kw, energy_kwh, load_peak_kw, load_avg_kw, load_rate, vehicle_count, charging_vehicle_count, avg_daily_traffic, vehicle_pile_ratio FROM cpw_dws.dws_street_daily",
 "exp_forecast_input": "SELECT grid_id, slot, l01, l02, l03, l04, l06, l07 FROM cpw_dws.dws_forecast_input",
}
s = [SETTINGS, "-- Export Hive aggregates as TSV to /cpw/export/<name>/ ; fetched with hdfs dfs -getmerge to /data/cpw/export/<name>.tsv.\n"]
for name, q in EXP.items():
    s.append(f"INSERT OVERWRITE DIRECTORY '/cpw/export/{name}' ROW FORMAT DELIMITED FIELDS TERMINATED BY '\\t' STORED AS TEXTFILE {q};\n")
w("07_export.sql", "".join(s))

# ------------------------------------------------------------------ 07b_ads_external.sql
s = [SETTINGS, """-- cpw_ads external tables over Python-generated service exports uploaded to HDFS /cpw/ads/.
CREATE EXTERNAL TABLE IF NOT EXISTS cpw_ads.ads_grid_snapshot (
  dt STRING, grid_id STRING, xzq_name STRING, jd_name STRING, lon DOUBLE, lat DOUBLE,
  pile_cnt INT, station_cnt INT, capacity_kw DOUBLE, pile_type_cnt INT,
  energy_kwh DOUBLE, avg_load_kw DOUBLE, load_rate DOUBLE,
  daily_vehicle_count BIGINT, daily_charging_vehicle_count BIGINT,
  avg_daily_traffic DOUBLE, avg_daily_charging_vehicles DOUBLE, vehicle_pile_ratio DOUBLE,
  demand_score DOUBLE, supply_score DOUBLE, gap_score DOUBLE, idle_score DOUBLE,
  gap_rank INT, idle_rank INT,
  traffic_norm DOUBLE, charging_norm DOUBLE, shortage_norm DOUBLE
) ROW FORMAT DELIMITED FIELDS TERMINATED BY '\\t' STORED AS TEXTFILE
LOCATION '/cpw/ads/ads_grid_snapshot' TBLPROPERTIES ('skip.header.line.count'='1');

CREATE EXTERNAL TABLE IF NOT EXISTS cpw_ads.ads_forecast (
  dt STRING, slot INT, grid_id STRING, actual_kw DOUBLE, pred_kw DOUBLE, baseline_kw DOUBLE
) ROW FORMAT DELIMITED FIELDS TERMINATED BY '\\t' STORED AS TEXTFILE
LOCATION '/cpw/ads/ads_forecast' TBLPROPERTIES ('skip.header.line.count'='1');

CREATE EXTERNAL TABLE IF NOT EXISTS cpw_ads.ads_data_quality (
  metric_key STRING, metric_value DOUBLE, note STRING
) ROW FORMAT DELIMITED FIELDS TERMINATED BY '\\t' STORED AS TEXTFILE
LOCATION '/cpw/ads/ads_data_quality' TBLPROPERTIES ('skip.header.line.count'='1');

CREATE EXTERNAL TABLE IF NOT EXISTS cpw_ads.ads_street_15min (
  dt STRING, slot INT, street_code STRING, street STRING, xzq_name STRING,
  vehicle_count BIGINT, charging_vehicle_count BIGINT,
  charge_load_kw DOUBLE, station_load_kw DOUBLE, pv_gen_kw DOUBLE,
  pile_cnt INT, pile_occupied DOUBLE, is_fault_window INT
) ROW FORMAT DELIMITED FIELDS TERMINATED BY '\\t' STORED AS TEXTFILE
LOCATION '/cpw/ads/ads_street_15min' TBLPROPERTIES ('skip.header.line.count'='1');

CREATE EXTERNAL TABLE IF NOT EXISTS cpw_ads.ads_street_daily (
  dt STRING, street_code STRING, street STRING, xzq_name STRING, grid_cnt INT, pile_cnt INT,
  capacity_kw DOUBLE, energy_kwh DOUBLE, load_peak_kw DOUBLE, load_avg_kw DOUBLE, load_rate DOUBLE,
  vehicle_count BIGINT, charging_vehicle_count BIGINT, avg_daily_traffic DOUBLE, vehicle_pile_ratio DOUBLE
) ROW FORMAT DELIMITED FIELDS TERMINATED BY '\\t' STORED AS TEXTFILE
LOCATION '/cpw/ads/ads_street_daily' TBLPROPERTIES ('skip.header.line.count'='1');
"""]
w("07b_ads_external.sql", "".join(s))

# ------------------------------------------------------------------ 08_ads_views.sql
s = [SETTINGS, """-- cpw_ads views over cpw_dws (service-layer mirrors; same columns as MySQL ADS tables).
DROP VIEW IF EXISTS cpw_ads.ads_kpi;
CREATE VIEW cpw_ads.ads_kpi AS SELECT dt, land_grids, pile_grids, stations, streets, districts, piles_total, piles_normal, capacity_total_kw, capacity_normal_kw, daily_energy_kwh, avg_load_rate, vehicles_total, charging_vehicles_total, vehicle_rows, pile_rows, power_rows FROM cpw_dws.dws_kpi;
DROP VIEW IF EXISTS cpw_ads.ads_daily_trend;
CREATE VIEW cpw_ads.ads_daily_trend AS SELECT dt, weekday, is_weekend, is_fault_day, energy_kwh, peak_load_kw, peak_slot, avg_load_kw, load_rate, vehicle_count, charging_vehicle_count, missing_rate FROM cpw_dws.dws_city_daily;
DROP VIEW IF EXISTS cpw_ads.ads_city_15min;
CREATE VIEW cpw_ads.ads_city_15min AS SELECT c.dt, c.slot, s.time_str, c.charge_load_kw, c.station_load_kw, c.pv_gen_kw, c.vehicle_count, c.charging_vehicle_count, CASE WHEN c.dt='2026-09-07' AND c.slot BETWEEN 69 AND 80 THEN 1 ELSE 0 END AS is_fault_window FROM cpw_dws.dws_city_15min c JOIN cpw_dim.dim_slot s ON c.slot=s.slot;
DROP VIEW IF EXISTS cpw_ads.ads_district_daily;
CREATE VIEW cpw_ads.ads_district_daily AS SELECT dt, xzq_name, grid_cnt, street_cnt, pile_cnt, station_cnt, capacity_kw, energy_kwh, avg_power_kw, load_rate, vehicle_count, charging_vehicle_count, avg_daily_traffic, vehicle_pile_ratio FROM cpw_dws.dws_district_daily;
DROP VIEW IF EXISTS cpw_ads.ads_district_15min;
CREATE VIEW cpw_ads.ads_district_15min AS SELECT dt, slot, xzq_name, charge_load_kw, station_load_kw, pv_gen_kw, vehicle_count, charging_vehicle_count, is_fault_window FROM cpw_dws.dws_district_15min;
DROP VIEW IF EXISTS cpw_ads.ads_pile_type_stats;
CREATE VIEW cpw_ads.ads_pile_type_stats AS SELECT pile_type, label, group_key, rated_power_kw, sort_order, pile_count, pile_share, capacity_kw, capacity_share FROM cpw_dws.dws_pile_type_stats;
DROP VIEW IF EXISTS cpw_ads.ads_supply_structure;
CREATE VIEW cpw_ads.ads_supply_structure AS SELECT dimension, item_key, label, pile_count, share, sort_order FROM cpw_dws.dws_supply_structure;
DROP VIEW IF EXISTS cpw_ads.ads_grid_15min;
CREATE VIEW cpw_ads.ads_grid_15min AS SELECT dt, slot, grid_id, charge_load_kw, station_load_kw, pv_gen_kw, vehicle_count, charging_vehicle_count, load_rate, is_fault_window FROM cpw_dws.dws_grid_15min;
DROP VIEW IF EXISTS cpw_ads.ads_grid_snapshot_base;
CREATE VIEW cpw_ads.ads_grid_snapshot_base AS SELECT * FROM cpw_dws.dws_grid_snapshot;
"""]
w("08_ads_views.sql", "".join(s))
print("done")
