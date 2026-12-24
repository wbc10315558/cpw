#!/usr/bin/env bash
# Remove the empty UFW iptables/ip6tables chains and jump rules left behind after purging ufw.
# Preserves all non-UFW rules (notably Tailscale's ts-input chain).
set -u
echo "== before =="
iptables -S 2>/dev/null | grep -c ufw || true
ip6tables -S 2>/dev/null | grep -c ufw || true
iptables-save > /root/iptables-before-ufw-cleanup.rules 2>/dev/null || true
ip6tables-save > /root/ip6tables-before-ufw-cleanup.rules 2>/dev/null || true

echo "== remove ufw chains/jumps (filter out lines containing ufw) =="
set -o pipefail
iptables-save 2>/dev/null | grep -v 'ufw' | iptables-restore
rc4=$?
ip6tables-save 2>/dev/null | grep -v 'ufw' | ip6tables-restore
rc6=$?
echo "iptables_restore_rc=$rc4 ip6tables_restore_rc=$rc6"

echo "== after =="
echo "-- ufw refs (expect 0) --"
iptables -S 2>/dev/null | grep -c ufw || true
ip6tables -S 2>/dev/null | grep -c ufw || true
echo "-- INPUT policy + ts-input --"
iptables -S INPUT 2>/dev/null
iptables -S ts-input 2>/dev/null | head -8
echo "-- ufw files (expect none) --"
ls -ld /etc/ufw /usr/sbin/ufw 2>&1 || true
echo "-- listeners unchanged --"
ss -lntp | grep -E ':(22|8000|8085|8088|9870|16010|3306)\b' || true
echo "-- local health --"
curl -sS -m 8 http://127.0.0.1:8000/api/v1/health | head -c 140; echo
