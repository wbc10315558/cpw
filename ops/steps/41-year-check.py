import pandas as pd
b = '/data/src/cpw/01-数据/dim/'
p = pd.read_csv(b + 'pile_info.csv')
s = pd.read_csv(b + 'station_info.csv')
print('pile year share', (p.build_year.value_counts(normalize=True).sort_index() * 100).round(2).to_dict())
print('pile capacity share', (p.groupby('build_year').rated_power_kw.sum() / p.rated_power_kw.sum() * 100).round(2).to_dict())
print('station year share', (s.build_year.value_counts(normalize=True).sort_index() * 100).round(2).to_dict())
print('station capacity share', (s.groupby('build_year').total_power_kw.sum() / s.total_power_kw.sum() * 100).round(2).to_dict())
print('station count', len(s), 'pile count', len(p))
