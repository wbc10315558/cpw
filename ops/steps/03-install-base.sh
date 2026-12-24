#!/usr/bin/env bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
echo "== pre-install disk =="
df -h / /data
apt-get update -qq
apt-get install -y -qq --no-install-recommends openjdk-8-jdk-headless mysql-server python3.10-venv python3-pip ca-certificates jq >/tmp/apt-base.log 2>&1 || { tail -80 /tmp/apt-base.log; exit 1; }
echo "== installed =="
java -version 2>&1 | head -3
javac -version 2>&1
mysqld --version
python3 --version
echo "== disk after =="
df -h / /data
