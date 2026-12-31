# 系统架构说明（Architecture · v5 & MCP v2.0）

本文档描述 **AI Compute Economics Monitor** 当前生产版本的端到端技术架构。所有早期 DuckDB/SQLite、Foundry 主源与 EdgeOne 双平台方案均已退役并归档至 `docs/archive/`；当前系统遵循 **「Git 文件底表 + 采发解耦 CI + 纯静态前端 + Vercel 单平台（网页 & 只读 MCP）」** 设计。

---

## 1. 端到端数据与发布流水线

```text
[19 个免费公开外部数据源]
  │  台股月报/FinMind · Epoch AI · EIA-860M/861M · SEC EDGAR · BOK/TrendForce/CFM/PricePerGig
  │  Neocloud 49+云商 · Ornn OCPI/OTPI · SemiAnalysis · Shadeform/United Compute · GrabGPU · GPUPerHour
  │  FRED (原生 curl UA / 可选 FRED_API_KEY / 美国财政部 DGS10 回退) · OpenRouter · InferenceX · npm/PyPI
  │
  ▼  每天 00:10 UTC — .github/workflows/collect-data.yml
[阶段 1：原始采集与永久归档]  scripts/refresh_and_build.py --collect-only
  ├─ 写入最新快照：tracker_data/backfills/*.json
  ├─ 不可再生日频按月压缩归档：tracker_data/archive/{neocloud,orderbook}/YYYY-MM.json.gz
  ├─ 写入 19 源健康审计报告：tracker_data/deploy_refresh_status.json
  └─ 自动 commit & push 至 main（即使个别非阻塞源波动也先保住当天观测）
  │
  ▼  workflow_run 自动触发 — .github/workflows/refresh-dashboard.yml
[阶段 2：校验 → 金融引擎计算 → 构建 → 门禁]
  ├─ scripts/validate_deploy_refresh.py            # 19 源新鲜度与阻塞门槛校验
  ├─ scripts/refresh_and_build.py --build-only
  │    ├─ thesis_engine.py                         # 四时钟状态机 + 7D What Changed + 历史快照
  │    ├─ engine/canonical_metrics.py              # A/B/C 核心指标、B1/B2/B3/B4/C1/C2 统一口径
  │    ├─ engine/v4_extensions.py                  # B6 信用/Neocloud、覆盖率矩阵、F1-F4、RSS、llms.txt
  │    ├─ engine/v5_capital_cycle.py               # 双期限罗盘、8Q 折旧悬崖、四代蚕食、通缩瀑布
  │    ├─ engine/v5_market.py                      # A3 电网审批、A6 多区域存储报价、S1 稀缺矩阵、S4 台账
  │    └─ html_dashboard/build_time_series_dashboard.py
  │         ├─ 输出 1：public/                     # 线上模块化网页 + 15+ 切片 JSON + llms.txt + feed.xml
  │         └─ 输出 2：html_dashboard/ai_compute_economics_monitor.html  # 唯一离线单文件正式入口
  ├─ pytest test_suite/ -q                         # 327 项单元测试 + 口径恒等式 + MCP 契约测试
  ├─ scripts/browser_smoke.py                      # 161 项 Playwright 真实浏览器门禁（ZH/EN/移动/离线）
  └─ 全绿后 commit & push 至 main（作者固定为 281128372+angusggsimid@users.noreply.github.com）
  │
  ▼  GitHub 推送触发（10–20 秒自动上线）
[阶段 3：Vercel 单平台生产发布]  vercel.json
  ├─ 静态 CDN (outputDirectory: "public")
  │    └─ https://trackerv2-git-main-angusggsimids-projects.vercel.app/
  └─ Serverless Function (api/mcp.js)
       └─ https://trackerv2-git-main-angusggsimids-projects.vercel.app/api/mcp
```

---

## 2. 「无服务器文件数据库」存储模型

项目不部署任何 MySQL / PostgreSQL / DuckDB 运行时数据库，所有状态均以确定性文件形式存放在 Git 仓库中（版本可追溯、零运维成本、永不宕机）：

| 层级 | 目录 | 格式与角色 |
|---|---|---|
| **配置与白名单** | `data/` | `coverage_registry.yml`（24 指标与 19 采集器单一登记表）、`manual_official_events.yml`（带来源链接的官方指引事件）、`open_weight_registry.yml`（开源模型映射）、`frozen_gpu_history_2023_2026.json`（SHA-256 校验的历史锚点，严格在 `2026-06` 断缝） |
| **采集底表（最新）** | `tracker_data/backfills/` | 19 个采集器的结构化 JSON 输出（如 `credit_financing.json`、`memory_prices.json`、`sec_supply_chain.json`） |
| **永久历史归档** | `tracker_data/archive/` | `engine/monthly_store.py` 管理的确定性按月压缩文件（`YYYY-MM.json.gz` + SHA-256 索引），用于保存不可再生的日频报价与订单簿历史 |
| **周指数冻结快照** | `tracker_data/index_snapshots/` | `html_dashboard/index_freeze.py` 冻结的已收盘 ISO 周链式价格指数，一经 `final` 不再回改 |
| **状态机历史** | `tracker_data/thesis_states/` | 每日四时钟与信用体制快照，用于生成 `transitions.json` 与 `feed.xml` |
| **采集健康总表** | `tracker_data/deploy_refresh_status.json` | 每次采集的逐源状态（`fresh` / `current_for_frequency` / `partial` / `failed`），直接驱动发布门与页面健康徽章 |
| **对外切片（读层）** | `public/data/` | 按主线拆分的只读 JSON（`summary.json`、`line_a.json`、`line_b.json`、`line_c.json`、`sandbox.json`、`coverage.json`、`transitions.json`、`prices.json`、`price-index/*.json` 等），同时供给网页前端与 `/api/mcp` |

