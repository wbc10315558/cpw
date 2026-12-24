# CPW 上海充电服务运行监测大屏 —— 后端（FastAPI）

只读数据服务，实现 `docs/api-contract.md` v1.0 的全部 **19 个端点**（`/api/v1` 前缀），
也可同源托管前端静态 SPA（`/docs`、`/redoc`、`/openapi.json` 一并提供）。

- 运行环境：**Python 3.10**（本地亦在 3.14 验证）；FastAPI 0.115 + Pydantic v2
- 数据源：MySQL `cpw_app`（只读账号 `cpw_api`）+ HBase REST（`cpw:grid_latest` / `cpw:street_15min`）
  + Hive TCP 探活 + `/data/cpw/state/*.json`
- 测试：`pytest`（168 项，不依赖真实 MySQL/HBase/网络；SQLite 假库 + 本地 HBase REST 仿真服务）

---

## 1. 目录结构

```
backend/
├─ app/
│  ├─ main.py            # 应用工厂：异常处理、GZip/CORS、静态 SPA、挂载路由
│  ├─ api.py             # 19 个契约端点的路由层（参数/依赖装配）
│  ├─ config.py          # Settings（全部 CPW_* 环境变量，缺省值集中于此）
│  ├─ db.py              # PyMySQL 只读会话（LazySession：校验优先、查询时才连接）
│  ├─ hbase.py           # HBase REST 客户端（base64 解码 / 前缀扫描 / scanner / 逐行兜底）
│  ├─ state.py           # run_meta.json / score_meta.json 读取（容错）
│  ├─ cache.py           # 线程安全 TTL + LRU 缓存
│  ├─ catalog.py         # 指标目录、口径定义、桩型分组、供需评分公式文案（静态）
│  ├─ formatting.py      # 服务端 display 格式化（万/亿、%、辆/根、kW…）
│  ├─ helpers.py         # 类型归一化、日期/时段、分位数（≈numpy.percentile linear）等
│  ├─ schemas.py         # Pydantic v2 响应模型（extra="forbid"，与契约字段一一对应）
│  ├─ deps.py            # FastAPI 依赖（settings / cache / hbase / scales）
│  └─ services/          # 业务：health / core / districts / structure / maps / streets /
│                        #       supply_demand / quality / forecast / scales
├─ tests/                # pytest：fake_db.py（SQLite 20 表合成数据）、fakes.py、6 个测试模块
├─ scripts/
│  ├─ smoke_live.py      # 真机联调冒烟：逐个调用 19 端点并做结构校验（只读）
│  └─ bench_map_payload.py # 地图帧体积/耗时基准（合成 28,110 / 5,000 点）
├─ run.py                # 便捷入口（默认 0.0.0.0:8000，可用 CPW_HOST/PORT 覆盖）
├─ requirements.txt      # 运行+测试依赖（固定版本，兼容 Python 3.10）
├─ .env.example          # 环境变量示例（不含真实密码）
├─ pytest.ini
└─ .gitignore            # 忽略 .venv / 缓存 / .env
```

> 仅修改 `backend/` 目录；未改动 `frontend/`、`data-pipeline/`、`docs/`、`ops/`。
> 仓库内**没有任何密码/密钥**；数据库密码只从环境变量 `CPW_DB_PASSWORD` 读取，`.env` 已忽略。

---

## 2. 安装与启动

```bash
cd backend
python3.10 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 本部署生产（最新要求：0.0.0.0:8000 所有网络接口暴露；UFW 已于 22:34 卸载，无主机防火墙；无登录/TLS）
CPW_HOST=0.0.0.0 CPW_DB_PASSWORD='***' .venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
# 等价便捷入口（CPW_HOST 默认 0.0.0.0、CPW_PORT 默认 8000；本部署 /etc/cpw/cpw.env 同为 0.0.0.0）
CPW_HOST=0.0.0.0 CPW_DB_PASSWORD='***' .venv/bin/python run.py

# 本地/开发（默认 127.0.0.1；不连真实库时 /health 会 degraded，/meta 与 /docs 仍可用）
CPW_HOST=127.0.0.1 CPW_PORT=8000 .venv/bin/python run.py
```

- Swagger UI（本部署）：公网 `http://116.63.111.56:8000/docs`，Tailscale `http://100.64.0.1:8000/docs`、内网 `http://192.168.0.168:8000/docs`、本机 `http://127.0.0.1:8000/docs` 均可；OpenAPI：`/openapi.json`；ReDoc：`/redoc`。**当前所有接口暴露且无登录/TLS，UFW 已卸载；仅适合合成数据演示；演示后应在云安全组/恢复主机防火墙收紧。**
- 健康检查：`GET /api/v1/health`（契约路径）；另有不带前缀的 `GET /health` 别名，便于运维探活。
- 建议 systemd 使用 `EnvironmentFile` 注入 `CPW_DB_PASSWORD`；`uvicorn` 单 worker 即可
  （进程内缓存按 worker 独立；多 worker 时各 worker 各缓存一份，数据只读、无一致性问题）。
- `CPW_WORKERS`（`run.py`）可开多 worker；`CPW_RELOAD=1` 仅开发用。

### 2.1 前端静态文件（同源）

`CPW_STATIC_DIR` 指定前端构建产物目录；**未设置时依次尝试**
`<repo>/frontend/dist` → `<repo>/static`。

- 服务器布局 `backend` 在 `/data/cpw/web/backend`、前端产物在 `/data/cpw/web/static` 时，
  **无需额外配置即可命中 `/data/cpw/web/static`**；也可显式 `CPW_STATIC_DIR=/data/cpw/web/static`。
- 行为：`/` 返回 `index.html`；`/assets/*` 返回静态文件；未知非 API 路径回退 `index.html`
  （history 路由）；缺失的带扩展名资源返回 JSON 404（不会把 `/favicon.ico` 回退成 HTML）；
  `/api/*` 永远返回 JSON（未知 API 路由为 `{"detail":"Not Found"}`，不会被 SPA 吞掉）；
  `/docs`、`/redoc`、`/openapi.json` 优先于 SPA。
- 静态目录在**每次请求时**解析，前端产物晚于后端就绪也无需重启。
- 根路径在前端未部署时返回服务自描述 JSON（不 500）。

### 2.2 环境变量

