<script setup>
import { computed } from 'vue';
import PanelFrame from './PanelFrame.vue';
import PanelState from './PanelState.vue';
import { S, ensureSupplyStructure, pileOpsView, showTip, moveTip, hideTip } from '../store/dashboard';
import { CAT, STATUS_COLOR } from '../lib/palette';
import { pct, nInt, fmtMetric } from '../lib/format';

const d = computed(() => S.supplyStructure.data || null);
const summary = computed(() => (d.value && d.value.summary) || {});
const operators = computed(() => (d.value && d.value.operators) || []);
const years = computed(() => (d.value && d.value.years) || []);
const statuses = computed(() => (d.value && d.value.statuses) || []);
const state = computed(() => {
  if (d.value && (operators.value.length || years.value.length || statuses.value.length)) return 'ready';
  if (S.supplyStructure.status === 'error') return 'error';
  if (S.supplyStructure.status === 'ready') return 'empty';
  return 'loading';
});
// Ordered variable (years): one hue, lightness ladder — never the categorical palette.
const YEAR_RAMP = ['#1c3a66', '#214a82', '#275a9e', '#2d6bba', '#357dd6', '#468fe8', '#5ea3f2', '#7db9fb'];
const opColors = computed(() => operators.value.map((_, i) => CAT[i % CAT.length]));
const statusColor = (st) => STATUS_COLOR[st] || '#8fa0bd';
const ops = computed(() => pileOpsView.value.data || null);
const opsState = computed(() => (ops.value ? 'ready' : pileOpsView.value.status === 'error' ? 'error' : 'loading'));
const opsTitle = computed(() => ops.value
  ? `${ops.value.time_label} · 占用 ${nInt(ops.value.occupied_piles)} 根 · 空闲 ${nInt(ops.value.free_piles)} 根 · 总桩 ${nInt(ops.value.total_piles)} 根 · 充电 ${fmtMetric('power', ops.value.charging_power_kw, 'kW')} · 观测行 ${nInt(ops.value.observed_rows)}/${nInt(ops.value.expected_rows)}（缺失不插补）。源：cpw_dwd.dwd_pile_15min 的 pile_t/o/f/p_sum；_f 为空闲，不是故障；故障/离线为静态台账。`
  : '分时运行观测');

const stats = computed(() => {
  const sm = summary.value || {};
  const opShares = operators.value.map((o) => o.share).filter((v) => Number.isFinite(v));
  const yrShares = years.value.map((y) => y.share).filter((v) => Number.isFinite(v));
  const oMin = sm.operator_min_share ?? Math.min(...opShares);
  const oMax = sm.operator_max_share ?? Math.max(...opShares);
  const oRange = sm.operator_range_pp ?? (oMax - oMin) * 100;
  const yMin = sm.year_min_share ?? Math.min(...yrShares);
  const yMax = sm.year_max_share ?? Math.max(...yrShares);
  const yRange = sm.year_range_pct ?? (yMax - yMin) * 100;
  const normal = sm.normal_share ?? (statuses.value.find((s) => s.status === '正常') || {}).share ?? 0;
  return { oMin, oMax, oRange, yMin, yMax, yRange, normal };
});

function tip(evt, dim, item, key) {
  const name = key === 'year' ? String(item.year) : key === 'operator' ? item.name : item.status;
  showTip(evt, `${dim} · ${name}`, [
    { label: '桩数', value: `${nInt(item.pile_count)} 根` },
    { label: '份额', value: pct(item.share, 2) },
  ]);
}
</script>

