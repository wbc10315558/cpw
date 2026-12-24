#!/usr/bin/env bash
set +e
/data/src/cpw/runtime/python/bin/python3.10 - <<'PY'
import pandas as pd
S="/data/src/cpw/01-数据/dim/"
for n in ("sh_grid_500m","pile_info","station_info","grid_pile_profile"):
    df=pd.read_csv(S+n+".csv", dtype=str)
    print(n, len(df), list(df.columns))
p=pd.read_csv(S+"pile_info.csv", dtype=str)
print("pile status", p.status.value_counts().to_dict())
print("pile types", p.pile_type.value_counts().to_dict())
print("grid pile sum", pd.read_csv(S+"grid_pile_profile.csv").pile_cnt.sum())
print("pile unique grids", p.grid_id.nunique(), "stations unique", pd.read_csv(S+"station_info.csv").grid_id.nunique())
PY