| 变量 | 缺省 | 说明 |
|---|---|---|
| `CPW_DB_HOST` / `CPW_DB_PORT` | `192.168.0.168` / `3306` | MySQL |
| `CPW_DB_USER` / `CPW_DB_NAME` | `cpw_api` / `cpw_app` | 只读账号 / 库 |
| `CPW_DB_PASSWORD` | 空 | **必须由环境注入**；仓库不保存 |
| `CPW_DB_CONNECT_TIMEOUT` / `CPW_DB_READ_TIMEOUT` | `2.0` / `5.5` | 秒；单请求连接超时/查询超时 |
| `CPW_HBASE_URL` | `http://192.168.0.168:8085` | HBase REST 根地址 |
| `CPW_HBASE_TIMEOUT` / `CPW_HBASE_CONNECT_TIMEOUT` | `1.2` / `0.5` | 秒 |
| `CPW_STREET_PREFER_HBASE` | `true` | 街道日内曲线优先 HBase；若 HBase 为原始基线值可设 `false` 强制回落 MySQL |
| `CPW_HIVE_HOST` / `CPW_HIVE_PORT` | `192.168.0.168` / `10000` | 仅 `/health` TCP 探活 |
| `CPW_HIVE_TIMEOUT` | `0.8` | 秒 |
| `CPW_HEALTH_TIMEOUT` / `CPW_HEALTH_CHECK_TIMEOUT` | `1.4` / `0.8` | `/health` 总预算（≤1.5s）/ 单源超时 |
| `CPW_META_PATH` | `/data/cpw/state/run_meta.json` | 流水线运行元信息 |
| `CPW_MAP_SCALES_PATH` | `/data/cpw/state/map_scales.json` | 地图 p99 色域上限；缺失时后端自算并缓存 |
| `CPW_SCORE_META_PATH` | `/data/cpw/state/score_meta.json` | 可选（评分分位阈值，排障用） |
| `CPW_RANGE_START` / `CPW_RANGE_END` | `2026-09-01` / `2026-09-07` | 数据日期范围（`dt` 合法区间） |
| `CPW_LATEST_DT` / `CPW_DEFAULT_DT` | `2026-09-07` | 最新数据日 / `dt` 缺省值 |
| `CPW_FAULT_DAY` | `2026-09-07` | 故障日 |
| `CPW_FAULT_START_SLOT` / `CPW_FAULT_END_SLOT` | `69` / `80` | 故障窗口缺省 |
| `CPW_STATIC_DIR` | 空（自动探测） | 前端 dist 目录 |
| `CPW_MAP_CACHE_MAX` / `CPW_MAP_CACHE_TTL` | `24` / `600` | 地图帧缓存条目 / 秒 |
| `CPW_MAP_DISTRICT_CACHE_TTL` | `120` | `/map/districts` 缓存秒 |
| `CPW_FORECAST_CACHE_TTL` | `1800` | `/forecast` 聚合缓存秒 |
| `CPW_VMAX_CACHE_TTL` | `3600` | 自算 p99 缓存秒 |
| `CPW_SCALES_FILE_TTL` | `10` | `map_scales.json` 读取缓存秒（流水线更新后 ≤10s 生效） |
| `CPW_CORS_ORIGINS` | `*` | 同源部署无影响；Vite 开发服务器用 |
| `CPW_HOST` / `CPW_PORT` / `CPW_WORKERS` / `CPW_RELOAD` / `CPW_LOG_LEVEL` | `0.0.0.0` / `8000` / `1` / `0` / `INFO` | 仅 `run.py` 使用；`run.py` 默认 `0.0.0.0`（所有接口），本部署 `/etc/cpw/cpw.env` 同为 `0.0.0.0`；UFW 已卸载，公网可访问，后端端口也实测公网可达 |

完整示例见 `.env.example`。

---

## 3. 接口清单（19）

所有路径前缀 `/api/v1`。全部 `GET`、只读；响应 `application/json; charset=utf-8`（FastAPI 默认）。
`response_model` 均已在 OpenAPI 中声明；`/map/grid` 为降低 CPU 直接返回缓存的紧凑 JSON 字节（仍声明模型，测试逐字段校验）。

| # | 路径 | 主表 / 来源 | 说明 |
|---|---|---|---|
| 1 | `/health` | MySQL `SELECT 1`、HBase `GET /version/cluster`、Hive TCP、`run_meta.json` | 三源并发探活；200 + `ok/degraded`；≤1.5s |
| 2 | `/meta` | 静态目录 | 指标目录、故障窗口、11 条口径定义（全部含真实表名） |
| 3 | `/kpis?dt=` | `ads_kpi` + `dim_station_info`（V2G 副行） | 固定 8 卡；全量口径 + 正常口径副行；`avg_load_rate` tone=warn |
| 4 | `/trends/daily` | `ads_daily_trend` | 7 行升序；周末/故障日标记来自表 |
| 5 | `/trends/intraday?scope=&id=&dt=` | city `ads_city_15min`；district `ads_district_15min`；street `cpw:street_15min` → `ads_street_15min` | 恰好 96 项；`source` = `mysql` / `hbase` / `mysql-fallback` |
| 6 | `/streets/{code}/intraday?dt=` | 同 #5 street | 与 `scope=street&id={code}` 完全同构；未知 code → 404 |
| 7 | `/districts/ranking?metric=&dt=` | `ads_district_daily` | 16 区全量、按指标降序、`rank` 1..16、`is_top3`、share（仅 volume 指标） |
| 8 | `/districts/{name}?dt=` | `ads_district_daily` + `dim_street` | 区详情；`street_cnt` 以 `dim_street` 实测为准 |
| 9 | `/pile-types` | `ads_pile_type_stats` | 12 类（sort_order 升序）+ 4 组 + `ac`/`dc_480` callouts |
| 10 | `/supply-structure` | `ads_supply_structure` | 6 运营商（份额降序）/ 8 年份（2019–2026 升序）/ 4 状态（正常、检修、离线、故障） |
| 11 | `/map/grid?metric=&dt=&slot=` | daily `ads_grid_snapshot`；slot `ads_grid_15min` ⋈ `ads_grid_snapshot`（取 lon/lat） | `points=[lon,lat,t,raw,grid_id]`；`vmax` 见 §4.5；缓存序列化 JSON |
| 12 | `/map/districts?metric=&dt=&slot=` | 上述聚合到 16 区（`dim_district` 名单） | `items` 16 项；`t` 按 16 区聚合值 p99；undefined 不参与着色 |
| 13 | `/grids/{grid_id}` | `ads_grid_snapshot` + HBase `cpw:grid_latest` 真实点查 | HBase 失败/无行仅降级 `hbase` 字段；主体不存在且 HBase 无行 → 404 |
| 14 | `/streets/top?metric=&dt=&xzq=&limit=` | `ads_street_daily` + `dim_district` | 降序 + 同分 `street_code` 升序；`total` = 过滤后街道数；`limit` 1..50 |
| 15 | `/supply-demand?direction=&limit=&dt=` | `ads_grid_snapshot` | potential → `pile_cnt=0` 按 `gap_score DESC, avg_daily_traffic DESC`；idle → `pile_cnt>0` 按 `idle_score DESC, load_rate ASC`；`callout` 动态 |
| 16 | `/supply-demand/formula` | 静态（不触库） | 评分公式/权重/归一化/方向规则；额外含 `demand_score`、`supply_score` 块 |
| 17 | `/quality` | `ads_data_quality` + `ads_daily_trend` | 三侧缺测、故障窗口、峰值、对账、动态 highlights |
| 18 | `/forecast` | `ads_forecast`（SQL 条件聚合 + 缓存） | 指标、96 点城市曲线、误差带；独立复算，不读 `forecast_meta.json` |
| 19 | `/streets/{code}?dt=` | `ads_street_daily` | 街道静态 + 当日汇总（可选端点） |

