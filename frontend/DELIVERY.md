# 前端交付说明（最终状态 · 2026-12-24 16:56 +08:00）

> 详细设计、口径、测试项与已知限制见 [README.md](./README.md)。
>
> 2026-12-24 18:54 起 Web 已改绑 Tailscale `http://100.64.0.1:8000/`；18:56 直接经 Tailscale 复跑 live E2E **126 passed / 0 failed**（报告 `url=http://100.64.0.1:8000/`，截图已刷新）。下方 16:50–16:52 的 `:18000` 记录为回环阶段历史。
>
> **2026-12-24 22:26 起（当前）Web 为 `0.0.0.0:8000` 所有接口；22:34 按用户要求停用并卸载 UFW（无主机防火墙）；22:28 经公网 `http://116.63.111.56:8000/` 复跑 live E2E 126/0（报告 `url=http://116.63.111.56:8000/`）。无登录/TLS，后端端口实测公网可达（见 `docs/acceptance.md` §7.4），应立即收紧云安全组或恢复主机防火墙。**

## 交付物与状态

| 项 | 位置 | 状态 |
|---|---|---|
| 生产构建 | `frontend/dist/` 5 文件（`index.html` + `index-D7ZoZF49.js` + `index-BQreynE4.css` + `vue-CeSP78cX.js` + `echarts-BZGC1G0S.js`） | ✅ 16:49:45 部署到 `:18000`；逐文件 sha256 与本地一致 |
| 源码 | `frontend/src/**`（Vue 3.5.48 + Vite 7.3.8 + ECharts 5.6.0，精确锁定） | ✅ |
| 开发夹具 | `frontend/dev/mock-data.mjs` / `mock-api.mjs`（仅 Node 侧，不进 dist） | ✅ |
| 自动化 E2E | `frontend/tests/e2e.mjs`（Playwright + 系统 Edge，126 项断言） | ✅ |
| **live 验收** | `http://127.0.0.1:18000/`，16:50–16:52 全新浏览器上下文 | ✅ **126 passed / 0 failed** |
| mock 验收 | 本地 `:4173` mock + 同一 dist | ✅ **126 passed / 0 failed** |
| live 测试产物 | `tests/.artifacts/live/report.json`、`tests/.artifacts/live/e2e.log`、`screenshots/live/`（15 张） | ✅ |
| mock 测试产物 | `tests/.artifacts/report.json`、`tests/.artifacts/e2e-mock.log`、`screenshots/`（15 张） | ✅ |
| 真实链路错误态证据 | `screenshots/live-data-not-ready.png`、`tests/.artifacts/live-data-not-ready.log` | ✅ 数据未就绪时 0 空白面板 |

## 最终 dist 哈希（16:49:24 构建，16:49:45 部署，之后未再改）

```
dist/index.html                  900 B      sha256 b6688239366c8eee…
dist/assets/index-D7ZoZF49.js   210702 B    sha256 3f682cd18ff95fe0…
dist/assets/index-BQreynE4.css   59130 B    sha256 17cb33ec6e94b691…
dist/assets/vue-CeSP78cX.js      66429 B    sha256 b445d3c60a1c16de…
dist/assets/echarts-BZGC1G0S.js 1035356 B   sha256 1e1bb0ef0bb5cee9…
combined sha256 fb054f1ce2c34afb99a14daef73ec37bc718b1893a7ea3eb7f6c487d683d231b
```

`:18000` 实测：`/` 200（900B, `b6688239…`）、`index-D7ZoZF49.js` 200（210,702B, `3f682cd1…`）、`index-BQreynE4.css` 200（59,130B, `17cb33ec…`）、两个 vendor 200 且 `1e1bb0ef…` / `b445d3c6…`——全部与本地 `dist` 逐字节一致。

## 最终验收结果

### live（真实 API + 真实 HBase / 全部 20 张 MySQL 表）：126 / 0

- 三档 1920×1080 / 1366×768 / 2560×1440：`scroll == viewport`、舞台等比（1366→1365.33×768；2560→2560×1440）、无裁切、无 <11px 文本、0 console error/warning、0 回落、全同源。
- 时序（live，headless 软件 Canvas）：核心就绪 0.89–1.38s、全部就绪 1.22–2.30s（<5s）；首次 28k `setOption` 0.51–0.63s；指标/时段切换 <1s；5k 播放帧预热后 ≈72ms，应用间隔 802/801/802ms；慢帧测试 1840/1495ms 等待不跳帧。
- 交互全部通过：scatter 网格 100_145 → 详情（HBase `ok`）；区划黄浦区 → 区详情 + 10 条街道 + 曲线切区 + 选中描边；街道 S221 小东门 → 曲线切街道 + drill 注记 + 返回区级；rank 普陀区 → 高亮 + Top10 过滤 + 曲线切区 + 保留缩放；idle/potential 行 → 网格模式 + slot 0 + 详情 + 全市曲线；时间轴 72/73、vmax 稳定、游标、回快照；8 KPI + 10 面板口径弹窗（全部与 live 的 `/meta`、`/kpis`、`/formula`、`/quality`、`/forecast` 原文一致）；Escape；桩型/散点 tooltip；刷新失败回落 + 明细 + 恢复；三接口故障注入 + 重试隔离。
- 真实数据核对：KPI 28,110 / 5,000 / 11,401 / 56,708 / 717.6 万 / 246.5 万 / 1.43% / 226；16 区日电量排序 = 杨浦 39.2 万 → 崇明 139；负载率 普陀 3.91% / 长宁 3.56% / 徐汇 3.36%；郊区桩 9.58% / 电量 0.42%；投运年份极差 0.43pp（12.22–12.65%）；ac 数量 41.92% / 容量 2.32%、dc_480 6.5% / 24.7%；故障窗口桩侧 18.24–18.62%、网侧 16.78–17.02%、峰值 204,551 vs 基线均值 242,283、drop 15.57%；对账 配对 3,216,159 / 网侧 18,555,489 行；预测 WAPE 46.86% / MAE 9.98 / RMSE 30.47 / 基线 53.53% / 改善 6.68pp。
- 供需：live 后端 4 位小数得分——潜在 39.7428 / 39.4067 / 39.405 / 39.3403 / 39.3398；闲置 98.2719 / 98.2426 / 98.0195 / 97.9013 / 97.7691；`06-supply-idle.png` 显示 `闲置分=100×(0.55·util+0.20·traffic+0.25·spare)`，`05-rank-linked.png` 为缩放保留下的普陀区联动。

