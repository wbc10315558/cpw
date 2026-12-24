-- 05i: all 7 days x 28,110 grids daily vehicle counts (196,770 rows) for the 7-day grid snapshots.
set hive.execution.engine=mr;
set hive.exec.parallel=false;
set hive.exec.reducers.bytes.per.reducer=134217728;
set hive.exec.reducers.max=8;
set hive.compute.query.using.stats=false;
set hive.stats.autogather=false;
set hive.vectorized.execution.enabled=false;
set hive.vectorized.execution.reduce.enabled=false;
set mapreduce.map.memory.mb=1536;
set mapreduce.reduce.memory.mb=3072;
set mapreduce.map.java.opts=-Xmx1126m;
set mapreduce.reduce.java.opts=-Xmx2457m;

INSERT OVERWRITE DIRECTORY '/cpw/export/exp_grid_daily_vehicle_7d' ROW FORMAT DELIMITED FIELDS TERMINATED BY '\t' STORED AS TEXTFILE
SELECT dt, grid_id, SUM(num_vehicle) AS daily_vehicle_count, SUM(num_vehicle_c) AS daily_charging_vehicle_count
FROM cpw_dwd.dwd_vehicle_15min
GROUP BY dt, grid_id;
