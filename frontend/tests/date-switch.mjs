/**
 * Live seven-day date-switch verification (real backend, not the mock).
 *   DASH_URL=http://127.0.0.1:18000/ node tests/date-switch.mjs
 * Checks each date via the visible <select>, waits for KPI/ranking/street/intraday/map/supply,
 * then verifies slot playback map on a historical date. Exit code 1 on failure.
 */
import { chromium } from 'playwright-core';
import fs from 'node:fs';
import path from 'node:path';

const base = process.env.DASH_URL || 'http://127.0.0.1:18000/';
const dates = ['2026-09-01', '2026-09-02', '2026-09-03', '2026-09-04', '2026-09-05', '2026-09-06', '2026-09-07'];
const results = [];
const check = (name, cond, detail = '') => { results.push({ name, pass: !!cond, detail: String(detail).slice(0, 300) }); console.log(`${cond ? 'PASS' : 'FAIL'}  ${name}${detail ? ' — ' + detail : ''}`); };
const browser = await chromium.launch({ channel: 'msedge', headless: true });
const ctx = await browser.newContext({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
const page = await ctx.newPage();
const errors = [];
page.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') errors.push(m.text()); });
page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
await page.goto(base, { waitUntil: 'domcontentloaded' });
await page.waitForFunction(() => window.__CPW_DEBUG__?.state?.booted === true, null, { timeout: 30000 });
const store = () => page.evaluate(() => {
  const S = window.__CPW_DEBUG__.state;
  const rank = S.rankingCache[S.rankingMetric];
  const street = S.streetTopCache[`${S.streetMetric}|${S.topFilter || ''}`];
  const intra = S.intradayCache[S.intradayKey];
  return { date: S.date, kpiDt: S.kpis.data?.dt, kpiStatus: S.kpis.status, energy: (S.kpis.data?.items || []).find((x) => x.key === 'daily_energy')?.value,
    rankN: rank?.data?.items?.length, streetN: street?.data?.items?.length, intraN: intra?.data?.slots?.length,
    mapDt: S.mapData?.dt, mapSlot: S.mapData?.slot, mapPoints: S.mapData?.points?.length, mapUniverse: S.mapData?.stats?.universe, mapStatus: S.mapStatus,
    potDt: S.supplyDemand.potential.data?.dt, potN: S.supplyDemand.potential.data?.items?.length,
    idleDt: S.supplyDemand.idle.data?.dt, idleN: S.supplyDemand.idle.data?.items?.length,
    faultChip: !!document.querySelector('[data-testid="fault-chip"]'),
    timelineText: document.querySelector('[data-testid="timeline"]')?.innerText || '',
    intraFaultWindow: intra?.data?.fault_window ?? null,
    intraFaultSlots: (intra?.data?.slots || []).filter((x) => x.is_fault_window).length,
    intraMarkArea: !!window.__CPW_DEBUG__.charts?.intraday?.getOption()?.series?.[0]?.markArea,
    slot: S.slot, playTrace: S.timings.mapFrames };
});
const waitDate = (dt) => page.waitForFunction((d) => {
  const S = window.__CPW_DEBUG__.state;
  const rank = S.rankingCache[S.rankingMetric];
  const street = S.streetTopCache[`${S.streetMetric}|${S.topFilter || ''}`];
  const intra = S.intradayCache[S.intradayKey];
  const chart = window.__CPW_DEBUG__.charts?.intraday;
  const markArea = !!chart?.getOption()?.series?.[0]?.markArea;
  const hasFaultSlots = (intra?.data?.slots || []).some((x) => x.is_fault_window);
  return S.date === d && S.kpis.data?.dt === d && rank?.data?.items?.length === 16 && street?.data?.items?.length === 10 && intra?.data?.slots?.length === 96
    && S.mapData?.dt === d && S.mapData?.slot === 0 && S.mapData?.points?.length === 28110
    && S.supplyDemand.potential.data?.dt === d && S.supplyDemand.idle.data?.dt === d
    && (hasFaultSlots ? markArea : !markArea);
}, dt, { timeout: 30000 });
const shots = path.resolve('screenshots/live');
fs.mkdirSync(shots, { recursive: true });
const dateEnergy = {};
for (const dt of dates) {
  const sel = await page.locator('[data-testid="date-select"]').count();
  if (!sel) { check('date selector exists', false); break; }
  await page.selectOption('[data-testid="date-select"]', dt);
  await waitDate(dt);
  const s = await store();
  const dow = await page.evaluate((d) => {
    const el = document.querySelector('[data-testid="date-select"]');
    const top = document.querySelector('[data-testid="data-time"]')?.textContent || '';
    const kpi = document.querySelector('[data-testid="kpi-daily_energy"]')?.textContent || document.body.innerText.includes(d);
    return { value: el?.value, top, hasDate: kpi };
  }, dt);
  check(`${dt}: selector/value`, dow.value === dt && s.date === dt, JSON.stringify(dow));
  check(`${dt}: KPI/ranking/street/intraday/map/supply`, s.kpiDt === dt && s.rankN === 16 && s.streetN === 10 && s.intraN === 96 && s.mapDt === dt && s.mapSlot === 0 && s.mapPoints === 28110 && s.potN === 5 && s.idleN === 5 && s.potDt === dt && s.idleDt === dt, JSON.stringify(s));
  check(`${dt}: topbar data time matches`, String(dow.top).includes(dt), dow.top);
  const isFaultDay = dt === '2026-09-07';
  check(`${dt}: fault window only on 09-07`, isFaultDay
    ? (s.faultChip && s.timelineText.includes('故障窗口') && s.intraFaultWindow && s.intraFaultSlots === 12 && s.intraMarkArea)
    : (!s.faultChip && !s.timelineText.includes('故障窗口') && s.intraFaultSlots === 0 && !s.intraMarkArea),
    JSON.stringify({ faultChip: s.faultChip, timelineHasFault: s.timelineText.includes('故障窗口'), intraFaultWindow: s.intraFaultWindow, intraFaultSlots: s.intraFaultSlots, intraMarkArea: s.intraMarkArea }));
  dateEnergy[dt] = s.energy;
  if (dt === '2026-09-01' || dt === '2026-09-05') await page.screenshot({ path: path.join(shots, `date-${dt}.png`) });
}
check('7 distinct daily energies', new Set(Object.values(dateEnergy)).size === 7, JSON.stringify(dateEnergy));
// Historical-date slot map: 2026-09-05 slot 72 (Saturday) and 2026-09-07 slot 72 (fault day) both 5,000 points.
for (const dt of ['2026-09-05', '2026-09-07']) {
  await page.selectOption('[data-testid="date-select"]', dt);
  await waitDate(dt);
  await page.locator('[data-testid="slot-slider"]').evaluate((el) => { el.value = '72'; el.dispatchEvent(new Event('input', { bubbles: true })); el.dispatchEvent(new Event('change', { bubbles: true })); });
  await page.waitForFunction((d) => { const S = window.__CPW_DEBUG__.state; const M = S.mapData; return S.date === d && S.slot === 72 && M?.dt === d && M?.slot === 72 && M?.stats?.universe === 5000 && M?.points?.length > 0 && M.mapStatus !== 'loading' && S.mapStatus === 'ready'; }, dt, { timeout: 30000 });
  const s = await store();
  check(`${dt}: historical slot 72 map universe 5,000`, s.mapUniverse === 5000 && s.slot === 72 && s.mapPoints > 0, JSON.stringify({ dt: s.mapDt, slot: s.slot, points: s.mapPoints, universe: s.mapUniverse }));
  await page.screenshot({ path: path.join(shots, `date-${dt}-slot72.png`) });
}
await page.locator('[data-testid="reset-snapshot"]').click();
await page.waitForFunction(() => { const S = window.__CPW_DEBUG__.state; return S.slot === 0 && S.mapData?.slot === 0 && S.mapData?.points?.length === 28110; }, null, { timeout: 30000 });
check('reset snapshot after historical slot', true);
check('no console errors/warnings during date switching', errors.length === 0, errors.slice(0, 2).join(' | '));
await browser.close();
const passed = results.filter((r) => r.pass).length, failed = results.length - passed;
const out = { when: new Date().toISOString(), url: base, passed, failed, dates, dateEnergy, results };
fs.mkdirSync(path.resolve('tests/.artifacts/live'), { recursive: true });
fs.writeFileSync(path.resolve('tests/.artifacts/live/date-switch.json'), JSON.stringify(out, null, 1));
console.log(`\nDATE SWITCH: ${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