路由顺序：`/streets/top` 声明在 `/streets/{code}` 之前；`/districts/ranking` 在 `/districts/{name}` 之前；`/supply-demand/formula` 在 `/supply-demand` 之前。

---

## 4. 实现细则与口径

### 4.1 日期、时段、故障窗口
- `dt` 严格 `YYYY-MM-DD`，且必须落在 `[range_start, range_end]`；否则 **404**（契约：非法 dt → 404）。
- `slot` 1..96 → `time`=`(slot−1)×15min`，`time_end`=`slot×15min`（slot 96 → `23:45`/`24:00`）。
- 故障窗口：`2026-09-07` 的 slot 69..80（`17:00`–`19:45`；`end_time` 为窗口最后时段起点）。
  `is_fault_window` 由 `dt == fault_day && 69 ≤ slot ≤ 80` 计算（不依赖 HBase 是否带标记）。
- 时间戳固定 `+08:00`（`server_time`、`updated_at`）；`data_time` 取 `run_meta.data_time`（缺省 `<dt> 23:45:00`）。

### 4.2 `/health`
- 三源**并发**探测：MySQL `SELECT 1`（不做只读 init，避免额外开销）；HBase `GET /version/cluster`
  （本集群 `GET /version` 为 404；若 `/version/cluster` 返回 404 且 `/version` 200 也判 up，兼容旧 build）；
  Hive 纯 TCP connect。总预算 `CPW_HEALTH_TIMEOUT=1.4s`；未在预算内返回的源记 `down`。
- `status = ok` 仅当：三源均 `up` **且** `run_meta.json` 存在可读；任一源 down 或 run_meta 缺失/损坏 → `degraded`
  （接口仍 **200**；run_meta 缺失时 `updated_at` 退回当前时间 +08:00）。
- `sources.*.latency_ms` 为实测毫秒（一位小数四舍五入到 0.01ms）；down 时也给出耗时。
- 额外：`GET /health`（无前缀）为同一实现，`include_in_schema=False`。

### 4.3 `/kpis`
- 8 张固定顺序：`land_grids, pile_grids, stations, piles, capacity, daily_energy, avg_load_rate, streets`；
  `value` 保持原量纲（`avg_load_rate` 为 0–1 小数），`display` 服务端格式化。
- 主值取自 `ads_kpi` 请求 dt 行（不存在 → 404）；`piles`/`capacity` 主值为**全量**，`sub` 同时声明
  **正常**口径（`piles_normal`、`capacity_normal_kw`）及占比；`stations.sub` 的 V2G 站数来自
  `SELECT COUNT(*) FROM dim_station_info WHERE v2g_capable = 1`（辅助查询失败时副行降级为“V2G 站数据暂不可用”，不影响主值）。
- `avg_load_rate.sub` = `"全量装机口径 · 日充电量/(装机×24h)"`（**不虚构峰值负载率**，不写死 3.46%）。
- `definition` 来自 `catalog.KPI_DEFINITIONS`（`formula/source/note` 均为真实表名与口径）。
- 仅 `avg_load_rate` 的 `tone` 为 `warn`，其余 `default`。

### 4.4 区排名 / 区详情 / 桩型 / 供给结构
- 排名：16 项；`metric` ∈ `energy|avg_power|load_rate|piles|vehicle_pile_ratio`；非空值降序、**null 排最后**、
  同分按区名升序；`rank` 1..16；`is_top3 = rank ≤ 3`。
- `value`：`energy→energy_kwh`、`avg_power→avg_power_kw`、`load_rate`（0–1）、`piles→pile_cnt`、`vehicle_pile_ratio`。
  若某区无桩（`ads_district_daily.load_rate`/`vehicle_pile_ratio` 为 NULL），对应排名指标 `value=null`、`display="—"`、
  `share=null`（`DistrictRankItem.value` 允许 null——见 §8 契约歧义）。
- `share`：仅 `energy`/`avg_power`/`piles` 计算（占比 = 该区值 / 16 区合计，6 位小数）；`load_rate`、`vehicle_pile_ratio` 恒 `null`。
- `summary.suburban_*`：固定郊区 5 区（青浦、松江、奉贤、金山、崇明），**电量占比与桩数占比分开算**
  （以真实数据为准，不写死 9.6% / 0.42%；字段名与语义严格按契约：`suburban_energy_share` = 郊区电量/全市电量，
  `suburban_pile_share` = 郊区桩数/全市桩数）。
- 桩型：`items` 来自 `ads_pile_type_stats`，按 `sort_order`（同档 type 字典序）升序；`groups` 固定
  `ac/dc/v2g/unlimited`（成员列表固定，`v2g_inf` 归 `unlimited`），数量/容量/份额由 items 汇总；
  `callouts` 固定 `ac`、`dc_480`。`capacity_share` = `SUM(rated_power_kw)` 全量口径。
- 供给侧：`operators` 按份额降序；`years` 2019–2026 升序；`statuses` 固定顺序（正常、检修、离线、故障）；
  `operator_range_pp=(max−min)×100`、`year_range_pct=(max−min)×100`，均按实际 share 计算（2 位小数），不夸大。

### 4.5 空间一张图
**指标与缺省**

| 模式 | 可用 metric | 缺省 | `format` | `raw` 单位 / 输出精度 |
|---|---|---|---|---|
| `slot=0` daily | `energy, load_rate, pile_cnt, vehicle_pile_ratio, traffic` | `energy` | energy/rate/count/ratio/traffic | kWh（1 位）/ 0–1（6 位）/ 根（整数）/ 辆·根⁻¹（2 位）/ 辆·日⁻¹（1 位） |
| `slot=1..96` | `charge_load, load_rate, traffic` | `charge_load` | power/rate/traffic | kW（2 位）/ 0–1（6 位）/ 辆（整数） |

- 非法组合（如 `slot=0&metric=charge_load`、`slot=5&metric=energy`、未知 metric）→ **422**；
  `slot>0` 且 `dt != latest_dt` → **422**（契约明确）；`slot=0` 且 snapshot 无该 dt → **404**；`slot` 越界 → 422。
- **无定义值不进 `points`**：`NULL` 的 `load_rate`/`vehicle_pile_ratio`/缺测 `charge_load`/缺测 `traffic` 仅计入
  `stats.undefined` 与 `metric.undefined_count`；`energy`/`pile_cnt`/`traffic` 的 `0` 是有效值，保留并着最低色（`t=0`）。
