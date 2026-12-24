# CPW 上海市车桩网充电服务运行监测大屏 · 前端

> Vue 3 + Vite + ECharts 5 · 固定 1920×1080 一屏 · 所有数据来自相对 `/api/v1`，生产包不含任何业务数据。
> 口径、公式、来源表名全部由后端返回（`/meta`、`/kpis`、`/supply-demand/formula`、`/quality`、`/forecast`），前端不内置、不改写。

## 1. 启动与构建

```powershell
cd F:\bd\frontend
npm install                # 依赖已精确锁定（package.json 无 ^ / ~）
npm run build              # 产出 dist/（index.html + 4 个本地 assets；无 CDN / 外链字体 / 在线瓦片）
```

依赖（精确版本）：`vue 3.5.48`、`echarts 5.6.0`、`vite 7.3.8`、`@vitejs/plugin-vue 6.1.2`、`playwright-core 1.66.1`（仅测试，使用系统 Edge，不下载浏览器）。

### 本地开发 / 联调

| 场景 | 命令 | 说明 |
|---|---|---|
| 前端 + 契约 mock API | `npm run dev` | http://127.0.0.1:5173 ；Vite middleware 提供 `/api/v1/*`（`dev/mock-api.mjs`），只用于开发 |
| 前端 + 真实后端（代理） | `$env:VITE_LIVE='1'; $env:VITE_API_TARGET='http://127.0.0.1:18000'; npm run dev` | Vite 把 `/api` 代理到真实后端 |
| 生产 dist + 契约 mock | `npm run serve:mock` | http://127.0.0.1:4173 ；直接托管 `dist/` 并在同源提供 mock `/api/v1` |
| 生产 dist + 真实后端（本机反代） | `$env:API_UPSTREAM='http://127.0.0.1:18000'; $env:PORT='4180'; npm run serve:mock` | 静态文件 + `/api/v1` 反向代理到真实后端；便于不依赖部署机静态目录做 E2E |
| 部署 | 把 `dist/` 5 个文件放到后端静态目录（`/data/cpw/web/static`），与 API 同源即可 | 生产构建里 API 基址恒为相对 `/api/v1` |

**生产包不包含 mock**：`src/` 不 import 任何 `dev/` 文件；`dev/mock-data.mjs`、`dev/mock-api.mjs`、`dev/streets_polys.json` 只在 Node 侧（Vite dev middleware / 独立静态服务器）运行。E2E 会扫描 `dist` 的 JS/CSS 确认无探针数值、无 `getDataset`/`mock-api`、无 `127.0.0.1:18000|4173`。

## 2. 目录

```
frontend/
  index.html  vite.config.js  package.json  package-lock.json
  src/
    main.js  App.vue
    assets/shanghai-districts.geojson     # 16 区 GCJ-02 边界（来自 cpw/00-数据构造，本地打包）
    styles/tokens.css  styles/base.css    # 设计 token + 固定舞台/面板/状态样式
    lib/api.js                            # 6s 超时、4s 地图帧、sessionStorage + 内存 LRU、回落计数
    lib/format.js  lib/palette.js  lib/catalog.js
    store/dashboard.js                    # 加载编排、地图帧、播放预取、三级联动、弹窗、刷新
    composables/useEChart.js              # 一次 init / setOption 更新 / ResizeObserver / dispose
    components/                           # TopBar KpiStrip DistrictRank PileTypes SupplyStructure
                                          # SpaceMap StreetTop SupplyDemand QualityPanel
                                          # TimelineBar IntradayChart WeeklyChart ForecastChart
                                          # PanelFrame PanelState InfoModal FloatingTip
  dev/mock-data.mjs  dev/mock-api.mjs     # 仅开发：契约同构的确定性上海数据 + HTTP 服务
  tests/e2e.mjs                           # Playwright（系统 Edge）全量验收：126 项断言
  tests/.artifacts/report.json  tests/.artifacts/live/{report.json,e2e.log}
  screenshots/                            # mock 夹具截图（screenshots/live/ 为真实后端截图）
```

## 3. 版式与视觉规范

