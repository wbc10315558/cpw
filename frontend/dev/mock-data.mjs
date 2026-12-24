/**
 * DEV-ONLY deterministic mock dataset for the CPW dashboard.
 *
 * This file is never imported by src/ or bundled into dist/. It builds a
 * contract-shaped dataset (see docs/api-contract.md):
 *   - 28,110 500m grid cells laid out on the real 214x264 Shanghai lattice,
 *     clipped to the 16 official district polygons (same lattice as the
 *     data-construction script), so the mock map has an authentic Shanghai shape;
 *   - 5,000 pile grids, 56,708 piles, 11,401 stations, 7,176,144 kW capacity,
 *     2,465,487 kWh / day, 226 streets, 16 districts;
 *   - 96 slots, fault window 69..80, gap/idle scores computed with the real
 *     formulas from docs/data-model.md.
 *
 * The numbers mirror the lead's probe of the real data (KPI totals, daily
 * energy peaks, missing rates, fault-window outage, observed peak drop) so
 * that screenshots taken against the mock are representative. Everything is
 * still served through the HTTP API; the production bundle contains no data.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));

export const LATEST_DT = '2026-09-07';
export const DATES = ['2026-09-01', '2026-09-02', '2026-09-03', '2026-09-04', '2026-09-05', '2026-09-06', '2026-09-07'];
const WEEKDAY = { '2026-09-01': '周二', '2026-09-02': '周三', '2026-09-03': '周四', '2026-09-04': '周五', '2026-09-05': '周六', '2026-09-06': '周日', '2026-09-07': '周一' };
const FAULT = { start_slot: 69, end_slot: 80, start_time: '17:00', end_time: '19:45' };
const PILE_TOTAL = 56708;
const PILE_NORMAL = 54987;
const CAP_TOTAL = 7176144;
const CAP_NORMAL = 6972965;
const ENERGY_TOTAL = 2465487;
const STATION_TOTAL = 11401;
const V2G_STATIONS = 3995;
const VEHICLE_TOTAL = 30000000;
const CHARGING_TOTAL = 200000;
const SLOTS = 96;

// Lead-probed real values (2026-09-07)
const DAILY_ENERGY = [2566769, 2569596, 2545088, 2565086, 2100236, 2089761, 2465487];
const DAILY_PEAK = [239976.1, 240740.4, 245745.9, 242671.3, 205379.0, 204097.5, 204550.6];
const OBSERVED_PEAK = 204550.6;
const OUTAGE_PILE = [0.1824, 0.1862];
const OUTAGE_POWER = [0.1678, 0.1702];
const MISS_RATE = { vehicle: 0.0632, pile: 0.045, power: 0.0341 };
const NORMAL_MISS = { vehicle: 0.0006, pile: 0.0011, power: 0.0007 };
const PEAK_BASELINE = (DAILY_PEAK[0] + DAILY_PEAK[1] + DAILY_PEAK[2] + DAILY_PEAK[3]) / 4;
const PEAK_DROP = (PEAK_BASELINE - OBSERVED_PEAK) / PEAK_BASELINE;

// ---------------------------------------------------------------------------
// small utilities
// ---------------------------------------------------------------------------
const clamp = (v, a, b) => Math.min(Math.max(v, a), b);
const round = (v, d = 0) => { const m = 10 ** d; return Math.round(v * m) / m; };
const n = (v, d = 0) => Number(v).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });

function hash(c, r, k = 0) {
  let x = (Math.imul(c + 7, 374761393) + Math.imul(r + 13, 668265263) + Math.imul(k + 1, 2147483647)) | 0;
  x = Math.imul(x ^ (x >>> 13), 1274126177);
  x ^= x >>> 16;
  return ((x >>> 0) % 1000003) / 1000003;
}
function percentile(sorted, p) {
  if (!sorted.length) return 0;
  const pos = (sorted.length - 1) * p;
  const lo = Math.floor(pos), hi = Math.ceil(pos);
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
}
function p99Of(values) {
  const a = values.filter((v) => v != null && Number.isFinite(v)).sort((x, y) => x - y);
  return percentile(a, 0.99);
}
function pct(v, digits) {
  if (v == null || !Number.isFinite(v)) return '—';
  const p = v * 100;
  const d = digits != null ? digits : p >= 10 ? 1 : p >= 1 ? 2 : 3;
  return `${p.toFixed(d)}%`;
}
function fmtWan(v, digits = 1) {
  if (v == null || !Number.isFinite(v)) return '—';
  if (Math.abs(v) >= 1e8) return `${(v / 1e8).toFixed(2)} 亿`;
  if (Math.abs(v) >= 1e4) return `${(v / 1e4).toFixed(digits)} 万`;
  return n(Math.round(v));
}
function fmtMetric(format, v, unit = '') {
  if (v == null || !Number.isFinite(v)) return '—';
  const suffix = unit ? ` ${unit}` : '';
  switch (format) {
    case 'energy': return `${fmtWan(v)}${suffix}`;
    case 'rate': return pct(v);
    case 'ratio': return `${(Math.abs(v) >= 100 ? Math.round(v).toLocaleString('en-US') : round(v, 1))}${suffix}`;
    case 'count': return `${n(Math.round(v))}${suffix}`;
    case 'traffic': {
      if (Math.abs(v) >= 1e8) return `${(v / 1e8).toFixed(2)} 亿${suffix}`;
      if (Math.abs(v) >= 1e4) return `${(v / 1e4).toFixed(1)} 万${suffix}`;
      return `${n(Math.round(v))}${suffix}`;
    }
    case 'power': {
      if (Math.abs(v) >= 1e4) return `${(v / 1e4).toFixed(1)} 万${suffix}`;
      return `${n(Math.round(v))}${suffix}`;
    }
    default: return `${n(round(v, 2))}${suffix}`;
  }
}
function allocate(total, weights, minEach = 0) {
  const N = weights.length;
  const rest = total - minEach * N;
  const sum = weights.reduce((a, b) => a + b, 0) || 1;
  const raw = weights.map((w) => (Math.max(0, w) / sum) * rest);
  const base = raw.map((v) => Math.floor(v));
  let rem = rest - base.reduce((a, b) => a + b, 0);
  const order = raw.map((v, i) => [v - Math.floor(v), i]).sort((a, b) => b[0] - a[0] || a[1] - b[1]);
  for (let k = 0; k < rem; k++) base[order[k % N][1]] += 1;
  return base.map((v) => v + minEach);
}
const slotTime = (slot) => {
  const m = (slot - 1) * 15;
  return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
};
const slotTimeEnd = (slot) => {
  const m = slot * 15;
  return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
};
const timeLabel = (slot) => `${slotTime(slot)}–${slotTimeEnd(slot)}`;

// ---------------------------------------------------------------------------
// geometry: district polygons + street polygons -> grid lattice & street homes
// ---------------------------------------------------------------------------
function bboxOf(geom) {
  const a = [999, 999, -999, -999];
  const walk = (c) => {
    if (typeof c[0] === 'number') {
      a[0] = Math.min(a[0], c[0]); a[1] = Math.min(a[1], c[1]);
      a[2] = Math.max(a[2], c[0]); a[3] = Math.max(a[3], c[1]);
    } else c.forEach(walk);
  };
  walk(geom.coordinates);
  return a;
}
function inRing(x, y, ring) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const xi = ring[i][0], yi = ring[i][1], xj = ring[j][0], yj = ring[j][1];
    if (((yi > y) !== (yj > y)) && (x < ((xj - xi) * (y - yi)) / (yj - yi) + xi)) inside = !inside;
  }
  return inside;
}
function inGeom(x, y, geom) {
  const b = geom._bbox;
  if (b && (x < b[0] || x > b[2] || y < b[1] || y > b[3])) return false;
  const polys = geom.type === 'Polygon' ? [geom.coordinates] : geom.coordinates;
  for (const poly of polys) {
    if (!inRing(x, y, poly[0])) continue;
    let hole = false;
    for (let k = 1; k < poly.length; k++) if (inRing(x, y, poly[k])) { hole = true; break; }
    if (!hole) return true;
  }
  return false;
}
function centroidOf(geom) {
  const polys = geom.type === 'Polygon' ? [geom.coordinates] : geom.coordinates;
  let sx = 0, sy = 0, cnt = 0;
  for (const poly of polys) for (let i = 0; i < poly[0].length - 1; i++) { sx += poly[0][i][0]; sy += poly[0][i][1]; cnt++; }
  return [sx / Math.max(1, cnt), sy / Math.max(1, cnt)];
}

const DROP_STREETS = new Set(['浏河镇', '海永镇', '寅阳镇']); // off-city OSM border towns; 229 -> 226

function buildGeometry() {
  const geo = JSON.parse(fs.readFileSync(path.join(HERE, '..', 'src', 'assets', 'shanghai-districts.geojson'), 'utf8'));
  const districts = geo.features.map((f) => {
    const geom = f.geometry; geom._bbox = bboxOf(f.geometry);
    return {
      name: f.properties.name,
      geom,
      bbox: geom._bbox,
      center: f.properties.center || f.properties.centroid || centroidOf(geom),
      centroid: f.properties.centroid || centroidOf(geom),
    };
  });
  const districtAt = (lon, lat) => {
    for (const d of districts) {
      const b = d.bbox;
      if (lon < b[0] || lon > b[2] || lat < b[1] || lat > b[3]) continue;
      if (inGeom(lon, lat, d.geom)) return d.name;
    }
    return null;
  };

  // street polygons: home district by polygon centroid, then nearest-centroid fallback
  const rawStreets = JSON.parse(fs.readFileSync(path.join(HERE, 'streets_polys.json'), 'utf8'));
  const streets = [];
  for (const [name, geom] of rawStreets) {
    if (DROP_STREETS.has(name)) continue;
    geom._bbox = bboxOf(geom);
    const c = centroidOf(geom);
    let home = districtAt(c[0], c[1]);
    if (!home) {
      // border sliver: majority of sampled vertices
      const cnt = {};
      const walk = (arr) => {
        if (typeof arr[0] === 'number') { const d = districtAt(arr[0], arr[1]); if (d) cnt[d] = (cnt[d] || 0) + 1; } else arr.forEach(walk);
      };
      walk(geom.coordinates);
      let best = null, bv = 0;
      for (const k in cnt) if (cnt[k] > bv) { bv = cnt[k]; best = k; }
      home = best;
    }
    if (!home) home = districts.reduce((best, d) => {
      const dist = (d.center[0] - c[0]) ** 2 + (d.center[1] - c[1]) ** 2;
      return !best || dist < best.dist ? { name: d.name, dist } : best;
    }, null).name;
    streets.push({ name, geom, home, centroid: c, bbox: geom._bbox });
  }
  streets.sort((a, b) => a.home.localeCompare(b.home, 'zh-Hans-CN') || a.name.localeCompare(b.name, 'zh-Hans-CN'));
  streets.forEach((s, i) => { s.code = `S${String(i + 1).padStart(3, '0')}`; });

  // 500m lattice (same origin / dimensions as data construction)
  const lon0 = 120.8568, lat0 = 30.67559, NCOL = 214, NROW = 264;
  const latMid = (lat0 + 31.873) / 2;
  const mx = 111320 * Math.cos((latMid * Math.PI) / 180), my = 110574;
  const dlon = 500 / mx, dlat = 500 / my;
  const cand = [];
  for (let r = 0; r < NROW; r++) {
    const cy = lat0 + (NROW - r - 0.5) * dlat;
    for (let c = 0; c < NCOL; c++) {
      const cx = lon0 + (c + 0.5) * dlon;
      let hits = 0; const dc = {};
      for (const a of [-1 / 3, 0, 1 / 3]) for (const b of [-1 / 3, 0, 1 / 3]) {
        const dn = districtAt(cx + a * dlon, cy + b * dlat);
        if (dn) { hits++; dc[dn] = (dc[dn] || 0) + 1; }
      }
      if (!hits) continue;
      let xzq = null, bv = 0;
      for (const k in dc) if (dc[k] > bv) { bv = dc[k]; xzq = k; }
      cand.push({ c, r, lon: cx, lat: cy, frac: hits / 9, xzq });
    }
  }
  cand.sort((a, b) => b.frac - a.frac || a.r - b.r || a.c - b.c);
  const cells = cand.slice(0, 28110).sort((a, b) => a.r - b.r || a.c - b.c);

  // assign each grid to a street polygon in its district (within, else nearest centroid in district)
  const streetsByDistrict = {};
  for (const s of streets) (streetsByDistrict[s.home] ||= []).push(s);
  const gridStreetCount = new Map();
  for (const cell of cells) {
    const cands = streetsByDistrict[cell.xzq] || [];
    let found = null;
    let nearest = null, nd = Infinity;
    for (const s of cands) {
      const b = s.bbox;
      if (cell.lon >= b[0] && cell.lon <= b[2] && cell.lat >= b[1] && cell.lat <= b[3] && inGeom(cell.lon, cell.lat, s.geom)) { found = s; break; }
      const d = (s.centroid[0] - cell.lon) ** 2 + ((s.centroid[1] - cell.lat) * 1.4) ** 2;
      if (d < nd) { nd = d; nearest = s; }
    }
    const st = found || nearest;
    cell.street = st;
    gridStreetCount.set(st.code, (gridStreetCount.get(st.code) || 0) + 1);
  }
  // make sure every street owns at least one grid (real dim_street has 226 rows, all with grids)
  for (const s of streets) {
    if (gridStreetCount.get(s.code)) continue;
    let best = null, bd = Infinity;
    for (const cell of cells) {
      if (cell.xzq !== s.home) continue;
      const d = (cell.lon - s.centroid[0]) ** 2 + ((cell.lat - s.centroid[1]) * 1.4) ** 2;
      if (d < bd) { bd = d; best = cell; }
    }
    if (best) { best.street = s; gridStreetCount.set(s.code, 1); }
  }
  return { districts, streets, cells, districtAt };
}

// ---------------------------------------------------------------------------
// city time profiles
// ---------------------------------------------------------------------------
function buildCityProfiles() {
  // Observed 09-07 charge load shape (kW). Evening peak at slot 69 (17:00), then
  // an outage-window dip and partial recovery. Locked to the probed peak and energy.
  const load = new Array(96).fill(0);
  for (let i = 0; i < 96; i++) {
    const s = i + 1;
    let v;
    if (s <= 22) v = 47 + 5 * Math.cos(((s - 1) / 22) * Math.PI);
    else if (s <= 40) v = 50 + 95 * Math.exp(-(((s - 36) / 5.2) ** 2));
    else if (s <= 58) v = 104 - ((s - 58) * 0.6);
    else if (s <= 68) v = 108 + ((s - 58) / 10) ** 1.6 * 82;
    else if (s <= 80) {
      const arr = [204.5, 198, 190, 181, 173, 166, 160, 157, 159, 164, 170, 175];
      v = arr[s - 69];
    } else if (s <= 88) v = 170 - (s - 80) * 7.2;
    else v = 108 - (s - 88) * 8.2;
    load[i] = Math.max(28, v) * 1000;
  }
  // lock observed peak at slot 69 = OBSERVED_PEAK, keep total energy = ENERGY_TOTAL
  const sumTarget = ENERGY_TOTAL / 0.25;
  const peakIdx = 68;
  load[peakIdx] = OBSERVED_PEAK;
  const otherSum = load.reduce((a, v, i) => a + (i === peakIdx ? 0 : v), 0);
  const scale = (sumTarget - OBSERVED_PEAK) / otherSum;
  for (let i = 0; i < 96; i++) if (i !== peakIdx) load[i] *= scale;
  for (let i = 0; i < 96; i++) load[i] = Math.round(load[i] * 10) / 10;

  // vehicle profile: sum = 30,000,000
  let veh = new Array(96).fill(0);
  for (let i = 0; i < 96; i++) {
    const s = i + 1;
    veh[i] = 0.16 + 0.95 * Math.exp(-(((s - 36) / 9) ** 2)) + 0.88 * Math.exp(-(((s - 76) / 10) ** 2)) + 0.22 * Math.exp(-(((s - 54) / 14) ** 2));
  }
  const vehSum = veh.reduce((a, b) => a + b, 0);
  veh = veh.map((v) => Math.round((v / vehSum) * VEHICLE_TOTAL));
  // make exact sum
  let diff = VEHICLE_TOTAL - veh.reduce((a, b) => a + b, 0);
  veh[76] += diff;
  // charging vehicles: sum = 200,000, shaped like morning + evening
  let chg = new Array(96).fill(0);
  for (let i = 0; i < 96; i++) chg[i] = 0.25 + 1.0 * Math.exp(-(((i + 1 - 36) / 9) ** 2)) + 0.85 * Math.exp(-(((i + 1 - 76) / 10) ** 2));
  const chgSum = chg.reduce((a, b) => a + b, 0);
  chg = chg.map((v) => Math.round((v / chgSum) * CHARGING_TOTAL));
  diff = CHARGING_TOTAL - chg.reduce((a, b) => a + b, 0);
  chg[76] += diff;

  const sumLoad = load.reduce((a, b) => a + b, 0);
  return {
    load, veh, chg,
    profLoad: load.map((v) => v / sumLoad),
    profVeh: veh.map((v) => v / VEHICLE_TOTAL),
    chgShare: chg.map((v) => v / CHARGING_TOTAL),
    sumLoad,
  };
}

// ---------------------------------------------------------------------------
// dataset
// ---------------------------------------------------------------------------
let _dataset = null;
export function getDataset() {
  if (!_dataset) _dataset = buildDataset();
  return _dataset;
}

function buildDataset() {
  const t0 = Date.now();
  const geo = buildGeometry();
  const { districts, streets, cells } = geo;
  const profile = buildCityProfiles();

  // ----- attractiveness field (multiple employment / urban centres) -----
  const centres = [
    [121.4737, 31.2304, 1.00, 0.085], // 人民广场
    [121.5050, 31.2400, 0.95, 0.055], // 陆家嘴
    [121.4370, 31.1950, 0.72, 0.045], // 徐家汇
    [121.5140, 31.3000, 0.68, 0.050], // 五角场
    [121.3300, 31.2000, 0.62, 0.065], // 虹桥
    [121.6000, 31.2000, 0.60, 0.055], // 张江
    [121.4900, 31.4000, 0.36, 0.050], // 宝山
    [121.2500, 31.3800, 0.40, 0.048], // 嘉定
    [121.2300, 31.0300, 0.38, 0.056], // 松江
    [121.1200, 31.1500, 0.32, 0.050], // 青浦
    [121.4700, 30.9200, 0.30, 0.050], // 奉贤
    [121.3400, 30.7400, 0.24, 0.045], // 金山
    [121.4000, 31.6300, 0.28, 0.050], // 崇明城桥
    [121.3800, 31.1100, 0.42, 0.060], // 闵行
    [121.7500, 31.0600, 0.26, 0.070], // 惠南
    [121.9000, 30.9000, 0.34, 0.045], // 临港
  ];
  const attrOf = (lon, lat) => {
    let a = 0.018;
    for (const [x, y, w, sig] of centres) a += w * Math.exp(-(((lon - x) ** 2 + ((lat - y) * 1.35) ** 2) / (2 * sig * sig)));
    return a;
  };

  const grids = cells.map((cell, idx) => {
    const a = attrOf(cell.lon, cell.lat);
    const u = hash(cell.c, cell.r, 1);
    const att = a * (0.72 + 0.56 * u);
    return {
      idx, c: cell.c, r: cell.r, id: `${cell.c}_${cell.r}`,
      lon: cell.lon, lat: cell.lat, xzq: cell.xzq,
      jd: cell.street.name, streetCode: cell.street.code,
      attr: a, att,
      pileCnt: 0, stationCnt: 0, capacity: 0, energy: 0, loadRate: null,
      dailyVeh: 0, avgDailyTraffic: 0, avgDailyCharging: 0, dailyCharging: 0,
      vehiclePileRatio: null, pileTypeCnt: 0,
    };
  });

  // ----- real district anchors (lead's probe of the live data, 2026-09-07) -----
  // Energies sum to 2,465,487 kWh; suburban 5 districts = 9.58% of piles, 0.42% of energy;
  // top load rates: 普陀 3.91%, 长宁 3.56%, 徐汇 3.36%; outer districts near 0.04–0.05%.
  const targetEnergy = {
    杨浦区: 392411, 浦东新区: 366102, 徐汇区: 344832, 普陀区: 307904, 静安区: 243160, 长宁区: 236047,
    虹口区: 173951, 黄浦区: 155781, 闵行区: 96377, 嘉定区: 82492, 宝山区: 56018,
    青浦区: 3135, 松江区: 2896, 奉贤区: 2300, 金山区: 1942, 崇明区: 139,
  };
  const fixedLR = { 普陀区: 0.0391, 长宁区: 0.0356, 徐汇区: 0.0336, 青浦区: 0.0005, 松江区: 0.00045, 奉贤区: 0.0004, 金山区: 0.0004, 崇明区: 0.0004 };
  const otherLR = { 杨浦区: 0.018, 浦东新区: 0.014, 静安区: 0.016, 虹口区: 0.014, 黄浦区: 0.014, 闵行区: 0.007, 嘉定区: 0.0055, 宝山区: 0.0045 };
  const capacityTarget = {};
  let fixedCapSum = 0;
  for (const [d, lr] of Object.entries(fixedLR)) { capacityTarget[d] = targetEnergy[d] / (lr * 24); fixedCapSum += capacityTarget[d]; }
  const otherNames = Object.keys(otherLR);
  const rawOther = otherNames.map((d) => targetEnergy[d] / (otherLR[d] * 24));
  const rawOtherSum = rawOther.reduce((a, b) => a + b, 0);
  const scaleOther = (CAP_TOTAL - fixedCapSum) / rawOtherSum;
  otherNames.forEach((d, i) => { capacityTarget[d] = rawOther[i] * scaleOther; });
  const capTargetsInt = allocate(CAP_TOTAL, districts.map((d) => capacityTarget[d.name] || 0), 0);
  const capTargetByD = new Map(districts.map((d, i) => [d.name, capTargetsInt[i]]));

  // ----- choose 5,000 pile grids: dense central districts + guaranteed footprint everywhere -----
  const scoreOf = (g) => g.att * (0.75 + 0.5 * hash(g.c, g.r, 2));
  const quota = { 崇明区: 160, 金山区: 100, 奉贤区: 160, 青浦区: 180, 松江区: 250, 嘉定区: 330, 宝山区: 330, 浦东新区: 1000, 闵行区: 420, 杨浦区: 238, 静安区: 146, 虹口区: 96, 普陀区: 220, 黄浦区: 79, 长宁区: 144, 徐汇区: 224 };
  const chosen = new Set();
  for (const d of districts) {
    const inD = grids.filter((g) => g.xzq === d.name).sort((a, b) => scoreOf(b) - scoreOf(a) || a.idx - b.idx);
    for (const g of inD.slice(0, quota[d.name] || 60)) chosen.add(g.idx);
  }
  const ranked = [...grids].sort((x, y) => scoreOf(y) - scoreOf(x) || x.idx - y.idx);
  for (const g of ranked) { if (chosen.size >= 5000) break; chosen.add(g.idx); }
  const pileGrids = grids.filter((g) => chosen.has(g.idx));

  // ----- stations (min 1 per pile grid, total 11,401) -----
  const wStations = pileGrids.map((g) => Math.pow(0.12 + g.att, 0.85) * (0.6 + 0.8 * hash(g.c, g.r, 4)));
  const stationAlloc = allocate(STATION_TOTAL, wStations, 1);
  pileGrids.forEach((g, i) => { g.stationCnt = stationAlloc[i]; });

  // ----- pile counts: suburban 5 districts hold 9.58% (5,432), urban 11 districts 51,276 -----
  const suburbanSet = new Set(['青浦区', '松江区', '奉贤区', '金山区', '崇明区']);
  const subPileFix = { 青浦区: 1450, 松江区: 1650, 奉贤区: 1000, 金山区: 800, 崇明区: 532 };
  const urbanNames = districts.map((d) => d.name).filter((d) => !suburbanSet.has(d));
  const urbanPileTotal = PILE_TOTAL - Object.values(subPileFix).reduce((a, b) => a + b, 0);
  const urbanCapSum = urbanNames.reduce((a, d) => a + capacityTarget[d], 0);
  const urbanPiles = allocate(urbanPileTotal, urbanNames.map((d) => capacityTarget[d] / urbanCapSum), 0);
  const pileTargetByD = { ...subPileFix };
  urbanNames.forEach((d, i) => { pileTargetByD[d] = urbanPiles[i]; });

  // ----- per district: piles, capacity, energy (anchored to probed district facts) -----
  for (const d of districts) {
    const pg = pileGrids.filter((g) => g.xzq === d.name);
    if (!pg.length) continue;
    const wp = pg.map((g) => (0.22 + g.att) * (0.65 + 0.7 * hash(g.c, g.r, 3)));
    const pa = allocate(pileTargetByD[d.name] || 1, wp, 1);
    pg.forEach((g, i) => { g.pileCnt = pa[i]; g.pileTypeCnt = Math.min(g.pileCnt, 1 + Math.floor(hash(g.c, g.r, 5) * 5)); });
    const wc = pg.map((g) => g.pileCnt * (0.6 + 0.8 * hash(g.c, g.r, 6)));
    const ca = allocate(capTargetByD.get(d.name) || 0, wc, 0);
    pg.forEach((g, i) => { g.capacity = ca[i]; });
    const te = targetEnergy[d.name];
    const we = pg.map((g) => (g.capacity > 0 && hash(g.c, g.r, 7) >= 0.026) ? g.capacity * (0.3 + 1.4 * hash(g.c, g.r, 8)) : 0);
    const ea = allocate(te, we, 0);
    pg.forEach((g, i) => { g.energy = ea[i]; g.loadRate = g.capacity > 0 ? g.energy / (g.capacity * 24) : null; });
  }

  // ----- traffic (all 28,110 grids) -----
  // Pile grids sit in populated places: give them a traffic floor so a zero-load pile grid
  // does not automatically saturate BOTH idle-score terms at 100 (keeps the top-5 distinct).
  const wVeh = grids.map((g) => (0.05 + Math.pow(g.attr, 0.5) + (chosen.has(g.idx) ? 0.28 : 0)) * (0.15 + 2.0 * hash(g.c, g.r, 9)));
  const vehAlloc = allocate(VEHICLE_TOTAL, wVeh, 0);
  grids.forEach((g, i) => {
    g.dailyVeh = vehAlloc[i];
    g.avgDailyTraffic = Math.round(g.dailyVeh * (0.91 + 0.18 * hash(g.c, g.r, 10)));
    const centrality = clamp(g.attr / 1.0, 0, 1.2);
    g.avgDailyCharging = Math.round(g.dailyVeh * (0.0024 + 0.0062 * centrality + 0.0085 * hash(g.c, g.r, 11)) * (0.8 + 0.4 * hash(g.c, g.r, 13)));
    g.dailyCharging = Math.round(g.avgDailyCharging * (0.92 + 0.16 * hash(g.c, g.r, 12)));
  });
  pileGrids.forEach((g) => { g.vehiclePileRatio = g.pileCnt > 0 ? g.dailyVeh / g.pileCnt : null; });

  // ----- scores (docs/data-model.md §1.5, exact formulas) -----
  const byNum = (arr, key) => arr.map((g) => g[key]).filter((v) => v != null && Number.isFinite(v)).sort((a, b) => a - b);
  const trafficSorted = byNum(grids, 'avgDailyTraffic');
  const chargingSorted = byNum(grids, 'avgDailyCharging');
  const capacitySorted = byNum(grids, 'capacity');
  const pileRateSorted = pileGrids.filter((g) => g.loadRate != null).map((g) => g.loadRate).sort((a, b) => a - b);
  const trafficP5 = percentile(trafficSorted, 0.05), trafficP99 = percentile(trafficSorted, 0.99);
  const trafficLowP5 = trafficP5, trafficLowP95 = percentile(trafficSorted, 0.95);
  const chargingP5 = percentile(chargingSorted, 0.05), chargingP99 = percentile(chargingSorted, 0.99);
  const capacityP99 = percentile(capacitySorted, 0.99);
  const loadP5 = percentile(pileRateSorted, 0.05), loadP95 = percentile(pileRateSorted, 0.95);
  for (const g of grids) {
    g.trafficNorm = clamp((g.avgDailyTraffic - trafficP5) / (trafficP99 - trafficP5), 0, 1);
    g.chargingNorm = clamp((g.avgDailyCharging - chargingP5) / (chargingP99 - chargingP5), 0, 1);
    g.shortageNorm = clamp(1 - g.capacity / capacityP99, 0, 1);
    g.demandScore = 100 * (0.6 * g.trafficNorm + 0.4 * g.chargingNorm);
    g.supplyScore = 100 * clamp(g.capacity / capacityP99, 0, 1);
    g.gapScore = 100 * (0.45 * g.trafficNorm + 0.25 * g.chargingNorm + 0.3 * g.shortageNorm);
  }
  for (const g of pileGrids) {
    g.lowUtilization = g.loadRate == null ? 0 : 1 - clamp((g.loadRate - loadP5) / (loadP95 - loadP5), 0, 1);
    g.lowTraffic = 1 - clamp((g.avgDailyTraffic - trafficLowP5) / (trafficLowP95 - trafficLowP5), 0, 1);
    g.idleScore = 100 * (0.7 * g.lowUtilization + 0.3 * g.lowTraffic);
  }
  const gapOrder = [...grids].sort((a, b) => b.gapScore - a.gapScore || b.avgDailyTraffic - a.avgDailyTraffic || a.id.localeCompare(b.id));
  gapOrder.forEach((g, i) => { g.gapRank = i + 1; });
  const idleOrder = [...pileGrids].sort((a, b) => b.idleScore - a.idleScore || (a.loadRate ?? 0) - (b.loadRate ?? 0) || a.id.localeCompare(b.id));
  idleOrder.forEach((g, i) => { g.idleRank = i + 1; });

  const gridById = new Map(grids.map((g) => [g.id, g]));

  // ----- aggregates (districts & streets) -----
  const streak = (key) => {
    const m = new Map();
    for (const g of grids) {
      const k = g[key];
      let a = m.get(k);
      if (!a) { a = { key: k, gridCnt: 0, pileCnt: 0, stationCnt: 0, capacity: 0, energy: 0, dailyVeh: 0, avgDailyTraffic: 0, avgDailyCharging: 0, dailyCharging: 0 }; m.set(k, a); }
      a.gridCnt++; a.pileCnt += g.pileCnt; a.stationCnt += g.stationCnt; a.capacity += g.capacity; a.energy += g.energy;
      a.dailyVeh += g.dailyVeh; a.avgDailyTraffic += g.avgDailyTraffic; a.avgDailyCharging += g.avgDailyCharging; a.dailyCharging += g.dailyCharging;
    }
    return m;
  };
  const distAgg = streak('xzq');
  const streetAgg = streak('jd');
  const streetMeta = new Map(streets.map((s) => [s.name, s]));
  const districtList = districts.map((d) => {
    const a = distAgg.get(d.name) || { gridCnt: 0, pileCnt: 0, stationCnt: 0, capacity: 0, energy: 0, dailyVeh: 0, avgDailyTraffic: 0, avgDailyCharging: 0, dailyCharging: 0 };
    return {
      name: d.name, xzq_name: d.name, ...a,
      streetCnt: streets.filter((s) => s.home === d.name).length,
      avgPower: a.energy / 24,
      loadRate: a.capacity > 0 ? a.energy / (a.capacity * 24) : null,
      vehiclePileRatio: a.pileCnt > 0 ? a.dailyVeh / a.pileCnt : null,
      peak: a.energy * (OBSERVED_PEAK / ENERGY_TOTAL),
    };
  });
  const streetList = streets.map((s) => {
    const a = streetAgg.get(s.name) || { gridCnt: 0, pileCnt: 0, stationCnt: 0, capacity: 0, energy: 0, dailyVeh: 0, avgDailyTraffic: 0, avgDailyCharging: 0, dailyCharging: 0 };
    return {
      name: s.name, code: s.code, xzq: s.home, ...a,
      loadRate: a.capacity > 0 ? a.energy / (a.capacity * 24) : null,
      vehiclePileRatio: a.pileCnt > 0 ? a.dailyVeh / a.pileCnt : null,
      peak: a.energy * (OBSERVED_PEAK / ENERGY_TOTAL),
    };
  }).filter((s) => s.gridCnt > 0);
  const districtByName = new Map(districtList.map((d) => [d.name, d]));
  const streetByName = new Map(streetList.map((s) => [s.name, s]));
  const streetByCode = new Map(streetList.map((s) => [s.code, s]));

  // ----- city-level slot helpers for grid frames -----
  const pileGridsBySlot = (slot) => {
    const fault = slot >= FAULT.start_slot && slot <= FAULT.end_slot;
    const missBase = fault ? 0.185 : 0.008;
    const out = [];
    for (const g of pileGrids) {
      if (hash(g.c, g.r, 999) < 0.004) continue; // day-offline pile grid
      if (hash(g.c, g.r, 1000 + slot) < missBase) continue; // slot missing
      out.push(g);
    }
    return out;
  };
  const slotCache = new Map();
  const getSlotPoints = (slot) => {
    if (slotCache.has(slot)) return slotCache.get(slot);
    const visit = pileGridsBySlot(slot);
    const i = slot - 1;
    const prof = profile.profLoad[i];
    const vprof = profile.profVeh[i];
    const load = new Map(), rate = new Map(), traffic = new Map();
    for (const g of visit) {
      const noise = 0.72 + 0.56 * hash(g.c, g.r, 2000 + slot);
      const l = g.energy * 4 * prof * noise;
      load.set(g.id, l);
      rate.set(g.id, l / g.capacity);
      traffic.set(g.id, g.dailyVeh * vprof * (0.78 + 0.44 * hash(g.c, g.r, 3000 + slot)));
    }
    const obj = { visit, load, rate, traffic };
    slotCache.set(slot, obj);
    return obj;
  };
  const slotVmaxCache = new Map();
  const getSlotVmax = (metric) => {
    if (slotVmaxCache.has(metric)) return slotVmaxCache.get(metric);
    const vals = [];
    for (let s = 1; s <= 96; s++) {
      const pts = getSlotPoints(s);
      const m = metric === 'charge_load' ? pts.load : metric === 'load_rate' ? pts.rate : pts.traffic;
      for (const v of m.values()) vals.push(v);
    }
    const vmax = p99Of(vals);
    slotVmaxCache.set(metric, vmax);
    return vmax;
  };

  // ----- static metrics catalog / definitions / formula texts -----
  const MAP_DAILY = [
    { key: 'energy', label: '日充电量', unit: 'kWh' },
    { key: 'load_rate', label: '平均负载率', unit: '%' },
    { key: 'pile_cnt', label: '桩数', unit: '根' },
    { key: 'vehicle_pile_ratio', label: '车桩比', unit: '辆/根' },
    { key: 'traffic', label: '日均车流', unit: '辆/日' },
  ];
  const MAP_SLOT = [
    { key: 'charge_load', label: '充电负荷', unit: 'kW' },
    { key: 'load_rate', label: '负载率', unit: '%' },
    { key: 'traffic', label: '车流', unit: '辆' },
  ];
  const DISTRICT_METRICS = [
    { key: 'energy', label: '日充电量', unit: 'kWh' },
    { key: 'avg_power', label: '日均功率', unit: 'kW' },
    { key: 'load_rate', label: '平均负载率', unit: '%' },
    { key: 'piles', label: '桩数', unit: '根' },
    { key: 'vehicle_pile_ratio', label: '车桩比', unit: '辆/根' },
  ];
  const STREET_METRICS = [
    { key: 'energy', label: '日充电量', unit: 'kWh' },
    { key: 'peak_load', label: '峰值负荷', unit: 'kW' },
    { key: 'pile_cnt', label: '桩数', unit: '根' },
    { key: 'vehicle_count', label: '车次', unit: '辆/日' },
  ];
  const FORMAT_OF = {
    energy: 'energy', load_rate: 'rate', pile_cnt: 'count', vehicle_pile_ratio: 'ratio', traffic: 'traffic',
    charge_load: 'power', avg_power: 'power', piles: 'count', peak_load: 'power', vehicle_count: 'traffic',
  };
  const DECIMALS_OF = { energy: 0, load_rate: 4, pile_cnt: 0, vehicle_pile_ratio: 1, traffic: 0, charge_load: 1, avg_power: 0, piles: 0, peak_load: 1, vehicle_count: 0 };

  const definitions = {
    kpi: {
      title: 'KPI 口径',
      formula: '陆域网格=COUNT(dim_grid)；有桩网格=COUNT(DISTINCT dim_pile_info.grid_id)；充电站=COUNT(DISTINCT station_id)；充电桩=COUNT(pile_id)；装机容量=SUM(rated_power_kw)；日充电量=Σ(charge_load)×0.25h；日均负载率=日充电量/(全量装机容量×24h)；正常口径=status=\'正常\'',
      source: 'cpw_dim.dim_grid; cpw_dim.dim_pile_info; cpw_dim.dim_station_info; cpw_app.ads_kpi; cpw_ods.power_15min',
      note: 'KPI 主值取全量口径，副行同时声明正常口径，两者不混用；卡片值来自 cpw_app.ads_kpi 最新 dt 行，点击卡片可查看该指标单独注册的公式、来源表与说明。',
    },
    district_rank: {
      title: '16 区排名',
      formula: '按区聚合：日充电量=Σ(charge_load)×0.25；日均功率=日充电量/24；平均负载率=日充电量/(区全量装机容量×24)；桩数=Σ桩数；车桩比=日车流/桩数',
      source: 'cpw_app.ads_district_daily; cpw_dim.dim_district; cpw_dim.dim_grid; cpw_app.ads_city_15min',
      note: '16 个区按当前指标降序全量展示；前三名用同一强调色相、递减不透明度高亮，不使用彩虹色；点击区名联动地图高亮、右侧街道 Top10、底部曲线与详情浮层；郊区 5 区为青浦、松江、奉贤、金山、崇明。',
    },
    pile_types: {
      title: '桩型结构',
      formula: '数量占比 = 该桩型桩数 / Σ全部桩数(56,708)；容量占比 = 该桩型 Σ(rated_power_kw) / 全量装机容量(7,176,144 kW)；按额定功率档升序：ac 7kW → dc_30/v2g_30 30kW → … → dc_1k 1000kW',
      source: 'cpw_app.ads_pile_type_stats; cpw_dim.dim_pile_info; cpw_dim.dim_pile_type',
      note: '12 种桩型归为 ac / dc / v2g / 不限档 4 组，组内按额定功率档排序；数量与容量两条 100% 堆叠条并排比较，悬停每一段可读该桩型的桩数、数量占比、容量与容量占比；容量占比按全量桩额定功率之和，不使用正常口径。',
    },
    supply_structure: {
      title: '供给侧结构',
      formula: '份额 = 该维度项桩数 / 56,708；极差 = 最大份额 − 最小份额（百分点）；三组均以等宽 100% 分段条呈现，条宽即份额',
      source: 'cpw_app.ads_supply_structure; cpw_dim.dim_pile_info; cpw_dim.dim_operator',
      note: '三组实际分布都很接近：运营商 6 家份额 16.53%–16.77%（极差 0.24pp）；投运年份 2019–2026 年份额 11.68%–15.20%（极差 3.52pp）；正常桩占 96.96%。不采用柱高或截断轴夸大差异；运营商为无序类别用分类色，年份为有序变量用同色系明度阶梯，桩状态用语义色。',
    },
    map: {
      title: '空间一张图',
      formula: '全天 slot=0：ads_grid_snapshot 全量 28,110 格；分时 slot=1..96：ads_grid_15min 的 5,000 个有桩网格。颜色映射 t = sqrt(min(raw, vmax) / vmax)，vmax = 当前指标 p99 稳健上限；区划聚合模式先按区求和/求均值，再以区级 p99 映射。车桩比=日车流/桩数；区级负载率=Σ电量/(Σ容量×24)。',
      source: 'cpw_app.ads_grid_snapshot; cpw_app.ads_grid_15min; cpw_dim.dim_grid; cpw_dim.dim_district; HBase cpw:grid_latest',
      note: '全屏只用一条顺序色带（越暖越强）；0 是有效值，用最低色阶显示（例如无桩网格的日充电量为 0）；无桩网格的负载率、车桩比无定义，不放进 points、不参与着色，也不是数据缺失；分时缺测网格同样不计入着色；超出 vmax 的值钳至最深色；分时播放全 96 帧共用同一 vmax，图例刻度不随帧变化；切换指标/时段仅合并 series 与 visualMap，保留 geo 缩放。',
    },
    street_top: {
      title: '街道 Top10',
      formula: '按当前指标在街道中降序取前 10（同分按 street_code 升序）；指定行政区时仅该区街道参与排序；日充电量=Σ(charge_load)×0.25；峰值负荷=max_slot Σ(charge_load)；车次=Σ(num_vehicle)；桩数=Σ桩数',
      source: 'cpw_app.ads_street_daily; cpw_dim.dim_street; cpw_app.ads_street_15min; HBase cpw:street_15min',
      note: '226 个街道/镇；点击条形下钻：底部 96 点曲线切换为该街道（优先 HBase cpw:street_15min，不可用回落 cpw_app.ads_street_15min），地图与详情联动到所属行政区；点击区排名/区划后可只看出该区 Top10。',
    },
    supply_demand: {
      title: '供需匹配',
      formula: '缺口分 gap_score = 100×(0.45×traffic_norm + 0.25×charging_norm + 0.30×shortage_norm)；闲置分 idle_score = 100×(0.70×low_utilization + 0.30×low_traffic)。潜在需求：pile_cnt=0，按 gap_score 降序；设施闲置：pile_cnt>0，按 idle_score 降序。',
      source: 'cpw_app.ads_grid_snapshot; cpw_dim.dim_grid; cpw_dim.dim_pile_info',
      note: '榜单底层对全部 28,110 个网格评分（潜在需求候选池 23,110 个无桩网格，设施闲置候选池 5,000 个有桩网格）；点击「评分口径与权重」可展开完整公式、权重与归一化方式；评分是规划筛查信号，不等同于建站可行性结论。',
    },
    quality: {
      title: '数据质量与口径',
      formula: '缺测率 = 1 − 实际观测行数 / 应到行数；故障窗口 = 09-07 slot 69–80（17:00–19:45）；峰值低估 = (前 4 个工作日峰值均值 − 09-07 峰值) / 前 4 个工作日峰值均值；对账 = charge_load 与 Σ桩侧功率按 (grid_id, dt, slot) 配对；夜间光伏 = 22:00–06:00 pv_gen>0 的行数',
      source: 'cpw_ods.vehicle_15min; cpw_ods.pile_15min; cpw_ods.power_15min; cpw_app.ads_data_quality; cpw_app.ads_daily_trend',
      note: '09-07 实测：网侧缺测 3.41%、桩侧缺测 4.50%、车侧缺测 6.32%；故障窗口桩侧缺测 18.24%–18.62%、网侧缺测 16.78%–17.02%；观测峰值 204,550.6 kW 较 09-01..09-04 均值 242,283.4 kW 低估 15.57%。缺测不插补、不平滑；点击「完整口径与对账」查看三侧缺测、故障窗口、对账与来源表。',
    },
    intraday: {
      title: '日内 96 点曲线',
      formula: '充电负荷 = Σ(charge_load)（kW，15 分钟瞬时功率）；车辆数 = Σ(num_vehicle)（辆/时段）；日充电量 = Σ(charge_load)×0.25h。市/区/街道三级同构。',
      source: 'cpw_app.ads_city_15min; cpw_app.ads_district_15min; HBase cpw:street_15min; cpw_app.ads_street_15min',
      note: '左轴充电负荷（kW）、右轴车辆数（辆），量纲不同才使用双轴；故障窗口 slot 69–80（17:00–19:45）用 markArea 标注且不平滑；地图点选/区排名→区曲线，街道 Top10→街道曲线，形成空间→街道→曲线的三级联动；当前时点用游标标注。',
    },
    weekly: {
      title: '7 日趋势',
      formula: '柱 = 日充电量 Σ(charge_load)×0.25（kWh，左轴）；线 = 日峰值负荷 max_slot Σ(charge_load)（kW，右轴）；周末 = 09-05/06，故障日 = 09-07（is_fault_day）。',
      source: 'cpw_app.ads_daily_trend; cpw_app.ads_city_15min; cpw_ods.power_15min',
      note: '柱状用于离散的“日”；日充电量与峰值负荷量纲不同，分别使用左右轴且均从 0 开始；工作日、周末、故障日以不同颜色区分并在横轴标注；09-07 晚高峰受平台采集故障窗口影响，观测峰值较前 4 个工作日均值低估 15.57%，未做插补。',
    },
    forecast: {
      title: '负荷预测',
      formula: 'pred = Σ w_d × load_{g,d,slot} / Σ w_d（工作日 09-01..09-04，按日距由近到远权重 0.35/0.25/0.25/0.15）；WAPE = Σ|pred−actual| / Σactual；MAE = mean|pred−actual|；RMSE = sqrt(mean((pred−actual)²))；误差带 = pred ± 1.28 × 城市级残差 RMSE；基线 = 前一日(09-06)同时段负荷。',
      source: 'cpw_app.ads_forecast; cpw_app.ads_grid_15min; cpw_app.ads_city_15min',
      note: '预测只使用 09-07 之前的信息，不对故障日做校正；实际、预测同为 kW，使用同一 Y 轴（从 0 开始），误差带仅为误差诊断带而非概率置信区间；指标在 5,000 有桩网格 × 96 时段的匹配样本上计算，基线指标与模型在同一批样本上对比；故障窗口内预测高于实际，是采集缺测造成的观测缺口，不是模型修正。',
    },
  };

  const formula = {
    version: '1.0',
    universe: '2026-09-07 全部 28,110 个网格',
    gap_score: {
      name: '缺口分',
      expression: 'gap_score = 100 × (0.45 × traffic_norm + 0.25 × charging_norm + 0.30 × shortage_norm)',
      weights: { traffic_norm: 0.45, charging_norm: 0.25, shortage_norm: 0.30 },
      normalization: {
        traffic_norm: 'clip((avg_daily_traffic - P5)/(P99 - P5), 0, 1)，P5/P99 取全部 28,110 网格',
        charging_norm: 'clip((avg_daily_charging_vehicles - P5)/(P99 - P5), 0, 1)，P5/P99 取全部 28,110 网格',
        shortage_norm: 'clip(1 - capacity_kw/P99(capacity_kw), 0, 1)，P99 取全部 28,110 网格；无桩网格 capacity=0 → 1',
      },
    },
    idle_score: {
      name: '闲置分',
      expression: 'idle_score = 100 × (0.70 × low_utilization + 0.30 × low_traffic)',
      weights: { low_utilization: 0.70, low_traffic: 0.30 },
      normalization: {
        low_utilization: '1 - clip((load_rate - P5)/(P95 - P5), 0, 1)，P5/P95 取 5,000 个有桩网格',
        low_traffic: '1 - clip((avg_daily_traffic - P5)/(P95 - P5), 0, 1)，P5/P95 取全部 28,110 网格',
      },
    },
    direction_rules: {
      potential: 'pile_cnt = 0；按 gap_score 降序；同分按 avg_daily_traffic 降序',
      idle: 'pile_cnt > 0；按 idle_score 降序；同分按 load_rate 升序',
    },
    notes: [
      'P5/P95/P99 采样本数据集线性插值分位数；评分是规划筛查信号，不等同于建站可行性结论。',
      '缺测行不插补进观测电量；缺口分使用 7 天日均车流以降低单日故障影响。',
    ],
  };

  // ----- builders -----------------------------------------------------------
  const validDt = (dt) => (dt == null || dt === '' ? LATEST_DT : DATES.includes(dt) ? dt : null);

  function kpisPayload(dt) {
    const d = dt || LATEST_DT;
    const e = d === LATEST_DT ? ENERGY_TOTAL : DAILY_ENERGY[DATES.indexOf(d)];
    const peak = d === LATEST_DT ? OBSERVED_PEAK : DAILY_PEAK[DATES.indexOf(d)];
    const lr = e / (CAP_TOTAL * 24);
    const defs = {
      land_grids: { formula: 'COUNT(*)', source: 'cpw_dim.dim_grid', note: '上海陆域 500m 网格中心点总数；覆盖 16 个行政区、226 个街道/镇；占 214×264 候选网格的 49.76%。' },
      pile_grids: { formula: 'COUNT(DISTINCT grid_id) FROM cpw_dim.dim_pile_info', source: 'cpw_dim.dim_pile_info; cpw_dim.dim_grid', note: '至少含 1 根充电桩的网格数 5,000；占陆域网格 5,000/28,110 = 17.79%；分时地图只在这 5,000 个有桩网格上着色。' },
      stations: { formula: 'COUNT(DISTINCT station_id)；V2G 站 = COUNT(DISTINCT CASE WHEN v2g_capable=1 THEN station_id END)', source: 'cpw_dim.dim_station_info', note: '充电站按 station_id 去重；V2G 站指具备 V2G 能力的站 3,995 座。' },
      piles: { formula: '全量 = COUNT(pile_id)；正常 = COUNT(CASE WHEN status=\'正常\' THEN 1 END)', source: 'cpw_dim.dim_pile_info', note: '主值取全量 56,708 根；正常口径 54,987 根，占 96.96%；2.91% 为非正常状态（检修/离线/故障），未剔除。' },
      capacity: { formula: '全量 = SUM(rated_power_kw)；正常 = SUM(CASE WHEN status=\'正常\' THEN rated_power_kw END)', source: 'cpw_dim.dim_pile_info', note: '装机容量为全量桩额定功率之和 7,176,144 kW（717.6 万 kW）；正常口径 6,972,965 kW（697.3 万 kW），差 2.83%；日均负载率分母使用全量装机容量。' },
      daily_energy: { formula: '日充电量 = Σ(charge_load) × 0.25 h', source: 'cpw_ods.power_15min; cpw_app.ads_city_15min; cpw_app.ads_kpi', note: 'charge_load 为 15 分钟瞬时功率（kW），×0.25h 得 kWh；不插补缺测；09-07 包含 slot 69–80 采集故障，观测值偏低。' },
      avg_load_rate: { formula: '日均负载率 = 日充电量 / (全量装机容量 × 24h)', source: 'cpw_app.ads_kpi; cpw_dim.dim_pile_info', note: '全量装机口径：2,465,487 / (7,176,144×24) = 1.43%；峰值 2.85% = 09-07 最大时段负荷 204,550.6 kW / 全量装机容量；分母不使用正常口径。' },
      streets: { formula: 'COUNT(DISTINCT street_code)', source: 'cpw_dim.dim_street; cpw_dim.dim_grid', note: '226 个街道/镇，隶属 16 个行政区；street_code 按 (xzq_name, street) 升序生成 S001…S226，跨表一致。' },
    };
    const items = [
      { key: 'land_grids', label: '陆域网格', value: 28110, display: '28,110', unit: '格', sub: '16 区 · 226 街道', tone: 'default', definition: defs.land_grids },
      { key: 'pile_grids', label: '有桩网格', value: 5000, display: '5,000', unit: '格', sub: '占陆域网格 17.79%', tone: 'default', definition: defs.pile_grids },
      { key: 'stations', label: '充电站', value: STATION_TOTAL, display: n(STATION_TOTAL), unit: '座', sub: `V2G 站 ${n(V2G_STATIONS)} 座`, tone: 'default', definition: defs.stations },
      { key: 'piles', label: '充电桩', value: PILE_TOTAL, display: n(PILE_TOTAL), unit: '根', sub: `正常 ${n(PILE_NORMAL)} 根 · 96.96%`, tone: 'default', definition: defs.piles },
      { key: 'capacity', label: '装机容量', value: CAP_TOTAL, display: `${(CAP_TOTAL / 1e4).toFixed(1)} 万`, unit: 'kW', sub: `全量口径 · 正常 ${(CAP_NORMAL / 1e4).toFixed(1)} 万 kW`, tone: 'default', definition: defs.capacity },
      { key: 'daily_energy', label: '日充电量', value: e, display: `${(e / 1e4).toFixed(1)} 万`, unit: 'kWh', sub: `${d} · 96 时段积分`, tone: 'default', definition: defs.daily_energy },
      { key: 'avg_load_rate', label: '日均负载率', value: round(lr, 8), display: pct(lr, 2), unit: '%', sub: `全量装机口径 · 峰值 ${pct(peak / CAP_TOTAL, 2)}`, tone: 'warn', definition: defs.avg_load_rate },
      { key: 'streets', label: '街道/镇', value: streets.length, display: String(streets.length), unit: '个', sub: '16 个行政区', tone: 'default', definition: defs.streets },
    ];
    return { dt: d, items };
  }

  function trendsDaily() {
    const items = DATES.map((dt, i) => {
      const isWeekend = i >= 4 && i <= 5;
      const vehicleCount = [30000000, 30180000, 29860000, 30120000, 25600000, 24800000, 27000000][i];
      return {
        dt, weekday: WEEKDAY[dt], is_weekend: isWeekend, is_fault_day: i === 6,
        energy_kwh: DAILY_ENERGY[i], peak_load_kw: DAILY_PEAK[i], avg_load_kw: round(DAILY_ENERGY[i] / 24, 1),
        load_rate: round(DAILY_ENERGY[i] / (CAP_TOTAL * 24), 6),
        vehicle_count: vehicleCount, charging_vehicle_count: [200000, 201500, 198800, 200600, 184000, 178000, 192000][i],
        missing_rate: [0.0062, 0.0058, 0.0066, 0.0061, 0.0088, 0.0094, MISS_RATE.power][i],
      };
    });
    return { dt: LATEST_DT, items };
  }

  function buildLoadCurveFor(dt, targetEnergy, targetPeak) {
    // base observed 09-07 curve scaled to another day's probed energy / peak
    const sumTarget = targetEnergy / 0.25;
    const base = profile.load;
    const out = base.map((v, i) => {
      if (i === 68) return targetPeak;
      return v;
    });
    const otherSum = out.reduce((a, v, i) => a + (i === 68 ? 0 : v), 0);
    const scale = (sumTarget - targetPeak) / otherSum;
    for (let i = 0; i < 96; i++) if (i !== 68) out[i] = Math.round(out[i] * scale * 10) / 10;
    return out;
  }

  function intradayPayload(scope, id, dt) {
    const d = dt || LATEST_DT;
    const faultOn = d === LATEST_DT;
    let label = '全市'; let energy = ENERGY_TOTAL; let peak = OBSERVED_PEAK; let vehTotal = VEHICLE_TOTAL; let chgTotal = CHARGING_TOTAL; let seed = 11; let source;
    let scopeObj = { type: 'city', id: null, label: '全市' };
    if (scope === 'city' && d !== LATEST_DT) {
      const idx = DATES.indexOf(d);
      energy = DAILY_ENERGY[idx]; peak = DAILY_PEAK[idx];
    }
    if (scope === 'district') {
      const dd = districtByName.get(id);
      if (!dd) return { error: [404, `未找到区：${id}`] };
      label = dd.name; scopeObj = { type: 'district', id: dd.name, label: dd.name };
      const ratio = d === LATEST_DT ? 1 : DAILY_ENERGY[DATES.indexOf(d)] / ENERGY_TOTAL;
      energy = Math.round(dd.energy * ratio); peak = dd.peak * (d === LATEST_DT ? 1 : DAILY_PEAK[DATES.indexOf(d)] / OBSERVED_PEAK);
      vehTotal = Math.round(dd.dailyVeh * ratio); chgTotal = Math.round(dd.dailyCharging * ratio); seed = 100 + dd.name.length * 7;
      source = 'mysql';
    } else if (scope === 'street') {
      const ss = streetByCode.get(id) || streetByName.get(id);
      if (!ss) return { error: [404, `未找到街道：${id}`] };
      label = ss.name; scopeObj = { type: 'street', id: ss.code, label: ss.name };
      const ratio = d === LATEST_DT ? 1 : DAILY_ENERGY[DATES.indexOf(d)] / ENERGY_TOTAL;
      energy = Math.round(ss.energy * ratio); peak = ss.peak * (d === LATEST_DT ? 1 : DAILY_PEAK[DATES.indexOf(d)] / OBSERVED_PEAK);
      vehTotal = Math.round(ss.dailyVeh * ratio); chgTotal = Math.round(ss.dailyCharging * ratio); seed = 500 + ss.code.charCodeAt(3) * 3 + ss.name.length;
      source = 'hbase';
    } else if (scope !== 'city' || id) {
      return { error: [422, '非法 scope 或 id'] };
    }
    // city: probed curve for latest dt; for other dts scale to that day's energy & peak
    let baseLoad = d === LATEST_DT ? profile.load : buildLoadCurveFor(d, energy, peak);
    // district/street: shape × energy share × deterministic noise; renormalise to target energy & peak
    let load = baseLoad;
    let veh = profile.veh;
    let chg = profile.chg;
    if (scope === 'district' || scope === 'street') {
      const eShare = energy / ENERGY_TOTAL;
      const vShare = vehTotal / VEHICLE_TOTAL;
      const cShare = chgTotal / CHARGING_TOTAL;
      const rawLoad = profile.load.map((v, i) => v * eShare * (0.86 + 0.28 * hash(seed, i, 5)));
      const sumTarget = energy / 0.25;
      const sumRaw = rawLoad.reduce((a, b) => a + b, 0) || 1;
      load = rawLoad.map((v) => Math.round((v * sumTarget / sumRaw) * 10) / 10);
      const rawVeh = profile.veh.map((v, i) => v * vShare * (0.85 + 0.3 * hash(seed, i, 6)));
      const sumV = rawVeh.reduce((a, b) => a + b, 0) || 1;
      veh = rawVeh.map((v) => Math.round(v * vehTotal / sumV));
      const rawChg = profile.chg.map((v, i) => v * cShare * (0.85 + 0.3 * hash(seed, i, 7)));
      const sumC = rawChg.reduce((a, b) => a + b, 0) || 1;
      chg = rawChg.map((v) => Math.round(v * chgTotal / sumC));
      peak = Math.max(...load);
    }
    const slots = [];
    let peakSlot = 1;
    for (let i = 0; i < 96; i++) {
      const s = i + 1;
      const isFault = faultOn && s >= FAULT.start_slot && s <= FAULT.end_slot;
      // pv bell 06:00–18:15, 0 at night
      let pv = 0;
      if (s >= 25 && s <= 73) pv = 9000 * Math.sin(((s - 25) / 48) * Math.PI) * (0.8 + 0.4 * hash(s, 3, 9));
      // station load is always >= charge load
      const station = load[i] * (1.42 + 0.08 * hash(s, 8, 2));
      slots.push({
        slot: s, time: slotTime(s), time_end: slotTimeEnd(s),
        charge_load_kw: round(load[i], 1), vehicle_count: veh[i], charging_vehicle_count: chg[i],
        station_load_kw: round(station, 1), pv_gen_kw: round(pv, 1), is_fault_window: isFault,
      });
      if (load[i] > slots[peakSlot - 1].charge_load_kw) peakSlot = s;
    }
    const sumV = veh.reduce((a, b) => a + b, 0);
    const sumC = chg.reduce((a, b) => a + b, 0);
    const out = {
      scope: scopeObj, dt: d,
      fault_window: { ...FAULT },
      slots,
      summary: { energy_kwh: Math.round(load.reduce((a, b) => a + b, 0) * 0.25), peak_load_kw: slots[peakSlot - 1].charge_load_kw, peak_slot: peakSlot, vehicle_count: sumV, charging_vehicle_count: sumC },
    };
    if (scope === 'street') out.source = 'hbase';
    return out;
  }

  function rankingPayload(metric, dt) {
    const d = dt || LATEST_DT;
    const meta = DISTRICT_METRICS.find((m) => m.key === metric);
    if (!meta) return { error: [422, `非法 metric：${metric}`] };
    const factor = d === LATEST_DT ? 1 : DAILY_ENERGY[DATES.indexOf(d)] / ENERGY_TOTAL;
    const valOf = (dd) => {
      switch (metric) {
        case 'energy': return dd.energy * factor;
        case 'avg_power': return (dd.energy * factor) / 24;
        case 'load_rate': return dd.energy * factor / (dd.capacity * 24);
        case 'piles': return dd.pileCnt;
        case 'vehicle_pile_ratio': return dd.vehiclePileRatio;
        default: return 0;
      }
    };
    const totalVal = districtList.reduce((a, dd) => a + (metric === 'piles' ? dd.pileCnt : metric === 'energy' ? dd.energy * factor : metric === 'avg_power' ? dd.energy * factor / 24 : 0), 0);
    const items = districtList.map((dd) => ({ dd, value: valOf(dd) }))
      .sort((a, b) => (b.value ?? -Infinity) - (a.value ?? -Infinity) || a.dd.name.localeCompare(b.dd.name, 'zh-Hans-CN'))
      .map(({ dd, value }, i) => ({
        rank: i + 1, name: dd.name, value: value == null ? null : round(value, metric === 'piles' ? 0 : metric === 'load_rate' ? 6 : 1),
        display: value == null ? '—' : fmtMetric(FORMAT_OF[metric], value, metric === 'energy' || metric === 'load_rate' ? '' : metric === 'avg_power' ? 'kW' : metric === 'piles' ? '根' : '辆/根'),
        share: ['energy', 'avg_power', 'piles'].includes(metric) && value != null ? round(value / totalVal, 4) : null,
        xzq_name: dd.name, grid_cnt: dd.gridCnt, pile_cnt: dd.pileCnt, capacity_kw: round(dd.capacity, 1),
        energy_kwh: round(dd.energy * factor, 1), avg_power_kw: round(dd.energy * factor / 24, 1),
        load_rate: round(dd.energy * factor / (dd.capacity * 24), 6) ?? null,
        vehicle_pile_ratio: round(dd.vehiclePileRatio, 1) ?? null,
        vehicle_count: dd.dailyVeh, is_top3: i < 3,
      }));
    const suburban = ['青浦区', '松江区', '奉贤区', '金山区', '崇明区'];
    const subE = districtList.filter((d2) => suburban.includes(d2.name)).reduce((a, b) => a + b.energy, 0);
    const subP = districtList.filter((d2) => suburban.includes(d2.name)).reduce((a, b) => a + b.pileCnt, 0);
    return {
      dt: d, metric: meta, items,
      summary: {
        suburban_areas: suburban,
        suburban_energy_share: round(subE / ENERGY_TOTAL, 4), suburban_pile_share: round(subP / PILE_TOTAL, 4),
        total_energy_kwh: ENERGY_TOTAL, total_piles: PILE_TOTAL,
      },
    };
  }

  function districtDetail(name, dt) {
    const dd = districtByName.get(name);
    if (!dd) return { error: [404, `未找到区：${name}`] };
    const d = dt || LATEST_DT;
    const factor = d === LATEST_DT ? 1 : DAILY_ENERGY[DATES.indexOf(d)] / ENERGY_TOTAL;
    return {
      name: dd.name, dt: d, grid_cnt: dd.gridCnt, street_cnt: dd.streetCnt, pile_cnt: dd.pileCnt, station_cnt: dd.stationCnt,
      capacity_kw: round(dd.capacity, 1), energy_kwh: round(dd.energy * factor, 1), avg_power_kw: round(dd.energy * factor / 24, 1),
      load_rate: round(dd.energy * factor / (dd.capacity * 24), 6), vehicle_count: dd.dailyVeh,
      avg_daily_traffic: round(dd.avgDailyTraffic, 1), vehicle_pile_ratio: round(dd.vehiclePileRatio, 1),
      sources: ['cpw_app.ads_district_daily', 'cpw_dim.dim_street', 'cpw_dim.dim_grid'],
    };
  }

  function pileTypesPayload() {
    // counts sum 56,708; capacities sum 7,176,144; ac & dc_480 match the probe/spec callouts
    const rows = [
      ['ac', 'ac', 'ac', 7, 1, 23755, 166285],
      ['dc_30', 'dc_30', 'dc', 30, 2, 5200, 156000],
      ['v2g_30', 'v2g_30', 'v2g', 30, 3, 800, 24000],
      ['dc_60', 'dc_60', 'dc', 60, 4, 9795, 550800],
      ['v2g_60', 'v2g_60', 'v2g', 60, 5, 1000, 60000],
      ['dc_120', 'dc_120', 'dc', 120, 6, 6300, 756000],
      ['v2g_120', 'v2g_120', 'v2g', 120, 7, 700, 84000],
      ['v2g_inf', 'v2g_inf', 'unlimited', 150, 8, 280, 42000],
      ['dc_250', 'dc_250', 'dc', 250, 9, 1900, 475000],
      ['dc_480', 'dc_480', 'dc', 480, 10, 3686, 1772508],
      ['dc_inf', 'dc_inf', 'dc', 600, 11, 300, 180000],
      ['dc_1k', 'dc_1k', 'dc', 1000, 12, 2992, 2872651],
    ];
    const items = rows.map(([type, label, group, rated, sort, count, cap]) => ({
      type, label, group, rated_power_kw: rated, sort_order: sort,
      pile_count: count, pile_share: round(count / PILE_TOTAL, 4),
      capacity_kw: cap, capacity_share: round(cap / CAP_TOTAL, 4),
    }));
    const groups = [
      { key: 'ac', label: '交流 AC', types: ['ac'] },
      { key: 'dc', label: '直流 DC', types: ['dc_30', 'dc_60', 'dc_120', 'dc_250', 'dc_480', 'dc_1k'] },
      { key: 'v2g', label: 'V2G', types: ['v2g_30', 'v2g_60', 'v2g_120'] },
      { key: 'unlimited', label: '不限档', types: ['v2g_inf', 'dc_inf'] },
    ].map((g) => {
      const its = items.filter((it) => it.group === g.key);
      const cnt = its.reduce((a, b) => a + b.pile_count, 0);
      const cap = its.reduce((a, b) => a + b.capacity_kw, 0);
      return { ...g, pile_count: cnt, pile_share: round(cnt / PILE_TOTAL, 4), capacity_kw: cap, capacity_share: round(cap / CAP_TOTAL, 4) };
    });
    const callouts = ['ac', 'dc_480'].map((t) => {
      const it = items.find((x) => x.type === t);
      return { type: t, label: t, pile_share: it.pile_share, capacity_share: it.capacity_share };
    });
    return { total_piles: PILE_TOTAL, total_capacity_kw: CAP_TOTAL, groups, items, callouts };
  }

  function supplyStructurePayload() {
    const ops = [
      ['国网电动', 9510], ['特来电', 9500], ['星星充电', 9470], ['云快充', 9430], ['小桔充电', 9424], ['蔚来的', 9374],
    ].map(([name, count]) => ({ name, pile_count: count, share: round(count / PILE_TOTAL, 4) }));
    const yrs = [
      [2019, 6624], [2020, 6700], [2021, 6750], [2022, 6861], [2023, 6900], [2024, 6950], [2025, 7303], [2026, 8620],
    ].map(([year, count]) => ({ year, pile_count: count, share: round(count / PILE_TOTAL, 4) }));
    const sts = [['正常', 54987], ['检修', 850], ['离线', 600], ['故障', 271]].map(([status, count]) => ({ status, pile_count: count, share: round(count / PILE_TOTAL, 4) }));
    const opShares = ops.map((o) => o.share), yrShares = yrs.map((y) => y.share);
    return {
      operators: ops, years: yrs, statuses: sts,
      summary: {
        operator_min_share: Math.min(...opShares), operator_max_share: Math.max(...opShares),
        operator_range_pp: round((Math.max(...opShares) - Math.min(...opShares)) * 100, 2),
        year_min_share: Math.min(...yrShares), year_max_share: Math.max(...yrShares),
        year_range_pct: round((Math.max(...yrShares) - Math.min(...yrShares)) * 100, 2),
        normal_share: 0.9696,
      },
    };
  }

  // map frames ---------------------------------------------------------------
  function frameMetric(r, universe) {
    return {
      key: r.key, label: r.label, unit: r.unit || '', format: FORMAT_OF[r.key], vmax: r.vmax, scale: 'sqrt', decimals: DECIMALS_OF[r.key],
      zero_count: r.zero_count, undefined_count: r.undefined, universe,
    };
  }

  function mapGridPayload(metric, slot, dt) {
    const d = dt || LATEST_DT;
    const fault = slot >= FAULT.start_slot && slot <= FAULT.end_slot;
    if (slot === 0) {
      const meta = MAP_DAILY.find((m) => m.key === metric);
      if (!meta) return { error: [422, `slot=0 不支持 metric=${metric}`] };
      const factor = d === LATEST_DT ? 1 : DAILY_ENERGY[DATES.indexOf(d)] / ENERGY_TOTAL;
      const pts = []; let zero = 0, undef = 0, colored = 0;
      const rawVals = new Array(grids.length);
      const defined = new Array(grids.length);
      for (let i = 0; i < grids.length; i++) {
        const g = grids[i]; let raw = null;
        if (metric === 'energy') raw = g.energy * factor;
        else if (metric === 'load_rate') raw = g.capacity > 0 ? (g.energy * factor) / (g.capacity * 24) : null;
        else if (metric === 'pile_cnt') raw = g.pileCnt;
        else if (metric === 'vehicle_pile_ratio') raw = g.pileCnt > 0 ? g.dailyVeh / g.pileCnt : null;
        else if (metric === 'traffic') raw = g.avgDailyTraffic;
        if (raw == null) { undef++; continue; }
        defined[i] = true; rawVals[i] = raw;
      }
      const vmax = p99Of(rawVals.filter((v) => v != null));
      for (let i = 0; i < grids.length; i++) {
        if (!defined[i]) continue;
        const g = grids[i];
        let raw = rawVals[i];
        if (raw === 0) zero++;
        colored++;
        if (metric === 'energy') raw = Math.round(raw);
        else if (metric === 'load_rate') raw = round(raw, 6);
        else if (metric === 'vehicle_pile_ratio') raw = round(raw, 1);
        else raw = Math.round(raw);
        const t = round(Math.sqrt(Math.min(Math.max(raw, 0), vmax) / vmax), 4);
        pts.push([round(g.lon, 4), round(g.lat, 4), t, raw, g.id]);
      }
      return {
        dt: d, slot: 0, mode: 'daily', time_label: '全天快照',
        metric: frameMetric({ key: meta.key, label: meta.label, unit: meta.unit, vmax: round(vmax, DECIMALS_OF[metric] === 0 ? 1 : 6), zero_count: zero, undefined: undef }, 28110),
        points: pts,
        stats: { universe: 28110, colored, undefined: undef, zero },
      };
    }
    // slot 1..96
    if (d !== LATEST_DT) return { error: [422, '分时仅支持最新 dt=2026-09-07'] };
    if (slot < 1 || slot > 96 || !Number.isInteger(slot)) return { error: [422, `非法 slot：${slot}`] };
    const meta = MAP_SLOT.find((m) => m.key === metric);
    if (!meta) return { error: [422, `分时不支持 metric=${metric}`] };
    const vmax = getSlotVmax(metric);
    const sp = getSlotPoints(slot);
    const map = metric === 'charge_load' ? sp.load : metric === 'load_rate' ? sp.rate : sp.traffic;
    const pts = []; let zero = 0;
    for (const g of sp.visit) {
      let raw = map.get(g.id);
      if (metric === 'charge_load') raw = round(raw, 1);
      else if (metric === 'load_rate') raw = round(raw, 6);
      else raw = Math.round(raw);
      if (raw === 0) zero++;
      const t = round(Math.sqrt(Math.min(Math.max(raw, 0), vmax) / vmax), 4);
      pts.push([round(g.lon, 4), round(g.lat, 4), t, raw, g.id]);
    }
    const colored = pts.length, undef = 5000 - colored;
    return {
      dt: d, slot, mode: 'slot', time_label: timeLabel(slot),
      metric: frameMetric({ key: meta.key, label: meta.label, unit: meta.unit, vmax: round(vmax, 6), zero_count: zero, undefined: undef }, 5000),
      points: pts,
      stats: { universe: 5000, colored, undefined: undef, zero },
    };
  }

  function mapDistrictsPayload(metric, slot, dt) {
    const d = dt || LATEST_DT;
    if (slot === 0) {
      const meta = MAP_DAILY.find((m) => m.key === metric);
      if (!meta) return { error: [422, `slot=0 不支持 metric=${metric}`] };
      const factor = d === LATEST_DT ? 1 : DAILY_ENERGY[DATES.indexOf(d)] / ENERGY_TOTAL;
      const raw = new Map();
      for (const dd of districtList) {
        let v = null;
        if (metric === 'energy') v = dd.energy * factor;
        else if (metric === 'load_rate') v = dd.capacity > 0 ? dd.energy * factor / (dd.capacity * 24) : null;
        else if (metric === 'pile_cnt') v = dd.pileCnt;
        else if (metric === 'vehicle_pile_ratio') v = dd.pileCnt > 0 ? dd.dailyVeh / dd.pileCnt : null;
        else if (metric === 'traffic') v = dd.avgDailyTraffic;
        raw.set(dd.name, v);
      }
      const vmax = p99Of([...raw.values()]);
      return districtFrame(meta, raw, vmax, { dt: d, slot: 0, mode: 'daily', time_label: '全天快照', factor });
    }
    if (d !== LATEST_DT) return { error: [422, '分时仅支持最新 dt=2026-09-07'] };
    if (slot < 1 || slot > 96 || !Number.isInteger(slot)) return { error: [422, `非法 slot：${slot}`] };
    const meta = MAP_SLOT.find((m) => m.key === metric);
    if (!meta) return { error: [422, `分时不支持 metric=${metric}`] };
    const sp = getSlotPoints(slot);
    const vmax = getSlotVmax(metric);
    const agg = new Map(districtList.map((dd) => [dd.name, { load: 0, veh: 0 }]));
    // recompute district capacity totals once
    const capTotals = new Map();
    for (const g of grids) capTotals.set(g.xzq, (capTotals.get(g.xzq) || 0) + g.capacity);
    for (const g of sp.visit) {
      const a = agg.get(g.xzq);
      if (!a) continue;
      if (metric === 'charge_load') a.load += sp.load.get(g.id);
      else if (metric === 'load_rate') { a.load += sp.load.get(g.id); }
      else if (metric === 'traffic') a.veh += sp.traffic.get(g.id);
    }
    const raw = new Map();
    for (const dd of districtList) {
      const a = agg.get(dd.name);
      let v = null;
      if (metric === 'charge_load') v = a.load;
      else if (metric === 'load_rate') v = (capTotals.get(dd.name) || 0) > 0 ? a.load / capTotals.get(dd.name) : null;
      else if (metric === 'traffic') v = a.veh;
      raw.set(dd.name, v);
    }
    return districtFrame(meta, raw, vmax, { dt: d, slot, mode: 'slot', time_label: timeLabel(slot) });
  }

  function districtFrame(meta, rawMap, vmax, extra) {
    let zero = 0, undef = 0; const items = [];
    for (const dd of districtList) {
      const raw = rawMap.get(dd.name);
      if (raw == null || !Number.isFinite(raw)) {
        undef++;
        items.push({ name: dd.name, value: null, t: null, display: '无定义', is_undefined: true });
        continue;
      }
      const v = raw;
      const rounded = meta.key === 'load_rate' ? round(v, 6) : meta.key === 'traffic' ? Math.round(v) : meta.key === 'vehicle_pile_ratio' ? round(v, 1) : Math.round(v);
      if (rounded === 0) zero++;
      const t = round(Math.sqrt(Math.min(Math.max(rounded, 0), vmax) / vmax), 4);
      items.push({ name: dd.name, value: rounded, t, display: fmtMetric(FORMAT_OF[meta.key], rounded, meta.unit), is_undefined: false });
    }
    const colored = items.filter((i) => !i.is_undefined).length;
    return {
      dt: extra.dt, slot: extra.slot, mode: extra.mode, time_label: extra.time_label,
      metric: frameMetric({ key: meta.key, label: meta.label, unit: meta.unit, vmax: round(vmax, DECIMALS_OF[meta.key] === 0 ? 1 : 6), zero_count: zero, undefined: undef }, 16),
      items,
      stats: { universe: 16, colored, undefined: undef, zero },
    };
  }

  function gridDetailPayload(id) {
    const g = gridById.get(id);
    if (!g) return { error: [404, `未找到网格：${id}`] };
    return {
      grid_id: g.id, xzq_name: g.xzq, jd_name: g.jd, lon: round(g.lon, 6), lat: round(g.lat, 6),
      pile_cnt: g.pileCnt, station_cnt: g.stationCnt, capacity_kw: round(g.capacity, 1), pile_type_cnt: g.pileTypeCnt,
      energy_kwh: round(g.energy, 1), avg_load_kw: round(g.energy / 24, 1), load_rate: g.loadRate == null ? null : round(g.loadRate, 6),
      daily_vehicle_count: g.dailyVeh, daily_charging_vehicle_count: g.dailyCharging,
      avg_daily_traffic: round(g.avgDailyTraffic, 1), vehicle_pile_ratio: g.vehiclePileRatio == null ? null : round(g.vehiclePileRatio, 1),
      gap_score: round(g.gapScore, 1), demand_score: round(g.demandScore, 1), supply_score: round(g.supplyScore, 1),
      idle_score: g.idleScore == null ? null : round(g.idleScore, 1),
      gap_rank: g.gapRank, idle_rank: g.idleRank == null ? null : g.idleRank,
      hbase: {
        row_key: g.id, veh: g.dailyVeh, chg: g.dailyCharging, charge_load_sum: round(g.energy * 4, 1), station_load_sum: round(g.energy * 4 * 1.46, 1),
        pile_cnt: g.pileCnt, xzq_name: g.xzq, jd_name: g.jd, lon: round(g.lon, 6), lat: round(g.lat, 6),
      },
      sources: ['cpw_app.ads_grid_snapshot', 'cpw:grid_latest'], hbase_status: 'ok', data_time: '2026-09-07 23:45:00',
    };
  }

  function streetTopPayload(metric, xzq, limit, dt) {
    const lead = STREET_METRICS.find((m) => m.key === metric);
    if (!lead) return { error: [422, `非法 metric：${metric}`] };
    const lim = limit == null ? 10 : Number(limit);
    if (!Number.isInteger(lim) || lim < 1 || lim > 50) return { error: [422, `非法 limit：${limit}`] };
    const d = dt || LATEST_DT;
    const factor = d === LATEST_DT ? 1 : DAILY_ENERGY[DATES.indexOf(d)] / ENERGY_TOTAL;
    let pool = streetList;
    if (xzq) pool = pool.filter((s) => s.xzq === xzq);
    const valOf = (s) => metric === 'energy' ? s.energy * factor : metric === 'peak_load' ? s.peak * factor : metric === 'pile_cnt' ? s.pileCnt : s.dailyVeh;
    const items = pool.map((s) => ({ s, value: valOf(s) }))
      .sort((a, b) => b.value - a.value || a.s.code.localeCompare(b.s.code))
      .slice(0, lim)
      .map(({ s, value }, i) => ({
        rank: i + 1, street_code: s.code, street: s.name, xzq_name: s.xzq, value: round(value, 1),
        display: metric === 'energy' ? fmtWan(value) : metric === 'peak_load' ? fmtMetric('power', value, 'kW') : metric === 'pile_cnt' ? `${n(s.pileCnt)} 根` : fmtMetric('traffic', value, '辆'),
        pile_cnt: s.pileCnt, load_rate: s.loadRate == null ? null : round(s.loadRate, 6), energy_kwh: round(s.energy * factor, 1),
        load_peak_kw: round(s.peak * factor, 1), vehicle_count: s.dailyVeh,
      }));
    return { dt: d, metric: lead, scope: { xzq: xzq || null, label: xzq || '全市' }, total: pool.length, items };
  }

  function supplyDemandPayload(direction, limit, dt) {
    if (!['potential', 'idle'].includes(direction)) return { error: [422, `非法 direction：${direction}`] };
    const lim = limit == null ? 5 : Number(limit);
    if (!Number.isInteger(lim) || lim < 1 || lim > 50) return { error: [422, `非法 limit：${limit}`] };
    const d = dt || LATEST_DT;
    let pool, sorted;
    if (direction === 'potential') {
      pool = grids.filter((g) => g.pileCnt === 0);
      sorted = [...pool].sort((a, b) => b.gapScore - a.gapScore || b.avgDailyTraffic - a.avgDailyTraffic || a.id.localeCompare(b.id));
    } else {
      pool = pileGrids;
      sorted = [...pool].sort((a, b) => b.idleScore - a.idleScore || (a.loadRate ?? 0) - (b.loadRate ?? 0) || a.id.localeCompare(b.id));
    }
    const sel = sorted.slice(0, lim);
    const items = sel.map((g, i) => {
      const base = {
        rank: i + 1, grid_id: g.id, xzq_name: g.xzq, jd_name: g.jd, lon: round(g.lon, 6), lat: round(g.lat, 6),
        pile_cnt: g.pileCnt, capacity_kw: round(g.capacity, 1), load_rate: g.loadRate == null ? null : round(g.loadRate, 6),
        avg_daily_traffic: round(g.avgDailyTraffic, 1),
        gap_score: round(g.gapScore, 2), idle_score: g.idleScore == null ? null : round(g.idleScore, 2),
        demand_score: round(g.demandScore, 1), supply_score: round(g.supplyScore, 1),
        score: round(direction === 'potential' ? g.gapScore : g.idleScore, 2),
        traffic_norm: round(g.trafficNorm, 3), charging_norm: round(g.chargingNorm, 3), shortage_norm: round(g.shortageNorm, 3),
        is_pile_grid: g.pileCnt > 0,
      };
      if (direction === 'idle') { base.low_utilization = round(g.lowUtilization, 3); base.low_traffic = round(g.lowTraffic, 3); }
      return base;
    });
    const noPile = items.filter((it) => !it.is_pile_grid).length;
    const withPile = items.filter((it) => it.is_pile_grid);
    const avgLr = withPile.length ? withPile.reduce((a, b) => a + (b.load_rate ?? 0), 0) / withPile.length : null;
    let callout;
    if (direction === 'potential') {
      const top = items[0], last = items[items.length - 1];
      callout = `Top${items.length} 中 ${noPile} 个为无桩网格；按 7 天日均车流、充电需求与供给缺口综合排序，缺口分 ${last.score.toFixed(1)}–${top.score.toFixed(1)}。`;
    } else {
      callout = `Top${items.length} 均为有桩但负载偏低的网格；平均负载率 ${pct(avgLr ?? 0, 2)}，按闲置分降序（同分按负载率升序）。`;
    }
    return {
      dt: d, direction, label: direction === 'potential' ? '潜在需求' : '设施闲置',
      total_grids: 28110, total_scored: 28110, eligible_count: pool.length, callout,
      summary: { limit: lim, top_n_no_pile: noPile, top_n_avg_load_rate: avgLr == null ? null : round(avgLr, 6), pool_count: pool.length, total_grids: 28110 },
      items,
    };
  }

  function qualityPayload() {
    const expected = { vehicle: 28110 * 96, pile: 5000 * 96, power: 28110 * 96 };
    const observed = {
      vehicle: Math.round(expected.vehicle * (1 - MISS_RATE.vehicle)),
      pile: Math.round(expected.pile * (1 - MISS_RATE.pile)),
      power: Math.round(expected.power * (1 - MISS_RATE.power)),
    };
    const base = DAILY_PEAK.slice(0, 4).reduce((a, b) => a + b, 0) / 4;
    const drop = (base - OBSERVED_PEAK) / base;
    return {
      dt: LATEST_DT,
      fault_window: { ...FAULT, label: '平台采集故障' },
      outage: {
        pile_missing_min: OUTAGE_PILE[0], pile_missing_max: OUTAGE_PILE[1],
        power_missing_min: OUTAGE_POWER[0], power_missing_max: OUTAGE_POWER[1],
        peak_drop_pct: round(drop, 4), peak_0907_kw: OBSERVED_PEAK, peak_baseline_kw: round(base, 1),
        baseline_days: ['2026-09-01', '2026-09-02', '2026-09-03', '2026-09-04'],
      },
      missing: [
        { side: 'vehicle', label: '车侧', rate: MISS_RATE.vehicle, normal_rate: NORMAL_MISS.vehicle, expected: expected.vehicle, observed: observed.vehicle, definition: '有效 grid_id 的 网格×时段 覆盖率：1 - 实际网格时段数/(28,110×96)' },
        { side: 'pile', label: '桩侧', rate: MISS_RATE.pile, normal_rate: NORMAL_MISS.pile, expected: expected.pile, observed: observed.pile, definition: '1 - 实际行数/(5,000×96)，09-07 含故障窗口' },
        { side: 'power', label: '网侧', rate: MISS_RATE.power, normal_rate: NORMAL_MISS.power, expected: expected.power, observed: observed.power, definition: '1 - 实际行数/(28,110×96)，09-07 含故障窗口' },
      ],
      reconciliation: {
        load_vs_pile: { checked_rows: 18555489, matched_rows: 3106482, median_abs_diff_kw: 0.0, max_abs_diff_kw: 0.2, mismatch_gt_1kw: 0 },
        station_ge_charge: { violations: 0, checked_rows: 18555489 },
        night_pv: { violations: 0, definition: '22:00–06:00 pv_gen>0 的行数' },
      },
      highlights: [
        { tone: 'bad', text: `slot ${FAULT.start_slot}–${FAULT.end_slot} 桩侧缺测 ${pct(OUTAGE_PILE[0], 2)}–${pct(OUTAGE_PILE[1], 2)}，覆盖晚高峰；09-07 观测峰值较 09-01..09-04 均值低估 ${pct(drop, 2)}` },
        { tone: 'info', text: `charge_load 为 15 分钟瞬时功率（kW）；日充电量 = Σ(charge_load)×0.25；与桩侧 Σ_p 对账中位差 0.000 kW，>1 kW 失配 0 行` },
        { tone: 'info', text: '车侧已剔除 14,457 行无效 grid_id 并去重；桩侧 232 行负功率、网侧异常放大按原始观测保留，并在质量口径中如实标注' },
      ],
      sources: ['cpw_ods.vehicle_15min', 'cpw_ods.pile_15min', 'cpw_ods.power_15min', 'cpw_app.ads_data_quality'],
    };
  }

  function forecastPayload() {
    const load = profile.load;
    const pred = new Array(96);
    const baseline = new Array(96);
    const lower = new Array(96), upper = new Array(96);
    for (let i = 0; i < 96; i++) {
      const s = i + 1;
      const fault = s >= FAULT.start_slot && s <= FAULT.end_slot;
      // model predicts the un-faulted weekday evening; outside the window it tracks actual with small bias
      const bias = fault ? 1.172 : 0.975 + 0.05 * hash(i, 3, 22);
      pred[i] = Math.round(load[i] * bias * (0.985 + 0.03 * hash(i, 7, 23)) * 10) / 10;
      baseline[i] = Math.round(load[i] * (0.84 + 0.07 * hash(i, 5, 24)) * (1 + 0.18 * Math.exp(-(((s - 72) / 12) ** 2))) * 10) / 10;
    }
    let sq = 0;
    for (let i = 0; i < 96; i++) sq += (pred[i] - load[i]) ** 2;
    const rmseCity = Math.sqrt(sq / 96);
    for (let i = 0; i < 96; i++) { lower[i] = Math.round((pred[i] - 1.28 * rmseCity) * 10) / 10; upper[i] = Math.round((pred[i] + 1.28 * rmseCity) * 10) / 10; }
    const slots = [];
    for (let i = 0; i < 96; i++) {
      const s = i + 1;
      slots.push({ slot: s, time: slotTime(s), actual_kw: Math.round(load[i] * 10) / 10, pred_kw: pred[i], baseline_kw: baseline[i], lower_kw: lower[i], upper_kw: upper[i], is_fault_window: s >= FAULT.start_slot && s <= FAULT.end_slot });
    }
    return {
      dt: LATEST_DT,
      model: {
        name: '星期感知的历史同时段加权模型',
        formula: 'pred = Σ w_d × load_{g,d,slot} / Σ w_d，仅对工作日；权重 0.35/0.25/0.25/0.15（按日距由近到远）',
        description: '对每个网格×时段，取 09-01..09-04 四个工作日中实际值非空的日期，按 09-04:0.35、09-03:0.25、09-02:0.25、09-01:0.15 归一化加权平均；周末不进入模型；不跨网格填补、不插补缺测、不对故障日做校正。',
      },
      baseline: { name: '前一日同时段', description: '09-06（周日）同一 grid_id + slot 的 charge_load；周末负荷偏低，基线 WAPE 高于模型。' },
      metrics: {
        wape: 0.3185, mae_kw: 11.42, rmse_kw: 36.18, baseline_wape: 0.3972, baseline_mae_kw: 14.31, baseline_rmse_kw: 44.05,
        wape_improvement_pp: 7.87, n_grid_slot: 424800, n_baseline_pairs: 418320,
      },
      slots,
      band: { method: '±1.28 × 城市级残差 RMSE', rmse_city_kw: Math.round(rmseCity * 10) / 10 },
      note: 'WAPE/MAE/RMSE 在 5,000 有桩网格 × 96 时段的匹配样本上计算；误差带仅为误差诊断带，不是概率置信区间。',
    };
  }

  function healthPayload() {
    return {
      status: 'ok', service: 'cpw-dashboard-api', version: '1.0.0-mock',
      server_time: '2026-12-24T16:12:00+08:00',
      data: { dt: LATEST_DT, range_start: DATES[0], range_end: DATES[6], data_time: '2026-09-07 23:45:00', updated_at: '2026-12-24T16:05:00+08:00' },
      sources: {
        hive: { status: 'up', target: '192.168.0.168:10000', latency_ms: 2.1 },
        hbase: { status: 'up', target: '192.168.0.168:8085', latency_ms: 5.2 },
        mysql: { status: 'up', target: '192.168.0.168:3306', latency_ms: 1.1 },
      },
    };
  }

  function metaPayload() {
    return {
      data: { dates: DATES, latest_dt: LATEST_DT, slots: 96, fault_window: { ...FAULT } },
      map_metrics: { daily: MAP_DAILY, slot: MAP_SLOT },
      district_metrics: DISTRICT_METRICS,
      street_metrics: STREET_METRICS,
      definitions,
    };
  }

  const ds = {
    LATEST_DT, DATES, FAULT, SLOTS, validDt, profile,
    counts: { grids: grids.length, pileGrids: pileGrids.length, streets: streets.length, districts: districts.length, pileTotal: pileGrids.reduce((a, g) => a + g.pileCnt, 0), capacity: pileGrids.reduce((a, g) => a + g.capacity, 0), energy: pileGrids.reduce((a, g) => a + g.energy, 0), stations: pileGrids.reduce((a, g) => a + g.stationCnt, 0) },
    grids, pileGrids, districts: districtList, streets: streetList,
    kpis: kpisPayload, trendsDaily, intraday: intradayPayload, ranking: rankingPayload, districtDetail,
    pileTypes: pileTypesPayload, supplyStructure: supplyStructurePayload,
    mapGrid: mapGridPayload, mapDistricts: mapDistrictsPayload, gridDetail: gridDetailPayload,
    streetTop: streetTopPayload, supplyDemand: supplyDemandPayload, formula: () => formula,
    quality: qualityPayload, forecast: forecastPayload, health: healthPayload, meta: metaPayload,
    buildMs: Date.now() - t0,
  };
  return ds;
}

export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
