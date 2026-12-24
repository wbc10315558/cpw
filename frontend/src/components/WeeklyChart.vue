<script setup>
import { computed, ref, onMounted, nextTick } from 'vue';
import * as echarts from 'echarts';
import PanelFrame from './PanelFrame.vue';
import PanelState from './PanelState.vue';
import { useEChart } from '../composables/useEChart';
import { S, ensureWeekly, setDate } from '../store/dashboard';
import { fmtMetric, nInt } from '../lib/format';

const el = ref(null);
const items = computed(() => (S.weekly.data && S.weekly.data.items) || []);
const state = computed(() => {
  if (items.value.length) return 'ready';
  if (S.weekly.status === 'error') return 'error';
  if (S.weekly.status === 'ready') return 'empty';
  return 'loading';
});
const errorText = computed(() => S.weekly.error || '');
const retry = () => ensureWeekly();
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

const yFmtWan = (v) => (v === 0 ? '0' : `${(v / 10000).toFixed(v >= 100000 ? 0 : 1)}万`);
const barColor = (it) => {
  if (it.is_fault_day) return new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: '#ff8c82' }, { offset: 1, color: '#dd5353' }]);
  if (it.is_weekend) return new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: '#5f7699' }, { offset: 1, color: '#3a4b69' }]);
  return new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: '#63b6ff' }, { offset: 1, color: '#2f6fc8' }]);
};

function draw(chart) {
  const its = items.value;
  if (!its.length) return;
  const option = {
    animation: false, backgroundColor: 'transparent',
    grid: { left: 48, right: 44, top: 10, bottom: 34 },
    tooltip: {
      trigger: 'axis', confine: true, transitionDuration: 0,
      backgroundColor: 'rgba(9,16,31,.96)', borderColor: '#2a4468', borderWidth: 1, padding: [8, 10],
      textStyle: { color: '#e8eefb', fontSize: 12, fontFamily: '"Microsoft YaHei", sans-serif' },
      extraCssText: 'box-shadow:0 10px 28px rgba(0,0,0,.5);border-radius:7px;',
      axisPointer: { type: 'shadow', shadowStyle: { color: 'rgba(77, 163, 255, 0.07)' } },
      formatter: (params) => {
        const p = Array.isArray(params) ? params[0] : params;
        if (!p) return '';
        const idx = typeof p.dataIndex === 'number' ? p.dataIndex : 0;
        const it = its[idx];
        if (!it) return '';
        const font = 'font-family:Bahnschrift,Consolas,monospace;font-variant-numeric:tabular-nums;';
        const tag = it.is_fault_day ? '<span style="display:inline-block;margin-left:6px;padding:0 4px;border-radius:3px;background:rgba(255,107,107,.16);color:#ffb3b3;font-size:11px">故障日</span>' : it.is_weekend ? '<span style="display:inline-block;margin-left:6px;padding:0 4px;border-radius:3px;background:rgba(143,160,189,.16);color:#b9c6dc;font-size:11px">周末</span>' : '<span style="display:inline-block;margin-left:6px;padding:0 4px;border-radius:3px;background:rgba(77,163,255,.14);color:#b9dcff;font-size:11px">工作日</span>';
        return `<div style="min-width:210px"><div style="font-size:12px;color:#f2f7ff;font-weight:600">${esc(it.dt)} ${esc(it.weekday)}${tag}</div>`
          + `<div style="display:flex;justify-content:space-between;gap:26px;margin-top:6px;font-size:12px"><span style="color:#93a3c0"><i style="display:inline-block;width:7px;height:7px;border-radius:2px;background:#4da3ff;margin-right:5px"></i>日充电量（左轴）</span><b style="${font}color:#f2f7ff">${esc(fmtMetric('energy', it.energy_kwh, 'kWh'))}</b></div>`
          + `<div style="display:flex;justify-content:space-between;gap:26px;margin-top:3px;font-size:12px"><span style="color:#93a3c0"><i style="display:inline-block;width:7px;height:7px;border-radius:50%;background:#ffb454;margin-right:5px"></i>峰值负荷（右轴）</span><b style="${font}color:#f2f7ff">${esc(fmtMetric('power', it.peak_load_kw, 'kW'))}</b></div>`
          + `<div style="margin-top:5px;padding-top:5px;border-top:1px solid rgba(46,64,100,.65);font-size:11px;color:#5d6e8e">${it.is_fault_day ? '晚高峰覆盖故障窗口 · 观测峰值偏低，未插补' : it.is_weekend ? '周末负荷低于工作日，不进入预测模型' : '工作日 · 09-07 预测模型训练样本'}</div></div>`;
      },
    },
    xAxis: {
      type: 'category', data: its.map((i) => i.dt), boundaryGap: true,
      axisLine: { lineStyle: { color: '#2a3a58' } }, axisTick: { show: false },
      axisLabel: {
        interval: 0, margin: 6,
        formatter: (val, idx) => {
          const it = its[idx] || {};
          const d = (it.dt || val || '').slice(5);
          const tagKey = it.is_fault_day ? 'tf' : it.is_weekend ? 'tw' : 'tn';
          const tag = it.is_fault_day ? `${it.weekday} · 故障` : it.is_weekend ? `${it.weekday} · 周末` : it.weekday;
          return `{d|${d}}\n{${tagKey}|${tag}}`;
        },
        rich: {
          d: { color: '#93a3c0', fontSize: 11, lineHeight: 15, fontFamily: 'Bahnschrift, Consolas, monospace', align: 'center' },
          tn: { color: '#5d6e8e', fontSize: 11, lineHeight: 14, align: 'center' },
          tw: { color: '#9fb2d0', fontSize: 11, lineHeight: 14, align: 'center' },
          tf: { color: '#ff9b9b', fontSize: 11, lineHeight: 14, align: 'center' },
        },
      },
    },
    yAxis: [
      {
        type: 'value', min: 0, splitNumber: 3, axisLine: { show: false }, axisTick: { show: false },
        axisLabel: { color: '#5d6e8e', fontSize: 11, margin: 6, fontFamily: 'Bahnschrift, Consolas, monospace', formatter: yFmtWan },
        splitLine: { lineStyle: { color: 'rgba(38, 52, 79, 0.42)', type: 'dashed' } },
      },
      {
        type: 'value', min: 0, splitNumber: 3, axisLine: { show: false }, axisTick: { show: false },
        axisLabel: { color: '#5d6e8e', fontSize: 11, margin: 6, fontFamily: 'Bahnschrift, Consolas, monospace', formatter: yFmtWan },
        splitLine: { show: false },
      },
    ],
    series: [
      {
        name: '日充电量', type: 'bar', yAxisIndex: 0, barWidth: 20, z: 2,
        data: its.map((it) => ({ value: it.energy_kwh, itemStyle: { color: barColor(it), borderRadius: [3, 3, 0, 0], ...(it.dt === S.date ? { borderColor: '#eaf6ff', borderWidth: 1.5, shadowBlur: 10, shadowColor: 'rgba(77,163,255,.65)' } : {}) } })),
        emphasis: { itemStyle: { shadowBlur: 12, shadowColor: 'rgba(77, 163, 255, 0.4)' } },
      },
      {
        name: '峰值负荷', type: 'line', yAxisIndex: 1, z: 5, data: its.map((it) => it.peak_load_kw),
        smooth: false, symbol: 'circle', symbolSize: 6, showSymbol: true,
        lineStyle: { width: 2, color: '#ffb454', shadowColor: 'rgba(255, 180, 84, 0.4)', shadowBlur: 6 },
        itemStyle: { color: '#ffb454', borderColor: '#132038', borderWidth: 1.5 },
        emphasis: { scale: 1.4 },
      },
    ],
  };
  chart.setOption(option, { notMerge: true, lazyUpdate: false });
}

