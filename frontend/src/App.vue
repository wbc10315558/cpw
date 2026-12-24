<script setup>
import { onMounted, onBeforeUnmount, ref } from 'vue';
import { S, boot, closeModal, hideTip } from './store/dashboard';
import TopBar from './components/TopBar.vue';
import KpiStrip from './components/KpiStrip.vue';
import DistrictRank from './components/DistrictRank.vue';
import PileTypes from './components/PileTypes.vue';
import SupplyStructure from './components/SupplyStructure.vue';
import SpaceMap from './components/SpaceMap.vue';
import StreetTop from './components/StreetTop.vue';
import SupplyDemand from './components/SupplyDemand.vue';
import QualityPanel from './components/QualityPanel.vue';
import TimelineBar from './components/TimelineBar.vue';
import IntradayChart from './components/IntradayChart.vue';
import WeeklyChart from './components/WeeklyChart.vue';
import ForecastChart from './components/ForecastChart.vue';
import InfoModal from './components/InfoModal.vue';
import FloatingTip from './components/FloatingTip.vue';

const stageEl = ref(null);

function applyScale() {
  const w = window.innerWidth;
  const h = window.innerHeight;
  const scale = Math.min(w / 1920, h / 1080);
  const left = (w - 1920 * scale) / 2;
  const top = (h - 1080 * scale) / 2;
  S.view.scale = scale;
  S.view.left = left;
  S.view.top = top;
  if (stageEl.value) {
    stageEl.value.style.transform = `scale(${scale})`;
    stageEl.value.style.left = `${left}px`;
    stageEl.value.style.top = `${top}px`;
  }
}
function onKey(e) {
  if (e.key === 'Escape') { closeModal(); hideTip(); }
}
function onResize() { applyScale(); }

onMounted(() => {
  applyScale();
  window.addEventListener('resize', onResize);
  window.addEventListener('keydown', onKey);
  boot();
});
onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize);
  window.removeEventListener('keydown', onKey);
});
</script>

<template>
  <div id="app">
    <div id="stage" ref="stageEl" data-testid="stage">
      <div class="stage-deco" aria-hidden="true"></div>
      <TopBar />
      <KpiStrip />
      <div class="left-col">
        <DistrictRank />
        <PileTypes />
        <SupplyStructure />
      </div>
      <div class="map-col"><SpaceMap /></div>
      <div class="right-col">
        <StreetTop />
        <SupplyDemand />
        <QualityPanel />
      </div>
      <div class="bottom">
        <TimelineBar />
        <div class="bottom-charts">
          <IntradayChart />
          <WeeklyChart />
          <ForecastChart />
        </div>
      </div>
      <InfoModal />
      <FloatingTip />
    </div>
  </div>
</template>

<style scoped>
.bottom-charts { flex: 1 1 auto; min-height: 0; display: grid; grid-template-columns: 1.42fr 0.98fr 1.1fr; gap: 10px; }
.bottom-charts > :deep(.panel) { min-height: 0; height: 100%; }
</style>
