import crypto from 'node:crypto';
const base = 'http://127.0.0.1:18000';
const paths = ['/', '/assets/index-BItMG7zD.js', '/assets/index-CnoCWqlO.css', '/assets/echarts-BZGC1G0S.js', '/assets/vue-CeSP78cX.js'];
for (const p of paths) {
  try {
    const r = await fetch(base + p);
    const b = Buffer.from(await r.arrayBuffer());
    console.log(p, r.status, b.length, crypto.createHash('sha256').update(b).digest('hex').slice(0, 16));
    if (p === '/') console.log(' refs:', [...b.toString().matchAll(/assets\/[^"']+/g)].map((m) => m[0]).join(', '));
  } catch (e) { console.log(p, 'ERR', e.message); }
}
for (const p of ['/api/v1/health', '/api/v1/kpis', '/api/v1/map/grid?metric=energy&slot=0', '/api/v1/trends/daily', '/api/v1/districts/ranking?metric=energy', '/api/v1/quality', '/api/v1/forecast']) {
  try { const r = await fetch(base + p); const t = await r.text(); console.log(p, r.status, t.slice(0, 90).replace(/\n/g, ' ')); } catch (e) { console.log(p, 'ERR', e.message); }
}
