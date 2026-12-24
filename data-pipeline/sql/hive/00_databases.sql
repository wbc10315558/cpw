-- CPW pipeline: five-layer databases (warehouse root /cpw/warehouse from hive-site.xml)
CREATE DATABASE IF NOT EXISTS cpw_ods   COMMENT 'ODS external tables over HDFS raw CSV (dt=YYYYMMDD)';
CREATE DATABASE IF NOT EXISTS cpw_dim   COMMENT 'DIM external tables over /cpw/dim dim CSVs';
CREATE DATABASE IF NOT EXISTS cpw_dwd   COMMENT 'DWD cleaned/deduped ORC tables';
CREATE DATABASE IF NOT EXISTS cpw_dws   COMMENT 'DWS core aggregations (Hive SQL, MR engine)';
CREATE DATABASE IF NOT EXISTS cpw_ads   COMMENT 'ADS service mirrors (views + external scored tables)';
SHOW DATABASES;
