#!/usr/bin/env node
/**
 * Build the D4 design document PDF from docs/d4/d4.html.
 * Uses the Playwright bundled in frontend/node_modules and the installed Edge (msedge channel).
 * Output: docs/CPW-D4-设计说明.pdf + docs/d4/preview/page-XX.png (for QA only, not part of delivery).
 */
const path = require('path');
const fs = require('fs');

const root = path.resolve(__dirname, '..', '..');
const pw = require(path.join(root, 'frontend', 'node_modules', 'playwright-core'));
const { chromium } = pw;

(async () => {
  const htmlPath = path.join(__dirname, 'd4.html');
  const pdfPath = path.join(root, 'docs', 'CPW-D4-设计说明.pdf');
  const previewDir = path.join(__dirname, 'preview');
  fs.mkdirSync(previewDir, { recursive: true });

  const browser = await chromium.launch({
    channel: 'msedge',
    headless: true,
    args: ['--force-color-profile=srgb', '--disable-lcd-text'],
  });
  const page = await browser.newPage({ viewport: { width: 1280, height: 1700 }, deviceScaleFactor: 1.4 });
  await page.emulateMedia({ media: 'print' });
  await page.goto('file:///' + htmlPath.replace(/\\/g, '/'), { waitUntil: 'load' });
  await page.waitForFunction(() => Array.from(document.images).every((img) => img.complete && img.naturalWidth > 0), null, { timeout: 30000 });
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(350);

  const layout = await page.evaluate(() => Array.from(document.querySelectorAll('.page')).map((p, i) => {
    const r = p.getBoundingClientRect();
    const content = Array.from(p.children).filter((c) => !c.classList.contains('cover-shot') && !c.classList.contains('pg-foot'));
    const maxBottom = Math.max(...content.map((c) => c.getBoundingClientRect().bottom));
    const foot = p.querySelector('.pg-foot');
    const footTop = foot ? foot.getBoundingClientRect().top : r.bottom;
    return {
      page: i + 1,
      width: Math.round(r.width * 100) / 100,
      height: Math.round(r.height * 100) / 100,
      scrollHeight: p.scrollHeight,
      clientHeight: p.clientHeight,
      scrollWidth: p.scrollWidth,
      clientWidth: p.clientWidth,
      contentBottomMm: Math.round(((maxBottom - r.top) / 96 * 25.4) * 10) / 10,
      footTopMm: Math.round(((footTop - r.top) / 96 * 25.4) * 10) / 10,
      over: p.scrollHeight > p.clientHeight + 1 || p.scrollWidth > p.clientWidth + 1,
    };
  }));
  console.log('LAYOUT', JSON.stringify(layout, null, 1));

  // Page screenshots for QA (exact .page boxes; same CSS pixels as print layout).
  const pages = await page.locator('.page').all();
  for (let i = 0; i < pages.length; i++) {
    const n = String(i + 1).padStart(2, '0');
    await pages[i].screenshot({ path: path.join(previewDir, `page-${n}.png`), type: 'png' });
  }

  await page.pdf({
    path: pdfPath,
    format: 'A4',
    printBackground: true,
    preferCSSPageSize: true,
    displayHeaderFooter: false,
    margin: { top: '0', right: '0', bottom: '0', left: '0' },
  });
  const stat = fs.statSync(pdfPath);
  console.log(`PDF ${pdfPath} (${stat.size} bytes), pages=${pages.length}`);
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
