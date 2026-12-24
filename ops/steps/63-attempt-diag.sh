#!/usr/bin/env bash
curl -sS -m 10 'http://192.168.0.168:8088/proxy/application_1798096952628_0168/ws/v1/mapreduce/jobs/job_1798096952628_0168/tasks/task_1798096952628_0168_m_000000/attempts' -o /tmp/cpw_attempts.json
/data/src/cpw/runtime/python/bin/python3.10 - <<'PY'
import json
d=json.load(open('/tmp/cpw_attempts.json'))
for a in d['taskAttempts']['taskAttempt']:
    print('===',a['id'],a['state'],'progress',a.get('progress'),'container',a.get('containerId'),'elapsed',a.get('elapsedTime'))
    diag=a.get('diagnostics','')
    lines=diag.splitlines()
    for l in lines:
        if any(k in l for k in ['Caused by','Exception','Error in','at org.apache.hadoop.hive','at org.apache.hadoop.mapred','MapJoin','OutOfMemory']):
            print(l[:300])
PY
