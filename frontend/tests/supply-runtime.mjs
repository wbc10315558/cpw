/**
 * Live verification: supply-side structure's 15-minute pile operating observation follows date + slot.
 * Static operator/year/status ledger must stay unchanged; runtime occupied/free/total/power must change.
 *   DASH_URL=http://127.0.0.1:18000/ node tests/supply-runtime.mjs
 */
import { chromium } from 'playwright-core';
import fs from 'node:fs';
import path from 'node:path';
const base = process.env.DASH_URL || 'http://127.0.0.1:18000/';
const results = [];
const check = (name, cond, detail = '') => { results.push({ name, pass: !!cond, detail: String(detail).slice(0, 500) }); console.log(`${cond ? 'PASS' : 'FAIL'}  ${name}${detail ? ' — ' + String(detail).slice(0, 240) : ''}`); };
const browser = await chromium.launch({ channel: 'msedge', headless: true });
const ctx = await browser.newContext({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
const page = await ctx.newPage();
const errors = [];
page.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') errors.push(m.text()); });
page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
await page.goto(base, { waitUntil: 'domcontentloaded' });
const key = (dt, slot) => `window.__CPW_DEBUG__.state.pileOpsCache['${dt}|${slot}']`;
await page.waitForFunction(() => {
  const S = window.__CPW_DEBUG__?.state; return S?.booted === true && S.pileOpsCache[S.date + '|' + S.slot]?.data?.granularity === 'day_mean' && !!document.querySelector('[data-testid="supply-runtime-line"]');
}, null, { timeout: 30000 });
const inspect = () => page.evaluate(() => {
  const S = window.__CPW_DEBUG__.state; const r = S.pileOpsCache[S.date + '|' + S.slot];
  const d = r && r.data; const panel = document.querySelector('[data-testid="panel-supply-structure"]');
  const statuses = S.supplyStructure.data?.statuses || [];
  return { date: S.date, slot: S.slot, viewKey: S.date + '|' + S.slot, dt: d?.dt, rslot: d?.slot, granularity: d?.granularity, timeLabel: d?.time_label,
    total: d?.total_piles, occupied: d?.occupied_piles, free: d?.free_piles, power: d?.charging_power_kw, rate: d?.occupancy_rate, observed: d?.observed_rows,
    runtimeText: document.querySelector('[data-testid="supply-runtime"]')?.innerText || '', panelText: panel?.innerText || '',
    statusCounts: statuses.map((x) => `${x.status}:${x.pile_count}`).join('|'), panelW: panel?.clientWidth, panelH: panel?.clientHeight, panelScrollH: panel?.scrollHeight, bodyScrollH: document.querySelector('[data-testid="supply-structure-body"]')?.scrollHeight, bodyClientH: document.querySelector('[data-testid="supply-structure-body"]')?.clientHeight };
});
const waitRuntime = (dt, slot) => page.waitForFunction(({ dt, slot }) => { const S = window.__CPW_DEBUG__.state; const r = S.pileOpsCache[dt + '|' + slot]; return S.date === dt && S.slot === slot && r?.status === 'ready' && r?.data?.dt === dt && r.data?.slot === slot; }, { dt, slot }, { timeout: 20000 });
await page.waitForTimeout(300);
let s0 = await inspect();
check('default snapshot slot0 = day mean 2026-09-07', s0.dt === '2026-09-07' && s0.rslot === 0 && s0.granularity === 'day_mean' && s0.timeLabel.includes('全天均值') && s0.date === '2026-09-07', JSON.stringify({ dt: s0.dt, slot: s0.rslot, label: s0.timeLabel, total: s0.total, occupied: s0.occupied, free: s0.free, power: s0.power, observed: s0.observed }));
check('panel shows runtime row on default', s0.runtimeText.includes('分时运行') && s0.runtimeText.includes('全天均值') && s0.runtimeText.includes('占用') && s0.runtimeText.includes('空闲') && s0.runtimeText.includes('充电'), s0.runtimeText);
const stat0 = s0.statusCounts;

// switch date at slot0: runtime values change; static ledger stays static
await page.selectOption('[data-testid="date-select"]', '2026-09-06');
await waitRuntime('2026-09-06', 0);
let s1 = await inspect();
check('date switch updates day-mean runtime', s1.dt === '2026-09-06' && s1.total !== s0.total && s1.occupied !== s0.occupied && s1.power !== s0.power, JSON.stringify({ d0: [s0.occupied, s0.free, s0.power, s0.total], d1: [s1.occupied, s1.free, s1.power, s1.total] }));
check('static ledger statuses unchanged after date switch', s1.statusCounts === stat0 && stat0.includes('故障:587') && stat0.includes('离线:562'), s1.statusCounts);

// move to slot 72: 15-minute granularity values replace day mean
await page.locator('[data-testid="slot-slider"]').evaluate((el) => { el.value = '72'; el.dispatchEvent(new Event('input', { bubbles: true })); el.dispatchEvent(new Event('change', { bubbles: true })); });
await waitRuntime('2026-09-06', 72);
let s2 = await inspect();
check('slot72 shows 15min real observation (2026-09-06)', s2.dt === '2026-09-06' && s2.rslot === 72 && s2.granularity === '15min' && s2.timeLabel === '17:45–18:00' && s2.occupied === 19075 && s2.power === 197923.7, JSON.stringify({ label: s2.timeLabel, occupied: s2.occupied, free: s2.free, total: s2.total, power: s2.power, observed: s2.observed }));
check('slot72 differs from day mean', s2.occupied !== s1.occupied && s2.power !== s1.power && s2.total !== s1.total, JSON.stringify({ day: [s1.occupied, s1.free, s1.power], slot72: [s2.occupied, s2.free, s2.power] }));
check('panel text shows 17:45–18:00 values', s2.runtimeText.includes('17:45–18:00') && s2.runtimeText.includes('19,075') && s2.runtimeText.includes('35,507'), s2.runtimeText);
await page.screenshot({ path: 'screenshots/live/supply-runtime-2026-09-06-slot72.png' });

// switch date: date switch intentionally resets to slot0 day mean; then move to slot72 for 09-07.
await page.selectOption('[data-testid="date-select"]', '2026-09-07');
await waitRuntime('2026-09-07', 0);
let s3 = await inspect();
check('date switch resets to day-mean runtime of 2026-09-07', s3.dt === '2026-09-07' && s3.rslot === 0 && s3.granularity === 'day_mean' && s3.occupied !== s2.occupied && s3.power !== s2.power, JSON.stringify({ occupied: s3.occupied, free: s3.free, total: s3.total, power: s3.power }));
check('static ledger statuses unchanged after slot/date switches', s3.statusCounts === stat0, s3.statusCounts);
await page.locator('[data-testid="slot-slider"]').evaluate((el) => { el.value = '72'; el.dispatchEvent(new Event('input', { bubbles: true })); el.dispatchEvent(new Event('change', { bubbles: true })); });
await waitRuntime('2026-09-07', 72);
let s3b = await inspect();
check('2026-09-07 slot72 updates 15min runtime', s3b.dt === '2026-09-07' && s3b.rslot === 72 && s3b.timeLabel === '17:45–18:00' && s3b.occupied === 17786 && s3b.power === 202092.8 && s3b.occupied !== s2.occupied && s3b.power !== s2.power, JSON.stringify({ occupied: s3b.occupied, free: s3b.free, total: s3b.total, power: s3b.power, observed: s3b.observed }));
await page.screenshot({ path: 'screenshots/live/supply-runtime-2026-09-07-slot72.png' });

// back to slot0 through UI button: day mean restored for selected date
await page.locator('[data-testid="reset-snapshot"]').click();
await waitRuntime('2026-09-07', 0);
let s4 = await inspect();
check('reset snapshot restores day-mean runtime', s4.rslot === 0 && s4.granularity === 'day_mean' && s4.occupied === s0.occupied && s4.power === s0.power, JSON.stringify({ occupied: s4.occupied, power: s4.power }));
check('runtime row not clipped in panel', s4.bodyScrollH <= s4.bodyClientH + 2 && s4.panelScrollH <= s4.panelH + 2, JSON.stringify({ panel: [s4.panelW, s4.panelH, s4.panelScrollH], body: [s4.bodyClientH, s4.bodyScrollH] }));
check('no console errors/warnings', errors.length === 0, errors.slice(0, 2).join(' | '));
await browser.close();
const passed = results.filter((r) => r.pass).length, failed = results.length - passed;
const out = { when: new Date().toISOString(), url: base, passed, failed, results };
fs.mkdirSync(path.resolve('tests/.artifacts/live'), { recursive: true });
fs.writeFileSync(path.resolve('tests/.artifacts/live/supply-runtime.json'), JSON.stringify(out, null, 1));
console.log(`\nSUPPLY RUNTIME: ${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
