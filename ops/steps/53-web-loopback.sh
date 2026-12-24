#!/usr/bin/env bash
# HISTORICAL step (18:10-18:53): move the listener from 192.168.0.168:8000 to loopback 127.0.0.1:8000.
# SUPERSEDED by 55-web-tailscale.sh (current: 100.64.0.1:8000). Do NOT rerun this file on the current deployment.
# Only CPW_HOST changes; DB/HBase/Hive endpoints remain on 192.168.0.168.
set -u
echo "== before =="
grep -E '^CPW_(HOST|PORT)=' /etc/cpw/cpw.env
ss -lntp | grep ':8000\b' || true

sed -i -E 's/^CPW_HOST=.*/CPW_HOST=127.0.0.1/' /etc/cpw/cpw.env
chmod 0600 /etc/cpw/cpw.env
sed -i 's/private 192\.168\.0\.168:8000/loopback 127.0.0.1:8000/' /etc/systemd/system/cpw-web.service
systemctl daemon-reload
systemctl restart cpw-web
for i in $(seq 1 30); do
  if ss -lnt | grep -q '127\.0\.0\.1:8000'; then break; fi
  sleep 1
done
sleep 2

echo "== after env =="
grep -E '^CPW_(HOST|PORT)=' /etc/cpw/cpw.env
echo "== after listen =="
ss -lntp | grep ':8000\b' || true
echo "== unit =="
grep -E 'Description|EnvironmentFile|ExecStart' /etc/systemd/system/cpw-web.service
systemctl is-active cpw-web
echo "== loopback root =="
curl -sS -m 8 -o /tmp/web-root-loopback.out -w 'HTTP %{http_code} bytes=%{size_download}\n' http://127.0.0.1:8000/ || true
grep -o 'assets/index-[^" ]*' /tmp/web-root-loopback.out || true
echo "== loopback health =="
curl -sS -m 8 http://127.0.0.1:8000/api/v1/health || true
echo
echo "== LAN IP 192.168.0.168:8000 (expect failure) =="
curl -sS -m 4 -o /dev/null -w 'HTTP %{http_code}\n' http://192.168.0.168:8000/ || echo "LAN curl failed as expected"
echo "== public IP 116.63.111.56:8000 (expect failure) =="
curl -sS -m 4 -o /dev/null -w 'HTTP %{http_code}\n' http://116.63.111.56:8000/ || echo "public curl failed as expected"
echo "== recent log =="
tail -6 /data/cpw/web/logs/web.out.log 2>/dev/null || true
