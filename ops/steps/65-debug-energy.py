import pandas as pd, numpy as np
EXP='/data/cpw/export'
g=pd.read_csv(EXP+'/grid_15min_7d.tsv',sep='\t',header=None,na_values=['\\N',''],keep_default_na=False,names=['dt','slot','grid_id','charge_load_kw','station_load_kw','pv_gen_kw','vehicle_count','charging_vehicle_count','load_rate','is_fault_window'],dtype={'dt':str,'grid_id':str})
for c in ['charge_load_kw','station_load_kw','pv_gen_kw','vehicle_count','charging_vehicle_count']:
    g[c]=pd.to_numeric(g[c],errors='coerce')
print('new by dt:')
print(g.groupby('dt').agg(rows=('grid_id','size'),clnull=('charge_load_kw',lambda s:int(s.isna().sum())),vehnull=('vehicle_count',lambda s:int(s.isna().sum())),clsum=('charge_load_kw','sum'),veh=('vehicle_count','sum')).assign(e=lambda x:x.clsum*0.25).round(2).to_string())
print('new latest by slot (head/tail):')
x=g[g.dt=='2026-09-07'].groupby('slot')['charge_load_kw'].agg(['count','sum'])
print(x.head(8).round(1).to_string()); print(x.tail(8).round(1).to_string())
old=pd.read_csv(EXP+'/grid_snapshot_base.tsv',sep='\t',header=None,na_values=['\\N',''],keep_default_na=False,dtype={1:str}).set_index(1)
old['energy_kwh']=pd.to_numeric(old[10],errors='coerce')
print('old energy total',old['energy_kwh'].sum())
e=g[g.dt=='2026-09-07'].groupby('grid_id')['charge_load_kw'].sum().mul(0.25)
d=(e.reindex(old.index).fillna(0)-old['energy_kwh']).abs().sort_values(ascending=False)
print('max diffs'); print(d.head(5).round(2).to_string())
for gid in d.head(3).index:
    print('--',gid,'old',round(float(old.loc[gid,10]),2),'new',round(float(e.get(gid,0)),2),'pile',old.loc[gid,6])
    sub=g[(g.dt=='2026-09-07')&(g.grid_id==gid)]
    print('rows',len(sub),'nulls',int(sub.charge_load_kw.isna().sum()),'sum',round(float(sub.charge_load_kw.sum()),2))
