#!/usr/bin/env bash
for v in 2.5.10 2.5.9 2.5.8 2.6.0 2.6.1; do
  for u in "https://repo.huaweicloud.com/apache/hbase/$v/hbase-$v-hadoop3-bin.tar.gz" "https://archive.apache.org/dist/hbase/$v/hbase-$v-hadoop3-bin.tar.gz"; do
    printf '%s -> ' "$u"
    curl -sSIL -m 12 "$u" | grep -E '^HTTP/|^content-length' | tail -1
  done
done