- `points` 按 `grid_id` 升序；`universe = len(rows)`（日 28,110；分时 5,000）。
- 色阶：`t = round(sqrt(min(max(raw,0), vmax)/vmax), 4)`；`raw<0` 时 `t=0`（保留原始负值）；超出 `vmax` 钳至 `t=1`。
- `vmax`：
  - 优先 `map_scales.json`（`dt` 必须匹配当前 dt 且值 > 0）；缺文件/缺键/值为 0 时**从 MySQL 自算**并缓存（TTL 3600s）：
    daily = `ads_grid_snapshot` 该列非 NULL 值 p99；slot = `ads_grid_15min` 该 dt **全 96 帧**非 NULL 值合并 p99
    （`numpy.percentile(..., 99)` 线性插值；numpy 不可用时用同口径纯 Python 实现）。分时切换 slot 时 `vmax` 恒定。
- `/map/districts`：
  - 16 区名单来自 `dim_district`（即使某区无聚合行也返回并标 undefined）；`stats.universe=16`。
  - 日快照：`energy=Σenergy_kwh`；`load_rate=Σenergy/(Σcapacity×24)`（Σcapacity=0 → null）；
    `pile_cnt=Σpile_cnt`；`vehicle_pile_ratio=Σdaily_vehicle_count/Σpile_cnt`（无桩 → null）；`traffic=Σavg_daily_traffic`。
  - 分时：`charge_load=Σcharge_load_kw`（全缺测 → null）；`load_rate=Σcharge_load/Σcapacity`（未加权日均；
    capacity=0 或无有效负荷 → null）；`traffic=Σvehicle_count`（全缺测 → null）。
  - **`t` 按 16 区聚合值 p99 映射**（不是网格级 `map_scales`）；`items` 按值降序，undefined 在后；`display` 服务端格式化。
- 缓存：`/map/grid` 缓存**序列化 JSON 字节**，键 `(dt, slot, metric, round(vmax,6))`，LRU 24 条（`CPW_MAP_CACHE_MAX`）、
  TTL 600s；`/map/districts` 缓存响应 dict，TTL 120s。流水线重载后缓存最多陈旧一个 TTL（或重启/清缓存）。
- 体积（实测见 §7.2）：28,110 点日帧原始 JSON ≈ **1.04 MB**、gzip-6 ≈ **227 KB**；分时 5,000 点帧 ≈ 175 KB / gzip 48 KB。
  契约“响应 ≤600KB（gzip 前）”在 5 字段/点 × 28,110 点下**数学上不可达**（≈21 B/点预算）；实际采用
  **GZip 中间件（≥1KB 自动压缩）+ 服务端缓存**，线上传输 < 600KB。详见 §8。

### 4.5.1 服务端 display 规则（`app/formatting.py`）
- `energy`（KPI 日充电量 / 区排名 / 街道 Top）：`≥1e8 → "X.XX 亿"`，`≥1e4 → "X.X 万"`（千分位，如 `6,123.5 万`），否则整数；KPI 的 `capacity` 固定 `X.X 万`（单位由 `unit` 声明）。
- `power`（avg_power / peak_load）：`≥1e8 → "X.XX 亿 kW"`，`≥1e4 → "X.X 万 kW"`（如 `15.2 万 kW`），**不足 1 万 kW 时显示 `5,500 kW`**（避免 `0.6 万 kW` 损失有效数字）。
- `vehicle`（车流/车次）：`≥1e8 → "X.XX 亿辆"`，`≥1e4 → "X.X 万辆"`（如 `6.9 万辆`），否则 `X 辆`。
- `piles → "12,345 根"`；`ratio → "2,000.0 辆/根"`；`rate → "1.43%"`（0–1 小数 ×100，2 位）。
- 无定义值统一 `"—"`（如无桩区的 `load_rate`/`vehicle_pile_ratio` 排名与区划地图 item）。
- 前端 `display` 仅作兜底；原始 `value`/`raw` 字段始终保留原量纲。

### 4.6 `/grids/{grid_id}`
- 可选 `dt` 查询参数（缺省 `latest_dt`）；`ads_grid_snapshot` 已覆盖 2026-09-01..09-07。历史日期只读 MySQL 快照，`hbase=null`、`hbase_status="unavailable"`、`sources=["cpw_app.ads_grid_snapshot"]`。最新日主体不存在时尝试 HBase 点查：
  - 主体有、HBase 有行 → `hbase_status="ok"`，`hbase` 为解码后的数值（`veh/chg/charge_load_sum/station_load_sum/pile_cnt/lon/lat` 还原为 float；`charge_load→charge_load_sum`、`station_load→station_load_sum`）；
  - 主体有、HBase 无行/失败 → `hbase=null`，`hbase_status="not_found"|"unavailable"`，主体仍 200；
  - 主体无、HBase 有行 → 200 的 HBase-only 降级结构：`energy_kwh = charge_load_sum×0.25`、`avg_load_kw=energy/24`、
    `avg_daily_traffic=veh`、`vehicle_pile_ratio=veh/pile_cnt`（有桩时）、`sources=["cpw:grid_latest"]`；
    **评分/排名不臆造，为 null**（`gap_score/demand_score/supply_score/idle_score/gap_rank/idle_rank`）；
  - 主体无、HBase 无行/不可用 → **404**。
- `sources` 正常为 `["cpw_app.ads_grid_snapshot","cpw:grid_latest"]`；`data_time` 取 `run_meta.data_time`（缺省 `2026-09-07 23:45:00`）。
- 无桩网格：`load_rate=null`、`vehicle_pile_ratio=null`、`idle_score=null`、`idle_rank=null`，其余（含 `gap_score/gap_rank`）有值。

### 4.7 街道
- `/streets/top`：`metric ∈ energy|peak_load|pile_cnt|vehicle_count`（`limit` 1..50，缺省 10）；
  `ORDER BY <metric> IS NULL, <metric> DESC, street_code ASC`；`total` 为过滤后 `ads_street_daily` 行数（全市 226）；
  `xzq` 可选；**不存在的区 → 200 `items=[]`、`total=0`**（契约“更合适”的选项；见 §8）；区间内无任何街道数据 → 404。
  `display`：energy 万/亿、peak_load 万 kW/kW、pile_cnt 根、vehicle_count 万辆。
