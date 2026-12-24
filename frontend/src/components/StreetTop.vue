<script setup>
import { computed } from 'vue';
import PanelFrame from './PanelFrame.vue';
import PanelState from './PanelState.vue';
import { S, streetTopView, ensureStreetTop, setStreetMetric, selectStreet, clearFocus } from '../store/dashboard';
import { FALLBACK_STREET, SHORT } from '../lib/catalog';
import { isNum } from '../lib/format';

const options = computed(() => {
  const meta = S.meta.data;
  const metrics = meta && meta.street_metrics;
  if (Array.isArray(metrics) && metrics.length) return metrics.map((m) => ({ key: m.key, label: SHORT[m.key] || m.label, full: m.label, unit: m.unit || '' }));
  return FALLBACK_STREET.map((m) => ({ ...m, full: m.label }));
});
const view = streetTopView;
const items = computed(() => (view.value.data && view.value.data.items) || []);
const total = computed(() => (view.value.data && view.value.data.total) || 0);
const metricObj = computed(() => (view.value.data && view.value.data.metric) || null);
const state = computed(() => {
  if (items.value.length) return 'ready';
  if (view.value.status === 'error') return 'error';
  if (view.value.status === 'ready') return 'empty';
  return 'loading';
});
const maxVal = computed(() => {
  let m = 0;
  for (const it of items.value) if (isNum(it.value) && it.value > m) m = it.value;
  return m || 1;
});
function widthOf(it) {
  if (!isNum(it.value) || it.value <= 0) return '0%';
  return `${Math.max(1.5, (it.value / maxVal.value) * 100)}%`;
}
function rowTitle(it) {
  const m = metricObj.value || {};
  return `${it.rank}. ${it.street}（${it.xzq_name}） · ${m.label || ''} ${it.display ?? ''} · 点击下钻：底部 96 点曲线切换为该街道`;
}
function scopeClick() {
  if (S.topFilter) clearFocus();
}
</script>

<template>
  <PanelFrame title="街道 Top10" mark="info" def-key="street_top" testid="panel-street-top">
    <template #actions>
      <button
        class="scope-pill"
        :class="{ 'is-filtered': !!S.topFilter }"
        type="button"
        data-testid="street-scope"
        :title="S.topFilter ? `当前仅看 ${S.topFilter} · 点击清除区筛选，返回全市` : '全市 226 个街道/镇'"
        @click="scopeClick"
      >
        <span class="sd" :class="{ on: !!S.topFilter }"></span>{{ S.topFilter || '全市' }}<span v-if="S.topFilter" class="x">×</span>
      </button>
      <div class="seg street-tabs" role="tablist" aria-label="街道排名指标">
        <button
          v-for="m in options"
          :key="m.key"
          class="seg-btn"
          :class="{ active: S.streetMetric === m.key }"
          type="button"
          role="tab"
          :aria-selected="S.streetMetric === m.key"
          :data-testid="'street-metric-' + m.key"
          :title="`${m.full}${m.unit ? '（' + m.unit + '）' : ''}`"
          @click="setStreetMetric(m.key)"
        >{{ m.label }}</button>
      </div>
    </template>

    <template v-if="state === 'ready'">
      <div class="st-list" data-testid="street-list">
        <button
          v-for="it in items"
          :key="it.street_code"
          class="st-row"
          :class="{ 'is-selected': S.focusStreet && S.focusStreet.street_code === it.street_code, 'is-dim': S.focusStreet && S.focusStreet.street_code !== it.street_code }"
          type="button"
          :data-testid="'street-row-' + it.street_code"
          :data-street="it.street"
          :title="rowTitle(it)"
          @click="selectStreet(it)"
        >
          <span class="srk num">{{ String(it.rank).padStart(2, '0') }}</span>
          <span class="sname">{{ it.street }}</span>
          <span class="sbar"><i class="sfill" :style="{ width: widthOf(it) }"></i></span>
          <span class="sval num">{{ it.display ?? '—' }}</span>
        </button>
      </div>
    </template>
    <PanelState v-else :state="state" :title="state === 'error' ? '街道 Top10 加载失败' : state === 'loading' ? (S.topFilter ? `正在载入 ${S.topFilter} 街道 Top10…` : '正在载入街道 Top10…') : '该范围内暂无街道数据'" :detail="state === 'error' ? view.error : state === 'empty' ? '接口返回空列表；不使用伪造数据填充。' : ''" @retry="ensureStreetTop()" />

    <template #foot>
      <template v-if="state === 'ready'">
        <span><span class="hl">{{ total }}</span> 个街道中取前 <span class="hl">{{ items.length }}</span> · 点击条形下钻，底部 96 点曲线切换为该街道</span>
      </template>
      <template v-else><span>点击条形下钻：地图 → 街道 → 底部 96 点曲线</span></template>
    </template>
  </PanelFrame>
