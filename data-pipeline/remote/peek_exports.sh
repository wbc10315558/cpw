#!/usr/bin/env bash
set +e
echo "== grid_snapshot_base head =="
head -3 /data/cpw/export/grid_snapshot_base.tsv | cut -c1-260
echo "== column sums (cols 7..18) =="
awk -F'\t' '{for(i=7;i<=18;i++){if($i!="\\N")s[i]+=$i}} END {for(i=7;i<=18;i++) printf "col%d=%.4f ", i, s[i]; print ""; print "rows=" NR}' /data/cpw/export/grid_snapshot_base.tsv
echo "== source_quality =="
cat /data/cpw/export/source_quality.tsv
echo "== recon_hist =="
cat /data/cpw/export/recon_hist.tsv
echo "== power_checks =="
cat /data/cpw/export/power_checks.tsv
echo "== pile_checks =="
cat /data/cpw/export/pile_checks.tsv
echo "== outage_slots tail =="
tail -4 /data/cpw/export/outage_slots.tsv
echo "== street_daily head =="
head -2 /data/cpw/export/street_daily.tsv | cut -c1-300
echo "== district_daily head =="
head -2 /data/cpw/export/district_daily.tsv | cut -c1-300
echo "== 08/07b status =="
tail -6 /data/cpw/logs/hive/status.tsv
