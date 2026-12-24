<script setup>
import { computed, onMounted, onBeforeUnmount, ref, watch, nextTick, toRaw } from 'vue';
import * as echarts from 'echarts';
import shanghaiGeoRaw from '../assets/shanghai-districts.geojson?raw';
import {
  S, mapReady, mapMetricOptions, currentMetricKey, setMode, setDailyMetric, setSlotMetric,
  selectGrid, selectDistrict, openDefinition, resetMapZoom, retryMap, clearFocus, backToDistrict, retryDetail,
} from '../store/dashboard';
import { PALETTE, PALETTE_CSS, paletteColor } from '../lib/palette';
import { legendTicks, fmtMetric, fmtWan, pct, nInt, isNum, round } from '../lib/format';

const shanghaiGeo = JSON.parse(shanghaiGeoRaw);
echarts.registerMap('shanghai', shanghaiGeo);

const chartEl = ref(null);
let chart = null;
let appliedMode = null;
let lastLocateSeq = 0;
let ro = null;
let tipCtx = { metric: null, mode: 'grid', format: 'energy', unit: '', label: '' };
const optionMs = ref(null);

const options = computed(() => mapMetricOptions.value || []);
const activeMetric = computed(() => (S.slot === 0 ? S.dailyMetric : S.slotMetric));
const displayed = computed(() => S.mapData || null);
const legendMetric = computed(() => (displayed.value && displayed.value.metric) || null);
const legendStats = computed(() => (displayed.value && displayed.value.stats) || null);
const legendTicksList = computed(() => {
  const m = legendMetric.value;
  if (!m) return [];
  return legendTicks(m.vmax, m.format);
});
const legendDim = computed(() => !mapReady.value);
const slotMode = computed(() => S.slot > 0);
const viewSub = computed(() => {
  const mode = S.mapMode === 'grid' ? (S.slot > 0 ? '分时 · 5,000 有桩网格' : '全天 · 28,110 网格中心点') : (S.slot > 0 ? '区划聚合 · 16 个行政区 · 分时' : '区划聚合 · 16 个行政区');
  return mode;
});
const overlayKind = computed(() => {
  if (mapReady.value) return null;
  if (S.mapStatus === 'error') return 'error';
  return 'loading';
});
const targetDesc = computed(() => {
  const mode = S.mapMode === 'grid' ? 'map/grid' : 'map/districts';
  const metric = activeMetric.value;
  return `GET /${mode}?metric=${metric}&slot=${S.slot}`;
});
const errText = computed(() => S.mapError || '请求失败且本会话无缓存');
const emptyText = computed(() => {
  if (!mapReady.value || !displayed.value) return '';
  if (S.mapMode === 'grid') return (displayed.value.points || []).length ? '' : '接口返回 0 个网格点';
  return (displayed.value.items || []).length ? '' : '接口返回 0 个区';
});
const dstate = computed(() => S.detail);
const focusStreetName = computed(() => (S.focusStreet ? S.focusStreet.street : ''));
const loadingDetailId = computed(() => (S.detail.type === 'grid' ? S.focusGrid : S.detail.type === 'district' ? S.focusDistrict : ''));

// formatting helpers for detail overlay
function rateText(v, d) { return v == null || !isNum(v) ? '无定义' : pct(v, d != null ? d : v * 100 < 0.1 ? 3 : 2); }
function ratioText(v) { return v == null || !isNum(v) ? '无定义' : `${Math.abs(v) >= 100 ? nInt(v) : round(v, 1)} 辆/根`; }
function capText(v) { return isNum(v) ? (v >= 1e4 ? `${(v / 1e4).toFixed(1)} 万 kW` : `${nInt(v)} kW`) : '—'; }
function powerText(v) { return isNum(v) ? (v >= 1e4 ? `${(v / 1e4).toFixed(1)} 万 kW` : `${nInt(v)} kW`) : '—'; }
function energyText(v) { return isNum(v) ? (v >= 1e4 ? `${(v / 1e4).toFixed(1)} 万 kWh` : `${nInt(v)} kWh`) : '—'; }

// ---------------------------------------------------------------------------
// ECharts option builders
// ---------------------------------------------------------------------------
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

function tooltipFormatter(params) {
  const ctx = tipCtx;
  if (!ctx.metric) return '';
  const m = ctx.metric;
  const font = 'font-family:Bahnschrift,Consolas,monospace;font-variant-numeric:tabular-nums;';
  if (params.seriesType === 'scatter') {
    const v = params.value || [];
    const id = v[4] != null ? v[4] : '';
    const raw = v[3];
    const t = v[2];
    return `<div style="min-width:168px">`
      + `<div style="font-size:11px;color:#93a3c0;letter-spacing:.3px">网格 <span style="${font}color:#e8eefb;letter-spacing:.4px">${esc(id)}</span></div>`
      + `<div style="display:flex;justify-content:space-between;gap:20px;margin-top:5px;font-size:12px"><span style="color:#93a3c0">${esc(m.label)}</span><b style="${font}color:#f2f7ff">${esc(fmtMetric(m.format, raw, m.unit))}</b></div>`
      + `<div style="margin-top:6px;padding-top:5px;border-top:1px solid rgba(46,64,100,.65);font-size:11px;color:#5d6e8e">t = ${Number(t).toFixed(2)} · 点击查看该网格详情</div>`
      + `</div>`;
  }
  if (params.seriesType === 'map') {
    const data = params.data;
    if (!data || data.is_undefined) {
      return `<div><div style="font-size:12px;color:#e8eefb">${esc(params.name)}</div><div style="font-size:11px;color:#93a3c0;margin-top:4px">该指标在此区无定义，不参与着色</div></div>`;
    }
    return `<div style="min-width:160px"><div style="font-size:12px;color:#f2f7ff;font-weight:600">${esc(params.name)}</div>`
      + `<div style="display:flex;justify-content:space-between;gap:20px;margin-top:5px;font-size:12px"><span style="color:#93a3c0">${esc(m.label)}</span><b style="${font}color:#f2f7ff">${esc(data.display || fmtMetric(m.format, data.raw, m.unit))}</b></div>`
      + `<div style="margin-top:6px;padding-top:5px;border-top:1px solid rgba(46,64,100,.65);font-size:11px;color:#5d6e8e">t = ${Number(data.value).toFixed(2)} · 点击查看区级汇总</div></div>`;
  }
  return '';
}

