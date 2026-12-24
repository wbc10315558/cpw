#!/usr/bin/env bash
# Backup the latest-only grid tables and TSV inputs before the 7-day reload.
set -euo pipefail
B=/data/cpw/backup/20261225-grid7d
mkdir -p "$B"
source /etc/cpw/secrets.env
export MYSQL_PWD="$MYSQL_PIPE_PASSWORD"
mysqldump -h192.168.0.168 -ucpw_pipe --no-create-info --skip-extended-insert cpw_app ads_grid_snapshot ads_grid_15min > "$B/mysql_grid_tables.sql"
for f in /data/cpw/export/grid_15min.tsv /data/cpw/export/grid_snapshot_base.tsv /data/cpw/tsv/ads_grid_snapshot.tsv /data/cpw/state/map_scales.json /data/cpw/state/score_meta.json; do
  [ -f "$f" ] && cp -a "$f" "$B/$(basename "$f").latest"
done
ls -lh "$B"
