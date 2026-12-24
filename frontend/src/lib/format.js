// Number formatting helpers: no raw floating point on screen, tabular numeric styling via CSS.
export const isNum = (v) => v != null && Number.isFinite(Number(v));
export const toNum = (v) => (isNum(v) ? Number(v) : null);
export const nInt = (v) => (isNum(v) ? Math.round(Number(v)).toLocaleString('en-US') : '—');

export function round(v, d = 0) {
  const m = 10 ** d;
  return Math.round(Number(v) * m) / m;
}

/** Percent from a 0–1 ratio (keeps 2–3 decimals for small rates). */
export function pct(v, digits) {
  if (!isNum(v)) return '—';
  const p = Number(v) * 100;
  const d = digits != null ? digits : p >= 10 ? 1 : p >= 1 ? 2 : 3;
  return `${p.toFixed(d)}%`;
}

/** Chinese magnitude formatting for volume values (万 / 亿), comma below 10k. */
export function fmtWan(v, digits = 1) {
  if (!isNum(v)) return '—';
  const x = Number(v);
  if (Math.abs(x) >= 1e8) return `${(x / 1e8).toFixed(2)} 亿`;
  if (Math.abs(x) >= 1e4) return `${(x / 1e4).toFixed(digits)} 万`;
  return nInt(x);
}

/** Format a grid/district raw value by its API format token. */
export function fmtMetric(format, v, unit = '') {
  if (!isNum(v)) return '—';
  const x = Number(v);
  switch (format) {
    case 'energy': return `${fmtWan(x)}${unit ? ` ${unit}` : ''}`;
    case 'rate': return pct(x);
    case 'ratio': return `${Math.abs(x) >= 100 ? nInt(x) : round(x, 1)}${unit ? ` ${unit}` : ''}`;
    case 'count': return `${nInt(x)}${unit ? ` ${unit}` : ''}`;
    case 'traffic': return `${fmtWan(x)}${unit ? ` ${unit}` : ''}`;
    case 'power': return `${fmtWan(x)}${unit ? ` ${unit}` : ''}`;
    default: return `${x.toLocaleString('en-US', { maximumFractionDigits: 2 })}${unit ? ` ${unit}` : ''}`;
  }
}

/** Compact value for chart axes / tooltips. */
export function fmtAxis(v, format) {
  if (!isNum(v)) return '';
  const x = Number(v);
  if (x === 0) return '0';
  switch (format) {
    case 'rate': return pct(x, x * 100 >= 10 ? 0 : x * 100 >= 1 ? 1 : 2);
    case 'energy':
    case 'traffic':
    case 'power': return Math.abs(x) >= 1e4 ? `${(x / 1e4).toFixed(x >= 1e5 ? 0 : 1)}万` : nInt(x);
    case 'ratio': return Math.abs(x) >= 1000 ? `${(x / 1000).toFixed(1)}k` : nInt(x);
    default: return nInt(x);
  }
}

/** Legend ticks: inverse of t = sqrt(v/vmax) at evenly spaced t positions. */
export function legendTicks(vmax, format) {
  if (!isNum(vmax) || vmax <= 0) return [0, 0.25, 0.5, 0.75, 1].map((t) => ({ t, value: 0, text: '—' }));
  const ts = [0, 0.25, 0.5, 0.75, 1];
  const big = vmax >= 1e5;
  return ts.map((t) => {
    const value = vmax * t * t;
    let text;
    if (t === 0) text = '0';
    else if (format === 'rate') {
      const p = value * 100;
      text = `${p.toFixed(p >= 10 ? 1 : p >= 1 ? 2 : 3)}%`;
    } else if (format === 'energy' || format === 'power') {
      text = big ? `${(value / 1e4).toFixed(value >= 1e5 ? 1 : 2)} 万` : nInt(value < 10 ? round(value, 1) : value);
    } else if (format === 'traffic') {
      text = value >= 1e4 ? `${(value / 1e4).toFixed(1)} 万` : nInt(value);
    } else if (format === 'ratio') {
      text = value >= 100 ? nInt(value) : round(value, 1).toString();
    } else {
      text = nInt(value);
    }
    return { t, value, text };
  });
}

export function signedPct(v, digits = 2) {
  if (!isNum(v)) return '—';
  const x = Number(v) * 100;
  return `${x > 0 ? '+' : ''}${x.toFixed(digits)}%`;
}

export function signedPP(v, digits = 1) {
  if (!isNum(v)) return '—';
  const x = Number(v);
  return `${x > 0 ? '+' : ''}${x.toFixed(digits)}pp`;
}

/** Score display: keep up to 4 decimals, trim trailing zeros (distinct supply-demand scores must be readable). */
export function fmtScore(v) {
  if (!isNum(v)) return '—';
  return Number(v).toFixed(4).replace(/\.?0+$/, '');
}

export function pad2(n) { return String(n).padStart(2, '0'); }
export function timeOfSlot(slot) {
  const m = (Math.max(1, Math.min(96, slot)) - 1) * 15;
  return `${pad2(Math.floor(m / 60))}:${pad2(m % 60)}`;
}
export function slotRange(slot) {
  const m = (Math.max(1, Math.min(96, slot)) - 1) * 15;
  const e = m + 15;
  return `${pad2(Math.floor(m / 60))}:${pad2(m % 60)}–${pad2(Math.floor(e / 60))}:${pad2(e % 60)}`;
}

/** ISO-8601 (+08:00) -> "YYYY-MM-DD HH:mm" in its own local wall time (no browser timezone conversion). */
export function fmtIso(iso) {
  if (!iso) return '—';
  const m = String(iso).match(/^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})/);
  if (m) return `${m[1]} ${m[2]}`;
  return String(iso);
}
export function fmtDateTimeShort(s) {
  if (!s) return '—';
  const m = String(s).match(/^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})/);
  return m ? `${m[1].slice(5)} ${m[2]}` : String(s);
}

/** KPI card: backend sends display + unit. Never duplicate a trailing '%' or unit. */
export function kpiParts(item) {
  if (!item) return { value: '—', unit: '' };
  let value = item.display;
  if (value == null) {
    if (item.key === 'avg_load_rate') value = pct(item.value, 2);
    else if (item.key === 'daily_energy' || item.key === 'capacity') value = fmtWan(item.value);
    else value = nInt(item.value);
  }
  value = String(value);
  const unit = item.unit || '';
  if (unit && (value.endsWith(unit) || (unit === '%' && value.endsWith('%')) || (unit === 'kW' && value.includes('kW')) || (unit === 'kWh' && value.includes('kWh')))) {
    return { value, unit: '' };
  }
  return { value, unit };
}
