-- 05e: street-level aggregation from RAW ODS (same semantics as generator's HBase export street_*.csv:
--      valid grid only, raw vehicle rows incl. duplicates, full 226 x 7 x 96 zero-filled grid).
--      Then district 15min (from street 15min, per data-model 1.3) and district daily.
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
-- tmp_district_static.pile_cnt / station_cnt (capacity & energy were fine). Disable vectorization + CAST counts.
set hive.vectorized.execution.enabled=false;
set hive.vectorized.execution.reduce.enabled=false;
set mapreduce.map.memory.mb=1536;
set mapreduce.reduce.memory.mb=3072;
set mapreduce.map.java.opts=-Xmx1126m;
set mapreduce.reduce.java.opts=-Xmx2457m;

CREATE TABLE IF NOT EXISTS cpw_dws.tmp_street_power_15min (
  ymd STRING, street_code STRING, slot INT,
  charge_load_kw DOUBLE, station_load_kw DOUBLE, pv_gen_kw DOUBLE
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.tmp_street_power_15min
SELECT /*+ MAPJOIN(g) */ p0.dt AS ymd, g.street_code AS street_code, p0.slot,
       SUM(p0.charge_load) AS charge_load_kw, SUM(p0.station_load) AS station_load_kw, SUM(p0.pv_gen) AS pv_gen_kw
FROM cpw_ods.power_15min p0
JOIN cpw_dim.dim_grid g ON p0.grid_id = g.grid_id
GROUP BY p0.dt, g.street_code, p0.slot;

CREATE TABLE IF NOT EXISTS cpw_dws.tmp_street_vehicle_15min (
  ymd STRING, street_code STRING, slot INT, vehicle_count BIGINT, charging_vehicle_count BIGINT
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.tmp_street_vehicle_15min
SELECT /*+ MAPJOIN(g) */ v0.dt AS ymd, g.street_code AS street_code, v0.slot,
       SUM(v0.num_vehicle) AS vehicle_count, SUM(v0.num_vehicle_c) AS charging_vehicle_count
FROM cpw_dwd.dwd_vehicle_15min v0
JOIN cpw_dim.dim_grid g ON v0.grid_id = g.grid_id
GROUP BY v0.dt, g.street_code, v0.slot;

-- ---------------------------------------------------------------- street 15min (151,872 = 226 x 7 x 96, zeros for missing)
CREATE TABLE IF NOT EXISTS cpw_dws.dws_street_15min (
  dt STRING, slot INT, street_code STRING, street STRING, xzq_name STRING,
  vehicle_count BIGINT, charging_vehicle_count BIGINT,
  charge_load_kw DOUBLE, station_load_kw DOUBLE, pv_gen_kw DOUBLE,
  pile_cnt INT, pile_occupied DOUBLE, is_fault_window INT
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.dws_street_15min
SELECT dd.dt, s.slot, sd.street_code, sd.street, sd.xzq_name,
       COALESCE(v.vehicle_count, 0), COALESCE(v.charging_vehicle_count, 0),
       COALESCE(p.charge_load_kw, 0.0), COALESCE(p.station_load_kw, 0.0), COALESCE(p.pv_gen_kw, 0.0),
       sd.pile_cnt,
       ROUND(COALESCE(p.charge_load_kw, 0.0) / 30.0, 1) AS pile_occupied,
       CASE WHEN dd.dt = '2026-09-07' AND s.slot BETWEEN 69 AND 80 THEN 1 ELSE 0 END AS is_fault_window
FROM cpw_dim.dim_street sd
CROSS JOIN cpw_dim.dim_date dd
CROSS JOIN cpw_dim.dim_slot s
LEFT JOIN cpw_dws.tmp_street_power_15min p
  ON dd.ymd = p.ymd AND s.slot = p.slot AND sd.street_code = p.street_code
LEFT JOIN cpw_dws.tmp_street_vehicle_15min v
  ON dd.ymd = v.ymd AND s.slot = v.slot AND sd.street_code = v.street_code;

-- ---------------------------------------------------------------- street daily (1,582 = 226 x 7; final ads_street_daily schema)
-- Vehicle counts come from cleaned DWD (bad grid removed, exact duplicates deduped), consistent with city/grid.
-- Energy/loads from raw power observations; energy rounded to 0.1 kWh per street-day (same rounding as export CSV).
CREATE TABLE IF NOT EXISTS cpw_dws.dws_street_daily (
  dt STRING, street_code STRING, street STRING, xzq_name STRING,
  grid_cnt INT, pile_cnt INT, capacity_kw DOUBLE, energy_kwh DOUBLE,
  load_peak_kw DOUBLE, load_avg_kw DOUBLE, load_rate DOUBLE,
  vehicle_count BIGINT, charging_vehicle_count BIGINT, avg_daily_traffic DOUBLE, vehicle_pile_ratio DOUBLE
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.dws_street_daily
SELECT a.dt, a.street_code, a.street, a.xzq_name, sd.grid_cnt, a.pile_cnt,
       COALESCE(c.capacity_kw, 0.0) AS capacity_kw,
       a.energy_kwh, a.load_peak_kw, a.load_avg_kw,
       CASE WHEN COALESCE(c.capacity_kw, 0.0) > 0 THEN a.energy_kwh / (c.capacity_kw * 24.0) ELSE NULL END AS load_rate,
       a.vehicle_count, a.charging_vehicle_count,
       av.avg_daily_traffic,
       CASE WHEN a.pile_cnt > 0 THEN a.vehicle_count / a.pile_cnt ELSE NULL END AS vehicle_pile_ratio
FROM (
  SELECT dt, street_code, street, xzq_name,
         SUM(vehicle_count) AS vehicle_count, SUM(charging_vehicle_count) AS charging_vehicle_count,
         ROUND(SUM(charge_load_kw) * 0.25, 1) AS energy_kwh,
         MAX(charge_load_kw) AS load_peak_kw, AVG(charge_load_kw) AS load_avg_kw,
         MAX(pile_cnt) AS pile_cnt
  FROM cpw_dws.dws_street_15min
  GROUP BY dt, street_code, street, xzq_name
) a
JOIN cpw_dim.dim_street sd ON a.street_code = sd.street_code
LEFT JOIN (
  SELECT g.street_code, SUM(p.rated_power_kw) AS capacity_kw
  FROM cpw_dim.dim_pile_info p JOIN cpw_dim.dim_grid g ON p.grid_id = g.grid_id
  GROUP BY g.street_code
) c ON a.street_code = c.street_code
JOIN (
  SELECT street_code, SUM(vehicle_count) / 7.0 AS avg_daily_traffic
  FROM (
    SELECT street_code, dt, SUM(vehicle_count) AS vehicle_count
    FROM cpw_dws.dws_street_15min GROUP BY street_code, dt
  ) x GROUP BY street_code
) av ON a.street_code = av.street_code;

-- ---------------------------------------------------------------- district 15min = SUM(street 15min) per data-model 1.3
CREATE TABLE IF NOT EXISTS cpw_dws.dws_district_15min (
  dt STRING, slot INT, xzq_name STRING,
  charge_load_kw DOUBLE, station_load_kw DOUBLE, pv_gen_kw DOUBLE,
  vehicle_count BIGINT, charging_vehicle_count BIGINT, is_fault_window INT
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.dws_district_15min
SELECT dt, slot, xzq_name,
       SUM(charge_load_kw), SUM(station_load_kw), SUM(pv_gen_kw),
       SUM(vehicle_count), SUM(charging_vehicle_count), MAX(is_fault_window)
FROM cpw_dws.dws_street_15min
GROUP BY dt, slot, xzq_name;

-- ---------------------------------------------------------------- district static / energy / vehicle helpers
CREATE TABLE IF NOT EXISTS cpw_dws.tmp_district_static (
  xzq_name STRING, grid_cnt INT, street_cnt INT, pile_cnt INT, station_cnt INT, capacity_kw DOUBLE
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.tmp_district_static
SELECT d.xzq_name, d.grid_cnt, d.street_cnt, COALESCE(pl.pile_cnt, 0), COALESCE(st.station_cnt, 0), COALESCE(pl.cap, 0.0)
FROM cpw_dim.dim_district d
LEFT JOIN (
  SELECT g.xzq_name, CAST(COUNT(*) AS INT) AS pile_cnt, CAST(SUM(p.rated_power_kw) AS DOUBLE) AS cap
  FROM cpw_dim.dim_pile_info p JOIN cpw_dim.dim_grid g ON p.grid_id = g.grid_id
  GROUP BY g.xzq_name
) pl ON d.xzq_name = pl.xzq_name
LEFT JOIN (
  SELECT xzq_name, CAST(COUNT(*) AS INT) AS station_cnt FROM cpw_dim.dim_station_info GROUP BY xzq_name
) st ON d.xzq_name = st.xzq_name;

CREATE TABLE IF NOT EXISTS cpw_dws.tmp_district_energy_daily (
  dt STRING, xzq_name STRING, energy_kwh DOUBLE
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.tmp_district_energy_daily
SELECT dd.dt, sd.xzq_name, SUM(p.charge_load_kw) * 0.25 AS energy_kwh
FROM cpw_dws.tmp_street_power_15min p
JOIN cpw_dim.dim_street sd ON p.street_code = sd.street_code
JOIN cpw_dim.dim_date dd ON p.ymd = dd.ymd
GROUP BY dd.dt, sd.xzq_name;

CREATE TABLE IF NOT EXISTS cpw_dws.tmp_district_vehicle_daily (
  dt STRING, xzq_name STRING, vehicle_count BIGINT, charging_vehicle_count BIGINT
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.tmp_district_vehicle_daily
SELECT dt, xzq_name, SUM(vehicle_count), SUM(charging_vehicle_count)
FROM cpw_dws.dws_street_daily
GROUP BY dt, xzq_name;

CREATE TABLE IF NOT EXISTS cpw_dws.tmp_district_avg_traffic (
  xzq_name STRING, avg_daily_traffic DOUBLE
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.tmp_district_avg_traffic
SELECT xzq_name, SUM(vehicle_count) / 7.0 FROM cpw_dws.dws_street_daily GROUP BY xzq_name;

-- ---------------------------------------------------------------- district daily (112 = 16 x 7)
CREATE TABLE IF NOT EXISTS cpw_dws.dws_district_daily (
  dt STRING, xzq_name STRING, grid_cnt INT, street_cnt INT, pile_cnt INT, station_cnt INT,
  capacity_kw DOUBLE, energy_kwh DOUBLE, avg_power_kw DOUBLE, load_rate DOUBLE,
  vehicle_count BIGINT, charging_vehicle_count BIGINT, avg_daily_traffic DOUBLE, vehicle_pile_ratio DOUBLE
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.dws_district_daily
SELECT dd.dt, ds.xzq_name, ds.grid_cnt, ds.street_cnt, ds.pile_cnt, ds.station_cnt, ds.capacity_kw,
       COALESCE(e.energy_kwh, 0.0) AS energy_kwh,
       COALESCE(e.energy_kwh, 0.0) / 24.0 AS avg_power_kw,
       CASE WHEN ds.capacity_kw > 0 THEN COALESCE(e.energy_kwh, 0.0) / (ds.capacity_kw * 24.0) ELSE NULL END AS load_rate,
       COALESCE(v.vehicle_count, 0) AS vehicle_count,
       COALESCE(v.charging_vehicle_count, 0) AS charging_vehicle_count,
       COALESCE(a.avg_daily_traffic, 0.0) AS avg_daily_traffic,
       CASE WHEN ds.pile_cnt > 0 THEN COALESCE(v.vehicle_count, 0) / ds.pile_cnt ELSE NULL END AS vehicle_pile_ratio
FROM cpw_dim.dim_date dd
CROSS JOIN cpw_dws.tmp_district_static ds
LEFT JOIN cpw_dws.tmp_district_energy_daily e ON dd.dt = e.dt AND ds.xzq_name = e.xzq_name
LEFT JOIN cpw_dws.tmp_district_vehicle_daily v ON dd.dt = v.dt AND ds.xzq_name = v.xzq_name
LEFT JOIN cpw_dws.tmp_district_avg_traffic a ON ds.xzq_name = a.xzq_name;
