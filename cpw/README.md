# 车桩网实训数据构造 + 大屏任务书

> 交付包 · v1.0（2026-12-07）
> 内容：**一周全量车桩网数据的生成代码** + **《大数据可视化》期末大作业任务书**
> 用途：从零复现数据环境；直接下发学生作业要求

---

## 一、包内有什么

```text
cpw-数据构造与任务书-20261207/
├── 00-数据构造/                  ← 数据生成代码（6 个脚本 + 地理底图）
│   ├── config.py                 全局配置（规模、日期、种子、脏数据比例）
│   ├── build_1_grid.py           网格主数据 28,110 格
│   ├── build_2_pile.py           充电站 11,401 座 / 充电桩 56,708 根
│   ├── build_3_vehicle.py        车侧 3,615 万行
│   ├── build_4_power.py          桩侧 + 网侧各 1,855 万行
│   ├── build_5_hbase.py          街道级导出（HBase 实训用）
│   ├── verify_data.py            全量校验
│   ├── make_map_svg.py           底图 SVG（可选）
│   ├── geo_shanghai_districts.geojson   16 区界（GCJ-02）
│   ├── ne_land.json              陆地掩膜（用于剔除海面网格）
│   ├── pcas-code.json            行政区划代码
│   ├── streets_geo.json / streets_polys.json   226 街道边界
│   ├── grid表结构.json           网格 18 列结构定义
│   ├── 校验结果.json             本机跑出的校验结果
│   └── 校验结果.reference.json   验收基线（对照用）
├── 01-数据/                      ← 输出目录
│   └── 数据字典.md               所有输出表的字段说明
├── 02-大屏任务书/
│   ├── 任务书.md                 学生作业要求（含 10 张页面参考图）
│   ├── 设计规范.md               视觉设计规范
│   └── 图/                       任务书引用的 10 张参考图
├── runtime/python/               ← 内置 Python 3.10 + 依赖（开箱即用）
├── run_all.sh                    一键生成
├── check_env.sh                  环境自检
├── requirements.txt              依赖清单（如需自建环境）
└── README.md                     本文
```

---

## 二、快速开始

### 2.1 一键生成（推荐）

```bash
tar -xzf cpw-数据构造与任务书-20261207.tar.gz
cd cpw-数据构造与任务书-20261207
chmod +x run_all.sh check_env.sh

./check_env.sh     # 自检：解释器、依赖、glibc、磁盘
./run_all.sh       # 生成全部数据
```

`run_all.sh` 会检查磁盘空间（≥6 GB），然后依次执行 6 个阶段，全程约 20~40 分钟。

### 2.2 分步执行

顺序不能颠倒（后一步依赖前一步的维表）：

```bash
cd 00-数据构造
../runtime/python/bin/python3.10 build_1_grid.py       # 1. 网格
../runtime/python/bin/python3.10 build_2_pile.py       # 2. 站与桩
../runtime/python/bin/python3.10 build_3_vehicle.py    # 3. 车侧
../runtime/python/bin/python3.10 build_4_power.py      # 4. 桩侧 + 网侧
../runtime/python/bin/python3.10 build_5_hbase.py      # 5. 街道级导出
../runtime/python/bin/python3.10 verify_data.py        # 6. 校验
```

### 2.3 只用任务书

如果不需要重新生成数据，直接取：

- `02-大屏任务书/任务书.md` —— 学生作业要求
- `02-大屏任务书/设计规范.md` —— 视觉规范
- `02-大屏任务书/图/` —— 10 张页面参考图（用 Markdown 软件打开任务书可正常显示）

---

## 三、环境要求

| 项 | 要求 |
|---|---|
| 系统 | Linux x86_64，glibc ≥ 2.17（CentOS 7 / Ubuntu 18.04 及以上） |
| Python | **包内自带**，无需安装（`runtime/python/bin/python3.10`，3.10.15） |
| 依赖 | **包内自带**：numpy 2.2.6 / pandas 2.2.3 / shapely 2.1.1 |
| 磁盘 | 可用空间 ≥ 6 GB（输出约 3.7 GB） |
| 权限 | 无需 root |
| 网络 | **不需要**（完全离线） |

> Windows / macOS 用户：数据构造脚本依赖 Linux 运行时。建议在 WSL2（Ubuntu 22.04）或 Docker 容器中执行；任务书本身在任何系统都能打开。

---

## 四、输出与验收基线

### 4.1 主要输出

```text
01-数据/dim/sh_grid_500m.csv          28,110 行 × 18 列
01-数据/dim/pile_info.csv             56,708 行
01-数据/dim/station_info.csv          11,401 行
01-数据/dim/grid_pile_profile.csv     21,709 行
01-数据/ods/vehicle/dt=20260901/...  7 天，共 3,615 万行
01-数据/ods/pile/dt=20260901/...     7 天，共约 322 万行
01-数据/ods/power/dt=20260901/...    7 天，共 1,856 万行
01-数据/hbase/                       街道级导出（226 街道）
```

