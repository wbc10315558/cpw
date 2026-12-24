#!/usr/bin/env bash
# Start independent small batch: fixed city_daily + KPI (date join via dim_date.ymd).
exec bash /data/cpw/scripts/start_batch.sh 05b2_fix
