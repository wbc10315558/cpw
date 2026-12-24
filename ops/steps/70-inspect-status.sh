#!/usr/bin/env bash
echo '-- raw pile header --'
head -1 /data/src/cpw/01-数据/ods/pile/dt=20260907/charge_15min.csv | cut -c1-2500
echo
echo '-- dim pile_info header/counts --'
/data/src/cpw/runtime/python/bin/python3.10 - <<'PY'
import pandas as pd
d=pd.read_csv('/data/src/cpw/01-数据/dim/pile_info.csv',dtype=str)
print(d.columns.tolist())
print('rows',len(d))
print(d['status'].value_counts().to_dict())
print(d.head(2).to_string(index=False))
PY
echo '-- Hive pile raw schema sample around status-like names --'
grep -o 'status\|online\|offline\|fault\|维护\|检修\|离线\|故障' /data/cpw/sql/hive/03c_dwd_pile.sql | sort | uniq -c || true
