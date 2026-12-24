// Central dashboard store: core-first loading, per-key caches, playback with prefetch,
// selection linkage (district ⇄ street ⇄ grid), detail overlay, modals, refresh/fallback.
import { reactive, computed, watch } from 'vue';
import { apiGet, apiPeek, apiStatus, describeCacheKey } from '../lib/api';
import { FALLBACK_MAP_DAILY, FALLBACK_MAP_SLOT } from '../lib/catalog';

const R = () => ({ status: 'idle', data: null, error: null, _p: null });
const IDLE = { status: 'loading', data: null, error: null };
const enc = encodeURIComponent;

export const S = reactive({
  booted: false,
  refreshing: false,
  date: '2026-09-07',
  view: { scale: 1, left: 0, top: 0 },
  health: R(), meta: R(), kpis: R(), pileTypes: R(), supplyStructure: R(), weekly: R(), forecast: R(), quality: R(), supplyFormula: R(),
  rankingMetric: 'energy', rankingCache: {},
  streetMetric: 'energy', topFilter: null, streetTopCache: {},
  intradayScope: { type: 'city', id: null }, intradayKey: 'city|', intradayCache: {},
  pileOpsCache: {},
  supplyDirection: 'potential', supplyDemand: { potential: R(), idle: R() },
  mapMode: 'grid', dailyMetric: 'energy', slotMetric: 'charge_load', slot: 0,
  mapData: null, mapSeq: 0, mapStatus: 'idle', mapError: null, mapRequestSeq: 0, mapResetSeq: 0,
  playing: false, playWaiting: false, playToken: 0, playError: null,
  focusGrid: null, focusDistrict: null, focusStreet: null,
  // Set only by a supply-demand row click: asks the map to center/zoom on this grid and highlight it.
  mapLocate: null,
  detail: { type: null, id: null, status: 'idle', data: null, error: null },
  modal: { open: false, kind: null, key: null, kpi: null },
  tip: { show: false, x: 0, y: 0, title: '', rows: [] },
  timings: { bootStart: typeof performance !== 'undefined' ? performance.now() : 0, coreReadyAt: null, readyAt: null, lastMapSetOptionMs: null, mapFrames: 0, playTrace: [] },
});

// ---------------------------------------------------------------------------
// view computeds
// ---------------------------------------------------------------------------
export const currentMetricKey = computed(() => (S.slot === 0 ? S.dailyMetric : S.slotMetric));
export const mapMetricOptions = computed(() => {
  const meta = S.meta.data;
  if (meta && meta.map_metrics) return (S.slot === 0 ? meta.map_metrics.daily : meta.map_metrics.slot) || [];
  return S.slot === 0 ? FALLBACK_MAP_DAILY : FALLBACK_MAP_SLOT;
});
export const rankingView = computed(() => S.rankingCache[S.rankingMetric] || IDLE);
export const streetTopKey = computed(() => `${S.streetMetric}|${S.topFilter || ''}`);
export const streetTopView = computed(() => S.streetTopCache[streetTopKey.value] || IDLE);
export const intradayView = computed(() => S.intradayCache[S.intradayKey] || IDLE);
export const pileOpsView = computed(() => S.pileOpsCache[`${S.date}|${S.slot}`] || IDLE);
export const supplyView = computed(() => S.supplyDemand[S.supplyDirection] || IDLE);
export const mapReady = computed(() => !!S.mapData && S.mapData.mode === S.mapMode && S.mapData.slot === S.slot && S.mapData.metricKey === currentMetricKey.value && S.mapData.dt === S.date);
export const mapStale = computed(() => !mapReady.value);
export const fallbackList = computed(() => Object.entries(apiStatus.fallbacks).map(([key, meta]) => ({ key, label: describeCacheKey(key, meta.path), path: meta.path, reason: meta.reason, at: meta.at })));
export const errorList = computed(() => Object.entries(apiStatus.errors).map(([key, meta]) => ({ key, label: describeCacheKey(key, meta.path), path: meta.path, reason: meta.reason, at: meta.at })));
export const faultWindow = computed(() => S.meta.data?.data?.fault_window || S.quality.data?.fault_window || null);
export const currentMetricMeta = computed(() => {
  const d = S.mapData;
  if (d && d.metric) return d.metric;
  return null;
});