*(注：本地 `tracker_snapshots/market_facts/` 为历史原始抓取快照备份目录，仅作为部分脚本与 `engine/v5_market.py` 的可选历史回溯来源，被 `.gitignore` 与 `.vercelignore` 排除在部署包之外。)*

---

## 3. 模块化前端架构（Zero-Framework Broadsheet UI）

前端源码全部在 `web/`，构建时复制并注入 `public/`（同时内联打包一份离线版至 `html_dashboard/ai_compute_economics_monitor.html`）：

- **`web/index.html`**：纯语义化 HTML 骨架（`<body>` 内不含硬编码数字），包含顶栏导航、故事简报容器、完整研报 A/B/C/沙盘卡片占位、页脚与 `#coverage-drawer` 四标签抽屉（指标覆盖 / 采集器健康 / 已拒源与方法论 / `AI 接入 (MCP)`）。
- **`web/styles.css` & `web/story.css`**：财经纸媒（Broadsheet）设计系统，暖纸底色 + 深墨字 + 绛红/松绿语义色 + `tabular-nums` 等宽数字，零前端框架依赖，完整适配桌面（1440px）与移动端（390px，0px 横向溢出）。
- **`web/charts.js`**：零依赖原生 SVG 绘图库（支持折线、双轴、堆叠柱、散点、区间带、断点抬笔、对数轴与悬停 Tooltip）。
- **`web/story.js`**：5 幕「故事简报」模式渲染器，包含 Scene 04 单位经济双条图与 Scene 05 算力云 vs 应用层跷跷板实时交互模拟器（闭式盈亏平衡租金与 `engine/canonical_metrics.py` 同口径）。
- **`web/app.js`**：完整研报 18 张卡片渲染、跨主线沙盘、S1/S4 机构台账、URL 状态同步（`?mode=full&lang=en`）以及 MCP 接入抽屉一键复制交互。
- **`web/i18n.js`**：完整中英双语翻译层，确保英文模式（`?lang=en`）实现 **0 中文字符残留、0 全角中文标点残留**。

---

## 4. 公开只读 MCP v2.0 架构（零 LLM 费用）

- **入口文件**：`api/mcp.js`（零外部 npm 依赖、Node.js CommonJS），通过 `vercel.json` 的 `functions["api/mcp.js"].includeFiles = "public/{llms.txt,feed.xml,data/**}"` 直接把全部静态切片打包进 Serverless 函数本地文件系统，热读取 `< 2ms`（并自带同源 HTTPS 回退）。
- **协议能力**：完整支持 **Streamable HTTP MCP（JSON-RPC 2.0，`2025-03-26` / `2024-11-05`）**：
  - `GET /api/mcp`：返回人类与 Agent 友好的发现 JSON（含版本、数据截止日、工具/Prompt/资源目录与接入配置）；若携带 `Accept: text/event-stream` 按规范返回 `405`。
  - `POST /api/mcp`：支持 `initialize`、`notifications/initialized`（202）、`ping`、`tools/list`（13 个只读工具）、`tools/call`、`prompts/list` & `prompts/get`（4 个买方研究 Prompt）、`resources/list`（8 个静态资源）、`resources/templates/list`（`ai-compute://data/price-index/{gpu}.json`）、`resources/read` 与 JSON-RPC 批处理（上限 10 条，请求体上限 32 KB）。
  - 每次 `tools/call` 统一注入 `_meta` 溯源与护栏信封（实时报告 `dataAsOf`、`healthyCollectors/totalCollectors`、`degradedCollectors` 与适用护栏），且每个默认工具返回均经字段瘦身控制在 `2–67 KB`。
- 详见 [docs/MCP_SERVER.md](docs/MCP_SERVER.md)。

---

## 5. 发布门禁与防退化机制

1. **数据源新鲜度门禁**（`scripts/validate_deploy_refresh.py`）：19 个源全部显式登记，核心阻塞源过期或缺失立即阻断发布；信息源保留 last-known-good 并在 `coverage.json` 如实暴露状态。
2. **自动化测试门禁**（`pytest test_suite/ -q`，当前 327 项）：只锁口径恒等式、边界防错与数据结构，**严禁锁死某一天的行情快照数值**（详见 `lessons.md`）；包含 `test_mcp_endpoint.py` 全量 MCP 契约与 Seesaw 数学一致性锁。
3. **真实浏览器门禁**（`scripts/browser_smoke.py`，当前 161 项）：使用 Playwright 无头 Chrome 验收故事模式、完整模式、中文/英文双语、桌面/移动端布局、单文件 `file://` 打开、0 JS 报错、0 SVG `NaN`、0 英文模式中文残留与 MCP 抽屉交互。
4. **Vercel Hobby 身份约束**：本地与 GitHub Actions 统一使用 `281128372+angusggsimid@users.noreply.github.com`，避免 Vercel 拒绝非授权作者提交。
