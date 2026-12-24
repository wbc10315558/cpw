import pandas as pd
p = '/data/cpw/export/grid_snapshot_base.tsv'
names = ["dt","grid_id","xzq_name","jd_name","lon","lat","pile_cnt","station_cnt","capacity_kw","pile_type_cnt","energy_kwh","avg_load_kw","load_rate","daily_vehicle_count","daily_charging_vehicle_count","avg_daily_traffic","avg_daily_charging_vehicles","vehicle_pile_ratio"]
df = pd.read_csv(p, sep='\t', header=None, names=names, na_values=['\\N',''], keep_default_na=False, dtype={'dt':str,'grid_id':str,'xzq_name':str,'jd_name':str})
print('rows', len(df), 'cols', len(df.columns))
print(df[['grid_id','pile_cnt','station_cnt','capacity_kw','energy_kwh']].head(3).to_string(index=False))
print('dtypes', df['pile_cnt'].dtype, df['pile_cnt'].head().tolist())
print('pile_cnt>0', int((df['pile_cnt']>0).sum()), 'max', df['pile_cnt'].max())
print('rows with 118_139:')
print(df[df.grid_id=='118_139'].to_string(index=False))
print('tail:')
print(df[['grid_id','pile_cnt','station_cnt','capacity_kw']].tail(3).to_string(index=False))