const tooltipConf = {
  trigger: 'item', confine: true, transitionDuration: 0, enterable: false,
  backgroundColor: 'rgba(9,16,31,.96)', borderColor: '#2a4468', borderWidth: 1, padding: [8, 10],
  textStyle: { color: '#e8eefb', fontSize: 12, fontFamily: '"Microsoft YaHei", "PingFang SC", sans-serif' },
  extraCssText: 'box-shadow:0 10px 28px rgba(0,0,0,.5);border-radius:7px;',
  formatter: tooltipFormatter,
};

function geoBase(focus, interactive = true) {
  const regions = [];
  if (focus) {
    regions.push({
      name: focus,
      itemStyle: { areaColor: 'rgba(44,100,190,.40)', borderColor: '#8ecbff', borderWidth: 2.2, shadowColor: 'rgba(77,163,255,.8)', shadowBlur: 18 },
      emphasis: { disabled: true },
    });
  }
  return {
    map: 'shanghai',
    roam: interactive,
    aspectScale: 0.86,
    layoutCenter: ['39.5%', '51%'],
    layoutSize: '97%',
    zoom: 1,
    scaleLimit: { min: 0.82, max: 8 },
    selectedMode: false,
    label: { show: false },
    itemStyle: {
      areaColor: '#0b1830',
      borderColor: '#2b4b7c',
      borderWidth: 1,
      shadowColor: 'rgba(24, 74, 150, 0.55)',
      shadowBlur: 18,
    },
    emphasis: { disabled: true, label: { show: false } },
    select: { disabled: true },
    regions,
  };
}

function scatterSeries(data) {
  return {
    name: '网格中心点', type: 'scatter', coordinateSystem: 'geo', geoIndex: 0,
    data: data.points || [],
    symbol: 'circle', symbolSize: 2.6, large: false, progressive: 0,
    animation: false, animationDuration: 0,
    itemStyle: { opacity: 1, borderWidth: 0 },
    emphasis: { scale: 2.1, itemStyle: { borderColor: '#ffffff', borderWidth: 0.8, shadowColor: 'rgba(255,255,255,.55)', shadowBlur: 6 } },
    cursor: 'pointer',
    z: 4,
    silent: false,
  };
}

// A bright ring on the selected grid. Empty when there is no visible selection
// in slot 0; kept as series #2 in both full and merge options so stale rings are cleared.
function locateSeries(data) {
  const empty = { name: '定位网格', type: 'scatter', coordinateSystem: 'geo', geoIndex: 0, silent: true, data: [], z: 12, tooltip: { show: false }, emphasis: { disabled: true } };
  if (!S.focusGrid || S.slot !== 0) return empty;
  const f = S.focusGrid;
  const pt = (data.points || []).find((p) => p[4] === f);
  let xy = pt ? [pt[0], pt[1]] : null;
  if (!xy && S.mapLocate && S.mapLocate.grid_id === f) xy = [S.mapLocate.lon, S.mapLocate.lat];
  if (!xy) return empty;
  return {
    ...empty,
    data: [[xy[0], xy[1], f]],
    symbol: 'circle', symbolSize: 20,
    itemStyle: { color: 'rgba(255,214,140,0.18)', borderColor: '#ffd27a', borderWidth: 2.4, shadowColor: 'rgba(255,180,84,0.95)', shadowBlur: 18 },
  };
}

function districtSeries(data, focus, full = false) {
  const items = data.items || [];
  return {
    name: '区划聚合', type: 'map', map: 'shanghai', animation: false,
    ...(full ? { roam: true, aspectScale: 0.86, layoutCenter: ['39.5%', '51%'], layoutSize: '97%', zoom: 1, scaleLimit: { min: 0.82, max: 8 } } : {}),
    selectedMode: false, cursor: 'pointer', z: 3,
    data: items.map((it) => {
      const undef = !!it.is_undefined || it.t == null;
      const selected = focus && it.name === focus;
      return {
        name: it.name, value: undef ? 0 : it.t, raw: it.value, display: it.display, is_undefined: undef,
        itemStyle: {
          areaColor: undef ? '#0b1830' : paletteColor(it.t),
          borderColor: selected ? '#f4faff' : 'rgba(160, 202, 255, 0.56)',
          borderWidth: selected ? 2.4 : 1.05,
          shadowColor: selected ? 'rgba(77,163,255,.95)' : 'rgba(8, 20, 42, 0.55)',
          shadowBlur: selected ? 20 : 6,
        },
      };
    }),
    emphasis: {
      label: { show: false },
      itemStyle: { borderColor: '#ffffff', borderWidth: 1.9, shadowColor: 'rgba(150,205,255,.85)', shadowBlur: 16 },
    },
    select: { disabled: true },
    label: { show: false },
  };
}

function fullOption(data, mode, focus) {
  const base = {
    animation: false, backgroundColor: 'transparent',
    tooltip: tooltipConf,
    geo: geoBase(focus, true),
  };
  if (mode === 'grid') {
    return {
      ...base,
      visualMap: {
        show: false, type: 'continuous', min: 0, max: 1, dimension: 2, seriesIndex: 0,
        inRange: { color: PALETTE }, calculable: false, hoverLink: false,
      },
      series: [scatterSeries(data), locateSeries(data)],
    };
  }
  // District choropleth: the map series owns its own geo coordinate system (no separate
  // geo component), so per-region itemStyle.areaColor + roam state work reliably.
  return { animation: false, backgroundColor: 'transparent', tooltip: tooltipConf, series: [districtSeries(data, focus, true)] };
}

function setTipCtx(data) {
  const m = data.metric || {};
  tipCtx = { metric: m, mode: data.mode, format: m.format, unit: m.unit || '', label: m.label || '' };
}