</template>

<style scoped>
.scope-pill { height: 22px; padding: 0 7px; border-radius: 5px; border: 1px solid rgba(63, 208, 216, 0.28); background: rgba(63, 208, 216, 0.08); color: #a9eef2; font-family: var(--font-cn); font-size: 11px; cursor: pointer; display: inline-flex; align-items: center; gap: 4px; white-space: nowrap; flex: none; padding-left: 6px; }
.scope-pill .sd { width: 5px; height: 5px; border-radius: 50%; background: #6b7f9f; }
.scope-pill .sd.on { background: var(--info); box-shadow: 0 0 6px rgba(63, 208, 216, 0.8); }
.scope-pill.is-filtered { border-color: rgba(63, 208, 216, 0.6); background: rgba(63, 208, 216, 0.16); color: #d4fbff; padding-right: 4px; }
.scope-pill .x { color: #8cd9df; font-size: 12px; line-height: 1; margin-left: 1px; }
.scope-pill:hover { border-color: var(--info); }
.street-tabs { flex: none; }
.st-list { flex: 1; min-height: 0; display: flex; flex-direction: column; justify-content: space-between; }
.st-row { display: flex; align-items: center; gap: 5px; height: 15px; width: 100%; padding: 0 2px 0 0; border: 0; border-radius: 4px; background: transparent; color: inherit; font-family: inherit; cursor: pointer; text-align: left; transition: background 0.12s, opacity 0.15s; }
.st-row:hover { background: rgba(63, 208, 216, 0.08); }
.st-row.is-dim { opacity: 0.55; }
.st-row.is-dim:hover { opacity: 1; }
.st-row.is-selected { background: linear-gradient(90deg, rgba(63, 208, 216, 0.17), rgba(63, 208, 216, 0.03)); box-shadow: inset 2px 0 0 var(--info); }
.srk { width: 15px; flex: none; font-size: 11px; color: #445774; text-align: right; line-height: 15px; }
.st-row.is-selected .srk { color: var(--info); }
.sname { width: 83px; flex: none; font-size: 12px; color: var(--text-2); line-height: 15px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.st-row:hover .sname { color: var(--text-1); }
.st-row.is-selected .sname { color: #e6fcff; font-weight: 600; }
.sbar { flex: 1 1 auto; min-width: 18px; height: 5px; border-radius: 3px; background: rgba(34, 50, 78, 0.62); overflow: hidden; }
.sfill { display: block; height: 100%; border-radius: 3px; background: linear-gradient(90deg, #3d8fe8, #56adf5); opacity: 0.9; transition: width 0.3s cubic-bezier(0.22, 0.61, 0.36, 1); }
.st-row:hover .sfill { opacity: 1; }
.st-row.is-selected .sfill { background: linear-gradient(90deg, #3fd0d8, #8fe9ee); opacity: 1; box-shadow: 0 0 9px rgba(63, 208, 216, 0.55); }
.sval { width: 80px; flex: none; text-align: right; font-size: 11px; color: var(--text-2); line-height: 15px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.st-row.is-selected .sval { color: #ffffff; font-weight: 700; }
</style>
