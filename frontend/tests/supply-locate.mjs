/**
 * Live verification: clicking a supply-demand row must switch to grid/snapshot/energy,
 * center & zoom the map on that grid, draw a highlight ring, and open its detail overlay.
 *   DASH_URL=http://127.0.0.1:18000/ node tests/supply-locate.mjs
 */
import { chromium } from 'playwright-core';
import fs from 'node:fs';
import path from 'node:path';

const base = process.env.DASH_URL || 'http://127.0.0.1:18000/';
const results = [];
const check = (name, cond, detail = '') => { results.push({ name, pass: !!cond, detail: detail == null ? '' : String(detail).slice(0, 600) }); console.log(`${cond ? 'PASS' : 'FAIL'}  ${name}${detail ? ' — ' + String(detail).slice(0, 260) : ''}`); };
const browser = await chromium.launch({ channel: 'msedge', headless: true });
const ctx = await browser.newContext({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
const page = await ctx.newPage();
const errors = [];
page.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') errors.push(m.text()); });
page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
await page.goto(base, { waitUntil: 'domcontentloaded' });
await page.waitForFunction(() => {
  const S = window.__CPW_DEBUG__?.state; return S?.booted === true && S.mapData?.slot === 0 && S.mapData?.points?.length === 28110
    && S.supplyDemand?.potential?.data?.items?.length === 5 && S.supplyDemand?.idle?.data?.items?.length === 5 && !!window.__CPW_DEBUG__?.charts?.map;
}, null, { timeout: 30000 });

const inspect = () => page.evaluate(() => {
  const S = window.__CPW_DEBUG__.state; const chart = window.__CPW_DEBUG__.charts.map;
  const opt = chart.getOption(); const geo = (opt.geo || [])[0] || {};
  const s2 = (opt.series || [])[1] || {};
  const loc = S.mapLocate; const px = loc && Number.isFinite(loc.lon) ? window.__CPW_DEBUG__.mapToPixel(loc.lon, loc.lat) : null;
  const rect = chart.getDom().getBoundingClientRect();
  const st = window.__CPW_DEBUG__.getMapOption ? null : null;
  return { date: S.date, focusGrid: S.focusGrid, mapMode: S.mapMode, slot: S.slot, dailyMetric: S.dailyMetric,
    mapDt: S.mapData?.dt, mapModeData: S.mapData?.mode, mapPoints: S.mapData?.points?.length,
    locate: loc ? { grid_id: loc.grid_id, lon: loc.lon, lat: loc.lat, seq: loc.seq } : null,
    center: geo.center || null, zoom: geo.zoom, seriesCount: (opt.series || []).length, ringName: s2.name, ringData: s2.data || [], ringItems: (s2.data || []).length,
    detailType: S.detail.type, detailId: S.detail.id, detailStatus: S.detail.status, detailGrid: S.detail.data?.grid_id,
    pixel: px ? [Number(px[0]), Number(px[1])] : null, chartSize: [Math.round(rect.width), Math.round(rect.height)],
    selectedRow: Array.from(document.querySelectorAll('.sd-row.is-selected')).map((e) => e.getAttribute('data-grid')),
    detailVisible: !!document.querySelector('[data-testid="detail-grid-id"]') };
});
const waitLocate = (gridId, seq) => page.waitForFunction(({ gridId, seq }) => {
  const S = window.__CPW_DEBUG__.state; const chart = window.__CPW_DEBUG__.charts.map; const opt = chart?.getOption(); const geo = (opt?.geo || [])[0] || {};
  return S.focusGrid === gridId && S.mapLocate?.grid_id === gridId && S.mapLocate?.seq === seq && S.slot === 0 && S.mapMode === 'grid' && S.dailyMetric === 'energy'
    && S.mapData?.mode === 'grid' && S.mapData?.slot === 0 && S.mapData?.metricKey === 'energy' && S.mapData?.points?.length === 28110
    && geo.zoom === 8 && Array.isArray(geo.center) && Math.abs(geo.center[0] - S.mapLocate.lon) < 1e-6 && Math.abs(geo.center[1] - S.mapLocate.lat) < 1e-6
    && ((opt?.series || [])[1]?.data || []).length === 1 && S.detail.type === 'grid' && S.detail.id === gridId && S.detail.status === 'ready';
}, { gridId, seq }, { timeout: 30000 });
const insideCenter = (s) => {
  const [x, y] = s.pixel || [-1, -1]; const [w, h] = s.chartSize;
  return x >= 0 && x <= w && y >= 0 && y <= h && Math.abs(x - 0.395 * w) <= 8 && Math.abs(y - 0.51 * h) <= 8;
};
const shotDir = path.resolve('screenshots/live'); fs.mkdirSync(shotDir, { recursive: true });
const artDir = path.resolve('tests/.artifacts/live'); fs.mkdirSync(artDir, { recursive: true });

// 1) Potential-demand row (no-pile grid) from the default snapshot.
const pot = await page.evaluate(() => window.__CPW_DEBUG__.state.supplyDemand.potential.data.items.find((x) => x.grid_id === '135_166'));
await page.locator('[data-testid="supply-row-135_166"]').click();
await waitLocate('135_166', 1);
let s = await inspect();
check('potential row click opens grid detail overlay', s.detailType === 'grid' && s.detailId === '135_166' && s.detailStatus === 'ready' && s.detailVisible, JSON.stringify({ detailId: s.detailId, detailStatus: s.detailStatus, visible: s.detailVisible }));
check('row is marked selected', s.selectedRow.includes('135_166'), JSON.stringify(s.selectedRow));
check('map switched to grid/slot0/energy snapshot', s.mapMode === 'grid' && s.slot === 0 && s.dailyMetric === 'energy' && s.mapDt === s.date && s.mapModeData === 'grid' && s.mapPoints === 28110, JSON.stringify({ mode: s.mapMode, slot: s.slot, metric: s.dailyMetric, points: s.mapPoints }));
check('map geo center/zoom = selected grid / zoom 8', s.locate?.grid_id === '135_166' && Math.abs(s.center?.[0] - pot.lon) < 1e-6 && Math.abs(s.center?.[1] - pot.lat) < 1e-6 && s.zoom === 8, JSON.stringify({ center: s.center, zoom: s.zoom, target: [pot.lon, pot.lat] }));
check('map highlight ring series has exactly the target', s.seriesCount === 2 && s.ringName === '定位网格' && s.ringItems === 1 && s.ringData[0]?.[2] === '135_166' && Math.abs(s.ringData[0]?.[0] - pot.lon) < 1e-4 && Math.abs(s.ringData[0]?.[1] - pot.lat) < 1e-4, JSON.stringify(s.ringData));
check('target projects to the map center (inside chart)', insideCenter(s), JSON.stringify({ pixel: s.pixel, size: s.chartSize }));
await page.screenshot({ path: path.join(shotDir, 'supply-locate-135_166.png') });

// 2) Idle row from district mode: must switch back to grid mode, slot0, energy, re-center on that idle grid.
await page.locator('[data-testid="map-mode-district"]').click();
await page.waitForFunction(() => { const S = window.__CPW_DEBUG__.state; return S.mapMode === 'district' && S.mapData?.mode === 'district' && S.mapData?.items?.length === 16; }, null, { timeout: 20000 });
await page.locator('[data-testid="supply-tab-idle"]').click();
await page.waitForFunction(() => window.__CPW_DEBUG__.state.supplyDemand.idle.data?.items?.length === 5 && window.__CPW_DEBUG__.state.supplyDirection === 'idle', null, { timeout: 20000 });
const idle = await page.evaluate(() => window.__CPW_DEBUG__.state.supplyDemand.idle.data.items.find((x) => x.grid_id === '155_102'));
await page.locator('[data-testid="supply-row-155_102"]').click();
await waitLocate('155_102', 2);
s = await inspect();
check('idle row (from district mode) opens detail', s.detailType === 'grid' && s.detailId === '155_102' && s.detailStatus === 'ready' && s.detailVisible, JSON.stringify({ detailId: s.detailId, detailStatus: s.detailStatus }));
check('idle row switches district→grid/slot0/energy', s.mapMode === 'grid' && s.slot === 0 && s.dailyMetric === 'energy' && s.mapDt === s.date && s.mapPoints === 28110, JSON.stringify({ mode: s.mapMode, slot: s.slot, metric: s.dailyMetric, points: s.mapPoints }));
check('idle row re-centers map on 155_102 at zoom 8', s.locate?.grid_id === '155_102' && Math.abs(s.center?.[0] - idle.lon) < 1e-6 && Math.abs(s.center?.[1] - idle.lat) < 1e-6 && s.zoom === 8, JSON.stringify({ center: s.center, zoom: s.zoom, target: [idle.lon, idle.lat] }));
check('idle highlight ring has exactly 155_102', s.ringName === '定位网格' && s.ringItems === 1 && s.ringData[0]?.[2] === '155_102', JSON.stringify(s.ringData));
check('idle target projects to the map center (inside chart)', insideCenter(s), JSON.stringify({ pixel: s.pixel, size: s.chartSize }));
await page.screenshot({ path: path.join(shotDir, 'supply-locate-155_102.png') });

check('no console errors/warnings during locate flow', errors.length === 0, errors.slice(0, 2).join(' | '));
await browser.close();
const passed = results.filter((r) => r.pass).length, failed = results.length - passed;
fs.writeFileSync(path.join(artDir, 'supply-locate.json'), JSON.stringify({ when: new Date().toISOString(), url: base, passed, failed, results }, null, 1));
console.log(`\nSUPPLY LOCATE: ${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
