-- 05l: map-only export of DWD vehicle for the 7-day grid rebuild (36.1M rows; no joins/shuffle).
set hive.execution.engine=mr;
set hive.compute.query.using.stats=false;
set hive.stats.autogather=false;
set hive.vectorized.execution.enabled=false;
set hive.vectorized.execution.reduce.enabled=false;
set mapreduce.map.memory.mb=1536;
set mapreduce.map.java.opts=-Xmx1126m;
INSERT OVERWRITE DIRECTORY '/cpw/export/exp_vehicle_7d' ROW FORMAT DELIMITED FIELDS TERMINATED BY '\t' STORED AS TEXTFILE
SELECT dt, grid_id, slot, num_vehicle, num_vehicle_c FROM cpw_dwd.dwd_vehicle_15min;
