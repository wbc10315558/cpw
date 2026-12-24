import pandas as pd
g=pd.read_csv('/data/cpw/export/grid_15min_7d.tsv',sep='\t',header=None,na_values=['\\N',''],keep_default_na=False,names=['dt','slot','grid_id','cl','sl','pv','veh','chg','lr','fw'],dtype={'dt':str,'grid_id':str})
s=g[(g.dt=='2026-09-07')&(g.grid_id=='108_148')].copy()
for c in ['cl','sl','pv','veh','chg']:
    s[c]=pd.to_numeric(s[c],errors='coerce')
print('non-null slots:', s.loc[s.cl.notna(),'slot'].tolist())
print('non-null rows:')
print(s[s.cl.notna()][['slot','cl','sl','pv','veh','chg']].to_string(index=False))
print('total slots',len(s),'nonnull',s.cl.notna().sum())
print('by slot count over all grids, first 15:')
x=g[g.dt=='2026-09-07'].copy(); x['cl']=pd.to_numeric(x.cl,errors='coerce')
print(x.groupby('slot')['cl'].agg(['count','sum']).head(15).to_string())
