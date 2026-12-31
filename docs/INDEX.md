# 项目文档与目录总索引（Master Index）

> **适用版本**：AI Compute Economics Monitor **v5 · Schema v5 · Public Read-Only MCP v2.0.0**（最后校对：`2026-12-31`）
> 本索引作为项目唯一权威导航入口，区分「当前有效规范」与「历史归档文档」，避免旧版本表述造成干扰。

---

## 一、核心文档导航（当前有效 · Single Source of Truth）

| 文档 | 定位 | 适合谁看 |
|---|---|---|
| [`README.md`](../README.md) | 项目首页：产品定位、线上入口、快速启动、目录总览 | 首次接触项目的人 / 外部读者 |
| [`ARCHITECTURE.md`](../ARCHITECTURE.md) | 技术架构：19 源采集→Git 文件底表→引擎→静态前端→Vercel & MCP | 开发者 / 系统架构维护者 |
| [`docs/METHODOLOGY.md`](METHODOLOGY.md) | 投研框架与口径手册：A/B/C 三主线、双期限罗盘、推理盈利公式与 9 条护栏 | 投研分析师 / 审核口径的人 |
| [`docs/MCP_SERVER.md`](MCP_SERVER.md) | Public Read-Only MCP v2.0 接口文档：13 工具、4 Prompt、8+1 资源与接入示例 | 接入 AI Agent / MCP 客户端的人 |
| [`docs/THESIS_STATE_CONTRACT.md`](THESIS_STATE_CONTRACT.md) | 四时钟状态机契约（`Unobservable → Observing → Trend → Inflection Watch → Confirmed`） | 引擎逻辑维护者 |
| [`CONTEXT.md`](../CONTEXT.md) | 当前生产基线与日常排障交接备忘 | 日常维护 / 新会话交接 |
| [`AGENTS.md`](../AGENTS.md) | 强制协作红线（只读目录、唯一正式入口、Vercel 提交邮箱等） | 所有人类与 AI 协作者 |
| [`CONTRIBUTING.md`](../CONTRIBUTING.md) | 数据纪律、测试门禁与提交流程 | 贡献代码的人 |
| [`lessons.md`](../lessons.md) | 工程与投研事故复盘教训（不锁行情快照、UTC 时区、Vercel 邮箱门槛等） | 修改测试/CI 前必读 |
| [`SECURITY.md`](../SECURITY.md) | 安全策略与免鉴权只读边界 | 安全审计 |

---

## 二、变更日志与历史归档

| 位置 | 说明 | 规则 |
|---|---|---|
| `docs/FIX_LOG_YYYY-MM-DD.md` | 按日期记录的修复与上线验收日志（最新：[`FIX_LOG_2026-12-31.md`](FIX_LOG_2026-12-31.md)） | 只追加、不篡改历史日期日志 |
| [`docs/archive/`](archive/README.md) | 历史阶段性设计稿、v1–v4 升级方案、早期 DuckDB/T1–T5 口径草稿与 `CONTEXT_HISTORY_2026.md` | **仅作历史考证，不代表当前口径** |

---

## 三、代码与数据目录地图

### 1. 自动化流水线（`.github/workflows/` & `scripts/`）
- `.github/workflows/collect-data.yml`：每日 `00:10 UTC` 运行 19 个采集器并先落盘提交，保护不可再生时点观测。
- `.github/workflows/refresh-dashboard.yml`：`collect-data` 完成后自动触发，执行新鲜度校验 → 引擎构建 → 327 项 `pytest` → 161 项 Playwright 浏览器冒烟 → 提交发布至 Vercel。
- `scripts/refresh_and_build.py`：统一编排入口（`--collect-only` / `--build-only`）。
- `scripts/validate_deploy_refresh.py`：19 源发布质量门。
- `scripts/browser_smoke.py`：Playwright 桌面/移动/中英文/离线单页/MCP 抽屉全量门禁。
- 19 个采集器（`scripts/backfill_*.py`、`scripts/collect_eia_grid_permitting.py`、`scripts/refresh_capex_history.py`）：全部登记在 `data/coverage_registry.yml`。

### 2. 数据底表与配置（`data/` & `tracker_data/`）
- `data/coverage_registry.yml`：24 项指标覆盖度、已知盲区与 19 个采集器单一注册表。
- `data/manual_official_events.yml`：带官方链接的 CAPEX 指引与重要行业事件白名单。
- `data/open_weight_registry.yml`：OpenRouter 开源模型与 InferenceX 基准映射表。
- `data/frozen_gpu_history_2023_2026.json`：SHA-256 校验的 2023–2026 历史租金锚点（严格在 `2026-06` 断缝）。
- `tracker_data/backfills/*.json`：19 个数据源的最新结构化采集文件。
- `tracker_data/archive/*/*.json.gz`：按月确定性压缩的不可再生历史报价与订单簿归档。
- `tracker_data/index_snapshots/`：已收盘 ISO 周冻结价格指数快照。
- `tracker_data/thesis_states/`：四时钟每日状态快照（支撑 `transitions.json` 与 `feed.xml`）。
- `tracker_data/deploy_refresh_status.json`：最近一次 19 源采集健康总表。

### 3. 金融计算引擎（`engine/` & 根目录核心模块）
- `engine/canonical_metrics.py`：A/B/C 核心指标计算、B1–B4/C1–C2 口径统一与流量加权/家族去重推理盈利。
- `engine/v4_extensions.py`：B6 信用利差与 Neocloud 债务、覆盖率矩阵、F1–F4 跨层背离、状态跃迁台账、`feed.xml` 与 `llms.txt` 生成器。
- `engine/v5_capital_cycle.py`：双期限罗盘（0–2Q vs 3–8Q）、8Q 经济折旧悬崖、四代 GPU 蚕食与 3 因子通缩归因瀑布。
- `engine/v5_market.py`：A3 EIA 电网审批与延期、A6 多区域存储报价、S1 五组稀缺传导矩阵、S4 财报季 `Q1–Q8` 投委会台账。
- `engine/monthly_store.py`：确定性按月 `.json.gz` 归档与 SHA-256 校验模块。
- `thesis_engine.py`：四时钟双向状态机与 7D What Changed 引擎。
- `company_config.py` / `data_sources/sec_capex.py` / `week_quality.py`：SEC 公司配置、XBRL CAPEX 提取与周度覆盖质量判定。

### 4. 前端、构建产物与 MCP 服务端（`web/`、`html_dashboard/`、`public/`、`api/`）
- `web/`：模块化前端源码（`index.html`、`styles.css`、`story.css`、`charts.js`、`story.js`、`app.js`、`i18n.js`）。
- `html_dashboard/build_time_series_dashboard.py`：唯一构建器，产出 `public/` 与离线单页 `html_dashboard/ai_compute_economics_monitor.html`。（注：`html_dashboard/ai_compute_trend_board.html` 仅作历史参考。）
- `public/`：自动构建的 Vercel 生产目录（静态页面 + `data/*.json` + `llms.txt` + `feed.xml`）。
- `api/mcp.js` + `vercel.json`：零依赖 Public Read-Only MCP v2.0 Serverless 函数与打包配置。
- `test_suite/`：327 条自动化测试（含 `test_mcp_endpoint.py`、`test_v5_capital_cycle.py`、`test_v5_market.py`、`test_time_series_dashboard.py`、`test_deploy_refresh.py` 等）。
