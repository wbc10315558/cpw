<script setup>
import { computed, ref } from 'vue';
import * as echarts from 'echarts';
import PanelFrame from './PanelFrame.vue';
import PanelState from './PanelState.vue';
import { useEChart } from '../composables/useEChart';
import { S, ensureForecast } from '../store/dashboard';
import { fmtMetric, pct, nInt, timeOfSlot } from '../lib/format';

const el = ref(null);
const data = computed(() => S.forecast.data || null);
const slots = computed(() => (data.value && data.value.slots) || []);
const metrics = computed(() => (data.value && data.value.metrics) || null);
const state = computed(() => {
  if (slots.value.length) return 'ready';
  if (S.forecast.status === 'error') return 'error';
  if (S.forecast.status === 'ready') return 'empty';
  return 'loading';
});
const errorText = computed(() => S.forecast.error || '');
const retry = () => ensureForecast();
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

const chips = computed(() => {
  const m = metrics.value;
  if (!m) return [];
  const imp = Number(m.wape_improvement_pp) || 0;
  return [
    { key: 'wape', label: 'WAPE', value: pct(m.wape, 2), tone: 'warn', title: 'WAPE = Σ|pred−actual| / Σactual（越低越好；在匹配网格×时段样本上计算）' },
    { key: 'mae', label: 'MAE', value: `${Number(m.mae_kw).toFixed(2)} kW`, tone: 'default', title: 'MAE = mean|pred−actual|（单位 kW / 格·时段）' },
    { key: 'rmse', label: 'RMSE', value: `${Number(m.rmse_kw).toFixed(2)} kW`, tone: 'default', title: 'RMSE = sqrt(mean((pred−actual)²))（单位 kW / 格·时段）' },
    { key: 'base', label: '基线', value: pct(m.baseline_wape, 2), tone: 'muted', title: '基线 WAPE：前一日（09-06）同时段负荷，与模型在同一批匹配样本上对比' },
    { key: 'imp', label: '', value: `${imp >= 0 ? '↓' : '↑'}${Math.abs(imp).toFixed(2)}pp`, tone: imp >= 0 ? 'good' : 'bad', title: `WAPE 较基线改善 ${imp >= 0 ? '+' : ''}${imp.toFixed(2)}pp = (基线 WAPE − 模型 WAPE)×100` },
  ];
});

const yFmt = (v) => (v === 0 ? '0' : `${(v / 10000).toFixed(v >= 100000 ? 0 : 1)}万`);
const axisTickFmt = (v) => { const r = Math.round(v); return r >= 96 ? '24:00' : timeOfSlot(r + 1); };

