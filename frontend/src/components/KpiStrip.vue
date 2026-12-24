<script setup>
import { computed } from 'vue';
import { S, ensureKpis, openKpi } from '../store/dashboard';
import { kpiParts } from '../lib/format';
import PanelState from './PanelState.vue';

const items = computed(() => (S.kpis.data && S.kpis.data.items) || []);
const state = computed(() => {
  if (items.value.length) return 'ready';
  if (S.kpis.status === 'error') return 'error';
  if (S.kpis.status === 'ready') return 'empty';
  return 'loading';
});
const errorText = computed(() => S.kpis.error || '');
const keyLabel = { land_grids: '陆域网格', pile_grids: '有桩网格', stations: '充电站', piles: '充电桩', capacity: '装机容量', daily_energy: '日充电量', avg_load_rate: '日均负载率', streets: '街道/镇' };
</script>

<template>
  <section class="kpis" data-testid="kpi-strip" aria-label="核心指标">
    <template v-if="state === 'ready'">
      <button
        v-for="item in items"
        :key="item.key"
        class="kpi-card"
        :class="['tone-' + (item.tone || 'default'), { 'is-warn': item.tone === 'warn', 'is-accent': item.tone === 'accent', 'is-bad': item.tone === 'bad' }]"
        type="button"
        :data-testid="'kpi-' + item.key"
        :title="`${item.label} · 点击查看口径与来源表`"
        @click="openKpi(item)"
      >
        <div class="kpi-top">
          <span class="kpi-label">{{ item.label }}</span>
          <span class="kpi-help" aria-hidden="true">?</span>
        </div>
        <div class="kpi-main">
          <span class="kpi-value num">{{ kpiParts(item).value }}</span>
          <span v-if="kpiParts(item).unit" class="kpi-unit">{{ kpiParts(item).unit }}</span>
        </div>
        <div class="kpi-sub" :title="item.sub || ''">{{ item.sub || '—' }}</div>
      </button>
    </template>
    <template v-else-if="state === 'loading'">
      <div v-for="i in 8" :key="i" class="kpi-card is-skeleton" aria-hidden="true">
        <div class="skeleton" style="width: 62px; height: 11px"></div>
        <div class="skeleton" style="width: 104px; height: 27px; margin-top: 8px"></div>
        <div class="skeleton" style="width: 136px; height: 10px; margin-top: 7px"></div>
      </div>
    </template>
    <template v-else>
      <div class="kpi-state" :class="'is-' + state" data-testid="kpi-state">
        <template v-if="state === 'error'">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 3.5 21.2 19.5H2.8L12 3.5Z" stroke="#ff6b6b" stroke-width="1.6" stroke-linejoin="round"/><path d="M12 9.2v4.6" stroke="#ff6b6b" stroke-width="1.8" stroke-linecap="round"/><circle cx="12" cy="16.4" r="1" fill="#ff6b6b"/></svg>
          <div class="ks-text"><span class="ks-title">KPI 指标暂不可用</span><span class="ks-sub">GET /kpis 请求失败且本会话无缓存{{ errorText ? ' · ' + errorText : '' }}；其余面板独立加载，不使用伪造数据填充。</span></div>
          <button class="retry-btn" type="button" @click="ensureKpis()">重新加载</button>
        </template>
        <template v-else>
          <div class="ks-text"><span class="ks-title">暂无 KPI 指标</span><span class="ks-sub">/kpis 返回空列表；请检查上游数据日期与管道状态。</span></div>
          <button class="retry-btn" type="button" @click="ensureKpis()">重新加载</button>
        </template>
      </div>
    </template>
  </section>
</template>

