# 前端交付说明（最终状态 · 2026-12-24 16:15 +08:00）

> 详细设计、口径、测试项与已知限制见 [README.md](./README.md)。

## 交付物

| 项 | 位置 | 状态 |
|---|---|---|
| 生产构建 | `frontend/dist/`（5 文件：`index.html` + `index-BItMG7zD.js` + `index-CnoCWqlO.css` + `vue-CeSP78cX.js` + `echarts-BZGC1G0S.js`） | ✅ 已部署到 `:18000` 静态目录，实测哈希与本地一致 |
| 源码 | `frontend/src/**`（Vue 3.5.48 + Vite 7.3.8 + ECharts 5.6.0，版本精确锁定） | ✅ |
| 开发夹具 | `frontend/dev/mock-data.mjs` / `mock-api.mjs`（仅 Node 侧；不进 dist） | ✅ |
| 自动化 E2E | `frontend/tests/e2e.mjs`（Playwright + 系统 Edge，124 项断言） | ✅ mock：**124 passed / 0 failed** |
| mock 测试产物 | `tests/.artifacts/report.json`、`tests/.artifacts/e2e-mock.log` | ✅ |
| 截图 | `frontend/screenshots/`（3 档总览 + 11 张交互/弹窗/回落/错误态） | ✅ |
| 真实链路「数据未就绪」证据 | `screenshots/live-data-not-ready.png`、`tests/.artifacts/live-data-not-ready.log` | ✅ 0 空白面板、布局不破 |
| 真实数据 E2E | `tests/.artifacts/live/report.json` + `screenshots/live/` | ⏳ 待 lead 完成 MySQL/HBase 装载（截至 16:11 数据接口仍 503：`Table 'cpw_app.ads_*' doesn't exist`） |

## 最终 dist 哈希（15:49:33 构建；部署后未再改 dist）

```
dist/index.html                  900 B    sha256 c7e082ac8c058c17…
dist/assets/index-BItMG7zD.js    210085 B sha256 e13768ea7b19ca86…
dist/assets/index-CnoCWqlO.css   59130 B  sha256 9f3757de4406393b…
dist/assets/vue-CeSP78cX.js      66429 B  sha256 b445d3c60a1c16de…
dist/assets/echarts-BZGC1G0S.js  1035356 B sha256 1e1bb0ef0bb5cee9…
combined sha256 36e8e68b904b16e5f1e532176079152fd741b26bf1d10b03096140f96aa4bf7f
```

`:18000` 实测：`/` 200（900B, c7e082ac…），4 个 assets 200 且哈希逐一相同。

## 自动化验收结果（mock；dist `index-BItMG7zD.js`；headless Edge）

**124 passed / 0 failed**，覆盖：

- **三档分辨率** 1920×1080 / 1366×768 / 2560×1440：`scrollWidth×scrollHeight == viewport`；舞台等比缩放（1366→1365.33×768、2560→2560×1440）；全部面板/浮层无内部裁切；无 <11px 文本；0 console error / warning；0 回落；全部请求同源（无 CDN / 瓦片 / 外链字体）。
- **地图**：28,110 散点 + 5 指标；`load_rate` 5,000 着色 / 23,110 无定义不入 points；区划 choropleth 16 区同色带；滚动缩放后切指标（网格 & 区划）、切时段、rank 高亮前后 zoom/center 一致；模式切换 notMerge 重建；复位视图还原 zoom=1。
- **联动**：散点→`/grids/{id}` 详情（含 HBase 核验/来源）；区划点击黄浦→区详情 + Top10 过滤 10 条 + 曲线切区 + 选中描边；街道行→曲线切街道 + drill 注记 + 返回区级；rank 普陀→高亮 + Top10 过滤 + 曲线切区 + 保留缩放；供需潜在/闲置行→网格模式 + slot 0 + 网格详情 + 城市曲线；清除选择回全市。
- **时间轴/播放**：slot 72/73 帧、vmax 固定、游标 markLine、故障 markArea、回快照；正常播放 1→2→3→4 顺序、应用间隔 802/801/805ms、等待期间不推进；人为延迟 1350ms 帧时仍 1→2→3 且等待态保持旧 slot、不跳帧不堆帧；暂停后 slot 不变。
- **口径弹窗**：8 张 KPI 卡（指标级 + 通用 KPI 口径）、10 个面板 `?`；公式/来源表/note 全部与运行时 API 原文一致（期望值从 `/meta`、`/kpis`、`/supply-demand/formula`、`/quality`、`/forecast` 动态推导）；供需弹窗含两条公式、权重百分比、归一化原文、方向规则、notes；质量弹窗含三侧缺测表、故障窗口、outage、对账（配对 3,106,482 / 网侧 18,555,489 行，不混淆）、来源；预测弹窗含模型/基线/误差带/指标/声明；Esc/遮罩/× 关闭。
- **回落与错误隔离**：刷新时 `/trends/daily` 失败→回落到 session 缓存、周图仍 7 柱、徽标「N 个接口回落」+ 明细弹窗（接口/原因/时间）、恢复后徽标清除；注入 `/kpis`、`/pile-types`、`/map/grid` 失败→对应面板/地图显示错误态与重试，其余面板正常，重试恢复且无 console error。
- **性能（headless 软件 Canvas，mock 本地 API）**：核心就绪 0.82–1.06s；全部就绪 1.15–1.55s；首次 28k setOption ≈0.75s、复切 ≈0.5s；5k 播放帧预热后 ≈72ms；指标/时段切换 <1s。**28k 单帧 <100ms 目标在 headless 下未达成**（约 0.5s），已在 README §8 如实说明。

