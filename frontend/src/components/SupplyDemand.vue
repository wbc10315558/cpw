<script setup>
import { computed } from 'vue';
import PanelFrame from './PanelFrame.vue';
import PanelState from './PanelState.vue';
import { S, supplyView, ensureSupply, setSupplyDirection, selectSupplyGrid, openDefinition } from '../store/dashboard';
import { pct, nInt, fmtWan, isNum, fmtScore } from '../lib/format';

const view = supplyView;
const data = computed(() => view.value.data || null);
const items = computed(() => (data.value && data.value.items) || []);
const direction = computed(() => S.supplyDirection);
const isPotential = computed(() => direction.value === 'potential');
const state = computed(() => {
  if (items.value.length) return 'ready';
  if (view.value.status === 'error') return 'error';
  if (view.value.status === 'ready') return 'empty';
  return 'loading';
});
const callout = computed(() => (data.value && data.value.callout) || '');
// Short formula strip is DERIVED from /supply-demand/formula (never hardcoded): the backend
// revised idle_score to 100×(0.55·low_utilization + 0.20·low_traffic + 0.25·spare_capacity_scale),
// and /formula is the authoritative source for weights & normalisation.
const FORMULA_ALIAS = {
  traffic_norm: 'traffic', charging_norm: 'charging', shortage_norm: 'shortage',
  low_utilization: 'util', low_traffic: 'traffic', spare_capacity_scale: 'spare',
};
const currentScoreFormula = computed(() => {
  const f = S.supplyFormula.data;
  if (!f) return null;
  return isPotential.value ? (f.gap_score || null) : (f.idle_score || null);
});
const formulaShort = computed(() => {
  const sc = currentScoreFormula.value;
  if (sc && sc.weights && Object.keys(sc.weights).length) {
    const body = Object.entries(sc.weights).map(([k, w]) => `${Number(w).toFixed(2)}·${FORMULA_ALIAS[k] || k}`).join('+');
    return `${isPotential.value ? '缺口分' : '闲置分'}=100×(${body})`;
  }
  if (S.supplyFormula.status === 'error') return '评分公式加载失败 · 点击查看口径';
  if (S.supplyFormula.status === 'ready') return '评分公式以 /supply-demand/formula 为准';
  return '正在载入评分公式…';
});
const formulaTitle = computed(() => {
  const sc = currentScoreFormula.value;
  return `${sc && sc.expression ? sc.expression : formulaShort.value} · 点击展开完整公式、权重与归一化方式`;
});
const scoreLabel = computed(() => (isPotential.value ? '缺口分' : '闲置分'));
const eligible = computed(() => (data.value && data.value.eligible_count) || 0);
const totalGrids = computed(() => (data.value && data.value.total_grids) || 0);
const rowHeight = 25;

function region(it) { return `${it.xzq_name}·${it.jd_name}`; }
function traffic(it) { return fmtWan(it.avg_daily_traffic); }
function rate(it) { return it.load_rate == null ? '—' : pct(it.load_rate, 3); }
function scoreWidth(it) { return `${Math.max(0, Math.min(100, Number(it.score) || 0))}%`; }
function rowTitle(it) {
  return `${it.grid_id} · ${it.xzq_name}·${it.jd_name} · 桩 ${it.pile_cnt} 根${it.load_rate != null ? ' · 负载率 ' + pct(it.load_rate, 3) : ''} · 日均车流 ${nInt(it.avg_daily_traffic)} 辆/日 · ${scoreLabel.value} ${fmtScore(it.score)} · 点击切回网格模式、slot 0 并定位该网格`;
}
function clickRow(it) { selectSupplyGrid(it); }
function retry() { ensureSupply(S.supplyDirection); }
</script>