// ---------------------------------------------------------------------------
// generic loaders
// ---------------------------------------------------------------------------
async function loadRes(res, path, { fresh = false, timeout = 6000, cache = 'session', key = path, dated = false } = {}) {
  if (!fresh && res.data) return res.data;
  if (!fresh && res._p) return res._p;
  if (!fresh) { res.status = 'loading'; res.error = null; }
  else if (!res.data) { res.status = 'loading'; res.error = null; }
  const requestDate = S.date;
  let p;
  p = (async () => {
    try {
      const data = await apiGet(path, { key, fresh, timeout, cache });
      if (dated && requestDate !== S.date) return null;
      res.data = data; res.status = 'ready'; res.error = null;
      return data;
    } catch (e) {
      if (!res.data) { res.status = 'error'; res.error = e && e.message ? e.message : '请求失败'; }
      return null;
    } finally {
      if (res._p === p) res._p = null;
    }
  })();
  res._p = p;
  return p;
}

function poolRes(pool, key) {
  if (!pool[key]) pool[key] = R();
  return pool[key];
}
async function loadPool(pool, key, path, { fresh = false, cacheKey = path, timeout = 6000, cache = 'session', dated = false } = {}) {
  const res = poolRes(pool, key);
  if (!fresh && res.data) return res.data;
  if (!fresh && res._p) return res._p;
  if (!fresh || !res.data) { res.status = 'loading'; res.error = null; }
  const requestDate = S.date;
  let p;
  p = (async () => {
    try {
      const data = await apiGet(path, { key: cacheKey, fresh, timeout, cache });
      if (dated && requestDate !== S.date) return null;
      res.data = data; res.status = 'ready'; res.error = null;
      return data;
    } catch (e) {
      if (!res.data) { res.status = 'error'; res.error = e && e.message ? e.message : '请求失败'; }
      return null;
    } finally {
      if (res._p === p) res._p = null;
    }
  })();
  res._p = p;
  return p;
}
const freshOf = (v) => v === true;

export function ensureHealth(fresh) { return loadRes(S.health, '/health', { fresh: freshOf(fresh), cache: 'session' }); }
export function ensureMeta(fresh) { return loadRes(S.meta, '/meta', { fresh: freshOf(fresh), cache: 'session' }); }
export function ensureKpis(fresh) { return loadRes(S.kpis, `/kpis?dt=${enc(S.date)}`, { fresh: freshOf(fresh), cache: 'session', key: `kpis:${S.date}`, dated: true }); }
export function ensurePileTypes(fresh) { return loadRes(S.pileTypes, '/pile-types', { fresh: freshOf(fresh), cache: 'session' }); }
export function ensureSupplyStructure(fresh) { return loadRes(S.supplyStructure, '/supply-structure', { fresh: freshOf(fresh), cache: 'session' }); }
export function ensureWeekly(fresh) { return loadRes(S.weekly, '/trends/daily', { fresh: freshOf(fresh), cache: 'session' }); }
export function ensureQuality(fresh) { return loadRes(S.quality, '/quality', { fresh: freshOf(fresh), cache: 'session' }); }
export function ensureForecast(fresh) { return loadRes(S.forecast, '/forecast', { fresh: freshOf(fresh), cache: 'session' }); }
export function ensureSupplyFormula(fresh) { return loadRes(S.supplyFormula, '/supply-demand/formula', { fresh: freshOf(fresh), cache: 'session' }); }

export function ensureRanking(metric, fresh) {
  const m = metric || S.rankingMetric;
  return loadPool(S.rankingCache, m, `/districts/ranking?metric=${enc(m)}&dt=${enc(S.date)}`, { fresh: freshOf(fresh), cacheKey: `ranking:${m}:${S.date}`, dated: true });
}
export function ensureStreetTopFor(metric, xzq, fresh) {
  const m = metric || S.streetMetric;
  const z = xzq === undefined ? S.topFilter : xzq;
  const key = `${m}|${z || ''}`;
  const path = `/streets/top?metric=${enc(m)}&limit=10&dt=${enc(S.date)}${z ? `&xzq=${enc(z)}` : ''}`;
  return loadPool(S.streetTopCache, key, path, { fresh: freshOf(fresh), cacheKey: `streetTop:${key}:${S.date}`, dated: true });
}
export function ensureStreetTop(fresh) { return ensureStreetTopFor(S.streetMetric, S.topFilter, fresh); }

