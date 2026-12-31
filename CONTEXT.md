# 项目当前上下文与维护交接（CONTEXT）

> **最后更新**：`2026-12-31`（当前生产版本：**v5 · Schema v5 · Public Read-Only MCP v2.0.0**）
> 2026 年 7 月至 12 月初的完整历史演进记录已归档至 [`docs/archive/CONTEXT_HISTORY_2026.md`](docs/archive/CONTEXT_HISTORY_2026.md)。

---

## 1. 当前生产基线（Single Source of Truth）

- **唯一正式线上平台**：**Vercel**（原 EdgeOne 镜像已从仓库、配置与文档全面移除）
  - 线上网页：`https://trackerv2-git-main-angusggsimids-projects.vercel.app/`（完整研报 `?mode=full`，英文 `?lang=en`）
  - 公开只读 MCP v2.0：`https://trackerv2-git-main-angusggsimids-projects.vercel.app/api/mcp`
  - 机器契约与订阅：`/llms.txt` · `/feed.xml` · `/data/manifest.json`
- **唯一正式离线单页入口**：`html_dashboard/ai_compute_economics_monitor.html`
- **数据与采集健康**：**19 / 19 采集器全绿**（GitHub Actions `collect-data.yml` 实测 2m15s 全程通过，0 失败、0 降级）
  - FRED（`credit_financing`、`fred_cost_anchors`）：已修复 Akamai 拦截伪造 UA 超时问题，采用 `curl -4 --http1.1` 原生 UA + 增量 `&cosd=` 窗口 + 可选 `FRED_API_KEY` JSON API + `DGS10` 美国财政部官网直连回退。
  - 美欧存储/内存现货（`memory_prices`）：已从开启 CloudFront 403 的 DiskPrices 切换为官方免鉴权 **PricePerGig** 开放 API（`api.pricepergig.com/drives` + `pricepergig.com/en/ram-prices/{us,uk,de}`），与台湾 TrendForce/DRAMeXchange、中国 CFM、韩国 BOK ECOS 组成 4/4 全自动定量报价台。
- **验证基线（2026-12-31 实测全绿）**
  - `pytest test_suite/ -q`：**327 / 327 passed**
  - `scripts/browser_smoke.py --url http://127.0.0.1:8767/`：**161 / 161 passed**（故事/完整双模式、ZH/EN 双语 0 中文残留、1440px/390px 0px 横向溢出、单文件 `file://` 通过、MCP 抽屉 4 Tab 验证通过）

---

## 2. 核心口径与产品决策（严禁在后续迭代中回退）

1. **全站统一「流量加权 + 独立模型家族去重」推理盈利口径**：
   - 避免 OpenRouter Top 榜单中同源模型多版本（如多款 DeepSeek V4.1 Flash 变体）虚增中位数；Hero、管线 ⑤、拐点红线 #3、总览卡 C、Scene 04、Scene 05 跷跷板、F4、S1 P5、C2 与 MCP `run_seesaw_stress_test` 均严格采用 2 位小数租金与同一套流量加权/闭式盈亏公式。
2. **完整研报（Full Mode）全局排版规范**：
   - 仅天然等高卡片使用双栏（`[A2 | A5]`、`[C1 | C2]`，`align-items: stretch`）；其余复杂图表（`A3`、`A4`、`B2`、`B3`、`B4a`、`B4b`、`C3`、`C4a`）统一通栏排布，彻底消除不对称留白。
   - `S1` 稀缺传导表与 `S4` 财报季 `Q1–Q8` 投委会台账均为定宽表格布局，`S4` 明示 Big-4（`Q2`）与 Big-5 含甲骨文（`Q5`）扣租赁 FCF 范围差异。
3. **九条强制语义护栏（网页、`llms.txt` 与 MCP 同步生效）**：
   - 详见 [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md) 与 [`public/llms.txt`](public/llms.txt)——严禁跨云厂加总表外租赁承诺、严禁混用单季与 TTM FCF、严禁将 Neocloud 负债并入四大云厂、严禁将 SDK 下载量或 Token 用量等同于 GAAP ARR、严禁拼接 2023–2026 冻结历史锚点与自采序列等。
4. **双语零残留纪律**：
   - 任何新增 UI 文案必须同步补齐 `web/i18n.js` 或在 `web/app.js` / `web/story.js` 中提供原生英文分支，英文模式（`?lang=en`）必须保持 0 个中文汉字与 0 个全角中文标点。

---

## 3. 日常维护与排障指引

- **每日自动刷新**：`.github/workflows/collect-data.yml`（UTC 00:10）→ 成功后自动触发 `.github/workflows/refresh-dashboard.yml` → push 至 `main` → Vercel 10–20 秒自动上线。本机无任何定时任务。
- **排障入口**：
  1. 先查 `tracker_data/deploy_refresh_status.json` 定位具体采集器状态；
  2. 核查 `scripts/validate_deploy_refresh.py` 是否有新增数据源或状态枚举未登记；
  3. 确认提交作者邮箱为 `281128372+angusggsimid@users.noreply.github.com`（否则 Vercel Hobby 会拒绝部署）。
- **文档索引**：新需求、口径核查或 MCP 扩展，请先阅读 [`docs/INDEX.md`](docs/INDEX.md)。
