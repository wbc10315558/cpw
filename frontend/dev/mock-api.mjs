/**
 * DEV-ONLY contract-shaped mock API + static file server.
 *
 *   node dev/mock-api.mjs                 -> serves dist/ + /api/v1 mock on :4173
 *   API_UPSTREAM=http://127.0.0.1:8000 node dev/mock-api.mjs
 *                                         -> serves dist/ + reverse-proxies /api/v1 to a live backend
 *   PORT=4180 node dev/mock-api.mjs
 *
 * Also used as Vite dev middleware (see vite.config.js) so `npm run dev` has an
 * API at /api/v1 without any backend. Nothing in this folder is imported by src/.
 */
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { fileURLToPath } from 'node:url';
import { getDataset } from './mock-data.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..');
const DIST = path.join(ROOT, 'dist');
const LATENCY = Number(process.env.MOCK_LATENCY_MS ?? 18);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const MIME = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8', '.json': 'application/json; charset=utf-8', '.geojson': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.ico': 'image/x-icon',
  '.woff2': 'font/woff2', '.woff': 'font/woff', '.map': 'application/json; charset=utf-8',
};

function sendJson(res, status, payload, req) {
  let buf = Buffer.from(JSON.stringify(payload), 'utf8');
  const headers = { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', 'Access-Control-Allow-Origin': '*' };
  const ae = String(req?.headers?.['accept-encoding'] || '');
  if (buf.length > 20 * 1024 && ae.includes('gzip')) {
    buf = zlib.gzipSync(buf, { level: 5 });
    headers['Content-Encoding'] = 'gzip';
  }
  headers['Content-Length'] = buf.length;
  res.writeHead(status, headers);
  res.end(buf);
}

const DT_RE = /^\d{4}-\d{2}-\d{2}$/;
function pickDt(ds, url, { latestOnly = false } = {}) {
  const raw = url.searchParams.get('dt');
  if (raw == null || raw === '') return { dt: ds.LATEST_DT };
  if (!DT_RE.test(raw) || !ds.DATES.includes(raw)) return { error: [404, `dt 不存在：${raw}（可选 2026-09-01 ~ 2026-09-07）`] };
  if (latestOnly && raw !== ds.LATEST_DT) return { error: [422, `仅支持最新 dt=${ds.LATEST_DT}：${raw}`] };
  return { dt: raw };
}
function intParam(url, key, def) {
  const raw = url.searchParams.get(key);
  if (raw == null || raw === '') return def;
  if (!/^-?\d+$/.test(raw)) return NaN;
  return Number(raw);
}

/** Route an API request (without /api/v1 prefix) to the mock dataset. Returns [status, payload]. */
function route(ds, pathname, url) {
  const seg = pathname.replace(/^\/+|\/+$/g, '').split('/');
  const method = 'GET';
  try {
    // ---- health / meta ----
    if (pathname === '/health') return [200, ds.health()];
    if (pathname === '/meta') return [200, ds.meta()];
    if (pathname === '/kpis') {
      const { dt, error } = pickDt(ds, url); if (error) return error;
      return [200, ds.kpis(dt)];
    }
    // ---- trends ----
    if (pathname === '/trends/daily') {
      const { dt, error } = pickDt(ds, url); if (error) return error;
      const payload = ds.trendsDaily(); payload.dt = dt;
      return [200, payload];
    }
    if (pathname === '/trends/intraday') {
      const { dt, error } = pickDt(ds, url); if (error) return error;
      const scope = url.searchParams.get('scope') || 'city';
      if (!['city', 'district', 'street'].includes(scope)) return [422, { detail: `非法 scope：${scope}` }];
      const id = url.searchParams.get('id') || '';
      if (scope === 'city' && id) return [422, { detail: 'scope=city 时不应传 id' }];
      if ((scope === 'district' || scope === 'street') && !id) return [422, { detail: `scope=${scope} 需要 id` }];
      const out = ds.intraday(scope, id, dt);
      if (out.error) return out.error;
      return [200, out];
    }
    if (seg[0] === 'streets' && seg.length === 3 && seg[2] === 'intraday') {
      const { dt, error } = pickDt(ds, url); if (error) return error;
      const out = ds.intraday('street', decodeURIComponent(seg[1]), dt);
      if (out.error) return out.error;
      return [200, out];
    }
    // ---- districts ----
    if (pathname === '/districts/ranking') {
      const { dt, error } = pickDt(ds, url); if (error) return error;
      const metric = url.searchParams.get('metric') || 'energy';
      const out = ds.ranking(metric, dt);
      if (out.error) return out.error;
      return [200, out];
    }
    if (seg[0] === 'districts' && seg.length === 2) {
      const { dt, error } = pickDt(ds, url); if (error) return error;
      const out = ds.districtDetail(decodeURIComponent(seg[1]), dt);
      if (out.error) return out.error;
      return [200, out];
    }
    // ---- structures ----
    if (pathname === '/pile-types') return [200, ds.pileTypes()];
    if (pathname === '/supply-structure') return [200, ds.supplyStructure()];
    // ---- map ----
    if (pathname === '/map/grid' || pathname === '/map/districts') {
      const slot = intParam(url, 'slot', 0);
      if (!Number.isFinite(slot) || slot < 0 || slot > 96) return [422, { detail: `非法 slot：${url.searchParams.get('slot')}` }];
      const metric = url.searchParams.get('metric') || (slot === 0 ? 'energy' : 'charge_load');
      const { dt, error } = pickDt(ds, url, { latestOnly: slot > 0 }); if (error) return error;
      const out = pathname === '/map/grid' ? ds.mapGrid(metric, slot, dt) : ds.mapDistricts(metric, slot, dt);
      if (out.error) return out.error;
      return [200, out];
    }
    // ---- streets (top before code) ----
    if (pathname === '/streets/top') {
      const { dt, error } = pickDt(ds, url); if (error) return error;
      const metric = url.searchParams.get('metric') || 'energy';
      const limit = intParam(url, 'limit', 10);
      if (!Number.isFinite(limit)) return [422, { detail: '非法 limit' }];
      const xzq = url.searchParams.get('xzq') || '';
      const out = ds.streetTop(metric, xzq, limit, dt);
      if (out.error) return out.error;
      return [200, out];
    }
    if (seg[0] === 'streets' && seg.length === 2) {
      const code = decodeURIComponent(seg[1]);
      const s = ds.streets.find((x) => x.code === code);
      if (!s) return [404, { detail: `未找到街道：${code}` }];
      return [200, { street_code: s.code, street: s.name, xzq_name: s.xzq, grid_cnt: s.gridCnt, pile_cnt: s.pileCnt, capacity_kw: Math.round(s.capacity * 10) / 10, energy_kwh: Math.round(s.energy * 10) / 10, load_peak_kw: Math.round(s.peak * 10) / 10, load_rate: s.loadRate == null ? null : Math.round(s.loadRate * 1e6) / 1e6, vehicle_count: s.dailyVeh, dt: ds.LATEST_DT }];
    }
    // ---- grids ----
    if (seg[0] === 'grids' && seg.length === 2) {
      const out = ds.gridDetail(decodeURIComponent(seg[1]));
      if (out.error) return out.error;
      return [200, out];
    }
    // ---- supply-demand ----
    if (pathname === '/supply-demand/formula') return [200, ds.formula()];
    if (pathname === '/supply-demand') {
      const { dt, error } = pickDt(ds, url); if (error) return error;
      const direction = url.searchParams.get('direction') || 'potential';
      const limit = intParam(url, 'limit', 5);
      if (!Number.isFinite(limit)) return [422, { detail: '非法 limit' }];
      const out = ds.supplyDemand(direction, limit, dt);
      if (out.error) return out.error;
      return [200, out];
    }
    // ---- quality / forecast ----
    if (pathname === '/quality') {
      const { dt, error } = pickDt(ds, url); if (error) return error;
      const payload = ds.quality(); payload.dt = dt;
      return [200, payload];
    }
    if (pathname === '/forecast') {
      const { dt, error } = pickDt(ds, url); if (error) return error;
      const payload = ds.forecast(); payload.dt = dt;
      return [200, payload];
    }
    return [404, { detail: `未知接口：${method} ${pathname}` }];
  } catch (e) {
    console.error('[mock-api] route error', pathname, e);
    return [500, { detail: `mock 内部错误：${e.message}` }];
  }
}

async function proxyUpstream(req, res, upstream, url) {
  try {
    const target = new URL(url.pathname + url.search, upstream);
    const headers = { accept: req.headers.accept || 'application/json' };
    if (req.headers['accept-encoding']) headers['accept-encoding'] = req.headers['accept-encoding'];
    const r = await fetch(target, { method: req.method, headers });
    const buf = Buffer.from(await r.arrayBuffer());
    res.writeHead(r.status, {
      'Content-Type': r.headers.get('content-type') || 'application/json; charset=utf-8',
      'Cache-Control': 'no-store', 'Access-Control-Allow-Origin': '*', 'Content-Length': buf.length,
    });
    res.end(buf);
  } catch (e) {
    sendJson(res, 502, { detail: `上游后端不可用（${upstream}）：${e.message}` }, req);
  }
}

/** Connect-style middleware for Vite dev/preview. */
export function createMockMiddleware() {
  const upstream = process.env.API_UPSTREAM || '';
  return async function cpwMockMiddleware(req, res, next) {
    const rawUrl = req.url || '/';
    if (!rawUrl.startsWith('/api/')) { if (next) return next(); return; }
    const url = new URL(rawUrl, 'http://localhost');
    if (upstream) return proxyUpstream(req, res, upstream, url);
    const pathname = url.pathname.replace(/^\/api\/v1/, '');
    const ds = getDataset();
    await sleep(LATENCY);
    let status, payload;
    try { [status, payload] = route(ds, pathname, url); } catch (e) { [status, payload] = [500, { detail: e.message }]; }
    sendJson(res, status, payload, req);
  };
}

// ---------------------------------------------------------------------------
// standalone static server (dist + mock or proxy)
// ---------------------------------------------------------------------------
function serveStatic(req, res, url) {
  if (req.method !== 'GET' && req.method !== 'HEAD') { res.writeHead(405); res.end(); return; }
  let rel;
  try { rel = decodeURIComponent(url.pathname); } catch { res.writeHead(400); res.end(); return; }
  if (rel === '/') rel = '/index.html';
  let file = path.normalize(path.join(DIST, rel));
  if (!file.startsWith(DIST)) { res.writeHead(403); res.end(); return; }
  let st = fs.existsSync(file) ? fs.statSync(file) : null;
  if (!st || !st.isFile()) {
    // SPA fallback for non-asset routes
    if (path.extname(rel)) { res.writeHead(404, { 'Content-Type': 'text/plain' }); res.end('Not found'); return; }
    file = path.join(DIST, 'index.html');
    st = fs.existsSync(file) ? fs.statSync(file) : null;
  }
  if (!st) {
    res.writeHead(503, { 'Content-Type': 'text/html; charset=utf-8' });
    res.end('<h1>dist/ 尚未构建</h1><p>请先执行 <code>npm run build</code>，再运行 <code>npm run serve:mock</code>。</p>');
    return;
  }
  const ext = path.extname(file).toLowerCase();
  const headers = { 'Content-Type': MIME[ext] || 'application/octet-stream', 'Content-Length': st.size };
  if (file.endsWith('index.html')) headers['Cache-Control'] = 'no-cache';
  else if (file.includes(`${path.sep}assets${path.sep}`)) headers['Cache-Control'] = 'public, max-age=31536000, immutable';
  else headers['Cache-Control'] = 'no-cache';
  res.writeHead(200, headers);
  if (req.method === 'HEAD') { res.end(); return; }
  fs.createReadStream(file).pipe(res);
}

export async function startStandalone() {
  const port = Number(process.env.PORT || 4173);
  const upstream = process.env.API_UPSTREAM || '';
  const t0 = Date.now();
  const ds = getDataset();
  console.log(`[mock-api] dataset ready in ${Date.now() - t0}ms: ${ds.counts.grids} grids, ${ds.counts.pileGrids} pile grids, ${ds.counts.streets} streets, piles=${ds.counts.pileTotal}, capacity=${ds.counts.capacity}, energy=${ds.counts.energy}, stations=${ds.counts.stations}`);
  const server = http.createServer(async (req, res) => {
    const url = new URL(req.url || '/', 'http://localhost');
    if (url.pathname.startsWith('/api/')) {
      if (upstream) return proxyUpstream(req, res, upstream, url);
      const pathname = url.pathname.replace(/^\/api\/v1/, '');
      if (process.env.MOCK_LATENCY_MS !== '0') await sleep(LATENCY);
      let status, payload;
      try { [status, payload] = route(ds, pathname, url); } catch (e) { [status, payload] = [500, { detail: e.message }]; }
      return sendJson(res, status, payload, req);
    }
    return serveStatic(req, res, url);
  });
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(port, '127.0.0.1', resolve);
  });
  console.log(`[mock-api] listening on http://127.0.0.1:${port}  ${upstream ? `(API proxy -> ${upstream})` : '(contract mock /api/v1)'}`);
  return server;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  startStandalone().catch((e) => { console.error('[mock-api] failed to start', e); process.exit(1); });
}
