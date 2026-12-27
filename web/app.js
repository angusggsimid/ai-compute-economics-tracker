/* AI Compute Economics Monitor v4 — Unified Application Controller */
(function () {
  'use strict';

  const C = window.MonitorCharts;
  const STATE = {
    viewMode: 'story',
    windowDays: 365,
    showEvents: true,
    // Line A
    a1Metric: 'yoy3m',
    a2Unit: 'h100e',
    a3Mode: 'cumulative',
    a3View: 'pipeline',
    a4Tab: 'inventory',
    a5Mode: 'quarter',
    // Line B
    b1Gpu: 'H100',
    b1Mode: 'on-demand',
    b1View: 'trend',
    b1ShowHistory: false,
    b1CompareSub: 'prices',
    b1PaybackUtil: 70,
    b2View: 'basis',
    b2Gpu: 'H100',
    b2Unit: 'base100',
    b3View: 'avail',
    b4aMode: 'stacked',
    b4bMetric: 'econFcfMarginPct',
    b4bIncludeOrcl: false,
    b4DaLife: '5',
    b4DaPath: 'guidance_plateau',
    b4DaGroup: 'big5',
    b6RightTab: 'debt',
    // Line C
    c1View: 'scissors',
    c1Window: '6M*',
    c1Scale: 'log',
    c2Util: 60,
    c2Hw: 'b300',
    c2PoolMode: 'elastic',
    c2ShowGb300: false,
    c2View: 'table',
    c3View: 'corridor',
    c3BarbellSub: 'bars',
    c3WfWeight: 'volume',
    c3WfWindow: '52W',
    c4aView: 'revisions',
    selectedModel: '',
    c4bFilter: 'all',
    // Sandbox & Drawer
    sandboxPreset: 'scissors',
    sandboxScale: 'linear',
    sandboxSelected: ['line_b:ornn_b200', 'line_c:us3_otpi', 'line_c:openrouter_vol'],
    coverageTab: 'indicators',
  };

  const DEFAULT_STATE_SNAPSHOT = {
    viewMode: 'story',
    windowDays: 365,
    a3View: 'pipeline',
    a4Tab: 'inventory',
    b1Gpu: 'H100',
    b1Mode: 'on-demand',
    b1View: 'trend',
    b1ShowHistory: false,
    b4bMetric: 'econFcfMarginPct',
    b4bIncludeOrcl: false,
    b4DaLife: '5',
    b4DaPath: 'guidance_plateau',
    b4DaGroup: 'big5',
    b6RightTab: 'debt',
    c1View: 'scissors',
    c2Hw: 'b300',
    c2Util: 60,
    c2PoolMode: 'elastic',
    c3WfWeight: 'volume',
    c3WfWindow: '52W',
    c4bFilter: 'all',
    sandboxScale: 'linear',
  };

  const SANDBOX_PRESETS = {
    scissors: ['line_b:ornn_b200', 'line_c:us3_otpi', 'line_c:openrouter_vol'],
    supply_rent: ['line_a:taiwan_3m_yoy', 'gpu:B200', 'gpu:H100'],
    gpu_gen: ['gpu:B300', 'gpu:B200', 'gpu:H200', 'gpu:H100', 'gpu:A100'],
  };

  let STORE = null;

  function esc(v) {
    return String(v == null ? '' : v)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function fmt(v, d = 2, prefix = '', suffix = '') {
    if (v == null || Number.isNaN(Number(v))) return '—';
    return `${prefix}${Number(v).toFixed(d)}${suffix}`;
  }

  function fmtSigned(v, d = 1, suffix = '%') {
    if (v == null || Number.isNaN(Number(v))) return '—';
    const n = Number(v);
    return `${n >= 0 ? '+' : ''}${n.toFixed(d)}${suffix}`;
  }

  function fmtPrice(v) {
    if (v == null || Number.isNaN(Number(v))) return '—';
    const n = Number(v);
    if (n === 0) return '$0';
    if (n < 0.01) return `$${n.toFixed(3)}`;
    if (n < 1) return `$${n.toFixed(2)}`;
    return `$${n.toFixed(2)}`;
  }

  function signClass(v) {
    if (v == null || Number.isNaN(Number(v))) return '';
    return Number(v) > 0 ? 'pos' : (Number(v) < 0 ? 'neg' : '');
  }

  function gmPillHtml(val, extraText) {
    if (val == null || Number.isNaN(Number(val))) return '<span class="gm-pill na">—</span>';
    const n = Number(val);
    const cls = n >= 50 ? 'high' : (n >= 0 ? 'mid' : 'low');
    return `<span class="gm-pill ${cls}">${n >= 0 ? '+' : ''}${n.toFixed(1)}%${extraText ? ' ' + esc(extraText) : ''}</span>`;
  }

  function isEnLang() {
    return Boolean(window.MonitorI18n && window.MonitorI18n.getLang() === 'en');
  }

  function v5Charts() {
    return window.Charts || window.MonitorCharts || {};
  }

  function evTierBadgeHtml(tier, isEn) {
    const t = String(tier || '').toLowerCase();
    if (t === 'full' || t === 'measured') {
      return `<span class="ev-badge ev-measured">${isEn ? 'Measured' : '实测'}</span>`;
    }
    if (t === 'partial' || t.includes('partial')) {
      return `<span class="ev-badge ev-partial">${isEn ? 'Partial' : '部分覆盖'}</span>`;
    }
    if (t === 'manual') {
      return `<span class="ev-badge ev-manual">${isEn ? 'Manual' : '人工核验'}</span>`;
    }
    return `<span class="ev-badge ev-estimated">${isEn ? 'Proxy' : '推算'}</span>`;
  }

  function cutoffDateStr(maxDateStr) {
    if (!STATE.windowDays || STATE.windowDays <= 0) return '';
    const base = maxDateStr ? new Date(`${maxDateStr}T00:00:00Z`) : new Date();
    if (Number.isNaN(base.getTime())) return '';
    base.setUTCDate(base.getUTCDate() - STATE.windowDays);
    return base.toISOString().slice(0, 10);
  }

  function filterByWindow(rows, dateKey = 'date') {
    if (!rows || !rows.length) return [];
    const cut = cutoffDateStr(STORE && STORE.summary && STORE.summary.meta && STORE.summary.meta.maxDate);
    if (!cut) return rows;
    return rows.filter(r => {
      const d = String(r[dateKey] || '');
      const norm = d.length === 7 ? `${d}-01` : d;
      return !norm || norm >= cut;
    });
  }

  function activeEvents(line) {
    if (!STATE.showEvents) return [];
    const evs = (STORE && STORE.summary && STORE.summary.events) || [];
    if (line === 'A') return evs.filter(e => e.category === 'capex');
    if (line === 'C') return evs.filter(e => e.category === 'capex' || e.category === 'model');
    return evs;
  }

  const STANCE_RULE_TIPS = {
    'PEAK-TIGHT': '判定规则：台系四环节近3月营收同比 ≥20%、SEC 库存积压红灯 0 家，但已出现晶圆/测试毛利齐降或硅-电错配缓解等约束转移信号。',
    'ACCELERATING': '判定规则：台系四环节近3月营收同比 ≥25% 且环比加速、库存红灯 0 家且毛利广度稳健。',
    'DECELERATING': '判定规则：台系四环节近3月营收同比 <20% 或 SEC 核心硬件厂商出现 ≥2 家库存积压红灯。',
    'OVERHEATED_TIGHT_WATCH_ROI': '判定规则：前沿卡有卡率偏紧（<55%）且单卡回本健康，但四大云厂资本开支/经营现金流 ≥85%（或存在下调指引），资金约束开始显现。',
    'HEALTHY_TIGHT_EXPANSION': '判定规则：算力租金与有卡率偏紧、回本 <28 个月，且四大云厂开支/经营现金流 <85% 无指引下调。',
    'CAPEX_COOLING': '判定规则：四大云厂资本开支指引净下调或单季开支环比转负，算力租金同步承压。',
    'INFRA_SQUEEZE_FLOOR_FORMING': '判定规则：90天算力实成交涨幅仍大幅快于 Token 成交价（剪刀差 >1.15x）且租卡外跑普遍亏损，但近90天基础模型调价净广度转正、用量持续扩张。',
    'VALUE_MIGRATION_TO_APP': '判定规则：90天 B200 算力实成交转跌（≤−5%）、美系三大闭源 Token 成交价止跌企稳（≥−5%）且 4 周调用量不萎缩，算力稀缺租金正式向模型与应用层转移。',
    'TOKEN_DEFLATION_SQUEEZE': '判定规则：美系三大闭源 Token 90天成交价大跌（≤−10%），且叠加算力/Token 剪刀差 ≥1.10×、租卡推理毛利承压或 API 净降价，利润大头仍滞留硬件与算力层。',
  };

  function stanceRuleTip(stance) {
    const code = String((stance && stance.state) || '').toUpperCase();
    return STANCE_RULE_TIPS[code] || (stance && stance.summary) || '基于该主线最新公开指标与量化门槛自动计算得出。';
  }

  function csvCell(v) {
    const s = v == null ? '' : String(v);
    return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  }

  // Exact 17-column reproducible CSV receipt generator (must stay in sync with scripts/reproduce_receipt.py)
  function _landscapeReceipt(card) {
    if (!card || !card.receipt) return null;
    const r = card.receipt;
    const header = ['card','iso_week','vintage','methodology_version','published_median','published_index','p25','p75','provider_count','provider','provider_id','usd_per_gpu_hour','date','source_url','quotes','included','excluded_by'].join(',');
    const common = [
      card.id,
      r.iso_week || r.isoWeek || '',
      r.vintage || '',
      r.methodology_version || r.methodologyVersion || '',
      r.published_median != null ? r.published_median : (r.median != null ? r.median : ''),
      r.published_index != null ? r.published_index : (r.index != null ? r.index : ''),
      r.p25 != null ? r.p25 : '',
      r.p75 != null ? r.p75 : '',
      r.provider_count != null ? r.provider_count : (r.providerCount != null ? r.providerCount : ''),
    ];
    const lines = [header];
    const included = r.included || r.providers || [];
    for (const row of included) {
      lines.push(common.concat([
        row.provider || '',
        row.provider_id || row.providerId || '',
        row.usd_per_gpu_hour != null ? row.usd_per_gpu_hour : (row.value != null ? row.value : ''),
        row.date || '',
        row.source_url || row.sourceUrl || '',
        row.quotes != null ? row.quotes : 1,
        'true',
        '',
      ]).map(csvCell).join(','));
    }
    const excluded = r.excluded || [];
    for (const row of excluded) {
      lines.push(common.concat([
        row.provider || '',
        row.provider_id || row.providerId || '',
        row.usd_per_gpu_hour != null ? row.usd_per_gpu_hour : (row.value != null ? row.value : ''),
        row.date || '',
        row.source_url || row.sourceUrl || '',
        row.quotes != null ? row.quotes : 1,
        'false',
        row.excluded_by || row.reason || '',
      ]).map(csvCell).join(','));
    }
    return {
      filename: `${String(card.id || 'gpu').replace(/\s+/g, '-')}-${r.iso_week || r.isoWeek || 'latest'}.csv`,
      csv: lines.join('\n') + '\n',
    };
  }

  function semanticTone(stance) {
    const st = String((stance && stance.state) || '').toUpperCase();
    if (['ACCELERATING', 'HEALTHY_TIGHT_EXPANSION', 'VALUE_MIGRATION_TO_APP'].includes(st)) return 'positive';
    if (['PEAK-TIGHT'].includes(st)) return 'tight';
    if (['OVERHEATED_TIGHT_WATCH_ROI', 'INFRA_SQUEEZE_FLOOR_FORMING', 'DIVERGING', 'CROSS_LAYER_DIVERGENCE'].includes(st)) return 'watch';
    if (['DECELERATING', 'CAPEX_COOLING', 'HEAVY_BURN_WEAK_RENT', 'TOKEN_DEFLATION_SQUEEZE', 'DEMAND_AIR_POCKET'].includes(st)) return 'danger';
    return 'neutral';
  }

  function anchorShort(anchor) {
    const m = String(anchor || '').match(/section-([a-z]\d[a-z]?)/i);
    return m ? `↓ ${m[1].toUpperCase()}` : '';
  }

  // ── Shared Tier 0: Unified 1-Line Conclusion + Single 4-Metric Strip (Zero Duplication) ─
  function renderTier0(stance, stanceElId, headBadgeElId) {
    const tone = semanticTone(stance);
    const badgeSlot = document.getElementById(headBadgeElId);
    if (badgeSlot && stance) {
      const stateLabel = stance.stateZh || stance.state || '—';
      const ruleTip = stanceRuleTip(stance);
      const bottleneckHtml = stance.activeBottleneckTag
        ? `<span class="stance-tag">瓶颈：${esc(stance.activeBottleneckTag.split('·')[0].trim())}</span>`
        : '';
      badgeSlot.innerHTML = `<span class="stance-state-pill tone-${tone}" data-tip="${esc(ruleTip)}">${esc(stateLabel)}</span>${bottleneckHtml}`;
    }

    const bar = document.getElementById(stanceElId);
    if (!bar || !stance) return;
    bar.className = `stance-bar tone-${tone}`;

    const amberInline = (stance.l1AllDipFlag && stance.l1AmberCallout)
      ? `<span class="stance-amber-inline" title="${esc(stance.l1AmberCallout)}">▲ 晶圆/测试 3 家毛利均微降</span>`
      : '';

    const pillars = stance.pillars || [];
    const kpis = stance.kpis || [];
    const count = Math.max(pillars.length, kpis.length);
    const cardsHtml = count ? `
      <div class="pillar-grid">
        ${Array.from({ length: count }).map((_, i) => {
          const p = pillars[i] || {};
          const k = kpis[i] || {};
          const label = k.label || p.title || `指标 ${i + 1}`;
          const val = k.value || p.headline || '—';
          const sub = k.sub || p.sub || '';
          const dotStatus = p.status || (k.amber ? 'watch' : 'tight');
          const target = p.targetAnchor || '';
          const jump = anchorShort(target);
          return `
            <button type="button" class="pillar-chip${k.amber ? ' amber-flag' : ''}" data-scroll-target="${esc(target)}" title="跳转至对应图表">
              <div class="pillar-top">
                <span class="pillar-top-left"><span class="pillar-dot st-${esc(dotStatus)}"></span>${esc(label)}</span>
                ${jump ? `<span class="pillar-jump">${esc(jump)}</span>` : ''}
              </div>
              <div class="pillar-val">${esc(val)}</div>
              ${sub ? `<div class="pillar-sub">${esc(sub)}</div>` : ''}
            </button>
          `;
        }).join('')}
      </div>
    ` : '';

    bar.innerHTML = `
      <div class="stance-top">
        <span class="stance-headline">${esc(stance.summary || '')}</span>
        ${amberInline}
      </div>
      ${cardsHtml}
    `;
  }

  // ── Layer 1: First-Principles Macro Conclusion + Direction/Velocity + Kill Switches + Turning Signals ─
  function _computeOrnnPullback(byGpu, gpu) {
    const rows = ((byGpu && byGpu[gpu] && byGpu[gpu].series) || []).filter(r => r.ornnUsdHr != null);
    if (!rows.length) return null;
    const latest = rows[rows.length - 1];
    const peak = rows.reduce((best, r) => (r.ornnUsdHr > best.ornnUsdHr ? r : best), rows[0]);
    const cut30 = (() => {
      const d = new Date(`${latest.date}T00:00:00Z`);
      d.setUTCDate(d.getUTCDate() - 30);
      return d.toISOString().slice(0, 10);
    })();
    const prev30List = rows.filter(r => r.date <= cut30);
    const prev30 = prev30List.length ? prev30List[prev30List.length - 1] : rows[0];
    return {
      latestDate: latest.date,
      latestUsd: latest.ornnUsdHr,
      peakDate: peak.date,
      peakUsd: peak.ornnUsdHr,
      fromPeakPct: peak.ornnUsdHr > 0 ? ((latest.ornnUsdHr / peak.ornnUsdHr) - 1) * 100 : null,
      delta30dPct: prev30.ornnUsdHr > 0 ? ((latest.ornnUsdHr / prev30.ornnUsdHr) - 1) * 100 : null,
    };
  }

  function _big4SingleQuarterFcfStats(financials) {
    const big4Names = ['Microsoft', 'Amazon', 'Alphabet', 'Meta'];
    const negNames = [];
    let latestQ = '';
    const byCo = {};
    for (const co of big4Names) {
      const rows = (financials || [])
        .filter(f => f.company === co && f.econFcfMarginPct != null && f.calendarQuarter)
        .sort((a, b2) => a.calendarQuarter.localeCompare(b2.calendarQuarter));
      if (!rows.length) continue;
      const last = rows[rows.length - 1];
      byCo[co] = last;
      if (last.calendarQuarter > latestQ) latestQ = last.calendarQuarter;
      if (last.econFcfMarginPct < 0) negNames.push(co);
    }
    return { latestQ, negNames, negCount: negNames.length, total: Object.keys(byCo).length, byCo };
  }

  function deriveMacroConclusion(stA, stB, stC, ctx) {
    const a = String(stA.state || '');
    const b = String(stB.state || '');
    const c = String(stC.state || '');
    const { b200Ornn, h100Shadow, b200Shadow, big4NegCount, singleQMismatch, c3Vol4w } = ctx || {};

    if (c === 'DEMAND_AIR_POCKET' || b === 'CAPEX_COOLING') {
      return {
        tone: 'danger',
        pill: '周期降温 · 全栈防御',
        headline: '终端需求或资本开支出现向下拐点，硬件与算力估值承压，优先降低风险敞口。',
      };
    }
    if (c === 'VALUE_MIGRATION_TO_APP') {
      return {
        tone: 'positive',
        pill: '价值迁向应用',
        headline: '算力租金实质下行而 Token 用量与推理毛利同步扩张，周期红利正式向模型与应用层溢出。',
      };
    }
    if ((a === 'PEAK-TIGHT' || a === 'ACCELERATING') && b === 'OVERHEATED_TIGHT_WATCH_ROI') {
      const demandPart = (c3Vol4w != null && c3Vol4w > 10)
        ? `需求近4周再增 ${fmtSigned(c3Vol4w, 0)}`
        : '上游满载零积压';
      const powerCashPart = (singleQMismatch != null && singleQMismatch < 1.35 && big4NegCount >= 3)
        ? `电力错配收窄至 ${singleQMismatch.toFixed(2)} 倍，但四大云厂已有 ${big4NegCount} 家单季现金流转负`
        : '电力排产偏紧且巨头现金流逼近红线';
      const pricingPart = (b200Ornn && b200Ornn.fromPeakPct != null && b200Ornn.fromPeakPct <= -8)
        ? `实成交较挂牌贴水（H100 ${h100Shadow != null ? fmtSigned(h100Shadow, 0) : '—'}、B200 ${b200Shadow != null ? fmtSigned(b200Shadow, 0) : '—'}），B200 较${b200Ornn.peakDate.slice(5)}峰值回落 ${Math.abs(b200Ornn.fromPeakPct).toFixed(1)}%，正处稀缺后半段，应用层尚未接棒`
        : '推理量增价跌，B200 租金实质转跌前利润仍滞留硬件与自持云厂';
      return {
        tone: 'watch',
        pill: '稀缺后半段 · 资金先紧 · 老卡先松',
        headline: `${demandPart}，${powerCashPart}；${pricingPart}。`,
      };
    }
    if (b === 'HEALTHY_TIGHT_EXPANSION') {
      return {
        tone: 'positive',
        pill: '紧缺扩张 · 良性循环',
        headline: '上游交付、卡租回本与巨头现金流同向健康，算力基建处于景气主升段。',
      };
    }
    return {
      tone: 'neutral',
      pill: '跨链分化 · 观察拐点',
      headline: '上中下游信号出现背离，以三条主线量化红线为准跟踪方向确认。',
    };
  }

  function renderOverview() {
    const box = document.getElementById('macro-brief');
    if (!box) return;

    const lineA = STORE.lineA || {};
    const lineB = STORE.lineB || {};
    const lineC = STORE.lineC || {};

    const stA = lineA.stance || {};
    const stB = lineB.stance || {};
    const stC = lineC.stance || {};
    const toneA = semanticTone(stA);
    const toneB = semanticTone(stB);
    const toneC = semanticTone(stC);

    // Live numeric proof values (exact schema v4 keys)
    const tw = lineA.taiwanSupplyChain || {};
    const tw3m = tw.summary && tw.summary.fourLinkMedianYoy3mAvgPct;
    const gmBr = tw.gmExpansionBreadth || {};
    const secA = lineA.secSupplyChain || {};
    const redCnt = secA.inventoryTab && secA.inventoryTab.digestionRedCount != null ? secA.inventoryTab.digestionRedCount : 0;
    const gevRpoYoy = secA.equipmentTab && secA.equipmentTab.gevRpoLatest && secA.equipmentTab.gevRpoLatest.rpoYoyPct;
    const mis = lineA.siliconPowerMismatch || {};
    const misQs = (mis.quarters || []).filter(q => !mis.latestCompleteQuarter || q.sortKey <= mis.latestCompleteQuarter);
    const misLatestQ = misQs.length ? misQs[misQs.length - 1] : {};
    const singleQMismatch = misLatestQ.singleQuarterRatioMid ?? null;

    const b1Cards = (lineB.b1PricingDesk && lineB.b1PricingDesk.cards) || {};
    const b200Card = b1Cards.B200 || {};
    const b2ByGpu = (lineB.b2Basis && lineB.b2Basis.byGpu) || {};
    const b200Ornn = _computeOrnnPullback(b2ByGpu, 'B200');
    const h100Ornn = _computeOrnnPullback(b2ByGpu, 'H100');
    const h100Shadow = b2ByGpu.H100 && b2ByGpu.H100.latestShadowBasisPct;
    const b200Shadow = b2ByGpu.B200 && b2ByGpu.B200.latestShadowBasisPct;
    const b3Cards = (lineB.b3Availability && lineB.b3Availability.availability && lineB.b3Availability.availability.cards) || [];
    const b200AvailObj = b3Cards.find(x => x.gpu === 'B200');
    const b300AvailObj = b3Cards.find(x => x.gpu === 'B300');
    const b200Avail = b200AvailObj ? b200AvailObj.consensusPct : null;
    const b300Avail = b300AvailObj ? b300AvailObj.consensusPct : null;
    const bStanceP2 = ((stB.pillars || []).find(p => p && p.id === 'P2') || {}).metrics || {};
    const frontAvail = bStanceP2.frontierAvailMedianPct != null
      ? Number(bStanceP2.frontierAvailMedianPct)
      : ((b200Avail != null && b300Avail != null) ? (b200Avail + b300Avail) / 2 : (b200Avail ?? b300Avail));
    const b4 = lineB.b4b5Hyperscaler || {};
    const big4 = b4.big4ExOrclTtm || {};
    const big4SingleQ = _big4SingleQuarterFcfStats(b4.financials || []);
    const guidanceList = b4.guidance || [];
    let guidUp = 0;
    let guidDn = 0;
    guidanceList.forEach(g => {
      if (g.low != null && g.prevLow != null) {
        const curMid = (g.low + (g.high ?? g.low)) / 2;
        const prevMid = (g.prevLow + (g.prevHigh ?? g.prevLow)) / 2;
        if (curMid > prevMid + 1e-6) guidUp += 1;
        else if (curMid < prevMid - 1e-6) guidDn += 1;
      }
    });

    const c1_90 = (lineC.c1Scissors && lineC.c1Scissors.windows && lineC.c1Scissors.windows['90D']) || {};
    const c1Sciss = c1_90.scissorsRatioLatest;
    const c1_6m = (lineC.c1Scissors && lineC.c1Scissors.windows && lineC.c1Scissors.windows['6M*']) || c1_90;
    const c2 = lineC.c2Profitability || {};
    const c2B300Own = c2.medianB300OwnedGm60Pct;
    const c2B300Rent = c2.medianB300RentalGm60Pct;
    const c2Models = c2.models || [];
    const c2B300RentList = c2Models.filter(m => m.hardware && m.hardware.b300 && m.hardware.b300.rental && m.hardware.b300.rental.gm60Pct != null);
    const c2B300RentProf = c2B300RentList.filter(m => m.hardware.b300.rental.gm60Pct > 0).length;
    const c2Matched = c2B300RentList.length || c2.top9MatchedCount || c2Models.length;
    const c3 = lineC.c3SpendBarbell || {};
    const c3Latest = c3.latestWeek || {};
    const gt5Row = (c3.priceTierBarbell || []).find(t => t.tier === '>$5') || {};
    const gt5SpendPct = gt5Row.spendSharePct;
    const c4Rev = lineC.activePriceRevisions || {};
    const hikes90 = c4Rev.hikesCount ?? 0;
    const cuts90 = c4Rev.cutsCount ?? 0;
    const net90 = c4Rev.netBreadth ?? (hikes90 - cuts90);

    const macro = deriveMacroConclusion(stA, stB, stC, {
      b200Ornn,
      h100Shadow,
      b200Shadow,
      big4NegCount: big4SingleQ.negCount,
      singleQMismatch,
      c3Vol4w: c3.volume4wVsPrior4wPct,
    });

    // Band 2: 3-column A->B->C numeric proofs (State + Direction/Velocity)
    const proofs = [
      {
        target: 'line-a',
        title: 'A · 上游供给',
        badge: stA.stateZh || '—',
        badgeTip: stanceRuleTip(stA),
        tone: toneA,
        stats: [
          { k: '台系3M环比/同比', v: tw3m != null ? `${tw.summary && tw.summary.fourLinkMedianSeq3m3mPct != null ? fmtSigned(tw.summary.fourLinkMedianSeq3m3mPct, 1) + '/' : ''}${fmtSigned(tw3m, 1)}` : '—', cls: tw3m >= 20 ? 'pos' : 'warn' },
          { k: 'GEV 电力在手订单', v: gevRpoYoy != null ? fmtSigned(gevRpoYoy, 1) : '—', cls: 'pos' },
          { k: '耗电÷并网(4季→季)', v: (mis.ttmRatioMid != null && singleQMismatch != null) ? `${Number(mis.ttmRatioMid).toFixed(2)}→${Number(singleQMismatch).toFixed(2)}×` : '—', cls: singleQMismatch != null && singleQMismatch < 1.3 ? 'pos' : '' },
          { k: '库存积压预警', v: `${redCnt} 家`, cls: redCnt > 0 ? 'neg' : 'pos' },
        ],
        watch: gmBr.l1AllDipFlag
          ? `▲ 转向：芯片耗电÷园区并网收敛；晶圆/测试 3 家 Q3 毛利微降（共 ${gmBr.count}/${gmBr.total} 家稳健，原因待下季核实）`
          : `毛利稳健家数 ${gmBr.count || 0}/${gmBr.total || 15} · 园区并网追赶`,
        watchWarn: Boolean(gmBr.l1AllDipFlag),
      },
      {
        target: 'line-b',
        title: 'B · 算力与 CAPEX',
        badge: stB.stateZh || '—',
        badgeTip: stanceRuleTip(stB),
        tone: toneB,
        stats: [
          { k: 'B200 挂牌 (近30天)', v: b200Card.median != null ? `$${Number(b200Card.median).toFixed(2)} (${fmtSigned(b200Card.change30dPct, 0)})` : '—', cls: '' },
          { k: 'B200 实成交 (近30天)', v: b200Ornn ? `$${b200Ornn.latestUsd.toFixed(2)} (${fmtSigned(b200Ornn.delta30dPct, 0)})` : '—', cls: b200Ornn && b200Ornn.delta30dPct < -5 ? 'warn' : '' },
          { k: '开支 ÷ 经营现金流', v: big4.capexToOcfPct != null ? `${Number(big4.capexToOcfPct).toFixed(1)}%` : '—', cls: big4.capexToOcfPct >= 85 ? 'warn' : '' },
          { k: '近4季扣租赁 FCF 率', v: big4.econFcfMarginPct != null ? `${fmtSigned(big4.econFcfMarginPct, 1)} (Q3 ${big4SingleQ.negCount}家负)` : '—', cls: big4SingleQ.negCount >= 3 ? 'neg' : 'warn' },
        ],
        watch: `▲ 转向：较挂牌贴水 H100 ${h100Shadow != null ? fmtSigned(h100Shadow, 0) : '—'} · B200 ${b200Shadow != null ? fmtSigned(b200Shadow, 0) : '—'} · 前沿有卡率 ${frontAvail != null ? frontAvail.toFixed(1) + '%' : '—'} · 指引 ${guidUp}升/${guidDn}降`,
        watchWarn: true,
      },
      {
        target: 'line-c',
        title: 'C · Token 与变现',
        badge: stC.stateZh || '—',
        badgeTip: stanceRuleTip(stC),
        tone: toneC,
        stats: [
          { k: 'OpenRouter 周用量', v: c3Latest.totalTokensT != null ? `${Number(c3Latest.totalTokensT).toFixed(1)}T (${fmtSigned(c3.volume4wVsPrior4wPct, 0)})` : '—', cls: 'pos' },
          { k: '半年 Token 实成交', v: c1_6m.us3GeoMeanDeltaPct != null ? fmtSigned(c1_6m.us3GeoMeanDeltaPct, 1) : '—', cls: (c1_6m.us3GeoMeanDeltaPct || 0) < -10 ? 'neg' : '' },
          { k: '自建 B300 推理毛利', v: c2B300Own != null ? fmtSigned(c2B300Own, 1) : '—', cls: c2B300Own >= 50 ? 'pos' : 'warn' },
          { k: '租卡外跑盈利占比', v: c2Matched ? `${c2B300RentProf}/${c2Matched} 款` : '—', cls: (c2B300RentProf / (c2Matched || 1)) < 0.5 ? 'neg' : 'pos' },
        ],
        watch: `▲ 留意：量增价跌（90天调价 ${hikes90}涨/${cuts90}降，>$5占 ${gt5SpendPct != null ? Number(gt5SpendPct).toFixed(0) : '—'}% 消费）；应用层存在非公开盲区`,
        watchWarn: (c1_90.b200OcpiDeltaPct || 0) > 10,
      },
    ];

    // Band 3: 3 Quantitative Kill Switches / Inflection Triggers (plain Chinese)
    const hwKillTriggered = (tw3m != null && tw3m < 20) || redCnt > 0;
    const capexKillNear = (big4.capexToOcfPct != null && big4.capexToOcfPct >= 85) && (guidDn > 0 || big4SingleQ.negCount >= 3);
    const capexKillTriggered = (big4.capexToOcfPct != null && big4.capexToOcfPct >= 100) && guidDn > guidUp;
    const appFlipTriggered = String(stC.state || '').toUpperCase() === 'VALUE_MIGRATION_TO_APP';
    const appFlipNear = !appFlipTriggered && ((b200Ornn && b200Ornn.delta30dPct != null && b200Ornn.delta30dPct <= -10) || (c2B300Rent != null && c2B300Rent >= 0));

    const kills = [
      {
        name: '硬件周期见顶了吗？',
        rule: '台湾供应链增速 <20% 或现库存积压',
        now: `现 ${tw3m != null ? fmtSigned(tw3m, 0) : '—'} · 积压 ${redCnt} 家`,
        cls: hwKillTriggered ? 'triggered' : '',
      },
      {
        name: '巨头会削减开支吗？',
        rule: '开支超现金流（>100%）且指引净下调',
        now: `现 ${big4.capexToOcfPct != null ? Number(big4.capexToOcfPct).toFixed(1) + '%' : '—'} · ${big4SingleQ.negCount}/4家单季负FCF · ${guidUp}升/${guidDn}降`,
        cls: capexKillTriggered ? 'triggered' : (capexKillNear ? 'near' : ''),
      },
      {
        name: '价值切向应用了吗？',
        rule: '90D B200 实成交 ≤−5% 且 美系 Token 90D ≥−5%',
        now: `现 90D 剪刀差 ${c1Sciss != null ? Number(c1Sciss).toFixed(2) + '×' : '—'} · B300 租卡 ${c2B300Rent != null ? fmtSigned(c2B300Rent, 0) : '—'}`,
        cls: appFlipTriggered ? 'triggered' : (appFlipNear ? 'near' : ''),
      },
    ];

    // Band 4: Slim 1-Row Cross-A/B/C Turning Signals Tape (Unified Sources, State + Velocity)
    const tape = [];
    if (b200Ornn && b200Ornn.fromPeakPct != null) {
      tape.push({
        tag: 'B',
        target: 'section-b2',
        label: 'B200 挂牌 vs 实成交背离',
        num: `实成交较${b200Ornn.peakDate.slice(5)}峰值 ${fmtSigned(b200Ornn.fromPeakPct, 1)}（近30天 ${fmtSigned(b200Ornn.delta30dPct, 1)}）vs 挂牌 ${fmtSigned(b200Card.change30dPct, 1)}`,
        cls: b200Ornn.fromPeakPct < -5 ? 'warn' : 'pos',
      });
    }
    if (h100Ornn && h100Ornn.fromPeakPct != null) {
      tape.push({
        tag: 'B',
        target: 'section-b2',
        label: 'H100 分代先跌',
        num: `实成交 $${h100Ornn.latestUsd.toFixed(2)}（比挂牌低 ${Math.abs(h100Shadow || 0).toFixed(0)}% · 较峰值 ${fmtSigned(h100Ornn.fromPeakPct, 1)}）`,
        cls: 'warn',
      });
    }
    if (big4SingleQ.negCount > 0) {
      tape.push({
        tag: 'B',
        target: 'section-b4',
        label: `${big4SingleQ.latestQ || '最新季'} 自由现金流分化`,
        num: `四大云厂 ${big4SingleQ.negCount} 家单季转负（${big4SingleQ.negNames.join('/')}），仅 Microsoft 为正`,
        cls: 'warn',
      });
    }
    // Unified GPUPerHour primary orderbook (same series as B3 card — zero 377 vs 227 mismatch)
    const obSeries = ((lineB.b3Availability && lineB.b3Availability.orderbook && lineB.b3Availability.orderbook.dailyTotalSeries) || []).filter(r => !r.truncated);
    if (obSeries.length >= 2) {
      const obLast = obSeries[obSeries.length - 1];
      const obPrev = obSeries[Math.max(0, obSeries.length - 8)];
      const obPct = obPrev.value > 0 ? ((obLast.value / obPrev.value) - 1) * 100 : null;
      tape.push({
        tag: 'B',
        target: 'section-b3',
        label: 'GPUPerHour 主源在售挂单',
        num: `${obPrev.value} → ${obLast.value}${obPct != null ? ` (${fmtSigned(obPct, 1)})` : ''}`,
        cls: '',
      });
    }
    if (c3Latest.totalTokensT != null) {
      tape.push({
        tag: 'C',
        target: 'section-c3',
        label: 'OpenRouter 需求加速',
        num: `周用量 ${Number(c3Latest.totalTokensT).toFixed(1)}T（近4周 ${fmtSigned(c3.volume4wVsPrior4wPct, 0)}）· API 净涨价 ${fmtSigned(net90, 0, '')} 款`,
        cls: 'pos',
      });
    }
    if (tw.earlyPrintCount > 0) {
      tape.push({
        tag: 'A',
        target: 'section-a1',
        label: '台湾供应链 11月早报',
        num: `${tw.earlyPrintCount} 家已公布 · 晶圆/测试 3 家毛利微降`,
        cls: gmBr.l1AllDipFlag ? 'warn' : 'pos',
      });
    }

    box.innerHTML = `
      <div class="macro-head">
        <div class="macro-verdict-wrap">
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
            <span class="ev-badge ev-judgment" data-tip="综合判断：基于 A/B/C 三线公开实测与推算指标按规则引擎合成，非单一实测数字">判断</span>
            <span class="stance-state-pill tone-${macro.tone}">${esc(macro.pill)}</span>
          </div>
          <h1 class="macro-headline">${esc(macro.headline)}</h1>
        </div>
        <div class="chain-flow" aria-label="三主线状态传导">
          <span class="stance-state-pill tone-${toneA}" data-tip="${esc(stanceRuleTip(stA))}" style="font-size:11px;padding:2px 8px">A ${esc(stA.stateZh || '—')}</span>
          <span class="chain-arrow">→</span>
          <span class="stance-state-pill tone-${toneB}" data-tip="${esc(stanceRuleTip(stB))}" style="font-size:11px;padding:2px 8px">B ${esc(stB.stateZh || '—')}</span>
          <span class="chain-arrow">→</span>
          <span class="stance-state-pill tone-${toneC}" data-tip="${esc(stanceRuleTip(stC))}" style="font-size:11px;padding:2px 8px">C ${esc(stC.stateZh || '—')}</span>
        </div>
      </div>

      <div id="pipeline-hero-slot"></div>

      <div class="abc-proof-grid">
        ${proofs.map(p => `
          <button type="button" class="abc-proof-card" data-scroll-target="${esc(p.target)}">
            <div class="abc-proof-head">
              <span class="abc-proof-title">${esc(p.title)}</span>
              <span class="stance-state-pill tone-${p.tone}" data-tip="${esc(p.badgeTip)}" style="font-size:10.5px;padding:1.5px 7px">${esc(p.badge)}</span>
            </div>
            <div class="abc-proof-nums">
              ${p.stats.map(s => `<div class="abc-stat"><span class="abc-stat-k">${esc(s.k)}</span><span class="abc-stat-v ${s.cls}">${esc(s.v)}</span></div>`).join('')}
            </div>
            <div class="abc-proof-watch${p.watchWarn ? ' warn' : ''}">${esc(p.watch)}</div>
          </button>
        `).join('')}
      </div>

      <div class="macro-footer-strips">
        <div id="kill-switch-meters-slot" class="kill-switch-slot"></div>
        <div class="strip-row" id="signal-tape-row">
          <span class="strip-label">近期转向</span>
          ${tape.map(t => `<button type="button" class="tape-chip" data-scroll-target="${esc(t.target)}"><span class="tape-tag">${esc(t.tag)}</span><span>${esc(t.label)}</span><span class="tape-num ${t.cls}">${esc(t.num)}</span></button>`).join('')}
        </div>
      </div>
      ${renderTransitionsLedgerHtml()}
    `;

    const ksSlot = document.getElementById('kill-switch-meters-slot');
    if (ksSlot) {
      if (window.MonitorStory && typeof window.MonitorStory.renderKillSwitchMeters === 'function') {
        window.MonitorStory.renderKillSwitchMeters(ksSlot, STORE);
      } else {
        ksSlot.innerHTML = `
          <div class="strip-row kill-fallback-row">
            <span class="strip-label">拐点红线</span>
            ${kills.map(k => `<span class="kill-chip ${k.cls}"><strong>${esc(k.name)}</strong> ${esc(k.rule)} <span class="kill-now">${esc(k.now)}</span></span>`).join('')}
          </div>
        `;
      }
    }

    const pipeSlot = document.getElementById('pipeline-hero-slot');
    if (pipeSlot && window.MonitorStory && typeof window.MonitorStory.renderPipelineHero === 'function') {
      const STAGE_STORY_MAP = {
        demand: 'story-scene-1',
        supply: 'story-scene-2',
        cash: 'story-scene-2',
        rent: 'story-scene-3',
        app: 'story-scene-4',
      };
      const STAGE_FULL_MAP = {
        demand: 'section-c3',
        supply: 'section-a5',
        cash: 'section-b4',
        rent: 'section-b2',
        app: 'section-c2',
      };
      window.MonitorStory.renderPipelineHero(pipeSlot, STORE, {
        onStageClick: stageId => {
          const targetId = STATE.viewMode === 'story' ? STAGE_STORY_MAP[stageId] : STAGE_FULL_MAP[stageId];
          const el = targetId && document.getElementById(targetId);
          if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
        },
      });
    }
  }

  function renderTransitionsLedgerHtml() {
    const tr = (STORE && STORE.transitions) || {};
    const events = tr.events || [];
    if (!events.length) return '';
    const startStr = tr.historyWindowStart || '2026-08';
    const filt = tr.filteredJitterCount || 0;
    const warm = tr.filteredWarmupCount || 0;
    const filtTxt = warm > 0
      ? `已剔除 ${filt} 次周历边界抖动与 ${warm} 次早期样本冷启动 · 反事后诸葛亮回溯`
      : `已剔除 ${filt} 次周历 51↔52 滚动边界抖动 · 反事后诸葛亮回溯`;
    const rowsHtml = events.slice(0, 20).map(ev => `
      <tr>
        <td style="font-family:var(--font-mono);white-space:nowrap">${esc(ev.date || '—')}</td>
        <td><strong>${esc(ev.clockTitle || ev.clockId || '—')}</strong></td>
        <td style="font-size:11.5px;white-space:nowrap">${esc(ev.fromState || '—')} → <strong>${esc(ev.toState || '—')}</strong></td>
        <td style="font-size:11.5px;color:var(--ink-2)">${esc(ev.summary || '')}</td>
        <td class="hide-sm"><button type="button" class="fracture-inspect-btn" data-scroll-target="${esc(ev.anchor || 'overview')}">查看 →</button></td>
      </tr>
    `).join('');
    return `
      <details class="transitions-ledger-details full-only-ctrl" id="transitions-ledger-details">
        <summary>
          <span>▸ 历史状态跃迁账本（自 ${esc(startStr)} 审计 ${tr.snapshotsAudited || 0} 日快照 · 共 ${events.length} 次真实跃迁）</span>
          <span class="transitions-meta">${esc(filtTxt)}</span>
        </summary>
        <div class="table-wrap compact-table" style="margin-top:8px">
          <table>
            <thead>
              <tr><th>日期</th><th>监测主线 / 维度</th><th>状态跃迁</th><th>触发依据</th><th class="hide-sm">锚点</th></tr>
            </thead>
            <tbody>${rowsHtml}</tbody>
          </table>
        </div>
      </details>
    `;
  }

  function handleFractureInspect(action) {
    if (!action) return;
    if (action.type === 'sandbox') {
      const catalogIds = new Set(((STORE && STORE.sandbox && STORE.sandbox.series) || []).map(s => s.id));
      const valid = (action.sandboxIds || []).filter(id => catalogIds.has(id));
      if (valid.length) {
        STATE.sandboxSelected = valid;
        STATE.sandboxPreset = '';
      }
      setViewMode('full', { scrollTarget: 'sandbox-chart' });
      syncStateToUrl();
    } else if (action.type === 'anchor' && action.anchor) {
      setViewMode('full', { scrollTarget: action.anchor });
      syncStateToUrl();
    }
  }

  function renderStoryBriefing() {
    const storyEl = document.getElementById('story-briefing');
    if (!storyEl || STATE.viewMode !== 'story') return;
    if (!window.MonitorStory || typeof window.MonitorStory.renderStoryBriefing !== 'function') return;
    window.MonitorStory.renderStoryBriefing(storyEl, STORE, C, {
      onDeepDive: sectionId => {
        if (!sectionId || sectionId === 'full') {
          setViewMode('full', { scrollTarget: 'line-a' });
          return;
        }
        setViewMode('full', { scrollTarget: sectionId });
      },
      onSwitchToFull: () => {
        setViewMode('full', { scrollTarget: 'line-a' });
      },
      onInspectFracture: handleFractureInspect,
    });
  }

  // ── Layer 2A: Line A (Taiwan 15-Stock 4-Link, Epoch Chips, 101 DCs, SEC, Mismatch) ─
  function renderLineA() {
    const lineA = STORE.lineA || {};
    renderTier0(lineA.stance, 'line-a-stance', 'line-a-head-badge');

    // A1: Taiwan 15-Stock 4-Link Validation
    const tw = lineA.taiwanSupplyChain || {};
    const badgesEl = document.getElementById('a1-cutoff-badges');
    if (badgesEl) {
      const earlyPill = tw.earlyPrintCount > 0
        ? `<span class="badge watch">含 ${tw.earlyPrintCount} 家 11月早报</span>`
        : '';
      badgesEl.innerHTML = `<span class="badge trend">完整月锁定: ${esc(tw.completeMonthCutoff || '—')}</span>${earlyPill}`;
    }

    const a1Chart = document.getElementById('a1-taiwan-chart');
    if (a1Chart) {
      const comp = filterByWindow((tw.compositeMonthly || []).filter(r => r.completeMonth !== false), 'month');
      const metricMap = {
        yoy3m: { compKey: 'fourLinkMedianYoy3mAvgPct', linkKey: 'yoy3mAvgPct', label: '四环节中位 · 近3月同比' },
        yoy: { compKey: 'fourLinkMedianYoyPct', linkKey: 'yoyPct', label: '四环节中位 · 单月同比' },
        seq3m3m: { compKey: 'fourLinkMedianSeq3m3mPct', linkKey: 'seq3m3mPct', label: '四环节中位 · 近3月环比' },
      };
      const cfg = metricMap[STATE.a1Metric] || metricMap.yoy3m;
      const linkColors = { L1: '#1b5e3f', L2: '#b85d19', L3: '#155e63', L4: '#5c4d7d' };
      const linkLabels = { L1: 'L1 晶圆/测试/BMC', L2: 'L2 高速CCL/PCB', L3: 'L3 散热/电源', L4: 'L4 纯云端机柜ODM' };
      const linkEndLabels = { L1: '晶圆/测试', L2: 'PCB/CCL', L3: '散热/电源', L4: '机柜ODM' };
      const series = [
        {
          name: cfg.label,
          endLabel: '四环节中位',
          color: '#16425b',
          width: 2.6,
          points: comp.filter(r => r[cfg.compKey] != null).map(r => ({ date: r.month, value: r[cfg.compKey] })),
        },
      ];
      for (const lid of ['L1', 'L2', 'L3', 'L4']) {
        const pts = comp
          .filter(r => r.linkMedians && r.linkMedians[lid] && r.linkMedians[lid][cfg.linkKey] != null)
          .map(r => ({ date: r.month, value: r.linkMedians[lid][cfg.linkKey] }));
        if (pts.length) {
          series.push({ name: linkLabels[lid], endLabel: linkEndLabels[lid], color: linkColors[lid], width: 1.6, dashed: lid === 'L3', points: pts });
        }
      }
      C.renderLineChart(a1Chart, {
        series,
        yTitle: `纵轴：${cfg.label.replace(/^四环节中位 · /, '')} (%)`,
        meta: { freq: '月频', kind: '实测' },
        endLabels: true,
        suffix: '%', decimals: 1, zeroLine: true, events: activeEvents('A'),
      });
    }

    const linkTbody = document.querySelector('#a1-link-table tbody');
    if (linkTbody) {
      linkTbody.innerHTML = (tw.links || []).map(l => {
        const lc = l.latestComplete || {};
        const isDip = Boolean(l.allDipFlag);
        return `
          <tr class="${isDip ? 'row-amber' : ''}">
            <td><strong>${esc(l.id)}</strong> ${esc(l.nameZh)}${isDip ? ' <span class="badge watch" data-tip="L1 晶圆/测试/BMC 三家 Q3 毛利率环比齐降，可能受先进制程折旧或汇率影响，具体原因待下季法说会核实">⚠ L1 全跌</span>' : ''}</td>
            <td class="num ${signClass(lc.medianSeq3m3mPct)}"><strong>${fmtSigned(lc.medianSeq3m3mPct, 1)}</strong></td>
            <td class="num ${signClass(lc.medianMomPct)}">${fmtSigned(lc.medianMomPct, 1)}</td>
            <td class="num ${signClass(lc.medianYoy3mAvgPct)}">${fmtSigned(lc.medianYoy3mAvgPct, 1)}</td>
            <td class="num hide-sm ${signClass(lc.medianYoyPct)}">${fmtSigned(lc.medianYoyPct, 1)}</td>
            <td class="num hide-sm cg-sep">${fmt(l.gmMedianPct, 1, '', '%')} <span class="${signClass(l.gmMedianQoqBp)}">(${l.gmMedianQoqBp != null ? fmtSigned(l.gmMedianQoqBp, 0, 'bp') : '—'})</span></td>
            <td class="num"><span class="badge ${isDip ? 'watch' : 'confirmed'}">${l.gmExpandingCount}/${l.gmTotalCount}</span></td>
          </tr>
        `;
      }).join('');
    }
    const a1SeasEl = document.getElementById('a1-seasonal-note');
    if (a1SeasEl) {
      const allComp = (tw.compositeMonthly || []).filter(r => r.completeMonth !== false);
      const latestComp = allComp[allComp.length - 1] || {};
      const latestMm = String(latestComp.month || '').slice(5);
      const sameMonthRows = latestMm
        ? allComp.filter(r => String(r.month || '').slice(5) === latestMm && r.fourLinkMedianMomPct != null)
        : [];
      const spanYears = allComp.length >= 24 ? Math.max(2, Math.round(allComp.length / 12)) : 1;
      const seasStr = sameMonthRows.length >= 2
        ? `历年 ${Number(latestMm)} 月单月环比对照（样本 ${sameMonthRows.length} 年）：${sameMonthRows.map(r => `${r.month} ${fmtSigned(r.fourLinkMedianMomPct, 1)}`).join(' · ')}。`
        : '';
      a1SeasEl.textContent = `口径提示（样本 ${spanYears} 年，${allComp[0] ? allComp[0].month : '—'} 至 ${latestComp.month || '—'}）：判断增速有无减缓优先看近 3 月环比（${fmtSigned(latestComp.fourLinkMedianSeq3m3mPct, 1)}）与单月环比（${fmtSigned(latestComp.fourLinkMedianMomPct, 1)}）；单月同比（${fmtSigned(latestComp.fourLinkMedianYoyPct, 1)}）受去年基数效应影响。${seasStr}`;
    }

    const stocksTbody = document.querySelector('#a1-stocks-table tbody');
    if (stocksTbody) {
      const renderStockRow = (s, isRef) => {
        const ep = s.earlyPrint;
        const earlyHtml = ep
          ? `<span class="badge watch">${esc(ep.month.slice(5))}月早报 ${fmtSigned(ep.yoyPct, 1)}</span>`
          : (s.officialVerifiedCount > 0 ? '<span class="badge confirmed">MOPS核验</span>' : '<span class="badge observing">完整月</span>');
        const gmQoq = s.gmQoqBp != null ? ` (${fmtSigned(s.gmQoqBp, 0, 'bp')})` : '';
        const isEn = Boolean(I18N && I18N.getLang() === 'en');
        const stockLabel = isEn ? (s.name || s.nameZh) : (s.nameZh || s.name);
        return `
          <tr class="${isRef ? 'row-muted' : ''}">
            <td><code>${esc(s.stockId)}</code> <strong>${esc(stockLabel)}</strong>${isRef ? ' <span class="badge observing">仅参考·不入指数</span>' : ''}</td>
            <td class="hide-sm">${esc(isRef ? '非成分参考' : `${s.linkId} · ${s.role}`)}</td>
            <td class="num">${fmt(s.completeRevenueNtdBn, 1)}</td>
            <td class="num ${signClass(s.completeYoy3mAvgPct)}"><strong>${fmtSigned(s.completeYoy3mAvgPct, 1)}</strong></td>
            <td class="num ${signClass(s.completeYoyPct)}">${fmtSigned(s.completeYoyPct, 1)}</td>
            <td class="num hide-sm ${signClass(s.completeMomPct)}">${fmtSigned(s.completeMomPct, 1)}</td>
            <td class="num">${fmt(s.gmLatestPct, 1, '', '%')}<span class="${signClass(s.gmQoqBp)}">${esc(gmQoq)}</span></td>
            <td>${earlyHtml}</td>
          </tr>
        `;
      };
      const rowsHtml = (tw.stocks || []).map(s => renderStockRow(s, false)).join('')
        + (tw.referenceStocks || []).map(s => renderStockRow(s, true)).join('');
      stocksTbody.innerHTML = rowsHtml;
    }

    // A2: Epoch AI Quarterly Chip Shipments (capped at 26Q3, 26Q4 omitted from bars)
    const ep = lineA.epochShipments || {};
    const a2Chips = document.getElementById('a2-chips');
    if (a2Chips) {
      const lcq = ep.latestCompleteQuarter;
      const lnv = ep.latestNvidiaQuarter;
      const chips = [];
      if (lcq) {
        chips.push(`<span class="chip accent">完整季 ${esc(lcq.quarter)}: ${lcq.totalH100eM.toFixed(2)}M 等效H100 · ${lcq.totalTdpGw.toFixed(2)} GW</span>`);
        chips.push(`<span class="chip">非英伟达占比 ${lcq.nonNvidiaSharePct.toFixed(1)}%</span>`);
      }
      if (lnv) {
        chips.push(`<span class="chip up">${esc(lnv.quarter)} 英伟达同比 ${fmtSigned(lnv.nvidiaYoyPct, 1)}</span>`);
        if (lnv.partialNonNv) chips.push(`<span class="chip warn">${esc(lnv.quarter)} ${esc(lnv.partialBadge || '非英伟达待补')}</span>`);
      }
      a2Chips.innerHTML = chips.join('');
    }

    const a2Chart = document.getElementById('a2-shipments-chart');
    if (a2Chart) {
      const qs = (ep.quarters || []).filter(q => q.quarter !== '26Q4').slice(-12);
      const incGroups = qs.filter(q => q.incomplete || q.partialNonNv).map(q => q.quarter);
      const incLabels = {};
      qs.forEach(q => { if (q.partialBadge) incLabels[q.quarter] = q.partialBadge; });
      if (STATE.a2Unit === 'h100e') {
        C.renderStackedBarChart(a2Chart, {
          groups: qs.map(q => q.quarter),
          incompleteGroups: incGroups,
          incompleteLabels: incLabels,
          groupNotes: qs.map(q => {
            const ci = (q.h100eP05M != null && q.h100eP95M != null) ? `P05–P95: ${q.h100eP05M.toFixed(2)}–${q.h100eP95M.toFixed(2)}M` : '';
            const tdp = q.totalTdpGw != null ? `TDP ${q.totalTdpGw.toFixed(2)} GW` : '';
            const top = (q.topChips || []).slice(0, 3).map(c => `${c.chip} ${c.h100eM}M`).join(' · ');
            return [ci, tdp, top].filter(Boolean).join(' | ');
          }),
          series: [
            { name: 'Nvidia (H100eM)', color: '#1b5e3f', values: qs.map(q => q.nvidiaH100eM) },
            { name: 'Google TPU (H100eM)', color: '#16425b', values: qs.map(q => q.googleTpuH100eM) },
            { name: 'AMD/AWS/其他', color: '#b85d19', values: qs.map(q => q.otherH100eM) },
          ],
          suffix: 'M', decimals: 2,
        });
      } else {
        C.renderStackedBarChart(a2Chart, {
          groups: qs.map(q => q.quarter),
          incompleteGroups: incGroups,
          incompleteLabels: incLabels,
          groupNotes: qs.map(q => {
            const ci = (q.tdpP05Gw != null && q.tdpP95Gw != null) ? `TDP P05–P95: ${q.tdpP05Gw.toFixed(2)}–${q.tdpP95Gw.toFixed(2)} GW` : '';
            const h100 = q.totalH100eM != null ? `${q.totalH100eM.toFixed(2)}M H100e` : '';
            return [ci, h100].filter(Boolean).join(' | ');
          }),
          series: [
            { name: '物理芯片功耗 TDP (GW)', color: '#155e63', values: qs.map(q => q.totalTdpGw) },
          ],
          suffix: ' GW', decimals: 2,
        });
      }
    }
    const a2Note = document.getElementById('a2-q4-note');
    if (a2Note) a2Note.textContent = ep.partialQ4Note || '';

    // A3: Epoch AI 101 Frontier AI Data Centers + D2 Drift & Census Momentum + S3 Physical Friction
    const a3PipePanel = document.getElementById('a3-pipeline-panel');
    const a3DriftPanel = document.getElementById('a3-drift-panel');
    const a3FricPanel = document.getElementById('a3-friction-panel');
    const a3ModeToggle = document.getElementById('a3-mode-toggle');
    if (a3PipePanel) a3PipePanel.hidden = STATE.a3View !== 'pipeline';
    if (a3DriftPanel) a3DriftPanel.hidden = STATE.a3View !== 'drift';
    if (a3FricPanel) a3FricPanel.hidden = STATE.a3View !== 'friction';
    if (a3ModeToggle) a3ModeToggle.style.visibility = STATE.a3View === 'pipeline' ? '' : 'hidden';

    const dc = lineA.epochDataCenters || {};
    const dcSum = dc.summary || {};
    const a3Scope = document.getElementById('a3-scope-pill');
    if (a3Scope) {
      a3Scope.innerHTML = [
        `<span class="chip accent">${esc(dc.scopeNote || '101座前沿AI园区（不含托管Colo/旧机房改造）')}</span>`,
        dcSum.operationalItPowerGw != null ? `<span class="chip up">已投产 ${dcSum.operationalItPowerGw.toFixed(2)} GW</span>` : '',
        dcSum.pipeline18mAddedItPowerGw != null ? `<span class="chip warn">18M待建 +${dcSum.pipeline18mAddedItPowerGw.toFixed(2)} GW (未折价)</span>` : '',
      ].filter(Boolean).join('');
    }

    const a3Chart = document.getElementById('a3-dc-chart');
    if (a3Chart && STATE.a3View === 'pipeline') {
      const qSeries = (dc.quarterlySeries || []).filter(r => r.quarter >= '2023-Q4' && r.quarter <= '2028-Q2');
      if (STATE.a3Mode === 'cumulative') {
        const hist = qSeries.filter(r => !r.isFuture);
        const fut = qSeries.filter(r => r.isFuture);
        const futBridge = hist.length ? [hist[hist.length - 1]].concat(fut) : fut;
        C.renderLineChart(a3Chart, {
          series: [
            {
              name: '累计已投产 IT 电力 (GW)',
              color: '#16425b',
              width: 2.4,
              points: hist.map(r => ({ date: r.quarter, value: r.operationalItPowerGw, extra: `(${r.activeCampuses}座)` })),
            },
            {
              name: '18M 待建预测 (未折价 GW)',
              color: '#b85d19',
              width: 2,
              dashed: true,
              points: futBridge.map(r => ({ date: r.quarter, value: r.operationalItPowerGw, extra: `(${r.activeCampuses}座)` })),
            },
          ],
          suffix: ' GW', decimals: 2,
        });
      } else {
        const sub = qSeries.slice(-14);
        C.renderBarChart(a3Chart, {
          groups: sub.map(r => r.quarter.replace('20', '')),
          label: '单季新增投产 ΔIT GW',
          values: sub.map(r => r.deltaOperationalItPowerGw),
          colors: sub.map(r => r.isFuture ? 'rgba(184,93,25,0.68)' : '#16425b'),
          groupNotes: sub.map(r => {
            const top = (r.topNewCampuses || []).slice(0, 2).map(c => `${c.dataCenter} ${c.deltaItMw}MW`).join(' · ');
            return `${r.isFuture ? '18M待建预测' : '已投产'} ${top ? '· ' + top : ''}`;
          }),
          suffix: ' GW', decimals: 2,
        });
      }
    }

    const ownersEl = document.getElementById('a3-owners-strip');
    if (ownersEl) {
      const top5 = (dc.topOwners || []).filter(o => !o.isOther).slice(0, 5);
      const maxTarget = Math.max(...top5.map(o => Number(o.pipeline18mTargetItPowerGw) || Number(o.operationalItPowerGw) || 0), 1);
      ownersEl.innerHTML = `<div class="sub-label" style="margin-bottom:2px">Top-5 园区业主（深蓝：已投产 GW · 浅蓝：+18M 待建 GW）</div>` + top5.map(o => {
        const opW = Math.min(100, (o.operationalItPowerGw / maxTarget) * 100);
        const addW = Math.min(100 - opW, (o.pipeline18mAddedItPowerGw / maxTarget) * 100);
        return `
          <div class="owner-row">
            <span class="owner-name">${esc(o.owner)}</span>
            <div class="owner-track" title="${esc(o.owner)}: 已投产 ${o.operationalItPowerGw.toFixed(2)} GW + 18M待建 ${o.pipeline18mAddedItPowerGw.toFixed(2)} GW">
              <div class="owner-bar-op" style="width:${opW.toFixed(1)}%"></div>
              <div class="owner-bar-pipe" style="width:${addW.toFixed(1)}%"></div>
            </div>
            <span class="owner-meta">${o.operationalItPowerGw.toFixed(2)} + ${o.pipeline18mAddedItPowerGw.toFixed(2)} GW</span>
          </div>
        `;
      }).join('');
    }

    if (a3DriftPanel && STATE.a3View === 'drift') {
      renderA3DriftPanel(a3DriftPanel, lineA.gridStartsMomentum || {});
    }
    if (a3FricPanel && STATE.a3View === 'friction') {
      renderA3FrictionPanel(a3FricPanel, lineA.a3PhysicalFriction || {});
    }

    // A4: SEC Supply Chain Inventory, Equipment, D3 Bullwhip Split & S2 Memory Audit
    const sec = lineA.secSupplyChain || {};
    const inv = sec.inventoryTab || {};
    const eq = sec.equipmentTab || {};
    const a4Chips = document.getElementById('a4-rpo-chips');
    const a4Chart = document.getElementById('a4-chart');
    const a4Body = document.getElementById('a4-body');
    const a4BullPanel = document.getElementById('a4-bullwhip-panel');
    const a4MemPanel = document.getElementById('a4-memory-panel');
    const isClassicA4 = STATE.a4Tab === 'inventory' || STATE.a4Tab === 'equipment';
    if (a4Chips) a4Chips.hidden = !isClassicA4;
    if (a4Chart) a4Chart.hidden = !isClassicA4;
    if (a4Body) a4Body.hidden = !isClassicA4;
    if (a4BullPanel) a4BullPanel.hidden = STATE.a4Tab !== 'bullwhip';
    if (a4MemPanel) a4MemPanel.hidden = STATE.a4Tab !== 'memory';

    if (STATE.a4Tab === 'inventory') {
      if (a4Chips) {
        const rpoRef = inv.rpoReference || {};
        const chips = [
          `<span class="chip ${inv.digestionRedCount > 0 ? 'down' : 'up'}">库存积压预警 ${inv.digestionRedCount || 0} 家</span>`,
        ];
        if (rpoRef.MU) chips.push(`<span class="chip accent">美光在手订单 $${Number(rpoRef.MU.rpoUsdB).toFixed(0)}B (${esc(rpoRef.MU.form || '10-K')})</span>`);
        if (rpoRef.AVGO) chips.push(`<span class="chip">博通在手订单 $${Number(rpoRef.AVGO.rpoUsdB).toFixed(0)}B* (含VMware)</span>`);
        a4Chips.innerHTML = chips.join('');
      }
      if (a4Chart) {
        const traj = inv.dioTrajectory || {};
        const tickers = ['NVDA', 'MU', 'SMCI', 'AMD']; // AVGO* strictly excluded from DIO chart!
        const tColors = { NVDA: '#1b5e3f', MU: '#16425b', SMCI: '#b85d19', AMD: '#5c4d7d' };
        const series = tickers
          .filter(tk => traj[tk] && traj[tk].length)
          .map(tk => ({
            name: tk === 'AMD' ? 'AMD (次要)' : tk,
            color: tColors[tk],
            width: tk === 'AMD' ? 1.5 : 2.2,
            dashed: tk === 'AMD',
            points: traj[tk].filter(p => p.dioDays != null).map(p => ({
              date: p.calendarQuarter,
              value: p.dioDays,
              extra: p.gmPct != null ? `(毛利率 ${p.gmPct.toFixed(1)}%)` : '',
            })),
          }));
        C.renderLineChart(a4Chart, { series, suffix: '天', decimals: 1 });
      }
      if (a4Body) {
        const badgeOf = co => {
          if (co.diagnosticCode === 'digestion_red') return `<span class="badge diverge" data-tip="判定规则：存货周转天数环比拉长且毛利率同步下滑（或存货增速大幅跑赢营收），代表库存消化承压">${esc(co.diagnosticTag || '消化红灯')}</span>`;
          if (co.diagnosticCode === 'margin_pressure_no_glut') return `<span class="badge watch" data-tip="判定规则：毛利率环比承压，但存货周转天数保持低位且无库存积压，属价格/折旧压制而非需求积压">${esc(co.diagnosticTag || '毛利承压·无积压')}</span>`;
          return `<span class="badge confirmed" data-tip="判定规则：存货周转平稳或加速、毛利率稳健，存货增加由订单排产与新品备货驱动">${esc(co.diagnosticTag || '备货爬坡·良性')}</span>`;
        };
        a4Body.innerHTML = `
          <div class="table-wrap compact-table">
            <table>
              <thead>
                <tr>
                  <th>公司</th>
                  <th class="hide-sm">季度 (实际天数)</th>
                  <th class="num">存货周转 (天)</th>
                  <th class="num">毛利率 (环比)</th>
                  <th class="num hide-sm">存货-营收增速差</th>
                  <th>体检结论</th>
                </tr>
              </thead>
              <tbody>
                ${(inv.companies || []).map(co => {
                  const lat = co.latest || {};
                  const excl = co.excludeFromDioChart ? '*' : '';
                  const daysNote = lat.actualPeriodDays ? `${lat.actualPeriodDays}天` : '';
                  return `
                    <tr>
                      <td><strong>${esc(co.ticker)}${excl}</strong> <span style="color:var(--ink-3)">${esc(co.role)}</span></td>
                      <td class="hide-sm">${esc(lat.calendarQuarter || '—')} <span style="color:var(--ink-3)">(${esc(daysNote)})</span></td>
                      <td class="num">${lat.dioDays != null ? fmt(lat.dioDays, 1, '', '天') : '—'}</td>
                      <td class="num">${fmt(lat.gmPct, 1, '', '%')} <span class="${signClass(lat.gmQoqBp)}">(${lat.gmQoqBp != null ? fmtSigned(lat.gmQoqBp, 0, 'bp') : '—'})</span></td>
                      <td class="num hide-sm ${lat.invRevSpreadPp > 15 ? 'warn' : ''}">${fmtSigned(lat.invRevSpreadPp, 1, 'pp')}</td>
                      <td>${badgeOf(co)}</td>
                    </tr>
                  `;
                }).join('')}
              </tbody>
            </table>
          </div>
          <div class="note-muted">注：美光 (MU) 按 52/53 周财年实际天数（最新季 ${((inv.companies || []).find(c => c.ticker === 'MU')?.latest?.actualPeriodDays) || 91} 天）折算存货周转天数；博通 (AVGO*) 含 VMware 软件成本结构，仅列示表格不绘入周转天数折线图。</div>
        `;
      }
    } else if (STATE.a4Tab === 'equipment') {
      const qSer = eq.quarterlySeries || [];
      const latestEq = qSer[qSer.length - 1] || {};
      const gev = eq.gevRpoLatest || {};
      const powl = eq.powlRpoLatest || {};
      if (a4Chips) {
        const wfeAllVals = (eq.wfe || []).map(c => c.latest && c.latest.revYoyPct).filter(v => v != null).sort((a, b2) => a - b2);
        const wfeAllMed = wfeAllVals.length ? wfeAllVals[Math.floor(wfeAllVals.length / 2)] : null;
        const wfeQ = latestEq.calendarQuarter || '最新季';
        const wfeRep = latestEq.wfeReporting;
        const wfeTotal = (eq.wfe || []).length;
        const wfeChipText = (wfeRep != null && wfeTotal && wfeRep < wfeTotal && wfeAllMed != null)
          ? `晶圆设备 ${wfeQ} 已报${wfeRep}/${wfeTotal}家中位 ${fmtSigned(latestEq.wfeMedianRevYoyPct, 1)}（全${wfeTotal}家最新季中位 ${fmtSigned(wfeAllMed, 1)}）`
          : `晶圆设备中位 ${fmtSigned(latestEq.wfeMedianRevYoyPct, 1)}`;
        a4Chips.innerHTML = [
          latestEq.powerThermalMedianRevYoyPct != null ? `<span class="chip up">电力/散热营收中位 ${fmtSigned(latestEq.powerThermalMedianRevYoyPct, 1)}</span>` : '',
          gev.rpoUsdB != null ? `<span class="chip accent"><abbr class="term" data-tip="GE Vernova 期末待履约合同总额（RPO），反映未来数年电力设备排产刚性">GEV 在手订单</abbr> $${gev.rpoUsdB.toFixed(1)}B (${fmtSigned(gev.rpoYoyPct, 1)})</span>` : '',
          powl.rpoUsdB != null ? `<span class="chip up">POWL 在手订单 $${powl.rpoUsdB.toFixed(1)}B (${fmtSigned(powl.rpoYoyPct, 1)})</span>` : '',
          latestEq.wfeMedianRevYoyPct != null ? `<span class="chip">${esc(wfeChipText)}</span>` : '',
          eq.wfeCaveat ? `<span class="chip warn">${esc(eq.wfeCaveat)}</span>` : '',
        ].filter(Boolean).join('');
      }
      if (a4Chart) {
        C.renderLineChart(a4Chart, {
          series: [
            { name: '电力/散热设备中位同比', color: '#1b5e3f', width: 2.3, points: qSer.filter(r => r.powerThermalMedianRevYoyPct != null).map(r => ({ date: r.calendarQuarter, value: r.powerThermalMedianRevYoyPct })) },
            { name: `GE Vernova 在手订单同比${gev.rpoUsdB != null ? ` ($${gev.rpoUsdB.toFixed(1)}B)` : ''}`, color: '#16425b', width: 2.3, points: qSer.filter(r => r.gevRpoYoyPct != null).map(r => ({ date: r.calendarQuarter, value: r.gevRpoYoyPct, extra: r.gevRpoUsdB ? `($${r.gevRpoUsdB.toFixed(1)}B)` : '' })) },
            { name: '晶圆设备中位同比 (含中国成熟制程)', color: '#b85d19', dashed: true, points: qSer.filter(r => r.wfeMedianRevYoyPct != null).map(r => ({ date: r.calendarQuarter, value: r.wfeMedianRevYoyPct })) },
          ],
          yTitle: '纵轴：营收 / 在手订单同比增速 (%)',
          meta: { freq: '季频', kind: '实测' },
          suffix: '%', decimals: 1, zeroLine: true,
        });
      }
      if (a4Body) {
        const allEq = (eq.powerThermal || []).concat(eq.advPkgTest || []).concat(eq.wfe || []);
        const segLabel = seg => seg === 'power_thermal' ? '电力/散热' : (seg === 'adv_pkg_test' ? '先进封装/测试' : '晶圆设备');
        const segCls = seg => seg === 'power_thermal' ? 'confirmed' : (seg === 'adv_pkg_test' ? 'trend' : 'observing');
        a4Body.innerHTML = `
          <div class="table-wrap compact-table">
            <table>
              <thead>
                <tr><th>公司</th><th>板块</th><th class="num">最新营收同比</th><th class="num">毛利率</th><th class="num"><abbr class="term" data-tip="Remaining Performance Obligations（期末待履约合同总额）">在手订单 (RPO)</abbr></th></tr>
              </thead>
              <tbody>
                ${allEq.map(co => {
                  const lat = co.latest || {};
                  const rpoStr = co.rpoLatest && co.rpoLatest.rpoUsdB != null
                    ? `$${co.rpoLatest.rpoUsdB.toFixed(1)}B (${fmtSigned(co.rpoLatest.rpoYoyPct, 1)})`
                    : (co.segment === 'wfe' || co.segment === 'adv_pkg_test' ? '不计在手订单' : '—');
                  return `
                    <tr>
                      <td><strong>${esc(co.ticker)}</strong> <span style="color:var(--ink-3)">${esc(co.name)}</span></td>
                      <td><span class="badge ${segCls(co.segment)}">${esc(segLabel(co.segment))}</span></td>
                      <td class="num ${signClass(lat.revYoyPct)}"><strong>${fmtSigned(lat.revYoyPct, 1)}</strong></td>
                      <td class="num">${fmt(lat.gmPct, 1, '', '%')}</td>
                      <td class="num">${esc(rpoStr)}</td>
                    </tr>
                  `;
                }).join('')}
              </tbody>
            </table>
          </div>
          <div class="note-muted">披露边界：仅取 SEC 10-Q/10-K 合并口径（含新增 ONTO/TER 先进封装测试与 POWL 开关柜双 RPO 核验），未单拆非 AI 成熟制程占比。</div>
        `;
      }
    } else if (STATE.a4Tab === 'bullwhip' && a4BullPanel) {
      renderA4BullwhipPanel(a4BullPanel, sec.bullwhipTab || {});
    } else if (STATE.a4Tab === 'memory' && a4MemPanel) {
      renderA4MemoryPanel(a4MemPanel, lineA.a4MemorySpreadAudit || {});
    }

    // A5: Silicon Power vs Frontier Campus Power Mismatch (strictly capped at 2026-Q2)
    const mm = lineA.siliconPowerMismatch || {};
    const a5Pill = document.getElementById('a5-trend-pill');
    const a5Mqs = (mm.quarters || []).filter(q => !mm.latestCompleteQuarter || q.sortKey <= mm.latestCompleteQuarter);
    const a5LatQ = a5Mqs.length ? a5Mqs[a5Mqs.length - 1] : {};
    if (a5Pill) {
      const trend = mm.ttmTrend4qPct;
      const trendCls = trend != null ? (trend < 0 ? 'up' : 'down') : '';
      const trendText = trend != null ? `4季滚动较4季前 ${fmtSigned(trend, 1)} (${trend < 0 ? '园区并网追赶' : '错配加剧'})` : '—';
      a5Pill.innerHTML = [
        a5LatQ.singleQuarterRatioMid != null ? `<span class="chip up">最新单季 (${esc(a5LatQ.quarter || '')}): ${Number(a5LatQ.singleQuarterRatioMid).toFixed(2)} 倍（逼近平衡）</span>` : '',
        `<span class="chip accent">过去4季滚动: ${fmt(mm.ttmRatioMid, 2, '', ' 倍')}</span>`,
        `<span class="chip ${trendCls}">${esc(trendText)}</span>`,
        `<span class="chip">敏感带 1.20–1.65x: ${fmt(mm.ttmRatioLow, 2, '', 'x')}–${fmt(mm.ttmRatioHigh, 2, '', 'x')}</span>`,
      ].filter(Boolean).join('');
    }

    const a5Chart = document.getElementById('a5-mismatch-chart');
    if (a5Chart) {
      const mqs = (mm.quarters || []).filter(q => !mm.latestCompleteQuarter || q.sortKey <= mm.latestCompleteQuarter);
      if (STATE.a5Mode === 'ttm') {
        const valid = mqs.filter(q => q.ttmRatioMid != null);
        const lineCol = (mm.ttmTrend4qPct != null && mm.ttmTrend4qPct < 0) ? '#155e63' : '#9e2a2b';
        const lastV = valid.length ? valid[valid.length - 1] : null;
        const peakV = valid.length
          ? valid.reduce((best, q) => (q.ttmRatioMid > best.ttmRatioMid ? q : best), valid[0])
          : null;
        const a5Callouts = [];
        if (peakV && lastV && peakV.sortKey !== lastV.sortKey && peakV.ttmRatioMid > lastV.ttmRatioMid * 1.15) {
          a5Callouts.push({
            type: 'span',
            fromDate: peakV.sortKey,
            fromValue: peakV.ttmRatioMid,
            toDate: lastV.sortKey,
            toValue: lastV.ttmRatioMid,
            text: `${peakV.quarter} ${peakV.ttmRatioMid.toFixed(2)}× → ${lastV.quarter} ${lastV.ttmRatioMid.toFixed(2)}×`,
            color: lineCol,
          });
        } else if (lastV) {
          a5Callouts.push({
            type: 'point',
            date: lastV.sortKey,
            value: lastV.ttmRatioMid,
            text: `${lastV.quarter}: ${lastV.ttmRatioMid.toFixed(2)}×`,
            color: lineCol,
            align: 'right',
          });
        }
        C.renderLineChart(a5Chart, {
          series: [{
            name: '过去4季 芯片系统耗电 ÷ 园区新增并网 (@1.35x)',
            color: lineCol,
            width: 2.5,
            points: valid.map(q => ({
              date: q.sortKey,
              value: q.ttmRatioMid,
              low: q.ttmRatioLow,
              high: q.ttmRatioHigh,
              extra: `[${q.ttmRatioLow.toFixed(2)}–${q.ttmRatioHigh.toFixed(2)}x]`,
            })),
          }],
          yTitle: '纵轴：耗电 ÷ 并网倍数 (×)',
          ratioFormula: '分子：芯片TDP×1.35系统耗电 ÷ 分母：101座园区新增并网(不含Colo)',
          meta: { freq: '季频 · 4季滚动', kind: '推算' },
          band: valid.map(q => ({ date: q.sortKey, low: q.ttmRatioLow, high: q.ttmRatioHigh })),
          bandColor: 'rgba(21, 94, 99, 0.11)',
          refLines: [{ value: 1.0, label: '1.0x 前沿园区自平衡线', color: '#6e685c' }],
          callouts: a5Callouts,
          suffix: 'x', decimals: 2,
        });
      } else {
        const recent = mqs.slice(-10);
        let peakIdx = -1;
        let peakRatio = -1;
        recent.forEach((q, idx) => {
          const r = q.singleQuarterRatioMid != null ? Number(q.singleQuarterRatioMid) : (q.ttmRatioMid != null ? Number(q.ttmRatioMid) : -1);
          if (r > peakRatio) {
            peakRatio = r;
            peakIdx = idx;
          }
        });
        const lastIdx = recent.length - 1;
        const lastQ = lastIdx >= 0 ? recent[lastIdx] : null;
        const peakQ = peakIdx >= 0 ? recent[peakIdx] : null;
        const topCallout = (peakQ && lastQ && lastQ.singleQuarterRatioMid != null && peakRatio > 0 && peakIdx < lastIdx)
          ? {
              text: `${peakQ.quarter} 错配 ${peakRatio.toFixed(1)}× ──↘ ${lastQ.quarter} 单季 ${Number(lastQ.singleQuarterRatioMid).toFixed(2)}×`,
              color: '#155e63',
              fromIndex: peakIdx,
              toIndex: lastIdx,
            }
          : null;
        C.renderGroupedBarChart(a5Chart, {
          groups: recent.map(q => q.quarter),
          series: [
            { name: '芯片侧系统耗电 (TDP×1.35 · GW)', color: '#b85d19', values: recent.map(q => q.chipSystemGwMid) },
            { name: '101座前沿园区新增并网 (GW)', color: '#16425b', values: recent.map(q => q.deltaOperationalItGw) },
          ],
          yTitle: '纵轴：单季新增电力流量 (GW)',
          ratioFormula: '两侧同为 GW 流量（不含 Colo 托管与旧机房改造）',
          meta: { freq: '季频 · 单季流量', kind: '推算' },
          topCallout,
          suffix: ' GW', decimals: 2,
        });
      }
    }
    const a5Note = document.getElementById('a5-scope-note');
    if (a5Note) a5Note.textContent = mm.scopeCaveat || '';
  }

  function renderA3DriftPanel(container, gsm) {
    const isEn = isEnLang();
    const drift = (gsm && gsm.epochDrift) || {};
    const cm = (gsm && gsm.censusMomentum) || {};
    const off = cm.office || {};
    const pwr = cm.power || {};
    const grid = drift.fixedQuarterGrid || [];
    const evs = drift.campusEvents || [];
    if (!grid.length && !off.latestUsdB && !pwr.latestUsdB) {
      container.innerHTML = `<div class="note-muted">${isEn ? 'Grid slippage & construction momentum data unavailable.' : '暂无并网漂移与土建二阶导数据。'}</div>`;
      return;
    }

    const warmupHtml = drift.isWarmup
      ? `<span class="chip warn">${esc(isEn ? (drift.warmupNoteEn || `Archive warmup (${drift.windowDays || 0}d < 90d)`) : (drift.warmupNote || `归档冷启动 (${drift.windowDays || 0}天)`))}</span>`
      : `<span class="chip accent">${isEn ? '90D Standard Drift Window' : '标准 90 天漂移窗口'}</span>`;

    const kindBadge = kind => {
      if (kind === 'SLIPPED') return `<span class="badge diverge">${isEn ? 'Slipped' : '延期/下修'}</span>`;
      return `<span class="badge confirmed">${isEn ? 'Expanded' : '扩容/提速'}</span>`;
    };

    const mkCensusCard = (item, fallbackTitle) => {
      const lbl = isEn ? (item.labelEn || fallbackTitle) : (item.labelZh || fallbackTitle).replace(/\s*\(SAAR\)/gi, '');
      const decel = item.decelStreakMonths || 0;
      const decelCls = decel >= 2 ? 'warn' : 'confirmed';
      const sidTip = item.seriesId ? `美国人口普查局序列 ${item.seriesId}（年化季调口径）` : '';
      return `
        <div class="v5-mini-card">
          <div class="v5-mini-head">
            <span class="v5-mini-title" ${sidTip ? `data-tip="${esc(sidTip)}"` : ''}>${esc(lbl)}</span>
            <span class="badge ${decelCls}">${isEn ? `${decel}m MoM decel` : `月环比 ${decel}连降`}</span>
          </div>
          <div class="v5-kpi-row">
            <span><strong>${fmt(item.latestUsdB, 2, '$', 'B')}</strong> <small>${esc(item.latestMonth || '')}</small></span>
            <span>${isEn ? 'MoM' : '月环比'} <strong class="${signClass(item.momPct)}">${fmtSigned(item.momPct, 2)}</strong></span>
            <span>${isEn ? '3M/3M' : '近3月环比'} <strong>${fmtSigned(item.seq3m3mPct, 2)}</strong></span>
            <span>${isEn ? 'Accel' : '加速度'} <strong class="${item.accel3m3mPp < (item.peakAccel3m3mPp || 0) * 0.6 ? 'warn' : ''}">${fmtSigned(item.accel3m3mPp, 2, 'pp')}</strong></span>
          </div>
          <div class="v5-mini-foot">${isEn ? `Peak 2nd deriv.: ${fmtSigned(item.peakAccel3m3mPp, 2, 'pp')} (${item.peakAccelMonth || '—'}) · YoY ${fmtSigned(item.yoyPct, 1)}` : `加速度峰值 ${fmtSigned(item.peakAccel3m3mPp, 2, 'pp')}（${item.peakAccelMonth || '—'}）· 同比 ${fmtSigned(item.yoyPct, 1)}`}</div>
        </div>
      `;
    };

    container.innerHTML = `
      <div class="v5-panel-head">
        <div class="chips-row">
          ${evTierBadgeHtml('partial', isEn)}
          <span class="chip accent">${isEn ? `Epoch Snapshot Diff: ${drift.baselineSnapshotDate || '—'} → ${drift.asOfDate || '—'}` : `Epoch 固定季排期对比：${drift.baselineSnapshotDate || '—'} → ${drift.asOfDate || '—'}`}</span>
          ${drift.netFixedQuarterDeltaGw != null ? `<span class="chip ${drift.netFixedQuarterDeltaGw < 0 ? 'down' : 'up'}">${isEn ? '2028-Q2 Net Drift' : '2028-Q2 净漂移'} ${fmtSigned(drift.netFixedQuarterDeltaGw, 3, ' GW')}</span>` : ''}
          ${warmupHtml}
        </div>
      </div>

      <div class="v5-two-col">
        <div>
          <div class="sub-label">${isEn ? 'Fixed-Quarter Grid Diff (Eliminates 18M Roll Drift)' : '固定日历季排期变化（消除滚动 18 个月日历漂移）'}</div>
          <div class="table-wrap compact-table">
            <table>
              <thead>
                <tr>
                  <th>${isEn ? 'Target Quarter' : '目标日历季'}</th>
                  <th class="num">${isEn ? 'Baseline GW' : '基线 GW'}</th>
                  <th class="num">${isEn ? 'Current GW' : '当前 GW'}</th>
                  <th class="num">${isEn ? 'Delta GW' : '净漂移 GW'}</th>
                </tr>
              </thead>
              <tbody>
                ${grid.map(g => `
                  <tr>
                    <td><strong>${esc(g.quarter)}</strong></td>
                    <td class="num">${fmt(g.baseItGw, 3)}</td>
                    <td class="num">${fmt(g.curItGw, 3)}</td>
                    <td class="num ${g.deltaItGw < -0.1 ? 'neg' : (g.deltaItGw > 0.1 ? 'pos' : '')}"><strong>${fmtSigned(g.deltaItGw, 3, '')}</strong></td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
          ${evs.length ? `
            <div class="sub-label" style="margin-top:10px">${isEn ? 'Campus-Level Schedule Moves' : '单园区里程碑变动'}</div>
            <div class="v5-event-list">
              ${evs.map(e => `
                <div class="v5-event-item">
                  <span><strong>${esc(e.name)}</strong> <span style="color:var(--ink-3)">(${esc(e.owner)})</span></span>
                  <span style="display:inline-flex;align-items:center;gap:6px">
                    <strong class="${e.deltaTargetItMw < 0 ? 'neg' : 'pos'}" style="font-family:var(--font-mono)">${fmtSigned(e.deltaTargetItMw, 0, ' MW')}</strong>
                    ${kindBadge(e.kind)}
                  </span>
                </div>
              `).join('')}
            </div>
          ` : ''}
        </div>

        <div>
          <div class="sub-label">${isEn ? 'US Census Construction 2nd Derivative (MoM & Δ3M/3M)' : '美国数据中心与电力土建加速度（月环比与近3月环比变动）'}</div>
          <div class="v5-mini-stack">
            ${mkCensusCard(off, 'Office / IDC Construction')}
            ${mkCensusCard(pwr, 'Private Power Construction')}
          </div>
          <div id="a3-census-accel-chart" class="chart mid-compact" style="margin-top:8px"></div>
        </div>
      </div>
    `;

    const accelChartEl = document.getElementById('a3-census-accel-chart');
    if (accelChartEl && C && typeof C.renderLineChart === 'function') {
      const offPts = (off.series || []).slice(-18).filter(p => p.accel3m3mPp != null).map(p => ({ date: p.month, value: p.accel3m3mPp }));
      const pwrPts = (pwr.series || []).slice(-18).filter(p => p.accel3m3mPp != null).map(p => ({ date: p.month, value: p.accel3m3mPp }));
      if (offPts.length || pwrPts.length) {
        C.renderLineChart(accelChartEl, {
          series: [
            { name: isEn ? 'Office/IDC Accel (pp)' : '办公/IDC 土建加速度 (pp)', endLabel: isEn ? 'Office/IDC' : '办公/IDC', color: '#16425b', width: 2.1, points: offPts },
            { name: isEn ? 'Power Accel (pp)' : '电力土建加速度 (pp)', endLabel: isEn ? 'Power' : '电力土建', color: '#b85d19', width: 2.0, dashed: true, points: pwrPts },
          ],
          yTitle: isEn ? 'Y-Axis: 3M/3M Acceleration (pp)' : '纵轴：近3月环比加速度 (百分点)',
          meta: { freq: isEn ? 'Monthly · Census' : '月频 · 美国普查局', kind: isEn ? 'Measured' : '实测' },
          endLabels: true,
          zeroLine: true,
          suffix: 'pp',
          decimals: 1,
        });
      }
    }
  }

  function renderA3FrictionPanel(container, fric) {
    const isEn = isEnLang();
    const auto = (fric && fric.autoSummary) || {};
    const evs = (fric && fric.events) || [];
    const fricTypeLabel = t => {
      const mapZh = {
        grid_queue_milestone: '并网队列里程碑',
        grid_interconnection_delay: '并网审批延迟',
        moratorium_zoning: '禁建令/用地审查',
        community_noise_water: '社区/水电摩擦',
        power_ppa_cancellation: '购电协议变动',
      };
      const mapEn = {
        grid_queue_milestone: 'Grid Queue Milestone',
        grid_interconnection_delay: 'Interconnection Delay',
        moratorium_zoning: 'Moratorium / Zoning',
        community_noise_water: 'Community / Water',
        power_ppa_cancellation: 'PPA Cancellation',
      };
      return (isEn ? mapEn[t] : mapZh[t]) || t;
    };
    const statusLabel = s => {
      if (s === 'active_delay') return isEn ? 'Active Friction' : '活跃摩擦';
      if (s === 'resolved') return isEn ? 'Resolved' : '已缓解';
      return isEn ? 'Monitoring' : '持续跟踪';
    };

    const discTierLbl = tier => {
      const m = {
        REGULATORY_FILING: isEn ? 'Regulatory Filing' : '监管文件',
        SEC_10Q_10K: isEn ? 'SEC Filing' : 'SEC 财报',
        EARNINGS_RELEASE: isEn ? 'Earnings Release' : '业绩公告',
        OFFICIAL_IR_BLOG: isEn ? 'Official Report' : '机构公报',
        VERIFIED_TIER1_PRESS: isEn ? 'Tier-1 Press' : '权威媒体核实',
      };
      return m[tier] || tier || '';
    };

    container.innerHTML = `
      <div class="v5-panel-head">
        <div class="chips-row">
          ${evTierBadgeHtml('partial', isEn)}
          ${evTierBadgeHtml('manual', isEn)}
          ${auto.operationalItGw != null ? `<span class="chip accent">${isEn ? 'Operational IT' : '已投产 IT'} ${auto.operationalItGw.toFixed(2)} GW</span>` : ''}
          ${auto.pipeline18mAddedItGw != null ? `<span class="chip warn">${isEn ? '18M Pipeline' : '未来18个月待建'} +${auto.pipeline18mAddedItGw.toFixed(2)} GW</span>` : ''}
          ${auto.powerConstruction3mSeqPct != null ? `<span class="chip">${isEn ? 'Power 3M/3M' : '电力土建近3月环比'} ${fmtSigned(auto.powerConstruction3mSeqPct, 2)}</span>` : ''}
          <span class="chip down">${isEn ? `Active Delays: ${fric.activeDelayCount || evs.length}` : `活跃摩擦事件 ${fric.activeDelayCount || evs.length} 起`}</span>
        </div>
      </div>
      <div class="v5-guardrail-banner">
        <strong>${isEn ? 'Aggregation Guardrail:' : '口径禁令（严禁加总）：'}</strong>
        ${esc(isEn ? 'Interconnection queues contain speculative duplicate filings — never sum reference capacity across events.' : (fric.sumForbiddenNote || '并网排队含大量重复与投机申报，严禁跨事件直接加总参考装机量。'))}
      </div>
      <div class="events-grid">
        ${evs.length ? evs.map(ev => `
          <div class="event-card">
            <div class="event-card-head">
              <span><strong>${esc(ev.jurisdiction || '—')}</strong></span>
              <span style="display:inline-flex;gap:4px;flex-wrap:wrap">
                <span class="badge observing">${esc(fricTypeLabel(ev.frictionType))}</span>
                <span class="badge ${ev.status === 'active_delay' ? 'watch' : 'confirmed'}">${esc(statusLabel(ev.status))}</span>
              </span>
            </div>
            <div style="font-size:12px;color:var(--ink);line-height:1.48">${esc(isEn ? (ev.scopeNoteEn || ev.scopeNote || '') : (ev.scopeNote || ''))}</div>
            ${ev.sourceExcerpt ? `<div class="event-quote">“${esc(ev.sourceExcerpt)}”</div>` : ''}
            ${ev.falsificationTrigger ? `<div class="v5-falsif-line"><strong>${isEn ? 'Falsification:' : '证伪条件：'}</strong>${esc(isEn ? (ev.falsificationTriggerEn || ev.falsificationTrigger) : ev.falsificationTrigger)}</div>` : ''}
            <div style="display:flex;justify-content:space-between;align-items:center;font-size:11px;color:var(--ink-3)">
              <span>${esc(ev.eventDate || '')} · ${esc(discTierLbl(ev.disclosureTier))}</span>
              ${ev.sourceUrl ? `<a href="${esc(ev.sourceUrl)}" target="_blank" rel="noopener">${isEn ? 'Primary Source ↗' : '一手原文 ↗'}</a>` : ''}
            </div>
          </div>
        `).join('') : `<div class="note-muted">${isEn ? 'No curated physical friction events.' : '暂无物理建设摩擦记录。'}</div>`}
      </div>
    `;
  }

  function renderA4BullwhipPanel(container, bw) {
    const isEn = isEnLang();
    const lat = (bw && bw.latest) || {};
    const qSer = (bw && bw.quarterlySeries) || [];
    if (!qSer.length && lat.volumeMedianRevYoyPct == null) {
      container.innerHTML = `<div class="note-muted">${isEn ? 'Bullwhip equipment split data unavailable.' : '暂无扩产设备牛鞭数据。'}</div>`;
      return;
    }

    const tone = bw.tone || 'watch';
    const statusText = isEn ? (bw.statusLabelEn || 'Late-Cycle Catchup') : (bw.statusLabelZh || '设备冲高 · 关注见顶');
    const formulaNote = isEn ? (bw.formulaNoteEn || '') : (bw.formulaNoteZh || '');

    container.innerHTML = `
      <div class="v5-panel-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          ${evTierBadgeHtml('full', isEn)}
          <span class="stance-state-pill tone-${esc(tone)}">${esc(statusText)}</span>
          <span style="font-family:var(--font-mono);font-size:11px;color:var(--ink-3)">${esc(bw.latestQuarter || '')}</span>
        </div>
        <div class="chips-row" style="margin-top:6px">
          <span class="chip accent">${isEn ? 'Volume Group YoY' : '存量出货组同比'} ${fmtSigned(lat.volumeMedianRevYoyPct, 1)}</span>
          <span class="chip warn">${isEn ? 'Equip Median YoY' : '扩产设备中位同比'} ${fmtSigned(lat.equipMedianRevYoyPct, 1)}</span>
          <span class="chip">${isEn ? 'WFE' : '晶圆设备'} ${fmtSigned(lat.wfeMedianRevYoyPct, 1)}</span>
          <span class="chip up">${isEn ? 'Adv Pkg/Test' : '先进封装测试'} ${fmtSigned(lat.advPkgTestMedianRevYoyPct, 1)}</span>
          <span class="chip">${isEn ? 'Power/Thermal' : '电力散热'} ${fmtSigned(lat.powerThermalMedianRevYoyPct, 1)}</span>
          ${lat.rpoCompositeYoyPct != null ? `<span class="chip up">${isEn ? 'Dual RPO (GEV/POWL)' : '电力双在手订单'} ${fmtSigned(lat.rpoCompositeYoyPct, 1)}</span>` : ''}
        </div>
      </div>
      <div id="chart-a4-bullwhip" class="chart mid-compact"></div>
      <div class="table-wrap compact-table" style="margin-top:8px">
        <table>
          <thead>
            <tr>
              <th>${isEn ? 'Supply Chain Bucket' : '产业链分层'}</th>
              <th>${isEn ? 'SEC Tickers (US-GAAP)' : '美股 SEC 成分'}</th>
              <th class="num nowrap">${isEn ? 'Latest YoY' : '最新季同比'}</th>
              <th class="hide-sm">${isEn ? 'RPO Policy' : '在手订单口径'}</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td><strong>${isEn ? 'Volume / Shipments' : '存量出货组'}</strong></td>
              <td style="font-family:var(--font-mono);font-size:11.5px">${esc((bw.volumeGroupTickers || []).join(' / '))} <span style="color:var(--ink-3)">(${isEn ? 'excl. AVGO' : '剔除含软件 AVGO'})</span></td>
              <td class="num nowrap ${signClass(lat.volumeMedianRevYoyPct)}"><strong>${fmtSigned(lat.volumeMedianRevYoyPct, 1)}</strong></td>
              <td class="hide-sm">${isEn ? 'Consumable demand anchor' : '终端出货基准'}</td>
            </tr>
            <tr>
              <td><strong>${isEn ? 'WFE (Wafer Fab)' : '晶圆制造设备'}</strong></td>
              <td style="font-family:var(--font-mono);font-size:11.5px">${esc(((bw.equipmentBuckets && bw.equipmentBuckets.wfe) || []).join(' / '))}</td>
              <td class="num nowrap ${signClass(lat.wfeMedianRevYoyPct)}"><strong>${fmtSigned(lat.wfeMedianRevYoyPct, 1)}</strong></td>
              <td class="hide-sm">${isEn ? 'No GAAP RPO' : '不披露在手订单'}</td>
            </tr>
            <tr>
              <td><strong>${isEn ? 'Adv. Pkg & Test' : '先进封装与测试'}</strong></td>
              <td style="font-family:var(--font-mono);font-size:11.5px">${esc(((bw.equipmentBuckets && bw.equipmentBuckets.adv_pkg_test) || []).join(' / '))}</td>
              <td class="num nowrap ${signClass(lat.advPkgTestMedianRevYoyPct)}"><strong>${fmtSigned(lat.advPkgTestMedianRevYoyPct, 1)}</strong></td>
              <td class="hide-sm">${isEn ? 'No GAAP RPO' : '不披露在手订单'}</td>
            </tr>
            <tr>
              <td><strong>${isEn ? 'Power & Thermal' : '电力与散热设备'}</strong></td>
              <td style="font-family:var(--font-mono);font-size:11.5px">${esc(((bw.equipmentBuckets && bw.equipmentBuckets.power_thermal) || []).join(' / '))}</td>
              <td class="num nowrap ${signClass(lat.powerThermalMedianRevYoyPct)}"><strong>${fmtSigned(lat.powerThermalMedianRevYoyPct, 1)}</strong></td>
              <td class="hide-sm">GEV ${fmtSigned(lat.gevRpoYoyPct, 1)} · POWL ${fmtSigned(lat.powlRpoYoyPct, 1)}</td>
            </tr>
          </tbody>
        </table>
      </div>
      ${formulaNote ? `<div class="note-muted">${esc(formulaNote)}</div>` : ''}
    `;

    const chartEl = document.getElementById('chart-a4-bullwhip');
    if (chartEl && qSer.length) {
      const quarters = qSer.map(r => r.calendarQuarter);
      const bullSeries = [
        { id: 'volume', label: isEn ? 'Volume Group YoY' : '存量出货组同比', color: '#16425b', values: qSer.map(r => r.volumeMedianRevYoyPct) },
        { id: 'equip', label: isEn ? 'Equipment Median YoY' : '扩产设备中位同比', color: '#b85d19', values: qSer.map(r => r.equipMedianRevYoyPct) },
        { id: 'adv_pkg', label: isEn ? 'Adv Pkg/Test (ONTO/TER)' : '先进封装测试', color: '#1b5e3f', dashed: true, values: qSer.map(r => r.advPkgTestMedianRevYoyPct) },
        { id: 'power', label: isEn ? 'Power/Thermal' : '电力散热设备', color: '#5c4d7d', dashed: true, values: qSer.map(r => r.powerThermalMedianRevYoyPct) },
      ];
      const vc = v5Charts();
      if (typeof vc.renderBullwhipChart === 'function') {
        vc.renderBullwhipChart(chartEl, { quarters, series: bullSeries, unit: '%', zeroLine: true, isEn });
      } else if (C && typeof C.renderLineChart === 'function') {
        C.renderLineChart(chartEl, {
          series: bullSeries.map(s => ({
            name: s.label,
            endLabel: s.label,
            color: s.color,
            dashed: s.dashed,
            width: s.dashed ? 1.7 : 2.3,
            points: quarters.map((q, i) => ({ date: q, value: s.values[i] })).filter(p => p.value != null),
          })),
          endLabels: true,
          suffix: '%',
          decimals: 1,
          zeroLine: true,
        });
      }
    }
  }

  function renderA4MemoryPanel(container, mem) {
    const isEn = isEnLang();
    const secH = (mem && mem.secHardAnchors) || {};
    const ppi = (mem && mem.fredPpiProxy) || {};
    const snaps = (mem && mem.curatedSpotContractSnapshots) || [];
    const dirLabel = d => {
      if (d === 'contract_premium_extreme') return isEn ? 'Extreme Contract Premium' : '合约极端溢价';
      if (d === 'spot_below_contract_widening') return isEn ? 'Spot Below Contract (Widening)' : '现货倒挂加深';
      return isEn ? 'Balanced Spread' : '价差趋稳';
    };

    const memTypeLbl = t => {
      if (t === 'DRAM_HBM') return isEn ? 'DRAM / HBM' : 'DRAM / HBM 内存';
      if (t === 'NAND_Flash') return isEn ? 'NAND Flash' : 'NAND 闪存';
      return t || 'Memory';
    };
    const memTierLbl = t => {
      if (t === 'SEC_10Q_10K') return isEn ? 'SEC Filing' : 'SEC 财报';
      if (t === 'OFFICIAL_IR_BLOG') return isEn ? 'Industry Report' : '机构公报';
      return t || '';
    };

    container.innerHTML = `
      <div class="v5-panel-head">
        <div class="chips-row">
          ${evTierBadgeHtml('full', isEn)}
          <span class="chip up">${isEn ? 'MU GAAP GM' : '美光毛利率'} ${fmt(secH.muLatestGmPct, 2, '', '%')} (${secH.muGmQoqBp != null ? fmtSigned(secH.muGmQoqBp, 0, isEn ? 'bp' : '基点') : '—'})</span>
          <span class="chip accent">${isEn ? 'MU DIO' : '美光存货周转'} ${fmt(secH.muDioDays, 1, '', isEn ? 'd' : '天')} (${secH.muDioQoqDays != null ? fmtSigned(secH.muDioQoqDays, 1, isEn ? 'd' : '天') : '—'})</span>
          <span class="chip">${isEn ? 'MU Rev YoY' : '美光营收同比'} ${fmtSigned(secH.muRevYoyPct, 1)}</span>
          ${ppi.yoyPct != null ? `${evTierBadgeHtml('proxy', isEn)} <span class="chip">${isEn ? 'Semiconductor PPI' : '半导体出厂价同比'} ${fmtSigned(ppi.yoyPct, 1)}</span>` : ''}
        </div>
      </div>
      <div class="sub-label" style="margin-top:6px">${isEn ? 'Curated Spot vs. Contract Snapshots (No Paywalled Scraping)' : '人工核验现货 vs 合约背离快照（拒绝爬取付费价表）'} ${evTierBadgeHtml('manual', isEn)}</div>
      <div class="events-grid">
        ${snaps.length ? snaps.map(s => `
          <div class="event-card">
            <div class="event-card-head">
              <span><strong>${esc(memTypeLbl(s.memoryType))}</strong> · ${esc(s.asOfDate || '')}</span>
              <span class="badge ${s.spreadDirection === 'spot_below_contract_widening' ? 'watch' : 'confirmed'}">${esc(dirLabel(s.spreadDirection))}</span>
            </div>
            <div style="font-size:11.5px;color:var(--ink-2)"><strong>${isEn ? 'Spot:' : '现货层：'}</strong>${esc(isEn ? (s.spotChgNoteEn || s.spotChgNote || '—') : (s.spotChgNote || '—'))}</div>
            <div style="font-size:11.5px;color:var(--ink)"><strong>${isEn ? 'Contract:' : '合约层：'}</strong>${esc(isEn ? (s.contractChgNoteEn || s.contractChgNote || '—') : (s.contractChgNote || '—'))}</div>
            ${s.sourceExcerpt ? `<div class="event-quote">“${esc(s.sourceExcerpt)}”</div>` : ''}
            ${s.falsificationTrigger ? `<div class="v5-falsif-line"><strong>${isEn ? 'Falsification:' : '证伪条件：'}</strong>${esc(isEn ? (s.falsificationTriggerEn || s.falsificationTrigger) : s.falsificationTrigger)}</div>` : ''}
            <div style="display:flex;justify-content:space-between;align-items:center;font-size:11px;color:var(--ink-3)">
              <span>${esc(memTierLbl(s.disclosureTier))}</span>
              ${s.sourceUrl ? `<a href="${esc(s.sourceUrl)}" target="_blank" rel="noopener">${isEn ? 'Primary Source ↗' : '一手原文 ↗'}</a>` : ''}
            </div>
          </div>
        `).join('') : `<div class="note-muted">${isEn ? 'No curated spot-contract snapshots yet.' : '暂无存储现货-合约快照记录。'}</div>`}
      </div>
    `;
  }

  // ── Layer 2B: Line B (B1 5-Card Desk, B2 Basis/Term, B3 Avail, B4/B5 Hyperscaler) ─
  function renderLineB() {
    const b = STORE.lineB || {};
    renderTier0(b.stance, 'line-b-stance', 'line-b-head-badge');
    renderB1Desk();
    renderB2Basis();
    renderB3Availability();
    renderB4B5Hyperscaler();
    renderB6Credit();
  }

  function renderB1Desk() {
    const b = STORE.lineB || {};
    const b1 = b.b1PricingDesk || {};
    const cardsMap = b1.cards || {};
    const order = b1.cardOrder || ['H100', 'H200', 'B200', 'B300', 'A100'];

    // 0-Click 5-Card Pricing Ladder
    const ladderEl = document.getElementById('b1-ladder');
    if (ladderEl) {
      ladderEl.innerHTML = order.map(gpu => {
        const c = cardsMap[gpu];
        if (!c) return '';
        const hsDisc = c.hyperscalerAnchor && c.hyperscalerAnchor.neocloudDiscountVsHyperscalerPct;
        const spot = c.spot || {};
        const spotTxt = spot.insufficientSample
          ? 'Spot 样本不足'
          : `Spot7D ${fmtSigned(spot.discount7dMedianPct, 1)}`;
        const pbTxt = c.payback && c.payback.odAt70Months != null
          ? `70%回本 ${c.payback.odAt70Months.toFixed(1)}个月`
          : '老卡不计回本';
        const showPrice = STATE.b1Mode === 'spot'
          ? (spot.insufficientSample ? '样本不足' : fmt(spot.median, 2, '$', '/h'))
          : fmt(c.median, 2, '$', '/h');
        const t2Badge = STATE.b1Mode === 'spot'
          ? `<span class="badge ${spot.insufficientSample ? 'watch' : 'observing'}">配对${spot.matchedProviderCount || 0}家</span>`
          : (c.usedTier2Backup ? '<span class="badge watch">含Tier-2补位</span>' : `<span class="badge observing">${c.providerCount || 0}家</span>`);
        const metaRow1 = STATE.b1Mode === 'spot'
          ? (spot.insufficientSample ? '同商配对 <3家' : `较按需 ${fmtSigned(spot.discount7dMedianPct, 1)}`)
          : `vs巨头 ${hsDisc != null ? fmtSigned(hsDisc, 1) : '—'}`;
        const metaRow2 = STATE.b1Mode === 'spot'
          ? `按需中位 ${fmt(c.median, 2, '$', '/h')}`
          : spotTxt;
        return `
          <button type="button" class="ladder-card${gpu === STATE.b1Gpu ? ' active' : ''}" data-b1-gpu="${esc(gpu)}">
            <div class="ladder-head">
              <span class="ladder-gpu">${esc(gpu)}</span>
              ${t2Badge}
            </div>
            <div class="ladder-price">${esc(showPrice)}</div>
            <div class="ladder-meta">
              <span>${esc(metaRow1)}</span>
              <span>${esc(metaRow2)}</span>
              <span>${esc(pbTxt)}</span>
            </div>
          </button>
        `;
      }).join('');
    }

    // Wire 17-col CSV receipt download for currently selected GPU
    const dlBtn = document.getElementById('download-receipt-btn');
    if (dlBtn) {
      const landCards = (STORE.landscape && STORE.landscape.cards) || [];
      const lCard = landCards.find(x => x.id === STATE.b1Gpu) || landCards[0];
      dlBtn.disabled = !(lCard && lCard.receipt);
      dlBtn.onclick = () => {
        const res = _landscapeReceipt(lCard);
        if (!res) return;
        const blob = new Blob([res.csv], { type: 'text/csv;charset=utf-8;' });
        const a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = res.filename;
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 1500);
      };
    }

    const card = cardsMap[STATE.b1Gpu] || cardsMap.H100;
    const subEl = document.getElementById('b1-subcontrols');
    const panelEl = document.getElementById('b1-panel');
    if (!card || !panelEl) return;

    if (STATE.b1View === 'trend') {
      const hs = card.hyperscalerAnchor || {};
      const rb30 = card.repricingBreadth30d || {};
      const rb90 = card.repricingBreadth90d || {};
      if (subEl) {
        if (STATE.b1Mode === 'spot') {
          const sp = card.spot || {};
          subEl.innerHTML = [
            `<span class="chip accent">${esc(card.gpu)} · 竞价 Spot 中位 ${sp.insufficientSample ? '样本不足' : fmt(sp.median, 2, '$', '/hr')}</span>`,
            !sp.insufficientSample && sp.discount7dMedianPct != null ? `<span class="chip warn">同商7天滚动折价 ${fmtSigned(sp.discount7dMedianPct, 1)}（配对 ${sp.matchedProviderCount || 0} 家）</span>` : '',
            `<span class="chip">同期按需中位 ${fmt(card.median, 2, '$', '/hr')}</span>`,
          ].filter(Boolean).join('');
        } else {
          subEl.innerHTML = [
            `<span class="chip accent">${esc(card.gpu)} · ${esc(card.primaryLabel || 'Tier-1 中位')} ${fmt(card.median, 2, '$', '/hr')}</span>`,
            hs.median != null ? `<span class="chip">巨头挂牌中位 $${hs.median.toFixed(2)}/hr (${fmtSigned(hs.neocloudDiscountVsHyperscalerPct, 1)})</span>` : '',
            rb30.activeDenominator ? `<span class="chip ${rb30.up > rb30.down ? 'up' : ''}">近30天调价 ↑${rb30.up}/↓${rb30.down} (活跃${rb30.activeDenominator}家)</span>` : '',
            rb90.activeDenominator ? `<span class="chip">近90天调价 ↑${rb90.up}/↓${rb90.down} · 剔除合约粘性</span>` : '',
            card.locfCount > 0 ? `<span class="chip"><abbr class="term" data-tip="某云商当日接口短暂缺口时，最多沿用2天内最近有效报价以维持面板稳定">沿用近2天报价</abbr> ${card.locfCount}家</span>` : '',
          ].filter(Boolean).join('');
        }
      }
      const offers = card.offers || {};
      const t1 = offers.tier1 || [];
      const t2 = offers.tier2 || [];
      const mkt = offers.marketplace || [];
      const renderOfferRows = (list, tierLabel, isMuted) => list.map(o => {
        const tagBadges = (o.tags || []).map(t => `<span class="badge watch">${esc(t)}</span>`).join(' ');
        const locfTag = o.locf ? ` <span class="badge observing" data-tip="当日抓取缺口，沿用近${o.locfValidDays || 2}天内最近报价">沿用${o.locfValidDays || ''}天前</span>` : '';
        return `
          <tr class="${isMuted ? 'row-muted' : ''}">
            <td><strong>${esc(o.display || o.provider)}</strong> ${tagBadges}${locfTag}</td>
            <td><span class="badge ${tierLabel === 'Tier-1' ? 'confirmed' : (tierLabel === 'Marketplace' ? 'diverge' : 'observing')}">${esc(tierLabel)}</span></td>
            <td class="num"><strong>${fmt(o.value, 2, '$')}</strong></td>
          </tr>
        `;
      }).join('');

      panelEl.innerHTML = `
        <div class="b1-split">
          <div>
            <div class="sub-label">${esc(card.gpu)} · ${STATE.b1Mode === 'spot' ? '竞价 Spot 日度中位价' : '头部专业算力云中位 + 四分位区间 (P25–P75)'}（美元/卡·小时）</div>
            <div id="b1-trend-chart" class="chart compact"></div>
          </div>
          <div>
            <div class="sub-label">${esc(card.gpu)} 实时供应商分层报价（Tier-1 参与中位 · Marketplace 独立隔离）</div>
            <div class="table-wrap offers-table">
              <table>
                <thead><tr><th>云商 / 标签</th><th>分层</th><th class="num">单价 ($/hr)</th></tr></thead>
                <tbody>
                  ${renderOfferRows(t1, 'Tier-1', false)}
                  ${renderOfferRows(t2, 'Tier-2', true)}
                  ${renderOfferRows(mkt, 'Marketplace', true)}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      `;

      const chartEl = document.getElementById('b1-trend-chart');
      if (STATE.b1Mode === 'spot') {
        const sRows = filterByWindow((card.spot && card.spot.series) || [], 'date').filter(r => r.spotMedian != null);
        C.renderLineChart(chartEl, {
          series: [{ name: `${card.gpu} Spot 中位价`, color: '#b85d19', width: 2.2, points: sRows.map(r => ({ date: r.date, value: r.spotMedian, extra: `(匹配${r.matchedCount}家)` })) }],
          prefix: '$', suffix: '/hr', decimals: 2, bridgeGaps: true, events: activeEvents(),
          emptyText: `${card.gpu} 暂无 Spot 序列报价`,
        });
      } else {
        const rows = filterByWindow(card.series || [], 'date');
        const refLines = hs.median != null ? [{ value: hs.median, label: `巨头挂牌 $${hs.median.toFixed(2)}`, color: '#5c4d7d', includeInDomain: false }] : [];
        const lineSeries = [{
          name: `${card.gpu} Tier-1 纯正中位`,
          color: '#16425b',
          width: 2.3,
          points: rows.map(r => ({ date: r.date, value: r.value, low: r.p25, high: r.p75, extra: `(${r.providerCount}家)` })),
        }];
        let chartEvents = activeEvents();
        const frozenHist = b.frozenGpuHistory || {};
        const histRows = (frozenHist.byGpu && frozenHist.byGpu[card.gpu] && frozenHist.byGpu[card.gpu].neocloud) || [];
        if (STATE.b1ShowHistory && histRows.length) {
          lineSeries.unshift({
            name: `${card.gpu} 2023–26-06 历史重建挂牌 (冻结口径)`,
            color: '#7a7265',
            width: 1.8,
            dashed: true,
            points: histRows.map(r => ({ date: r.date, value: r.value, extra: `(${r.nProviders || 1}家·历史锚)` })),
          });
          chartEvents = [{ date: '2026-07-01', label: '历史|自采分界', color: '#8b2635' }].concat(chartEvents || []);
        }
        C.renderLineChart(chartEl, {
          series: lineSeries,
          band: rows.filter(r => r.p25 != null && r.p75 != null).map(r => ({ date: r.date, low: r.p25, high: r.p75 })),
          refLines,
          prefix: '$', suffix: '/hr', decimals: 2, bridgeGaps: !STATE.b1ShowHistory, events: chartEvents,
        });
      }
    } else if (STATE.b1View === 'compare') {
      if (subEl) {
        subEl.innerHTML = `
          <div class="seg-group" id="b1-compare-sub">
            <button type="button" data-sub="prices" class="${STATE.b1CompareSub === 'prices' ? 'active' : ''}">5卡日度租金 ($/hr)</button>
            <button type="button" data-sub="premium" class="${STATE.b1CompareSub === 'premium' ? 'active' : ''}">代际溢价 (vs H100)</button>
          </div>
          <span class="chip">同时对比 H100 / H200 / B200 / B300 / A100 实时租金曲线</span>
        `;
      }
      panelEl.innerHTML = `<div id="b1-compare-chart" class="chart compact"></div>`;
      const chartEl = document.getElementById('b1-compare-chart');
      if (STATE.b1CompareSub === 'prices') {
        const series = order.map((g, i) => {
          const rows = filterByWindow((cardsMap[g] && cardsMap[g].series) || [], 'date');
          return {
            name: g,
            endLabel: g,
            color: C.PALETTE[i % C.PALETTE.length],
            width: g === STATE.b1Gpu ? 2.6 : 1.7,
            points: rows.map(r => ({ date: r.date, value: r.value, extra: `(${r.providerCount}家)` })),
          };
        });
        C.renderLineChart(chartEl, { series, endLabels: true, prefix: '$', suffix: '/hr', decimals: 2, bridgeGaps: true, events: activeEvents() });
      } else {
        const premRows = filterByWindow(b.gpuPremium || [], 'date');
        C.renderLineChart(chartEl, {
          series: ['H200 / H100', 'B200 / H100'].map((s, i) => ({
            name: s, endLabel: s.replace(/\s+/g, ''), color: C.PALETTE[i + 1], width: 2.2,
            points: premRows.filter(r => r.series === s).map(r => ({ date: r.date, value: r.value })),
          })),
          endLabels: true,
          suffix: 'x', decimals: 2, bridgeGaps: true,
        });
      }
    } else if (STATE.b1View === 'payback') {
      const h100Dual = cardsMap.H100 && cardsMap.H100.payback && cardsMap.H100.payback.dualReadout;
      const uKeyPreview = `u${STATE.b1PaybackUtil}`;
      const b200ActivePb = cardsMap.B200 && cardsMap.B200.payback && cardsMap.B200.payback.monthsByUtil && cardsMap.B200.payback.monthsByUtil[uKeyPreview];
      const h100ActivePb = cardsMap.H100 && cardsMap.H100.payback && cardsMap.H100.payback.monthsByUtil && cardsMap.H100.payback.monthsByUtil[uKeyPreview];
      if (subEl) {
        subEl.innerHTML = `
          <div class="seg-group" id="b1-util-tabs">
            <button type="button" data-util="60" class="${STATE.b1PaybackUtil === 60 ? 'active' : ''}">60% 利用率</button>
            <button type="button" data-util="70" class="${STATE.b1PaybackUtil === 70 ? 'active' : ''}">70% 利用率</button>
            <button type="button" data-util="80" class="${STATE.b1PaybackUtil === 80 ? 'active' : ''}">80% 利用率</button>
          </div>
          <span class="chip accent">@${STATE.b1PaybackUtil}% 利用率：H100 ${h100ActivePb != null ? h100ActivePb.toFixed(1) + '个月' : '—'} · B200 ${b200ActivePb != null ? b200ActivePb.toFixed(1) + '个月' : '—'}</span>
          ${h100Dual ? `<span class="chip">H100 1年合约@85% ${h100Dual.contract1yPaybackMonths.toFixed(1)}个月</span>` : ''}
          <span class="chip warn">36个月警戒红线 · A100 老卡不计回本</span>
        `;
      }
      panelEl.innerHTML = `
        <div id="b1-payback-chart" class="chart compact"></div>
        <div class="note-muted">显式假设（C5）：无杠杆全额现金口径；[假设] 机房电费/运维 $0.50–$0.75/hr（按主流高功率液冷/风冷机柜均摊）；[假设] 36 个月经济红线对应旗舰 GPU 约 3 年代际换代与残值衰减周期；若计入算力云常见 10%–14% 债务融资利息，实际杠杆回本周期需再拉长约 5–9 个月。</div>
      `;
      const pbGpus = ['H100', 'H200', 'B200', 'B300']; // Exclude A100
      const uKey = `u${STATE.b1PaybackUtil}`;
      const vals = pbGpus.map(g => {
        const pb = cardsMap[g] && cardsMap[g].payback;
        return (pb && pb.monthsByUtil && pb.monthsByUtil[uKey] != null) ? pb.monthsByUtil[uKey] : null;
      });
      C.renderBarChart(document.getElementById('b1-payback-chart'), {
        groups: pbGpus,
        label: `全口径回本周期（@${STATE.b1PaybackUtil}% 利用率）`,
        yTitle: '纵轴：静态回本周期 (个月)',
        ratioFormula: '口径：整机成本 ÷ [(租金×利用率 − 固定运维) × 730h]',
        meta: { freq: '截面模型', kind: '推算' },
        values: vals,
        colors: vals.map(v => v != null && v > 36 ? '#9e2a2b' : (v != null && v > 26 ? '#b85d19' : '#1b5e3f')),
        groupNotes: pbGpus.map(g => {
          const pb = cardsMap[g] && cardsMap[g].payback;
          if (!pb) return '';
          return `租金 $${pb.rateUsdHr}/hr · 整机成本 $${(pb.capexUsd / 1000).toFixed(0)}k · 固定运维 $${pb.fixedOpexUsdHr}/hr`;
        }),
        refLines: [{ value: 36, label: '36个月 经济红线', color: '#9e2a2b' }],
        suffix: '个月', decimals: 1,
      });
    } else if (STATE.b1View === 'spot') {
      const spot = card.spot || {};
      if (subEl) {
        subEl.innerHTML = [
          `<span class="chip accent">${esc(card.gpu)} 同商配对 (剔除巨头 · 门槛 n≥${spot.minMatchedGate || 3})</span>`,
          spot.insufficientSample
            ? `<span class="chip warn">样本不足 (当前匹配 n=${spot.matchedProviderCount || 0})</span>`
            : `<span class="chip up">7D 滚动中位折价 ${fmtSigned(spot.discount7dMedianPct, 1)} (当日 ${fmtSigned(spot.rawDiscountPct, 1)})</span>`,
        ].join('');
      }
      if (spot.insufficientSample) {
        panelEl.innerHTML = `<div class="chart-empty" style="height:175px">${esc(card.gpu)} 当前同商配对 Spot 样本仅 n=${spot.matchedProviderCount || 0}（低于 n≥3 统计门槛），暂不输出折价曲线，避免单商波动误导。</div>`;
      } else {
        const pairs = spot.matchedPairs || [];
        panelEl.innerHTML = `
          <div class="b1-split">
            <div>
              <div class="sub-label">${esc(card.gpu)} 同商配对 Spot 7D 滚动折价 (%)</div>
              <div id="b1-spot-chart" class="chart compact"></div>
            </div>
            <div>
              <div class="sub-label">最新同商配对明细 (${esc(spot.asOf || '')})</div>
              <div class="table-wrap offers-table-sm">
                <table>
                  <thead><tr><th>云商</th><th class="num">Spot</th><th class="num">On-Demand</th><th class="num">折价%</th></tr></thead>
                  <tbody>
                    ${pairs.map(p => `
                      <tr>
                        <td><strong>${esc(p.provider)}</strong></td>
                        <td class="num">${fmt(p.spot, 2, '$')}</td>
                        <td class="num">${fmt(p.onDemand, 2, '$')}</td>
                        <td class="num neg">${fmtSigned(p.discountPct, 1)}</td>
                      </tr>
                    `).join('')}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        `;
        const sRows = filterByWindow(spot.series || [], 'date').filter(r => !r.insufficientSample && r.discount7dMedianPct != null);
        C.renderLineChart(document.getElementById('b1-spot-chart'), {
          series: [{
            name: `${card.gpu} Spot 7D 滚动折价%`,
            color: '#b85d19',
            width: 2.2,
            points: sRows.map(r => ({ date: r.date, value: r.discount7dMedianPct, extra: `(n=${r.matchedCount})` })),
          }],
          suffix: '%', decimals: 1, zeroLine: true, bridgeGaps: true,
        });
      }
    }
  }

  function renderB2Basis() {
    const b2 = (STORE.lineB && STORE.lineB.b2Basis) || {};
    const ctrls = document.getElementById('b2-basis-ctrls');
    const pillsEl = document.getElementById('b2-pills');
    const chartEl = document.getElementById('b2-chart');
    const noteEl = document.getElementById('b2-note');
    if (!chartEl) return;

    if (STATE.b2View === 'basis') {
      if (ctrls) ctrls.hidden = false;
      const g = (b2.byGpu && b2.byGpu[STATE.b2Gpu]) || {};
      const rows = filterByWindow(g.series || [], 'date');
      if (pillsEl) {
        const sb = g.latestShadowBasisPct;
        const sbCls = sb != null && sb < -15 ? 'warn' : (sb != null && sb > 10 ? 'up' : '');
        pillsEl.innerHTML = [
          `<span class="chip accent"><abbr class="term" data-tip="固定跟踪同一组头部专业算力云，单日抓取缺口最多沿用3天内报价，避免样本进出导致指数跳变">头部云固定面板 (${(g.members || []).length}家 · ≤3天沿用)</abbr></span>`,
          sb != null ? `<span class="chip ${sbCls}"><abbr class="term" data-tip="真实大单成交指数 (Ornn OCPI) ÷ 头部云公开挂牌中位价 − 1；负值说明大单真实成交价低于公开挂牌价">实成交折溢价</abbr>: ${fmtSigned(sb, 1)}</span>` : '',
          g.ornnChange30dPct != null ? `<span class="chip ${g.ornnChange30dPct < -5 ? 'warn' : ''}">Ornn 30D ${fmtSigned(g.ornnChange30dPct, 1)}</span>` : '',
          g.tier1Change90dPct != null ? `<span class="chip">近90天挂牌 ${fmtSigned(g.tier1Change90dPct, 1)}</span>` : '',
        ].filter(Boolean).join('');
      }
      if (STATE.b2Unit === 'base100') {
        const ornnPts = rows.filter(r => r.ornnBase100 != null);
        const b2Callouts = [];
        if (ornnPts.length >= 2) {
          const peakPt = ornnPts.reduce((best, r) => (r.ornnBase100 > best.ornnBase100 ? r : best), ornnPts[0]);
          const lastPt = ornnPts[ornnPts.length - 1];
          const dropPct = peakPt.ornnBase100 > 0 ? ((lastPt.ornnBase100 / peakPt.ornnBase100) - 1) * 100 : 0;
          if (peakPt.date !== lastPt.date && dropPct <= -5) {
            b2Callouts.push({
              type: 'span',
              fromDate: peakPt.date,
              fromValue: peakPt.ornnBase100,
              toDate: lastPt.date,
              toValue: lastPt.ornnBase100,
              text: `${peakPt.date.slice(5)} 实成交峰值 → 现 ${dropPct.toFixed(1)}%`,
              color: '#9e2a2b',
            });
          }
        }
        C.renderLineChart(chartEl, {
          series: [
            { name: `${STATE.b2Gpu} 公开挂牌 (头部云)`, endLabel: '公开挂牌', color: '#16425b', width: 2.3, points: rows.filter(r => r.tier1Base100 != null).map(r => ({ date: r.date, value: r.tier1Base100, extra: r.locfCount != null ? `(沿用:${r.locfCount})` : '' })) },
            { name: 'Ornn 实成交指数', endLabel: 'Ornn实成交', color: '#155e63', width: 2.2, points: ornnPts.map(r => ({ date: r.date, value: r.ornnBase100 })) },
            { name: 'SemiAnalysis 综合价', endLabel: '综合价', color: '#b85d19', dashed: true, points: rows.filter(r => r.semiBase100 != null).map(r => ({ date: r.date, value: r.semiBase100 })) },
          ],
          yTitle: '纵轴：归一化价格指数 (共同起点=100)',
          meta: { freq: '日频', kind: '实测' },
          endLabels: true,
          callouts: b2Callouts,
          decimals: 1, bridgeGaps: true, events: activeEvents(),
        });
      } else if (STATE.b2Unit === 'usd') {
        const ornnPts = rows.filter(r => r.ornnUsdHr != null);
        const b2Callouts = [];
        if (ornnPts.length >= 2) {
          const peakPt = ornnPts.reduce((best, r) => (r.ornnUsdHr > best.ornnUsdHr ? r : best), ornnPts[0]);
          const lastPt = ornnPts[ornnPts.length - 1];
          const dropPct = peakPt.ornnUsdHr > 0 ? ((lastPt.ornnUsdHr / peakPt.ornnUsdHr) - 1) * 100 : 0;
          if (peakPt.date !== lastPt.date && dropPct <= -5) {
            b2Callouts.push({
              type: 'span',
              fromDate: peakPt.date,
              fromValue: peakPt.ornnUsdHr,
              toDate: lastPt.date,
              toValue: lastPt.ornnUsdHr,
              text: `${peakPt.date.slice(5)} 峰值 $${peakPt.ornnUsdHr.toFixed(2)} → 现 $${lastPt.ornnUsdHr.toFixed(2)} (${dropPct.toFixed(1)}%)`,
              color: '#9e2a2b',
            });
          }
        }
        C.renderLineChart(chartEl, {
          series: [
            { name: `${STATE.b2Gpu} 公开挂牌 ($/hr)`, endLabel: '公开挂牌', color: '#16425b', width: 2.3, points: rows.filter(r => r.tier1UsdHr != null).map(r => ({ date: r.date, value: r.tier1UsdHr, extra: r.locfCount != null ? `(沿用:${r.locfCount})` : '' })) },
            { name: 'Ornn 实成交 ($/hr)', endLabel: 'Ornn实成交', color: '#155e63', width: 2.2, points: ornnPts.map(r => ({ date: r.date, value: r.ornnUsdHr })) },
            { name: 'SemiAnalysis 综合价 ($/hr)', endLabel: '综合价', color: '#b85d19', dashed: true, points: rows.filter(r => r.semiUsdHr != null).map(r => ({ date: r.date, value: r.semiUsdHr })) },
          ],
          yTitle: `纵轴：${STATE.b2Gpu} 时租单价 ($/GPU·小时)`,
          meta: { freq: '日频', kind: '实测' },
          endLabels: true,
          callouts: b2Callouts,
          prefix: '$', suffix: '/hr', decimals: 2, bridgeGaps: true, events: activeEvents(),
        });
      } else {
        const sbPts = rows.filter(r => r.shadowBasisPct != null);
        const lastSb = sbPts.length ? sbPts[sbPts.length - 1] : null;
        C.renderLineChart(chartEl, {
          series: [{
            name: `${STATE.b2Gpu} 实成交基差 (实成交 ÷ 公开挂牌 − 1)`,
            color: '#9a4d12',
            width: 2.2,
            points: sbPts.map(r => ({ date: r.date, value: r.shadowBasisPct })),
          }],
          yTitle: '纵轴：实成交相对挂牌折溢价 (%)',
          ratioFormula: '口径：Ornn 实成交指数 ÷ 头部云公开挂牌 − 1',
          meta: { freq: '日频', kind: '实测' },
          dangerZoneBelow: { value: 0, label: '▼ 实成交贴水区（大单低于挂牌价）' },
          callouts: lastSb ? [{
            type: 'point',
            date: lastSb.date,
            value: lastSb.shadowBasisPct,
            text: `最新基差 ${fmtSigned(lastSb.shadowBasisPct, 1)}`,
            color: lastSb.shadowBasisPct < 0 ? '#9e2a2b' : '#1b5e3f',
            align: 'right',
          }] : [],
          suffix: '%', decimals: 1, zeroLine: true, bridgeGaps: true,
        });
      }
      if (noteEl) {
        noteEl.textContent = `面板成员：${(g.memberDisplayNames || g.members || []).join(' / ')}（共同起点 ${g.commonStart || '—'}；负基差代表真实大单成交低于公开挂牌价）。`;
      }
    } else {
      if (ctrls) ctrls.hidden = true;
      const ts = b2.termStructure || {};
      const latest1y = ts.latestContract1y || {};
      if (pillsEl) {
        pillsEl.innerHTML = [
          ts.odTo1yRatio != null ? `<span class="chip ${ts.isBackwardation ? 'warn' : 'up'}">按需价 ÷ 1年合约 = ${ts.odTo1yRatio.toFixed(2)}倍 (${ts.isBackwardation ? '近贵远便宜·贴水' : '远贵近便宜·升水'})</span>` : '',
          latest1y.mid != null ? `<span class="chip">1年合约中位 $${latest1y.mid.toFixed(2)}/hr (${esc(latest1y.label || latest1y.date)})</span>` : '',
          ts.liveTier1H100OdUsdHr != null ? `<span class="chip accent">实时头部云按需 $${ts.liveTier1H100OdUsdHr.toFixed(2)}/hr</span>` : '',
        ].filter(Boolean).join('');
      }
      const overlay = (ts.liveTier1Overlay || []).map(r => ({ date: r.date, value: r.value }));
      C.renderRangeBandChart(chartEl, {
        rows: ts.contractBand || [],
        label: 'H100 1年合约调查区间 (SemiAnalysis 2023–2026)',
        extraSeries: overlay.length ? [{ name: '头部云 H100 实时按需中位', color: '#9e2a2b', width: 2.2, points: overlay }] : [],
        events: activeEvents(),
      });
      if (noteEl) {
        noteEl.textContent = '长周期调查带不受顶部时间窗口截断；比值 >1.0 倍（近贵远便宜）代表按需现货贵于 1 年期长约。';
      }
    }

    // Citadel GPU Term Structure Counter-Check strip (v5)
    renderB2TermStructureStrip(
      b2.termStructureCheck || (STORE.summary && STORE.summary.dualHorizon && STORE.summary.dualHorizon.forwardCurveCounterCheck) || null
    );
  }

  function renderB2TermStructureStrip(tsCheck) {
    const slot = document.getElementById('b2-term-structure-slot');
    if (!slot) return;
    if (!tsCheck || tsCheck.spotUsdHr == null) {
      slot.innerHTML = '';
      return;
    }
    const isEn = isEnLang();
    const tone = tsCheck.tone || 'watch';
    const statusLbl = isEn ? (tsCheck.statusLabelEn || tsCheck.counterCheckStatus || '') : (tsCheck.statusLabelZh || tsCheck.counterCheckStatus || '');
    const reading = isEn ? (tsCheck.readingEn || '') : (tsCheck.readingZh || '');
    const caveat = isEn ? (tsCheck.caveatEn || '') : (tsCheck.caveatZh || '');
    const resMap = (tsCheck.neocloudReserved && tsCheck.neocloudReserved.byGpu) || {};
    const gate = (tsCheck.neocloudReserved && tsCheck.neocloudReserved.minProvidersGate) || 3;
    const gpuOrder = ['B300', 'B200', 'H200', 'H100'];

    const resBadges = gpuOrder.filter(g => resMap[g]).map(g => {
      const item = resMap[g];
      if (!item.passesGate || item.reservedMedianUsdHr == null) {
        return `<span class="v5-ts-gpu gated">${esc(g)} ${isEn ? `n=${item.providerCount || 0} (<${gate} gated)` : `长约样本不足 (${item.providerCount || 0}/${gate}家)`}</span>`;
      }
      return `<span class="v5-ts-gpu pass"><strong>${esc(g)}</strong> ${isEn ? '1Y Res.' : '长约价'} $${Number(item.reservedMedianUsdHr).toFixed(2)} vs $${Number(item.spotTier1UsdHr).toFixed(2)} (${fmtSigned(item.backwardationPct, 1)})</span>`;
    }).join('');

    slot.innerHTML = `
      <div class="v5-ts-box tone-${esc(tone)}">
        <div class="v5-ts-head">
          <span class="v5-ts-title">${isEn ? 'GPU Term Structure Counter-Check (Spot vs. 1Y Forward)' : 'GPU 期限结构反证（现货 vs 1 年期长约）'} ${evTierBadgeHtml('partial', isEn)}</span>
          <span class="stance-state-pill tone-${esc(tone)}" style="font-size:10.5px;padding:1.5px 7px">${esc(statusLbl)}</span>
        </div>
        <div class="v5-ts-kpis">
          <span>${isEn ? 'H100 Spot' : 'H100 现货'} <strong>$${Number(tsCheck.spotUsdHr).toFixed(2)}/h</strong> (${fmtSigned(tsCheck.spot90dChangePct, 1)} ${isEn ? '90D' : '近90天'})</span>
          <span>${isEn ? '1Y Contract' : '1 年合约'} <strong>$${Number(tsCheck.forward1yUsdHr).toFixed(2)}/h</strong> (${fmtSigned(tsCheck.forward90dChangePct, 1)} ${isEn ? '90D' : '近90天'})</span>
          <span>${isEn ? 'Backwardation' : '现货溢价'} <strong class="warn">${fmtSigned(tsCheck.backwardationPct, 1)}</strong></span>
        </div>
        ${reading ? `<div class="v5-ts-reading">${esc(reading)}</div>` : ''}
        ${resBadges ? `<div class="v5-ts-res-row">${resBadges}</div>` : ''}
        ${caveat ? `<div class="v5-ts-caveat">${esc(caveat)}</div>` : ''}
      </div>
    `;
  }

  function renderB3Availability() {
    const b3 = (STORE.lineB && STORE.lineB.b3Availability) || {};
    const pillsEl = document.getElementById('b3-pills');
    const bodyEl = document.getElementById('b3-body');
    const chartEl = document.getElementById('b3-chart');
    const noteEl = document.getElementById('b3-note');
    if (!bodyEl || !chartEl) return;

    if (STATE.b3View === 'avail') {
      const av = b3.availability || {};
      const cards = av.cards || [];
      if (pillsEl) {
        pillsEl.innerHTML = [
          `<span class="chip accent">双源正交：Shadeform + United Compute (${esc(av.asOfDate || '')})</span>`,
          `<span class="chip">单机/小集群即开口径（非千卡预留）</span>`,
        ].join('');
      }
      bodyEl.hidden = false;
      chartEl.hidden = true;
      bodyEl.innerHTML = `
        <div class="avail-list">
          ${cards.map(c => {
            const pct = c.consensusPct != null ? c.consensusPct : 0;
            const barCol = pct < 35 ? '#9e2a2b' : (pct < 55 ? '#b85d19' : '#1b5e3f');
            const sf = c.shadeform || {};
            const uc = c.unitedCompute || {};
            const rpCls = String(c.runpodBadge || '').toLowerCase() === 'low' ? 'diverge' : 'confirmed';
            const thinPill = c.thinSample ? `<span class="badge watch">n=${sf.total || 3} 样本偏薄(降权25%)</span>` : '';
            return `
              <div class="avail-row">
                <span class="avail-gpu">${esc(c.gpu)}</span>
                <div class="avail-mid">
                  <div class="avail-track"><div class="avail-fill" style="width:${Math.min(100, pct).toFixed(1)}%;background:${barCol}"></div></div>
                  <div class="avail-sub">SF ${sf.inStock ?? '—'}/${sf.total ?? '—'} (${sf.availabilityPct != null ? sf.availabilityPct.toFixed(0) : '—'}%) · UC ${uc.inStockOffers ?? '—'}/${uc.totalOffers ?? '—'} (${uc.availabilityPct != null ? uc.availabilityPct.toFixed(0) : '—'}%)</div>
                </div>
                <div class="avail-right">
                  <span class="avail-pct" style="color:${barCol}">${pct.toFixed(1)}%</span>
                  <div style="display:flex;gap:3px;flex-wrap:wrap;justify-content:flex-end">
                    ${c.runpodBadge ? `<span class="badge ${rpCls}">RunPod ${esc(c.runpodBadge)}</span>` : ''}
                    ${thinPill}
                  </div>
                </div>
              </div>
            `;
          }).join('')}
        </div>
      `;
      if (noteEl) noteEl.textContent = (av.methodology && av.methodology.scopeDisclaimer) || '双源正交加权仅反映公有云单机/小集群即开可得性，不代表超大规模千卡训练集群排期。';
    } else if (STATE.b3View === 'gap') {
      const gg = b3.grabGpuGap || {};
      const lat = gg.latestByGpu || {};
      if (pillsEl) {
        pillsEl.innerHTML = [
          `<span class="chip warn">严格独立 · 起始 ${esc(gg.startDate || '2026-11-20')}</span>`,
          ...['H100', 'H200', 'B200'].filter(g => lat[g]).map(g =>
            `<span class="chip">${g} 缺口 ${lat[g].listedAvailableGapPct != null ? lat[g].listedAvailableGapPct.toFixed(1) : '—'}%</span>`
          ),
        ].join('');
      }
      bodyEl.hidden = true;
      chartEl.hidden = false;
      const rows = (gg.series || []).filter(r => !gg.startDate || r.date >= gg.startDate);
      C.renderLineChart(chartEl, {
        series: ['H100', 'H200', 'B200'].map((g, i) => ({
          name: `${g} 挂单缺货率%`,
          endLabel: g,
          color: C.PALETTE[i],
          width: 2.1,
          points: rows.filter(r => r.gpu === g || r.series === g).map(r => ({ date: r.date, value: r.listedAvailableGapPct != null ? r.listedAvailableGapPct : r.value })),
        })),
        endLabels: true,
        suffix: '%', decimals: 1, bridgeGaps: true,
      });
      if (noteEl) noteEl.textContent = gg.note || '仅展示 GrabGPU 2026-11-20 起真实观测，不混入双源可用率。';
    } else {
      const ob = b3.orderbook || {};
      const lat = ob.latestByGpu || {};
      const gpus = ['H100', 'H200', 'B200', 'B300', 'A100'];
      const anyTrunc = gpus.some(g => lat[g] && lat[g].truncated);
      if (pillsEl) {
        pillsEl.innerHTML = [
          `<span class="chip accent">GPUPerHour 挂单门槛 ≥${ob.minOfferGate || 15}</span>`,
          anyTrunc ? '<span class="chip warn">⚠ 含截断分页 (truncated)</span>' : '',
          ...gpus.filter(g => lat[g]).map(g =>
            `<span class="chip">${g}: ${lat[g].offerCount}单 (${lat[g].gpuCountTotal}卡)</span>`
          ),
        ].filter(Boolean).join('');
      }
      bodyEl.hidden = true;
      chartEl.hidden = false;
      const rows = filterByWindow(ob.byGpuSeries || [], 'date');
      C.renderLineChart(chartEl, {
        series: gpus.map((g, i) => ({
          name: `${g} 挂单数`,
          color: C.PALETTE[i],
          width: g === 'H100' || g === 'B200' ? 2.2 : 1.6,
          points: rows.filter(r => r.gpu === g).map(r => ({
            date: r.date,
            value: r.offerCount,
            extra: r.truncated ? '(truncated)' : `(${r.gpuCountTotal}卡)`,
          })),
        })),
        decimals: 0, bridgeGaps: true,
      });
      if (noteEl) noteEl.textContent = `已过滤低样本噪声源（offerCount < ${ob.minOfferGate || 15}），追踪二级算力市场可撮合挂单深度。`;
    }
  }

  function renderB4B5Hyperscaler() {
    const b = STORE.lineB || {};
    const b4 = b.b4b5Hyperscaler || {};

    // B4a: Guidance Chips + Quarterly CAPEX (Stacked / Grouped, 10 Oracle quarters restored)
    const chipsEl = document.getElementById('guidance-chips');
    if (chipsEl) {
      chipsEl.innerHTML = (b4.guidance || []).map(g => {
        const up = g.prevLow != null && g.low != null && g.low > g.prevLow;
        const dn = g.prevLow != null && g.low != null && g.low < g.prevLow;
        const cls = up ? 'up' : (dn ? 'down' : '');
        const arrow = up ? '↑' : (dn ? '↓' : '·');
        const rng = g.low === g.high ? `$${g.low}B` : `$${g.low}–${g.high}B`;
        const leaseTag = g.includesLeases ? ' · 含租赁' : '';
        return `<span class="chip ${cls}">${esc(g.company)} ${esc(g.fiscalYear || '')} ${arrow} ${rng}${leaseTag}</span>`;
      }).join('');
    }

    const capChart = document.getElementById('capex-quarterly-chart');
    if (capChart) {
      const qRows = b4.quarterly || [];
      const groups = Array.from(new Set(qRows.map(r => r.group))).sort().slice(-10);
      const cos = ['Microsoft', 'Amazon', 'Alphabet', 'Meta', 'Oracle'];
      const lookup = new Map(qRows.map(r => [`${r.group}|${r.series}`, r.value]));
      const series = cos.map((co, i) => ({
        name: co,
        color: C.PALETTE[i],
        values: groups.map(g => lookup.get(`${g}|${co}`) ?? null),
      }));
      if (STATE.b4aMode === 'stacked') {
        C.renderStackedBarChart(capChart, { groups, series, prefix: '$', suffix: 'B', decimals: 1 });
      } else {
        C.renderGroupedBarChart(capChart, { groups: groups.slice(-6), series: cos.map((co, i) => ({ name: co, color: C.PALETTE[i], values: groups.slice(-6).map(g => lookup.get(`${g}|${co}`) ?? null) })), prefix: '$', suffix: 'B', decimals: 1 });
      }
    }

    // B4b: Cash Flow Stress, D&A Drag & 6th Tab D4 Depreciation Cliff (8Q)
    const isDaCliff = STATE.b4bMetric === 'depreciationCliff';
    const orclBadgeEl = document.getElementById('b4b-orcl-badge');
    const b4bChart = document.getElementById('b4b-chart');
    const daCliffPanel = document.getElementById('b4-da-cliff-panel');
    if (orclBadgeEl) orclBadgeEl.hidden = isDaCliff;
    if (b4bChart) b4bChart.hidden = isDaCliff;
    if (daCliffPanel) daCliffPanel.hidden = !isDaCliff;

    if (isDaCliff && daCliffPanel) {
      renderB4DepreciationCliff(daCliffPanel, b.depreciationCliff || {});
    }

    if (!isDaCliff && orclBadgeEl && b4.orclStressBadge) {
      const ob = b4.orclStressBadge;
      const b4Sum = b4.big4ExOrclTtm || {};
      const sq = _big4SingleQuarterFcfStats(b4.financials || []);
      const msftFcf = sq.byCo.Microsoft ? sq.byCo.Microsoft.econFcfMarginPct : null;
      orclBadgeEl.innerHTML = [
        sq.negCount > 0 ? `<span class="chip warn">▲ ${esc(sq.latestQ || '最新季')} 单季：${esc(sq.negNames.join('/'))} 共 ${sq.negCount}/${sq.total} 家自由现金流转负${msftFcf != null ? `，仅 Microsoft ${fmtSigned(msftFcf, 1)}` : ''}</span>` : '',
        b4Sum.capexToOcfPct != null ? `<span class="chip accent">四大云厂近4季汇总：开支÷现金流 ${b4Sum.capexToOcfPct.toFixed(1)}% · 扣租赁自由现金流率 ${fmtSigned(b4Sum.econFcfMarginPct, 2)}</span>` : '',
        `<span class="chip warn">⚠ 甲骨文：开支÷现金流 ${ob.capexToOcfPct.toFixed(1)}% · 扣租赁自由现金流率 ${ob.econFcfMarginPct.toFixed(1)}%（高杠杆特例）</span>`,
      ].filter(Boolean).join('');
    }

    if (!isDaCliff && b4bChart) {
      const metric = STATE.b4bMetric;
      const suffix = metric === 'capexToDepreciationRatio' ? 'x' : '%';
      const cos = STATE.b4bIncludeOrcl ? ['Microsoft', 'Amazon', 'Alphabet', 'Meta', 'Oracle'] : ['Microsoft', 'Amazon', 'Alphabet', 'Meta'];
      const aggName = STATE.b4bIncludeOrcl ? '五大云厂单季汇总 (同频·含甲骨文)' : '四大云厂单季汇总 (同频·不含甲骨文)';
      const fins = b4.financials || [];

      // True single-quarter aggregate (Σ单季/Σ单季) so every curve on B4b is strictly same-period (A3)
      const qList = Array.from(new Set(fins.filter(f => cos.includes(f.company) && f.calendarQuarter).map(f => f.calendarQuarter))).sort().slice(-8);
      const singleQAggPts = [];
      for (const q of qList) {
        const qRows = fins.filter(f => cos.includes(f.company) && f.calendarQuarter === q);
        if (qRows.length < cos.length) continue;
        const sumCap = qRows.reduce((a, r) => a + (Number(r.capexUsdB) || 0), 0);
        const sumOcf = qRows.reduce((a, r) => a + (Number(r.ocfUsdB) || 0), 0);
        const sumRev = qRows.reduce((a, r) => a + (Number(r.revenueUsdB) || 0), 0);
        const sumDep = qRows.reduce((a, r) => a + (Number(r.depreciationUsdB) || 0), 0);
        const sumFcf = qRows.reduce((a, r) => a + (Number(r.econFcfUsdB) || 0), 0);
        let val = null;
        if (metric === 'capexToOcfPct' && sumOcf > 0) val = (sumCap / sumOcf) * 100;
        else if (metric === 'econFcfMarginPct' && sumRev > 0) val = (sumFcf / sumRev) * 100;
        else if (metric === 'capexToRevenuePct' && sumRev > 0) val = (sumCap / sumRev) * 100;
        else if (metric === 'depreciationToRevenuePct' && sumRev > 0) val = (sumDep / sumRev) * 100;
        else if (metric === 'capexToDepreciationRatio' && sumDep > 0) val = sumCap / sumDep;
        if (val != null) {
          singleQAggPts.push({ date: `20${q.slice(0, 2)}-${q.slice(2)}`, value: Number(val.toFixed(2)) });
        }
      }

      const b4bMetaMap = {
        econFcfMarginPct: { yTitle: '纵轴：单季扣租赁自由现金流率 (%)', formula: '分子：(单季经营现金流−资本开支−融资租赁本金) ÷ 分母：单季营收' },
        capexToOcfPct: { yTitle: '纵轴：单季资本开支 ÷ 经营现金流 (%)', formula: '分子：单季现金资本开支 ÷ 分母：单季经营现金流' },
        capexToRevenuePct: { yTitle: '纵轴：单季资本开支占营收 (%)', formula: '分子：单季现金资本开支 ÷ 分母：单季营收' },
        depreciationToRevenuePct: { yTitle: '纵轴：单季折旧占营收 (%)', formula: '分子：单季折旧摊销 ÷ 分母：单季营收' },
        capexToDepreciationRatio: { yTitle: '纵轴：单季开支 ÷ 折旧倍数 (×)', formula: '分子：单季现金资本开支 ÷ 分母：单季折旧摊销' },
      };
      const b4bMeta = b4bMetaMap[metric] || {};
      const coShort = { Microsoft: '微软', Amazon: '亚马逊', Alphabet: '谷歌', Meta: 'Meta', Oracle: '甲骨文' };

      const series = [];
      if (singleQAggPts.length) {
        series.push({
          name: aggName,
          endLabel: STATE.b4bIncludeOrcl ? '五大汇总' : '四大汇总',
          color: '#1c1a17',
          width: 2.8,
          dashed: true,
          points: singleQAggPts,
        });
      }
      cos.forEach((co, i) => {
        const pts = fins
          .filter(f => f.company === co && f[metric] != null && f.calendarQuarter)
          .sort((a, b2) => a.calendarQuarter.localeCompare(b2.calendarQuarter))
          .slice(-8)
          .map(f => ({ date: `20${f.calendarQuarter.slice(0, 2)}-${f.calendarQuarter.slice(2)}`, value: f[metric] }));
        if (pts.length) {
          series.push({ name: co, endLabel: coShort[co] || co, color: C.PALETTE[i], width: 1.6, points: pts });
        }
      });

      const dangerZoneAbove = metric === 'capexToOcfPct'
        ? { threshold: 85, label: '▲ 现金流警戒区 (>85%)' }
        : null;

      const dangerZoneBelow = metric === 'econFcfMarginPct'
        ? { value: 0, fill: 'rgba(158, 42, 43, 0.085)', label: '▼ 水下烧钱区（自由现金流为负）' }
        : null;

      const b4bCallouts = [];
      if (metric === 'econFcfMarginPct') {
        const sq = _big4SingleQuarterFcfStats(fins);
        const latestKey = sq.latestQ ? `20${sq.latestQ.slice(0, 2)}-${sq.latestQ.slice(2)}` : null;
        if (latestKey && sq.negNames.length) {
          const worstCo = sq.negNames
            .map(n => ({ name: n, val: sq.byCo[n] && sq.byCo[n].econFcfMarginPct }))
            .filter(x => x.val != null)
            .sort((a, b2) => a.val - b2.val)[0];
          if (worstCo) {
            b4bCallouts.push({
              type: 'point',
              date: latestKey,
              value: worstCo.val,
              text: `${sq.latestQ}: ${sq.negCount}/${sq.total}家水下 (${coShort[worstCo.name] || worstCo.name} ${worstCo.val.toFixed(1)}%)`,
              color: '#9e2a2b',
              dx: -12,
              dy: -18,
              align: 'right',
            });
          }
        }
      }

      C.renderLineChart(b4bChart, {
        series,
        yTitle: b4bMeta.yTitle,
        ratioFormula: b4bMeta.formula,
        meta: { freq: '季频 · 单季同频', kind: '实测' },
        endLabels: true,
        suffix,
        decimals: metric === 'capexToDepreciationRatio' ? 2 : 1,
        zeroLine: metric === 'econFcfMarginPct',
        dangerZoneAbove,
        dangerZoneBelow,
        callouts: b4bCallouts,
      });
    }

    // B5: Burn vs Monetization Scorecard + 2 Collapsible Drawers
    const scTbody = document.querySelector('#b5-scorecard-table tbody');
    if (scTbody) {
      const CLOUD_ZH = {
        MSFT: 'Azure 同比 +48%；微软云单季 $63.9B（+30%）；商业待履约订单 $677B（+73%）',
        AMZN: 'AWS 同比 +39.3%（近5年最快），年化收入突破 $184B',
        GOOGL: 'Google Cloud 同比 +103% 至 $30.7B（年化 $123B）；云待履约订单 $560.8B',
        META: '非公有云（AI 广告变现，无云端待履约订单）',
        ORCL: 'OCI 基础设施同比 +121% 至 $7.4B；总待履约订单 $664B（同比 +$209B）',
      };
      const cadenceZh = c => c === 'quarterly' ? '季报' : (c === '10-K annual' ? '年报' : c);
      const rows = (b4.scorecardRows || []).map(r => {
        const lease = r.leaseExposure || {};
        const leaseVal = lease.headlineValueUsdB != null ? `$${lease.headlineValueUsdB.toFixed(1)}B` : '—';
        const cadence = lease.cadence ? `<span class="badge observing">${esc(cadenceZh(lease.cadence))}</span>` : '';
        const lifeBadge = r.serverLifeChangeFlag ? ' <span class="badge watch" title="已调整服务器折旧年限">折旧年限变更</span>' : '';
        const daBp = r.daToRevYoyBp != null ? ` (${fmtSigned(r.daToRevYoyBp, 0, 'bp')})` : '';
        const rawParts = [];
        if (r.cloudAiNote) rawParts.push(r.cloudAiNote);
        if (r.rpoNote) rawParts.push(`在手订单: ${r.rpoNote}`);
        const monDisplay = CLOUD_ZH[r.ticker] || (rawParts.length ? rawParts.join(' · ') : '—');
        const monTitle = rawParts.length ? rawParts.join(' · ') : monDisplay;
        return `
          <tr class="${r.ticker === 'ORCL' ? 'row-amber' : ''}">
            <td><strong>${esc(r.ticker)}</strong> ${esc(r.company)}${lifeBadge}</td>
            <td class="num">${fmt(r.latestQuarterCapexUsdB, 1, '$', 'B')} <span style="color:var(--ink-3)">${esc(r.latestQuarter || '')}</span></td>
            <td class="num ${r.ttmCapexToOcfPct >= 85 ? 'neg' : ''}"><strong>${fmt(r.ttmCapexToOcfPct, 1, '', '%')}</strong></td>
            <td class="num ${signClass(r.ttmEconFcfMarginPct)}">${fmtSigned(r.ttmEconFcfMarginPct, 2)}</td>
            <td class="num hide-sm">${fmt(r.latestDaToRevPct, 1, '', '%')}<span class="warn">${esc(daBp)}</span></td>
            <td class="hide-sm wrap-cell">${cadence} <strong>${esc(leaseVal)}</strong> <span style="color:var(--ink-3)">${esc(lease.headlineMetric || '')}</span></td>
            <td class="wrap-cell" title="${esc(monTitle)}">${esc(monDisplay)}</td>
          </tr>
        `;
      });

      const mkSumRow = (label, s) => {
        if (!s) return '';
        return `
          <tr class="row-summary">
            <td>${esc(label)}</td>
            <td class="num">近4季 ${fmt(s.capexUsdB, 1, '$', 'B')}</td>
            <td class="num ${s.capexToOcfPct >= 85 ? 'neg' : ''}">${fmt(s.capexToOcfPct, 1, '', '%')}</td>
            <td class="num ${signClass(s.econFcfMarginPct)}">${fmtSigned(s.econFcfMarginPct, 2)}</td>
            <td class="num hide-sm">${fmt(s.depreciationToRevenuePct, 1, '', '%')} (${fmt(s.capexToDepreciationRatio, 2, '', '倍')})</td>
            <td class="hide-sm" style="color:var(--ink-3)">分口径严禁跨公司汇总</td>
            <td>经营现金流 ${fmt(s.ocfUsdB, 0, '$', 'B')} · 扣租赁自由现金流 ${fmt(s.econFcfUsdB, 1, '$', 'B')}</td>
          </tr>
        `;
      };
      scTbody.innerHTML = rows.join('')
        + mkSumRow('四大云厂合计 (不含甲骨文)', b4.big4ExOrclTtm)
        + mkSumRow('五大云厂合计 (含甲骨文)', b4.big5Ttm);
    }

    const leaseNote = document.getElementById('b5-lease-note');
    if (leaseNote) leaseNote.textContent = b4.leaseSumForbiddenNote || '';

    renderB5RoleFlips(b.b5RoleFlips || {});

    const evs = b4.officialEvents || b.officialEvents || [];
    const evCnt = document.getElementById('official-events-count');
    if (evCnt) evCnt.textContent = String(evs.length);
    const evGrid = document.getElementById('official-events-grid');
    if (evGrid) {
      evGrid.innerHTML = evs.length ? evs.map(ev => `
        <div class="event-card">
          <div class="event-card-head">
            <span>${esc(ev.company)} · ${esc(ev.period)}</span>
            <span class="badge observing">${esc(ev.date)}</span>
          </div>
          ${ev.yoyNote ? `<div style="font-size:11.5px;font-weight:600;color:var(--ink)">${esc(ev.yoyNote)}</div>` : ''}
          <div class="event-quote">“${esc(ev.sourceExcerpt)}”</div>
          <a href="${esc(ev.sourceUrl)}" target="_blank" rel="noopener">SEC / IR 原文 ↗</a>
        </div>
      `).join('') : '<div class="note-muted">暂无季度官方事件记录</div>';
    }

    const capRows = b.capex || [];
    const cntEl = document.getElementById('capex-row-count');
    if (cntEl) cntEl.textContent = String(capRows.length);
    const capTbody = document.querySelector('#capex-source-table tbody');
    if (capTbody) {
      const fmtCapRowVal = r => {
        if (r.value == null) return '—';
        const u = String(r.unit || '').toUpperCase();
        if (u === 'USD_B') return fmt(r.value, 2, '$', 'B');
        if (u === 'PCT' || u === 'PCT_YOY') return fmt(r.value, 1, '', '%');
        if (u === 'YEARS') return `${Number(r.value).toFixed(0)} 年`;
        if (r.valueDisplay != null) return `${r.valueDisplay}${r.unitLabel ? ' ' + r.unitLabel : ''}`;
        return String(r.value);
      };
      capTbody.innerHTML = capRows.map(r => {
        const url = r.source_url || r.sourceUrl || '';
        return `
          <tr>
            <td>${esc(r.date)}</td>
            <td><strong>${esc(r.company)}</strong></td>
            <td>${esc(r.metricLabel || r.label || r.metric)}</td>
            <td class="num">${esc(fmtCapRowVal(r))}</td>
            <td>${esc(r.periodLabel || r.period || '')}</td>
            <td>${url ? `<a href="${esc(url)}" target="_blank" rel="noopener">SEC / IR ↗</a>` : '—'}</td>
          </tr>
        `;
      }).join('');
    }
  }

  function renderB4DepreciationCliff(container, dc) {
    const isEn = isEnLang();
    const groups = (dc && dc.groups) || {};
    const grpKey = (STATE.b4DaGroup === 'big4ExOrcl' && groups.big4ExOrcl) ? 'big4ExOrcl' : 'big5';
    const grp = groups[grpKey];
    if (!grp || !grp.paths) {
      container.innerHTML = `<div class="note-muted">${isEn ? 'Depreciation cliff projection unavailable.' : '暂无 8 季折旧悬崖推演数据。'}</div>`;
      return;
    }

    const pathOrder = ['guidance_plateau', 'flat_latest', 'air_pocket_minus25', 'zero_new_floor', 'reaccel_plus15'].filter(k => grp.paths[k]);
    const pathKey = grp.paths[STATE.b4DaPath] ? STATE.b4DaPath : (dc.defaultPath || pathOrder[0]);
    const pathObj = grp.paths[pathKey] || {};
    const lifeKey = (pathObj.byLifeYears && pathObj.byLifeYears[String(STATE.b4DaLife)]) ? String(STATE.b4DaLife) : String(dc.defaultLifeYears || '5');
    const activeLife = (pathObj.byLifeYears && pathObj.byLifeYears[lifeKey]) || {};
    const obsQs = grp.observedQuarters || [];
    const projQs = activeLife.quarters || [];
    const assumptions = dc.assumptions || {};
    const byCo = (dc.byCompany || []).filter(c => grpKey === 'big5' || c.ticker !== 'ORCL');
    const missing = dc.missingInputCells || [];

    const pathLabel = pKey => {
      const p = grp.paths[pKey] || {};
      return isEn ? (p.labelEn || pKey) : (p.labelZh || pKey);
    };

    container.innerHTML = `
      <div class="v5-da-controls">
        <div class="seg-group" id="b4-da-life-tabs" role="group" aria-label="${isEn ? 'Server Useful Life' : '服务器折旧年限'}">
          ${['3', '4', '5', '6'].map(y => `<button type="button" data-da-life="${y}" class="${lifeKey === y ? 'active' : ''}">${y}Y</button>`).join('')}
        </div>
        <select id="b4-da-path-select" class="select-ctrl" aria-label="${isEn ? 'CAPEX Path' : '未来 CAPEX 路径'}">
          ${pathOrder.map(pk => `<option value="${esc(pk)}" ${pk === pathKey ? 'selected' : ''}>${esc(pathLabel(pk))}</option>`).join('')}
        </select>
        <div class="seg-group" id="b4-da-group-tabs" role="group" aria-label="${isEn ? 'Hyperscaler Group' : '云厂口径'}">
          <button type="button" data-da-group="big5" class="${grpKey === 'big5' ? 'active' : ''}">${isEn ? 'Big-5 (incl. ORCL)' : '五大云厂（含甲骨文）'}</button>
          <button type="button" data-da-group="big4ExOrcl" class="${grpKey === 'big4ExOrcl' ? 'active' : ''}">${isEn ? 'Big-4 (ex-ORCL)' : '四大云厂（不含甲骨文）'}</button>
        </div>
        ${evTierBadgeHtml('proxy', isEn)}
      </div>

      <div id="b4-da-kpi-strip" class="chips-row" style="margin:8px 0">
        <span class="chip accent">${isEn ? `Anchor ${dc.anchorQuarter || '26Q3'} CAPEX/D&A` : `基准季 ${dc.anchorQuarter || '26Q3'} 开支÷折旧`} <strong>${fmt(grp.anchorCapexToDaX, 2, '', '×')}</strong></span>
        <span class="chip">${isEn ? 'Current TTM D&A' : '近4季折旧'} <strong>${fmt(grp.ttmDaUsdB, 1, '$', 'B')}</strong></span>
        <span class="chip warn">${isEn ? `FY27 D&A (${lifeKey}Y)` : `2027年折旧 (${lifeKey}年法)`} <strong>${fmt(activeLife.fy27UsdB, 1, '$', 'B')}</strong></span>
        <span class="chip down">${isEn ? `FY28 D&A (${lifeKey}Y)` : `2028年折旧 (${lifeKey}年法)`} <strong>${fmt(activeLife.fy28UsdB, 1, '$', 'B')}</strong> (${fmt(activeLife.fy28VsTtmMultiple, 2, '', isEn ? '× TTM' : '倍现折旧')})</span>
        <span class="chip">${isEn ? '28Q4 Run-Rate' : '28Q4 单季年化'} <strong>${fmt(activeLife.q28q4AnnualizedUsdB, 1, '$', 'B')}</strong></span>
      </div>

      <div class="v5-da-axis-note">${isEn ? 'Y-Axis: Quarterly Annualized D&A Run-Rate ($B) — Right-edge labels show 28Q4 run-rate; legend shows FY28 full-year sum.' : '曲线口径：单季年化折旧额 ($B) — 曲线右端为 28Q4 年化运行率，上方图例为 2028 全年合计折旧。'}</div>
      <div id="chart-b4-da-cliff" class="chart compact"></div>

      ${byCo.length ? `
        <div class="table-wrap compact-table" style="margin-top:8px">
          <table>
            <thead>
              <tr>
                <th>${isEn ? 'Company' : '云巨头'}</th>
                <th class="num">${isEn ? 'GAAP Life' : '披露年限'}</th>
                <th class="num">${isEn ? 'TTM CAPEX/D&A' : '近4季开支÷折旧'}</th>
                <th class="num">${isEn ? 'TTM D&A' : '近4季折旧'}</th>
                <th class="num">${isEn ? `FY28 D&A (${lifeKey}Y)` : `2028年折旧 (${lifeKey}年法)`}</th>
              </tr>
            </thead>
            <tbody>
              ${byCo.map(co => `
                <tr class="${co.ticker === 'ORCL' ? 'row-amber' : ''}">
                  <td><strong>${esc(co.ticker)}</strong> <span style="color:var(--ink-3)">${esc(co.company)}</span></td>
                  <td class="num">${co.disclosedUsefulLifeY != null ? `${Number(co.disclosedUsefulLifeY).toFixed(0)}${isEn ? 'Y' : '年'}` : '—'}</td>
                  <td class="num ${co.capexToDaX >= 4 ? 'neg' : ''}"><strong>${fmt(co.capexToDaX, 2, '', '×')}</strong></td>
                  <td class="num">${fmt(co.ttmDaUsdB, 1, '$', 'B')}</td>
                  <td class="num"><strong>${fmt(co.fy28DaByLifeUsdB && co.fy28DaByLifeUsdB[lifeKey], 1, '$', 'B')}</strong></td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      ` : ''}

      <div class="v5-asc-note">
        <strong>${isEn ? 'Accounting Basis (ASC 250):' : '会计口径说明：'}</strong>${esc(isEn ? (assumptions.accountingNoteEn || assumptions.accountingNote || '') : '3年/4年曲线反映 2024 年起算力资本队列的经济折旧敏感度；按美国会计准则，缩短折旧年限仅影响未来利润表，不追溯重述历史财报。')}
        ${assumptions.shortLivedSourceNote ? ` · ${esc(isEn ? (assumptions.shortLivedSourceNoteEn || assumptions.shortLivedSourceNote) : assumptions.shortLivedSourceNote)}` : ''}
        ${missing.length ? ` · ${isEn ? `Audited missing cells (${missing.length}, calibrated to latest valid Q): ${missing.join(', ')}` : `财报缺项说明（共 ${missing.length} 格未披露，已按最新有效季校准、绝不静默填零）`}` : ''}
      </div>
    `;

    // Bind interactive controls inside B4 cliff panel
    const lifeEl = document.getElementById('b4-da-life-tabs');
    if (lifeEl) {
      lifeEl.addEventListener('click', e => {
        const btn = e.target.closest('button[data-da-life]');
        if (!btn) return;
        STATE.b4DaLife = btn.getAttribute('data-da-life');
        syncStateToUrl();
        renderB4DepreciationCliff(container, dc);
        if (I18N && I18N.getLang() === 'en') applyI18n(container);
      });
    }
    const pathSel = document.getElementById('b4-da-path-select');
    if (pathSel) {
      pathSel.addEventListener('change', () => {
        STATE.b4DaPath = pathSel.value;
        syncStateToUrl();
        renderB4DepreciationCliff(container, dc);
        if (I18N && I18N.getLang() === 'en') applyI18n(container);
      });
    }
    const grpEl = document.getElementById('b4-da-group-tabs');
    if (grpEl) {
      grpEl.addEventListener('click', e => {
        const btn = e.target.closest('button[data-da-group]');
        if (!btn) return;
        STATE.b4DaGroup = btn.getAttribute('data-da-group');
        STATE.b4bIncludeOrcl = STATE.b4DaGroup === 'big5';
        const orclCb = document.getElementById('b4b-include-orcl');
        if (orclCb) orclCb.checked = STATE.b4bIncludeOrcl;
        syncStateToUrl();
        renderB4DepreciationCliff(container, dc);
        if (I18N && I18N.getLang() === 'en') applyI18n(container);
      });
    }

    // Render Depreciation Cliff SVG Chart
    const chartEl = document.getElementById('chart-b4-da-cliff');
    if (chartEl && (obsQs.length || projQs.length)) {
      const obsRecent = obsQs.slice(-6);
      const quarters = obsRecent.map(q => q.quarter).concat(projQs.map(q => q.quarter));
      const obsVals = obsRecent.map(q => q.daUsdB != null ? Number((q.daUsdB * 4).toFixed(1)) : null);
      const lifeColors = { '3': '#9e2a2b', '4': '#b85d19', '5': '#16425b', '6': '#1b5e3f' };
      const series = ['3', '4', '5', '6']
        .filter(y => pathObj.byLifeYears && pathObj.byLifeYears[y])
        .map(y => {
          const pqs = (pathObj.byLifeYears[y].quarters || []);
          const fy28 = pathObj.byLifeYears[y].fy28UsdB;
          return {
            id: `${y}Y`,
            label: `${y}Y${fy28 != null ? ` (FY28 $${Math.round(fy28)}B)` : ''}`,
            color: lifeColors[y],
            dashed: y !== lifeKey,
            highlight: y === lifeKey,
            values: obsVals.concat(pqs.map(q => q.annualizedDaUsdB != null ? Number(q.annualizedDaUsdB) : null)),
          };
        });

      const vc = v5Charts();
      if (typeof vc.renderDepreciationCliffChart === 'function') {
        vc.renderDepreciationCliffChart(chartEl, {
          quarters,
          anchorQuarter: dc.anchorQuarter || '26Q3',
          series,
          unit: '$B',
          isEn,
        });
      } else if (C && typeof C.renderLineChart === 'function') {
        C.renderLineChart(chartEl, {
          series: series.map(s => ({
            name: s.label,
            endLabel: s.id,
            color: s.color,
            dashed: s.dashed,
            width: s.highlight ? 2.6 : 1.5,
            points: quarters.map((q, i) => ({ date: `20${q.slice(0, 2)}-${q.slice(2)}`, value: s.values[i] })).filter(p => p.value != null),
          })),
          yTitle: isEn ? 'Y-Axis: Annualized D&A Run-Rate ($B)' : '纵轴：年化折旧运行率 ($B)',
          endLabels: true,
          prefix: '$',
          suffix: 'B',
          decimals: 0,
        });
      }
    }
  }

  function renderB5RoleFlips(rf) {
    const slot = document.getElementById('b5-role-flips-slot');
    if (!slot) return;
    const entities = (rf && rf.entities) || [];
    if (!entities.length) {
      slot.innerHTML = '';
      return;
    }
    const isEn = isEnLang();
    const cnt = rf.countsByState || {};
    const stateMeta = st => {
      const map = {
        buyer: { zh: '净买方', en: 'Net Buyer', cls: 'confirmed' },
        efficiency_pivot: { zh: '效率转向', en: 'Efficiency Pivot', cls: 'watch' },
        reallocator_seller: { zh: '转租卖方', en: 'Reallocator / Seller', cls: 'diverge' },
        sovereign_backstop: { zh: '主权托底', en: 'Sovereign Backstop', cls: 'trend' },
      };
      const m = map[st] || { zh: st, en: st, cls: 'observing' };
      return `<span class="badge ${m.cls}">${isEn ? m.en : m.zh}</span>`;
    };
    const groupLbl = g => {
      if (g === 'four_horsemen') return isEn ? 'Four Horsemen' : '四大算力寡头';
      if (g === 'frontier_pool') return isEn ? 'Frontier Lab' : '前沿实验室';
      if (g === 'sovereign_ai') return isEn ? 'Sovereign AI' : '主权 AI';
      return g || '';
    };

    slot.innerHTML = `
      <div class="v5-role-box">
        <div class="v5-role-head">
          <div>
            <div class="sub-label" style="margin-bottom:2px">${isEn ? 'Four Horsemen & Sovereign AI Compute Role Ledger' : '算力大买家与主权 AI 角色追踪（买方 → 效率转向 / 转租）'} ${evTierBadgeHtml('manual', isEn)}</div>
            <div class="chips-row" style="margin-top:4px">
              <span class="chip up">${isEn ? 'Buyer' : '净买方'} ${cnt.buyer ?? 0}</span>
              <span class="chip warn">${isEn ? 'Efficiency Pivot' : '效率转向'} ${cnt.efficiency_pivot ?? 0}</span>
              <span class="chip ${cnt.reallocator_seller > 0 ? 'down' : ''}">${isEn ? 'Reallocator / Seller' : '转租卖方'} ${cnt.reallocator_seller ?? 0}</span>
              <span class="chip accent">${isEn ? 'Sovereign Backstop' : '主权托底'} ${cnt.sovereign_backstop ?? 0}</span>
            </div>
          </div>
        </div>
        <div class="v5-guardrail-banner" style="margin:8px 0">
          <strong>${isEn ? 'No Cross-Entity Sum:' : '严禁跨实体加总：'}</strong>
          ${esc(isEn ? 'Never sum reference GW/MW across entities due to colo & multi-cloud lease overlap; track per-entity role transitions independently.' : '严禁跨实体加总参考装机量（存在机房托管与多云租约重叠）；仅单实体独立追踪角色状态跃迁。')}
        </div>
        <div class="table-wrap compact-table">
          <table>
            <thead>
              <tr>
                <th>${isEn ? 'Entity / Group' : '主体 / 阵营'}</th>
                <th>${isEn ? 'Role State' : '角色状态'}</th>
                <th class="num hide-sm">${isEn ? 'Epoch IT Share' : 'Epoch 电力占比'}</th>
                <th>${isEn ? 'Disclosure & Scope' : '披露口径与原话'}</th>
                <th class="hide-sm">${isEn ? 'Falsification Trigger' : '证伪条件'}</th>
              </tr>
            </thead>
            <tbody>
              ${entities.map(e => {
                const discBadge = e.isMediaVerified
                  ? `<span class="badge watch">${isEn ? 'Media Verified' : '媒体核实'}</span>`
                  : `<span class="badge observing">${esc(e.disclosureTier === 'SEC_10Q_10K' ? (isEn ? 'SEC Filing' : 'SEC 财报') : (e.disclosureTier === 'EARNINGS_RELEASE' ? (isEn ? 'Earnings' : '业绩稿') : (isEn ? 'Official IR' : '官方披露')))}</span>`;
                return `
                  <tr class="${e.roleState === 'reallocator_seller' ? 'row-amber' : ''}">
                    <td>
                      <strong>${esc(e.entity)}</strong> ${e.ticker ? `<code>${esc(e.ticker)}</code>` : ''}
                      <div style="font-size:10.5px;color:var(--ink-3)">${esc(groupLbl(e.entityGroup))} · ${esc(e.eventDate || '')}</div>
                    </td>
                    <td>${stateMeta(e.roleState)}</td>
                    <td class="num hide-sm">${e.epochOperationalGwSharePct != null ? `${Number(e.epochOperationalGwSharePct).toFixed(1)}%` : '—'}</td>
                    <td class="wrap-cell">
                      ${discBadge}
                      <span style="font-size:11.5px;color:var(--ink)">${esc(isEn ? (e.capacityScopeNoteEn || e.capacityScopeNote || '') : (e.capacityScopeNote || ''))}</span>
                      ${e.sourceUrl ? ` <a href="${esc(e.sourceUrl)}" target="_blank" rel="noopener">${isEn ? 'Source ↗' : '原文 ↗'}</a>` : ''}
                    </td>
                    <td class="hide-sm wrap-cell" style="font-size:11px;color:var(--ink-2)">${esc(isEn ? (e.falsificationTriggerEn || e.falsificationTrigger || '—') : (e.falsificationTrigger || '—'))}</td>
                  </tr>
                `;
              }).join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;
  }

  function renderB6Credit() {
    const b6 = (STORE && STORE.lineB && STORE.lineB.b6Credit) || {};
    const reg = b6.regime || {};
    const spreads = b6.spreads || {};
    const ccc = spreads.ccc || {};
    const hy = spreads.hy || {};
    const ig = spreads.ig || {};
    const dgs10 = spreads.dgs10 || {};
    const sSeries = spreads.series || {};

    const regSlot = document.getElementById('b6-regime-slot');
    if (regSlot) {
      const tone = reg.tone || 'neutral';
      const ruleTip = reg.rules ? `收紧：${reg.rules.tightening}；预警：${reg.rules.watch}` : '';
      regSlot.innerHTML = reg.label
        ? `<span class="stance-state-pill tone-${esc(tone)}" data-tip="${esc(ruleTip)}">融资体制 · ${esc(reg.label)}</span>`
        : '';
    }
    const bannerEl = document.getElementById('b6-regime-banner');
    if (bannerEl) {
      bannerEl.className = `b6-regime-banner tone-${reg.tone || 'neutral'}`;
      bannerEl.textContent = reg.summary || '暂未加载 FRED 信用利差数据。';
    }

    const chipsEl = document.getElementById('b6-spread-chips');
    if (chipsEl) {
      const bpsStr = v => (v == null ? '—' : `${v >= 0 ? '+' : ''}${Math.round(v)} bps`);
      chipsEl.innerHTML = [
        ccc.latestPct != null ? `<span class="chip ${ccc.delta90dBps >= 150 ? 'down' : 'accent'}"><abbr class="term" data-tip="低评级 CCC 企业债期权调整利差（OAS），反映高杠杆算力云等边际买家的借债难度">CCC 利差</abbr> ${ccc.latestPct.toFixed(2)}% (90天 ${bpsStr(ccc.delta90dBps)})</span>` : '',
        hy.latestPct != null ? `<span class="chip ${hy.delta90dBps >= 75 ? 'warn' : ''}"><abbr class="term" data-tip="高收益企业债信用利差（HY OAS）">高收益利差</abbr> ${hy.latestPct.toFixed(2)}% (90天 ${bpsStr(hy.delta90dBps)})</span>` : '',
        ig.latestPct != null ? `<span class="chip"><abbr class="term" data-tip="投资级企业债信用利差（IG OAS）">投资级利差</abbr> ${ig.latestPct.toFixed(2)}%</span>` : '',
        spreads.cccMinusHyPctile2y != null ? `<span class="chip">CCC−HY 近2年 ${Number(spreads.cccMinusHyPctile2y).toFixed(0)} 分位</span>` : '',
        dgs10.latestPct != null ? `<span class="chip">10年美债 ${dgs10.latestPct.toFixed(2)}%</span>` : '',
      ].filter(Boolean).join('');
    }

    const spreadChartEl = document.getElementById('b6-spreads-chart');
    if (spreadChartEl) {
      const cccPts = filterByWindow(sSeries.ccc || [], 'date');
      const hyPts = filterByWindow(sSeries.hy || [], 'date');
      const igPts = filterByWindow(sSeries.ig || [], 'date');
      C.renderLineChart(spreadChartEl, {
        series: [
          { name: 'CCC 低评级利差 (%)', endLabel: 'CCC', color: '#9e2a2b', width: 2.3, points: cccPts },
          { name: '高收益债 HY 利差 (%)', endLabel: 'HY', color: '#9a580b', width: 2.0, points: hyPts },
          { name: '投资级 IG 利差 (%)', endLabel: 'IG', color: '#16425b', width: 1.6, dashed: true, points: igPts },
        ],
        yTitle: '纵轴：企业债信用利差 (%)',
        meta: { freq: '日频 · FRED', kind: '实测' },
        endLabels: true,
        dangerZoneAbove: { threshold: 12, label: '▲ 高风险融资收紧区 (CCC >12%)' },
        suffix: '%',
        decimals: 2,
        bridgeGaps: true,
        emptyText: '暂无 FRED 信用利差数据',
      });
    }
    const spreadNote = document.getElementById('b6-spreads-note');
    if (spreadNote) {
      const mainAsOf = (STORE && STORE.meta && (STORE.meta.maxDate || STORE.meta.landscapeAsOf)) || '';
      const freqHint = mainAsOf && b6.asOf && b6.asOf !== mainAsOf ? `（信用日频独立更新，主市场基准 ${mainAsOf}）` : '';
      spreadNote.textContent = `截至 ${b6.asOf || '—'}${freqHint} · 口径边界：ICE BofA 为全美信用债市场指数（非 AI 专属个券），用于监测高杠杆边际算力买家的再融资环境是否率先收紧。`;
    }

    // Right pane: toggle between Neocloud SEC Debt vs US Private Construction SAAR
    const isDebt = STATE.b6RightTab !== 'construction';
    const debtPane = document.getElementById('b6-debt-pane');
    const conPane = document.getElementById('b6-construction-pane');
    const rightLbl = document.getElementById('b6-right-label');
    if (debtPane) debtPane.hidden = !isDebt;
    if (conPane) conPane.hidden = isDebt;
    if (rightLbl) {
      rightLbl.textContent = isDebt
        ? '边际高杠杆算力云 SEC 债务与现金流覆盖（严禁与四大云厂汇总）'
        : '美国私人办公（含数据中心父口径）与电力月度土建支出（季调年化 $B）';
    }

    if (isDebt) {
      const nd = b6.neocloudDebt || {};
      const peers = nd.peers || [];
      const tbody = document.querySelector('#b6-debt-table tbody');
      if (tbody) {
        tbody.innerHTML = peers.length ? peers.map(p => {
          const dispName = p.name && p.name !== p.ticker ? ` ${esc(p.name)}` : '';
          const fpMatch = String(p.flowPeriod || '').match(/\(([^)]+)\)/);
          const periodBadge = fpMatch ? fpMatch[1] : '';
          return `
          <tr>
            <td><strong>${esc(p.ticker)}</strong>${dispName}<div style="font-size:10.5px;color:var(--ink-3)">${esc(p.role || '')}</div></td>
            <td class="num"><strong>${p.totalDebtB != null ? '$' + Number(p.totalDebtB).toFixed(2) + 'B' : '—'}</strong></td>
            <td class="num">${p.maturity12mB != null ? '$' + Number(p.maturity12mB).toFixed(2) + 'B' : '—'}</td>
            <td class="num ${p.capexToOcfX != null && p.capexToOcfX >= 2 ? 'neg' : ''}"><strong>${p.capexToOcfX != null ? Number(p.capexToOcfX).toFixed(2) + '×' : '—'}</strong></td>
            <td class="num hide-sm">${p.interestB != null ? '$' + Number(p.interestB).toFixed(2) + 'B' : '—'}</td>
            <td class="hide-sm" style="font-size:11px;font-family:var(--font-mono);white-space:nowrap">${esc(String(p.asOf || '—').replace(/^20/, ''))} ${p.sourceUrl ? `<a href="${esc(p.sourceUrl)}" target="_blank" rel="noopener">SEC ↗</a>` : ''}${periodBadge ? `<div style="font-size:10px;color:var(--ink-3);font-family:var(--font-sans)">${esc(periodBadge)}</div>` : ''}</td>
          </tr>
        `;
        }).join('') : '<tr><td colspan="6" class="note-muted">暂无上市算力云 SEC XBRL 债务记录</td></tr>';
      }
      const debtNote = document.getElementById('b6-debt-note');
      if (debtNote) {
        const omitTxt = (nd.omittedPeers || []).map(o => `${o.ticker}（${o.reason}）`).join('；');
        debtNote.textContent = `${nd.scopeNote || ''}${omitTxt ? ' 未纳入说明：' + omitTxt : ''}`;
      }
    } else {
      const con = b6.construction || {};
      const off = con.office || {};
      const pwr = con.power || {};
      const cChips = document.getElementById('b6-construction-chips');
      if (cChips) {
        const offMom = off.momPct != null ? ` · MoM ${fmtSigned(off.momPct, 2)}` : '';
        const offAcc = off.accel3m3mPp != null ? ` · Δ3M/3M ${fmtSigned(off.accel3m3mPp, 2, 'pp')}` : '';
        const pwrMom = pwr.momPct != null ? ` · MoM ${fmtSigned(pwr.momPct, 2)}` : '';
        const pwrAcc = pwr.accel3m3mPp != null ? ` · Δ3M/3M ${fmtSigned(pwr.accel3m3mPp, 2, 'pp')}` : '';
        cChips.innerHTML = [
          off.latestUsdB != null ? `<span class="chip accent"><abbr class="term" data-tip="季调折年率（SAAR）：剔除季节波动后按单月折算的全年土建支出规模">办公/数据中心年化</abbr> $${off.latestUsdB.toFixed(1)}B (同比 ${fmtSigned(off.yoyPct, 1)}${offMom}${offAcc})</span>` : '',
          (off.decelStreakMonths >= 2) ? `<span class="chip warn">办公/IDC MoM ${off.decelStreakMonths}连降</span>` : '',
          pwr.latestUsdB != null ? `<span class="chip">私人电力土建年化 $${pwr.latestUsdB.toFixed(1)}B (同比 ${fmtSigned(pwr.yoyPct, 1)}${pwrMom}${pwrAcc})</span>` : '',
          (pwr.decelStreakMonths >= 2) ? `<span class="chip warn">电力土建 MoM ${pwr.decelStreakMonths}连降</span>` : '',
        ].filter(Boolean).join('');
      }
      const conChartEl = document.getElementById('b6-construction-chart');
      if (conChartEl) {
        const offPts = (off.points || []).map(p => ({ date: p.fullDate || (p.date + '-01'), value: p.valueUsdB }));
        const pwrPts = (pwr.points || []).map(p => ({ date: p.fullDate || (p.date + '-01'), value: p.valueUsdB }));
        C.renderLineChart(conChartEl, {
          series: [
            { name: '美私人办公/数据中心土建 (年化 $B)', endLabel: '办公/IDC', color: '#16425b', width: 2.3, points: offPts },
            { name: '美私人电力土建 (年化 $B)', endLabel: '电力土建', color: '#1b5e3f', width: 2.1, points: pwrPts },
          ],
          yTitle: '纵轴：月度季调年化土建支出（十亿美元）',
          meta: { freq: '月频 · Census/FRED', kind: '实测' },
          endLabels: true,
          prefix: '$',
          suffix: 'B',
          decimals: 1,
          bridgeGaps: true,
          emptyText: '暂无月度土建支出数据',
        });
      }
      const conNote = document.getElementById('b6-construction-note');
      if (conNote) conNote.textContent = con.scopeNote || '';
    }
  }

  // ── Layer 2C: Line C (C1 Scissors, C2 Matrix, C3 Spend/Barbell, C4a/C4b) ──
  function renderLineC() {
    const c = STORE.lineC || {};
    renderTier0(c.stance, 'line-c-stance', 'line-c-head-badge');
    renderC1Scissors();
    renderC2Matrix();
    renderC3SpendBarbell();
    renderC4aRevisionsBasket();
    renderC4bAppRoi();
  }

  function renderC1Scissors() {
    const c1 = (STORE.lineC && STORE.lineC.c1Scissors) || {};
    const win = (c1.windows && c1.windows[STATE.c1Window]) || (c1.windows && c1.windows['90D']) || {};
    const scaleEl = document.getElementById('c1-scale-tabs');
    const dispEl = document.getElementById('c1-dispersion-pill');
    const chartEl = document.getElementById('c1-chart');
    const noteEl = document.getElementById('c1-note');
    if (!chartEl) return;

    if (STATE.c1View === 'scissors') {
      if (scaleEl) scaleEl.hidden = true;
      const d = win.dispersion || {};
      if (dispEl) {
        dispEl.innerHTML = [
          win.scissorsRatioLatest != null ? `<span class="chip warn">剪刀差 ${win.scissorsRatioLatest.toFixed(2)}倍 (B200 ${fmtSigned(win.b200OcpiDeltaPct, 1)} vs 美系三厂 ${fmtSigned(win.us3GeoMeanDeltaPct, 1)})</span>` : '',
          `<span class="chip">Google ${fmtSigned(d.googleDeltaPct, 0)} · OpenAI ${fmtSigned(d.openaiDeltaPct, 0)} · Anthropic ${fmtSigned(d.anthropicDeltaPct, 0)} · DeepSeek ${fmtSigned(d.deepseekDeltaPct, 0)}</span>`,
          win.hasUpstreamGap && win.gapNote ? `<span class="chip warn">${esc(win.gapNote)}</span>` : '',
        ].filter(Boolean).join('');
      }
      const rows = win.series || [];
      C.renderLineChart(chartEl, {
        series: [
          { name: 'B200 算力实成交', endLabel: 'B200算力', color: '#16425b', width: 2.3, points: rows.filter(r => r.b200OcpiBase100 != null).map(r => ({ date: r.date, value: r.b200OcpiBase100 })) },
          { name: 'H100 算力实成交', endLabel: 'H100算力', color: '#575249', width: 1.7, dashed: true, points: rows.filter(r => r.h100OcpiBase100 != null).map(r => ({ date: r.date, value: r.h100OcpiBase100 })) },
          { name: '美系三厂均值 (阴影=最高至最低)', endLabel: '美系Token', color: '#9e2a2b', width: 2.5, points: rows.filter(r => r.us3GeoMeanBase100 != null).map(r => ({ date: r.date, value: r.us3GeoMeanBase100, low: r.us3MinBase100, high: r.us3MaxBase100 })) },
          { name: 'DeepSeek 实成交', endLabel: 'DeepSeek', color: '#155e63', width: 1.8, dashed: true, points: rows.filter(r => r.deepseekBase100 != null).map(r => ({ date: r.date, value: r.deepseekBase100 })) },
        ],
        band: rows.filter(r => r.us3MinBase100 != null && r.us3MaxBase100 != null).map(r => ({ date: r.date, low: r.us3MinBase100, high: r.us3MaxBase100 })),
        bandColor: 'rgba(158, 42, 43, 0.09)',
        yTitle: '纵轴：归一化价格指数 (窗口起点=100)',
        ratioFormula: '剪刀差 = B200 实成交指数 ÷ 美系三厂 Token 实成交均值',
        meta: { freq: '日频 · 7D滚动', kind: '实测' },
        endLabels: true,
        refLines: [{ value: 100, label: '起点=100', color: '#6e685c' }],
        breakGapDays: 7,
        decimals: 1,
      });
      if (noteEl) noteEl.textContent = '注：Ornn Token 成交指数为各厂混合路由实成交价（样本 <1 年，未做季节性剔除），受模型结构迁移（如高价推理模型 vs 轻量 Flash 占比波动）影响。';
    } else {
      if (scaleEl) scaleEl.hidden = false;
      const lat = c1.labLatest || {};
      if (dispEl) {
        dispEl.innerHTML = ['anthropic', 'google', 'openai', 'deepseek'].filter(l => lat[l]).map(l =>
          `<span class="chip">${l.toUpperCase()} $${Number(lat[l].median7dUsdPer1m).toFixed(3)}/1M (${fmtSigned(lat[l].delta90dPct, 0)})</span>`
        ).join('');
      }
      const start = win.startDate || '';
      const labRows = (c1.labSeries || []).filter(r => !start || r.date >= start);
      const labs = [
        { key: 'anthropic', label: 'Anthropic', color: '#9e2a2b' },
        { key: 'google', label: 'Google', color: '#16425b' },
        { key: 'openai', label: 'OpenAI', color: '#1b5e3f' },
        { key: 'deepseek', label: 'DeepSeek', color: '#155e63' },
      ];
      C.renderLineChart(chartEl, {
        series: labs.map(l => ({
          name: `${l.label} ($/百万)`,
          endLabel: l.label,
          color: l.color,
          width: 2.1,
          points: labRows.filter(r => r.lab === l.key && r.median7dUsdPer1m != null).map(r => ({ date: r.date, value: r.median7dUsdPer1m })),
        })),
        endLabels: true,
        yScale: STATE.c1Scale,
        breakGapDays: 7,
        prefix: '$', suffix: '/1M', decimals: 3,
      });
      if (noteEl) noteEl.textContent = `7天滚动中位实成交价（每百万 Token 综合价）；当前纵轴为 ${STATE.c1Scale === 'log' ? '对数刻度' : '线性刻度'}。`;
    }
  }

  function renderC2Matrix() {
    const isEn = isEnLang();
    const c2 = (STORE.lineC && STORE.lineC.c2Profitability) || {};
    const models = c2.models || [];
    const tableWrap = document.getElementById('c2-table-wrap');
    const chartEl = document.getElementById('c2-chart');
    const tbody = document.querySelector('#c2-matrix-table tbody');
    const anchorsEl = document.getElementById('c2-closed-anchors');
    const poolMetaEl = document.getElementById('c2-pool-meta');
    const vintageStripEl = document.getElementById('c2-vintage-strip');
    const hwKey = STATE.c2Hw;
    const poolMode = STATE.c2PoolMode || 'elastic';
    const gmField = STATE.c2Util === 30 ? 'gm30Pct' : 'gm60Pct';
    const fpSpec = c2.fixedPoolSpec || {};

    if (poolMetaEl) {
      if (poolMode === 'elastic') {
        poolMetaEl.innerHTML = `<span class="v5-meta-txt">${isEn ? `Standard utilization assumption: ${STATE.c2Util}% daily average` : `常规假设：全天平均 ${STATE.c2Util}% 利用率（不区分白天与夜间）`}</span>`;
      } else if (poolMode === 'fixed') {
        const effPct = fpSpec.effective24hUtil != null ? (fpSpec.effective24hUtil * 100).toFixed(1) : '36.7';
        poolMetaEl.innerHTML = `${evTierBadgeHtml('proxy', isEn)} <span class="v5-meta-txt">${isEn ? `8h daytime at 80% + 16h night at 15% = ${effPct}% daily avg (all idle cost in inference)` : `白天 8 小时 80% + 夜间 16 小时 15% = 全天 ${effPct}% 利用率（夜间空转全算进推理）`}</span>`;
      } else if (poolMode === 'reclass') {
        const alphaPct = fpSpec.defaultRdAbsorbAlpha != null ? Math.round(fpSpec.defaultRdAbsorbAlpha * 100) : 80;
        poolMetaEl.innerHTML = `${evTierBadgeHtml('proxy', isEn)} <span class="v5-meta-txt warn">${isEn ? `${alphaPct}% of overnight idle depreciation shifted to R&D — inflates reported inference margin` : `把 ${alphaPct}% 的夜间空转折旧改记入研发费用 — 公司总支出不变，但推理账面毛利虚高`}</span>`;
      } else {
        poolMetaEl.innerHTML = `${evTierBadgeHtml('proxy', isEn)} <span class="v5-meta-txt">${isEn ? 'Overnight AI agents lift 16h night util from 15% to 50% → 60.0% daily average' : '夜间跑自动 Agent 把 16 小时利用率从 15% 拉到 50% → 全天利用率回到 60.0%'}</span>`;
      }
    }

    // 4-Vintage Cannibalization Strip (B300/B200/H200/H100)
    if (vintageStripEl) {
      const vc = (STORE.lineB && STORE.lineB.vintageCannibalization) || {};
      const vList = vc.vintages || [];
      if (vList.length) {
        const vChips = vList.map(v => {
          const isCur = String(v.hwKey || '').toLowerCase() === hwKey;
          const cls = v.status === 'CANNIBALIZER' ? 'up' : (v.status === 'SQUEEZED_TRANSITION' ? 'warn' : 'down');
          const lbl = isEn ? (v.statusLabelEn || v.status) : (v.statusLabelZh || v.status);
          const ownGm = v.medianOwnedGm60Pct != null ? fmtSigned(v.medianOwnedGm60Pct, 1) : '—';
          const rentGm = v.medianRentalGm60Pct != null ? fmtSigned(v.medianRentalGm60Pct, 1) : '—';
          return `<button type="button" class="chip ${cls}${isCur ? ' active-vintage' : ''}" data-c2-vintage-hw="${esc(v.hwKey || '')}" title="${esc(lbl)}"><strong>${esc(v.gpu)}</strong> ${isEn ? 'Own' : '自建'} ${ownGm} / ${isEn ? 'Rent' : '租'} ${rentGm} · ${esc(lbl)}</button>`;
        }).join('');
        const hopperWarn = (hwKey === 'h200' || hwKey === 'h100')
          ? `<span class="chip warn">${esc(isEn ? (vc.scopeNoteEn || 'FP4/FP8 frontier MoE inference only; Hopper retains BF16/FP8 training residual value.') : (vc.scopeNote || '仅衡量 FP4/FP8 前沿 MoE 推理；Hopper 在非 FP4 训练/微调仍具残值。'))}</span>`
          : '';
        vintageStripEl.innerHTML = vChips + hopperWarn;
      } else {
        vintageStripEl.innerHTML = '';
      }
    }

    const pickOwnedVal = own => {
      if (!own) return { val: null, subHtml: '' };
      if (poolMode === 'fixed') {
        const v = own.fixedPoolFullGmPct;
        const delta = (v != null && own.gm60Pct != null) ? (v - own.gm60Pct) : null;
        return {
          val: v,
          subHtml: delta != null ? `<div class="v5-cell-sub">${isEn ? 'vs 60% std' : '较60%口径'} ${fmtSigned(delta, 1, isEn ? ' pts' : '个点')}</div>` : '',
        };
      }
      if (poolMode === 'reclass') {
        const v = own.fixedPoolRdReclassGmPct;
        const gap = own.cogsRdIllusionGapPp;
        return {
          val: v,
          subHtml: gap != null ? `<div class="v5-cell-sub warn">${isEn ? `Boost +${Number(gap).toFixed(1)} pts` : `多算 +${Number(gap).toFixed(1)}个点`} · ${isEn ? 'True' : '真实'} ${fmtSigned(own.fixedPoolFullGmPct, 1)}</div>` : '',
        };
      }
      if (poolMode === 'agentic') {
        const ag = own.agentic_24x7 || {};
        const v = ag.fixedPoolFullGmPct;
        const closed = ag.idleGapClosedPp;
        return {
          val: v,
          subHtml: closed != null ? `<div class="v5-cell-sub pos">${isEn ? `Lift +${Number(closed).toFixed(1)} pts` : `提升 +${Number(closed).toFixed(1)}个点`}</div>` : '',
        };
      }
      return { val: own[gmField], subHtml: '' };
    };

    if (STATE.c2View === 'table') {
      if (tableWrap) tableWrap.hidden = false;
      if (chartEl) chartEl.hidden = true;
      if (tbody) {
        tbody.innerHTML = models.map(m => {
          const hw = (m.hardware && m.hardware[hwKey]) || null;
          const gb = (STATE.c2ShowGb300 && m.hardware && m.hardware.gb300) || null;
          const own = hw && hw.owned;
          const rent = hw && hw.rental;
          const pr = m.pricing || {};
          const ownPick = pickOwnedVal(own);
          const beTxt = own
            ? (own.unprofitableAt100 ? '<span class="neg">&gt;100%</span>' : `${own.breakevenUtilPct.toFixed(1)}%`)
            : '—';
          const gbPick = gb && gb.owned ? pickOwnedVal(gb.owned) : null;
          const gbHtml = (gbPick && gbPick.val != null)
            ? `<div style="margin-top:2px;font-size:10px;color:var(--purple)">GB300 Est. ${fmtSigned(gbPick.val, 1)}</div>`
            : '';
          const rentNoteHtml = (poolMode !== 'elastic' && rent)
            ? `<div class="v5-cell-sub">${isEn ? 'Elastic rent' : '按需无闲置'}</div>`
            : '';
          const legacyTag = m.bareSlug === 'deepseek/deepseek-v4.1-flash'
            ? ' <span class="badge observing" title="2026-09 旧版较高定价，现已由 1017 低价版接棒主力流量">旧版定价</span>'
            : '';
          const sharedAttr = m.sharedInferencexKey && !legacyTag ? ` data-tip="共用 ${esc(m.sharedInferencexKey)} 实测吞吐基准"` : '';
          const benchCell = hw
            ? `${esc(hw.framework || '')} ${esc(hw.precision || '')}${hw.runUrl ? ` <a href="${esc(hw.runUrl)}" target="_blank" rel="noopener">↗</a>` : ''}`
            : '<span style="color:var(--ink-3)">无该卡基准</span>';
          return `
            <tr>
              <td${sharedAttr}><strong>${esc(m.name.replace(/^[^:]+:\s*/, ''))}</strong> <span class="badge trend">${m.sharePct.toFixed(1)}%</span>${legacyTag}</td>
              <td class="num hide-sm">${fmtPrice(pr.inputUsdPer1m)} / ${fmtPrice(pr.inputCacheReadUsdPer1m)} / ${fmtPrice(pr.outputUsdPer1m)}</td>
              <td class="num">${ownPick.val != null ? gmPillHtml(ownPick.val) : '<span class="gm-pill na">—</span>'}${ownPick.subHtml}${gbHtml}</td>
              <td class="num">${rent ? gmPillHtml(rent[gmField]) : '<span class="gm-pill na">—</span>'}${rentNoteHtml}</td>
              <td class="num">${beTxt}</td>
              <td class="hide-sm" style="font-size:11px;color:var(--ink-2)">${benchCell}</td>
            </tr>
          `;
        }).join('');
      }
    } else {
      if (tableWrap) tableWrap.hidden = true;
      if (chartEl) chartEl.hidden = false;
      const seenNames = new Map();
      const groups = models.map(m => {
        let base = String(m.name || m.bareSlug || '').replace(/^[^:]+:\s*/, '').trim();
        if (base.length > 16) base = base.replace(/Instruct|Preview/gi, '').trim();
        let lbl = base.length > 15 ? base.slice(0, 15) : base;
        if (seenNames.has(lbl)) {
          const slugTail = String(m.bareSlug || '').split('/').pop().slice(-12);
          lbl = slugTail;
        }
        seenNames.set(lbl, true);
        return lbl;
      });
      let series;
      if (poolMode === 'reclass') {
        series = [
          { name: isEn ? `${hwKey.toUpperCase()} With Night Idle%` : `${hwKey.toUpperCase()} 含夜间空转%`, color: '#16425b', values: models.map(m => m.hardware && m.hardware[hwKey] && m.hardware[hwKey].owned ? m.hardware[hwKey].owned.fixedPoolFullGmPct : null) },
          { name: isEn ? `${hwKey.toUpperCase()} Idle to R&D%` : `${hwKey.toUpperCase()} 闲卡计入研发%`, color: '#b85d19', values: models.map(m => m.hardware && m.hardware[hwKey] && m.hardware[hwKey].owned ? m.hardware[hwKey].owned.fixedPoolRdReclassGmPct : null) },
          { name: isEn ? `${hwKey.toUpperCase()} Rental%` : `${hwKey.toUpperCase()} 租卡毛利%`, color: '#9e2a2b', values: models.map(m => m.hardware && m.hardware[hwKey] && m.hardware[hwKey].rental ? m.hardware[hwKey].rental[gmField] : null) },
        ];
      } else {
        const ownLabel = poolMode === 'fixed'
          ? (isEn ? `${hwKey.toUpperCase()} With Night Idle (36.7%)` : `${hwKey.toUpperCase()} 含夜间空转(36.7%)`)
          : (poolMode === 'agentic'
            ? (isEn ? `${hwKey.toUpperCase()} Overnight Agents (60%)` : `${hwKey.toUpperCase()} 夜间跑Agent(60%)`)
            : `${hwKey.toUpperCase()} 自建毛利%`);
        series = [
          { name: ownLabel, color: '#1b5e3f', values: models.map(m => { const own = m.hardware && m.hardware[hwKey] && m.hardware[hwKey].owned; return own ? pickOwnedVal(own).val : null; }) },
          { name: `${hwKey.toUpperCase()} 租卡毛利%`, color: '#9e2a2b', values: models.map(m => m.hardware && m.hardware[hwKey] && m.hardware[hwKey].rental ? m.hardware[hwKey].rental[gmField] : null) },
        ];
      }
      if (STATE.c2ShowGb300) {
        series.push({
          name: 'GB300 估算自建毛利%',
          color: '#5c4d7d',
          values: models.map(m => { const own = m.hardware && m.hardware.gb300 && m.hardware.gb300.owned; return own ? pickOwnedVal(own).val : null; }),
        });
      }
      C.renderGroupedBarChart(chartEl, {
        groups, series,
        yTitle: `纵轴：推理毛利率 (% · ${hwKey.toUpperCase()} · ${poolMode === 'elastic' ? `${STATE.c2Util}%利用率假设` : poolMode})`,
        ratioFormula: '口径：(API含缓存收入 − 推理算力成本) ÷ API收入',
        meta: { freq: '周榜实测吞吐', kind: '推算' },
        suffix: '%', decimals: 1,
        refLines: [{ value: 50, label: '50% 健康毛利', color: '#1b5e3f' }],
      });
    }

    if (anchorsEl) {
      const anchors = c2.closedAnchors || [];
      anchorsEl.innerHTML = `<span class="anchor-strip-title">闭源旗舰定价权锚点 · 无公开权重</span>` + anchors.map(a =>
        `<span class="anchor-pill"><strong>${esc(a.name.replace(/^[^:]+:\s*/, ''))}</strong> (${a.sharePct.toFixed(1)}%) · ${fmtPrice(a.inputUsdPer1m)}/${fmtPrice(a.outputUsdPer1m)}</span>`
      ).join('');
    }
  }

  function renderC3SpendBarbell() {
    const c = STORE.lineC || {};
    const c3 = c.c3SpendBarbell || {};
    const lw = c3.latestWeek || {};
    const pillsEl = document.getElementById('c3-pills');
    const subCtrls = document.getElementById('c3-barbell-ctrls');
    const barbellBox = document.getElementById('c3-barbell-box');
    const chartEl = document.getElementById('c3-chart');
    const noteEl = document.getElementById('c3-note');
    if (!chartEl) return;

    const namedShareNum = lw.othersSharePct != null ? (100 - Number(lw.othersSharePct)) : null;
    const namedShare = namedShareNum != null ? namedShareNum.toFixed(1) : '—';
    const geoRows = c3.geoBarbell || [];
    const cnGeo = geoRows.find(g => g.region === 'CN') || {};
    const usGeo = geoRows.find(g => g.region === 'US') || {};
    const cnNamedVol = cnGeo.volSharePct != null ? Number(cnGeo.volSharePct) : null;
    const usNamedVol = usGeo.volSharePct != null ? Number(usGeo.volSharePct) : null;
    const usNamedSpend = usGeo.spendSharePct != null ? Number(usGeo.spendSharePct) : null;
    const cnSiteVol = (namedShareNum != null && cnNamedVol != null) ? ((cnNamedVol * namedShareNum) / 100).toFixed(1) : '—';
    const usSiteVol = (namedShareNum != null && usNamedVol != null) ? ((usNamedVol * namedShareNum) / 100).toFixed(1) : '—';
    const othersPctTxt = lw.othersSharePct != null ? `${Number(lw.othersSharePct).toFixed(1)}%` : '—';
    if (pillsEl) {
      pillsEl.innerHTML = [
        `<span class="chip up">Top-9 具名模型全匹配 (占全站 ${namedShare}%)</span>`,
        (cnNamedVol != null && usNamedVol != null && usNamedSpend != null)
          ? `<span class="chip warn" title="全站含未列明 Others ${othersPctTxt}；若仅看 Top-9 具名模型内部，中国占 ${cnNamedVol.toFixed(1)}%、美国占 ${usNamedVol.toFixed(1)}% 但拿走 ${usNamedSpend.toFixed(1)}% 消费">全站流量偏差：中国 ${cnSiteVol}% · 美国 ${usSiteVol}% (美国占 Top-9 ${usNamedSpend.toFixed(0)}% 消费)</span>`
          : '',
        lw.totalTokensT != null ? `<span class="chip accent">最新周 ${lw.totalTokensT.toFixed(1)}T</span>` : '',
      ].filter(Boolean).join('');
    }

    if (STATE.c3View === 'corridor') {
      if (subCtrls) subCtrls.hidden = true;
      if (barbellBox) barbellBox.hidden = true;
      chartEl.hidden = false;
      const rows = filterByWindow(c3.weeklySpendCorridor || [], 'date');
      const c3Callouts = [];
      if (rows.length >= 4) {
        const firstR = rows.slice(0, 4).reduce((best, r) => (r.ceiling4to1UsdM < best.ceiling4to1UsdM ? r : best), rows[0]);
        const lastR = rows[rows.length - 1];
        const mult = firstR.ceiling4to1UsdM > 0 ? lastR.ceiling4to1UsdM / firstR.ceiling4to1UsdM : 0;
        if (mult >= 2) {
          c3Callouts.push({
            type: 'span',
            fromDate: firstR.date,
            fromValue: firstR.ceiling4to1UsdM,
            toDate: lastR.date,
            toValue: lastR.ceiling4to1UsdM,
            text: `周消费上限扩张 ${mult.toFixed(0)}× ($${firstR.ceiling4to1UsdM.toFixed(1)}M → $${lastR.ceiling4to1UsdM.toFixed(1)}M)`,
            color: '#16425b',
          });
        }
      }
      C.renderLineChart(chartEl, {
        series: [
          { name: '4:1 未缓存上限 ($M/wk)', color: '#16425b', width: 2.3, points: rows.map(r => ({ date: r.date, value: r.ceiling4to1UsdM, extra: `(${r.totalTokensT.toFixed(1)}T)` })) },
          { name: '15:1 / 75%缓存下限 ($M/wk)', color: '#155e63', width: 2.0, dashed: true, points: rows.map(r => ({ date: r.date, value: r.floor15to1Cache75UsdM })) },
        ],
        yTitle: '纵轴：Top-9 估算周消费额 (百万美元 $M · 流量)',
        ratioFormula: '假设带：4:1无缓存上限 vs 15:1/75%缓存下限（区别于Token调用量）',
        meta: { freq: '周频', kind: '推算' },
        band: rows.map(r => ({ date: r.date, low: r.floor15to1Cache75UsdM, high: r.ceiling4to1UsdM })),
        bandColor: 'rgba(22, 66, 91, 0.10)',
        callouts: c3Callouts,
        prefix: '$', suffix: 'M', decimals: 1, events: activeEvents('C'),
      });
      if (noteEl) {
        noteEl.textContent = lw.floor15to1Cache75UsdM != null
          ? `最新完整周 (${lw.date}) Top-9 隐含消费走廊 $${lw.floor15to1Cache75UsdM.toFixed(1)}M–$${lw.ceiling4to1UsdM.toFixed(1)}M/wk（4W 用量动量 ${fmtSigned(c3.volume4wVsPrior4wPct, 1)}；样本 <1 年，未做跨年季节性剔除）。`
          : '';
      }
    } else if (STATE.c3View === 'barbell') {
      if (subCtrls) subCtrls.hidden = false;
      if (STATE.c3BarbellSub === 'bars') {
        if (barbellBox) barbellBox.hidden = false;
        chartEl.hidden = true;
        const tiers = (c3.priceTierBarbell || []).filter(t => t.volSharePct > 0 || t.spendSharePct > 0);
        const geos = (c3.geoBarbell || []).filter(g => g.volSharePct > 0 || g.spendSharePct > 0);
        const renderBars = (title, list, keyField) => `
          <div class="barbell-panel">
            <div class="barbell-title"><span>${esc(title)}</span><span style="font-size:10px;color:var(--ink-3)">蓝=量% · 橙=消费%</span></div>
            ${list.map(it => `
              <div class="barbell-item">
                <div class="barbell-lbl"><strong>${esc(it[keyField])}</strong><span>量 ${it.volSharePct.toFixed(1)}% · 消费 ${it.spendSharePct.toFixed(1)}%</span></div>
                <div class="barbell-bars">
                  <div class="barbell-line"><span class="barbell-tag">Vol</span><div class="barbell-track"><div class="barbell-fill-vol" style="width:${Math.min(100, it.volSharePct).toFixed(1)}%"></div></div></div>
                  <div class="barbell-line"><span class="barbell-tag">Spend</span><div class="barbell-track"><div class="barbell-fill-spend" style="width:${Math.min(100, it.spendSharePct).toFixed(1)}%"></div></div></div>
                </div>
              </div>
            `).join('')}
          </div>
        `;
        if (barbellBox) {
          barbellBox.innerHTML = `<div class="barbell-grid">${renderBars('价格档位哑铃（Top-9 具名模型内 100%）', tiers, 'tier')}${renderBars('中美区域倒挂（Top-9 具名模型内 100%）', geos, 'region')}</div>`;
        }
        if (noteEl) noteEl.textContent = '低价 (<$1) 贡献 91%+ Token 流量，而高价 (>$5) 与美国闭源模型拿走超半数隐含消费额。';
      } else {
        if (barbellBox) barbellBox.hidden = true;
        chartEl.hidden = false;
        const tRows = filterByWindow(c.activePriceTiers || [], 'date');
        const dates = Array.from(new Set(tRows.map(r => r.date))).sort();
        const tierNames = ['免费', '<$1', '$1–5', '>$5', 'Others / 无法匹配'];
        const tierColors = ['#1b5e3f', '#155e63', '#16425b', '#5c4d7d', '#b8b0a1'];
        const map = new Map(tRows.map(r => [`${r.date}|${r.series}`, r.value]));
        C.renderStackedBarChart(chartEl, {
          groups: dates,
          yMax: 100,
          series: tierNames.map((name, i) => ({ name, color: tierColors[i], values: dates.map(d => map.get(`${d}|${name}`) || 0) })),
          suffix: '%', decimals: 1, axisDecimals: 0,
        });
        if (noteEl) noteEl.textContent = c3.othersTruncationNote || '';
      }
    } else {
      if (subCtrls) subCtrls.hidden = true;
      if (barbellBox) barbellBox.hidden = true;
      chartEl.hidden = false;
      const rows = filterByWindow(c3.weeklySpendCorridor || [], 'date');
      let c3VolCallout = null;
      if (rows.length >= 4) {
        const startIdx = rows.slice(0, 4).reduce((bestI, r, i, arr) => (r.totalTokensT < arr[bestI].totalTokensT ? i : bestI), 0);
        const startR = rows[startIdx];
        const endR = rows[rows.length - 1];
        const mult = startR && startR.totalTokensT > 0 ? endR.totalTokensT / startR.totalTokensT : 0;
        if (mult >= 2) {
          c3VolCallout = {
            text: `${startR.totalTokensT.toFixed(1)}T ──↗ 最新 ${endR.totalTokensT.toFixed(1)}T (暴涨 ${Math.round(mult)}×)`,
            color: '#1b5e3f',
            fromIndex: startIdx,
            toIndex: rows.length - 1,
          };
        }
      }
      C.renderStackedBarChart(chartEl, {
        groups: rows.map(r => r.date),
        series: [
          { name: 'Top-9 命名模型 (T)', color: '#16425b', values: rows.map(r => r.namedTokensT) },
          { name: 'Others (T)', color: '#cdc5b6', values: rows.map(r => Math.max(0, (r.totalTokensT || 0) - (r.namedTokensT || 0))) },
        ],
        topCallout: c3VolCallout,
        suffix: 'T', decimals: 1,
      });
      if (noteEl) noteEl.textContent = `52W 全平台周总 Token 消耗（Top-9 命名 vs Others）；最新周合计 ${lw.totalTokensT ? lw.totalTokensT.toFixed(1) : '—'}T。`;
    }

    // M1 Bennet Waterfall + Caching Parametric Bridge + Ornn Wedge + Implied Spend 4W Momentum
    renderC3V5Waterfall(c);
  }

  function renderC3V5Waterfall(lineC) {
    const slot = document.getElementById('c3-v5-waterfall-slot');
    if (!slot) return;
    const wf = (lineC && lineC.c3DeflationWaterfall) || null;
    const mom = (lineC && lineC.impliedSpendMomentum) || null;
    if (!wf && !mom) {
      slot.innerHTML = '';
      return;
    }
    const isEn = isEnLang();
    const stance = (lineC && lineC.stance) || {};

    // Resolve active waterfall slice for (c3WfWeight, c3WfWindow)
    const wMode = STATE.c3WfWeight || 'volume';
    const wWin = STATE.c3WfWindow || '52W';
    const winKeyLc = wWin === '8W' ? '8w' : '52w';
    let slice = null;
    if (wf) {
      if (wMode === 'expenditure') {
        slice = (wf.expenditureWeighted && wf.expenditureWeighted[winKeyLc]) || (wf.windows && wf.windows[wWin]);
      } else if (wMode === 'closed') {
        slice = (wf.closedSourceOnly && wf.closedSourceOnly[winKeyLc]) || (wf.windows && wf.windows[wWin]);
      } else {
        slice = (wf.windows && wf.windows[wWin]) || (wf.volumeWeighted && wf.volumeWeighted[winKeyLc]);
      }
    }

    const driverSummary = isEn ? (stance.deflationDriverSummaryEn || stance.deflationDriverSummary || '') : (stance.deflationDriverSummary || '');
    const cacheBridge = (wf && wf.cachingBridgeLatest) || {};
    const cacheScenarios = cacheBridge.scenarios || [];
    const ornnWedge = (wf && wf.realizedWedgeOrnn) || {};
    const ornnLabs = ornnWedge.labs || [];

    const momHtml = mom && mom.latest4wSpendUsdM != null ? `
      <div class="v5-momentum-strip">
        <div class="v5-momentum-top">
          <span class="sub-label" style="margin:0">${isEn ? 'Implied Spend 4W Momentum (OpenRouter 4:1 Listed Vol × Price)' : '公开路由近4周隐含支出动量（4:1 挂牌量×价）'} ${evTierBadgeHtml('proxy', isEn)}</span>
          <span style="font-family:var(--font-mono);font-size:10.5px;color:var(--ink-3)">${esc(mom.asOfWeek || '')}</span>
        </div>
        <div class="chips-row" style="margin:6px 0 4px">
          <span class="chip accent">${isEn ? 'Latest 4W Spend' : '近4周估算支出'} <strong>$${Number(mom.latest4wSpendUsdM).toFixed(1)}M</strong></span>
          <span class="chip ${mom.change4wPct >= 0 ? 'up' : 'down'}">${isEn ? '4W QoQ' : '近4周环比'} <strong>${fmtSigned(mom.change4wPct, 1)}</strong></span>
          <span class="chip up">${isEn ? 'Vol Contrib.' : '量贡献'} ${fmtSigned(mom.volumeContributionPp, 1, 'pp')}</span>
          <span class="chip ${mom.priceContributionPp < 0 ? 'warn' : 'up'}">${isEn ? 'Price Contrib.' : '价贡献'} ${fmtSigned(mom.priceContributionPp, 1, 'pp')}</span>
          <span class="chip">${isEn ? '12W QoQ' : '近12周环比'} ${fmtSigned(mom.change12wPct, 1)}</span>
        </div>
        <div class="v5-ts-caveat">${esc(isEn ? (mom.caveatEn || mom.caveat || '') : (mom.caveat || ''))}</div>
      </div>
    ` : '';

    const stepsRaw = (slice && slice.steps) || [];
    const sc4to1 = cacheScenarios.find(s => s.ioRatio === '4:1') || cacheScenarios[0];
    const wfSteps = [];
    if (slice && slice.startBlendedUsdPer1m != null) {
      wfSteps.push({
        label: isEn ? `Start (${slice.startDate || ''})` : `起点 (${slice.startDate || ''})`,
        value: Number(slice.startBlendedUsdPer1m),
        type: 'start',
      });
      stepsRaw.forEach(s => {
        wfSteps.push({
          label: isEn ? (s.labelEn || s.label) : (s.label || s.labelEn),
          value: Number(s.deltaUsd),
          type: 'delta',
          note: s.shareOfDropPct != null ? `${Number(s.shareOfDropPct).toFixed(1)}%` : '',
        });
      });
      wfSteps.push({
        label: isEn ? `End Listed (${slice.endDate || ''})` : `终点挂牌 (${slice.endDate || ''})`,
        value: Number(slice.endBlendedUsdPer1m),
        type: 'end',
      });
      if (wMode === 'volume' && sc4to1 && sc4to1.effUsd != null) {
        wfSteps.push({
          label: isEn ? `Cache ${sc4to1.cacheHitPct}% (4:1)` : `缓存${sc4to1.cacheHitPct}%测算`,
          value: Number(sc4to1.effUsd),
          type: 'bridge',
          badge: isEn ? 'Proxy' : '推算',
          note: sc4to1.deltaPct != null ? `${Number(sc4to1.deltaPct).toFixed(1)}%` : '',
        });
      }
    }

    slot.innerHTML = `
      ${momHtml}
      ${wf ? `
        <div class="v5-wf-box">
          <div class="v5-wf-head">
            <div>
              <div class="sub-label" style="margin-bottom:3px">${isEn ? 'Chained Exact Bennet Token Deflation Waterfall' : 'Token 降价三因子拆解（链式精确 Bennet 分解）'} ${evTierBadgeHtml('full', isEn)}</div>
              <div style="font-size:12px;color:var(--ink-2)">${esc(driverSummary)}</div>
            </div>
            <div class="v5-wf-ctrls">
              <div class="seg-group" id="c3-wf-weight-tabs">
                <button type="button" data-wf-weight="volume" class="${wMode === 'volume' ? 'active' : ''}">${isEn ? 'Vol-Weighted' : '用量加权'}</button>
                <button type="button" data-wf-weight="expenditure" class="${wMode === 'expenditure' ? 'active' : ''}">${isEn ? 'Spend-Weighted' : '支出加权'}</button>
                <button type="button" data-wf-weight="closed" class="${wMode === 'closed' ? 'active' : ''}">${isEn ? 'Closed-Only' : '纯闭源子集'}</button>
              </div>
              <div class="seg-group" id="c3-wf-win-tabs">
                <button type="button" data-wf-win="52W" class="${wWin === '52W' ? 'active' : ''}">${isEn ? '52W' : '近1年'}</button>
                ${wMode === 'volume' ? `<button type="button" data-wf-win="90D" class="${wWin === '90D' ? 'active' : ''}">${isEn ? '90D' : '90天'}</button>` : ''}
                <button type="button" data-wf-win="8W" class="${wWin === '8W' ? 'active' : ''}">${isEn ? '8W' : '近8周'}</button>
              </div>
            </div>
          </div>

          ${slice ? `
            <div class="chips-row" style="margin:8px 0 4px">
              <span class="chip accent">${isEn ? 'Blended Listed' : '加权挂牌均价'} $${Number(slice.startBlendedUsdPer1m).toFixed(2)} → $${Number(slice.endBlendedUsdPer1m).toFixed(2)}/1M (${fmtSigned(slice.totalDeltaPct, 1)})</span>
              ${slice.openWeightSharePpChange != null ? `<span class="chip">${isEn ? 'Open-Weight Share Δ' : '开源权重占比变动'} ${fmtSigned(slice.openWeightSharePpChange, 1, 'pp')}</span>` : ''}
              ${slice.truncationWeeksCount ? `<span class="chip warn">${isEn ? `Others truncation weeks: ${slice.truncationWeeksCount}` : `Others 截断周 ${slice.truncationWeeksCount} 周`}</span>` : ''}
            </div>
          ` : ''}

          <div id="chart-c3-waterfall" class="chart mid-compact"></div>

          <div class="v5-two-col" style="margin-top:10px">
            <div class="v5-mini-card v5-bridge-dashed">
              <div class="v5-mini-head">
                <span class="v5-mini-title">${isEn ? 'Caching Cost-Reduction Estimate (Isolated)' : '缓存命中降本测算（虚线隔离）'}</span>
                ${evTierBadgeHtml('proxy', isEn)}
              </div>
              <div class="table-wrap compact-table">
                <table>
                  <thead>
                    <tr>
                      <th>${isEn ? 'I:O & Cache Hit' : '读写比 · 命中率'}</th>
                      <th class="num">${isEn ? 'Listed' : '挂牌价'}</th>
                      <th class="num">${isEn ? 'Effective' : '折后价'}</th>
                      <th class="num">${isEn ? 'Impact' : '降幅'}</th>
                    </tr>
                  </thead>
                  <tbody>
                    ${cacheScenarios.map(sc => `
                      <tr>
                        <td><strong>${esc(sc.ioRatio)}</strong> · ${sc.cacheHitPct}% ${isEn ? 'hit' : '命中'}</td>
                        <td class="num">$${Number(sc.listUsd).toFixed(3)}</td>
                        <td class="num"><strong>$${Number(sc.effUsd).toFixed(3)}</strong></td>
                        <td class="num pos"><strong>${fmtSigned(sc.deltaPct, 1)}</strong></td>
                      </tr>
                    `).join('')}
                  </tbody>
                </table>
              </div>
              <div class="v5-mini-foot">${esc(isEn ? (cacheBridge.caveatEn || cacheBridge.caveat || '') : (cacheBridge.caveat || ''))}</div>
            </div>

            <div class="v5-mini-card">
              <div class="v5-mini-head">
                <span class="v5-mini-title">${isEn ? `Realized vs. Listed Discount (Ornn · ${ornnWedge.asOfDate || ''})` : `实成交 vs 目录价折价差（Ornn · ${ornnWedge.asOfDate || ''}）`}</span>
                ${evTierBadgeHtml('partial', isEn)}
              </div>
              <div class="table-wrap compact-table">
                <table>
                  <thead>
                    <tr>
                      <th>${isEn ? 'Lab' : '厂商'}</th>
                      <th class="num">${isEn ? 'Realized' : '实成交均价'}</th>
                      <th class="num">${isEn ? '4:1 List' : '旗舰挂牌'}</th>
                      <th class="num">${isEn ? 'Discount' : '隐含折价'}</th>
                    </tr>
                  </thead>
                  <tbody>
                    ${ornnLabs.map(l => `
                      <tr>
                        <td><strong>${esc(String(l.lab || '').toUpperCase())}</strong></td>
                        <td class="num">$${Number(l.otpiUsd).toFixed(3)}</td>
                        <td class="num">$${Number(l.flagship4to1ListUsd).toFixed(2)}</td>
                        <td class="num warn"><strong>${fmtSigned(l.impliedDiscountPct, 1)}</strong></td>
                      </tr>
                    `).join('')}
                  </tbody>
                </table>
              </div>
              <div class="v5-mini-foot">${esc(isEn ? 'Blends cache hits, smaller-model routing mix & enterprise volume discounts.' : (ornnWedge.note || '含缓存命中、小模型组合与企业承诺折扣三重混合因素。'))}</div>
            </div>
          </div>
        </div>
      ` : ''}
    `;

    // Wire waterfall sub-controls
    const wTabs = document.getElementById('c3-wf-weight-tabs');
    if (wTabs) {
      wTabs.addEventListener('click', e => {
        const btn = e.target.closest('button[data-wf-weight]');
        if (!btn) return;
        STATE.c3WfWeight = btn.getAttribute('data-wf-weight');
        if (STATE.c3WfWeight !== 'volume' && STATE.c3WfWindow === '90D') STATE.c3WfWindow = '52W';
        syncStateToUrl();
        renderC3V5Waterfall(lineC);
        if (I18N && I18N.getLang() === 'en') applyI18n(slot);
      });
    }
    const winTabs = document.getElementById('c3-wf-win-tabs');
    if (winTabs) {
      winTabs.addEventListener('click', e => {
        const btn = e.target.closest('button[data-wf-win]');
        if (!btn) return;
        STATE.c3WfWindow = btn.getAttribute('data-wf-win');
        syncStateToUrl();
        renderC3V5Waterfall(lineC);
        if (I18N && I18N.getLang() === 'en') applyI18n(slot);
      });
    }

    // Render waterfall chart
    const wfChartEl = document.getElementById('chart-c3-waterfall');
    if (wfChartEl && wfSteps.length) {
      const vc = v5Charts();
      const footerNote = isEn
        ? `Chained exact Bennet decomposition (residual ≈ 0 · ${slice.weeksCount || 0}W)`
        : `周度链式精确 Bennet 分解（无残差 · 覆盖 ${slice.weeksCount || 0} 周）`;
      if (typeof vc.renderWaterfallChart === 'function') {
        vc.renderWaterfallChart(wfChartEl, { steps: wfSteps, unit: '$', decimals: 2, isEn, footerNote });
      } else {
        wfChartEl.innerHTML = `
          <div class="table-wrap compact-table">
            <table>
              <thead><tr><th>${isEn ? 'Component' : '归因项'}</th><th class="num">${isEn ? 'USD / 1M' : '美元 / 百万'}</th><th class="num">${isEn ? 'Share / Note' : '占比 / 备注'}</th></tr></thead>
              <tbody>
                ${wfSteps.map(st => `
                  <tr>
                    <td><strong>${esc(st.label)}</strong> ${st.badge ? `<span class="badge watch">${esc(st.badge)}</span>` : ''}</td>
                    <td class="num">${st.type === 'delta' ? fmtSigned(st.value, 3, '') : fmt(st.value, 3, '$')}</td>
                    <td class="num">${esc(st.note || '—')}</td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        `;
      }
    }
  }

  function renderC4aRevisionsBasket() {
    const c = STORE.lineC || {};
    const rev = c.activePriceRevisions || {};
    const stripEl = document.getElementById('c4a-breadth-strip');
    if (stripEl) {
      stripEl.innerHTML = [
        `<span class="chip up">↑${rev.hikesCount || 0} 涨价</span>`,
        `<span class="chip down">↓${rev.cutsCount || 0} 降价</span>`,
        `<span class="chip accent">净 ${fmtSigned(rev.netBreadth, 0, '')} · 剔除 :batch/:tee</span>`,
      ].join('');
    }

    const revPane = document.getElementById('c4a-revisions-pane');
    const bskPane = document.getElementById('c4a-basket-pane');
    if (revPane) revPane.hidden = STATE.c4aView !== 'revisions';
    if (bskPane) bskPane.hidden = STATE.c4aView !== 'basket';

    if (STATE.c4aView === 'revisions') {
      const tbody = document.querySelector('#c4a-rev-table tbody');
      if (tbody) {
        const rows = (rev.rows || []).slice(0, 20);
        tbody.innerHTML = rows.length ? rows.map(r => {
          const outUnchanged = r.outputChangePct != null && Math.abs(Number(r.outputChangePct)) < 0.05;
          const hasInChange = r.oldInput != null && r.newInput != null && Number(r.oldInput) > 0 && Math.abs(Number(r.newInput) - Number(r.oldInput)) > 1e-6;
          const useInput = outUnchanged && hasInChange;
          const oldP = useInput ? r.oldInput : r.oldOutput;
          const newP = useInput ? r.newInput : r.newOutput;
          const pct = useInput ? (((Number(r.newInput) / Number(r.oldInput)) - 1) * 100) : r.outputChangePct;
          const prefixTag = useInput ? '<span style="color:var(--ink-3);font-size:10px;margin-right:3px">输入</span>' : '';
          return `
          <tr>
            <td><strong>${esc(r.name || r.modelId)}</strong>${r.inTopActive ? ' <span class="badge trend">热榜</span>' : ''}</td>
            <td class="num">${prefixTag}${fmtPrice(oldP)} → <strong>${fmtPrice(newP)}</strong></td>
            <td class="num ${signClass(pct)}"><strong>${fmtSigned(pct, 1)}</strong></td>
            <td>${esc(r.changeDate || '—')}</td>
          </tr>
        `;
        }).join('') : '<tr><td colspan="4" style="text-align:center;color:var(--ink-3);padding:14px">近 90D 无裸模型显著调价</td></tr>';
      }
    } else {
      const sel = document.getElementById('model-history-select');
      const histMap = c.activeModelHistory || {};
      if (sel && !sel.dataset.ready) {
        const models = (c.activeModels || []).filter(m => histMap[m.rankId] || histMap[m.baseId]);
        sel.innerHTML = `<option value="">活跃加权均价篮子 (Input / Output)</option>` + models.map(m => {
          const key = histMap[m.rankId] ? m.rankId : m.baseId;
          return `<option value="${esc(key)}">${esc(m.name || key)} (${m.share.toFixed(1)}%)</option>`;
        }).join('');
        sel.addEventListener('change', () => {
          STATE.selectedModel = sel.value;
          renderModelBasketChart();
        });
        sel.dataset.ready = '1';
      }
      renderModelBasketChart();
    }

    renderC4VcTide(c.c4dVcFundingTide || null);
  }

  function renderC4VcTide(vc) {
    const slot = document.getElementById('c4-vc-tide-slot');
    if (!slot) return;
    const qs = (vc && vc.quarters) || [];
    if (!qs.length) {
      slot.innerHTML = '';
      return;
    }
    const isEn = isEnLang();
    const warnText = isEn ? (vc.nonRevenueWarningEn || vc.nonRevenueWarning || '') : (vc.nonRevenueWarning || '');
    const basisLbl = b => b === 'half_year' ? (isEn ? 'Half-Year' : '半年口径') : (isEn ? 'Quarterly' : '单季口径');

    slot.innerHTML = `
      <div class="v5-vc-box">
        <div class="v5-mini-head" style="margin-bottom:6px">
          <span class="sub-label" style="margin:0">${isEn ? 'AI Primary VC Funding Tide (Non-Revenue Reference)' : '一级市场 AI 融资水位参照（非收入）'}</span>
          ${evTierBadgeHtml('manual', isEn)}
        </div>
        <div class="v5-nonrev-warning">
          <strong>${isEn ? 'NON-REVENUE WARNING:' : '非收入警示：'}</strong>
          ${esc(warnText)}
        </div>
        <div class="table-wrap compact-table">
          <table>
            <thead>
              <tr>
                <th>${isEn ? 'Period' : '期间'}</th>
                <th class="num">${isEn ? 'AI VC ($B)' : 'AI 融资 ($B)'}</th>
                <th class="num">${isEn ? 'AI Share' : '占全 VC%'}</th>
                <th class="num">${isEn ? 'vs. OR Ann.' : 'vs 路由年化'}</th>
                <th class="hide-sm">${isEn ? 'Source' : '一手源'}</th>
              </tr>
            </thead>
            <tbody>
              ${qs.map(q => `
                <tr>
                  <td><strong>${esc(q.quarter)}</strong> <span class="badge observing">${esc(basisLbl(q.periodBasis))}</span></td>
                  <td class="num"><strong>${fmt(q.aiVcUsdB, 1, '$', 'B')}</strong> <span style="color:var(--ink-3)">/ ${fmt(q.totalVcUsdB, 0, '$', 'B')}</span></td>
                  <td class="num warn"><strong>${fmt(q.aiShareOfTotalVcPct, 1, '', '%')}</strong></td>
                  <td class="num">${q.aiVcVsOpenrouterAnnualizedRatio != null ? `${Number(q.aiVcVsOpenrouterAnnualizedRatio).toFixed(1)}×` : '—'}</td>
                  <td class="hide-sm">${q.sourceUrl ? `<a href="${esc(q.sourceUrl)}" target="_blank" rel="noopener">${isEn ? 'Report ↗' : '公报 ↗'}</a>` : '—'}</td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
        <div class="v5-mini-foot">${isEn ? `Reference OpenRouter annualized spend mid: $${Number(vc.openrouterAnnualizedMidUsdB || 0).toFixed(2)}B · Half-year & quarterly figures must NOT be summed.` : `对照 OpenRouter 年化中位支出 $${Number(vc.openrouterAnnualizedMidUsdB || 0).toFixed(2)}B · 半年与单季严禁叠加汇总。`}</div>
      </div>
    `;
  }

  function renderModelBasketChart() {
    const c = STORE.lineC || {};
    const chartEl = document.getElementById('model-basket-chart');
    const noteEl = document.getElementById('model-basket-note');
    if (!chartEl) return;

    if (STATE.selectedModel && c.activeModelHistory && c.activeModelHistory[STATE.selectedModel]) {
      const pts = filterByWindow(c.activeModelHistory[STATE.selectedModel], 'date');
      C.renderLineChart(chartEl, {
        series: [
          { name: 'Output ($/1M)', color: '#16425b', width: 2.2, points: pts.map(p => ({ date: p.date, value: p.output })) },
          { name: 'Input ($/1M)', color: '#155e63', dashed: true, points: pts.map(p => ({ date: p.date, value: p.input })) },
        ],
        prefix: '$', suffix: '/1M', decimals: 2, events: activeEvents('C'),
      });
      if (noteEl) noteEl.textContent = `单模型历史调价阶梯：${STATE.selectedModel}。`;
      return;
    }

    const inRows = filterByWindow(c.activeInputBasket || [], 'date');
    const outRows = filterByWindow(c.activeOutputBasket || [], 'date');
    C.renderLineChart(chartEl, {
      series: [
        { name: '活跃加权 Output 均价', color: '#16425b', width: 2.2, points: outRows.map(r => ({ date: r.date, value: r.value, extra: `(覆盖 ${r.coverage}%)` })) },
        { name: '活跃加权 Input 均价', color: '#155e63', dashed: true, points: inRows.map(r => ({ date: r.date, value: r.value, extra: `(覆盖 ${r.coverage}%)` })) },
      ],
      prefix: '$', suffix: '/1M', decimals: 2, events: activeEvents(),
    });
    const lastOut = outRows[outRows.length - 1];
    if (noteEl) noteEl.textContent = lastOut ? `最新周价格覆盖率 ${Number(lastOut.coverage).toFixed(1)}%（按真实周用量加权）。` : '';
  }

  function renderC4bAppRoi() {
    const c = STORE.lineC || {};
    const bridge = c.macroPaybackBridge || {};
    const roi = c.appRoiLedger || {};

    const bridgeEl = document.getElementById('c4b-bridge');
    if (bridgeEl) {
      const cloudItems = (bridge.cloudAi || []).map(x =>
        `<div class="bridge-item"><span><strong>${esc(x.ticker)}</strong> ${esc(x.company)}</span><span class="bridge-val">$${Number(x.annualizedUsdB).toFixed(0)}B 年化收入</span></div>`
      ).join('');
      const saasItems = (bridge.saasAi || []).map(x => {
        const valStr = x.unit === 'PCT_YOY' ? `同比 +${Number(x.value).toFixed(0)}%` : `${x.value}B 智能体任务`;
        return `<div class="bridge-item"><span><strong>${esc(x.ticker)}</strong> ${esc(x.company)}</span><span class="bridge-val">${esc(valStr)}</span></div>`;
      }).join('');
      const labItems = (bridge.labArr || []).map(x =>
        `<div class="bridge-item"><span><strong>${esc(x.company)}</strong> (${esc(x.fiscalPeriod)})</span><span class="bridge-val">$${Number(x.annualizedUsdB).toFixed(0)}B 年化收入</span></div>`
      ).join('');
      bridgeEl.innerHTML = `
        <div class="bridge-header">
          <span class="chip accent">参照锚：主线 B 四大云厂年度资本开支 = $${Number(bridge.lineBBig4TtmCapexUsdB || 0).toFixed(1)}B</span>
          <span class="chip warn">▲ 云厂 AI 收入与实验室年化收入存在托管重叠，分项对照不直接相加</span>
        </div>
        <div class="bridge-grid">
          <div class="bridge-card"><div class="bridge-card-title">云厂披露 AI / 云年化收入</div>${cloudItems || '<span class="note-muted">—</span>'}</div>
          <div class="bridge-card"><div class="bridge-card-title">企业软件 AI 商业化</div>${saasItems || '<span class="note-muted">—</span>'}</div>
          <div class="bridge-card"><div class="bridge-card-title">基础模型实验室官方年化收入</div>${labItems || '<span class="note-muted">—</span>'}</div>
        </div>
      `;
    }

    const gridEl = document.getElementById('c4b-events-grid');
    if (gridEl) {
      if (STATE.c4bFilter === 'eco_proxy') {
        const eco = c.c4cEcosystem || {};
        const pkgs = eco.packages || [];
        const med = eco.medianGrowth4wPct;
        const fmtDl = n => {
          if (n == null) return '—';
          const v = Number(n);
          return v >= 1e6 ? `${(v / 1e6).toFixed(1)}M` : (v >= 1e3 ? `${(v / 1e3).toFixed(0)}K` : String(v));
        };
        gridEl.style.display = 'block';
        gridEl.innerHTML = `
          <div class="eco-proxy-banner">
            <span class="ev-badge ev-estimated">推算</span>
            <strong>高频生态代理（严格隔离 · 非收入）：</strong>${esc(String(eco.scopeWarning || 'npm/PyPI SDK 下载量仅反映开发者集成活跃度，严禁等同付费应用收入。').replace(/^高频生态代理[^：:]*[：:]\s*/, ''))}
          </div>
          <div class="chips-row" style="margin-bottom:8px">
            <span class="chip accent">近4周 vs 前4周下载环比中位 ${med != null ? fmtSigned(med, 1) : '—'}</span>
            <span class="chip">${eco.acceleratingCount || 0}/${eco.trackedCount || pkgs.length} 个核心 AI SDK 环比加速</span>
            <span class="chip">截至完整周 ${esc(eco.asOf || '—')}</span>
          </div>
          <div class="table-wrap compact-table">
            <table>
              <thead>
                <tr><th>SDK / 生态</th><th>生态</th><th class="num">最新完整周下载</th><th class="num">近4周 vs 前4周环比</th></tr>
              </thead>
              <tbody>
                ${pkgs.map(p => {
                  const g = p.growth4wVsPrior4wPct;
                  const pctW = g != null ? Math.min(100, Math.max(6, Math.abs(Number(g)) * 3.5)) : 0;
                  return `
                    <tr>
                      <td><strong>${esc(p.label || p.pkg)}</strong></td>
                      <td><span class="badge observing">${esc(p.ecosystem || '')}</span></td>
                      <td class="num" style="font-family:var(--font-mono)">${esc(fmtDl(p.latestWeeklyDownloads))}</td>
                      <td class="num ${g != null && g >= 0 ? 'pos' : 'neg'}">
                        <span class="eco-bar-track"><span class="eco-bar-fill${g != null && g < 0 ? ' neg' : ''}" style="width:${pctW.toFixed(0)}%"></span></span>
                        <strong>${g != null ? fmtSigned(g, 1) : '—'}</strong>
                      </td>
                    </tr>
                  `;
                }).join('')}
              </tbody>
            </table>
          </div>
        `;
      } else {
        gridEl.style.display = '';
        const ROI_ZH = {
        Salesforce: '单季处理 72 亿次 Agentforce 智能体工作单元（累计 152 亿次）；短期待履约订单 $33.6B（+14%）',
        Anthropic: '2026 年 10 月年化收入达 $81B（较 9 月单月新增 $10B）；年消费超百万美元大客户突破 11,900 家',
        Palantir: '美国商业收入同比暴涨 +148%（环比 +29%），首次超过美国政府板块；总营收同比 +96%',
        'Amazon (AWS)': 'AWS 营收同比 +39.3%（创近 5 年最快增速），年化收入突破 $184B',
        'Alphabet (Google Cloud)': 'Google Cloud 营收同比翻倍 +103% 至 $30.7B（年化 $122.8B）；云积压订单达 $560.8B',
        Microsoft: 'Azure 同比 +48%；微软云单季 $63.9B（年化 $255.6B，+30%）；商业待履约订单 $677B（+73%）',
        'Oracle (OCI)': 'OCI 算力云同比 +121% 至 $7.4B（年化 $29.6B）；总待履约订单飙升至 $664B（同比 +$209B）',
      };
      const rows = (roi.rows || []).filter(r => STATE.c4bFilter === 'all' || r.category === STATE.c4bFilter);
      const tierLabel = t => t === 'SEC_10Q_10K' ? 'SEC 财报' : (t === 'EARNINGS_RELEASE' ? '官方财报稿' : '官方披露');
      const tierCls = t => t === 'SEC_10Q_10K' ? 'confirmed' : 'trend';
      gridEl.innerHTML = rows.length ? rows.map(r => {
        const headlineZh = ROI_ZH[r.company] || r.yoyNote || r.metric;
        return `
          <div class="event-card">
            <div class="event-card-head">
              <span><strong>${esc(r.company)}</strong> · ${esc(r.fiscalPeriod)}</span>
              <span class="badge ${tierCls(r.disclosureTier)}">${esc(tierLabel(r.disclosureTier))}</span>
            </div>
            <div style="font-size:12px;font-weight:600;color:var(--ink);line-height:1.45">${esc(headlineZh)}</div>
            <div class="event-quote" title="SEC / 官方英文原文摘录">“${esc(r.sourceExcerpt)}”</div>
            <div style="display:flex;justify-content:space-between;align-items:center;font-size:11px;color:var(--ink-3)">
              <span>${esc(r.announcementDate || '')}</span>
              ${r.sourceUrl ? `<a href="${esc(r.sourceUrl)}" target="_blank" rel="noopener">一手原文 ↗</a>` : ''}
            </div>
          </div>
        `;
      }).join('') : '<div class="note-muted">当前分类暂无披露记录</div>';
      }
    }

    const models = c.activeModels || [];
    const cntEl = document.getElementById('c4b-audit-count');
    if (cntEl) cntEl.textContent = String(models.length);
    const auditTbody = document.querySelector('#c4b-audit-table tbody');
    if (auditTbody) {
      auditTbody.innerHTML = models.map(m => `
        <tr>
          <td><strong>${esc(m.name || m.baseId)}</strong></td>
          <td class="num">${m.share != null ? m.share.toFixed(1) + '%' : '—'}</td>
          <td class="num">${fmtPrice(m.inputPrice)}</td>
          <td class="num">${fmtPrice(m.inputCacheReadUsdPer1m)}</td>
          <td class="num">${fmtPrice(m.outputPrice)}</td>
          <td class="num hide-sm">${m.historyPoints || 0}</td>
          <td class="hide-sm" style="font-family:var(--font-mono);font-size:11px">${esc(m.firstSeen || '—')} → ${esc(m.lastSeen || '—')}</td>
        </tr>
      `).join('');
    }
  }

  // ── Layer 3: Cross-Line Normalized Sandbox ──────────────────────────────
  function renderSandbox() {
    const fracSlot = document.getElementById('sandbox-fractures-slot');
    if (fracSlot && window.MonitorStory && typeof window.MonitorStory.renderFractureGrid === 'function') {
      window.MonitorStory.renderFractureGrid(fracSlot, STORE, handleFractureInspect);
    }
    const sb = STORE.sandbox || {};
    const catalog = sb.series || [];
    const chipsEl = document.getElementById('sandbox-chips');
    const chartEl = document.getElementById('sandbox-chart');
    const noteEl = document.getElementById('sandbox-note');
    if (!catalog.length || !chartEl) return;

    if (chipsEl) {
      if (!chipsEl.dataset.ready) {
        chipsEl.innerHTML = catalog.map((item, idx) => {
          const active = STATE.sandboxSelected.includes(item.id);
          const col = C.PALETTE[idx % C.PALETTE.length];
          return `<button type="button" class="sandbox-chip${active ? ' active' : ''}" data-sid="${esc(item.id)}"><span class="dot" style="background:${col}"></span>${esc(item.label)}</button>`;
        }).join('');
        chipsEl.addEventListener('click', e => {
          const btn = e.target.closest('button[data-sid]');
          if (!btn) return;
          const sid = btn.dataset.sid;
          if (STATE.sandboxSelected.includes(sid)) {
            if (STATE.sandboxSelected.length > 1) {
              STATE.sandboxSelected = STATE.sandboxSelected.filter(x => x !== sid);
            }
          } else {
            STATE.sandboxSelected = STATE.sandboxSelected.concat(sid);
          }
          renderSandbox();
        });
        chipsEl.dataset.ready = '1';
      }
      chipsEl.querySelectorAll('button[data-sid]').forEach(b => b.classList.toggle('active', STATE.sandboxSelected.includes(b.dataset.sid)));
    }

    const picked = catalog.filter(it => STATE.sandboxSelected.includes(it.id));
    if (!picked.length) return;

    // True common overlapping start date across all selected series
    const filteredSets = picked.map(item => {
      const pts = filterByWindow(item.points || [], 'date')
        .filter(p => p.value != null && Number.isFinite(p.value) && p.value !== 0)
        .sort((a, b2) => String(a.date).localeCompare(String(b2.date)));
      return { item, idx: catalog.indexOf(item), pts };
    }).filter(x => x.pts.length);
    if (!filteredSets.length) return;

    const commonStart = filteredSets.reduce((mx, x) => {
      const d0 = String(x.pts[0].date).slice(0, 10);
      return (!mx || d0 > mx) ? d0 : mx;
    }, '');

    const normSeries = [];
    const baseDates = [];
    filteredSets.forEach(({ item, idx, pts }) => {
      // Slice from commonStart (for monthly YYYY-MM series, match YYYY-MM >= commonStart.slice(0,7))
      const isMonthly = String(pts[0].date).length === 7;
      const cut = isMonthly ? commonStart.slice(0, 7) : commonStart;
      const aligned = pts.filter(p => String(p.date) >= cut);
      const usePts = aligned.length >= 2 ? aligned : pts;
      const base = Math.abs(usePts[0].value);
      baseDates.push(`${item.shortLabel || item.label} (${usePts[0].date})`);
      normSeries.push({
        name: item.label,
        endLabel: item.shortLabel || item.label,
        color: C.PALETTE[idx % C.PALETTE.length],
        points: usePts.map(p => ({
          date: p.date,
          value: (p.value / base) * 100,
          extra: `(原值 ${Number(p.value).toFixed(2)}${item.unit || ''})`,
        })),
      });
    });

    C.renderLineChart(chartEl, {
      series: normSeries,
      endLabels: true,
      decimals: 1,
      yScale: STATE.sandboxScale,
      refLines: [{ value: 100, label: '起点 100', color: '#6e685c', align: 'left' }],
      bridgeGaps: true,
      events: activeEvents('sandbox'),
      emptyText: '所选序列在当前时间窗口内无共同重叠数据',
    });
    const takeawayEl = document.getElementById('sandbox-takeaway');
    if (takeawayEl) {
      const perf = normSeries.map(s => {
        const last = s.points[s.points.length - 1];
        const chg = last ? (last.value - 100) : null;
        return { name: s.name, chg, lastVal: last ? last.value : null };
      }).filter(x => x.chg != null).sort((a, b2) => b2.chg - a.chg);
      if (perf.length >= 2) {
        const top = perf[0];
        const bot = perf[perf.length - 1];
        const spread = top.chg - bot.chg;
        const summaryParts = perf.map(p => `${p.name} ${fmtSigned(p.chg, 1)}`).join(' · ');
        takeawayEl.innerHTML = `<strong>跨线读数（自 ${esc(commonStart)} 同起点归一化）：</strong>${esc(summaryParts)}。最大分化来自 <strong>${esc(top.name)}</strong> 与 <strong>${esc(bot.name)}</strong>（累计剪刀差 ${spread.toFixed(1)} 个百分点）。`;
      } else if (perf.length === 1) {
        takeawayEl.innerHTML = `<strong>跨线读数（自 ${esc(commonStart)}）：</strong>${esc(perf[0].name)} 累计变化 ${fmtSigned(perf[0].chg, 1)}；可点击下方标签叠加其他主线序列对照。`;
      } else {
        takeawayEl.innerHTML = '';
      }
    }
    if (noteEl) noteEl.textContent = `共同重叠起点（= 100）：${commonStart} · 纳入序列：${baseDates.join(' · ')}。`;

    const fullSeesaw = document.getElementById('full-seesaw-slot');
    if (fullSeesaw && !fullSeesaw.dataset.mounted && window.MonitorStory && typeof window.MonitorStory.renderSeesawSimulator === 'function') {
      window.MonitorStory.renderSeesawSimulator(fullSeesaw, STORE);
      fullSeesaw.dataset.mounted = '1';
    }

    renderSandboxScarcityMatrix(sb.scarcityTransferMatrix || null);
    renderSandboxEarningsScorecard(sb.earningsFalsificationScorecard || null);
  }

  function renderSandboxScarcityMatrix(stm) {
    const host = document.getElementById('sandbox-scarcity-matrix');
    if (!host) return;
    const pairs = (stm && stm.pairs) || [];
    if (!pairs.length) {
      host.hidden = true;
      return;
    }
    host.hidden = false;
    const isEn = isEnLang();
    const policy = isEn ? (stm.noMarketPricePolicyEn || stm.noMarketPricePolicy || '') : (stm.noMarketPricePolicy || '');

    host.innerHTML = `
      <div class="card-head wrap-head">
        <div>
          <h3>${isEn ? '5-Pair Input-Output Scarcity Transfer Matrix' : '产业链五组「上下游稀缺价差」'}</h3>
          <p class="card-sub">${esc(policy)}</p>
        </div>
        <div class="ctrl-row">
          <span class="badge confirmed">${isEn ? 'Zero Equity Prices · Zero P/E' : '零股价 · 零PE · 纯基本面价差'}</span>
        </div>
      </div>
      <div class="table-wrap compact-table">
        <table id="s1-scarcity-table">
          <thead>
            <tr>
              <th>${isEn ? 'Pair (Upstream → Downstream)' : '传导配对（上游卖水人 → 下游买单方）'}</th>
              <th>${isEn ? 'Upstream Reading' : '上游读数'}</th>
              <th>${isEn ? 'Downstream Reading' : '下游读数'}</th>
              <th class="num">${isEn ? 'Spread' : '稀缺价差'}</th>
              <th>${isEn ? 'Transfer Status' : '转移状态'}</th>
              <th class="hide-sm">${isEn ? 'Tier' : '证据级'}</th>
              <th class="hide-sm">${isEn ? 'Watch / Verify' : '拐点判据'}</th>
            </tr>
          </thead>
          <tbody>
            ${pairs.map(p => {
              const upLbl = isEn ? (p.upstreamLabelEn || p.upstreamLabel) : (p.upstreamLabel || p.upstreamLabelEn);
              const dnLbl = isEn ? (p.downstreamLabelEn || p.downstreamLabel) : (p.downstreamLabel || p.downstreamLabelEn);
              const stLbl = isEn ? (p.statusLabelEn || p.statusLabel) : (p.statusLabel || p.statusLabelEn);
              const tone = p.tone || 'watch';
              return `
                <tr>
                  <td class="wrap-cell">
                    <div><strong style="font-family:var(--font-mono)">${esc(p.id)}</strong> · <strong>${esc(upLbl)}</strong></div>
                    <div style="font-size:11px;color:var(--ink-3)">→ ${esc(dnLbl)}</div>
                  </td>
                  <td style="font-family:var(--font-mono);font-size:11.5px">${esc(isEn ? (p.upstreamReadingEn || p.upstreamReading || '—') : (p.upstreamReading || '—'))}</td>
                  <td style="font-family:var(--font-mono);font-size:11.5px">${esc(isEn ? (p.downstreamReadingEn || p.downstreamReading || '—') : (p.downstreamReading || '—'))}</td>
                  <td class="num" style="font-family:var(--font-mono)"><strong>${esc(isEn ? (p.spreadReadingEn || p.spreadReading || '—') : (p.spreadReading || '—'))}</strong></td>
                  <td><span class="stance-state-pill tone-${esc(tone)}" style="font-size:10.5px;padding:1.5px 7px">${esc(stLbl)}</span></td>
                  <td class="hide-sm">${evTierBadgeHtml(p.evidenceBadge, isEn)}</td>
                  <td class="hide-sm wrap-cell" style="font-size:11px;color:var(--ink-2)">
                    <span>${esc(isEn ? (p.watchForEn || p.watchFor || '') : (p.watchFor || ''))}</span>
                    ${p.targetAnchor ? ` <button type="button" class="fracture-inspect-btn" data-scroll-target="${esc(p.targetAnchor)}">${isEn ? 'Inspect →' : '核查 →'}</button>` : ''}
                  </td>
                </tr>
              `;
            }).join('')}
          </tbody>
        </table>
      </div>
    `;
  }

  function renderSandboxEarningsScorecard(sc) {
    const host = document.getElementById('sandbox-earnings-scorecard');
    if (!host) return;
    const items = (sc && sc.items) || [];
    if (!items.length) {
      host.hidden = true;
      return;
    }
    host.hidden = false;
    const isEn = isEnLang();
    const counts = sc.summaryCounts || {};

    host.innerHTML = `
      <div class="card-head wrap-head">
        <div>
          <h3>${isEn ? '8-Item Quarterly Earnings Falsification Scorecard' : '财报季 8 项核心证伪清单'}</h3>
          <p class="card-sub">${isEn ? `As of ${sc.asOfDate || 'latest'} · Deterministic hard-threshold rules across CAPEX, FCF, cloud backlog, depreciation, oligopoly flips, silicon GM, power orders & credit.` : `截至 ${sc.asOfDate || '最新'} · 零主观确定性硬判据，逐项检验资本周期核心假设是否成立或触发证伪。`}</p>
        </div>
        <div class="chips-row">
          <span class="chip up">${isEn ? 'Intact' : '未证伪'} <strong>${counts.intact ?? 0}</strong></span>
          <span class="chip warn">${isEn ? 'Watch' : '预警'} <strong>${counts.watch ?? 0}</strong></span>
          <span class="chip down">${isEn ? 'Falsified' : '触发证伪'} <strong>${counts.falsified ?? 0}</strong></span>
          ${counts.pending > 0 ? `<span class="chip">${isEn ? 'Pending' : '待激活'} <strong>${counts.pending}</strong></span>` : ''}
        </div>
      </div>
      <div class="v5-scorecard-grid" id="s4-scorecard-grid">
        ${items.map(it => {
          const title = isEn ? (it.titleEn || it.title) : (it.title || it.titleEn);
          const stLbl = isEn ? (it.statusLabelEn || it.status) : (it.statusLabelZh || it.status);
          const reading = isEn ? (it.readingEn || it.reading) : (it.reading || it.readingEn);
          const tone = it.tone || (it.status === 'falsified' ? 'danger' : (it.status === 'intact' ? 'positive' : (it.status === 'watch' ? 'watch' : 'neutral')));
          return `
            <div class="v5-sc-tile tone-${esc(tone)}" data-scorecard-id="${esc(it.id)}">
              <div class="v5-sc-top">
                <span class="v5-sc-id"><strong>${esc(it.id)}</strong> · ${esc(title)}</span>
                <span style="display:inline-flex;align-items:center;gap:4px">
                  ${evTierBadgeHtml(it.evidenceBadge, isEn)}
                  <span class="stance-state-pill tone-${esc(tone)}" style="font-size:10.5px;padding:1px 7px">${esc(stLbl)}</span>
                </span>
              </div>
              <div class="v5-sc-reading">${esc(reading || '—')}</div>
              <div class="v5-sc-rules">
                <div><span class="pos">${isEn ? 'Intact:' : '未证伪：'}</span> ${esc(isEn ? (it.ruleIntactEn || it.ruleIntact || '—') : (it.ruleIntact || '—'))}</div>
                <div><span class="neg">${isEn ? 'Falsified:' : '证伪线：'}</span> ${esc(isEn ? (it.ruleFalsifiedEn || it.ruleFalsified || '—') : (it.ruleFalsified || '—'))}</div>
              </div>
              ${it.targetAnchor ? `<div class="v5-sc-foot"><button type="button" class="fracture-inspect-btn" data-scroll-target="${esc(it.targetAnchor)}">${isEn ? 'Verify Underlying →' : '直达底层验证 →'}</button></div>` : ''}
            </div>
          `;
        }).join('')}
      </div>
    `;
  }

  function isFullModeTarget(id) {
    if (!id) return false;
    const clean = String(id).replace(/^#/, '');
    return clean === 'line-a'
      || clean === 'line-b'
      || clean === 'line-c'
      || clean === 'sandbox'
      || clean === 'landscape'
      || clean === 'full-seesaw-card'
      || clean.startsWith('section-')
      || clean.startsWith('sandbox-')
      || clean.startsWith('a3-')
      || clean.startsWith('a4-')
      || clean.startsWith('b4-')
      || clean.startsWith('b5-')
      || clean.startsWith('c3-')
      || clean.startsWith('c4-');
  }

  let syncNavSpy = null;

  function applyViewModeDom(mode) {
    const isStory = mode === 'story';
    document.body.classList.toggle('mode-story', isStory);
    document.body.classList.toggle('mode-full', !isStory);
    document.querySelectorAll('#view-mode-toggle button[data-view-mode]').forEach(b => {
      b.classList.toggle('active', b.getAttribute('data-view-mode') === mode);
    });
  }

  function setViewMode(mode, opts) {
    const options = opts || {};
    const next = mode === 'full' ? 'full' : 'story';
    const changed = STATE.viewMode !== next;
    STATE.viewMode = next;
    applyViewModeDom(next);

    if (STORE && !options.skipRender) {
      renderAll();
    }
    if (!options.skipUrlSync) syncStateToUrl();
    if (typeof syncNavSpy === 'function') syncNavSpy();

    if (options.scrollTarget) {
      const targetEl = document.getElementById(String(options.scrollTarget).replace(/^#/, ''));
      if (targetEl) {
        requestAnimationFrame(() => {
          targetEl.scrollIntoView({ behavior: options.instant ? 'auto' : 'smooth', block: 'start' });
        });
      }
    } else if (changed && options.scrollTop) {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  }

  const I18N = window.MonitorI18n || null;
  function applyI18n(root) {
    if (I18N && typeof I18N.applyDom === 'function') {
      I18N.applyDom(root || document.body);
    }
  }
  function setLang(lang) {
    if (!I18N) return;
    const next = I18N.setLang(lang);
    STATE.lang = next;
    const toggle = document.getElementById('lang-toggle');
    if (toggle) {
      toggle.querySelectorAll('button[data-lang]').forEach(b => {
        b.classList.toggle('active', b.getAttribute('data-lang') === next);
      });
    }
    syncStateToUrl();
    renderAll();
    const drawer = document.getElementById('coverage-drawer');
    if (drawer && !drawer.hidden) renderCoverageDrawer();
  }

  window.MonitorApp = { setViewMode, setLang };

  function renderAll() {
    if (!STORE) return;
    renderOverview();
    if (STATE.viewMode === 'story') {
      renderStoryBriefing();
    } else {
      renderLineA();
      renderLineB();
      renderLineC();
      renderSandbox();
    }
    if (typeof syncNavSpy === 'function') syncNavSpy();
    applyI18n(document.body);
  }

  function bindSeg(id, attr, onSelect) {
    const el = document.getElementById(id);
    if (!el) return;
    el.addEventListener('click', e => {
      const btn = e.target.closest(`button[${attr}]`);
      if (!btn) return;
      el.querySelectorAll('button').forEach(b => b.classList.toggle('active', b === btn));
      onSelect(btn.getAttribute(attr));
      if (I18N && I18N.getLang() === 'en' && id !== 'lang-toggle') {
        applyI18n(document.body);
      }
    });
  }

  function bindControls() {
    // Editorial Reading Mode Switcher (Story Briefing vs Full Research)
    bindSeg('view-mode-toggle', 'data-view-mode', v => {
      setViewMode(v, { scrollTop: v === 'story' });
    });

    // Bilingual Language Switcher (Simplified Chinese <-> English)
    bindSeg('lang-toggle', 'data-lang', v => {
      setLang(v);
    });

    // Topbar navigation links (Story nav scrolls scenes; Full nav auto-switches to Full Research)
    document.querySelectorAll('.nav-links a[href^="#"]').forEach(a => {
      a.addEventListener('click', e => {
        const targetId = (a.getAttribute('href') || '').slice(1);
        if (!targetId) return;
        e.preventDefault();
        if (isFullModeTarget(targetId) && STATE.viewMode !== 'full') {
          setViewMode('full', { scrollTarget: targetId });
        } else {
          const el = document.getElementById(targetId);
          if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
      });
    });

    // Global delegated scroll for Tier 0 Pillar Chips, Macro A->B->C cards, and 7D Signal Tape
    document.addEventListener('click', e => {
      const chip = e.target.closest('[data-scroll-target]');
      if (chip) {
        const targetId = chip.getAttribute('data-scroll-target');
        if (targetId && isFullModeTarget(targetId) && STATE.viewMode !== 'full') {
          setViewMode('full', { scrollTarget: targetId });
        } else {
          const el = targetId && document.getElementById(targetId);
          if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
        return;
      }

      // B1 5-Card Ladder click
      const lCard = e.target.closest('.ladder-card[data-b1-gpu]');
      if (lCard) {
        STATE.b1Gpu = lCard.getAttribute('data-b1-gpu');
        syncStateToUrl();
        renderB1Desk();
        return;
      }

      // B1 dynamic sub-controls (compare sub-toggle & payback util)
      const cmpBtn = e.target.closest('#b1-compare-sub button[data-sub]');
      if (cmpBtn) {
        STATE.b1CompareSub = cmpBtn.getAttribute('data-sub');
        renderB1Desk();
        return;
      }
      const utilBtn = e.target.closest('#b1-util-tabs button[data-util]');
      if (utilBtn) {
        STATE.b1PaybackUtil = Number(utilBtn.getAttribute('data-util'));
        renderB1Desk();
        return;
      }

      // C2 4-Vintage quick-switch chip click
      const vintBtn = e.target.closest('#c2-vintage-strip button[data-c2-vintage-hw]');
      if (vintBtn) {
        const hw = vintBtn.getAttribute('data-c2-vintage-hw');
        if (['b300', 'b200', 'h200', 'h100'].includes(hw)) {
          STATE.c2Hw = hw;
          syncControlsFromState();
          syncStateToUrl();
          renderC2Matrix();
          if (I18N && I18N.getLang() === 'en') applyI18n(document.getElementById('section-c2'));
        }
        return;
      }
    });

    // Global window & events
    bindSeg('window-presets', 'data-days', v => { STATE.windowDays = Number(v); syncStateToUrl(); renderAll(); });
    const evToggle = document.getElementById('toggle-events');
    if (evToggle) evToggle.addEventListener('change', () => { STATE.showEvents = evToggle.checked; renderAll(); });

    // Line A controls
    bindSeg('a1-metric-toggle', 'data-metric', v => { STATE.a1Metric = v; renderLineA(); });
    bindSeg('a2-unit-toggle', 'data-unit', v => { STATE.a2Unit = v; renderLineA(); });
    bindSeg('a3-mode-toggle', 'data-mode', v => { STATE.a3Mode = v; STATE.a3View = 'pipeline'; syncControlsFromState(); renderLineA(); });
    bindSeg('a3-view-tabs', 'data-a3-view', v => { STATE.a3View = v; syncStateToUrl(); renderLineA(); });
    bindSeg('a4-tab-toggle', 'data-tab', v => { STATE.a4Tab = v; syncStateToUrl(); renderLineA(); });
    bindSeg('a5-mode-toggle', 'data-mode', v => { STATE.a5Mode = v; renderLineA(); });

    // Line B controls
    bindSeg('b1-mode-tabs', 'data-mode', v => { STATE.b1Mode = v; syncStateToUrl(); renderB1Desk(); });
    bindSeg('b1-view-tabs', 'data-view', v => { STATE.b1View = v; syncStateToUrl(); renderB1Desk(); });
    const histCb = document.getElementById('b1-show-history');
    if (histCb) histCb.addEventListener('change', () => { STATE.b1ShowHistory = histCb.checked; syncStateToUrl(); renderB1Desk(); });
    bindSeg('b2-view-tabs', 'data-view', v => { STATE.b2View = v; renderB2Basis(); });
    bindSeg('b2-gpu-tabs', 'data-gpu', v => { STATE.b2Gpu = v; renderB2Basis(); });
    bindSeg('b2-unit-tabs', 'data-unit', v => { STATE.b2Unit = v; renderB2Basis(); });
    bindSeg('b3-view-tabs', 'data-view', v => { STATE.b3View = v; renderB3Availability(); });
    bindSeg('b4a-mode-tabs', 'data-mode', v => { STATE.b4aMode = v; renderB4B5Hyperscaler(); });
    bindSeg('b4b-metric-tabs', 'data-metric', v => { STATE.b4bMetric = v; syncStateToUrl(); renderB4B5Hyperscaler(); });
    const orclCb = document.getElementById('b4b-include-orcl');
    if (orclCb) orclCb.addEventListener('change', () => {
      STATE.b4bIncludeOrcl = orclCb.checked;
      STATE.b4DaGroup = STATE.b4bIncludeOrcl ? 'big5' : 'big4ExOrcl';
      syncStateToUrl();
      renderB4B5Hyperscaler();
    });
    bindSeg('b6-right-tabs', 'data-tab', v => { STATE.b6RightTab = v; syncStateToUrl(); renderB6Credit(); });

    // Line C controls
    bindSeg('c1-view-tabs', 'data-view', v => { STATE.c1View = v; syncStateToUrl(); renderC1Scissors(); });
    bindSeg('c1-window-tabs', 'data-win', v => { STATE.c1Window = v; renderC1Scissors(); });
    bindSeg('c1-scale-tabs', 'data-scale', v => { STATE.c1Scale = v; renderC1Scissors(); });
    bindSeg('c2-view-tabs', 'data-view', v => { STATE.c2View = v; renderC2Matrix(); });
    bindSeg('c2-util-tabs', 'data-util', v => { STATE.c2Util = Number(v); STATE.c2PoolMode = 'elastic'; syncControlsFromState(); syncStateToUrl(); renderC2Matrix(); });
    bindSeg('c2-hw-tabs', 'data-hw', v => { STATE.c2Hw = v; syncStateToUrl(); renderC2Matrix(); });
    bindSeg('c2-pool-tabs', 'data-pool', v => { STATE.c2PoolMode = v; syncStateToUrl(); renderC2Matrix(); });
    const gbCb = document.getElementById('c2-gb300-toggle');
    if (gbCb) gbCb.addEventListener('change', () => { STATE.c2ShowGb300 = gbCb.checked; renderC2Matrix(); });
    bindSeg('c3-view-tabs', 'data-view', v => { STATE.c3View = v; renderC3SpendBarbell(); });
    bindSeg('c3-barbell-sub', 'data-sub', v => { STATE.c3BarbellSub = v; renderC3SpendBarbell(); });
    bindSeg('c4a-view-tabs', 'data-view', v => { STATE.c4aView = v; renderC4aRevisionsBasket(); });
    bindSeg('c4b-filter-tabs', 'data-cat', v => { STATE.c4bFilter = v; syncStateToUrl(); renderC4bAppRoi(); });
    bindSeg('sandbox-presets', 'data-preset', v => {
      STATE.sandboxPreset = v;
      if (SANDBOX_PRESETS[v]) {
        STATE.sandboxSelected = SANDBOX_PRESETS[v].slice();
        syncStateToUrl();
        renderSandbox();
      }
    });
    bindSeg('sandbox-scale-tabs', 'data-scale', v => {
      STATE.sandboxScale = v;
      syncStateToUrl();
      renderSandbox();
    });

    // Coverage Drawer, Share URL & Copy Citation bindings
    bindSeg('coverage-drawer-tabs', 'data-cov-tab', v => { STATE.coverageTab = v; renderCoverageDrawer(); });
    const covClose = document.getElementById('coverage-close-btn');
    const covBg = document.getElementById('coverage-backdrop');
    if (covClose) covClose.addEventListener('click', closeCoverageDrawer);
    if (covBg) covBg.addEventListener('click', closeCoverageDrawer);
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape') closeCoverageDrawer();
    });
    document.addEventListener('click', e => {
      const covTrigger = e.target.closest('[data-open-coverage]');
      if (covTrigger) {
        const tab = covTrigger.getAttribute('data-open-coverage') || 'indicators';
        const det = covTrigger.closest('details.fresh-details');
        if (det) det.open = false;
        openCoverageDrawer(tab);
        return;
      }
      const citeBtn = e.target.closest('#cite-view-btn, [data-copy-citation]');
      if (citeBtn) {
        copyTextWithToast(buildCitationText(), '已复制含截止日期与口径边界的标准引用');
        return;
      }
    });
    const shareBtn = document.getElementById('share-view-btn');
    if (shareBtn) {
      shareBtn.addEventListener('click', () => {
        syncStateToUrl();
        copyTextWithToast(window.location.href, '已复制当前视图直达链接');
      });
    }

    let resizeTimer = null;
    window.addEventListener('resize', () => {
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(renderAll, 140);
    });

    initTermTooltips();
    initNavScrollSpy();
    initDetailsToggleLabels();
  }

  function initNavScrollSpy() {
    const updateActive = () => {
      const visibleNav = document.querySelector(STATE.viewMode === 'story' ? '.nav-story-only' : '.nav-full-only')
        || document.querySelector('.nav-links');
      if (!visibleNav) return;
      const links = Array.from(visibleNav.querySelectorAll('a[href^="#"]'));
      const sections = links
        .map(a => ({ a, sec: document.getElementById(a.getAttribute('href').slice(1)) }))
        .filter(x => x.sec && x.sec.offsetParent !== null);
      if (!sections.length) return;
      const scrollY = window.scrollY + 130;
      let current = sections[0];
      for (const item of sections) {
        if (item.sec.offsetTop <= scrollY) current = item;
      }
      links.forEach(a => a.classList.toggle('active', a === current.a));
    };
    syncNavSpy = updateActive;
    window.addEventListener('scroll', updateActive, { passive: true });
    updateActive();
  }

  function initDetailsToggleLabels() {
    document.querySelectorAll('details.trace-details').forEach(det => {
      const sum = det.querySelector('summary');
      if (!sum) return;
      const sync = () => {
        const firstNode = sum.firstChild;
        if (firstNode && firstNode.nodeType === 3) {
          if (det.open) {
            firstNode.textContent = firstNode.textContent.replace(/^(\s*)展开/, '$1收起');
          } else {
            firstNode.textContent = firstNode.textContent.replace(/^(\s*)收起/, '$1展开');
          }
        }
      };
      det.addEventListener('toggle', sync);
      sync();
    });
  }

  function initTermTooltips() {
    const tt = document.getElementById('chart-tooltip');
    if (!tt) return;
    let activeTarget = null;

    const getTipText = el => {
      if (!el) return '';
      if (el.hasAttribute('title')) {
        const t = el.getAttribute('title') || '';
        if (t && !el.hasAttribute('data-tip')) el.setAttribute('data-tip', t);
        el.removeAttribute('title');
      }
      return el.getAttribute('data-tip') || '';
    };

    const placeTooltip = (x, y) => {
      const pad = 14;
      const w = tt.offsetWidth || 260;
      const h = tt.offsetHeight || 64;
      const left = Math.max(10, Math.min(window.innerWidth - w - 10, x + pad));
      const top = (y + pad + h > window.innerHeight - 10)
        ? Math.max(10, y - h - 10)
        : Math.max(10, y + pad);
      tt.style.left = `${left}px`;
      tt.style.top = `${top}px`;
    };

    const showFor = (el, clientX, clientY) => {
      const tip = getTipText(el);
      if (!tip) return;
      activeTarget = el;
      const label = (el.textContent || '').trim();
      const head = el.tagName === 'ABBR' && label
        ? `<div class="tt-date">${esc(label)} · 术语解释</div>`
        : '';
      tt.innerHTML = `${head}<div>${esc(tip)}</div>`;
      tt.hidden = false;
      placeTooltip(clientX, clientY);
    };

    const hideTip = () => {
      if (!activeTarget) return;
      activeTarget = null;
      tt.hidden = true;
    };

    const findTipTarget = node => (node && node.closest ? node.closest('abbr.term, [data-tip]') : null);

    document.addEventListener('mouseover', evt => {
      const el = findTipTarget(evt.target);
      if (!el) return;
      showFor(el, evt.clientX, evt.clientY);
    });
    document.addEventListener('mousemove', evt => {
      const el = findTipTarget(evt.target);
      if (el) {
        if (activeTarget !== el || tt.hidden) {
          showFor(el, evt.clientX, evt.clientY);
        } else {
          placeTooltip(evt.clientX, evt.clientY);
        }
        return;
      }
      if (activeTarget) hideTip();
    });
    document.addEventListener('mouseout', evt => {
      if (!activeTarget) return;
      if (evt.relatedTarget && activeTarget.contains(evt.relatedTarget)) return;
      hideTip();
    });
    document.addEventListener('click', evt => {
      const el = findTipTarget(evt.target);
      if (el && el.tagName === 'ABBR') {
        const rect = el.getBoundingClientRect();
        if (activeTarget === el && !tt.hidden) {
          hideTip();
        } else {
          showFor(el, rect.left, rect.bottom);
        }
      } else if (activeTarget) {
        hideTip();
      }
    });
    window.addEventListener('scroll', hideTip, { passive: true });
  }

  // ── M2 Coverage Drawer · M4 URL Deep-Link State · M6 Citation & Copy Toast ─
  let toastTimer = null;
  function showToast(msg) {
    const el = document.getElementById('copy-toast');
    if (!el) return;
    el.textContent = (I18N && I18N.getLang() === 'en') ? I18N.tr(msg) : msg;
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, 1800);
  }

  function copyTextWithToast(text, successMsg) {
    if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
      navigator.clipboard.writeText(text).then(
        () => showToast(successMsg || '已复制'),
        () => _fallbackCopy(text, successMsg)
      );
    } else {
      _fallbackCopy(text, successMsg);
    }
  }

  function _fallbackCopy(text, successMsg) {
    try {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
      showToast(successMsg || '已复制');
    } catch (_) {
      showToast('复制失败，请手动复制地址栏');
    }
  }

  function buildCitationText() {
    const meta = (STORE && STORE.summary && STORE.summary.meta) || {};
    const asOf = meta.maxDate || meta.landscapeAsOf || 'latest';
    const methVer = meta.methodologyVersion || 'v4';
    const isEn = Boolean(I18N && I18N.getLang() === 'en');
    const modeLabel = isEn
      ? (STATE.viewMode === 'full' ? 'Full Research' : 'Story Brief')
      : (STATE.viewMode === 'full' ? '完整研报' : '故事简报');
    const url = window.location.protocol === 'file:'
      ? 'https://trackerv2-git-main-angusggsimids-projects.vercel.app/'
      : window.location.href;
    if (isEn) {
      return [
        `AI Compute Economics Monitor (${modeLabel} · Method ${methVer} · As of ${asOf})`,
        `Source: ${url}`,
        'Boundary: 100% free public primary data; do NOT sum off-balance leases across companies, mix single-quarter vs. TTM ratios, or equate SDK downloads with paid app revenue. Research reference only.',
      ].join('\n');
    }
    return [
      `AI Compute Economics Monitor (${modeLabel} · 方法论 ${methVer} · 数据截至 ${asOf})`,
      `来源链接：${url}`,
      '口径边界：100% 免费公开数据源；严禁跨公司直接加总隐性租赁、严禁混拼单季与过去4季滚动(TTM)、严禁将 SDK 下载代理等同于付费应用收入。仅供研究参考，不构成投资建议。',
    ].join('\n');
  }

  function hydrateStateFromUrl() {
    let params;
    try {
      params = new URLSearchParams(window.location.search || '');
    } catch (_) {
      return;
    }
    const mode = params.get('mode');
    if (mode === 'story' || mode === 'full') STATE.viewMode = mode;
    const lang = (params.get('lang') || '').toLowerCase();
    if (lang === 'en' || lang === 'zh') {
      STATE.lang = lang;
      if (I18N) I18N.setLang(lang);
    } else if (I18N) {
      STATE.lang = I18N.getLang();
      I18N.setLang(STATE.lang);
    }
    const w = params.get('w');
    if (['90', '180', '365', '0'].includes(w)) STATE.windowDays = Number(w);
    const b1 = params.get('b1');
    if (['H100', 'H200', 'B200', 'B300', 'A100'].includes(b1)) STATE.b1Gpu = b1;
    const b1v = params.get('b1v');
    if (['trend', 'compare', 'payback', 'spot'].includes(b1v)) STATE.b1View = b1v;
    const b1m = params.get('b1m');
    if (['on-demand', 'spot'].includes(b1m)) STATE.b1Mode = b1m;
    if (params.get('b1h') === '1') STATE.b1ShowHistory = true;
    const a3v = params.get('a3v');
    if (['pipeline', 'drift', 'friction'].includes(a3v)) STATE.a3View = a3v;
    const a4t = params.get('a4t');
    if (['inventory', 'equipment', 'bullwhip', 'memory'].includes(a4t)) STATE.a4Tab = a4t;
    const b4m = params.get('b4m');
    if (['econFcfMarginPct', 'capexToOcfPct', 'capexToRevenuePct', 'depreciationToRevenuePct', 'capexToDepreciationRatio', 'depreciationCliff'].includes(b4m)) {
      STATE.b4bMetric = b4m;
    }
    const daLife = params.get('da_life');
    if (['3', '4', '5', '6'].includes(daLife)) STATE.b4DaLife = daLife;
    const daPath = params.get('da_path');
    if (['guidance_plateau', 'flat_latest', 'air_pocket_minus25', 'zero_new_floor', 'reaccel_plus15'].includes(daPath)) STATE.b4DaPath = daPath;
    if (params.get('orcl') === '1') {
      STATE.b4bIncludeOrcl = true;
      STATE.b4DaGroup = 'big5';
    }
    const daGrp = params.get('da_grp');
    if (['big5', 'big4ExOrcl'].includes(daGrp)) {
      STATE.b4DaGroup = daGrp;
      STATE.b4bIncludeOrcl = daGrp === 'big5';
    } else if (STATE.b4bMetric === 'depreciationCliff' && params.get('orcl') == null) {
      STATE.b4DaGroup = 'big5';
      STATE.b4bIncludeOrcl = true;
    }
    const b6t = params.get('b6t');
    if (['debt', 'construction'].includes(b6t)) STATE.b6RightTab = b6t;
    const c1v = params.get('c1v');
    if (['scissors', 'labs'].includes(c1v)) STATE.c1View = c1v;
    const c2hw = params.get('c2hw');
    if (['b300', 'b200', 'h200', 'h100'].includes(c2hw)) STATE.c2Hw = c2hw;
    const c2u = params.get('c2u');
    if (['60', '30'].includes(c2u)) {
      STATE.c2Util = Number(c2u);
      STATE.c2PoolMode = 'elastic';
    } else if (['elastic', 'fixed', 'reclass', 'agentic'].includes(c2u)) {
      STATE.c2PoolMode = c2u;
    }
    const c3w = params.get('c3w');
    if (['volume', 'expenditure', 'closed'].includes(c3w)) STATE.c3WfWeight = c3w;
    const c3win = params.get('c3win');
    if (['52W', '8W', '90D'].includes(c3win)) STATE.c3WfWindow = c3win;
    const c4b = params.get('c4b');
    if (['all', 'cloud_ai', 'saas_ai', 'lab_arr', 'eco_proxy'].includes(c4b)) STATE.c4bFilter = c4b;
    const sbScale = params.get('sbs');
    if (['linear', 'log'].includes(sbScale)) STATE.sandboxScale = sbScale;
    const sb = params.get('sandbox');
    if (sb) {
      if (SANDBOX_PRESETS[sb]) {
        STATE.sandboxPreset = sb;
        STATE.sandboxSelected = SANDBOX_PRESETS[sb].slice();
      } else {
        const list = sb.split(',').map(s => s.trim()).filter(s => /^[a-z0-9_:-]{2,40}$/i.test(s));
        if (list.length) {
          STATE.sandboxPreset = '';
          STATE.sandboxSelected = list;
        }
      }
    }
  }

  function syncControlsFromState() {
    const syncSeg = (id, attr, val) => {
      const el = document.getElementById(id);
      if (!el) return;
      el.querySelectorAll(`button[${attr}]`).forEach(b => {
        b.classList.toggle('active', String(b.getAttribute(attr)) === String(val));
      });
    };
    syncSeg('window-presets', 'data-days', STATE.windowDays);
    syncSeg('lang-toggle', 'data-lang', STATE.lang || (I18N ? I18N.getLang() : 'zh'));
    syncSeg('a3-view-tabs', 'data-a3-view', STATE.a3View);
    syncSeg('a4-tab-toggle', 'data-tab', STATE.a4Tab);
    syncSeg('b1-mode-tabs', 'data-mode', STATE.b1Mode);
    syncSeg('b1-view-tabs', 'data-view', STATE.b1View);
    syncSeg('b4b-metric-tabs', 'data-metric', STATE.b4bMetric);
    syncSeg('b6-right-tabs', 'data-tab', STATE.b6RightTab);
    syncSeg('c1-view-tabs', 'data-view', STATE.c1View);
    syncSeg('c2-hw-tabs', 'data-hw', STATE.c2Hw);
    syncSeg('c2-util-tabs', 'data-util', STATE.c2Util);
    syncSeg('c2-pool-tabs', 'data-pool', STATE.c2PoolMode);
    syncSeg('c4b-filter-tabs', 'data-cat', STATE.c4bFilter);
    syncSeg('sandbox-scale-tabs', 'data-scale', STATE.sandboxScale);
    const histCb = document.getElementById('b1-show-history');
    if (histCb) histCb.checked = Boolean(STATE.b1ShowHistory);
    const orclCb = document.getElementById('b4b-include-orcl');
    if (orclCb) orclCb.checked = STATE.b4bMetric === 'depreciationCliff'
      ? (STATE.b4DaGroup === 'big5')
      : Boolean(STATE.b4bIncludeOrcl);
  }

  function syncStateToUrl() {
    if (window.location.protocol === 'file:' || !window.history || typeof window.history.replaceState !== 'function') return;
    try {
      const p = new URLSearchParams();
      if (STATE.viewMode !== DEFAULT_STATE_SNAPSHOT.viewMode) p.set('mode', STATE.viewMode);
      const curLang = STATE.lang || (I18N ? I18N.getLang() : 'zh');
      if (curLang === 'en') p.set('lang', 'en');
      if (STATE.windowDays !== DEFAULT_STATE_SNAPSHOT.windowDays) p.set('w', String(STATE.windowDays));
      if (STATE.a3View !== DEFAULT_STATE_SNAPSHOT.a3View) p.set('a3v', STATE.a3View);
      if (STATE.a4Tab !== DEFAULT_STATE_SNAPSHOT.a4Tab) p.set('a4t', STATE.a4Tab);
      if (STATE.b1Gpu !== DEFAULT_STATE_SNAPSHOT.b1Gpu) p.set('b1', STATE.b1Gpu);
      if (STATE.b1View !== DEFAULT_STATE_SNAPSHOT.b1View) p.set('b1v', STATE.b1View);
      if (STATE.b1Mode !== DEFAULT_STATE_SNAPSHOT.b1Mode) p.set('b1m', STATE.b1Mode);
      if (STATE.b1ShowHistory) p.set('b1h', '1');
      if (STATE.b4bMetric !== DEFAULT_STATE_SNAPSHOT.b4bMetric) p.set('b4m', STATE.b4bMetric);
      if (STATE.b4DaLife !== DEFAULT_STATE_SNAPSHOT.b4DaLife) p.set('da_life', STATE.b4DaLife);
      if (STATE.b4DaPath !== DEFAULT_STATE_SNAPSHOT.b4DaPath) p.set('da_path', STATE.b4DaPath);
      if (STATE.b4DaGroup !== DEFAULT_STATE_SNAPSHOT.b4DaGroup) p.set('da_grp', STATE.b4DaGroup);
      if (STATE.b4bIncludeOrcl) p.set('orcl', '1');
      if (STATE.b6RightTab !== DEFAULT_STATE_SNAPSHOT.b6RightTab) p.set('b6t', STATE.b6RightTab);
      if (STATE.c1View !== DEFAULT_STATE_SNAPSHOT.c1View) p.set('c1v', STATE.c1View);
      if (STATE.c2Hw !== DEFAULT_STATE_SNAPSHOT.c2Hw) p.set('c2hw', STATE.c2Hw);
      if (STATE.c2PoolMode !== DEFAULT_STATE_SNAPSHOT.c2PoolMode) {
        p.set('c2u', STATE.c2PoolMode);
      } else if (STATE.c2Util !== DEFAULT_STATE_SNAPSHOT.c2Util) {
        p.set('c2u', String(STATE.c2Util));
      }
      if (STATE.c3WfWeight !== DEFAULT_STATE_SNAPSHOT.c3WfWeight) p.set('c3w', STATE.c3WfWeight);
      if (STATE.c3WfWindow !== DEFAULT_STATE_SNAPSHOT.c3WfWindow) p.set('c3win', STATE.c3WfWindow);
      if (STATE.c4bFilter !== DEFAULT_STATE_SNAPSHOT.c4bFilter) p.set('c4b', STATE.c4bFilter);
      if (STATE.sandboxScale !== DEFAULT_STATE_SNAPSHOT.sandboxScale) p.set('sbs', STATE.sandboxScale);
      const defaultSb = SANDBOX_PRESETS.scissors.join(',');
      const curSb = (STATE.sandboxSelected || []).join(',');
      if (curSb && curSb !== defaultSb) {
        p.set('sandbox', STATE.sandboxPreset && SANDBOX_PRESETS[STATE.sandboxPreset] ? STATE.sandboxPreset : curSb);
      }
      const qs = p.toString();
      const nextUrl = `${window.location.pathname}${qs ? '?' + qs : ''}${window.location.hash || ''}`;
      window.history.replaceState(null, '', nextUrl);
    } catch (_) {}
  }

  function openCoverageDrawer(tab) {
    if (tab && ['indicators', 'collectors', 'rejected'].includes(tab)) {
      STATE.coverageTab = tab;
    }
    const drawer = document.getElementById('coverage-drawer');
    const bg = document.getElementById('coverage-backdrop');
    if (!drawer || !bg) return;
    drawer.hidden = false;
    bg.hidden = false;
    const tabsEl = document.getElementById('coverage-drawer-tabs');
    if (tabsEl) {
      tabsEl.querySelectorAll('button[data-cov-tab]').forEach(b => {
        b.classList.toggle('active', b.getAttribute('data-cov-tab') === STATE.coverageTab);
      });
    }
    renderCoverageDrawer();
  }

  function closeCoverageDrawer() {
    const drawer = document.getElementById('coverage-drawer');
    const bg = document.getElementById('coverage-backdrop');
    if (drawer) drawer.hidden = true;
    if (bg) bg.hidden = true;
  }

  function renderCoverageDrawer() {
    const cov = (STORE && STORE.coverage) || {};
    const sum = cov.summary || {};
    const kpiEl = document.getElementById('coverage-kpi-strip');
    const bodyEl = document.getElementById('coverage-drawer-body');
    if (!bodyEl) return;

    if (kpiEl) {
      kpiEl.innerHTML = [
        `<span class="chip accent">追踪 ${sum.totalIndicators || 0} 项指标</span>`,
        `<span class="chip up">完整实测 ${sum.fullCount || 0}</span>`,
        `<span class="chip warn">部分覆盖 ${sum.partialCount || 0}</span>`,
        `<span class="chip">代理推断 ${sum.proxyCount || 0}</span>`,
        `<span class="chip manual-chip">人工核验 ${sum.manualCount || 0}</span>`,
        `<span class="chip">采集器 ${sum.healthyCollectors || 0}/${sum.totalCollectors || 0} 就绪</span>`,
        `<span class="chip">主动拒源 ${sum.rejectedCount || 0} 项</span>`,
        cov.registryVersion ? `<span class="chip">清单 ${esc(cov.registryVersion)}</span>` : '',
      ].filter(Boolean).join('');
    }

    if (STATE.coverageTab === 'indicators') {
      const statusLabel = s => s === 'full' ? '完整实测' : (s === 'partial' ? '部分覆盖' : (s === 'manual' ? '人工核验' : '代理推断'));
      const inds = cov.indicators || [];
      bodyEl.innerHTML = inds.map(ind => `
        <div class="cov-item">
          <div class="cov-item-head">
            <span class="cov-item-title">${esc(ind.code || '')} · ${esc(ind.title || '')}</span>
            <span style="display:inline-flex;gap:6px;align-items:center">
              <span style="font-family:var(--font-mono);font-size:10.5px;color:var(--ink-3)">${esc(ind.frequency || '')}</span>
              <span class="cov-status-pill ${esc(ind.status || 'partial')}">${esc(statusLabel(ind.status))}</span>
            </span>
          </div>
          <div class="cov-item-desc">${esc(ind.whatItShows || '')}</div>
          ${(ind.blindSpots && ind.blindSpots.length) ? `
            <ul class="cov-blind-list">
              ${ind.blindSpots.map(bs => `<li>盲区/边界：${esc(bs)}</li>`).join('')}
            </ul>
          ` : ''}
        </div>
      `).join('') || '<div class="note-muted">暂无覆盖清单</div>';
    } else if (STATE.coverageTab === 'collectors') {
      const cols = cov.collectors || [];
      bodyEl.innerHTML = `
        <div class="note-muted" style="margin-bottom:8px">最近发布构建：${esc(cov.generatedAt || '—')} · 阻塞源异常会拦截自动部署，非阻塞积累源保留 last-known-good 并如实标注。</div>
        <div class="table-wrap compact-table">
          <table>
            <thead><tr><th>采集器</th><th>状态</th><th>类型</th><th>最新数据日</th><th class="num">告警</th></tr></thead>
            <tbody>
              ${cols.map(c => `
                <tr>
                  <td style="font-family:var(--font-mono);font-size:11.5px"><strong>${esc(c.source)}</strong></td>
                  <td><span class="badge ${c.healthy ? 'confirmed' : 'watch'}">${esc(c.status)}</span></td>
                  <td>${c.blocking ? '核心阻塞' : '非阻塞信息源'}</td>
                  <td style="font-family:var(--font-mono);font-size:11.5px">${esc(c.lastDataDate || '—')}${c.staleDays ? ` (滞后${c.staleDays}天)` : ''}</td>
                  <td class="num">${c.warningCount || 0}</td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      `;
    } else {
      const rej = cov.rejectedSources || [];
      const meta = (STORE && STORE.summary && STORE.summary.meta) || {};
      bodyEl.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px;padding:8px 10px;background:var(--surface-alt);border:1px solid var(--border)">
          <span style="font-size:12px"><strong>方法论版本：</strong><code>${esc(meta.methodologyVersion || 'v4')}</code> · 清单版本 <code>${esc(cov.registryVersion || '')}</code></span>
          <button type="button" class="btn-outline" data-copy-citation="1" style="font-size:11.5px;padding:4px 9px">复制标准引用口径</button>
        </div>
        <div class="sub-label" style="margin-bottom:6px">经评估后主动拒绝的数据源（合规 / 口径防污染记录）</div>
        ${rej.map(r => `
          <div class="cov-item">
            <div class="cov-item-head">
              <span class="cov-item-title">${esc(r.name || '')}</span>
              <span style="font-family:var(--font-mono);font-size:10.5px;color:var(--ink-3)">${esc(r.category || '')} · 核查 ${esc(r.checkedDate || '')}</span>
            </div>
            <div class="cov-item-desc">${esc(r.reason || '')}</div>
          </div>
        `).join('')}
      `;
    }
    applyI18n(document.getElementById('coverage-drawer'));
  }

  async function _fetchJsonStrict(url) {
    const res = await fetch(url, { credentials: 'same-origin' });
    const ct = String(res.headers.get('content-type') || '');
    if (!res.ok) {
      throw new Error(`${url} 返回 HTTP ${res.status}`);
    }
    if (ct && !ct.includes('json') && !ct.includes('text/plain')) {
      throw new Error(`${url} 返回非 JSON 内容 (${ct})，可能触发了平台鉴权拦截`);
    }
    return res.json();
  }

  async function loadData() {
    if (window.__INLINE_DATA__) {
      STORE = window.__INLINE_DATA__;
      return;
    }
    const [summary, lineA, lineB, lineC, landscape, sandbox, coverage, transitions] = await Promise.all([
      _fetchJsonStrict('./data/summary.json'),
      _fetchJsonStrict('./data/line_a.json'),
      _fetchJsonStrict('./data/line_b.json'),
      _fetchJsonStrict('./data/line_c.json'),
      _fetchJsonStrict('./data/landscape.json'),
      _fetchJsonStrict('./data/sandbox.json'),
      _fetchJsonStrict('./data/coverage.json').catch(() => ({})),
      _fetchJsonStrict('./data/transitions.json').catch(() => ({})),
    ]);
    STORE = { summary, lineA, lineB, lineC, landscape, sandbox, coverage, transitions };
  }

  async function boot() {
    hydrateStateFromUrl();
    const initialHash = (window.location.hash || '').replace(/^#/, '');
    if (isFullModeTarget(initialHash)) {
      STATE.viewMode = 'full';
    }
    applyViewModeDom(STATE.viewMode);
    syncControlsFromState();
    bindControls();
    try {
      await loadData();
      renderAll();
      if (initialHash) {
        const hashEl = document.getElementById(initialHash);
        if (hashEl) {
          requestAnimationFrame(() => hashEl.scrollIntoView({ behavior: 'auto', block: 'start' }));
        }
      }
    } catch (err) {
      console.error('Monitor boot error:', err);
      const box = document.getElementById('macro-brief');
      if (box) {
        box.innerHTML = `<div class="divergence-alert">数据加载失败：${esc(err && err.message || err)}（如通过 file:// 直接打开，请打开 html_dashboard/ai_compute_economics_monitor.html 或启动本地 HTTP 服务）</div>`;
      }
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
