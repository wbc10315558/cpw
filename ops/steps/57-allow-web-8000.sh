#!/usr/bin/env bash
# User explicitly asked for "0.0.0.0, all network interfaces exposed" on 2026-12-24 22:25.
# Open TCP 8000 to all sources in UFW so the 0.0.0.0 binding is reachable beyond LAN/tailnet.
# NOTE: this supersedes the earlier "web must not be exposed to public internet" boundary.
set -u
echo "== before =="
ufw status numbered | head -12
echo "== allow 8000/tcp =="
ufw allow 8000/tcp comment 'CPW web 0.0.0.0 all interfaces (user request 2026-12-24)'
echo "== after =="
ufw status numbered | head -16
echo "== listen =="
ss -lntp | grep ':8000\b' || true
echo "== local health =="
curl -sS -m 8 http://127.0.0.1:8000/api/v1/health | head -c 180; echo
echo "== public IP from server (may still be blocked by cloud security group) =="
curl -sS -m 6 -o /dev/null -w 'HTTP %{http_code} time=%{time_total}s\n' http://116.63.111.56:8000/ || true
