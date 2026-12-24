-- 05d: grid snapshot base (28,110 grids, 09-07) and latest-day grid x slot (480,000 rows)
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
set hive.strict.checks.cartesian.product=false;
-- REPRODUCIBILITY FIX (2026-12-24): Hive 3.1.3 vectorized mapjoin + COALESCE(BIGINT COUNT(*),0) zeroed
-- pile_cnt/station_cnt/pile_type_cnt in dws_grid_snapshot (capacity/energy/vehicle sums were fine).
-- Disable vectorization for this file and CAST COUNT aggregates to INT.
set hive.vectorized.execution.enabled=false;
set hive.vectorized.execution.reduce.enabled=false;
set mapreduce.map.memory.mb=1536;
set mapreduce.reduce.memory.mb=3072;
set mapreduce.map.java.opts=-Xmx1126m;
set mapreduce.reduce.java.opts=-Xmx2457m;

-- ---------------------------------------------------------------- grid snapshot base (scores added in Python)
CREATE TABLE IF NOT EXISTS cpw_dws.dws_grid_snapshot (
  dt STRING, grid_id STRING, xzq_name STRING, jd_name STRING, lon DOUBLE, lat DOUBLE,
  pile_cnt INT, station_cnt INT, capacity_kw DOUBLE, pile_type_cnt INT,
  energy_kwh DOUBLE, avg_load_kw DOUBLE, load_rate DOUBLE,
  daily_vehicle_count BIGINT, daily_charging_vehicle_count BIGINT,
  avg_daily_traffic DOUBLE, avg_daily_charging_vehicles DOUBLE, vehicle_pile_ratio DOUBLE
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.dws_grid_snapshot
SELECT '2026-09-07' AS dt, g.grid_id, g.xzq_name, g.jd_name, g.lon, g.lat,
       COALESCE(p.pile_cnt, 0) AS pile_cnt, COALESCE(st.station_cnt, 0) AS station_cnt,
       COALESCE(p.capacity_kw, 0.0) AS capacity_kw, COALESCE(p.pile_type_cnt, 0) AS pile_type_cnt,
       COALESCE(pw.energy_kwh, 0.0) AS energy_kwh,
       COALESCE(pw.energy_kwh, 0.0) / 24.0 AS avg_load_kw,
       CASE WHEN COALESCE(p.capacity_kw, 0.0) > 0 THEN COALESCE(pw.energy_kwh, 0.0) / (p.capacity_kw * 24.0) ELSE NULL END AS load_rate,
       COALESCE(v1.dv, 0) AS daily_vehicle_count,
       COALESCE(v1.dcv, 0) AS daily_charging_vehicle_count,
       COALESCE(v7.adt, 0.0) AS avg_daily_traffic,
       COALESCE(v7.adc, 0.0) AS avg_daily_charging_vehicles,
       CASE WHEN COALESCE(p.pile_cnt, 0) > 0 THEN COALESCE(v1.dv, 0) / p.pile_cnt ELSE NULL END AS vehicle_pile_ratio
FROM cpw_dim.dim_grid g
LEFT JOIN (
  SELECT grid_id, CAST(COUNT(*) AS INT) AS pile_cnt, CAST(SUM(rated_power_kw) AS DOUBLE) AS capacity_kw, CAST(COUNT(DISTINCT pile_type) AS INT) AS pile_type_cnt
  FROM cpw_dim.dim_pile_info GROUP BY grid_id
) p ON g.grid_id = p.grid_id
LEFT JOIN (
  SELECT grid_id, CAST(COUNT(*) AS INT) AS station_cnt FROM cpw_dim.dim_station_info GROUP BY grid_id
) st ON g.grid_id = st.grid_id
LEFT JOIN (
  SELECT grid_id, SUM(charge_load) * 0.25 AS energy_kwh
  FROM cpw_dwd.dwd_power_15min WHERE dt = '20260907' GROUP BY grid_id
) pw ON g.grid_id = pw.grid_id
LEFT JOIN (
  SELECT grid_id, SUM(num_vehicle) AS dv, SUM(num_vehicle_c) AS dcv
  FROM cpw_dwd.dwd_vehicle_15min WHERE dt = '20260907' GROUP BY grid_id
) v1 ON g.grid_id = v1.grid_id
LEFT JOIN (
  SELECT grid_id, SUM(num_vehicle) / 7.0 AS adt, SUM(num_vehicle_c) / 7.0 AS adc
  FROM cpw_dwd.dwd_vehicle_15min GROUP BY grid_id
) v7 ON g.grid_id = v7.grid_id;

-- ---------------------------------------------------------------- latest-day grid x slot (5,000 pile grids x 96)
CREATE TABLE IF NOT EXISTS cpw_dws.dws_grid_15min (
  dt STRING, slot INT, grid_id STRING,
  charge_load_kw DOUBLE, station_load_kw DOUBLE, pv_gen_kw DOUBLE,
  vehicle_count BIGINT, charging_vehicle_count BIGINT,
  load_rate DOUBLE, is_fault_window INT
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.dws_grid_15min
SELECT '2026-09-07' AS dt, s.slot, pg.grid_id,
       p.charge_load_kw, p.station_load_kw, p.pv_gen_kw,
       v.vehicle_count, v.charging_vehicle_count,
       CASE WHEN pg.cap > 0 AND p.charge_load_kw IS NOT NULL THEN p.charge_load_kw / pg.cap ELSE NULL END AS load_rate,
       CASE WHEN s.slot BETWEEN 69 AND 80 THEN 1 ELSE 0 END AS is_fault_window
FROM (
  SELECT grid_id, SUM(rated_power_kw) AS cap FROM cpw_dim.dim_pile_info GROUP BY grid_id
) pg
CROSS JOIN cpw_dim.dim_slot s
LEFT JOIN (
  SELECT grid_id, slot, SUM(charge_load) AS charge_load_kw, SUM(station_load) AS station_load_kw, SUM(pv_gen) AS pv_gen_kw
  FROM cpw_dwd.dwd_power_15min WHERE dt = '20260907' GROUP BY grid_id, slot
) p ON pg.grid_id = p.grid_id AND s.slot = p.slot
LEFT JOIN (
  SELECT v0.grid_id, v0.slot, SUM(v0.num_vehicle) AS vehicle_count, SUM(v0.num_vehicle_c) AS charging_vehicle_count
  FROM cpw_dwd.dwd_vehicle_15min v0
  LEFT SEMI JOIN (SELECT DISTINCT grid_id FROM cpw_dim.dim_pile_profile) pg0 ON v0.grid_id = pg0.grid_id
  WHERE v0.dt = '20260907'
  GROUP BY v0.grid_id, v0.slot
) v ON pg.grid_id = v.grid_id AND s.slot = v.slot;