<template>
  <PanelFrame title="供给侧结构" sub="台账静态 · 分时运行 15min" mark="acc" def-key="supply_structure" testid="panel-supply-structure">
    <template v-if="state === 'ready'">
      <div class="ss-body" data-testid="supply-structure-body">
        <!-- operators: unordered categories → categorical colours -->
        <div class="ss-row">
          <div class="ss-head">
            <span class="ss-label">运营商</span>
            <span class="ss-anno">6 家 · <span class="num">{{ pct(stats.oMin, 2) }}–{{ pct(stats.oMax, 2) }}</span> · 极差 <b class="num">{{ stats.oRange.toFixed(2) }}pp</b></span>
          </div>
          <div class="ss-bar" role="img" aria-label="6 家运营商份额">
            <i
              v-for="(o, i) in operators"
              :key="o.name"
              class="ss-seg"
              :style="{ width: (o.share * 100) + '%', background: opColors[i] }"
              :title="`${o.name} ${pct(o.share, 2)}`"
              @mouseenter="tip($event, '运营商', o, 'operator')"
              @mousemove="moveTip"
              @mouseleave="hideTip"
            ></i>
          </div>
        </div>
        <!-- years: ordered → single-hue lightness ramp -->
        <div class="ss-row">
          <div class="ss-head">
            <span class="ss-label">投运年份</span>
            <span class="ss-anno"><span class="num">{{ years.length ? years[0].year : '—' }}–{{ years.length ? years[years.length - 1].year : '—' }}</span> · <span class="num">{{ pct(stats.yMin, 2) }}–{{ pct(stats.yMax, 2) }}</span> · 极差 <b class="num">{{ stats.yRange.toFixed(2) }}pp</b></span>
          </div>
          <div class="ss-bar" role="img" aria-label="2019–2026 投运年份份额">
            <i
              v-for="(y, i) in years"
              :key="y.year"
              class="ss-seg"
              :style="{ width: (y.share * 100) + '%', background: YEAR_RAMP[i % YEAR_RAMP.length] }"
              :title="`${y.year} 年 ${pct(y.share, 2)}`"
              @mouseenter="tip($event, '投运年份', y, 'year')"
              @mousemove="moveTip"
              @mouseleave="hideTip"
            ></i>
          </div>
        </div>
        <!-- status: fixed semantic colours -->
        <div class="ss-row">
          <div class="ss-head">
            <span class="ss-label">桩状态 <span class="ss-static" title="桩状态来自 dim_pile_info.status 静态台账；源数据不含按日期/时段变化的故障/离线状态。分时 _f 表示空闲、_o 表示占用，不是故障。">静态台账</span></span>
            <span class="ss-anno">正常 <b class="num is-good">{{ pct(stats.normal, 2) }}</b> · 非正常合计 <b class="num">{{ pct(1 - stats.normal, 2) }}</b></span>
          </div>
          <div class="ss-bar" role="img" aria-label="桩状态份额">
            <i
              v-for="st in statuses"
              :key="st.status"
              class="ss-seg"
              :style="{ width: (st.share * 100) + '%', background: statusColor(st.status) }"
              :title="`${st.status} ${pct(st.share, 2)}`"
              @mouseenter="tip($event, '桩状态', st, 'status')"
              @mousemove="moveTip"
              @mouseleave="hideTip"
            ></i>
          </div>
        </div>
        <div class="ss-status-legend">
          <span v-for="st in statuses" :key="st.status" class="sl"><i class="dot" :style="{ background: statusColor(st.status) }"></i>{{ st.status }} <b class="num">{{ pct(st.share, 2) }}</b></span>
        </div>
        <!-- time-varying operating observation: real 15-min pile totals/occupied/free/power for the selected date+slot -->
        <div class="ss-row ss-runtime" data-testid="supply-runtime" :title="opsTitle">
          <div class="ss-head">
            <span class="ss-label">分时运行 <span class="ss-live">15min</span></span>
            <span v-if="ops" class="ss-anno">{{ ops.time_label }} · 占用率 <b class="num">{{ pct(ops.occupancy_rate, 2) }}</b></span>
            <span v-else class="ss-anno">{{ opsState === 'error' ? '运行观测暂不可用' : '正在载入…' }}</span>
          </div>
          <div class="ss-bar" role="img" aria-label="分时运行占用与空闲占比">
            <i class="ss-seg" :style="{ width: (ops && ops.occupancy_rate != null ? ops.occupancy_rate * 100 : 0) + '%', background: '#4da3ff' }"></i>
            <i class="ss-seg" :style="{ width: (ops && ops.free_rate != null ? ops.free_rate * 100 : 0) + '%', background: '#334969' }"></i>
          </div>
          <div v-if="ops" class="ss-runtime-line" data-testid="supply-runtime-line">
            <span>占用 <b class="num">{{ nInt(ops.occupied_piles) }}</b></span>
            <span>空闲 <b class="num">{{ nInt(ops.free_piles) }}</b></span>
            <span>观测总桩 <b class="num">{{ nInt(ops.total_piles) }}</b></span>
            <span>充电 <b class="num">{{ fmtMetric('power', ops.charging_power_kw, 'kW') }}</b></span>
          </div>
          <div v-else class="ss-runtime-line is-muted">{{ opsState === 'error' ? '分时运行观测加载失败' : '正在载入分时运行观测…' }}</div>
        </div>
      </div>
    </template>
    <PanelState v-else :state="state" :title="state === 'error' ? '供给侧结构加载失败' : state === 'loading' ? '正在载入供给侧结构…' : '暂无供给侧结构数据'" :detail="state === 'error' ? S.supplyStructure.error : ''" @retry="ensureSupplyStructure()" />
    <template #foot>
      <span>台账静态 · 分时运行为 15 分钟粒度（随所选日期与时间轴）</span>
    </template>
  </PanelFrame>