function draw() {
  if (!chart) return;
  const raw = toRaw(S.mapData);
  if (!raw || raw.mode !== S.mapMode || !mapReady.value) return;
  const mode = S.mapMode;
  const focus = S.focusDistrict;
  setTipCtx(raw);
  const t0 = performance.now();
  const modeChanged = mode !== appliedMode;
  try {
    if (mode !== appliedMode) {
      chart.setOption(fullOption(raw, mode, focus), { notMerge: true, lazyUpdate: false });
      appliedMode = mode;
    } else {
      // Same geo mode: merge ONLY the series (no geo/visualMap) → user zoom/pan state is preserved.
      if (mode === 'grid') {
        chart.setOption({ series: [scatterSeries(raw), locateSeries(raw)] }, { notMerge: false, lazyUpdate: false });
      } else {
        chart.setOption({ series: [districtSeriesMerge(raw, focus)] }, { notMerge: false, lazyUpdate: false });
      }
    }
    optionMs.value = Math.round((performance.now() - t0) * 10) / 10;
    S.timings.lastMapSetOptionMs = optionMs.value;
    S.timings.mapFrames += 1;
    if (S.timings.mapReadyAt == null) {
      S.timings.mapReadyAt = typeof performance !== 'undefined' ? performance.now() : null;
      performance.mark && performance.mark('cpw-map-first-frame');
    }
    // Re-apply the locate after a full rebuild (mode switch) even if a watcher applied it just before
    // this draw: fullOption resets geo.zoom to 1, and only the post-draw apply will stick.
    if (S.mapLocate && (modeChanged || S.mapLocate.seq !== lastLocateSeq) && S.mapMode === 'grid' && S.slot === 0 && mapReady.value) {
      // Do not issue a second setOption in the same tick as a notMerge fullOption rebuild:
      // let ECharts finish creating the geo component first, then merge center/zoom.
      nextTick(() => {
        if (S.mapLocate && S.mapMode === 'grid' && S.slot === 0 && mapReady.value) applyLocate();
      });
    }
  } catch (e) {
    // Never let a chart error blank the dashboard.
    console.error('[SpaceMap] setOption failed', e);
  }
}

// Merge series for the district map without losing the user's current roam state:
// read the live series zoom/center and write them back explicitly, and never re-send layout props.
function districtSeriesMerge(raw, focus) {
  const s = districtSeries(raw, focus, false);
  try {
    const cur = (chart.getOption().series || [])[0] || {};
    if (cur.zoom != null) s.zoom = cur.zoom;
    if (cur.center != null && cur.center.length === 2) s.center = cur.center;
  } catch (e) { /* ignore */ }
  return s;
}

function applyHighlight() {
  if (!chart || !S.mapData || !mapReady.value) return;
  if (appliedMode !== S.mapMode) return;
  const focus = S.focusDistrict;
  try {
    if (S.mapMode === 'grid') {
      const opt = chart.getOption();
      const g = (opt.geo && opt.geo[0]) || {};
      const geo = { regions: focus ? [{ name: focus, itemStyle: { areaColor: 'rgba(44,100,190,.40)', borderColor: '#8ecbff', borderWidth: 2.2, shadowColor: 'rgba(77,163,255,.8)', shadowBlur: 18 }, emphasis: { disabled: true } }] : [] };
      // Re-apply the current roam state explicitly so highlighting never resets zoom/center.
      if (g.zoom != null) geo.zoom = g.zoom;
      if (g.center != null) geo.center = g.center;
      chart.setOption({ geo }, { notMerge: false });
    } else {
      chart.setOption({ series: [districtSeriesMerge(toRaw(S.mapData), focus)] }, { notMerge: false });
    }
  } catch (e) { /* non-fatal */ }
}

// Center/zoom the geo view on the grid requested by a supply-demand row click.
// Only geo.center/zoom are sent (no layout props), so existing roam handling keeps working.
function applyLocate() {
  const loc = S.mapLocate;
  if (!chart || !loc || S.mapMode !== 'grid' || S.slot !== 0 || !mapReady.value) return;
  const lon = Number(loc.lon), lat = Number(loc.lat);
  if (!Number.isFinite(lon) || !Number.isFinite(lat) || (lon === 0 && lat === 0)) { lastLocateSeq = loc.seq; return; }
  try {
    // Only merge center/zoom once the grid option (geo + visualMap) has actually been applied.
    if (!(chart.getOption().geo || []).length) return;
    chart.setOption({ geo: { center: [lon, lat], zoom: 8 } }, { notMerge: false, lazyUpdate: false });
    lastLocateSeq = loc.seq;
  } catch (e) { /* non-fatal: map remains usable */ }
}

function refreshFocusOverlay() {
  if (!chart || !S.mapData || !mapReady.value || S.mapMode !== 'grid') return;
  try {
    // Never merge scatter-only series over a district(map-series) option: without geo/visualMap
    // the points would have no coordinate system. Let draw() do the notMerge full rebuild first.
    const opt = chart.getOption();
    if (!(opt.geo || []).length || !(opt.visualMap || []).length) return;
    chart.setOption({ series: [scatterSeries(toRaw(S.mapData)), locateSeries(toRaw(S.mapData))] }, { notMerge: false, lazyUpdate: false });
  } catch (e) { /* non-fatal */ }
}

function resetView() {
  if (!chart || !S.mapData || !mapReady.value) return;
  const raw = toRaw(S.mapData);
  setTipCtx(raw);
  chart.setOption(fullOption(raw, S.mapMode, S.focusDistrict), { notMerge: true, lazyUpdate: false });
  appliedMode = S.mapMode;
}