- `/streets/{code}` 与 `/streets/{code}/intraday`：未知 code → 404（以 `dim_street` 判定）。
- 街道日内曲线（`/trends/intraday?scope=street`、`/streets/{code}/intraday`）：
  1. `cpw:street_15min` 行键 `{code}|{YYYYMMDD}|{slot:03d}`；先 `GET /cpw:street_15min/{prefix}*` 前缀扫描；
  2. 若该 build 不支持前缀 glob（非 200）→ scanner API（`PUT /cpw:street_15min/scanner` JSON `startRow/endRow` base64 → `GET` 分页 → `DELETE`）；
  3. 仍不行 → 逐行 GET（先探测 slot 1，失败即抛不可用；其余 95 行 8 线程并发）；
  4. **仅当 HBase 返回完整 96 行才采用**（`source="hbase"`）；否则/异常 → 回落 `ads_street_15min`（`source="mysql-fallback"`）。
  - 行键日期先试 `YYYYMMDD`（data-model 约定），无行再试 `YYYY-MM-DD`（兼容）。
  - `CPW_STREET_PREFER_HBASE=false` 可直接跳过 HBase（若 HBase 是原始导出基线而 MySQL 是清洗后数据，建议置 false）。
  - HBase 连接失败/超时立即回落 MySQL（不会做 96 次超时重试）。
  - HBase 字段映射：`veh→vehicle_count`、`chg→charging_vehicle_count`、`load→charge_load_kw`、`station_load→station_load_kw`、`pv→pv_gen_kw`；`street/xzq_name` 仅作兜底，`scope.label` 以 `dim_street` 为准。
  - HBase 支持的列名兼容 `v:veh` 与 `veh` 两种（列名/值均 base64 解码；非 base64 明文自动回退）。

### 4.8 供需匹配
- `potential`：`pile_cnt=0`，`ORDER BY gap_score IS NULL, gap_score DESC, avg_daily_traffic DESC, grid_id ASC`；
  `idle`：`pile_cnt>0`，`ORDER BY idle_score IS NULL, idle_score DESC, load_rate IS NULL, load_rate ASC, grid_id ASC`。
- `total_grids = total_scored = COUNT(*)`（`ads_grid_snapshot` 该 dt；`total_scored` 恒等于全部 28,110）；
  `eligible_count` = 当前方向候选池（potential 23,110 / idle 5,000）；`score` = 当前方向排序分。
- `summary`：`top_n_no_pile`（返回条目中无桩数）、`top_n_avg_load_rate`（返回条目中非空 load_rate 的均值；全空 → null）、
  `pool_count=eligible_count`、`total_grids`。
- `callout` 由返回条目动态生成：potential 实际全为无桩 → “TopN 全部为无桩网格；…”；idle → “TopN 全部为有桩网格；平均负载率 X%；…”。
  空候选池时返回“当前没有 … 候选网格，…榜单为空。”，不会写死与数据不符的结论。
- `/supply-demand/formula` 与 `docs/data-model.md` 1.5 完全一致；额外返回 `demand_score`/`supply_score` 公式块（不影响前端取用）。
  `universe` 按 `latest_dt` 与 28,110 生成。

### 4.9 `/quality`
- 必填键（`ads_data_quality`）见 `services/quality.py::_REQUIRED_KEYS`；缺键 → **503** 且 detail 列出缺失键；空表 → 503。
- `outage.baseline_days`：优先取 `ads_daily_trend` 中故障日之前、非周末非故障日的日期（真实数据为 09-01..09-04）；
  趋势缺失时解析 `peak_baseline_days.note` 中的日期；再不行按 `peak_baseline_days` 数值从配置范围倒推最近工作日。
- `missing[].rate/normal_rate` 保留 6 位小数；`expected/observed` 整数；`normal_rate` 为 09-04 口径。
- `reconciliation.load_vs_pile` **含 `checked_rows`（网侧参与对账总行数）与 `matched_rows`（网侧与桩侧聚合都有的配对数）**
  （lead 2026-12-24 澄清；契约示例的 `matched_rows: 18555489` 是误导）。
  - `checked_rows`：`recon_checked_rows` → `station_ge_charge_checked` → `rows_power` → 兜底 `18555489`；
  - `matched_rows`：`recon_matched_rows`（**缺键时取 0，不 503**）；`mismatch_gt_1kw`、`median_abs_diff_kw`、`max_abs_diff_kw` 仍为必填键。
- `highlights`：全部由实际数值拼装（`bad` / `info` 两种 tone，与契约示例一致）：
  1. 故障窗口缺测 + 峰值差（按 `peak_drop_pct` 正负选择“低估/高估/基本持平”）；`pile/power max ≥5%` 或 `|drop|≥5%` → bad；
  2. 峰值绝对值 + 基线日期 + `peak_drop_pct` 复算；
  3. 电量口径 + 桩/网对账（`配对 X / 网侧 Y 行，中位差 …，最大差 …，>1 kW 失配 …`；失配 >0 → bad）；
  4. `station_load ≥ charge_load` 与夜间光伏不变式（违反 >0 → bad）；
  5. 09-07 三侧缺测率 vs 09-04 正常日；
  6. 7 日网侧缺测率区间（`ads_daily_trend.missing_rate`；趋势缺失时自动省略）。
- `sources` 固定 4 项（与契约示例一致，含 ODS 表名）。
- 不写死任务书示例数字（7.8% / 15.68% / 3.46%）；全部随 `ads_data_quality` 实际值变化（有测试修改指标验证）。

### 4.10 `/forecast`
- 单条 `GROUP BY slot` 条件聚合 SQL 在 MySQL 端完成 96 个 slot 的匹配样本/误差聚合，避免把 48 万行拉进 Python；
  结果整包缓存（TTL 1800s）。SQL 口径：
  - `matched`：`actual_kw IS NOT NULL AND pred_kw IS NOT NULL`；
  - `triple`：`actual_kw、pred_kw、baseline_kw` 均非空（`baseline_*` 与 `n_baseline_pairs` 在这一批样本上算）；
  - `wape = Σ|pred−actual| / Σactual`；`mae = mean|pred−actual|`；`rmse = sqrt(mean((pred−actual)²))`（kW/格·时段）；
  - `baseline_wape = Σ|baseline−actual| / Σactual`（triple 样本）；`baseline_mae`、`baseline_rmse` 同理；
  - `wape_improvement_pp = (baseline_wape − wape) × 100`（**按契约字面公式**；两指标样本略有差异，triple 是 matched 子集）。
- `slots` 96 项：`actual_kw`/`pred_kw` = 匹配网格逐 slot 求和；`baseline_kw` = triple 样本求和，无样本 → null；
  `lower_kw = pred_kw − 1.28×rmse_city_kw`、`upper_kw = pred_kw + 1.28×rmse_city_kw`；`rmse_city_kw = sqrt(mean((Σpred−Σactual)²))`
  按 **96 个 slot** 计算（分母 96；缺失 slot 的求和按 0 计）；`time` 为 slot 起点。
- `model`、`baseline`、`band.method`、`note` 文案按契约原文（`note` 保留契约字面“气候化仅为误差诊断带”）。
- `ads_forecast` 无数据 → 404。`dt` 取 `latest_dt`（该表固定 09-07；接口无 dt 参数）。

---

## 5. 缓存、超时与容错

