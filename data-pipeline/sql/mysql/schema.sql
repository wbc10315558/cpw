-- CPW service layer schema v1.0 : MySQL cpw_app, exactly 20 tables.
-- Authoritative definitions from docs/data-model.md. Applied by scripts/load_mysql.py as cpw_pipe.
-- All tables are dropped and recreated (idempotent full refresh).

-- ============================================================ DIM (7)
DROP TABLE IF EXISTS dim_grid;
CREATE TABLE dim_grid (
  grid_id VARCHAR(16) NOT NULL,
  xzq_name VARCHAR(32) NOT NULL,
  jd_name VARCHAR(64) NOT NULL,
  street_code VARCHAR(8) NOT NULL,
  lon DOUBLE DEFAULT NULL,
  lat DOUBLE DEFAULT NULL,
  x_row INT DEFAULT NULL,
  y_row INT DEFAULT NULL,
  big_grid_id VARCHAR(16) DEFAULT NULL,
  PRIMARY KEY (grid_id),
  KEY idx_xzq (xzq_name),
  KEY idx_street (street_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

DROP TABLE IF EXISTS dim_district;
CREATE TABLE dim_district (
  xzq_name VARCHAR(32) NOT NULL,
  adcode VARCHAR(8) DEFAULT NULL,
  is_suburban TINYINT DEFAULT 0,
  grid_cnt INT DEFAULT NULL,
  street_cnt INT DEFAULT NULL,
  PRIMARY KEY (xzq_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

DROP TABLE IF EXISTS dim_street;
CREATE TABLE dim_street (
  street_code VARCHAR(8) NOT NULL,
  street VARCHAR(64) NOT NULL,
  xzq_name VARCHAR(32) NOT NULL,
  grid_cnt INT DEFAULT NULL,
  pile_cnt INT DEFAULT NULL,
  PRIMARY KEY (street_code),
  UNIQUE KEY uq_xzq_street (xzq_name, street)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

DROP TABLE IF EXISTS dim_pile_info;
CREATE TABLE dim_pile_info (
  pile_id VARCHAR(32) NOT NULL,
  station_id VARCHAR(32) NOT NULL,
  grid_id VARCHAR(16) NOT NULL,
  pile_type VARCHAR(16) NOT NULL,
  rated_power_kw INT NOT NULL,
  operator VARCHAR(32) NOT NULL,
  build_year INT DEFAULT NULL,
  status VARCHAR(16) NOT NULL,
  PRIMARY KEY (pile_id),
  KEY idx_grid (grid_id),
  KEY idx_type (pile_type),
  KEY idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

DROP TABLE IF EXISTS dim_station_info;
CREATE TABLE dim_station_info (
  station_id VARCHAR(32) NOT NULL,
  station_name VARCHAR(128) NOT NULL,
  grid_id VARCHAR(16) NOT NULL,
  xzq_name VARCHAR(32) NOT NULL,
  operator VARCHAR(32) NOT NULL,
  pile_cnt INT DEFAULT NULL,
  total_power_kw DOUBLE DEFAULT NULL,
  build_year INT DEFAULT NULL,
  v2g_capable TINYINT DEFAULT 0,
  PRIMARY KEY (station_id),
  KEY idx_grid (grid_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

DROP TABLE IF EXISTS dim_pile_type;
CREATE TABLE dim_pile_type (
  pile_type VARCHAR(16) NOT NULL,
  label VARCHAR(32) NOT NULL,
  group_key VARCHAR(16) NOT NULL,
  rated_power_kw INT NOT NULL,
  sort_order INT NOT NULL,
  PRIMARY KEY (pile_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

DROP TABLE IF EXISTS dim_operator;
CREATE TABLE dim_operator (
  operator VARCHAR(32) NOT NULL,
  sort_order INT NOT NULL,
  PRIMARY KEY (operator)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ============================================================ ADS (13)
DROP TABLE IF EXISTS ads_kpi;
CREATE TABLE ads_kpi (
  dt DATE NOT NULL,
  land_grids INT NOT NULL,
  pile_grids INT NOT NULL,
  stations INT NOT NULL,
  streets INT NOT NULL,
  districts INT NOT NULL,
  piles_total INT NOT NULL,
  piles_normal INT NOT NULL,
  capacity_total_kw DECIMAL(16,2) NOT NULL,
  capacity_normal_kw DECIMAL(16,2) NOT NULL,
  daily_energy_kwh DECIMAL(16,2) NOT NULL,
  avg_load_rate DOUBLE NOT NULL,
  vehicles_total BIGINT NOT NULL,
  charging_vehicles_total BIGINT NOT NULL,
  vehicle_rows BIGINT NOT NULL,
  pile_rows BIGINT NOT NULL,
  power_rows BIGINT NOT NULL,
  PRIMARY KEY (dt)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

DROP TABLE IF EXISTS ads_daily_trend;
CREATE TABLE ads_daily_trend (
  dt DATE NOT NULL,
  weekday VARCHAR(8) NOT NULL,
  is_weekend TINYINT NOT NULL DEFAULT 0,
  is_fault_day TINYINT NOT NULL DEFAULT 0,
  energy_kwh DOUBLE NOT NULL,
  peak_load_kw DOUBLE NOT NULL,
  peak_slot TINYINT NOT NULL,
  avg_load_kw DOUBLE NOT NULL,
  load_rate DOUBLE NOT NULL,
  vehicle_count BIGINT NOT NULL,
  charging_vehicle_count BIGINT NOT NULL,
  missing_rate DOUBLE NOT NULL,
  PRIMARY KEY (dt)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

DROP TABLE IF EXISTS ads_city_15min;
CREATE TABLE ads_city_15min (
  dt DATE NOT NULL,
  slot TINYINT NOT NULL,
  time_str CHAR(5) NOT NULL,
  charge_load_kw DOUBLE NOT NULL,
  station_load_kw DOUBLE NOT NULL,
  pv_gen_kw DOUBLE NOT NULL,
  vehicle_count BIGINT NOT NULL,
  charging_vehicle_count BIGINT NOT NULL,
  is_fault_window TINYINT NOT NULL DEFAULT 0,
  PRIMARY KEY (dt, slot)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

DROP TABLE IF EXISTS ads_district_daily;
CREATE TABLE ads_district_daily (
  dt DATE NOT NULL,
  xzq_name VARCHAR(32) NOT NULL,
  grid_cnt INT NOT NULL,
  street_cnt INT NOT NULL,
  pile_cnt INT NOT NULL,
  station_cnt INT NOT NULL,
  capacity_kw DOUBLE NOT NULL,
  energy_kwh DOUBLE NOT NULL,
  avg_power_kw DOUBLE NOT NULL,
  load_rate DOUBLE DEFAULT NULL,
  vehicle_count BIGINT NOT NULL,
  charging_vehicle_count BIGINT NOT NULL,
  avg_daily_traffic DOUBLE NOT NULL,
  vehicle_pile_ratio DOUBLE DEFAULT NULL,
  PRIMARY KEY (dt, xzq_name),
  KEY idx_xzq (xzq_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

DROP TABLE IF EXISTS ads_district_15min;
CREATE TABLE ads_district_15min (
  dt DATE NOT NULL,
  slot TINYINT NOT NULL,
  xzq_name VARCHAR(32) NOT NULL,
  charge_load_kw DOUBLE NOT NULL,
  station_load_kw DOUBLE NOT NULL,
  pv_gen_kw DOUBLE NOT NULL,
  vehicle_count BIGINT NOT NULL,
  charging_vehicle_count BIGINT NOT NULL,
  is_fault_window TINYINT NOT NULL DEFAULT 0,
  PRIMARY KEY (dt, slot, xzq_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

DROP TABLE IF EXISTS ads_pile_type_stats;
CREATE TABLE ads_pile_type_stats (
  pile_type VARCHAR(16) NOT NULL,
  label VARCHAR(32) NOT NULL,
  group_key VARCHAR(16) NOT NULL,
  rated_power_kw INT NOT NULL,
  sort_order INT NOT NULL,
  pile_count INT NOT NULL,
  pile_share DOUBLE NOT NULL,
  capacity_kw DOUBLE NOT NULL,
  capacity_share DOUBLE NOT NULL,
  PRIMARY KEY (pile_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

DROP TABLE IF EXISTS ads_supply_structure;
CREATE TABLE ads_supply_structure (
  dimension VARCHAR(16) NOT NULL,
  item_key VARCHAR(32) NOT NULL,
  label VARCHAR(64) NOT NULL,
  pile_count INT NOT NULL,
  share DOUBLE NOT NULL,
  sort_order INT NOT NULL,
  PRIMARY KEY (dimension, item_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

DROP TABLE IF EXISTS ads_grid_snapshot;
CREATE TABLE ads_grid_snapshot (
  dt DATE NOT NULL,
  grid_id VARCHAR(16) NOT NULL,
  xzq_name VARCHAR(32) NOT NULL,
  jd_name VARCHAR(64) NOT NULL,
  lon DOUBLE DEFAULT NULL,
  lat DOUBLE DEFAULT NULL,
  pile_cnt INT NOT NULL,
  station_cnt INT NOT NULL,
  capacity_kw DOUBLE NOT NULL,
  pile_type_cnt INT NOT NULL,
  energy_kwh DOUBLE NOT NULL,
  avg_load_kw DOUBLE NOT NULL,
  load_rate DOUBLE DEFAULT NULL,
  daily_vehicle_count BIGINT NOT NULL,
  daily_charging_vehicle_count BIGINT NOT NULL,
  avg_daily_traffic DOUBLE NOT NULL,
  avg_daily_charging_vehicles DOUBLE NOT NULL,
  vehicle_pile_ratio DOUBLE DEFAULT NULL,
  demand_score DOUBLE NOT NULL,
  supply_score DOUBLE NOT NULL,
  gap_score DOUBLE NOT NULL,
  idle_score DOUBLE DEFAULT NULL,
  gap_rank INT NOT NULL,
  idle_rank INT DEFAULT NULL,
  traffic_norm DOUBLE NOT NULL,
  charging_norm DOUBLE NOT NULL,
  shortage_norm DOUBLE NOT NULL,
  PRIMARY KEY (dt, grid_id),
  KEY idx_gap (dt, gap_score),
  KEY idx_idle (dt, idle_score),
  KEY idx_xzq (dt, xzq_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

DROP TABLE IF EXISTS ads_grid_15min;
CREATE TABLE ads_grid_15min (
  dt DATE NOT NULL,
  slot TINYINT NOT NULL,
  grid_id VARCHAR(16) NOT NULL,
  charge_load_kw DOUBLE DEFAULT NULL,
  station_load_kw DOUBLE DEFAULT NULL,
  pv_gen_kw DOUBLE DEFAULT NULL,
  vehicle_count BIGINT DEFAULT NULL,
  charging_vehicle_count BIGINT DEFAULT NULL,
  load_rate DOUBLE DEFAULT NULL,
  is_fault_window TINYINT NOT NULL DEFAULT 0,
  PRIMARY KEY (dt, slot, grid_id),
  KEY idx_grid (dt, grid_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

DROP TABLE IF EXISTS ads_street_daily;
CREATE TABLE ads_street_daily (
  dt DATE NOT NULL,
  street_code VARCHAR(8) NOT NULL,
  street VARCHAR(64) NOT NULL,
  xzq_name VARCHAR(32) NOT NULL,
  grid_cnt INT NOT NULL,
  pile_cnt INT NOT NULL,
  capacity_kw DOUBLE NOT NULL,
  energy_kwh DOUBLE NOT NULL,
  load_peak_kw DOUBLE NOT NULL,
  load_avg_kw DOUBLE NOT NULL,
  load_rate DOUBLE DEFAULT NULL,
  vehicle_count BIGINT NOT NULL,
  charging_vehicle_count BIGINT NOT NULL,
  avg_daily_traffic DOUBLE NOT NULL,
  vehicle_pile_ratio DOUBLE DEFAULT NULL,
  PRIMARY KEY (dt, street_code),
  KEY idx_street (street_code),
  KEY idx_xzq (dt, xzq_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

DROP TABLE IF EXISTS ads_street_15min;
CREATE TABLE ads_street_15min (
  dt DATE NOT NULL,
  slot TINYINT NOT NULL,
  street_code VARCHAR(8) NOT NULL,
  street VARCHAR(64) NOT NULL,
  xzq_name VARCHAR(32) NOT NULL,
  vehicle_count BIGINT NOT NULL,
  charging_vehicle_count BIGINT NOT NULL,
  charge_load_kw DOUBLE NOT NULL,
  station_load_kw DOUBLE NOT NULL,
  pv_gen_kw DOUBLE NOT NULL,
  pile_cnt INT NOT NULL,
  pile_occupied DOUBLE NOT NULL,
  is_fault_window TINYINT NOT NULL DEFAULT 0,
  PRIMARY KEY (dt, slot, street_code),
  KEY idx_street (street_code, dt)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

DROP TABLE IF EXISTS ads_forecast;
CREATE TABLE ads_forecast (
  dt DATE NOT NULL,
  slot TINYINT NOT NULL,
  grid_id VARCHAR(16) NOT NULL,
  actual_kw DOUBLE DEFAULT NULL,
  pred_kw DOUBLE DEFAULT NULL,
  baseline_kw DOUBLE DEFAULT NULL,
  PRIMARY KEY (dt, slot, grid_id),
  KEY idx_slot (dt, slot)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

DROP TABLE IF EXISTS ads_data_quality;
CREATE TABLE ads_data_quality (
  metric_key VARCHAR(64) NOT NULL,
  metric_value DOUBLE DEFAULT NULL,
  note VARCHAR(512) DEFAULT NULL,
  PRIMARY KEY (metric_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
