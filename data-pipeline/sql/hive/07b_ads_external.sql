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
-- cpw_ads external tables over Python-generated service exports uploaded to HDFS /cpw/ads/.
CREATE EXTERNAL TABLE IF NOT EXISTS cpw_ads.ads_grid_snapshot (
  dt STRING, grid_id STRING, xzq_name STRING, jd_name STRING, lon DOUBLE, lat DOUBLE,
  pile_cnt INT, station_cnt INT, capacity_kw DOUBLE, pile_type_cnt INT,
  energy_kwh DOUBLE, avg_load_kw DOUBLE, load_rate DOUBLE,
  daily_vehicle_count BIGINT, daily_charging_vehicle_count BIGINT,
  avg_daily_traffic DOUBLE, avg_daily_charging_vehicles DOUBLE, vehicle_pile_ratio DOUBLE,
  demand_score DOUBLE, supply_score DOUBLE, gap_score DOUBLE, idle_score DOUBLE,
  gap_rank INT, idle_rank INT,
  traffic_norm DOUBLE, charging_norm DOUBLE, shortage_norm DOUBLE
) ROW FORMAT DELIMITED FIELDS TERMINATED BY '\t' STORED AS TEXTFILE
LOCATION '/cpw/ads/ads_grid_snapshot' TBLPROPERTIES ('skip.header.line.count'='1');

CREATE EXTERNAL TABLE IF NOT EXISTS cpw_ads.ads_forecast (
  dt STRING, slot INT, grid_id STRING, actual_kw DOUBLE, pred_kw DOUBLE, baseline_kw DOUBLE
) ROW FORMAT DELIMITED FIELDS TERMINATED BY '\t' STORED AS TEXTFILE
LOCATION '/cpw/ads/ads_forecast' TBLPROPERTIES ('skip.header.line.count'='1');

CREATE EXTERNAL TABLE IF NOT EXISTS cpw_ads.ads_data_quality (
  metric_key STRING, metric_value DOUBLE, note STRING
) ROW FORMAT DELIMITED FIELDS TERMINATED BY '\t' STORED AS TEXTFILE
LOCATION '/cpw/ads/ads_data_quality' TBLPROPERTIES ('skip.header.line.count'='1');

CREATE EXTERNAL TABLE IF NOT EXISTS cpw_ads.ads_street_15min (
  dt STRING, slot INT, street_code STRING, street STRING, xzq_name STRING,
  vehicle_count BIGINT, charging_vehicle_count BIGINT,
  charge_load_kw DOUBLE, station_load_kw DOUBLE, pv_gen_kw DOUBLE,
  pile_cnt INT, pile_occupied DOUBLE, is_fault_window INT
) ROW FORMAT DELIMITED FIELDS TERMINATED BY '\t' STORED AS TEXTFILE
LOCATION '/cpw/ads/ads_street_15min' TBLPROPERTIES ('skip.header.line.count'='1');

CREATE EXTERNAL TABLE IF NOT EXISTS cpw_ads.ads_street_daily (
  dt STRING, street_code STRING, street STRING, xzq_name STRING, grid_cnt INT, pile_cnt INT,
  capacity_kw DOUBLE, energy_kwh DOUBLE, load_peak_kw DOUBLE, load_avg_kw DOUBLE, load_rate DOUBLE,
  vehicle_count BIGINT, charging_vehicle_count BIGINT, avg_daily_traffic DOUBLE, vehicle_pile_ratio DOUBLE
) ROW FORMAT DELIMITED FIELDS TERMINATED BY '\t' STORED AS TEXTFILE
LOCATION '/cpw/ads/ads_street_daily' TBLPROPERTIES ('skip.header.line.count'='1');
