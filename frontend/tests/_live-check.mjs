const base = 'http://127.0.0.1:18000';
for (const d of ['potential', 'idle']) {
  const r = await fetch(`${base}/api/v1/supply-demand?direction=${d}&limit=5`);
  const j = await r.json();
  console.log(d, r.status, 'scores=', (j.items || []).map((i) => i.score).join(', '), '| callout:', (j.callout || '').slice(0, 100));
}
const f = await (await fetch(`${base}/api/v1/supply-demand/formula`)).json();
console.log('idle expr:', f.idle_score.expression);
console.log('gap expr:', f.gap_score.expression);
const root = await (await fetch(`${base}/`)).text();
console.log('root refs:', [...root.matchAll(/assets\/[^"]+/g)].map((m) => m[0]).join(', '));
const js = await (await fetch(`${base}/assets/index-B1sOExq_.js`)).text();
console.log('new js has toFixed(4):', js.includes('toFixed(4)'), '| has old idle short formula 0.70:', js.includes('0.70·low_util'));
const k = await (await fetch(`${base}/api/v1/kpis`)).json();
console.log('kpi pile sub:', k.items.find((i) => i.key === 'piles')?.sub, '| avg sub:', k.items.find((i) => i.key === 'avg_load_rate')?.sub);
