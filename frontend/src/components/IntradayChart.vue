<script setup>
import { computed, ref } from 'vue';
import * as echarts from 'echarts';
import PanelFrame from './PanelFrame.vue';
import PanelState from './PanelState.vue';
import { useEChart } from '../composables/useEChart';
import { S, intradayView, ensureIntraday } from '../store/dashboard';
import { fmtMetric, nInt, timeOfSlot, slotRange, pct } from '../lib/format';

const el = ref(null);
const view = intradayView;
const data = computed(() => view.value.data || null);
const slots = computed(() => (data.value && data.value.slots) || []);
const state = computed(() => {
  if (slots.value.length) return 'ready';
  if (view.value.status === 'error') return 'error';
  if (view.value.status === 'ready') return 'empty';
  return 'loading';
});
const targetLabel = computed(() => (S.focusStreet ? S.focusStreet.street : S.focusDistrict || '全市'));
const scopeLabel = computed(() => (data.value && data.value.scope && data.value.scope.label) || targetLabel.value);
const scopeType = computed(() => (data.value && data.value.scope && data.value.scope.type) || (S.focusStreet ? 'street' : S.focusDistrict ? 'district' : 'city'));
const isSub = computed(() => scopeType.value !== 'city');
const errorText = computed(() => view.value.error || '');
const retry = () => ensureIntraday(S.intradayScope.type, S.intradayScope.id);

const yFmt = (v) => {
  if (v === 0) return '0';
  if (Math.abs(v) >= 10000) return `${(v / 10000).toFixed(v >= 100000 ? 0 : 1)}万`;
  return String(Math.round(v));
};
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

