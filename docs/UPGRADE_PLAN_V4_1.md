# AI Compute Economics Monitor · v4.1–v4.3 产品与架构升级计划

> **定位锚点**：面向二级市场买方投研的**算力宏观与产业链周期监测器**（100% 免费公开数据源 · 零后端静态站 + 离线单文件 · 独立频率证据链 · 可证伪状态机 · FT / The Economist 纸媒编辑美学）。  
> **升级目标**：在不牺牲“30 秒首屏读懂、0 噪音、0 混频”核心品味的前提下，补齐**融资/信用断链盲区**、把隐藏的**工程与口径严谨度显性化**、将产品从“个人单机看板”进化为**可追溯、可分享、可订阅、可被 AI Agent 零幻觉调用的机构级研究终端**。

---

## 一、产品哲学与「反膨胀铁律」

在把 6 个高价值能力装进现有 v4 架构前，先立五条**不可妥协的产品边界**（防止看板在迭代中退化为堆砌图表的杂货铺）：

1. **守住首屏「五阶段传导管路」的克制形态**：首屏 `#pipeline-hero-slot` 保持 5 步视觉主线，不扩成 6–7 个方块造成视觉拥挤；新接入的信用压力仅在触发预警时作为「③ 巨头现金水库」底部的细微红旗角标透出，并在主线 B 与撕裂诊断卡中展开。
2. **绝不跨口径静默拼接**：历史重建数据（2023–2025 GPU 租金）与实时自采序列之间必须加硬竖线分界并默认折叠/开关控制；高频生态代理（SDK 下载、Gateway 榜）严禁混入 SEC 官方应用 ROI 台账。
3. **绝不把“相关性”包装为“因果”，绝不越界做证券行情**：遵循 [AGENTS.md](file:///Users/agg/Documents/AI%20Compute%20Economics/AGENTS.md) 与 [ARCHITECTURE.md](file:///Users/agg/Documents/AI%20Compute%20Economics/ARCHITECTURE.md)，所有新指标只服务于**基本面与融资面周期证伪**，不引入股价日线、PE 估值或交易建议。
4. **渐进披露（Progressive Disclosure）**：Coverage 透明治理、状态跃迁账本、一键引用全部走**抽屉 / 折叠面板 / 顶栏与页脚轻量入口**，保证首屏信息密度零膨胀。
5. **离线单文件与双端零退化**：所有新增视图必须同时通过在线 `public/`、本地 `file://` 离线打开 [ai_compute_economics_monitor.html](file:///Users/agg/Documents/AI%20Compute%20Economics/html_dashboard/ai_compute_economics_monitor.html)（`window.__INLINE_DATA__`）以及 1440px / 390px 零横向溢出测试。

### 整体架构演进图（零外债静态链路）

```mermaid
flowchart LR
    subgraph Collect["1. 每日采集层 (collect-data.yml)"]
        S1["现有 14 源采集器"]
        S2["新增 M1: FRED 信用利差 + Census 建筑支出 + Neocloud SEC 债务"]
        S3["新增 M5: npm/PyPI SDK + Vercel Gateway + 冻结历史锚"]
    end

    subgraph Engine["2. 指标与状态机层"]
        CM["engine/canonical_metrics.py (Schema v4.x)"]
        TE["thesis_engine.py (四时钟 + 信用体制评估 + 跃迁账本提取)"]
        CR["data/coverage_registry.yml (覆盖矩阵 + 拒源登记)"]
    end

    subgraph Build["3. 构建与分发层 (build_time_series_dashboard.py)"]
        HTML["离线单文件 HTML + public/index.html"]
        JSON["public/data/*.json + transitions.json + coverage.json"]
        DIST["新增 M4/M6: public/feed.xml + public/llms.txt"]
    end

    subgraph UI["4. 渐进式前端体验 (web/)"]
        U1["故事简报 + M3 链条撕裂诊断卡"]
        U2["完整研报: B6 信用层 + C4c 代理层 + B1/B2 历史锚"]
        U3["顶栏/底栏: M2 Coverage 抽屉 + M4 URL 深链接/跃迁日志 + M6 一键引用"]
    end

    S1 & S2 & S3 --> CM
    CM --> TE
    CM & TE & CR --> Build
    HTML & JSON --> UI
```

---

## 二、六大方向深度产品与技术方案

### 模块 1（P0）· 主线 B 信用与融资压力层（`B6 · 边际融资与信用温度计`）

> **买方金融逻辑**：四大云厂（MSFT/GOOGL/AMZN/META）拥有巨额经营现金流与 AAA/AA 级资产负债表，它们几乎不可能成为 AI 周期第一个“失血停摆”的环节。真正决定周期边际定价与出清速度的，是**高杠杆边际买家**（Neocloud、GPU 抵押融资 SPV、表外基建开发商）。历史上每一轮资本开支过热（铁路、光纤、页岩油），**CCC 级高收益信用利差走阔**与**高杠杆运营方借贷/利息覆压**都领先于龙头 CAPEX 削减 1–2 个季度发出警报。

#### 1.1 数据契约与免费公开源（分两步稳妥落地）
| 维度 | 具体免费公开源 | 频率 | 归属与口径纪律 |
|---|---|---|---|
| **宏观信用利差（M1a）** | FRED 公开 CSV（零 Key，复用现有 [backfill_fred_cost_anchors.py](file:///Users/agg/Documents/AI%20Compute%20Economics/scripts/backfill_fred_cost_anchors.py) 抓取模式）：<br>• `BAMLH0A3HYC`（ICE BofA US CCC & Lower OAS）<br>• `BAMLH0A0HYM2`（ICE BofA US High Yield OAS）<br>• `BAMLC0A0CM`（US Corporate IG OAS，作对照锚） | 日频（工作日） | **存量点位 + 90D 变动（bps）**；明确标注“全市场信用定价，非 AI 专属债”，观察 **CCC 与 HY 的利差剪刀差（最弱借款人是否率先被抽贷）**。 |
| **物理基建现金落地（M1a）** | 美国人口普查局 Census VIP 月度私人数据中心建筑支出（公开 CSV/JSON） | 月频（含初值修订标记） | 明确标注**仅含土建施工（Construction Put in Place），不含土地与 GPU 服务器设备，仅限美国本土**，作为 A3（园区 GW 管线）与 B4（云厂 CAPEX）之间的官方硬校验。 |
| **高杠杆 Neocloud 债务面板（M1b）** | SEC EDGAR XBRL CompanyFacts（复用 [refresh_capex_history.py](file:///Users/agg/Documents/AI%20Compute%20Economics/scripts/refresh_capex_history.py) 架构）：追踪已上市纯算力云/托管方（如 `CRWV` CoreWeave、`IREN`、`APLD`、`CORZ`）的季度 `CAPEX / OCF`、长期债务总额、利息支出 | 季频（原生财报季） | **铁律：严禁与 Big-4 云厂加总**；单独作为「边际高杠杆买方对照表」呈现；缺季报或年报制公司（如 20-F）显式留白并说明原因。 |

#### 1.2 决策规则与状态机边界（品味核心）
- **不污染现有四时钟**：信用利差属于宏观融资环境，不应直接左右 GPU 租金或 Token 价格时钟的 `Confirmed` 状态。
- **独立「融资体制信号灯（Financing Regime）」**：在 `thesis_engine.py` 新增确定性只读评估（纯规则、可复现）：
  - `宽松（Benign）`：CCC OAS 90D 变动 `< +100 bps` 且 HY OAS `< 4.0%`；
  - `分化预警（Stress Watch）`：CCC OAS 90D 走阔 `≥ +150 bps` **或** CCC−HY 剪刀差处于近 2 年 85 分位以上（表明市场开始对最弱借款人要求额外风险溢价）；
  - `信用收紧（Credit Tightening）`：CCC OAS 90D 走阔 `≥ +200 bps` **且** HY OAS 90D 走阔 `≥ +75 bps`（60 天内双规则共振，直接升级为主线 B 顶部风险提示）。

#### 1.3 UI 落位（克制且精准）
- **完整研报（主线 B 底部新增 `#section-b6`）**：紧接在 B5（Big-4 烧钱计分板）之后，双栏卡片：
  - 左卡：`CCC vs HY vs IG 信用利差走势`（自带 `.chart-meta-bar`、单位 `OAS（%）`、90D bps 变化徽章、两字证据徽标 `实测`）；
  - 右卡：Tab 切换 `美国数据中心月度建筑支出（Census）` / `边际高杠杆算力云债务体检（CRWV 等）`。
- **故事简报**：不新增第 6 幕；仅在 **Scene 2（巨头烧钱）** 底部增加一条精炼的一句话融资注脚（当且仅当处于 `分化预警` 或 `信用收紧` 时高亮琥珀/墨红，平时保持中性灰墨色）。

#### 1.4 精确代码映射
- 新增 `scripts/backfill_credit_financing.py`（写入 `tracker_data/backfills/credit_financing.json`，初始设为 `blocking: False` 信息源）
- 扩展 [scripts/refresh_and_build.py](file:///Users/agg/Documents/AI%20Compute%20Economics/scripts/refresh_and_build.py) 与 [scripts/validate_deploy_refresh.py](file:///Users/agg/Documents/AI%20Compute%20Economics/scripts/validate_deploy_refresh.py) 的 `EXPECTED_SOURCES`
- 扩展 [engine/canonical_metrics.py](file:///Users/agg/Documents/AI%20Compute%20Economics/engine/canonical_metrics.py)（计算 90D bps 变幅、历史分位与 Neocloud 债务指标）与 `line_b.json` 切片
- 扩展 [web/index.html](file:///Users/agg/Documents/AI%20Compute%20Economics/web/index.html) 与 [web/app.js](file:///Users/agg/Documents/AI%20Compute%20Economics/web/app.js)（新增 `renderB6Credit()`）

---

### 模块 2（P0）· 数据覆盖、口径与采集健康透明抽屉（`Coverage & Provenance Drawer`）

> **买方金融逻辑**：资深机构投资人看外部研究仪表盘的第一动作不是看结论，而是问三个问题——**“你覆盖了什么？你故意排除了什么（幸存者/样本偏差）？你今天的数据到底有没有断更？”** 我们后端在 `validate_deploy_refresh.py` 与 `manifest.json` 里已经做了极高水准的治理，却把最值钱的“信任资产”藏在了代码里。把它体面地端上台面，是性价比最高的机构感跃迁。

#### 2.1 单一事实源设计
- 新增 `data/coverage_registry.yml`（人工维护、随代码评审，零漂移）：
  - **覆盖矩阵（15–16 项指标）**：按主线 A / B / C 分组，每项含 `id`、`title`、`coverageStatus`（`full` 完整实测 / `partial` 部分覆盖 / `proxy` 代理推断）、`naturalFrequency`、`whatItShows`（能回答什么）、`knownBlindSpots[]`（明确盲区，如“不含闭源云厂商内部自用 Token”“不含托管 Colo 改造供电”）。
  - **已评估但拒绝的数据源清单（Rejected Sources Ledger）**：记录被排除的免费/公开源、核查日期及原因（例如“条款禁止自动化指数化”“混入不可清洗社区噪音”“历史覆写无法复现”），向专业读者展示克制与合规边界。
- **采集健康自动融合**：`build_time_series_dashboard.py` 在构建时读取 `tracker_data/deploy_refresh_status.json`，结合各 backfill 的观测行数对比上一轮状态，自动生成 `public/data/coverage.json`（并注入 `window.__INLINE_DATA__.coverage`）：
  - 字段包含：每个 Collector 的 `status`（`fresh` / `current_for_frequency` / `stale_last_good` / `partial` / `failed`）、`blocking`（阻塞发布 / 非阻塞观察）、`lastDataDate`、`staleDays`、`rowDelta`（本次较上次新增/修订点数）、`warnings`。

#### 2.2 UI 交互设计（零首屏噪音）
- **触发入口**：直接把现有顶栏右侧的 `#fresh-wrap` 新鲜度徽章升级为可点击按钮（例如 `更新于 12-12 · 14/14 正常 ▾`，若存在降级源则呈现琥珀点 `13/14 · 1 滞后 ▾`），并在页脚放一个次入口 `数据覆盖与盲区声明`。
- **右侧滑出抽屉（Desktop 640px 宽 / Mobile 全屏 Sheet，支持 ESC 与遮罩关闭）**，内部仅 3 个清晰 Tab：
  1. **`指标覆盖与盲区`**：顶部 KPI 条（`完整实测 X 项 · 部分覆盖 Y 项 · 公开盲区 Z 项`），下方按 A/B/C 折叠列表展示口径边界与证据等级；
  2. **`采集器健康`**：15+ 源的实时状态表（状态灯 · 更新频率 · 最新数据日期 · 滞后天数 · 阻塞级别 · 异常说明）；
  3. **`已拒数据源与方法论`**：展示 Rejected Sources 审计表 + 当前 `methodology_version` + **一键复制方法论引用**。

#### 2.3 克制边界
- **不把原始 stderr 报错堆栈直接抛给读者**，只展示结构化中文/双语摘要（如“上游接口超时，已按规则沿用 2 天前 last-good 快照”），防止泄露环境路径或破坏纸媒观感。

---

### 模块 3（P1）· 跨主线「链条撕裂诊断卡」（`Cycle Fracture Diagnostics`）

> **买方金融逻辑**：现有的跨主线归一化沙盘（`#sandbox`）允许研究员自由勾选曲线，但高阶买方研究的核心动作是**盯紧“上下游剪刀差 / 跨层背离”**——因为单一指标上涨或下跌往往模棱两可，**只有当因果链上相邻两个环节反向撕裂时，周期拐点才真正具备交易与风控意义**。

#### 3.1 为本产品量身定制的 4 张「链条撕裂诊断卡」
每张卡片严格遵循统一编辑结构：**双变量标题 → 确定性状态徽章（`同向共振` / `早期分化` / `撕裂预警`）→ 双线微型方向图（带“不同量纲 · 仅比方向背离”红线注记）→ 一句话 `重点警惕（Watch for）` → 右下角按钮 `在沙盘中精查 →`**。

| 卡片编号 | 配对变量（跨层） | 核心投研问题 | `Watch for` 撕裂判据 |
|---|---|---|---|
| **F1 · 供给 × 租金** | `A1 台系 AI 供应链近3月环比` vs `B1/B2 B200 实成交/挂牌价` | 上游扩产是否开始压垮终端算力定价？ | 上游营收环比仍在高位扩张（`> +10%`），而当代旗舰卡实成交租金连续回落（`< -10%`）→ 产能滞后过剩前兆。 |
| **F2 · 烧钱 × 变现** | `B4 四大云厂单季扣租赁 FCF%` vs `C3 OpenRouter 周估算支出 / C1 Token 价` | 巨头现金流下探是否换来了匹配的下游美元变现？ | Big-4 单季扣租赁 FCF% 跌破 `0%` 水位，而下游 Token 降价拖累支出增速放缓 → CAPEX 回报期拉长风险。 |
| **F3 · 融资 × 杠杆** | `B6 FRED CCC 信用利差` vs `B4/B6 隐性租赁与 Neocloud 债务` | 边际高杠杆买家的外部输血口是否在收紧？ | CCC OAS 90D 走阔 `≥ +150 bps`，而高杠杆算力云 CAPEX/OCF 仍高于 `2.0×` → 边际买家资金链断血预警。 |
| **F4 · 算力 × 应用** | `C1 Ornn 算力价 OCPI` vs `C1 Token 价 OTPI`（附 C2 租卡毛利） | 价值留在算力卖水人，还是已开始向应用层迁移？ | OCPI 坚挺而 OTPI 下跌、且 C2 热榜租卡毛利中位为负 → 利润继续卡死在硬件/云层，应用端难现内生复利。 |

#### 3.2 UI 落位（精准嵌入双模式）
- **故事简报模式**：置于 **Scene 4 与 Scene 5（跷跷板推演器）之间**，作为从“看清现状”过渡到“压力测试”的桥梁——标题为《哪里正在撕裂？四组跨层背离实时体检》（2×2 网格，移动端单列）。
- **完整研报模式**：置于 **Layer 3 交叉沙盘顶部**（取代纯文字引导），点击任意卡片右下角 `在沙盘中精查 →`，自动把对应两根序列勾选进下方 `#sandbox-chart` 并平滑滚动对焦！

---

### 模块 4（P1）· 机构级工作流三件套（URL 深链接 × 四时钟跃迁账本 × 静态 RSS）

> **买方金融逻辑**：当前站点是一个极佳的“主动打开浏览”工具，但机构投研是**协作与持续跟踪**的——研究员需要把“B1 的 B200 60% 利用率回本图”直接发给基金经理；IC 委员会需要验证“你上个月是不是真的在时钟转入 Watch 时就提示了风险”；PM 希望只在**状态发生实质变化**时收到推送，而不是每天刷网页。

#### 4.1 干净可审计的 URL 深链接状态（Deep-Linkable State）
- **白名单参数协议**（映射现有 [web/app.js](file:///Users/agg/Documents/AI%20Compute%20Economics/web/app.js) 中的扁平 `STATE` 对象，极简短键名）：
  - `mode`：`story` | `full`
  - `w`：`90` | `180` | `365` | `0`（时间窗口）
  - `b1`：`H100` | `H200` | `B200` | `B300` | `A100`；`b1v`：`trend` | `compare` | `payback` | `spot`；`b1m`：`on-demand` | `spot`
  - `b4m`：B4b 指标 key；`orcl`：`1` | `0`
  - `c1v` / `c2hw` / `c2u` / `sandbox`（预设或逗号分隔白名单序列 ID）
  - 锚点 `#section-b1` 等保持原生定位，切到完整研报特定锚点时自动切入 `mode=full`。
- **交互细节**：
  - 使用 `history.replaceState` 静默同步（不污染浏览器后退栈），仅写入与默认值不同的参数，保持 URL 干净可读；
  - 严格枚举白名单校验，杜绝任何 XSS 或非法状态崩溃；
  - `file://` 离线环境下自动降级跳过 `replaceState` 报错，仅支持通过 hash/query 读取初始状态；
  - 在顶栏模式切换旁提供极简图标按钮 `分享视图`（点击复制带当前状态与锚点的 URL，给出 1.5s 轻提示“已复制当前视图链接”）。

#### 4.2 四时钟与风控规则历史跃迁账本（`transitions.json`）
- **零等待冷启动（复用既有宝藏资产）**：仓库 `tracker_data/thesis_states/history/` 已存有 **2026-08-23 至今的 92+ 份真实每日状态快照**！
- **确定性提取脚本**：在 `thesis_engine.py` 构建阶段顺序扫描 `history/*.json`，只提取**真实发生的变化事件**（相邻两日无变化绝不记流水账）：
  1. 四时钟状态跃迁（如 `Observing → Trend`、`Trend → Inflection Watch`）；
  2. 双向 Watch 触发或解除（`loosening` / `intensifying`）；
  3. 跨层背离拦截事件（挂牌与成交方向相反触发 `Divergence`）；
  4. 新增 M1 融资体制跃迁（如 `Benign → Stress Watch`）。
- **每条跃迁记录自带审计回执**：`date`、`clockId`、`fromState`、`toState`、`direction`、`evidenceSnapshot`（触发当日核心指标精确数值与对比基准）、`sourceRef`。
- **UI 呈现**：在顶部 `7D What Changed` 区域末尾（或完整研报总览区）放一个极克制的折叠入口 `查看历史状态跃迁账本（自 2026-08 起共 N 次变更）`，展开为时间倒序的紧凑金融日志表——**这就是产品最硬核的“反事后诸葛亮”公信力证明**。

#### 4.3 零后端静态 RSS 2.0 订阅源（`public/feed.xml`）
- 由 `build_time_series_dashboard.py` 每次构建时确定性生成 `public/feed.xml`（并在 `<head>` 注入 `<link rel="alternate" type="application/rss+xml" ...>`）：
  - **两类条目**：
    1. **实时异动项（Event-Driven）**：每当 `transitions.json` 出现新的状态跃迁或信用体制告警，立即生成一条带精确触发数值与深链接 URL（如 `?mode=full#section-b2`）的 RSS Item；
    2. **每周一期固定周报（Weekly Digest，每周一 ISO 周闭合后）**：汇总 4 时钟当前态 + 本周关键指标变动 + 一句话宏观主结论，确保低频静默期也有稳定节律。
  - 机构用户可直接接入 Feedly / Inoreader / 飞书机器人 / Slack RSS，实现零服务器推送。

---

### 模块 5（P2）· 高频生态领先代理 & 2023–2025 冻结历史长周期锚

> **买方金融逻辑**：我们的体系目前存在两个天然的时间/频率盲区：① **主线 C 下游应用变现（C4b）** 依赖季报和新闻稿，滞后 60–90 天，缺少周频“开发者生态热度”领先信号；② **主线 B 算力租金（B1/B2）** 自采日频数据始于 2026 年中（不足 1 年），新读者缺乏“2023–2025 周期高点至今跌了多少”的历史坐标系。

#### 5.1 主线 C 高频生态代理层（`C4c · 开发者与路由生态领先指标`，严格隔离非收入）
- **完全免费公开数据源**（新增 `scripts/backfill_ecosystem_proxies.py`，`blocking: False`）：
  1. **npm + PyPI 官方下载量 API**（`api.npmjs.org`、`pypistats.org`）：追踪核心 AI 应用开发底座包周/月下载量（`openai`、`@anthropic-ai/sdk`、`anthropic`、`@google/genai`、`google-genai`、`ai` Vercel AI SDK）——计算 **近 4 周 vs 前 4 周环比增速**，过滤绝对量级差异，只看边际加速度；
  2. **Vercel AI Gateway 公开模型排行榜**（公开页/JSON，若稳定可抓则纳入，不稳定则自动降级并记入 Coverage 盲区）：作为 OpenRouter 之外的第二个**企业/开发者侧路由消费交叉验证源**。
- **严苛的口径护栏（PM 品味红线）**：
  - **绝不并入 C4b 的“官方变现台账”**；在 `#section-c4b` 内作为独立二级 Tab `高频生态代理（非收入）` 展示；
  - 顶部强制挂 `推算` 琥珀徽标 + 一句醒目边界说明：**“SDK 下载与网关热度反映开发者集成活跃度（包含 CI/测试与免费调用），严禁等同于付费应用收入或企业 ROI。”**

#### 5.2 主线 B 2023–2025 冻结历史 GPU 租金长周期参考锚
- **零成本免费重建方案**（一次性离线脚本 `scripts/build_frozen_gpu_history.py`，生成带 SHA-256 哈希锁定的静态资产 `data/frozen_gpu_history_2023_2026.json`，日常 CI 零额外请求）：
  - 仅从**自带版本历史的免费公开源**重建月度面板（参考 `rahilmittal1/gpu-price-history` 经验证的开源方法论）：
    1. **AWS EC2 Price List 历史版本**（`us-east-1` `p4d`/`p5`/`p5en` 按需挂牌价，精确还原 2025-06 AWS 降价 25%–44% 等标志性节点）；
    2. **SkyPilot Catalog Git 历史 + dstack gpuhunt 历史快照**（重建 2023-01 至 2026-06 的 H100 / A100 多云挂牌中位走势）。
- **UI 防混淆呈现（硬接缝原则）**：
  - 在 **B1 单卡趋势图** 与 **B2 跨层对比图** 的控件栏新增默认关闭的开关：`叠加 2023–2025 长周期历史锚（冻结口径）`；
  - 勾选后图表左侧拉长至 2023 年，历史段用**浅灰虚线**渲染，与 2026 年中开始的彩色实线之间画一条**垂直硬断缝线**（标注 `← 历史重建挂牌口径（非实成交） | 实时自采口径 →`），**绝不把两套不同样本池首尾相接伪装成单一连续指数**。

---

### 模块 6（P2）· AI Agent 原生接口（`llms.txt`）与一键引用（`Cite This View`）

> **买方金融逻辑**：在 2026 年末的投研工作流里，越来越多投资人会直接让 Claude / Gemini / 内部研究 Agent 读取公开数据站点来起草 IC Memo。一个具备前瞻品味的金融数据产品，不仅要给人类画好图，更要**给 AI Agent 写好“防幻觉口径说明书”**，防止外部 Agent 误读我们的 JSON 把不该加总的数字加总了。

#### 6.1 自动生成的 `public/llms.txt`（随每次构建同步刷新）
由 `build_time_series_dashboard.py` 动态渲染，内容精炼控制在 250 行以内（Agent 上下文友好）：
1. **站点定位与实时快照元信息**：当前 `generated_at`、`data_as_of`、`methodology_version`、线上基址、四时钟当前状态一句话摘要；
2. **文件索引与语义地图**：逐一列示 `data/summary.json`、`line_a.json`、`line_b.json`、`line_c.json`、`coverage.json`、`transitions.json`、`sandbox.json`、`feed.xml` 的用途、自然频率与关键字段；
3. **铁律级「禁止误读清单（Semantic Guardrails for LLMs）」**：
   - 严禁跨公司直接加总 B5 隐性租赁与采购承诺；
   - 严禁把 B4b 单季数据与顶部 TTM 汇总混算；
   - 严禁把 C4c SDK 下载/OpenRouter Token 量等同于付费美元收入；
   - 严禁将 A5 101 座前沿园区口径外推为全社会数据中心供电；
4. **3 行即用读取示例**（`curl` + Python `urllib/json`）与 CC BY 4.0 / 来源署名规范。

#### 6.2 页面「一键引用本页口径（Cite This View）」
- 放置在页脚右侧及 Coverage 抽屉顶部；点击弹出极简浮层或直接复制一段**可直接贴进 Word / Notion / 研报脚注的标准引用文本**，动态包含：
  - 站点名称 + 精确数据截止日（`as of YYYY-MM-DD`）+ 方法论版本号；
  - 当前视图的 URL 深链接（含当前模式与激活卡片）；
  - 该主线核心口径提示（例如处于主线 B 时自动附注“Tier-1 头部专业云中位口径，不含私下协议折扣”）。

---

## 三、分阶段实施路线图（三期渐进，零破坏发布）

每一期都保持“独立可上线、可回滚、有完整单测 + 真实浏览器回归门”的发布纪律：

```mermaid
flowchart LR
    P1["Phase 1 · v4.1 (信任基座 + 融资盲区)<br/>M1a FRED信用+Census + M2 Coverage抽屉"] --> P2["Phase 2 · v4.2 (决策提速 + 机构工作流)<br/>M3 四张链条撕裂卡 + M4 深链接/跃迁账本/RSS"]
    P2 --> P3["Phase 3 · v4.3 (长周期视野 + 生态/Agent层)<br/>M1b Neocloud SEC债务 + M5 代理/历史锚 + M6 llms.txt/引用"]
```

| 阶段 | 包含模块 | 核心交付产物 | 发布门与风险控制 |
|---|---|---|---|
| **Phase 1（v4.1）**<br>优先级最高 | **M1a**（FRED 信用利差 + Census 建筑支出）<br>**M2**（Coverage & 健康抽屉） | • `scripts/backfill_credit_financing.py`<br>• `data/coverage_registry.yml`<br>• `public/data/coverage.json`<br>• 前端 `#section-b6` + 顶栏可点击健康抽屉 | 新源全部以 `blocking: False` 接入，连续 14 天稳定零故障后再评估是否升格；`browser_smoke.py` 新增抽屉开关、390px 移动端与离线 `file://` 探针。 |
| **Phase 2（v4.2）**<br>协作与复访跃迁 | **M3**（4 张链条撕裂诊断卡）<br>**M4**（URL 深链接 + 92 天历史跃迁账本 + `feed.xml`） | • `public/data/transitions.json`<br>• `public/feed.xml`（合法 RSS 2.0 XML 校验）<br>• 故事模式 & 沙盘顶部 4 张撕裂卡<br>• `app.js` URL 白名单同步 + 分享视图按钮 | `pytest` 校验 92 份历史快照解析幂等性与 RSS XML schema 合法性；Playwright 校验带 query 参数直达目标卡片与点击撕裂卡联动沙盘。 |
| **Phase 3（v4.3）**<br>深度补强与开放生态 | **M1b**（Neocloud SEC 债务面板）<br>**M5**（C4c 高频生态代理 + B1/B2 冻结历史锚）<br>**M6**（`public/llms.txt` + 一键引用） | • `scripts/backfill_ecosystem_proxies.py`<br>• `data/frozen_gpu_history_2023_2026.json`（SHA-256 锁定）<br>• `public/llms.txt`<br>• 页脚/抽屉一键引用组件 | 历史重建数据强制校验哈希锁与硬断缝渲染；C4c 代理表头强制断言存在“非收入”警示文案；`llms.txt` 断言包含实时 `data_as_of` 与 4 条防误读铁律。 |

---

## 四、验收门禁：工程门 × 买方投研门

按照 [AGENTS.md](file:///Users/agg/Documents/AI%20Compute%20Economics/AGENTS.md) 要求，任何一次升级的验收都必须同时过两道关：

### 1. 自动化工程门（零退化硬锁）
- **单测 (`pytest test_suite/`)**：在现有 234 项基础上预计新增约 45–60 项单测，覆盖 FRED 信用体制阈值边界、Census 缺月容错、Coverage 合并逻辑、92 天历史快照跃迁提取幂等性、RSS XML 合法性、URL 参数白名单防注入、历史锚 SHA-256 校验。
- **真实浏览器烟雾门 (`scripts/browser_smoke.py`)**：在现有 108 项基础上扩充至 ~135 项，验证 1440px / 390px 双模式 0px 溢出、0 SVG NaN、Coverage 抽屉可开可关、URL 深链接冷启动还原状态、4 张撕裂卡点击联动沙盘、离线 `file://` 全量正常。

### 2. 买方决策验收门（真正帮投资人做判断）
| 检验场景 | 合格标准（Pass Criteria） |
|---|---|
| **30 秒风险初筛** | 打开首页故事模式，读者能在 30 秒内回答：现在需求、供给、巨头现金、信用融资、租金、应用盈利 6 个环节里，哪两处正在反向撕裂？ |
| **机构尽调拷问** | 点击顶栏健康徽章，能在 10 秒内查清 15+ 源中哪些是完整实测、哪些是部分覆盖、哪些外部源被主动拒绝以及今日采集是否有滞后。 |
| **团队投研协作** | 在完整研报里切换到 B200 回本视图或沙盘某剧本，点一下复制链接发给同事，对方打开即刻还原完全一致的视图与口径。 |
| **反事后诸葛亮审计** | 展开状态跃迁账本，能清晰回溯自 2026-08 以来每一次时钟跃迁或预警触发的精确日期、数值和原数据源。 |
| **AI 辅助写研报** | 将 `public/llms.txt` 与对应 JSON 喂给外部 LLM 写简报时，模型能准确区分“实测 / 推算 / 代理”且不犯跨公司加总隐性租赁等低级错误。 |

---

## 五、开工前需确认的 3 个关键产品取舍

在正式进入 **Phase 1（v4.1）** 编码前，建议先敲定以下三个高品味边界决策：

1. **M1 信用层的首批范围**：Phase 1 先以零维护、日频稳定的 **FRED 信用利差（CCC / HY / IG）+ Census 月度数据中心建筑支出** 轻装上线，把 **Neocloud（CRWV/IREN/APLD）SEC 债务表** 留到 Phase 3（推荐，确保 v4.1 节奏干脆、SEC XBRL 标签变更不影响首批发布），还是希望 Phase 1 一次性把 Neocloud 债务表也一起端上来？
2. **M3「链条撕裂诊断卡」的默认落位**：放在**故事模式 Scene 4 与 Scene 5 之间 + 完整研报沙盘顶部**（推荐，兼顾故事收束与沙盘导流），还是只放在**交叉沙盘顶部**以保持故事模式绝对精简？
3. **M4 `feed.xml` 的推送节律**：采用 **“状态跃迁/预警触发即时写条 + 每周一固定一期汇总周报”**（推荐，信噪比最高，不骚扰订阅者），还是像 `brutus-gr` 一样生成**每日一期编号日刊**？
