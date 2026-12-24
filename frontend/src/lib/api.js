// API layer: relative /api/v1, 6s timeout (4s for map frames), session/memory cache,
// stale fallback with a topbar fallback counter. No fixture data lives in src/.
import { reactive } from 'vue';

export const API_BASE = '/api/v1';
const SESSION_PREFIX = 'cpw.dash.v1:';
const SESSION_MAX_BYTES = 170 * 1024; // larger payloads (map frames) stay in the memory LRU
const LRU_LIMIT = 26;

const memory = new Map(); // key -> data (insertion order = recency)
const inflight = new Map(); // key -> Promise

export const apiStatus = reactive({ fallbacks: {}, errors: {} });

function memGet(key) {
  if (!memory.has(key)) return undefined;
  const v = memory.get(key);
  memory.delete(key);
  memory.set(key, v);
  return v;
}
function memSet(key, data) {
  if (memory.has(key)) memory.delete(key);
  memory.set(key, data);
  while (memory.size > LRU_LIMIT) {
    const first = memory.keys().next().value;
    memory.delete(first);
  }
}
function readSession(key) {
  try {
    const raw = sessionStorage.getItem(SESSION_PREFIX + key);
    if (raw == null) return undefined;
    return JSON.parse(raw);
  } catch (e) { return undefined; }
}
function writeSession(key, data) {
  try {
    const raw = JSON.stringify(data);
    if (raw.length <= SESSION_MAX_BYTES) sessionStorage.setItem(SESSION_PREFIX + key, raw);
  } catch (e) { /* quota exceeded: keep memory cache only */ }
}

/** Synchronous cache peek (used by playback to advance only when a prefetched frame is in memory). */
export function apiPeek(key, { session = false } = {}) {
  const m = memGet(key);
  if (m !== undefined) return m;
  if (session) {
    const s = readSession(key);
    if (s !== undefined) { memSet(key, s); return s; }
  }
  return undefined;
}

async function fetchJson(path, timeout) {
  const ctrl = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => { timedOut = true; ctrl.abort(); }, timeout);
  try {
    let res;
    try {
      res = await fetch(API_BASE + path, { signal: ctrl.signal, headers: { Accept: 'application/json' }, cache: 'no-store' });
    } catch (e) {
      if (timedOut) throw new Error(`请求超时（${timeout}ms）`);
      throw new Error('网络异常或接口不可达');
    }
    if (!res.ok) {
      let detail = '';
      try { const j = await res.json(); detail = j && j.detail ? String(j.detail) : ''; } catch (e) { /* ignore */ }
      throw new Error(`HTTP ${res.status}${detail ? ` · ${detail}` : ''}`);
    }
    try { return await res.json(); } catch (e) { throw new Error('响应不是合法 JSON'); }
  } finally {
    clearTimeout(timer);
  }
}

/**
 * GET an endpoint.
 * - cache: 'session' (memory + sessionStorage) | 'memory' (LRU only, for map frames)
 * - fresh: bypass cache and revalidate; on failure fall back to stale cache and count a fallback.
 * - without fresh: cache-first (same-session cache as required by the contract).
 */
export async function apiGet(path, { key = path, timeout = 6000, cache = 'session', fresh = false } = {}) {
  const ck = key;
  if (!fresh) {
    const m = memGet(ck);
    if (m !== undefined) return m;
    if (cache === 'session') {
      const s = readSession(ck);
      if (s !== undefined) { memSet(ck, s); return s; }
    }
    if (inflight.has(ck)) return inflight.get(ck);
  }
  const staleMem = memory.get(ck);
  const staleSess = cache === 'session' ? readSession(ck) : undefined;
  const stale = staleMem !== undefined ? staleMem : staleSess;

  const promise = (async () => {
    try {
      const data = await fetchJson(path, timeout);
      memSet(ck, data);
      if (cache === 'session') writeSession(ck, data);
      delete apiStatus.fallbacks[ck];
      delete apiStatus.errors[ck];
      return data;
    } catch (err) {
      if (stale !== undefined) {
        memSet(ck, stale);
        apiStatus.fallbacks[ck] = { path, reason: err.message || '请求失败', at: Date.now() };
        delete apiStatus.errors[ck];
        return stale;
      }
      apiStatus.errors[ck] = { path, reason: err.message || '请求失败', at: Date.now() };
      throw err;
    }
  })();

  if (!fresh) {
    inflight.set(ck, promise);
    promise.finally(() => { if (inflight.get(ck) === promise) inflight.delete(ck); }).catch(() => {});
  }
  return promise;
}

export function clearFallback(key) {
  delete apiStatus.fallbacks[key];
}
export function describeCacheKey(key, path = '') {
  const k = String(key || '').replace(/^\/+/, '');
  if (k === 'health') return '健康检查 /health';
  if (k === 'meta') return '口径目录 /meta';
  if (k === 'kpis' || k.startsWith('kpis:')) return 'KPI /kpis';
  if (k === 'pile-types') return '桩型结构 /pile-types';
  if (k === 'supply-structure') return '供给侧结构 /supply-structure';
  if (k === 'trends/daily') return '7 日趋势 /trends/daily';
  if (k === 'quality') return '数据质量 /quality';
  if (k === 'forecast') return '负荷预测 /forecast';
  if (k === 'supply-demand/formula') return '评分公式 /supply-demand/formula';
  if (k.startsWith('ranking:')) return `16 区排名（${k.slice(8)}）`;
  if (k.startsWith('streetTop:')) return '街道 Top10';
  if (k.startsWith('intraday:')) return '日内曲线';
  if (k.startsWith('supply:')) return `供需匹配（${k.slice(7)}）`;
  if (k.startsWith('pileOps:')) return '分时运行观测';
  if (k.startsWith('frame:')) return `地图帧（${k.slice(6)}）`;
  if (k.startsWith('grid:')) return `网格详情 ${k.slice(5)}`;
  if (k.startsWith('district:')) return `区详情 ${k.slice(9)}`;
  return path || key;
}