| 对象 | 位置 | TTL / 容量 | 失效 |
|---|---|---|---|
| `/map/grid` 序列化 JSON 字节 | `app.state.cache`（TTL+LRU） | 600s / 24 条（`CPW_MAP_CACHE_MAX`） | 键含 dt+slot+metric+vmax；TTL 到期逐出；重启清空 |
| `/map/districts` 响应 dict | 同上 | 120s | 键 `(dt, slot, metric)` |
| `/forecast` 响应 dict | 同上 | 1800s | 键 `(forecast, latest_dt)` |
| 自算 p99 `vmax` | 同上 | 3600s | 键 `(vmax, dt, mode, metric)` |
| `map_scales.json` 文件内容 | 同上 | 10s | 流水线更新后 ≤10s 生效 |
| MySQL 会话 | 每请求一个（`LazySession`） | 请求级 | 首次查询才连接；请求结束关闭 |
| HBase HTTP 会话 | 进程级 `HBaseClient` | 连接池 | `trust_env=False`，不走环境代理 |

- 超时预算：前端 6s（地图 4s）。MySQL `connect_timeout=2.0s`（连接失败重试 1 次，间隔 0.08s）、`read_timeout=5.5s`；
  HBase 连接 0.5s / 读 1.2s；健康检查总预算 1.4s。
- **DB 故障**：连接/查询失败 → `DBUnavailableError` → 503 `{"detail": "MySQL 连接失败/查询失败: ..."}`（不泄露密码）。
  校验错误（422/404）在触碰 DB 之前返回（`LazySession` 保证）。
- **HBase 故障**：只降级 HBase 相关字段：`/grids/{id}` → `hbase=null` + `hbase_status="unavailable"`（主体仍 200）；
  街道曲线 → 回落 MySQL（`source="mysql-fallback"`）。不会因 HBase 失败返回 5xx。
- **状态文件缺失**：`/health` → degraded；`/map/grid` 改用 DB 计算 p99；`/grids/{id}` `data_time` 用缺省值；不报错。
- 未捕获异常 → 500 `{"detail": "服务器内部错误"}` + 日志堆栈（`app.main._unhandled_error_handler`）。

## 6. 错误语义

| 场景 | 状态码 | 响应体 |
|---|---|---|
| 成功 | 200 | 契约结构 |
| 未知 dt（格式非法/越界）、未知区/街道/网格、快照表无该 dt 数据、空表（KPI/趋势/预测等） | 404 | `{"detail": "..."}` |
| 非法 metric/direction/scope、`slot` 越界、limit 越界、缺 `id`、非法 slot/metric 组合、分时 + 非最新 dt | 422 | `{"detail": "..."}`（**字符串**，不是 FastAPI 默认的错误数组） |
| MySQL 连接/查询失败、质量指标键缺失、结构/桩型表为空 | 503 | `{"detail": "..."}` |
| 未知路由 / 未知 API 子路径 | 404 | `{"detail": "Not Found"}` |
| 未捕获异常 | 500 | `{"detail": "服务器内部错误"}` |

- `RequestValidationError` 自定义处理器把校验错误压成可读字符串（`参数校验失败：metric: ...`），保持 `{"detail": "..."}` 统一形态。
- 路径参数中的中文（区名）由 FastAPI 自动 URL 解码；前端使用 `encodeURIComponent` 即可。

---

## 7. 测试与联调

### 7.1 单元/端到端测试（不依赖真实库）

```bash
cd backend
.venv/bin/python -m pytest -q          # 168 passed
.venv/bin/python -m compileall -q app run.py
```

- 假库：`tests/fake_db.py` 用内存 SQLite 建齐 **20 张表**并生成合成数据（16 区 / 32 街道 / 80 网格 / 30 有桩网格 / 600 桩 /
  30×96 预测与分时 / 2,880+ 行等），刻意保留真实结构特征：5 个郊区、崇明全区无桩（区级 load_rate/车桩比 NULL）、
  故障窗口缺测、gap 同分按车流降序、idle 同分按负载率升序、forecast 三种样本集不同、quality 指标键动态变化。
- 测试通过 `TestClient` 走完整 FastAPI 栈（Pydantic 响应校验、异常处理、GZip、静态 SPA）。
  期望值由测试对同一 SQLite 连接做**独立 SQL/暴力计算**，不复制服务层逻辑、不写死魔数（格式化示例除外）。
- 覆盖：`test_helpers.py`（纯函数/格式化/分位数/口径目录）、`test_health_meta.py`（health 三源/降级/run_meta 缺失/OpenAPI 19 路径/
  错误语义/静态 SPA/路径穿越）、`test_core.py`（kpis/trends/intraday city·district·street + HBase 优先/回落/未知/校验/街道 top·detail）、
  `test_districts_structure.py`（5 指标排名逐字段、summary、无桩区 null、区详情、桩型 12 类/4 组/2 callout、供给侧三组与极差）、
  `test_maps.py`（8 指标 daily/slot 逐点、undefined/zero、vmax 文件与 p99 回退、缓存/gzip、16 区聚合、grids 各 HBase 状态）、
  `test_supply_quality_forecast.py`（供需两方向排序/同分/动态 callout/空池、formula、quality 全部键与动态 highlights、缺键 503、
  recon 可选键、forecast 指标/96 槽/误差带/缓存逐项暴力复算）、`test_hbase_client.py`（仿真 HBase REST：base64、前缀扫描、
  scanner、逐行兜底、dashed 日期、未知/不可达、/version/cluster 与 /version 兜底、/health 真实 ping）。
- 运行环境：本地 Python 3.14 + 锁定依赖；代码不使用 3.11+ 语法（`from __future__ import annotations` / `X | None` 运行期由
  Pydantic 处理），目标 3.10。

### 7.2 地图帧基准

```bash
.venv/bin/python scripts/bench_map_payload.py
```

合成 28,110 点（真实 `build_map_grid` + `MapGridResponse` 校验/序列化，2026-12 本地实测）：

| 帧 | points | 原始 JSON | gzip-6 | 构建 | 校验+序列化 |
|---|---|---|---|---|---|
| daily energy（28,110 网格） | 28,110 | **1,040.8 KB** | **227.3 KB** | 130 ms | 35 ms |
| slot charge_load（5,000 网格，缺测 556） | 4,444 | **175.2 KB** | **48.2 KB** | 10.6 ms | 5.2 ms |

> 生产首次请求还包含 MySQL 查询时间（约 100–400ms，取决于负载）；缓存命中后仅剩 JSON 写出。
> 日帧原始 JSON 无法满足 600KB；gzip 后满足（见 §8 第 1 条）。

### 7.3 真机联调（部署到服务器后）

```bash
# 在服务器（或经隧道）任意有 requests 的 Python 环境：
python scripts/smoke_live.py --base http://127.0.0.1:8000
# 公网/本机也可：python scripts/smoke_live.py --base http://116.63.111.56:8000
```

> 本部署 Web 监听 `0.0.0.0:8000`，UFW 已按用户要求卸载（无主机防火墙）；公网 `116.63.111.56:8000`、Tailscale `100.64.0.1:8000`、内网 `192.168.0.168:8000`、回环 `127.0.0.1:8000` 均可达；无需 SSH 隧道。`run.py` 默认值与环境变量均为 `0.0.0.0`。当前无认证/TLS，且实测 3306/8085/8088 等后端端口也公网可达；应立即用云安全组或恢复主机防火墙收紧。

