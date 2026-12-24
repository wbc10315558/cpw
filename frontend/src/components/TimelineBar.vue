<script setup>
import { computed } from 'vue';
import { S, togglePlay, seek, resetToSnapshot, pause } from '../store/dashboard';
import { slotRange, nInt } from '../lib/format';

// The fault window is date-specific: only the fault day (2026-09-07, is_fault_day=true in /trends/daily)
// may show the red band / 故障窗口 chip on the timeline. Other business dates have a clean timeline.
const isFaultDate = computed(() => {
  const items = (S.weekly.data && S.weekly.data.items) || [];
  const hit = items.find((i) => i.dt === S.date);
  if (hit) return !!hit.is_fault_day;
  if (S.quality.data && S.quality.data.dt) return S.date === S.quality.data.dt;
  return S.date === '2026-09-07';
});
const fw = computed(() => {
  if (!isFaultDate.value) return null;
  return (S.meta.data && S.meta.data.data && S.meta.data.data.fault_window) || (S.quality.data && S.quality.data.fault_window) || null;
});
const faultStyle = computed(() => {
  if (!fw.value) return { display: 'none' };
  const total = 96;
  const left = (fw.value.start_slot / total) * 100;
  const width = ((fw.value.end_slot - fw.value.start_slot + 1) / total) * 100;
  return { left: `${left}%`, width: `${width}%` };
});
const fillStyle = computed(() => ({ width: `${(S.slot / 96) * 100}%` }));
const kpis = computed(() => {
  const items = (S.kpis.data && S.kpis.data.items) || [];
  const map = {};
  for (const it of items) map[it.key] = it;
  return map;
});
const snapshotNote = computed(() => {
  const land = kpis.value.land_grids;
  const pile = kpis.value.pile_grids;
  if (land && pile && land.display && pile.display) {
    return `最左 = 全天快照（${land.display} 格）· 其余 = 分时（${pile.display} 有桩格）`;
  }
  return '最左 = 全天快照 · 其余 = 分时（仅 5,000 个有桩网格）';
});
const slotText = computed(() => (S.slot === 0 ? '全天快照' : slotRange(S.slot)));
const slotSub = computed(() => (S.slot === 0 ? 'slot 0 / 96 · 全量快照' : `slot ${S.slot} / 96 · 分时`));

function onInput(e) {
  const v = Number(e.target.value);
  if (Number.isFinite(v)) seek(v);
}
function onReset() { resetToSnapshot(); }
function onPlay() { togglePlay(); }
</script>

<template>
  <div class="timeline" data-testid="timeline" :data-playing="S.playing" :data-waiting="S.playWaiting" :data-slot="S.slot">
    <span class="tl-label">时间轴</span>
    <button class="play-btn" :class="{ 'is-playing': S.playing }" type="button" data-testid="play-btn" :title="S.playing ? '暂停播放（800ms/帧，下一帧未就绪时原地等待）' : '播放分时 96 帧（800ms/帧，预取下一帧、未就绪不推进）'" @click="onPlay">
      <span class="spinner is-sm" v-if="S.playWaiting"></span>
      <svg v-else-if="S.playing" width="11" height="11" viewBox="0 0 12 12" fill="currentColor" aria-hidden="true"><rect x="2" y="1.5" width="3" height="9" rx="0.8"/><rect x="7" y="1.5" width="3" height="9" rx="0.8"/></svg>
      <svg v-else width="11" height="11" viewBox="0 0 12 12" fill="currentColor" aria-hidden="true"><path d="M3 1.7v8.6a.6.6 0 0 0 .93.5l6.7-4.3a.6.6 0 0 0 0-1L3.93 1.2A.6.6 0 0 0 3 1.7Z"/></svg>
      {{ S.playing ? '暂停' : '播放' }}
    </button>

    <div class="tl-current" data-testid="current-slot" :data-slot="S.slot">
      <span class="cur-main num">{{ slotText }}</span>
      <span class="cur-sub mono">{{ slotSub }}</span>
    </div>

    <div class="slider" data-testid="slider-wrap">
      <div class="ticks" aria-hidden="true">
        <span style="left: 0%">00:00</span>
        <span style="left: 25%">06:00</span>
        <span style="left: 50%">12:00</span>
        <span style="left: 75%">18:00</span>
        <span style="left: 100%">24:00</span>
      </div>
      <div class="track" aria-hidden="true"></div>
      <div class="fill" :style="fillStyle" aria-hidden="true"></div>
      <div class="fault" :style="faultStyle" aria-hidden="true"></div>
      <input
        class="range"
        type="range"
        min="0"
        max="96"
        step="1"
        :value="S.slot"
        data-testid="slot-slider"
        aria-label="时间轴：0 为全天快照，1–96 为 15 分钟时段"
        @input="onInput"
        @change="onInput"
      />
    </div>

    <span v-if="fw" class="tl-fault" data-testid="fault-chip" :title="`平台采集故障 · slot ${fw.start_slot}–${fw.end_slot}（${fw.start_time}–${fw.end_time}），覆盖晚高峰；缺测不插补`">
      <i class="fmark"></i><span class="tf-txt">故障窗口</span><span class="mono tf-slot">slot {{ fw.start_slot }}–{{ fw.end_slot }}</span>
    </span>

    <button class="pill-btn reset-btn" type="button" data-testid="reset-snapshot" :disabled="S.slot === 0 && !S.playing" title="回到 slot 0 全天快照（28,110 个网格）" @click="onReset">回到快照</button>
    <span class="tl-note" title="时间轴最左端 0 为全天快照；1–96 对应 96 个 15 分钟时段">{{ snapshotNote }}</span>
  </div>