## 首轮 12 个失败项的定位

**真实修复**：① 区划分时视图头部缺「分时」→ `viewSub` 补上；② mock 闲置榜前 5 因 `low_utilization`/`low_traffic` 同时饱和全部 100.0 → 给有桩网格加交通底噪 + 得分保留 2 位（潜在 62.53/62.47/61.95/61.35/61.14；闲置 99.29/99.26/99.22/99.07/99.01），前端 `fmtScore` 兼容 1–2 位；③ KPI 卡伪元素与地图图例 nowrap 造成 `scrollWidth` 溢出 → 消除。

**测试假设修正（非产品缺陷）**：canvas 为 5 个（地图 2 层 + 3 图，chart 实例仍 4 个）；`geo.regions` 始终列出 16 区 → 改为断言自定义高亮描边；intraday 定义本身含公式/来源（正文没有字面 “96”）；回落原因被 api 层统一包装为「网络异常或接口不可达」；播放首帧采样被首次渲染阻塞 → 增加应用内 `playTrace` 在应用时刻打点；地图样例行点击坐标改走 `mapZoom→convertToPixel` 调试钩子。

## 真实数据联调（交接）

数据表就绪后执行：

```powershell
cd F:\bd\frontend
$env:DASH_URL='http://127.0.0.1:18000/'; $env:RUN_TAG='live'; node tests/e2e.mjs
# 产物：tests/.artifacts/live/report.json、screenshots/live/*.png
```

或使用本机反代（不改部署机静态目录）：`$env:API_UPSTREAM='http://127.0.0.1:18000'; $env:PORT='4180'; node dev/mock-api.mjs`，再 `DASH_URL=http://127.0.0.1:4180/ RUN_TAG=live node tests/e2e.mjs`。

E2E 的数据相关期望已全部改为运行时从 API 取值（质量 18.24–18.62% / 16.78–17.02% / 15.57% 与对账行数、地图 vmax/零值/无定义、桩型 tooltip 占比、定义标题/公式/来源/note、预测 metrics/chips、回落计数等），mock 与真实后端均可直接跑。若真实数据出现下列情况，测试会如实报出（属数据/后端口径而非前端缺陷）：供需 Top5 得分在 1 位小数下并列；黄浦区街道数不等于 10；某区无桩（界面已有 0/无定义渲染）；HBase 不可用（界面显示 `unavailable`，已放宽为契约允许的三种状态）；个别接口超过 6s / 4000ms。

## 截图清单（mock，1920×1080 基准）

`01-overview-1920x1080.png`、`01-overview-1366x768.png`、`01-overview-2560x1440.png`、`02-grid-detail.png`、`03-district-huangpu.png`、`04-street-drilldown.png`、`05-rank-linked.png`、`06-supply-idle.png`、`07-slot72-grid.png`、`08-slot73-district.png`、`09-playback.png`、`10-modal-supply-formula.png`、`11-modal-quality.png`、`12-fallback.png`、`13-error-states.png`、`live-data-not-ready.png`（真实 :18000，数据未就绪错误态）。

## 未决 / 需 lead 侧完成

- MySQL/HBase 表装载 → 真实数据 API 200 → 复跑 live E2E 并生成 `tests/.artifacts/live/report.json`、`screenshots/live/`（前端侧命令已就绪；截至 16:11 仍 503）。
- 真实 `meta.definitions` 文案若与契约示例差异较大：弹窗仍原样展示后端文本；E2E 已按 API 动态断言，无需前端改动。
- 真实大屏/常规 GPU 下的 28k 渲染耗时未实测；headless 数据见上。
