// Single sequential intensity palette (design spec §3.4) + categorical / semantic tokens.
export const PALETTE = ['#12284a', '#1b4f8a', '#1f86b8', '#35b5a8', '#8fd16a', '#f2d24a', '#f59a3c', '#e8503a', '#b01c2c'];
export const CAT = ['#4da3ff', '#2fd18a', '#ffb454', '#ff6b6b', '#b18cff', '#3fd0d8', '#f78fb3', '#8fa0bd'];
export const SEM = { acc: '#4da3ff', good: '#2fd18a', warn: '#ffb454', bad: '#ff6b6b', info: '#3fd0d8' };
export const GROUP_COLOR = { ac: CAT[0], dc: CAT[1], v2g: CAT[4], unlimited: CAT[2] };
export const STATUS_COLOR = { 正常: SEM.good, 检修: SEM.warn, 离线: '#6b7f9f', 故障: SEM.bad };

const rgb = (hex) => {
  const h = hex.replace('#', '');
  return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
};
const RGB = PALETTE.map(rgb);

/** Interpolate the sequential palette in sRGB at t∈[0,1] (must match ECharts visualMap linear inRange). */
export function paletteColor(t) {
  const x = Math.max(0, Math.min(1, Number.isFinite(t) ? t : 0));
  const pos = x * (RGB.length - 1);
  const i = Math.floor(pos);
  const f = pos - i;
  const a = RGB[i];
  const b = RGB[Math.min(RGB.length - 1, i + 1)];
  const c = [0, 1, 2].map((k) => Math.round(a[k] + (b[k] - a[k]) * f));
  return `rgb(${c[0]},${c[1]},${c[2]})`;
}

export const PALETTE_CSS = `linear-gradient(90deg, ${PALETTE.join(', ')})`;
