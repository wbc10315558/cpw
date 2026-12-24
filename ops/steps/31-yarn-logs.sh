#!/usr/bin/env bash
source /etc/profile.d/bd-env.sh
APP="${1:-application_1798096952628_0001}"
echo "== yarn logs summary =="
yarn logs -applicationId "$APP" > /tmp/yarn-app.log 2>&1 || true
wc -l /tmp/yarn-app.log
grep -n -E 'Error|Exception|Caused by|FATAL|FAILED|Container killed|OutOfMemory|Bailing|FileNotFound|ClassNotFound|NoSuchMethod|Killed|exit code|Exit code' /tmp/yarn-app.log | head -40
echo "== first 80 lines =="
head -80 /tmp/yarn-app.log
