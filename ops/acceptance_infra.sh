#!/usr/bin/env bash
# Read-only infrastructure evidence collector. Output is saved under docs/evidence/.
source /etc/profile.d/bd-env.sh 2>/dev/null || true
set +e
echo "===== collected_at ====="; date -Is
echo "===== host ====="; hostname; hostname -I; uname -a; grep -E '^(PRETTY_NAME|VERSION_ID)=' /etc/os-release; nproc; free -h | sed -n '1,2p'; df -hT / /data; lsblk -o NAME,SIZE,FSTYPE,MOUNTPOINTS | sed -n '1,12p'
echo "===== virtualization / container runtime ====="
printf 'docker=%s podman=%s containerd=%s\n' "$(command -v docker || echo absent)" "$(command -v podman || echo absent)" "$(command -v containerd || echo absent)"
ps -eo comm | grep -E '^(dockerd|containerd|podman)$' || echo 'no container runtime process'
echo "===== versions ====="
java -version 2>&1 | head -3
hadoop version 2>/dev/null | head -2
hive --version 2>/dev/null | head -1
hbase version 2>/dev/null | head -1
mysql --version
python3 --version
echo "===== systemd units ====="
systemctl list-units 'cpw-*' --all --no-pager | sed -n '1,25p'
systemctl is-enabled mysql cpw-web cpw-hdfs-namenode cpw-hbase-master cpw-hive-server2 cpw-yarn-resourcemanager 2>/dev/null
echo "===== failed units ====="; systemctl --failed --no-pager | sed -n '1,12p'
echo "===== host firewall (UFW removed per user request) ====="
command -v ufw || echo "ufw: not installed"
dpkg -l ufw 2>&1 | tail -2 || true
iptables -S INPUT 2>/dev/null | head -12
echo "ufw refs in iptables: $(iptables -S 2>/dev/null | grep -c ufw || true)"
echo "===== listeners ====="; ss -lntp | grep -E ':(22|2181|3306|8000|8085|8086|8088|9000|9083|9870|10000|10002|13562|16010|16020|16030)\b' | sort -t: -k2 -n
echo "===== HDFS ====="; hdfs dfsadmin -report 2>/dev/null | grep -E 'Live datanodes|Configured Capacity|DFS Used%|DFS Remaining|NameNode' | head -10; echo '-- /cpw --'; hdfs dfs -du -h /cpw 2>/dev/null
echo "===== YARN ====="; yarn node -list 2>/dev/null | tail -5
echo "===== HBase ====="; echo "list" | timeout 20 hbase shell -n 2>/dev/null | grep -E 'TABLE|cpw:|row\(s\)' | head -10
for t in street_15min street_daily grid_latest; do
  echo "-- count cpw:$t"
  echo "count 'cpw:$t', INTERVAL => 100000" | timeout 120 hbase shell -n 2>/dev/null | grep -E 'row\(s\)|Took|Current count' | tail -4
done
echo "===== Hive databases/tables ====="
timeout 120 beeline -u 'jdbc:hive2://192.168.0.168:10000/default' -n root --silent=true --showHeader=false -e "show databases;" 2>/dev/null | grep -E '^cpw_|default' || true
for db in cpw_ods cpw_dwd cpw_dim cpw_dws cpw_ads; do
  echo "-- $db"; timeout 120 beeline -u 'jdbc:hive2://192.168.0.168:10000/default' -n root --silent=true --showHeader=false -e "use $db; show tables;" 2>/dev/null | grep -v '^$' | head -30 || true
done
echo "===== MySQL ====="
mysql --protocol=socket -uroot -N -e "SELECT VERSION(); SELECT table_name, table_rows FROM information_schema.tables WHERE table_schema='cpw_app' ORDER BY table_name;"
echo "===== Web (0.0.0.0:8000 all interfaces; no UFW/host firewall; cloud security group is intended boundary) ====="
curl -sS -m 10 -o /dev/null -w 'root HTTP %{http_code} bytes=%{size_download} time=%{time_total}s\n' http://127.0.0.1:8000/
curl -sS -m 10 -o /dev/null -w 'docs HTTP %{http_code} bytes=%{size_download}\n' http://127.0.0.1:8000/docs
curl -sS -m 10 http://127.0.0.1:8000/api/v1/health
echo
curl -sS -m 10 http://127.0.0.1:8000/openapi.json | python3 -c 'import sys,json;d=json.load(sys.stdin);print("openapi paths",len(d["paths"]))' 2>/dev/null
echo "===== web listen ====="; ss -lntp | grep ':8000\b'
echo "===== all-interface checks (loopback / LAN / Tailscale / public; expect 200) ====="
curl -sS -m 5 -o /dev/null -w 'LOOPBACK 127.0.0.1:8000 HTTP %{http_code}\n' http://127.0.0.1:8000/ 2>&1 | tail -1
curl -sS -m 5 -o /dev/null -w 'LAN 192.168.0.168:8000 HTTP %{http_code}\n' http://192.168.0.168:8000/ 2>&1 | tail -1
curl -sS -m 5 -o /dev/null -w 'TAILSCALE 100.64.0.1:8000 HTTP %{http_code}\n' http://100.64.0.1:8000/ 2>&1 | tail -1
echo "===== tailscale link ====="; ip -4 -o addr show tailscale0 2>/dev/null | head -1
iptables -S ts-input 2>/dev/null | grep 'tailscale0' | head -3 || true
echo "===== public exposure probes (from server, via public IP; UFW removed) ====="
curl -sS -m 5 -o /dev/null -w 'public 8000 HTTP %{http_code}\n' http://116.63.111.56:8000/ 2>&1 | tail -1
curl -sS -m 5 -o /dev/null -w 'public 8085 HTTP %{http_code}\n' http://116.63.111.56:8085/version/cluster 2>&1 | tail -1
for p in 8088 9870 16010 3306 10000 2181; do
  timeout 4 bash -c "</dev/tcp/116.63.111.56/$p" >/dev/null 2>&1 && echo "public $p: OPEN" || echo "public $p: closed/filtered"
done
echo "===== host firewall after ====="; command -v ufw || echo "ufw: not installed"; iptables -S INPUT 2>/dev/null | head -8
echo "===== git ====="; cd /data/cpw 2>/dev/null || true
echo "===== done ====="; date -Is