</template>

<style scoped>
.ss-body { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.ss-row { margin-bottom: 2px; }
.ss-head { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; height: 14px; line-height: 14px; margin-bottom: 2px; }
.ss-label { font-size: 11px; color: var(--text-2); font-weight: 500; letter-spacing: 0.2px; flex: none; }
.ss-static { display: inline-block; margin-left: 3px; padding: 0 3px; border-radius: 3px; font-size: 11px; line-height: 13px; font-weight: 400; color: #9fb2d0; background: rgba(143, 160, 189, 0.14); border: 1px solid rgba(143, 160, 189, 0.28); cursor: help; }
.ss-live { display: inline-block; margin-left: 2px; padding: 0 3px; border-radius: 3px; font-size: 11px; line-height: 13px; font-weight: 500; color: #9fe1ff; background: rgba(77, 163, 255, 0.14); border: 1px solid rgba(77, 163, 255, 0.32); }
.ss-runtime { margin-top: 1px; cursor: help; }
.ss-runtime .ss-bar { height: 7px; }
.ss-runtime-line { display: flex; align-items: center; justify-content: space-between; gap: 5px; height: 12px; line-height: 12px; margin-top: 1px; font-size: 11px; color: var(--text-3); white-space: nowrap; overflow: hidden; }
.ss-runtime-line b { color: var(--text-1); font-weight: 500; }
.ss-runtime-line.is-muted { justify-content: flex-start; color: var(--text-3); }
.ss-anno { font-size: 11px; color: var(--text-3); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; text-align: right; }
.ss-anno b { color: #dbe7f8; font-weight: 600; }
.ss-anno b.is-good { color: #8feac0; }
.ss-bar { display: flex; height: 9px; border-radius: 4px; overflow: hidden; background: rgba(8, 14, 27, 0.9); box-shadow: inset 0 0 0 1px rgba(38, 52, 79, 0.5); }
.ss-seg { height: 100%; flex: none; min-width: 0; box-shadow: inset -1px 0 0 rgba(7, 11, 20, 0.7); transition: filter 0.12s; }
.ss-seg:hover { filter: brightness(1.3); }
.ss-seg[style*="width: 0%"] { min-width: 0; }
.ss-status-legend { display: flex; align-items: center; gap: 11px; height: 13px; line-height: 13px; margin-top: 0; font-size: 11px; color: var(--text-3); white-space: nowrap; overflow: hidden; }
.sl { display: inline-flex; align-items: center; gap: 4px; }
.sl b { color: var(--text-2); font-weight: 500; }
</style>
