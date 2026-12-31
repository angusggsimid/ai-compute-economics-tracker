# Public Read-Only MCP Server 指南（v2.0.0）

**AI Compute Economics Monitor** 提供一个**公开、免鉴权、零 LLM 费用、只读**的 **Streamable HTTP MCP（JSON-RPC 2.0）** 服务，让 Claude Code、Cursor、Claude Desktop、Antigravity 或任何兼容 MCP 的 Agent 直接读取站内每日自动更新的 19/19 采集器结构化数据，并执行确定性买方压测与观点核查。

- **线上端点**：`https://trackerv2-git-main-angusggsimids-projects.vercel.app/api/mcp`
- **实现位置**：[`api/mcp.js`](../api/mcp.js) + [`vercel.json`](../vercel.json)（通过 `includeFiles: "public/{llms.txt,feed.xml,data/**}"` 本地打包静态切片，热读取 `< 2ms`）
- **协议版本**：`2025-03-26`、`2024-11-05`
- **访问方式**：
  - `GET /api/mcp`：人类与 Agent 发现页（返回 JSON：版本、数据截止日、13 工具、4 Prompt、8+1 资源、接入模板与 9 条护栏）；携带 `Accept: text/event-stream` 按规范返回 `405`。
  - `POST /api/mcp`：标准 MCP JSON-RPC 2.0 通信（支持单条与最多 10 条批处理，请求体上限 32 KB）。
  - `OPTIONS` / `DELETE`：完整 CORS 与无状态会话清理支持。

---

## 一、快速接入

### Claude Code CLI
```bash
claude mcp add --transport http ai-compute-monitor https://trackerv2-git-main-angusggsimids-projects.vercel.app/api/mcp
```

### Cursor / Claude Desktop / Antigravity（通用 MCP JSON）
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

### 命令行快速自测
```bash
curl -s -X POST https://trackerv2-git-main-angusggsimids-projects.vercel.app/api/mcp \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"get_macro_summary","arguments":{}}}'
```

---

## 二、13 个只读工具（Read-Only Tools）

所有工具均标记 `readOnlyHint: true`、`destructiveHint: false`，单次默认返回经字段瘦身控制在 **`2.1–66.5 KB`**，并统一附加 **`_meta` 溯源与护栏信封**：
```json
"_meta": {
  "dataAsOf": "2026-12-31",
  "generatedAt": "...",
  "healthyCollectors": 19,
  "totalCollectors": 19,
  "degradedCollectors": [],
  "tool": "...",
  "guardrailsApplied": ["..."]
}
```

### A. 宏观与周期诊断（3 个）
| 工具名 | 说明 | 关键参数 |
|---|---|---|
| `get_macro_summary` | 30 秒宏观判断、双期限罗盘（0–2Q vs 3–8Q）、四时钟与近期事件 | `include_events` |
| `get_cycle_diagnostics_and_scorecard` | F1–F4 跨层背离卡片、S1 五组稀缺传导矩阵、S4 8 项财报季台账与近 10 条状态跃迁 | `status_filter`: `all\|redline\|watch\|healthy` |
| `get_data_coverage_and_health` | 19 个采集器健康度、24 项指标覆盖与已知盲区、9 条强制护栏 | `line`: `all\|A\|B\|C\|CROSS` |

### B. 三条投研主线（5 个）
| 工具名 | 说明 | 关键参数 |
|---|---|---|
| `get_supply_chain_and_memory` | 主线 A：台系 15 股、Epoch 出货与 101 机房硅电错配、EIA 电网审批、SEC 存货/设备、A6 多区域存储报价 | `section`, `region`, `product` |
| `get_gpu_pricing_and_basis` | 主线 B1/B2：5 卡挂牌/Spot/36M 回本、Ornn 实成交基差、1Y 期限结构与四代蚕食 | `gpu`, `include_series`, `series_days` |
| `get_gpu_availability` | 主线 B3：双源有卡率、GrabGPU 报价水分、GPUPerHour 订单簿深度 | `gpu` |
| `get_hyperscaler_capex_and_credit` | 主线 B4/B5/B6：Big-4/Big-5 CAPEX 与扣租赁 FCF、官方指引、8Q 折旧悬崖、FRED 信用利差与 Neocloud 负债 | `include_quarterly`, `include_da_cliff` |
| `get_token_economics_and_margins` | 主线 C：C1 剪刀差、C2 流量加权/家族去重推理毛利、C3 支出走廊与通缩瀑布、C4a/b/c 调价与变现 | `gpu`, `include_models`, `include_revisions` |

