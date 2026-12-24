<script setup>
import { computed } from 'vue';
import { S, fallbackList, errorList, refreshAll, openFallback, setDate } from '../store/dashboard';
import { fmtIso, fmtDateTimeShort } from '../lib/format';

const health = computed(() => S.health.data || null);
const hd = computed(() => (health.value && health.value.data) || null);
const meta = computed(() => S.meta.data || null);
const loading = computed(() => !health.value && (S.health.status === 'loading' || S.health.status === 'idle'));
const hasError = computed(() => !health.value && S.health.status === 'error');

const healthState = computed(() => {
  if (!health.value) return hasError.value ? 'is-down' : 'is-loading';
  if (health.value.status === 'ok') return 'is-up';
  return 'is-degraded';
});
const liveText = computed(() => {
  if (!health.value) return hasError.value ? '链路未知' : '链路检测中';
  return health.value.status === 'ok' ? '实时链路' : '链路降级';
});
const dataTime = computed(() => {
  if (!hd.value) return hasError.value ? '—' : '检测中…';
  return S.date === hd.value.dt ? hd.value.data_time : `${S.date} 23:45:00`;
});
const updatedAt = computed(() => (hd.value ? fmtIso(hd.value.updated_at) : hasError.value ? '—' : '检测中…'));
const rangeText = computed(() => {
  if (hd.value) return `${hd.value.range_start} ~ ${hd.value.range_end}`;
  const dates = meta.value && meta.value.data && meta.value.data.dates;
  if (Array.isArray(dates) && dates.length) return `${dates[0]} ~ ${dates[dates.length - 1]}`;
  return '—';
});
const sourceList = computed(() => {
  const src = (health.value && health.value.sources) || {};
  return [['hive', 'Hive'], ['hbase', 'HBase'], ['mysql', 'MySQL']].map(([key, name]) => {
    const s = src[key];
    return { key, name, up: !!s && s.status === 'up', target: s ? s.target : '', latency: s ? s.latency_ms : null, on: !!s };
  });
});
const sourceTitle = computed(() => sourceList.value.map((s) => `${s.name}${s.on ? ` ${s.up ? 'up' : 'down'}${s.latency != null ? ` · ${s.latency}ms` : ''}${s.target ? ` · ${s.target}` : ''}` : ' 未知'}`).join('\n'));
const fallbackTitle = computed(() => fallbackList.value.map((f) => `${f.label}：${f.reason}`).join('\n') || '失败接口已回落到本会话缓存');
const fallbackCount = computed(() => fallbackList.value.length);
const errorCount = computed(() => errorList.value.length);
const dateOptions = computed(() => {
  const start = hd.value && hd.value.range_start;
  const end = hd.value && hd.value.range_end;
  if (!start || !end) {
    const items = (S.weekly.data && S.weekly.data.items) || [];
    return items.length ? items.map((i) => i.dt) : [S.date];
  }
  const out = [];
  const d = new Date(`${start}T00:00:00Z`);
  const e = new Date(`${end}T00:00:00Z`);
  while (d <= e && out.length < 31) {
    out.push(d.toISOString().slice(0, 10));
    d.setUTCDate(d.getUTCDate() + 1);
  }
  return out.length ? out : [S.date];
});
function onDateChange(evt) { setDate(evt.target.value); }
</script>

