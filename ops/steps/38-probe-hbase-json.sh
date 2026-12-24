#!/usr/bin/env bash
echo "== grid row (Accept json) =="
curl -sS -m 8 -H 'Accept: application/json' 'http://192.168.0.168:8085/cpw:grid_latest/118_139' | head -c 1600; echo
echo "== street row =="
curl -sS -m 8 -H 'Accept: application/json' 'http://192.168.0.168:8085/cpw:street_15min/S001%7C20260907%7C072' | head -c 1600; echo
echo "== prefix glob =="
curl -sS -m 8 -H 'Accept: application/json' 'http://192.168.0.168:8085/cpw:street_15min/S001%7C20260907%7C*' -o /tmp/hb-prefix.json -w 'HTTP %{http_code} bytes=%{size_download}\n'; head -c 300 /tmp/hb-prefix.json; echo
echo "== scanner PUT test =="
curl -sS -m 8 -X PUT -H 'Accept: application/json' -H 'Content-Type: application/json' \
  -d '{"startRow":"UzAwMXwyMDI2MDkwN3w=","endRow":"UzAwMXwyMDI2MDkwN3x9","batch":200}' \
  -D /tmp/hb-scan.h 'http://192.168.0.168:8085/cpw:street_15min/scanner' -o /tmp/hb-scan.json -w 'HTTP %{http_code} bytes=%{size_download}\n'; head -6 /tmp/hb-scan.h; head -c 300 /tmp/hb-scan.json; echo
