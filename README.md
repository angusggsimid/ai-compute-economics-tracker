# AI Compute Economics Monitor (v5 · Schema v5 · MCP v2.0)

> 面向二级市场投研的**AI 算力宏观与产业链周期监测器**：100% 免费公开数据源、零传统数据库服务器、全自动日更流水线，完整跟踪 **主线 A（上游物理瓶颈与存储价格）→ 主线 B（算力云租金、基差、巨头 CAPEX/FCF 与信用利差）→ 主线 C（Token 通缩、推理盈利与下游变现）→ 跨主线沙盘（F1–F4 跨层背离、S1 稀缺价差、S4 财报季红线台账）**。

[![Collect](https://github.com/angusggsimid/ai-compute-economics-tracker/actions/workflows/collect-data.yml/badge.svg)](https://github.com/angusggsimid/ai-compute-economics-tracker/actions/workflows/collect-data.yml)
[![Publish](https://github.com/angusggsimid/ai-compute-economics-tracker/actions/workflows/refresh-dashboard.yml/badge.svg)](https://github.com/angusggsimid/ai-compute-economics-tracker/actions/workflows/refresh-dashboard.yml)

---

## 正式线上入口（唯一正式发布平台：Vercel）

| 入口 | 地址 | 说明 |
|---|---|---|
| **故事简报（中文 / 英文）** | https://trackerv2-git-main-angusggsimids-projects.vercel.app/ · `?lang=en` | 5 幕叙事简报 + Scene 05 算力云 vs 应用层跷跷板压测 |
| **完整研报（中文 / 英文）** | https://trackerv2-git-main-angusggsimids-projects.vercel.app/?mode=full · `?mode=full&lang=en` | 18 张分析卡片（A1–A6 / B1–B6 / C1–C4 / 跨主线沙盘） |
| **公开只读 MCP v2.0** | https://trackerv2-git-main-angusggsimids-projects.vercel.app/api/mcp | Streamable HTTP JSON-RPC 2.0，免鉴权零 LLM 费用（13 工具 / 4 Prompt / 8 资源 + 1 模板） |
| **AI 机器契约 & RSS** | `/llms.txt` · `/feed.xml` · `/data/manifest.json` | 面向 LLM 的数据目录、9 条口径护栏与状态跃迁订阅 |
| **离线单文件版** | `html_dashboard/ai_compute_economics_monitor.html` | 唯一正式离线单页入口，内嵌完整数据，本地双击可看 |

---

## 核心投研逻辑与模块总览

整个产品围绕一个核心买方问题构建：**AI 算力周期的稀缺溢价正在强化，还是正在向应用层转移或逼近资本开支红线？**

1. **顶部决策层（30 秒判断）**
   - **双期限罗盘（Dual-Horizon Compass）**：拆分 **短期 0–2Q（供给与现货执行）** vs **中长期 3–8Q（现金流、折旧悬崖、信用与土建）**，避免单维度误判。
   - **三盏拐点红线（Cycle Inflection Gauges）**：硬件周期是否已见顶（台系 3M 同比 <20%）｜巨头是否开始削减开支（CAPEX/OCF >100%）｜价值是否切向应用（B200 流量加权租卡毛利翻正且 Token 止跌）。
   - **四时钟状态机**：`Supply Price` / `Capacity` / `Demand` / `Commitment` 四条独立频率时钟，双向并行判定并拦截挂牌/成交背离。

2. **三条主线与跨层沙盘（18 张完整研报卡片）**
   - **主线 A · 上游供给与物理瓶颈**
     - `A1` 台系 15 股 4 环节月度营收（完整月硬锁 + 单季毛利广度，2317 鸿海单独对照）
     - `A2` Epoch AI 季度芯片出货（H100e / TDP GW）
     - `A3` EIA-860M/861M 美国五州电网审批、延期漂移、负荷与工商电价验证
     - `A4` SEC 11 家上游芯片/设备/存储公司存货增速 vs 营收增速、DIO 与毛利体检
     - `A5` 101 座前沿 AI 机房硅电错配（芯片功耗 vs 园区并网电力）
     - `A6` 全球多区域自动化存储现货与合约报价台（台湾 TrendForce/DRAMeXchange、中国 CFM、韩国 BOK ECOS 出口实收代理、美欧 PricePerGig 开放 API）
   - **主线 B · 算力定价、巨头 CAPEX 与信用**
     - `B1` Tier-1 Neocloud 标杆 5 卡定价台（`H100 / H200 / B200 / B300 / A100`、按需/Spot 折价、36M 回本红线）
     - `B2` 挂牌 vs Ornn OCPI 实成交跨层基差与 SemiAnalysis 1Y 期限结构
     - `B3` 双源有卡率（Shadeform + United Compute）、GrabGPU 报价水分与 GPUPerHour 订单簿深度
     - `B4a / B4b / B5` Big-4 / Big-5（含 Oracle）CAPEX、扣租赁自由现金流、8 季经济折旧悬崖（ASC 250 前瞻敏感度）、官方指引与分口径不加总表外租赁
     - `B6` FRED 信用利差（CCC / HY / IG / 10Y）、美国办公与电力土建支出，以及与巨头严格分表列示的上市 Neocloud 负债
   - **主线 C · Token 经济、推理毛利与下游变现**
     - `C1` Ornn OCPI 算力价 vs OTPI Token 均价 90D 剪刀差
     - `C2` Live SemiAnalysis InferenceX 推理盈利矩阵（流量加权 + 独立模型家族去重，区分买卡自建与按需租卡、弹性 60% vs 固定池昼夜闲置与研发分摊视角）
     - `C3` OpenRouter 52 周隐含支出走廊、价格档位/地域哑铃与 3 因子通缩归因瀑布
     - `C4a / C4b / C4c` 裸模型 90D 调价台账、一手官方 App ROI 桥接（禁跨类加总）与隔离展示的开发者 SDK 增速
   - **跨主线沙盘**
     - `F1–F4` 四组确定性跨层背离红旗卡片
     - `S1` 产业链五组上下游稀缺价差传导矩阵
     - `S4` 财报季 8 项核心跟踪投委会（IC）台账（`Q1–Q8`，支持状态筛选与红线高亮）

---

## 自动化运行与存储架构（零服务器、19/19 全自动）

本项目不使用传统关系型数据库服务器，而是以 **Git 仓库 + JSON / 按月 gzip 归档文件** 作为永久可追溯的静态底表，由 GitHub Actions 全自动驱动，push 后由 **Vercel** 秒级发布：

1. **每日采集**（`.github/workflows/collect-data.yml`，UTC `00:10`）：运行 19 个零外债公开源采集器，先落盘当日不可再生的时点观测至 `tracker_data/backfills/` 与 `tracker_data/archive/*/*.json.gz`。
2. **每日构建与门禁**（`.github/workflows/refresh-dashboard.yml`）：校验 19 源健康状态 → 运行金融引擎与四时钟 → 生成 `public/` 与 `html_dashboard/ai_compute_economics_monitor.html` → 执行 **327 条单元测试**与 **161 项 Playwright 真实浏览器门禁** → 全绿后提交至 `main`。
3. **Vercel 自动上线**：自动发布 `public/` 静态站点与 Serverless 函数 `api/mcp.js`（打包直读 `public/data/*.json`，热响应毫秒级）。

---

## 快速使用（本地开发 & MCP 接入）

### 1. 接入公开只读 MCP（Claude Code / Cursor / Claude Desktop / Antigravity）
```bash
# Claude Code 一键接入
claude mcp add --transport http ai-compute-monitor https://trackerv2-git-main-angusggsimids-projects.vercel.app/api/mcp
```
```json
{
  "mcpServers": {
    "ai-compute-monitor": {
      "type": "http",
      "url": "https://trackerv2-git-main-angusggsimids-projects.vercel.app/api/mcp"
    }
  }
}
```
完整 13 工具、4 个内置研究 Prompt 与 8+1 资源说明见 [docs/MCP_SERVER.md](docs/MCP_SERVER.md)。

### 2. 本地预览与验证
```bash
# 启动本地预览服务
python3 -m http.server 8767 --bind 127.0.0.1 --directory public

# 仅重建静态页面与 JSON 切片（不联网采集）
uv run --python 3.12 --with-requirements requirements-deploy.txt python scripts/refresh_and_build.py --build-only

# 推送前全量验证门禁（pytest 327 项 + Playwright 161 项）
uv run --python 3.12 --with-requirements requirements-deploy.txt --with pytest python -m pytest test_suite/ -q
uv run --python 3.12 --with playwright python scripts/browser_smoke.py --url http://127.0.0.1:8767/
```

---

## 项目目录索引

| 路径 | 职责 |
|---|---|
| `docs/INDEX.md` | **全项目文档与代码总索引（建议新协作者从这里进入）** |
| `docs/METHODOLOGY.md` | 投研框架、指标口径、数学公式与 9 条强制护栏 |
| `docs/MCP_SERVER.md` | Public Read-Only MCP v2.0 协议、工具、Prompt 与接入指南 |
| `ARCHITECTURE.md` | 系统流水线、静态文件存储、前后端分离与部署架构 |
| `CONTEXT.md` | 当前生产基线与日常维护交接手册 |
| `AGENTS.md` / `CONTRIBUTING.md` / `lessons.md` | 协作红线、数据纪律与工程复盘教训 |
| `.github/workflows/` | `collect-data.yml`（采集）与 `refresh-dashboard.yml`（构建/测试/发布） |
| `scripts/` | 19 个采集器、构建入口 `refresh_and_build.py`、发布门与浏览器冒烟脚本 |
| `data/` | 静态配置与人工审计白名单（`coverage_registry.yml`、`frozen_gpu_history_2023_2026.json` 等） |
| `tracker_data/` | 文件底表（`backfills/*.json`、`archive/*/*.json.gz`、`thesis_states/`、`deploy_refresh_status.json`） |
| `engine/` + `thesis_engine.py` | 金融计算引擎（`canonical_metrics.py`、`v4_extensions.py`、`v5_capital_cycle.py`、`v5_market.py`、`monthly_store.py`） |
| `web/` | 模块化前端源码（`index.html`、`styles.css`、`story.css`、`charts.js`、`story.js`、`app.js`、`i18n.js`） |
| `html_dashboard/` | 构建器（`build_time_series_dashboard.py`、`gpu_landscape.py`、`index_freeze.py`）与离线单页产物 |
| `public/` | 自动生成的 Vercel 线上发布目录（HTML / CSS / JS / 切片 JSON / `llms.txt` / `feed.xml`） |
| `api/mcp.js` + `vercel.json` | 零依赖 Vercel Serverless 只读 MCP v2.0 服务端与打包配置 |
| `test_suite/` | 327 条单元测试、数学恒等式锁与 MCP 契约测试 |
| `docs/archive/` | 历史阶段性设计稿与已退役方案归档（仅供参考，不代表当前口径） |

---

## 免责声明与许可
100% 免费公开数据源；仅作二级市场研究参考，不构成任何投资建议。代码遵循 [LICENSE](LICENSE)。