<template>
  <header class="topbar" data-testid="topbar">
    <div class="brand">
      <div class="brand-logo" aria-hidden="true">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
          <path d="M13.2 2.4 5.4 13.4h5.2L9.8 21.6l8.8-11.6h-5.7l.3-7.6Z" fill="#eaf4ff" />
        </svg>
      </div>
      <div class="brand-text">
        <h1>上海市车桩网充电服务运行监测大屏</h1>
        <p class="brand-sub">
          <span class="brand-kicker">SHANGHAI EV-CHARGING COMMAND CENTER</span>
          <span class="sep"></span>
          <span>数据范围 <span class="mono range">{{ rangeText }}</span></span>
          <span class="sep"></span>
          <span>500m 网格 · 15 分钟粒度</span>
          <span class="sep"></span>
          <span>KPI 主值取全量口径</span>
        </p>
      </div>
    </div>

    <div class="top-right">
      <div class="src-group" :title="sourceTitle" data-testid="source-status">
        <span v-for="s in sourceList" :key="s.key" class="src" :class="{ 'is-on': s.on, 'is-up': s.up, 'is-down': s.on && !s.up }">
          <i class="dot"></i>{{ s.name }}
        </span>
      </div>

      <div class="live-badge" :class="healthState" data-testid="live-badge">
        <i class="dot"></i><span>{{ liveText }}</span>
      </div>

      <label class="date-pick" title="切换业务日期（2026-09-01 ~ 2026-09-07；地图、KPI、排名、街道、曲线、供需均随日期切换）">
        <span class="t-label">业务日期</span>
        <select class="date-sel mono" data-testid="date-select" :value="S.date" aria-label="切换业务日期" @change="onDateChange">
          <option v-for="d in dateOptions" :key="d" :value="d">{{ d }}</option>
        </select>
      </label>

      <div class="time-block">
        <span class="t-label">数据时间</span>
        <span class="t-val mono" data-testid="data-time">{{ dataTime }}</span>
      </div>
      <div class="time-block">
        <span class="t-label">更新时间</span>
        <span class="t-val mono" data-testid="updated-at">{{ updatedAt }}</span>
      </div>

      <button
        v-if="fallbackCount"
        class="fallback-badge"
        type="button"
        data-testid="fallback-badge"
        :title="fallbackTitle"
        @click="openFallback"
      >
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 3.5 21.2 19.5H2.8L12 3.5Z" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/><path d="M12 9.5v4.4" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/><circle cx="12" cy="16.3" r="1" fill="currentColor"/></svg>
        {{ fallbackCount }} 个接口回落
      </button>
      <button v-if="errorCount" class="error-badge" type="button" :title="errorList.map((e) => `${e.label}：${e.reason}`).join('\n')" @click="openFallback">
        {{ errorCount }} 项异常
      </button>

      <button class="refresh-btn" type="button" data-testid="refresh-btn" :class="{ 'is-spinning': S.refreshing }" title="重新校验全部接口（失败时回落本会话缓存并计数）" aria-label="重新校验接口" @click="refreshAll">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <path d="M20 12a8 8 0 1 1-2.35-5.65" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" />
          <path d="M20 3.6v5.2h-5.2" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
      </button>
    </div>
  </header>
</template>