function draw(chart) {
  const d = data.value;
  if (!d || !d.slots || !d.slots.length) return;
  const ss = d.slots;
  // Decide from the day's actual slot flags, not from a configuration object alone.
  // This keeps old sessionStorage-cached responses (which may still carry a fault_window
  // config on a non-fault day) from shading a normal day. Only slots with is_fault_window=true
  // produce a markArea; the window is the real flagged span.
  const faultSlots = ss.filter((s) => s && s.is_fault_window);
  const fw = faultSlots.length
    ? (d.fault_window || { start_slot: faultSlots[0].slot, end_slot: faultSlots[faultSlots.length - 1].slot })
    : null;
  const cursorIdx = S.slot > 0 ? S.slot - 1 : null;
  const loadData = ss.map((s) => [s.slot - 1, s.charge_load_kw]);
  const vehData = ss.map((s) => [s.slot - 1, s.vehicle_count]);
  const markArea = fw ? {
    silent: true,
    itemStyle: { color: 'rgba(255, 107, 107, 0.10)' },
    label: {
      show: true, position: 'insideTop', distance: 4, formatter: '故障窗口',
      color: '#ffb3b3', fontSize: 11, fontFamily: '"Microsoft YaHei", sans-serif',
      backgroundColor: 'rgba(13, 20, 36, 0.72)', padding: [1, 4], borderRadius: 3,
    },
    data: [[{ xAxis: fw.start_slot - 1 }, { xAxis: fw.end_slot }]],
  } : null;
  const markLine = cursorIdx == null ? undefined : {
    silent: true, symbol: 'none', animation: false,
    lineStyle: { color: '#ffe2b5', width: 1, type: 'solid', opacity: 0.9 },
    label: {
      show: true, position: 'insideEndTop', formatter: slotRange(S.slot),
      color: '#ffe6bd', fontSize: 11, fontFamily: 'Bahnschrift, Consolas, monospace',
      backgroundColor: 'rgba(13, 22, 40, 0.92)', borderColor: 'rgba(255, 214, 160, 0.45)', borderWidth: 1,
      borderRadius: 3, padding: [2, 4], distance: 4,
    },
    data: [{ xAxis: cursorIdx }],
  };
  const axisTickFmt = (v) => {
    const r = Math.round(v);
    return r >= 96 ? '24:00' : timeOfSlot(r + 1);
  };
  const outage = S.quality.data && S.quality.data.outage;
  const faultNote = outage
    ? `故障窗口 · 桩侧缺测 ${pct(outage.pile_missing_min, 2)}–${pct(outage.pile_missing_max, 2)}，覆盖晚高峰，未插补`
    : '故障窗口 · 采集缺测，未插补';
  const option = {
    animation: false,
    backgroundColor: 'transparent',
    grid: { left: 46, right: 44, top: 14, bottom: 21 },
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
        const fault = s.is_fault_window ? `<div style="margin-top:5px;font-size:11px;color:#ff9b9b">${esc(faultNote)}</div>` : '';
        return `<div style="min-width:196px"><div style="font-size:12px;color:#f2f7ff;font-weight:600">${esc(s.time)}–${esc(s.time_end)}<span style="font-size:11px;color:#5d6e8e;font-weight:400;margin-left:6px">slot ${s.slot}</span></div>`
          + `<div style="display:flex;justify-content:space-between;gap:26px;margin-top:6px;font-size:12px"><span style="color:#93a3c0"><i style="display:inline-block;width:7px;height:7px;border-radius:50%;background:#4da3ff;margin-right:5px"></i>充电负荷</span><b style="${font}color:#f2f7ff">${esc(fmtMetric('power', s.charge_load_kw, 'kW'))}</b></div>`
          + `<div style="display:flex;justify-content:space-between;gap:26px;margin-top:3px;font-size:12px"><span style="color:#93a3c0"><i style="display:inline-block;width:7px;height:7px;border-radius:50%;background:#2fd18a;margin-right:5px"></i>车辆数</span><b style="${font}color:#f2f7ff">${nInt(s.vehicle_count)} 辆</b></div>`
          + (s.charging_vehicle_count != null ? `<div style="display:flex;justify-content:space-between;gap:26px;margin-top:3px;font-size:11px"><span style="color:#5d6e8e">充电车辆数</span><span style="${font}color:#93a3c0">${nInt(s.charging_vehicle_count)} 辆</span></div>` : '')
          + fault + '</div>';
      },
    },
    xAxis: {
      type: 'value', min: 0, max: 96, interval: 12,
      axisLine: { lineStyle: { color: '#2a3a58' } }, axisTick: { show: false },
      splitLine: { show: false },
      axisLabel: { color: '#5d6e8e', fontSize: 11, margin: 8, fontFamily: 'Bahnschrift, Consolas, monospace', formatter: axisTickFmt, showMinLabel: true, showMaxLabel: true },
    },
    yAxis: [
      {
        type: 'value', min: 0, splitNumber: 3, name: '', axisLine: { show: false }, axisTick: { show: false },
        axisLabel: { color: '#5d6e8e', fontSize: 11, margin: 6, fontFamily: 'Bahnschrift, Consolas, monospace', formatter: yFmt },
        splitLine: { lineStyle: { color: 'rgba(38, 52, 79, 0.42)', type: 'dashed' } },
      },
      {
        type: 'value', min: 0, splitNumber: 3, axisLine: { show: false }, axisTick: { show: false },
        axisLabel: { color: '#5d6e8e', fontSize: 11, margin: 6, fontFamily: 'Bahnschrift, Consolas, monospace', formatter: yFmt },
        splitLine: { show: false },
      },
    ],
    series: [
      {
        name: '充电负荷', type: 'line', yAxisIndex: 0, data: loadData, smooth: 0.3, smoothMonotone: 'x',
        showSymbol: false, symbol: 'circle', symbolSize: 5, connectNulls: false,
        lineStyle: { width: 2, color: '#4da3ff', shadowColor: 'rgba(77, 163, 255, 0.5)', shadowBlur: 8 },
        itemStyle: { color: '#4da3ff' },
        areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: 'rgba(77, 163, 255, 0.26)' }, { offset: 1, color: 'rgba(77, 163, 255, 0.01)' }]) },
        emphasis: { disabled: true }, z: 3, ...(markArea ? { markArea } : {}), ...(markLine ? { markLine } : {}),
      },
      {
        name: '车辆数', type: 'line', yAxisIndex: 1, data: vehData, smooth: 0.3, smoothMonotone: 'x',
        showSymbol: false, symbol: 'circle', symbolSize: 4, connectNulls: false,
        lineStyle: { width: 1.6, color: '#2fd18a', type: 'dashed', opacity: 0.95 },
        itemStyle: { color: '#2fd18a' }, emphasis: { disabled: true }, z: 2,
      },
    ],
  };
  chart.setOption(option, { notMerge: true, lazyUpdate: false });
}