const { getChart } = useEChart(el, 'weekly', draw, [() => S.weekly.data, () => S.weekly.status, () => S.date]);

onMounted(async () => {
  await nextTick();
  const chart = getChart();
  if (!chart) return;
  chart.on('click', (p) => {
    const it = items.value[p && p.dataIndex];
    if (it && it.dt && it.dt !== S.date) setDate(it.dt);
  });
});
</script>

<template>
  <PanelFrame title="7 日趋势" sub="周末 vs 故障日" mark="acc" def-key="weekly" testid="panel-weekly">
    <template #actions>
      <span class="legend"><i class="lg-bar"></i>日充电量 <span class="lg-unit">kWh · 左轴</span></span>
      <span class="legend"><i class="lg-dot"></i>峰值负荷 <span class="lg-unit">kW · 右轴</span></span>
    </template>
    <div class="chart-wrap">
      <div ref="el" class="chart-box" data-testid="weekly-chart" title="点击柱形/折线切换业务日期（也可用右上角「业务日期」下拉）"></div>
      <PanelState v-if="state !== 'ready'" :state="state" :title="state === 'error' ? '7 日趋势加载失败' : state === 'loading' ? '正在载入 7 日趋势…' : '暂无 7 日趋势数据'" :detail="state === 'error' ? errorText : state === 'empty' ? '接口返回 0 天；不使用伪造数据填充。' : ''" @retry="retry" />
    </div>
  </PanelFrame>
</template>

<style scoped>
.legend { display: inline-flex; align-items: center; gap: 4px; font-size: 11px; color: var(--text-2); white-space: nowrap; flex: none; }
.lg-unit { color: var(--text-3); }
.lg-bar { width: 8px; height: 8px; border-radius: 2px; background: linear-gradient(180deg, #63b6ff, #2f6fc8); display: inline-block; flex: none; }
.lg-dot { width: 10px; height: 2px; background: #ffb454; display: inline-block; position: relative; flex: none; }
.lg-dot::after { content: ''; position: absolute; left: 2.5px; top: -2px; width: 6px; height: 6px; border-radius: 50%; background: #ffb454; }
.chart-wrap { position: relative; flex: 1; min-height: 0; }
.chart-box { width: 100%; height: 100%; min-height: 0; }
</style>