<style scoped>
.topbar {
  display: flex; align-items: center; justify-content: space-between; gap: 14px;
  height: 56px; padding: 0 14px;
  border-radius: 10px;
  border: 1px solid rgba(50, 80, 130, 0.5);
  background:
    linear-gradient(90deg, rgba(17, 32, 60, 0.96) 0%, rgba(13, 25, 48, 0.94) 42%, rgba(10, 19, 38, 0.96) 100%);
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.3), inset 0 1px 0 rgba(160, 200, 255, 0.08);
  overflow: hidden;
}
.topbar::before {
  content: ''; position: absolute; left: 0; right: 0; top: 0; height: 1px;
  background: linear-gradient(90deg, rgba(77, 163, 255, 0), rgba(77, 163, 255, 0.65) 22%, rgba(63, 208, 216, 0.5) 50%, rgba(77, 163, 255, 0.35) 78%, transparent);
  pointer-events: none;
}
.brand { display: flex; align-items: center; gap: 11px; min-width: 0; }
.brand-logo {
  width: 36px; height: 36px; flex: none; border-radius: 9px;
  background: linear-gradient(145deg, #2a6fd0 0%, #1c4b9b 55%, #143672 100%);
  border: 1px solid rgba(130, 190, 255, 0.45);
  box-shadow: 0 0 18px rgba(56, 130, 240, 0.4), inset 0 1px 0 rgba(255, 255, 255, 0.22);
  display: flex; align-items: center; justify-content: center;
}
.brand-text { display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.brand h1 { font-size: 23px; font-weight: 600; letter-spacing: 1.2px; line-height: 30px; color: #f2f7ff; white-space: nowrap; text-shadow: 0 0 24px rgba(77, 163, 255, 0.25); }
.brand-sub { display: flex; align-items: center; gap: 7px; font-size: 11px; color: var(--text-3); line-height: 15px; white-space: nowrap; }
.brand-kicker { color: #7896c2; letter-spacing: 0.8px; font-family: var(--font-num); font-size: 11px; }
.brand-sub .range { color: var(--text-2); }
.sep { width: 1px; height: 9px; background: var(--line-2); display: inline-block; }
.top-right { display: flex; align-items: center; gap: 12px; flex: none; }
.src-group { display: flex; align-items: center; gap: 9px; height: 24px; padding: 0 9px; border-radius: 6px; border: 1px solid rgba(38, 52, 79, 0.7); background: rgba(8, 15, 29, 0.45); }
.src { display: inline-flex; align-items: center; gap: 4px; font-size: 11px; color: var(--text-3); font-family: var(--font-num); letter-spacing: 0.2px; }
.src .dot { background: #48597a; box-shadow: none; }
.src.is-up { color: var(--text-2); }
.src.is-up .dot { background: var(--good); box-shadow: 0 0 6px rgba(47, 209, 138, 0.7); }
.src.is-down { color: #ffb3b3; }
.src.is-down .dot { background: var(--bad); box-shadow: 0 0 6px rgba(255, 107, 107, 0.7); }
.live-badge { height: 24px; padding: 0 9px; border-radius: 12px; display: inline-flex; align-items: center; gap: 5px; font-size: 11px; font-weight: 500; border: 1px solid transparent; white-space: nowrap; }
.live-badge .dot { box-shadow: 0 0 7px currentColor; background: currentColor; }
.live-badge.is-up { color: #74e6b4; background: rgba(47, 209, 138, 0.1); border-color: rgba(47, 209, 138, 0.3); }
.live-badge.is-degraded { color: #ffd08e; background: rgba(255, 180, 84, 0.11); border-color: rgba(255, 180, 84, 0.32); }
.live-badge.is-loading { color: var(--text-2); background: rgba(147, 163, 192, 0.08); border-color: var(--line-2); }
.live-badge.is-down { color: #ffb3b3; background: rgba(255, 107, 107, 0.11); border-color: rgba(255, 107, 107, 0.32); }
.time-block { display: flex; flex-direction: column; gap: 0; line-height: 1; }
.date-pick { display: flex; flex-direction: column; gap: 0; line-height: 1; flex: none; }
.date-pick .t-label { margin-bottom: 2px; }
.date-sel { height: 19px; padding: 0 2px; border: 1px solid rgba(80, 135, 210, 0.55); border-radius: 4px; background: rgba(10, 20, 40, 0.92); color: #dceaff; font-family: var(--font-num); font-size: 12px; line-height: 18px; outline: none; cursor: pointer; }
.date-sel:focus { border-color: var(--acc); box-shadow: 0 0 0 2px rgba(77, 163, 255, 0.18); }
.date-sel option { background: #0d1a30; color: #dceaff; }
.t-label { font-size: 11px; color: var(--text-3); line-height: 13px; margin-bottom: 3px; }
.t-val { font-size: 13px; color: var(--text-1); font-weight: 500; letter-spacing: 0.2px; line-height: 16px; white-space: nowrap; }
.fallback-badge { height: 24px; padding: 0 8px; border-radius: 6px; border: 1px solid rgba(255, 180, 84, 0.45); background: rgba(255, 180, 84, 0.12); color: #ffd59c; font-size: 11px; display: inline-flex; align-items: center; gap: 4px; cursor: pointer; white-space: nowrap; }
.fallback-badge:hover { background: rgba(255, 180, 84, 0.2); }
.error-badge { height: 24px; padding: 0 8px; border-radius: 6px; border: 1px solid rgba(255, 107, 107, 0.45); background: rgba(255, 107, 107, 0.12); color: #ffc0c0; font-size: 11px; cursor: pointer; white-space: nowrap; }
.refresh-btn { width: 28px; height: 28px; border-radius: 7px; border: 1px solid var(--line-2); background: rgba(19, 28, 48, 0.7); color: var(--text-2); display: inline-flex; align-items: center; justify-content: center; cursor: pointer; transition: 0.15s; }
.refresh-btn:hover { color: #e6f2ff; border-color: var(--acc); background: rgba(77, 163, 255, 0.12); }
.refresh-btn.is-spinning svg { animation: cpw-spin 0.9s linear infinite; }
</style>