<style scoped>
.kpis { display: grid; grid-template-columns: repeat(8, minmax(0, 1fr)); gap: 10px; height: 88px; min-width: 0; }
.kpi-card {
  position: relative; display: flex; flex-direction: column; align-items: stretch; text-align: left;
  height: 88px; padding: 8px 12px 7px; min-width: 0; cursor: pointer;
  border-radius: 10px; border: 1px solid rgba(46, 72, 116, 0.48);
  background: radial-gradient(120px 96px at 100% 0%, rgba(77, 163, 255, 0.13), transparent 72%), linear-gradient(165deg, rgba(18, 31, 56, 0.96) 0%, rgba(11, 19, 36, 0.97) 62%, rgba(9, 16, 31, 0.98) 100%);
  box-shadow: 0 8px 22px rgba(0, 0, 0, 0.24), inset 0 1px 0 rgba(150, 190, 255, 0.06);
  color: var(--text-1); font-family: inherit; overflow: hidden;
  transition: border-color 0.16s, background 0.16s, box-shadow 0.16s;
}
.kpi-card:hover { border-color: rgba(77, 163, 255, 0.72); background: radial-gradient(140px 100px at 100% 0%, rgba(77, 163, 255, 0.22), transparent 72%), linear-gradient(165deg, rgba(22, 40, 72, 0.98) 0%, rgba(12, 22, 42, 0.98) 62%, rgba(9, 16, 31, 0.98) 100%); box-shadow: 0 8px 24px rgba(0, 0, 0, 0.28), 0 0 0 1px rgba(77, 163, 255, 0.12), inset 0 1px 0 rgba(180, 215, 255, 0.12); }
.kpi-card.is-warn { border-color: rgba(255, 180, 84, 0.42); background: radial-gradient(140px 100px at 100% 0%, rgba(255, 180, 84, 0.17), transparent 72%), linear-gradient(165deg, rgba(37, 33, 32, 0.92) 0%, rgba(24, 24, 28, 0.92) 50%, rgba(11, 18, 33, 0.98) 100%); }
.kpi-card.is-warn .kpi-value { color: #ffd28c; }
.kpi-card.is-warn .kpi-label { color: #e7d3b4; }
.kpi-card.is-accent .kpi-value { color: #a9d6ff; }
.kpi-card.is-bad .kpi-value { color: #ffb0b0; }
.kpi-card.is-skeleton { cursor: default; }
.kpi-top { display: flex; align-items: center; justify-content: space-between; gap: 6px; height: 15px; flex: none; }
.kpi-label { font-size: 12px; color: var(--text-2); font-weight: 500; letter-spacing: 0.3px; white-space: nowrap; }
.kpi-help { width: 15px; height: 15px; border-radius: 50%; border: 1px solid rgba(70, 92, 128, 0.7); color: var(--text-3); font-family: var(--font-num); font-size: 11px; line-height: 1; display: inline-flex; align-items: center; justify-content: center; transition: 0.15s; flex: none; }
.kpi-card:hover .kpi-help { color: #dcecff; border-color: var(--acc); background: rgba(77, 163, 255, 0.16); }
.kpi-main { display: flex; align-items: baseline; gap: 5px; height: 34px; line-height: 32px; margin-top: 1px; white-space: nowrap; min-width: 0; }
.kpi-value { font-size: 29px; font-weight: 700; letter-spacing: 0.3px; color: #f2f7ff; line-height: 32px; }
.kpi-unit { font-size: 11px; color: var(--text-3); font-family: var(--font-cn); letter-spacing: 0.2px; }
.kpi-sub { font-size: 11px; color: var(--text-3); line-height: 15px; height: 15px; margin-top: 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.kpi-card.is-warn .kpi-sub { color: #bda98d; }
.kpi-state { grid-column: 1 / -1; height: 88px; display: flex; align-items: center; justify-content: center; gap: 12px; border-radius: 10px; border: 1px dashed rgba(255, 107, 107, 0.4); background: rgba(255, 107, 107, 0.05); padding: 0 18px; }
.kpi-state.is-empty { border-color: var(--line-2); background: rgba(19, 28, 48, 0.5); }
.ks-text { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.ks-title { font-size: 12px; color: var(--text-1); font-weight: 500; }
.ks-sub { font-size: 11px; color: var(--text-3); }
</style>
