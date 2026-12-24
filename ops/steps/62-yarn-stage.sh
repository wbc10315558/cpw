#!/usr/bin/env bash
B='http://192.168.0.168:8088/proxy/application_1798096952628_0168/ws/v1/mapreduce/jobs/job_1798096952628_0168'
echo '-- tasks --'
curl -sS -m 10 "$B/tasks" | /data/src/cpw/runtime/python/bin/python3.10 -c 'import sys,json; d=json.load(sys.stdin); [print(t.get("id"),t.get("state"),t.get("type"),t.get("elapsedTime")) for t in d.get("tasks",{}).get("task",[])]'
echo '-- attempts --'
curl -sS -m 10 "$B/tasks/task_1798096952628_0168_m_000000/attempts" | /data/src/cpw/runtime/python/bin/python3.10 -c 'import sys,json; d=json.load(sys.stdin); [print(a.get("id"),a.get("state"),a.get("diagnosticInfo","")[:500]) for a in d.get("taskAttempts",{}).get("taskAttempt",[])]'
