-- 10: export materialized Hive table counts (runs after 09_counts; used by validation/run_meta)
set hive.execution.engine=mr;
set hive.fetch.task.conversion=more;
set hive.compute.query.using.stats=false;
set mapreduce.map.memory.mb=1024;
set mapreduce.reduce.memory.mb=1024;
INSERT OVERWRITE DIRECTORY '/cpw/export/exp_table_counts' ROW FORMAT DELIMITED FIELDS TERMINATED BY '\t' STORED AS TEXTFILE
SELECT tbl, n FROM cpw_dws.dws_table_counts;
