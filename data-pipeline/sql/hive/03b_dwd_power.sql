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
-- DWD power: copy ODS raw rows (no cleaning: raw anomalies are evidence).
INSERT OVERWRITE TABLE cpw_dwd.dwd_power_15min PARTITION (dt='20260901')
SELECT grid_id, data_date, p96, slot, time_idx, horizon, charge_load, pv_gen, station_load
FROM cpw_ods.power_15min WHERE dt='20260901';
INSERT OVERWRITE TABLE cpw_dwd.dwd_power_15min PARTITION (dt='20260902')
SELECT grid_id, data_date, p96, slot, time_idx, horizon, charge_load, pv_gen, station_load
FROM cpw_ods.power_15min WHERE dt='20260902';
INSERT OVERWRITE TABLE cpw_dwd.dwd_power_15min PARTITION (dt='20260903')
SELECT grid_id, data_date, p96, slot, time_idx, horizon, charge_load, pv_gen, station_load
FROM cpw_ods.power_15min WHERE dt='20260903';
INSERT OVERWRITE TABLE cpw_dwd.dwd_power_15min PARTITION (dt='20260904')
SELECT grid_id, data_date, p96, slot, time_idx, horizon, charge_load, pv_gen, station_load
FROM cpw_ods.power_15min WHERE dt='20260904';
INSERT OVERWRITE TABLE cpw_dwd.dwd_power_15min PARTITION (dt='20260905')
SELECT grid_id, data_date, p96, slot, time_idx, horizon, charge_load, pv_gen, station_load
FROM cpw_ods.power_15min WHERE dt='20260905';
INSERT OVERWRITE TABLE cpw_dwd.dwd_power_15min PARTITION (dt='20260906')
SELECT grid_id, data_date, p96, slot, time_idx, horizon, charge_load, pv_gen, station_load
FROM cpw_ods.power_15min WHERE dt='20260906';
INSERT OVERWRITE TABLE cpw_dwd.dwd_power_15min PARTITION (dt='20260907')
SELECT grid_id, data_date, p96, slot, time_idx, horizon, charge_load, pv_gen, station_load
FROM cpw_ods.power_15min WHERE dt='20260907';