### C. 买方分析、压测与细粒度工具（5 个）
| 工具名 | 说明 | 关键参数 |
|---|---|---|
| `run_seesaw_stress_test` | Scene 05 算力云 vs 应用层跷跷板实时压测器（与 `canonical_metrics.py` 逐位一致，输出云回本月数、流量加权毛利、闭式盈亏平衡租金与逐模型 P&L） | `gpu`, `rent_usd_hr`, `utilization_pct`, `capex_per_gpu_usd` |
| `audit_external_claim` | 买方观点核查器：输入卖方/媒体论断，自动对齐站内实时硬证据、支持信号、反证信号、已知盲区与适用护栏 | `claim`, `topic` |
| `get_provider_and_gpu_quotes` | 细粒度云商报价查询（可按 GPU / 云商 / Tier / Spot / 在库筛选与价格排序） | `gpu`, `provider`, `tier`, `billing_mode`, `in_stock_only`, `sort_by`, `limit` |
| `compare_time_series` | 跨主线对齐与归一化时间序列提取器（支持 `compute_vs_token` / `supply_vs_rent` / `gpu_vintages` / `custom` 预设与自动降采样） | `preset`, `series_ids`, `window_days`, `rebase_to_100`, `max_points` |
| `get_regime_diff_and_changelog` | 近 N 天状态跃迁、定价变更日志与 7D What Changed 审计流 | `days`, `category`, `limit` |

---

## 三、4 个内置买方研究 Prompt（`prompts/list` & `prompts/get`）

| Prompt 名 | 用途 | 参数 |
|---|---|---|
| `weekly_buy_side_briefing` | 基于实时数据与 9 条护栏生成 1 页买方周度算力周期简报 | `lang` (`zh\|en`) |
| `fact_check_sell_side_report` | 对指定卖方研报/媒体论断做怀疑主义交叉打假与盲区披露 | `claim`, `source_name`, `lang` |
| `gpu_unit_economics_deep_dive` | 围绕指定 GPU 与目标租金深挖云回本与头部开源模型推理盈利 | `gpu`, `target_rent_usd_hr` |
| `earnings_season_redline_check` | 财报季前核查 Q1–Q8 核心红线、扣租赁 FCF 与折旧悬崖风险 | `company`, `lang` |

---

## 四、8 个静态资源 + 1 个动态 URI 模板

- **静态资源（`resources/list` & `resources/read`）**：
  - `ai-compute://llms.txt`
  - `ai-compute://feed.xml`
  - `ai-compute://data/manifest.json`
  - `ai-compute://data/summary.json`
  - `ai-compute://data/coverage.json`
  - `ai-compute://data/transitions.json`
  - `ai-compute://data/sandbox.json`
  - `ai-compute://data/providers.json`
- **动态资源模板（`resources/templates/list` & `resources/read`）**：
  - `ai-compute://data/price-index/{gpu}.json`（支持：`h100`, `h200`, `b200`, `b300`, `a100`, `gh200`, `l40s`, `mi300x`, `rtx-4090`, `rtx-5090`, `rtx-pro-6000`）

---

## 五、网页端入口与自动化测试
- **网页端一键配置面板**：页脚点击 `AI 接入 (MCP)`（或打开抽屉第 4 个 Tab `AI 接入 (MCP)` / `AI Access (MCP)`），支持一键复制端点、Claude Code CLI 与 JSON 配置，中英文完整同步。
- **契约与数学测试**：[`test_suite/test_mcp_endpoint.py`](../test_suite/test_mcp_endpoint.py)（全覆盖 13 工具、4 Prompt、8+1 资源、`_meta` 信封、Seesaw 数学一致性、体积上限与协议防护）。
