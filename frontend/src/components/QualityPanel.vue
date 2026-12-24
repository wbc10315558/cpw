<script setup>
import { computed } from 'vue';
import PanelFrame from './PanelFrame.vue';
import PanelState from './PanelState.vue';
import { S, ensureQuality, openDefinition } from '../store/dashboard';
import { pct } from '../lib/format';

const d = computed(() => S.quality.data || null);
const state = computed(() => {
  if (d.value) return 'ready';
  if (S.quality.status === 'error') return 'error';
  if (S.quality.status === 'ready') return 'empty';
  return 'loading';
});
const callouts = computed(() => {
  const hs = (d.value && d.value.highlights) || [];
  if (!hs.length) return [];
  const bad = hs.find((h) => h.tone === 'bad' || h.tone === 'warn');
  const info = hs.find((h) => h !== bad && (h.tone === 'info' || h.tone === 'good' || !h.tone));
  const out = [];
  if (bad) out.push(bad);
  if (info) out.push(info);
  if (!out.length) out.push(hs[0]);
  return out;
});
const missing = computed(() => {
  const arr = (d.value && d.value.missing) || [];
  const order = { vehicle: 0, pile: 1, power: 2 };
  return [...arr].sort((a, b) => (order[a.side] ?? 9) - (order[b.side] ?? 9));
});
const fault = computed(() => (d.value && d.value.fault_window) || null);
const outage = computed(() => (d.value && d.value.outage) || null);
const toneOf = (h) => (h && h.tone === 'bad' ? 'is-bad' : h && h.tone === 'warn' ? 'is-warn' : 'is-info');
</script>

<template>
  <PanelFrame title="数据质量与口径" mark="bad" def-key="quality" testid="panel-quality" :sub="fault ? `故障窗口 slot ${fault.start_slot}–${fault.end_slot} · 固定 09-07 诊断` : '固定 09-07 诊断'">
    <template #actions>
      <button class="link-btn q-link" type="button" data-testid="quality-details" @click="openDefinition('quality')">详情 ›</button>
    </template>

    <template v-if="state === 'ready'">
      <div class="q-body" data-testid="quality-body">
        <button
          v-for="(h, i) in callouts"
          :key="i"
          class="q-callout"
          :class="toneOf(h)"
          type="button"
          :data-testid="'quality-callout-' + i"
          :title="h.text + ' · 点击查看完整口径与对账'"
          @click="openDefinition('quality')"
        >
          <span class="q-ico" aria-hidden="true">{{ toneOf(h) === 'is-info' ? 'i' : '!' }}</span>
          <span class="q-text">{{ h.text }}</span>
        </button>
        <div class="q-metrics" data-testid="quality-metrics">
          <span class="qm-label">三侧缺测</span>
          <span v-for="m in missing" :key="m.side" class="qm-item">
            <span class="qm-name">{{ m.label }}</span>
            <b class="num" :class="{ 'is-hi': m.rate >= 0.03 }">{{ pct(m.rate, 2) }}</b>
          </span>
        </div>
        <button class="q-more" type="button" data-testid="quality-more" @click="openDefinition('quality')">
          <span>查看三侧缺测、故障窗口、对账与完整口径</span>
          <span class="q-arrow">→</span>
        </button>
      </div>
    </template>
    <PanelState v-else :state="state" :title="state === 'error' ? '数据质量加载失败' : state === 'loading' ? '正在载入数据质量…' : '暂无数据质量信息'" :detail="state === 'error' ? S.quality.error : ''" @retry="ensureQuality()" />
  </PanelFrame>
</template>

<style scoped>
.q-link { color: #9fb6d8; }
.q-link:hover { color: #dcecff; }
.q-body { flex: 1; min-height: 0; display: flex; flex-direction: column; gap: 4px; }
.q-callout { display: flex; align-items: flex-start; gap: 6px; width: 100%; text-align: left; border-radius: 5px; padding: 4px 7px 4px 5px; border: 1px solid transparent; background: transparent; font-family: inherit; cursor: pointer; transition: filter 0.15s; }
.q-callout:hover { filter: brightness(1.16); }
.q-callout.is-bad { background: rgba(255, 107, 107, 0.075); border-color: rgba(255, 107, 107, 0.32); }
.q-callout.is-warn { background: rgba(255, 180, 84, 0.075); border-color: rgba(255, 180, 84, 0.3); }
.q-callout.is-info { background: rgba(63, 208, 216, 0.06); border-color: rgba(63, 208, 216, 0.24); }
.q-ico { flex: none; width: 13px; height: 13px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; font-family: var(--font-num); font-size: 11px; font-weight: 700; margin-top: 1px; }
.is-bad .q-ico { background: rgba(255, 107, 107, 0.22); color: #ffc0c0; }
.is-warn .q-ico { background: rgba(255, 180, 84, 0.22); color: #ffd28c; }
.is-info .q-ico { background: rgba(63, 208, 216, 0.2); color: #a9eef2; }
.q-text { font-size: 11px; line-height: 15px; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.is-bad .q-text { color: #ffd0d0; }
.is-warn .q-text { color: #f3d6b0; }
.is-info .q-text { color: #b9e8ec; }
.q-metrics { display: flex; align-items: center; gap: 9px; height: 19px; padding: 0 2px; font-size: 11px; color: var(--text-3); white-space: nowrap; }
.qm-label { color: var(--text-3); }
.qm-item { display: inline-flex; align-items: baseline; gap: 3px; }
.qm-name { color: var(--text-2); }
.qm-item b { color: var(--text-1); font-weight: 600; }
.qm-item b.is-hi { color: #ffc0c0; }
.q-more { display: flex; align-items: center; justify-content: space-between; gap: 6px; width: 100%; height: 19px; padding: 0 4px; border: 0; border-top: 1px dashed rgba(46, 64, 100, 0.55); background: transparent; color: #8fa6c7; font-family: inherit; font-size: 11px; cursor: pointer; margin-top: auto; }
.q-more:hover { color: #cfe6ff; }
.q-arrow { color: var(--acc); }
</style>
