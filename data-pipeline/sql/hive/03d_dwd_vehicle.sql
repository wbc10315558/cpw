-- CPW pipeline Hive settings (MR engine; 4 vcores / 24GB YARN node).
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
-- DWD vehicle: valid grid only (mapjoin dim_grid) + exact 8-column duplicate removal (DISTINCT).
-- slot computed from start_time_15min: hour*4 + minute/15 + 1 (1..96).
INSERT OVERWRITE TABLE cpw_dwd.dwd_vehicle_15min PARTITION (dt='20260901')
SELECT DISTINCT start_time_15min, grid_id, vehicle_type, num_vehicle, num_vehicle_d, num_vehicle_p, num_vehicle_c, avg_soc, slot
FROM (
  SELECT /*+ MAPJOIN(g) */
    v.start_time_15min, v.grid_id, v.vehicle_type, v.num_vehicle, v.num_vehicle_d, v.num_vehicle_p, v.num_vehicle_c, v.avg_soc,
    CAST(substr(v.start_time_15min,12,2) AS INT) * 4 + CAST(CAST(substr(v.start_time_15min,15,2) AS INT) / 15 AS INT) + 1 AS slot
  FROM cpw_ods.vehicle_15min v
  JOIN cpw_dim.dim_grid g ON v.grid_id = g.grid_id
  WHERE v.dt='20260901'
) t;
INSERT OVERWRITE TABLE cpw_dwd.dwd_vehicle_15min PARTITION (dt='20260902')
SELECT DISTINCT start_time_15min, grid_id, vehicle_type, num_vehicle, num_vehicle_d, num_vehicle_p, num_vehicle_c, avg_soc, slot
FROM (
  SELECT /*+ MAPJOIN(g) */
    v.start_time_15min, v.grid_id, v.vehicle_type, v.num_vehicle, v.num_vehicle_d, v.num_vehicle_p, v.num_vehicle_c, v.avg_soc,
    CAST(substr(v.start_time_15min,12,2) AS INT) * 4 + CAST(CAST(substr(v.start_time_15min,15,2) AS INT) / 15 AS INT) + 1 AS slot
  FROM cpw_ods.vehicle_15min v
  JOIN cpw_dim.dim_grid g ON v.grid_id = g.grid_id
  WHERE v.dt='20260902'
) t;
INSERT OVERWRITE TABLE cpw_dwd.dwd_vehicle_15min PARTITION (dt='20260903')
SELECT DISTINCT start_time_15min, grid_id, vehicle_type, num_vehicle, num_vehicle_d, num_vehicle_p, num_vehicle_c, avg_soc, slot
FROM (
  SELECT /*+ MAPJOIN(g) */
    v.start_time_15min, v.grid_id, v.vehicle_type, v.num_vehicle, v.num_vehicle_d, v.num_vehicle_p, v.num_vehicle_c, v.avg_soc,
    CAST(substr(v.start_time_15min,12,2) AS INT) * 4 + CAST(CAST(substr(v.start_time_15min,15,2) AS INT) / 15 AS INT) + 1 AS slot
  FROM cpw_ods.vehicle_15min v
  JOIN cpw_dim.dim_grid g ON v.grid_id = g.grid_id
  WHERE v.dt='20260903'
) t;
INSERT OVERWRITE TABLE cpw_dwd.dwd_vehicle_15min PARTITION (dt='20260904')
SELECT DISTINCT start_time_15min, grid_id, vehicle_type, num_vehicle, num_vehicle_d, num_vehicle_p, num_vehicle_c, avg_soc, slot
FROM (
  SELECT /*+ MAPJOIN(g) */
    v.start_time_15min, v.grid_id, v.vehicle_type, v.num_vehicle, v.num_vehicle_d, v.num_vehicle_p, v.num_vehicle_c, v.avg_soc,
    CAST(substr(v.start_time_15min,12,2) AS INT) * 4 + CAST(CAST(substr(v.start_time_15min,15,2) AS INT) / 15 AS INT) + 1 AS slot
  FROM cpw_ods.vehicle_15min v
  JOIN cpw_dim.dim_grid g ON v.grid_id = g.grid_id
  WHERE v.dt='20260904'
) t;
INSERT OVERWRITE TABLE cpw_dwd.dwd_vehicle_15min PARTITION (dt='20260905')
SELECT DISTINCT start_time_15min, grid_id, vehicle_type, num_vehicle, num_vehicle_d, num_vehicle_p, num_vehicle_c, avg_soc, slot
FROM (
  SELECT /*+ MAPJOIN(g) */
    v.start_time_15min, v.grid_id, v.vehicle_type, v.num_vehicle, v.num_vehicle_d, v.num_vehicle_p, v.num_vehicle_c, v.avg_soc,
    CAST(substr(v.start_time_15min,12,2) AS INT) * 4 + CAST(CAST(substr(v.start_time_15min,15,2) AS INT) / 15 AS INT) + 1 AS slot
  FROM cpw_ods.vehicle_15min v
  JOIN cpw_dim.dim_grid g ON v.grid_id = g.grid_id
  WHERE v.dt='20260905'
) t;
INSERT OVERWRITE TABLE cpw_dwd.dwd_vehicle_15min PARTITION (dt='20260906')
SELECT DISTINCT start_time_15min, grid_id, vehicle_type, num_vehicle, num_vehicle_d, num_vehicle_p, num_vehicle_c, avg_soc, slot
FROM (
  SELECT /*+ MAPJOIN(g) */
    v.start_time_15min, v.grid_id, v.vehicle_type, v.num_vehicle, v.num_vehicle_d, v.num_vehicle_p, v.num_vehicle_c, v.avg_soc,
    CAST(substr(v.start_time_15min,12,2) AS INT) * 4 + CAST(CAST(substr(v.start_time_15min,15,2) AS INT) / 15 AS INT) + 1 AS slot
  FROM cpw_ods.vehicle_15min v
  JOIN cpw_dim.dim_grid g ON v.grid_id = g.grid_id
  WHERE v.dt='20260906'
) t;
INSERT OVERWRITE TABLE cpw_dwd.dwd_vehicle_15min PARTITION (dt='20260907')
SELECT DISTINCT start_time_15min, grid_id, vehicle_type, num_vehicle, num_vehicle_d, num_vehicle_p, num_vehicle_c, avg_soc, slot
FROM (
  SELECT /*+ MAPJOIN(g) */
    v.start_time_15min, v.grid_id, v.vehicle_type, v.num_vehicle, v.num_vehicle_d, v.num_vehicle_p, v.num_vehicle_c, v.avg_soc,
    CAST(substr(v.start_time_15min,12,2) AS INT) * 4 + CAST(CAST(substr(v.start_time_15min,15,2) AS INT) / 15 AS INT) + 1 AS slot
  FROM cpw_ods.vehicle_15min v
  JOIN cpw_dim.dim_grid g ON v.grid_id = g.grid_id
  WHERE v.dt='20260907'
) t;