### live 过程中发现并修复的问题

1. **`SupplyDemand` 短公式条硬编码**（真实产品问题）：`闲置分=100×(0.70·low_util+0.30·low_traffic)` 与后端新公式 `0.55/0.20/0.25 + spare_capacity_scale` 不一致（弹窗早已动态）。修复：短公式条改由 `/supply-demand/formula` 的 `weights` 动态生成（缺口=0.45/0.25/0.30；闲置=0.55/0.20/0.25），新增 2 条 E2E 断言校验权重。重建 `index-D7ZoZF49.js`（+ `index-BQreynE4.css`），lead 16:49:45 重新部署；旧的 `index-BItMG7zD.js`（2 位得分 + 旧公式条）已不再服务。
2. **`fmtScore` 精度**：lead 改为最多 4 位小数去尾零；live 4 位得分不再并列；mock 2 位得分仍分别显示 62.53/62.47/61.95/61.35/61.14 与 99.29/99.26/99.22/99.07/99.01。
3. **首次 live 截图陈旧**：第一次 live 运行（16:47 前启动）加载了旧 dist；已用全新浏览器上下文重跑（16:50–16:52），`screenshots/live/` 与 `tests/.artifacts/live/` 全部覆盖为新 dist + 真实数据。

### 首轮 12 个失败项（已在 mock 阶段定位）

真实修复：区划分时头部补「分时」；mock 闲置榜饱和并列 + 交通底噪；KPI/图例 nowrap 溢出。测试假设修正：canvas 数 5（地图 2 层 + 3 图；chart 实例 4）；`geo.regions` 恒列 16 区 → 断言自定义高亮描边；intraday 定义正文没有字面 “96”；回落原因被统一包装为「网络异常或接口不可达」；播放首帧采样阻塞 → 应用内 `playTrace`；地图点击坐标走 `mapToPixel` 调试钩子。

## live 数据侧小注记（非前端问题，不改代码）

- `/quality.highlights[0]` 原文为“低估 15.6%”，`highlights[1]` 为“= 15.57%”；面板原样展示 API 字符串，详情弹窗两条均在。红/蓝 callout 核心数字 18.24–18.62%、16.78–17.02% 完整可见；较长 info 行在面板 2 行截断带 `title`，完整内容在「详情」弹窗。
- 黄浦区街道数在 live 为 10；街道 intraday `scope` 为 `{type:'street', id:'S221', label:'小东门街道'}`；HBase 网格详情 status=ok。

## 已知限制（保留）

1. headless 软件 Canvas 下 28k 点单帧 `setOption` ≈0.51–0.69s，未达任务书 `<100ms`；`visualMap` 需 `large:false`，未以 `large` 换速度；5k 播放帧预热后 ≈72ms、800ms 节奏稳定。未在目标拼接屏 GPU 上实测。
2. ECharts 全量 chunk ≈1.04MB / gzip 343KB（本地打包，无 CDN）。
3. 仅在 Chromium/Edge 验证（验收用 Playwright + 系统 Edge）；Firefox/Safari 未测。
4. mock 仅为开发夹具（旧 idle 0.70/0.30 仅存在于 mock 夹具；界面短公式条与弹窗动态读取各自 `/formula`）；真实截图见 `screenshots/live/`。

## 截图

- mock：`frontend/screenshots/`：`01-overview-1920x1080.png`、`01-overview-1366x768.png`、`01-overview-2560x1440.png`、`02-grid-detail.png`、`03-district-huangpu.png`、`04-street-drilldown.png`、`05-rank-linked.png`、`06-supply-idle.png`、`07-slot72-grid.png`、`08-slot73-district.png`、`09-playback.png`、`10-modal-supply-formula.png`、`11-modal-quality.png`、`12-fallback.png`、`13-error-states.png`。
- live：`frontend/screenshots/live/` 同上 15 张（真实后端 + 真实数据）；另有 `frontend/screenshots/live-data-not-ready.png`（数据未就绪错误态）。
