#!/usr/bin/env bash
# Remove the host firewall configured earlier (UFW) at user's request:
# the user's cloud provider provides the firewall/security-group protection.
# This removes UFW rules, disables the service, and purges the ufw package + /etc/ufw config.
# Other host networking components (SSH, Tailscale ts-input, iptables) are left intact.
set -u
echo "== before =="
echo "-- ufw --"
ufw status verbose 2>&1 | head -14 || true
echo "-- listeners --"
ss -lntp | awk 'NR==1 || /LISTEN/' | head -40
echo "-- filter INPUT --"
iptables -S INPUT 2>&1 | head -14

echo "== disable + purge ufw =="
ufw --force disable 2>&1 || true
systemctl disable --now ufw 2>&1 || true
export DEBIAN_FRONTEND=noninteractive
apt-get purge -y ufw 2>&1 | tail -12 || true
rm -rf /etc/ufw 2>/dev/null || true

echo "== after =="
echo "-- ufw presence --"
command -v ufw || echo "ufw command: not found"
dpkg -l ufw 2>&1 | tail -2 || true
systemctl is-active ufw 2>&1 || true
systemctl is-enabled ufw 2>&1 || true
ls -ld /etc/ufw 2>&1 || true
echo "-- filter INPUT after --"
iptables -S INPUT 2>&1 | head -14
echo "-- ts-input (Tailscale) after --"
iptables -S ts-input 2>&1 | head -8
echo "-- listeners after --"
ss -lntp | awk 'NR==1 || /LISTEN/' | head -40
echo "-- local health --"
curl -sS -m 8 http://127.0.0.1:8000/api/v1/health | head -c 180; echo
echo "-- ssh still alive (this session) --"
echo "ssh_ok"
echo "-- public 8000 from server --"
curl -sS -m 6 -o /dev/null -w 'public 8000 HTTP %{http_code}\n' http://116.63.111.56:8000/ || true
echo "-- public 8085 from server --"
curl -sS -m 6 -o /dev/null -w 'public 8085 HTTP %{http_code}\n' http://116.63.111.56:8085/version/cluster || true
echo "-- public 8088/9870/16010/3306 quick probes --"
for p in 8088 9870 16010 3306; do
  timeout 4 bash -c "</dev/tcp/116.63.111.56/$p" >/dev/null 2>&1 && echo "public $p: OPEN" || echo "public $p: closed/filtered"
done
