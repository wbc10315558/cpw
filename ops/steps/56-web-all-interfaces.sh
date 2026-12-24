#!/usr/bin/env bash
# Bind CPW web/API to all interfaces: 0.0.0.0:8000.
# Socket-level exposure is all interfaces; host firewall (UFW) is intentionally left unchanged
# (default deny; only 22/tcp and 192.168.0.0/24 allowed) unless the operator explicitly opens 8000.
set -u
echo "== before =="
grep -E '^CPW_(HOST|PORT)=' /etc/cpw/cpw.env
ss -lntp | grep ':8000\b' || true

echo "== update env + unit =="
sed -i -E 's/^CPW_HOST=.*/CPW_HOST=0.0.0.0/' /etc/cpw/cpw.env
chmod 0600 /etc/cpw/cpw.env
if [ -f /data/src/cpw-web.service ]; then
  install -m 0644 /data/src/cpw-web.service /etc/systemd/system/cpw-web.service
fi
systemctl daemon-reload
systemctl restart cpw-web
for i in $(seq 1 30); do
  if ss -lnt | grep -qE '(0\.0\.0\.0|\*):8000'; then break; fi
  sleep 1
done
sleep 2

echo "== after env =="
grep -E '^CPW_(HOST|PORT)=' /etc/cpw/cpw.env
echo "== after listen =="
ss -lntp | grep ':8000\b' || true
echo "== unit =="
grep -E 'Description|After=|Wants=|EnvironmentFile|ExecStart' /etc/systemd/system/cpw-web.service
systemctl is-active cpw-web
systemctl is-enabled cpw-web
echo "== root via loopback =="
curl -sS -m 8 -o /tmp/web-root-all.out -w 'HTTP %{http_code} bytes=%{size_download}\n' http://127.0.0.1:8000/ || true
grep -o 'assets/index-[^" ]*' /tmp/web-root-all.out || true
echo "== root via Tailscale IP =="
curl -sS -m 8 -o /dev/null -w 'HTTP %{http_code} bytes=%{size_download}\n' http://100.64.0.1:8000/ || true
echo "== root via LAN IP =="
curl -sS -m 8 -o /dev/null -w 'HTTP %{http_code} bytes=%{size_download}\n' http://192.168.0.168:8000/ || true
echo "== health via loopback =="
curl -sS -m 8 http://127.0.0.1:8000/api/v1/health || true
echo
echo "== public IP 116.63.111.56:8000 (from server; UFW still deny -> expect 000) =="
curl -sS -m 4 -o /dev/null -w 'HTTP %{http_code}\n' http://116.63.111.56:8000/ || echo "public curl failed as expected (UFW)"
echo "== UFW (unchanged) =="
ufw status numbered | head -10
echo "== recent log =="
tail -8 /data/cpw/web/logs/web.out.log 2>/dev/null || true
