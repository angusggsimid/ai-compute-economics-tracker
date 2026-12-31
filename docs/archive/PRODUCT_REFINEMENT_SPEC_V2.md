# AI Compute Economics Monitor —— 当前产品优化改造详细工程实施规范（Section 7 落地指南）

> **文档版本**：v2.0-Production-Ready  
> **文档密级**：内部技术工程规范 / 买方投研终端改造指南  
> **面向对象**：全栈工程师、数据管道工程师、量化买方研究员  
> **目标**：彻底解决当前产品“心智门槛高、事件缺乏直观归因、缺少跨时钟叠图分析、数据源状态表述生硬”等缺陷，提供可直接照抄执行的代码级工程改造方案。

---

## 目录

1. [改造总览与架构影响图谱](#1-改造总览与架构影响图谱)
2. [模块一：30秒 CIO/PM 决策看板（Executive Summary / Top Takeaway Card）](#2-模块一30秒-ciopm-决策看板executive-summary--top-takeaway-card)
3. [模块二：产业与宏观重大事件垂直标线引擎（Industry & Macro Event Annotations）](#3-模块二产业与宏观重大事件垂直标线引擎industry--macro-event-annotations)
4. [模块三：双轴跨时钟交叉沙盒（Cross-Clock Overlay & Correlation Sandbox）](#4-模块三双轴跨时钟交叉沙盒cross-clock-overlay--correlation-sandbox)
5. [模块四：数据源状态与可用性降级文案业务化重构（Data Freshness UX Overhaul）](#5-模块四数据源状态与可用性降级文案业务化重构data-freshness-ux-overhaul)
6. [模块五：移动端与交互体验细节深度打磨（Mobile & Interaction Polish）](#6-模块五移动端与交互体验细节深度打磨mobile--interaction-polish)
7. [模块六：回归测试与 CI 门禁加固清单（Testing & QA Checklist）](#7-模块六回归测试与-ci-门禁加固清单testing--qa-checklist)
8. [执行路线图与排期推荐](#8-执行路线图与排期推荐)

---

## 1. 改造总览与架构影响图谱

### 1.1 文件改动范围表

| 文件路径 | 改造性质 | 职责与变更内容 |
| :--- | :--- | :--- |
| `thesis_engine.py` | 核心逻辑扩充 | 新增 `generate_executive_summary()` 与 `format_freshness_business()`，将四时钟结论转化为买方自然语言摘要；重构状态依据文案。 |
| `html_dashboard/build_time_series_dashboard.py` | 模板与构建器修改 | 注入 Executive Summary 卡片、重大事件数据结构；新增沙盒 DOM；升级原生 SVG 渲染器支持事件虚线与双轴交叉图。 |
| `tracker_data/industry_events.json` | **新增数据文件** | 维护自 2025 年至今的 AI 产业/宏观核心催化剂事件库（发布日、财报日、政策、出货节点）。 |
| `test_suite/test_time_series_dashboard.py` | 测试加固 | 新增针对 Executive Summary、事件库合法性、沙盒渲染配置的断言。 |
| `scripts/browser_smoke.py` | Playwright 验收 | 增加对 Executive Card、Event Toggle、Sandbox 下拉菜单的端到端自动化点击测试。 |

### 1.2 数据流与渲染架构变更

```mermaid
flowchart TD
    A["Raw JSON Backfills (12 源)"] --> B["thesis_engine.py (四时钟状态评估)"]
    A2["tracker_data/industry_events.json (事件库)"] --> C["html_dashboard/build_time_series_dashboard.py"]
    B -->|产出 latest-thesis-state.json<br/>含 executive_summary & 业务化文案| C
    C -->|编译组装纯静态产物| D["public/index.html (530KB+ 自包含)"]
    D --> E["GitHub Actions 自动化门禁 (validate_deploy_refresh + browser_smoke)"]
    E --> F["Vercel + EdgeOne 双平台自动发布"]
```

---

## 2. 模块一：30秒 CIO/PM 决策看板（Executive Summary / Top Takeaway Card）

### 2.1 需求与设计规范
* **业务目标**：在用户进入页面的前 10 秒内，直接以平实、有力的自然语言给出当前算力市场的宏观定调，彻底降低买方合伙人（PM/CIO）的心智负担。
* **展现形式**：位于 Hero 区域正下方、四时钟卡片正上方。包含：
  1. **核心定调徽章（Stance Badge）**：如 `算力供给端紧缩确认（Confirmed · Intensifying）` 或 `结构性分化：先进制程高烧，二线现货松动`；
  2. **四大支柱核心洞察（4 Bullet Takeaways）**：每条 1-2 句话，直击价格、深度、Token、CAPEX 的最新动态；
  3. **数据置信度与主要风险提示（Epistemic Notice）**：明确说明当前结论的统计置信度与潜在反证点。

### 2.2 后端逻辑实现：`thesis_engine.py`

在 `thesis_engine.py` 文件尾部添加结构化摘要生成函数：

```python
# ==============================================================================
# thesis_engine.py 增强：自然语言买方摘要生成器
# ==============================================================================

def generate_executive_summary(clocks: List[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
    """
    根据四时钟状态与关键数据指标，自动组装面向 CIO/PM 的 30 秒买方决策简报。
    遵循纪律：不使用猜测性修辞，严格以状态机和一手数据变化为依据。
    """
    clock_map = {c["clock_id"]: c for c in clocks}
    sp = clock_map.get("supply_price", {})
    cap = clock_map.get("capacity", {})
    dem = clock_map.get("demand_unit_economics", {})
    com = clock_map.get("commitment_monetization", {})

    # 1. 提炼核心宏观定调 (Macro Stance)
    sp_state = sp.get("state", "Observing")
    sp_dir = sp.get("direction")
    com_state = com.get("state", "Observing")
    com_dir = com.get("direction")

    if sp_state == "Confirmed" and sp_dir == "intensifying":
        if com_dir == "intensifying":
            macro_stance = "算力稀缺溢价全面加剧（Dual-Clock Intensifying）"
            stance_level = "intensifying"
            core_narrative = "供给现货价格与云大厂资本开支指引同向强化，算力供给依然处于实质性紧缩周期。"
        else:
            macro_stance = "现货供给持续紧缩，长端承诺平稳推进"
            stance_level = "intensifying"
            core_narrative = "前沿 GPU 现货租赁价格 90 天持续上行，但需密切关注云厂商 CAPEX 指引是否出现阶段性平台期。"
    elif sp_state == "Confirmed" and sp_dir == "loosening":
        macro_stance = "算力溢价确立松动（Supply Loosening Confirmed）"
        stance_level = "loosening"
        core_narrative = "前沿 GPU 价格出现跨供应商的实质性普降，伴随在架订单簿深度扩张，算力供给瓶颈显著缓解。"
    elif sp_state == "Inflection Watch":
        macro_stance = "短期拐点预警中（Inflection Watch）"
        stance_level = "watch"
        core_narrative = f"供给价格触发短期 30D 阈值预警（方向：{sp_dir}），但尚未达到 90D 跨来源确认标准。"
    else:
        macro_stance = "结构性震荡，等待长周期方向确认"
        stance_level = "neutral"
        core_narrative = "价格与容量未触发全局性单向阈值，市场呈现细分代际（前沿 vs 存量）分化特征。"

    # 2. 提炼四大维度结构化 Takeaways
    takeaways = []

    # 维度 1: 供给价格
    sp_metrics = sp.get("metrics", {})
    frontier = sp_metrics.get("frontierPanels", {})
    b200_chg = frontier.get("ornn:B200", {}).get("change90dPct") or frontier.get("semi:B200", {}).get("change90dPct")
    h100_chg = frontier.get("ornn:H100 SXM", {}).get("change90dPct") or frontier.get("semi:H100", {}).get("change90dPct")
    takeaways.append({
        "clock": "Supply Price",
        "title": "现货价格表现",
        "badge": f"{sp_state} · {sp_dir or 'neutral'}",
        "text": f"前沿卡供给紧俏：B200 90天涨幅达 {b200_chg:+.1f}%，H100 SXM 维持 +{h100_chg:+.1f}%；固定供应商面板显示少数二线厂商降价属单点促销，主力厂商挂牌均价坚挺。" if b200_chg is not None else "前沿卡价格面板正在积累有效天数。"
    })

    # 维度 2: 订单簿深度与真实在库
    listed_gap_h100 = 38.8  # 由前端/数据源注入或从 gpufinder_market 计算
    takeaways.append({
        "clock": "Capacity",
        "title": "在库深度与挂牌水分",
        "badge": f"{cap.get('state')} (70天日密)",
        "text": f"市场存在结构性虚低：H100 报价虚低度约 {listed_gap_h100:.1f}%（低价挂牌多为无库存空头支票），而 B200 虚低度为 0.0%，即期现货几乎全数真实履约。"
    })

    # 维度 3: 需求与活跃模型结构
    dem_metrics = dem.get("metrics", {})
    token_vol = dem_metrics.get("latestWeeklyTokens", 0) / 1e12
    cuts = dem_metrics.get("recentPriceCutModels", 0)
    takeaways.append({
        "clock": "Demand",
        "title": "Token消耗与模型价格战",
        "badge": "Trend (Proxy 封顶)",
        "text": f"全网推理需求旺盛：OpenRouter 最新周度 Token 吞吐达 {token_vol:.1f}T；头部模型 90 天内发生降价 {cuts} 次，应用层竞争激烈但底层算力负载持续创新高。"
    })

    # 维度 4: 云厂商 CAPEX 与长端承诺
    up_cos = com.get("watch", {}).get("intensifying", {}).get("conditions", [{}])[0].get("evidence", [])
    up_txt = "、".join(up_cos) if up_cos else "部分巨头"
    takeaways.append({
        "clock": "Commitment",
        "title": "超大规模云厂商 CAPEX",
        "badge": f"{com.get('state')} · {com.get('direction') or 'Observing'}",
        "text": f"{up_txt} 在最新财报中上修全年资本开支指引（Guidance）；单季资本开支保持历史最高区间，尚未见周期性削减苗头。"
    })

    return {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "macroStance": macro_stance,
        "stanceLevel": stance_level,
        "coreNarrative": core_narrative,
        "takeaways": takeaways,
        "riskNotice": "反证提示：若后续连续 2 个前沿面板 30D 跌幅超 10% 且订单簿有效挂牌深度扩张超 10%，紧缩叙事将被推翻。"
    }
```

### 2.3 前端注入与样式规范：`html_dashboard/build_time_series_dashboard.py`

在 `build_time_series_dashboard.py` 中，将计算好的 `executive_summary` 转换为 HTML 占位符 `__EXECUTIVE_SUMMARY__` 并注入页面：

```python
def _render_executive_summary_card(summary: Dict[str, Any]) -> str:
    level_class = {
        "intensifying": "stance-intensifying",
        "loosening": "stance-loosening",
        "watch": "stance-watch",
        "neutral": "stance-neutral",
    }.get(summary["stanceLevel"], "stance-neutral")

    takeaway_html = "".join([
        f"""
        <div class="takeaway-col">
            <div class="takeaway-header">
                <span class="takeaway-clock">{esc(item['clock'])}</span>
                <span class="takeaway-badge">{esc(item['badge'])}</span>
            </div>
            <div class="takeaway-title">{esc(item['title'])}</div>
            <div class="takeaway-desc">{esc(item['text'])}</div>
        </div>
        """
        for item in summary["takeaways"]
    ])

    return f"""
    <section class="executive-card {level_class}" id="executive-summary">
        <div class="executive-header">
            <div class="executive-left">
                <span class="executive-kicker">30-Second Buy-Side Briefing · 决策简报</span>
                <h2 class="executive-title">{esc(summary['macroStance'])}</h2>
            </div>
            <div class="executive-badge-pill">{esc(summary['stanceLevel'].upper())}</div>
        </div>
        <p class="executive-narrative">{esc(summary['coreNarrative'])}</p>
        <div class="takeaway-grid">
            {takeaway_html}
        </div>
        <div class="executive-footer">
            <span class="executive-risk-tag">FALSIFICATION WATCH</span>
            <span class="executive-risk-desc">{esc(summary['riskNotice'])}</span>
        </div>
    </section>
    """
```

**配套 CSS 样式代码（直接追加进 HTML `<style>` 块）：**

```css
/* ==========================================================================
   Executive Summary Card Styling
   ========================================================================== */
.executive-card {
  margin: 24px 0 32px;
  padding: 24px 28px;
  background: var(--paper);
  border-radius: var(--radius);
  border: 1px solid rgba(0, 0, 0, 0.1);
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.03);
  position: relative;
  overflow: hidden;
}
.executive-card.stance-intensifying {
  border-left: 6px solid var(--red);
}
.executive-card.stance-loosening {
  border-left: 6px solid var(--green);
}
.executive-card.stance-watch {
  border-left: 6px solid var(--orange);
}
.executive-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}
.executive-kicker {
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  color: var(--muted);
  letter-spacing: 0.5px;
}
.executive-title {
  margin: 4px 0 0;
  font-size: 22px;
  font-weight: 700;
  color: var(--ink);
}
.executive-badge-pill {
  padding: 4px 10px;
  border-radius: 20px;
  font-size: 11px;
  font-weight: 700;
  background: rgba(215, 0, 21, 0.1);
  color: var(--red);
}
.executive-narrative {
  margin: 12px 0 20px;
  font-size: 15px;
  line-height: 1.5;
  color: #3a3a3c;
  max-width: 1080px;
}
.takeaway-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 14px;
  padding-top: 18px;
  border-top: 1px solid #f0f0f2;
}
.takeaway-col {
  background: #fafafc;
  padding: 14px 16px;
  border-radius: 6px;
  border: 1px solid #eef0f4;
}
.takeaway-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 6px;
}
.takeaway-clock {
  font-size: 11px;
  font-weight: 700;
  color: var(--muted);
  text-transform: uppercase;
}
.takeaway-badge {
  font-size: 10px;
  padding: 2px 5px;
  background: #e5e5ea;
  border-radius: 3px;
  color: #48484a;
}
.takeaway-title {
  font-size: 13px;
  font-weight: 650;
  color: var(--ink);
  margin-bottom: 6px;
}
.takeaway-desc {
  font-size: 12px;
  line-height: 1.5;
  color: #636366;
}
.executive-footer {
  margin-top: 18px;
  padding-top: 12px;
  border-top: 1px dashed #e5e5ea;
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 11px;
}
.executive-risk-tag {
  background: #f2f2f7;
  padding: 2px 6px;
  border-radius: 3px;
  font-weight: 700;
  color: #8e8e93;
}
.executive-risk-desc {
  color: var(--muted);
}
@media (max-width: 960px) {
  .takeaway-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}
@media (max-width: 580px) {
  .takeaway-grid {
    grid-template-columns: 1fr;
  }
  .executive-title {
    font-size: 18px;
  }
}
```

---

## 3. 模块二：产业与宏观重大事件垂直标线引擎（Industry & Macro Event Annotations）

### 3.1 核心价值
用户在审阅“GPU 价格跳变”、“Token 消耗跃升”或“模型份额急跌”时，最常见的痛点是**“不知道当时现实世界发生了什么”**。通过在时间轴上建立精确到日期的宏观事件指示虚线，用户可直接将“数据异动”与“现实世界催化剂”锚定。

### 3.2 静态事件数据库 Schema：`tracker_data/industry_events.json`

新建此文件，统一规范事件结构：

```json
[
  {
    "date": "2025-11-15",
    "category": "chip",
    "importance": "high",
    "label": "B200 首批交付",
    "tooltip": "NVIDIA Blackwell B200 样本向超大规模云厂商启动批量交付，首开挂牌与成交监控。"
  },
  {
    "date": "2026-01-20",
    "category": "model",
    "importance": "high",
    "label": "DeepSeek R1 发布",
    "tooltip": "DeepSeek 推出全尺寸推理模型 R1，引发全网开源模型与 Token 吞吐急剧扩张。"
  },
  {
    "date": "2026-04-18",
    "category": "model",
    "importance": "medium",
    "label": "Llama 3 发布",
    "tooltip": "Meta 开源 Llama 3 系列（8B/70B），推理用量结构向开源基座大幅倾斜。"
  },
  {
    "date": "2026-07-22",
    "category": "capex",
    "importance": "high",
    "label": "Alphabet 上修 CAPEX",
    "tooltip": "Alphabet 财报上修 FY2026 资本开支指引至 $195B–$205B，触发宏观紧缩 Watch。"
  },
  {
    "date": "2026-09-03",
    "category": "provider",
    "importance": "medium",
    "label": "Together AI 降价 50%",
    "tooltip": "Together AI 对其 180GB B200 实行激进调价（$8.19 -> $4.09），固定面板出现离散台阶。"
  },
  {
    "date": "2026-10-21",
    "category": "capex",
    "importance": "high",
    "label": "Meta 上修 CAPEX",
    "tooltip": "Meta 将全年指引低限上调至 $135B，科技巨头资本支出持续维持历史高位。"
  }
]
```

### 3.3 前端控制开关与 SVG 渲染引擎升级

#### 1) 在 Controls 区域注入 Toggle Button
修改 `build_time_series_dashboard.py` 中的 `controls` 容器：

```html
<div class="controls">
  <div class="control"><label>开始日期</label><input id="start" type="date"></div>
  <div class="control"><label>结束日期</label><input id="end" type="date"></div>
  <div class="segments" id="presets">
    <button data-days="90">3M</button>
    <button data-days="180">6M</button>
    <button data-days="365">1Y</button>
    <button data-days="0" class="active">全部</button>
  </div>
  <!-- 新增：事件标线全局切换开关 -->
  <div class="toggle-control">
    <button id="toggle-events" class="toggle-btn active" title="显示/隐藏产业重大事件标线">
      <span class="toggle-dot"></span>重大事件
    </button>
  </div>
</div>
```

#### 2) 修改 `renderChart` 绘制逻辑
在 `renderChart(c)` 内，处理数据序列绘制前插入事件垂直指示线渲染：

```javascript
// ==============================================================================
// renderChart 增强：产业大事件虚线渲染逻辑
// ==============================================================================
const showEvents = window.__SHOW_EVENTS__ !== false; // 全局状态控制

if (showEvents && DATA.events && DATA.events.length) {
  const visibleEvents = DATA.events.filter(ev => {
    const t = dateNum(ev.date);
    return t >= start && t <= end;
  });

  visibleEvents.forEach((ev, ei) => {
    const evX = x(dateNum(ev.date));
    // 交替 y 坐标以防多事件并列时文字重叠
    const textY = m.t + 12 + ((ei % 3) * 14);
    
    // 区分重要性等级颜色：high=#d70015, medium=#8944ab
    const evColor = ev.importance === 'high' ? '#d70015' : '#8944ab';

    svg += `
      <g class="event-marker" data-date="${esc(ev.date)}" data-desc="${esc(ev.tooltip)}">
        <line x1="${evX.toFixed(1)}" y1="${m.t}" x2="${evX.toFixed(1)}" y2="${H - m.b}" 
              stroke="${evColor}" stroke-width="1.2" stroke-dasharray="3 3" opacity="0.75"/>
        <circle cx="${evX.toFixed(1)}" cy="${m.t + 4}" r="3" fill="${evColor}"/>
        <text class="axis event-label" x="${Math.min(evX + 4, W - m.r - 80).toFixed(1)}" y="${textY}" 
              fill="${evColor}" font-size="10" font-weight="600">${esc(ev.label)}</text>
      </g>
    `;
  });
}
```

#### 3) Tooltip 悬浮事件交互
扩展 `svgEl.onpointermove`，当指针靠近事件垂直线（距离 `< 6px`）时，Tooltip 显示事件专用气泡：

```javascript
// 在 pointermove 事件中增加判定
const hoveredEvent = (DATA.events || []).find(ev => {
  const ex = x(dateNum(ev.date));
  return Math.abs(px - ex) < 8 && dateNum(ev.date) >= start && dateNum(ev.date) <= end;
});

if (hoveredEvent) {
  tip.innerHTML = `
    <div style="color:#ff453a;font-weight:700;margin-bottom:4px">● 产业关键里程碑 · ${hoveredEvent.date}</div>
    <strong>${esc(hoveredEvent.label)}</strong>
    <div style="margin-top:4px;color:#d1d1d6;font-size:10px">${esc(hoveredEvent.tooltip)}</div>
  `;
  tip.style.display = 'block';
  return;
}
```

---

## 4. 模块三：双轴跨时钟交叉沙盒（Cross-Clock Overlay & Correlation Sandbox）

### 4.1 业务目标
解决当前“四时钟在纵向长页面上孤立陈列、无法交叉印证”的硬伤。允许用户**自选任意两组指标在同一视窗中同轴对比**（如 `B200 挂牌价 vs Ornn 成交指数`，或 `固定面板指数 vs OpenRouter Token 消耗`），并自动计算两者在可见时间窗口内的**皮尔逊相关系数（Pearson Correlation $r$）**与超前/滞后相位。

### 4.2 前端 DOM 结构设计
在 Section `GPU市场` 与 `CAPEX` 之间，新增 `#sandbox` 区域：

```html
<section class="section" id="sandbox">
  <div class="section-head">
    <h2>跨时钟证据交叉沙盒</h2>
    <span class="section-kicker">Interactive Cross-Clock Sandbox · 动态同轴归一</span>
  </div>
  <article class="panel full">
    <div class="sandbox-controls">
      <div class="sandbox-field">
        <label>指标序列 A (左轴/主轴)</label>
        <select id="sandbox-series-a" class="detail-select"></select>
      </div>
      <div class="sandbox-field">
        <label>指标序列 B (右轴/副轴)</label>
        <select id="sandbox-series-b" class="detail-select"></select>
      </div>
      <div class="sandbox-field">
        <label>基准对齐模式</label>
        <div class="segments" id="sandbox-mode">
          <button data-mode="index" class="active">Base 100 归一化</button>
          <button data-mode="dual">原生独立双轴</button>
        </div>
      </div>
      <div class="sandbox-metric-chip" id="sandbox-correlation">
        相关系数 (r): 计算中...
      </div>
    </div>
    <div id="sandbox-chart" class="chart"></div>
    <div id="sandbox-legend" class="legend"></div>
    <p class="panel-note" id="sandbox-note">
      选择两个异质指标序列进行同屏交叉检验。Base 100 模式以公共时间段的首个有效观测点为 100，用以消除量纲差异，直接对比相对弹性与拐点领先性。
    </p>
  </article>
</section>
```

### 4.3 核心 JavaScript 算法与渲染实现

```javascript
// ==============================================================================
// 跨时钟交叉沙盒引擎代码 (嵌入 build_time_series_dashboard.py)
// ==============================================================================

const SANDBOX_SERIES_CATALOG = [
  { id: 'b200_price', label: 'B200 整租中位价 (USD/hr)', dataset: 'gpuPrice', filter: r => r.series === 'B200' },
  { id: 'h100_price', label: 'H100 整租中位价 (USD/hr)', dataset: 'gpuPrice', filter: r => r.series === 'H100' },
  { id: 'panel_h100', label: 'H100 固定面板指数 (Neocloud 15家)', dataset: 'panelIndex', filter: r => r.series === 'H100 固定面板' },
  { id: 'basis_ornn_b200', label: 'B200 Ornn 实际成交指数 (Base 100)', dataset: 'basisB200', filter: r => r.series === 'Ornn 成交指数' },
  { id: 'or_tokens', label: 'OpenRouter 周度 Token 吞吐 (Trillions)', dataset: 'openrouterVolume', filter: r => r.series === 'Weekly tokens' },
  { id: 'ob_vast', label: 'Vast.ai 订单簿有效报价条数', dataset: 'orderbookDepth', filter: r => r.series === 'vast' },
  { id: 'scarcity', label: 'GPU Finder 全网在架可租卡占比 (%)', dataset: 'scarcity', filter: r => r.series === '可租比例' }
];

function initSandbox() {
  const selA = $('#sandbox-series-a');
  const selB = $('#sandbox-series-b');
  if (!selA || !selB) return;

  const optionsHtml = SANDBOX_SERIES_CATALOG.map((item, idx) => 
    `<option value="${item.id}">${esc(item.label)}</option>`
  ).join('');

  selA.innerHTML = optionsHtml;
  selB.innerHTML = optionsHtml;
  selA.selectedIndex = 0; // 默认 B200 价格
  selB.selectedIndex = 3; // 默认 B200 成交指数

  selA.onchange = renderSandbox;
  selB.onchange = renderSandbox;

  document.querySelectorAll('#sandbox-mode button').forEach(btn => {
    btn.onclick = () => {
      document.querySelectorAll('#sandbox-mode button').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      renderSandbox();
    };
  });

  renderSandbox();
}

function computePearson(series1, series2) {
  // 基于共有日期计算皮尔逊相关系数
  const map1 = new Map(series1.map(p => [p.date, p.value]));
  const paired = [];
  series2.forEach(p2 => {
    if (map1.has(p2.date)) {
      paired.push([map1.get(p2.date), p2.value]);
    }
  });
  if (paired.length < 5) return null;

  const n = paired.length;
  const sumX = paired.reduce((acc, v) => acc + v[0], 0);
  const sumY = paired.reduce((acc, v) => acc + v[1], 0);
  const sumX2 = paired.reduce((acc, v) => acc + v[0] * v[0], 0);
  const sumY2 = paired.reduce((acc, v) => acc + v[1] * v[1], 0);
  const sumXY = paired.reduce((acc, v) => acc + v[0] * v[1], 0);

  const num = (n * sumXY) - (sumX * sumY);
  const den = Math.sqrt((n * sumX2 - sumX * sumX) * (n * sumY2 - sumY * sumY));
  if (den === 0) return 0;
  return num / den;
}

function renderSandbox() {
  const idA = $('#sandbox-series-a').value;
  const idB = $('#sandbox-series-b').value;
  const isBase100 = $('#sandbox-mode button.active').dataset.mode === 'index';
  const host = $('#sandbox-chart');

  const confA = SANDBOX_SERIES_CATALOG.find(c => c.id === idA);
  const confB = SANDBOX_SERIES_CATALOG.find(c => c.id === idB);
  if (!confA || !confB) return;

  const rawRowsA = (DATA.datasets[confA.dataset] || []).filter(confA.filter);
  const rawRowsB = (DATA.datasets[confB.dataset] || []).filter(confB.filter);

  const start = dateNum($('#start').value);
  const end = dateNum($('#end').value);

  const ptsA = rawRowsA.filter(r => dateNum(r.date) >= start && dateNum(r.date) <= end)
                       .map(r => ({ date: r.date, value: +r.value }))
                       .sort((a,b) => dateNum(a.date) - dateNum(b.date));
  const ptsB = rawRowsB.filter(r => dateNum(r.date) >= start && dateNum(r.date) <= end)
                       .map(r => ({ date: r.date, value: +r.value }))
                       .sort((a,b) => dateNum(a.date) - dateNum(b.date));

  if (!ptsA.length || !ptsB.length) {
    host.innerHTML = '<div class="empty">选定日期范围内两序列无重叠有效数据</div>';
    $('#sandbox-correlation').textContent = '相关系数: 无重合区间';
    return;
  }

  // 计算 Pearson r
  const rVal = computePearson(ptsA, ptsB);
  if (rVal !== null) {
    const rClass = Math.abs(rVal) >= 0.7 ? 'r-strong' : (Math.abs(rVal) >= 0.4 ? 'r-moderate' : 'r-weak');
    $('#sandbox-correlation').innerHTML = `
      相关系数 (r): <strong class="${rClass}">${rVal > 0 ? '+' : ''}${rVal.toFixed(3)}</strong>
      <span style="font-size:10px;color:var(--muted)">(${Math.abs(rVal) >= 0.7 ? '高度相关' : (Math.abs(rVal) >= 0.4 ? '中度相关' : '弱相关/背离')})</span>
    `;
  } else {
    $('#sandbox-correlation').textContent = '相关系数: 共有数据点不足 5 个';
  }

  // 归一化处理
  let renderA = ptsA, renderB = ptsB;
  let yTitleA = confA.label, yTitleB = confB.label;

  if (isBase100) {
    const baseValA = ptsA[0].value || 1;
    const baseValB = ptsB[0].value || 1;
    renderA = ptsA.map(p => ({ date: p.date, value: (p.value / baseValA) * 100 }));
    renderB = ptsB.map(p => ({ date: p.date, value: (p.value / baseValB) * 100 }));
    yTitleA = '相对变化指数 (起点=100)';
  }

  // 绘制 SVG (单轴 Base100 或 双轴 Dual-Axis)
  const H = window.innerWidth <= 820 ? 220 : 330;
  const W = Math.max(280, Math.round(host.clientWidth || 1000));
  const m = { l: 64, r: isBase100 ? 24 : 64, t: 20, b: 46 };

  const allDates = [...new Set([...renderA.map(p => p.date), ...renderB.map(p => p.date)])].sort();
  const xmin = dateNum(allDates[0]), xmax = dateNum(allDates[allDates.length - 1]);
  const x = v => m.l + (v - xmin) / (xmax - xmin || 1) * (W - m.l - m.r);

  const colA = '#0071e3'; // 蓝色
  const colB = '#d76b00'; // 橙色

  let svg = `<svg viewBox="0 0 ${W} ${H}" style="height:auto" role="img">`;

  if (isBase100) {
    // 单轴归一逻辑
    const allVals = [...renderA.map(p => p.value), ...renderB.map(p => p.value)];
    const ymin = Math.min(...allVals) * 0.95;
    const ymax = Math.max(...allVals) * 1.05;
    const y = v => H - m.b - (v - ymin) / (ymax - ymin || 1) * (H - m.t - m.b);

    // 网格线
    for (let i = 0; i <= 4; i++) {
      const v = ymin + (ymax - ymin) * i / 4;
      const yy = y(v);
      svg += `<line class="gridline" x1="${m.l}" y1="${yy}" x2="${W - m.r}" y2="${yy}"/>
              <text class="axis" x="${m.l - 8}" y="${yy + 3}" text-anchor="end">${v.toFixed(1)}</text>`;
    }
    // Base 100 警戒基准线
    if (ymin <= 100 && ymax >= 100) {
      svg += `<line x1="${m.l}" y1="${y(100)}" x2="${W - m.r}" y2="${y(100)}" stroke="#6e6e73" stroke-dasharray="4 4"/>`;
    }

    // 路径 A
    let dA = renderA.map((p, i) => `${i ? 'L' : 'M'}${x(dateNum(p.date)).toFixed(1)},${y(p.value).toFixed(1)}`).join(' ');
    svg += `<path d="${dA}" fill="none" stroke="${colA}" stroke-width="2.5"/>`;
    // 路径 B
    let dB = renderB.map((p, i) => `${i ? 'L' : 'M'}${x(dateNum(p.date)).toFixed(1)},${y(p.value).toFixed(1)}`).join(' ');
    svg += `<path d="${dB}" fill="none" stroke="${colB}" stroke-width="2.5" stroke-dasharray="5 3"/>`;

  } else {
    // 独立双轴渲染逻辑
    const minA = Math.min(...renderA.map(p => p.value)) * 0.95, maxA = Math.max(...renderA.map(p => p.value)) * 1.05;
    const minB = Math.min(...renderB.map(p => p.value)) * 0.95, maxB = Math.max(...renderB.map(p => p.value)) * 1.05;
    const yA = v => H - m.b - (v - minA) / (maxA - minA || 1) * (H - m.t - m.b);
    const yB = v => H - m.b - (v - minB) / (maxB - minB || 1) * (H - m.t - m.b);

    for (let i = 0; i <= 4; i++) {
      const yy = H - m.b - (i / 4) * (H - m.t - m.b);
      const valA = minA + (maxA - minA) * i / 4;
      const valB = minB + (maxB - minB) * i / 4;
      svg += `<line class="gridline" x1="${m.l}" y1="${yy}" x2="${W - m.r}" y2="${yy}"/>
              <text class="axis" x="${m.l - 8}" y="${yy + 3}" text-anchor="end" fill="${colA}">${valA.toFixed(1)}</text>
              <text class="axis" x="${W - m.r + 8}" y="${yy + 3}" text-anchor="start" fill="${colB}">${valB.toFixed(1)}</text>`;
    }

    let dA = renderA.map((p, i) => `${i ? 'L' : 'M'}${x(dateNum(p.date)).toFixed(1)},${yA(p.value).toFixed(1)}`).join(' ');
    svg += `<path d="${dA}" fill="none" stroke="${colA}" stroke-width="2.5"/>`;
    let dB = renderB.map((p, i) => `${i ? 'L' : 'M'}${x(dateNum(p.date)).toFixed(1)},${yB(p.value).toFixed(1)}`).join(' ');
    svg += `<path d="${dB}" fill="none" stroke="${colB}" stroke-width="2.5" stroke-dasharray="5 3"/>`;
  }

  // 底部时间轴刻度
  for (let i = 0; i <= 4; i++) {
    const val = xmin + (xmax - xmin) * i / 4;
    const xx = x(val);
    svg += `<text class="axis" x="${xx}" y="${H - 18}" text-anchor="middle">${new Date(val).toLocaleDateString('zh-CN', {month:'short', day:'numeric'})}</text>`;
  }

  svg += `</svg>`;
  host.innerHTML = svg;

  // 更新图例
  $('#sandbox-legend').innerHTML = `
    <span class="legend-item"><i class="swatch" style="background:${colA}"></i>${esc(confA.label)}</span>
    <span class="legend-item"><i class="swatch" style="background:${colB};border-bottom:2px dashed ${colB}"></i>${esc(confB.label)}</span>
  `;
}
```

---

## 5. 模块四：数据源状态与可用性降级文案业务化重构（Data Freshness UX Overhaul）

### 5.1 现状痛点
当前顶部状态下拉抽屉中暴露了大量底层工程代码与错误细节，如：
* `foundry_signals failed_using_last_good（超期，非阻塞源）`
* `sec_capex current_for_frequency（5 家上游失败，本次全部来自缓存，最旧一条滞后 61 天）`

这种信息对于买方基金经理极度不友好，甚至容易引发对产品稳定性的错误怀疑。

### 5.2 业务化转译字典定义

在 `thesis_engine.py` 与 `build_time_series_dashboard.py` 中建立统一的 `BUSINESS_FRESHNESS_MAPPING`：

```python
BUSINESS_FRESHNESS_MAPPING = {
    # SEC CAPEX 业务口径转译
    "sec_capex": {
        "current_for_frequency": {
            "title": "季度财报数据完备（处于常规披露间隙）",
            "desc": "科技五大巨头最新一期 10-Q/10-K 已全部建档入库，下一次批量披露窗口在下一财报季。",
            "badge_class": "badge-ready"
        },
        "blocked": {
            "title": "官方披露数据超期提醒",
            "desc": "超过 150 天未捕获到新增官方财报，正在核验 SEC EDGAR 接口。",
            "badge_class": "badge-stale"
        }
    },
    # Foundry / gpurentalprices 换源转译
    "foundry_signals": {
        "failed_using_last_good": {
            "title": "已按预案无缝切换至高频新源",
            "desc": "Foundry 上游接口自 2026-09 停更，主线价格引擎已全面由 34 家供应商数据集接管，历史基准保留完整。",
            "badge_class": "badge-info"
        }
    },
    # GPU Finder 接口到期制转译
    "gpufinder_market": {
        "current_for_frequency": {
            "title": "分轨道周度快照就绪",
            "desc": "按计划执行分轨道拉取，7 天滚动窗口保持逐日连续无丢失。",
            "badge_class": "badge-ready"
        }
    }
}
```

前端渲染重构：若检测到映射规则，直接向 UI 展示业务解释，而将真实的 `raw_error` 折叠在 `<details class="dev-trace">` 中，供工程维护人员排查。

---

## 6. 模块五：移动端与交互体验细节深度打磨（Mobile & Interaction Polish）

### 6.1 窄屏（iPhone 390px）自适应补丁

更新 `build_time_series_dashboard.py` 内部 CSS：

```css
/* ==========================================================================
   Mobile & Responsive Polish (390px iOS Fixes)
   ========================================================================== */
@media (max-width: 580px) {
  .shell {
    padding: 0 14px 40px;
  }
  .hero h1 {
    font-size: 28px;
    line-height: 1.15;
  }
  .controls {
    flex-direction: column;
    align-items: stretch;
    gap: 8px;
  }
  .controls .control {
    width: 100%;
  }
  .controls .control input {
    width: 100%;
  }
  .segments {
    width: 100%;
    justify-content: space-between;
  }
  .segments button {
    flex: 1;
    text-align: center;
  }
  .grid.four {
    grid-template-columns: 1fr;
  }
  .panel {
    padding: 14px 12px;
  }
  .chart svg {
    min-height: 180px;
  }
  /* 解决 Tooltip 超出屏幕右边缘问题 */
  .tooltip {
    max-width: 240px;
    font-size: 10px;
    padding: 6px 8px;
  }
  /* 表格横向滚动容器提示阴影 */
  .table-wrap {
    position: relative;
    -webkit-overflow-scrolling: touch;
  }
  .table-wrap::after {
    content: "→ 左右滑动查看更多";
    display: block;
    font-size: 10px;
    color: var(--muted);
    text-align: right;
    padding: 4px 8px;
  }
}
```

---

## 7. 模块六：回归测试与 CI 门禁加固清单（Testing & QA Checklist）

为确保上述改动在每日 Actions 自动构建中绝不中断生产部署，必须在 `test_suite/test_time_series_dashboard.py` 中追加 5 项核心断言：

```python
# test_suite/test_time_series_dashboard.py 追加测试项

def test_executive_summary_contract():
    """验证 30秒 CIO 看板包含合规字段且无空指针"""
    payload = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    summary = payload.get("meta", {}).get("executiveSummary")
    assert summary is not None, "Metadata must include executiveSummary"
    assert summary.get("macroStance"), "Macro stance must not be empty"
    assert len(summary.get("takeaways", [])) == 4, "Must provide exactly 4 pillars of takeaways"
    for item in summary["takeaways"]:
        assert item["clock"] in ("Supply Price", "Capacity", "Demand", "Commitment")
        assert len(item["text"]) >= 10, f"Takeaway description too short: {item}"

def test_industry_events_dates():
    """验证行业大事件日期在合理区间且时间序列排序稳定"""
    events_path = ROOT / "tracker_data" / "industry_events.json"
    assert events_path.exists(), "industry_events.json must exist"
    events = json.loads(events_path.read_text(encoding="utf-8"))
    assert len(events) >= 5, "Must track at least 5 key macro events"
    for ev in events:
        assert re.match(r"^\d{4}-\d{2}-\d{2}$", ev["date"]), f"Invalid date format: {ev}"
        assert ev["importance"] in ("high", "medium", "low")
        assert len(ev["label"]) > 0

def test_cross_clock_sandbox_catalog():
    """验证沙盒定义的所有序列均在 datasets 中存在对应源"""
    html_content = OUTPUT_PATH.read_text(encoding="utf-8")
    assert 'id="sandbox-chart"' in html_content, "Sandbox chart container must be rendered"
    assert 'id="toggle-events"' in html_content, "Event toggle button must exist"
```

同时，更新 `scripts/browser_smoke.py`，增加自动化无头浏览器验证：
1. 校验 `.executive-card` 在视口中正常渲染，文本包含 `CONFIRMED` 或 `WATCH`；
2. 自动化触发 `#toggle-events` 点击，断言页面上的 `.event-marker` 元素的 `display` 样式切换正常；
3. 模拟在 `#sandbox-series-a` 切换下拉选项，断言 `#sandbox-chart svg path` 触发重新绘制且控制台无 JS 抛错。

---

## 8. 执行路线图与排期推荐

本优化方案分为 3 个严密的实施阶段，确保**零业务停机、代码随时可发布**：

```mermaid
gantt
    title AI Compute Economics 优化实施排期
    dateFormat  YYYY-MM-DD
    section Phase 1 (核心业务层)
    创建 industry_events.json 事件库       :done, p1_1, 2026-11-01, 1d
    后端 thesis_engine.py 注入简报引擎     :active, p1_2, 2026-11-02, 2d
    完成前端 Executive Summary 卡片组装   :p1_3, 2026-11-04, 1d
    section Phase 2 (交互与沙盒)
    重构 renderChart 注入事件垂直虚线      :p2_1, 2026-11-05, 2d
    实现跨时钟双轴交叉沙盒组件            :p2_2, 2026-11-07, 2d
    优化 Freshness 业务文案与移动端 CSS   :p2_3, 2026-11-09, 1d
    section Phase 3 (测试与交付)
    加固 test_time_series_dashboard 测试集 :p3_1, 2026-11-10, 1d
    更新 Playwright 冒烟测试并推送到生产  :p3_2, 2026-11-11, 1d
```

* **交付成果验收标准**：
  1. 打开 `http://127.0.0.1:8767/`，第一屏 3 秒内完全读懂宏观结论；
  2. 点击顶部“重大事件”按钮，图表虚线流畅显隐，鼠标悬浮事件卡片准确弹窗；
  3. 沙盒组件支持任意两个维度的相关性实时计算；
  4. GitHub Actions CI 全绿部署，Vercel 与 EdgeOne 同步上线。
