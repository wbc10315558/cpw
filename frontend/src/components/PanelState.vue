<script setup>
defineProps({
  state: { type: String, default: 'loading' },
  title: { type: String, default: '' },
  detail: { type: String, default: '' },
  inline: { type: Boolean, default: false },
  retry: { type: Boolean, default: true },
});
defineEmits(['retry']);
</script>

<template>
  <div class="state-block" :class="{ 'is-inline': inline }" :data-state="state" data-testid="panel-state">
    <template v-if="state === 'loading'">
      <div class="spinner"></div>
      <div class="state-title">{{ title || '载入中…' }}</div>
      <div v-if="detail" class="state-sub">{{ detail }}</div>
    </template>
    <template v-else-if="state === 'error'">
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path d="M12 3.5 21.2 19.5H2.8L12 3.5Z" stroke="#ff6b6b" stroke-width="1.5" stroke-linejoin="round" />
        <path d="M12 9.2v4.6" stroke="#ff6b6b" stroke-width="1.7" stroke-linecap="round" />
        <circle cx="12" cy="16.4" r="0.95" fill="#ff6b6b" />
      </svg>
      <div class="state-title">{{ title || '接口异常 · 暂不可用' }}</div>
      <div class="state-sub">{{ detail || '请求失败且本会话无缓存；不使用伪造数据填充。' }}</div>
      <div class="state-actions">
        <button v-if="retry" class="retry-btn" type="button" @click="$emit('retry')">重新加载</button>
      </div>
    </template>
    <template v-else>
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <rect x="3.5" y="5" width="17" height="14" rx="2.5" stroke="#5d6e8e" stroke-width="1.4" />
        <path d="M7.5 10h9M7.5 13.5h5.5" stroke="#5d6e8e" stroke-width="1.4" stroke-linecap="round" />
      </svg>
      <div class="state-title">{{ title || '暂无数据' }}</div>
      <div class="state-sub">{{ detail || '接口返回空结果；不伪造数据填充，请检查筛选条件或稍后重试。' }}</div>
    </template>
  </div>
</template>
