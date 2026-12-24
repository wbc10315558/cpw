-- 05g: reconciliation & invariant checks (Hive SQL, full 7 days)
set hive.execution.engine=mr;
set hive.exec.dynamic.partition=true;
set hive.exec.dynamic.partition.mode=nonstrict;
-- Recon join is 18.5M power x 3.2M pile: must be a reduce join (auto mapjoin tried to broadcast pile
-- into HS2 local hashtable and hit "Map local work exhausted memory"). Disable mapjoin for this file.
set hive.auto.convert.join=false;
set hive.auto.convert.join.noconditionaltask=false;
set hive.mapjoin.smalltable.filesize=1024;
set hive.exec.parallel=false;
set hive.exec.reducers.bytes.per.reducer=134217728;
set hive.exec.reducers.max=8;
set hive.map.aggr=true;
set hive.compute.query.using.stats=false;
set hive.stats.autogather=false;
set hive.vectorized.execution.enabled=true;
set hive.vectorized.execution.reduce.enabled=true;
set mapreduce.map.memory.mb=1536;
set mapreduce.reduce.memory.mb=3072;
set mapreduce.map.java.opts=-Xmx1126m;
set mapreduce.reduce.java.opts=-Xmx2457m;

-- Pair every power row with the pile-wide row on (dt, grid_id, slot); histogram of |charge_load - SUM(_p)|.
-- Histogram (0.001 kW buckets) lets Python compute an exact weighted median/max/mismatch count from counts.
CREATE TABLE IF NOT EXISTS cpw_dws.dws_recon_hist (
  diff_kw DOUBLE, n BIGINT
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.dws_recon_hist
SELECT diff_kw, COUNT(*) AS n
FROM (
  SELECT ROUND(ABS(w.charge_load - p.pile_p_sum), 3) AS diff_kw
  FROM cpw_dwd.dwd_power_15min w
  JOIN cpw_dwd.dwd_pile_15min p
    ON w.dt = p.dt AND w.grid_id = p.grid_id AND w.slot = p.slot
) t
GROUP BY diff_kw;

CREATE TABLE IF NOT EXISTS cpw_dws.dws_power_checks (
  checked_rows BIGINT, station_ge_charge_violations BIGINT, night_pv_violations BIGINT
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.dws_power_checks
SELECT COUNT(*),
       SUM(CASE WHEN station_load < charge_load - 0.01 THEN 1 ELSE 0 END),
       SUM(CASE WHEN pv_gen > 0.01 AND (slot BETWEEN 89 AND 96 OR slot BETWEEN 1 AND 24) THEN 1 ELSE 0 END)
FROM cpw_dwd.dwd_power_15min;

CREATE TABLE IF NOT EXISTS cpw_dws.dws_pile_checks (
  rows_total BIGINT, neg_rows BIGINT, neg_cells BIGINT, inv_violations BIGINT
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.dws_pile_checks
SELECT COUNT(*),
       SUM(CASE WHEN v2g_30_p < 0 OR v2g_60_p < 0 OR v2g_120_p < 0 OR v2g_inf_p < 0 OR ac_p < 0 OR dc_30_p < 0
                  OR dc_60_p < 0 OR dc_120_p < 0 OR dc_250_p < 0 OR dc_480_p < 0 OR dc_1k_p < 0 OR dc_inf_p < 0 THEN 1 ELSE 0 END),
       SUM(CASE WHEN v2g_30_p < 0 THEN 1 ELSE 0 END) + SUM(CASE WHEN v2g_60_p < 0 THEN 1 ELSE 0 END)
       + SUM(CASE WHEN v2g_120_p < 0 THEN 1 ELSE 0 END) + SUM(CASE WHEN v2g_inf_p < 0 THEN 1 ELSE 0 END)
       + SUM(CASE WHEN ac_p < 0 THEN 1 ELSE 0 END) + SUM(CASE WHEN dc_30_p < 0 THEN 1 ELSE 0 END)
       + SUM(CASE WHEN dc_60_p < 0 THEN 1 ELSE 0 END) + SUM(CASE WHEN dc_120_p < 0 THEN 1 ELSE 0 END)
       + SUM(CASE WHEN dc_250_p < 0 THEN 1 ELSE 0 END) + SUM(CASE WHEN dc_480_p < 0 THEN 1 ELSE 0 END)
       + SUM(CASE WHEN dc_1k_p < 0 THEN 1 ELSE 0 END) + SUM(CASE WHEN dc_inf_p < 0 THEN 1 ELSE 0 END),
       SUM(CASE WHEN pile_t_sum <> pile_o_sum + pile_f_sum THEN 1 ELSE 0 END)
FROM cpw_dwd.dwd_pile_15min;

-- Per-slot observed rows in the 09-07 fault window (slots 69..80), used for outage min/max missing rates.
CREATE TABLE IF NOT EXISTS cpw_dws.dws_outage_slots (
  side STRING, slot INT, row_cnt BIGINT
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.dws_outage_slots
SELECT 'pile' AS side, slot, COUNT(*) AS row_cnt
FROM cpw_ods.pile_15min WHERE dt = '20260907' AND slot BETWEEN 69 AND 80 GROUP BY slot
UNION ALL
SELECT 'power' AS side, slot, COUNT(*) AS row_cnt
FROM cpw_ods.power_15min WHERE dt = '20260907' AND slot BETWEEN 69 AND 80 GROUP BY slot;
