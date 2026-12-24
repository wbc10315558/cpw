#!/usr/bin/env bash
for p in / /version /version/cluster /status/cluster /namespaces /tables; do
  echo "== $p"
  curl -sS -m 5 -w '\nHTTP %{http_code}\n' "http://192.168.0.168:8085$p" | head -8
done