<template>
  <PanelFrame title="供需匹配" sub="两个方向并排看" mark="warn" def-key="supply_demand" testid="panel-supply-demand">
    <template #actions>
      <div class="seg sd-tabs" role="tablist" aria-label="供需方向">
        <button class="seg-btn" :class="{ active: S.supplyDirection === 'potential' }" type="button" role="tab" :aria-selected="S.supplyDirection === 'potential'" data-testid="supply-tab-potential" @click="setSupplyDirection('potential')">潜在需求</button>
        <button class="seg-btn" :class="{ active: S.supplyDirection === 'idle' }" type="button" role="tab" :aria-selected="S.supplyDirection === 'idle'" data-testid="supply-tab-idle" @click="setSupplyDirection('idle')">设施闲置</button>
      </div>
    </template>

    <template v-if="state === 'ready'">
      <div class="sd-body" data-testid="supply-body">
        <button class="sd-callout" :class="isPotential ? 'is-warn' : 'is-info'" type="button" data-testid="supply-callout" :title="callout + ' · 点击查看评分口径'" @click="openDefinition('supply_demand')">
          <span class="sd-ico" aria-hidden="true">{{ isPotential ? '!' : 'i' }}</span>
          <span class="sd-callout-text">{{ callout }}</span>
        </button>
        <button class="sd-formula" type="button" data-testid="supply-formula" :title="formulaTitle" @click="openDefinition('supply_demand')">
          <span class="sd-fx mono">{{ formulaShort }}</span>
          <span class="sd-fx-link">评分口径 ›</span>
        </button>

        <div class="sd-table" :class="'dir-' + direction" data-testid="supply-table">
          <div class="sd-tr sd-th" aria-hidden="true">
            <span>网格</span>
            <span>区 · 街道</span>
            <template v-if="isPotential">
              <span class="r">日均车流</span>
              <span class="r">{{ scoreLabel }}</span>
            </template>
            <template v-else>
              <span class="r">桩数</span>
              <span class="r">负载率</span>
              <span class="r">{{ scoreLabel }}</span>
            </template>
          </div>
          <button
            v-for="it in items"
            :key="it.grid_id"
            class="sd-tr sd-row"
            :class="{ 'is-selected': S.focusGrid === it.grid_id }"
            type="button"
            :data-testid="'supply-row-' + it.grid_id"
            :data-grid="it.grid_id"
            :title="rowTitle(it)"
            @click="clickRow(it)"
          >
            <span class="sd-id mono">{{ it.grid_id }}</span>
            <span class="sd-region">{{ region(it) }}</span>
            <template v-if="isPotential">
              <span class="r num sd-num">{{ traffic(it) }}</span>
              <span class="sd-score">
                <span class="sd-bar"><i :style="{ width: scoreWidth(it) }"></i></span>
                <b class="num">{{ fmtScore(it.score) }}</b>
              </span>
            </template>
            <template v-else>
              <span class="r num sd-num">{{ it.pile_cnt }}</span>
              <span class="r num sd-num">{{ rate(it) }}</span>
              <span class="sd-score">
                <span class="sd-bar is-idle"><i :style="{ width: scoreWidth(it) }"></i></span>
                <b class="num">{{ fmtScore(it.score) }}</b>
              </span>
            </template>
          </button>
        </div>
        <div class="sd-hint">
          <span>{{ isPotential ? '无桩网格按缺口分降序 · 同分车流高者优先' : '有桩网格按闲置分降序 · 同分负载率低者优先' }}</span>
        </div>
      </div>
    </template>
    <PanelState v-else :state="state" :title="state === 'error' ? '供需匹配加载失败' : state === 'loading' ? '正在载入供需匹配…' : '暂无供需匹配数据'" :detail="state === 'error' ? view.error : ''" @retry="retry" />

    <template #foot>
      <template v-if="state === 'ready'">
        <span>覆盖 <span class="hl num">{{ nInt(totalGrids) }}</span> 网格 · 候选池 <span class="hl num">{{ nInt(eligible) }}</span> · 点击行定位地图并打开网格详情</span>
      </template>
      <template v-else><span>{{ isPotential ? '潜在需求：无桩且车流高' : '设施闲置：有桩但负载低' }} · 点击行联动地图</span></template>
    </template>
  </PanelFrame>
</template>

