import { chromium } from 'playwright-core';
import path from 'node:path';
const browser = await chromium.launch({ channel: 'msedge', headless: true });
const page = await (await browser.newContext({ viewport: { width: 1920, height: 1080 } })).newPage();
page.setDefaultTimeout(15000);
const errs = [];
page.on('console', (m) => { if (m.type() === 'error') errs.push(m.text().slice(0, 120)); });
page.on('pageerror', (e) => errs.push('pageerror: ' + e.message));
await page.goto('http://127.0.0.1:18000/', { waitUntil: 'domcontentloaded' });
await page.waitForFunction(() => { const S = window.__CPW_DEBUG__?.state; return S && S.booted && S.meta.status === 'ready' && S.kpis.status === 'error' && S.mapStatus === 'error'; }, null, { timeout: 20000 }).catch(() => {});
await page.waitForTimeout(3000);
const info = await page.evaluate(() => {
  const S = window.__CPW_DEBUG__?.state;
  const states = {}; for (const [k, v] of Object.entries(S || {})) if (v && typeof v === 'object' && 'status' in v && !Array.isArray(v)) states[k] = v.status;
  const vis = (sel) => { const e = document.querySelector(sel); return !!e && e.getBoundingClientRect().width > 0; };
  return {
    title: document.title, booted: S?.booted, health: S?.health.status, meta: S?.meta.status,
    states: { kpis: S?.kpis.status, ranking: S?.rankingCache?.energy?.status, map: S?.mapStatus, pile: S?.pileTypes.status, supply: S?.supplyStructure.status, weekly: S?.weekly.status, forecast: S?.forecast.status, quality: S?.quality.status, street: S?.streetTopCache?.['energy|']?.status, sd: S?.supplyDemand?.potential?.status, intraday: S?.intradayCache?.['city|']?.status },
    kpiError: vis('[data-testid="kpi-state"]'), mapError: vis('[data-testid="map-state"]'),
    errorPanels: [...document.querySelectorAll('[data-testid="panel-state"][data-state="error"]')].map((e) => e.closest('.panel')?.getAttribute('data-testid')),
    blankPanels: [...document.querySelectorAll('.panel')].filter((p) => p.getBoundingClientRect().height > 0 && p.innerText.trim().length === 0).length,
    scrollH: document.documentElement.scrollHeight, innerH: innerHeight,
    topbarText: document.querySelector('.topbar')?.innerText.replace(/\n+/g, ' | ').slice(0, 240),
  };
});
console.log(JSON.stringify(info, null, 2));
console.log('console errors (browser network 503 logs expected):', errs.slice(0, 8));
await page.screenshot({ path: path.resolve('screenshots/live-data-not-ready.png') });
await browser.close();
