#!/usr/bin/env bash
# Deploy uploaded /data/cpw/pkg/pipeline.tar.gz into /data/cpw/{scripts,sql,pylib}.
set -euo pipefail
PKG=/data/cpw/pkg
rm -rf "$PKG/unpack"
mkdir -p "$PKG/unpack"
tar -xzf "$PKG/pipeline.tar.gz" -C "$PKG/unpack"
mkdir -p /data/cpw/scripts /data/cpw/sql /data/cpw/pylib
cp -rf "$PKG/unpack/scripts/." /data/cpw/scripts/
cp -rf "$PKG/unpack/remote/." /data/cpw/scripts/
cp -rf "$PKG/unpack/sql/." /data/cpw/sql/
cp -rf "$PKG/unpack/vendor/pymysql_pkg/." /data/cpw/pylib/
chmod +x /data/cpw/scripts/*.sh 2>/dev/null || true
echo "== deployed =="
ls /data/cpw/scripts | tr '\n' ' '; echo
ls /data/cpw/sql/hive | tr '\n' ' '; echo
ls /data/cpw/sql/batches | tr '\n' ' '; echo
ls /data/cpw/pylib | head