`smoke_live.py` 只读地调用全部 19 个端点 + 错误语义，校验结构/计数/排序/取值范围（28,110 点、5,000 分时、96 时段、
12 桩型、16 区、226 街道、quality checked/matched、forecast 匹配数 >0 等），并打印实际 KPI、区 Top3、桩型占比、
郊区 share、quality highlights 与 forecast 指标，便于对照验收。结构错误退出码 1；`/health` degraded 仅告警。

联调时建议重点核对（与真实数据一致性）：
1. `/health` 三源 up、`data.updated_at` 为流水线真实完成时间；
2. `/kpis` 的 8 个值与 `ads_kpi` 一致，`/kpis.avg_load_rate.sub` 无虚构峰值；
3. `/districts/ranking` 的 `summary.suburban_energy_share`（≈电量占比）与 `suburban_pile_share`（≈桩数占比）方向/量级符合实际；
4. `/quality` highlights 使用实际故障窗口缺测与峰值差（lead 数据：桩侧 18.24–18.62%、网侧 16.78–17.02%、峰值低估约 15.6%）；
5. `/map/grid?slot=0` 的 `points` 数 = 28,110；`slot` 帧 universe = 5,000；`vmax` 与 `map_scales.json` 一致；
6. `/grids/{id}` 的 `hbase_status` 为 `ok`（`cpw:grid_latest` 已装载）；
7. `/streets/{code}/intraday` 的 `source`：HBase 完整 96 行 → `hbase`，否则 `mysql-fallback`；
8. `/forecast` 的 `n_grid_slot`、`n_baseline_pairs` 与 `wape` 等与流水线 `forecast_meta.json`（若有）量级一致
   （后端独立复算，不读取该文件；`wape_improvement_pp` 按契约字面 `(baseline_wape − wape)×100`）。

---

## 8. 假设、契约歧义与已知取舍

1. **`/map/grid` 600KB（gzip 前）不可达**：契约同时要求 5 字段/点 × 28,110 点（日快照全量）与 ≤600KB 原始 JSON，
   而实测原始 ≈1.04MB（≈38 B/点）。保留契约点结构与全部 28,110 点（数据完整性优先），通过 **GZip（≥1KB，
   compresslevel=6）+ 服务端缓存序列化字节** 把线上体积压到 ≈227KB；`Content-Encoding: gzip`。前端 `fetch` 自动解压，
   无需改动；若需进一步减小原始体积，可调低 `t` 小数位（当前 4 位）、`lon/lat` 5 位、raw 按指标精度（已做）。
2. **7 天网格数据（2026-12-25 扩展）**：`ads_grid_snapshot` 196,770 行、`ads_grid_15min` 3,360,000 行，覆盖 2026-09-01..09-07；`/map/grid`、`/map/districts`（含 `slot=1..96`）、`/supply-demand`、`/grids/{id}?dt=` 均支持 7 天。历史日期仅 MySQL 快照（无 HBase `cpw:grid_latest`，`hbase_status="unavailable"`）。`/quality`、`/forecast` 仍固定 `latest_dt`（09-07），前端已明确标注“固定 09-07”；桩型结构/供给侧结构为全量静态口径。
3. **`/streets/top` 的 `xzq` 不存在**：契约同时写“非法/不存在 → 422/404”与“不存在的区返回空列表更合适（200 items=[]）”。
   采用后者：**200 + `items=[]` + `total=0` + `scope={xzq,label}`**；不存在的街道代码（路径参数）仍 404。
4. **区排名中的 null**：`load_rate` / `vehicle_pile_ratio` 指标下，无桩区（真实数据 16 区均有桩，故通常不触发）的
   `ads_district_daily` 值为 NULL；此时 `value=null`、`display="—"`、`share=null`，排最后。`DistrictRankItem.value` 因此允许 null。
   其余 14 个字段照常返回。
5. **`/quality` 的 `baseline_days`**：契约示例只列了 2 个日期，但正文/数据模型明确为前 4 个工作日（09-01..09-04）。
   取 `ads_daily_trend` 中故障日前的工作日（4 个）；趋势表缺失时解析 `peak_baseline_days.note`。
6. **`/quality` 的 `load_vs_pile`**：按 lead 澄清新增 `checked_rows`（网侧总行数），`matched_rows` 取 `recon_matched_rows`
   （配对数，约 3.1M；**不是** 18,555,489）。`recon_matched_rows` 缺键时取 0 不报错；`recon_checked_rows` 缺键依次回退
   `station_ge_charge_checked` → `rows_power` → 18,555,489。该新增字段已加入 Pydantic 模型，前端可展示
   “配对样本 X / 网侧 18,555,489 行 · 中位差 … · >1kW … 条”。
7. **`/kpis` 的 `avg_load_rate.sub`**：不使用任务书/契约示例里的“峰值 3.46%”（与真实数据不符，且 ads_kpi 无该字段）；
   改为 `"全量装机口径 · 日充电量/(装机×24h)"`。V2G 站数取 `dim_station_info.v2g_capable=1`（真实 3,995）。
8. **`/forecast` 的 `wape_improvement_pp`**：按契约字面 `(baseline_wape − wape)×100`；`baseline_*` 在
   `actual,pred,baseline` 均非空的 triple 子集上计算，而 `wape` 在 `actual,pred` 的 matched 全集上计算。两者样本略有差异
   （基线额外缺测）；若验收希望“同批样本对比”，可改为 triple 子集上重算 `wape` 后再相减（当前遵循契约字面）。
9. **`/forecast` 的 `rmse_city_kw`**：按“96 个 slot”分母固定 96；若某 slot 无任何匹配样本，其求和按 0 参与（本数据集
   96 个 slot 均有匹配样本，不受影响）。误差带对所有 96 个 slot 套用同一 `±1.28×rmse_city`（故障窗口不特殊调整）。
10. **`/forecast` 契约 `note`**：保留契约原文“气候化仅为误差诊断带，不是概率置信区间”（疑为“误差带”的笔误）；
    如前端/文档需要可统一修改该字符串。
11. **`/streets/{code}` 与 `/grids/{id}` 的 `dt`**：均为可选 `dt`（缺省 latest）；`/grids/{id}` 历史日期仅返回 MySQL 快照（无 HBase 行）。
12. **HBase 街道数据口径**：契约要求优先 HBase；若 HBase 为原始导出基线、与清洗后 MySQL 不一致，可设
    `CPW_STREET_PREFER_HBASE=false` 强制回落 `ads_street_15min`。默认 `true`。仅当 HBase 返回**完整 96 行**才采用；
    部分行/空/异常均回落 MySQL，保证 `slots` 恒为 96 项、`source` 明确。
