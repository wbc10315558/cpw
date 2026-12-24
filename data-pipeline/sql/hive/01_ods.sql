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
-- ODS: external tables over HDFS raw CSV; dt partition value = YYYYMMDD (matches path dt=YYYYMMDD).
CREATE EXTERNAL TABLE IF NOT EXISTS cpw_ods.vehicle_15min (
  start_time_15min STRING, grid_id STRING, vehicle_type STRING,
  num_vehicle DOUBLE, num_vehicle_d DOUBLE, num_vehicle_p DOUBLE, num_vehicle_c DOUBLE, avg_soc DOUBLE
) PARTITIONED BY (dt STRING) ROW FORMAT DELIMITED FIELDS TERMINATED BY ',' STORED AS TEXTFILE
LOCATION '/cpw/ods/vehicle' TBLPROPERTIES ('skip.header.line.count'='1');
CREATE EXTERNAL TABLE IF NOT EXISTS cpw_ods.pile_15min (
  grid_id STRING, d STRING, p96 STRING, slot INT, time_idx INT, horizon INT,
  v2g_30_t DOUBLE,
  v2g_30_o DOUBLE,
  v2g_30_f DOUBLE,
  v2g_30_p DOUBLE,
  v2g_60_t DOUBLE,
  v2g_60_o DOUBLE,
  v2g_60_f DOUBLE,
  v2g_60_p DOUBLE,
  v2g_120_t DOUBLE,
  v2g_120_o DOUBLE,
  v2g_120_f DOUBLE,
  v2g_120_p DOUBLE,
  v2g_inf_t DOUBLE,
  v2g_inf_o DOUBLE,
  v2g_inf_f DOUBLE,
  v2g_inf_p DOUBLE,
  ac_t DOUBLE,
  ac_o DOUBLE,
  ac_f DOUBLE,
  ac_p DOUBLE,
  dc_30_t DOUBLE,
  dc_30_o DOUBLE,
  dc_30_f DOUBLE,
  dc_30_p DOUBLE,
  dc_60_t DOUBLE,
  dc_60_o DOUBLE,
  dc_60_f DOUBLE,
  dc_60_p DOUBLE,
  dc_120_t DOUBLE,
  dc_120_o DOUBLE,
  dc_120_f DOUBLE,
  dc_120_p DOUBLE,
  dc_250_t DOUBLE,
  dc_250_o DOUBLE,
  dc_250_f DOUBLE,
  dc_250_p DOUBLE,
  dc_480_t DOUBLE,
  dc_480_o DOUBLE,
  dc_480_f DOUBLE,
  dc_480_p DOUBLE,
  dc_1k_t DOUBLE,
  dc_1k_o DOUBLE,
  dc_1k_f DOUBLE,
  dc_1k_p DOUBLE,
  dc_inf_t DOUBLE,
  dc_inf_o DOUBLE,
  dc_inf_f DOUBLE,
  dc_inf_p DOUBLE,
  swap_orders INT
) PARTITIONED BY (dt STRING) ROW FORMAT DELIMITED FIELDS TERMINATED BY ',' STORED AS TEXTFILE
LOCATION '/cpw/ods/pile' TBLPROPERTIES ('skip.header.line.count'='1');
CREATE EXTERNAL TABLE IF NOT EXISTS cpw_ods.power_15min (
  grid_id STRING, data_date STRING, p96 STRING, slot INT, time_idx INT, horizon INT,
  charge_load DOUBLE, pv_gen DOUBLE, station_load DOUBLE
) PARTITIONED BY (dt STRING) ROW FORMAT DELIMITED FIELDS TERMINATED BY ',' STORED AS TEXTFILE
LOCATION '/cpw/ods/power' TBLPROPERTIES ('skip.header.line.count'='1');
ALTER TABLE cpw_ods.vehicle_15min ADD IF NOT EXISTS PARTITION (dt='20260901') LOCATION '/cpw/ods/vehicle/dt=20260901';
ALTER TABLE cpw_ods.vehicle_15min ADD IF NOT EXISTS PARTITION (dt='20260902') LOCATION '/cpw/ods/vehicle/dt=20260902';
ALTER TABLE cpw_ods.vehicle_15min ADD IF NOT EXISTS PARTITION (dt='20260903') LOCATION '/cpw/ods/vehicle/dt=20260903';
ALTER TABLE cpw_ods.vehicle_15min ADD IF NOT EXISTS PARTITION (dt='20260904') LOCATION '/cpw/ods/vehicle/dt=20260904';
ALTER TABLE cpw_ods.vehicle_15min ADD IF NOT EXISTS PARTITION (dt='20260905') LOCATION '/cpw/ods/vehicle/dt=20260905';
ALTER TABLE cpw_ods.vehicle_15min ADD IF NOT EXISTS PARTITION (dt='20260906') LOCATION '/cpw/ods/vehicle/dt=20260906';
ALTER TABLE cpw_ods.vehicle_15min ADD IF NOT EXISTS PARTITION (dt='20260907') LOCATION '/cpw/ods/vehicle/dt=20260907';
ALTER TABLE cpw_ods.pile_15min ADD IF NOT EXISTS PARTITION (dt='20260901') LOCATION '/cpw/ods/pile/dt=20260901';
ALTER TABLE cpw_ods.pile_15min ADD IF NOT EXISTS PARTITION (dt='20260902') LOCATION '/cpw/ods/pile/dt=20260902';
ALTER TABLE cpw_ods.pile_15min ADD IF NOT EXISTS PARTITION (dt='20260903') LOCATION '/cpw/ods/pile/dt=20260903';
ALTER TABLE cpw_ods.pile_15min ADD IF NOT EXISTS PARTITION (dt='20260904') LOCATION '/cpw/ods/pile/dt=20260904';
ALTER TABLE cpw_ods.pile_15min ADD IF NOT EXISTS PARTITION (dt='20260905') LOCATION '/cpw/ods/pile/dt=20260905';
ALTER TABLE cpw_ods.pile_15min ADD IF NOT EXISTS PARTITION (dt='20260906') LOCATION '/cpw/ods/pile/dt=20260906';
ALTER TABLE cpw_ods.pile_15min ADD IF NOT EXISTS PARTITION (dt='20260907') LOCATION '/cpw/ods/pile/dt=20260907';
ALTER TABLE cpw_ods.power_15min ADD IF NOT EXISTS PARTITION (dt='20260901') LOCATION '/cpw/ods/power/dt=20260901';
ALTER TABLE cpw_ods.power_15min ADD IF NOT EXISTS PARTITION (dt='20260902') LOCATION '/cpw/ods/power/dt=20260902';
ALTER TABLE cpw_ods.power_15min ADD IF NOT EXISTS PARTITION (dt='20260903') LOCATION '/cpw/ods/power/dt=20260903';
ALTER TABLE cpw_ods.power_15min ADD IF NOT EXISTS PARTITION (dt='20260904') LOCATION '/cpw/ods/power/dt=20260904';
ALTER TABLE cpw_ods.power_15min ADD IF NOT EXISTS PARTITION (dt='20260905') LOCATION '/cpw/ods/power/dt=20260905';
ALTER TABLE cpw_ods.power_15min ADD IF NOT EXISTS PARTITION (dt='20260906') LOCATION '/cpw/ods/power/dt=20260906';
ALTER TABLE cpw_ods.power_15min ADD IF NOT EXISTS PARTITION (dt='20260907') LOCATION '/cpw/ods/power/dt=20260907';
