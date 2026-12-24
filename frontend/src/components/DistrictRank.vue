<script setup>
import { computed } from 'vue';
import PanelFrame from './PanelFrame.vue';
import PanelState from './PanelState.vue';
import { S, rankingView, ensureRanking, setRankingMetric, selectDistrict } from '../store/dashboard';
import { FALLBACK_RANKING, SHORT } from '../lib/catalog';
import { pct, isNum } from '../lib/format';

const options = computed(() => {
  const meta = S.meta.data;
  const metrics = meta && meta.district_metrics;
  if (Array.isArray(metrics) && metrics.length) return metrics.map((m) => ({ key: m.key, label: SHORT[m.key] || m.label, full: m.label, unit: m.unit || '' }));
  return FALLBACK_RANKING.map((m) => ({ ...m, full: m.label }));
});
const view = rankingView;
const items = computed(() => (view.value.data && view.value.data.items) || []);
const summary = computed(() => (view.value.data && view.value.data.summary) || null);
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
const errorText = computed(() => view.value.error || '');
function widthOf(it) {
  if (!isNum(it.value) || it.value <= 0) return '0%';
  return `${Math.max(1.5, (it.value / maxVal.value) * 100)}%`;
}
function clickMetric(m) { setRankingMetric(m); }
function rowTitle(it) {
  const m = metricObj.value || {};
  return `${it.rank}. ${it.name} · ${m.label || '指标'} ${it.display ?? ''}${it.share != null ? ` · 占全市 ${pct(it.share, 1)}` : ''}${it.pile_cnt != null ? ` · 桩 ${it.pile_cnt} 根` : ''}`;
}
</script>

<template>
  <PanelFrame title="16 区排名" sub="按当前指标降序" mark="acc" def-key="district_rank" testid="panel-ranking">
    <template #actions>
      <div class="seg rank-tabs" role="tablist" aria-label="区排名指标">
        <button
          v-for="m in options"
          :key="m.key"
          class="seg-btn"
          :class="{ active: S.rankingMetric === m.key }"
          type="button"
          role="tab"
          :aria-selected="S.rankingMetric === m.key"
          :data-testid="'rank-metric-' + m.key"
          :title="`${m.full}${m.unit ? '（' + m.unit + '）' : ''}`"
          @click="clickMetric(m.key)"
        >{{ m.label }}</button>
      </div>
    </template>

    <template v-if="state === 'ready'">
      <div class="rank-list" data-testid="rank-list">
        <button
          v-for="it in items"
          :key="it.name"
          class="rank-row"
          :class="{ 'is-top3': it.is_top3 || it.rank <= 3, 'is-selected': S.focusDistrict === it.name, 'is-dim': S.focusDistrict && S.focusDistrict !== it.name }"
          type="button"
          :data-testid="'rank-row-' + it.name"
          :data-rank="it.rank"
          :title="rowTitle(it) + ' · 点击联动地图、街道榜与日内曲线'"
          @click="selectDistrict(it.name)"
        >
          <span class="rk num">{{ String(it.rank).padStart(2, '0') }}</span>
          <span class="rname">{{ it.name }}</span>
          <span class="rbar"><i class="rfill" :style="{ width: widthOf(it) }"></i></span>
          <span class="rval num">{{ it.display ?? '—' }}</span>
        </button>
      </div>
    </template>
    <PanelState v-else :state="state" :title="state === 'error' ? '16 区排名加载失败' : state === 'loading' ? '正在载入 16 区排名…' : '暂无区排名数据'" :detail="state === 'error' ? errorText : ''" @retry="ensureRanking(S.rankingMetric)" />

    <template #foot>
      <template v-if="summary">
        <span class="hl">郊区 5 区</span>：桩 <b class="accent num">{{ pct(summary.suburban_pile_share, 1) }}</b> · 充电量 <b class="accent num">{{ pct(summary.suburban_energy_share, 2) }}</b>
        <span class="spacer"></span>
        <span class="dim">点击区名联动</span>
      </template>
      <template v-else>
        <span>16 区全量展示 · 点击区名联动地图 / 街道榜 / 曲线</span>
      </template>
    </template>
  </PanelFrame>
</template>

<style scoped>
.rank-tabs { flex: none; }
.rank-list { flex: 1; min-height: 0; display: flex; flex-direction: column; justify-content: space-between; padding: 0; }
.rank-row {
  display: flex; align-items: center; gap: 5px; width: 100%; height: 14px; padding: 0 2px 0 0;
  border: 0; background: transparent; color: inherit; font-family: inherit; cursor: pointer; text-align: left;
  border-radius: 4px; transition: background 0.12s, opacity 0.15s;
}
.rank-row:hover { background: rgba(77, 163, 255, 0.09); }
.rank-row.is-dim { opacity: 0.58; }
.rank-row.is-dim:hover { opacity: 1; }
.rank-row.is-selected { background: linear-gradient(90deg, rgba(77, 163, 255, 0.2), rgba(77, 163, 255, 0.05)); box-shadow: inset 2px 0 0 var(--acc); }
.rk { width: 15px; flex: none; font-size: 11px; color: #445774; text-align: right; line-height: 14px; }
.rank-row.is-top3 .rk { color: #8fb2de; }
.rank-row.is-selected .rk { color: var(--acc); }
.rname { width: 55px; flex: none; font-size: 12px; color: var(--text-2); line-height: 14px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; letter-spacing: 0.1px; }
.rank-row.is-top3 .rname { color: var(--text-1); font-weight: 600; }
.rank-row.is-selected .rname { color: #eaf4ff; font-weight: 600; }
.rbar { flex: 1 1 auto; min-width: 20px; height: 5px; border-radius: 3px; background: rgba(34, 50, 78, 0.62); overflow: hidden; position: relative; }
.rfill { display: block; height: 100%; border-radius: 3px; background: #2c3f61; transition: width 0.3s cubic-bezier(0.22, 0.61, 0.36, 1), background 0.15s; }
.rank-row.is-top3 .rfill { background: var(--acc); }
.rank-row.is-top3[data-rank="1"] .rfill { opacity: 1; box-shadow: 0 0 8px rgba(77, 163, 255, 0.45); }
.rank-row.is-top3[data-rank="2"] .rfill { opacity: 0.78; }
.rank-row.is-top3[data-rank="3"] .rfill { opacity: 0.56; }
.rank-row.is-selected .rfill { background: linear-gradient(90deg, #4da3ff, #86c5ff); opacity: 1; box-shadow: 0 0 10px rgba(77, 163, 255, 0.55); }
.rval { width: 86px; flex: none; text-align: right; font-size: 11px; color: var(--text-2); line-height: 14px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.rank-row.is-top3 .rval { color: #dfe9f8; font-weight: 600; }
.rank-row.is-selected .rval { color: #ffffff; font-weight: 700; }
</style>
