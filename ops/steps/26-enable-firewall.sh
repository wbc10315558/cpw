#!/usr/bin/env bash
# Host firewall: SSH remains reachable; all data/web ports are limited to the private subnet.
set -euo pipefail
echo "== before =="
ufw status verbose || true
ufw --force reset >/dev/null 2>&1 || true
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp comment 'ssh administration'
ufw allow from 192.168.0.0/24 comment 'private LAN services only'
ufw --force enable
echo "== after =="
ufw status verbose
echo "== listeners =="
ss -lntp | awk 'NR==1 || /LISTEN/' | head -40