onMounted(() => {
  chart = echarts.init(chartEl.value, null, { renderer: 'canvas', devicePixelRatio: Math.min(2, window.devicePixelRatio || 1) });
  if (typeof window !== 'undefined') {
    window.__CPW_DEBUG__ = window.__CPW_DEBUG__ || {};
    window.__CPW_DEBUG__.charts = window.__CPW_DEBUG__.charts || {};
    window.__CPW_DEBUG__.charts.map = chart;
    window.__CPW_DEBUG__.getMapOption = () => chart.getOption();
    window.__CPW_DEBUG__.mapToPixel = (lon, lat) => chart.convertToPixel(S.mapMode === 'grid' ? { geoIndex: 0 } : { seriesIndex: 0 }, [lon, lat]);
  }
  chart.on('click', (params) => {
    if (!params) return;
    if (params.seriesType === 'scatter') {
      const v = params.value;
      const id = Array.isArray(v) ? v[4] : v && v.gridId;
      if (id != null) selectGrid(String(id));
    } else if (params.seriesType === 'map') {
      if (params.name) selectDistrict(params.name);
    }
  });
  chart.getZr().on('dblclick', () => { /* reserved: no implicit reset; use 复位视图 */ });
  ro = new ResizeObserver(() => { if (chart) chart.resize(); });
  ro.observe(chartEl.value);
  if (S.mapResetSeq || S.mapData) nextTick(draw);
});
watch(() => S.mapSeq, () => { nextTick(draw); }, { flush: 'post' });
watch(() => S.mapMode, () => { nextTick(draw); }, { flush: 'post' });
watch(() => S.mapResetSeq, () => { appliedMode = null; nextTick(() => { if (mapReady.value) draw(); else resetView(); }); }, { flush: 'post' });
watch(() => S.focusDistrict, () => { nextTick(applyHighlight); }, { flush: 'post' });
watch(() => S.focusGrid, () => { nextTick(refreshFocusOverlay); }, { flush: 'post' });
watch(() => (S.mapLocate && S.mapLocate.seq) || 0, () => {
  nextTick(() => {
    if (!S.mapLocate) return;
    if (mapReady.value && S.mapMode === 'grid' && S.slot === 0) { refreshFocusOverlay(); applyLocate(); }
    else if (!mapReady.value && S.mapMode === 'grid' && S.slot === 0) { /* requestMap will draw then applyLocate */ }
  });
}, { flush: 'post' });

onBeforeUnmount(() => {
  if (ro) { ro.disconnect(); ro = null; }
  if (chart) { chart.dispose(); chart = null; }
  if (typeof window !== 'undefined' && window.__CPW_DEBUG__) {
    if (window.__CPW_DEBUG__.charts) delete window.__CPW_DEBUG__.charts.map;
    delete window.__CPW_DEBUG__.getMapOption;
    delete window.__CPW_DEBUG__.mapToPixel;
  }
});

function clickMetric(m) {
  if (S.slot === 0) setDailyMetric(m);
  else setSlotMetric(m);
}
function onResetZoom() { resetMapZoom(); }
</script>