13. **HBase 访问方式的不确定性**：不同 HBase REST build 对前缀 glob（`GET /table/prefix*`）与 JSON scanner 的支持不同。
    实现按 前缀扫描 → scanner → 逐行 三级兜底；对不可达/超时立即抛 `HBaseUnavailable`（不重试 96 次）；行键日期兼容
    `YYYYMMDD` 与 `YYYY-MM-DD`；列名兼容 `v:x` / `x`；值/列名/行键 base64 解码失败自动按明文处理。已用本地仿真服务验证三种路径。
14. **`ads_grid_15min` 分时地图的 lon/lat**：该表无坐标，`JOIN ads_grid_snapshot`（同 dt）取 lon/lat；若快照未装载而分时表有行，
    当前会因 JOIN 无结果返回 404（流水线两表均全量装载，正常不触发）。
15. **`/map/districts` 分时 `load_rate`**：契约只给出日级公式 `Σenergy/(Σcapacity×24)`；分时使用 `Σcharge_load_kw/Σcapacity_kw`
    （按装机加权的瞬时负载率，等价于按 capacity 加权的网格级 load_rate 之和），无有效负荷或 capacity=0 → undefined。
16. **`traffic` 语义**：日级为 `Σ avg_daily_traffic`（日均车流）；分时为 `Σ vehicle_count`（辆/时段）；区级/街道级按网格/街道求和。
17. **`/map/districts` 的 `vmax`**：按 16 区聚合值自身的 p99（不是 `map_scales.json` 的网格级 p99）；2 个及以上有效区才有意义。
18. **`/health` 的 degraded 语义**：`ok` 需三源均 up **且** `run_meta.json` 存在可读；run_meta 缺失时 `updated_at` 为当前时间，
    并按契约“保持 degraded 语义”置 `degraded`。仅 HBase 不可用不会使业务接口 5xx。
19. **CORS**：默认 `*`（只读 GET，无凭据）；生产同源部署无影响。如需收紧，设 `CPW_CORS_ORIGINS=http://116.63.111.56:8000`（公网直连时的实际浏览器 Origin）。
20. **地图帧缓存 vs 流水线重载**：帧缓存键含 `vmax` 与 dt/slot/metric，TTL 600s；`map_scales.json` 更新后 ≤10s 被读取，
    但已缓存的旧 vmax 帧会保留至 TTL/清缓存。重载流水线后若需立即生效，重启服务即可（或等 TTL）。
21. **`/pile-types` / `/supply-structure` 的固定条数**：完全以 `ads_pile_type_stats` 12 行 / `ads_supply_structure` 18 行为准
    （不合成缺失行）；表为空 → 503。若流水线行数不足，`/pile-types` 的 `items` 会少于 12，请以流水线校验为准。
22. **`/districts/{name}` 的 `street_cnt`**：以 `dim_street` 实测计数为准（与 `ads_district_daily.street_cnt` 应一致；不一致时用实测）。

---

## 9. 只读与安全

- MySQL：使用 `cpw_api` 账号；每个连接 `SET SESSION TRANSACTION READ ONLY`；代码中只有 `SELECT`（列名/表名均为静态白名单，
  所有用户输入经参数化 `%s` 绑定；`metric`/`direction`/`scope` 由 `Literal` 校验，排序字段由静态映射选择）。
- HBase：仅 GET 前缀/单行与 scanner 的 PUT/GET/DELETE（scanner 是只读扫描所需的会话操作，不写数据）。
- 无密码入库：`CPW_DB_PASSWORD` 仅环境变量；`.env` 被 `.gitignore` 忽略；日志不打印密码/连接串密码；
  503 detail 仅含 MySQL 错误摘要（最多 180 字符）。
- 静态文件：对 `CPW_STATIC_DIR` 做 resolve + 目录包含校验，防路径穿越；API 命名空间不被 SPA 回退吞掉。
- 无外部 CDN/字体/瓦片依赖；后端自身不发起除 MySQL/HBase 外的网络请求。

---

## 10. 待联调 / 已知风险

- **真实 MySQL 字段/类型差异**：仅按 `docs/data-model.md` 编写 SQL；若流水线列名/类型有偏差（如 `ads_data_quality` 缺键、
  `ads_pile_type_stats.sort_order` 不同、`ads_forecast` 行数不足），对应端点会返回 503/404 并在 detail 指出表/键名。
  用 `scripts/smoke_live.py` 可快速定位。
- **HBase 前缀 glob 在本集群 2.5.10 的实际行为**：Lead 反馈 REST 已 up、表装载中；本地仿真验证了三种访问方式。
  若前缀 GET 返回非预期格式，会自动走 scanner/逐行；如仍失败会回落 MySQL（`source="mysql-fallback"`），不会 5xx。
- **`ads_kpi` 的 V2G 站数**：不在 ads_kpi 中，来自 `dim_station_info`（真实期望 3,995）；若字段取值为 1/0 以外的编码，
  `v2g_capable = 1` 可能不匹配，需与流水线确认（data-model 为 TINYINT）。
- **`peak_drop_pct` 的数值口径**：后端不重算，直接取 `ads_data_quality.peak_drop_pct`；若流水线写的是“前 4 个工作日”以外的基线，
  highlights/outage 会如实反映该值（`baseline_days` 由趋势表给出）。
- **首次 `/forecast` 冷启动**：480k 行 `GROUP BY slot` 的耗时取决于 MySQL 负载；缓存后二次请求为毫秒级。
  若首次超过前端 6s，可调大前端超时或由运维预热（`curl /api/v1/forecast`）。
- **多 worker**：进程内缓存不共享；每 worker 独立缓存（内存可控：`CPW_MAP_CACHE_MAX×≈1MB`）。单 worker 足以支撑大屏。
- 未实现鉴权/限流（内网只读大屏，契约未要求）；如需可在反向代理层加。

---

## 11. 关键实现索引（排查用）

| 关注点 | 文件 |
|---|---|
| 路由/参数/OpenAPI | `app/api.py` |
| 环境变量/缺省 | `app/config.py` |
| SQL 与派生计算 | `app/services/*.py` |
| KPI 副行/V2G/显示格式 | `app/services/core.py::get_kpis`、`app/formatting.py` |
| 地图 `t/vmax/undefined/zero`、区聚合 | `app/services/maps.py`、`app/services/scales.py` |
| 供需排序/callout | `app/services/supply_demand.py` |
| 质量键/动态 highlights | `app/services/quality.py` |
| 预测 SQL 聚合/误差带 | `app/services/forecast.py` |
| HBase 解码/扫描策略 | `app/hbase.py` |
| 静态 SPA | `app/main.py::_register_static_routes`、`resolve_static_dir` |
| 异常处理 | `app/main.py::_register_exception_handlers`、`app/errors.py` |
| 假库/测试替身 | `tests/fake_db.py`、`tests/fakes.py` |

---

*最后更新：2026-12-24（backend 交付版本 1.0.0）。契约以 `docs/api-contract.md` 为准；本文档记录实现口径与歧义取舍。*