- 固定舞台 `#stage` 1920×1080，`transform: scale(min(innerWidth/1920, innerHeight/1080))`、`transform-origin: 0 0`，并在视口内居中（left/top 偏移）；`html/body/#app/#stage` 全部 `overflow:hidden`，**不重排**。
- 五区骨架（`grid-template-columns: 400px minmax(0,1fr) 400px; grid-template-rows: 56px 88px minmax(0,1fr) 200px; gap: 10px; padding: 10px`）：顶栏 56 / KPI 88 / 主体 686 / 底部 200；底部 = 时间轴 34 + 3 图 158。
- 左栏 `1.35fr 0.85fr 0.88fr`：16 区排名（16 行全显示）/ 桩型结构 / 供给侧结构。
- 右栏 `1.08fr 1.39fr 0.78fr`：街道 Top10 / 供需匹配 / 数据质量与口径。
- 地图区 1080×686：ECharts geo（上海 16 区，离线 GeoJSON，GCJ-02）铺满左侧；工具浮层左上、详情浮层右上（280px）、图例浮层右下（280px），不遮挡中心城区。支持滚轮缩放 / 拖拽平移 / 复位视图。
- 颜色：`tokens.css` 与设计规范一致（`--bg-0..3`、三级文字、语义色 `acc/good/warn/bad/info`、8 类分类色）。**全屏唯一顺序色带** `#12284a → … → #b01c2c`（`lib/palette.js`），只表达强度；地图散点 `visualMap`、区划 choropleth、图例、周/预测等均复用同一语义。排名前 3 用同一强调色相递减不透明度（1 / .78 / .56），其余中性 `#2b3d5e`，无彩虹。
- 字体：中文 `PingFang SC / Microsoft YaHei`，数字 `Bahnschrift / DIN Alternate / Consolas` + `font-variant-numeric: tabular-nums`；全屏最小字号 11px（E2E 遍历 DOM 校验）。数值统一经 `lib/format.js`，不出现裸浮点；比率保留 2–4 位小数。
- 供给侧结构：运营商 6 家 = 分类色（无序）；投运年份 8 年 = **同色系明度阶梯**（有序变量，不用分类色）；桩状态 = 固定语义色（正常 good / 检修 warn / 离线 钢蓝 / 故障 bad）；三条均为等宽 100% 堆叠条 + 极差标注，不夸大差异。
- 桩型结构：4 组分类色（ac 蓝 / dc 绿 / v2g 紫 / 不限档 琥珀），数量/容量两条 100% 堆叠条按额定功率档排序；12 个底层分段均可悬停（全局浮层列出类型、额定功率、桩数、数量占比、容量、容量占比）；`ac`、`dc_480` callout 使用 API 的 `callouts` 与 `items`。

## 4. 数据加载、缓存、回落、状态

- **API 基址**：`/api/v1`（`lib/api.js` 常量；无环境变量硬编码）。
- **超时**：普通接口 `AbortController` 6000ms；地图/播放帧 4000ms。超时错误文案“请求超时（Nms）”。
- **缓存**：成功响应写入内存 LRU（26 条）。`cache:'session'` 的小响应（≤170KB）同时写入 `sessionStorage`（key 前缀 `cpw.dash.v1:`）；地图帧 / 大响应仅驻留内存 LRU，避免撑爆 quota（96 帧 × ~160KB 会超过 5MB）。同会话再次进入为 cache-first；点击刷新（右上角 ↻）以 `fresh:true` 重新校验全部已加载接口。
- **回落**：`fresh` 请求失败且内存/session 有旧值 → 返回旧值、`apiStatus.fallbacks[key]` 计数，顶栏出现「N 个接口回落」徽标（可点击查看接口、路径、原因、回落后端时间）；下次刷新成功即清除。无缓存失败 → 该面板进入错误状态并给「重新加载」，**不阻塞其他面板、不白屏、不用假数据填充**。
- **首屏核心优先**：`/health`、`/meta`、`/kpis`、`/map/grid?slot=0`、`/districts/ranking` 先并行；`booted` 后其余（桩型、供给侧、7 日、质量、预测、公式、城市 96 点、街道 Top10、供需两方向、分时帧 1 预取、其余排名/街道指标）后台并行。mock 下 core ready ≈ 0.8–1.1s、全部 ready ≈ 1.15–1.55s（headless Edge，见 report）。
- **每面板状态**：加载（spinner/骨架，写清正在载入哪个数据）、空（说明缺哪个接口/范围，不伪造）、错误（原因 + 重试）、回落（旧数据 + 顶栏计数）。KPI 条、地图、各面板、三张图、详情浮层、弹窗内公式/质量/预测明细均有对应状态。
- **数据时间**：顶栏数据时间 / 更新时间 / 数据范围全部来自 `/health.data`；`updated_at` 按 ISO 原文的 +08:00 墙钟显示，不转换为浏览器时区、不使用当前时间。各详情/弹窗展示对应接口的 `data_time`/`dt`。
- **无外部请求**：E2E 断言所有请求同源；无 CDN、无在线字体、无瓦片。

## 5. 地图实现（核心）