<template>
  <section class="map-panel" data-testid="map-panel" aria-label="空间一张图">
    <div ref="chartEl" class="map-chart" data-testid="map-chart"></div>

    <!-- tool overlay: metric / mode / definition -->
    <div class="map-tools" data-testid="map-tools">
      <div class="mt-title">
        <span class="title-mark"></span>
        <h3 class="panel-title">空间一张图</h3>
        <span class="mt-sub">{{ viewSub }}</span>
        <button class="icon-btn" type="button" data-testid="map-def" title="查看空间一张图口径、色域与无定义说明" aria-label="空间一张图口径" @click="openDefinition('map')">?</button>
      </div>
      <div class="mt-row">
        <span class="mt-label">指标</span>
        <div class="seg mt-seg" role="tablist" aria-label="地图指标">
          <button
            v-for="m in options"
            :key="m.key"
            class="seg-btn"
            :class="{ active: activeMetric === m.key }"
            type="button"
            role="tab"
            :aria-selected="activeMetric === m.key"
            :data-testid="'map-metric-' + m.key"
            :title="`${m.label}${m.unit ? '（' + m.unit + '）' : ''}`"
            @click="clickMetric(m.key)"
          >{{ m.label }}</button>
        </div>
      </div>
      <div class="mt-row">
        <span class="mt-label">模式</span>
        <div class="seg mt-seg" role="tablist" aria-label="地图模式">
          <button class="seg-btn" :class="{ active: S.mapMode === 'grid' }" type="button" role="tab" :aria-selected="S.mapMode === 'grid'" data-testid="map-mode-grid" title="28,110 个 500m 网格中心点散点" @click="setMode('grid')">
            <svg width="11" height="11" viewBox="0 0 12 12" fill="none" aria-hidden="true"><circle cx="2.4" cy="2.4" r="1.2" fill="currentColor"/><circle cx="6" cy="2.4" r="1.2" fill="currentColor"/><circle cx="9.6" cy="2.4" r="1.2" fill="currentColor"/><circle cx="2.4" cy="6" r="1.2" fill="currentColor"/><circle cx="6" cy="6" r="1.2" fill="currentColor"/><circle cx="9.6" cy="6" r="1.2" fill="currentColor"/><circle cx="2.4" cy="9.6" r="1.2" fill="currentColor"/><circle cx="6" cy="9.6" r="1.2" fill="currentColor"/><circle cx="9.6" cy="9.6" r="1.2" fill="currentColor"/></svg>
            网格散点
          </button>
          <button class="seg-btn" :class="{ active: S.mapMode === 'district' }" type="button" role="tab" :aria-selected="S.mapMode === 'district'" data-testid="map-mode-district" title="16 个行政区聚合 choropleth" @click="setMode('district')">
            <svg width="11" height="11" viewBox="0 0 12 12" fill="none" aria-hidden="true"><path d="M1.5 2.6 4.4 1.5l3 1.3 3.1-1v7.6l-3.1 1.1-3-1.3-2.9 1.1V2.6Z" stroke="currentColor" stroke-width="1.1" stroke-linejoin="round"/><path d="M4.4 1.5v7.6M7.4 2.8v7.6" stroke="currentColor" stroke-width="1" /></svg>
            区划聚合
          </button>
        </div>
        <button class="map-mini-btn" type="button" data-testid="map-reset-zoom" title="复位地图缩放与平移（切换指标/时段不会重置缩放）" @click="onResetZoom">复位视图</button>
      </div>
      <div class="mt-hint">
        <template v-if="S.playWaiting"><span class="spinner is-sm"></span><span class="mt-wait">预取下一帧 · 未就绪不推进</span></template>
        <template v-else-if="S.playError"><span class="mt-err">{{ S.playError }}</span></template>
        <template v-else>点击散点看详情 · 滚轮缩放 / 拖拽平移 · 切换指标保留缩放</template>
      </div>
    </div>

    <!-- map loading / error overlay (never blank) -->
    <div v-if="overlayKind || emptyText" class="map-state" data-testid="map-state" :data-kind="emptyText ? 'empty' : overlayKind">
      <div class="ms-card">
        <template v-if="overlayKind === 'loading'">
          <div class="spinner"></div>
          <div class="ms-title">{{ S.slot > 0 ? '正在载入分时帧…' : S.mapMode === 'district' ? '正在加载区划聚合…' : '正在载入空间数据…' }}</div>
          <div class="ms-sub mono">{{ targetDesc }}</div>
        </template>
        <template v-else-if="overlayKind === 'error'">
          <svg width="26" height="26" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 3.5 21.2 19.5H2.8L12 3.5Z" stroke="#ff6b6b" stroke-width="1.5" stroke-linejoin="round"/><path d="M12 9.2v4.6" stroke="#ff6b6b" stroke-width="1.7" stroke-linecap="round"/><circle cx="12" cy="16.4" r="0.95" fill="#ff6b6b"/></svg>
          <div class="ms-title">空间数据加载失败</div>
          <div class="ms-sub">{{ errText }} · 接口异常且本会话无缓存，不使用伪造数据填充</div>
          <div class="ms-actions">
            <button class="retry-btn" type="button" data-testid="map-retry" @click="retryMap()">重新加载</button>
            <button class="retry-btn is-ghost" type="button" @click="openDefinition('map')">查看空间口径</button>
          </div>
        </template>
        <template v-else>
          <div class="ms-title">当前视图没有可绘制的数据</div>
          <div class="ms-sub">{{ emptyText }} · 不使用伪造数据填充</div>
          <div class="ms-actions"><button class="retry-btn" type="button" @click="retryMap()">重新加载</button></div>
        </template>
      </div>
    </div>

    <!-- detail overlay (top-right) -->
    <div class="map-detail" data-testid="map-detail">
      <!-- 1. grid selected -->
      <template v-if="S.detail.type === 'grid' && S.focusGrid">
        <div class="md-head">
          <div class="md-head-l">
            <span class="md-eyebrow">网格详情</span>
            <span class="md-id mono" data-testid="detail-grid-id">{{ S.focusGrid }}</span>
          </div>
          <button class="md-close" type="button" title="取消选择" aria-label="取消选择" @click="clearFocus()">×</button>
        </div>
        <template v-if="S.detail.status === 'loading'">
          <div class="md-state"><div class="spinner"></div><span>正在读取网格 {{ focusGrid }} 详情…</span></div>
        </template>
        <template v-else-if="S.detail.status === 'error'">
          <div class="md-state is-error">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 3.5 21.2 19.5H2.8L12 3.5Z" stroke="#ff6b6b" stroke-width="1.6" stroke-linejoin="round"/><path d="M12 9.2v4.6" stroke="#ff6b6b" stroke-width="1.8" stroke-linecap="round"/></svg>
            <span class="md-err-title">未找到该网格或接口异常</span>
            <span class="md-err-sub">{{ S.detail.error || '请求失败' }} · 不使用伪造数据填充</span>
            <button class="retry-btn" type="button" @click="retryDetail()">重新加载</button>
          </div>
        </template>
        <template v-else-if="S.detail.data">
          <div class="md-region">
            <span class="md-tag">{{ S.detail.data.xzq_name }}</span>
            <span class="md-sep">·</span>
            <span class="md-street">{{ S.detail.data.jd_name }}</span>
          </div>
          <div class="md-grid" data-testid="detail-grid-fields">
            <div class="mf"><span class="mf-l">充电桩</span><span class="mf-v num">{{ nInt(S.detail.data.pile_cnt) }}<i>根</i></span></div>
            <div class="mf"><span class="mf-l">充电站</span><span class="mf-v num">{{ nInt(S.detail.data.station_cnt) }}<i>座</i></span></div>
            <div class="mf"><span class="mf-l">装机容量</span><span class="mf-v num">{{ capText(S.detail.data.capacity_kw) }}</span></div>
            <div class="mf"><span class="mf-l">平均负载率</span><span class="mf-v num" :class="{ 'is-warnv': S.detail.data.load_rate != null && S.detail.data.load_rate > 0.08 }">{{ rateText(S.detail.data.load_rate) }}</span></div>
            <div class="mf"><span class="mf-l">日充电量</span><span class="mf-v num">{{ energyText(S.detail.data.energy_kwh) }}</span></div>
            <div class="mf"><span class="mf-l">日均功率</span><span class="mf-v num">{{ powerText(S.detail.data.avg_load_kw) }}</span></div>
            <div class="mf"><span class="mf-l">日均车流</span><span class="mf-v num">{{ nInt(S.detail.data.avg_daily_traffic) }}<i>辆/日</i></span></div>
            <div class="mf"><span class="mf-l">日均充电车次</span><span class="mf-v num">{{ nInt(S.detail.data.daily_charging_vehicle_count) }}<i>辆/日</i></span></div>
            <div class="mf"><span class="mf-l">车桩比</span><span class="mf-v num">{{ ratioText(S.detail.data.vehicle_pile_ratio) }}</span></div>
            <div class="mf"><span class="mf-l">桩型数</span><span class="mf-v num">{{ S.detail.data.pile_type_cnt }}<i>类</i></span></div>
          </div>
          <div class="md-scores">
            <div class="ms-item"><span class="ms-l">缺口分</span><b class="num">{{ Number(S.detail.data.gap_score).toFixed(1) }}</b><span class="ms-r">排名 #{{ nInt(S.detail.data.gap_rank) }}</span></div>
            <div class="ms-item"><span class="ms-l">闲置分</span><b class="num">{{ S.detail.data.idle_score == null ? '—' : Number(S.detail.data.idle_score).toFixed(1) }}</b><span class="ms-r">{{ S.detail.data.idle_rank == null ? '无桩网格无定义' : '排名 #' + nInt(S.detail.data.idle_rank) }}</span></div>
          </div>
          <div class="md-foot">
            <div class="md-src"><i class="dot" :class="S.detail.data.hbase_status === 'ok' ? 'ok' : 'warn'"></i>HBase <span class="mono">cpw:grid_latest</span> {{ S.detail.data.hbase_status === 'ok' ? '已核验' : S.detail.data.hbase_status || '不可用' }}</div>
            <div class="md-src"><span class="mono">ads_grid_snapshot</span> · 数据时间 <span class="mono">{{ S.detail.data.data_time }}</span></div>
            <div class="md-links"><button class="link-btn" type="button" @click="openDefinition('map')">空间口径</button><span class="dim">·</span><button class="link-btn" type="button" @click="openDefinition('supply_demand')">评分口径</button></div>
          </div>
        </template>
      </template>

      <!-- 2. district selected -->
      <template v-else-if="S.detail.type === 'district' && S.focusDistrict">
        <div class="md-head">
          <div class="md-head-l">
            <span class="md-eyebrow">行政区详情</span>
            <span class="md-id" data-testid="detail-district-name">{{ S.focusDistrict }}</span>
          </div>
          <button class="md-close" type="button" title="返回全市（清除选择）" aria-label="返回全市" @click="clearFocus()">×</button>
        </div>
        <div v-if="S.focusStreet" class="md-drill">
          <span>已下钻街道：<b>{{ S.focusStreet.street }}</b></span>
          <button class="link-btn" type="button" @click="backToDistrict()">返回区级曲线</button>
        </div>
        <template v-if="S.detail.status === 'loading'">
          <div class="md-state"><div class="spinner"></div><span>正在读取 {{ S.focusDistrict }} 汇总…</span></div>
        </template>
        <template v-else-if="S.detail.status === 'error'">
          <div class="md-state is-error">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 3.5 21.2 19.5H2.8L12 3.5Z" stroke="#ff6b6b" stroke-width="1.6" stroke-linejoin="round"/><path d="M12 9.2v4.6" stroke="#ff6b6b" stroke-width="1.8" stroke-linecap="round"/></svg>
            <span class="md-err-title">区级汇总加载失败</span>
            <span class="md-err-sub">{{ S.detail.error || '请求失败' }} · 不使用伪造数据填充</span>
            <button class="retry-btn" type="button" @click="retryDetail">重新加载</button>
          </div>
        </template>
        <template v-else-if="S.detail.data">
          <div class="md-grid" data-testid="detail-district-fields">
            <div class="mf"><span class="mf-l">陆域网格</span><span class="mf-v num">{{ nInt(S.detail.data.grid_cnt) }}<i>格</i></span></div>
            <div class="mf"><span class="mf-l">街道 / 镇</span><span class="mf-v num">{{ nInt(S.detail.data.street_cnt) }}<i>个</i></span></div>
            <div class="mf"><span class="mf-l">充电桩</span><span class="mf-v num">{{ nInt(S.detail.data.pile_cnt) }}<i>根</i></span></div>
            <div class="mf"><span class="mf-l">充电站</span><span class="mf-v num">{{ nInt(S.detail.data.station_cnt) }}<i>座</i></span></div>
            <div class="mf"><span class="mf-l">装机容量</span><span class="mf-v num">{{ capText(S.detail.data.capacity_kw) }}</span></div>
            <div class="mf"><span class="mf-l">平均负载率</span><span class="mf-v num">{{ rateText(S.detail.data.load_rate) }}</span></div>
            <div class="mf"><span class="mf-l">日充电量</span><span class="mf-v num">{{ energyText(S.detail.data.energy_kwh) }}</span></div>
            <div class="mf"><span class="mf-l">日均功率</span><span class="mf-v num">{{ powerText(S.detail.data.avg_power_kw) }}</span></div>
            <div class="mf"><span class="mf-l">日均车流</span><span class="mf-v num">{{ nInt(S.detail.data.avg_daily_traffic) }}<i>辆/日</i></span></div>
            <div class="mf"><span class="mf-l">车桩比</span><span class="mf-v num">{{ ratioText(S.detail.data.vehicle_pile_ratio) }}</span></div>
          </div>
          <div class="md-foot">
            <div class="md-src"><span class="mono">ads_district_daily</span> · <span class="mono">dim_grid</span> · 数据日期 <span class="mono">{{ S.detail.data.dt }}</span></div>
            <div class="md-links">
              <button class="link-btn" type="button" @click="clearFocus()">返回全市</button><span class="dim">·</span>
              <button class="link-btn" type="button" @click="openDefinition('district_rank')">区排名口径</button><span class="dim">·</span>
              <button class="link-btn" type="button" @click="openDefinition('map')">空间口径</button>
            </div>
          </div>
        </template>
      </template>

      <!-- 3. idle guide -->
      <template v-else>
        <div class="md-guide-head">
          <span class="title-mark"></span><span class="md-guide-title">点击地图上的网格或行政区</span>
        </div>
        <div class="md-guide">
          <div class="mg-item"><span class="mg-k">网格</span><span class="mg-v">点击 500m 中心点散点 → 该格桩数、容量、负载率、车流、评分与 HBase 核验</span></div>
          <div class="mg-item"><span class="mg-k">行政区</span><span class="mg-v">切到「区划聚合」点击区，或点左侧区排名 → 查看区级汇总，联动街道 Top10 与底部 96 点曲线</span></div>
          <div class="mg-item"><span class="mg-k">街道</span><span class="mg-v">点击右侧街道 Top10 条形 → 底部曲线下钻到该街道</span></div>
        </div>
        <div class="md-guide-note">
          <b>注意：</b>负载率与车桩比在无桩网格上无定义，不参与着色，不是数据缺失；0 是有效值，以最低色阶显示。
        </div>
      </template>
    </div>

    <!-- legend overlay (bottom-right) -->
    <div class="map-legend" data-testid="map-legend" :class="{ 'is-stale': legendDim }">
      <template v-if="legendMetric">
        <div class="ml-head">
          <span class="ml-title">{{ legendMetric.label }}</span>
          <span class="ml-unit">{{ legendMetric.unit }}</span>
        </div>
        <div class="ml-bar" :style="{ background: PALETTE_CSS }" role="img" :aria-label="`${legendMetric.label} 连续色带，上限 ${legendMetric.vmax}`">
          <i v-for="tk in legendTicksList" :key="tk.t" class="ml-tick" :style="{ left: (tk.t * 100) + '%' }"></i>
        </div>
        <div class="ml-ticks">
          <span v-for="tk in legendTicksList" :key="tk.t" class="num">{{ tk.text }}</span>
        </div>
        <div class="ml-stats" title="无定义网格不参与着色（不是数据缺失）；无定义值不放进 points">
          <span>着色 <b class="num">{{ nInt(legendStats.colored) }}</b>/<span class="num">{{ nInt(legendStats.universe) }}</span></span>
          <span class="ml-sep">·</span>
          <span>零值 <b class="num">{{ nInt(legendStats.zero) }}</b></span>
          <span class="ml-sep">·</span>
          <span>无定义 <b class="num">{{ nInt(legendStats.undefined) }}</b></span>
        </div>
        <div class="ml-note">
          色域上限 = p99（<span class="num">{{ fmtMetric(legendMetric.format, legendMetric.vmax, legendMetric.unit) }}</span>），超出钳至最深色；色带按 <span class="mono">t=√(v/vmax)</span> 分布
        </div>
        <div class="ml-note">
          <i class="ml-zero"></i>零值不隐藏：最低色阶即「无桩 / 无电量」，是有效值{{ slotMode ? '；分时缺测不参与着色' : legendMetric.key === 'load_rate' || legendMetric.key === 'vehicle_pile_ratio' ? '；无桩网格该指标无定义' : '' }}
        </div>
      </template>
      <template v-else>
        <div class="ml-head"><span class="ml-title">颜色图例</span></div>
        <div class="ml-bar" :style="{ background: PALETTE_CSS }"></div>
        <div class="ml-note">等待地图数据返回后显示当前指标的 p99 色域上限与刻度。</div>
      </template>
    </div>
  </section>
