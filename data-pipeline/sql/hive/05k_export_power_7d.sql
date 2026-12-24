-- 05k: map-only export of DWD power for the 7-day grid rebuild (18.5M rows; no joins/shuffle).
set hive.execution.engine=mr;
set hive.compute.query.using.stats=false;
set hive.stats.autogather=false;
set hive.vectorized.execution.enabled=false;
set hive.vectorized.execution.reduce.enabled=false;
set mapreduce.map.memory.mb=1536;
set mapreduce.map.java.opts=-Xmx1126m;
INSERT OVERWRITE DIRECTORY '/cpw/export/exp_power_7d' ROW FORMAT DELIMITED FIELDS TERMINATED BY '\t' STORED AS TEXTFILE
SELECT dt, grid_id, slot, charge_load, station_load, pv_gen FROM cpw_dwd.dwd_power_15min;
