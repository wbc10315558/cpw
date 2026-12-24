/**
 * End-to-end verification against the production build (dist/) served with the
 * dev mock API: three viewport sizes, map zoom preservation, scatter/district
 * clicks, street drilldown, supply-demand linkage, timeline/playback (including a
 * throttled-frame test), KPI/panel definition modals, tooltips, refresh fallback,
 * per-panel error isolation, console errors and layout clipping.
 *
 *   node dev/mock-api.mjs           (terminal 1, port 4173)
 *   node tests/e2e.mjs              (terminal 2)
 *
 * Env: DASH_URL (default http://127.0.0.1:4173/), EDGE_PATH optional.
 */
import { chromium } from 'playwright-core';
import fs from 'node:fs';
import path from 'node:path';

const URL_BASE = process.env.DASH_URL || 'http://127.0.0.1:4173/';
// RUN_TAG=live → screenshots/live + tests/.artifacts/live (keeps mock artifacts separate)
const RUN_TAG = process.env.RUN_TAG || '';
const SHOTS = RUN_TAG ? path.resolve('screenshots', RUN_TAG) : path.resolve('screenshots');
const ART = RUN_TAG ? path.resolve('tests/.artifacts', RUN_TAG) : path.resolve('tests/.artifacts');
fs.mkdirSync(SHOTS, { recursive: true });
fs.mkdirSync(ART, { recursive: true });

const results = [];
let failures = 0;
function check(name, cond, detail = '') {
  const pass = !!cond;
  if (!pass) failures++;
  results.push({ name, pass, detail: detail == null ? '' : String(detail).slice(0, 500) });
  console.log(`${pass ? 'PASS' : 'FAIL'}  ${name}${detail ? `  — ${String(detail).slice(0, 240)}` : ''}`);
}
const approx = (a, b, eps = 1e-6) => Math.abs(Number(a) - Number(b)) <= eps;
const near = (a, b, eps = 1.5) => Math.abs(Number(a) - Number(b)) <= eps;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const browser = await chromium.launch({ channel: 'msedge', headless: true, args: ['--disable-features=msEdgeSidebarV2'] });

function track(page) {
  const bag = { errors: [], warnings: [], requests: [] };
  page.on('console', (m) => { if (m.type() === 'error') bag.errors.push(m.text()); else if (m.type() === 'warning') bag.warnings.push(m.text()); });
  page.on('pageerror', (e) => bag.errors.push('pageerror: ' + e.message));
  page.on('request', (r) => { try { bag.requests.push(new URL(r.url()).origin); } catch (e) { /* ignore */ } });
  return bag;
}

