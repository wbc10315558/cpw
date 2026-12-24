// Static schema / presentation labels. NOT data: every number, formula, source table
// name and definition shown in the dashboard comes from the API. These are only
// contract keys + short tab labels used to keep controls usable before /meta lands
// or if /meta fails (the definition modals explicitly show an error state then).
export const SHORT = {
  energy: '充电量',
  avg_power: '功率',
  load_rate: '负载率',
  piles: '桩数',
  vehicle_pile_ratio: '车桩比',
  peak_load: '峰值负荷',
  pile_cnt: '桩数',
  vehicle_count: '车次',
  charge_load: '充电负荷',
  traffic: '车流',
};

// Fallback control options (keys/labels are API contract schema, not measured data).
export const FALLBACK_MAP_DAILY = [
  { key: 'energy', label: '日充电量', unit: 'kWh' },
  { key: 'load_rate', label: '平均负载率', unit: '%' },
  { key: 'pile_cnt', label: '桩数', unit: '根' },
  { key: 'vehicle_pile_ratio', label: '车桩比', unit: '辆/根' },
  { key: 'traffic', label: '日均车流', unit: '辆/日' },
];
export const FALLBACK_MAP_SLOT = [
  { key: 'charge_load', label: '充电负荷', unit: 'kW' },
  { key: 'load_rate', label: '负载率', unit: '%' },
  { key: 'traffic', label: '车流', unit: '辆' },
];
export const FALLBACK_RANKING = ['energy', 'avg_power', 'load_rate', 'piles', 'vehicle_pile_ratio'].map((key) => ({ key, label: SHORT[key], unit: '' }));
export const FALLBACK_STREET = ['energy', 'peak_load', 'pile_cnt', 'vehicle_count'].map((key) => ({ key, label: SHORT[key], unit: '' }));

export const FAULT_TONE = { bad: 'bad', warn: 'warn', info: 'info', good: 'good' };