- 散点：`series.type='scatter'` + `coordinateSystem:'geo'`，`data` 为 `[lon, lat, t, raw, grid_id]`（与契约 `points` 完全一致），28,110 个全天点 / ≈4.1k 分时点；`large:false`（否则 `visualMap.dimension=2` 失效，设计规范明确的坑）、`progressive:0`、`animation:false`。`symbolSize:2.6`。
- 颜色：`visualMap` 连续映射 `dimension:2`，`min:0,max:1`，`inRange.color` = 唯一顺序色带；后端 `t=sqrt(min(raw,vmax)/vmax)`。自定义图例用同一色带、5 个刻度按 `vmax·t²` 反算回原量纲、标注 `p99` 上限；`色域上限=p99(vmax)` 超出钳至最深色；`t=0`（0 值）落在最低色阶 `#12284a`，面积可见；“无定义”不入 `points`、不参与着色，图例显示着色/全域/零值/无定义数量。
- 模式：网格散点 ↔ 区划聚合。区划模式用**独立的 map series**（自带 geo 坐标系）画 16 区 choropleth；每区 `itemStyle.areaColor = paletteColor(t)`，选中区白色描边 + 阴影；不渲染任何网格多边形。模式切换 `notMerge:true` 重建（预期重置缩放）。
- **保留缩放**：同模式内切指标 / 切时段 / 播放 / 下拉/点击区高亮 均只 `setOption({series})`（网格模式额外只读回写当前 `geo.zoom/center` 再高亮），不重建 geo；区划模式合并时读取实时 series `zoom/center` 显式回写。E2E 实测：网格模式缩放 1.4641 后切 `load_rate`、再切回 `energy`，zoom/center 完全一致；区划模式缩放后切指标一致；时段 72、73 一致；rank 高亮与清除高亮后 zoom 一致。`复位视图` 才显式重置 zoom/center。
- 时间轴：`slot 0` 全天快照（28,110 网格、5 个日指标）/ `slot 1..96` 分时（5,000 有桩网格、`charge_load/load_rate/traffic` 3 个瞬时指标）；`vmax` 后端按全 96 帧固定，前端图例刻度不随帧变化（E2E 校验 72→73 不变）。故障窗口 69–80 以红色描在时间轴轨道上（来自 `/meta.fault_window`）；回到快照即回 slot 0 与日指标。`dt` 不显式传，由后端默认最新日（`2026-09-07`）。
- 播放：800ms/帧；进入下一帧前先查内存 LRU `apiPeek`，未就绪则 `await` 该帧并显示等待态，**slot 不推进、不跳帧、不堆帧**；应用后立刻预取下一帧（到 96 回绕 1）。E2E 用「slot≥2 的帧人为延迟 1350ms」验证：应用时刻间隔 ≈1350ms，UI 等待态期间保持在旧 slot，序列严格 1,2,3；正常 mock 下 cadence 800/801/805ms。当前帧时点在底部 96 点曲线用 `markLine` 游标标注（x=slot−1；slot 0 隐藏）；故障窗口用 `markArea` 标出且不插补。
- 点击：散点 → `/grids/{id}` 详情（区/街道、桩数、站数、容量、负载率、日电量、日均功率、日均车流、日均充电车次、车桩比、桩型数、缺口分/闲置分与排名、HBase `cpw:grid_latest` 状态、来源表、数据时间、口径入口）；choropleth → 选中区 → `/districts/{name}` 详情 + 右栏 Top10 过滤该区 + 底部曲线切区 + 地图高亮；rank 行同样联动（网格模式下用 `geo.regions` 高亮，保留缩放）；街道行 → 底部曲线切街道（HBase/MySQL 同构接口），保留 Top10 当前范围并高亮行、详情显示“已下钻街道 / 返回区级曲线”；供需行 → 暂停播放、切回网格模式 + slot 0 + 选中该网格 + 打开详情 + Top10/曲线回全市；详情 × / 返回全市清除选择与高亮。404/失败在详情浮层内显示“未找到/加载失败 + 重试”，不显示空白。

## 6. 面板与口径

