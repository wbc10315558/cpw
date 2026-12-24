#!/usr/bin/env bash
# Add the MapReduce ShuffleHandler aux service to NodeManager (missing from first install).
set -euo pipefail
source /etc/profile.d/bd-env.sh
F=/data/opt/hadoop/etc/hadoop/yarn-site.xml
cp -a "$F" "$F.bak.$(date +%Y%m%d%H%M%S)"
python3 - <<'PY'
from pathlib import Path
p = Path('/data/opt/hadoop/etc/hadoop/yarn-site.xml')
t = p.read_text(encoding='utf-8')
if 'yarn.nodemanager.aux-services' not in t:
    add = '''  <property><name>yarn.nodemanager.aux-services</name><value>mapreduce_shuffle</value></property>
  <property><name>yarn.nodemanager.aux-services.mapreduce_shuffle.class</name><value>org.apache.hadoop.mapred.ShuffleHandler</value></property>
'''
    t = t.replace('</configuration>', add + '</configuration>')
    p.write_text(t, encoding='utf-8')
    print('added yarn.nodemanager.aux-services')
else:
    print('already configured')
PY
grep -n 'aux-services' "$F"
systemctl restart cpw-yarn-nodemanager
for i in $(seq 1 30); do
  if systemctl is-active --quiet cpw-yarn-nodemanager && ss -lnt | grep -q ':8042\b'; then break; fi
  sleep 1
done
sleep 2
systemctl status cpw-yarn-nodemanager --no-pager | grep -E 'Active:|Main PID' || true
echo '== listening shuffle and nm =='
ss -lntp | grep -E ':(8042|13562|45454)\b' || true
echo '== yarn nodes =='
yarn node -list 2>/dev/null | tail -5
echo '== nm log tail =='
tail -4 /data/logs/hadoop/hadoop-root-nodemanager-*.log