function draw(chart) {
  const d = data.value;
  if (!d || !d.slots || !d.slots.length) return;
  const ss = d.slots;
  const fw = (S.meta.data && S.meta.data.data && S.meta.data.data.fault_window) || { start_slot: 69, end_slot: 80 };
  let hasBand = false;
  const lower = ss.map((s) => {
    if (s.lower_kw == null) return null;
    hasBand = true;
    return [s.slot - 1, Math.max(0, s.lower_kw)];
  });
  const delta = ss.map((s) => {
    if (s.lower_kw == null || s.upper_kw == null) return null;
    const lo = Math.max(0, s.lower_kw);
    return [s.slot - 1, Math.max(0, s.upper_kw - lo)];
  });
  const actual = ss.map((s) => (s.actual_kw == null ? null : [s.slot - 1, s.actual_kw]));
  const pred = ss.map((s) => (s.pred_kw == null ? null : [s.slot - 1, s.pred_kw]));
  const option = {
    animation: false, backgroundColor: 'transparent',
    grid: { left: 46, right: 14, top: 23, bottom: 21 },
    legend: {
      top: 1, right: 2, itemWidth: 12, itemHeight: 6, itemGap: 10, icon: 'roundRect',
      data: ['实际', '预测'],
      textStyle: { color: '#93a3c0', fontSize: 11, fontFamily: '"Microsoft YaHei", sans-serif' },
      inactiveColor: '#3d4e6b',
    },
    tooltip: {
      trigger: 'axis', confine: true, transitionDuration: 0,
      backgroundColor: 'rgba(9,16,31,.96)', borderColor: '#2a4468', borderWidth: 1, padding: [8, 10],
      textStyle: { color: '#e8eefb', fontSize: 12, fontFamily: '"Microsoft YaHei", sans-serif' },
      extraCssText: 'box-shadow:0 10px 28px rgba(0,0,0,.5);border-radius:7px;',
      axisPointer: { type: 'line', lineStyle: { color: 'rgba(160, 190, 230, 0.4)', width: 1, type: 'dashed' } },
      formatter: (params) => {
        const p = Array.isArray(params) ? params[0] : params;
        if (!p) return '';
        const idx = Math.max(0, Math.min(95, Math.round(Number(p.axisValue))));
        const s = ss[idx];
        if (!s) return '';
        const font = 'font-family:Bahnschrift,Consolas,monospace;font-variant-numeric:tabular-nums;';
        const row = (color, label, val) => `<div style="display:flex;justify-content:space-between;gap:26px;margin-top:4px;font-size:12px"><span style="color:#93a3c0"><i style="display:inline-block;width:7px;height:7px;border-radius:${label === '误差带' ? '2px' : '50%'};background:${color};margin-right:5px"></i>${label}</span><b style="${font}color:#f2f7ff">${esc(val)}</b></div>`;
        let html = `<div style="min-width:210px"><div style="font-size:12px;color:#f2f7ff;font-weight:600">${esc(s.time)}–${esc(timeOfSlot(s.slot + 1))}<span style="font-size:11px;color:#5d6e8e;font-weight:400;margin-left:6px">slot ${s.slot}</span>${s.is_fault_window ? '<span style="display:inline-block;margin-left:5px;padding:0 4px;border-radius:3px;background:rgba(255,107,107,.16);color:#ffb3b3;font-size:11px">故障窗口</span>' : ''}</div>`;
        html += row('#4da3ff', '实际', s.actual_kw == null ? '缺测' : fmtMetric('power', s.actual_kw, 'kW'));
        html += row('#ffb454', '预测', s.pred_kw == null ? '—' : fmtMetric('power', s.pred_kw, 'kW'));
        if (s.lower_kw != null && s.upper_kw != null) html += row('rgba(255,180,84,.35)', '误差带', `${fmtMetric('power', s.lower_kw, 'kW')} ~ ${fmtMetric('power', s.upper_kw, 'kW')}`);
        if (s.baseline_kw != null) html += `<div style="display:flex;justify-content:space-between;gap:26px;margin-top:4px;font-size:11px"><span style="color:#5d6e8e">前一日基线</span><span style="${font}color:#93a3c0">${esc(fmtMetric('power', s.baseline_kw, 'kW'))}</span></div>`;
        if (s.is_fault_window) html += `<div style="margin-top:5px;padding-top:5px;border-top:1px solid rgba(46,64,100,.65);font-size:11px;color:#ff9b9b">故障窗口内预测高于实际，是采集缺测造成的观测缺口，不是模型修正</div>`;
        return html + '</div>';
      },
    },
    xAxis: {
      type: 'value', min: 0, max: 96, interval: 12,
      axisLine: { lineStyle: { color: '#2a3a58' } }, axisTick: { show: false }, splitLine: { show: false },
      axisLabel: { color: '#5d6e8e', fontSize: 11, margin: 8, fontFamily: 'Bahnschrift, Consolas, monospace', formatter: axisTickFmt, showMinLabel: true, showMaxLabel: true },
    },
    yAxis: {
      type: 'value', min: 0, splitNumber: 3, axisLine: { show: false }, axisTick: { show: false },
      axisLabel: { color: '#5d6e8e', fontSize: 11, margin: 6, fontFamily: 'Bahnschrift, Consolas, monospace', formatter: yFmt },
      splitLine: { lineStyle: { color: 'rgba(38, 52, 79, 0.42)', type: 'dashed' } },
    },
    series: [
      ...(hasBand ? [
        {
          name: '下界', type: 'line', stack: 'band', data: lower, smooth: 0.2, showSymbol: false, symbol: 'none',
          lineStyle: { width: 0, opacity: 0 }, areaStyle: { opacity: 0 }, silent: true, tooltip: { show: false }, z: 1, connectNulls: false,
        },
        {
          name: '误差带', type: 'line', stack: 'band', data: delta, smooth: 0.2, showSymbol: false, symbol: 'none',
          lineStyle: { width: 0, opacity: 0 }, areaStyle: { color: 'rgba(255, 180, 84, 0.13)' }, silent: true, tooltip: { show: false }, z: 1, connectNulls: false,
        },
      ] : []),
      {
        name: '实际', type: 'line', data: actual, smooth: 0.28, smoothMonotone: 'x', showSymbol: false, symbol: 'circle', symbolSize: 5,
        connectNulls: false, z: 4,
        lineStyle: { width: 2, color: '#4da3ff', shadowColor: 'rgba(77, 163, 255, 0.45)', shadowBlur: 7 },
        itemStyle: { color: '#4da3ff' }, emphasis: { disabled: true },
        markArea: {
          silent: true, itemStyle: { color: 'rgba(255, 107, 107, 0.07)' }, label: { show: false },
          data: [[{ xAxis: fw.start_slot - 1 }, { xAxis: fw.end_slot }]],
        },
      },
      {
        name: '预测', type: 'line', data: pred, smooth: 0.28, smoothMonotone: 'x', showSymbol: false, symbol: 'circle', symbolSize: 5,
        connectNulls: false, z: 5,
        lineStyle: { width: 1.8, color: '#ffb454', shadowColor: 'rgba(255, 180, 84, 0.35)', shadowBlur: 6 },
        itemStyle: { color: '#ffb454' }, emphasis: { disabled: true },
      },
    ],
  };
  chart.setOption(option, { notMerge: true, lazyUpdate: false });
}