- **KPI 8 张**（`/kpis` 固定顺序）：`display` 优先、`unit` 不与 display 重复拼接；`tone=warn` 仅日均负载率（琥珀描边+数值）；主值全量口径，副行声明正常口径（E2E 校验 8 张卡、`全量`+`正常`、数据时间）。点击任意卡片 → 指标级 `definition`（公式/来源表/说明）+ 通用 `definitions.kpi`；后端未返回指标级明细时自动回落到 `/meta.definitions.kpi` 并注明。
- **16 区排名**：5 指标切换（`/districts/ranking`）；16 行全显；top3 同色相递减；选中态；行点击联动；脚注“郊区 5 区：桩 9.6% · 充电量 0.42%”严格取 `summary.suburban_pile_share` 与 `summary.suburban_energy_share`（**不交换**，见 lead 实测口径）。
- **桩型结构**：见 §3；悬停 12 类明细；ac / dc_480 两个 callout 取 API。
- **供给侧结构**：见 §3；悬停每个分段显示项名/桩数/份额；极差与 min–max 取 `summary`（缺失时由 items 计算兜底）。
- **街道 Top10**：4 指标；区筛选（点击区排名/区划后仅看该区，scope pill 可 × 返回全市）；点击下钻曲线；空/错/加载态；foot 显示 `total`（全市 226 / 该区街道数）。
- **供需匹配**：潜在需求 / 设施闲置两方向并排（切换会按需加载并缓存）；callout 直接用后端 `callout`（不写死结论）；短公式条 + 点击 `?`/公式/「评分口径 ›」→ 口径弹窗（`/meta.definitions.supply_demand` + 完整 `/supply-demand/formula`：两条 expression、权重百分比、归一化原文、方向规则、notes、版本、universe）。表格列随方向切换：潜在需求=网格/区·街道/日均车流/缺口分；设施闲置=网格/区·街道/桩数/负载率/闲置分；得分按 2 位以内小数展示（`fmtScore`，兼容后端 1 位小数），内嵌迷你条；点击行联动地图。脚注覆盖 28,110 / 候选池取 API `eligible_count`。
- **数据质量与口径**：callout 仅用 `/quality.highlights` 原文；三侧缺测 mini 条取 `missing`；`?`/详情/更多 → 质量弹窗：完整口径（/meta）+ 故障窗口、三侧缺测表（09-07 rate / 09-04 normal_rate / observed / expected / definition）、outage（桩侧 18.24–18.62%、网侧 16.78–17.02%、峰值 204,550.6 vs 基线 242,283.4、drop 15.57%——全部来自 API）、三侧对账（**matched_rows 与 checked_rows 分列**：`配对 matched / 网侧 checked 行`，不暗示 18,555,489 全部配对）、夜间光伏、sources。**不写死任务书 15.68% / 7.8% / 18.5M 配对等参考值**；mock 与真实后端均以 API 字符串/数值渲染。
- **日内 96 点双轴**：负荷 kW（左轴，实线蓝+渐变面积）与车辆数 辆（右轴，虚线绿）量纲不同才双轴；均从 0 开始；x 轴 0..96、12 槽（3h）刻度 00:00–24:00；故障 `markArea`+标签；当前时点 `markLine`+时间标签；scope chip 显示 全市/区/街道；标题栏 `?` → `definitions.intraday`；悬停 tooltip 显示时段、负荷、车辆数、充电车辆数、故障缺测注记（缺测率取 `/quality.outage`，不写死）。
- **7 日趋势**：柱=日充电量（左轴 kWh，万），线=峰值负荷（右轴 kW，万）；工作日蓝、周末钢蓝、故障日红；x 轴两行“日期 + 周几·周末/故障”；双轴均从 0；tooltip 带日类型与故障说明；`definitions.weekly`。
- **负荷预测**：实际蓝 / 预测琥珀 同轴 kW，误差带=叠层 area（lower + Δupper，取 `lower_kw/upper_kw`，下限钳 0），故障窗口淡红；顶部 chips：WAPE、MAE、RMSE、基线 WAPE、↓改善 pp（全部 `metrics`，title 给出定义）；图例在图表右上；tooltip 给实际/预测/误差带/前一日基线/故障说明；`definitions.forecast` 弹窗附加 `/forecast` 的 model、baseline、band、评估指标、note（全部 API 字段）。
- **口径弹窗**：统一居中弹窗（遮罩+Esc+×关闭，body 内部滚动）；所有文本来自 `/meta` + 业务接口；`/meta` 不可用时显示“口径元数据不可用 + 重新加载”，绝不用前端写死的公式/表名替代。E2E 对 8 KPI + 10 面板逐一断言：标题、公式、来源表名（`cpw_*` / `cpw:*`）、note 与 API 返回值在同一弹窗中原文出现（对 mock 与真实后端通用，期望值从 API 动态取）。

## 7. 自动化验收（Playwright + 系统 Edge）

```powershell
cd F:\bd\frontend
# 终端 1：mock + 最新 dist
$env:PORT='4173'; node dev/mock-api.mjs
# 终端 2：全量 E2E（约 2.5 分钟）
node tests/e2e.mjs
# 产物：tests/.artifacts/report.json、tests/.artifacts/e2e-mock.log、screenshots/*.png

# 真实后端（同源部署地址，或本机反代）
$env:DASH_URL='http://127.0.0.1:18000/'; $env:RUN_TAG='live'; node tests/e2e.mjs
# → tests/.artifacts/live/report.json、screenshots/live/*.png
```

`RUN_TAG` 为空时产物写原路径（mock）；`RUN_TAG=live` 时写 `screenshots/live/` 与 `tests/.artifacts/live/`，互不覆盖。脚本只用系统 `msedge`（`playwright-core` + `channel:'msedge'`），不下载浏览器。

### 最终验收（2026-12-24 16:49 构建 `index-D7ZoZF49.js` + `index-BQreynE4.css`，Edge headless，1920×1080 基准）

