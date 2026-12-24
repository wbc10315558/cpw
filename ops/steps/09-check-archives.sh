#!/usr/bin/env bash
for f in /data/src/downloads/apache-hive-3.1.3-bin.tar.gz /data/src/downloads/apache-tez-0.10.2-bin.tar.gz /data/src/downloads/hbase-2.4.18-bin.tar.gz; do
  echo "== $f"
  tar -tzf "$f" | head -1
done
echo "== /data/opt =="
ls -ld /data/opt/*
