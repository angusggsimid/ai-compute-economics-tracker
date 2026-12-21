# AI Compute Economics Monitor · v5 总架构与产品升级蓝图

> **定位锚点**：面向二级市场买方投研的**算力宏观、资本周期与产业链结构监测器**（100% 免费公开数据源 · 零后端数据库 · 零内置 LLM 运行时调用 · 静态站 + 离线单文件 `html_dashboard/ai_compute_economics_monitor.html` 双端一致 · 公开只读远程 MCP 证据节点 · FT / The Economist 纸媒编辑美学）。  
> **基准代码库**：`/Users/agg/Documents/AI Compute Economics`（现网基线 `v4.3` · Commit `8094588` · 数据截止 `2026-12-20` · 构建于 `2026-12-21T04:00:22Z` · `methodologyVersion: 2026-11-04.1` · 覆盖 `15` 项指标、`16/17` 采集器健康、`246` 项 pytest + `132` 项 Playwright 浏览器门禁）。  
> **公网基线确认**：Vercel Production（`tracker_v2` · `https://trackerv2-git-main-angusggsimids-projects.vercel.app/`）已于 `2026-12-21` 切换为公开免 SSO 访问并实测 `HTTP 200`（含 `/data/summary.json`），与 EdgeOne 公开静态镜像并行运行。  
> **严格红线**：遵循 [AGENTS.md](file:///Users/agg/Documents/AI%20Compute%20Economics/AGENTS.md) 与 [UPGRADE_PLAN_V4_1.md](file:///Users/agg/Documents/AI%20Compute%20Economics/docs/UPGRADE_PLAN_V4_1.md) 纪律——**绝不引入股价日线、PE 估值或交易建议**；**绝不将占位、代理或参量推算包装成实测结论**；**绝不搭建脆弱反爬 HTML 爬虫**；跨公司表外租赁与跨实体园区 MW **严禁直接加总**。

---

## 一、v1 → v5 底层抽象演进逻辑与 Citrini 视角照出的 v4 五大盲区

### 1.1 五代架构的底层抽象跃迁

AI Compute Economics Monitor 从未定位为“指标堆砌仪表盘”，而是围绕**资本周期证伪**持续上移抽象层级：

```mermaid
flowchart LR
    V1["v1–v2 · 单点数据收集\n零散爬虫与单卡报价表\n回答: 现在多少钱?"]
    V3["v3 · 三主线因果与状态机\n供给(A)→算力/钱(B)→Token/ROI(C)\n四时钟可证伪状态机"]
    V4["v4.1–v4.3 · 机构信任基座\nB6信用温度计 · Coverage抽屉\nF1-F4撕裂卡 · 跃迁账本 · llms.txt"]
    V5["v5 · 双期限资本周期 × AI 证据终端\n久期错配罗盘 · D&A悬崖/代际蚕食\nBennet归因 · 稀缺转移 · 公开只读MCP"]

    V1 --> V3 --> V4 --> V5
```

| 代际 | 核心抽象对象 | 解决的买方核心问题 | 遗留的结构性天花板 |
|---|---|---|---|
| **v1–v2** | 独立时间序列切片 | “H100/B200 租金和 OpenRouter 用量今天是多少？” | 缺乏跨环节因果链，容易被单点噪音误导。 |
| **v3** | 三主线传导链 + 四时钟状态机 | “当前处于紧缺扩张还是周期拐点？触发条件是否跨层确认？” | 缺少融资约束，无法识别表外高杠杆边际买家的信用收紧。 |
| **v4.1–v4.3** | 信用约束 + 透明治理 + 跨层撕裂 | “边际信用是否在抽血？数据盲区在哪里？哪两环正在反向撕裂？” | 单维时间轴混合短长周期、缺前瞻折旧悬崖与多代蚕食、缺 Token 通缩归因、外部 AI 仍需直吞 `1.16 MB` 原始 JSON。 |
| **v5（本蓝图）** | **双期限资本周期引擎 × 结构性归因 × 公开只读 MCP** | “**0–2Q 现货紧缺是否掩盖了 3–8Q 资本回报崩塌？** Token 下跌是效率通缩还是价格战？稀缺税正在向哪一层转移？外部 AI 投研如何零幻觉逐条复核研报？” | 保持零后端、零内置 LLM 与 100% 公开免费源边界，不触碰付费商业终端与股价行情。 |

### 1.2 Citrini 资本周期视角照出的 v4 五大盲区（附 2026-12-21 实测证据）

基于 `2026-12-21` 仓库真实底表实测，v4.3 架构在资本周期顶部存在五处高价值盲区，直接驱动 v5 的四大升级轨道：

1. **盲区一：单维状态机把“0–2Q 现货偏紧”与“3–8Q 资本周期承压”揉成一团（→ Track A · D1）**
   - **实测证据**：当前短期执行面全面偏紧——台系 15 股近 3 月营收同比 `+73.63%`、近 3 月环比 `+15.14%`、SEC 上游库存红灯 `0` 家、前沿卡实时有卡率中位 `51.9%`、OpenRouter 近 4 周 Token 用量增速 **`+32.6%`**（最新周 `246.8T`）；但远期资本周期已四重亮红——Big-4 26Q3 单季扣租赁 FCF 率跌至 **`-5.4%`**（3/4 家转负，TTM CAPEX/OCF `90.92%`，MSFT 下调 CY26 含租赁指引 `$175B → $170B`）、FRED CCC 信用利差 90D 飙升 **`+213 bps`** 至 `13.70%`（CoreWeave 总债 `$47.5B`、CAPEX/OCF `4.18×`）、Big-5 26Q3 `CAPEX/D&A` 飙至 **`5.17×`**。v4 单一结论难以显性预警这种**「短紧长虚 · 久期错配」**。
2. **盲区二：滞后同比与滚动 18M 管线遮蔽了“并网延期、土建二阶导减速与上游设备牛鞭”（→ Track A · D2 / D3）**
   - **实测证据**：US Census 含 IDC 私人办公建筑支出 `PROFCONS` 同比仍达 `+41.5%`，看似火热，但**单月环比已连续 2 个月回落**（`2026-08 +7.07% → 09 +5.47% → 10 +4.76%`），3M/3M 二阶导加速度较 8 月峰值 `+13.08pp` 腰斩至 `+6.96pp`；私人电力土建 `PRPWRCONS` 单月环比已**连续 4 个月减速**至 `+0.90%`（二阶导降至 `+0.97pp`）。同时，审计 `epoch_data_centers.json` 的 Git 历史发现 `2026-12-08 → 12-12` 仅 4 天内 Microsoft Fairwater Wisconsin 在 `2028-Q2` 固定节点下修 **`-1.894 GW`**，但现有脚本原地覆写且丢弃园区里程碑，无法自动抓出延期漂移。上游设备侧，WFE 三巨头（AMAT/LRCX/KLAC）26Q3 同比飙至 `+53.1%`，亟需与存量出货层拆分监测“5% 需求放缓 → 新增产能缺口腰斩”的牛鞭风险。
3. **盲区三：静态单季折旧掩盖 FY2028 `$400B` 级折旧悬崖，且 B200 单卡跷跷板漏掉四代 GPU 蚕食（→ Track A · D4）**
   - **实测证据**：Big-5 26Q3 单季 CAPEX 达 `$230.42B`，而当季折旧仅 `$44.58B`（`5.17×`）。按微软官方 65% 短寿命资产比例与 2 季转固滞后（CIP Lag）推演，**哪怕 Big-5 从下季起立即缩表 `-25%`**，FY2028 年化折旧仍高达 **`$406B`（5Y）–`$477B`（4Y）**（指引平台 `$200B/Q` 下为 **`$399B`（5Y）–`$468B`（4Y）**，为现 TTM `$153.29B` 的 `2.60×–3.05×`）。硬件侧，仓库 `inferencex_benchmarks.json` 已采集 `h100`/`h200`/`b200`/`b300` 吞吐，实测 OpenRouter Top-9 开源主力模型 60% 利用率按需租卡中位毛利已撕裂为：**`B300 +34.0%`** → **`B200 -54.6%`** → **`H200 -245.7%`** → **`H100 -1,030.9%`**（应用端保本租金仅 `$0.40/h`，击穿 `$0.50/h` 电费运维底线），直接动摇云厂 5–6 年会计折旧假设。
4. **盲区四：粗粒度 Token 均价下跌混淆了“效率通缩 vs 价格战”，按需毛利遮蔽“峰谷固定池 COGS/R&D 会计幻觉”（→ Track B · M1–M4）**
   - **实测证据**：仓库 52 周 OpenRouter 真实数据（`2025-12-15 → 2026-12-07`）显示 4:1 加权挂牌均价暴跌 **`-59.5%`**（`$1.8626 → $0.7538/1M`），但精确链式 Bennet 分解揭示：**闭源同模型纯目录官降仅占总跌幅 `1.7%`**（`-$0.0189`），开源同款托管竞价占 `21.8%`，而**存续模型份额迁移（`38.0%`）+ 低价新一代换代（`38.5%`）合计占 `76.5%`**！v4 将主线 C 一概标为 `价格战失血·偏向硬件` 存在误判风险。此外，按 `8h@80% + 16h@15%` 固定池（24h 均效 `36.67%`）全额分摊，主力开源模型 `GLM-5.3-Flash` 在 B300 自建口径下的毛利会从弹性 `@60%` 的 `+45.1%` 骤降至 **`+10.2%`**；若将 80% 夜间闲卡划转 R&D，账面毛利虚增 **`+40.7 pp`**。
5. **盲区五：缺系统性“稀缺税退潮转移矩阵”、财报季硬证伪计分板，且外部 AI Agent 无法轻量调用（→ Track C · S1–S4 & Track D · 公开只读 MCP）**
   - **实测证据**：`sec_supply_chain.json` 已显示 `MU` 26Q4 毛利率高达 **`86.72%`**、`NVDA 74.82%` 而台系 L4 整机 ODM 仅 `8.87%`（上下游稀缺毛利差 `66–78 pp`），亟需 5 组结构化转移矩阵与 8 项财报季自动证伪计分板。在 AI 投研侧，`public/data/line_b.json` 单文件高达 **`1.16 MB`（`~320,000 tokens`）**，外部 Agent 直接抓取 `llms.txt` 附带的原始 JSON 极易爆仓上下文且丢失语义防线；部署零依赖公网只读 MCP 后，可将单次工具响应压缩至 **`3–7 KB`（压缩比 `>170×`）** 并强制绑定溯源信封。

---

## 二、v5 产品哲学、「反膨胀铁律」与零后端/零内置 LLM 架构总览

### 2.1 六条不可妥协的「反膨胀与投研铁律」

在全面延续 [UPGRADE_PLAN_V4_1.md](file:///Users/agg/Documents/AI%20Compute%20Economics/docs/UPGRADE_PLAN_V4_1.md) 五原则的基础上，v5 确立六条硬边界：

1. **严守首屏五阶段管路与桌面单行顶栏（`55.6px`）**：`#pipeline-hero-slot` 永久保持 5 个 `.pipe-stage` 方块，绝不扩成 6–7 格；桌面端 `.topbar-inner` 在中/英文双模式下**零新增按钮**（仅副标由 `v4` 升至 `v5`），严格锁定单行高度 `55.6px`。
2. **渐进披露（Progressive Disclosure）零噪音**：D1 双期限罗盘以 ≤`48px` 单行可折叠条嵌入 `#macro-brief`；D2/D3/D4/M1/M2/M3/M4 全部收入既有卡片的二级 Tab、控件开关或底部折叠面板；MCP 接入入口收敛进页脚菜单与既有 `#coverage-drawer` 第 4 Tab。
3. **诚实分层，严禁跨口径拼接与伪造实测**：缓存降价（M1）拆分为「实测挂牌 Bennet 分解 + 虚线隔离的缓存参量桥（`推算`）+ Ornn OTPI 实成交楔（`部分`）」；存储价差（S2）拆分为「SEC XBRL 实测 + FRED PPI 宏观锚 + 人工核验快照」；2023–2025 GPU 历史锚与 2026+ 自采日频继续保持硬断缝。
4. **严禁跨主体加总与越界做证券行情**：`b5RoleFlips`、`a3PhysicalFriction`、`leaseExposureByCompany`、`appRoiLedger`、`neocloudDebt` 均携带 `sumForbidden: true` 语义锁；全站新增 JSON 字段与文案强制过反证券行情扫描（零股价、零 PE、零目标价、零买卖评级）。
5. **离线单文件与双语零退化**：所有前端新增视图必须同时通过在线 `public/`、本地 `file://` 离线单文件 [ai_compute_economics_monitor.html](file:///Users/agg/Documents/AI%20Compute%20Economics/html_dashboard/ai_compute_economics_monitor.html)（`window.__INLINE_DATA__` 严格零 `NaN`/`Infinity`）、`1440px` / `390px` 零横向溢出及英文零 CJK 泄露门禁。
6. **零后端数据库 · 零内置 LLM · 公开只读最小攻击面**：全站继续 100% 静态构建；公网远程 MCP（`api/mcp.ts`）采用零第三方依赖 Node 22 TypeScript Serverless 函数，只读直取随包打包的 `1.90 MB` 静态 JSON（不查库、不发外网 `fetch`、不持密钥、不调任何 LLM API），在 Vercel Hobby 免费层内稳定运行。

### 2.2 零后端 / 零内置 LLM 全链路系统架构总览图

```mermaid
flowchart LR
    subgraph CI["1. GitHub Actions 每日流水线（零密钥 · noreply 邮箱）"]
        C1["collect-data.yml (00:10 UTC)\n现有17源 + D2 Epoch不可变归档\n+ D3 ONTO/TER/POWL + M1 is_open_weight\n+ S2 FRED CSV退避加固"]
        C2["engine/v5_capital_cycle.py\nD1双期限 · D2漂移/二阶导\nD3牛鞭 · D4折旧悬崖/4代蚕食"]
        C3["engine/v5_market.py + canonical_metrics.py\nM1 Bennet瀑布 · M2角色台账 · M3固定池\nM4 VC潮汐 · S1稀缺矩阵 · S2/S3/S4"]
        C4["build_time_series_dashboard.py\n产出 Schema v5 JSON + 离线单文件 HTML\n+ llms.txt + feed.xml + weekly_brief.json"]
        C5["四层门禁\npytest + Playwright + Node22 MCP契约\n+ 双语零CJK + 离线file://"]
        C1 --> C2 & C3 --> C4 --> C5
    end

    subgraph HOST["2. 双静态托管 + 零依赖只读远程 MCP（Vercel Hobby 免费层）"]
        CDN["Static CDN（Vercel Production 公开 HTTP 200\n+ EdgeOne 极速镜像）\npublic/index.html · data/*.json · llms.txt · feed.xml"]
        MCP["Vercel Serverless: api/mcp.ts (Node 22 零依赖 TS)\nincludeFiles: 12核心切片 (~1.90MB) + llms.txt\n模块级内存只读缓存 · 冷启动<80ms · 热响应<5ms\n7只读工具 + 8资源 + 强制溯源信封 + 24KB上限"]
    end

    subgraph CONSUMERS["3. 人类买方终端 & 外部 AI 投研生态"]
        U1["浏览器在线 / 离线单文件 HTML\nStory 5幕 + Full 18卡 + Coverage/MCP抽屉"]
        U2["Antigravity / Cursor / Windsurf / Claude\nStreamable HTTP POST /api/mcp\nObsidian × 研报 4步零幻觉复核"]
        U3["离线/内网伴生包\nuvx mcp_server/ (零依赖 Python stdio)"]
        U4["Phase-2 可选静默哨兵\nnotify_diff_webhook.py\n仅跃迁/撕裂红灯/周一触发"]
    end

    C5 -->|"git push main"| CDN & MCP
    C5 -.->|"可选 Secret"| U4
    CDN --> U1
    CDN -.->|"远程TTL缓存或本地repo"| U3
    MCP -->|"JSON-RPC 2.0 (3-7KB)"| U2
```

### 2.3 现网部署拓扑与 Vercel Production 公开化现状（关键基线确认）

- **已验证现网状态（2026-12-21）**：用户已将 Vercel 项目 `tracker_v2`（`prj_QtBKCz4MqPcNU0HjC3XCa3MBC1ri`）的 Production 环境调整为公开免 SSO 访问，实测 `https://trackerv2-git-main-angusggsimids-projects.vercel.app/` 与 `/data/summary.json` 均稳定返回 **`HTTP 200`**。
- **v5 运维纪律**：**保持 Vercel Production 公开无 SSO（Standard Protection：仅保护 Preview，Production 永久公开）并清理 `README.md` 中的过时私密 SSO 标注**；将公开可达性写入 `scripts/smoke_mcp_live.py` 自动化冒烟门禁，防止后续误改配置导致外部 MCP 客户端被 302 登录页拦截。
- **Git 与 Hobby 部署红线**：沿用 [AGENTS.md](file:///Users/agg/Documents/AI%20Compute%20Economics/AGENTS.md) 规则，所有本地及 GitHub Actions 提交强制使用 `281128372+angusggsimid@users.noreply.github.com`，避免 Vercel Hobby 拒绝部署。

---

## 三、现有底表实证盘点、诚实边界声明与统一 Schema v5 数据契约

### 3.1 仓库现有底表审计与“已采未用”资产盘点（截至 `2026-12-21`）

| 资产路径 | 实测规模与时间跨度 | v5 直接复用价值与审计发现的真实缺口 |
|---|---|---|
| `tracker_data/backfills/capex_official_history.json` | 56 季财报行（Big-4 `24Q1..26Q3` 11 季；ORCL `24Q1..26Q4` 12 季）、130 一手披露行 | **支撑 D4 / M2 / S4**。发现 3 处真实空值：`MSFT 24Q1/24Q2` 缺 D&A、`ORCL 24Q1` 缺 CAPEX/D&A/OCF、`GOOGL 24Q1` 缺营收；D4 队列模型必须显式记入 `missingInputCells` 并用最新有效季校准，严禁静默填零。 |
| `tracker_data/backfills/epoch_data_centers.json` | 101 园区（81 已投产 `16.442 GW` IT / 18M 待建新增 `+14.415 GW` IT）、28 季序列 | **支撑 D2 / M2 / S3**。Git 历史已有 13 次提交（5 次 `sourceSha256` 变更），但脚本每日覆写且丢弃单园区 `(Date, IT MW)` 里程碑，且滚动 18M 窗口受日历推移污染。需增加 `campusTimelines` 与变更触发式不可变归档。 |
| `tracker_data/backfills/sec_supply_chain.json` | 11 家美股 10-Q/10-K（每家连续 10 季 `2024-06..2026-12`；`MU` 至 `26Q4`） | **支撑 D3 / S1 / S2 / S4**。已实测 `MU GM 86.72%`、`NVDA 74.82%`、`SMCI 12.74%`、`GEV RPO $196.72B (+45.4%)`。缺先进封装测试与纯配电开关柜双 RPO 标的，新增 3 家纯美股 `ONTO`/`TER`/`POWL` 即可补齐。 |
| `tracker_data/backfills/credit_financing.json` | FRED 利差 786 日（至 `2026-12-17`）+ Census 土建 106 月（至 `2026-10`） | **支撑 D1 / D2 / S2 / S3**。已具完整月度序列但缺 `MoM`、`accel3m3mPp` 与 `decelStreakMonths`；另审计发现 5 条 FRED 序列存在 `Unexpected FRED CSV header` 非阻塞告警（当前 `credit_financing: partial`），须加固请求头与指数退避重试。 |
| `tracker_data/backfills/inferencex_benchmarks.json` + `public/data/line_b.json` | 78 条实测吞吐（**已含 `h100/h200/b200/b300/gb200/gb300` 6 种硬件**）+ 5 卡 Tier-1 挂牌日频 | **“已采未用”金矿（支撑 D4 / M3）**：`canonical_metrics.py` `CLUSTER_PAYBACK_SPEC` 已备齐四代成本，但 `INFERENCEX_OWNED_COST_HR` 漏算了 `h200`/`h100`；且 `agentic_traces` 自带实测 `theoretical_cache_hit_rate`（`95.1%–97.8%`）可直接作 M1 参量锚。 |
| `tracker_data/backfills/openrouter_price_ledger.json` + `openrouter_cost_index.json` | 1,227 模型 / 479 在售 + 52 完整周（`2025-12-15..2026-12-07`，69 唯一 Top-9 slug 含 12 `:free`） | **支撑 M1**。上游 `/api/v1/models` **原生免费返回 `is_open_weight` 与 `hugging_face_id`**，但采集脚本尚未写入账本；另第 1 周与第 52 周 Top-9 重合为 0（相邻两周重合中位 8/9、91.5% 权重），且 `cache_read` 仅自 `2026-07-06` 起逐步覆盖、`12-07` 起达 100%。 |
| `tracker_data/backfills/reference_index_history.json` | Ornn OCPI + Ornn OTPI 506 行（`2026-06-04..2026-12-18`） | **支撑 M1 / S1**。OTPI 实成交价（Anthropic `-62.9%`、OpenAI `-66.7%`、DeepSeek `-77.6%`）可与挂牌价构造实成交隐含折价楔。 |
| `public/data/*.json`（全量 27 文件） | 总计 `3,655,130 B`（`3.49 MB`）；11 个核心切片 + `llms.txt` 仅 **`1.90 MB`** | **支撑 Track D MCP**：其中 `line_b.json` 单文件达 **`1.16 MB`（`~320k tokens`）**（含 `~430 KB` 旧兼容重复数组），经 `api/mcp.ts` 投影裁剪后单次输出 `3–7 KB`（压缩比 **`>170×`**）。 |

### 3.2 免费公开源诚实边界分层（绝不造假）

| 研究维度 | `实测 (full)` / `部分 (partial)` 层 | `推算 (proxy)` 参量层 | `人工核验 (manual)` 治理层 | `已拒数据源 (rejected)` |
|---|---|---|---|---|
| **Token 缓存降价归因（M1）** | 52 周挂牌价周度链式精确 Bennet 分解（`full`）+ Ornn OTPI 实成交隐含折价楔（`partial`） | 最新周 `inputCacheReadUsdPer1m` × 命中率滑块参量桥（`proxy`，虚线隔离） | 22 个已下架历史 Top-9 slug 的 `open_weight_registry.yml` | 无（OpenRouter 公开 API 不提供历史实测缓存命中率，严禁编造） |
| **存储现货 vs 合约价差（S2）** | `MU`（可选 `WDC`/`STX`）SEC 10-Q/10-K GAAP 毛利与 DIO（`full`） | FRED BLS `PCU334413334413` 半导体出厂 PPI（月频 `proxy`，可选） | 官方业绩会/公报引用的季度现货-合约背离锚（`manual`） | DRAMeXchange / TrendForce 付费/反爬每日报价表 |
| **电网并网队列与物理摩擦（D2/S3）** | Epoch 101 园区固定季度快照 Diff（`partial`）+ Census `PROFCONS`/`PRPWRCONS` 二阶导（`full`） | — | ERCOT/PJM 负荷队列里程碑、禁建令与社区摩擦事件（`manual`，`sumForbidden`） | Cleanview 商业平台、ERCOT/PJM 非结构化 PDF 爬虫、Census C30 `.xlsx`（CF 403） |
| **寡头角色翻转 & VC 潮汐（M2/M4）** | 关联 Epoch `topOwners` 已投产 IT 电力占比（`partial`） | — | `compute_role_flips` 与 `vc_funding_tide`（强制一手 URL + 原文摘录 + 证伪条件） | PitchBook API / CB Insights / Crunchbase Pro |
| **上游扩产设备牛鞭（D3）** | 现有 11 家 + 新增 `ONTO`/`TER`/`POWL` 纯美股 SEC 10-Q/10-K（`full`） | — | — | 非美股 20-F/半年报设备商（ASML / BESI / ASMPT / Advantest） |

### 3.3 统一 Schema v5 增量数据契约（SSOT · 100% 向后兼容 v4.3）

**兼容承诺**：所有带版本号的数据切片（`meta.json`、`summary.json`、`line_a.json`、`line_b.json`、`line_c.json`、`sandbox.json`、`coverage.json`、`transitions.json`）的 `schemaVersion` 统一升至 `5`，并将 `coverage.json` 的 `registryVersion` 升至 `"2026-12-21.5"`；**同时严格冻结 `methodologyVersion` 为 `"2026-11-04.1"`**（因 `html_dashboard/gpu_landscape.py` 与 `html_dashboard/index_freeze.py` 将历史周度 GPU 冻结快照与 `METHODOLOGY_VERSION` 强绑定，修改会触发 `apply_weekly_freezes()` 校验失败并破坏 `test_index_freeze.py` / `test_gpu_landscape.py` 不可变历史锁）。**严格遵循只增不删（Additive-Only）**：全部现有 v4.3 键名、类型与语义原封不动保留；全部输出通过 `json.dumps(..., allow_nan=False)` 序列化，无限值或缺失值一律输出 `null` 配合显式布尔/原因标记。

```jsonc
// 1. public/data/summary.json（新增顶层键 dualHorizon）
{
  "schemaVersion": 5,
  "dualHorizon": {
    "regime": "DISSONANT_AIR_POCKET_WATCH", // ALIGNED_EXPANSION | DISSONANT_AIR_POCKET_WATCH | DISSONANT_BOTTOMING_RECOVERY | ALIGNED_CONTRACTION | TRANSITIONAL_MIXED
    "regimeLabelZh": "短紧长虚 · 久期错配预警",
    "regimeLabelEn": "Dissonant · Air-Pocket Watch",
    "tone": "danger",
    "headlineZh": "短期 0–2Q 现货与交付仍偏紧（+3/4），但 3–8Q 现金流、折旧悬崖、信用与土建二阶导全面承压（-4/4）。",
    "headlineEn": "Near-term 0-2Q spot/execution remains tight (+3/4), while 3-8Q cash burn, D&A cliff, credit, and starts momentum flash red (-4/4).",
    "shortHorizon": {
      "state": "TIGHT_EXPANDING", "labelZh": "偏紧扩张", "labelEn": "Tight & Expanding",
      "score": 3, "maxScore": 4,
      "signals": [
        { "id": "S1_SUPPLY_EXEC", "score": 1, "reading": "台系近3月环比 +15.1% · 红灯0家", "readingEn": "TW 3M/3M +15.1% · 0 inv red flags", "anchor": "section-a1" },
        { "id": "S2_RENT_SPOT",   "score": 0, "reading": "B200 Tier-1 挂牌30D 0.0% vs Ornn 30D -13.4%", "readingEn": "B200 Tier-1 list 30D 0.0% vs Ornn 30D -13.4%", "anchor": "section-b2" },
        { "id": "S3_AVAIL_TIGHT", "score": 1, "reading": "前沿有卡率中位 51.9%", "readingEn": "Frontier avail median 51.9%", "anchor": "section-b3" },
        { "id": "S4_TOKEN_FLOW",  "score": 1, "reading": "OpenRouter 近4周 +32.6%", "readingEn": "OpenRouter 4W volume +32.6%", "anchor": "section-c3" }
      ]
    },
    "longHorizon": {
      "state": "STRAINED", "labelZh": "远期承压", "labelEn": "Long-Horizon Strained",
      "score": -4, "maxScore": 4,
      "signals": [
        { "id": "L1_STARTS_GRID", "score": -1, "reading": "美办公/IDC土建 MoM 2连降 · 电力4连降（v5.1 叠加 Epoch -1.89GW）", "readingEn": "US office/IDC MoM 2m decel · power 4m decel (+Epoch -1.89GW in v5.1)", "anchor": "section-a3" },
        { "id": "L2_CAPEX_FCF",   "score": -1, "reading": "Big-4 CAPEX/OCF 90.9% · 3/4单季负FCF", "readingEn": "Big-4 CAPEX/OCF 90.9% · 3/4 neg Q FCF", "anchor": "section-b4" },
        { "id": "L3_DA_CLIFF",    "score": -1, "reading": "Big-5 CAPEX/D&A 5.17× · FY28 5Y折旧 $399B", "readingEn": "Big-5 CAPEX/D&A 5.17x · FY28 5Y D&A $399B", "anchor": "section-b4" },
        { "id": "L4_CREDIT_LEV",  "score": -1, "reading": "CCC OAS 90D +213bps · CRWV 4.18×", "readingEn": "CCC OAS 90D +213bps · CRWV 4.18x", "anchor": "section-b6" }
      ]
    },
    "forwardCurveCounterCheck": {
      "anchorSource": "semianalysis_1y_contract_h100",
      "spotUsdHr": 4.455, "forward1yUsdHr": 2.9, "backwardationUsdHr": 1.555, "backwardationPct": 53.6,
      "forward90dChangePct": 3.6, "spot90dChangePct": 27.5,
      "counterCheckStatus": "backwardation_deepening", // scarcity_priced_forward | backwardation_deepening | insufficient_reserved_sample
      "neocloudReserved": { "minProvidersGate": 3, "qualifyingGpuCount": 0 }
    }
  }
}

// 2. public/data/line_a.json（新增 gridStartsMomentum, a3PhysicalFriction, a4MemorySpreadAudit；扩展 secSupplyChain.bullwhipTab）
{
  "schemaVersion": 5,
  "gridStartsMomentum": {
    "epochDrift": {
      "asOfDate": "2026-12-20", "baselineSnapshotDate": "2026-12-08",
      "windowDays": 12, "isWarmup": true,
      "warmupNote": "快照归档始于 2026-12-08（已积累 12 天，满 90 天后启用标准 90D 漂移窗口）",
      "fixedQuarterGrid": [
        { "quarter": "2026-Q4", "baseItGw": 17.856, "curItGw": 18.013, "deltaItGw": 0.157 },
        { "quarter": "2027-Q2", "baseItGw": 21.071, "curItGw": 21.112, "deltaItGw": 0.041 },
        { "quarter": "2027-Q4", "baseItGw": 26.663, "curItGw": 26.848, "deltaItGw": 0.185 },
        { "quarter": "2028-Q2", "baseItGw": 32.395, "curItGw": 31.054, "deltaItGw": -1.341 }
      ],
      "campusEvents": [
        { "name": "Microsoft Fairwater Wisconsin", "owner": "Microsoft", "kind": "SLIPPED", "deltaTargetItMw": -1894.0, "deltaOpItMw": 0.0, "slippageDays": null },
        { "name": "Meta Prometheus", "owner": "Meta", "kind": "ACCELERATED_OR_EXPANDED", "deltaTargetItMw": 553.0, "deltaOpItMw": 157.0, "slippageDays": null }
      ]
    },
    "censusMomentum": {
      "asOfMonth": "2026-10",
      "office": { "seriesId": "PROFCONS", "latestUsdB": 154.04, "momPct": 4.76, "yoyPct": 41.5, "seq3m3mPct": 19.93, "accel3m3mPp": 6.96, "peakAccel3m3mPp": 13.08, "peakAccelMonth": "2026-08", "decelStreakMonths": 2, "series": [] },
      "power":  { "seriesId": "PRPWRCONS", "latestUsdB": 174.12, "momPct": 0.90, "yoyPct": 13.7, "seq3m3mPct": 5.72, "accel3m3mPp": 0.97, "peakAccel3m3mPp": 5.74, "peakAccelMonth": "2026-08", "decelStreakMonths": 4, "series": [] }
    }
  },
  "secSupplyChain": {
    "bullwhipTab": {
      "status": "LATE_CYCLE_CATCHUP", "statusLabelZh": "设备冲高 · 关注见顶", "statusLabelEn": "Late-Cycle Catchup",
      "tone": "watch", "latestQuarter": "2026-Q3",
      "volumeGroupTickers": ["NVDA", "MU", "SMCI", "AMD"],
      "equipmentBuckets": { "wfe": ["AMAT", "LRCX", "KLAC"], "adv_pkg_test": ["ONTO", "TER"], "power_thermal": ["GEV", "ETN", "VRT", "POWL"] },
      "latest": {
        "volumeMedianRevYoyPct": 200.4, "equipMedianRevYoyPct": 35.0,
        "wfeMedianRevYoyPct": 53.1, "advPkgTestMedianRevYoyPct": null, "powerThermalMedianRevYoyPct": 28.0,
        "equipMinusVolumeYoyPp": -165.4, "equipYoyAccelPp": 13.1, "volumeYoyAccelPp": null, "rpoCompositeYoyPct": 45.4
      },
      "quarterlySeries": []
    }
  },
  "a3PhysicalFriction": {
    "evidenceTier": "partial_plus_manual", "sumForbidden": true,
    "autoSummary": {
      "operationalItGw": 16.442, "pipeline18mAddedItGw": 14.415,
      "latestQuarterDeltaItGw": 2.1223, "powerConstruction3mSeqPct": 5.72 // SSOT 直接引用 censusMomentum.power.seq3m3mPct
    },
    "events": [] // 来自 manual_official_events.yml -> physical_friction_events（统一含 grid_queue_milestone）
  },
  "a4MemorySpreadAudit": {
    "evidenceTier": "full_sec_plus_manual_spread",
    "secHardAnchors": { "muLatestGmPct": 86.72, "muDioDays": 118.4, "muRevYoyPct": 366.3, "optionalPeers": ["WDC", "STX"] },
    "fredPpiProxy": { "seriesId": "PCU334413334413", "latestMonth": null, "yoyPct": null, "status": "optional_v5_2" },
    "curatedSpotContractSnapshots": [] // 来自 manual_official_events.yml -> memory_spot_contract_snapshots
  }
}

// 3. public/data/line_b.json（新增 depreciationCliff, vintageCannibalization, b5RoleFlips）
{
  "schemaVersion": 5,
  "depreciationCliff": {
    "anchorQuarter": "26Q3",
    "assumptions": {
      "shortLivedShare": 0.65, "shortLivedSourceNote": "Microsoft FY26 Q2 财报官方口径（约 2/3 CAPEX 投向短寿命资产）",
      "buildingLifeYears": 15, "cipCommissioningLagQuarters": 2, "legacyQuarterlyDecayRate": 0.05,
      "accountingNote": "3Y/4Y 反映 2024+ 队列经济折旧敏感度；US GAAP（ASC 250-10-45-17）缩短年限采用未来适用法，不追溯重述历史财报。"
    },
    "missingInputCells": ["MSFT:24Q1:da", "MSFT:24Q2:da", "ORCL:24Q1:capex", "ORCL:24Q1:da"],
    "defaultPath": "guidance_plateau", "defaultLifeYears": 5,
    "groups": {
      "big5": {
        "observedQuarters": [], "ttmCapexUsdB": 691.01, "ttmDaUsdB": 153.29, "legacyDaAnchorUsdB": 16.37,
        "paths": {
          "guidance_plateau":   { "labelZh": "指引平台 ($200B/季)", "quarterlyCapexUsdB": 200.0, "byLifeYears": { "3": {"fy27UsdB": 409.0, "fy28UsdB": 538.0, "q28q4AnnualizedUsdB": 578.0, "quarters": []}, "4": {"fy27UsdB": 335.0, "fy28UsdB": 468.0, "q28q4AnnualizedUsdB": 510.0, "quarters": []}, "5": {"fy27UsdB": 286.0, "fy28UsdB": 399.0, "q28q4AnnualizedUsdB": 441.0, "quarters": []}, "6": {"fy27UsdB": 254.0, "fy28UsdB": 349.0, "q28q4AnnualizedUsdB": 385.0, "quarters": []} } },
          "flat_latest":        { /* 持平 26Q3 $230.4B/Q */ },
          "air_pocket_minus25": { /* 线性缩表 -25% */ },
          "zero_new_floor":     { /* 零新增开支底板 */ }
        }
      },
      "big4ExOrcl": { /* 同构，指引平台 $175B/季 */ }
    },
    "byCompany": [ /* ticker, disclosedUsefulLifeY, ttmCapexUsdB, ttmDaUsdB, capexToDaX, fy28DaByLifeUsdB */ ]
  },
  "vintageCannibalization": {
    "asOfDate": "2026-12-20", "utilizationAssumedPct": 60, "cloudPaybackUtilPct": 70,
    "scopeNote": "基于 InferenceX agentic_traces（FP4/FP8 MoE 推理）与 OpenRouter Top-9 开源主力模型定价；Hopper 在非 FP4 训练/微调仍具残值，但前沿低价推理已被 Blackwell 深度蚕食。",
    "vintages": [
      /* 4 代完整对象：B300 / B200 / H200 / H100 */
      /* 含 liveTier1RentUsdHr, ownedCostUsdHr, capexUsd, fixedOpexUsdHr, matchedModelCount,
         medianOwnedGm60Pct, medianRentalGm60Pct, medianAppBreakevenRent60UsdHr, impliedRentRepricingPct,
         cloudPaybackAtLive70Months, cloudPaybackAtAppBreakeven70Months (无法回本为 null),
         unviableAtAppBreakeven, revEfficiencyVsB300Pct, status, statusLabelZh, statusLabelEn */
    ]
  },
  "b5RoleFlips": {
    "evidenceTier": "manual", "sumForbidden": true,
    "countsByState": { "buyer": 4, "efficiency_pivot": 1, "reallocator_seller": 0, "sovereign_backstop": 1 },
    "hasActiveReallocator": false,
    "entities": [ /* flipId, entity, entityGroup, ticker, eventDate, roleState, previousRoleState, flipSeverity, directionImpact, capacityScopeNote, affectedGwRef, epochOperationalGwSharePct, disclosureTier, sourceUrl, sourceExcerpt, falsificationTrigger, verifiedDate */ ]
  }
}

// 4. public/data/line_c.json（扩展 stance, c2Profitability；新增 c3DeflationWaterfall, c4dVcFundingTide）
{
  "schemaVersion": 5,
  "stance": {
    /* 保留全部 v4.3 字段 */
    "deflationDriver": "EFFICIENCY_MIX_DEFLATION", // EFFICIENCY_MIX_DEFLATION | LIST_PRICE_WAR_SQUEEZE | NOT_APPLICABLE
    "deflationDriverSummary": "近52周挂牌均价跌59.5%，其中闭源同款官降仅占1.7%，结构迁移与换代占76.5%。",
    "deflationDriverSummaryEn": "52W listed avg fell 59.5%: closed-model pure list cuts explain only 1.7%, while mix shift & generational turnover explain 76.5%."
  },
  "c2Profitability": {
    /* 保留 b300/b200/gb300 中位数与 models[]，新增 h200/h100 中位数与固定池参数 */
    "medianH200OwnedGm60Pct": -69.6, "medianH200RentalGm60Pct": -245.7,
    "medianH100OwnedGm60Pct": -496.6, "medianH100RentalGm60Pct": -1030.9,
    "fixedPoolSpec": {
      "peakHours": 8, "offpeakHours": 16, "peakUtil": 0.80, "offpeakUtil": 0.15,
      "effective24hUtil": 0.3667, "offpeakIdleFraction": 0.5667, "defaultRdAbsorbAlpha": 0.80
    },
    "models": [
      {
        "hardware": {
          "b300": {
            "owned":  { /* 保留既有字段 + 新增（仅自建/包年包月固定算力池适用固定闲卡重分类） */ "fixedPoolFullGmPct": 60.7, "fixedPoolRdReclassGmPct": 78.5, "cogsRdIllusionGapPp": 17.8 },
            "rental": { /* 保持既有弹性按需租卡字段不变（按需租卡无 16h 固定闲置资产，不设 COGS→R&D 重分类幻觉键） */ }
          }
          /* 同步扩展 b200, h200, h100, gb300 */
        }
      }
    ]
  },
  "c3DeflationWaterfall": {
    "method": "chained_weekly_exact_bennet_additive",
    "evidenceTier": "full_listed_plus_proxy_cache", "defaultWindow": "52W",
    "windows": {
      "52W": {
        "startDate": "2025-12-15", "endDate": "2026-12-07",
        "startBlendedUsdPer1m": 1.8626, "endBlendedUsdPer1m": 0.7538,
        "totalDeltaUsd": -1.1088, "totalDeltaPct": -59.5, "residualError": 0.0,
        "truncationWeeksCount": 11, "freeSharePpChange": -4.70 /* 实测 13.46%→8.76% */, "openWeightSharePpChange": null /* v5.0-beta 补采 is_open_weight 后实算，严禁占位填零 */,
        "steps": [
          { "id": "closed_list_cut", "label": "闭源同款目录调价", "labelEn": "Closed pure list cuts", "deltaUsd": -0.0189, "shareOfDropPct": 1.7, "tier": "full" },
          { "id": "open_host_churn", "label": "开源同款托管竞价", "labelEn": "Open-weight host churn", "deltaUsd": -0.2421, "shareOfDropPct": 21.8, "tier": "full" },
          { "id": "surviving_mix",   "label": "存续模型份额迁移", "labelEn": "Surviving mix shift",   "deltaUsd": -0.4213, "shareOfDropPct": 38.0, "tier": "full" },
          { "id": "gen_turnover",    "label": "新一代低价模型换代", "labelEn": "Generational turnover", "deltaUsd": -0.4264, "shareOfDropPct": 38.5, "tier": "full" }
        ]
      },
      "90D": { /* 同构 */ }
    },
    "cachingBridgeLatest": {
      "evidenceTier": "proxy", "asOfWeek": "2026-12-07", "cachePriceMappedPct": 100.0,
      "caveat": "OpenRouter 公开 API 不披露真实缓存命中率；以下为基于账本实测缓存读价的参量敏感度桥。",
      "scenarios": [
        { "id": "4to1_c75",  "ioRatio": "4:1",  "cacheHitPct": 75, "listUsd": 0.7538, "effUsd": 0.5357, "deltaPct": -28.9 },
        { "id": "15to1_c75", "ioRatio": "15:1", "cacheHitPct": 75, "listUsd": 0.5044, "effUsd": 0.2488, "deltaPct": -50.7 }
      ]
    },
    "realizedWedgeOrnn": {
      "evidenceTier": "partial", "asOfDate": "2026-12-18",
      "labs": [ { "lab": "anthropic", "otpiUsd": 0.6583, "flagship4to1ListUsd": 7.20, "impliedDiscountPct": -90.9 } ]
    }
  },
  "c4dVcFundingTide": {
    "evidenceTier": "manual",
    "nonRevenueWarning": "一级市场融资参照（非付费收入）：用于监测融资补贴循环需求风险，严禁等同商业化 ARR。",
    "quarters": [ /* quarter, totalVcUsdB, aiVcUsdB, aiShareOfTotalVcPct, aiVcVsOpenrouterAnnualizedRatio, sourceUrl, sourceExcerpt */ ]
  }
}

// 5. public/data/sandbox.json（新增 schemaVersion: 5, scarcityTransferMatrix, earningsFalsificationScorecard）
{
  "schemaVersion": 5,
  "series": [ /* 保留原有 12 条 + 新增 line_b:big5_da_cliff_5y, line_a:profcons_3m3m */ ],
  "fractureCards": [ /* 保留原有 F1–F4 */ ],
  "scarcityTransferMatrix": {
    "evidenceTier": "mixed_full_partial_proxy",
    "noMarketPricePolicy": "仅度量基本面 GAAP 毛利率、物理错配与实测租金/Token 价差，严禁接入股价或 PE。",
    "pairs": [ /* id: P1..P5, upstreamLabel, downstreamLabel, upstreamReading, downstreamReading, spreadReading, status, statusLabel, statusLabelEn, tone, evidenceBadge, trend4q, watchFor, targetAnchor */ ]
  },
  "earningsFalsificationScorecard": {
    "asOfDate": "2026-12-20",
    "summaryCounts": { "intact": 4, "watch": 3, "falsified": 1, "pending": 0 }, /* v5.2 全量就绪目标态示例；v5.1 阶段 Q5 待 M2 上线前自动优雅降级为 pending（pending >= 1） */
    "items": [ /* id: Q1..Q8, title, titleEn, status, reading, ruleIntact, ruleFalsified, evidenceBadge, targetAnchor */ ]
  }
}
```

### 3.4 跨轨道 SSOT 字段 ↔ 7 个 MCP 工具 100% 精确映射表（零命名漂移锁）

| MCP 工具名（严格 7 个） | 读取的静态切片（`public/data/`） | 精确读取的 Schema v5 键路径（`api/_lib/tools.ts`） | MCP 响应投影键（v4.3 未就绪时返回 `pending_v5_upgrade`） |
|---|---|---|---|
| **1. `get_cycle_snapshot`** | `summary.json`, `meta.json`, `coverage.json`, `sandbox.json`, `line_b.json` | `summary.dualHorizon`、`sandbox.fractureCards`、`sandbox.earningsFalsificationScorecard`、`line_b.b6Credit.regime` | `v5_dual_horizon`（映射 `summary.dualHorizon`）、`earnings_falsification_scorecard`（当 `include_scorecard=true`） |
| **2. `get_supply_chain_bottlenecks`** | `line_a.json`, `sandbox.json`, `coverage.json` | `line_a.gridStartsMomentum`、`line_a.secSupplyChain.bullwhipTab`、`line_a.a3PhysicalFriction`、`line_a.a4MemorySpreadAudit`、`sandbox.scarcityTransferMatrix` | `v5_extensions.{grid_starts_momentum, equipment_bullwhip, physical_friction, memory_spread_audit, scarcity_transfer_matrix}` |
| **3. `get_compute_pricing_and_credit`** | `line_b.json`, `coverage.json`, `providers.json`（可选） | `line_b.depreciationCliff`、`line_b.vintageCannibalization`、`line_b.b5RoleFlips`（+ 既有 `b1..b6`, `frozenGpuHistory`） | `v5_extensions.{depreciation_cliff, vintage_cannibalization, b5_role_flips}` |
| **4. `get_token_economics_and_roi`** | `line_c.json`, `coverage.json` | `line_c.stance.deflationDriver`、`line_c.c2Profitability.{fixedPoolSpec, medianH200*, medianH100*, models[].hardware.*.owned.{fixedPool*, cogsRdIllusionGapPp}}`、`line_c.c3DeflationWaterfall`、`line_c.c4dVcFundingTide` | `stance.deflation_driver`、`c2_profitability.{fixed_pool, median_h200_*, median_h100_*}`、`v5_extensions.{deflation_waterfall, vc_funding_tide}` |
| **5. `get_regime_transitions_and_diff`** | `transitions.json`, `summary.json`, `sandbox.json`, `weekly_brief.json`（可选）, `changelog.json`（可选） | `transitions.events[]`、`summary.thesis.whatChanged`、`summary.dualHorizon`、`weekly_brief` | `weekly_brief`（优先读 `weekly_brief.json`，未生成时由确定性模板实时合成） |
| **6. `get_coverage_and_provenance`** | `coverage.json`, `manifest.json`, `meta.json` | `coverage.{publishable, summary, indicators, collectors, rejectedSources}`、`manifest.field_availability` | 全量透明返回（含 v5 新增的 5 项已拒源与采集器降级态） |
| **7. `audit_external_claim`** | 按 `topic` 路由读取上述 6 个切片 | 综合读取 `summary.dualHorizon`、`line_a.gridStartsMomentum`、`line_a.secSupplyChain.bullwhipTab`、`line_b.{depreciationCliff, vintageCannibalization, b5RoleFlips}`、`line_c.{c3DeflationWaterfall, c2Profitability}`、`sandbox.{fractureCards, scarcityTransferMatrix, earningsFalsificationScorecard}` | 双侧 `supporting_metrics[]` + `counter_evidence_metrics[]` + `falsification_triggers[]` + `guardrail_traps_detected[]` + `obsidian_citation_callout` |

---

## 四、四大升级轨道工程详设

### Track A · 方向一：资本周期、久期错配与多代硬件衰减（`engine/v5_capital_cycle.py`）

#### 模块 D1 · 双期限周期罗盘（`Dual-Horizon Compass`）
- **架构纪律**：作为 `engine/v5_capital_cycle.py:evaluate_dual_horizon_compass()` 只读合成层运行，**绝不修改 `thesis_engine.py` 现有四时钟的状态转移与历史跃迁语义**。
- **确定性离散计分（Zero-LLM）**：两条时间轴各由 4 个硬观测信号组成，每项严格映射 `{+1, 0, -1}`（缺项不计分，有效项需 `≥ 3`）：
  - **短期执行轴（`Short Horizon · 0–2Q`）**：
    1. `S1_SUPPLY_EXEC`：`line_a.taiwanSupplyChain.summary.fourLinkMedianSeq3m3mPct` + `secSupplyChain.inventoryTab.digestionRedCount`（`≥ +5%` 且红灯 `0` → `+1`；`< -5%` 或红灯 `≥ 2` → `-1`）；
    2. `S2_RENT_SPOT`：`summary.thesis.clocks.supply.metrics.frontierPanels["ornn:B200"].change30dPct`（`2026-12-20` 实测 `-13.38%`，并同步在 `canonical_metrics.py` 为 `line_b.b2Basis.byGpu[gpu]` 暴露只读镜像键 `ornnChange30dPct`）+ `line_b.b2Basis.byGpu.B200.crossLayerDivergent` + `line_b.b1PricingDesk.cards.B200.change30dPct`（实测 `0.0%`，Tier-1 中位挂牌价 `$8.99` 持平）（挂牌与 Ornn 成交 30D 均 `≥ -3%` 且无跨层背离 → `+1`；单边跌破 `-3%` 或跨层背离 → `0`；双跌 `≤ -5%` → `-1`）；
    3. `S3_AVAIL_TIGHT`：`line_b.b3Availability` 前沿卡有卡率中位（`< 55%` → `+1`；`[55%, 75%]` → `0`；`> 75%` → `-1`）；
    4. `S4_TOKEN_FLOW`：`line_c.c3SpendBarbell.volume4wVsPrior4wPct`（`≥ +5%` → `+1`；`[-5%, +5%)` → `0`；`< -5%` → `-1`）。
    - 状态：`S_short ≥ +2` → `TIGHT_EXPANDING`；`[-1, +1]` → `MIXED_NEUTRAL`；`≤ -2` → `SOFTENING`。
  - **长期资本周期轴（`Long Horizon · 3–8Q`）**：
    1. `L1_STARTS_GRID`：`line_a.gridStartsMomentum`（`PROFCONS` 二阶导 `> 0` 且 Epoch 90D 漂移 `≥ -0.5 GW` → `+1`；二阶导 `≤ -3.0pp` 或 `PROFCONS decelStreak ≥ 2` 且 `PRPWRCONS` 同步减速 或 Epoch 固定季净下修 `≤ -1.5 GW` → `-1`；**分期解耦**：`v5.0-beta` 先行交付零新源 `censusMomentum` 且 `epochDrift` 优雅降级为 `isWarmup: true`，仅凭 `PROFCONS` 2 连降 + `PRPWRCONS` 4 连降即确定性输出 `L1 = -1`，待 `v5.1` 合入 `epochDrift` 后双源并行强化）；
    2. `L2_CAPEX_FCF`：`line_b.b4b5Hyperscaler`（指引净上修且 TTM CAPEX/OCF `< 85%` → `+1`；CAPEX/OCF `≥ 90%` 且 Big-4 单季 FCF 转负 `≥ 3` 家，或指引净下修 → `-1`）；
    3. `L3_DA_CLIFF`：`line_b.depreciationCliff`（Big-5 CAPEX/D&A `< 3.0×` → `+1`；`≥ 4.0×` 且 FY28 5Y 折旧较现 TTM `≥ 2.0×` → `-1`）；
    4. `L4_CREDIT_LEV`：`line_b.b6Credit`（`regime == "benign"` 且 CRWV CAPEX/OCF `< 2.5×` → `+1`；`tightening` 或 `watch` 且 CRWV `≥ 3.5×` → `-1`）。
    - 状态：`S_long ≥ +2` → `EXPANSIVE`；`[-1, +1]` → `CAUTIOUS`；`≤ -2` → `STRAINED`。
- **四象限综合体制**：`ALIGNED_EXPANSION`（双期扩张）、**`DISSONANT_AIR_POCKET_WATCH`（短紧长虚 · 久期错配预警，2026-12-21 实测 `+3 / -4` 精确落位此格）**、`DISSONANT_BOTTOMING_RECOVERY`（短弱长强）、`ALIGNED_CONTRACTION`（双期下行）、`TRANSITIONAL_MIXED`（过渡观察）。
- **Citadel 视角多空平衡反证（`forwardCurveCounterCheck`，D1 & B2 零新源）**：在 `engine/v5_capital_cycle.py:build_gpu_term_structure_check()` 中结合既有 SemiAnalysis H100 1Y 合约历史与 Neocloud 1Y/3Y 保留价报价（严格执行单卡 `n ≥ 3` 供应商门禁，避免小样本虚报），计算 `backwardationUsdHr`、`backwardationPct` 与 `forward90dChangePct` vs `spot90dChangePct`，确定性输出三态 `counterCheckStatus`（`scarcity_priced_forward` / `backwardation_deepening` / `insufficient_reserved_sample`），挂载至 `summary.dualHorizon.forwardCurveCounterCheck`，以市场定价的 1Y 远期稀缺度对冲长期财务承压的单边看空偏差。

#### 模块 D2 · 并网延期漂移与新开工二阶导（`Grid Slippage & New-Starts 2nd Derivative`）
1. **Epoch 101 园区变更触发式不可变归档 + 固定季度网格 Diff**：
   - 改造 `scripts/backfill_epoch_supply.py`：在 `epoch_data_centers.json` 保留精简 `campusTimelines`（仅 `≥ 10 MW` 阶跃点，全量 ~`18 KB`）；新增 `tracker_data/archive/epoch_dc_snapshots/`，仅当 `sourceSha256` 变动或满 30 天写入不可变快照 + `index.json`（上线前从 Git 历史一次性提取 `2026-12-08..12-15` 5 份真实变更快照作为冷启动种子，满 90 天后切标准 90D 窗口）。
   - **消除滚动 18M 日历漂移污染**：对比基线快照 $S_{\text{base}}$ 与最新快照 $S_{\text{cur}}$ 在**固定日历季度锚点**（`2026-Q4`、`2027-Q2`、`2027-Q4`、`2028-Q2`）上的 `OperationalIT` 净差值 $\Delta \text{GW}_{\text{fixed}}(Q)$，并提取单园区延期（`SLIPPED`）或加速扩容（`ACCELERATED_OR_EXPANDED`）事件——用真实历史实测精准捕获 `Microsoft Fairwater Wisconsin` 在 `2028-Q2` 下修 **`-1.894 GW`** 与 `Meta Prometheus` 扩容 **`+0.553 GW`**（净漂移 `-1.341 GW`）。
2. **US Census 土建支出二阶导（`PROFCONS` & `PRPWRCONS`）**：
   - 计算单月环比 $\text{MoM}_t$、3M/3M 季度化环比 $g^{(3\text{M})}_t$、二阶导加速度 $a^{(3\text{M})}_t = g^{(3\text{M})}_t - g^{(3\text{M})}_{t-3}$ 与连续减速月数 `decelStreakMonths`。
   - **2026-10 真实底表读数**：`PROFCONS`（`$154.04B`，YoY `+41.5%`）MoM 连续 2 月从 `+7.07%` 放缓至 **`+4.76%`**，二阶导由 `+13.08pp` 降至 **`+6.96pp`**；`PRPWRCONS`（`$174.12B`，YoY `+13.7%`）MoM 连续 4 月放缓至 **`+0.90%`**，二阶导逼近转负（**`+0.97pp`**）。
3. **数据源诚实边界**：拒绝 Cleanview 与 ERCOT/PJM 非结构化 PDF 爬虫，官方 RTO 负荷队列公告统一合流至 Track C S3 的 `physical_friction_events`（枚举 `grid_queue_milestone`）人工核验入库。

#### 模块 D3 · 上游设备牛鞭效应拆分（`Line A4 Bullwhip Split`）
- **买方数学本质**：增量扩产设备需求 $I_t = (g_t + \delta) K_t$，牛鞭弹性 $\mathcal{E}_{\text{bullwhip}} = \frac{1}{g_0 + \delta}$——当扩产斜率 $g_0 = 10\%$ 时，终端需求增速仅放缓 `5pp`，新增设备缺口直接收缩 **`33%–50%`**。
- **精选新增 3 家纯美股 US-GAAP 10-Q/10-K 标的**（`scripts/backfill_sec_supply_chain.py`，11 家 → 14 家，总耗时仅增 `< 2s`，严拒海外 20-F）：
  - `ONTO`（CIK `0000704532`，先进封装检测 `adv_pkg_test`，`rpoMode: "never"`）；
  - `TER`（CIK `0000097210`，高端 GPU/HBM 自动化测试机台 `adv_pkg_test`，`rpoMode: "never"`）；
  - `POWL`（CIK `0000080420`，数据中心/变电站定制开关柜 `power_thermal`，**`rpoMode: "actionable"`**，与 `GEV` 构成双 GAAP RPO 前瞻订单交叉验证）。
- **确定性三态预警**：比较**存量出货组**（`NVDA/MU/SMCI/AMD`，严格剔除含软件的 `AVGO`）与**增量扩产设备 3 子桶**（`wfe` / `adv_pkg_test` / `power_thermal`，子桶 `< 2` 家有效时返回 `null` 不伪造中位），输出 `BULLWHIP_CRACK`（设备失速·牛鞭预警）、`LATE_CYCLE_CATCHUP`（设备冲高·关注见顶，当前 `2026-Q3` 实测状态）、`SYNCHRONIZED`（量设同步）。

#### 模块 D4 · Big-5 8 季度折旧悬崖 & 4 代 GPU 蚕食矩阵
1. **Part A · Big-5 确定性队列折旧模型（`depreciationCliff`）**：
   - 基于 `capex_official_history.json` 自 `24Q1` 起真实季度 CAPEX，设短寿命 IT 占比 $s_{\text{IT}} = 0.65$（锚定微软 FY26 Q2 财报原文 *"roughly two thirds"*）、机房土建 15 年直线折旧、在建工程转固滞后 $\tau = 2$ 季、各家现行 GAAP 年限校准 `26Q3` 实际 D&A（`$44.58B` = 队列 `$28.21B` + 老存量 `$16.37B`，老存量每季衰减 `5%`）。
   - **实测推演结果（Big-5 合计，观测起点 `26Q3` CAPEX `$230.42B` / D&A `$44.58B` = `5.17×`；TTM D&A `$153.29B`）**：

| 未来 CAPEX 路径 | 6Y（保守）FY28 | **5Y（基准）FY28** | **4Y（压力）FY28** | 3Y（极速）FY28 | FY28(5Y) / 现 TTM |
|---|---:|---:|---:|---:|---:|
| **Path A · 指引平台 (`$200B/Q`)** [默认] | `$349B` | **`$399B`** | **`$468B`** | `$538B` | **`2.60×`** |
| **Path B · 持平 26Q3 (`$230.4B/Q`)** | `$370B` | `$424B` | `$499B` | `$574B` | `2.77×` |
| **Path C · 空窗期缩表 `-25%`** | `$355B` | **`$406B`** | **`$477B`** | `$548B` | **`2.65×`** |
| **Path D · 零新增开支底板 (`$0/Q`)** | `$199B` | `$230B` | `$264B` | `$294B` | `1.50×`（FY27 仍达 `$240B`） |

   - 同步提供 `big4ExOrcl`（指引平台 `$175B/Q`，FY28 5Y `$359B` / 4Y `$420B`）与单家敏感度（`ORCL` TTM CAPEX/D&A 已达 `8.03×`、`GOOGL 5.71×`、`META 4.42×`、`AMZN 3.99×`、`MSFT 3.55×`），并显式附注 **ASC 250-10-45-17 未来适用法**（经济敏感度视角，非历史财报追溯重述）。
2. **Part B · 4 代 GPU 衰减与蚕食矩阵（`vintageCannibalization`，零新增采集器）**：
   - 在 `engine/canonical_metrics.py` 的 `INFERENCEX_OWNED_COST_HR` 补齐 `h200` (`$2.65/h`) 与 `h100` (`$2.35/h`)，扩展 `line_c2_dynamic_profitability()` 同源输出四代实测矩阵（`2026-12-21` 实测）：

| GPU 代际 | Tier-1 挂牌租金 | 自建全口径成本 | 自建毛利 (60%) | **租卡毛利 (60%)** | 应用端保本租金上限 | 隐含降价缺口 | 降价至保本后云回本 (70%) | 代际判定 |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| **HGX B300** | `$10.35/h` | `$3.77/h` | `+76.0%` | **`+34.0%`** | `$15.68/h` | `+51.5%` | `10.9 个月` | **盈利主力 · 蚕食旧卡** |
| **HGX B200** | `$8.99/h` | `$3.31/h` | `+43.1%` | **`-54.6%`** | `$5.81/h` | `-35.4%` | `28.1 个月` | **主力承压 · 被新代蚕食** |
| **HGX H200** | `$5.40/h` | `$2.65/h` | `-69.6%` | **`-245.7%`** | `$1.59/h` | `-70.6%` | `116.2 个月` | **前沿推理搁浅** |
| **HGX H100** | `$4.46/h` | `$2.35/h` | `-496.6%` | **`-1,030.9%`** | `$0.40/h` | `-91.0%` | `null`（击穿 `$0.50/h` 运维） | **前沿推理搁浅 · 击穿运维** |

   - **口径红线**：明确标注该矩阵衡量的是 FP4/FP8 前沿 MoE 推理经济性；H100/H200 在 BF16/FP8 训练与微调仍具残值，但前沿推理已失去承接力。无法回本一律序列化为 `null` + `unviableAtAppBreakeven: true`，严守零 `Infinity/NaN`。

---

### Track B · 方向二：分化算力市场与 Token 效率通缩归因（`engine/v5_market.py` + `canonical_metrics.py`）

#### 模块 M1 · Token 三因子通缩归因瀑布（`c3DeflationWaterfall`）
1. **数学方法（放弃直连 Laspeyres 与 LMDI，采用周度链式精确 Bennet 加法分解）**：
   - 因 52 周首尾 Top-9 模型交集为空（0% 重叠），且含 12 个 `:free` 零价模型（$p=0$ 令 LMDI 对数发散），相邻周（重合度中位 `8/9`、权重 `91.5%`）采用精确无残差链式 Bennet 分解：
     $$\Delta P_t = \underbrace{\sum_{i \in O_t} \bar{s}_{i,t} (p_{i,t} - p_{i,t-1})}_{\text{同模型纯目录调价（拆闭源 vs 开源托管）}} + \underbrace{\sum_{i \in O_t} (\bar{p}_{i,t} - \bar{P}_t)(s_{i,t} - s_{i,t-1})}_{\text{存续模型份额迁移}} + \underbrace{\sum_{i \in E_t} s_{i,t} (p_{i,t} - \bar{P}_t) - \sum_{j \in X_t} s_{j,t-1} (p_{j,t-1} - \bar{P}_t)}_{\text{新一代模型进出换代}}$$
   - **52 周实跑验证**（`2025-12-15 → 2026-12-07`，4:1 I:O 无缓存，机器精度残差 $4.44 \times 10^{-16}$）：总跌幅 **`-$1.1088`（`-59.5%`）** = **闭源同款纯官降 `1.7%`**（`-$0.0189`）+ **开源同款托管竞价 `21.8%`**（`-$0.2421`）+ **存续份额迁移 `38.0%`**（`-$0.4213`）+ **低价换代 `38.5%`**（`-$0.4264`）→ **结构迁移与换代合计占 `76.5%`**！
2. **`is_open_weight` 三级回退与截断治理**：
   - 升级 `scripts/backfill_openrouter_active_prices.py` 持久化上游原生 `is_open_weight` 与 `hugging_face_id`；辅以 `data/open_weight_registry.yml` 静态兜底 22 个已下架历史 Top-9 slug；对 `othersTruncation == true` 周（共 11 周）打标并禁止输出畸变粗粒度组间分解。
3. **虚线隔离的缓存参量桥（`proxy`）+ Ornn OTPI 实成交楔（`partial`）**：
   - 使用最新周 100% 覆盖的 `inputCacheReadUsdPer1m`（缺失保守回退 $p^{\text{cr}} = p^{\text{in}}$，绝不臆造 90% 折扣），在 4:1 / 15:1 I:O × 75% 命中率下将最新均价进一步压低 **`-28.9%`** / **`-50.7%`**；并列展示 Ornn OTPI 四大实验室实成交均价相对旗舰挂牌价的隐含折价楔（如 Anthropic `$0.658` vs `$7.20`，`-90.9%`）。
4. **Line C 状态机精准区分与 Citadel 多空平衡扩展（向后兼容）**：保留 `TOKEN_DEFLATION_SQUEEZE` 主枚举，新增 `deflationDriver`：
   - **双权重 × 双窗口 + 纯闭源子集（`M1` 平衡升级）**：`build_token_deflation_waterfall()` 同步输出 **用量加权（`volumeWeighted`）** 与 **支出加权（`expenditureWeighted`，$\bar{P}_{\text{spend}} = \sum s_i P_i,\; s_i = V_i P_i / \sum V_j P_j$）** 双口径，覆盖 **`52w`** 与 **`8w`**（近两月边际拐点）双窗口，并附带 `closedSourceOnly`（`8w` & `52w`）子集；若 52W 用量加权下行而 8W 支出加权反弹（`≥ +15%`），`classify_deflation_driver()` 输出 **`efficiency_deflation_frontier_rebound`（`效率通缩·前沿反商品化分化`）**，防止把低价开源量增误读为全面价格战。
   - **C3 隐含支出 4W 动量（`build_implied_spend_momentum`）**：基于既有 OpenRouter 周度 `Volume × Price` 计算 `change4wPct`、`change12wPct`、`volumeContributionPp`、`priceContributionPp`，显式标注「OpenRouter 公开 API 代理，不等同于 Ramp 企业全口径」。
   - 默认仍保持：当 `closed_cut_share < 15%` 且 `struct_share ≥ 65%` 且 4W 用量非负时输出 `EFFICIENCY_MIX_DEFLATION`（`效率通缩·结构替代`），否则判定为 `LIST_PRICE_WAR_SQUEEZE`（`价格战失血·偏向硬件`）。

#### 模块 M2 · 四大算力寡头与主权 AI 角色翻转台账（`b5RoleFlips`）
- 在 `data/manual_official_events.yml` 新增受硬校验治理的 `compute_role_flips:`（枚举 `entity_group`: `four_horsemen | frontier_pool | sovereign_ai`；`role_state`: `buyer | efficiency_pivot | reallocator_seller | sovereign_backstop`；`disclosure_tier`: `SEC_10Q_10K | EARNINGS_RELEASE | OFFICIAL_IR_BLOG | REGULATORY_FILING | VERIFIED_TIER1_PRESS`）。
- **硬构建门禁**：缺 `source_url`、`source_excerpt` 或 `falsification_trigger` 直接 `raise ValueError`；前端对 `VERIFIED_TIER1_PRESS` 挂浅琥珀 **`媒体核实`** 徽标区别于官方披露；严禁跨实体加总 `affected_gw_ref`（`sumForbidden: true`）；构建时自动关联 `epoch_data_centers.json` `topOwners` 展示各巨头前沿园区已投产电力占比。仅当近 180 天存在 `reallocator_seller` 时在主线 B Tier-0 P3 尾部亮出细微红旗注记。

#### 模块 M3 · 峰谷固定算力池成本视角（`c2Profitability.fixedPoolSpec`）
- 揭示按需弹性毛利背后的 **COGS vs R&D 会计重分类幻觉**：默认 `8h@80%` 峰值 + `16h@15%` 低谷 → 24 小时有效推理利用率 $u_{\text{eff}} = 36.67\%$、低谷闲置占比 $f_{\text{idle}} = 56.67\%$、默认闲时转 R&D 吸收率 $\alpha_{\text{RD}} = 80\%$。
- 三口径并列对比：弹性按需 $\text{GM}_{\text{elastic}}$、固定池全额计入推理 COGS $\text{GM}_{\text{fixed}} = 1 - \frac{C_{\text{hr}}}{u_{\text{eff}}\text{Rev}_{100}}$、闲时转研发 $\text{GM}_{\text{reclass}} = 1 - \frac{C_{\text{hr}}(1-\alpha_{\text{RD}}f_{\text{idle}})}{u_{\text{eff}}\text{Rev}_{100}}$，以及幻觉差值 $\Delta \text{GM}_{\text{illusion}} = \text{GM}_{\text{reclass}} - \text{GM}_{\text{fixed}}$。
- **实测冲击（HGX B300 自建 `$3.77/h`）**：`DeepSeek-V4.1-Flash-1017` 全额分摊毛利 `+60.7%` vs 转 R&D `+78.5%`（**`+17.8 pp`**）；`GLM-5.3-Flash` 弹性 `@60%` `+45.1%` 骤降至全额分摊 **`+10.2%`**，转 R&D 后跃升至 `+50.9%`（**`+40.7 pp`** 幻觉）。
- **Agentic 24×7 削峰填谷预设（`agentic_24x7`，Citadel 平衡升级）**：在 `fixedPoolSpec` 同步提供 `agentic_24x7` 预设（`8h@80% + 16h@50% → u_eff = 60.0%`），定量对比“人类对话昼夜潮汐”与“夜间自主 Agent 填谷”对收窄 COGS→R&D 闲置缺口的改善幅度（同步在 `coverage_registry.yml` 注明 OpenRouter 公开数据为周频、无法直接观测工作日 vs 周末日内潮汐）。

#### 模块 M4 · VC 融资潮汐参照层（`c4dVcFundingTide`）
- 拒绝 PitchBook/CB Insights/Crunchbase Pro 付费反爬接口；在 `manual_official_events.yml` 新增季度 `vc_funding_tide:`（仅收录 NVCA–PitchBook 公开免费季度摘要 PDF 与 Crunchbase News 公开季度新闻稿），输出 `aiVcQuarterlyUsdB`、`aiShareOfTotalVcPct` 与量级比 `aiVcVsOpenrouterAnnualizedRatio`。
- 严格隔离为 `#section-c4b` 第 3 Tab，强制挂 `手工/代理` 琥珀徽标与「非付费收入，仅警惕融资补贴循环需求」警示栏。

---

### Track C · 方向三：稀缺溢价退潮与成本二阶转移（`engine/v5_market.py`）

#### 模块 S1 · 五组上下游「投入-产出稀缺溢价转移矩阵」（`scarcityTransferMatrix`）
100% 严守**零股价、零 PE、零交易建议**，全部基于 GAAP 财报毛利率、物理错配与实测租金/Token 价差，85%+ 直接复用现有底表：

| 编号 | 传导链配对（上游卖水人 → 下游买单方） | 精确数据源（100% 免费） | `2026-12` 实测基线 | 确定性转移判据 | 覆盖级 |
|---|---|---|---|---|---|
| **P1** | **AI 芯片硅片 → 服务器整机 ODM**<br>`NVDA GM%` vs `SMCI & 台系 L4 GM%` | `sec_supply_chain` + `taiwan_supply_chain` (`L4`) | `74.8%` vs `12.7%` / `8.9%`（差 **`62–66 pp`**） | `上游收税`（NVDA≥72% & L4 QoQ≤0bp）/ `溢价钝化`（NVDA QoQ≤-100bp 或 DIO 2连升）/ `向下转移`（NVDA降且整机≥+50bp） | `full` |
| **P2** | **HBM/存储芯片 → 整机与云厂折旧**<br>`MU GM% (+DIO)` vs `L4 GM%` & `Big-4 D&A/Rev` | `sec_supply_chain` (`MU`) + `taiwan` + `capex_official` | `MU 86.7%`（DIO `118.4d`）vs `L4 8.9%`（差 **`77.8 pp`**） | `极端稀缺税`（MU≥65%）/ `退潮前兆`（MU QoQ≤-200bp 或 S2 现货倒挂加深）/ `成本减负兑现` | `full`（现货差 `manual`） |
| **P3** | **互联/电力散热设备 → 园区供电落地**<br>`台系 L2/L3 + GEV/VRT/ETN GM%` vs `A5 & PRPWRCONS` | `taiwan` + `sec_supply_chain` + `epoch_dc` + `credit_financing` | `L2 36.9% (+384bp)`、`VRT 38.1%`、`GEV 24.6% (+333bp)` | `瓶颈上移`（≥2 项 GM 扩≥100bp 且 A5 高位）/ `供需缓解`（毛利转平 + 电力土建见顶） | `full` |
| **P4** | **裸机硬件回本 → 算力云实成交租金**<br>`B200 OCPI` vs `B1 36M 回本线 & B3 有卡率` | `line_b` (`b1PricingDesk`, `b2Basis`, `b3Availability`) | B200 OCPI 离峰 `-16.0%` + Shadow Basis 贴水 | `算力云享溢价`（回本<24M 且有卡率<40%）/ `溢价退潮`（24–36M 或贴水≤-15%）/ `出清`（>36M） | `partial` |
| **P5** | **批发算力租金 → 模型/应用实成交 Token**<br>`C1 B200 OCPI` vs `US3 OTPI` + `C2 B300/B200 毛利` | `line_c` (`c1Scissors`, `c2Profitability`) | 剪刀差 `1.57×`，B200 租卡 `-54.6%` / B300 `+34.0%` | `价值滞留算力` / `换代缓冲`（B200 负而 B300 翻正）/ `利润迁向应用`（剪刀差≤0.95× 且全面转正） | `proxy` |

#### 模块 S2 · 存储芯片 Spot vs Contract 价差三层诚实方案（`a4MemorySpreadAudit`）
- **Tier 1 自动实测（`full`）**：沿用 SEC EDGAR `MU`（GAAP 毛利 `86.72%`、DIO `118.4d`），v5.2 可选增补 `WDC`/`STX`（2 条 CIK，关注 `WDC`/`SNDK` 拆分口径）；
- **Tier 2 宏观代理（`proxy`，可选）**：先修复 `scripts/backfill_credit_financing.py` 的 FRED CSV `Unexpected header` 故障（规范 `User-Agent` + 检测 HTML 响应 + 指数退避重试），v5.2 可选新增月频 `PCU334413334413`（半导体制造 PPI）；
- **Tier 3 人工核验锚（`manual`）**：`manual_official_events.yml -> memory_spot_contract_snapshots:` 仅收录原厂业绩会或 TrendForce 官方公开新闻稿引用的季度现货/合约涨跌幅，附 `source_url` + `source_excerpt`，在 P2 注脚披露，严禁伪造日频折线。

#### 模块 S3 · 物理建设摩擦台账（`a3PhysicalFriction`，与 D2 去重合流）
- **自动量化摘要**：直接复用 `epoch_data_centers.json` 与 `gridStartsMomentum.censusMomentum.power.seq3m3mPct`（`5.72%`），零重复采集、零重复计算；
- **统一事件台账**：`manual_official_events.yml -> physical_friction_events:` 统一承载 `grid_interconnection_delay | grid_queue_milestone | moratorium_zoning | community_noise_water | power_ppa_cancellation` 五类事件（兼顾 D2 的 ERCOT/PJM 负荷队列官方报告与 S3 的地方审批/环保阻滞），强制 `jurisdiction`、`status`、`source_url`、`source_excerpt` 与 `sumForbidden: true`。

#### 模块 S4 · 财报季证伪检查清单（`earningsFalsificationScorecard`）
每季度自动由 `engine/v5_market.py` 确定性输出 **8 项零主观证伪硬判据**（`Q1..Q8`，写入 `sandbox.json`，复用于前端 Layer 3 与 MCP Tool 1/Tool 7）：
- **Q1** Big-4 CAPEX 指引方向（`up ≥ 2, down = 0` 未证伪 / 分化预警 / `down ≥ 2` 证伪）；
- **Q2** Big-4 扣租赁 FCF 与折旧反噬（`Econ FCF ≥ +5%` / `0..5%` 或 D&A/Rev `+150bp` / `< 0%` 且 `≥ 3/4` 单季转负）；
- **Q3** 云 AI 增速与 RPO 兑现（`cloud_ai_revenue` / `rpo` 事件）；
- **Q4** 服务器折旧年限会计变更（`useful_life_change` 事件）；
- **Q5** 寡头角色翻转（`line_b.b5RoleFlips`：无转向 / `efficiency_pivot` / 出现 `reallocator_seller`；**分期解耦**：`v5.1` 阶段因 M2 尚未合入，Q5 自动优雅降级为 `status: "pending"`，待 `v5.2` 合入 M2 后激活）；
- **Q6** 上游芯片与 HBM 稀缺毛利见顶（`NVDA` & `MU` GAAP GM% 与 DIO）；
- **Q7** 电力/散热设备前瞻订单（`GEV` + `POWL` 双 GAAP RPO 与设备中位增速）；
- **Q8** 高杠杆 Neocloud 债务与信用体制（`b6Credit.regime` + `CRWV` CAPEX/OCF）。

---

### Track D · 方案 A：Vercel 公开只读远程 MCP（`api/mcp.ts`）+ 伴生 `stdio` + 可选 Phase-2 哨兵

#### D.1 零依赖 Node 22 TypeScript Serverless 架构与构建配置
- **为什么选择 Node 22 TS 而非 Python Serverless**：Python 依赖 `pandas/numpy/duckdb/yfinance` 极易撞上 Vercel `50 MB` 压缩 / `250 MB` 解压红线且冷启动 `1.5–4s`；零依赖 Node 22 TypeScript 配合 `vercel.json` `includeFiles` 打包 12 个 JSON 切片 + `llms.txt`（解压总包仅 **`~2.0 MB`，占上限 `< 0.8%`**），模块级 `Map` 单例缓存常驻内存仅 `~15–20 MB`（占 `256 MB` 上限 `< 8%`），**冷启动 `< 80 ms`、热响应 `< 5 ms`**，且**完全零外网 `fetch()`、零 `node_modules`**。
- **文件布局**：`api/mcp.ts`（唯一公开路由）+ 私有模块 `api/_lib/{store,envelope,tools,resources,claim_auditor}.ts` + 根目录 5 行零依赖 `package.json`（`{"name":"ai-compute-economics-monitor","private":true,"type":"module","engines":{"node":"22.x"}}`）。
- **`vercel.json` 增量配置**：保留 `framework: null`、`installCommand: ""`、`outputDirectory: "public"`，新增：
  ```json
  "functions": {
    "api/mcp.ts": {
      "memory": 256,
      "maxDuration": 10,
      "includeFiles": "{public/llms.txt,public/data/meta.json,public/data/manifest.json,public/data/summary.json,public/data/coverage.json,public/data/transitions.json,public/data/sandbox.json,public/data/line_a.json,public/data/line_b.json,public/data/line_c.json,public/data/providers.json,public/data/changelog.json,public/data/weekly_brief.json}"
    }
  }
  ```
  > 注：采用单层扁平大括号 glob（零嵌套大括号，兼容所有 `@vercel/nft` 与 micromatch 解析器），精准打包 12 核心切片 + `llms.txt`（解压 `~2.0 MB`）；亦可选用极简通配 `public/{llms.txt,data/*.json}`（全量 `3.49 MB`，仍 `< 1.4%` of 250 MB 上限）。
  同时为 `/api/mcp` 响应头追加 `X-Robots-Tag: noindex`；`.vercelignore` 保留 `/data/` 放行 `public/data/**`，并追加忽略 `mcp_server/`、`scratch/`、`.playwright-mcp/`、`.teamwork/`。

#### D.2 MCP Streamable HTTP（`2025-03-26`）无状态生命周期与错误处理
- **无状态 JSON 响应模式**（完全符合 MCP `2025-03-26` 规范，零 SSE 长连接超时风险）：
  - `OPTIONS /api/mcp` → `204` + 完整 CORS（`Access-Control-Allow-Origin: *`，暴露 `Mcp-Session-Id`、`Mcp-Protocol-Version`、`X-Data-As-Of`、`X-Methodology-Version`）；
  - `GET /api/mcp` → 仅请求 `Accept: text/event-stream` 时返 `405 Method Not Allowed`；浏览器/探活返 `200 OK` Discovery Landing JSON（`Cache-Control: public, s-maxage=300, stale-while-revalidate=600`，含端点元信息、7 工具、8 资源与客户端配置模板）；
  - `DELETE /api/mcp` → `204 No Content`；
  - `POST /api/mcp` → 支持 `initialize`（协商 `2025-03-26` / `2024-11-05`，返回 `instructions` 内置 6 条语义铁律）、`notifications/*`（严禁返 JSON-RPC body，必返 `202 Accepted` 空体）、`ping`、`tools/list`（全部声明 `readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false`）、`tools/call`（同时返回 `content[0].text` 与 `structuredContent` 双通道）、`resources/list`、`resources/read`、以及长度 `1..5` 的 Batch Array。
- **分层安全错误码**：请求体 `> 16 KB` → `413/-32600`；非 JSON Content-Type → `415/-32600`；触发限流 → `429/-32005`（附 `Retry-After: 60`）；非法 JSON → `400/-32700`；未知方法 → `200/-32601`；参数越界/非法枚举 → `200/-32602`；领域错误（如未知 GPU）→ `200` + `result.isError: true`；内部只读异常 → 脱敏 `500/-32603`（零堆栈/路径泄露）。

#### D.3 强制溯源信封（`ProvenanceEnvelope`）与 7 工具 / 8 资源契约
所有 7 个工具的返回顶层严格统一为 `{ "_provenance": ProvenanceEnvelope, "data": ... }`，单次输出目标 **`2–8 KB`**、硬上限 **`24 KB`**（超限自动裁剪尾部列表并设 `truncated: true`）：
- `_provenance` 必填 12 键：`as_of_date`、`generated_at`、`methodology_version`、`schema_version`、`freshness_status`（`healthy | degraded_partial | stale_warning`，按 `coverage.json` 实时计算，如现网 `credit_financing: partial` 自动标 `degraded_partial`）、`collectors_healthy`、`degraded_sources[]`、`v5_fields_status`（`live | partial | pending_v5_upgrade`）、`source_urls[]`（`≤ 8` 条一手链接 + 站内深链接）、`known_blind_spots[]`（动态抽取命中指标盲区）、`semantic_guardrails[]`（强相关 1–4 条禁令）、`disclaimer`。
- **7 个只读工具精确输入与能力**（与 3.4 节 Schema v5 键路径 100% 一一对应）：
  1. `get_cycle_snapshot({ include_fractures=true, include_what_changed=true, include_inflection_gauges=true, include_scorecard=true })`：宏观定调、三线态势、四时钟、B6 信用体制、F1–F4 撕裂卡、**D1 双期限罗盘（`v5_dual_horizon`）**与 **S4 8 项财报季证伪计分板（`earnings_falsification_scorecard`）**；
  2. `get_supply_chain_bottlenecks({ focus="overview|taiwan|shipments_power|sec_inventory_equipment|scarcity_spreads", include_stock_table=false, max_quarters=6 })`：主线 A 完整切片（显式忽略已弃用 `fredPower`）+ **D2 排期漂移与土建二阶导** + **D3 设备牛鞭** + **S1 5 组稀缺转移矩阵** + **S2/S3 存储与物理摩擦**；
  3. `get_compute_pricing_and_credit({ section="overview|pricing_vintage|basis_availability|hyperscaler_capex|credit_neocloud", gpu_cards=["B200","B300","H100","H200"], include_orcl=false, include_frozen_history=false, include_series=false, window_days=90 })`：将 `1.16 MB` `line_b.json` 裁剪至 `3–7 KB`，保留全部 B1–B6 标量（`include_frozen_history=true` 强挂 `seam_warning`；单季 vs TTM FCF 强制标注 `period_basis`）+ **D4 8 季折旧悬崖** + **4 代 GPU 蚕食矩阵** + **M2 寡头角色台账**；
  4. `get_token_economics_and_roi({ section="overview|scissors|profitability|spend_barbell|revisions_roi|deflation_attribution", window="90D|105D|6M*", util_pct=60|30, include_fixed_pool=true, include_eco_proxy=false })`：C1–C4b + `stance.deflationDriver` + 4 代硬件推理毛利与 **M3 固定池峰谷对照** + **M1 Bennet 三因子瀑布与缓存参量桥** + **M4 VC 融资潮汐**（`c4c_eco_proxy` 默认省略，开启必挂 `non_revenue_warning`）；
  5. `get_regime_transitions_and_diff({ since_date?, category="all|clock_transition|credit_regime", limit=15, include_weekly_brief=true })`：已过滤抖动（19 次）与预热（6 次）的历史状态跃迁账本 + 7D What Changed + 零 LLM 确定性周报；
  6. `get_coverage_and_provenance({ line="all|A|B|C", only_issues=false, include_rejected_sources=true, include_field_definitions=false })`：15+ 指标覆盖矩阵、17 采集器实时健康（如实暴露 `credit_financing: partial`）、全部已拒数据源与语义红线清单；
  7. `audit_external_claim({ topic, claim_summary, claimed_direction="unknown", gpu_card?, claimed_metric_value?, claimed_metric_unit?, source_label? })`：零 LLM 确定性外部观点核查器，支持 10 个买方主题枚举（`gpu_rental_pricing`、`vintage_cannibalization`、`hyperscaler_capex_fcf`、`depreciation_cliff`、`marginal_credit_neocloud`、`token_deflation_margins`、`silicon_power_bottleneck`、`supply_chain_bullwhip`、`app_roi_monetization`、`general_cycle`），强制返回**正反双侧实测指标**、相关撕裂卡、证伪阈值、防误读纠偏提醒与即插即用 `obsidian_citation_callout`（`claim_summary` 截断 `≤400` 字、剥离控制符与反引号注入）。
- **8 个只读 MCP Resources**（刻意不暴露 `1.16 MB` 原始 `line_b.json` 防误挂载爆仓）：`compute://meta`（`0.5 KB`）、`compute://llms-contract`（`3.6 KB`）、`compute://manifest`（`8.1 KB`）、`compute://summary`（`~9 KB`）、`compute://coverage`（`14.2 KB`）、`compute://transitions`（`10.1 KB`）、`compute://fractures`（`~6 KB`，紧凑投影 F1–F4 撕裂卡 + S1 稀缺转移矩阵 + S4 证伪计分板，无折线数组）、`compute://weekly-brief`（`~3 KB` Markdown）。
- **买方实战剧本（Obsidian × Citrini Research 4 步复核，总耗时 `< 150 ms`、总上下文 `< 15 KB` / `~3,800 tokens`）**：① `get_cycle_snapshot()` 定锚双期限错配（`+3 / -4`）与 8 项证伪计分板；② `audit_external_claim(vintage_cannibalization)` 同时拉出 B300 `+34.0%` vs B200 `-54.6%` / H200 `-245.7%` / H100 `-1,030.9%` 与 B200 挂牌 `$8.99` 反证侧；③ `audit_external_claim(depreciation_cliff)` 拉出 Big-5 `5.17×`、FY28 5Y `$399B`/4Y `$468B` 与 Big-4 TTM FCF `+2.65%` vs 单季 `-5.4%` 区分防线；④ `audit_external_claim(token_deflation_margins)` 拉出 52W Bennet 分解（闭源官降 `1.7%` vs 结构迁移 `76.5%`）、C4a `↑67 / ↓63` 与 OpenRouter 4W `+32.6%`，将 `obsidian_citation_callout` 直接落盘复核笔记。

#### D.4 安全、Vercel Hobby 免费层预算与优雅降级
- **零攻击面**：无写盘、无数据库、无外网出站 `fetch`、无 `child_process`、无 `eval`、无密钥、无 LLM 账单风险；应用层单实例滑窗限流 `60 req/min/IP` + 建议在 Vercel 控制台开启免费 **Vercel Firewall Rate Limit（`/api/mcp` `60 req/min/IP`）**。
- **Vercel Hobby 免费层安全裕度**：Bundle `~2.0 MB / 250 MB`（`< 0.8%`）、内存 `~20 MB / 256 MB`（`< 8%`）、超时 `< 80 ms / 10s`；日均 3,000 次调用月流量仅 `~0.5 GB`（额度 `100 GB`）。
- **优雅降级**：在 v5.0-alpha 现网 v4.3 切片阶段，所有 v5 扩展槽返回 `{ "status": "pending_v5_upgrade" }` 并设 `_provenance.v5_fields_status = "pending_v5_upgrade"`；单一非核心切片（如 `weekly_brief.json`）缺失自动降级合成，绝不 500 崩溃。

#### D.5 零安装客户端配置、本地 `stdio` 伴生包与可选 Phase-2 静默哨兵
- **主流客户端零安装接入**（将 `<vercel-domain>` 设为 `trackerv2-git-main-angusggsimids-projects.vercel.app` 或已绑定自定义域名）：
  - **Antigravity / Windsurf**：`{ "mcpServers": { "ai-compute-economics": { "serverUrl": "https://<vercel-domain>/api/mcp" } } }`
  - **Cursor**：`{ "mcpServers": { "ai-compute-economics": { "url": "https://<vercel-domain>/api/mcp" } } }`
  - **Claude Desktop**：优先 *Settings → Connectors → Add Custom Connector* 直填端点 URL；本地配置可用 `npx -y mcp-remote https://<vercel-domain>/api/mcp`
  - **Claude Code / Codex CLI**：`claude mcp add --transport http ai-compute-economics https://<vercel-domain>/api/mcp` / `codex mcp add ai-compute-economics --url https://<vercel-domain>/api/mcp`
- **轻量 Python `stdio` 伴生包（`mcp_server/`，v5.2，已被 `.vercelignore` 排除）**：纯 Python 3.12 标准库零第三方依赖，支持 `AI_COMPUTE_DATA_DIR` 完全离线直读与 `AI_COMPUTE_BASE_URL` 6 小时本地 TTL 缓存，一键 `uvx --from "git+https://github.com/angusggsimid/ai-compute-economics-tracker.git#subdirectory=mcp_server" ai-compute-mcp`。
- **可选 Phase-2 零 LLM 确定性周报与静默 Diff Webhook（v5.2）**：
  - `scripts/build_weekly_brief.py`：在 `--build-only` 产出 `public/data/weekly_brief.json`（~3 KB）与 `public/brief/latest.md`（固定 5 段机构周报）；
  - `scripts/notify_diff_webhook.py`：读取可选 GitHub Secret `MONITOR_WEBHOOK_URL`（未配置直接 `exit 0`，保持仓库 100% 零密钥可 Fork），**仅在出现非抖动时钟/信用跃迁、撕裂卡升级红灯或周一例行周报时推送**，其余日完全静默且 `continue-on-error: true`。

---

## 五、统一信息架构与交互布局映射（Story / Full / Drawer / 双语 i18n）

### 5.1 顶栏单行冻结与首屏保护协议

- **桌面顶栏（`.topbar-inner`）零新增控件**：严格维持现有 `55.6px` 单行高度（ZH & EN 双语言验证），仅将 `.brand-sub` 由 `v4` 改为 `v5`。
- **五阶段英雄传导管路（`#pipeline-hero-slot`）零扩格**：严格维持 5 个 `.pipe-stage`（① 需求与 Token → ② 上游供给 → ③ 巨头现金与信用 → ④ 算力租金 → ⑤ 应用盈利）。

### 5.2 Story Mode（故事简报）克制增量地图（仅 3 处外科手术式增强）

| 落位 | 新增/升级组件 | 视觉与高度预算 | 交互方式 |
|---|---|---|---|
| `#macro-brief`（`.macro-head` 下、`#pipeline-hero-slot` 上） | **D1 双期限罗盘条（`.horizon-compass-strip`）** | 桌面单行 ≤`48px`（移动两行堆叠），默认折叠 | 展示体制胶囊 + 短期 `[+3/4]` / 长期 `[-4/4]` 微条；点击 `展开 8 项拆解 ▾` 原地展开 2×4 紧凑表并支持锚点跳转。 |
| `Scene 04`（热榜推理毛利底部） | **M3 固定池峰谷压力对比条** | 紧凑单行对比栏（不增第 6 幕） | 一句话对比「弹性 `@60%` vs 8h/16h 固定池全额分摊 vs 闲时转 R&D 幻觉 `+pp`」，点击直达 `?mode=full&c2u=fixed#section-c2`。 |
| `Scene 05`（跷跷板推演器，同步复用于 Full `#full-seesaw-slot`） | **D4 四代 GPU 切换器 + 4 代蚕食对比条** | `.seesaw-top-bar` 4 按钮 + 1 行 4 枚微卡 | 支持 `B300 / B200(默认) / H200 / H100` 切换，动态联动滑块区间与模型列表；点击微卡直接切换；切至 `H100` 准确显示「无法回本/击穿运维」。 |

### 5.3 Full Mode（完整研报）渐进披露地图与 URL 深链接扩展

| 既有锚点 | 变更方式（零冗余新卡片） | 承载模块 | 新增 URL 白名单参数 |
|---|---|---|---|
| `#section-a3` | `#a3-mode-toggle` 扩为 3 Tab（新增 `排期漂移与土建动量`）+ 底部折叠 `<details>` 承载 `物理摩擦与并网队列台账` | **D2 + S3** | 复用既有状态 |
| `#section-a4` | `#a4-tab-toggle` 扩为 3 Tab（新增 `牛鞭剪刀差`；Tab 2 增 `ONTO/TER/POWL` 与 `POWL RPO`；折叠附注 S2 存储价差审计） | **D3 + S2** | 复用既有状态 |
| `#section-b4` | `#b4b-metric-tabs` 末尾新增第 6 枚按钮 `未来8季折旧悬崖`（二级控件：`3Y/4Y/5Y/6Y` × 4 路径，无缝响应 `#b4b-include-orcl`） | **D4 Part A** | `da_life` (`3\|4\|5\|6`), `da_path` (`guidance_plateau\|flat_latest\|air_pocket_minus25\|zero_new_floor`) |
| `#section-b5` | 卡片内新增轻量二级 Tab `寡头角色与转租台账 (Role-Flip)` | **M2** | 复用既有状态 |
| `#section-b6` | `#b6-construction-chips` 追加 `MoM` 与 `二阶导 Δ3M/3M` 徽章（连续减速 ≥2 月标琥珀） | **D2a** | 复用既有状态 |
| `#section-c2` | `#c2-util-tabs` 由 2 档扩为 3 档：`60% 弹性` \| `30% 弹性` \| `固定池 8h/16h`（自动切换三柱分组图 + 表格副标差值） | **M3 + D4** | `c2u` 扩展白名单 `60\|30\|fixed` |
| `#section-c3` | 新增二级 Tab `价格通缩归因 (Bennet 瀑布)`（含 `52W / 90D` 切换 + 右侧虚线隔离缓存参量桥 + Ornn 楔子表） | **M1** | `c3v` (`spend\|waterfall`) |
| `#section-c4b` | 新增第 3 隔离 Tab `VC 融资潮汐 (非收入参照)`（强制琥珀隔离警示条） | **M4** | 复用既有状态 |
| `Layer 3`（F1–F4 下、沙盘上） | 新增紧凑编辑风双 Tab/并列子板块 `#section-s1-scarcity-matrix`：**`5 组稀缺溢价转移矩阵`** + **`8 项财报季证伪计分板`** | **S1 + S4** | `ss_gpu` (`B300\|B200\|H200\|H100` 用于跷跷板) |

### 5.4 Coverage & MCP Drawer、页脚入口与双语 i18n 治理

- **MCP 极简前端入口**：① 页脚 `#data-api-links` 折叠菜单顶部追加 `公开 MCP 接入 (/api/mcp)` 按钮；② 复用既有 `#coverage-drawer` 新增第 4 Tab **`AI 接入 (MCP)`**，内置端点名片（含只读免密钥徽标与 `一键复制地址`）、客户端配置分段器（`Antigravity / Cursor / Windsurf / Claude / uvx 本地` + `复制配置`）与 7 工具速查表。
- **`public/llms.txt` 同步升级**（`engine/v4_extensions.py:render_llms_txt`）：新增 `## Public Remote MCP Server (Zero-Install)` 区块与 4 条 v5 语义防误读新铁律（禁止将 3Y/4Y 经济折旧视为 GAAP 追溯重述；禁止将 FP4 推理搁浅等同 H100 训练残值为零；禁止将缓存参量桥冒充实测历史；禁止跨实体加总 M2/S3 MW）。
- **双语 `web/i18n.js` 零泄露硬约束**：所有新增标签、状态枚举（`双期限罗盘`、`短紧长虚 · 久期错配预警`、`未来8季折旧悬崖`、`牛鞭剪刀差`、`价格通缩归因`、`固定池 8h/16h`、`寡头角色台账`、`VC 融资潮汐`、`稀缺溢价转移矩阵`、`财报季证伪计分板`、`AI 接入 (MCP)`）必须同步补齐 `EXACT` 精确英文词典与动态 `readingEn`/`labelEn`/`titleEn` 字段，杜绝 `EN` 模式下出现任何残余汉字。
- **离线单文件 parity**：`html_dashboard/build_time_series_dashboard.py` 将全部 Schema v5 切片同步内联至 `window.__INLINE_DATA__`；离线 `file://` 打开 [ai_compute_economics_monitor.html](file:///Users/agg/Documents/AI%20Compute%20Economics/html_dashboard/ai_compute_economics_monitor.html) 时自动跳过 `history.replaceState` 异常，并在 MCP Tab 展示线上公开端点地址。

---

## 六、分阶段实施路线图（四期解耦发布）与精确文件改动地图

### 6.1 四期独立可验收发布路线图（静态内核先行 · 公开只读 MCP 压轴 · 零破坏 v4.3）

```mermaid
flowchart LR
    A["v5.0\n静态核心内核（零新源）\nD1罗盘+D2a土建二阶导\nD4悬崖/4代蚕食+M1/M3\nSchema v5 正式激活"] --> B["v5.1\n上游供给与稀缺闭环\nD2b Epoch归档漂移\nD3 ONTO/TER/POWL牛鞭\nS1 5组矩阵 + S4 8项证伪"]
    B --> C["v5.2\n治理台账与确定性周报\nM2寡头角色 + M4 VC潮汐\nS2存储/FRED加固 + S3摩擦\nPhase-2 零LLM周报与哨兵"]
    C --> D["v5.3\n公开只读 MCP 压轴发布\napi/mcp.ts 7工具+8资源\nCoverage第4Tab+llms.txt\nstdio伴生包 (uvx)"]
```

| 阶段 | 包含模块 | 独立上线价值与解耦边界 | 阶段发布门禁 |
|---|---|---|---|
| **`v5.0`**<br>核心内核先行 | **D1** 双期限罗盘 + **D2a** Census 土建二阶导（`gridStartsMomentum.censusMomentum`，`epochDrift` 优雅降级 `isWarmup: true`）+ **D4** Big-5 8 季折旧悬崖 & 4 代 GPU 蚕食 + **M1** Bennet 三因子瀑布（含 `is_open_weight` 补采与 Line C 效率通缩措辞）+ **M3** 固定池峰谷视角 | **零新增外部采集器**，100% 榨干仓库现有底表；`schemaVersion` 正式升至 `5`（冻结 `methodologyVersion="2026-11-04.1"`）；`D1` 凭 `censusMomentum` 独立命中 `+3/-4` `DISSONANT_AIR_POCKET_WATCH`，静态站与离线单文件第一时间具备完整资本周期与效率通缩分析能力。 | 新增 `test_v5_capital_cycle.py` (D1/D2a/D4) + `test_v5_market.py` (M1/M3) + Playwright (+28 项) + 离线 `file://` 全绿 + 246 pytest 零回归。 |
| **`v5.1`**<br>供给与稀缺闭环 | **D2b** Epoch 变更归档（含 Git 历史快照冷启动回填与固定季 Diff）+ **D3** `ONTO`/`TER`/`POWL` SEC XBRL & 牛鞭 Tab + **S1** 5 组稀缺转移矩阵 + **S4** 8 项财报季证伪计分板 | 仅新增 3 家官方免费 SEC 10-Q/10-K（`blocking: False`），把上游供给到下游转移的证据链彻底闭合；S4 的 `Q5` 项在 `v5.1` 自动优雅降级为 `pending`（零跨阶段循环依赖），待 `v5.2` 合入 M2 后激活。 | 补齐 `test_v5_capital_cycle.py` (D2b/D3) + `test_v5_market.py` (S1/S4) + 反证券行情合规扫描 + Playwright Layer 3 & A3/A4 探针。 |
| **`v5.2`**<br>治理台账与周报 | **M2** 寡头角色翻转台账 + **M4** VC 融资潮汐 + **S2** FRED CSV 加固 & 存储核验锚（可选 `PCU334413334413`/`WDC`/`STX`）+ **S3** 物理摩擦台账 + Phase-2 零 LLM 确定性周报（`weekly_brief.json`）与可选静默 Webhook | 依托 `manual_official_events.yml` 强校验治理体系平稳扩展（每季维护 ~20 分钟），激活 S4 `Q5` 全量 8 项证伪闭环，补齐离线确定性周报与静默异动推送。 | YAML 硬校验单测（缺 URL/摘录必拦）+ `weekly_brief.json` 确定性断言 + 反证券行情合规扫描 + 全量 Playwright 双语/离线回归。 |
| **`v5.3`**<br>公开 MCP 压轴 | **Track D 全量**（`api/mcp.ts` 7 工具 + 8 资源 + Coverage 第 4 Tab `AI 接入 (MCP)` + `llms.txt` 远程 MCP 契约 + 清理 `README.md` 过时 SSO 标注 + `mcp_server/` 零依赖 `stdio` 伴生包） | **待 v5.0–v5.2 全量 Schema v5 静态切片成熟后压轴接入**，一次性以 `v5_fields_status: "live"`（零 `pending_v5_upgrade` 过渡态）向外开放零依赖只读远程 MCP 与离线 `uvx` 入口，打通 Antigravity / Claude / Cursor / Obsidian 投研工作流。 | `test_mcp_contract.mjs` 全绿 + 公网 `smoke_mcp_live.py` `HTTP 200` + `uvx` 离线冒烟 + `browser_smoke.py` MCP Tab 零 CJK + 全量 4 层门禁。 |

### 6.2 全仓库精确文件改动地图

| 文件路径 | 变更类型 | 归属阶段 | 精确工程职责 |
|---|---|---|---|
| `package.json` | **新增** | `v5.0-alpha` | 5 行零依赖 ESM 声明（`"type": "module"`, `"engines": {"node": "22.x"}`）。 |
| `vercel.json` / `.vercelignore` / `README.md` | 修改 | `v5.0-alpha` | 配置 `api/mcp.ts` `includeFiles`、`memory: 256`、`maxDuration: 10`；忽略 `mcp_server/`/`scratch/`；清理 `README.md` 过时私密 SSO 说明。 |
| `api/mcp.ts` + `api/_lib/{store,envelope,tools,resources,claim_auditor}.ts` | **新增** | `v5.0-alpha` | 零依赖 Node 22 TypeScript Streamable HTTP 只读 MCP Server（7 工具 + 8 资源 + 溯源信封 + 24 KB 硬顶 + 令牌桶）。 |
| `scripts/test_mcp_contract.mjs` + `scripts/smoke_mcp_live.py` | **新增** | `v5.0-alpha` | CI 本地 Node 22 协议/语义防线契约测试 + 公网无 SSO 活体冒烟测试。 |
| `.github/workflows/refresh-dashboard.yml` | 修改 | `v5.0-alpha` / `v5.2` | 新增 Node 22 MCP 契约门禁步骤；`v5.2` 追加可选 `notify_diff_webhook.py`（`continue-on-error: true`）。 |
| `engine/v5_capital_cycle.py` | **新增** | `v5.0-beta` / `v5.1` | `v5.0-beta` 交付 D1 双期限罗盘、D2a Census 土建二阶导与 D4 8 季折旧悬崖/4 代蚕食；`v5.1` 补齐 D2b Epoch 排期漂移与 D3 牛鞭剪刀差。 |
| `engine/v5_market.py` | **新增** | `v5.0-beta` / `v5.1` / `v5.2` | 承载 M1 Bennet 瀑布与缓存桥、M2 寡头台账联动、M4 VC 潮汐、S1 5 组稀缺矩阵、S2/S3 审计层、S4 8 项证伪计分板。 |
| `engine/canonical_metrics.py` | 修改 | `v5.0-beta` | `INFERENCEX_OWNED_COST_HR` 补 `h200`/`h100`；`b2Basis.byGpu[gpu]` 暴露只读 `ornnChange30dPct`；`line_c2_dynamic_profitability` 注入 M3 `owned` 固定池计算；`evaluate_line_c_stance` 接入 M1 `deflationDriver`。 |
| `engine/v4_extensions.py` | 修改 | `v5.0-alpha` / `v5.0-beta` | `v5.0-alpha` 升级 `render_llms_txt()` 追加远程 MCP 区块；`v5.0-beta` 在 `_summarize_construction()` 补 D2a `MoM`/`accel3m3mPp`/`decelStreakMonths` 并追加 v5 语义防线。 |
| `scripts/backfill_openrouter_active_prices.py` + `data/open_weight_registry.yml` | 修改 / **新增** | `v5.0-beta` | 持久化 `isOpenWeight` 与 `huggingFaceId`；22 个历史下架 Top-9 slug 人工兜底分类表。 |
| `scripts/backfill_epoch_supply.py` + `tracker_data/archive/epoch_dc_snapshots/` | 修改 / **新增** | `v5.1` | 保留精简 `campusTimelines`；变更触发式不可变快照归档 + Git 历史 5 快照冷启动种子。 |
| `scripts/backfill_sec_supply_chain.py` | 修改 | `v5.1` | 新增 `ONTO`/`TER`/`POWL`（`POWL` 启 `rpoMode="actionable"`），维持 `blocking: False`。 |
| `scripts/backfill_credit_financing.py` | 修改 | `v5.2` | 修复 FRED CSV `Unexpected header` 故障（规范 UA + HTML 检测 + 退避重试）；可选加 `PCU334413334413`。 |
| `data/manual_official_events.yml` + `scripts/refresh_capex_history.py` | 修改 | `v5.2` | 新增 4 块强校验 YAML（`compute_role_flips`、`vc_funding_tide`、`memory_spot_contract_snapshots`、`physical_friction_events`）与硬校验加载器。 |
| `data/coverage_registry.yml` | 修改 | `v5.0-beta`–`v5.2` | `registryVersion` 升至 `2026-12-21.5`；登记 v5 指标覆盖等级与盲区；追加 5 项已拒数据源（总计 10 项）。 |
| `html_dashboard/build_time_series_dashboard.py` | 修改 | `v5.0-beta`–`v5.2` | 8 个带版本切片统一升至 `schemaVersion = 5`（严格冻结 `methodologyVersion = "2026-11-04.1"`）、注入全量新切片与 `window.__INLINE_DATA__`、更新 `sandbox.json` 与 `manifest.json`。 |
| `web/{index.html,app.js,story.js,charts.js,i18n.js,styles.css,story.css}` | 修改 | `v5.0-alpha`–`v5.2` | MCP 抽屉第 4 Tab、`.horizon-compass-strip`、4 代跷跷板、B4b 折旧悬崖、`renderWaterfallChart()`、C2 固定池、A3/A4/B5/C4b Tab、Layer 3 S1/S4、全量双语与 390px 样式。 |
| `mcp_server/{pyproject.toml,ai_compute_mcp/server.py}` | **新增** | `v5.2` | 纯 Python 3.12 零依赖 `stdio` 伴生包（支持离线目录与 6h 远程缓存）。 |
| `scripts/build_weekly_brief.py` + `scripts/notify_diff_webhook.py` | **新增** | `v5.2` | 零 LLM 确定性周报生成器与可选静默 Diff Webhook 哨兵。 |
| `test_suite/test_v5_capital_cycle.py` + `test_suite/test_v5_market.py` + `scripts/browser_smoke.py` | **新增** / 修改 | `v5.0-alpha`–`v5.2` | 新增 ~70 项 pytest 单测与 ~45 项 Playwright 浏览器/双语/离线回归探针。 |

---

## 七、风险台账、已拒数据源总登记与四层自动化验收门禁

### 7.1 核心风险台账与熔断回滚预案

| 风险项 | 触发场景与影响 | 确定性防护与熔断措施 |
|---|---|---|
| **Vercel Lambda 找不到 JSON 切片** | 漏配 `includeFiles` 导致线上 `ENOENT` 500。 | `vercel.json` 显式声明精确 glob；`smoke_mcp_live.py` 部署后自动验证 7 工具全部非 `isError`。 |
| **Vercel Production 被误重开 SSO** | 外部 MCP 客户端收到 302 登录 HTML 页。 | 保持 Standard Protection（仅保护 Preview）；`smoke_mcp_live.py` 强制校验 `GET /api/mcp` 返回 `HTTP 200` 且 `application/json`。 |
| **FRED CSV 偶发返回 HTML 错误页** | 实测现网已见 5 条 `Unexpected FRED CSV header` 告警。 | v5.2 加固请求头、HTML 检测与指数退避；未成功时严格保留 last-good 且 `blocking: False`，MCP 信封诚实标 `degraded_partial`。 |
| **JSON 序列化 `NaN`/`Infinity` 破坏离线单文件** | H100 保本租金低于运维成本或零价模型除法导致 `NaN/Inf`。 | 所有回本/除法保护输出 `null` + `unviableAtAppBreakeven: true`；构建层强制 `json.dumps(..., allow_nan=False)`。 |
| **Epoch 快照冷启动不足 90 天** | 误将 12 天漂移当作 90 天完整窗口。 | 固定目标季 Diff 彻底消除日历推移污染；`<90d` 显式标 `isWarmup: true` + `warmupNote`。 |
| **公网 MCP 遭遇高频刷量触发 Hobby 额度** | 异常脚本高频轮询 `/api/mcp`。 | `GET` 由 CDN `s-maxage=300` 吸收；`POST` 单实例令牌桶 `60 req/min/IP` + 开启免费 Vercel Firewall Rate Limit；体长上限 `16 KB`、输出上限 `24 KB`。 |
| **Git 作者邮箱不合规导致 Vercel Hobby 拒构建** | CI 或人工提交未用授权 noreply 邮箱。 | 严格沿用 [AGENTS.md](file:///Users/agg/Documents/AI%20Compute%20Economics/AGENTS.md) 指定的 `281128372+angusggsimid@users.noreply.github.com`。 |

### 7.2 已拒数据源总登记（`data/coverage_registry.yml -> rejectedSources`，共 12 项）

| 状态 | 被拒数据源 | 类别 | 明确拒因与合规替代方案 |
|---|---|---|---|
| 既有 (5 项) | US Census C30 独立 `.xlsx`、FINRA TRACE 付费个券、证券日线/PE 行情、消费级二手显卡爬取、无版本历史覆写云价页 | 土建 / 信用 / 边界 / 残值 / 定价 | 沿用 v4.3 登记（CF 403、付费禁爬、产品红线、跨市场噪音、历史不可复现）；并在盲区说明中明确「本监测器仅度量基本面与融资周期，不引入股票 P/E 估值也不反映市场是否已提前定价」。 |
| **v5 新增 #6** | **Cleanview** 商业数据中心队列平台 | 电网与园区 | 商业订阅无免费公开 API，抓取违背条款；改用 Epoch 不可变快照 Diff + Census 二阶导。 |
| **v5 新增 #7** | **ERCOT / PJM 非结构化 PDF 自动化爬虫**（及 LBNL 年度发电队列日采） | 电网队列 | 无稳定 CSV 端点、LBNL 仅年更且偏发电侧；改用 `physical_friction_events` 官方报告人工核验入库。 |
| **v5 新增 #8** | **海外 20-F / 半年报设备商（ASML / BESI / ASMPT / Advantest）** | 上游设备 | 非 US-GAAP 季报，破坏季度对齐与 COGS/GP 勾稽护栏；改用纯美股 10-Q/10-K `ONTO`/`TER`/`POWL`。 |
| **v5 新增 #9** | **DRAMeXchange / TrendForce 付费与反爬日频价表** | 存储价差 | JS 动态反爬且合约价为商业付费授权；改用 SEC `MU` GAAP 毛利/DIO + 人工核验季度现货-合约快照。 |
| **v5 新增 #10** | **PitchBook API / CB Insights / Crunchbase Pro** | 一级融资 | 商业付费墙与严格反爬；改用 NVCA–PitchBook 官方公开免费季报摘要 + Crunchbase News 公开新闻稿。 |
| **v5 新增 #11** | **Ramp Enterprise AI Spend 商业付费支出数据** | 需求与支出 | 商业专有企业卡消费数据，无免费公开机读端点；改用 OpenRouter 周度 `Volume × Price` 隐含支出 4W 动量并显式标明「公开 API 代理，不等同于企业全口径」。 |
| **v5 新增 #12** | **Silicon Data 专有 1y1y GPU 远期互换曲线** | 算力远期曲线 | 商业付费远期曲线数据；改用 SemiAnalysis 公开 H100 1Y 合约历史 + Neocloud 1Y/3Y 保留价（严格执行 `n ≥ 3` 供应商门禁）构建 `forwardCurveCounterCheck`。 |

### 7.3 四层自动化验收门禁 + 买方决策验收门

#### 层 1 · Python 后端与金融逻辑单测（`pytest test_suite/`，246 → ~316 项）
- `test_v5_capital_cycle.py`（~34 项，`v5.0-beta` 交付 D1/D2a/D4、`v5.1` 补齐 D2b/D3）：D1 四象限全覆盖与 `2026-12-21` 实测 `DISSONANT_AIR_POCKET_WATCH` 断言（验证不改四时钟且在 `epochDrift.isWarmup=True` 时独立命中 `+3/-4`）；D2a `PROFCONS`/`PRPWRCONS` 精确至 `0.01pp`；D2b 固定季 Diff 日历推移免疫与 Fairwater `-1894 MW` 回归；D3 排除 `AVGO`、`ONTO`/`TER` 永不算 RPO、`GEV+POWL` 双 RPO；D4 缺值容错、`26Q3` 校准恒等式、`3Y>4Y>5Y>6Y` 单调性、4 代蚕食与 H100 `null` 零 `NaN/Infinity`；
- `test_v5_market.py`（~36 项）：M1 52 周 Bennet 残差 `< 10^-9`、`:free`/全换代边界、缺失 `cache_read` 回退 0 折扣、Line C 自动切换 `效率通缩·结构替代`；M2/M4/S2/S3 YAML 缺 URL/摘录/证伪必 `ValueError` 且 `sumForbidden is True`；M3 默认 `u_eff == 0.3667`、`alpha=0` 差值 `0.0`；S1/S4 缺值优雅降级 `pending`；**全量新建 JSON 键名反证券行情合规扫描**（零 `stockPrice`/`peRatio`/`targetPrice`/`buyRating`）。

#### 层 2 · Playwright 真实浏览器回归门（`scripts/browser_smoke.py`，132 → ~177 项）
- 在线 `http://` 与离线 `file://` [ai_compute_economics_monitor.html](file:///Users/agg/Documents/AI%20Compute%20Economics/html_dashboard/ai_compute_economics_monitor.html) 双端：`0` Console Error、`0` SVG `NaN`、`1440px` & `390px` 均 `scrollWidth <= innerWidth`；
- **反膨胀硬锁**：桌面顶栏严格单行 `≤ 56px`（`55.6px`）、`#pipeline-hero-slot` 严格 5 个 `.pipe-stage`；
- 交互全检：`.horizon-compass-strip` 展开/收起；Scene 05 4 代切换（含 H100 击穿运维）；Scene 04 固定池注脚；A3 排期漂移 Tab & 物理摩擦折叠条；A4 牛鞭 Tab；B4b 8 季折旧悬崖年限单调性与 `含甲骨文` 联动；B5 寡头台账；C2 固定池 3 档与 `?c2u=fixed` 冷启动还原；C3 Bennet 瀑布与右侧虚线 `推算` 徽标；C4b VC 潮汐「非付费收入」横幅；Layer 3 S1（5 行）与 S4（8 行）；Coverage Drawer 第 4 Tab `AI 接入 (MCP)` 客户端切换与合法 `JSON.parse`。

#### 层 3 · Node 22 MCP 协议契约 + 公网活体冒烟门
- `scripts/test_mcp_contract.mjs`（CI 必跑，零 `npm install`）：传输全方法（`GET 200`/`SSE 405`/`OPTIONS 204`/`DELETE 204`/`initialize`/`notifications 202`/`ping`）、7 工具全部 `readOnlyHint: true`、双通道深度相等、**单次响应严格 `< 24,576 B`**、`_provenance` 12 键齐全且 `freshness_status` 与 `coverage.json` 一致、C4c/冻结历史/B200-vs-B300/TTM-vs-单季 FCF 语义防线全过、负向安全测试（`413`/`-32700`/`-32601`/`-32602`/Batch 6 拦截）；
- `scripts/smoke_mcp_live.py`（部署后公网活体验证）：`GET https://<vercel-domain>/api/mcp` 必返 `HTTP 200` + `application/json`（防 SSO 回归），`POST initialize → tools/list (7) → get_cycle_snapshot` 校验线上 `as_of_date == meta.json.maxDate` 且延迟 `< 2,000 ms`。

#### 层 4 · 双语零 CJK 泄露门禁
- 在 `EN` 模式下依次渲染并打开全部 v5 新增视图（双期限罗盘展开态、4 代跷跷板、B4b 折旧悬崖、A3 漂移、A4 牛鞭、C2 固定池、C3 瀑布、B5 角色台账、C4b VC 潮汐、Layer 3 S1/S4 矩阵、Coverage 第 4 Tab `AI Access (MCP)`），断言页面可见文本 **`0` 处中文字符泄露**且零 `undefined`/`NaN`。

#### 买方决策验收门（Pass Criteria）

| 买方投研拷问 | 合格标准 |
|---|---|
| **15 秒识破“短紧长虚”陷阱** | 打开首屏从双期限罗盘一眼看到短期 `+3/4` vs 长期 `-4/4` 的久期背离，并一键展开 8 项硬证据。 |
| **反驳滞后同比错觉** | 在 A3/B6 用 `PROFCONS` 2 连降、`PRPWRCONS` 4 连降与 Epoch 固定季 `-1.894 GW` 漂移证伪“基建仍在加速”。 |
| **量化 Big-5 2028 利润表暗雷** | 在 B4b 勾选 `含甲骨文` 切换 `5Y → 4Y` 与 `-25%` 缩表路径，10 秒锁定 FY2028 `$406B–$477B` 不可逆折旧悬崖。 |
| **穿透代际残值与毛利幻觉** | 在 Scene 05 与 C2 一键验证 B300 (`+34%`) 如何把 H200/H100 压入前沿推理搁浅区，以及固定池 8h/16h 如何揭穿 `+18–41 pp` COGS/R&D 毛利幻觉。 |
| **辨别效率通缩 vs 价格战与稀缺转移** | 在 C3 瀑布图看到闭源纯官降仅 `1.7%`（结构迁移 `76.5%`），并在 Layer 3 通过 S1 5 组矩阵与 S4 8 项证伪表锁定周期演进。 |
| **150 ms 零幻觉 AI 研报复核** | 在 Antigravity / Claude 中直连公网 `/api/mcp`，4 次只读调用（`< 15 KB` 上下文）完成 Citrini 级外部长文的双侧实测核查并写入带溯源锚点的 Obsidian 笔记。 |
