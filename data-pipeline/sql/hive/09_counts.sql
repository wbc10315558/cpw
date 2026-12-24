-- 09: materialized row counts for every Hive table (evidence for validation / run_meta.checks.hive)
set hive.execution.engine=mr;
set hive.auto.convert.join=true;
set hive.exec.parallel=false;
set hive.exec.reducers.max=4;
set hive.compute.query.using.stats=false;
set hive.stats.autogather=false;
set mapreduce.map.memory.mb=1536;
set mapreduce.reduce.memory.mb=2048;
set mapreduce.map.java.opts=-Xmx1126m;
set mapreduce.reduce.java.opts=-Xmx1638m;

CREATE TABLE IF NOT EXISTS cpw_dws.dws_table_counts (tbl STRING, n BIGINT) STORED AS ORC;
INSERT OVERWRITE TABLE cpw_dws.dws_table_counts
SELECT 'ods.vehicle_15min', COUNT(*) FROM cpw_ods.vehicle_15min
UNION ALL SELECT 'ods.pile_15min', COUNT(*) FROM cpw_ods.pile_15min
UNION ALL SELECT 'ods.power_15min', COUNT(*) FROM cpw_ods.power_15min
UNION ALL SELECT 'dim.dim_grid', COUNT(*) FROM cpw_dim.dim_grid
UNION ALL SELECT 'dim.dim_district', COUNT(*) FROM cpw_dim.dim_district
UNION ALL SELECT 'dim.dim_street', COUNT(*) FROM cpw_dim.dim_street
UNION ALL SELECT 'dim.dim_pile_info', COUNT(*) FROM cpw_dim.dim_pile_info
UNION ALL SELECT 'dim.dim_station_info', COUNT(*) FROM cpw_dim.dim_station_info
UNION ALL SELECT 'dim.dim_pile_type', COUNT(*) FROM cpw_dim.dim_pile_type
UNION ALL SELECT 'dim.dim_operator', COUNT(*) FROM cpw_dim.dim_operator
UNION ALL SELECT 'dim.dim_pile_profile', COUNT(*) FROM cpw_dim.dim_pile_profile
UNION ALL SELECT 'dim.dim_date', COUNT(*) FROM cpw_dim.dim_date
UNION ALL SELECT 'dim.dim_slot', COUNT(*) FROM cpw_dim.dim_slot
UNION ALL SELECT 'dwd.dwd_vehicle_15min', COUNT(*) FROM cpw_dwd.dwd_vehicle_15min
UNION ALL SELECT 'dwd.dwd_pile_15min', COUNT(*) FROM cpw_dwd.dwd_pile_15min
UNION ALL SELECT 'dwd.dwd_power_15min', COUNT(*) FROM cpw_dwd.dwd_power_15min
UNION ALL SELECT 'dws.dws_source_quality', COUNT(*) FROM cpw_dws.dws_source_quality
UNION ALL SELECT 'dws.dws_city_15min', COUNT(*) FROM cpw_dws.dws_city_15min
UNION ALL SELECT 'dws.dws_city_daily', COUNT(*) FROM cpw_dws.dws_city_daily
UNION ALL SELECT 'dws.dws_kpi', COUNT(*) FROM cpw_dws.dws_kpi
UNION ALL SELECT 'dws.dws_pile_type_stats', COUNT(*) FROM cpw_dws.dws_pile_type_stats
UNION ALL SELECT 'dws.dws_supply_structure', COUNT(*) FROM cpw_dws.dws_supply_structure
UNION ALL SELECT 'dws.dws_grid_snapshot', COUNT(*) FROM cpw_dws.dws_grid_snapshot
UNION ALL SELECT 'dws.dws_grid_15min', COUNT(*) FROM cpw_dws.dws_grid_15min
UNION ALL SELECT 'dws.dws_street_15min', COUNT(*) FROM cpw_dws.dws_street_15min
UNION ALL SELECT 'dws.dws_street_daily', COUNT(*) FROM cpw_dws.dws_street_daily
UNION ALL SELECT 'dws.dws_district_15min', COUNT(*) FROM cpw_dws.dws_district_15min
UNION ALL SELECT 'dws.dws_district_daily', COUNT(*) FROM cpw_dws.dws_district_daily
UNION ALL SELECT 'dws.dws_forecast_input', COUNT(*) FROM cpw_dws.dws_forecast_input
UNION ALL SELECT 'dws.dws_recon_hist', COUNT(*) FROM cpw_dws.dws_recon_hist
UNION ALL SELECT 'dws.dws_power_checks', COUNT(*) FROM cpw_dws.dws_power_checks
UNION ALL SELECT 'dws.dws_pile_checks', COUNT(*) FROM cpw_dws.dws_pile_checks
UNION ALL SELECT 'dws.dws_outage_slots', COUNT(*) FROM cpw_dws.dws_outage_slots;
