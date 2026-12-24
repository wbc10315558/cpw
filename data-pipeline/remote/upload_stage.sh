#!/usr/bin/env bash
# Upload HBase ImportTsv inputs and ADS stage TSVs (Hive external tables) to HDFS.
set +e
source /etc/profile.d/bd-env.sh 2>/dev/null
echo "== hbase input =="
hdfs dfs -mkdir -p /cpw/hbase
for f in street_15min street_daily grid_latest; do
  hdfs dfs -put -f "/data/cpw/stage/hbase/$f.tsv" "/cpw/hbase/$f.tsv" || echo "put failed hbase $f"
done
hdfs dfs -ls /cpw/hbase
echo "== ads stage (with header for Hive external tables) =="
for t in ads_grid_snapshot ads_forecast ads_data_quality; do
  hdfs dfs -mkdir -p "/cpw/ads/$t"
  hdfs dfs -put -f "/data/cpw/stage/$t.tsv" "/cpw/ads/$t/$t.tsv" || echo "put failed $t"
done
# street external tables: header + Hive export
mkdir -p /data/cpw/stage
printf 'dt\tslot\tstreet_code\tstreet\txzq_name\tvehicle_count\tcharging_vehicle_count\tcharge_load_kw\tstation_load_kw\tpv_gen_kw\tpile_cnt\tpile_occupied\tis_fault_window\n' > /data/cpw/stage/ads_street_15min.tsv
cat /data/cpw/export/street_15min.tsv >> /data/cpw/stage/ads_street_15min.tsv
printf 'dt\tstreet_code\tstreet\txzq_name\tgrid_cnt\tpile_cnt\tcapacity_kw\tenergy_kwh\tload_peak_kw\tload_avg_kw\tload_rate\tvehicle_count\tcharging_vehicle_count\tavg_daily_traffic\tvehicle_pile_ratio\n' > /data/cpw/stage/ads_street_daily.tsv
cat /data/cpw/export/street_daily.tsv >> /data/cpw/stage/ads_street_daily.tsv
for t in ads_street_15min ads_street_daily; do
  hdfs dfs -mkdir -p "/cpw/ads/$t"
  hdfs dfs -put -f "/data/cpw/stage/$t.tsv" "/cpw/ads/$t/$t.tsv" || echo "put failed $t"
done
echo "== /cpw/ads listing =="
hdfs dfs -ls -R /cpw/ads | grep -E 'tsv|/cpw/ads/' | head -20
echo "== du =="
hdfs dfs -du -h /cpw/hbase /cpw/ads
