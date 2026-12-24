-- 05b2: city daily + KPI only (resume after 05b failed post dws_city_15min/tmp_dim_counts).
-- Column fix: dws_source_quality has rows_vehicle, rows_pile, rows_power (not power_rows).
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