**mock：126 passed / 0 failed**（`tests/.artifacts/report.json`、`tests/.artifacts/e2e-mock.log`）
**live：126 passed / 0 failed**（`http://127.0.0.1:18000/`，16:50–16:52 全新浏览器上下文；`tests/.artifacts/live/report.json`、`tests/.artifacts/live/e2e.log`、`screenshots/live/`）

> 2026-12-24 18:54 起 Web 改绑 Tailscale `http://100.64.0.1:8000/`；18:56 直接经 Tailscale 复跑 live E2E **126 passed / 0 failed**（报告 `url=http://100.64.0.1:8000/`、截图已刷新），不再需要 18000 回环隧道。上面 16:50–16:52 的回环阶段记录保留为历史。
>
> **2026-12-24 22:26 起（当前）Web 监听 `0.0.0.0:8000`（所有接口，公网可访问）；22:34 按用户要求停用、卸载 UFW 并清理遗留链（当前无主机防火墙）**；22:28 经公网 `http://116.63.111.56:8000/` 复跑 live E2E **126 passed / 0 failed**（报告 `url=http://116.63.111.56:8000/`、截图已刷新）。当前无登录/TLS；实测后端 3306/8085/8088 等也公网可达（见 `docs/acceptance.md` §7.4），属高风险临时演示状态。

- 布局：1920×1080 / 1366×768 / 2560×1440 三档：`scrollWidth×scrollHeight == viewport`；舞台实际尺寸 = `1920×1080 × min(w/1920,h/1080)`（1366×768 → 1365.33×768，x=0.33）；无面板/浮层内部裁切；无 <11px 文本；三档均无 console error / warning、无回落；全部请求同源。
- 时序（headless 软件 Canvas）：mock 核心 0.89–1.02s / 全部 1.21–2.18s / 首次 28k `setOption` 0.56–0.69s；**live 核心 0.89–1.38s / 全部 1.22–2.30s / 首次 28k `setOption` 0.51–0.63s**（均 <5s 首屏要求）；切指标 / 切时段 <1s；**播放预热后 5,000 点帧 `setOption` ≈ 72ms**，应用间隔 802/801/802ms；延迟预取测试 live 应用间隔 1840/1495ms、等待态保持旧 slot 不跳帧。`28,110 点单帧 <100ms` 在 headless 下未达到（约 0.5–0.7s），见 §8。
- 交互：scatter 点击 → 网格详情（字段/HBase/来源）；滚轮缩放后切指标（网格 & 区划）、切时段、rank 高亮前后 zoom/center 全保留；区划点击黄浦 → 详情 + Top10 过滤 10 条 + 曲线切区 + 选中描边；街道下钻 → 曲线切街道 + 行选中 + 区详情 drill 注记 → 返回区级 → 清除回全市；rank 普陀 → 高亮+过滤+曲线 + 保留缩放；供需闲置/潜在行 → 网格模式+slot0+详情+选中；时间轴 72/73 帧、vmax 稳定、游标、回快照；播放正常 + 延迟预取两种场景；8 KPI + 10 面板口径弹窗；Escape 关闭；桩型分段浮层与散点 tooltip；**供需短公式条权重与 `/supply-demand/formula` 一致**（live 闲置 0.55/0.20/0.25，潜在 0.45/0.25/0.30）；刷新失败回落（周图仍 7 柱 + 徽标「N 个接口回落」+ 明细弹窗 + 恢复后清除）；三接口注入失败时 KPI/桩型/地图错误态 + 其余面板正常 + 重试恢复且无 console error。
- 产物：mock 截图 `screenshots/01-overview-1920x1080.png`、`01-overview-1366x768.png`、`01-overview-2560x1440.png`、`02-grid-detail.png`、`03-district-huangpu.png`、`04-street-drilldown.png`、`05-rank-linked.png`、`06-supply-idle.png`、`07-slot72-grid.png`、`08-slot73-district.png`、`09-playback.png`、`10-modal-supply-formula.png`、`11-modal-quality.png`、`12-fallback.png`、`13-error-states.png`；**真实后端截图** `screenshots/live/` 同名 15 张（另有早期 `screenshots/live-data-not-ready.png`）。