</template>

<style scoped>
.map-panel {
  position: relative; width: 100%; height: 100%; min-height: 0; overflow: hidden;
  border-radius: 10px; border: 1px solid rgba(50, 80, 130, 0.5);
  background:
    radial-gradient(640px 520px at 39% 52%, rgba(26, 58, 108, 0.5) 0%, rgba(15, 33, 64, 0.14) 48%, rgba(8, 14, 27, 0) 72%),
    linear-gradient(165deg, rgba(13, 23, 44, 0.98) 0%, rgba(9, 16, 30, 0.99) 60%, rgba(7, 13, 25, 1) 100%);
  box-shadow: 0 12px 30px rgba(0, 0, 0, 0.32), inset 0 1px 0 rgba(150, 190, 255, 0.06);
}
.map-panel::before {
  content: ''; position: absolute; inset: 0; pointer-events: none; z-index: 0;
  background-image: radial-gradient(rgba(90, 130, 190, 0.13) 0.7px, transparent 0.8px);
  background-size: 14px 14px;
  mask-image: radial-gradient(ellipse 62% 60% at 40% 52%, rgba(0, 0, 0, 0.9), transparent 82%);
  -webkit-mask-image: radial-gradient(ellipse 62% 60% at 40% 52%, rgba(0, 0, 0, 0.9), transparent 82%);
}
.map-chart { position: absolute; inset: 0; z-index: 1; }
.map-tools {
  position: absolute; left: 12px; top: 10px; z-index: 9;
  max-width: 740px; padding: 8px 10px 7px;
  border-radius: 9px; border: 1px solid rgba(52, 82, 126, 0.62);
  background: linear-gradient(170deg, rgba(12, 22, 42, 0.92), rgba(8, 15, 29, 0.88));
  backdrop-filter: blur(8px);
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.34), inset 0 1px 0 rgba(160, 200, 255, 0.07);
}
.mt-title { display: flex; align-items: center; gap: 7px; height: 22px; margin-bottom: 4px; }
.mt-title .icon-btn { margin-left: 2px; }
.mt-sub { font-size: 11px; color: var(--text-3); white-space: nowrap; }
.mt-row { display: flex; align-items: center; gap: 7px; height: 27px; }
.mt-label { width: 24px; flex: none; font-size: 11px; color: var(--text-3); letter-spacing: 0.3px; }
.mt-seg { flex: none; gap: 2px; padding: 2px; }
.mt-seg .seg-btn { height: 21px; padding: 0 9px; gap: 4px; }
.mt-seg .seg-btn svg { opacity: 0.8; }
.map-mini-btn { height: 21px; margin-left: 2px; padding: 0 7px; border-radius: 5px; border: 1px solid var(--line-2); background: rgba(10, 18, 34, 0.6); color: var(--text-3); font-family: inherit; font-size: 11px; cursor: pointer; white-space: nowrap; transition: 0.15s; }
.map-mini-btn:hover { color: #dcecff; border-color: var(--acc); background: rgba(77, 163, 255, 0.12); }
.mt-hint { display: flex; align-items: center; gap: 5px; height: 16px; margin-top: 1px; font-size: 11px; color: var(--text-3); line-height: 16px; white-space: nowrap; }
.mt-wait { color: #ffd28c; }
.mt-err { color: #ffb3b3; overflow: hidden; text-overflow: ellipsis; }

.map-state { position: absolute; inset: 0; z-index: 6; display: flex; align-items: center; justify-content: center; background: radial-gradient(ellipse at 40% 52%, rgba(7, 13, 25, 0.5), rgba(7, 13, 25, 0.78)); pointer-events: none; }
.ms-card { pointer-events: auto; display: flex; flex-direction: column; align-items: center; gap: 7px; width: 340px; padding: 16px 18px; border-radius: 10px; border: 1px solid rgba(52, 82, 126, 0.62); background: linear-gradient(170deg, rgba(15, 27, 50, 0.97), rgba(9, 16, 30, 0.97)); box-shadow: 0 14px 40px rgba(0, 0, 0, 0.5); text-align: center; }
.ms-title { font-size: 13px; font-weight: 600; color: var(--text-1); }
.ms-sub { font-size: 11px; line-height: 1.55; color: var(--text-3); }
.ms-actions { display: flex; gap: 6px; margin-top: 2px; }
.retry-btn.is-ghost { border-color: var(--line-2); background: rgba(19, 28, 48, 0.7); color: var(--text-2); }

.map-detail {
  position: absolute; top: 12px; right: 12px; z-index: 9; width: 280px; max-height: 478px;
  border-radius: 9px; border: 1px solid rgba(54, 86, 132, 0.66);
  background: linear-gradient(172deg, rgba(12, 23, 43, 0.95) 0%, rgba(8, 15, 29, 0.94) 100%);
  backdrop-filter: blur(9px);
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.42), inset 0 1px 0 rgba(160, 200, 255, 0.08);
  padding: 10px 11px 9px; overflow: hidden;
}
.md-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 5px; min-height: 22px; }
.md-head-l { display: flex; align-items: baseline; gap: 7px; min-width: 0; }
.md-eyebrow { font-size: 11px; color: var(--text-3); letter-spacing: 0.4px; flex: none; }
.md-id { font-size: 17px; font-weight: 700; color: #f4f9ff; letter-spacing: 0.4px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; line-height: 22px; }
.md-close { width: 20px; height: 20px; flex: none; border-radius: 5px; border: 1px solid var(--line-2); background: transparent; color: var(--text-3); font-size: 14px; line-height: 1; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; }
.md-close:hover { color: #fff; border-color: var(--acc); background: rgba(77, 163, 255, 0.15); }
.md-region { display: flex; align-items: center; gap: 5px; margin-bottom: 7px; padding-bottom: 7px; border-bottom: 1px dashed rgba(46, 64, 100, 0.65); }
.md-tag { height: 18px; padding: 0 6px; border-radius: 4px; background: rgba(77, 163, 255, 0.14); border: 1px solid rgba(77, 163, 255, 0.32); color: #c4e0ff; font-size: 11px; display: inline-flex; align-items: center; white-space: nowrap; }
.md-sep { color: var(--text-3); font-size: 11px; }
.md-street { font-size: 12px; color: var(--text-1); font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.md-grid { display: grid; grid-template-columns: 1fr 1fr; column-gap: 10px; row-gap: 6px; }
.mf { display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.mf-l { font-size: 11px; color: var(--text-3); line-height: 14px; white-space: nowrap; }
.mf-v { font-size: 13px; color: #eef5ff; font-weight: 600; line-height: 17px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.mf-v i { font-style: normal; font-family: var(--font-cn); font-size: 11px; font-weight: 400; color: var(--text-3); margin-left: 3px; }
.mf-v.is-warnv { color: #ffd28c; }
.md-scores { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin-top: 8px; padding-top: 7px; border-top: 1px dashed rgba(46, 64, 100, 0.65); }
.ms-item { display: flex; align-items: baseline; gap: 4px; min-width: 0; white-space: nowrap; }
.ms-l { font-size: 11px; color: var(--text-3); }
.ms-item b { font-size: 13px; color: #f2f8ff; font-weight: 700; }
.ms-r { font-size: 11px; color: var(--text-3); overflow: hidden; text-overflow: ellipsis; }
.md-foot { margin-top: 8px; padding-top: 7px; border-top: 1px dashed rgba(46, 64, 100, 0.65); display: flex; flex-direction: column; gap: 3px; }
.md-src { display: flex; align-items: center; gap: 4px; font-size: 11px; color: var(--text-3); line-height: 14px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.md-src .dot.ok { background: var(--good); box-shadow: 0 0 5px rgba(47, 209, 138, 0.6); }
.md-src .dot.warn { background: var(--warn); }
.md-links { display: flex; align-items: center; gap: 5px; font-size: 11px; }
.md-drill { display: flex; align-items: center; justify-content: space-between; gap: 6px; font-size: 11px; color: #b9d9ff; background: rgba(63, 208, 216, 0.08); border: 1px solid rgba(63, 208, 216, 0.26); border-radius: 5px; padding: 3px 7px; margin-bottom: 7px; white-space: nowrap; }
.md-drill b { color: #e6fcff; font-weight: 600; }
.md-state { display: flex; flex-direction: column; align-items: center; gap: 7px; padding: 22px 6px 18px; font-size: 11px; color: var(--text-2); text-align: center; }
.md-state.is-error { color: #ffc0c0; }
.md-err-title { font-size: 12px; color: #ffd0d0; font-weight: 500; }
.md-err-sub { font-size: 11px; color: var(--text-3); line-height: 1.5; }
.md-guide-head { display: flex; align-items: center; gap: 6px; margin-bottom: 6px; }
.md-guide-title { font-size: 13px; font-weight: 600; color: #f0f6ff; }
.md-guide { display: flex; flex-direction: column; gap: 6px; }
.mg-item { display: flex; gap: 7px; align-items: flex-start; }
.mg-k { flex: none; width: 40px; height: 18px; border-radius: 4px; background: rgba(38, 58, 92, 0.6); border: 1px solid rgba(52, 82, 126, 0.6); color: #bcd2ee; font-size: 11px; line-height: 16px; text-align: center; }
.mg-v { font-size: 11px; color: var(--text-2); line-height: 16px; }
.md-guide-note { margin-top: 8px; padding-top: 7px; border-top: 1px dashed rgba(46, 64, 100, 0.65); font-size: 11px; color: var(--text-3); line-height: 16px; }
.md-guide-note b { color: #ffd08c; font-weight: 500; }

.map-legend {
  position: absolute; right: 12px; bottom: 12px; z-index: 9; width: 280px;
  border-radius: 9px; border: 1px solid rgba(54, 86, 132, 0.66);
  background: linear-gradient(172deg, rgba(12, 23, 43, 0.95) 0%, rgba(8, 15, 29, 0.95) 100%);
  backdrop-filter: blur(9px);
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.42), inset 0 1px 0 rgba(160, 200, 255, 0.08);
  padding: 9px 11px 9px;
  transition: opacity 0.2s;
}
.map-legend.is-stale { opacity: 0.72; }
.ml-head { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; margin-bottom: 6px; }
.ml-title { font-size: 12px; font-weight: 600; color: #f0f6ff; letter-spacing: 0.2px; }
.ml-unit { font-size: 11px; color: var(--text-3); font-family: var(--font-num); }
.ml-bar { position: relative; height: 8px; border-radius: 4px; box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.08); }
.ml-tick { position: absolute; top: 0; width: 1px; height: 100%; background: rgba(6, 11, 22, 0.55); }
.ml-ticks { display: flex; justify-content: space-between; gap: 4px; margin-top: 4px; font-size: 11px; color: var(--text-2); line-height: 14px; }
.ml-ticks span { white-space: nowrap; }
.ml-ticks span:first-child { color: var(--text-3); }
.ml-stats { display: flex; align-items: center; gap: 4px; margin-top: 6px; font-size: 11px; color: var(--text-3); white-space: nowrap; line-height: 14px; }
.ml-stats b { color: var(--text-1); font-weight: 600; }
.ml-sep { color: #3d4e6b; }
.ml-note { margin-top: 4px; font-size: 11px; color: var(--text-3); line-height: 15px; }
.ml-note .num { color: var(--text-2); }
.ml-zero { display: inline-block; width: 7px; height: 7px; border-radius: 2px; background: #12284a; box-shadow: 0 0 0 1px rgba(100, 140, 200, 0.45); margin-right: 4px; vertical-align: 0; }
</style>
