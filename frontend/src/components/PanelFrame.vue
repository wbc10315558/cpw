<script setup>
import { openDefinition } from '../store/dashboard';

defineProps({
  title: { type: String, required: true },
  sub: { type: String, default: '' },
  mark: { type: String, default: 'acc' },
  defKey: { type: String, default: '' },
  testid: { type: String, default: '' },
});
</script>

<template>
  <article class="panel" :data-testid="testid || undefined">
    <header class="panel-hd">
      <span class="title-mark" :class="{ 'is-info': mark === 'info', 'is-warn': mark === 'warn', 'is-bad': mark === 'bad' }"></span>
      <h3 class="panel-title">{{ title }}</h3>
      <span v-if="sub" class="panel-sub">{{ sub }}</span>
      <div class="spacer"></div>
      <slot name="actions" />
      <button
        v-if="defKey"
        class="icon-btn"
        type="button"
        :data-testid="'def-' + defKey"
        :title="`查看「${title}」口径与来源表`"
        aria-label="查看口径说明"
        @click="openDefinition(defKey)"
      >?</button>
    </header>
    <div class="panel-body"><slot /></div>
    <div v-if="$slots.foot" class="panel-foot"><slot name="foot" /></div>
  </article>
</template>
