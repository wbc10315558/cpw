# 分工说明（交付版）

> 本项目的开发由 Agent Teams 协作完成：1 名 Lead（系统架构与集成）+ 3 名并行工程师。下表按实际模块与文件归属记录，等价于任务书 D6 的分工说明。若用于课程提交，请项目负责人按真实成员姓名替换“角色”并在文末签字。

## 1. 角色与职责

| 角色 | 负责人 | 负责模块 / 文件 | 主要交付 |
|---|---|---|---|
| Lead / 架构与集成 | Lead Agent（root） | `docs/architecture.md`、`docs/api-contract.md`、`docs/data-model.md`、`docs/operations.md`、`docs/audit.md`、`docs/acceptance.md`、`docs/CPW-D4-设计说明.pdf`、`docs/d4/`、`deploy/`、`ops/`、`README.md` | 版本选型与约束落地；Hadoop/Hive/HBase/MySQL/Java 原生部署；systemd 化与 UFW 安全；审计网关与定时镜像；接口/数据模型契约；服务部署、集成验收、性能与安全测试；D4 设计说明 PDF；最终评审与提交 |
| 后端工程师 | backend agent | `backend/`（`app/`、`tests/`、`requirements.txt`、`README.md`） | FastAPI + Pydantic v2；20 个 `/api/v1` 接口；MySQL 只读查询；HBase REST 点查与街道扫描；健康检查/降级；指标格式化；预测指标与质量摘要；单元测试 |
| 前端工程师 | frontend agent | `frontend/`（`src/`、`public/`、`index.html`、`package.json`、`vite.config.*`、`tests/`、`screenshots/`） | Vue 3 + Vite + ECharts 5；1920×1080 五区舞台与等比缩放；28,110 点空间一张图、区划聚合、96 帧播放；KPI/口径浮层；左/右/底部全部面板；联动与容错；三分辨率与交互自测 |
| 数据平台工程师 | pipeline agent | `data-pipeline/`、`docs/metrics.md`、`docs/data-lineage.md` | Hive DDL/DWD/DWS/ADS SQL；HDFS 原始层；清洗与聚合；评分（缺口/闲置）；星期感知预测；数据质量与对账；MySQL 20 表装载；HBase 3 表装载；状态文件与校验报告 |

## 2. 交接与协作接口

1. **Lead → 全员**：`docs/api-contract.md`（接口字段、单位、格式化、容错约定）与 `docs/data-model.md`（20 张 MySQL 表、HBase RowKey、状态文件、评分/预测公式）是唯一权威契约。
2. **Pipeline → Backend**：`cpw_app` 20 张表与状态文件；HBase REST 可读的 3 张表；`docs/data-lineage.md` 逐表映射。
3. **Backend → Frontend**：`/api/v1/*` JSON（Pydantic response models）、`/docs` OpenAPI；错误语义 404/422/503；HBase 降级字段。
4. **Lead → 集成**：将 `backend/`、`frontend/dist` 部署到 `/data/cpw/web`；配置 `cpw-web.service`；真实数据 E2E、并发/容错/性能测试；核对页面数字与 MySQL/Hive 表。
5. **审计**：所有远程操作经 `ops/bd.py`，输入/输出落盘 `ops/audit/`；服务端镜像由计划任务定时同步（`docs/audit.md`）。

## 3. 变更控制

- 文件写入范围：backend `backend/**`；frontend `frontend/**`；pipeline `data-pipeline/**`、`docs/metrics.md`、`docs/data-lineage.md`；Lead 其余。
- 任何口径/字段变更先改契约文档，再同步 backend / frontend / pipeline；Lead 最终核对三方一致。
- 代码与文档提交到 Git；大数据、密钥、运行日志与审计记录不提交；`README.md` 与 `docs/acceptance.md` 记录最终验收数字。

## 4. 审核与签字

| 角色 | 审核范围 | 确认 |
|---|---|---|
| Lead / 架构与集成 | 架构、安全、审计、接口契约、集成验收、最终文档 | 已审核（电子交付） |
| 后端工程师 | API 契约、查询正确性、异常处理、测试 | 已提交并自测 |
| 前端工程师 | 版式、图表规范、交互、性能、三分辨率 | 已提交并自测 |
| 数据平台工程师 | Hive 链路、评分/预测、20 表/3 表装载、校验 | 已提交并校验 |

> 课程提交如要求“组长签字 / 成员签字”，请在此处补充真实姓名与日期：  
> 组长：____________________  日期：____________  
> 成员：____________________  日期：____________