useEChart(el, 'forecast', draw, [() => S.forecast.data, () => S.forecast.status]);
</script>

<template>
  <PanelFrame title="负荷预测" sub="固定 09-07 · 96 时段" mark="acc" def-key="forecast" testid="panel-forecast">
    <template #actions>
      <div v-if="chips.length" class="chips" data-testid="forecast-chips">
        <span v-for="c in chips" :key="c.key" class="chip" :class="'tone-' + c.tone" :title="c.title" :data-testid="'forecast-chip-' + c.key">
          <span v-if="c.label" class="chip-l">{{ c.label }}</span><b class="chip-v num">{{ c.value }}</b>
        </span>
      </div>
    </template>
    <div class="chart-wrap">
      <div ref="el" class="chart-box" data-testid="forecast-chart"></div>
      <PanelState v-if="state !== 'ready'" :state="state" :title="state === 'error' ? '负荷预测加载失败' : state === 'loading' ? '正在载入负荷预测…' : '暂无预测数据'" :detail="state === 'error' ? errorText : state === 'empty' ? '接口返回 0 个时段；不使用伪造数据填充。' : ''" @retry="retry" />
    </div>
  </PanelFrame>
</template>

<style scoped>
.chips { display: inline-flex; align-items: center; gap: 4px; flex: none; }
.chip { display: inline-flex; align-items: baseline; gap: 3px; height: 20px; padding: 0 6px; border-radius: 5px; border: 1px solid rgba(38, 52, 79, 0.75); background: rgba(8, 15, 29, 0.55); white-space: nowrap; line-height: 20px; }
.chip-l { font-size: 11px; color: var(--text-3); }
.chip-v { font-size: 11px; font-weight: 600; color: #e8eefb; letter-spacing: 0.1px; }
.chip.tone-warn .chip-v { color: #ffd28c; }
.chip.tone-muted .chip-v { color: #b9c6dc; }
.chip.tone-good .chip-v { color: #7ae6b8; }
.chip.tone-bad .chip-v { color: #ffb3b3; }
.chart-wrap { position: relative; flex: 1; min-height: 0; }
.chart-box { width: 100%; height: 100%; min-height: 0; }
</style>