> 说明：少量断言在首轮曾失败，已逐项定位：多数是测试假设有误（地图用 2 个 canvas 属 ECharts 内部；`geo.regions` 恒列 16 区，改为断言自定义描边样式；`/meta` 的 intraday 定义已包含公式/来源，只是正文没有字面 “96”；回落原因被 `api.js` 统一包装为“网络异常或接口不可达”；播放首帧采样被首次渲染阻塞导致首间隔偏短，改为读取应用内 `playTrace` 的应用时刻）。真实修复：区划分时头部补“分时”；KPI 与图例 `nowrap` 溢出；mock 闲置榜前 5 因两项归一化同时饱和全为 100 → 给有桩网格加交通量底噪并保留 2 位得分，前端 `fmtScore` 展示最多 4 位小数去尾零（lead 调整；live Top5 现为 39.7428/39.4067/39.405/39.3403/39.3398；闲置 98.2719/98.2426/98.0195/97.9013/97.7691）；**live 检查发现 `SupplyDemand` 短公式条仍硬编码旧闲置权重 0.70/0.30 → 改为由 `/supply-demand/formula` 权重动态生成并新增 2 条 E2E 断言；重建 `index-D7ZoZF49.js` 后 lead 于 16:49:45 重新部署**。

## 8. 已知限制 / 说明

1. **28k 单帧渲染耗时**：headless Edge（软件 Canvas）下首次 28,110 点 `setOption`：mock 0.56–0.69s、live 0.51–0.63s，高于任务书 `<100ms` 目标；5,000 点播放帧预热后 ≈72ms，满足 800ms 帧节奏。ECharts `visualMap` 需要 `large:false`（设计规范已指出 `large:true` 会使维度映射失效），未用 `large` 换取速度；真实大屏 GPU/常规浏览器下预计更快，但未在目标拼接屏上实测。指标切换 / 时段切换 / 首屏均 <1s / <5s（live 全部就绪 1.22–2.30s）。
2. **真实后端联调已完成（16:50–16:52）**：`http://127.0.0.1:18000/` 部署 `index-D7ZoZF49.js` + `index-BQreynE4.css`（与本地 `dist` 逐文件 sha256 一致）；全新浏览器上下文 live E2E **126 passed / 0 failed**，三档 1920/1366/2560 无滚动、无裁切、无 <11px 文本、0 console error/warning、0 回落。真实数据核对：KPI 28,110 / 5,000 / 11,401 / 56,708 / 717.6 万 / 246.5 万 / 1.43% / 226；16 区日电量排序与探测一致（杨浦 39.2 万 → 崇明 139）；负载率 普陀 3.91% / 长宁 3.56% / 徐汇 3.36%；郊区 5 区桩 9.58% / 电量 0.42%；投运年份极差 0.43pp；ac 数量 41.92% / 容量 2.32%、dc_480 6.5% / 24.7%；故障窗口桩侧 18.24–18.62%、网侧 16.78–17.02%、观测峰值 204,551 vs 基线均值 242,283、drop 15.57%；对账 `配对 3,216,159 / 网侧 18,555,489 行`，中位差 0.000 kW、>1kW 失配 0；预测 WAPE 46.86% / MAE 9.98 / RMSE 30.47 / 基线 53.53% / 改善 6.68pp；HBase 网格详情 `hbase_status=ok`。实测 live 交互全部通过：区划黄浦、街道 S221 小东门、rank 普陀、scatter 网格 100_145、idle/potential 行、72/73 帧、播放/慢帧、全部弹窗、回落与错误隔离。早期数据未就绪错误态也已验证（0 空白面板、`链路降级`+`21 项异常`；`screenshots/live-data-not-ready.png`、`tests/.artifacts/live-data-not-ready.log`）。
   live 数据侧小注记（非前端问题）：`/quality.highlights[0]` 原文写“低估 15.6%”，`highlights[1]` 写“= 15.57%”，面板原样展示 API 字符串、详情弹窗两条都在；较长信息行在质量面板 2 行截断但 `title` 与详情弹窗完整（核心 18.24–18.62%、16.78–17.02% 完整可见）；供需 Top5 由后端给 4 位小数，前端 `fmtScore` 最多 4 位并去尾零。
3. **mock 只是开发夹具**：`dev/mock-data.mjs` 用真实 214×264 网格原点 + 16 区边界生成 28,110 格，并按 lead 探测到的真实 KPI、7 日电量/峰值、缺测/故障窗口/峰值低估、16 区电量排序、top3 负载率、郊区桩/电量占比、桩型 ac/dc_480 callout 等对齐；它不是真实数据，也不会进入 `dist`。mock 的 `idle_score` 夹具仍为旧 0.70/0.30，但面板短公式条与弹窗都从 mock `/supply-demand/formula` 动态读取，所以 mock 截图显示 0.70/0.30、live 截图显示 0.55/0.20/0.25——都以各自 API 为准。地图形状、Top 街道等由合成夹具决定；真实截图见 `screenshots/live/`。
4. **口径弹窗依赖 `/meta`**：这是契约要求（所有公式/来源表来自后端）。`/meta` 失败时 KPI 卡与 `?` 弹窗显示错误+重试，不以内置文案冒充口径；`/supply-demand/formula`、`/quality`、`/forecast` 明细分别有局部错误/重试态。
5. **供需方向切换**：首次切换按需请求（提升首屏），第二次走缓存；若该方向失败，仅该方向面板显示错误与重试，不影响另一方向。
6. **地图提示**：散点 hover 显示网格 ID + 当前指标格式化值 + t 值；区划 hover 显示区名、指标 display、t 值；无定义区 tooltip 说明不参与着色。地图 tooltip 为 ECharts 内置 HTML（`confine:true`），位于地图容器内；右上详情/右下 图例为 HTML 浮层，互不遮挡。
7. **浏览器**：目标 Chromium/Edge（验收用 Playwright + 系统 Edge）。未做 Firefox/Safari 专项测试；slider 同时写了 `-moz` 样式但未实测。
8. **构建体积**：ECharts 5 全量引入（`echarts` chunk ≈1.04MB / gzip 343KB）；本地打包、无外部 CDN；首屏 live 1.22–2.30s、mock 1.21–2.18s 就绪。未做按需分包（风险/收益不高）。