useEChart(el, 'intraday', draw, [() => intradayView.value.data, () => intradayView.value.status, () => S.slot, () => S.intradayKey]);
</script>

<template>
  <PanelFrame title="日内 96 点曲线" mark="acc" def-key="intraday" testid="panel-intraday">
    <template #actions>
      <span class="scope-chip" :class="{ 'is-sub': isSub }" data-testid="intraday-scope" :data-scope-type="scopeType" :title="isSub ? '当前曲线已下钻；点击地图空白或「返回全市」可复位' : '当前为全市口径'">
        <i class="dot"></i>{{ scopeLabel }}
      </span>
      <span class="legend"><i class="lg-line is-load"></i>充电负荷 <span class="lg-unit">kW · 左轴</span></span>
      <span class="legend"><i class="lg-line is-veh"></i>车辆数 <span class="lg-unit">辆 · 右轴</span></span>
    </template>

    <div class="chart-wrap">
      <div ref="el" class="chart-box" data-testid="intraday-chart"></div>
      <PanelState v-if="state !== 'ready'" :state="state" :title="state === 'error' ? '日内 96 点曲线加载失败' : state === 'loading' ? `正在载入${targetLabel} 96 点曲线…` : '暂无日内曲线数据'" :detail="state === 'error' ? errorText : state === 'empty' ? '接口返回 0 个时段；不使用伪造数据填充。' : ''" @retry="retry" />
    </div>
  </PanelFrame>
</template>

<style scoped>
.scope-chip { height: 20px; padding: 0 6px; border-radius: 4px; border: 1px solid rgba(77, 163, 255, 0.32); background: rgba(77, 163, 255, 0.1); color: #b9dcff; font-size: 11px; display: inline-flex; align-items: center; gap: 4px; white-space: nowrap; max-width: 108px; overflow: hidden; text-overflow: ellipsis; flex: none; }
.scope-chip .dot { background: #6b8bb8; box-shadow: none; }
.scope-chip.is-sub { border-color: rgba(63, 208, 216, 0.55); background: rgba(63, 208, 216, 0.13); color: #c9fbff; }
.scope-chip.is-sub .dot { background: var(--info); box-shadow: 0 0 6px rgba(63, 208, 216, 0.8); }
.legend { display: inline-flex; align-items: center; gap: 4px; font-size: 11px; color: var(--text-2); white-space: nowrap; flex: none; }
.lg-unit { color: var(--text-3); }
.lg-line { width: 12px; height: 2px; border-radius: 1px; display: inline-block; position: relative; flex: none; }
.lg-line::after { content: ''; width: 5px; height: 5px; border-radius: 50%; position: absolute; left: 3.5px; top: -1.5px; background: inherit; }
.lg-line.is-load { background: #4da3ff; }
.lg-line.is-veh { background: #2fd18a; height: 0; border-top: 2px dashed #2fd18a; }
.lg-line.is-veh::after { top: -3.5px; background: #2fd18a; }
.chart-wrap { position: relative; flex: 1; min-height: 0; }
.chart-box { width: 100%; height: 100%; min-height: 0; }
</style>