async function newPage(viewport, init) {
  const ctx = await browser.newContext({ viewport, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  page.setDefaultTimeout(14000);
  const bag = track(page);
  if (init) await page.addInitScript(init);
  await page.goto(URL_BASE, { waitUntil: 'domcontentloaded' });
  return { ctx, page, bag };
}

async function waitAll(page) {
  await page.waitForFunction(() => {
    const S = window.__CPW_DEBUG__ && window.__CPW_DEBUG__.state;
    if (!S || !S.booted || !S.mapData || S.mapData.slot !== 0) return false;
    const ready = (r) => r && r.status === 'ready';
    return ready(S.health) && ready(S.meta) && ready(S.kpis) && ready(S.pileTypes) && ready(S.supplyStructure) && ready(S.weekly)
      && ready(S.quality) && ready(S.forecast) && ready(S.supplyFormula) && ready(S.rankingCache[S.rankingMetric])
      && ready(S.streetTopCache[S.streetMetric + '|']) && ready(S.intradayCache[S.intradayKey])
      && ready(S.supplyDemand.potential) && ready(S.supplyDemand.idle) && S.mapStatus === 'ready';
  }, null, { timeout: 16000 });
  await page.waitForTimeout(550);
}

async function ms(page) {
  return page.evaluate(() => {
    const S = window.__CPW_DEBUG__.state;
    const c = window.__CPW_DEBUG__.charts.map;
    const o = c.getOption();
    const g = (o.geo && o.geo[0]) || null;
    const s = (o.series && o.series[0]) || null;
    return {
      slot: S.slot, mode: S.mapMode, cooldown: 0, metricKey: S.mapData && S.mapData.metricKey,
      dataMode: S.mapData && S.mapData.mode, dataSlot: S.mapData && S.mapData.slot,
      points: S.mapData && S.mapData.points ? S.mapData.points.length : null,
      items: S.mapData && S.mapData.items ? S.mapData.items.length : null,
      stats: S.mapData && S.mapData.stats, vmax: S.mapData && S.mapData.metric && S.mapData.metric.vmax,
      zoom: g ? g.zoom : s ? s.zoom : null, center: g ? g.center : s ? s.center : null,
      seriesTypes: (o.series || []).map((x) => x.type), seriesCount: (o.series || []).length,
      geoRegions: g && g.regions ? g.regions.map((r) => r.name) : [],
      geoHighlight: g && g.regions ? g.regions.filter((r) => r.itemStyle && r.itemStyle.borderColor === '#8ecbff').map((r) => r.name) : [],
      mapData: s && s.data ? s.data.map((d) => ({ name: d.name, raw: d.raw, t: d.value, borderColor: d.itemStyle && d.itemStyle.borderColor, areaColor: d.itemStyle && d.itemStyle.areaColor })) : null,
      focusDistrict: S.focusDistrict, focusStreet: S.focusStreet && S.focusStreet.street, focusGrid: S.focusGrid,
      detailType: S.detail.type, detailId: S.detail.id, detailStatus: S.detail.status,
      topFilter: S.topFilter, intradayKey: S.intradayKey, streetTopKey: S.streetMetric + '|' + (S.topFilter || ''),
      playing: S.playing, playWaiting: S.playWaiting, playError: S.playError,
      mapStatus: S.mapStatus, mapError: S.mapError,
      intradayCursor: (() => { try { const ch = window.__CPW_DEBUG__.charts.intraday.getOption(); const s0 = ch.series && ch.series[0]; return s0 && s0.markLine && s0.markLine.data && s0.markLine.data[0] ? s0.markLine.data[0].xAxis : null; } catch (e) { return null; } })(),
      intradaySeries: (() => { try { const ch = window.__CPW_DEBUG__.charts.intraday.getOption(); return (ch.series || []).map((x) => ({ name: x.name, markArea: !!(x.markArea && x.markArea.data && x.markArea.data.length) })); } catch (e) { return []; } })(),
      weeklyBars: (() => { try { const ch = window.__CPW_DEBUG__.charts.weekly.getOption(); return ((ch.series || []).find((x) => x.type === 'bar') || {}).data?.length || 0; } catch (e) { return 0; } })(),
      forecastSeries: (() => { try { const ch = window.__CPW_DEBUG__.charts.forecast.getOption(); return (ch.series || []).map((x) => x.name); } catch (e) { return []; } })(),
    };
  });
}

async function geoPoint(page, lon, lat) {
  return page.evaluate(([lo, la]) => {
    const c = window.__CPW_DEBUG__.charts.map;
    const px = window.__CPW_DEBUG__.mapToPixel(lo, la);
    const el = document.querySelector('[data-testid="map-chart"]');
    const r = el.getBoundingClientRect();
    return { x: r.left + px[0] * (r.width / el.clientWidth), y: r.top + px[1] * (r.height / el.clientHeight) };
  }, [lon, lat]);
}
async function wheelZoom(page, times = 3) {
  await page.mouse.move(900, 520);
  for (let i = 0; i < times; i++) { await page.mouse.wheel(0, -260); await page.waitForTimeout(140); }
  await page.waitForTimeout(450);
}
async function seekTo(page, slot) {
  await page.locator('[data-testid="slot-slider"]').evaluate((el, v) => {
    el.value = String(v);
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
  }, slot);
}
async function waitSlot(page, slot, timeout = 10000) {
  await page.waitForFunction((s) => {
    const S = window.__CPW_DEBUG__.state;
    return S.slot === s && S.mapData && S.mapData.slot === s && S.mapStatus === 'ready';
  }, slot, { timeout });
  await page.waitForTimeout(320);
}
async function waitModalClosed(page) {
  await page.waitForFunction(() => !window.__CPW_DEBUG__.state.modal.open, null, { timeout: 5000 });
  await page.waitForTimeout(150);
}
async function openDef(page, testid) {
  await page.locator(`[data-testid="${testid}"]`).click();
  await page.waitForSelector('[data-testid="modal"]', { state: 'visible' });
  await page.waitForTimeout(250);
}
async function closeModal(page) {
  await page.locator('[data-testid="modal-close"]').click();
  await waitModalClosed(page);
}

// ===========================================================================
// A. three resolutions: layout, no scroll, no clipping, min font, screenshots
// ===========================================================================
const layoutReport = {};
for (const [w, h, name] of [[1920, 1080, '01-overview-1920x1080.png'], [1366, 768, '01-overview-1366x768.png'], [2560, 1440, '01-overview-2560x1440.png']]) {
  const { ctx, page, bag } = await newPage({ width: w, height: h });
  await waitAll(page);
  await page.waitForTimeout(350);
  const info = await page.evaluate(() => {
    const S = window.__CPW_DEBUG__.state;
    const rect = (sel) => { const e = document.querySelector(sel); if (!e) return null; const r = e.getBoundingClientRect(); return { x: +r.x.toFixed(2), y: +r.y.toFixed(2), w: +r.width.toFixed(2), h: +r.height.toFixed(2) }; };
    const sel = '.panel, .kpi-card, .timeline, .topbar, .map-detail, .map-legend, .map-tools';
    const overflow = [];
    for (const e of document.querySelectorAll(sel)) {
      if (e.scrollHeight > e.clientHeight + 2 || e.scrollWidth > e.clientWidth + 2) overflow.push({ cls: String(e.className).split(' ').slice(0, 2).join('.'), sh: e.scrollHeight, ch: e.clientHeight, sw: e.scrollWidth, cw: e.clientWidth });
    }
    const small = [];
    const walk = (el) => { for (const n of el.childNodes) { if (n.nodeType === 3 && n.textContent.trim()) { const fs = parseFloat(getComputedStyle(el).fontSize); if (fs < 11) small.push({ fs, text: n.textContent.trim().slice(0, 24) }); } else if (n.nodeType === 1) { if (getComputedStyle(n).display !== 'none') walk(n); } } };
    walk(document.body);
    return {
      innerW: innerWidth, innerH: innerHeight, scrollH: document.documentElement.scrollHeight, scrollW: document.documentElement.scrollWidth,
      bodyScrollH: document.body.scrollHeight,
      stage: rect('#stage'), topbar: rect('.topbar'), kpiStrip: rect('.kpis'), map: rect('.map-panel'), bottom: rect('.bottom'), timeline: rect('.timeline'),
      overflow, small,
      kpiCount: document.querySelectorAll('.kpi-card').length,
      rankRows: document.querySelectorAll('.rank-row').length,
      streetRows: document.querySelectorAll('.st-row').length,
      supplyRows: document.querySelectorAll('.sd-row').length,
      canvases: document.querySelectorAll('canvas').length,
      debugCharts: Object.keys(window.__CPW_DEBUG__.charts || {}).length,
      fallbacks: Object.keys(window.__CPW_DEBUG__.apiStatus.fallbacks).length,
      errors: Object.keys(window.__CPW_DEBUG__.apiStatus.errors).length,
      dataTime: (S.health.data && S.health.data.data && S.health.data.data.data_time) || '',
      timings: { core: Math.round(S.timings.coreReadyAt - S.timings.bootStart), ready: Math.round(S.timings.readyAt - S.timings.bootStart), mapSetOptionMs: S.timings.lastMapSetOptionMs },
    };
  });
  const scale = Math.min(w / 1920, h / 1080);
  check(`${w}x${h}: scrollHeight <= innerHeight + 2`, info.scrollH <= info.innerH + 2 && info.scrollW <= info.innerW + 2, `scroll ${info.scrollW}x${info.scrollH} / viewport ${info.innerW}x${info.innerH}`);
  check(`${w}x${h}: stage scaled to ${scale.toFixed(4)} (no reflow)`, info.stage && near(info.stage.w, 1920 * scale, 1.2) && near(info.stage.h, 1080 * scale, 1.2) && near(info.stage.x, (w - 1920 * scale) / 2, 1.2) && near(info.stage.y, (h - 1080 * scale) / 2, 1.2), JSON.stringify(info.stage));
  check(`${w}x${h}: 8 KPI + 16 rank + 10 street + 5 supply + 4 chart canvases`, info.kpiCount === 8 && info.rankRows === 16 && info.streetRows === 10 && info.supplyRows === 5 && info.canvases >= 4 && info.debugCharts === 4, `kpi ${info.kpiCount}, rank ${info.rankRows}, street ${info.streetRows}, supply ${info.supplyRows}, canvas ${info.canvases}, instances ${info.debugCharts}`);
  check(`${w}x${h}: no clipped panels/overlays`, info.overflow.length === 0, JSON.stringify(info.overflow));
  check(`${w}x${h}: minimum font size >= 11px`, info.small.length === 0, JSON.stringify(info.small.slice(0, 6)));
  check(`${w}x${h}: no fallback/error at healthy load`, info.fallbacks === 0 && info.errors === 0, `fallbacks ${info.fallbacks}, errors ${info.errors}`);
  check(`${w}x${h}: data time comes from /health`, info.dataTime === '2026-09-07 23:45:00', info.dataTime);
  const ext = [...new Set(bag.requests)].filter((o) => o !== new URL(URL_BASE).origin);
  check(`${w}x${h}: all requests are same-origin (no CDN/tiles)`, ext.length === 0, ext.join(','));
  check(`${w}x${h}: no console errors / page errors`, bag.errors.length === 0, bag.errors.join(' | '));
  check(`${w}x${h}: no console warnings`, bag.warnings.length === 0, bag.warnings.join(' | '));
  await page.screenshot({ path: path.join(SHOTS, name) });
  layoutReport[`${w}x${h}`] = info;
  console.log(`  timings ${w}x${h}:`, JSON.stringify(info.timings));
  await ctx.close();
}

// ===========================================================================
// B. full interaction flow at 1920x1080
// ===========================================================================
const { ctx, page, bag } = await newPage({ width: 1920, height: 1080 });
await waitAll(page);
let st = await ms(page);
check('initial: grid scatter on 28,110 points, snapshot slot 0', st.mode === 'grid' && st.points === 28110 && st.seriesTypes.every((t) => t === 'scatter') && st.stats.colored === 28110 && st.stats.universe === 28110, JSON.stringify({ points: st.points, stats: st.stats }));
check('initial: legend has 5 ticks + p99 vmax note', (await page.locator('[data-testid="map-legend"] .ml-ticks span').count()) === 5 && (await page.locator('[data-testid="map-legend"]').innerText()).includes('p99'), 'ticks=' + await page.locator('[data-testid="map-legend"] .ml-ticks span').count());
check('initial: metric tabs 5 daily and 4 intraday series incl. markArea', (await page.locator('.mt-seg [data-testid^="map-metric-"]').count()) === 5 && st.intradaySeries.some((s) => s.markArea) && st.weeklyBars === 7, JSON.stringify(st.intradaySeries));
check('initial: supply top5 scores distinct, potential = no-pile', await page.evaluate(() => { const S = window.__CPW_DEBUG__.state; const it = S.supplyDemand.potential.data.items; return it.length === 5 && new Set(it.map((x) => x.score)).size === 5 && it.every((x) => x.pile_cnt === 0); }), '');
check('initial: forecast chips & band series present', (await page.locator('[data-testid="forecast-chips"] .chip').count()) === 5 && st.forecastSeries.includes('误差带') && st.forecastSeries.includes('实际') && st.forecastSeries.includes('预测'), st.forecastSeries.join(','));

// --- B1. scatter click -> grid detail --------------------------------------
const clickTarget = await page.evaluate(() => {
  const S = window.__CPW_DEBUG__.state;
  const pts = S.mapData.points;
  let best = pts[0];
  for (const p of pts) { if (p[2] > best[2]) best = p; }
  const c = window.__CPW_DEBUG__.charts.map;
  const px = c.convertToPixel({ geoIndex: 0 }, [best[0], best[1]]);
  const el = document.querySelector('[data-testid="map-chart"]'); const r = el.getBoundingClientRect();
  return { id: best[4], raw: best[3], x: r.left + px[0] * (r.width / el.clientWidth), y: r.top + px[1] * (r.height / el.clientHeight) };
});
await page.mouse.click(clickTarget.x, clickTarget.y);
await page.waitForFunction(() => { const S = window.__CPW_DEBUG__.state; return S.detail.type === 'grid' && S.detail.status === 'ready'; }, null, { timeout: 8000 });
await page.waitForTimeout(350);
st = await ms(page);
const detailText = await page.locator('[data-testid="map-detail"]').innerText();
check('scatter click opens grid detail overlay via /grids/{id}', st.focusGrid && st.detailType === 'grid' && st.detailStatus === 'ready' && st.detailId === st.focusGrid, `${clickTarget.id} -> ${st.focusGrid}`);
check('grid detail overlay shows fields + HBase cpw:grid_latest verification + sources', ['网格详情', '充电桩', '装机容量', '平均负载率', '日均车流', '车桩比', 'HBase', 'cpw:grid_latest', 'ads_grid_snapshot'].every((t) => detailText.includes(t)), detailText.slice(0, 120).replace(/\n/g, ' '));
const gridDetail = await page.evaluate(() => window.__CPW_DEBUG__.state.detail.data);
check('grid detail payload matches contract fields', gridDetail && gridDetail.grid_id === st.focusGrid && typeof gridDetail.xzq_name === 'string' && ['ok', 'unavailable', 'not_found'].includes(gridDetail.hbase_status) && Array.isArray(gridDetail.sources), JSON.stringify({ xzq: gridDetail.xzq_name, jd: gridDetail.jd_name, hbase: gridDetail.hbase_status }));
await page.screenshot({ path: path.join(SHOTS, '02-grid-detail.png') });
await page.locator('.md-close').click();
await page.waitForFunction(() => window.__CPW_DEBUG__.state.detail.type === null, null, { timeout: 4000 });
await page.waitForTimeout(250);
st = await ms(page);
check('closing detail clears selection back to city', st.focusDistrict === null && st.focusGrid === null && st.detailType === null, '');

// --- B2. zoom + metric switch preserves zoom (grid) ------------------------
await wheelZoom(page, 4);
st = await ms(page);
const z1 = st.zoom, c1 = st.center;
check('wheel zoom changes geo zoom', z1 > 1.05, `zoom=${z1}`);
await page.locator('[data-testid="map-metric-load_rate"]').click();
await page.waitForFunction(() => { const S = window.__CPW_DEBUG__.state; return S.mapData.metricKey === 'load_rate' && S.mapData.slot === 0 && S.mapStatus === 'ready'; }, null, { timeout: 8000 });
await page.waitForTimeout(350);
st = await ms(page);
check('metric switch energy→load_rate keeps zoom & center', approx(st.zoom, z1, 1e-6) && approx(st.center[0], c1[0], 1e-6) && approx(st.center[1], c1[1], 1e-6), `zoom ${z1} -> ${st.zoom}`);
check('load_rate: 5,000 colored, 23,110 undefined omitted, zeros shown', st.points === 5000 && st.stats.colored === 5000 && st.stats.undefined === 23110 && st.stats.universe === 28110, JSON.stringify(st.stats));
const lrLegend = await page.locator('[data-testid="map-legend"]').innerText();
check('load_rate legend labels %, p99 vmax, zero/undefined notes', lrLegend.includes('平均负载率') && lrLegend.includes('平均负载率') && lrLegend.includes('%') && lrLegend.includes('零值') && lrLegend.includes('23,110') && lrLegend.includes('无定义'), lrLegend.replace(/\n/g, ' | ').slice(0, 160));
await page.locator('[data-testid="map-metric-energy"]').click();
await page.waitForFunction(() => { const S = window.__CPW_DEBUG__.state; return S.mapData.metricKey === 'energy' && S.mapStatus === 'ready'; }, null, { timeout: 8000 });
await page.waitForTimeout(350);
st = await ms(page);
check('metric switch back load_rate→energy keeps zoom & center', approx(st.zoom, z1, 1e-6) && st.points === 28110, `zoom ${st.zoom}`);

// --- B3. district mode (notMerge), click district -> links ----------------
await page.locator('[data-testid="map-mode-district"]').click();
await page.waitForFunction(() => { const S = window.__CPW_DEBUG__.state; return S.mapMode === 'district' && S.mapData.mode === 'district' && S.mapStatus === 'ready'; }, null, { timeout: 8000 });
await page.waitForTimeout(400);
st = await ms(page);
check('district mode rebuilds chart to choropleth (16 regions)', st.seriesTypes.join() === 'map' && st.seriesCount === 1 && st.items === 16 && st.mapData.length === 16, `series=${st.seriesTypes}`);
check('district choropleth uses palette colors (no undefined)', st.mapData.every((d) => d.areaColor && d.areaColor.startsWith('rgb(')) && st.stats.universe === 16 && st.stats.colored === 16, st.mapData.slice(0, 2).map((d) => d.areaColor).join(','));
await wheelZoom(page, 2);
st = await ms(page);
const dz = st.zoom, dc = st.center;
check('district map is roamable', dz != null && dz > 1.02, `zoom=${dz}`);
await page.locator('[data-testid="map-metric-load_rate"]').click();
await page.waitForFunction(() => { const S = window.__CPW_DEBUG__.state; return S.mapData.mode === 'district' && S.mapData.metricKey === 'load_rate' && S.mapStatus === 'ready'; }, null, { timeout: 8000 });
await page.waitForTimeout(350);
st = await ms(page);
check('district metric switch keeps zoom & center', approx(st.zoom, dz, 1e-5) && approx(st.center[0], dc[0], 1e-5), `zoom ${dz} -> ${st.zoom}`);
await page.locator('[data-testid="map-metric-energy"]').click();
await page.waitForFunction(() => { const S = window.__CPW_DEBUG__.state; return S.mapData.mode === 'district' && S.mapData.metricKey === 'energy' && S.mapStatus === 'ready'; }, null, { timeout: 8000 });
await page.waitForTimeout(400);
// reset zoom so the district is easy to click precisely, then click 黄浦区
await page.locator('[data-testid="map-reset-zoom"]').click();
await page.waitForTimeout(500);
st = await ms(page);
check('reset view restores district zoom to 1', approx(st.zoom, 1, 1e-6), `zoom=${st.zoom}`);
const hp = await geoPoint(page, 121.486, 31.224);
await page.mouse.click(hp.x, hp.y);
await page.waitForFunction(() => { const S = window.__CPW_DEBUG__.state; return S.focusDistrict === '黄浦区' && S.detail.type === 'district' && S.detail.status === 'ready'; }, null, { timeout: 8000 });
await page.waitForTimeout(550);
st = await ms(page);
check('choropleth click selects 黄浦区 and loads /districts/{name}', st.focusDistrict === '黄浦区' && st.detailId === '黄浦区' && st.detailStatus === 'ready', `${st.focusDistrict}/${st.detailStatus}`);
const dText = await page.locator('[data-testid="map-detail"]').innerText();
check('district detail shows aggregate fields', ['行政区详情', '黄浦区', '陆域网格', '充电桩', '装机容量', '平均负载率', '日充电量', '日均车流'].every((t) => dText.includes(t)), dText.slice(0, 90).replace(/\n/g, ' '));
check('selected district highlighted on choropleth', (st.mapData.find((d) => d.name === '黄浦区') || {}).borderColor === '#f4faff', (st.mapData.find((d) => d.name === '黄浦区') || {}).borderColor);
check('district selection filters street Top10 to 黄浦区 (10 streets)', await page.evaluate(() => { const S = window.__CPW_DEBUG__.state; const r = S.streetTopCache['energy|黄浦区']?.data; return r && r.scope.xzq === '黄浦区' && r.total === 10 && r.items.length === 10 && r.items.every((i) => i.xzq_name === '黄浦区'); }), '');
const streetTopText = await page.locator('[data-testid="panel-street-top"]').innerText();
check('street panel scope pill shows 黄浦区 ×', (await page.locator('[data-testid="street-scope"]').innerText()).includes('黄浦区') && (await page.locator('[data-testid="street-scope"]').innerText()).includes('×'), (await page.locator('[data-testid="street-scope"]').innerText()).replace(/\n/g, ' '));
check('intraday chart switches to 黄浦区 curve', (await page.locator('[data-testid="intraday-scope"]').innerText()).trim() === '黄浦区' && (await page.evaluate(() => window.__CPW_DEBUG__.state.intradayKey)) === 'district|黄浦区', (await page.locator('[data-testid="intraday-scope"]').innerText()).trim());
check('rank row shows selected state for 黄浦区', await page.locator('[data-testid="rank-row-黄浦区"]').evaluate((el) => el.classList.contains('is-selected')), '');
await page.screenshot({ path: path.join(SHOTS, '03-district-huangpu.png') });

// --- B4. street drilldown -> bottom curve -> back to district/city ---------
const firstRow = page.locator('[data-testid="street-list"] .st-row').first();
const streetName = await firstRow.getAttribute('data-street');
const streetCode = (await firstRow.getAttribute('data-testid')).replace('street-row-', '');
await firstRow.click();
await page.waitForFunction((code) => { const S = window.__CPW_DEBUG__.state; return S.focusStreet && S.focusStreet.street_code === code && S.intradayKey === 'street|' + code && S.intradayCache[S.intradayKey]?.status === 'ready'; }, streetCode, { timeout: 8000 });
await page.waitForTimeout(550);
st = await ms(page);
check('street click drills bottom intraday curve to that street', st.focusStreet === streetName && st.intradayKey === 'street|' + streetCode && (await page.locator('[data-testid="intraday-scope"]').innerText()).trim() === streetName, `${streetName} (${streetCode})`);
check('street click keeps Top10 scope (黄浦区) and filters the 10 rows', st.topFilter === '黄浦区' && st.streetTopKey === 'energy|黄浦区', `topFilter=${st.topFilter}`);
check('street row shows selected state + district detail drill note', await page.locator(`[data-testid="street-row-${streetCode}"]`).evaluate((el) => el.classList.contains('is-selected')) && (await page.locator('[data-testid="map-detail"]').innerText()).includes('已下钻街道'), '');
const intrScope = await page.evaluate(() => window.__CPW_DEBUG__.state.intradayCache[window.__CPW_DEBUG__.state.intradayKey].data.scope);
check('street intraday response scope = street with code & street label', intrScope.type === 'street' && (intrScope.id === streetCode || intrScope.id === streetName) && intrScope.label === streetName, JSON.stringify(intrScope));
await page.screenshot({ path: path.join(SHOTS, '04-street-drilldown.png') });
await page.locator('.md-drill .link-btn').click();
await page.waitForFunction(() => { const S = window.__CPW_DEBUG__.state; return S.focusStreet === null && S.intradayKey === 'district|黄浦区' && S.intradayCache[S.intradayKey]?.status === 'ready'; }, null, { timeout: 6000 });
await page.waitForTimeout(400);
check('「返回区级曲线」returns to district curve', (await page.locator('[data-testid="intraday-scope"]').innerText()).trim() === '黄浦区', '');
await page.locator('.md-close').click();
await page.waitForFunction(() => { const S = window.__CPW_DEBUG__.state; return S.focusDistrict === null && S.topFilter === null && S.detail.type === null && S.intradayKey === 'city|'; }, null, { timeout: 6000 });
await page.waitForTimeout(500);
st = await ms(page);
check('clearing focus returns Top10 and intraday to 全市', st.intradayKey === 'city|' && st.topFilter === null && (await page.locator('[data-testid="street-scope"]').innerText()).includes('全市') && (await page.locator('[data-testid="intraday-scope"]').innerText()).trim() === '全市', '');

// --- B5. grid mode again; rank click highlights region, preserves zoom ----
await page.locator('[data-testid="map-mode-grid"]').click();
await page.waitForFunction(() => { const S = window.__CPW_DEBUG__.state; return S.mapMode === 'grid' && S.mapData.mode === 'grid' && S.mapData.slot === 0 && S.mapData.metricKey === 'energy' && S.mapStatus === 'ready'; }, null, { timeout: 8000 });
await page.waitForTimeout(500);
await wheelZoom(page, 3);
st = await ms(page);
const gz = st.zoom, gc = st.center;
check('grid mode after district switch: 28,110 scatter, roam state', st.points === 28110 && st.seriesTypes.every((t) => t === 'scatter') && gz > 1.03, `zoom=${gz}`);
await page.locator('[data-testid="rank-row-普陀区"]').click();
await page.waitForFunction(() => { const S = window.__CPW_DEBUG__.state; return S.focusDistrict === '普陀区' && S.detail.type === 'district' && S.detail.status === 'ready' && S.intradayKey === 'district|普陀区' && S.intradayCache[S.intradayKey]?.status === 'ready'; }, null, { timeout: 8000 });
await page.waitForTimeout(650);
st = await ms(page);
check('rank row click selects district in grid mode: geo region highlight + links', st.focusDistrict === '普陀区' && st.geoHighlight.includes('普陀区') && st.mode === 'grid' && st.points === 28110, JSON.stringify({ highlighted: st.geoHighlight, mode: st.mode }));
check('rank click preserves geo zoom & center while highlighting', approx(st.zoom, gz, 1e-5) && approx(st.center[0], gc[0], 1e-5), `zoom ${gz} -> ${st.zoom}`);
check('rank click filters Top10 to 普陀区 & switches intraday', await page.evaluate(() => { const S = window.__CPW_DEBUG__.state; const r = S.streetTopCache['energy|普陀区']?.data; return r && r.items.length === 10 && r.items.every((i) => i.xzq_name === '普陀区') && S.intradayKey === 'district|普陀区'; }) && (await page.locator('[data-testid="intraday-scope"]').innerText()).trim() === '普陀区', '');
await page.screenshot({ path: path.join(SHOTS, '05-rank-linked.png') });
await page.locator('.md-close').click();
await page.waitForTimeout(550);
st = await ms(page);
check('clearFocus clears highlight but keeps zoom', st.focusDistrict === null && st.geoHighlight.length === 0 && approx(st.zoom, gz, 1e-5), `highlight=${JSON.stringify(st.geoHighlight)} zoom=${st.zoom}`);

// --- B6. supply-demand directions & row -> map linkage ---------------------
await page.locator('[data-testid="supply-tab-idle"]').click();
await page.waitForFunction(() => { const S = window.__CPW_DEBUG__.state; return S.supplyDirection === 'idle' && S.supplyDemand.idle.status === 'ready'; }, null, { timeout: 8000 });
await page.waitForTimeout(450);
const idleText = await page.locator('[data-testid="supply-body"]').innerText();
check('idle direction: callout, 桩数/负载率 columns, 闲置分', idleText.includes('闲置分') && idleText.includes('桩数') && idleText.includes('负载率') && (await page.locator('[data-testid="supply-callout"]').innerText()).trim().length > 8, idleText.replace(/\n/g, ' | ').slice(0, 120));
check('idle rows: 5 items, all pile grids, distinct scores, callout present', await page.evaluate(() => { const S = window.__CPW_DEBUG__.state; const d = S.supplyDemand.idle.data; return d.direction === 'idle' && d.items.length === 5 && new Set(d.items.map((x) => x.score)).size === 5 && d.items.every((x) => x.pile_cnt > 0) && typeof d.callout === 'string' && d.callout.length > 8; }), '');
const idleStrip = await page.locator('[data-testid="supply-formula"] .sd-fx').innerText();
const idleW = await page.evaluate(() => Object.values(window.__CPW_DEBUG__.state.supplyFormula.data.idle_score.weights || {}).map((w) => Number(w).toFixed(2)));
check('supply-demand idle short formula strip is derived from /supply-demand/formula weights (not hardcoded)', idleW.length >= 2 && idleStrip.includes('闲置分') && idleW.every((w) => idleStrip.includes(w)) && (idleStrip.match(/·/g) || []).length === idleW.length, `strip="${idleStrip}" weights=${idleW.join(',')}`);
await page.screenshot({ path: path.join(SHOTS, '06-supply-idle.png') });
const idleId = await page.locator('[data-testid="supply-table"] .sd-row').first().getAttribute('data-grid');
await page.locator('[data-testid="supply-table"] .sd-row').first().click();
await page.waitForFunction((id) => { const S = window.__CPW_DEBUG__.state; return S.focusGrid === id && S.detail.type === 'grid' && S.detail.status === 'ready' && S.mapMode === 'grid' && S.slot === 0; }, idleId, { timeout: 8000 });
await page.waitForTimeout(500);
st = await ms(page);
check('idle row click: grid mode + slot 0 + selected grid detail opened', st.focusGrid === idleId && st.detailId === idleId && st.mode === 'grid' && st.slot === 0 && st.detailStatus === 'ready', `${idleId}`);
check('supply row selected state in table & detail grid id matches', await page.locator(`[data-testid="supply-row-${idleId}"]`).evaluate((el) => el.classList.contains('is-selected')) && (await page.locator('[data-testid="detail-grid-id"]').innerText()).trim() === idleId, '');
await page.locator('.md-close').click();
await page.waitForTimeout(350);
await page.locator('[data-testid="supply-tab-potential"]').click();
await page.waitForFunction(() => { const S = window.__CPW_DEBUG__.state; return S.supplyDirection === 'potential' && S.supplyDemand.potential.status === 'ready'; }, null, { timeout: 8000 });
await page.waitForTimeout(450);
const potStrip = await page.locator('[data-testid="supply-formula"] .sd-fx').innerText();
const potW = await page.evaluate(() => Object.values(window.__CPW_DEBUG__.state.supplyFormula.data.gap_score.weights || {}).map((w) => Number(w).toFixed(2)));
check('supply-demand potential short formula strip is derived from /supply-demand/formula weights', potW.length >= 2 && potStrip.includes('缺口分') && potW.every((w) => potStrip.includes(w)) && (potStrip.match(/·/g) || []).length === potW.length, `strip="${potStrip}" weights=${potW.join(',')}`);
const potId = await page.locator('[data-testid="supply-table"] .sd-row').first().getAttribute('data-grid');
await page.locator('[data-testid="supply-table"] .sd-row').first().click();
await page.waitForFunction((id) => { const S = window.__CPW_DEBUG__.state; return S.focusGrid === id && S.detail.type === 'grid' && S.detail.status === 'ready'; }, potId, { timeout: 8000 });
await page.waitForTimeout(450);
const potData = await page.evaluate(() => { const S = window.__CPW_DEBUG__.state; return { focus: S.focusGrid, top: S.topFilter, intraday: S.intradayKey, detail: S.detail.data }; });
check('potential row click selects no-pile grid, returns Top10/intraday to 全市', potData.focus === potId && potData.top === null && potData.intraday === 'city|' && potData.detail.pile_cnt === 0 && potData.detail.load_rate === null, JSON.stringify({ id: potData.focus, pile: potData.detail.pile_cnt }));
await page.locator('.md-close').click();
await page.waitForTimeout(350);

// --- B7. timeline: slot 72, fixed vmax, metric swap, cursor, district slot --
await page.locator('[data-testid="map-reset-zoom"]').click();
await page.waitForTimeout(500);
st = await ms(page);
check('reset view restores grid zoom to 1', approx(st.zoom, 1, 1e-6), `zoom=${st.zoom}`);
await seekTo(page, 72);
await waitSlot(page, 72);
st = await ms(page);
const vmax72 = st.vmax;
check('slot 72: time mode 3 metrics, charge_load default, ~5,000 frame', st.slot === 72 && st.metricKey === 'charge_load' && st.points > 3900 && st.points < 4300 && st.stats.universe === 5000 && st.stats.colored === st.points && st.stats.undefined === 5000 - st.points, JSON.stringify({ points: st.points, stats: st.stats }));
check('slot 72: metric tabs swap to 3 slot metrics', (await page.locator('.mt-seg [data-testid^="map-metric-"]').count()) === 3 && (await page.locator('[data-testid="map-metric-charge_load"]').count()) === 1 && (await page.locator('[data-testid="map-metric-energy"]').count()) === 0, '');
const slotLegend = await page.locator('[data-testid="map-legend"]').innerText();
const ticks72 = await page.locator('[data-testid="map-legend"] .ml-ticks').innerText();
check('slot 72 legend: 充电负荷 kW, fixed p99 vmax, zero/undefined/fault-missing notes', slotLegend.includes('充电负荷') && slotLegend.includes('kW') && slotLegend.includes('p99') && slotLegend.includes('分时缺测') && slotLegend.includes('零值') && slotLegend.includes('无定义'), slotLegend.replace(/\n/g, ' | ').slice(0, 180));
check('slot 72: current slot label 17:45 & slot 72 / 96; intraday cursor at 71 & markArea', (await page.locator('[data-testid="current-slot"]').innerText()).includes('17:45') && st.intradayCursor === 71 && st.intradaySeries.some((s) => s.markArea), `cursor=${st.intradayCursor}, label=${(await page.locator('[data-testid="current-slot"]').innerText()).replace(/\n/g, ' ')}`);
check('slot 72: map zoom preserved across time change', approx(st.zoom, 1, 1e-4), `zoom=${st.zoom}`);
await page.screenshot({ path: path.join(SHOTS, '07-slot72-grid.png') });
// fixed vmax across frames
await seekTo(page, 73);
await waitSlot(page, 73);
st = await ms(page);
check('vmax fixed across slots 72→73 (legend scale stable)', st.vmax === vmax72 && (await page.locator('[data-testid="map-legend"] .ml-ticks').innerText()) === ticks72, `vmax ${vmax72} -> ${st.vmax}`);
// zoom in slot mode, then swap metric -> zoom preserved
await wheelZoom(page, 2);
st = await ms(page);
const sz = st.zoom, sc = st.center;
check('slot mode map is roamable', sz > 1.03, `zoom=${sz}`);
await page.locator('[data-testid="map-metric-load_rate"]').click();
await page.waitForFunction(() => { const S = window.__CPW_DEBUG__.state; return S.slot === 73 && S.mapData.metricKey === 'load_rate' && S.mapData.slot === 73 && S.mapStatus === 'ready'; }, null, { timeout: 8000 });
await page.waitForTimeout(350);
st = await ms(page);
check('slot-mode metric switch keeps zoom', approx(st.zoom, sz, 1e-5) && st.slot === 73 && st.metricKey === 'load_rate' && st.points > 3900, `zoom ${sz} -> ${st.zoom}`);
await page.locator('[data-testid="map-metric-charge_load"]').click();
await page.waitForFunction(() => { const S = window.__CPW_DEBUG__.state; return S.mapData.metricKey === 'charge_load' && S.mapStatus === 'ready'; }, null, { timeout: 8000 });
await page.waitForTimeout(350);
// district choropleth in time mode
await page.locator('[data-testid="map-mode-district"]').click();
await page.waitForFunction(() => { const S = window.__CPW_DEBUG__.state; return S.mapMode === 'district' && S.mapData.mode === 'district' && S.mapData.slot === 73 && S.mapData.metricKey === 'charge_load' && S.mapStatus === 'ready'; }, null, { timeout: 8000 });
await page.waitForTimeout(450);
st = await ms(page);
check('district mode works at slot 73 (16 aggregated regions, time label)', st.seriesTypes.join() === 'map' && st.items === 16 && st.dataSlot === 73, `slot=${st.dataSlot}`);
check('district slot legend shows 充电负荷 & slot time label', (await page.locator('[data-testid="map-legend"]').innerText()).includes('充电负荷') && (await page.locator('[data-testid="map-tools"]').innerText()).includes('分时'), '');
await page.screenshot({ path: path.join(SHOTS, '08-slot73-district.png') });
await page.locator('[data-testid="map-mode-grid"]').click();
await page.waitForFunction(() => { const S = window.__CPW_DEBUG__.state; return S.mapMode === 'grid' && S.mapData.mode === 'grid' && S.mapData.slot === 73 && S.mapStatus === 'ready'; }, null, { timeout: 8000 });
await page.waitForTimeout(350);
await page.locator('[data-testid="reset-snapshot"]').click();
await waitSlot(page, 0);
st = await ms(page);
check('回到快照: slot 0, 28,110 points, daily metric restored, cursor cleared', st.slot === 0 && st.points === 28110 && st.metricKey === 'energy' && st.seriesTypes.every((t) => t === 'scatter') && st.intradayCursor === null && (await page.locator('[data-testid="current-slot"]').innerText()).includes('全天快照') && (await page.locator('.mt-seg [data-testid^="map-metric-"]').count()) === 5, `slot=${st.slot}, metric=${st.metricKey}, cursor=${st.intradayCursor}`);
check('回到快照: intraday cursor markLine removed', st.intradayCursor === null, String(st.intradayCursor));

// --- B8. playback: advances one-by-one only when frames are ready ----------
await page.evaluate(() => {
  window.__playLog = [];
  window.__playPoll = setInterval(() => {
    const S = window.__CPW_DEBUG__.state;
    const last = window.__playLog[window.__playLog.length - 1];
    const rec = { t: performance.now(), slot: S.slot, dataSlot: S.mapData && S.mapData.slot, waiting: S.playWaiting, playing: S.playing, points: S.mapData && S.mapData.points ? S.mapData.points.length : 0, metric: S.mapData && S.mapData.metricKey };
    if (!last || last.slot !== rec.slot) window.__playLog.push(rec);
  }, 40);
});
await page.locator('[data-testid="play-btn"]').click();
await page.waitForFunction(() => { const S = window.__CPW_DEBUG__.state; return S.slot >= 4; }, null, { timeout: 12000 });
await page.locator('[data-testid="play-btn"]').click();
await page.waitForFunction(() => !window.__CPW_DEBUG__.state.playing, null, { timeout: 4000 });
await page.waitForTimeout(300);
const playLog = await page.evaluate(() => { clearInterval(window.__playPoll); return window.__playLog; });
const trace = await page.evaluate(() => window.__CPW_DEBUG__.state.timings.playTrace);
const seq = trace.map((x) => x.slot);
const slotsOk = seq.length >= 4 && seq.every((s, i) => s === i + 1);
const seen = playLog.filter((r) => r.slot > 0);
const consistent = seen.length >= 4 && seen.every((r) => r.dataSlot === r.slot && r.points > 3900 && r.metric === 'charge_load');
const gaps = trace.slice(1).map((x, i) => Math.round(x.t - trace[i].t));
check('playback: slots advance sequentially 1,2,3,4… (no skips)', slotsOk, `seq=${seq.join(',')}`);
check('playback: every displayed frame is ready & is a 5,000-pile-grid slot frame', consistent, `seen=${seen.length}, points=${seen.map((r) => r.points).slice(0, 4).join('/')}`);
const maxNormalGap = RUN_TAG === 'live' ? 1900 : 1250;
check('playback: cadence ≈ 800ms/frame (measured at frame-apply time in the app)', gaps.length >= 2 && gaps.every((g) => g >= 740 && g <= maxNormalGap), `gaps=${gaps.join(',')}`);
const stAfterPause = await ms(page);
await page.waitForTimeout(1150);
const stStill = await ms(page);
check('pause stops playback (slot unchanged after 1.1s)', stAfterPause.playing === false && stStill.slot === stAfterPause.slot, `slot ${stAfterPause.slot} -> ${stStill.slot}`);
await page.screenshot({ path: path.join(SHOTS, '09-playback.png') });
await page.locator('[data-testid="reset-snapshot"]').click();
await waitSlot(page, 0);

// --- B9. throttled playback: advance only when the prefetched frame is ready
{
  const { ctx: c2, page: p2, bag: b2 } = await newPage({ width: 1920, height: 1080 });
  await p2.route('**/api/v1/map/grid**', async (route) => {
    const u = route.request().url();
    const m = u.match(/slot=(\d+)/);
    const slot = m ? Number(m[1]) : 0;
    if (slot >= 2) await sleep(1350);
    await route.continue();
  });
  await p2.goto(URL_BASE, { waitUntil: 'domcontentloaded' });
  await waitAll(p2);
  await p2.evaluate(() => {
    window.__tp = [];
    window.__tpPoll = setInterval(() => {
      const S = window.__CPW_DEBUG__.state;
      const last = window.__tp[window.__tp.length - 1];
      const rec = { t: performance.now(), slot: S.slot, dataSlot: S.mapData && S.mapData.slot, waiting: S.playWaiting, playing: S.playing, status: S.mapStatus };
      if (!last || last.slot !== rec.slot || last.waiting !== rec.waiting) window.__tp.push(rec);
    }, 50);
  });
  await p2.locator('[data-testid="play-btn"]').click();
  await p2.waitForFunction(() => window.__CPW_DEBUG__.state.slot >= 3, null, { timeout: 15000 });
  await p2.locator('[data-testid="play-btn"]').click();
  await p2.waitForFunction(() => !window.__CPW_DEBUG__.state.playing, null, { timeout: 4000 });
  await p2.waitForTimeout(250);
  const tp = await p2.evaluate(() => { clearInterval(window.__tpPoll); return window.__tp; });
  const tTrace = await p2.evaluate(() => window.__CPW_DEBUG__.state.timings.playTrace);
  const dedup = [];
  for (const r of tp) if (!dedup.length || dedup[dedup.length - 1].slot !== r.slot) dedup.push(r);
  const advance = dedup.filter((r) => r.slot > 0);
  const tSeq = tTrace.map((x) => x.slot);
  const tGaps = tTrace.slice(1).map((x, i) => Math.round(x.t - tTrace[i].t));
  const sawWaiting = tp.some((r) => r.waiting === true);
  const waitingHeld = tp.filter((r) => r.waiting === true).every((r) => r.dataSlot === r.slot);
  check('slow frames: playback still advances sequentially 1,2,3 (no skip, no pile-up)', tSeq.slice(0, 3).join(',') === '1,2,3' && advance.slice(0, 3).map((r) => r.slot).join(',') === '1,2,3', `trace=${tSeq.join(',')} seen=${advance.map((r) => r.slot).join(',')}`);
  check('slow frames: UI shows waiting state while holding the previous slot', sawWaiting && waitingHeld, `waiting=${sawWaiting}, held=${waitingHeld}, trace=${tp.slice(0, 9).map((r) => `${r.slot}${r.waiting ? 'w' : ''}`).join(' ')}`);
  check('slow frames: advances wait for delayed frame (>1.25s) instead of skipping', tGaps.length >= 2 && tGaps[0] >= 1250 && tGaps[1] >= 1250, `applyGaps=${tGaps.join(',')}ms`);
  check('slow frames: no console errors', b2.errors.length === 0, b2.errors.join(' | '));
  await c2.close();
}

// --- B10. definition modals: every KPI + every panel, formulas & real tables
// Expectations are derived from the live API payloads (/meta, /kpis, /supply-demand/formula,
// /quality, /forecast) so the same suite is valid against both the mock and the real backend.
const norm = (s) => String(s == null ? '' : s).replace(/\s+/g, '');
const tablesOf = (src) => String(src || '').split(/[;；]/).map((s) => s.trim()).filter(Boolean);
const kpiInfo = await page.evaluate(() => {
  const S = window.__CPW_DEBUG__.state;
  const base = S.meta.data.definitions.kpi || {};
  return S.kpis.data.items.map((it) => {
    const own = it.definition && (it.definition.formula || it.definition.source || it.definition.note) ? it.definition : null;
    const primary = own || base;
    return { key: it.key, label: it.label, value: it.display, own: !!own, formula: primary.formula || '', source: primary.source || '', note: primary.note || '', baseFormula: base.formula || '', baseSource: base.source || '' };
  });
});
let kpiModalOk = 0;
for (const info of kpiInfo) {
  await page.locator(`[data-testid="kpi-${info.key}"]`).click();
  await page.waitForSelector('[data-testid="modal"]', { state: 'visible' });
  await page.waitForTimeout(160);
  const title = await page.locator('[data-testid="modal-title"]').innerText();
  const body = await page.locator('[data-testid="modal-body"]').innerText();
  const nb = norm(body);
  const tables = tablesOf(info.source);
  const ok = title.includes(info.label) && body.includes('计算公式') && body.includes('数据来源表') && nb.includes(norm(info.formula)) && tables.every((t) => nb.includes(norm(t))) && /cpw[_:]/.test(info.source) && /[=＝]|COUNT|SUM/.test(body) && nb.includes(norm(info.value));
  if (ok) kpiModalOk++;
  else check(`KPI modal ${info.key} missing formula/source/value`, false, `${title} | tables=${tables.join(',')} | hasValue=${body.includes(info.value)}`);
  if (info.key === 'avg_load_rate') {
    check('avg_load_rate modal calls out 全量 & 正常口径 without mixing', body.includes('全量') && body.includes('正常'), '');
    check('avg_load_rate modal shows real source tables from /meta & /kpis', nb.includes('cpw_dim.dim_pile_info') && nb.includes('cpw_app.ads_kpi'), '');
  }
  await closeModal(page);
}
check('all 8 KPI cards open definition modal with formula + source tables (+ general KPI definition)', kpiModalOk === 8, `${kpiModalOk}/8`);

const defsMeta = await page.evaluate(() => {
  const d = window.__CPW_DEBUG__.state.meta.data.definitions || {};
  const out = {};
  for (const [k, v] of Object.entries(d)) out[k] = { title: v.title || '', formula: v.formula || '', source: v.source || '', note: v.note || '' };
  return out;
});
const DEF_KEYS = ['district_rank', 'pile_types', 'supply_structure', 'map', 'street_top', 'supply_demand', 'quality', 'intraday', 'weekly', 'forecast'];
let defOk = 0;
for (const key of DEF_KEYS) {
  const btn = key === 'map' ? 'map-def' : `def-${key}`;
  await openDef(page, btn);
  const title = await page.locator('[data-testid="modal-title"]').innerText();
  const body = await page.locator('[data-testid="modal-body"]').innerText();
  const nb = norm(body);
  const dm = defsMeta[key] || {};
  const tables = tablesOf(dm.source);
  const missing = [];
  if (!body.includes('计算公式')) missing.push('计算公式标签');
  if (!body.includes('数据来源表')) missing.push('数据来源表标签');
  if (dm.title && !title.includes(dm.title)) missing.push(`title:${dm.title}`);
  if (dm.formula && !nb.includes(norm(dm.formula))) missing.push('formula');
  if (dm.source) for (const t of tables) if (!nb.includes(norm(t))) missing.push(`table:${t}`);
  if (dm.note && !nb.includes(norm(dm.note))) missing.push('note');
  if (!/cpw[_:]/.test(dm.source || '')) missing.push('no-real-table');
  const ok = missing.length === 0;
  if (ok) defOk++;
  else check(`panel modal ${key} content incomplete`, false, `missing=${missing.join(' / ')} title=${title} | body=${body.slice(0, 80).replace(/\n/g, ' ')}`);
  if (key === 'supply_demand') {
    await page.waitForSelector('[data-testid="modal-supply-formula"]', { state: 'visible' });
    const fx = await page.locator('[data-testid="modal-supply-formula"]').innerText();
    const nfx = norm(fx);
    const fxInfo = await page.evaluate(() => {
      const f = window.__CPW_DEBUG__.state.supplyFormula.data;
      return { gapExpr: f.gap_score.expression, idleExpr: f.idle_score.expression, gapW: Object.values(f.gap_score.weights || {}), idleW: Object.values(f.idle_score.weights || {}), gapN: Object.values(f.gap_score.normalization || {}), idleN: Object.values(f.idle_score.normalization || {}), rules: Object.values(f.direction_rules || {}), notes: f.notes || [], version: f.version };
    });
    const weightsSeen = [...fxInfo.gapW, ...fxInfo.idleW].every((w) => nfx.includes(`${Math.round(Number(w) * 100)}%`));
    const normsSeen = [...fxInfo.gapN, ...fxInfo.idleN].every((v) => nfx.includes(norm(v)));
    const rulesSeen = fxInfo.rules.length >= 2 && fxInfo.rules.every((r) => nfx.includes(norm(r)));
    check('supply-demand modal includes /supply-demand/formula expressions, weights, normalization, direction rules & notes', nfx.includes(norm(fxInfo.gapExpr)) && nfx.includes(norm(fxInfo.idleExpr)) && weightsSeen && normsSeen && rulesSeen && fxInfo.notes.every((x) => nfx.includes(norm(x))) && fx.includes('gap_score') && fx.includes('idle_score'), `weights=${weightsSeen} norms=${normsSeen} rules=${rulesSeen}`);
    await page.screenshot({ path: path.join(SHOTS, '10-modal-supply-formula.png') });
  }
  if (key === 'quality') {
    await page.waitForSelector('[data-testid="modal-quality-details"]', { state: 'visible' });
    const q = await page.locator('[data-testid="modal-quality-details"]').innerText();
    const qi = await page.evaluate(() => {
      const d = window.__CPW_DEBUG__.state.quality.data;
      const p2 = (v) => `${(Number(v) * 100).toFixed(2)}%`;
      const fmt = (v) => Number(v).toLocaleString('en-US');
      return {
        sides: (d.missing || []).map((m) => m.label), pileMin: p2(d.outage.pile_missing_min), pileMax: p2(d.outage.pile_missing_max),
        powerMin: p2(d.outage.power_missing_min), drop: p2(d.outage.peak_drop_pct),
        matched: d.reconciliation.load_vs_pile.matched_rows, checked: d.reconciliation.load_vs_pile.checked_rows,
        matchedStr: fmt(d.reconciliation.load_vs_pile.matched_rows), checkedStr: fmt(d.reconciliation.load_vs_pile.checked_rows),
      };
    });
    const qok = qi.sides.every((s) => q.includes(s)) && q.includes(qi.pileMin) && q.includes(qi.pileMax) && q.includes(qi.powerMin) && q.includes(qi.drop) && q.includes('配对') && q.includes(qi.matchedStr) && q.includes(qi.checkedStr) && q.includes('中位');
    check('quality modal: three-side missingness + fault-window outage + peak drop + reconciliation (API-derived values)', qok, `expected pile ${qi.pileMin}-${qi.pileMax}, power≥${qi.powerMin}, drop ${qi.drop}, matched ${qi.matchedStr}/${qi.checkedStr}`);
    if (qi.matched != null && qi.checked != null && qi.matched !== qi.checked) {
      check('quality modal distinguishes matched pairs from checked power rows (no "all matched" claim)', q.includes(`配对 ${qi.matchedStr} / 网侧 ${qi.checkedStr} 行`) && !new RegExp(`${qi.checkedStr.replace(/,/g, ',')} 行\\s*配对`).test(q), `matched=${qi.matchedStr}, checked=${qi.checkedStr}`);
    } else {
      check('quality modal reports matched/checked rows consistently', q.includes(qi.checkedStr) && q.includes('配对'), 'matched==checked in API');
    }
    await page.screenshot({ path: path.join(SHOTS, '11-modal-quality.png') });
  }
  if (key === 'forecast') {
    await page.waitForSelector('[data-testid="modal-forecast-details"]', { state: 'visible' });
    const f = await page.locator('[data-testid="modal-forecast-details"]').innerText();
    const nf = norm(f);
    const fi = await page.evaluate(() => {
      const d = window.__CPW_DEBUG__.state.forecast.data;
      return { name: d.model.name, formula: d.model.formula, band: d.band.method, note: d.note, wape: d.metrics.wape, base: d.metrics.baseline_wape, imp: d.metrics.wape_improvement_pp };
    });
    check('forecast modal shows model name/formula, band method, metrics vs baseline, disclaimer (API-derived)', nf.includes(norm(fi.name)) && nf.includes(norm(fi.formula)) && nf.includes(norm(fi.band)) && f.includes('WAPE') && f.includes('基线') && nf.includes(norm(fi.note)) && f.includes(`${(Number(fi.wape) * 100).toFixed(2)}%`) && f.includes(`${(Number(fi.imp)).toFixed(2)}`), `model=${fi.name}`);
  }
  if (key === 'map') {
    const snap = await page.evaluate(() => { const d = window.__CPW_DEBUG__.state.mapData; const f = (v) => Number(v).toLocaleString('en-US'); return { zero: f(d.stats.zero), colored: f(d.stats.colored), universe: f(d.stats.universe), undefined: f(d.stats.undefined) }; });
    check('map modal shows live legend snapshot (colored / universe / zero / undefined from current map response)', body.includes('当前图例状态') && body.includes(snap.zero) && body.includes(snap.colored) && body.includes(snap.universe) && body.includes(snap.undefined) && body.includes('p99'), JSON.stringify(snap));
  }
  await closeModal(page);
}
check('all 10 panel definition modals show formulas + real source tables from /meta (API-derived)', defOk === 10, `${defOk}/10`);
await openDef(page, 'map-def');
await page.keyboard.press('Escape');
await waitModalClosed(page);
check('Escape closes the definition modal', true, '');

// --- B11. tooltips ----------------------------------------------------------
const acTip = await page.evaluate(() => { const d = window.__CPW_DEBUG__.state.pileTypes.data; const it = d.items[0]; return { label: it.label, rated: it.rated_power_kw, ps: (it.pile_share * 100).toFixed(2) + '%', cs: (it.capacity_share * 100).toFixed(2) + '%' }; });
await page.locator('[data-testid="pile-types-body"] .pt-row').first().locator('.pt-seg').first().hover();
await page.waitForSelector('[data-testid="float-tip"]', { state: 'visible' });
const tipText = await page.locator('[data-testid="float-tip"]').innerText();
check('pile-type segment hover tooltip shows type/rated power/count/capacity shares (API-derived)', tipText.includes(acTip.label) && tipText.includes(`${acTip.rated} kW`) && tipText.includes('数量占比') && tipText.includes('容量占比') && tipText.includes(acTip.ps) && tipText.includes(acTip.cs), `expect ${acTip.label} ${acTip.rated}kW ${acTip.ps}/${acTip.cs} | ${tipText.replace(/\n/g, ' | ').slice(0, 120)}`);
await page.mouse.move(960, 420);
await page.waitForTimeout(300);
const tipCount0 = await page.locator('[data-testid="float-tip"]').count();
check('floating tooltip hides on mouse leave', tipCount0 === 0 || !(await page.locator('[data-testid="float-tip"]').isVisible()), '');
// ECharts scatter tooltip
const tipTarget = await page.evaluate(() => {
  const S = window.__CPW_DEBUG__.state; const c = window.__CPW_DEBUG__.charts.map;
  const pts = S.mapData.points; let best = pts[0];
  for (const p of pts) if (p[2] > best[2]) best = p;
  const px = c.convertToPixel({ geoIndex: 0 }, [best[0], best[1]]);
  const el = document.querySelector('[data-testid="map-chart"]'); const r = el.getBoundingClientRect();
  return { x: r.left + px[0] * (r.width / el.clientWidth), y: r.top + px[1] * (r.height / el.clientHeight), id: best[4] };
});
await page.mouse.move(tipTarget.x - 4, tipTarget.y - 2);
await page.mouse.move(tipTarget.x, tipTarget.y);
await page.waitForTimeout(600);
const mapTip = await page.locator('[data-testid="map-chart"]').innerText().catch(() => '');
check('scatter hover tooltip shows grid id + formatted raw value', mapTip.includes('网格') && mapTip.includes(tipTarget.id) && (mapTip.includes('kWh') || mapTip.includes('万')), mapTip.replace(/\n/g, ' | ').slice(0, 100));
await page.mouse.move(960, 420);
await page.waitForTimeout(250);

// --- B12. refresh fallback: failed revalidation falls back to cache & counts
await page.evaluate(() => {
  window.__origFetch = window.fetch;
  window.fetch = (...args) => {
    const u = String(args[0]);
    if (u.includes('/api/v1/trends/daily')) return Promise.reject(new TypeError('simulated network failure'));
    return window.__origFetch(...args);
  };
});
await page.locator('[data-testid="refresh-btn"]').click();
await page.waitForFunction(() => { const S = window.__CPW_DEBUG__.state; return !S.refreshing && Object.keys(window.__CPW_DEBUG__.apiStatus.fallbacks).length > 0; }, null, { timeout: 10000 });
await page.waitForTimeout(600);
const fb = await page.evaluate(() => ({ status: window.__CPW_DEBUG__.state.weekly.status, n: window.__CPW_DEBUG__.state.weekly.data?.items?.length, fb: Object.keys(window.__CPW_DEBUG__.apiStatus.fallbacks), errs: Object.keys(window.__CPW_DEBUG__.apiStatus.errors) }));
check('refresh failure: /trends/daily falls back to session cache, panel stays ready', fb.status === 'ready' && fb.n === 7 && fb.fb.some((k) => k.includes('trends/daily')), JSON.stringify(fb));
const badgeTxt = (await page.locator('[data-testid="fallback-badge"]').isVisible()) ? (await page.locator('[data-testid="fallback-badge"]').innerText()).trim() : '';
const badgeN = Number((badgeTxt.match(/(\d+)\s*个接口回落/) || [])[1]);
check('refresh failure: topbar shows 「N 个接口回落」 badge whose count matches the fallback list', badgeTxt.includes('个接口回落') && badgeN === fb.fb.length && fb.fb.some((k) => k.includes('trends/daily')), `badge="${badgeTxt}", list=${fb.fb.join(',')}`);
check('refresh failure: weekly bars still rendered from cache (7)', (await ms(page)).weeklyBars === 7, '');
await page.screenshot({ path: path.join(SHOTS, '12-fallback.png') });
await page.locator('[data-testid="fallback-badge"]').click();
await page.waitForSelector('[data-testid="modal"]', { state: 'visible' });
await page.waitForTimeout(250);
const fbModal = await page.locator('[data-testid="modal"]').innerText();
check('fallback badge opens detail modal listing the interface & reason', fbModal.includes('接口回落') && fbModal.includes('/trends/daily') && fbModal.includes('7 日趋势') && fbModal.includes('网络异常或接口不可达'), fbModal.replace(/\n/g, ' | ').slice(0, 140));
await closeModal(page);
await page.evaluate(() => { window.fetch = window.__origFetch; });
await page.locator('[data-testid="refresh-btn"]').click();
await page.waitForFunction(() => { const S = window.__CPW_DEBUG__.state; return !S.refreshing && Object.keys(window.__CPW_DEBUG__.apiStatus.fallbacks).length === 0; }, null, { timeout: 10000 });
await page.waitForTimeout(500);
check('successful refresh clears fallback badge', !(await page.locator('[data-testid="fallback-badge"]').isVisible()), '');
check('normal interaction flow: no console errors / page errors', bag.errors.length === 0, bag.errors.join(' | '));
check('normal interaction flow: no console warnings', bag.warnings.length === 0, bag.warnings.join(' | '));
const extReq = [...new Set(bag.requests)].filter((o) => o !== new URL(URL_BASE).origin);
check('all interaction-flow requests same-origin', extReq.length === 0, extReq.join(','));
await ctx.close();

// ===========================================================================
// C. per-panel error isolation (fresh context, injected fetch failures)
// ===========================================================================
{
  const { ctx: c3, page: p3, bag: b3 } = await newPage({ width: 1920, height: 1080 }, () => {
    window.__realFetch = window.fetch;
    window.fetch = (...args) => {
      const u = String(args[0]);
      if (u.includes('/api/v1/kpis') || u.includes('/api/v1/pile-types') || u.includes('/api/v1/map/grid?metric=energy&slot=0')) return Promise.reject(new TypeError('simulated outage'));
      return window.__realFetch(...args);
    };
  });
  await p3.waitForFunction(() => {
    const S = window.__CPW_DEBUG__ && window.__CPW_DEBUG__.state;
    return S && S.kpis.status === 'error' && S.pileTypes.status === 'error' && S.mapStatus === 'error'
      && S.rankingCache.energy?.status === 'ready' && S.weekly.status === 'ready' && S.quality.status === 'ready' && S.forecast.status === 'ready' && S.supplyStructure.status === 'ready';
  }, null, { timeout: 16000 });
  await p3.waitForTimeout(800);
  const errInfo = await p3.evaluate(() => {
    const tx = (sel) => document.querySelector(sel)?.innerText || '';
    const S = window.__CPW_DEBUG__.state;
    return {
      kpiState: tx('[data-testid="kpi-state"]'),
      pileState: tx('[data-testid="panel-pile-types"] [data-testid="panel-state"]'),
      pileStateAttr: document.querySelector('[data-testid="panel-pile-types"] [data-testid="panel-state"]')?.getAttribute('data-state'),
      mapState: tx('[data-testid="map-state"]'),
      mapStateKind: document.querySelector('[data-testid="map-state"]')?.getAttribute('data-kind'),
      rankRows: document.querySelectorAll('.rank-row').length,
      streetRows: document.querySelectorAll('.st-row').length,
      supplyRows: document.querySelectorAll('.sd-row').length,
      weeklyBars: S.weekly.data?.items?.length,
      intradaySlots: S.intradayCache['city|']?.data?.slots?.length,
      mapError: S.mapError,
      fallbacks: Object.keys(window.__CPW_DEBUG__.apiStatus.fallbacks),
      errors: Object.keys(window.__CPW_DEBUG__.apiStatus.errors),
    };
  });
  check('error isolation: failing /kpis shows KPI error state (not blank)', errInfo.kpiState.includes('KPI 指标暂不可用') && errInfo.kpiState.includes('重新加载'), errInfo.kpiState.replace(/\n/g, ' ').slice(0, 90));
  check('error isolation: failing /pile-types shows panel error state', errInfo.pileStateAttr === 'error' && errInfo.pileState.includes('桩型结构加载失败') && errInfo.pileState.includes('重新加载'), errInfo.pileState.replace(/\n/g, ' ').slice(0, 90));
  check('error isolation: failing map shows map error overlay with retry', errInfo.mapStateKind === 'error' && errInfo.mapState.includes('空间数据加载失败') && errInfo.mapState.includes('重新加载'), errInfo.mapState.replace(/\n/g, ' ').slice(0, 100));
  check('error isolation: other panels still load (ranking 16, street 10, supply 5, weekly 7, intraday 96)', errInfo.rankRows === 16 && errInfo.streetRows === 10 && errInfo.supplyRows === 5 && errInfo.weeklyBars === 7 && errInfo.intradaySlots === 96, JSON.stringify({ rank: errInfo.rankRows, street: errInfo.streetRows, supply: errInfo.supplyRows, weekly: errInfo.weeklyBars }));
  await p3.screenshot({ path: path.join(SHOTS, '13-error-states.png') });
  // recover
  await p3.evaluate(() => { window.fetch = window.__realFetch; });
  await p3.locator('[data-testid="kpi-state"] .retry-btn').click();
  await p3.locator('[data-testid="panel-pile-types"] .retry-btn').click();
  await p3.locator('[data-testid="map-retry"]').click();
  await p3.waitForFunction(() => {
    const S = window.__CPW_DEBUG__.state;
    return S.kpis.status === 'ready' && S.kpis.data.items.length === 8 && S.pileTypes.status === 'ready' && S.mapStatus === 'ready' && S.mapData && S.mapData.points && S.mapData.points.length === 28110;
  }, null, { timeout: 12000 });
  await p3.waitForTimeout(650);
  check('error isolation: retry recovers KPI, pile-types and map without reload', (await p3.locator('.kpi-card').count()) === 8 && (await ms(p3)).points === 28110, '');
  check('error isolation: no console errors from handled failures', b3.errors.length === 0, b3.errors.join(' | '));
  await c3.close();
}

// ===========================================================================
// D. production bundle hygiene: relative /api/v1, no baked mock data
// ===========================================================================
{
  const dist = path.resolve('dist');
  const assets = fs.readdirSync(path.join(dist, 'assets')).filter((f) => f.endsWith('.js') || f.endsWith('.css'));
  let js = '';
  for (const f of assets) js += fs.readFileSync(path.join(dist, 'assets', f), 'utf8') + '\n';
  const idx = fs.readFileSync(path.join(dist, 'index.html'), 'utf8');
  check('dist: index.html references only local ./assets files', /src="\.\/assets\//.test(idx) && /href="\.\/assets\//.test(idx) && !/https?:\/\//.test(idx.replace(/data:image\/svg\+xml[^"]*/g, '')), idx.slice(0, 260).replace(/\n/g, ' '));
  check('dist: calls relative /api/v1 (no 127.0.0.1/18000/4173 or localhost baked)', js.includes('/api/v1') && !/127\.0\.0\.1:18000|127\.0\.0\.1:4173|localhost:4173/.test(js), '');
  const baked = ['18.24', '18.62', '15.57', '2465487', '56708', '716,144', 'getDataset', 'mock-api', 'mockData', 'Top5 中 5 个为无桩网格', '星期感知的历史同时段加权模型'];
  const found = baked.filter((s) => js.includes(s) || idx.includes(s));
  check('dist: no mock fixture data / probe literals baked into JS/CSS', found.length === 0, found.join(', '));
  const files = fs.readdirSync(path.join(SHOTS)).filter((f) => /^(\d\d-|01-overview)/.test(f));
  check('screenshots produced for 3 resolutions + interactions', ['01-overview-1920x1080.png', '01-overview-1366x768.png', '01-overview-2560x1440.png', '02-grid-detail.png', '03-district-huangpu.png', '04-street-drilldown.png', '05-rank-linked.png', '06-supply-idle.png', '07-slot72-grid.png', '08-slot73-district.png', '09-playback.png', '10-modal-supply-formula.png', '11-modal-quality.png', '12-fallback.png', '13-error-states.png'].every((f) => fs.existsSync(path.join(SHOTS, f))), files.join(', '));
}

const report = {
  when: new Date().toISOString(),
  url: URL_BASE,
  browser: 'msedge (playwright-core)',
  passed: results.filter((r) => r.pass).length,
  failed: failures,
  results,
  layout: layoutReport,
};
fs.writeFileSync(path.join(ART, 'report.json'), JSON.stringify(report, null, 2));
console.log(`\n==== ${report.passed} passed, ${failures} failed ====`);
await browser.close();
process.exit(failures ? 1 : 0);
