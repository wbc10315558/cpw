<script setup>
import { computed } from 'vue';
import { S } from '../store/dashboard';
const style = computed(() => ({ left: `${S.tip.x}px`, top: `${S.tip.y}px` }));
</script>

<template>
  <div v-if="S.tip.show" class="float-tip" :style="style" role="tooltip" data-testid="float-tip">
    <div class="ft-title">{{ S.tip.title }}</div>
    <div v-for="(r, i) in S.tip.rows" :key="i" class="ft-row">
      <span class="ft-l">{{ r.label }}</span>
      <b class="ft-v num">{{ r.value }}</b>
    </div>
  </div>
</template>

<style scoped>
.float-tip {
  position: absolute; z-index: 96; transform: translate(-50%, calc(-100% - 10px));
  min-width: 164px; max-width: 310px; padding: 8px 10px 8px; pointer-events: none;
  border-radius: 7px; border: 1px solid #2a4468;
  background: rgba(9, 16, 31, 0.97);
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.55), inset 0 1px 0 rgba(160, 200, 255, 0.08);
}
.float-tip::after { content: ''; position: absolute; left: 50%; bottom: -5px; width: 8px; height: 8px; transform: translateX(-50%) rotate(45deg); background: rgba(9, 16, 31, 0.97); border-right: 1px solid #2a4468; border-bottom: 1px solid #2a4468; }
.ft-title { font-size: 12px; font-weight: 600; color: #f2f7ff; margin-bottom: 5px; padding-bottom: 4px; border-bottom: 1px solid rgba(46, 64, 100, 0.65); white-space: nowrap; }
.ft-row { display: flex; align-items: baseline; justify-content: space-between; gap: 18px; font-size: 11px; line-height: 17px; }
.ft-l { color: var(--text-3); white-space: nowrap; }
.ft-v { color: #eaf2ff; font-weight: 600; white-space: nowrap; }
</style>
