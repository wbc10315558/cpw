-- 05f: forecast input: 5,000 pile grids x 96 slots, wide by day (09-01..09-04, 09-06, 09-07 charge_load; NULL when missing)
set hive.execution.engine=mr;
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

CREATE TABLE IF NOT EXISTS cpw_dws.dws_forecast_input (
  grid_id STRING, slot INT, l01 DOUBLE, l02 DOUBLE, l03 DOUBLE, l04 DOUBLE, l06 DOUBLE, l07 DOUBLE
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.dws_forecast_input
SELECT p.grid_id, p.slot,
       MAX(CASE WHEN p.dt = '20260901' THEN p.charge_load END) AS l01,
       MAX(CASE WHEN p.dt = '20260902' THEN p.charge_load END) AS l02,
       MAX(CASE WHEN p.dt = '20260903' THEN p.charge_load END) AS l03,
       MAX(CASE WHEN p.dt = '20260904' THEN p.charge_load END) AS l04,
       MAX(CASE WHEN p.dt = '20260906' THEN p.charge_load END) AS l06,
       MAX(CASE WHEN p.dt = '20260907' THEN p.charge_load END) AS l07
FROM cpw_dwd.dwd_power_15min p
LEFT SEMI JOIN (SELECT DISTINCT grid_id FROM cpw_dim.dim_pile_profile) pg ON p.grid_id = pg.grid_id
WHERE p.dt IN ('20260901','20260902','20260903','20260904','20260906','20260907')
GROUP BY p.grid_id, p.slot;
