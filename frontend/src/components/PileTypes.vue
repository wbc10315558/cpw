<script setup>
import { computed } from 'vue';
import PanelFrame from './PanelFrame.vue';
import PanelState from './PanelState.vue';
import { S, ensurePileTypes, showTip, moveTip, hideTip } from '../store/dashboard';
import { GROUP_COLOR } from '../lib/palette';
import { pct, nInt, fmtWan, pct as p } from '../lib/format';

const d = computed(() => S.pileTypes.data || null);
const items = computed(() => {
  const arr = (d.value && d.value.items) || [];
  return [...arr].sort((a, b) => (a.sort_order ?? 0) - (b.sort_order ?? 0));
});
const groups = computed(() => (d.value && d.value.groups) || []);
const callouts = computed(() => {
  if (d.value && Array.isArray(d.value.callouts) && d.value.callouts.length) return d.value.callouts;
  return ['ac', 'dc_480'].map((t) => items.value.find((x) => x.type === t)).filter(Boolean);
});
const state = computed(() => {
  if (items.value.length) return 'ready';
  if (S.pileTypes.status === 'error') return 'error';
  if (S.pileTypes.status === 'ready') return 'empty';
  return 'loading';
});
const groupShort = { ac: 'ac', dc: 'dc', v2g: 'v2g', unlimited: '不限档' };
const groupName = computed(() => Object.fromEntries(groups.value.map((g) => [g.key, g.label])));
const groupColor = (key) => GROUP_COLOR[key] || '#8fa0bd';
const zeroShare = (it, key) => !(it[key] > 0);

function segTip(evt, it) {
  const gname = groupName.value[it.group] || it.group;
  showTip(evt, `${it.label} · ${gname}`, [
    { label: '额定功率', value: `${it.rated_power_kw} kW` },
    { label: '桩数', value: `${nInt(it.pile_count)} 根` },
    { label: '数量占比', value: pct(it.pile_share, 2) },
    { label: '容量', value: `${nInt(it.capacity_kw)} kW（${fmtWan(it.capacity_kw)}）` },
    { label: '容量占比', value: pct(it.capacity_share, 2) },
  ]);
}
</script>

<template>
  <PanelFrame title="桩型结构" sub="数量 vs 容量" mark="info" def-key="pile_types" testid="panel-pile-types">
    <template #actions>
      <div v-if="groups.length" class="pt-legend">
        <span v-for="g in groups" :key="g.key" class="lg"><i class="dot" :style="{ background: groupColor(g.key) }"></i>{{ groupShort[g.key] || g.label }}</span>
      </div>
    </template>

    <template v-if="state === 'ready'">
      <div class="pt-body" data-testid="pile-types-body">
        <div class="pt-rows">
          <div class="pt-row">
            <span class="pt-label">数量占比</span>
            <div class="pt-bar" role="img" aria-label="12 种桩型数量占比">
              <i
                v-for="it in items"
                :key="'n-' + it.type"
                class="pt-seg"
                :style="{ width: (it.pile_share * 100) + '%', background: groupColor(it.group), opacity: zeroShare(it, 'pile_share') ? 0 : 1 }"
                :title="`${it.label} 数量 ${pct(it.pile_share, 2)}`"
                @mouseenter="segTip($event, it)"
                @mousemove="moveTip"
                @mouseleave="hideTip"
              ></i>
            </div>
          </div>
          <div class="pt-row">
            <span class="pt-label">容量占比</span>
            <div class="pt-bar" role="img" aria-label="12 种桩型容量占比">
              <i
                v-for="it in items"
                :key="'c-' + it.type"
                class="pt-seg"
                :style="{ width: (it.capacity_share * 100) + '%', background: groupColor(it.group), opacity: zeroShare(it, 'capacity_share') ? 0 : 1 }"
                :title="`${it.label} 容量 ${pct(it.capacity_share, 2)}`"
                @mouseenter="segTip($event, it)"
                @mousemove="moveTip"
                @mouseleave="hideTip"
              ></i>
            </div>
          </div>
        </div>
        <div class="pt-axis">
          <span class="pt-axis-spacer"></span>
          <div class="pt-axis-labels"><span v-for="t in [0, 20, 40, 60, 80, 100]" :key="t">{{ t }}%</span></div>
        </div>
        <div class="pt-callouts">
          <div v-for="c in callouts" :key="c.type" class="pt-callout" data-testid="'pile-callout-' + c.type">
            <i class="dot" :style="{ background: groupColor((items.find((x) => x.type === c.type) || {}).group) || '#4da3ff' }"></i>
            <b class="mono cname">{{ c.label || c.type }}</b>
            <span class="cdesc">数量 <b class="num">{{ pct(c.pile_share, 1) }}</b> · {{ c.capacity_share < c.pile_share ? '容量仅' : '容量' }} <b class="num">{{ pct(c.capacity_share, 1) }}</b></span>
          </div>
        </div>
        <div class="pt-note">按额定功率档升序（ac 7kW → dc_1k 1000kW）· 12 类 · 悬停分段看明细</div>
      </div>
    </template>
    <PanelState v-else :state="state" :title="state === 'error' ? '桩型结构加载失败' : state === 'loading' ? '正在载入桩型结构…' : '暂无桩型数据'" :detail="state === 'error' ? S.pileTypes.error : ''" @retry="ensurePileTypes()" />
  </PanelFrame>
</template>

<style scoped>
.pt-legend { display: inline-flex; align-items: center; gap: 9px; margin-right: 2px; }
.lg { display: inline-flex; align-items: center; gap: 4px; font-size: 11px; color: var(--text-2); white-space: nowrap; }
.pt-body { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.pt-rows { display: flex; flex-direction: column; gap: 5px; margin-top: 3px; }
.pt-row { display: flex; align-items: center; gap: 8px; height: 15px; }
.pt-label { width: 47px; flex: none; font-size: 11px; color: var(--text-2); white-space: nowrap; line-height: 15px; }
.pt-bar { flex: 1; height: 10px; border-radius: 4px; overflow: hidden; display: flex; background: rgba(8, 14, 27, 0.9); box-shadow: inset 0 0 0 1px rgba(38, 52, 79, 0.55); }
.pt-seg { height: 100%; flex: none; min-width: 0; box-shadow: inset -1px 0 0 rgba(7, 11, 20, 0.72); transition: filter 0.12s; }
.pt-seg:hover { filter: brightness(1.28) saturate(1.1); }
.pt-axis { display: flex; align-items: center; gap: 8px; height: 15px; margin-top: 1px; }
.pt-axis-spacer { width: 47px; flex: none; }
.pt-axis-labels { flex: 1; display: flex; justify-content: space-between; font-size: 11px; color: var(--text-3); font-family: var(--font-num); line-height: 15px; }
.pt-callouts { display: flex; flex-direction: column; gap: 2px; margin-top: 5px; }
.pt-callout { display: flex; align-items: center; gap: 6px; height: 19px; font-size: 11px; color: var(--text-2); white-space: nowrap; }
.cname { color: #eaf2ff; font-size: 12px; font-weight: 700; letter-spacing: 0.2px; min-width: 46px; }
.cdesc b { color: #f2f7ff; font-weight: 600; }
.pt-callout .cdesc b:first-child { color: #9fd0ff; }
.pt-note { margin-top: auto; font-size: 11px; color: var(--text-3); line-height: 14px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
</style>
