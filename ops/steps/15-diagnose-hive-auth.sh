#!/usr/bin/env bash
source /etc/cpw/secrets.env
python3 - <<'PY'
import xml.etree.ElementTree as ET, os
r=ET.parse('/data/opt/hive/conf/hive-site.xml').getroot()
d={p.findtext('name'):p.findtext('value') for p in r.findall('property')}
pw=d.get('javax.jdo.option.ConnectionPassword','')
print('xml_pw_len',len(pw),'matches_env',pw==os.environ.get('MYSQL_HIVE_PASSWORD'),'user',d.get('javax.jdo.option.ConnectionUserName'))
print('pw_special', ''.join(sorted(set(c for c in pw if not c.isalnum()))), 'has_amp', '&' in pw, 'has_lt', '<' in pw)
PY
MYSQL_PWD="$MYSQL_HIVE_PASSWORD" mysql -h192.168.0.168 -uhive -N -e "SELECT 'tcp-again-ok';"
echo "mysql_rc=$?"
mysql --protocol=socket -uroot -N -e "SELECT user,host,plugin,LENGTH(authentication_string) FROM mysql.user WHERE user='hive'; SHOW GRANTS FOR 'hive'@'192.168.0.168';"
ls -la /data/opt/hive/lib | grep -Ei 'mysql|guava'
