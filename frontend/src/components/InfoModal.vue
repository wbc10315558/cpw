<script setup>
import { computed } from 'vue';
import {
  S, closeModal, ensureMeta, ensureSupplyFormula, ensureQuality, ensureForecast, ensureSupply, refreshAll,
} from '../store/dashboard';
import { fallbackList, errorList } from '../store/dashboard';
import { pct, nInt, fmtMetric, fmtWan, fmtDateTimeShort, kpiParts, isNum } from '../lib/format';

const kind = computed(() => S.modal.kind);
const key = computed(() => S.modal.key);
const metaDefs = computed(() => (S.meta.data && S.meta.data.definitions) || null);
const kpiItem = computed(() => S.modal.kpi || null);
const kpiOwn = computed(() => {
  const d = kpiItem.value && kpiItem.value.definition;
  return d && (d.formula || d.source || d.note) ? d : null;
});
const kpiBase = computed(() => (metaDefs.value && metaDefs.value.kpi) || null);
const def = computed(() => {
  if (kind.value === 'kpi') return kpiOwn.value || kpiBase.value;
  if (kind.value === 'def') return (metaDefs.value && metaDefs.value[key.value]) || null;
  return null;
});
const defError = computed(() => {
  if (kind.value === 'fallback') return '';
  if (S.meta.status === 'error') return S.meta.error || '口径目录请求失败';
  if (!S.meta.data) return '正在读取 /meta 口径目录…';
  if (!def.value) return `口径目录中不存在 "${kind.value === 'kpi' ? 'kpi' : key.value}" 定义`;
  return '';
});
const modalTitle = computed(() => {
  if (kind.value === 'kpi' && kpiItem.value) return `${kpiItem.value.label} · 指标口径`;
  if (kind.value === 'fallback') return '接口回落与异常明细';
  if (def.value && def.value.title) return def.value.title;
  return '口径说明';
});
const modalEyebrow = computed(() => {
  if (kind.value === 'fallback') return 'FALLBACK & ERRORS';
  if (kind.value === 'kpi') return 'KPI DEFINITION';
  return 'DEFINITION & LINEAGE';
});
const dataTime = computed(() => (S.health.data && S.health.data.data && S.health.data.data.data_time) || '—');

function chipsOf(src) {
  if (!src) return [];
  return String(src).split(/[;；]/).map((s) => s.trim()).filter(Boolean);
}
const primaryChips = computed(() => chipsOf(def.value && def.value.source));
const baseChips = computed(() => chipsOf(kpiBase.value && kpiBase.value.source));

