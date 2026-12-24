-- 05g2: resume 05g after reserved-keyword failure: outage slots only (recon_hist + power/pile checks already materialized)
set hive.execution.engine=mr;
set hive.exec.parallel=false;
set hive.exec.reducers.max=4;
set hive.compute.query.using.stats=false;
set hive.stats.autogather=false;
set mapreduce.map.memory.mb=1536;
set mapreduce.reduce.memory.mb=2048;
set mapreduce.map.java.opts=-Xmx1126m;
set mapreduce.reduce.java.opts=-Xmx1638m;

CREATE TABLE IF NOT EXISTS cpw_dws.dws_outage_slots (
  side STRING, slot INT, row_cnt BIGINT
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.dws_outage_slots
SELECT 'pile' AS side, slot, COUNT(*) AS row_cnt
FROM cpw_ods.pile_15min WHERE dt = '20260907' AND slot BETWEEN 69 AND 80 GROUP BY slot
UNION ALL
SELECT 'power' AS side, slot, COUNT(*) AS row_cnt
FROM cpw_ods.power_15min WHERE dt = '20260907' AND slot BETWEEN 69 AND 80 GROUP BY slot;
