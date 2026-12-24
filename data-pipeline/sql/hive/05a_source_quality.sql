-- 05a: source coverage / cleaning counters (all Hive SQL; raw rows vs DWD rows vs distinct valid grid-slot)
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
set hive.vectorized.execution.enabled=true;
set hive.vectorized.execution.reduce.enabled=true;
set mapreduce.map.memory.mb=1536;
set mapreduce.reduce.memory.mb=3072;
set mapreduce.map.java.opts=-Xmx1126m;
set mapreduce.reduce.java.opts=-Xmx2457m;

CREATE TABLE IF NOT EXISTS cpw_dws.tmp_ods_counts (
  dt STRING, rows_vehicle BIGINT, rows_pile BIGINT, rows_power BIGINT
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.tmp_ods_counts
SELECT v.dt, v.c, p.c, w.c
FROM (SELECT dt, COUNT(*) AS c FROM cpw_ods.vehicle_15min GROUP BY dt) v
JOIN (SELECT dt, COUNT(*) AS c FROM cpw_ods.pile_15min GROUP BY dt) p ON v.dt = p.dt
JOIN (SELECT dt, COUNT(*) AS c FROM cpw_ods.power_15min GROUP BY dt) w ON v.dt = w.dt;

CREATE TABLE IF NOT EXISTS cpw_dws.tmp_vehicle_valid_raw (
  dt STRING, valid_raw BIGINT
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.tmp_vehicle_valid_raw
SELECT /*+ MAPJOIN(g) */ v.dt, COUNT(*)
FROM cpw_ods.vehicle_15min v JOIN cpw_dim.dim_grid g ON v.grid_id = g.grid_id
GROUP BY v.dt;

CREATE TABLE IF NOT EXISTS cpw_dws.tmp_vehicle_coverage (
  dt STRING, clean_rows BIGINT, grid_slots BIGINT
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.tmp_vehicle_coverage
SELECT dt, SUM(c) AS clean_rows, COUNT(*) AS grid_slots
FROM (SELECT dt, grid_id, slot, COUNT(*) AS c FROM cpw_dwd.dwd_vehicle_15min GROUP BY dt, grid_id, slot) t
GROUP BY dt;

CREATE TABLE IF NOT EXISTS cpw_dws.dws_source_quality (
  dt STRING, rows_vehicle BIGINT, rows_pile BIGINT, rows_power BIGINT,
  vehicle_valid_raw BIGINT, vehicle_clean BIGINT, vehicle_grid_slots BIGINT,
  vehicle_bad_grid BIGINT, vehicle_dup_rows BIGINT
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.dws_source_quality
SELECT o.dt, o.rows_vehicle, o.rows_pile, o.rows_power,
       r.valid_raw, c.clean_rows, c.grid_slots,
       o.rows_vehicle - r.valid_raw AS vehicle_bad_grid,
       r.valid_raw - c.clean_rows AS vehicle_dup_rows
FROM cpw_dws.tmp_ods_counts o
JOIN cpw_dws.tmp_vehicle_valid_raw r ON o.dt = r.dt
JOIN cpw_dws.tmp_vehicle_coverage c ON o.dt = c.dt;