const formula = computed(() => (S.supplyFormula.data || null));
const quality = computed(() => (S.quality.data || null));
const forecast = computed(() => (S.forecast.data || null));
const forecastMetrics = computed(() => (forecast.value && forecast.value.metrics) || null);
const mapSnapshot = computed(() => {
  if (key.value !== 'map' || !S.mapData) return null;
  return { ...S.mapData.metric, stats: S.mapData.stats, time: S.mapData.time_label, mode: S.mapData.mode };
});
const weightPct = (w) => `${(Number(w) * 100).toFixed(0)}%`;
const missingRows = computed(() => {
  const q = quality.value;
  if (!q) return [];
  const order = { vehicle: 0, pile: 1, power: 2 };
  return [...(q.missing || [])].sort((a, b) => (order[a.side] ?? 9) - (order[b.side] ?? 9));
});
const recon = computed(() => {
  const q = quality.value;
  if (!q) return null;
  const lv = (q.reconciliation && q.reconciliation.load_vs_pile) || {};
  const sg = (q.reconciliation && q.reconciliation.station_ge_charge) || {};
  const np = (q.reconciliation && q.reconciliation.night_pv) || {};
  return { lv, sg, np };
});
const fallbacks = computed(() => fallbackList.value);
const errors = computed(() => errorList.value);
const fallbackTime = (ts) => { if (!ts) return '—'; const d = new Date(ts); const p = (n) => String(n).padStart(2, '0'); return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`; };

function retryDefinitions() {
  ensureMeta();
  if (key.value === 'supply_demand') ensureSupplyFormula();
  if (key.value === 'quality') ensureQuality();
  if (key.value === 'forecast') ensureForecast();
  if (key.value === 'supply_demand') ensureSupply('potential'); 
}
function onScrim(e) { if (e.target === e.currentTarget) closeModal(); }
</script>

<template>
  <div v-if="S.modal.open" class="modal-scrim" data-testid="modal" role="dialog" aria-modal="true" :aria-label="modalTitle" @click="onScrim">
    <div class="modal-panel" :class="{ 'is-wide': key === 'quality' || kind === 'kpi' }" data-testid="modal-panel">
      <header class="modal-hd">
        <span class="title-mark" :class="{ 'is-info': key === 'map' || key === 'pile_types' || key === 'street_top', 'is-warn': key === 'supply_demand' || key === 'forecast', 'is-bad': key === 'quality' }"></span>
        <div class="mh-txt">
          <div class="mh-eyebrow">{{ modalEyebrow }}</div>
          <h2 class="modal-title" data-testid="modal-title">{{ modalTitle }}</h2>
        </div>
        <div class="spacer"></div>
        <span v-if="kind !== 'fallback'" class="mh-time">数据时间 <b class="mono">{{ dataTime }}</b></span>
        <button class="modal-close" type="button" aria-label="关闭口径说明" data-testid="modal-close" @click="closeModal">×</button>
      </header>

      <div class="modal-body scroll-thin" data-testid="modal-body">
        <!-- fallback / error details -->
        <template v-if="kind === 'fallback'">
          <div class="m-note">接口失败时优先回落到本会话缓存（sessionStorage / 内存 LRU），同一接口按 key 去重计入顶栏「N 个接口回落」；无缓存时对应面板显示错误状态并允许重试。不使用伪造数据填充。</div>
          <section class="m-sec">
            <div class="m-sec-h"><span>回落接口</span><span class="m-count" :class="{ 'is-warn': fallbacks.length }">{{ fallbacks.length }} 个</span></div>
            <div v-if="!fallbacks.length" class="m-empty">当前没有回落接口。点击右上角刷新按钮可重新校验全部接口（失败时若本会话有缓存则回落并计数）。</div>
            <div v-else class="fb-list">
              <div v-for="f in fallbacks" :key="f.key" class="fb-row" data-testid="fallback-row">
                <div class="fb-main"><span class="fb-label">{{ f.label }}</span><span class="fb-path mono">{{ f.path }}</span></div>
                <div class="fb-reason"><span class="fb-reason-t">{{ f.reason }}</span><span class="fb-at mono">回落后端时间 {{ fallbackTime(f.at) }}</span></div>
              </div>
            </div>
          </section>
          <section class="m-sec">
            <div class="m-sec-h"><span>无缓存异常接口</span><span class="m-count" :class="{ 'is-bad': errors.length }">{{ errors.length }} 个</span></div>
            <div v-if="!errors.length" class="m-empty">当前没有无缓存异常。各面板若出现错误状态，会在此列出接口、原因并提供重新加载。</div>
            <div v-else class="fb-list">
              <div v-for="e in errors" :key="e.key" class="fb-row">
                <div class="fb-main"><span class="fb-label">{{ e.label }}</span><span class="fb-path mono">{{ e.path }}</span></div>
                <div class="fb-reason"><span class="fb-reason-t">{{ e.reason }}</span></div>
              </div>
            </div>
          </section>
          <section class="m-sec">
            <div class="m-sec-h"><span>当前数据时间</span></div>
            <div class="m-kv-grid">
              <div class="m-kv"><span>数据时间</span><b class="mono">{{ dataTime }}</b></div>
              <div class="m-kv"><span>更新时间</span><b class="mono">{{ (S.health.data && S.health.data.data && S.health.data.data.updated_at) || '—' }}</b></div>
              <div class="m-kv"><span>链路状态</span><b>{{ (S.health.data && S.health.data.status) || '未知' }}</b></div>
              <div class="m-kv"><span>回落计数</span><b>{{ fallbacks.length }}</b></div>
            </div>
          </section>
          <div class="m-actions"><button class="retry-btn" type="button" @click="refreshAll()">重新校验全部接口</button></div>
        </template>

        <!-- definition unavailable / meta error -->
        <template v-else-if="defError && !def">
          <div class="m-error" data-testid="modal-error">
            <div class="spinner" v-if="!S.meta.data && S.meta.status !== 'error'"></div>
            <svg v-else width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 3.5 21.2 19.5H2.8L12 3.5Z" stroke="#ff6b6b" stroke-width="1.5" stroke-linejoin="round"/><path d="M12 9.2v4.6" stroke="#ff6b6b" stroke-width="1.7" stroke-linecap="round"/><circle cx="12" cy="16.4" r="0.95" fill="#ff6b6b"/></svg>
            <div class="m-error-t">{{ S.meta.status === 'error' ? '口径元数据（/meta）不可用' : defError }}</div>
            <div class="m-error-s">口径、公式与来源表全部来自后端 GET /api/v1/meta（指标口径来自 /kpis 与 /meta）；前端不内置定义文本，不以伪造口径替代。</div>
            <button class="retry-btn" type="button" @click="retryDefinitions()">重新加载口径</button>
          </div>
        </template>

        <template v-else>
          <!-- KPI current value strip -->
          <template v-if="kind === 'kpi' && kpiItem">
            <div class="kpi-strip">
              <div class="ks-val"><span class="ks-v num">{{ kpiParts(kpiItem).value }}</span><span class="ks-u">{{ kpiParts(kpiItem).unit }}</span></div>
              <div class="ks-txt">
                <div class="ks-sub">{{ kpiItem.sub }}</div>
                <div class="ks-meta">数据日期 <span class="mono">{{ S.kpis.data && S.kpis.data.dt }}</span> · KPI 主值取全量口径，副行独立声明正常口径，两者不混用</div>
              </div>
            </div>
          </template>

          <!-- formula -->
          <section v-if="def && def.formula" class="m-sec" data-testid="modal-formula">
            <div class="m-sec-h"><span>计算公式 / 判定规则</span><span class="m-hint">由后端口径注册表返回</span></div>
            <div class="m-formula">{{ def.formula }}</div>
          </section>

          <!-- sources -->
          <section v-if="def && def.source" class="m-sec" data-testid="modal-source">
            <div class="m-sec-h"><span>数据来源表</span><span class="m-hint">真实库表 / HBase 表名</span></div>
            <div class="m-chips">
              <span v-for="s in primaryChips" :key="s" class="m-chip mono">{{ s }}</span>
            </div>
          </section>

          <!-- note -->
          <section v-if="def && def.note" class="m-sec" data-testid="modal-note">
            <div class="m-sec-h"><span>口径说明</span></div>
            <div class="m-note">{{ def.note }}</div>
          </section>

          <!-- KPI general definition (when the item also has its own registered definition) -->
          <template v-if="kind === 'kpi' && kpiOwn && kpiBase">
            <div class="m-divider"><span>通用 KPI 口径（/meta · definitions.kpi）</span></div>
            <section class="m-sec">
              <div class="m-sec-h"><span>通用计算公式</span></div>
              <div class="m-formula">{{ kpiBase.formula }}</div>
            </section>
            <section class="m-sec">
              <div class="m-sec-h"><span>通用数据来源表</span></div>
              <div class="m-chips"><span v-for="s in baseChips" :key="s" class="m-chip mono">{{ s }}</span></div>
            </section>
            <section v-if="kpiBase.note" class="m-sec">
              <div class="m-sec-h"><span>通用口径说明</span></div>
              <div class="m-note">{{ kpiBase.note }}</div>
            </section>
          </template>

          <!-- supply-demand: full scoring formula from /supply-demand/formula -->
          <template v-if="key === 'supply_demand'">
            <div class="m-divider"><span>评分公式与权重 · GET /supply-demand/formula <template v-if="formula">· v{{ formula.version }} · {{ formula.universe }}</template></span></div>
            <div v-if="formula" data-testid="modal-supply-formula">
              <div class="m-score-grid">
                <div class="m-score-card">
                  <div class="msc-head"><span class="msc-name">{{ formula.gap_score.name }}</span><span class="msc-key mono">gap_score</span></div>
                  <div class="m-formula">{{ formula.gap_score.expression }}</div>
                  <div class="m-weights"><span v-for="(w, k) in formula.gap_score.weights" :key="k" class="m-weight"><span class="mono wk">{{ k }}</span><b class="num">{{ weightPct(w) }}</b></span></div>
                  <ul class="m-norm"><li v-for="(v, k) in formula.gap_score.normalization" :key="k"><span class="mono nk">{{ k }}</span><span class="nv mono">{{ v }}</span></li></ul>
                </div>
                <div class="m-score-card">
                  <div class="msc-head"><span class="msc-name">{{ formula.idle_score.name }}</span><span class="msc-key mono">idle_score</span></div>
                  <div class="m-formula">{{ formula.idle_score.expression }}</div>
                  <div class="m-weights"><span v-for="(w, k) in formula.idle_score.weights" :key="k" class="m-weight"><span class="mono wk">{{ k }}</span><b class="num">{{ weightPct(w) }}</b></span></div>
                  <ul class="m-norm"><li v-for="(v, k) in formula.idle_score.normalization" :key="k"><span class="mono nk">{{ k }}</span><span class="nv mono">{{ v }}</span></li></ul>
                </div>
              </div>
              <section class="m-sec">
                <div class="m-sec-h"><span>方向规则</span></div>
                <div class="m-rules">
                  <div v-for="(v, k) in formula.direction_rules" :key="k" class="m-rule"><span class="m-rule-k">{{ k === 'potential' ? '潜在需求 potential' : '设施闲置 idle' }}</span><span class="mono">{{ v }}</span></div>
                </div>
              </section>
              <section v-if="formula.notes && formula.notes.length" class="m-sec">
                <div class="m-sec-h"><span>使用声明</span></div>
                <ul class="m-notes"><li v-for="(n, i) in formula.notes" :key="i">{{ n }}</li></ul>
              </section>
            </div>
            <div v-else-if="S.supplyFormula.status === 'error'" class="m-inline-error">
              <span>评分公式接口加载失败：{{ S.supplyFormula.error || '请求失败' }}</span>
              <button class="retry-btn" type="button" @click="ensureSupplyFormula()">重新加载公式</button>
            </div>
            <div v-else class="m-inline-loading"><span class="spinner is-sm"></span>正在载入 /supply-demand/formula…</div>
          </template>

          <!-- quality: full missingness / outage / reconciliation details -->
          <template v-if="key === 'quality'">
            <div class="m-divider"><span>质量明细 · GET /quality</span></div>
            <div v-if="quality" data-testid="modal-quality-details">
              <div v-if="quality.highlights && quality.highlights.length" class="m-highlights">
                <div v-for="(h, i) in quality.highlights" :key="i" class="m-hl" :class="'tone-' + (h.tone || 'info')"><i class="dot"></i><span>{{ h.text }}</span></div>
              </div>
              <section class="m-sec">
                <div class="m-sec-h"><span>故障窗口</span><span class="m-hint">平台采集故障 · 不插补、不平滑</span></div>
                <div class="m-kv-grid">
                  <div class="m-kv"><span>时段区间</span><b class="mono">slot {{ quality.fault_window.start_slot }}–{{ quality.fault_window.end_slot }}（{{ quality.fault_window.start_time }}–{{ quality.fault_window.end_time }}）</b></div>
                  <div class="m-kv"><span>故障窗口桩侧缺测</span><b class="num">{{ pct(quality.outage.pile_missing_min, 2) }}–{{ pct(quality.outage.pile_missing_max, 2) }}</b></div>
                  <div class="m-kv"><span>故障窗口网侧缺测</span><b class="num">{{ pct(quality.outage.power_missing_min, 2) }}–{{ pct(quality.outage.power_missing_max, 2) }}</b></div>
                  <div class="m-kv"><span>09-07 观测峰值 / 基线条均值</span><b class="num">{{ nInt(quality.outage.peak_0907_kw) }} / {{ nInt(quality.outage.peak_baseline_kw) }} kW</b></div>
                  <div class="m-kv"><span>峰值低估（实测）</span><b class="num is-bad">{{ pct(quality.outage.peak_drop_pct, 2) }}</b></div>
                  <div class="m-kv"><span>基线工作日</span><b class="mono">{{ (quality.outage.baseline_days || []).join(' / ') }}</b></div>
                </div>
              </section>
              <section class="m-sec">
                <div class="m-sec-h"><span>三侧缺测率</span><span class="m-hint">rate = 09-07 全天口径 · normal_rate = 09-04 最近正常工作日口径</span></div>
                <table class="m-table">
                  <thead><tr><th>侧</th><th class="r">09-07 缺测率</th><th class="r">09-04 正常日</th><th class="r">观测 / 应到</th><th>定义</th></tr></thead>
                  <tbody>
                    <tr v-for="m in missingRows" :key="m.side">
                      <td class="m-side">{{ m.label }}</td>
                      <td class="r num is-bad">{{ pct(m.rate, 2) }}</td>
                      <td class="r num">{{ pct(m.normal_rate, 3) }}</td>
                      <td class="r num">{{ nInt(m.observed) }} / {{ nInt(m.expected) }}</td>
                      <td class="m-def">{{ m.definition }}</td>
                    </tr>
                  </tbody>
                </table>
              </section>
              <section v-if="recon" class="m-sec">
                <div class="m-sec-h"><span>三侧对账</span><span class="m-hint">全 7 天按 grid_id + dt + slot 配对</span></div>
                <div class="m-kv-grid">
                  <div class="m-kv"><span>桩侧功率 vs 网侧 charge_load</span><b>配对 <span class="num">{{ nInt(recon.lv.matched_rows) }}</span> / 网侧 <span class="num">{{ nInt(recon.lv.checked_rows) }}</span> 行</b></div>
                  <div class="m-kv"><span>绝对差中位数 / 最大值</span><b class="num">{{ Number(recon.lv.median_abs_diff_kw ?? 0).toFixed(3) }} / {{ Number(recon.lv.max_abs_diff_kw ?? 0).toFixed(2) }} kW</b></div>
                  <div class="m-kv"><span>&gt; 1 kW 失配行数</span><b class="num" :class="{ 'is-bad': recon.lv.mismatch_gt_1kw > 0 }">{{ nInt(recon.lv.mismatch_gt_1kw ?? 0) }} 条</b></div>
                  <div class="m-kv"><span>station_load ≥ charge_load 违例</span><b class="num">{{ nInt(recon.sg.violations ?? 0) }} / {{ nInt(recon.sg.checked_rows ?? 0) }} 行</b></div>
                  <div class="m-kv"><span>夜间光伏（22:00–06:00 pv_gen&gt;0）</span><b class="num">{{ nInt(recon.np.violations ?? 0) }} 条</b></div>
                  <div class="m-kv"><span>口径</span><b class="m-def-inline">{{ recon.np.definition || '—' }}</b></div>
                </div>
              </section>
              <section class="m-sec">
                <div class="m-sec-h"><span>数据来源表（/quality.sources）</span></div>
                <div class="m-chips"><span v-for="s in quality.sources || []" :key="s" class="m-chip mono">{{ s }}</span></div>
              </section>
            </div>
            <div v-else-if="S.quality.status === 'error'" class="m-inline-error">
              <span>质量明细接口加载失败：{{ S.quality.error || '请求失败' }}</span>
              <button class="retry-btn" type="button" @click="ensureQuality()">重新加载质量明细</button>
            </div>
            <div v-else class="m-inline-loading"><span class="spinner is-sm"></span>正在载入 /quality 质量明细…</div>
          </template>

          <!-- forecast: model / baseline / band / metrics -->
          <template v-if="key === 'forecast'">
            <div class="m-divider"><span>模型与评估 · GET /forecast</span></div>
            <div v-if="forecast" data-testid="modal-forecast-details">
              <div class="m-kv-grid">
                <div class="m-kv"><span>模型</span><b>{{ forecast.model.name }}</b></div>
                <div class="m-kv"><span>基线</span><b>{{ forecast.baseline.name }}</b></div>
                <div class="m-kv"><span>误差带</span><b>{{ forecast.band.method }} · RMSE<sub>city</sub> = <span class="num">{{ nInt(forecast.band.rmse_city_kw) }} kW</span></b></div>
                <div class="m-kv"><span>匹配样本</span><b class="num">{{ nInt(forecastMetrics.n_grid_slot) }} 网格×时段 · 基线配对 {{ nInt(forecastMetrics.n_baseline_pairs) }}</b></div>
              </div>
              <section class="m-sec">
                <div class="m-sec-h"><span>模型公式</span></div>
                <div class="m-formula">{{ forecast.model.formula }}</div>
                <div class="m-note" style="margin-top: 7px">{{ forecast.model.description }}</div>
              </section>
              <section class="m-sec">
                <div class="m-sec-h"><span>评估指标（模型 vs 基线，同一批匹配样本）</span></div>
                <div class="m-metric-grid">
                  <div class="m-metric"><span>WAPE</span><b class="num">{{ pct(forecastMetrics.wape, 2) }}</b><i>基线 {{ pct(forecastMetrics.baseline_wape, 2) }}</i></div>
                  <div class="m-metric"><span>MAE</span><b class="num">{{ Number(forecastMetrics.mae_kw).toFixed(2) }} <small>kW</small></b><i>基线 {{ Number(forecastMetrics.baseline_mae_kw).toFixed(2) }} kW</i></div>
                  <div class="m-metric"><span>RMSE</span><b class="num">{{ Number(forecastMetrics.rmse_kw).toFixed(2) }} <small>kW</small></b><i>基线 {{ Number(forecastMetrics.baseline_rmse_kw).toFixed(2) }} kW</i></div>
                  <div class="m-metric"><span>WAPE 改善</span><b class="num is-good">{{ Number(forecastMetrics.wape_improvement_pp).toFixed(2) }} <small>pp</small></b><i>=(基线−模型)×100</i></div>
                </div>
              </section>
              <div class="m-note">{{ forecast.note }}</div>
            </div>
            <div v-else-if="S.forecast.status === 'error'" class="m-inline-error">
              <span>预测接口加载失败：{{ S.forecast.error || '请求失败' }}</span>
              <button class="retry-btn" type="button" @click="ensureForecast()">重新加载预测</button>
            </div>
            <div v-else class="m-inline-loading"><span class="spinner is-sm"></span>正在载入 /forecast 模型与评估…</div>
          </template>

          <!-- map: live legend snapshot -->
          <template v-if="key === 'map' && mapSnapshot">
            <div class="m-divider"><span>当前图例状态（实时读取地图响应）</span></div>
            <div class="m-kv-grid">
              <div class="m-kv"><span>当前指标 / 视图</span><b>{{ mapSnapshot.label }} · {{ mapSnapshot.mode === 'grid' ? '网格散点' : '区划聚合' }} · {{ mapSnapshot.time }}</b></div>
              <div class="m-kv"><span>色域上限 vmax（p99 稳健上限）</span><b class="num">{{ fmtMetric(mapSnapshot.format, mapSnapshot.vmax, mapSnapshot.unit) }}</b></div>
              <div class="m-kv"><span>已着色 / 全域</span><b class="num">{{ nInt(mapSnapshot.stats.colored) }} / {{ nInt(mapSnapshot.stats.universe) }}</b></div>
              <div class="m-kv"><span>零值（有效）/ 无定义（不着色）</span><b class="num">{{ nInt(mapSnapshot.stats.zero) }} / {{ nInt(mapSnapshot.stats.undefined) }}</b></div>
            </div>
          </template>

          <div class="m-footnote">
            <span>口径、公式与来源表均由后端返回（GET /meta、/kpis 及对应业务接口）；前端不内置、不改写口径文本。</span>
            <span class="spacer"></span>
            <span class="mono">/api/v1/meta</span>
          </div>
        </template>
      </div>

      <footer class="modal-ft">
        <span class="mf-status"><i class="dot" :class="(S.health.data && S.health.data.status === 'ok') ? 'ok' : 'warn'"></i>链路 {{ (S.health.data && S.health.data.status) || '未知' }} · 数据时间 <span class="mono">{{ dataTime }}</span></span>
        <span class="spacer"></span>
        <span class="mf-tip">按 <span class="kbd">Esc</span> 或点击遮罩关闭</span>
        <button class="pill-btn" type="button" @click="closeModal">关闭</button>
      </footer>
    </div>
  </div>
</template>

<style scoped>
.modal-scrim { position: absolute; inset: 0; z-index: 100; display: flex; align-items: center; justify-content: center; padding: 28px; background: rgba(3, 7, 15, 0.68); backdrop-filter: blur(3px); }
.modal-panel { width: 760px; max-width: 100%; max-height: 892px; display: flex; flex-direction: column; border-radius: 12px; border: 1px solid rgba(68, 106, 164, 0.78); background: linear-gradient(168deg, #111d35 0%, #0c1629 48%, #091221 100%); box-shadow: 0 30px 90px rgba(0, 0, 0, 0.7), 0 0 0 1px rgba(77, 163, 255, 0.08), inset 0 1px 0 rgba(170, 210, 255, 0.12); overflow: hidden; }
.modal-panel.is-wide { width: 860px; }
.modal-panel::before { content: ''; position: absolute; left: 0; right: 0; top: 0; height: 1px; background: linear-gradient(90deg, transparent, rgba(77, 163, 255, 0.8), rgba(63, 208, 216, 0.5), transparent); }
.modal-hd { flex: none; display: flex; align-items: center; gap: 9px; padding: 15px 18px 12px; border-bottom: 1px solid rgba(46, 64, 100, 0.55); }
.mh-txt { display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.mh-eyebrow { font-family: var(--font-num); font-size: 11px; letter-spacing: 1.4px; color: #6c88b4; line-height: 13px; }
.modal-title { font-size: 18px; font-weight: 600; color: #f4f9ff; letter-spacing: 0.3px; line-height: 25px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.mh-time { font-size: 11px; color: var(--text-3); white-space: nowrap; margin-right: 4px; }
.mh-time b { color: var(--text-2); font-weight: 500; margin-left: 3px; }
.modal-close { width: 28px; height: 28px; flex: none; border-radius: 7px; border: 1px solid var(--line-2); background: rgba(19, 28, 48, 0.7); color: var(--text-2); font-size: 18px; line-height: 1; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; transition: 0.15s; }
.modal-close:hover { color: #fff; border-color: var(--acc); background: rgba(77, 163, 255, 0.16); }
.modal-body { flex: 1 1 auto; min-height: 0; overflow-y: auto; padding: 14px 18px 8px; }
.modal-ft { flex: none; display: flex; align-items: center; gap: 9px; padding: 9px 18px 11px; border-top: 1px solid rgba(46, 64, 100, 0.55); background: rgba(7, 13, 25, 0.5); }
.mf-status { display: inline-flex; align-items: center; gap: 5px; font-size: 11px; color: var(--text-3); white-space: nowrap; }
.mf-status .dot.ok { background: var(--good); box-shadow: 0 0 6px rgba(47, 209, 138, 0.65); }
.mf-status .dot.warn { background: var(--warn); }
.mf-tip { font-size: 11px; color: var(--text-3); white-space: nowrap; }
.m-sec { margin-bottom: 12px; }
.m-sec-h { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; margin-bottom: 5px; font-size: 12px; font-weight: 600; color: #dfeaf9; letter-spacing: 0.2px; }
.m-hint { font-size: 11px; color: var(--text-3); font-weight: 400; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.m-formula { padding: 9px 11px; border-radius: 6px; border: 1px solid rgba(77, 163, 255, 0.24); background: rgba(20, 44, 82, 0.36); font-family: var(--font-num), var(--font-cn); font-size: 13px; line-height: 1.7; color: #e6f1ff; white-space: pre-wrap; word-break: break-word; font-variant-numeric: tabular-nums; }
.m-chips { display: flex; flex-wrap: wrap; gap: 6px; }
.m-chip { display: inline-flex; align-items: center; height: 24px; padding: 0 8px; border-radius: 5px; border: 1px solid rgba(63, 208, 216, 0.26); background: rgba(63, 208, 216, 0.07); color: #b9e9ec; font-size: 12px; letter-spacing: 0.2px; }
.m-note { font-size: 12px; line-height: 1.7; color: #b3c2da; white-space: pre-wrap; }
.m-divider { display: flex; align-items: center; gap: 9px; margin: 15px 0 11px; font-size: 11px; color: #7fa2d2; letter-spacing: 0.4px; white-space: nowrap; overflow: hidden; }
.m-divider::before, .m-divider::after { content: ''; height: 1px; flex: 1; background: linear-gradient(90deg, transparent, rgba(77, 163, 255, 0.45)); }
.m-divider::after { background: linear-gradient(90deg, rgba(77, 163, 255, 0.45), transparent); }
.m-divider span { flex: none; max-width: 86%; overflow: hidden; text-overflow: ellipsis; }
.m-actions { display: flex; gap: 8px; margin: 4px 0 6px; }
.m-error { display: flex; flex-direction: column; align-items: center; gap: 8px; padding: 28px 20px; text-align: center; }
.m-error-t { font-size: 14px; font-weight: 600; color: #ffd0d0; }
.m-error-s { font-size: 12px; color: var(--text-3); line-height: 1.65; max-width: 520px; }
.m-inline-error { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 8px 10px; border-radius: 6px; border: 1px solid rgba(255, 107, 107, 0.32); background: rgba(255, 107, 107, 0.07); font-size: 12px; color: #ffc3c3; margin-bottom: 10px; }
.m-inline-loading { display: flex; align-items: center; gap: 7px; padding: 10px 2px; font-size: 12px; color: var(--text-2); }
.m-empty { padding: 14px 12px; border-radius: 6px; border: 1px dashed rgba(58, 84, 122, 0.7); font-size: 12px; color: var(--text-3); line-height: 1.65; }

/* KPI current value strip */
.kpi-strip { display: flex; align-items: center; gap: 14px; padding: 10px 12px; margin-bottom: 13px; border-radius: 8px; border: 1px solid rgba(63, 208, 216, 0.22); background: linear-gradient(90deg, rgba(22, 48, 86, 0.55), rgba(12, 24, 46, 0.45)); }
.ks-val { display: flex; align-items: baseline; gap: 6px; flex: none; padding-right: 14px; border-right: 1px solid rgba(46, 64, 100, 0.6); min-width: 140px; }
.ks-v { font-size: 30px; font-weight: 700; color: #f4f9ff; letter-spacing: 0.3px; line-height: 34px; }
.ks-u { font-size: 12px; color: var(--text-3); }
.ks-txt { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.ks-sub { font-size: 13px; color: #dfeaf9; font-weight: 500; }
.ks-meta { font-size: 11px; color: var(--text-3); line-height: 1.5; }

/* scoring cards */
.m-score-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 12px; }
.m-score-card { border-radius: 8px; border: 1px solid rgba(52, 82, 126, 0.5); background: rgba(10, 20, 38, 0.62); padding: 10px 11px; min-width: 0; }
.msc-head { display: flex; align-items: baseline; justify-content: space-between; margin-bottom: 6px; }
.msc-name { font-size: 13px; font-weight: 600; color: #f0f6ff; }
.msc-key { font-size: 11px; color: var(--text-3); }
.m-score-card .m-formula { font-size: 12px; line-height: 1.65; padding: 7px 9px; white-space: normal; }
.m-weights { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 7px; }
.m-weight { display: inline-flex; align-items: baseline; gap: 5px; padding: 2px 6px; border-radius: 4px; background: rgba(255, 180, 84, 0.09); border: 1px solid rgba(255, 180, 84, 0.24); }
.m-weight .wk { font-size: 11px; color: #c9d6ea; }
.m-weight b { font-size: 12px; color: #ffd28c; }
.m-norm { margin: 8px 0 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 5px; }
.m-norm li { display: flex; flex-direction: column; gap: 1px; }
.m-norm .nk { font-size: 11px; color: #8fb8e8; }
.m-norm .nv { font-size: 11px; color: #aab9d0; line-height: 1.55; word-break: break-word; }
.m-rules { display: flex; flex-direction: column; gap: 5px; }
.m-rule { display: flex; gap: 9px; align-items: baseline; font-size: 12px; }
.m-rule-k { flex: none; width: 132px; color: #b9dcff; font-size: 12px; }
.m-rule .mono { font-size: 12px; color: #c6d3e8; line-height: 1.6; }
.m-notes { padding-left: 16px; list-style: disc; display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: #b3c2da; line-height: 1.65; }

/* highlights & tables */
.m-highlights { display: flex; flex-direction: column; gap: 5px; margin-bottom: 12px; }
.m-hl { display: flex; align-items: flex-start; gap: 6px; padding: 6px 9px; border-radius: 6px; font-size: 12px; line-height: 1.6; border: 1px solid transparent; }
.m-hl .dot { margin-top: 5px; }
.m-hl.tone-bad { background: rgba(255, 107, 107, 0.07); border-color: rgba(255, 107, 107, 0.28); color: #ffd0d0; }
.m-hl.tone-bad .dot { background: var(--bad); }
.m-hl.tone-info { background: rgba(63, 208, 216, 0.06); border-color: rgba(63, 208, 216, 0.22); color: #bfe9ec; }
.m-hl.tone-info .dot { background: var(--info); }
.m-hl.tone-warn { background: rgba(255, 180, 84, 0.07); border-color: rgba(255, 180, 84, 0.26); color: #f1d6ae; }
.m-hl.tone-warn .dot { background: var(--warn); }
.m-kv-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px 12px; }
.m-kv { display: flex; flex-direction: column; gap: 2px; padding: 6px 8px; border-radius: 5px; background: rgba(10, 19, 36, 0.55); border: 1px solid rgba(38, 56, 86, 0.5); min-width: 0; }
.m-kv span { font-size: 11px; color: var(--text-3); }
.m-kv b { font-size: 12px; color: #e8f0fb; font-weight: 500; word-break: break-word; line-height: 1.5; }
.m-kv b.is-bad { color: #ffb3b3; }
.m-kv b.is-good { color: #7ae6b8; }
.m-def-inline { font-weight: 400 !important; color: #aab9d0 !important; }
.m-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.m-table th { text-align: left; font-size: 11px; font-weight: 500; color: var(--text-3); padding: 5px 8px; border-bottom: 1px solid rgba(46, 64, 100, 0.6); white-space: nowrap; }
.m-table td { padding: 6px 8px; border-bottom: 1px solid rgba(30, 44, 70, 0.55); color: #dbe6f5; vertical-align: top; }
.m-table .r { text-align: right; white-space: nowrap; }
.m-table .m-side { font-weight: 600; color: #f0f6ff; white-space: nowrap; }
.m-table td.is-bad { color: #ffb3b3; }
.m-table .m-def { color: #93a3c0; font-size: 11px; line-height: 1.55; }
.m-metric-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 7px; }
.m-metric { padding: 7px 9px; border-radius: 6px; background: rgba(10, 19, 36, 0.6); border: 1px solid rgba(38, 56, 86, 0.55); display: flex; flex-direction: column; gap: 1px; }
.m-metric span { font-size: 11px; color: var(--text-3); }
.m-metric b { font-size: 16px; font-weight: 600; color: #f2f8ff; }
.m-metric b small { font-size: 11px; font-weight: 400; color: var(--text-3); }
.m-metric b.is-good { color: #7ae6b8; }
.m-metric i { font-style: normal; font-size: 11px; color: var(--text-3); }
.m-footnote { display: flex; align-items: center; gap: 8px; margin: 10px 0 4px; padding-top: 8px; border-top: 1px dashed rgba(46, 64, 100, 0.6); font-size: 11px; color: var(--text-3); line-height: 1.55; }
.fb-list { display: flex; flex-direction: column; gap: 5px; }
.fb-row { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 7px 9px; border-radius: 6px; background: rgba(10, 19, 36, 0.55); border: 1px solid rgba(38, 56, 86, 0.5); }
.fb-main { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.fb-label { font-size: 12px; color: #edf4ff; font-weight: 500; }
.fb-path { font-size: 11px; color: var(--text-3); }
.fb-reason { display: flex; flex-direction: column; align-items: flex-end; gap: 2px; flex: none; text-align: right; }
.fb-reason-t { font-size: 11px; color: #ffcf9a; }
.fb-at { font-size: 11px; color: var(--text-3); }
.m-count { font-size: 11px; font-weight: 500; padding: 1px 6px; border-radius: 8px; background: rgba(47, 209, 138, 0.12); color: #7ae6b8; }
.m-count.is-warn { background: rgba(255, 180, 84, 0.14); color: #ffd28c; }
.m-count.is-bad { background: rgba(255, 107, 107, 0.14); color: #ffb3b3; }
</style>
