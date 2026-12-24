-- 05c: pile-type structure + supply structure (all from dim_pile_info / dim_pile_type)
set hive.execution.engine=mr;
set hive.auto.convert.join=true;
set hive.auto.convert.join.noconditionaltask=true;
set hive.auto.convert.join.noconditionaltask.size=268435456;
set hive.mapjoin.smalltable.filesize=268435456;
set hive.exec.parallel=false;
set hive.exec.reducers.bytes.per.reducer=134217728;
set hive.exec.reducers.max=8;
set hive.compute.query.using.stats=false;
set hive.stats.autogather=false;
set hive.strict.checks.cartesian.product=false;
-- REPRODUCIBILITY FIX (2026-12-24): Hive 3.1.3 vectorized mapjoin + COALESCE(BIGINT COUNT(*),0) wrote 0 for
-- pile_count while capacity/share were correct. Disable vectorization for this file and CAST counts to INT.
set hive.vectorized.execution.enabled=false;
set hive.vectorized.execution.reduce.enabled=false;

CREATE TABLE IF NOT EXISTS cpw_dws.dws_pile_type_stats (
  pile_type STRING, label STRING, group_key STRING, rated_power_kw INT, sort_order INT,
  pile_count INT, pile_share DOUBLE, capacity_kw DOUBLE, capacity_share DOUBLE
) STORED AS ORC;

INSERT OVERWRITE TABLE cpw_dws.dws_pile_type_stats
SELECT t.pile_type, t.label, t.group_key, t.rated_power_kw, t.sort_order,
       COALESCE(p.pile_count, 0) AS pile_count,
       COALESCE(p.pile_count, 0) / tot.total_cnt AS pile_share,
       COALESCE(p.cap, 0.0) AS capacity_kw,
       COALESCE(p.cap, 0.0) / tot.total_cap AS capacity_share
FROM cpw_dim.dim_pile_type t
LEFT JOIN (
  SELECT pile_type, CAST(COUNT(*) AS INT) AS pile_count, SUM(rated_power_kw) AS cap
  FROM cpw_dim.dim_pile_info GROUP BY pile_type
) p ON t.pile_type = p.pile_type
CROSS JOIN (
  SELECT COUNT(*) AS total_cnt, SUM(rated_power_kw) AS total_cap FROM cpw_dim.dim_pile_info
) tot;

CREATE TABLE IF NOT EXISTS cpw_dws.dws_supply_structure (
  dimension STRING, item_key STRING, label STRING, pile_count INT, share DOUBLE, sort_order INT
) STORED AS ORC;

-- operator: 6 rows, share desc, sort_order 1..6
INSERT OVERWRITE TABLE cpw_dws.dws_supply_structure
  SELECT 'operator' AS dimension, o.`operator` AS item_key, o.`operator` AS label, CAST(o.c AS INT) AS pile_count,
       o.c / t.total AS share, ROW_NUMBER() OVER (ORDER BY o.c DESC, o.`operator` ASC) AS sort_order
FROM (SELECT `operator`, CAST(COUNT(*) AS INT) AS c FROM cpw_dim.dim_pile_info GROUP BY `operator`) o
CROSS JOIN (SELECT COUNT(*) AS total FROM cpw_dim.dim_pile_info) t;

-- year: 8 rows, year asc
INSERT INTO TABLE cpw_dws.dws_supply_structure
SELECT 'year' AS dimension, CAST(y.build_year AS STRING) AS item_key, CAST(y.build_year AS STRING) AS label,
       CAST(y.c AS INT) AS pile_count, y.c / t.total AS share, ROW_NUMBER() OVER (ORDER BY y.build_year ASC) AS sort_order
FROM (SELECT build_year, CAST(COUNT(*) AS INT) AS c FROM cpw_dim.dim_pile_info GROUP BY build_year) y
CROSS JOIN (SELECT COUNT(*) AS total FROM cpw_dim.dim_pile_info) t;

-- status: 4 rows fixed order 正常/检修/离线/故障
INSERT INTO TABLE cpw_dws.dws_supply_structure
SELECT 'status' AS dimension, s.status AS item_key, s.status AS label, CAST(s.c AS INT) AS pile_count,
       s.c / t.total AS share,
       CASE s.status WHEN '正常' THEN 1 WHEN '检修' THEN 2 WHEN '离线' THEN 3 WHEN '故障' THEN 4 ELSE 5 END AS sort_order
FROM (SELECT status, CAST(COUNT(*) AS INT) AS c FROM cpw_dim.dim_pile_info GROUP BY status) s
CROSS JOIN (SELECT COUNT(*) AS total FROM cpw_dim.dim_pile_info) t;