## 9. 交付清单

- 源码：`frontend/src/**`、`frontend/dev/**`、`frontend/tests/e2e.mjs`、`README.md`、锁定的 `package.json`/`package-lock.json`。
- 可部署产物：`frontend/dist/`（5 个文件；`base:'./'` 相对资源）。
- 自动化：`tests/e2e.mjs`（126 项）+ `tests/.artifacts/report.json`、`tests/.artifacts/e2e-mock.log`（mock 126/0）+ `tests/.artifacts/live/report.json`、`tests/.artifacts/live/e2e.log`（live 126/0）。
- 截图：`frontend/screenshots/`（mock 三档总览 + 交互/弹窗/回落/错误态）；`screenshots/live/`（真实后端同名 15 张）；`screenshots/live-data-not-ready.png`（真实后端 503 错误态）。
- 最终 dist：`index.html` 900B + `index-D7ZoZF49.js` 210,702B + `index-BQreynE4.css` 59,130B + `vue-CeSP78cX.js` 66,429B + `echarts-BZGC1G0S.js` 1,035,356B；combined sha256 `fb054f1ce2c34afb99a14daef73ec37bc718b1893a7ea3eb7f6c487d683d231b`；16:49:24 构建、16:49:45 部署到 `:18000`（逐文件 sha256 与本地一致）。

## 10. 2026-12-25 增量：7 天业务日期切换

- 顶栏新增「业务日期」下拉（`data-testid="date-select"`，默认 `2026-09-07`，7 个日期来自 `/health.data.range_start/range_end`）；底部「7 日趋势」柱/线可点击切换，当前日期白色描边高亮。
- `store/dashboard.js` 新增 `S.date`、`setDate(dt)`；所有日期相关请求带 `dt=`（KPI、区排名、街道 Top10、区/街道/市曲线、地图帧、供需双榜、区/网格详情），缓存键含日期，切换时清空相应数据并保留区/街道/网格选择。旧请求按日期/序号丢弃，不覆盖新日期。`mapReady` 同时比对 `mapData.dt`。
- 历史日期支持 `slot=1..96` 分时地图（5,000 有桩网格 universe，缺测点仍从 points 省略并计入 `stats.undefined`）；历史网格详情 `hbase_status="unavailable"`、只读 MySQL 快照。桩型/供给侧结构为静态全量口径；质量、预测固定 09-07，面板副标题已标注“固定 09-07”。
- 新增 `tests/date-switch.mjs`（真实后端）：7 个日期逐一切换，断言 KPI/16 区/10 街道/96 点/28,110 地图/供需双榜全部与 `dt` 一致、7 个日电量各不相同、历史日 09-05 与 09-07 的 slot72 地图均加载、回快照恢复、无 console error/warning；实测 **33 passed / 0 failed**（`tests/.artifacts/live/date-switch.json`，截图 `screenshots/live/date-*.png`）。原有完整 live E2E 复跑仍 **126/0**，后端单测 168 passed。
- **故障窗口条件显示**：仅 `2026-09-07` 在时间轴显示红带与「故障窗口 slot 69–80」标签、日内曲线绘制故障窗口阴影；其它 6 天不显示故障带/文字，曲线不设 `markArea`。实现见 `TimelineBar.vue` 的 `isFaultDate`（优先取 `/trends/daily.is_fault_day`）与 `IntradayChart.vue`：**按当日 `slots.filter(is_fault_window)` 的真实标记决定是否绘制阴影及窗口起止**；即使 `sessionStorage` 旧缓存响应仍带 `fault_window` 配置，只要当日所有 slot=false 就不绘制。后端非故障日 `fault_window=null`。日期切换测试逐日断言 7 项（含实际 ECharts `markArea` 检查）通过；注入旧缓存的检查也通过。
- 当前 dist（2026-12-25 日内曲线真实标记修正后部署）：`index.html` 900B `4f7a60a9…`；`assets/index-D1vHTxms.js` 213,546B `13a1dcc6…`；`assets/index-Dv7zUHB2.css` 59,665B `6134f4ab…`；`vue-CeSP78cX.js`/`echarts-BZGC1G0S.js` 未变。

