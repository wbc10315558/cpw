-- 05b: city 15min (power raw + cleaned DWD vehicle), city daily trend, KPI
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
set hive.vectorized.execution.enabled=true;
set hive.vectorized.execution.reduce.enabled=true;
set mapreduce.map.memory.mb=1536;
set mapreduce.reduce.memory.mb=3072;
set mapreduce.map.java.opts=-Xmx1126m;
set mapreduce.reduce.java.opts=-Xmx2457m;

-- ---------------------------------------------------------------- city 15min
CREATE TABLE IF NOT EXISTS cpw_dws.dws_city_15min (
  dt STRING, slot INT, charge_load_kw DOUBLE, station_load_kw DOUBLE, pv_gen_kw DOUBLE,
  vehicle_count BIGINT, charging_vehicle_count BIGINT
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.dws_city_15min
SELECT COALESCE(p.dt, v.dt) AS dt, COALESCE(p.slot, v.slot) AS slot,
       COALESCE(p.charge_load_kw, 0.0), COALESCE(p.station_load_kw, 0.0), COALESCE(p.pv_gen_kw, 0.0),
       COALESCE(v.vehicle_count, 0), COALESCE(v.charging_vehicle_count, 0)
FROM (
  SELECT dd.dt AS dt, p.slot,
         SUM(p.charge_load) AS charge_load_kw, SUM(p.station_load) AS station_load_kw, SUM(p.pv_gen) AS pv_gen_kw
  FROM (SELECT dt AS ymd, slot, charge_load, station_load, pv_gen FROM cpw_dwd.dwd_power_15min) p
  JOIN cpw_dim.dim_date dd ON p.ymd = dd.ymd
  GROUP BY dd.dt, p.slot
) p
FULL OUTER JOIN (
  SELECT dd.dt AS dt, v.slot,
         SUM(v.num_vehicle) AS vehicle_count, SUM(v.num_vehicle_c) AS charging_vehicle_count
  FROM cpw_dwd.dwd_vehicle_15min v
  JOIN cpw_dim.dim_date dd ON v.dt = dd.ymd
  GROUP BY dd.dt, v.slot
) v ON p.dt = v.dt AND p.slot = v.slot;

-- ---------------------------------------------------------------- static dim counts (single row)
CREATE TABLE IF NOT EXISTS cpw_dws.tmp_dim_counts (
  land_grids INT, pile_grids INT, stations INT, streets INT, districts INT,
  piles_total INT, piles_normal INT, capacity_total_kw DOUBLE, capacity_normal_kw DOUBLE
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.tmp_dim_counts
SELECT g.cnt, pg.cnt, st.cnt, sr.cnt, ds.cnt, pl.cnt, pl.normal_cnt, pl.cap, pl.cap_normal
FROM (SELECT COUNT(*) AS cnt FROM cpw_dim.dim_grid) g
CROSS JOIN (SELECT COUNT(DISTINCT grid_id) AS cnt FROM cpw_dim.dim_pile_info) pg
CROSS JOIN (SELECT COUNT(*) AS cnt FROM cpw_dim.dim_station_info) st
CROSS JOIN (SELECT COUNT(*) AS cnt FROM cpw_dim.dim_street) sr
CROSS JOIN (SELECT COUNT(*) AS cnt FROM cpw_dim.dim_district) ds
CROSS JOIN (
  SELECT COUNT(*) AS cnt,
         SUM(CASE WHEN status = '正常' THEN 1 ELSE 0 END) AS normal_cnt,
         SUM(rated_power_kw) AS cap,
         SUM(CASE WHEN status = '正常' THEN rated_power_kw ELSE 0 END) AS cap_normal
  FROM cpw_dim.dim_pile_info
) pl;

-- ---------------------------------------------------------------- city daily
CREATE TABLE IF NOT EXISTS cpw_dws.dws_city_daily (
  dt STRING, weekday STRING, is_weekend INT, is_fault_day INT,
  energy_kwh DOUBLE, peak_load_kw DOUBLE, peak_slot INT, avg_load_kw DOUBLE, load_rate DOUBLE,
  vehicle_count BIGINT, charging_vehicle_count BIGINT, missing_rate DOUBLE,
  vehicle_rows BIGINT, pile_rows BIGINT, power_rows BIGINT,
  capacity_total_kw DOUBLE, capacity_normal_kw DOUBLE
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.dws_city_daily
SELECT c.dt, d.weekday, d.is_weekend, d.is_fault_day,
       c.energy_kwh, pk.peak_load_kw, pk.peak_slot, c.energy_kwh / 24.0 AS avg_load_kw,
       c.energy_kwh / (cap.capacity_total_kw * 24.0) AS load_rate,
       c.vehicle_count, c.charging_vehicle_count,
       -- DOUBLE arithmetic (1.0 is DECIMAL in Hive; DECIMAL subtraction truncated to 8 decimals in the materialized run)
       CAST(1.0 AS DOUBLE) - CAST(q.rows_power AS DOUBLE) / CAST(28110.0 * 96.0 AS DOUBLE) AS missing_rate,
       q.rows_vehicle, q.rows_pile, q.rows_power,
       cap.capacity_total_kw, cap.capacity_normal_kw
FROM (
  SELECT dt, SUM(charge_load_kw) * 0.25 AS energy_kwh,
         SUM(vehicle_count) AS vehicle_count, SUM(charging_vehicle_count) AS charging_vehicle_count
  FROM cpw_dws.dws_city_15min GROUP BY dt
) c
JOIN cpw_dim.dim_date d ON c.dt = d.dt
JOIN (
  SELECT a.dt, MIN(a.slot) AS peak_slot, MAX(a.charge_load_kw) AS peak_load_kw
  FROM cpw_dws.dws_city_15min a
  JOIN (SELECT dt, MAX(charge_load_kw) AS mx FROM cpw_dws.dws_city_15min GROUP BY dt) b
    ON a.dt = b.dt AND a.charge_load_kw = b.mx
  GROUP BY a.dt
) pk ON c.dt = pk.dt
JOIN cpw_dws.dws_source_quality q ON d.ymd = q.dt
CROSS JOIN cpw_dws.tmp_dim_counts cap;

-- ---------------------------------------------------------------- KPI (ads_kpi source)
CREATE TABLE IF NOT EXISTS cpw_dws.dws_kpi (
  dt STRING, land_grids INT, pile_grids INT, stations INT, streets INT, districts INT,
  piles_total INT, piles_normal INT, capacity_total_kw DOUBLE, capacity_normal_kw DOUBLE,
  daily_energy_kwh DOUBLE, avg_load_rate DOUBLE, vehicles_total BIGINT, charging_vehicles_total BIGINT,
  vehicle_rows BIGINT, pile_rows BIGINT, power_rows BIGINT
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.dws_kpi
SELECT c.dt, g.land_grids, g.pile_grids, g.stations, g.streets, g.districts,
       g.piles_total, g.piles_normal, g.capacity_total_kw, g.capacity_normal_kw,
       c.energy_kwh, c.load_rate, c.vehicle_count, c.charging_vehicle_count,
       c.vehicle_rows, c.pile_rows, c.power_rows
FROM cpw_dws.dws_city_daily c
CROSS JOIN cpw_dws.tmp_dim_counts g;