<style scoped>
.sd-tabs { flex: none; }
.sd-body { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.sd-callout {
  display: flex; align-items: flex-start; gap: 6px; width: 100%; text-align: left; cursor: pointer;
  border-radius: 6px; padding: 4px 7px 4px 6px; min-height: 34px; margin-top: 1px;
  border: 1px solid transparent; font-family: inherit;
  transition: filter 0.15s;
}
.sd-callout:hover { filter: brightness(1.12); }
.sd-callout.is-warn { background: rgba(255, 180, 84, 0.075); border-color: rgba(255, 180, 84, 0.32); }
.sd-callout.is-info { background: rgba(63, 208, 216, 0.07); border-color: rgba(63, 208, 216, 0.28); }
.sd-ico { flex: none; width: 14px; height: 14px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; font-family: var(--font-num); font-size: 11px; font-weight: 700; margin-top: 1px; }
.sd-callout.is-warn .sd-ico { background: rgba(255, 180, 84, 0.2); color: #ffd08c; }
.sd-callout.is-info .sd-ico { background: rgba(63, 208, 216, 0.2); color: #a9eef2; }
.sd-callout-text { font-size: 11px; line-height: 15px; color: #f1d7b5; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.sd-callout.is-info .sd-callout-text { color: #c5eef1; }
.sd-formula { display: flex; align-items: center; justify-content: space-between; gap: 8px; height: 20px; margin: 2px 0 1px; padding: 0 7px; border: 0; border-radius: 4px; background: rgba(8, 15, 29, 0.55); cursor: pointer; width: 100%; text-align: left; }
.sd-formula:hover { background: rgba(77, 163, 255, 0.1); }
.sd-fx { font-size: 11px; color: #8fa6c7; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0; flex: 1; }
.sd-fx-link { flex: none; font-size: 11px; color: var(--acc); white-space: nowrap; }
.sd-table { display: flex; flex-direction: column; margin-top: 1px; }
.sd-tr { display: grid; align-items: center; column-gap: 4px; padding: 0 3px; text-align: left; width: 100%; border: 0; background: transparent; font-family: inherit; color: inherit; }
.sd-table.dir-potential .sd-tr { grid-template-columns: 62px minmax(0, 1fr) 55px 81px; }
.sd-table.dir-idle .sd-tr { grid-template-columns: 58px minmax(0, 1fr) 27px 49px 81px; }
.sd-th { height: 17px; font-size: 11px; color: var(--text-3); border-bottom: 1px solid rgba(38, 52, 79, 0.6); }
.sd-th .r { text-align: right; }
.sd-row { height: 25px; border-radius: 4px; cursor: pointer; transition: background 0.12s; border-bottom: 1px solid rgba(26, 36, 64, 0.45); }
.sd-row:hover { background: rgba(77, 163, 255, 0.09); }
.sd-row.is-selected { background: linear-gradient(90deg, rgba(77, 163, 255, 0.2), rgba(77, 163, 255, 0.04)); box-shadow: inset 2px 0 0 var(--acc); }
.sd-id { font-size: 11px; color: #cfe0f6; letter-spacing: 0.2px; white-space: nowrap; }
.sd-row:hover .sd-id, .sd-row.is-selected .sd-id { color: #ffffff; }
.sd-region { font-size: 11px; color: var(--text-2); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0; }
.sd-row:hover .sd-region { color: var(--text-1); }
.sd-num { font-size: 11px; color: var(--text-1); white-space: nowrap; }
.sd-num.r { text-align: right; }
.sd-score { display: flex; align-items: center; justify-content: flex-end; gap: 5px; min-width: 0; }
.sd-score b { font-size: 11px; font-weight: 600; color: #f0f6ff; width: 35px; text-align: right; flex: none; }
.sd-bar { width: 36px; height: 4px; border-radius: 2px; background: rgba(46, 64, 98, 0.7); overflow: hidden; flex: none; }
.sd-bar i { display: block; height: 100%; border-radius: 2px; background: linear-gradient(90deg, #d88d35, #ffb454); box-shadow: 0 0 6px rgba(255, 180, 84, 0.35); }
.sd-bar.is-idle i { background: linear-gradient(90deg, #2c78d4, #4da3ff); box-shadow: 0 0 6px rgba(77, 163, 255, 0.35); }
.sd-hint { margin-top: auto; padding-top: 3px; font-size: 11px; color: var(--text-3); line-height: 14px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
</style>