export function ensureIntraday(scope = 'city', id = null, fresh) {
  if (scope === 'city') { id = null; }
  const key = `${scope}|${id || ''}`;
  S.intradayScope = { type: scope, id };
  S.intradayKey = key;
  const path = (scope === 'city' ? '/trends/intraday?scope=city' : `/trends/intraday?scope=${enc(scope)}&id=${enc(id)}`) + `&dt=${enc(S.date)}`;
  return loadPool(S.intradayCache, key, path, { fresh: freshOf(fresh), cacheKey: `intraday:${key}:${S.date}`, dated: true });
}

export function ensurePileOps(fresh) {
  const key = `${S.date}|${S.slot}`;
  const path = `/supply-structure/runtime?dt=${enc(S.date)}&slot=${S.slot}`;
  return loadPool(S.pileOpsCache, key, path, { fresh: freshOf(fresh), cacheKey: `pileOps:${key}`, dated: true });
}

export function ensureSupply(direction, fresh) {
  const d = direction || 'potential';
  const res = S.supplyDemand[d];
  return loadRes(res, `/supply-demand?direction=${enc(d)}&limit=5&dt=${enc(S.date)}`, { fresh: freshOf(fresh), cache: 'session', key: `supply:${d}:${S.date}`, dated: true });
}
export function setSupplyDirection(d) {
  if (S.supplyDirection === d) return;
  S.supplyDirection = d;
  ensureSupply(d);
}

// ---------------------------------------------------------------------------
// map frames & playback
// ---------------------------------------------------------------------------
const frameKey = (mode, metric, slot, date = S.date) => `frame:${date}:${mode}:${metric}:${slot}`;
const framePath = (mode, metric, slot, date = S.date) => `/${mode === 'grid' ? 'map/grid' : 'map/districts'}?metric=${enc(metric)}&slot=${slot}&dt=${enc(date)}`;
function fetchFrame(mode, metric, slot, { fresh = false, date = S.date } = {}) {
  return apiGet(framePath(mode, metric, slot, date), { key: frameKey(mode, metric, slot, date), timeout: 4000, cache: 'memory', fresh });
}
function peekFrame(mode, metric, slot, date = S.date) { return apiPeek(frameKey(mode, metric, slot, date)); }
function prefetchFrame(mode, metric, slot, date = S.date) {
  if (peekFrame(mode, metric, slot, date) !== undefined) return Promise.resolve();
  return fetchFrame(mode, metric, slot, { date }).catch(() => null);
}

export async function requestMap({ fresh = false } = {}) {
  const mode = S.mapMode;
  const slot = S.slot;
  const metric = slot === 0 ? S.dailyMetric : S.slotMetric;
  const date = S.date;
  const token = ++S.mapRequestSeq;
  S.mapStatus = 'loading'; S.mapError = null;
  try {
    const data = await fetchFrame(mode, metric, slot, { fresh, date });
    if (token !== S.mapRequestSeq || date !== S.date) return null;
    S.mapData = { ...data, mode, metricKey: metric, slot, dt: date };
    S.mapSeq++;
    S.mapStatus = 'ready';
    if (slot > 0) prefetchFrame(mode, metric, slot >= 96 ? 1 : slot + 1, date);
    return data;
  } catch (e) {
    if (token !== S.mapRequestSeq) return null;
    S.mapStatus = 'error';
    S.mapError = e && e.message ? e.message : '地图数据加载失败';
    return null;
  }
}

export function setMode(mode) {
  if (S.mapMode === mode) return;
  pause();
  S.mapMode = mode;
  requestMap();
}
export function setDailyMetric(metric) {
  if (S.slot !== 0) { S.dailyMetric = metric; return; }
  if (S.dailyMetric === metric) return;
  S.dailyMetric = metric;
  requestMap();
}
export function setSlotMetric(metric) {
  if (S.slot === 0) {
    S.slotMetric = metric;
    prefetchFrame('grid', metric, 1); prefetchFrame('district', metric, 1);
    return;
  }
  if (S.slotMetric === metric) return;
  S.slotMetric = metric;
  requestMap();
}

