#!/usr/bin/env bash
echo '== deploy tail =='
tail -30 /data/cpw/logs/deploy-web-loopback.out
echo '== env =='
grep -E '^CPW_(HOST|PORT)=' /etc/cpw/cpw.env
echo '== listen =='
ss -lntp | grep ':8000\b' || true
echo '== unit =='
grep -E 'Description|EnvironmentFile|ExecStart' /etc/systemd/system/cpw-web.service
systemctl is-active cpw-web
echo '== loopback / LAN / Tailscale / public (current: 0.0.0.0 all interfaces; expect 200) =='
curl -sS -m 8 -o /dev/null -w 'root loopback HTTP %{http_code} bytes=%{size_download}\n' http://127.0.0.1:8000/ || true
curl -sS -m 8 http://127.0.0.1:8000/api/v1/health | head -c 220; echo
curl -sS -m 5 -o /dev/null -w 'LAN HTTP %{http_code}\n' http://192.168.0.168:8000/ || true
curl -sS -m 5 -o /dev/null -w 'TAILSCALE HTTP %{http_code}\n' http://100.64.0.1:8000/ || true
curl -sS -m 5 -o /dev/null -w 'PUBLIC HTTP %{http_code}\n' http://116.63.111.56:8000/ || true
echo '== remote backend run.py default =='
grep -n 'CPW_HOST' /data/cpw/web/backend/run.py | head -3
