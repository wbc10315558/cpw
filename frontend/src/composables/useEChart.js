// ECharts lifecycle helper: one init per component, updates only via setOption,
// ResizeObserver created once, dispose + observer disconnect on unmount.
import { onMounted, onBeforeUnmount, nextTick } from 'vue';
import * as echarts from 'echarts';

export function useEChart(elRef, name, draw, watchSources = []) {
  let chart = null;
  let ro = null;
  let disposed = false;

  const render = () => {
    if (!chart || disposed) return;
    try { draw(chart); } catch (e) { console.error(`[chart:${name}] draw failed`, e); }
  };

  onMounted(() => {
    if (!elRef.value) return;
    chart = echarts.init(elRef.value, null, { renderer: 'canvas', devicePixelRatio: Math.min(2, window.devicePixelRatio || 1) });
    if (typeof window !== 'undefined') {
      window.__CPW_DEBUG__ = window.__CPW_DEBUG__ || {};
      window.__CPW_DEBUG__.charts = window.__CPW_DEBUG__.charts || {};
      window.__CPW_DEBUG__.charts[name] = chart;
    }
    ro = new ResizeObserver(() => { if (chart && !disposed) chart.resize(); });
    ro.observe(elRef.value);
    for (const src of watchSources) {
      // watch sources are getter/ref/computed or arrays of them; watch() supports arrays of refs/computed/getters.
      watchOne(src, () => nextTick(render));
    }
    nextTick(render);
  });

  onBeforeUnmount(() => {
    disposed = true;
    if (ro) { ro.disconnect(); ro = null; }
    if (chart) { chart.dispose(); chart = null; }
    if (typeof window !== 'undefined' && window.__CPW_DEBUG__ && window.__CPW_DEBUG__.charts) delete window.__CPW_DEBUG__.charts[name];
  });

  return { render, getChart: () => chart };
}

import { watch } from 'vue';
function watchOne(src, cb) {
  if (src == null) return;
  if (typeof src === 'function') watch(src, cb, { flush: 'post' });
  else watch(src, cb, { flush: 'post' });
}
