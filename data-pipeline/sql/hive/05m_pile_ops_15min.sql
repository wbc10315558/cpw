-- 05m: real time-varying pile operating observation per date x 15-min slot.
-- Source: cpw_dwd.dwd_pile_15min rolled-up pile_t_sum / pile_o_sum / pile_f_sum / pile_p_sum.
-- t=总桩数, o=占用, f=空闲, p=充电功率(kW); _f is FREE, NOT fault. No fault/offline status exists per slot.
set hive.execution.engine=mr;
set hive.compute.query.using.stats=false;
set hive.stats.autogather=false;
set hive.vectorized.execution.enabled=false;
set hive.vectorized.execution.reduce.enabled=false;
set mapreduce.map.memory.mb=1536;
set mapreduce.reduce.memory.mb=3072;
set mapreduce.map.java.opts=-Xmx1126m;
set mapreduce.reduce.java.opts=-Xmx2457m;
set hive.exec.reducers.bytes.per.reducer=134217728;
set hive.exec.reducers.max=8;
INSERT OVERWRITE DIRECTORY '/cpw/export/exp_pile_ops_15min' ROW FORMAT DELIMITED FIELDS TERMINATED BY '\t' STORED AS TEXTFILE
SELECT dt, slot,
       SUM(pile_t_sum) AS total_piles,
       SUM(pile_o_sum) AS occupied_piles,
       SUM(pile_f_sum) AS free_piles,
       SUM(pile_p_sum) AS charging_power_kw,
       COUNT(*) AS observed_rows
FROM cpw_dwd.dwd_pile_15min
GROUP BY dt, slot;