export function pause() {
  if (!S.playing && !S.playWaiting) return;
  S.playing = false; S.playWaiting = false; S.playToken++;
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export function togglePlay() { if (S.playing) pause(); else play(); }
export function play() {
  if (S.playing) return;
  S.playing = true; S.playWaiting = false; S.playError = null;
  S.timings.playTrace = [];
  const token = ++S.playToken;
  playLoop(token);
}
async function playLoop(token) {
  while (S.playing && token === S.playToken) {
    const mode = S.mapMode;
    const metric = S.slotMetric;
    const date = S.date;
    const next = S.slot >= 96 ? 1 : S.slot === 0 ? 1 : S.slot + 1;
    let data = peekFrame(mode, metric, next, date);
    if (data === undefined) {
      // Next frame is not prefetched yet: stay on the current slot and wait (no skip, no pile-up).
      S.playWaiting = true;
      try {
        data = await fetchFrame(mode, metric, next, { date });
      } catch (e) {
        if (token !== S.playToken || date !== S.date) return;
        S.playWaiting = false; S.playing = false;
        S.playError = `第 ${next} 帧加载失败：${e && e.message ? e.message : '请求失败'}`;
        return;
      }
      if (token !== S.playToken || !S.playing || date !== S.date) return;
    }
    S.playWaiting = false;
    S.slot = next;
    S.mapData = { ...data, mode, metricKey: metric, slot: next, dt: date };
    S.mapSeq++;
    S.mapStatus = 'ready'; S.mapError = null; S.playError = null;
    S.timings.playTrace.push({ slot: next, t: typeof performance !== 'undefined' ? performance.now() : 0 });
    prefetchFrame(mode, metric, next >= 96 ? 1 : next + 1, date);
    await sleep(800);
  }
}

export function seek(value) {
  const v = Math.max(0, Math.min(96, Math.round(Number(value))));
  if (!Number.isFinite(v)) return;
  pause();
  if (v === S.slot && mapReady.value) return;
  S.slot = v;
  requestMap();
}
export function resetToSnapshot() {
  pause();
  if (S.slot === 0 && mapReady.value) return;
  S.slot = 0;
  requestMap();
}
export function retryMap() {
  S.mapStatus = 'idle'; S.mapError = null;
  requestMap();
}
export function resetMapZoom() { S.mapLocate = null; S.mapResetSeq++; }

// ---------------------------------------------------------------------------
// selection & linkage
// ---------------------------------------------------------------------------
let detailSeq = 0;
async function loadDetail(type, id, { force = false } = {}) {
  if (!type || !id) return;
  if (!force && S.detail.type === type && S.detail.id === id && (S.detail.status === 'ready' || S.detail.status === 'loading')) return;
  const seq = ++detailSeq;
  S.detail = { type, id, status: 'loading', data: null, error: null };
  const date = S.date;
  const path = (type === 'grid' ? `/grids/${enc(id)}` : `/districts/${enc(id)}`) + `?dt=${enc(date)}`;
  try {
    const data = await apiGet(path, { key: `${type}:${id}:${date}`, cache: 'session', timeout: 6000 });
    if (seq !== detailSeq) return;
    S.detail = { type, id, status: 'ready', data, error: null };
  } catch (e) {
    if (seq !== detailSeq) return;
    S.detail = { type, id, status: 'error', data: null, error: e && e.message ? e.message : '详情加载失败' };
  }
}
export function retryDetail() {
  if (S.detail.type && S.detail.id) loadDetail(S.detail.type, S.detail.id, { force: true });
}

export function selectDistrict(name) {
  if (!name) return;
  S.mapLocate = null;
  S.focusGrid = null; S.focusStreet = null; S.focusDistrict = name; S.topFilter = name;
  ensureStreetTop();
  ensureIntraday('district', name);
  loadDetail('district', name);
}
export function selectStreet(row) {
  if (!row) return;
  S.mapLocate = null;
  S.focusGrid = null;
  S.focusStreet = { street_code: row.street_code, street: row.street, xzq_name: row.xzq_name };
  S.focusDistrict = row.xzq_name;
  if (S.topFilter && S.topFilter !== row.xzq_name) { S.topFilter = row.xzq_name; ensureStreetTop(); }
  ensureIntraday('street', row.street_code);
  if (S.detail.type !== 'district' || S.detail.id !== row.xzq_name) loadDetail('district', row.xzq_name);
}
export function selectGrid(id) {
  if (!id) return;
  S.mapLocate = null;
  S.focusGrid = id; S.focusDistrict = null; S.focusStreet = null; S.topFilter = null;
  loadDetail('grid', id);
  ensureStreetTop();
  ensureIntraday('city');
}
export function selectSupplyGrid(row) {
  if (!row || !row.grid_id) return;
  pause();
  S.focusGrid = row.grid_id; S.focusDistrict = null; S.focusStreet = null; S.topFilter = null;
  // Keep the grid id, coordinates and a monotonically increasing token so SpaceMap
  // can center/zoom even when the daily map data is already loaded (no mapSeq change).
  S.mapLocate = { grid_id: row.grid_id, lon: Number(row.lon) || 0, lat: Number(row.lat) || 0, seq: ((S.mapLocate && S.mapLocate.seq) || 0) + 1 };
  S.slot = 0; S.mapMode = 'grid';
  // energy is defined for all 28,110 grids, including the no-pile potential candidates.
  S.dailyMetric = 'energy';
  const metric = S.dailyMetric;
  const ok = S.mapData && S.mapData.mode === 'grid' && S.mapData.slot === 0 && S.mapData.metricKey === metric && S.mapData.dt === S.date;
  if (!ok) requestMap();
  loadDetail('grid', row.grid_id);
  ensureStreetTop();
  ensureIntraday('city');
}
export function clearFocus() {
  detailSeq++;
  S.mapLocate = null;
  S.focusGrid = null; S.focusDistrict = null; S.focusStreet = null; S.topFilter = null;
  S.detail = { type: null, id: null, status: 'idle', data: null, error: null };
  ensureStreetTop();
  ensureIntraday('city');
}
export function backToDistrict() {
  if (!S.focusStreet) return;
  const d = S.focusStreet.xzq_name;
  S.mapLocate = null;
  S.focusStreet = null;
  S.focusDistrict = d;
  ensureIntraday('district', d);
  if (!(S.detail.type === 'district' && S.detail.id === d)) loadDetail('district', d);
}

// Switch the business date. Selection (district/street/grid) is kept; all date-dependent
// panels reload from the API for the new date. Static structure/quality/forecast stay pinned.
export function setDate(dt) {
  if (!dt || dt === S.date) return Promise.resolve();
  const previousDetail = { ...S.detail };
  pause();
  S.date = String(dt);
  S.slot = 0;
  S.rankingCache = {};
  S.streetTopCache = {};
  S.intradayCache = {};
  S.pileOpsCache = {};
  S.supplyDemand = { potential: R(), idle: R() };
  S.kpis.data = null; S.kpis.status = 'idle'; S.kpis.error = null; S.kpis._p = null;
  S.mapData = null; S.mapStatus = 'loading'; S.mapError = null; S.mapRequestSeq++;
  detailSeq++;
  S.detail = { type: null, id: null, status: 'idle', data: null, error: null };
  const tasks = [
    ensureKpis(),
    ensureRanking(S.rankingMetric),
    ensureStreetTop(),
    ensureIntraday(S.intradayScope.type, S.intradayScope.id),
    ensurePileOps(),
    ensureSupply('potential'),
    ensureSupply('idle'),
    requestMap(),
  ];
  if (previousDetail.type && previousDetail.id) tasks.push(loadDetail(previousDetail.type, previousDetail.id, { force: true }));
  return Promise.allSettled(tasks);
}

export function setRankingMetric(metric) {
  if (S.rankingMetric === metric && S.rankingCache[metric]?.data) return;
  S.rankingMetric = metric;
  ensureRanking(metric);
}
export function setStreetMetric(metric) {
  if (S.streetMetric === metric && S.streetTopCache[streetTopKey.value]?.data) return;
  S.streetMetric = metric;
  ensureStreetTop();
}

// ---------------------------------------------------------------------------
// modals & floating tips
// ---------------------------------------------------------------------------
export function openDefinition(key) { S.modal = { open: true, kind: 'def', key, kpi: null }; S.tip.show = false; }
export function openKpi(item) { S.modal = { open: true, kind: 'kpi', key: 'kpi', kpi: item }; S.tip.show = false; }
export function openFallback() { S.modal = { open: true, kind: 'fallback', key: null, kpi: null }; S.tip.show = false; }
export function closeModal() { S.modal = { open: false, kind: null, key: null, kpi: null }; }
export function showTip(evt, title, rows) {
  if (!evt) return;
  const v = S.view;
  const x = Math.max(130, Math.min(1790, (evt.clientX - v.left) / (v.scale || 1)));
  const y = Math.max(190, (evt.clientY - v.top) / (v.scale || 1));
  S.tip = { show: true, x, y, title, rows };
}
export function moveTip(evt) {
  if (!S.tip.show || !evt) return;
  const v = S.view;
  S.tip.x = Math.max(130, Math.min(1790, (evt.clientX - v.left) / (v.scale || 1)));
  S.tip.y = Math.max(190, (evt.clientY - v.top) / (v.scale || 1));
}
export function hideTip() { if (S.tip.show) S.tip.show = false; }

// ---------------------------------------------------------------------------
// refresh: revalidate every loaded endpoint; failures fall back to cache and bump the count
// ---------------------------------------------------------------------------
export async function refreshAll() {
  if (S.refreshing) return;
  S.refreshing = true;
  try {
    await Promise.allSettled([
      ensureHealth(true), ensureMeta(true), ensureKpis(true), ensurePileTypes(true), ensureSupplyStructure(true),
      ensureWeekly(true), ensureQuality(true), ensureForecast(true), ensureSupplyFormula(true),
      ensureRanking(S.rankingMetric, true), ensureStreetTop(true),
      ensureIntraday(S.intradayScope.type, S.intradayScope.id, true),
      ensurePileOps(true),
      ensureSupply('potential', true), ensureSupply('idle', true),
      requestMap({ fresh: true }),
    ]);
  } finally {
    S.refreshing = false;
  }
}

// ---------------------------------------------------------------------------
// boot: core first, everything else in the background (each panel has its own state)
// ---------------------------------------------------------------------------
let bootPromise = null;
export function boot() {
  if (bootPromise) return bootPromise;
  bootPromise = (async () => {
    // core-first: /health, /meta, /kpis, map snapshot, district ranking
    await Promise.allSettled([
      ensureHealth(), ensureMeta(), ensureKpis(),
      loadPool(S.rankingCache, 'energy', '/districts/ranking?metric=energy', { cacheKey: 'ranking:energy' }),
      requestMap(),
    ]);
    S.rankingMetric = 'energy';
    S.booted = true;
    S.timings.coreReadyAt = performance.now();
    // secondary: loaded in parallel in the background
    Promise.allSettled([
      ensurePileTypes(), ensureSupplyStructure(), ensureWeekly(), ensureQuality(), ensureForecast(), ensureSupplyFormula(),
      ensureIntraday('city'), ensureStreetTopFor('energy', null), ensureSupply('potential'), ensureSupply('idle'),
      ensurePileOps(),
      prefetchFrame('grid', 'charge_load', 1), prefetchFrame('district', 'charge_load', 1),
      ensureRanking('avg_power'), ensureRanking('load_rate'), ensureRanking('piles'), ensureRanking('vehicle_pile_ratio'),
      ensureStreetTopFor('peak_load', null), ensureStreetTopFor('pile_cnt', null), ensureStreetTopFor('vehicle_count', null),
    ]).then(() => {
      S.timings.readyAt = performance.now();
      if (typeof performance !== 'undefined') performance.mark && performance.mark('cpw-dashboard-ready');
    });
  })();
  return bootPromise;
}

// 15-minute pile operating observation follows the selected date + timeline slot automatically.
watch(() => `${S.date}|${S.slot}`, () => { if (S.booted) ensurePileOps(); }, { flush: 'post' });

// debug hooks for automated E2E (no data; only state/instances)
if (typeof window !== 'undefined') {
  window.__CPW_DEBUG__ = window.__CPW_DEBUG__ || {};
  window.__CPW_DEBUG__.state = S;
  window.__CPW_DEBUG__.apiStatus = apiStatus;
  window.__CPW_DEBUG__.charts = window.__CPW_DEBUG__.charts || {};
}
