#!/usr/bin/env bash
# One-time server-side audit bootstrap: every later command is fed through
# /usr/local/sbin/bd-audit-run and recorded under /var/log/bd-ops.
set -euo pipefail
umask 027
install -d -m 0750 /var/log/bd-ops

cat > /usr/local/sbin/bd-audit-run <<'WRAPPER'
#!/usr/bin/env bash
# Audited non-interactive command runner. Reads a bash script on stdin.
set -uo pipefail
umask 027
logdir=/var/log/bd-ops
id="$(date +%Y%m%d-%H%M%S)-$$-${RANDOM}"
cmdfile="$logdir/${id}.cmd"
logfile="$logdir/${id}.log"
install -d -m 0750 "$logdir"
cat > "$cmdfile"
{
  printf '# bd-audit\n# id: %s\n# host: %s\n# start: %s\n# actor: root via ssh gateway\n' \
    "$id" "$(hostname)" "$(date -Is)"
  printf '## command\n'
  cat "$cmdfile"
  printf '## output\n'
} > "$logfile"
bash "$cmdfile" 2>&1 | tee -a "$logfile"
rc=${PIPESTATUS[0]}
{
  printf '## exit_code: %s\n# end: %s\n' "$rc" "$(date -Is)"
} >> "$logfile"
chmod 0640 "$logfile" "$cmdfile"
exit "$rc"
WRAPPER
chmod 0755 /usr/local/sbin/bd-audit-run

cat > /etc/logrotate.d/bd-ops <<'ROTATE'
/var/log/bd-ops/*.log /var/log/bd-ops/*.cmd {
    daily
    rotate 60
    compress
    delaycompress
    missingok
    notifempty
    copytruncate
}
ROTATE
chmod 0644 /etc/logrotate.d/bd-ops

echo "== audit bootstrap =="
date -Is
hostname
ls -l /usr/local/sbin/bd-audit-run /etc/logrotate.d/bd-ops
echo "== host survey =="
uname -a
cat /etc/os-release | sed -n '1,5p'
id
echo "-- cpu/memory --"
nproc
free -h
echo "-- disks --"
df -hT
lsblk -o NAME,SIZE,FSTYPE,MOUNTPOINTS
echo "-- network --"
ip -brief addr
ip route
echo "-- tools --"
for c in java javac python3 pip3 mysql mysqld curl wget tar git sshd ufw; do printf '%-12s ' "$c"; command -v "$c" || true; done
python3 --version 2>&1 || true
echo "-- apt candidates --"
apt-cache policy openjdk-8-jdk-headless openjdk-11-jdk-headless mysql-server nginx 2>/dev/null | grep -E '^[a-z0-9-]+:|Candidate:' || true
echo "-- listening ports --"
ss -lntp || true
echo "-- apt sources --"
grep -Rhv '^#' /etc/apt/sources.list /etc/apt/sources.list.d/*.list 2>/dev/null | sed '/^$/d' | head -20 || true
