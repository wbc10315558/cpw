#!/usr/bin/env bash
# Move the CPW web/API listener from loopback 127.0.0.1:8000 to the server's Tailscale address 100.64.0.1:8000.
# UFW is unchanged: Tailscale's ts-input chain already accepts traffic arriving on tailscale0.
set -u
echo "== tailscale address =="
ip -4 -o addr show tailscale0 2>/dev/null || true
if ! ip -4 -o addr show tailscale0 2>/dev/null | grep -q '100\.64\.0\.1/'; then
  echo "ERROR: 100.64.0.1 not present on tailscale0; aborting before changing the service."
  exit 1
fi

echo "== before =="
grep -E '^CPW_(HOST|PORT)=' /etc/cpw/cpw.env
systemctl is-active cpw-web || true
ss -lntp | grep ':8000\b' || true

echo "== update env + unit =="
sed -i -E 's/^CPW_HOST=.*/CPW_HOST=100.64.0.1/' /etc/cpw/cpw.env
chmod 0600 /etc/cpw/cpw.env
if [ -f /data/src/cpw-web.service ]; then
  install -m 0644 /data/src/cpw-web.service /etc/systemd/system/cpw-web.service
fi
systemctl daemon-reload
systemctl restart cpw-web
for i in $(seq 1 30); do
  if ss -lnt | grep -q '100\.64\.0\.1:8000'; then break; fi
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
echo "== root via Tailscale IP =="
curl -sS -m 8 -o /tmp/web-root-tailscale.out -w 'HTTP %{http_code} bytes=%{size_download}\n' http://100.64.0.1:8000/ || true
grep -o 'assets/index-[^" ]*' /tmp/web-root-tailscale.out || true
echo "== health via Tailscale IP =="
curl -sS -m 8 http://100.64.0.1:8000/api/v1/health || true
echo
echo "== LAN 192.168.0.168:8000 (expect refused) =="
curl -sS -m 4 -o /dev/null -w 'HTTP %{http_code}\n' http://192.168.0.168:8000/ || echo "LAN curl failed as expected"
echo "== loopback 127.0.0.1:8000 (expect refused) =="
curl -sS -m 4 -o /dev/null -w 'HTTP %{http_code}\n' http://127.0.0.1:8000/ || echo "loopback curl failed as expected"
echo "== public IP 116.63.111.56:8000 (expect refused/timeout) =="
curl -sS -m 4 -o /dev/null -w 'HTTP %{http_code}\n' http://116.63.111.56:8000/ || echo "public curl failed as expected"
echo "== ts-input (tailnet accept) =="
iptables -S ts-input 2>/dev/null | grep 'tailscale0' | head -4 || true
echo "== recent log =="
tail -8 /data/cpw/web/logs/web.out.log 2>/dev/null || true