</template>

<style scoped>
.timeline {
  flex: 0 0 34px; height: 34px; display: flex; align-items: center; gap: 9px; padding: 0 11px;
  border-radius: 8px; border: 1px solid rgba(46, 72, 116, 0.5);
  background: linear-gradient(90deg, rgba(15, 27, 50, 0.96), rgba(10, 18, 34, 0.96));
  box-shadow: 0 6px 18px rgba(0, 0, 0, 0.22), inset 0 1px 0 rgba(150, 190, 255, 0.06);
  min-width: 0; overflow: hidden;
}
.tl-label { flex: none; font-size: 11px; color: var(--text-3); letter-spacing: 0.4px; }
.play-btn { flex: none; height: 24px; padding: 0 10px; border-radius: 6px; border: 1px solid rgba(112, 180, 255, 0.55); background: linear-gradient(180deg, rgba(66, 140, 235, 0.5), rgba(40, 96, 184, 0.5)); color: #f2f8ff; font-family: var(--font-cn); font-size: 12px; font-weight: 500; display: inline-flex; align-items: center; gap: 5px; cursor: pointer; transition: 0.15s; white-space: nowrap; }
.play-btn:hover { background: linear-gradient(180deg, rgba(80, 156, 248, 0.62), rgba(46, 108, 202, 0.62)); box-shadow: 0 0 14px rgba(77, 163, 255, 0.35); }
.play-btn.is-playing { border-color: rgba(255, 180, 84, 0.55); background: linear-gradient(180deg, rgba(150, 102, 38, 0.5), rgba(102, 68, 26, 0.5)); color: #ffe4bd; }
.play-btn.is-playing:hover { box-shadow: 0 0 14px rgba(255, 180, 84, 0.3); }
.tl-current { flex: none; width: 188px; display: flex; align-items: baseline; gap: 6px; padding-left: 3px; white-space: nowrap; overflow: hidden; }
.cur-main { font-size: 15px; font-weight: 600; color: #eaf4ff; letter-spacing: 0.3px; line-height: 24px; white-space: nowrap; }
.cur-sub { font-size: 11px; color: var(--text-3); letter-spacing: 0.1px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.slider { position: relative; flex: 1 1 auto; min-width: 180px; height: 32px; margin: 0 2px; }
.ticks { position: absolute; left: 7px; right: 7px; top: 0; height: 12px; pointer-events: none; }
.ticks span { position: absolute; top: 0; transform: translateX(-50%); font-family: var(--font-num); font-size: 11px; line-height: 12px; color: #5d6e8e; white-space: nowrap; font-variant-numeric: tabular-nums; }
.ticks span:first-child { transform: none; }
.ticks span:last-child { transform: translateX(-100%); }
.track { position: absolute; left: 7px; right: 7px; top: 20px; height: 4px; border-radius: 2px; background: #223250; box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.45); }
.fill { position: absolute; left: 7px; top: 20px; height: 4px; border-radius: 2px; background: linear-gradient(90deg, #2f7fe0, #63b6ff); box-shadow: 0 0 8px rgba(77, 163, 255, 0.35); max-width: calc(100% - 14px); }
.fault { position: absolute; top: 19px; height: 6px; border-radius: 2px; background: linear-gradient(90deg, rgba(255, 107, 107, 0.82), rgba(255, 120, 100, 0.9)); box-shadow: 0 0 8px rgba(255, 107, 107, 0.5); z-index: 2; opacity: 0.92; min-width: 4px; }
.range { position: absolute; left: 0; right: 0; top: 9px; width: 100%; height: 24px; margin: 0; padding: 0; background: transparent; -webkit-appearance: none; appearance: none; z-index: 4; cursor: pointer; }
.range:focus { outline: none; }
.range::-webkit-slider-runnable-track { height: 4px; background: transparent; border: 0; }
.range::-webkit-slider-thumb { -webkit-appearance: none; appearance: none; width: 13px; height: 13px; margin-top: -4.5px; border-radius: 50%; background: #f4f9ff; border: 2px solid #4da3ff; box-shadow: 0 0 0 3px rgba(77, 163, 255, 0.18), 0 0 12px rgba(77, 163, 255, 0.8); cursor: pointer; }
.range::-moz-range-track { height: 4px; background: transparent; border: 0; }
.range::-moz-range-thumb { width: 12px; height: 12px; border-radius: 50%; background: #f4f9ff; border: 2px solid #4da3ff; box-shadow: 0 0 10px rgba(77, 163, 255, 0.8); cursor: pointer; }
.range:focus-visible::-webkit-slider-thumb { box-shadow: 0 0 0 4px rgba(77, 163, 255, 0.3), 0 0 12px rgba(77, 163, 255, 0.9); }
.tl-fault { flex: none; display: inline-flex; align-items: center; gap: 5px; height: 22px; padding: 0 7px; border-radius: 5px; background: rgba(255, 107, 107, 0.08); border: 1px solid rgba(255, 107, 107, 0.26); color: #ffb3b3; font-size: 11px; white-space: nowrap; }
.fmark { width: 8px; height: 8px; border-radius: 2px; background: var(--bad); box-shadow: 0 0 6px rgba(255, 107, 107, 0.7); flex: none; }
.tf-txt { color: #ffb3b3; }
.tf-slot { color: #ffd0d0; font-size: 11px; letter-spacing: 0.2px; }
.reset-btn { flex: none; height: 24px; padding: 0 9px; font-size: 11px; }
.reset-btn:disabled { opacity: 0.42; cursor: default; }
.tl-note { flex: none; font-size: 11px; color: var(--text-3); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 330px; }
</style>