## 11. 2026-12-25 增量：供需匹配行定位地图

- `selectSupplyGrid(row)` 现在写入 `S.mapLocate = {grid_id, lon, lat, seq}`（递增 token），并切回 `mapMode='grid'`、`slot=0`、`dailyMetric='energy'`；`SpaceMap.vue` 通过 `applyLocate()` 设置 `geo.center=[lon,lat]`、`geo.zoom=8`，并通过第二个散点系列「定位网格」绘制金色光环；详情浮层与行选中态同步出现。行点击是唯一强制 center/zoom 的入口；地图散点点击只打开详情（快照 slot0 下也绘制光环），不改变用户当前视角。
- 关键修复：从区划模式切回网格时，`focusGrid`/`mapLocate` 的 watch 可能早于 `fullOption` 重建，仅合并 series 会把区划 map 系列替换成散点但缺少 `geo/visualMap`，导致地图空白。现在 `refreshFocusOverlay` 只在 `geo` 与 `visualMap` 已存在时合并 series，`applyLocate` 只在 `geo` 存在后合并 center/zoom；整图重建后的定位用 `nextTick` 延后应用，`resetMapZoom()` 清除 `mapLocate`。
- 新增 `tests/supply-locate.mjs`（真实后端）验证潜在需求行 135_166 与设施闲置行 155_102（从区划模式点击）共 **12 passed / 0 failed**；E2E 的 `seriesTypes.join()==='scatter'` 断言改为允许主散点+定位光环两个 scatter 系列；完整 live E2E **126/0**、日期切换 **33/0**。
- 当前 dist（2026-12-25 定位功能部署）：`index.html` 900B `1b8b2d01…`；`assets/index-BTCoQTQm.js` 215,354B `09a1620c…`；`assets/index-C9gwGWgM.css` 59,665B `cddc6dc9…`；`vue-CeSP78cX.js`/`echarts-BZGC1G0S.js` 未变。

## 12. 2026-12-25 口径澄清：供给侧结构的桩状态为静态台账

- 供给侧结构面板桩状态行新增「静态台账」小标签（`title` 说明：状态来自 `dim_pile_info.status`，源数据无分时故障/离线；分时 `_f` 是空闲、`_o` 是占用），页脚改为“桩状态为静态台账，不随日期/时段变化”；数值不变（正常 54,987 / 检修 572 / 离线 562 / 故障 587）。后端 `/meta.definitions.supply_structure.note` 同步说明。
- 当前 dist（静态台账标注部署）：`index.html` 900B `52d0c2bd…`；`assets/index-k0KsNDdP.js` 215,587B `d8259bf5…`；`assets/index-Do7bBxDK.css` 59,896B `fe114f08…`；`vue-CeSP78cX.js`/`echarts-BZGC1G0S.js` 未变。完整 live E2E **126/0**。

## 13. 2026-12-25 增量：供给侧结构增加 15 分钟分时运行观测

- 新增 `pileOpsCache` / `pileOpsView` / `ensurePileOps()`（`store/dashboard.js`）：`GET /supply-structure/runtime?dt=&slot=`；`watch(`${S.date}|${S.slot}`)` 在日期、时间轴拖动、播放、复位快照时自动加载，按 `date|slot` 缓存；`setDate` 清空缓存并拉取新日均。
- `SupplyStructure.vue` 新增「分时运行 15min」行：占用/空闲占比条 + 占用、空闲、观测总桩、充电功率；header 显示 `time_label`（slot0=全天均值（96 时段），slot1..96=如 17:45–18:00）与占用率；tooltip 显示观测行 `observed_rows/expected_rows`、缺失不插补及“_f 是空闲不是故障”。为容纳新行压缩了行间距/头部高度（保持 11px 最小字号），实测面板 body 125/125px 不裁切。
- 新增 `tests/supply-runtime.mjs`，真实后端 **13 passed / 0 failed**（默认 09-07 slot0 日均、切 09-06 slot0、切 09-06 slot72、切 09-07 slot0、切 09-07 slot72、复位回 09-07 slot0、静态台账不变、无 console 错误、无裁切）。
- 当前 dist（分时运行观测部署）：`index.html` 900B `ae10e9fb…`；`assets/index-1xpx0Wpq.js` 218,128B `a92f8e1a…`；`assets/index-DxyeUWuA.css` 60,611B `ba93cffd…`；`vue-Bw6jvDsY.js` 66,429B `cef4faca…`；`echarts-BZGC1G0S.js` 未变。
