# AI Compute Economics Monitor (v3.1 / Schema v4)

> 面向二级市场投研的**算力宏观与产业链周期监测器**：用 100% 免费公开数据源、独立频率证据链、每主线 Tier 0 态势栏与可证伪四时钟，持续跟踪 **上游物理瓶颈（主线 A）→ 巨头 CAPEX ROI 与 Neocloud 租金/可用率（主线 B）→ Token 价值迁移、推理盈利矩阵与下游官方 ROI（主线 C）**。

[![Collect](https://github.com/angusggsimid/ai-compute-economics-tracker/actions/workflows/collect-data.yml/badge.svg)](https://github.com/angusggsimid/ai-compute-economics-tracker/actions/workflows/collect-data.yml)
[![Publish](https://github.com/angusggsimid/ai-compute-economics-tracker/actions/workflows/refresh-dashboard.yml/badge.svg)](https://github.com/angusggsimid/ai-compute-economics-tracker/actions/workflows/refresh-dashboard.yml)

**线上地址（唯一正式发布平台：Vercel）**
- 线上网页（公开 · HTTP 200 免登录）：https://trackerv2-git-main-angusggsimids-projects.vercel.app
- 公开只读 MCP 接口（Streamable HTTP · 免鉴权）：https://trackerv2-git-main-angusggsimids-projects.vercel.app/api/mcp

---

## 三条投研主线与四时钟

页面按 **3 层决策金字塔** 组织：顶部为 **30 秒宏观态势 + 过去 7 天 What Changed + 四时钟卡片**，主体为三条并重主线（每主线自带 Tier 0 周期态势栏与 4 支柱锚点），底部为 **跨主线归一化对比沙盘**：

| 主线 | 核心问题 | 核心免费公开数据源（14 源零外债） |
|---|---|---|
| **主线 A · 上游供应链与物理瓶颈** | 算力到底缺不缺？物理瓶颈在芯片还是电力？ | **A1** 台系 15 股 4 环节月度营收（完整月硬锁 + TWSE/TPEx 官方核验 + FinMind 单季毛利广度，`2317 鸿海` 单独参考）、**A2/A3** Epoch AI 季度芯片出货（H100e/TDP GW，截断 26Q3）与 101 座前沿 AI 园区供电（`epoch_data_centers`）、**A4** SEC 上游 11 家库存 DIO/毛利与电力/WFE 设备前瞻（`sec_supply_chain`）、**A5** 芯片功耗 vs 园区供电错配（`1.20x–1.65x` 敏感带，截至 `2026-Q2`） |
| **主线 B · CAPEX ROI 与租金/可用率** | 巨头现金流撑得住吗？租金够 36M 回本吗？真实可租率如何？ | **B1** Tier-1 纯正 Neocloud 5 卡定价台（`H100/H200/B200/B300/A100`、全口径 60/70/80% 回本、同商 `n>=3` Spot 折价、17 列 CSV 审计回执）、**B2** 固定面板跨层基差 vs Ornn OCPI vs SemiAnalysis 1Y 期限结构、**B3** 正交双源实时可用率 Shadeform + United Compute（`gpu_availability_multisource`）与隔离的 GrabGPU 缺口 / GPUPerHour 订单簿（`>=15`）、**B4/B5** SEC 10-Q/10-K（含 Oracle 日历季对齐、AMZN 纯 PP&E 折旧、Big-4 `CAPEX/OCF` & `Econ FCF%`、分口径不汇总隐性租赁）与官方事件台账 |
| **主线 C · Token 价值迁移与推理盈利** | 算力挤压还是价值迁移？热榜推理赚钱吗？应用变现跟上了吗？ | **C1** Ornn OCPI vs OTPI 日历 `[d-6, d]` 7D 剪刀差（`90D/105D/6M*` 硬断线 + Log/Linear）、**C2** Live SemiAnalysis InferenceX OpenRouter 热榜推理盈利矩阵（`inferencex_benchmarks`，含 `disagg` 精确归一与缓存命中收入）、**C3** OpenRouter 52W 100% 命名覆盖隐含消费走廊与哑铃结构、**C4a/C4b** 裸模型自愈价格台账（`openrouter_price_ledger`）90D 调价广度与一手下游官方 ROI 宏观桥接（严禁跨类加总） |

**四时钟状态机**（`thesis_engine.py` + `engine/canonical_metrics.py`）：`Unobservable → Observing → Trend → Inflection Watch → Confirmed`，双向并行评估，挂牌层与成交层背离时自动拦截晋级。

---

## v3.1 架构（零外债 · 采发解耦 · 模块化前端）

```
.github/workflows/collect-data.yml（每日 00:10 UTC）
  └─ python scripts/refresh_and_build.py --collect-only
     ├─ 14 个免费公开源采集（新增 sec_supply_chain / epoch_data_centers / gpu_availability_multisource / inferencex_benchmarks / openrouter_price_ledger）
     ├─ 增长型日频序列按月确定性压缩入库（tracker_data/archive/{neocloud,orderbook}/YYYY-MM.json.gz）
     └─ 先提交保存当日不可再生时点观测，再暴露阻塞源错误

.github/workflows/refresh-dashboard.yml（workflow_run 自动触发）
  ├─ python scripts/validate_deploy_refresh.py      # 14 源发布门 freshness 校验
  ├─ python scripts/refresh_and_build.py --build-only
  │   ├─ thesis_engine.py                           # 四时钟 + 7D What Changed
  │   └─ html_dashboard/build_time_series_dashboard.py
  │       ├─ html_dashboard/ai_compute_economics_monitor.html  # 唯一离线单文件正式入口
  │       └─ public/{index.html (42KB), assets/{styles.css,charts.js,app.js}, data/*.json (schema v4)}
  ├─ python scripts/browser_smoke.py                # 83 项 Playwright 真实浏览器门（桌面+移动+离线+0 NaN）
  └─ python -m pytest test_suite/ -q                # 234+ 项单元测试与防退化锁
```

---

## 本地运行与季度维护

```bash
# 使用 Python 3.12 环境
pip install -r requirements-deploy.txt

# 仅采集 / 仅构建 / 全流程
python scripts/refresh_and_build.py --collect-only
python scripts/refresh_and_build.py --build-only
python scripts/refresh_and_build.py

# 校验与测试
python scripts/validate_deploy_refresh.py
python -m pytest test_suite/ -q
python scripts/browser_smoke.py

# 本地预览（http://127.0.0.1:8767/）
python3 -m http.server 8767 --bind 127.0.0.1 --directory public
```

**季度轻人工维护（一年 4 次财报季）**：
在 [`data/manual_official_events.yml`](data/manual_official_events.yml) 追加最新 RPO/Backlog、CAPEX 指引修订、服务器折旧年限变更及下游官方 App ROI 披露（每条必填 `source_url` 与 `source_excerpt`），下次构建自动校验并并入主线 B5 与主线 C4b。

---

## 关键目录与文档

- [`engine/canonical_metrics.py`](engine/canonical_metrics.py) — 全站单一事实源指标层（schema v4）
- [`engine/monthly_store.py`](engine/monthly_store.py) — 确定性月度 `.json.gz` 归档与 sha256 校验
- [`web/`](web/) — 独立前端源码（`index.html`、`styles.css`、`charts.js`、`app.js`）
- [`docs/FIX_LOG_2026-12-06.md`](docs/FIX_LOG_2026-12-06.md) — v3.1 A+B+C 深度升级与独立 QA 验收日志
- [`docs/FIX_LOG_2026-12-05.md`](docs/FIX_LOG_2026-12-05.md) — v3 架构重构与瘦身日志
- [`CONTEXT.md`](CONTEXT.md) / [`lessons.md`](lessons.md) — 演进记录与方法论教训
- **免责声明**：本项目仅输出公开数据证据与周期状态，不构成投资建议。