字段说明见 `01-数据/数据字典.md`。

### 4.2 校验基线

`verify_data.py` 会输出 `00-数据构造/校验结果.json`，与包内 `校验结果.reference.json` 对照，数字应完全一致：

| 项目 | 基线 |
|---|---|
| 网格主数据 | 28,110 行 × 18 列；16 个行政区、226 个街道/镇、357 个大网格 |
| 有桩网格 / 桩 / 站 | 5,000 / 56,708 / 11,401 |
| 车侧 | 36,151,694 行；坏 `grid_id` 14,457 行（**故意保留**） |
| 桩侧 | 55 列；负功率 232 行（**故意保留**） |
| 网侧 | 18,555,489 行 |
| 桩侧不变式 | `t = o + f` 违反 0 行 |
| 车桩网对账 | `charge_load` vs Σ桩侧 `_p`：中位差 0.000 kW |
| 总输出 | 约 3,728 MB，最大文件 `vehicle_15min.csv` 约 2,116 MB |

> **注意**：车侧的坏 `grid_id`、桩侧的负功率等是**刻意注入的脏数据**，用于训练学生的数据清洗能力。校验脚本报告它们的存在是正常的，不应"修复"。

### 4.3 可复现性

生成结果由 `config.py` 中的 `SEED = 20260905` 决定。**同版本依赖环境下结果完全一致**；换 pandas/shapely 版本可能有细微差异（浮点运算、随机抽样实现），故锁定版本。

---

## 五、关键配置说明

改 `00-数据构造/config.py` 即可调整规模与口径：

```python
DATES = ["2026-09-01", ..., "2026-09-07"]   # 日期范围
N_GRIDS = 28110                              # 网格数
N_PILE_GRIDS = 5000                          # 有桩网格数
SEED = 20260905                              # 随机种子

# 稀疏与脏数据
MISS_PILE_ROW = 0.015        # 桩侧整行缺失概率
MISS_VEHICLE_ROW_DAY = 0.020 # 车侧白天缺失
DIRTY_NEG_POWER = 0.0008     # 负功率注入比例

# 平台故障窗口（第 7 天晚高峰）
OUTAGE_DAY_IDX = 6
OUTAGE_SLOT = (68, 79)       # 循环下标 → 输出 slot 69..80 = 17:00~19:45
OUTAGE_RATIO = 0.15
```

### ⚠️ 关于 `OUTAGE_SLOT` 的编号

`build_4_power.py` 中的循环变量 `slot` 从 **0** 开始（0..95），写盘时 **+1** 记为 `slot 1..96`。

因此 `OUTAGE_SLOT = (68, 79)` 对应的是**输出文件里的 slot 69..80**，时间范围 **17:00~19:45**。

数据字典中写作"17:00–20:00"是取整说法；以输出数据实测为准（slot 68 缺测率 0.15%，slot 69 骤升至 15.79%，slot 81 回落至 0.01%）。

---

## 六、常见问题

| 症状 | 原因 | 处理 |
|---|---|---|
| `GLIBC_2.xx not found` | 系统 glibc 低于 2.17 | 换 Ubuntu 18.04 / CentOS 7 以上 |
| `Permission denied` | 脚本无执行权限 | `chmod +x run_all.sh check_env.sh` |
| 磁盘不足 | 输出约 3.7 GB | `df -h .` 检查，预留 6 GB |
| `ModuleNotFoundError: shapely` | 误用了系统 python3 | 用 `run_all.sh` 或 `runtime/python/bin/python3.10` |
| 重复生成 | 脚本会覆盖同名文件 | 先移走 `01-数据/` 保留旧结果 |
| 校验数字对不上 | 依赖版本不同 | 用包内 `runtime/`，不要自建环境 |

---

## 七、与《大数据可视化》大屏作业的关系

数据构造是本作业的**上游**：`01-数据/` 的输出被导入 Hadoop/Hive/HBase 集群，再经离线加工形成 `cpw_app` 库的服务表，供大屏后端查询。

```text
00-数据构造（本包）  →  01-数据/*.csv  →  Hive/HBase 集群  →  cpw_app 服务表  →  大屏 API  →  大屏页面
```

学生拿到的是**已导入集群的环境**，不需要自己跑数据构造。本包的作用是：

1. **教师**：在集群重建/迁移时从零复现数据；
2. **溯源**：回答"这个字段是怎么生成的"（如为什么无桩网格的 `chg` 恒为 0）；
3. **调整**：需要改规模或日期时，改 `config.py` 重跑。

任务书 §八「数据资产清单」列出的表，全部可追溯到 `00-数据构造/` 的某个脚本。

---

## 八、版本

| 项 | 版本 |
|---|---|
| 包版本 | v1.0（2026-12-07） |
| 数据生成代码 | 2026-10-22 基线 + 2026-12-07 注释修正 |
| Python | 3.10.15（python-build-standalone） |
| numpy / pandas / shapely | 2.2.6 / 2.2.3 / 2.1.1 |
| 任务书 | v2.0（2026-12-07） |
