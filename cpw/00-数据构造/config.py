# -*- coding: utf-8 -*-
"""车桩网实训数据 · 全局配置

所有生成脚本共用此文件; 修改规模/日期/种子只需改这里。
数据口径: 与《数据结构对接包》四张表结构 (grid 18列 / vehicle 8列 / charge_predict 55列 / power 9列) 对齐。
"""
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # 车桩网实训/
DATA_DIR = os.path.join(BASE, "01-数据")
GEO_DIR = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------- 时间口径
# 一周: 周二 ~ 下周一 (完整工作日+周末双模式, 可做周内预测)
DATES = ["2026-09-01", "2026-09-02", "2026-09-03", "2026-09-04",
         "2026-09-05", "2026-09-06", "2026-09-07"]
SLOTS_PER_DAY = 96                 # 15 分钟粒度, slot 1..96

# ---------------------------------------------------------------- 空间口径
CELL_METERS = 500                  # 标称 500m 网格
NCOL = 214                         # x_row 0..213, 自西向东
NROW = 264                         # y_row 0..263, 自北向南
N_GRIDS = 28110                    # 平台全量网格数 (上海陆域, 海面剔除)
GRID_COVER_RATIO = 0.4976          # 28110 / (264*214)
LAND_BUFFER_DEG = 0.010            # NE10m 陆地掩膜外扩约 1.1km 作近岸带
BBOX = dict(lon0=120.8568, lat0=30.67559)   # 网格原点 = 上海行政边界西南角

# ---------------------------------------------------------------- 业务口径
N_PILE_GRIDS = 5000                # 有充电桩的网格数 (固定契约)
VEHICLE_TYPES = ["出租车", "网约车", "私家车", "重型卡车", "轻重型卡车", "公交车"]
PILE_TYPES = [                     # 12 种桩型 (与 charge_predict 55 列前缀一致)
    "v2g_30", "v2g_60", "v2g_120", "v2g_inf",
    "ac",
    "dc_30", "dc_60", "dc_120", "dc_250", "dc_480", "dc_1k", "dc_inf",
]
PILE_RATED_KW = {                  # 额定功率 kW (单桩)
    "v2g_30": 30, "v2g_60": 60, "v2g_120": 120, "v2g_inf": 150,
    "ac": 7,
    "dc_30": 30, "dc_60": 60, "dc_120": 120, "dc_250": 250,
    "dc_480": 480, "dc_1k": 1000, "dc_inf": 600,
}
OPERATORS = ["国网电动", "特来电", "星星充电", "云快充", "小桔充电", "蔚来的"]

# ---------------------------------------------------------------- 稀疏/脏数据口径
MISS_PILE_ROW = 0.015              # 桩侧: 每 (网格,时刻) 整行缺失概率
MISS_PILE_DAY = 0.010              # 桩侧: 某网格整天离线概率
MISS_VEHICLE_ROW_DAY = 0.020       # 车侧: 白天 (网格,时刻) 缺失概率
MISS_VEHICLE_ROW_NIGHT = 0.040     # 车侧: 夜间 (网格,时刻) 缺失概率
MISS_POWER_ROW = 0.015             # 网侧: (网格,时刻) 缺失概率
OUTAGE_DAY_IDX = 6                 # 第 7 天 (周一) 晚高峰发生平台级采集故障
# 注意两套编号: 循环变量 slot 从 0 起（0..95），写盘时 +1 记为 slot 1..96。
# 此处 (68, 79) 是循环下标，对应写盘后的 slot 69..80，即 17:00~19:45。
OUTAGE_SLOT = (68, 79)             # 循环下标 68..79 → 输出 slot 69..80 = 17:00~19:45
OUTAGE_RATIO = 0.15                # 故障期间 15% 网格缺测

DIRTY_NEG_POWER = 0.0008           # 脏数据: 负功率
DIRTY_OUTLIER = 0.0015             # 脏数据: 功率异常放大 (约 10 倍)
DIRTY_DUP_VEHICLE = 0.0004         # 脏数据: 车侧重复行
DIRTY_BAD_GRID = 0.0004            # 脏数据: grid_id 不在网格主数据中

SEED = 20260905
OUT_PILE = os.path.join(DATA_DIR, "ods", "pile")
OUT_VEHICLE = os.path.join(DATA_DIR, "ods", "vehicle")
OUT_POWER = os.path.join(DATA_DIR, "ods", "power")
OUT_DIM = os.path.join(DATA_DIR, "dim")

# 网格 id -> 城市化等级 由 build_1_grid 产出: dim/sh_grid_500m.csv
GRID_DIM_FILE = os.path.join(OUT_DIM, "sh_grid_500m.csv")
