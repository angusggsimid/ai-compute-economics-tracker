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
    a3PermScope: 'top5',
    a4Tab: 'inventory',
    a4InvView: 'quadrant',
    a4EqView: 'yoy',
    a5Mode: 'quarter',
    a6ChartView: 'bok',
    a6Region: 'all',
    a6Product: 'core',
    // Line B
    b1Gpu: 'B200',
    b1Mode: 'on-demand',
    b1View: 'trend',
    b1ShowHistory: false,
    b1CompareSub: 'prices',
    b1SpotView: 'all',
    b1PaybackUtil: 70,
    b2View: 'basis',
    b2Gpu: 'B200',
    b2Unit: 'usd',
    b3View: 'avail',
    b3ObMetric: 'offers',
    b3ObFullHist: false,
    b4aMode: 'stacked',
    b4bMetric: 'econFcfMarginPct',
    b4bIncludeOrcl: false,
    b4DaLife: '5',
    b4DaPath: 'guidance_plateau',
    b4DaGroup: 'big5',
    b6RightTab: 'debt',
    // Line C
    c1View: 'scissors',
    c1Window: '90D',
    c1Scale: 'log',
    c2Util: 60,
    c2Hw: 'b200',
    c2PoolMode: 'elastic',
    c2ShowGb300: false,
    c2View: 'table',
    c3View: 'corridor',
    c3GrowthSub: 'spend',
    c3BarbellSub: 'bars',
    c3WfWeight: 'volume',
    c3WfWindow: '52W',
    c4aView: 'revisions',
    selectedModel: '',
    c4bFilter: 'share',
    c4bShareScope: 'all',
    c4bVolLayer: 'model_direct',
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
    b1Gpu: 'B200',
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
    c1Window: '90D',
    c2Hw: 'b200',
    c2Util: 60,
    c2PoolMode: 'elastic',
    c3WfWeight: 'volume',
    c3WfWindow: '52W',
    c4bFilter: 'share',
    sandboxScale: 'linear',
  };

  const SANDBOX_PRESETS = {
    scissors: ['line_b:ornn_b200', 'line_c:us3_otpi', 'line_c:openrouter_vol'],
    supply_rent: ['line_a:taiwan_3m_yoy', 'gpu:B200', 'gpu:H100'],
    gpu_gen: ['gpu:B300', 'gpu:B200', 'gpu:H200', 'gpu:H100', 'gpu:A100'],
  };

  // Unified 5-GPU color identity across B1 Compare, B1 Spot, B2, B3 Gap, B3 Orderbook & Sandbox
  const GPU_COLORS = {
    B200: '#16425b',
    B300: '#9e2a2b',
    H200: '#1b5e3f',
    H100: '#b85d19',
    A100: '#5c4d7d',
  };

  const PROVIDER_NAMES = {
    datacrunch: 'DataCrunch',
    together: 'Together',
    lambda: 'Lambda',
    lambdalabs: 'Lambda',
    runpod: 'RunPod',
    vultr: 'Vultr',
    vast: 'Vast.ai',
    vastai: 'Vast.ai',
    nebius: 'Nebius',
    coreweave: 'CoreWeave',
    crusoe: 'Crusoe',
    daytona: 'Daytona',
    spheron: 'Spheron',
    hyperstack: 'Hyperstack',
    voltagepark: 'Voltage Park',
    fluidstack: 'FluidStack',
    tensordock: 'TensorDock',
    oblivus: 'Oblivus',
    verda: 'Verda',
    massedcompute: 'Massed Compute',
    cudocompute: 'Cudo Compute',
    cudo: 'Cudo Compute',
    latitude: 'Latitude.sh',
    scaleway: 'Scaleway',
    paperspace: 'Paperspace',
    jarvislabs: 'JarvisLabs',
    modal: 'Modal',
    baseten: 'Baseten',
    fireworks: 'Fireworks',
    deepinfra: 'DeepInfra',
    aws: 'AWS',
    gcp: 'GCP',
    azure: 'Azure',
    oci: 'OCI',
  };

  function formatProviderName(slug) {
    const raw = String(slug || '').trim();
    if (!raw) return '—';
    const key = raw.toLowerCase().replace(/[^a-z0-9]/g, '');
    if (PROVIDER_NAMES[key]) return PROVIDER_NAMES[key];
    if (/[A-Z]/.test(raw)) return raw;
    return raw.split(/[-_\s]+/).filter(Boolean).map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(' ');
  }

  function parseFlexibleDateMs(dateStr) {
    const s = String(dateStr || '').trim();
    if (!s) return NaN;
    let m = s.match(/^(\d{4})-(\d{2})-(\d{2})$/);
    if (m) return Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
    m = s.match(/^(\d{4})-(\d{2})$/);
    if (m) return Date.UTC(Number(m[1]), Number(m[2]) - 1, 1);
    m = s.match(/^(\d{2})Q([1-4])$/i);
    if (m) {
      const y = 2000 + Number(m[1]);
      const monthEnd = Number(m[2]) * 3;
      return Date.UTC(y, monthEnd, 0);
    }
    m = s.match(/^(\d{4})-?Q([1-4])$/i);
    if (m) {
      const y = Number(m[1]);
      const monthEnd = Number(m[2]) * 3;
      return Date.UTC(y, monthEnd, 0);
    }
    const ts = Date.parse(s);
    return Number.isFinite(ts) ? ts : NaN;
  }

  function toIsoDateStr(dateStr) {
    const s = String(dateStr || '').trim();
    if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return s;
    if (/^\d{4}-\d{2}$/.test(s)) return `${s}-01`;
    const ms = parseFlexibleDateMs(s);
    if (!Number.isFinite(ms)) return s;
    return new Date(ms).toISOString().slice(0, 10);
  }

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
    const rounded = Number(n.toFixed(d));
    if (rounded === 0) return `${(0).toFixed(d)}${suffix}`;
    return `${rounded > 0 ? '+' : ''}${rounded.toFixed(d)}${suffix}`;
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
    const filtered = line === 'A'
      ? evs.filter(e => e.category === 'capex')
      : (line === 'C' ? evs.filter(e => e.category === 'capex' || e.category === 'model') : evs);
    if (!isEnLang() || !I18N) return filtered;
    return filtered.map(e => ({
      ...e,
      label: I18N.tr(e.label || ''),
      shortLabel: I18N.tr(e.shortLabel || e.label || ''),
      title: I18N.tr(e.title || e.label || ''),
    }));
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
      filename: `${String(card.id || 'gpu').replace(/\s+/g, '-')}-weekly-snapshot-${r.iso_week || r.isoWeek || 'latest'}.csv`,
      csv: lines.join('\n') + '\n',
    };
  }

  function semanticTone(stance) {
    const explicit = String((stance && stance.tone) || '').toLowerCase();
    if (['positive', 'tight', 'watch', 'danger', 'neutral'].includes(explicit)) return explicit;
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
      const stateLabel = isEnLang()
        ? (stance.stateEn || stance.stateZh || stance.state || '—')
        : (stance.stateZh || stance.state || '—');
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
    const g = (byGpu && byGpu[gpu]) || {};
    const rows = (g.series || []).filter(r => r.ornnUsdHr != null);
    if (!rows.length) return null;
    const latest = rows[rows.length - 1];
    const peak = rows.reduce((best, r) => (r.ornnUsdHr > best.ornnUsdHr ? r : best), rows[0]);
    const latestMs = parseFlexibleDateMs(latest.date);
    const closestDelta = targetDays => {
      if (!Number.isFinite(latestMs) || rows.length < 2) return null;
      let best = null;
      let bestDiff = Infinity;
      for (let i = 0; i < rows.length - 1; i++) {
        const ms = parseFlexibleDateMs(rows[i].date);
        if (!Number.isFinite(ms)) continue;
        const diff = Math.abs(((latestMs - ms) / 86400000) - targetDays);
        if (diff < bestDiff) {
          bestDiff = diff;
          best = rows[i];
        }
      }
      return (best && best.ornnUsdHr > 0 && bestDiff <= 15)
        ? ((latest.ornnUsdHr / best.ornnUsdHr) - 1) * 100
        : null;
    };
    return {
      latestDate: latest.date,
      latestUsd: latest.ornnUsdHr,
      peakDate: peak.date,
      peakUsd: peak.ornnUsdHr,
      fromPeakPct: peak.ornnUsdHr > 0 ? ((latest.ornnUsdHr / peak.ornnUsdHr) - 1) * 100 : null,
      delta30dPct: g.ornnChange30dPct != null ? Number(g.ornnChange30dPct) : closestDelta(30),
      delta90dPct: g.ornnChange90dPct != null ? Number(g.ornnChange90dPct) : closestDelta(90),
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
    const { b200Ornn, h100Shadow, b200Shadow, big4NegCount, singleQMismatch, c3Vol4w, c2B200Rent, c2B300Rent, c1Sciss } = ctx || {};

    if (c === 'DEMAND_AIR_POCKET' || b === 'CAPEX_COOLING') {
      return {
        tone: 'danger',
        pill: '周期降温 · 全栈防御',
        pillEn: 'Cycle Cooling · Defensive',
        headline: '终端需求或资本开支出现向下拐点，硬件与算力估值承压，优先降低风险敞口。',
        headlineEn: 'End demand or hyperscaler CAPEX has inflected lower; hardware and compute multiples face pressure — prioritize risk reduction.',
      };
    }
    if (c === 'VALUE_MIGRATION_TO_APP') {
      return {
        tone: 'positive',
        pill: '价值迁向应用',
        pillEn: 'Value Shifting to Apps',
        headline: '算力租金实质下行而 Token 用量与推理毛利同步扩张，周期红利正式向模型与应用层溢出。',
        headlineEn: 'Compute rents are declining materially while token volume and inference margins expand — cycle surplus is formally shifting toward models and apps.',
      };
    }
    if ((a === 'PEAK-TIGHT' || a === 'ACCELERATING') && b === 'OVERHEATED_TIGHT_WATCH_ROI') {
      const demandPart = (c3Vol4w != null && c3Vol4w > 10)
        ? `需求近4周再增 ${fmtSigned(c3Vol4w, 0)}`
        : '上游满载零积压';
      const demandPartEn = (c3Vol4w != null && c3Vol4w > 10)
        ? `Demand rose ${fmtSigned(c3Vol4w, 0)} over 4W`
        : 'Upstream runs full with zero inventory glut';

      const powerCashPart = (singleQMismatch != null && singleQMismatch < 1.35 && big4NegCount >= 3)
        ? `电力错配收窄至 ${singleQMismatch.toFixed(2)} 倍，但四大云厂 ${big4NegCount} 家单季现金流转负`
        : '电力排产偏紧且巨头现金流逼近红线';
      const powerCashPartEn = (singleQMismatch != null && singleQMismatch < 1.35 && big4NegCount >= 3)
        ? `power mismatch narrowed to ${singleQMismatch.toFixed(2)}x, yet ${big4NegCount} of Big-4 posted negative single-Q FCF`
        : 'grid power schedules remain tight while hyperscaler cash flow nears the redline';

      const b200WtPositive = c2B200Rent != null && c2B200Rent >= 0;
      const b300WtPositive = c2B300Rent != null && c2B300Rent >= 0;
      const famTag = (ctx && ctx.b200Fam && ctx.b200Fam.familyCount)
        ? `（仅 ${ctx.b200Fam.profitableFamilyCount}/${ctx.b200Fam.familyCount} 家族盈利）`
        : '';
      const famTagEn = (ctx && ctx.b200Fam && ctx.b200Fam.familyCount)
        ? ` (only ${ctx.b200Fam.profitableFamilyCount}/${ctx.b200Fam.familyCount} families profitable)`
        : '';
      const scissorsClause = c1Sciss != null ? `美系闭源剪刀差 ${Number(c1Sciss).toFixed(2)}×` : '美系闭源仍在压缩';
      const scissorsClauseEn = c1Sciss != null ? `US closed-model 90D scissors remain ${Number(c1Sciss).toFixed(2)}x` : 'US closed-model margins remain compressed';

      const appTail = b200WtPositive
        ? `B200 流量加权租卡毛利已翻正至 ${fmtSigned(c2B200Rent, 1)}，但${scissorsClause}，全面迁移尚待确认`
        : (b300WtPositive
          ? `主力 B200 流量加权租卡毛利仍在 ${c2B200Rent != null ? fmtSigned(c2B200Rent, 1) : '—'}${famTag}，仅新代 B300 翻正，利润大头仍偏基础设施`
          : `主力租卡推理仍处负区间，${scissorsClause}，利润大头滞留硬件与自持云厂`);
      const appTailEn = b200WtPositive
        ? `B200 share-weighted rental margin turned positive at ${fmtSigned(c2B200Rent, 1)}, yet ${scissorsClauseEn} — broad migration unconfirmed`
        : (b300WtPositive
          ? `flagship B200 share-weighted rental margin stays at ${c2B200Rent != null ? fmtSigned(c2B200Rent, 1) : '—'}${famTagEn} with only newer B300 positive — profits still favor infra`
          : `flagship rented-GPU inference remains negative and ${scissorsClauseEn} — profits remain concentrated in hardware and owned clouds`);

      const pricingPart = (b200Ornn && b200Ornn.fromPeakPct != null && b200Ornn.fromPeakPct <= -8)
        ? `实成交全面贴水且 B200 较${b200Ornn.peakDate.slice(5)}峰值回落 ${Math.abs(b200Ornn.fromPeakPct).toFixed(1)}%`
        : '算力租金现边际松动';
      const pricingPartEn = (b200Ornn && b200Ornn.fromPeakPct != null && b200Ornn.fromPeakPct <= -8)
        ? `Real deals trade at a discount with B200 down ${Math.abs(b200Ornn.fromPeakPct).toFixed(1)}% off its ${b200Ornn.peakDate.slice(5)} peak`
        : 'Compute rents show marginal softening';

      return {
        tone: 'watch',
        pill: '稀缺后半段 · 资金先紧 · 老卡先松',
        pillEn: 'Late Scarcity · Cash Tightens · Older GPUs Ease',
        headline: `${demandPart}，${powerCashPart}。${pricingPart}；${appTail}。`,
        headlineEn: `${demandPartEn} and ${powerCashPartEn}. ${pricingPartEn}; ${appTailEn}.`,
      };
    }
    if (b === 'HEALTHY_TIGHT_EXPANSION') {
      return {
        tone: 'positive',
        pill: '紧缺扩张 · 良性循环',
        pillEn: 'Tight Expansion · Healthy Cycle',
        headline: '上游交付、卡租回本与巨头现金流同向健康，算力基建处于景气主升段。',
        headlineEn: 'Upstream shipments, GPU payback, and hyperscaler cash flows are aligned and healthy — AI infra remains in its main upcycle.',
      };
    }
    return {
      tone: 'neutral',
      pill: '跨链分化 · 观察拐点',
      pillEn: 'Cross-Chain Divergence · Watch Inflection',
      headline: '上中下游信号出现背离，以三条主线量化红线为准跟踪方向确认。',
      headlineEn: 'Upstream, midstream, and downstream signals are diverging — track the three quantitative redlines for directional confirmation.',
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
    const c2B300Own = c2.shareWeightedB300OwnedGm60Pct != null ? c2.shareWeightedB300OwnedGm60Pct : c2.medianB300OwnedGm60Pct;
    const c2B300Rent = c2.shareWeightedB300RentalGm60Pct != null ? c2.shareWeightedB300RentalGm60Pct : c2.medianB300RentalGm60Pct;
    const c2B200Rent = c2.shareWeightedB200RentalGm60Pct != null ? c2.shareWeightedB200RentalGm60Pct : c2.medianB200RentalGm60Pct;
    const c2Fam = c2.familySummary || {};
    const c2B200Fam = c2Fam.b200 || null;
    const c2B300Fam = c2Fam.b300 || null;
    const c2Models = c2.models || [];
    const c2B300RentList = c2Models.filter(m => m.hardware && m.hardware.b300 && m.hardware.b300.rental && m.hardware.b300.rental.gm60Pct != null);
    const c2B300RentProf = c2B300RentList.filter(m => m.hardware.b300.rental.gm60Pct > 0).length;
    const c2B200RentList = c2Models.filter(m => m.hardware && m.hardware.b200 && m.hardware.b200.rental && m.hardware.b200.rental.gm60Pct != null);
    const c2B200RentProf = c2B200RentList.filter(m => m.hardware.b200.rental.gm60Pct > 0).length;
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
      c2B200Rent,
      c2B300Rent,
      b200Fam: c2B200Fam,
      c1Sciss,
    });

    // Band 2: 3-column A->B->C numeric proofs (State + Direction/Velocity)
    const proofs = [
      {
        target: 'line-a',
        title: 'A · 上游供给',
        badge: isEnLang() ? (stA.stateEn || stA.stateZh || '—') : (stA.stateZh || '—'),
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
        badge: isEnLang() ? (stB.stateEn || stB.stateZh || '—') : (stB.stateZh || '—'),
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
        badge: isEnLang() ? (stC.stateEn || stC.stateZh || '—') : (stC.stateZh || '—'),
        badgeTip: stanceRuleTip(stC),
        tone: toneC,
        stats: [
          { k: 'OpenRouter 周用量', v: c3Latest.totalTokensT != null ? `${Number(c3Latest.totalTokensT).toFixed(1)}T (${fmtSigned(c3.volume4wVsPrior4wPct, 0)})` : '—', cls: 'pos' },
          { k: '90天美系Token/剪刀差', v: c1_90.us3GeoMeanDeltaPct != null ? `${fmtSigned(c1_90.us3GeoMeanDeltaPct, 1)}${c1Sciss != null ? ` (${Number(c1Sciss).toFixed(2)}×)` : ''}` : '—', cls: (c1_90.us3GeoMeanDeltaPct || 0) < -10 ? 'neg' : '' },
          { k: '自建 B300 加权毛利', v: c2B300Own != null ? fmtSigned(c2B300Own, 1) : '—', cls: c2B300Own >= 50 ? 'pos' : 'warn' },
          { k: '租卡加权 (B200 / B300)', v: (c2B200Rent != null && c2B300Rent != null) ? `${fmtSigned(c2B200Rent, 1)} (${c2B200Fam ? `${c2B200Fam.profitableFamilyCount}/${c2B200Fam.familyCount}家族` : `${c2B200RentProf}/${c2B200RentList.length}`}) · ${fmtSigned(c2B300Rent, 1)}` : '—', cls: (c2B200Rent != null && c2B200Rent < 0) ? 'warn' : 'pos' },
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
      const netRevTxt = net90 < 0
        ? (isEnLang() ? `API net ${Math.abs(net90)} cuts` : `API 净降价 ${Math.abs(net90)} 款`)
        : (net90 > 0
            ? (isEnLang() ? `API net ${net90} hikes` : `API 净涨价 ${net90} 款`)
            : (isEnLang() ? 'API net flat' : 'API 调价持平'));
      tape.push({
        tag: 'C',
        target: 'section-c3',
        label: 'OpenRouter 需求加速',
        num: isEnLang()
          ? `Weekly vol ${Number(c3Latest.totalTokensT).toFixed(1)}T (4W ${fmtSigned(c3.volume4wVsPrior4wPct, 0)}) · ${netRevTxt}`
          : `周用量 ${Number(c3Latest.totalTokensT).toFixed(1)}T（近4周 ${fmtSigned(c3.volume4wVsPrior4wPct, 0)}）· ${netRevTxt}`,
        cls: 'pos',
      });
    }
    if (tw.earlyPrintCount > 0) {
      const epStock = (tw.stocks || []).find(s => s && s.earlyPrint && s.earlyPrint.month);
      const epMo = epStock ? `${Number(String(epStock.earlyPrint.month).slice(5))}月` : '最新';
      tape.push({
        tag: 'A',
        target: 'section-a1',
        label: `台湾供应链 ${epMo}早报`,
        num: `${tw.earlyPrintCount} 家已公布 · 晶圆/测试 3 家毛利微降`,
        cls: gmBr.l1AllDipFlag ? 'warn' : 'pos',
      });
    }

    const enOverview = isEnLang();
    box.innerHTML = `
      <div class="macro-head">
        <div class="macro-verdict-wrap">
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
            <span class="ev-badge ev-judgment" data-tip="${enOverview ? 'Synthesis: rule-engine judgment combining Line A/B/C measured and modeled indicators, not a single raw print' : '综合判断：基于 A/B/C 三线公开实测与推算指标按规则引擎合成，非单一实测数字'}">${enOverview ? 'Judgment' : '判断'}</span>
            <span class="stance-state-pill tone-${macro.tone}">${esc(enOverview ? (macro.pillEn || macro.pill) : macro.pill)}</span>
          </div>
          <h1 class="macro-headline">${esc(enOverview ? (macro.headlineEn || macro.headline) : macro.headline)}</h1>
        </div>
        <div class="chain-flow" aria-label="${enOverview ? 'Three-line state progression' : '三主线状态传导'}">
          <span class="stance-state-pill tone-${toneA}" data-tip="${esc(stanceRuleTip(stA))}" style="font-size:11px;padding:2px 8px">A ${esc(enOverview ? (stA.stateEn || stA.stateZh || '—') : (stA.stateZh || '—'))}</span>
          <span class="chain-arrow">→</span>
          <span class="stance-state-pill tone-${toneB}" data-tip="${esc(stanceRuleTip(stB))}" style="font-size:11px;padding:2px 8px">B ${esc(enOverview ? (stB.stateEn || stB.stateZh || '—') : (stB.stateZh || '—'))}</span>
          <span class="chain-arrow">→</span>
          <span class="stance-state-pill tone-${toneC}" data-tip="${esc(stanceRuleTip(stC))}" style="font-size:11px;padding:2px 8px">C ${esc(enOverview ? (stC.stateEn || stC.stateZh || '—') : (stC.stateZh || '—'))}</span>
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
    const isEn = isEnLang();
    const tr = (STORE && STORE.transitions) || {};
    const events = (tr.events || []).filter(ev => ev && String(ev.fromState || '').trim() !== String(ev.toState || '').trim());
    if (!events.length) return '';
    const startStr = tr.historyWindowStart || '2026-08';
    const filt = tr.filteredJitterCount || 0;
    const warm = tr.filteredWarmupCount || 0;
    const filtTxt = isEn
      ? (warm > 0
        ? `Filtered ${filt} calendar-boundary jitters & ${warm} cold-start warmups · Anti-hindsight audit`
        : `Filtered ${filt} rolling 51↔52 week boundary jitters · Anti-hindsight audit`)
      : (warm > 0
        ? `已剔除 ${filt} 次周历边界抖动与 ${warm} 次早期样本冷启动 · 反事后诸葛亮回溯`
        : `已剔除 ${filt} 次周历 51↔52 滚动边界抖动 · 反事后诸葛亮回溯`);
    const rowsHtml = events.slice(0, 20).map(ev => {
      const clockTitle = isEn ? (ev.clockTitleEn || ev.clockTitle || ev.clockId || '—') : (ev.clockTitle || ev.clockId || '—');
      const fromSt = isEn ? (ev.fromStateEn || ev.fromState || '—') : (ev.fromState || '—');
      const toSt = isEn ? (ev.toStateEn || ev.toState || '—') : (ev.toState || '—');
      const summ = isEn ? (ev.summaryEn || ev.summary || '') : (ev.summary || '');
      return `
      <tr>
        <td style="font-family:var(--font-mono);white-space:nowrap">${esc(ev.date || '—')}</td>
        <td><strong>${esc(clockTitle)}</strong></td>
        <td style="font-size:11.5px;white-space:nowrap">${esc(fromSt)} → <strong>${esc(toSt)}</strong></td>
        <td style="font-size:11.5px;color:var(--ink-2)">${esc(summ)}</td>
        <td class="hide-sm"><button type="button" class="fracture-inspect-btn" data-scroll-target="${esc(ev.anchor || 'overview')}">${isEn ? 'View →' : '查看 →'}</button></td>
      </tr>
    `;
    }).join('');
    const titleStr = isEn
      ? `▸ Historical State Transitions Ledger (Audited ${tr.snapshotsAudited || 0} snapshots since ${startStr} · ${events.length} real transitions)`
      : `▸ 历史状态跃迁账本（自 ${startStr} 审计 ${tr.snapshotsAudited || 0} 日快照 · 共 ${events.length} 次真实跃迁）`;
    return `
      <details class="transitions-ledger-details full-only-ctrl" id="transitions-ledger-details">
        <summary>
          <span>${esc(titleStr)}</span>
          <span class="transitions-meta">${esc(filtTxt)}</span>
        </summary>
        <div class="table-wrap compact-table" style="margin-top:8px">
          <table>
            <thead>
              <tr><th>${isEn ? 'Date' : '日期'}</th><th>${isEn ? 'Monitored Line / Dimension' : '监测主线 / 维度'}</th><th>${isEn ? 'Transition' : '状态跃迁'}</th><th>${isEn ? 'Trigger Basis' : '触发依据'}</th><th class="hide-sm">${isEn ? 'Anchor' : '锚点'}</th></tr>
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
        syncControlsFromState();
      }
      setViewMode('full', { scrollTarget: 'sandbox-chart-card' });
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
    const gmQRaw = (tw.gmExpansionBreadth && tw.gmExpansionBreadth.quarter) || '';
    const gmQShort = gmQRaw ? gmQRaw.replace(/^20(\d{2})-?(Q[1-4])$/i, '$1$2') : '';
    const gmQTag = gmQRaw ? (gmQRaw.match(/(Q[1-4])$/i) || ['', ''])[1] : '';
    const a1GmCol = document.getElementById('a1-gm-colhead');
    const a1GmTh = document.getElementById('a1-gm-th');
    const a1StkGmTh = document.getElementById('a1-stocks-gm-th');
    const a1StkSum = document.getElementById('a1-stocks-summary');
    if (a1GmCol && gmQShort) a1GmCol.textContent = `季报盈利口径（截至 ${gmQShort}）`;
    if (a1GmTh && gmQTag) a1GmTh.textContent = `${gmQTag} 毛利率 (季环比)`;
    if (a1StkGmTh && gmQTag) a1StkGmTh.textContent = `${gmQTag} 毛利 (季环比)`;
    const epStockA1 = (tw.stocks || []).find(s => s && s.earlyPrint && s.earlyPrint.month);
    const epMonthA1 = epStockA1 ? `${Number(String(epStockA1.earlyPrint.month).slice(5))}月` : '';
    if (a1StkSum) {
      const earlySuffix = tw.earlyPrintCount > 0 && epMonthA1
        ? `含 ${epMonthA1}早报标签与单月环比`
        : '月度营收追踪与单月环比';
      a1StkSum.innerHTML = `展开 15 股成分明细 + <code>2317 鸿海</code> 非成分参考（${esc(earlySuffix)}）`;
    }
    const badgesEl = document.getElementById('a1-cutoff-badges');
    if (badgesEl) {
      const earlyPill = tw.earlyPrintCount > 0
        ? `<span class="badge watch">含 ${tw.earlyPrintCount} 家 ${esc(epMonthA1 || '最新')}早报</span>`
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

    // A3: Epoch AI 101 Frontier AI Data Centers + Schedule Changes & US Construction + Grid Permitting (EIA-860M/861M)
    if (!['pipeline', 'drift', 'permitting'].includes(STATE.a3View)) STATE.a3View = 'pipeline';
    const a3PipePanel = document.getElementById('a3-pipeline-panel');
    const a3DriftPanel = document.getElementById('a3-drift-panel');
    const a3PermPanel = document.getElementById('a3-permitting-panel');
    const a3ModeToggle = document.getElementById('a3-mode-toggle');
    if (a3PipePanel) a3PipePanel.hidden = STATE.a3View !== 'pipeline';
    if (a3DriftPanel) a3DriftPanel.hidden = STATE.a3View !== 'drift';
    if (a3PermPanel) a3PermPanel.hidden = STATE.a3View !== 'permitting';
    if (a3ModeToggle) a3ModeToggle.hidden = STATE.a3View !== 'pipeline';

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
    if (a3PermPanel && STATE.a3View === 'permitting') {
      renderA3PermittingPanel(a3PermPanel, lineA.a3GridPermitting || {});
    }

    // A4: SEC Balance-Sheet Inventory Diagnostics (Tab 1) & Merged Equipment Orders / Bullwhip Pace (Tab 2)
    if (!['inventory', 'equipment'].includes(STATE.a4Tab)) STATE.a4Tab = 'inventory';
    const isEnA4 = isEnLang();
    const sec = lineA.secSupplyChain || {};
    const inv = sec.inventoryTab || {};
    const eq = sec.equipmentTab || {};
    const bw = sec.bullwhipTab || {};
    const a4Chips = document.getElementById('a4-rpo-chips');
    const a4SubBar = document.getElementById('a4-subview-bar');
    const a4Chart = document.getElementById('a4-chart');
    const a4Body = document.getElementById('a4-body');

    if (STATE.a4Tab === 'inventory') {
      const primaryRed = inv.digestionRedCount || 0;
      const primaryTotal = (inv.companies || []).filter(c => c.tier === 'primary').length || 3;
      if (a4Chips) {
        a4Chips.innerHTML = [
          `<span class="chip ${primaryRed > 0 ? 'down' : 'up'}">${isEnA4 ? `Core ${primaryTotal} (NVDA/MU/SMCI) Glut Red Flags: ${primaryRed}/${primaryTotal}` : `核心 ${primaryTotal} 家（NVDA/MU/SMCI）消化红灯：${primaryRed}/${primaryTotal}`}</span>`,
          `<span class="chip">${isEnA4 ? 'US-GAAP SEC 10-Q/10-K Balance Sheet' : '美股 SEC 财报资产负债表 · 与 A1 月营收零重叠'}</span>`,
        ].join('');
      }
      if (a4SubBar) {
        a4SubBar.innerHTML = `
          <div class="seg-group" id="a4-inv-subtoggle">
            <button type="button" data-inv-view="quadrant" class="${STATE.a4InvView === 'quadrant' ? 'active' : ''}">${isEnA4 ? 'DIO Δ vs GM Δ Quadrant' : '库存-毛利四象限'}</button>
            <button type="button" data-inv-view="dio" class="${STATE.a4InvView === 'dio' ? 'active' : ''}">${isEnA4 ? '6Q DIO Trend' : '6季 DIO 趋势'}</button>
          </div>
          <span style="font-size:11px;color:var(--ink-3)">${isEnA4 ? 'Excl. AVGO* (VMware mix)' : '已剔除含软件的博通 AVGO*'}</span>
        `;
        a4SubBar.querySelectorAll('button[data-inv-view]').forEach(btn => {
          btn.addEventListener('click', () => {
            STATE.a4InvView = btn.getAttribute('data-inv-view') || 'quadrant';
            renderLineA();
            if (isEnLang()) applyI18n(document.getElementById('section-a4'));
          });
        });
      }
      if (a4Chart) {
        const tColors = { NVDA: '#1b5e3f', MU: '#16425b', SMCI: '#b85d19', AMD: '#5c4d7d' };
        if (STATE.a4InvView === 'quadrant' && typeof C.renderQuadrantScatter === 'function') {
          const scatterPts = (inv.companies || [])
            .filter(co => !co.excludeFromDioChart && co.latest && co.latest.dioQoqDays != null && co.latest.gmQoqBp != null)
            .map(co => {
              const lat = co.latest;
              const spTxt = lat.invRevSpreadPp != null ? fmtSigned(lat.invRevSpreadPp, 0, isEnA4 ? 'pp' : ' 个百分点') : '';
              return {
                id: co.ticker,
                label: co.ticker,
                subLabel: spTxt ? `${isEnA4 ? 'Inv−Rev ' : '存−收 '}${spTxt}` : '',
                x: Number(lat.dioQoqDays),
                y: Number(lat.gmQoqBp),
                color: tColors[co.ticker] || '#16425b',
                tooltipHtml: `
                  <div class="tt-date">${esc(co.ticker)} · ${esc(lat.calendarQuarter || '')}</div>
                  <div class="tt-row"><span>${isEnA4 ? 'DIO (QoQ)' : '存货周转 (环比)'}</span><span class="tt-val">${fmt(lat.dioDays, 1, '', isEnA4 ? 'd' : '天')} (${fmtSigned(lat.dioQoqDays, 1, isEnA4 ? 'd' : '天')})</span></div>
                  <div class="tt-row"><span>${isEnA4 ? 'Gross Margin (QoQ)' : '毛利率 (环比)'}</span><span class="tt-val">${fmt(lat.gmPct, 1, '', '%')} (${fmtSigned(lat.gmQoqBp, 0, 'bp')})</span></div>
                  <div class="tt-row"><span>${isEnA4 ? 'Inv − Rev YoY Spread' : '存货−营收增速差'}</span><span class="tt-val">${fmtSigned(lat.invRevSpreadPp, 1, isEnA4 ? 'pp' : ' 个百分点')}</span></div>
                `,
              };
            });
          C.renderQuadrantScatter(a4Chart, {
            points: scatterPts,
            xTitle: isEnA4 ? 'X-Axis: Inventory DIO QoQ Change (days · left = faster turn)' : '横轴：存货周转天数环比变动（天 · 越靠左周转越快）',
            yTitle: isEnA4 ? 'Y-Axis: Gross Margin QoQ (bp)' : '纵轴：毛利率环比变动 (bp)',
            meta: { freq: isEnA4 ? 'Quarterly · SEC' : '季频 · SEC', kind: isEnA4 ? 'Measured' : '实测' },
            xUnit: isEnA4 ? 'd' : '天',
            quadrants: {
              tl: isEnA4 ? 'Destocking + GM Up (Tight)' : '去库扩毛利（紧缺）',
              tr: isEnA4 ? 'Restocking + GM Up (Build)' : '良性备货（排产）',
              bl: isEnA4 ? 'Fast Turn + GM Down (Price)' : '低库存降毛利（价格压制）',
              br: isEnA4 ? 'Build + GM Down (Glut Red)' : '累库缩毛利（消化红灯）',
            },
          });
        } else {
          const traj = inv.dioTrajectory || {};
          const tickers = ['NVDA', 'MU', 'SMCI', 'AMD'];
          const series = tickers
            .filter(tk => traj[tk] && traj[tk].length)
            .map(tk => ({
              name: tk === 'AMD' ? (isEnA4 ? 'AMD (Secondary)' : 'AMD (次要)') : tk,
              color: tColors[tk],
              width: tk === 'AMD' ? 1.5 : 2.2,
              dashed: tk === 'AMD',
              points: traj[tk].filter(p => p.dioDays != null).map(p => ({
                date: p.calendarQuarter,
                value: p.dioDays,
                extra: p.gmPct != null ? `(${isEnA4 ? 'GM ' : '毛利率 '}${p.gmPct.toFixed(1)}%)` : '',
              })),
            }));
          C.renderLineChart(a4Chart, {
            series,
            yTitle: isEnA4 ? 'Y-Axis: Inventory DIO (days)' : '纵轴：存货周转天数 (天)',
            meta: { freq: isEnA4 ? 'Quarterly · SEC' : '季频 · SEC', kind: isEnA4 ? 'Measured' : '实测' },
            suffix: isEnA4 ? 'd' : '天',
            decimals: 1,
          });
        }
      }
      if (a4Body) {
        const badgeOf = co => {
          if (co.excludeFromDioChart) {
            return `<span class="badge observing">${isEnA4 ? 'Software-Mix Ref' : '含软件并表·仅参考'}</span>`;
          }
          if (co.diagnosticCode === 'digestion_red') return `<span class="badge diverge">${esc(isEnA4 ? 'Glut Red Flag' : (co.diagnosticTag || '消化红灯'))}</span>`;
          if (co.diagnosticCode === 'margin_pressure_no_glut') return `<span class="badge watch">${esc(isEnA4 ? 'GM Pressure · No Glut' : (co.diagnosticTag || '毛利承压·无积压'))}</span>`;
          return `<span class="badge confirmed">${esc(isEnA4 ? 'Healthy / Restock' : (co.diagnosticTag || '健康扩张'))}</span>`;
        };
        const coreCos = (inv.companies || []).filter(co => !co.excludeFromDioChart);
        const refCos = (inv.companies || []).filter(co => co.excludeFromDioChart);
        const renderInvRow = (co, isRef) => {
          const lat = co.latest || {};
          const excl = isRef ? '*' : '';
          const qShort = (lat.calendarQuarter || '—').replace(/^20/, '');
          const daysTip = lat.actualPeriodDays ? `${lat.calendarQuarter || ''} (${lat.actualPeriodDays}${isEnA4 ? 'd' : '天'})` : '';
          const dioDelta = lat.dioQoqDays != null ? ` (${fmtSigned(lat.dioQoqDays, 1, isEnA4 ? 'd' : '天')})` : '';
          const muSuperTip = co.ticker === 'MU'
            ? (isEnA4
                ? 'HBM supercycle effect: surging DRAM/HBM pricing & revenue outpaced inventory build, driving elevated GAAP GM and rapid inventory turn (verified SEC filing).'
                : 'HBM 超级周期所致：高毛利 HBM 放量带动营收同比激增、存货周转大幅提速（SEC 财报实测值，非数据异常）。')
            : '';
          const muTipAttr = muSuperTip ? ` data-tip="${esc(muSuperTip)}"` : '';
          return `
            <tr class="${isRef ? 'a4-ref-row' : ''}">
              <td><strong>${esc(co.ticker)}${excl}</strong> <span style="color:var(--ink-3);font-size:10px">${esc(co.role)}</span></td>
              <td class="hide-sm" title="${esc(daysTip)}">${esc(qShort)}</td>
              <td class="num">${lat.dioDays != null ? fmt(lat.dioDays, 1, '', isEnA4 ? 'd' : '天') : '—'}<span style="color:var(--ink-3);font-size:10px">${esc(dioDelta)}</span></td>
              <td class="num"${muTipAttr}>${fmt(lat.gmPct, 1, '', '%')} <span class="${signClass(lat.gmQoqBp)}" style="font-size:10px">(${lat.gmQoqBp != null ? fmtSigned(lat.gmQoqBp, 0, 'bp') : '—'})</span></td>
              <td class="num hide-sm ${!isRef && lat.invRevSpreadPp > 15 ? 'warn' : ''}"${muTipAttr}>${fmtSigned(lat.invRevSpreadPp, 1, isEnA4 ? 'pp' : ' 个百分点')}</td>
              <td>${badgeOf(co)}</td>
            </tr>
          `;
        };
        a4Body.innerHTML = `
          <div class="table-wrap compact-table">
            <table>
              <thead>
                <tr>
                  <th>${isEnA4 ? 'Company' : '公司'}</th>
                  <th class="hide-sm">${isEnA4 ? 'Quarter' : '季度'}</th>
                  <th class="num">${isEnA4 ? 'DIO (QoQ)' : '存货周转'}</th>
                  <th class="num">${isEnA4 ? 'GM (QoQ)' : '毛利率'}</th>
                  <th class="num hide-sm" title="${isEnA4 ? 'Inventory YoY minus Revenue YoY (+ = building)' : '存货同比 − 营收同比（正为累库）'}">${isEnA4 ? 'Inv−Rev' : '存−收差'}</th>
                  <th>${isEnA4 ? 'Status' : '结论'}</th>
                </tr>
              </thead>
              <tbody>
                ${coreCos.map(co => renderInvRow(co, false)).join('')}
                ${refCos.map(co => renderInvRow(co, true)).join('')}
              </tbody>
            </table>
          </div>
          <div class="note-muted">${isEnA4
            ? `Note: MU DIO uses actual 52/53-week fiscal days (${((inv.companies || []).find(c => c.ticker === 'MU')?.latest?.actualPeriodDays) || 91}d). AVGO* includes VMware software mix and is shown as a reference row only (excluded from chart & red-flag count).`
            : `注：美光 (MU) 按 52/53 周财年实际天数（最新季 ${((inv.companies || []).find(c => c.ticker === 'MU')?.latest?.actualPeriodDays) || 91} 天）折算 DIO；博通 (AVGO*) 含 VMware 软件并表，仅置底参考、不计入核心 3 家红灯计数。`}</div>
        `;
      }
    } else if (STATE.a4Tab === 'equipment') {
      const qSer = bw.quarterlySeries || eq.quarterlySeries || [];
      const bwLat = bw.latest || {};
      const gev = eq.gevRpoLatest || {};
      const powl = eq.powlRpoLatest || {};
      const cracks = bw.crackSignalsTriggered || [];
      const crackTip = isEnA4
        ? '3 hard deceleration triggers: (1) 9-stock equipment median QoQ <= -3%; (2) WFE/Adv-Pkg YoY falls 2 straight quarters with >=10pp cumulative drop; (3) Both GEV & POWL RPO YoY drop >=10pp vs 2Q ago.'
        : '3 条客观收缩规则：① 9家设备中位单季环比 ≤ -3%；② WFE/封测同比连降 2 季且累计 ≥ 10 个百分点；③ GEV 与 POWL 在手订单同比均较 2 季前降 ≥ 10 个百分点。';

      if (a4Chips) {
        const statusText = isEnA4 ? (bw.statusLabelEn || 'Equipment Expanding') : (bw.statusLabelZh || '设备冲高 · 关注见顶');
        a4Chips.innerHTML = [
          `<span class="stance-state-pill tone-${esc(bw.tone || 'watch')}">${esc(statusText)}</span>`,
          `<span class="chip ${cracks.length > 0 ? 'down' : 'up'}" data-tip="${esc(crackTip)}">${isEnA4 ? `Decel Triggers: ${cracks.length}/3` : `收缩信号触发：${cracks.length}/3`}</span>`,
          gev.rpoUsdB != null ? `<span class="chip accent">GEV RPO $${gev.rpoUsdB.toFixed(1)}B (${fmtSigned(gev.rpoYoyPct, 1)})</span>` : '',
          powl.rpoUsdB != null ? `<span class="chip up">POWL RPO $${powl.rpoUsdB.toFixed(1)}B (${fmtSigned(powl.rpoYoyPct, 1)})</span>` : '',
          bwLat.equipMedianRevQoqPct != null ? `<span class="chip">${isEnA4 ? '9-Stock Equip QoQ' : '9股设备中位环比'} ${fmtSigned(bwLat.equipMedianRevQoqPct, 1)}</span>` : '',
        ].filter(Boolean).join('');
      }
      if (a4SubBar) {
        a4SubBar.innerHTML = `
          <div class="seg-group" id="a4-eq-subtoggle">
            <button type="button" data-eq-view="yoy" class="${STATE.a4EqView === 'yoy' ? 'active' : ''}">${isEnA4 ? '3 Equip Buckets & Dual RPO YoY' : '设备三板块与电力 RPO 同比'}</button>
            <button type="button" data-eq-view="qoq" class="${STATE.a4EqView === 'qoq' ? 'active' : ''}">${isEnA4 ? 'Bullwhip Lag (QoQ)' : '扩产滞后（单季环比 QoQ）'}</button>
          </div>
          <span style="font-family:var(--font-mono);font-size:11px;color:var(--ink-3)">${esc(bw.latestQuarter || '')}</span>
        `;
        a4SubBar.querySelectorAll('button[data-eq-view]').forEach(btn => {
          btn.addEventListener('click', () => {
            STATE.a4EqView = btn.getAttribute('data-eq-view') || 'yoy';
            renderLineA();
            if (isEnLang()) applyI18n(document.getElementById('section-a4'));
          });
        });
      }
      if (a4Chart) {
        if (STATE.a4EqView === 'qoq') {
          C.renderLineChart(a4Chart, {
            series: [
              {
                name: isEnA4 ? 'Volume / Chips Group Median QoQ' : '存量出货组中位环比 (NVDA/MU/SMCI/AMD)',
                endLabel: isEnA4 ? 'Volume QoQ' : '出货环比',
                color: '#16425b',
                width: 2.3,
                points: qSer.filter(r => r.volumeMedianRevQoqPct != null).map(r => ({ date: r.calendarQuarter, value: r.volumeMedianRevQoqPct })),
              },
              {
                name: isEnA4 ? '9-Stock Equipment Median QoQ' : '9家扩产设备中位环比 (WFE/封测/电力)',
                endLabel: isEnA4 ? 'Equip QoQ' : '设备环比',
                color: '#b85d19',
                width: 2.3,
                points: qSer.filter(r => r.equipMedianRevQoqPct != null).map(r => ({ date: r.calendarQuarter, value: r.equipMedianRevQoqPct })),
              },
            ],
            yTitle: isEnA4 ? 'Y-Axis: Quarterly Revenue QoQ Growth (%)' : '纵轴：单季营收中位环比增速 (%)',
            meta: { freq: isEnA4 ? 'Quarterly · SEC' : '季频 · SEC', kind: isEnA4 ? 'Measured' : '实测' },
            endLabels: true,
            suffix: '%',
            decimals: 1,
            zeroLine: true,
          });
        } else {
          C.renderLineChart(a4Chart, {
            series: [
              { name: isEnA4 ? 'Adv. Pkg & Test Median YoY' : '先进封装测试中位同比 (ONTO/TER)', endLabel: isEnA4 ? 'Adv Pkg' : '先进封测', color: '#1b5e3f', width: 2.2, points: qSer.filter(r => r.advPkgTestMedianRevYoyPct != null).map(r => ({ date: r.calendarQuarter, value: r.advPkgTestMedianRevYoyPct })) },
              { name: isEnA4 ? 'Dual Power RPO YoY (GEV/POWL)' : '电力双在手订单同比 (GEV/POWL)', endLabel: isEnA4 ? 'Dual RPO' : '电力RPO', color: '#16425b', width: 2.3, points: qSer.filter(r => r.rpoCompositeYoyPct != null).map(r => ({ date: r.calendarQuarter, value: r.rpoCompositeYoyPct })) },
              { name: isEnA4 ? 'WFE Median YoY (AMAT/LRCX/KLAC)' : '晶圆设备中位同比 (含中国成熟制程)', endLabel: isEnA4 ? 'WFE' : '晶圆设备', color: '#b85d19', width: 2.0, dashed: true, points: qSer.filter(r => r.wfeMedianRevYoyPct != null).map(r => ({ date: r.calendarQuarter, value: r.wfeMedianRevYoyPct })) },
              { name: isEnA4 ? 'Power & Thermal Median YoY' : '电力散热中位同比 (GEV/ETN/VRT/POWL)', endLabel: isEnA4 ? 'Power' : '电力散热', color: '#5c4d7d', width: 2.0, points: qSer.filter(r => r.powerThermalMedianRevYoyPct != null).map(r => ({ date: r.calendarQuarter, value: r.powerThermalMedianRevYoyPct })) },
            ],
            yTitle: isEnA4 ? 'Y-Axis: Quarterly Revenue / RPO YoY (%)' : '纵轴：单季营收 / 在手订单同比增速 (%)',
            meta: { freq: isEnA4 ? 'Quarterly · SEC' : '季频 · SEC', kind: isEnA4 ? 'Measured' : '实测' },
            endLabels: true,
            suffix: '%',
            decimals: 1,
            zeroLine: true,
          });
        }
      }
      if (a4Body) {
        const allEq = (eq.powerThermal || []).concat(eq.advPkgTest || []).concat(eq.wfe || []);
        const segLabel = seg => seg === 'power_thermal'
          ? (isEnA4 ? 'Power/Thermal' : '电力/散热')
          : (seg === 'adv_pkg_test' ? (isEnA4 ? 'Adv Pkg/Test' : '先进封测') : (isEnA4 ? 'WFE' : '晶圆设备'));
        const segCls = seg => seg === 'power_thermal' ? 'confirmed' : (seg === 'adv_pkg_test' ? 'trend' : 'observing');
        const calcRevQoq = co => {
          const qs = co.quarters || [];
          if (qs.length < 2) return null;
          const cur = Number(qs[qs.length - 1].revUsdB);
          const prev = Number(qs[qs.length - 2].revUsdB);
          if (!Number.isFinite(cur) || !Number.isFinite(prev) || prev <= 0) return null;
          return ((cur / prev) - 1) * 100;
        };
        a4Body.innerHTML = `
          <div class="table-wrap compact-table">
            <table>
              <thead>
                <tr>
                  <th>${isEnA4 ? 'Company' : '公司'}</th>
                  <th>${isEnA4 ? 'Bucket' : '板块'}</th>
                  <th class="num">${isEnA4 ? 'Rev YoY' : '营收同比'}</th>
                  <th class="num">${isEnA4 ? 'Rev QoQ' : '营收环比'}</th>
                  <th class="num">${isEnA4 ? 'GM (QoQ)' : '毛利率 (环比)'}</th>
                  <th class="num">${isEnA4 ? 'RPO (YoY)' : '在手订单 (RPO)'}</th>
                </tr>
              </thead>
              <tbody>
                ${allEq.map(co => {
                  const lat = co.latest || {};
                  const qoq = calcRevQoq(co);
                  const rpoStr = co.rpoLatest && co.rpoLatest.rpoUsdB != null
                    ? `$${co.rpoLatest.rpoUsdB.toFixed(1)}B (${fmtSigned(co.rpoLatest.rpoYoyPct, 1)})`
                    : (co.segment === 'wfe' || co.segment === 'adv_pkg_test' ? (isEnA4 ? 'N/A (GAAP)' : '不披露 RPO') : '—');
                  return `
                    <tr>
                      <td><strong>${esc(co.ticker)}</strong> <span style="color:var(--ink-3)">${esc(co.name)}</span></td>
                      <td><span class="badge ${segCls(co.segment)}">${esc(segLabel(co.segment))}</span></td>
                      <td class="num ${signClass(lat.revYoyPct)}"><strong>${fmtSigned(lat.revYoyPct, 1)}</strong></td>
                      <td class="num ${signClass(qoq)}">${qoq != null ? fmtSigned(qoq, 1) : '—'}</td>
                      <td class="num">${fmt(lat.gmPct, 1, '', '%')} <span class="${signClass(lat.gmQoqBp)}" style="font-size:10.5px">(${lat.gmQoqBp != null ? fmtSigned(lat.gmQoqBp, 0, 'bp') : '—'})</span></td>
                      <td class="num">${esc(rpoStr)}</td>
                    </tr>
                  `;
                }).join('')}
              </tbody>
            </table>
          </div>
          <div class="note-muted">${isEnA4
            ? 'Disclosure boundary: US-GAAP SEC 10-Q/10-K consolidated basis; WFE includes China mature-node demand and does not disclose GAAP RPO.'
            : '披露边界：仅取 SEC 10-Q/10-K 合并口径（含 ONTO/TER 先进封装测试与 GEV/POWL 电力双 RPO）；晶圆设备含中国成熟制程业务，按 GAAP 不披露 RPO。'}</div>
        `;
      }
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

    // A6: Standalone Full-Width Multi-Region Memory Spot vs. Contract Price Desk
    renderA6MemoryDesk(lineA.a6MemoryPriceDesk || {});
  }

  function renderA6MemoryDesk(desk) {
    const isEn = isEnLang();
    const kpiEl = document.getElementById('a6-memory-kpis');
    const chartEl = document.getElementById('a6-memory-chart');
    const filterEl = document.getElementById('a6-memory-filters');
    const tableEl = document.getElementById('a6-memory-table');
    const pressEl = document.getElementById('a6-memory-press');
    const footEl = document.getElementById('a6-memory-foot');
    if (!kpiEl || !tableEl) return;

    if (!desk || !desk.available) {
      kpiEl.innerHTML = '';
      if (chartEl) chartEl.innerHTML = '';
      if (filterEl) filterEl.innerHTML = '';
      tableEl.innerHTML = `<div class="note-muted">${isEn ? 'Automated memory price feed unavailable.' : '暂无自动化存储报价数据。'}</div>`;
      if (pressEl) pressEl.hidden = true;
      if (footEl) footEl.textContent = '';
      return;
    }

    // 1. 4 Objective Headline KPIs
    kpiEl.innerHTML = (desk.headlineMetrics || []).map(k => `
      <div class="a6-kpi-card">
        <div class="a6-kpi-label">${esc(isEn ? k.labelEn : k.labelZh)}</div>
        <div class="a6-kpi-val ${esc(k.tone || 'flat')}">${esc(k.value || '—')}</div>
        <div class="a6-kpi-sub">${esc(isEn ? k.subEn : k.subZh)}</div>
      </div>
    `).join('');

    // 2. Dual-View Trend Chart (Korea BOK Export Index vs China CFM 31W Index)
    const charts = desk.charts || {};
    if (chartEl && C && typeof C.renderLineChart === 'function') {
      if (STATE.a6ChartView === 'cfm') {
        const cfm = charts.cfmChina || {};
        const dPts = ((cfm.dramIndex || {}).points || []).map(p => ({ date: p.date, value: p.value }));
        const nPts = ((cfm.nandIndex || {}).points || []).map(p => ({ date: p.date, value: p.value }));
        if (dPts.length || nPts.length) {
          C.renderLineChart(chartEl, {
            series: [
              { name: isEn ? 'CFM China DRAM Index' : 'CFM 中国 DRAM 现货指数', endLabel: 'DRAM', color: '#16425b', width: 2.3, points: dPts },
              { name: isEn ? 'CFM China NAND Flash Index' : 'CFM 中国 NAND 现货指数', endLabel: 'NAND', color: '#b85d19', width: 2.3, points: nPts },
            ],
            yTitle: isEn ? 'Y-Axis: CFM China Price Index (Points)' : '纵轴：CFM 中国闪存市场价格指数（点）',
            meta: { freq: isEn ? 'Weekly · 31W · CFM' : '周频 · 31周 · CFM闪存市场', kind: isEn ? 'Measured' : '实测' },
            endLabels: true,
            decimals: 0,
          });
        } else {
          chartEl.innerHTML = `<div class="note-muted">${isEn ? 'CFM China index series unavailable.' : '暂无中国 CFM 指数序列。'}</div>`;
        }
      } else {
        const bok = (charts.bokKorea || {}).series || {};
        const mkPts = key => ((bok[key] || {}).points || []).map(p => ({ date: p.month, value: p.value }));
        const bSeries = [
          { name: isEn ? 'Korea DRAM Export (HBM+DDR5 Proxy)' : '韩国 DRAM 出口指数（含 HBM+DDR5 长协）', endLabel: 'DRAM', color: '#9e3c28', width: 2.4, points: mkPts('dram') },
          { name: isEn ? 'Korea Flash Memory Export' : '韩国 Flash 闪存出口指数', endLabel: 'Flash', color: '#b85d19', width: 2.1, points: mkPts('flash') },
          { name: isEn ? 'Korea SSD Units Export' : '韩国 SSD 存储单元出口指数', endLabel: 'SSD', color: '#1b5e3f', width: 2.1, points: mkPts('ssd') },
          { name: isEn ? 'System Semi (Non-Memory Ref)' : '系统半导体出口指数（非存储对照）', endLabel: isEn ? 'Sys Semi' : '系统半导体', color: '#78716c', width: 1.5, dashed: true, points: mkPts('system_semi') },
        ].filter(s => s.points.length);
        if (bSeries.length) {
          C.renderLineChart(chartEl, {
            series: bSeries,
            yTitle: isEn ? 'Y-Axis: USD Export Price Index (2020 = 100)' : '纵轴：美元出口价格指数 (2020 = 100)',
            meta: { freq: isEn ? 'Monthly · BOK ECOS' : '月频 · 韩国央行 ECOS', kind: isEn ? 'Measured' : '实测' },
            endLabels: true,
            decimals: 1,
          });
        }
      }
    }

    // 3. Interactive Region x Product Filters
    const regOpts = [
      ['all', isEn ? 'All Regions' : '全部区域'],
      ['global', isEn ? 'Global / TW' : '全球/台湾'],
      ['china', isEn ? 'China' : '中国'],
      ['korea', isEn ? 'South Korea' : '韩国'],
      ['us_eu', isEn ? 'US / Europe' : '美国/欧洲'],
    ];
    const prodOpts = [
      ['core', isEn ? 'Core Memory (DRAM/HBM/NAND)' : '核心存储 (DRAM/HBM/NAND)'],
      ['all', isEn ? 'All (incl. Retail SSD/HDD)' : '全部 (含零售硬盘)'],
      ['hbm', 'HBM'],
      ['dram', 'DRAM'],
      ['nand', 'NAND'],
      ['storage', 'SSD / HDD'],
    ];
    if (filterEl) {
      filterEl.innerHTML = `
        <div class="a6-filter-group">
          <span class="a6-filter-lbl">${isEn ? 'Region' : '区域'}</span>
          <div class="seg-group" id="a6-region-filter">
            ${regOpts.map(([k, lbl]) => `<button type="button" data-reg="${k}" class="${STATE.a6Region === k ? 'active' : ''}">${esc(lbl)}</button>`).join('')}
          </div>
        </div>
        <div class="a6-filter-group">
          <span class="a6-filter-lbl">${isEn ? 'Product' : '品类'}</span>
          <div class="seg-group" id="a6-product-filter">
            ${prodOpts.map(([k, lbl]) => `<button type="button" data-prod="${k}" class="${STATE.a6Product === k ? 'active' : ''}">${esc(lbl)}</button>`).join('')}
          </div>
        </div>
      `;
      filterEl.querySelectorAll('button[data-reg]').forEach(btn => {
        btn.addEventListener('click', () => {
          STATE.a6Region = btn.getAttribute('data-reg') || 'all';
          renderA6MemoryDesk(desk);
          if (isEnLang()) applyI18n(document.getElementById('section-a6'));
        });
      });
      filterEl.querySelectorAll('button[data-prod]').forEach(btn => {
        btn.addEventListener('click', () => {
          STATE.a6Product = btn.getAttribute('data-prod') || 'core';
          renderA6MemoryDesk(desk);
          if (isEnLang()) applyI18n(document.getElementById('section-a6'));
        });
      });
    }

    // 4. Multi-Region Quantifiable Spot vs Contract Table (Zero Judgment)
    const parseA6RowDateMs = dateStr => {
      const s = String(dateStr || '').trim();
      if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return parseFlexibleDateMs(s);
      if (/^\d{4}-\d{2}$/.test(s)) {
        const [y, mo] = s.split('-').map(Number);
        return Date.UTC(y, mo, 0); // end of month
      }
      const isoHits = s.match(/\d{4}-\d{2}-\d{2}/g);
      if (isoHits && isoHits.length) return Math.max(...isoHits.map(parseFlexibleDateMs));
      return NaN;
    };
    const allRowMs = (desk.rows || []).map(r => parseA6RowDateMs(r.asOfDate)).filter(Number.isFinite);
    const deskLatestMs = allRowMs.length ? Math.max(...allRowMs) : NaN;
    const isStaleRow = r => {
      const ms = parseA6RowDateMs(r.asOfDate);
      if (!Number.isFinite(ms) || !Number.isFinite(deskLatestMs)) return false;
      return ((deskLatestMs - ms) / 86400000) > 35;
    };

    const filtered = (desk.rows || []).filter(r =>
      (STATE.a6Region === 'all' || r.region === STATE.a6Region)
      && (STATE.a6Product === 'all'
        || (STATE.a6Product === 'core' ? ['hbm', 'dram', 'nand'].includes(r.product) : r.product === STATE.a6Product))
    );
    tableEl.innerHTML = `
      <div id="a6-table-wrap" class="table-wrap compact-table a6-table-wrap">
        <table>
          <thead>
            <tr>
              <th>${isEn ? 'Region' : '区域'}</th>
              <th>${isEn ? 'Product & Specification' : '品类与规格'}</th>
              <th>${isEn ? 'Pricing Basis' : '交易口径'}</th>
              <th class="num">${isEn ? 'Latest Price / Index' : '最新价 / 指数'}</th>
              <th class="num">${isEn ? 'Change / Percentile' : '涨跌幅 / 分位'}</th>
              <th class="num">${isEn ? 'Spot-Contract Spread / Range' : '现合价差 / 区间'}</th>
              <th class="num hide-sm">${isEn ? 'Date' : '日期'}</th>
              <th class="hide-sm">${isEn ? 'Source' : '来源'}</th>
            </tr>
          </thead>
          <tbody>
            ${filtered.length ? filtered.map(r => {
              const chgCls = r.changeTone === 'up' ? 'pos' : (r.changeTone === 'down' ? 'neg' : '');
              const pillCls = r.product === 'hbm' ? 'hbm' : '';
              const stalePill = isStaleRow(r)
                ? ` <span class="badge watch a6-stale-pill" data-tip="${isEn ? 'Snapshot >35 days older than latest desk print' : '快照距报价台最新日期超过 35 天'}">${isEn ? 'Stale' : '旧快照'}</span>`
                : '';
              return `
                <tr>
                  <td><strong>${esc(isEn ? r.regionEn : r.regionZh)}</strong></td>
                  <td><span class="a6-prod-pill ${pillCls}">${esc(r.productLabel)}</span>${esc(isEn ? r.specEn : r.specZh)}</td>
                  <td style="color:var(--ink-2)">${esc(isEn ? r.basisEn : r.basisZh)}</td>
                  <td class="num"><strong>${esc(isEn ? (r.priceTextEn || r.priceText) : r.priceText)}</strong></td>
                  <td class="num ${chgCls}">${esc(isEn ? (r.changeTextEn || r.changeText) : r.changeText)}</td>
                  <td class="num" style="color:var(--ink-2)">${esc(isEn ? (r.spreadTextEn || '—') : (r.spreadTextZh || '—'))}</td>
                  <td class="num hide-sm" style="color:var(--ink-3);font-family:var(--font-mono);font-size:10.5px;white-space:nowrap">${esc(r.asOfDate)}${stalePill}</td>
                  <td class="hide-sm">${r.sourceUrl ? `<a href="${esc(r.sourceUrl)}" target="_blank" rel="noopener">${esc(isEn ? (r.sourceNameEn || r.sourceName) : r.sourceName)} ↗</a>` : esc(isEn ? (r.sourceNameEn || r.sourceName) : r.sourceName)}</td>
                </tr>
              `;
            }).join('') : `<tr><td colspan="8" class="note-muted">${isEn ? 'No rows match the selected region & product filter.' : '当前区域与品类筛选下无匹配报价。'}</td></tr>`}
          </tbody>
        </table>
      </div>
    `;

    // 5. Lightweight TrendForce Official HBM/Memory Press Links
    const links = desk.pressLinks || [];
    if (pressEl) {
      if (links.length) {
        pressEl.hidden = false;
        pressEl.innerHTML = `<strong style="color:var(--ink)">${isEn ? 'TrendForce Contract Notices:' : 'TrendForce 官方合约公告索引：'}</strong>`
          + links.slice(0, 4).map(l => `<span><small style="color:var(--ink-3);font-family:var(--font-mono)">${esc(l.date)}</small> <a href="${esc(l.url)}" target="_blank" rel="noopener">${esc(l.title)} ↗</a></span>`).join('');
      } else {
        pressEl.hidden = true;
      }
    }

    if (footEl) {
      footEl.textContent = isEn
        ? `Sources: BOK ECOS (402Y016, USD export price index), TrendForce / DRAMeXchange, CFM ChinaFlashMarket, PricePerGig Open API (US/UK/DE). HBM has no public spot market (100% B2B contract allocation). Micron GAAP GM & DIO are in A4 above.`
        : `数据源：韩国央行 BOK ECOS（402Y016 美元出口价格指数）、TrendForce / DRAMeXchange、CFM 闪存市场、PricePerGig 公开 API（美/英/德）。HBM 全球无公开现货市场（100% 长协配额）；美光毛利率与存货周转见上方 A4「库存与毛利体检」。`;
    }
  }

  function renderA3DriftPanel(container, gsm) {
    const isEn = isEnLang();
    const drift = (gsm && gsm.epochDrift) || {};
    const cm = (gsm && gsm.censusMomentum) || {};
    const off = cm.office || {};
    const pwr = cm.power || {};
    const grid = drift.fixedQuarterGrid || [];
    const evs = drift.campusEvents || [];
    const dcSum = ((STORE.lineA && STORE.lineA.epochDataCenters) || {}).summary || {};
    const opGw = dcSum.operationalItPowerGw != null ? Number(dcSum.operationalItPowerGw) : null;
    const pipeGw = dcSum.pipeline18mAddedItPowerGw != null ? Number(dcSum.pipeline18mAddedItPowerGw) : null;
    const pipeRatio = (opGw != null && opGw > 0 && pipeGw != null) ? (pipeGw / opGw) : null;
    const pwr3m = pwr.seq3m3mPct != null ? Number(pwr.seq3m3mPct) : null;

    if (!grid.length && !off.latestUsdB && !pwr.latestUsdB) {
      container.innerHTML = `<div class="note-muted">${isEn ? 'Grid schedule change & construction growth data unavailable.' : '暂无并网排期变化与土建增速数据。'}</div>`;
      return;
    }

    const macroChips = [
      opGw != null ? `<span class="chip accent">${isEn ? 'Operational Campuses' : '前沿园区在运'} ${opGw.toFixed(2)} GW</span>` : '',
      pipeGw != null ? `<span class="chip warn">${isEn ? '18M Pipeline' : '18月待并网'} ${pipeGw.toFixed(2)} GW${pipeRatio != null ? (isEn ? ` (Pipe/Op ${pipeRatio.toFixed(2)}×)` : ` (在建/在运 ${pipeRatio.toFixed(2)}×)`) : ''}</span>` : '',
      pwr3m != null ? `<span class="chip ${pwr3m >= 0 ? 'up' : 'down'}">${isEn ? 'Power Starts 3M/3M' : '电力土建3M环比'} ${fmtSigned(pwr3m, 2)}</span>` : '',
    ].filter(Boolean);

    const warmupZh = (drift.warmupNote || `归档冷启动 (${drift.windowDays || 0}天)`).replace(/漂移窗口/g, '对比窗口');
    const warmupHtml = drift.isWarmup
      ? `<span class="chip warn">${esc(isEn ? (drift.warmupNoteEn || `Archive warmup (${drift.windowDays || 0}d < 90d)`) : warmupZh)}</span>`
      : `<span class="chip accent">${isEn ? '90D Standard Schedule Window' : '标准 90 天对比窗口'}</span>`;

    const kindBadge = kind => {
      if (kind === 'SLIPPED') return `<span class="badge diverge">${isEn ? 'Slipped' : '延期/下修'}</span>`;
      return `<span class="badge confirmed">${isEn ? 'Expanded' : '扩容/提速'}</span>`;
    };

    const mkCensusCard = (item, fallbackTitle) => {
      const lbl = isEn ? (item.labelEn || fallbackTitle) : (item.labelZh || fallbackTitle).replace(/\s*\(SAAR\)/gi, '');
      const decel = item.decelStreakMonths || 0;
      const decelCls = decel >= 2 ? 'warn' : 'confirmed';
      const isPositiveMom = item.momPct != null && Number(item.momPct) > 0;
      const decelTxt = isPositiveMom
        ? (isEn ? `MoM growth slowed ${decel}m` : `月环比增速连缓 ${decel}月`)
        : (isEn ? `${decel}m MoM decline` : `月环比 ${decel}连降`);
      const sidTip = item.seriesId
        ? (isEn ? `US Census Bureau series ${item.seriesId} (SAAR)` : `美国人口普查局序列 ${item.seriesId}（年化季调口径）`)
        : '';
      return `
        <div class="v5-mini-card">
          <div class="v5-mini-head">
            <span class="v5-mini-title" ${sidTip ? `data-tip="${esc(sidTip)}"` : ''}>${esc(lbl)}</span>
            <span class="badge ${decelCls}">${esc(decelTxt)}</span>
          </div>
          <div class="v5-kpi-row">
            <span><strong>${fmt(item.latestUsdB, 2, '$', 'B')}</strong> <small>${esc(item.latestMonth || '')}</small></span>
            <span>${isEn ? 'MoM' : '月环比'} <strong class="${signClass(item.momPct)}">${fmtSigned(item.momPct, 2)}</strong></span>
            <span>${isEn ? '3M/3M' : '近3月环比'} <strong>${fmtSigned(item.seq3m3mPct, 2)}</strong></span>
            <span>${isEn ? '3M/3M Δ' : '增速变动'} <strong class="${item.accel3m3mPp < (item.peakAccel3m3mPp || 0) * 0.6 ? 'warn' : ''}">${fmtSigned(item.accel3m3mPp, 2, isEn ? 'pp' : ' 个百分点')}</strong></span>
          </div>
          <div class="v5-mini-foot">${isEn ? `Peak 3M/3M Δ: ${fmtSigned(item.peakAccel3m3mPp, 2, 'pp')} (${item.peakAccelMonth || '—'}) · YoY ${fmtSigned(item.yoyPct, 1)}` : `增速变动峰值 ${fmtSigned(item.peakAccel3m3mPp, 2, ' 个百分点')}（${item.peakAccelMonth || '—'}）· 同比 ${fmtSigned(item.yoyPct, 1)}`}</div>
        </div>
      `;
    };

    container.innerHTML = `
      <div class="v5-panel-head">
        ${macroChips.length ? `<div class="chips-row" data-a3-macro-summary>${macroChips.join('')}</div>` : ''}
        <div class="chips-row">
          ${evTierBadgeHtml('partial', isEn)}
          <span class="chip accent">${isEn ? `Epoch Snapshot Diff: ${drift.baselineSnapshotDate || '—'} → ${drift.asOfDate || '—'}` : `Epoch 固定季排期对比：${drift.baselineSnapshotDate || '—'} → ${drift.asOfDate || '—'}`}</span>
          ${drift.netFixedQuarterDeltaGw != null ? `<span class="chip ${drift.netFixedQuarterDeltaGw < 0 ? 'down' : 'up'}">${isEn ? '2028-Q2 Net Change' : '2028-Q2 净变化'} ${fmtSigned(drift.netFixedQuarterDeltaGw, 3, ' GW')}</span>` : ''}
          ${warmupHtml}
        </div>
      </div>

      <div class="v5-two-col">
        <div>
          <div class="sub-label">${isEn ? 'Fixed-Quarter Grid Schedule Changes (Eliminates 18M Roll Effect)' : '固定季度并网排期变化（消除滚动 18 个月口径错位）'}</div>
          <div class="table-wrap compact-table">
            <table>
              <thead>
                <tr>
                  <th>${isEn ? 'Target Quarter' : '目标日历季'}</th>
                  <th class="num">${isEn ? 'Baseline GW' : '基线 GW'}</th>
                  <th class="num">${isEn ? 'Current GW' : '当前 GW'}</th>
                  <th class="num">${isEn ? 'Delta GW' : '净变化 GW'}</th>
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
          <div class="sub-label">${isEn ? 'US Data Center & Power Construction Growth (MoM & 3M/3M Change)' : '美国机房与电力土建增速（月环比与近3月环比变动）'}</div>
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
            { name: isEn ? 'Office/IDC 3M/3M Δ (pp)' : '办公/机房土建增速变动 (百分点)', endLabel: isEn ? 'Office/IDC' : '办公/机房', color: '#16425b', width: 2.1, points: offPts },
            { name: isEn ? 'Power 3M/3M Δ (pp)' : '电力土建增速变动 (百分点)', endLabel: isEn ? 'Power' : '电力土建', color: '#b85d19', width: 2.0, dashed: true, points: pwrPts },
          ],
          yTitle: isEn ? 'Y-Axis: 3M/3M Growth Change (pp)' : '纵轴：近3月环比增速变动 (百分点)',
          meta: { freq: isEn ? 'Monthly · Census' : '月频 · 美国普查局', kind: isEn ? 'Measured' : '实测' },
          endLabels: true,
          zeroLine: true,
          suffix: isEn ? 'pp' : ' 个百分点',
          decimals: 1,
        });
      }
    }
  }

  function renderA3PermittingPanel(container, perm) {
    const isEn = isEnLang();
    if (!perm || !perm.available || !perm.scopes) {
      container.innerHTML = `<div class="note-muted">${isEn ? 'EIA-860M / EIA-861M grid permitting data unavailable.' : '暂无美国电网审批与电价约束数据。'}</div>`;
      return;
    }

    const scopeKey = ['top5', 'us', 'ba'].includes(STATE.a3PermScope) ? STATE.a3PermScope : 'top5';
    const sc = perm.scopes[scopeKey] || perm.scopes.top5 || {};
    const slip = sc.slippage || {};
    const lp = sc.loadPrice || {};
    const regime = perm.regime || {};
    const winM = perm.slippageWindowMonths || 12;

    const fuelLabels = {
      gas: isEn ? 'Natural Gas' : '天然气',
      battery: isEn ? 'Battery' : '储能',
      solar: isEn ? 'Solar' : '光伏',
      nuclear: isEn ? 'Nuclear' : '核电',
    };

    const kpi1Val = sc.preConstPct != null ? `${sc.preConstPct.toFixed(1)}%` : '—';
    const kpi1Sub = isEn
      ? `${fmt(sc.preConstGw, 1)} / ${fmt(sc.plannedTotalGw, 1)} GW pre-construction`
      : `${fmt(sc.preConstGw, 1)} / ${fmt(sc.plannedTotalGw, 1)} GW 停在审批前`;

    const kpi2Val = slip.delayedPct != null ? `${slip.delayedPct.toFixed(1)}%` : '—';
    const kpi2Sub = isEn
      ? `Net ${fmtSigned(slip.netSlipMonths, 1, 'm')} · Canceled ${fmt(slip.newlyCanceledGw, 1, '', ' GW')}`
      : `净推迟 ${fmtSigned(slip.netSlipMonths, 1, ' 月')} · 取消 ${fmt(slip.newlyCanceledGw, 1, '', ' GW')}`;

    const kpi3Val = sc.gasPreConstPct != null ? `${sc.gasPreConstPct.toFixed(1)}%` : '—';
    const gas2yTxt = sc.gas2yGrowthPct != null
      ? (isEn ? `2Y ${fmtSigned(sc.gas2yGrowthPct, 0)}` : `两年 ${fmtSigned(sc.gas2yGrowthPct, 0)}`)
      : '';
    const kpi3Sub = isEn
      ? `${fmt(sc.gasTotalGw, 1)} GW planned${gas2yTxt ? ' (' + gas2yTxt + ')' : ''} · In const ${fmt(sc.gasInConstPct, 1, '', '%')}`
      : `规划 ${fmt(sc.gasTotalGw, 1)} GW${gas2yTxt ? '（' + gas2yTxt + '）' : ''} · 在建仅 ${fmt(sc.gasInConstPct, 1, '', '%')}`;

    let kpi4Label, kpi4Val, kpi4ValCls, kpi4Sub;
    if (scopeKey === 'ba') {
      kpi4Label = isEn ? `Pending (L) Stuck Rate (${winM}M)` : `待批滞留率 (L · 近${winM}月)`;
      kpi4Val = slip.lStillStuckPct != null ? `${slip.lStillStuckPct.toFixed(1)}%` : '—';
      kpi4ValCls = (slip.lStillStuckPct || 0) >= 70 ? 'warn' : '';
      kpi4Sub = isEn
        ? `Still in (L)/(P) after ${winM}M · 4 grids ${fmt(sc.plannedTotalGw, 1)} GW`
        : `近${winM}月原地踏步 · 四大电网规划 ${fmt(sc.plannedTotalGw, 1)} GW`;
    } else {
      kpi4Label = scopeKey === 'top5'
        ? (isEn ? 'Top-5 Load / Com. Power YoY' : '核心5州负荷 / 商电同比')
        : (isEn ? 'U.S. Load / Com. Power YoY' : '全美商业负荷 / 商电同比');
      const loadTxt = lp.comLoadYoyPct != null ? fmtSigned(lp.comLoadYoyPct, 1) : '—';
      const pxTxt = lp.comPriceYoyPct != null ? fmtSigned(lp.comPriceYoyPct, 1) : '—';
      kpi4Val = `${loadTxt} / ${pxTxt}`;
      kpi4ValCls = (lp.comPriceYoyPct || 0) >= 5 ? 'warn' : '';
      const multTxt = scopeKey === 'top5' && lp.comLoadVsUsMultiple != null
        ? (isEn ? ` (${lp.comLoadVsUsMultiple.toFixed(1)}× U.S.)` : `（全美 ${lp.comLoadVsUsMultiple.toFixed(1)}×）`)
        : '';
      kpi4Sub = isEn
        ? `12M YoY${multTxt} · Ind. power ${fmtSigned(lp.indPriceYoyPct, 1)}`
        : `12月同比${multTxt} · 工业电价 ${fmtSigned(lp.indPriceYoyPct, 1)}`;
    }

    const funnelRows = (sc.fuelFunnel || []).map(f => {
      const preW = Math.max(0, Math.min(100, Number(f.preConstPct) || 0));
      const appW = Math.max(0, Math.min(100 - preW, Number(f.approvedPct) || 0));
      const conW = Math.max(0, Math.min(100 - preW - appW, Number(f.inConstPct) || 0));
      const lbl = fuelLabels[f.fuel] || f.fuel;
      const tip = isEn
        ? `${lbl}: ${fmt(f.totalGw, 1)} GW total | Pre-const ${preW.toFixed(1)}% (${fmt(f.preConstGw, 1)} GW) | Approved ${appW.toFixed(1)}% (${fmt(f.approvedGw, 1)} GW) | In const ${conW.toFixed(1)}% (${fmt(f.inConstGw, 1)} GW)`
        : `${lbl} 规划 ${fmt(f.totalGw, 1)} GW｜未启动/待批 ${preW.toFixed(1)}%（${fmt(f.preConstGw, 1)} GW）｜已批未建 ${appW.toFixed(1)}%（${fmt(f.approvedGw, 1)} GW）｜在建/调试 ${conW.toFixed(1)}%（${fmt(f.inConstGw, 1)} GW）`;
      return `
        <div class="a3-funnel-row" title="${esc(tip)}">
          <div class="a3-funnel-name">${esc(lbl)}<small>${fmt(f.totalGw, 1)} GW</small></div>
          <div class="a3-funnel-track">
            <div class="a3-seg-pre" style="width:${preW.toFixed(1)}%"></div>
            <div class="a3-seg-app" style="width:${appW.toFixed(1)}%"></div>
            <div class="a3-seg-con" style="width:${conW.toFixed(1)}%"></div>
          </div>
          <div class="a3-funnel-pct">${isEn ? `${preW.toFixed(0)}% stuck` : `未开工 ${preW.toFixed(0)}%`}</div>
        </div>
      `;
    }).join('');

    const lStuckNote = slip.lStillStuckPct != null
      ? (isEn
          ? `Slow permit conversion: ${slip.lStillStuckPct.toFixed(1)}% of (L) approvals-pending capacity stayed stuck over the past ${winM} months.`
          : `审批转换慢：近 ${winM} 个月有 ${slip.lStillStuckPct.toFixed(1)}% 处于「监管待批 (L)」的容量仍滞留原阶段。`)
      : '';

    let tableHtml = '';
    if (scopeKey === 'ba') {
      const baRows = (perm.baTable || []).map(b => `
        <tr>
          <td><strong>${esc(b.label)}</strong> <span style="color:var(--ink-3);font-size:10.5px">${esc(isEn ? b.regionEn : b.regionZh)}</span></td>
          <td class="num">${fmt(b.plannedTotalGw, 1)} / ${fmt(b.firmTotalGw, 1)}</td>
          <td class="num ${(b.preConstPct || 0) >= 65 ? 'neg' : ''}">${fmt(b.preConstPct, 1, '', '%')}</td>
          <td class="num ${(b.delayedPct || 0) >= 45 ? 'neg' : ''}"><strong>${fmt(b.delayedPct, 1, '', '%')}</strong></td>
          <td class="num">${fmtSigned(b.netSlipMonths, 1, isEn ? 'm' : '月')} / ${fmt(b.newlyCanceledGw, 1)} GW</td>
        </tr>
      `).join('');
      tableHtml = `
        <div class="a3-perm-section">
          <div class="sub-label">${isEn ? `Major U.S. Grid Operators: Slippage & Backlog (EIA-860M, ${winM}M YoY)` : `美国主要电网延期与审批约束（EIA-860M · 近${winM}月同比）`}</div>
          <div class="a3-table-guide">${isEn ? `Left 2 cols: planned supply & pre-construction backlog. Right 2 cols: realized ${winM}M delay rate, net slippage, and newly canceled GW.` : `左两列看纸面规划与未开工积压，右两列看近 ${winM} 个月真实延期率、净推迟月数与取消容量。`}</div>
          <div class="table-wrap compact-table">
            <table>
              <thead>
                <tr>
                  <th>${isEn ? 'Grid (Region)' : '电网 (区域)'}</th>
                  <th class="num">${isEn ? 'Plan / Firm GW' : '规划 / 基荷 GW'}</th>
                  <th class="num">${isEn ? 'Pre-Const' : '未开工占比'}</th>
                  <th class="num">${isEn ? `${winM}M Delayed` : `近${winM}月延期`}</th>
                  <th class="num">${isEn ? 'Net Slip / Canc.' : '净推迟 / 取消'}</th>
                </tr>
              </thead>
              <tbody>${baRows}</tbody>
            </table>
          </div>
        </div>
      `;
    } else {
      const stRows = (perm.stateTable || []).map(s => {
        const pxCls = (s.comPriceYoyPct || 0) >= 10 ? 'neg' : ((s.comPriceYoyPct || 0) >= 6 ? 'warn' : '');
        const loadCls = (s.comLoadYoyPct || 0) >= 10 ? 'pos' : '';
        return `
          <tr>
            <td><strong>${esc(isEn ? s.state : `${s.nameZh} ${s.state}`)}</strong> <span style="color:var(--ink-3);font-size:10.5px">(${esc(s.grid)})</span></td>
            <td class="num"><strong>${fmt(s.firmTotalGw, 2)} GW</strong> <span class="a3-plan-share">${isEn ? `${fmt(s.firmSharePct, 0, '', '%')} of plan` : `占规划 ${fmt(s.firmSharePct, 0, '', '%')}`}</span></td>
            <td class="num ${(s.preConstPct || 0) >= 70 ? 'neg' : ''}">${fmt(s.preConstPct, 1, '', '%')}</td>
            <td class="num ${loadCls}">${fmtSigned(s.comLoadYoyPct, 1)}</td>
            <td class="num ${pxCls}"><strong>${fmtSigned(s.comPriceYoyPct, 1)}</strong> / ${fmtSigned(s.indPriceYoyPct, 1)}</td>
          </tr>
        `;
      }).join('');
      tableHtml = `
        <div class="a3-perm-section">
          <div class="sub-label">${isEn ? 'Top-5 AI Data Center States: Firm Power Backlog vs. Realized Load & Prices' : 'AI 核心五州供电缺口与电价验证（规划基荷 vs 12 月负荷/电价同比）'}</div>
          <div class="a3-table-guide">${isEn ? 'Left 2 cols: future supply (EIA-860M). Right 2 cols: trailing 12M load & power price YoY (EIA-861M; U.S. DCs are billed mainly on commercial tariffs). Red = tight / inflation.' : '左两列看未来新供给（EIA-860M），右两列看近 12 月用电与电价同比（EIA-861M，美数据中心多按商业电价计费）；红字为审批偏紧或电价预警。'}</div>
          <div class="table-wrap compact-table">
            <table>
              <thead>
                <tr>
                  <th>${isEn ? 'State (Grid)' : '州 (电网)'}</th>
                  <th class="num">${isEn ? 'Firm (Gas+Batt+Nuc)' : '稳定基荷 (气+储+核)'}</th>
                  <th class="num">${isEn ? 'Pre-Const' : '未开工占比'}</th>
                  <th class="num">${isEn ? 'Com. Load' : '商业负荷'}</th>
                  <th class="num">${isEn ? 'Com / Ind Price' : '商 / 工电价'}</th>
                </tr>
              </thead>
              <tbody>${stRows}</tbody>
            </table>
          </div>
        </div>
      `;
    }

    const takeawayRows = (perm.takeaways || []).map(t => `
      <div class="a3-perm-takeaway-item">
        <span class="a3-perm-takeaway-item-head">
          <strong>${esc(isEn ? t.titleEn : t.titleZh)}</strong>
          <span class="badge ${esc(t.tone || 'watch')}">${esc(isEn ? t.biasEn : t.biasZh)}</span>
        </span>
        <span>${esc(isEn ? t.bodyEn : t.bodyZh)}</span>
      </div>
    `).join('');

    container.innerHTML = `
      <div class="a3-perm-head">
        <div class="chips-row" style="margin:0">
          ${evTierBadgeHtml('measured', isEn)}
          <span class="chip accent">EIA-860M ${esc(perm.asOfMonth860m || '—')} · EIA-861M ${esc(perm.asOfMonth861m || '—')}</span>
        </div>
        <div class="seg-group" id="a3-perm-scope-toggle" role="tablist" aria-label="${isEn ? 'EIA Scope' : '电网统计范围'}">
          <button type="button" data-perm-scope="top5" class="${scopeKey === 'top5' ? 'active' : ''}">${isEn ? 'Top-5 AI States' : 'AI 核心5州'}</button>
          <button type="button" data-perm-scope="us" class="${scopeKey === 'us' ? 'active' : ''}">${isEn ? 'U.S. Total' : '全美'}</button>
          <button type="button" data-perm-scope="ba" class="${scopeKey === 'ba' ? 'active' : ''}">${isEn ? 'Major Grids' : '主要电网'}</button>
        </div>
      </div>

      <div class="a3-perm-kpis" data-a3-perm-kpis>
        <div class="a3-perm-kpi">
          <div class="a3-perm-kpi-label">${isEn ? 'Pre-Construction Share (P+L)' : '未开工占比 (P+L)'}</div>
          <div class="a3-perm-kpi-val ${(sc.preConstPct || 0) >= 55 ? 'warn' : ''}">${kpi1Val}</div>
          <div class="a3-perm-kpi-sub">${esc(kpi1Sub)}</div>
        </div>
        <div class="a3-perm-kpi">
          <div class="a3-perm-kpi-label">${isEn ? `${winM}M Project Slippage Rate` : `近${winM}月项目延期率`}</div>
          <div class="a3-perm-kpi-val ${(slip.delayedPct || 0) >= 40 ? 'warn' : ''}">${kpi2Val}</div>
          <div class="a3-perm-kpi-sub">${esc(kpi2Sub)}</div>
        </div>
        <div class="a3-perm-kpi">
          <div class="a3-perm-kpi-label">${isEn ? 'Natural Gas Pre-Const Rate' : '气电审批卡滞率 (P+L)'}</div>
          <div class="a3-perm-kpi-val ${(sc.gasPreConstPct || 0) >= 65 ? 'warn' : ''}">${kpi3Val}</div>
          <div class="a3-perm-kpi-sub">${esc(kpi3Sub)}</div>
        </div>
        <div class="a3-perm-kpi">
          <div class="a3-perm-kpi-label">${esc(kpi4Label)}</div>
          <div class="a3-perm-kpi-val ${kpi4ValCls}">${esc(kpi4Val)}</div>
          <div class="a3-perm-kpi-sub">${esc(kpi4Sub)}</div>
        </div>
      </div>

      <div class="a3-perm-section">
        <div class="sub-label">${isEn ? 'Permitting & Construction Funnel by Power Source (Nameplate GW)' : '分电源审批与施工漏斗（铭牌装机 GW）'}</div>
        <div class="a3-funnel-legend">
          <span><i class="a3-swatch pre"></i>${isEn ? 'Not Started / Pending (P+L)' : '未启动/待批 (P+L)'}</span>
          <span><i class="a3-swatch app"></i>${isEn ? 'Approved, Not Started (T)' : '已批未建 (T)'}</span>
          <span><i class="a3-swatch con"></i>${isEn ? 'Under Const / Testing (U+V+TS)' : '在建/调试 (U+V+TS)'}</span>
        </div>
        <div class="a3-funnel-rows" data-a3-perm-funnel>${funnelRows}</div>
        ${lStuckNote ? `<div class="a3-funnel-note">${esc(lStuckNote)}</div>` : ''}
      </div>

      ${tableHtml}

      <div class="a3-perm-takeaway ${esc(regime.code || 'mixed')}" data-a3-perm-takeaway>
        <div class="a3-perm-takeaway-head">
          <span class="a3-perm-takeaway-title">${isEn ? 'Buy-Side Directional Read' : '买方方向解读'}</span>
          <span class="badge ${esc(regime.tone || 'watch')}">${esc(isEn ? (regime.labelEn || '') : (regime.labelZh || ''))}</span>
        </div>
        <div class="a3-perm-takeaway-list">${takeawayRows}</div>
      </div>

      <div class="a3-perm-foot">
        ${isEn
          ? `Methodology: EIA-860M matches generators by (Plant ID, Generator ID) across ${perm.prior1yMonth860m || 'prior year'} → ${perm.asOfMonth860m || 'latest'} without double-counting speculative interconnection queues; EIA-861M uses trailing 12M YoY (${perm.trailingWindow861m || ''}) to remove weather seasonality. Planned capacity includes non-DC demand and serves as a regional power constraint proxy.`
          : `口径：EIA-860M 按电厂与机组编号跨月匹配（${perm.prior1yMonth860m || '去年同期'} → ${perm.asOfMonth860m || '最新'}）计算真实延期与取消，不加总重复申报队列；EIA-861M 取 12 个月滚动同比（${perm.trailingWindow861m || ''}）剔除季节天气波动；规划装机含非数据中心用电需求，作区域供电约束代理。`}
      </div>
    `;

    const scopeEl = container.querySelector('#a3-perm-scope-toggle');
    if (scopeEl) {
      scopeEl.querySelectorAll('button[data-perm-scope]').forEach(btn => {
        btn.addEventListener('click', () => {
          const next = btn.getAttribute('data-perm-scope');
          if (!next || next === STATE.a3PermScope) return;
          STATE.a3PermScope = next;
          renderA3PermittingPanel(container, perm);
          if (isEnLang()) applyI18n(container);
        });
      });
    }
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
            ${s.falsificationTrigger ? `<div class="v5-falsif-line"><strong>${isEn ? 'Flip Watch:' : '转向观察点：'}</strong>${esc(isEn ? (s.falsificationTriggerEn || s.falsificationTrigger) : s.falsificationTrigger)}</div>` : ''}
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
    const isEn = isEnLang();
    const b = STORE.lineB || {};
    const b1 = b.b1PricingDesk || {};
    const cardsMap = b1.cards || {};
    const order = b1.cardOrder || ['H100', 'H200', 'B200', 'B300', 'A100'];
    const modeApplicable = STATE.b1View === 'trend' || (STATE.b1View === 'compare' && STATE.b1CompareSub === 'prices');
    const effectiveLadderMode = modeApplicable ? STATE.b1Mode : 'on-demand';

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
        const showPrice = effectiveLadderMode === 'spot'
          ? (spot.insufficientSample ? '样本不足' : fmt(spot.median, 2, '$', '/h'))
          : fmt(c.median, 2, '$', '/h');
        const t2Badge = effectiveLadderMode === 'spot'
          ? `<span class="badge ${spot.insufficientSample ? 'watch' : 'observing'}">配对${spot.matchedProviderCount || 0}家</span>`
          : (c.usedTier2Backup ? '<span class="badge watch">含Tier-2补位</span>' : `<span class="badge observing">${c.providerCount || 0}家</span>`);
        const metaRow1 = effectiveLadderMode === 'spot'
          ? (spot.insufficientSample ? '同商配对 <3家' : `较按需 ${fmtSigned(spot.discount7dMedianPct, 1)}`)
          : `vs巨头 ${hsDisc != null ? fmtSigned(hsDisc, 1) : '—'}`;
        const metaRow2 = effectiveLadderMode === 'spot'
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

    const card = cardsMap[STATE.b1Gpu] || cardsMap.B200 || cardsMap.H100;
    const subEl = document.getElementById('b1-subcontrols');
    const panelEl = document.getElementById('b1-panel');
    const modeTabsEl = document.getElementById('b1-mode-tabs');
    const histWrapEl = document.getElementById('b1-hist-anchor-wrap');
    if (modeTabsEl) {
      modeTabsEl.style.display = modeApplicable ? '' : 'none';
    }
    if (histWrapEl) {
      histWrapEl.style.display = (STATE.b1View === 'trend' && STATE.b1Mode === 'on-demand') ? '' : 'none';
    }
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
          yTitle: `纵轴：${card.gpu} 竞价 Spot 时租中位价 ($/GPU·小时)`,
          meta: { freq: '日频', kind: '实测' },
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
          yTitle: `纵轴：${card.gpu} 按需时租单价 ($/GPU·小时)`,
          meta: { freq: '日频 · P25–P75', kind: '实测' },
          prefix: '$', suffix: '/hr', decimals: 2, bridgeGaps: !STATE.b1ShowHistory, events: chartEvents,
        });
      }
    } else if (STATE.b1View === 'compare') {
      const isSpotCmp = STATE.b1Mode === 'spot';
      if (subEl) {
        subEl.innerHTML = `
          <div class="seg-group" id="b1-compare-sub">
            <button type="button" data-sub="prices" class="${STATE.b1CompareSub === 'prices' ? 'active' : ''}">${isSpotCmp ? '5卡竞价 Spot 对比 ($/hr)' : '5卡按需租金对比 ($/hr)'}</button>
            <button type="button" data-sub="premium" class="${STATE.b1CompareSub === 'premium' ? 'active' : ''}">代际溢价 (vs H100)</button>
          </div>
          <span class="chip">${isSpotCmp ? '同图对比 5 卡竞价 Spot 中位价（当前选中卡加粗）' : '同时对比 H100 / H200 / B200 / B300 / A100（含 B300/H100 溢价）'}</span>
        `;
      }
      panelEl.innerHTML = `<div id="b1-compare-chart" class="chart compact"></div>`;
      const chartEl = document.getElementById('b1-compare-chart');
      if (STATE.b1CompareSub === 'prices') {
        const series = order.map((g, i) => {
          const rawRows = isSpotCmp
            ? filterByWindow(((cardsMap[g] && cardsMap[g].spot && cardsMap[g].spot.series) || []), 'date').filter(r => r.spotMedian != null)
            : filterByWindow((cardsMap[g] && cardsMap[g].series) || [], 'date');
          return {
            name: isSpotCmp ? `${g} Spot` : g,
            endLabel: g,
            color: GPU_COLORS[g] || C.PALETTE[i % C.PALETTE.length],
            width: g === STATE.b1Gpu ? 2.8 : 1.7,
            points: rawRows.map(r => isSpotCmp
              ? ({ date: r.date, value: r.spotMedian, extra: `(n=${r.matchedCount})` })
              : ({ date: r.date, value: r.value, extra: `(${r.providerCount}家)` })
            ),
          };
        }).filter(s => s.points.length);
        C.renderLineChart(chartEl, {
          series,
          yTitle: isSpotCmp ? '纵轴：5卡竞价 Spot 中位价 ($/GPU·小时)' : '纵轴：5卡 Tier-1 按需中位价 ($/GPU·小时)',
          meta: { freq: '日频', kind: '实测' },
          endLabels: true, prefix: '$', suffix: '/hr', decimals: 2, bridgeGaps: true, events: activeEvents(),
        });
      } else {
        const h100Map = new Map(filterByWindow((cardsMap.H100 && cardsMap.H100.series) || [], 'date').map(r => [r.date, r.value]));
        const premDefs = [
          { gpu: 'B300', label: 'B300 / H100', color: GPU_COLORS.B300 },
          { gpu: 'B200', label: 'B200 / H100', color: GPU_COLORS.B200 },
          { gpu: 'H200', label: 'H200 / H100', color: GPU_COLORS.H200 },
        ];
        const premSeries = premDefs.map(d => {
          const pts = filterByWindow((cardsMap[d.gpu] && cardsMap[d.gpu].series) || [], 'date')
            .map(r => {
              const base = h100Map.get(r.date);
              return (base && base > 0 && r.value != null) ? { date: r.date, value: r.value / base } : null;
            })
            .filter(Boolean);
          return {
            name: d.label,
            endLabel: d.label.replace(/\s+/g, ''),
            color: d.color,
            width: d.gpu === STATE.b1Gpu ? 2.6 : 1.9,
            points: pts,
          };
        }).filter(s => s.points.length);
        C.renderLineChart(chartEl, {
          series: premSeries,
          yTitle: '纵轴：相对 H100 按需租金倍数 (×)',
          meta: { freq: '日频 · Tier-1中位', kind: '实测' },
          refLines: [{ value: 1, label: '1.0× (与H100持平)', color: '#78716c', includeInDomain: false }],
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
        <div class="note-muted">${isEn
          ? 'Payback Assumptions: Unlevered all-cash basis; hosting power/O&M allocated at $0.50–$0.75/hr across high-density air/liquid-cooled racks; 36-month economic red line reflects ~3-year flagship GPU generation & residual value cycle. Including typical 10%–14% neocloud debt financing extends levered payback by ~5–9 months.'
          : '回本假设：无杠杆全额现金口径；机房电费与运维按主流高功率液冷/风冷机柜均摊 $0.50–$0.75/hr；36 个月经济红线对应旗舰 GPU 约 3 年代际换代与残值衰减周期；若计入算力云常见 10%–14% 债务融资利息，实际杠杆回本周期需再拉长约 5–9 个月。'}</div>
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
      const spotOrder = ['B200', 'B300', 'H200', 'H100', 'A100'].filter(g => cardsMap[g]);
      const spotChips = spotOrder.map(g => {
        const sp = (cardsMap[g] && cardsMap[g].spot) || {};
        const activeCls = g === card.gpu ? 'accent' : '';
        return sp.insufficientSample
          ? `<span class="chip ${activeCls}">${g} 样本不足</span>`
          : `<span class="chip ${activeCls}">${g} ${fmtSigned(sp.discount7dMedianPct, 1)} (n=${sp.matchedProviderCount || 0})</span>`;
      });
      if (subEl) {
        subEl.innerHTML = [
          `<div class="seg-group" id="b1-spot-sub">
            <button type="button" data-spot-view="all" class="${STATE.b1SpotView === 'all' ? 'active' : ''}">5卡折价同图对比</button>
            <button type="button" data-spot-view="single" class="${STATE.b1SpotView === 'single' ? 'active' : ''}">单卡明细 (${esc(card.gpu)})</button>
          </div>`,
          ...spotChips,
        ].join('');
        subEl.querySelectorAll('button[data-spot-view]').forEach(btn => {
          btn.addEventListener('click', () => {
            STATE.b1SpotView = btn.getAttribute('data-spot-view') || 'all';
            renderB1Desk();
            if (isEnLang()) applyI18n(document.getElementById('section-b1'));
          });
        });
      }

      const pairs = spot.matchedPairs || [];
      const rightTableHtml = spot.insufficientSample
        ? `<div class="chart-empty" style="height:175px">${esc(card.gpu)} 当前同商配对 Spot 样本仅 n=${spot.matchedProviderCount || 0}（低于 n≥3 门槛）。</div>`
        : `
          <div class="table-wrap offers-table-sm">
            <table>
              <thead><tr><th>云商</th><th class="num">Spot</th><th class="num">按需</th><th class="num">折价%</th></tr></thead>
              <tbody>
                ${pairs.map(p => `
                  <tr>
                    <td><strong>${esc(formatProviderName(p.display || p.provider))}</strong></td>
                    <td class="num">${fmt(p.spot, 2, '$')}</td>
                    <td class="num">${fmt(p.onDemand, 2, '$')}</td>
                    <td class="num neg">${fmtSigned(p.discountPct, 1)}</td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        `;

      panelEl.innerHTML = `
        <div class="b1-split">
          <div>
            <div class="sub-label">${STATE.b1SpotView === 'all'
              ? `全卡型同商配对 Spot 7D 滚动折价对比（当前高亮：${esc(card.gpu)} · 点上方卡片切换右侧明细）`
              : `${esc(card.gpu)} 同商配对 Spot 7D 滚动折价走势 (%)`}</div>
            <div id="b1-spot-chart" class="chart compact"></div>
          </div>
          <div>
            <div class="sub-label">当前选中：${esc(card.gpu)} 同商配对明细 (${esc(spot.asOf || '')} · n=${spot.matchedProviderCount || 0})</div>
            ${rightTableHtml}
          </div>
        </div>
      `;

      const chartEl = document.getElementById('b1-spot-chart');
      if (STATE.b1SpotView === 'all') {
        const multiSeries = spotOrder.map(g => {
          const sp = (cardsMap[g] && cardsMap[g].spot) || {};
          const pts = filterByWindow(sp.series || [], 'date')
            .filter(r => !r.insufficientSample && r.discount7dMedianPct != null)
            .map(r => ({ date: r.date, value: r.discount7dMedianPct, extra: `(n=${r.matchedCount})` }));
          return {
            name: `${g} Spot折价`,
            endLabel: g,
            color: GPU_COLORS[g] || '#16425b',
            width: g === card.gpu ? 2.8 : 1.6,
            dashed: g === 'A100',
            points: pts,
          };
        }).filter(s => s.points.length >= 2);
        C.renderLineChart(chartEl, {
          series: multiSeries,
          yTitle: '纵轴：同商配对 Spot 较按需折价 (%) · 越负折价越深',
          meta: { freq: '日频 · 7D中位 · 门槛n≥3', kind: '实测' },
          endLabels: true,
          suffix: '%', decimals: 1, zeroLine: true, bridgeGaps: true,
        });
      } else if (!spot.insufficientSample) {
        const sRows = filterByWindow(spot.series || [], 'date').filter(r => !r.insufficientSample && r.discount7dMedianPct != null);
        C.renderLineChart(chartEl, {
          series: [{
            name: `${card.gpu} Spot 7D 滚动折价%`,
            endLabel: card.gpu,
            color: GPU_COLORS[card.gpu] || '#b85d19',
            width: 2.4,
            points: sRows.map(r => ({ date: r.date, value: r.discount7dMedianPct, extra: `(n=${r.matchedCount})` })),
          }],
          yTitle: `纵轴：${card.gpu} Spot 较按需折价 (%) · 越负折价越深`,
          meta: { freq: '日频 · 7D中位', kind: '实测' },
          endLabels: true,
          suffix: '%', decimals: 1, zeroLine: true, bridgeGaps: true,
        });
      } else {
        chartEl.innerHTML = `<div class="chart-empty" style="height:175px">${esc(card.gpu)} 暂无满足 n≥3 门槛的连续折价曲线。</div>`;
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
            { name: `${STATE.b2Gpu} 公开挂牌 (头部云)`, endLabel: isEnLang() ? 'Public List' : '公开挂牌', color: '#16425b', width: 2.3, points: rows.filter(r => r.tier1Base100 != null).map(r => ({ date: r.date, value: r.tier1Base100, extra: r.locfCount != null ? `(沿用:${r.locfCount})` : '' })) },
            { name: 'Ornn 实成交指数', endLabel: isEnLang() ? 'Ornn Deal' : 'Ornn实成交', color: '#155e63', width: 2.2, points: ornnPts.map(r => ({ date: r.date, value: r.ornnBase100 })) },
            { name: 'SemiAnalysis 综合价', endLabel: isEnLang() ? 'Composite' : '综合价', color: '#b85d19', dashed: true, points: rows.filter(r => r.semiBase100 != null).map(r => ({ date: r.date, value: r.semiBase100 })) },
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
            { name: `${STATE.b2Gpu} 公开挂牌 ($/hr)`, endLabel: isEnLang() ? 'Public List' : '公开挂牌', color: '#16425b', width: 2.3, points: rows.filter(r => r.tier1UsdHr != null).map(r => ({ date: r.date, value: r.tier1UsdHr, extra: r.locfCount != null ? `(沿用:${r.locfCount})` : '' })) },
            { name: 'Ornn 实成交 ($/hr)', endLabel: isEnLang() ? 'Ornn Deal' : 'Ornn实成交', color: '#155e63', width: 2.2, points: ornnPts.map(r => ({ date: r.date, value: r.ornnUsdHr })) },
            { name: 'SemiAnalysis 综合价 ($/hr)', endLabel: isEnLang() ? 'Composite' : '综合价', color: '#b85d19', dashed: true, points: rows.filter(r => r.semiUsdHr != null).map(r => ({ date: r.date, value: r.semiUsdHr })) },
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
      const rawOverlay = (ts.liveTier1Overlay || []).map(r => ({ date: r.date, value: r.value }));
      // Downsample daily overlay to ~biweekly cadence + latest point so 2023-2026 x-axis ticks stay evenly spaced (no date crowding)
      const overlay = [];
      let lastOverlayMs = -Infinity;
      for (let i = 0; i < rawOverlay.length; i++) {
        const pt = rawOverlay[i];
        const ms = parseFlexibleDateMs(pt.date);
        const isLast = i === rawOverlay.length - 1;
        if (i === 0 || isLast || (Number.isFinite(ms) && (ms - lastOverlayMs) >= 14 * 86400000)) {
          overlay.push(pt);
          if (Number.isFinite(ms)) lastOverlayMs = ms;
        }
      }
      C.renderRangeBandChart(chartEl, {
        rows: ts.contractBand || [],
        label: 'H100 1年合约调查区间 (SemiAnalysis 2023–2026)',
        extraSeries: overlay.length ? [{ name: '头部云 H100 实时按需中位', endLabel: 'H100按需', color: GPU_COLORS.H100, width: 2.2, points: overlay }] : [],
        yTitle: '纵轴：H100 时租单价 ($/GPU·小时)',
        meta: { freq: '长周期 · 2023–2026', kind: '实测' },
        endLabels: true,
        events: [],
      });
      if (noteEl) {
        noteEl.textContent = '长周期调查带不受顶部时间窗口截断；比值 >1.0 倍（近贵远便宜）代表按需现货贵于 1 年期长约。';
      }
    }

    // Keep Term Structure Counter-Check strictly inside Tab 2 ('term') to avoid cross-GPU clutter on Tab 1 ('basis')
    const tsSlot = document.getElementById('b2-term-structure-slot');
    if (STATE.b2View === 'term') {
      if (tsSlot) tsSlot.hidden = false;
      renderB2TermStructureStrip(
        b2.termStructureCheck || (STORE.summary && STORE.summary.dualHorizon && STORE.summary.dualHorizon.forwardCurveCounterCheck) || null
      );
    } else if (tsSlot) {
      tsSlot.hidden = true;
    }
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
      const spotStr = `$${Number(item.spotTier1UsdHr).toFixed(2)}`;
      const resStr = `$${Number(item.reservedMedianUsdHr).toFixed(2)}`;
      const premLbl = item.backwardationPct != null
        ? (Number(item.backwardationPct) >= 0
            ? (isEn ? `spot premium ${fmtSigned(item.backwardationPct, 1)}` : `现货溢价 ${fmtSigned(item.backwardationPct, 1)}`)
            : (isEn ? `spot discount ${fmtSigned(item.backwardationPct, 1)}` : `现货折价 ${fmtSigned(item.backwardationPct, 1)}`))
        : '';
      return `<span class="v5-ts-gpu pass"><strong>${esc(g)}</strong> ${isEn ? `Spot ${spotStr} vs 1Y Res. ${resStr}` : `现货 ${spotStr} vs 长约 ${resStr}`}${premLbl ? (isEn ? ` (${premLbl})` : `（${premLbl}）`) : ''}</span>`;
    }).join('');

    slot.innerHTML = `
      <div class="v5-ts-box tone-${esc(tone)}">
        <div class="v5-ts-head">
          <span class="v5-ts-title">${isEn ? 'GPU Term Structure Cross-Check (Spot vs. 1Y Forward)' : 'GPU 期限结构交叉校验（现货 vs 1 年期长约）'} ${evTierBadgeHtml('partial', isEn)}</span>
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
    const subEl = document.getElementById('b3-subcontrols');
    const bodyEl = document.getElementById('b3-body');
    const chartEl = document.getElementById('b3-chart');
    const noteEl = document.getElementById('b3-note');
    if (!bodyEl || !chartEl) return;

    if (STATE.b3View === 'avail') {
      const av = b3.availability || {};
      const cards = av.cards || [];
      if (subEl) subEl.hidden = true;
      if (pillsEl) {
        pillsEl.innerHTML = [
          `<span class="chip accent">双源正交：Shadeform + United Compute (${esc(av.asOfDate || '')})</span>`,
          `<span class="chip warn">方向：数值越低 = 越紧缺</span>`,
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
            const d7 = c.delta7dPp != null ? Number(c.delta7dPp) : null;
            const d7Pill = d7 != null
              ? `<span class="badge ${d7 <= -5 ? 'diverge' : (d7 >= 5 ? 'confirmed' : 'observing')}" title="较 ${esc(c.prior7dDate || '7天前')} 变动">7D ${fmtSigned(d7, 1, '个百分点')}</span>`
              : '';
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
                    ${d7Pill}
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
      if (subEl) subEl.hidden = true;
      if (pillsEl) {
        pillsEl.innerHTML = [
          `<span class="chip warn">方向：数值越高 = 越缺货（有货最低价相对挂牌最低价溢价）</span>`,
          ...['B200', 'H200', 'H100'].filter(g => lat[g]).map(g =>
            `<span class="chip">${g} 溢价 ${lat[g].listedAvailableGapPct != null ? lat[g].listedAvailableGapPct.toFixed(1) : '—'}%</span>`
          ),
        ].join('');
      }
      bodyEl.hidden = true;
      chartEl.hidden = false;
      const rows = (gg.series || []).filter(r => !gg.startDate || r.date >= gg.startDate);
      C.renderLineChart(chartEl, {
        series: ['B200', 'H200', 'H100'].map((g, i) => ({
          name: `${g} 缺货溢价率%`,
          endLabel: g,
          color: GPU_COLORS[g] || C.PALETTE[i],
          width: g === 'B200' ? 2.4 : 1.9,
          points: rows.filter(r => r.gpu === g || r.series === g).map(r => ({ date: r.date, value: r.listedAvailableGapPct != null ? r.listedAvailableGapPct : r.value })),
        })),
        yTitle: '纵轴：有货最低价较挂牌最低价溢价 (%) · 越高越缺货',
        meta: { freq: '日频 · GrabGPU', kind: '实测' },
        endLabels: true,
        suffix: '%', decimals: 1, bridgeGaps: true,
      });
      if (noteEl) noteEl.textContent = gg.note || '仅展示 GrabGPU 2026-11-20 起真实观测，不混入双源可用率。';
    } else {
      const ob = b3.orderbook || {};
      const lat = ob.latestByGpu || {};
      const gpus = ['B200', 'H100', 'H200', 'A100', 'B300'];
      const isGpusMetric = STATE.b3ObMetric === 'gpus';
      if (pillsEl) {
        pillsEl.innerHTML = [
          `<span class="chip accent">方向：数值越高 = 可租盘口越深</span>`,
          ...gpus.filter(g => lat[g]).map(g =>
            `<span class="chip">${g}: ${isGpusMetric ? `${Number(lat[g].gpuCountTotal || 0).toLocaleString()}卡` : `${lat[g].offerCount}单`} (${isGpusMetric ? `${lat[g].offerCount}单` : `${Number(lat[g].gpuCountTotal || 0).toLocaleString()}卡`})</span>`
          ),
        ].join('');
      }
      if (subEl) {
        subEl.hidden = false;
        subEl.innerHTML = `
          <div class="seg-group" id="b3-ob-metric">
            <button type="button" data-ob-metric="offers" class="${!isGpusMetric ? 'active' : ''}">挂单条数 (单)</button>
            <button type="button" data-ob-metric="gpus" class="${isGpusMetric ? 'active' : ''}">在售总卡数 (张)</button>
          </div>
          <div class="seg-group" id="b3-ob-range">
            <button type="button" data-ob-hist="continuous" class="${!STATE.b3ObFullHist ? 'active' : ''}">11-20 起连续观测</button>
            <button type="button" data-ob-hist="full" class="${STATE.b3ObFullHist ? 'active' : ''}">全历史 (含11月停采空窗)</button>
          </div>
        `;
        subEl.querySelectorAll('button[data-ob-metric]').forEach(btn => {
          btn.addEventListener('click', () => {
            STATE.b3ObMetric = btn.getAttribute('data-ob-metric') || 'offers';
            renderB3Availability();
            if (isEnLang()) applyI18n(document.getElementById('section-b3'));
          });
        });
        subEl.querySelectorAll('button[data-ob-hist]').forEach(btn => {
          btn.addEventListener('click', () => {
            STATE.b3ObFullHist = btn.getAttribute('data-ob-hist') === 'full';
            renderB3Availability();
            if (isEnLang()) applyI18n(document.getElementById('section-b3'));
          });
        });
      }
      bodyEl.hidden = true;
      chartEl.hidden = false;
      let rows = filterByWindow(ob.byGpuSeries || [], 'date');
      if (!STATE.b3ObFullHist) {
        rows = rows.filter(r => r.date >= '2026-11-20');
      }
      const gapEvent = STATE.b3ObFullHist
        ? [{ date: '2026-11-01', label: '11/1–11/19 停采空窗(盘口不可回溯)', color: '#8b2635' }]
        : [];
      C.renderLineChart(chartEl, {
        series: gpus.map((g, i) => ({
          name: isGpusMetric ? `${g} 在售卡数` : `${g} 挂单数`,
          endLabel: g,
          color: GPU_COLORS[g] || C.PALETTE[i],
          width: (g === 'B200' || g === 'H100') ? 2.3 : 1.6,
          points: rows.filter(r => r.gpu === g).map(r => ({
            date: r.date,
            value: isGpusMetric ? r.gpuCountTotal : r.offerCount,
            extra: isGpusMetric ? `(${r.offerCount}单)` : `(${Number(r.gpuCountTotal || 0).toLocaleString()}卡)`,
          })),
        })).filter(s => s.points.length),
        yTitle: isGpusMetric ? '纵轴：GPUPerHour 实时在售总卡数 (张)' : '纵轴：GPUPerHour 有效挂单条数 (单 · 门槛≥15)',
        meta: { freq: '日频 · GPUPerHour', kind: '实测' },
        endLabels: true,
        suffix: isGpusMetric ? '卡' : '单',
        decimals: 0,
        bridgeGaps: !STATE.b3ObFullHist,
        events: gapEvent,
      });
      if (noteEl) {
        noteEl.textContent = STATE.b3ObFullHist
          ? `订单簿为实时盘口快照，2026-11-01 至 11-19 定时任务停摆形成不可回溯空窗（非市场归零）；已过滤低样本噪声源（offerCount < ${ob.minOfferGate || 15}）。`
          : `默认聚焦 2026-11-20 以来连续无断层观测（可点上方切回全历史）；同一批挂单的“条数”与“总卡数”差异显著（如 B200 多为大集群挂单，总卡数远高于 H200）。`;
      }
    }
  }

  function renderB4B5Hyperscaler() {
    const b = STORE.lineB || {};
    const b4 = b.b4b5Hyperscaler || {};

    // B4a: Guidance Chips + Quarterly CAPEX (capped at latest complete 5-company quarter; early prints shown as badge)
    const isEnB4 = isEnLang();
    const qRows = b4.quarterly || [];
    const cos = ['Microsoft', 'Amazon', 'Alphabet', 'Meta', 'Oracle'];
    const lookup = new Map(qRows.map(r => [`${r.group}|${r.series}`, r.value]));
    const allGroupsSorted = Array.from(new Set(qRows.map(r => r.group))).sort();
    const completeGroups = allGroupsSorted.filter(g => cos.every(co => lookup.get(`${g}|${co}`) != null));
    const latestCompleteQ = completeGroups.length ? completeGroups[completeGroups.length - 1] : '';
    const earlyPartialGroups = latestCompleteQ
      ? allGroupsSorted.filter(g => g > latestCompleteQ)
      : [];
    const earlyBadges = [];
    earlyPartialGroups.forEach(pg => {
      const reported = cos
        .map(co => ({ co, val: lookup.get(`${pg}|${co}`) }))
        .filter(x => x.val != null);
      if (reported.length && reported.length < cos.length) {
        const repTxt = reported.map(x => `${x.co} $${Number(x.val).toFixed(1)}B`).join(' · ');
        earlyBadges.push(`<span class="chip warn" data-tip="${esc(isEnB4
          ? `Excluded from stacked bars to prevent an artificial QoQ drop before the remaining ${cos.length - reported.length} companies report.`
          : `其余 ${cos.length - reported.length} 家巨头尚未披露 ${pg}，为避免堆叠柱图出现虚假断崖，柱图截止于全员完整季 ${latestCompleteQ}。`)}">${isEnB4
            ? `Early ${pg}: ${esc(repTxt)} (bars capped at ${latestCompleteQ})`
            : `${pg} 早报：${esc(repTxt)}（柱图截至 ${latestCompleteQ}）`}</span>`);
      }
    });

    const chipsEl = document.getElementById('guidance-chips');
    if (chipsEl) {
      const guidHtml = (b4.guidance || []).map(g => {
        const up = g.prevLow != null && g.low != null && g.low > g.prevLow;
        const dn = g.prevLow != null && g.low != null && g.low < g.prevLow;
        const cls = up ? 'up' : (dn ? 'down' : '');
        const arrow = up ? '↑' : (dn ? '↓' : '·');
        const rng = g.low === g.high ? `$${g.low}B` : `$${g.low}–${g.high}B`;
        const leaseTag = g.includesLeases ? ' · 含租赁' : '';
        return `<span class="chip ${cls}">${esc(g.company)} ${esc(g.fiscalYear || '')} ${arrow} ${rng}${leaseTag}</span>`;
      }).join('');
      chipsEl.innerHTML = guidHtml + earlyBadges.join('');
    }

    const capChart = document.getElementById('capex-quarterly-chart');
    if (capChart) {
      const groups = (completeGroups.length ? completeGroups : allGroupsSorted).slice(-10);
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
    const orclCbOuter = document.getElementById('b4b-include-orcl');
    const orclWrapOuter = orclCbOuter && orclCbOuter.closest('label');
    if (orclWrapOuter) orclWrapOuter.hidden = isDaCliff;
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
      const isEnB4b = isEnLang();
      const coShort = isEnB4b
        ? { Microsoft: 'Microsoft', Amazon: 'Amazon', Alphabet: 'Alphabet', Meta: 'Meta', Oracle: 'Oracle' }
        : { Microsoft: '微软', Amazon: '亚马逊', Alphabet: '谷歌', Meta: 'Meta', Oracle: '甲骨文' };

      const series = [];
      if (singleQAggPts.length) {
        series.push({
          name: aggName,
          endLabel: isEnB4b ? (STATE.b4bIncludeOrcl ? 'Big-5' : 'Big-4') : (STATE.b4bIncludeOrcl ? '五大汇总' : '四大汇总'),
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
      const cadenceLbl = c => isEnB4
        ? (c === 'quarterly' ? '10-Q' : (c === '10-K annual' ? '10-K' : c))
        : (c === 'quarterly' ? '季报' : (c === '10-K annual' ? '年报' : c));
      const rows = (b4.scorecardRows || []).map(r => {
        const lease = r.leaseExposure || {};
        const leaseVal = lease.headlineValueUsdB != null ? `$${lease.headlineValueUsdB.toFixed(1)}B` : '—';
        const cadence = lease.cadence ? `<span class="badge observing">${esc(cadenceLbl(lease.cadence))}</span>` : '';
        const lifeBadge = r.serverLifeChangeFlag
          ? ` <span class="badge watch" title="${isEnB4 ? 'Server useful-life estimate revised' : '已调整服务器折旧年限'}">${isEnB4 ? 'Life Revised' : '折旧年限变更'}</span>`
          : '';
        const daBp = r.daToRevYoyBp != null ? ` (${fmtSigned(r.daToRevYoyBp, 0, 'bp')})` : '';
        const rawParts = [];
        if (r.cloudAiNote) rawParts.push(r.cloudAiNote);
        if (r.rpoNote) rawParts.push(isEnB4 ? `RPO: ${r.rpoNote}` : `在手订单: ${r.rpoNote}`);
        const fallbackTxt = rawParts.length
          ? rawParts.join(' · ')
          : (r.ticker === 'META'
              ? (isEnB4 ? 'Non-public cloud (AI ads monetization; no cloud RPO)' : '非公有云（AI 广告变现，无云端待履约订单）')
              : '—');
        const monDisplay = isEnB4
          ? (r.cloudReadEn || fallbackTxt)
          : (r.cloudReadZh || fallbackTxt);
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
    const rawByCo = activeLife.byCompany
      || (pathObj.byCompanyByLife && pathObj.byCompanyByLife[lifeKey])
      || pathObj.byCompany
      || (dc.byCompanyByPath && dc.byCompanyByPath[pathKey])
      || dc.byCompany
      || [];
    const byCo = rawByCo.filter(c => grpKey === 'big5' || c.ticker !== 'ORCL');
    const missing = dc.missingInputCells || [];
    const resolveCoFy28 = co => {
      if (co.fy28UsdB != null) return co.fy28UsdB;
      if (co.fy28DaUsdB != null) return co.fy28DaUsdB;
      if (co.fy28DaByPathAndLifeUsdB && co.fy28DaByPathAndLifeUsdB[pathKey] && co.fy28DaByPathAndLifeUsdB[pathKey][lifeKey] != null) {
        return co.fy28DaByPathAndLifeUsdB[pathKey][lifeKey];
      }
      if (co.byPath && co.byPath[pathKey] && co.byPath[pathKey][lifeKey] != null) {
        return co.byPath[pathKey][lifeKey];
      }
      if (co.fy28DaByLifeUsdB && co.fy28DaByLifeUsdB[lifeKey] != null) {
        return co.fy28DaByLifeUsdB[lifeKey];
      }
      return null;
    };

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
                  <td class="num"><strong>${fmt(resolveCoFy28(co), 1, '$', 'B')}</strong></td>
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

  function renderB6Credit() {
    const isEn = isEnLang();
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
      const cccDateShort = ccc.latestDate ? String(ccc.latestDate).slice(5) : '';
      const hyDateShort = hy.latestDate ? String(hy.latestDate).slice(5) : '';
      const cccHyChip = (spreads.cccMinusHyBps != null || spreads.cccMinusHyPctile2y != null)
        ? `<span class="chip" data-tip="${esc(isEn
            ? `Same-day overlapping CCC minus HY OAS spread (CCC as of ${ccc.latestDate || '—'}, HY as of ${hy.latestDate || '—'}).`
            : `按同日重叠样本计算的 CCC−HY 利差（CCC 截至 ${ccc.latestDate || '—'}，HY 截至 ${hy.latestDate || '—'}）。`)}">CCC−HY ${spreads.cccMinusHyBps != null ? Math.round(spreads.cccMinusHyBps) + ' bps' : '—'}${spreads.cccMinusHyPctile2y != null ? ` (${isEn ? '2Y P' : '近2年 '}${Number(spreads.cccMinusHyPctile2y).toFixed(0)}${isEn ? '' : ' 分位'})` : ''}</span>`
        : '';
      chipsEl.innerHTML = [
        ccc.latestPct != null ? `<span class="chip ${ccc.delta90dBps >= 150 ? 'down' : 'accent'}"><abbr class="term" data-tip="低评级 CCC 企业债期权调整利差（OAS），反映高杠杆算力云等边际买家的借债难度">CCC 利差</abbr> ${ccc.latestPct.toFixed(2)}%${cccDateShort ? ` (${cccDateShort})` : ''} · 90D ${bpsStr(ccc.delta90dBps)}</span>` : '',
        hy.latestPct != null ? `<span class="chip ${hy.delta90dBps >= 75 ? 'warn' : ''}"><abbr class="term" data-tip="高收益企业债信用利差（HY OAS）">高收益利差</abbr> ${hy.latestPct.toFixed(2)}%${hyDateShort ? ` (${hyDateShort})` : ''} · 90D ${bpsStr(hy.delta90dBps)}</span>` : '',
        ig.latestPct != null ? `<span class="chip"><abbr class="term" data-tip="投资级企业债信用利差（IG OAS）">投资级利差</abbr> ${ig.latestPct.toFixed(2)}%</span>` : '',
        cccHyChip,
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
      const pairDates = (ccc.latestDate || hy.latestDate)
        ? `CCC 截至 ${ccc.latestDate || '—'} · HY 截至 ${hy.latestDate || '—'}${spreads.cccMinusHyBps != null ? ` · 同日 CCC−HY ${Math.round(spreads.cccMinusHyBps)} bps` : ''}`
        : `截至 ${b6.asOf || '—'}`;
      spreadNote.textContent = `${pairDates}${freqHint} · 口径边界：ICE BofA 为全美信用债市场指数（非 AI 专属个券），用于监测高杠杆边际算力买家的再融资环境是否率先收紧。`;
    }

    // Right pane: Levered Neocloud SEC Debt (Census physical construction moved strictly to A3)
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
    const isEn = isEnLang();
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
      const rows = win.series || [];
      const validRatioRows = rows.filter(r => r.scissorsRatio != null && r.b200OcpiBase100 != null && r.us3GeoMeanBase100 != null);
      const lastRow = validRatioRows.length ? validRatioRows[validRatioRows.length - 1] : null;
      const peakRow = validRatioRows.length
        ? validRatioRows.reduce((best, r) => (r.scissorsRatio > best.scissorsRatio ? r : best), validRatioRows[0])
        : null;
      const fromPeakPct = (peakRow && lastRow && peakRow.scissorsRatio > 0)
        ? ((lastRow.scissorsRatio / peakRow.scissorsRatio) - 1) * 100
        : null;
      const isNarrowing = fromPeakPct != null && fromPeakPct <= -8 && peakRow && lastRow && peakRow.date !== lastRow.date;
      const peakShort = peakRow && peakRow.date ? peakRow.date.slice(5) : '';

      if (dispEl) {
        const gapChip = win.scissorsRatioLatest != null
          ? (isNarrowing
              ? `<span class="chip up">${isEn
                  ? `Scissors ${win.scissorsRatioLatest.toFixed(2)}× · Narrowed ${fmtSigned(fromPeakPct, 0)} vs ${peakShort} Peak (${peakRow.scissorsRatio.toFixed(2)}×)`
                  : `剪刀差 ${win.scissorsRatioLatest.toFixed(2)}倍 · 较${peakShort}峰值 (${peakRow.scissorsRatio.toFixed(2)}倍) 收窄 ${fmtSigned(fromPeakPct, 0)}`}</span>`
              : `<span class="chip warn">${isEn
                  ? `Scissors ${win.scissorsRatioLatest.toFixed(2)}×`
                  : `剪刀差 ${win.scissorsRatioLatest.toFixed(2)}倍`}</span>`)
          : '';
        dispEl.innerHTML = [
          gapChip,
          `<span class="chip accent">${isEn
            ? `B200 ${fmtSigned(win.b200OcpiDeltaPct, 1)} vs US-3 Token ${fmtSigned(win.us3GeoMeanDeltaPct, 1)}`
            : `B200 实成交 ${fmtSigned(win.b200OcpiDeltaPct, 1)} vs 美系三厂 Token ${fmtSigned(win.us3GeoMeanDeltaPct, 1)}`}</span>`,
          `<span class="chip">Google ${fmtSigned(d.googleDeltaPct, 0)} · OpenAI ${fmtSigned(d.openaiDeltaPct, 0)} · Anthropic ${fmtSigned(d.anthropicDeltaPct, 0)}</span>`,
          win.hasUpstreamGap && win.gapNote ? `<span class="chip warn">${esc(win.gapNote)}</span>` : '',
        ].filter(Boolean).join('');
      }

      // Build double-headed vertical gap callouts (peak + latest) so readers instantly see gap level AND narrowing
      const callouts = [];
      if (peakRow && lastRow) {
        const daySpan = Math.abs((Date.parse(lastRow.date) - Date.parse(peakRow.date)) / 86400000);
        if (isNarrowing && daySpan >= 14) {
          callouts.push({
            type: 'vgap',
            date: peakRow.date,
            topValue: peakRow.b200OcpiBase100,
            bottomValue: peakRow.us3GeoMeanBase100,
            text: isEn ? `${peakShort} Peak\n${peakRow.scissorsRatio.toFixed(2)}×` : `${peakShort} 峰值\n${peakRow.scissorsRatio.toFixed(2)}×`,
            color: '#9e2a2b',
            dashed: true,
            opacity: 0.72,
            align: 'right',
            dx: -8,
          });
        }
        callouts.push({
          type: 'vgap',
          date: lastRow.date,
          topValue: lastRow.b200OcpiBase100,
          bottomValue: lastRow.us3GeoMeanBase100,
          text: isNarrowing
            ? (isEn ? `Now ${lastRow.scissorsRatio.toFixed(2)}×\n${fmtSigned(fromPeakPct, 0)} vs peak` : `现 ${lastRow.scissorsRatio.toFixed(2)}×\n较峰值 ${fmtSigned(fromPeakPct, 0)}`)
            : (isEn ? `Gap ${lastRow.scissorsRatio.toFixed(2)}×` : `剪刀差 ${lastRow.scissorsRatio.toFixed(2)}×`),
          color: isNarrowing ? '#155e63' : '#9e2a2b',
          strokeWidth: 1.8,
          align: 'right',
          dx: -10,
        });
      }

      C.renderLineChart(chartEl, {
        series: [
          { name: isEn ? 'B200 Real-Deal Compute (OCPI)' : 'B200 算力实成交（上刃）', endLabel: isEn ? 'B200' : 'B200算力', color: '#16425b', width: 2.5, points: rows.filter(r => r.b200OcpiBase100 != null).map(r => ({ date: r.date, value: r.b200OcpiBase100 })) },
          { name: isEn ? 'US-3 Labs Token Mean (band = min–max)' : '美系三厂 Token 均值（下刃 · 阴影=高低区间）', endLabel: isEn ? 'US-3 Token' : '美系Token', color: '#9e2a2b', width: 2.5, points: rows.filter(r => r.us3GeoMeanBase100 != null).map(r => ({ date: r.date, value: r.us3GeoMeanBase100, low: r.us3MinBase100, high: r.us3MaxBase100 })) },
        ],
        band: rows.filter(r => r.us3MinBase100 != null && r.us3MaxBase100 != null).map(r => ({ date: r.date, low: r.us3MinBase100, high: r.us3MaxBase100 })),
        bandColor: 'rgba(158, 42, 43, 0.09)',
        callouts,
        yTitle: isEn ? 'Y-Axis: Normalized Price Index (Start = 100)' : '纵轴：归一化价格指数 (窗口起点=100)',
        ratioFormula: isEn ? 'Scissors = B200 Real-Deal Index ÷ US-3 Labs Token Mean' : '剪刀差 = B200 实成交指数 ÷ 美系三厂 Token 均值',
        meta: { freq: isEn ? 'Daily · 7D Rolling' : '日频 · 7D滚动', kind: isEn ? 'Measured' : '实测' },
        endLabels: true,
        refLines: [{ value: 100, label: isEn ? 'Start=100' : '起点=100', color: '#6e685c' }],
        breakGapDays: 7,
        decimals: 1,
      });
      if (noteEl) {
        noteEl.textContent = isEn
          ? 'Note: Ornn Token Index reflects blended real-routed API prices across models (affected by routing mix between reasoning & flash models). For DeepSeek & individual lab $/1M prices, switch to the second tab; for H100 vs B200 GPU pricing, see B1/B2.'
          : '注：Ornn Token 指数为美系三厂混合路由实成交价（受高价推理模型与轻量 Flash 占比波动影响）。DeepSeek 及各厂绝对单价见右上角「各厂实成交 ($/百万)」，H100 分代走势见上方 B1/B2。';
      }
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
    const utilLocked = poolMode !== 'elastic';
    if (utilLocked && STATE.c2Util !== 60) {
      STATE.c2Util = 60;
    }
    const utilTabsEl = document.getElementById('c2-util-tabs');
    if (utilTabsEl) {
      utilTabsEl.classList.toggle('is-locked', utilLocked);
      utilTabsEl.querySelectorAll('button[data-util]').forEach(btn => {
        const uVal = Number(btn.getAttribute('data-util'));
        btn.classList.toggle('active', uVal === STATE.c2Util);
        btn.disabled = utilLocked;
        btn.setAttribute('aria-disabled', utilLocked ? 'true' : 'false');
        if (utilLocked) {
          btn.setAttribute('data-locked', 'true');
        } else {
          btn.removeAttribute('data-locked');
        }
        if (utilLocked) {
          btn.setAttribute('data-tip', isEn
            ? 'Locked to 60% standard basis while Fixed-Pool night-idle cost mode is active (switch back to Standard Util to test 30%).'
            : '当前处于固定机房成本口径，常规利用率已锁定为 60%（切回「常规利用率」后可自由切换 30%）。');
        } else {
          btn.removeAttribute('data-tip');
        }
      });
    }
    const rentalTh = document.getElementById('c2-rental-th');
    if (rentalTh) {
      rentalTh.textContent = isEn ? `Rental GM (@${STATE.c2Util}%)` : `租卡毛利 (@${STATE.c2Util}%)`;
    }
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
          const ownRaw = v.shareWeightedOwnedGm60Pct != null ? v.shareWeightedOwnedGm60Pct : v.medianOwnedGm60Pct;
          const rentRaw = v.shareWeightedRentalGm60Pct != null ? v.shareWeightedRentalGm60Pct : v.medianRentalGm60Pct;
          const ownGm = ownRaw != null ? fmtSigned(ownRaw, 1) : '—';
          const rentGm = rentRaw != null ? fmtSigned(rentRaw, 1) : '—';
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
          subHtml: delta != null ? `<div class="v5-cell-sub">${isEn ? 'vs 60% std' : '较60%口径'} ${fmtSigned(delta, 1, isEn ? ' pp' : '个百分点')}</div>` : '',
        };
      }
      if (poolMode === 'reclass') {
        const v = own.fixedPoolRdReclassGmPct;
        const gap = own.cogsRdIllusionGapPp;
        return {
          val: v,
          subHtml: gap != null ? `<div class="v5-cell-sub warn">${isEn ? `Boost +${Number(gap).toFixed(1)} pp` : `多算 +${Number(gap).toFixed(1)}个百分点`} · ${isEn ? 'True' : '真实'} ${fmtSigned(own.fixedPoolFullGmPct, 1)}</div>` : '',
        };
      }
      if (poolMode === 'agentic') {
        const ag = own.agentic_24x7 || {};
        const v = ag.fixedPoolFullGmPct;
        const closed = ag.idleGapClosedPp;
        return {
          val: v,
          subHtml: closed != null ? `<div class="v5-cell-sub pos">${isEn ? `Lift +${Number(closed).toFixed(1)} pp` : `提升 +${Number(closed).toFixed(1)}个百分点`}</div>` : '',
        };
      }
      return { val: own[gmField], subHtml: '' };
    };

    // Family-deduped & traffic-weighted profitability summary (prevents 3 DeepSeek variants from skewing unweighted median)
    const calcMed = arr => {
      const nums = arr.filter(v => v != null && Number.isFinite(Number(v))).map(Number).sort((a, b) => a - b);
      if (!nums.length) return null;
      const mid = Math.floor(nums.length / 2);
      return nums.length % 2 ? nums[mid] : (nums[mid - 1] + nums[mid]) / 2;
    };
    const famMap = new Map();
    const rawRentVals = [];
    let wtRentSum = 0;
    let wtShareSum = 0;
    models.forEach(m => {
      const hw = m.hardware && m.hardware[hwKey];
      const rVal = hw && hw.rental ? hw.rental[gmField] : null;
      if (rVal != null && Number.isFinite(Number(rVal))) {
        rawRentVals.push(Number(rVal));
        const sh = Number(m.sharePct) || 0;
        if (sh > 0) {
          wtRentSum += Number(rVal) * sh;
          wtShareSum += sh;
        }
        const famKey = m.sharedInferencexKey || m.bareSlug || m.name;
        const prev = famMap.get(famKey);
        if (!prev || sh > prev.share) {
          famMap.set(famKey, { share: sh, rent: Number(rVal) });
        }
      }
    });
    const famRentMed = calcMed(Array.from(famMap.values()).map(x => x.rent));
    const wtRentMean = wtShareSum > 0 ? (wtRentSum / wtShareSum) : null;
    const rawRentMed = calcMed(rawRentVals);
    if (vintageStripEl && famMap.size > 0 && famMap.size < rawRentVals.length) {
      const famTip = isEn
        ? `Raw median across ${rawRentVals.length} listed SKUs includes ${rawRentVals.length - famMap.size + 1} DeepSeek V4.1 variants sharing one benchmark; family-deduped median (${famMap.size} distinct model families) and share-weighted average remove triple-counting.`
        : `原始 ${rawRentVals.length} 款中位包含多款同源 DeepSeek V4.1 变体；家族去重（按 ${famMap.size} 个独立模型家族各取主力款）与流量加权均值可消除重复计权偏差。`;
      vintageStripEl.innerHTML += `<span class="chip accent" data-tip="${esc(famTip)}">${isEn
        ? `${hwKey.toUpperCase()} Rent @${STATE.c2Util}%: Family Med ${fmtSigned(famRentMed, 1)} (${famMap.size} fam) · Share-Wt ${fmtSigned(wtRentMean, 1)} · Raw ${fmtSigned(rawRentMed, 1)}`
        : `${hwKey.toUpperCase()} 租卡@${STATE.c2Util}%：家族去重中位 ${fmtSigned(famRentMed, 1)} (${famMap.size}家族) · 流量加权 ${fmtSigned(wtRentMean, 1)} · 原始中位 ${fmtSigned(rawRentMed, 1)}`}</span>`;
    }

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
            ? `<div class="v5-cell-sub">${isEn ? `On-demand @${STATE.c2Util}%` : `按需无闲置 (@${STATE.c2Util}%)`}</div>`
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
      const groups = models.map(m => {
        let base = String(m.name || m.bareSlug || '').replace(/^[^:]+:\s*/, '').trim();
        base = base.replace(/^DeepSeek\s+V4\.1\s+Flash(?:\s+(.+))?$/i, (_, tail) => (tail ? `DS V4.1 · ${tail.trim()}` : 'DS V4.1 Base'));
        if (base.length > 16) base = base.replace(/Instruct|Preview/gi, '').trim();
        return base.length > 16 ? base.slice(0, 16) : base;
      });
      const ownLabel = poolMode === 'fixed'
        ? (isEn ? `${hwKey.toUpperCase()} Owned · Night Idle (36.7%)` : `${hwKey.toUpperCase()} 自建·含夜间空转(36.7%)`)
        : (poolMode === 'reclass'
          ? (isEn ? `${hwKey.toUpperCase()} Owned · Idle to R&D` : `${hwKey.toUpperCase()} 自建·闲卡计入研发`)
          : (poolMode === 'agentic'
            ? (isEn ? `${hwKey.toUpperCase()} Owned · Overnight Agents (60%)` : `${hwKey.toUpperCase()} 自建·夜间跑Agent(60%)`)
            : (isEn ? `${hwKey.toUpperCase()} Owned GM%` : `${hwKey.toUpperCase()} 买卡自建毛利%`)));
      const series = [
        { name: ownLabel, color: '#1b5e3f', values: models.map(m => { const own = m.hardware && m.hardware[hwKey] && m.hardware[hwKey].owned; return own ? pickOwnedVal(own).val : null; }) },
        { name: isEn ? `${hwKey.toUpperCase()} On-Demand Rental GM%` : `${hwKey.toUpperCase()} 按需租卡毛利%`, color: '#b85d19', values: models.map(m => m.hardware && m.hardware[hwKey] && m.hardware[hwKey].rental ? m.hardware[hwKey].rental[gmField] : null) },
      ];
      if (STATE.c2ShowGb300) {
        series.push({
          name: 'GB300 估算自建毛利%',
          color: '#5c4d7d',
          values: models.map(m => { const own = m.hardware && m.hardware.gb300 && m.hardware.gb300.owned; return own ? pickOwnedVal(own).val : null; }),
        });
      }
      const poolYLabel = poolMode === 'elastic'
        ? (isEn ? `${STATE.c2Util}% Standard Util` : `常规 ${STATE.c2Util}% 利用率`)
        : (poolMode === 'fixed'
          ? (isEn ? '36.7% With Night Idle' : '含夜间空转 36.7%')
          : (poolMode === 'reclass'
            ? (isEn ? 'Idle Shifted to R&D' : '闲卡计入研发账面')
            : (isEn ? '60% Overnight Agents' : '夜间跑Agent 60%')));
      C.renderGroupedBarChart(chartEl, {
        groups, series,
        yTitle: isEn ? `Y-Axis: Inference GM (% · ${hwKey.toUpperCase()} · ${poolYLabel})` : `纵轴：推理毛利率 (% · ${hwKey.toUpperCase()} · ${poolYLabel})`,
        ratioFormula: '口径：(API含缓存收入 − 推理算力成本) ÷ API收入',
        meta: { freq: '周榜实测吞吐', kind: '推算' },
        suffix: '%', decimals: 1,
        yMinClamp: -150,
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
    const isEn = isEnLang();
    const c = STORE.lineC || {};
    const c3 = c.c3SpendBarbell || {};
    const lw = c3.latestWeek || {};
    const mom = c.impliedSpendMomentum || {};
    const wf = c.c3DeflationWaterfall || {};
    const wf52 = (wf.windows && wf.windows['52W']) || {};

    const takeawayEl = document.getElementById('c3-headline-takeaway');
    const pillsEl = document.getElementById('c3-pills');
    const subCtrls = document.getElementById('c3-sub-ctrls');
    const barbellBox = document.getElementById('c3-barbell-box');
    const chartEl = document.getElementById('c3-chart');
    const wfSlot = document.getElementById('c3-v5-waterfall-slot');
    const noteEl = document.getElementById('c3-note');
    if (!chartEl) return;

    if (!['corridor', 'barbell', 'waterfall'].includes(STATE.c3View)) STATE.c3View = 'corridor';

    // 1. Tab & window-aware plain-language takeaway (stays synced across Corridor / Barbell / Waterfall 52W/90D/8W)
    const updateC3Takeaway = activeWfSlice => {
      if (!takeawayEl) return;
      const ppUnit = isEn ? 'pp' : ' 个百分点';
      if (STATE.c3View === 'barbell') {
        const tiersB = c3.priceTierBarbell || [];
        const geosB = c3.geoBarbell || [];
        const hiT = tiersB.find(t => t.tier === '>$5') || {};
        const loT = tiersB.find(t => t.tier === '<$1') || {};
        const usG = geosB.find(g => g.region === 'US') || {};
        const hiSpend = hiT.spendSharePct != null ? Number(hiT.spendSharePct).toFixed(1) : '—';
        const hiVol = hiT.volSharePct != null ? Number(hiT.volSharePct).toFixed(1) : '—';
        const loVol = loT.volSharePct != null ? Number(loT.volSharePct).toFixed(1) : '—';
        const usSpend = usG.spendSharePct != null ? Number(usG.spendSharePct).toFixed(1) : '—';
        takeawayEl.innerHTML = isEn
          ? `<strong>Revenue barbell intact:</strong> Flagship <strong>&gt;$5</strong> models represent just ${hiVol}% of volume yet capture <strong>${hiSpend}% of spend</strong> (US models ${usSpend}%), while &lt;$1 low-cost models carry ${loVol}% of traffic.`
          : `<strong>消费哑铃分化显著：</strong><strong>&gt;$5 旗舰模型</strong>仅占 ${hiVol}% 用量却拿走 <strong>${hiSpend}% 消费额</strong>（美国模型占 ${usSpend}%），而 &lt;$1 低价模型承载了 ${loVol}% 流量。`;
        return;
      }
      if (STATE.c3View === 'waterfall') {
        const sl = activeWfSlice || wf52;
        const winLbl = STATE.c3WfWindow === '90D'
          ? (isEn ? '90D' : '近90天')
          : (STATE.c3WfWindow === '8W' ? (isEn ? '8W' : '近8周') : (isEn ? '52W' : '近1年'));
        const wLbl = STATE.c3WfWeight === 'expenditure'
          ? (isEn ? 'spend-weighted' : '消费加权')
          : (STATE.c3WfWeight === 'closed' ? (isEn ? 'closed-only' : '纯闭源') : (isEn ? 'volume-weighted' : '用量加权'));
        const totPct = sl && sl.totalDeltaPct != null ? Number(sl.totalDeltaPct) : null;
        const isUp = totPct != null && totPct >= 0;
        if (isUp) {
          const steps = (sl && sl.steps) || [];
          const hostStep = steps.find(s => s.id === 'open_host_churn');
          const mixStep = steps.find(s => s.id === 'surviving_mix');
          const hostTxt = hostStep && hostStep.deltaUsd != null ? `${Number(hostStep.deltaUsd) < 0 ? '-' : '+'}$${Math.abs(Number(hostStep.deltaUsd)).toFixed(2)}/1M` : '';
          const mixTxt = mixStep && mixStep.deltaUsd != null ? `${Number(mixStep.deltaUsd) >= 0 ? '+' : '-'}$${Math.abs(Number(mixStep.deltaUsd)).toFixed(2)}/1M` : '';
          takeawayEl.innerHTML = isEn
            ? `<strong>${winLbl} ${wLbl} blended price rose ${fmtSigned(totPct, 1)}:</strong> Driven by higher-tier mix rebound (${mixTxt || 'mix shift'}), even as open-weight host competition still trimmed ${hostTxt || 'list rates'}.`
            : `<strong>${winLbl} ${wLbl}均价回升 ${fmtSigned(totPct, 1)}：</strong>主要由高价模型份额回升拉动（存续迁移 ${mixTxt || '上行'}），同期开源托管竞价仍在压低单价（${hostTxt || '微降'}）。`;
        } else {
          const dropPct = totPct != null ? Math.abs(totPct).toFixed(1) : '—';
          const closedStep = ((sl && sl.steps) || []).find(s => s.id === 'closed_list_cut');
          const closedShare = closedStep && closedStep.shareOfDropPct != null ? Number(closedStep.shareOfDropPct).toFixed(1) : '—';
          const mixSteps = ((sl && sl.steps) || []).filter(s => s.id === 'surviving_mix' || s.id === 'gen_turnover');
          const mixShare = mixSteps.length ? mixSteps.reduce((acc, s) => acc + (Number(s.shareOfDropPct) || 0), 0).toFixed(1) : '—';
          takeawayEl.innerHTML = isEn
            ? `<strong>${winLbl} ${wLbl} blended price fell ${dropPct}%:</strong> <strong>${mixShare}% came from open/newer model migration</strong> vs. only ${closedShare}% from closed-source list cuts.`
            : `<strong>${winLbl} ${wLbl}均价下跌 ${dropPct}%：</strong>其中 <strong>${mixShare}% 来自开源与新一代低价模型换代</strong>，闭源官降仅占 ${closedShare}%。`;
        }
        return;
      }
      const chg4w = mom.change4wPct != null ? fmtSigned(mom.change4wPct, 1) : '—';
      const volC = mom.volumeContributionPp != null ? fmtSigned(mom.volumeContributionPp, 1, ppUnit) : '—';
      const pxC = mom.priceContributionPp != null ? fmtSigned(mom.priceContributionPp, 1, ppUnit) : '—';
      const jevonsOk = mom.change4wPct != null && mom.change4wPct > 0;
      if (isEn) {
        takeawayEl.innerHTML = `<strong>${jevonsOk ? 'Volume beats price drops:' : 'Spend cooling:'}</strong> 4W implied spend <strong>${chg4w}</strong> (Top-9 Bennet decomposition: volume ${volC} vs. price ${pxC}); demand expansion continues to outpace unit-price compression.`;
      } else {
        takeawayEl.innerHTML = `<strong>${jevonsOk ? '以量补价跑通：' : '总消费承压：'}</strong>近 4 周估算消费环比 <strong>${chg4w}</strong>（Top-9 价量拆解：用量拉动 ${volC}，价格变动 ${pxC}），需求放量持续盖过单价下行。`;
      }
    };
    updateC3Takeaway(wf52);

    if (STATE.c3View === 'corridor') {
      // Tab 1: Spend & Volume Growth (Jevons Paradox test)
      if (barbellBox) barbellBox.hidden = true;
      if (wfSlot) wfSlot.hidden = true;
      chartEl.hidden = false;
      const ppUnit = isEn ? 'pp' : ' 个百分点';
      if (pillsEl) {
        pillsEl.innerHTML = [
          lw.totalTokensT != null ? `<span class="chip accent">${isEn ? 'Latest Week' : '最新周用量'} <strong>${lw.totalTokensT.toFixed(1)}T</strong> (${isEn ? '4W' : '近4周'} ${fmtSigned(c3.volume4wVsPrior4wPct, 1)})</span>` : '',
          mom.latest4wSpendUsdM != null ? `<span class="chip ${mom.change4wPct >= 0 ? 'up' : 'down'}">${isEn ? '4W Implied Spend' : '近4周估算消费'} <strong>$${Number(mom.latest4wSpendUsdM).toFixed(1)}M</strong> (${fmtSigned(mom.change4wPct, 1)})</span>` : '',
          mom.volumeContributionPp != null ? `<span class="chip up">${isEn ? 'Vol Effect' : '量拉动'} ${fmtSigned(mom.volumeContributionPp, 1, ppUnit)}</span>` : '',
          mom.priceContributionPp != null ? `<span class="chip ${mom.priceContributionPp < 0 ? 'warn' : 'up'}">${isEn ? 'Price Effect' : '价变动'} ${fmtSigned(mom.priceContributionPp, 1, ppUnit)}</span>` : '',
        ].filter(Boolean).join('');
      }
      if (subCtrls) {
        subCtrls.hidden = false;
        subCtrls.innerHTML = `
          <div class="seg-group" id="c3-growth-sub">
            <button type="button" data-growth-sub="spend" class="${STATE.c3GrowthSub !== 'volume' ? 'active' : ''}">${isEn ? 'Weekly Spend Corridor ($M)' : '周估算消费走廊 ($M)'}</button>
            <button type="button" data-growth-sub="volume" class="${STATE.c3GrowthSub === 'volume' ? 'active' : ''}">${isEn ? '52W Total Token Volume (T)' : '52周总 Token 用量 (T)'}</button>
          </div>
        `;
        subCtrls.querySelectorAll('button[data-growth-sub]').forEach(btn => {
          btn.addEventListener('click', () => {
            STATE.c3GrowthSub = btn.getAttribute('data-growth-sub') || 'spend';
            renderC3SpendBarbell();
            if (isEnLang()) applyI18n(document.getElementById('section-c3'));
          });
        });
      }

      const rows = filterByWindow(c3.weeklySpendCorridor || [], 'date');
      if (STATE.c3GrowthSub === 'volume') {
        let c3VolCallout = null;
        if (rows.length >= 4) {
          const startIdx = rows.slice(0, 4).reduce((bestI, r, i, arr) => (r.totalTokensT < arr[bestI].totalTokensT ? i : bestI), 0);
          const startR = rows[startIdx];
          const endR = rows[rows.length - 1];
          const mult = startR && startR.totalTokensT > 0 ? endR.totalTokensT / startR.totalTokensT : 0;
          if (mult >= 2) {
            c3VolCallout = {
              text: isEn
                ? `${startR.totalTokensT.toFixed(1)}T ──↗ ${endR.totalTokensT.toFixed(1)}T (${Math.round(mult)}×)`
                : `${startR.totalTokensT.toFixed(1)}T ──↗ 最新 ${endR.totalTokensT.toFixed(1)}T (暴涨 ${Math.round(mult)}×)`,
              color: '#1b5e3f',
              fromIndex: startIdx,
              toIndex: rows.length - 1,
            };
          }
        }
        C.renderStackedBarChart(chartEl, {
          groups: rows.map(r => r.date),
          series: [
            { name: isEn ? 'Top-9 Named Models (T)' : 'Top-9 具名模型 (T)', color: '#16425b', values: rows.map(r => r.namedTokensT) },
            { name: 'Others (T)', color: '#cdc5b6', values: rows.map(r => Math.max(0, (r.totalTokensT || 0) - (r.namedTokensT || 0))) },
          ],
          yTitle: isEn ? 'Y-Axis: Weekly Token Volume (Trillions)' : '纵轴：全平台周 Token 总用量 (万亿 T)',
          meta: { freq: isEn ? 'Weekly · OpenRouter' : '周频 · OpenRouter', kind: isEn ? 'Measured' : '实测' },
          topCallout: c3VolCallout,
          suffix: 'T', decimals: 1,
        });
        if (noteEl) {
          noteEl.textContent = isEn
            ? `52W OpenRouter total token volume (Top-9 named vs. Others); latest full week (${lw.date || ''}): ${lw.totalTokensT ? lw.totalTokensT.toFixed(1) : '—'}T.`
            : `52 周 OpenRouter 全平台周总 Token 消耗（Top-9 具名 vs Others）；最新完整周（${lw.date || ''}）合计 ${lw.totalTokensT ? lw.totalTokensT.toFixed(1) : '—'}T。`;
        }
      } else {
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
              text: isEn
                ? `Spend ceiling ${mult.toFixed(0)}× ($${firstR.ceiling4to1UsdM.toFixed(1)}M → $${lastR.ceiling4to1UsdM.toFixed(1)}M)`
                : `周消费上限扩张 ${mult.toFixed(0)}× ($${firstR.ceiling4to1UsdM.toFixed(1)}M → $${lastR.ceiling4to1UsdM.toFixed(1)}M)`,
              color: '#16425b',
            });
          }
        }
        const truncWeeks = c3.othersTruncationWeeks || [];
        const shadedRanges = truncWeeks.length >= 2 ? [{
          from: truncWeeks[0],
          to: truncWeeks[truncWeeks.length - 1],
          label: isEn ? 'Top-9 truncation window' : 'Top-9 截断期（统计偏低）',
          color: 'rgba(184, 93, 25, 0.11)',
        }] : [];
        C.renderLineChart(chartEl, {
          series: [
            { name: isEn ? 'Standard Chat Ceiling (4:1, no cache)' : '常规对话上限（4:1 无缓存 · $M/周）', color: '#16425b', width: 2.3, points: rows.map(r => ({ date: r.date, value: r.ceiling4to1UsdM, extra: `(${r.totalTokensT.toFixed(1)}T)` })) },
            { name: isEn ? 'High-Cache Agent Floor (15:1, 75% hit)' : '高缓存 Agent 下限（15:1 命中75% · $M/周）', color: '#155e63', width: 2.0, dashed: true, points: rows.map(r => ({ date: r.date, value: r.floor15to1Cache75UsdM })) },
          ],
          yTitle: isEn ? 'Y-Axis: Top-9 Implied Weekly Spend ($M)' : '纵轴：Top-9 估算周消费额 (百万美元 $M)',
          meta: { freq: isEn ? 'Weekly · OpenRouter Proxy' : '周频 · 公开路由代理', kind: isEn ? 'Estimated' : '推算' },
          band: rows.map(r => ({ date: r.date, low: r.floor15to1Cache75UsdM, high: r.ceiling4to1UsdM })),
          bandColor: 'rgba(22, 66, 91, 0.10)',
          shadedRanges,
          callouts: c3Callouts,
          prefix: '$', suffix: 'M', decimals: 1, events: activeEvents('C'),
        });
        if (noteEl) {
          const chg12ClauseEn = mom.change12wPct != null ? ` (12W spend ${fmtSigned(mom.change12wPct, 1)})` : '';
          const chg12ClauseZh = mom.change12wPct != null ? `（近12周环比 ${fmtSigned(mom.change12wPct, 1)}）` : '';
          const truncNote = truncWeeks.length >= 2
            ? (isEn
                ? ` Shaded band (${truncWeeks[0]}–${truncWeeks[truncWeeks.length - 1]}) marks OpenRouter Top-9 truncation weeks where >$5 models temporarily fell into Others.`
                : ` 浅橙色区间（${truncWeeks[0]}–${truncWeeks[truncWeeks.length - 1]}）为 Top-9 截断周（部分 >$5 模型暂落入 Others，故周消费读数偏低）。`)
            : '';
          noteEl.textContent = lw.floor15to1Cache75UsdM != null
            ? (isEn
                ? `Latest full week (${lw.date}): Top-9 implied spend $${lw.floor15to1Cache75UsdM.toFixed(1)}M–$${lw.ceiling4to1UsdM.toFixed(1)}M/wk${chg12ClauseEn}. Public API router proxy only, not full enterprise AI spend.${truncNote}`
                : `最新完整周（${lw.date}）Top-9 估算消费走廊 $${lw.floor15to1Cache75UsdM.toFixed(1)}M–$${lw.ceiling4to1UsdM.toFixed(1)}M/周${chg12ClauseZh}；仅反映公开 API 路由，不等同于全行业企业级支出。${truncNote}`)
            : '';
        }
      }
    } else if (STATE.c3View === 'barbell') {
      // Tab 2: Who Captures the Revenue? (Volume vs Spend Barbell)
      if (wfSlot) wfSlot.hidden = true;
      const tiers = (c3.priceTierBarbell || []).filter(t => t.volSharePct > 0 || t.spendSharePct > 0);
      const geos = (c3.geoBarbell || []).filter(g => g.volSharePct > 0 || g.spendSharePct > 0);
      const lowTier = tiers.find(t => t.tier === '<$1') || {};
      const hiTier = tiers.find(t => t.tier === '>$5') || {};
      const usGeo = geos.find(g => g.region === 'US') || {};
      const cnGeo = geos.find(g => g.region === 'CN') || {};

      if (pillsEl) {
        pillsEl.innerHTML = [
          lowTier.volSharePct != null ? `<span class="chip">${isEn ? '<$1 Low-Cost' : '<$1 低价模型'}：${isEn ? 'Vol' : '占'} ${lowTier.volSharePct.toFixed(1)}% · ${isEn ? 'Spend' : '仅拿'} ${lowTier.spendSharePct.toFixed(1)}%</span>` : '',
          hiTier.spendSharePct != null ? `<span class="chip accent">${isEn ? '>$5 Flagship' : '>$5 旗舰'}：${isEn ? 'Vol' : '仅'} ${hiTier.volSharePct.toFixed(1)}% · <strong>${isEn ? 'Takes' : '拿走'} ${hiTier.spendSharePct.toFixed(1)}% ${isEn ? 'Spend' : '消费'}</strong></span>` : '',
          usGeo.spendSharePct != null ? `<span class="chip up">${isEn ? 'US Models' : '美国模型'}：${isEn ? 'Vol' : '仅'} ${usGeo.volSharePct.toFixed(1)}% · <strong>${isEn ? 'Takes' : '拿走'} ${usGeo.spendSharePct.toFixed(1)}% ${isEn ? 'Spend' : '消费'}</strong></span>` : '',
        ].filter(Boolean).join('');
      }
      if (subCtrls) {
        subCtrls.hidden = false;
        subCtrls.innerHTML = `
          <div class="seg-group" id="c3-barbell-sub">
            <button type="button" data-sub="bars" class="${STATE.c3BarbellSub !== 'stack' ? 'active' : ''}">${isEn ? 'Tier & Region Barbell' : '档位 & 区域哑铃'}</button>
            <button type="button" data-sub="stack" class="${STATE.c3BarbellSub === 'stack' ? 'active' : ''}">${isEn ? '52W Tier Share Stack' : '52周档位堆叠'}</button>
          </div>
        `;
        subCtrls.querySelectorAll('button[data-sub]').forEach(btn => {
          btn.addEventListener('click', () => {
            STATE.c3BarbellSub = btn.getAttribute('data-sub') || 'bars';
            renderC3SpendBarbell();
            if (isEnLang()) applyI18n(document.getElementById('section-c3'));
          });
        });
      }

      if (STATE.c3BarbellSub !== 'stack') {
        if (barbellBox) barbellBox.hidden = false;
        chartEl.hidden = true;
        const fmtBarbellLbl = v => (isEn && v === '免费') ? 'Free' : v;
        const renderBars = (title, list, keyField) => `
          <div class="barbell-panel">
            <div class="barbell-title"><span>${esc(title)}</span><span style="font-size:10px;color:var(--ink-3)">${isEn ? 'Blue = Vol% · Orange = Spend%' : '蓝=用量% · 橙=消费额%'}</span></div>
            ${list.map(it => `
              <div class="barbell-item">
                <div class="barbell-lbl"><strong>${esc(fmtBarbellLbl(it[keyField]))}</strong><span>${isEn ? `Vol ${it.volSharePct.toFixed(1)}% · Spend ${it.spendSharePct.toFixed(1)}%` : `用量 ${it.volSharePct.toFixed(1)}% · 消费 ${it.spendSharePct.toFixed(1)}%`}</span></div>
                <div class="barbell-bars">
                  <div class="barbell-line"><span class="barbell-tag">${isEn ? 'Vol' : '用量'}</span><div class="barbell-track"><div class="barbell-fill-vol" style="width:${Math.min(100, it.volSharePct).toFixed(1)}%"></div></div></div>
                  <div class="barbell-line"><span class="barbell-tag">${isEn ? 'Spend' : '消费'}</span><div class="barbell-track"><div class="barbell-fill-spend" style="width:${Math.min(100, it.spendSharePct).toFixed(1)}%"></div></div></div>
                </div>
              </div>
            `).join('')}
          </div>
        `;
        if (barbellBox) {
          barbellBox.innerHTML = `<div class="barbell-grid">${renderBars(isEn ? 'By Price Tier (Top-9 Named = 100%)' : '按价格档位（Top-9 具名模型 = 100%）', tiers, 'tier')}${renderBars(isEn ? 'US vs China (Top-9 Named = 100%)' : '按中美区域（Top-9 具名模型 = 100%）', geos, 'region')}</div>`;
        }
        if (noteEl) {
          noteEl.textContent = isEn
            ? `Low-cost (<$1) and Chinese models (${cnGeo.volSharePct ? cnGeo.volSharePct.toFixed(1) : '—'}% vol) dominate traffic, while >$5 flagships (${hiTier.spendSharePct ? hiTier.spendSharePct.toFixed(1) : '—'}%) and US models (${usGeo.spendSharePct ? usGeo.spendSharePct.toFixed(1) : '—'}%) capture most revenue.`
            : `低价 (<$1) 与中国模型（占 Top-9 用量 ${cnGeo.volSharePct ? cnGeo.volSharePct.toFixed(1) : '—'}%）刷走绝大多数流量，而 >$5 旗舰（拿走 ${hiTier.spendSharePct ? hiTier.spendSharePct.toFixed(1) : '—'}% 消费）与美国模型（${usGeo.spendSharePct ? usGeo.spendSharePct.toFixed(1) : '—'}%）收割主要真金白银。`;
        }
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
          yTitle: isEn ? 'Y-Axis: Share of Weekly Token Volume (%)' : '纵轴：各价格档位占周总用量比例 (%)',
          meta: { freq: isEn ? 'Weekly · 52W' : '周频 · 52周', kind: isEn ? 'Measured' : '实测' },
          series: tierNames.map((name, i) => ({ name, color: tierColors[i], values: dates.map(d => map.get(`${d}|${name}`) || 0) })),
          suffix: '%', decimals: 1, axisDecimals: 0,
        });
        if (noteEl) noteEl.textContent = c3.othersTruncationNote || '';
      }
    } else {
      // Tab 3: Why Did Token Prices Fall? (Clean Waterfall + Ornn Realized Discount)
      if (subCtrls) subCtrls.hidden = true;
      if (barbellBox) barbellBox.hidden = true;
      chartEl.hidden = true;
      if (pillsEl) pillsEl.innerHTML = '';
      if (noteEl) noteEl.textContent = '';
      if (wfSlot) {
        wfSlot.hidden = false;
        renderC3V5Waterfall(c, updateC3Takeaway);
      }
    }
  }

  function renderC3V5Waterfall(lineC, onSliceResolved) {
    const slot = document.getElementById('c3-v5-waterfall-slot');
    if (!slot) return;
    const wf = (lineC && lineC.c3DeflationWaterfall) || null;
    if (!wf) {
      slot.innerHTML = '';
      return;
    }
    const isEn = isEnLang();
    const wMode = STATE.c3WfWeight || 'volume';
    const wWin = STATE.c3WfWindow || '52W';
    const winKeyLc = wWin === '8W' ? '8w' : '52w';
    let slice = null;
    if (wMode === 'expenditure') {
      slice = (wf.expenditureWeighted && wf.expenditureWeighted[winKeyLc]) || (wf.windows && wf.windows[wWin]);
    } else if (wMode === 'closed') {
      slice = (wf.closedSourceOnly && wf.closedSourceOnly[winKeyLc]) || (wf.windows && wf.windows[wWin]);
    } else {
      slice = (wf.windows && wf.windows[wWin]) || (wf.volumeWeighted && wf.volumeWeighted[winKeyLc]);
    }
    if (typeof onSliceResolved === 'function') {
      onSliceResolved(slice);
    }

    const cacheBridge = wf.cachingBridgeLatest || {};
    const cacheScenarios = cacheBridge.scenarios || [];
    const sc4to1 = cacheScenarios.find(s => s.ioRatio === '4:1') || cacheScenarios[0];
    const sc15to1 = cacheScenarios.find(s => s.ioRatio === '15:1') || cacheScenarios[1];
    const ornnWedge = wf.realizedWedgeOrnn || {};
    const ornnLabs = ornnWedge.labs || [];

    const stepsRaw = (slice && slice.steps) || [];
    const isNetDrop = slice && Number(slice.totalDeltaUsd) < 0 && Number(slice.totalDeltaPct) < 0;
    const wfSteps = [];
    if (slice && slice.startBlendedUsdPer1m != null) {
      wfSteps.push({
        label: isEn ? `Start (${slice.startDate || ''})` : `起点 (${slice.startDate || ''})`,
        value: Number(slice.startBlendedUsdPer1m),
        type: 'start',
      });
      stepsRaw.forEach(s => {
        const showShare = isNetDrop && s.shareOfDropPct != null && Math.abs(Number(s.shareOfDropPct)) >= 0.05;
        wfSteps.push({
          label: isEn ? (s.labelEn || s.label) : (s.label || s.labelEn),
          value: Number(s.deltaUsd),
          type: 'delta',
          note: showShare ? `${Number(s.shareOfDropPct).toFixed(1)}%` : '—',
        });
      });
      wfSteps.push({
        label: isEn ? `End Listed (${slice.endDate || ''})` : `终点挂牌 (${slice.endDate || ''})`,
        value: Number(slice.endBlendedUsdPer1m),
        type: 'end',
      });
      if (wMode === 'volume' && sc4to1 && sc4to1.effUsd != null) {
        wfSteps.push({
          label: isEn ? `75% Cache (4:1)` : `75%缓存折后`,
          value: Number(sc4to1.effUsd),
          type: 'bridge',
          badge: isEn ? 'Est.' : '测算',
          note: sc4to1.deltaPct != null ? `${Number(sc4to1.deltaPct).toFixed(1)}%` : '',
        });
      }
    }

    const cacheLine = (sc4to1 && sc15to1)
      ? (isEn
          ? `Cache-hit sensitivity (75% hit, isolated from listed waterfall): 4:1 chat drops to $${Number(sc4to1.effUsd).toFixed(3)}/1M (${fmtSigned(sc4to1.deltaPct, 1)}); 15:1 Agent drops to $${Number(sc15to1.effUsd).toFixed(3)}/1M (${fmtSigned(sc15to1.deltaPct, 1)}).`
          : `缓存命中测算（75% 命中，与挂牌瀑布虚线隔离）：4:1 常规对话折合 $${Number(sc4to1.effUsd).toFixed(3)}/1M（${fmtSigned(sc4to1.deltaPct, 1)}）；15:1 Agent 场景折合 $${Number(sc15to1.effUsd).toFixed(3)}/1M（${fmtSigned(sc15to1.deltaPct, 1)}）。`)
      : '';

    slot.innerHTML = `
      <div class="v5-wf-box">
        <div class="v5-wf-head">
          <div class="v5-wf-ctrls" style="width:100%;justify-content:space-between">
            <div class="seg-group" id="c3-wf-weight-tabs">
              <button type="button" data-wf-weight="volume" class="${wMode === 'volume' ? 'active' : ''}">${isEn ? 'Vol-Weighted' : '按用量加权'}</button>
              <button type="button" data-wf-weight="expenditure" class="${wMode === 'expenditure' ? 'active' : ''}">${isEn ? 'Spend-Weighted' : '按消费加权'}</button>
              <button type="button" data-wf-weight="closed" class="${wMode === 'closed' ? 'active' : ''}">${isEn ? 'Closed-Only' : '仅看闭源'}</button>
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
            ${slice.openWeightSharePpChange != null ? `<span class="chip">${isEn ? 'Open-Weight Share Δ' : '开源占比变动'} ${fmtSigned(slice.openWeightSharePpChange, 1, isEn ? 'pp' : '个百分点')}</span>` : ''}
          </div>
        ` : ''}

        <div id="chart-c3-waterfall" class="chart mid-compact"></div>
        ${cacheLine ? `<div class="note-muted" style="margin-top:4px">${esc(cacheLine)}</div>` : ''}

        ${ornnLabs.length ? `
          <div class="v5-mini-card" style="margin-top:10px">
            <div class="v5-mini-head">
              <span class="v5-mini-title">${isEn ? `Realized Average vs. Flagship List Price (Ornn · ${ornnWedge.asOfDate || ''})` : `主流厂商实成交均价 vs 旗舰目录价（Ornn · ${ornnWedge.asOfDate || ''}）`}</span>
              ${evTierBadgeHtml('partial', isEn)}
            </div>
            <div class="table-wrap compact-table">
              <table>
                <thead>
                  <tr>
                    <th>${isEn ? 'Lab' : '厂商'}</th>
                    <th class="num">${isEn ? 'Realized Avg' : '实成交均价'}</th>
                    <th class="num">${isEn ? 'Flagship List' : '旗舰挂牌'}</th>
                    <th class="num">${isEn ? 'Implied Discount' : '隐含折价'}</th>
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
            <div class="v5-mini-foot">${esc(isEn ? 'Blends cache hits, lightweight-model routing mix & enterprise volume discounts.' : '含缓存命中、小模型路由占比与企业承诺折扣三重因素，佐证真实成交远低于旗舰目录价。')}</div>
          </div>
        ` : ''}
      </div>
    `;

    const wTabs = document.getElementById('c3-wf-weight-tabs');
    if (wTabs) {
      wTabs.addEventListener('click', e => {
        const btn = e.target.closest('button[data-wf-weight]');
        if (!btn) return;
        STATE.c3WfWeight = btn.getAttribute('data-wf-weight');
        if (STATE.c3WfWeight !== 'volume' && STATE.c3WfWindow === '90D') STATE.c3WfWindow = '52W';
        syncStateToUrl();
        renderC3SpendBarbell();
        if (isEnLang()) applyI18n(document.getElementById('section-c3'));
      });
    }
    const winTabs = document.getElementById('c3-wf-win-tabs');
    if (winTabs) {
      winTabs.addEventListener('click', e => {
        const btn = e.target.closest('button[data-wf-win]');
        if (!btn) return;
        STATE.c3WfWindow = btn.getAttribute('data-wf-win');
        syncStateToUrl();
        renderC3SpendBarbell();
        if (isEnLang()) applyI18n(document.getElementById('section-c3'));
      });
    }

    const wfChartEl = document.getElementById('chart-c3-waterfall');
    if (wfChartEl && wfSteps.length) {
      const vc = v5Charts();
      const footerNote = isEn
        ? `Weekly chained exact price-mix decomposition (${slice.weeksCount || 0}W)`
        : `周度逐周精确价量归因（覆盖 ${slice.weeksCount || 0} 周${slice.truncationWeeksCount ? ` · 含 ${slice.truncationWeeksCount} 周 Top-9 截断` : ''}）`;
      if (typeof vc.renderWaterfallChart === 'function') {
        vc.renderWaterfallChart(wfChartEl, { steps: wfSteps, unit: '$', decimals: 2, isEn, footerNote });
      }
    }
  }

  function renderC4aRevisionsBasket() {
    const isEn = isEnLang();
    const c = STORE.lineC || {};
    const rev = c.activePriceRevisions || {};
    const stripEl = document.getElementById('c4a-breadth-strip');
    if (stripEl) {
      stripEl.innerHTML = [
        `<span class="chip up">↑${rev.hikesCount || 0} ${isEn ? '90D Net Hikes' : '90天净涨价'}</span>`,
        `<span class="chip down">↓${rev.cutsCount || 0} ${isEn ? '90D Net Cuts' : '90天净降价'}</span>`,
        `<span class="chip accent">${isEn ? `Net ${fmtSigned(rev.netBreadth, 0, '')} · 7D-Smoothed Bare Models` : `净 ${fmtSigned(rev.netBreadth, 0, '')} · 开源7日中位平滑`}</span>`,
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
          const outUnchanged = r.outputChangePct != null && Math.abs(Number(r.outputChangePct)) < 3.0;
          const hasInChange = r.oldInput != null && r.newInput != null && Number(r.oldInput) > 0 && Math.abs(Number(r.newInput) - Number(r.oldInput)) > 1e-6;
          const useInput = outUnchanged && hasInChange;
          const oldP = useInput ? r.oldInput : r.oldOutput;
          const newP = useInput ? r.newInput : r.newOutput;
          const pct = useInput ? (((Number(r.newInput) / Number(r.oldInput)) - 1) * 100) : r.outputChangePct;
          const prefixTag = useInput ? `<span style="color:var(--ink-3);font-size:10px;margin-right:3px">${isEn ? 'In' : '输入'}</span>` : '';
          const typeTag = r.isOpenWeight
            ? `<span style="color:var(--ink-3);font-size:10px;margin-left:4px">${isEn ? 'Routed' : '路由'}</span>`
            : `<span style="color:var(--ink-3);font-size:10px;margin-left:4px">${isEn ? '1P' : '原厂'}</span>`;
          const spanTxt = r.baseDate && r.changeDate
            ? `${String(r.baseDate).slice(5)} → ${String(r.changeDate).slice(5)}`
            : (r.changeDate || '—');
          const inTxt = (r.oldInput != null && r.newInput != null)
            ? `${fmtPrice(r.oldInput)} → <strong>${fmtPrice(r.newInput)}</strong>`
            : '—';
          const outTxt = (r.oldOutput != null && r.newOutput != null)
            ? `${fmtPrice(r.oldOutput)} → <strong>${fmtPrice(r.newOutput)}</strong>`
            : '—';
          return `
          <tr>
            <td style="white-space:normal;line-height:1.35"><strong>${esc(r.name || r.modelId)}</strong>${r.inTopActive ? ` <span class="badge trend">${isEn ? 'Top' : '热榜'}</span>` : ''}${typeTag}</td>
            <td class="num">${inTxt}</td>
            <td class="num">${outTxt}</td>
            <td class="num ${signClass(pct)}">${prefixTag}<strong>${fmtSigned(pct, 1)}</strong></td>
            <td class="num" style="font-family:var(--font-mono);font-size:11px;color:var(--ink-3);white-space:nowrap">${esc(spanTxt)}</td>
          </tr>
        `;
        }).join('') : `<tr><td colspan="5" style="text-align:center;color:var(--ink-3);padding:14px">${isEn ? 'No material >=3% 90D bare-model price changes.' : '近 90 天无 ≥3% 的裸模型净调价'}</td></tr>`;
      }
    } else {
      const sel = document.getElementById('model-history-select');
      const histMap = c.activeModelHistory || {};
      if (sel && !sel.dataset.ready) {
        const models = (c.activeModels || []).filter(m => histMap[m.rankId] || histMap[m.baseId]);
        sel.innerHTML = `<option value="">${isEn ? 'Active Weighted Basket (Input / Output)' : '活跃加权均价篮子 (Input / Output)'}</option>` + models.map(m => {
          const key = histMap[m.rankId] ? m.rankId : m.baseId;
          return `<option value="${esc(key)}">${esc(m.name || key)} (${m.share.toFixed(1)}%)</option>`;
        }).join('');
        sel.addEventListener('change', () => {
          STATE.selectedModel = sel.value;
          renderModelBasketChart();
          if (isEnLang()) applyI18n(document.getElementById('section-c4'));
        });
        sel.dataset.ready = '1';
      }
      renderModelBasketChart();
    }

    // Reconciled OpenRouter 52W Price & Share Audit Table (moved into C4a from C4b)
    const c2Lookup = new Map();
    ((c.c2Profitability && c.c2Profitability.models) || []).forEach(cm => {
      if (cm && cm.bareSlug) {
        c2Lookup.set(cm.bareSlug, {
          sharePct: cm.sharePct,
          outputUsdPer1m: cm.pricing && cm.pricing.outputUsdPer1m,
          inputUsdPer1m: cm.pricing && cm.pricing.inputUsdPer1m,
        });
      }
    });
    ((c.c2Profitability && c.c2Profitability.closedAnchors) || []).forEach(ca => {
      if (ca && ca.bareSlug && !c2Lookup.has(ca.bareSlug)) {
        c2Lookup.set(ca.bareSlug, {
          sharePct: ca.sharePct,
          outputUsdPer1m: ca.outputUsdPer1m,
          inputUsdPer1m: ca.inputUsdPer1m,
        });
      }
    });
    const auditModels = c.activeModels || [];
    const cntEl = document.getElementById('c4b-audit-count');
    if (cntEl) cntEl.textContent = String(auditModels.length);
    const auditTbody = document.querySelector('#c4b-audit-table tbody');
    if (auditTbody) {
      auditTbody.innerHTML = auditModels.map(m => {
        const c2Ref = c2Lookup.get(m.baseId) || c2Lookup.get(m.rankId) || null;
        const shareDisp = m.share != null
          ? `${m.share.toFixed(1)}%${c2Ref && c2Ref.sharePct != null && Math.abs(c2Ref.sharePct - m.share) >= 3 ? ` <span style="color:var(--ink-3);font-size:10px" data-tip="${esc(isEn ? `Latest C2 Top-9 weekly rank share: ${c2Ref.sharePct.toFixed(1)}%` : `C2 最新单周热榜占比：${c2Ref.sharePct.toFixed(1)}%（本列为台账活跃期加权占比）`)}">(C2 ${c2Ref.sharePct.toFixed(1)}%)</span>` : ''}`
          : '—';
        const isFreeVsPaid = Number(m.outputPrice) === 0 && c2Ref && Number(c2Ref.outputUsdPer1m) > 0;
        const outDisp = isFreeVsPaid
          ? `<span data-tip="${esc(isEn ? `Free-tier alias ($0) in 52W ledger; paid tier in C2 is ${fmtPrice(c2Ref.outputUsdPer1m)}/1M` : `台账记录为 :free 免费通道 ($0)；C2 付费通道输出价为 ${fmtPrice(c2Ref.outputUsdPer1m)}/百万`)}">$0 (:free) / ${fmtPrice(c2Ref.outputUsdPer1m)}</span>`
          : fmtPrice(m.outputPrice);
        return `
        <tr>
          <td><strong>${esc(m.name || m.baseId)}</strong></td>
          <td class="num">${shareDisp}</td>
          <td class="num">${fmtPrice(m.inputPrice)}</td>
          <td class="num">${fmtPrice(m.inputCacheReadUsdPer1m)}</td>
          <td class="num">${outDisp}</td>
          <td class="num hide-sm">${m.historyPoints || 0}</td>
          <td class="hide-sm" style="font-family:var(--font-mono);font-size:11px">${esc(m.firstSeen || '—')} → ${esc(m.lastSeen || '—')}</td>
        </tr>
      `;
      }).join('');
    }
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
    const isEn = isEnLang();
    const c = STORE.lineC || {};
    const eco = c.c4cEcosystem || {};
    const pkgs = eco.packages || [];
    const bridgeEl = document.getElementById('c4b-bridge');
    const subEl = document.getElementById('c4b-subbar');
    const chartEl = document.getElementById('c4b-sdk-chart');
    const gridEl = document.getElementById('c4b-events-grid');

    if (!['share', 'mcp_vs_direct', 'volume'].includes(STATE.c4bFilter)) {
      STATE.c4bFilter = 'share';
    }

    const fmtDl = n => {
      if (n == null || !Number.isFinite(Number(n))) return '—';
      const v = Number(n);
      if (v >= 1e8) return isEn ? `${(v / 1e6).toFixed(0)}M` : `${(v / 1e8).toFixed(2)}亿`;
      if (v >= 1e6) return isEn ? `${(v / 1e6).toFixed(1)}M` : `${(v / 1e4).toFixed(0)}万`;
      if (v >= 1e3) return `${(v / 1e3).toFixed(0)}K`;
      return String(v);
    };

    const byId = {};
    pkgs.forEach(p => { if (p && p.id) byId[p.id] = p; });
    const inferLayer = p => {
      if (p.layer) return p.layer;
      if (['npm:ai', 'npm:@modelcontextprotocol/sdk', 'pypi:mcp', 'pypi:langgraph'].includes(p.id)) return 'agent_mcp';
      return 'model_direct';
    };

    // Build unified sorted weekly dates across all packages
    const weekSet = new Set();
    pkgs.forEach(p => (p.weekly || []).forEach(w => { if (w && w.weekStart) weekSet.add(w.weekStart); }));
    const weeks = Array.from(weekSet).sort();
    // Filter to weeks where core packages have data (avoid sparse trailing partial weeks)
    const wkVal = (pid, wk) => {
      const p = byId[pid];
      if (!p || !p.weekly) return null;
      const hit = p.weekly.find(x => x.weekStart === wk);
      return hit && hit.downloads != null ? Number(hit.downloads) : null;
    };
    const coreWeeks = weeks.filter(wk => {
      const o1 = wkVal('npm:openai', wk), o2 = wkVal('pypi:openai', wk);
      const a1 = wkVal('npm:@anthropic-ai/sdk', wk), a2 = wkVal('pypi:anthropic', wk);
      return o1 != null && o2 != null && a1 != null && a2 != null;
    });

    const latestWk = coreWeeks.length ? coreWeeks[coreWeeks.length - 1] : (eco.asOf || '—');
    const sumIdsAt = (ids, wk) => {
      let s = 0, any = false;
      ids.forEach(id => {
        const v = wkVal(id, wk);
        if (v != null) { s += v; any = true; }
      });
      return any ? s : null;
    };
    const growth4wOfIds = ids => {
      if (coreWeeks.length < 8) return null;
      const c4 = coreWeeks.slice(-4).reduce((a, wk) => a + (sumIdsAt(ids, wk) || 0), 0);
      const p4 = coreWeeks.slice(-8, -4).reduce((a, wk) => a + (sumIdsAt(ids, wk) || 0), 0);
      return p4 > 0 ? ((c4 / p4) - 1) * 100 : null;
    };

    const directIds = ['npm:openai', 'pypi:openai', 'npm:@anthropic-ai/sdk', 'pypi:anthropic', 'npm:@google/genai', 'pypi:google-genai'];
    const mcpIds = ['npm:@modelcontextprotocol/sdk', 'pypi:mcp'];
    const agentIds = ['npm:ai', 'pypi:langgraph'];

    const directLatest = latestWk !== '—' ? sumIdsAt(directIds, latestWk) : null;
    const direct4w = growth4wOfIds(directIds);
    const mcpLatest = latestWk !== '—' ? sumIdsAt(mcpIds, latestWk) : null;
    const mcp4w = growth4wOfIds(mcpIds);
    const mcpVsDirectRatio = (mcpLatest != null && directLatest && directLatest > 0) ? (mcpLatest / directLatest * 100) : null;

    // npm vs PyPI Big-3 latest shares
    const npmO = wkVal('npm:openai', latestWk) || 0;
    const npmA = wkVal('npm:@anthropic-ai/sdk', latestWk) || 0;
    const npmG = wkVal('npm:@google/genai', latestWk) || 0;
    const npmTot = npmO + npmA + npmG;
    const npmAShare = npmTot > 0 ? (npmA / npmTot * 100) : null;
    const npmOShare = npmTot > 0 ? (npmO / npmTot * 100) : null;

    const pyO = wkVal('pypi:openai', latestWk) || 0;
    const pyA = wkVal('pypi:anthropic', latestWk) || 0;
    const pyG = wkVal('pypi:google-genai', latestWk) || 0;
    const pyTot = pyO + pyA + pyG;
    const pyOShare = pyTot > 0 ? (pyO / pyTot * 100) : null;
    const pyAShare = pyTot > 0 ? (pyA / pyTot * 100) : null;

    // 1. Top 4 Objective Enterprise SDK Incorporation KPI Cards
    if (bridgeEl) {
      const med4w = eco.medianGrowth4wPct;
      bridgeEl.innerHTML = `
        <div class="c4b-kpi-card">
          <div class="c4b-kpi-label">${isEn ? 'Big-3 Direct Model SDKs (Weekly)' : '三强模型直连 SDK 周下载'}</div>
          <div class="c4b-kpi-val accent">${esc(fmtDl(directLatest))}</div>
          <div class="c4b-kpi-sub">${isEn
            ? `4W momentum ${direct4w != null ? fmtSigned(direct4w, 1) : '—'} · Week of ${esc(latestWk)}`
            : `近4周环比 ${direct4w != null ? fmtSigned(direct4w, 1) : '—'} · 完整周 ${esc(latestWk)}`}</div>
        </div>
        <div class="c4b-kpi-card">
          <div class="c4b-kpi-label">${isEn ? 'JS / Web Stack (npm) Share Lead' : 'JS 前端生态（npm）三强份额'}</div>
          <div class="c4b-kpi-val pos">${npmAShare != null && npmOShare != null ? `Anthropic ${npmAShare.toFixed(1)}% vs OAI ${npmOShare.toFixed(1)}%` : '—'}</div>
          <div class="c4b-kpi-sub">${isEn
            ? `Python (PyPI): OpenAI ${pyOShare != null ? pyOShare.toFixed(1) + '%' : '—'} vs Anthropic ${pyAShare != null ? pyAShare.toFixed(1) + '%' : '—'}`
            : `Python 后端 (PyPI)：OpenAI ${pyOShare != null ? pyOShare.toFixed(1) + '%' : '—'} vs Anthropic ${pyAShare != null ? pyAShare.toFixed(1) + '%' : '—'}`}</div>
        </div>
        <div class="c4b-kpi-card">
          <div class="c4b-kpi-label">${isEn ? 'MCP Protocol SDK (Tool / Agent Layer)' : 'MCP 协议 SDK（企业工具集成层）'}</div>
          <div class="c4b-kpi-val ${mcpLatest != null ? 'pos' : ''}">${esc(fmtDl(mcpLatest))}</div>
          <div class="c4b-kpi-sub">${isEn
            ? `4W ${mcp4w != null ? fmtSigned(mcp4w, 1) : '—'} · ${mcpVsDirectRatio != null ? mcpVsDirectRatio.toFixed(0) + '% of Big-3 Direct' : 'npm + PyPI combined'}`
            : `近4周 ${mcp4w != null ? fmtSigned(mcp4w, 1) : '—'} · 达三强直连体量 ${mcpVsDirectRatio != null ? mcpVsDirectRatio.toFixed(0) + '%' : '—'}`}</div>
        </div>
        <div class="c4b-kpi-card">
          <div class="c4b-kpi-label">${isEn ? 'SDK Expansion Breadth (4W QoQ)' : 'AI SDK 扩张广度（近4周环比）'}</div>
          <div class="c4b-kpi-val">${eco.acceleratingCount || 0} / ${eco.trackedCount || pkgs.length} ${isEn ? 'Growing' : '加速'}</div>
          <div class="c4b-kpi-sub">${isEn
            ? `Median 4W growth ${med4w != null ? fmtSigned(med4w, 1) : '—'} · Non-revenue telemetry`
            : `全样本中位环比 ${med4w != null ? fmtSigned(med4w, 1) : '—'} · 非收入代理`}</div>
        </div>
      `;
    }

    // 2. Sub-bar controls & Chart
    if (subEl) {
      if (STATE.c4bFilter === 'share') {
        const sc = STATE.c4bShareScope || 'all';
        subEl.innerHTML = `
          <div class="seg-group" id="c4b-share-scope">
            <button type="button" data-scope="all" class="${sc === 'all' ? 'active' : ''}">${isEn ? 'Combined (npm + PyPI)' : '全栈合并 (npm + PyPI)'}</button>
            <button type="button" data-scope="npm" class="${sc === 'npm' ? 'active' : ''}">${isEn ? 'JS / Web (npm)' : 'JS 前端 (npm)'}</button>
            <button type="button" data-scope="pypi" class="${sc === 'pypi' ? 'active' : ''}">${isEn ? 'Python Backend (PyPI)' : 'Python 后端 (PyPI)'}</button>
          </div>
          <span style="font-size:11px;color:var(--ink-3)">${isEn ? 'Share = each lab ÷ (OpenAI + Anthropic + Google); strips out seasonal CI/CD volume noise' : '份额 = 单厂 ÷ 三强合计（剔除季节与 CI/CD 绝对量噪音，纯看开发者栈份额消长）'}</span>
        `;
        subEl.querySelectorAll('button[data-scope]').forEach(btn => {
          btn.addEventListener('click', () => {
            STATE.c4bShareScope = btn.getAttribute('data-scope') || 'all';
            renderC4bAppRoi();
            if (isEnLang()) applyI18n(document.getElementById('section-c4b'));
          });
        });
      } else if (STATE.c4bFilter === 'mcp_vs_direct') {
        subEl.innerHTML = `
          <span class="chip accent">${isEn ? 'Indexed to 100 at start of 20W window — tracks whether enterprise stacks are moving from chat APIs to MCP/Agent workflows' : '窗口起点归一化 = 100：直接对比「基础模型直连」vs「MCP 工具协议」vs「Agent 编排框架」的集成增速差'}</span>
        `;
      } else {
        const vl = STATE.c4bVolLayer || 'model_direct';
        subEl.innerHTML = `
          <div class="seg-group" id="c4b-vol-layer">
            <button type="button" data-layer="model_direct" class="${vl === 'model_direct' ? 'active' : ''}">${isEn ? 'Big-3 Model Direct SDKs' : '三强模型直连 SDK'}</button>
            <button type="button" data-layer="agent_mcp" class="${vl === 'agent_mcp' ? 'active' : ''}">${isEn ? 'MCP & Agent Orchestration' : 'MCP 与 Agent 编排层'}</button>
          </div>
          <span style="font-size:11px;color:var(--ink-3)">${isEn ? 'Complete Mon–Sun ISO weeks (millions of weekly downloads)' : '仅统计完整自然周（周一至周日，单位：百万次/周）'}</span>
        `;
        subEl.querySelectorAll('button[data-layer]').forEach(btn => {
          btn.addEventListener('click', () => {
            STATE.c4bVolLayer = btn.getAttribute('data-layer') || 'model_direct';
            renderC4bAppRoi();
            if (isEnLang()) applyI18n(document.getElementById('section-c4b'));
          });
        });
      }
    }

    if (chartEl && C && typeof C.renderLineChart === 'function') {
      if (STATE.c4bFilter === 'share') {
        const sc = STATE.c4bShareScope || 'all';
        const oIds = sc === 'npm' ? ['npm:openai'] : (sc === 'pypi' ? ['pypi:openai'] : ['npm:openai', 'pypi:openai']);
        const aIds = sc === 'npm' ? ['npm:@anthropic-ai/sdk'] : (sc === 'pypi' ? ['pypi:anthropic'] : ['npm:@anthropic-ai/sdk', 'pypi:anthropic']);
        const gIds = sc === 'npm' ? ['npm:@google/genai'] : (sc === 'pypi' ? ['pypi:google-genai'] : ['npm:@google/genai', 'pypi:google-genai']);

        const oPts = [], aPts = [], gPts = [];
        coreWeeks.forEach(wk => {
          const ov = sumIdsAt(oIds, wk) || 0;
          const av = sumIdsAt(aIds, wk) || 0;
          const gv = sumIdsAt(gIds, wk) || 0;
          const tot = ov + av + gv;
          if (tot > 0) {
            oPts.push({ date: wk, value: (ov / tot) * 100 });
            aPts.push({ date: wk, value: (av / tot) * 100 });
            gPts.push({ date: wk, value: (gv / tot) * 100 });
          }
        });
        C.renderLineChart(chartEl, {
          series: [
            { name: 'OpenAI SDK', endLabel: 'OpenAI', color: '#1b5e3f', width: 2.4, points: oPts },
            { name: 'Anthropic SDK', endLabel: 'Anthropic', color: '#9e2a2b', width: 2.4, points: aPts },
            { name: 'Google GenAI SDK', endLabel: 'Google', color: '#16425b', width: 2.2, points: gPts },
          ],
          yTitle: isEn ? 'Y-Axis: Share of Big-3 SDK Downloads (%)' : '纵轴：三强官方 SDK 下载份额 (%)',
          meta: { freq: isEn ? 'Weekly · npm & PyPI' : '周频 · npm & PyPI', kind: isEn ? 'Measured' : '实测' },
          endLabels: true,
          suffix: '%',
          decimals: 1,
        });
      } else if (STATE.c4bFilter === 'mcp_vs_direct') {
        const mkNorm = ids => {
          const rawPts = coreWeeks.map(wk => ({ date: wk, v: sumIdsAt(ids, wk) })).filter(p => p.v != null && p.v > 0);
          if (!rawPts.length) return [];
          const base = rawPts[0].v;
          return rawPts.map(p => ({ date: p.date, value: (p.v / base) * 100 }));
        };
        const ser = [
          { name: isEn ? 'MCP Protocol SDK (npm + PyPI)' : 'MCP 协议 SDK（企业工具连接标准）', endLabel: 'MCP', color: '#9e2a2b', width: 2.5, points: mkNorm(mcpIds) },
          { name: isEn ? 'Agent Frameworks (Vercel AI + LangGraph)' : 'Agent 编排框架（Vercel AI + LangGraph）', endLabel: 'Agent框架', color: '#b85d19', width: 2.2, points: mkNorm(agentIds) },
          { name: isEn ? 'Big-3 Direct Model SDKs (OAI/ANT/GOOG)' : '三强模型直连 SDK 合计', endLabel: isEn ? 'Direct SDK' : '模型直连', color: '#16425b', width: 2.2, dashed: true, points: mkNorm(directIds) },
        ].filter(s => s.points.length);
        C.renderLineChart(chartEl, {
          series: ser,
          yTitle: isEn ? 'Y-Axis: Weekly Download Index (Start = 100)' : '纵轴：周下载量指数（20周起点 = 100）',
          meta: { freq: isEn ? 'Weekly · 20W · npm/PyPI' : '周频 · 20周 · npm/PyPI', kind: isEn ? 'Measured' : '实测' },
          endLabels: true,
          refLines: [{ value: 100, label: isEn ? 'Start=100' : '起点=100', color: '#6e685c' }],
          decimals: 1,
        });
      } else {
        const vl = STATE.c4bVolLayer || 'model_direct';
        const serSpec = vl === 'agent_mcp'
          ? [
              { id: 'pypi:mcp', name: 'MCP (PyPI)', endLabel: 'MCP PyPI', color: '#9e2a2b', width: 2.4 },
              { id: 'npm:@modelcontextprotocol/sdk', name: 'MCP SDK (npm)', endLabel: 'MCP npm', color: '#b85d19', width: 2.3 },
              { id: 'npm:ai', name: 'Vercel AI SDK (npm)', endLabel: 'Vercel AI', color: '#16425b', width: 2.1 },
              { id: 'pypi:langgraph', name: 'LangGraph (PyPI)', endLabel: 'LangGraph', color: '#1b5e3f', width: 2.0, dashed: true },
            ]
          : [
              { id: 'pypi:openai', name: 'OpenAI (PyPI)', endLabel: 'OAI PyPI', color: '#1b5e3f', width: 2.4 },
              { id: 'npm:@anthropic-ai/sdk', name: 'Anthropic (npm)', endLabel: 'ANT npm', color: '#9e2a2b', width: 2.4 },
              { id: 'npm:openai', name: 'OpenAI (npm)', endLabel: 'OAI npm', color: '#155e63', width: 2.0, dashed: true },
              { id: 'pypi:anthropic', name: 'Anthropic (PyPI)', endLabel: 'ANT PyPI', color: '#b85d19', width: 2.0, dashed: true },
              { id: 'pypi:google-genai', name: 'Google GenAI (PyPI)', endLabel: 'GOOG PyPI', color: '#16425b', width: 1.9 },
              { id: 'npm:@google/genai', name: 'Google GenAI (npm)', endLabel: 'GOOG npm', color: '#5c4d7d', width: 1.8, dashed: true },
            ];
        const ser = serSpec.map(sp => {
          const p = byId[sp.id];
          const pts = ((p && p.weekly) || []).map(w => ({ date: w.weekStart, value: Number(w.downloads) / 1e6 }));
          return Object.assign({}, sp, { points: pts });
        }).filter(s => s.points.length);
        C.renderLineChart(chartEl, {
          series: ser,
          yTitle: isEn ? 'Y-Axis: Weekly Downloads (Millions)' : '纵轴：完整周下载量（百万次/周）',
          meta: { freq: isEn ? 'Weekly · npm & PyPI' : '周频 · npm & PyPI', kind: isEn ? 'Measured' : '实测' },
          endLabels: true,
          suffix: 'M',
          decimals: 1,
        });
      }
    }

    // 3. Full 10-Package Incorporation Table (Layer-grouped + 20W cumulative + 4W momentum)
    if (gridEl) {
      const sortedPkgs = pkgs.slice().sort((a, b) => {
        const la = inferLayer(a) === 'model_direct' ? 0 : 1;
        const lb = inferLayer(b) === 'model_direct' ? 0 : 1;
        if (la !== lb) return la - lb;
        return (Number(b.latestWeeklyDownloads) || 0) - (Number(a.latestWeeklyDownloads) || 0);
      });
      gridEl.innerHTML = `
        <div class="eco-proxy-banner">
          <span class="ev-badge ev-measured">${isEn ? 'Measured' : '实测'}</span>
          <strong>${isEn ? 'Enterprise Integration Proxy (Non-Revenue):' : '企业代码栈集成代理（非收入）：'}</strong>
          ${esc(isEn
            ? 'Weekly npm & PyPI SDK downloads include CI/CD builds and free tiers. Never equate download volume to paid ARR; read 4W momentum, Big-3 share shifts, and MCP/Agent vs. Direct SDK divergence.'
            : 'npm 与 PyPI 官方周下载包含 CI/CD 自动部署与免费调用，严禁等同付费收入；重点观察 4 周加速度、三强开发者份额消长，以及 MCP/Agent 编排层相对模型直连层的增速差。')}
        </div>
        <div class="table-wrap compact-table">
          <table>
            <thead>
              <tr>
                <th>${isEn ? 'SDK Package' : 'SDK 工具包'}</th>
                <th>${isEn ? 'Stack Layer' : '技术栈分层'}</th>
                <th>${isEn ? 'Registry' : '生态'}</th>
                <th class="num">${isEn ? 'Latest Complete Week' : '最新完整周下载'}</th>
                <th class="num">${isEn ? '20W Cumulative' : '20周累计变化'}</th>
                <th class="num">${isEn ? '4W vs Prior 4W' : '近4周 vs 前4周环比'}</th>
              </tr>
            </thead>
            <tbody>
              ${sortedPkgs.map(p => {
                const layer = inferLayer(p);
                const layerLbl = layer === 'model_direct'
                  ? (isEn ? 'Model Direct' : '模型直连')
                  : (isEn ? 'Agent / MCP' : 'Agent / MCP 编排');
                const layerCls = layer === 'model_direct' ? 'confirmed' : 'trend';
                const wks = p.weekly || [];
                const cum20 = wks.length >= 2 && wks[0].downloads > 0
                  ? ((wks[wks.length - 1].downloads / wks[0].downloads) - 1) * 100
                  : null;
                const g = p.growth4wVsPrior4wPct;
                const pctW = g != null ? Math.min(100, Math.max(6, Math.abs(Number(g)) * 3.0)) : 0;
                return `
                  <tr>
                    <td><strong>${esc(p.label || p.pkg)}</strong> <span style="color:var(--ink-3);font-family:var(--font-mono);font-size:10.5px">${esc(p.pkg || '')}</span></td>
                    <td><span class="badge ${layerCls}">${esc(layerLbl)}</span></td>
                    <td><span class="badge observing">${esc(p.ecosystem || '')}</span></td>
                    <td class="num" style="font-family:var(--font-mono)"><strong>${esc(fmtDl(p.latestWeeklyDownloads))}</strong></td>
                    <td class="num ${signClass(cum20)}" style="font-family:var(--font-mono)">${cum20 != null ? fmtSigned(cum20, 0) : '—'}</td>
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
    }
  }

  // ── Layer 3: Cross-Line Normalized Sandbox ──────────────────────────────
  function renderSandbox() {
    const isEn = isEnLang();
    const curLang = isEn ? 'en' : 'zh';
    const fracSlot = document.getElementById('sandbox-fractures-slot');
    if (fracSlot && window.MonitorStory && typeof window.MonitorStory.renderFractureGrid === 'function') {
      window.MonitorStory.renderFractureGrid(fracSlot, STORE, handleFractureInspect);
    }

    const seesawSum = document.getElementById('full-seesaw-summary');
    if (seesawSum) {
      seesawSum.textContent = isEn
        ? 'Expand Interactive Compute-App Value Seesaw Simulator (same as Story Scene 05)'
        : '展开交互式算力-应用价值跷跷板推演器（同故事简报 Scene 05）';
    }
    const fullSeesaw = document.getElementById('full-seesaw-slot');
    if (fullSeesaw && fullSeesaw.dataset.mountedLang !== curLang && window.MonitorStory && typeof window.MonitorStory.renderSeesawSimulator === 'function') {
      window.MonitorStory.renderSeesawSimulator(fullSeesaw, STORE, { mode: 'full' });
      fullSeesaw.dataset.mountedLang = curLang;
      fullSeesaw.dataset.mounted = '1';
    }

    const sb = STORE.sandbox || {};
    const catalog = sb.series || [];
    const chipsEl = document.getElementById('sandbox-chips');
    const chartEl = document.getElementById('sandbox-chart');
    const noteEl = document.getElementById('sandbox-note');
    if (!catalog.length || !chartEl) return;

    const seriesColor = (item, idx) => {
      if (item && String(item.id || '').startsWith('gpu:')) {
        const g = String(item.id).slice(4);
        if (GPU_COLORS[g]) return GPU_COLORS[g];
      }
      return C.PALETTE[idx % C.PALETTE.length];
    };
    const itemLbl = item => (isEn ? (item.labelEn || item.label) : item.label);
    const itemShort = item => (isEn ? (item.shortLabelEn || item.shortLabel || itemLbl(item)) : (item.shortLabel || item.label));

    if (chipsEl) {
      if (chipsEl.dataset.readyLang !== curLang) {
        chipsEl.innerHTML = catalog.map((item, idx) => {
          const active = STATE.sandboxSelected.includes(item.id);
          const col = seriesColor(item, idx);
          return `<button type="button" class="sandbox-chip${active ? ' active' : ''}" data-sid="${esc(item.id)}"><span class="dot" style="background:${col}"></span>${esc(itemLbl(item))}</button>`;
        }).join('');
        chipsEl.dataset.readyLang = curLang;
      }
      if (!chipsEl.dataset.clickBound) {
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
          STATE.sandboxPreset = '';
          syncControlsFromState();
          syncStateToUrl();
          renderSandbox();
          if (isEnLang()) applyI18n(document.getElementById('sandbox-chart-card'));
        });
        chipsEl.dataset.clickBound = '1';
      }
      chipsEl.querySelectorAll('button[data-sid]').forEach(b => b.classList.toggle('active', STATE.sandboxSelected.includes(b.dataset.sid)));
    }

    const picked = catalog.filter(it => STATE.sandboxSelected.includes(it.id));
    if (!picked.length) return;

    const metaMaxDate = (STORE.summary && STORE.summary.meta && STORE.summary.meta.maxDate) || '';
    const maxHistMs = metaMaxDate ? parseFlexibleDateMs(metaMaxDate) : NaN;
    const cutStr = cutoffDateStr(metaMaxDate);
    const cutMs = cutStr ? parseFlexibleDateMs(cutStr) : NaN;

    // Parse YYQ#, YYYY-MM, YYYY-MM-DD to true numeric timestamps & clip forecast-only horizons (> maxDate) from historical overlap rebasing
    let clippedForecastCount = 0;
    const filteredSets = picked.map(item => {
      const normalized = (item.points || [])
        .map(p => {
          const ms = parseFlexibleDateMs(p.date);
          const iso = toIsoDateStr(p.date);
          return { rawDate: String(p.date), iso, ms, value: Number(p.value) };
        })
        .filter(p => Number.isFinite(p.ms) && Number.isFinite(p.value))
        .sort((a, b2) => a.ms - b2.ms);

      let pts = normalized;
      if (Number.isFinite(maxHistMs)) {
        const histOnly = pts.filter(p => p.ms <= maxHistMs + 86400000);
        if (histOnly.length >= 2) {
          if (histOnly.length < pts.length) clippedForecastCount += 1;
          pts = histOnly;
        }
      }
      if (Number.isFinite(cutMs)) {
        const windowed = pts.filter(p => p.ms >= cutMs);
        if (windowed.length >= 2) pts = windowed;
      }
      return { item, idx: catalog.indexOf(item), pts };
    }).filter(x => x.pts.length);
    if (!filteredSets.length) return;

    const commonStartMs = filteredSets.reduce((mx, x) => {
      const ms0 = x.pts[0].ms;
      return (!Number.isFinite(mx) || ms0 > mx) ? ms0 : mx;
    }, NaN);
    const commonStartIso = Number.isFinite(commonStartMs) ? new Date(commonStartMs).toISOString().slice(0, 10) : '';

    const normSeries = [];
    const baseDates = [];
    const guardedPctSeries = [];
    filteredSets.forEach(({ item, idx, pts }) => {
      // Allow 31-day tolerance for monthly/quarterly series anchoring to commonStartMs
      const isCoarse = pts.length >= 2 && ((pts[pts.length - 1].ms - pts[0].ms) / Math.max(1, pts.length - 1)) > 20 * 86400000;
      const tolMs = isCoarse ? 45 * 86400000 : 0;
      const aligned = pts.filter(p => p.ms >= commonStartMs - tolMs);
      const usePts = aligned.length >= 2 ? aligned : pts;
      const rawBase = usePts[0].value;
      const absBase = Math.abs(rawBase);
      // Explosion guard: avoid dividing near-zero or non-positive % rate series (e.g. taiwan_ew_yoy 0.57% -> 91%)
      const useAdditivePctGuard = (item.unit === '%' && (rawBase <= 0 || absBase < 2.0)) || absBase < 1e-9;
      if (useAdditivePctGuard) {
        guardedPctSeries.push(itemShort(item));
      }
      baseDates.push(`${itemShort(item)} (${usePts[0].rawDate}${useAdditivePctGuard ? (isEn ? ', pp-offset' : ', 百分点偏移') : ''})`);
      normSeries.push({
        name: itemLbl(item),
        endLabel: itemShort(item),
        color: seriesColor(item, idx),
        points: usePts.map(p => ({
          date: p.iso,
          value: useAdditivePctGuard ? (100 + (p.value - rawBase)) : ((p.value / absBase) * 100),
          extra: `(${p.rawDate} · ${isEn ? 'raw' : '原值'} ${Number(p.value).toFixed(2)}${item.unit || ''})`,
        })),
      });
    });

    C.renderLineChart(chartEl, {
      series: normSeries,
      endLabels: true,
      decimals: 1,
      yScale: STATE.sandboxScale,
      refLines: [{ value: 100, label: isEn ? 'Base 100' : '起点 100', color: '#6e685c', align: 'left' }],
      bridgeGaps: true,
      events: activeEvents('sandbox'),
      emptyText: isEn ? 'No overlapping data in current window' : '所选序列在当前时间窗口内无共同重叠数据',
    });
    const takeawayEl = document.getElementById('sandbox-takeaway');
    if (takeawayEl) {
      const perf = normSeries.map(s => {
        const last = s.points[s.points.length - 1];
        const chg = last ? (last.value - 100) : null;
        return { name: s.name, chg, lastVal: last ? last.value : null };
      }).filter(x => x.chg != null).sort((a, b2) => b2.chg - a.chg);
      const guardWarn = guardedPctSeries.length
        ? (isEn
            ? ` <span class="badge watch">Near-zero % guard: ${esc(guardedPctSeries.join(', '))} indexed as 100 + Δpp</span>`
            : ` <span class="badge watch">近零基数保护：${esc(guardedPctSeries.join('、'))} 改用 100+百分点变动以防除零放大</span>`)
        : '';
      if (perf.length >= 2) {
        const top = perf[0];
        const bot = perf[perf.length - 1];
        const spread = top.chg - bot.chg;
        const summaryParts = perf.map(p => `${p.name} ${fmtSigned(p.chg, 1)}`).join(' · ');
        takeawayEl.innerHTML = isEn
          ? `<strong>Cross-line read (rebased from ${esc(commonStartIso)} = 100):</strong> ${esc(summaryParts)}. Widest divergence: <strong>${esc(top.name)}</strong> vs. <strong>${esc(bot.name)}</strong> (${spread.toFixed(1)} index pts).${guardWarn}`
          : `<strong>跨线读数（自 ${esc(commonStartIso)} 同起点归一化）：</strong>${esc(summaryParts)}。最大分化来自 <strong>${esc(top.name)}</strong> 与 <strong>${esc(bot.name)}</strong>（累计剪刀差 ${spread.toFixed(1)} 个百分点）。${guardWarn}`;
      } else if (perf.length === 1) {
        takeawayEl.innerHTML = isEn
          ? `<strong>Cross-line read (since ${esc(commonStartIso)}):</strong> ${esc(perf[0].name)} cumulative change ${fmtSigned(perf[0].chg, 1)}; click chips below to compare additional series.${guardWarn}`
          : `<strong>跨线读数（自 ${esc(commonStartIso)}）：</strong>${esc(perf[0].name)} 累计变化 ${fmtSigned(perf[0].chg, 1)}；可点击下方标签叠加其他主线序列对照。${guardWarn}`;
      } else {
        takeawayEl.innerHTML = '';
      }
    }
    if (noteEl) {
      const clipTxt = clippedForecastCount > 0
        ? (isEn ? ` · Forecast horizons > ${metaMaxDate} clipped from historical rebasing` : ` · 已裁切 > ${metaMaxDate} 的远期预测段以对齐历史区间`)
        : '';
      noteEl.textContent = isEn
        ? `Common overlap start (= 100): ${commonStartIso} · Series: ${baseDates.join(' · ')}${clipTxt}.`
        : `共同重叠起点（= 100）：${commonStartIso} · 纳入序列：${baseDates.join(' · ')}${clipTxt}。`;
    }

    renderSandboxScarcityMatrix(sb.scarcityTransferMatrix || null);
    renderSandboxEarningsScorecard(sb.earningsTrackingScorecard || sb.earningsFalsificationScorecard || null);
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

    const fmtSpreadCell = raw => {
      const s = String(raw || '—');
      const parts = s.split(/\s*·\s*/).filter(Boolean);
      if (parts.length <= 1) return `<div class="s1-spread-main">${esc(s)}</div>`;
      return `<div class="s1-spread-main">${esc(parts[0])}</div><div class="s1-spread-sub">${esc(parts.slice(1).join(' · '))}</div>`;
    };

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
        <table id="s1-scarcity-table" class="s1-matrix-table">
          <colgroup>
            <col style="width:21%">
            <col style="width:15%">
            <col style="width:15%">
            <col style="width:17%">
            <col style="width:12%">
            <col style="width:20%">
          </colgroup>
          <thead>
            <tr>
              <th>${isEn ? 'Pair (Upstream → Downstream)' : '传导配对（上游卖水人 → 下游买单方）'}</th>
              <th>${isEn ? 'Upstream' : '上游读数'}</th>
              <th>${isEn ? 'Downstream' : '下游读数'}</th>
              <th>${isEn ? 'Core Spread' : '核心稀缺价差'}</th>
              <th>${isEn ? 'Transfer Status' : '转移状态'}</th>
              <th class="hide-sm">${isEn ? 'Inflection Watch' : '拐点判据与核查'}</th>
            </tr>
          </thead>
          <tbody>
            ${pairs.map(p => {
              const upLbl = isEn ? (p.upstreamLabelEn || p.upstreamLabel) : (p.upstreamLabel || p.upstreamLabelEn);
              const dnLbl = isEn ? (p.downstreamLabelEn || p.downstreamLabel) : (p.downstreamLabel || p.downstreamLabelEn);
              const stLbl = isEn ? (p.statusLabelEn || p.statusLabel) : (p.statusLabel || p.statusLabelEn);
              const upRd = isEn ? (p.upstreamReadingEn || p.upstreamReading || '—') : (p.upstreamReading || '—');
              const dnRd = isEn ? (p.downstreamReadingEn || p.downstreamReading || '—') : (p.downstreamReading || '—');
              const spRd = isEn ? (p.spreadReadingEn || p.spreadReading || '—') : (p.spreadReading || '—');
              const watchTxt = isEn ? (p.watchForEn || p.watchFor || '') : (p.watchFor || '');
              const tone = p.tone || 'watch';
              return `
                <tr class="s1-row tone-${esc(tone)}">
                  <td class="s1-pair-cell">
                    <div class="s1-pair-head">
                      <span class="s1-id-tag">${esc(p.id)}</span>
                      ${evTierBadgeHtml(p.evidenceBadge, isEn)}
                    </div>
                    <div class="s1-pair-up">${esc(upLbl)}</div>
                    <div class="s1-pair-dn">→ ${esc(dnLbl)}</div>
                  </td>
                  <td class="s1-metric-cell">${esc(upRd)}</td>
                  <td class="s1-metric-cell">${esc(dnRd)}</td>
                  <td class="s1-spread-cell">${fmtSpreadCell(spRd)}</td>
                  <td class="s1-status-cell"><span class="stance-state-pill tone-${esc(tone)}">${esc(stLbl)}</span></td>
                  <td class="hide-sm s1-watch-cell">
                    <div class="s1-watch-txt">${esc(watchTxt)}</div>
                    ${p.targetAnchor ? `<div class="s1-watch-foot"><button type="button" class="fracture-inspect-btn" data-scroll-target="${esc(p.targetAnchor)}">${isEn ? 'Inspect →' : '直达核查 →'}</button></div>` : ''}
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
    const steadyCount = counts.steady ?? counts.intact ?? 0;
    const pressureCount = counts.pressure ?? counts.watch ?? 0;
    const redlineCount = counts.redline ?? counts.falsified ?? 0;
    const totalCount = items.length || 1;
    const redPct = (redlineCount / totalCount) * 100;
    const warnPct = (pressureCount / totalCount) * 100;
    const okPct = Math.max(0, 100 - redPct - warnPct);

    const cleanStatusLabel = it => {
      if (isEn) {
        const rawEn = String(it.statusLabelEn || it.status || '');
        if (/^intact$/i.test(rawEn)) return 'Steady Trend';
        if (/^watch$/i.test(rawEn)) return 'Margin Pressure';
        if (/^falsified$/i.test(rawEn)) return 'Red Line Triggered';
        return rawEn;
      }
      const rawZh = String(it.statusLabelZh || it.status || '');
      if (rawZh === '未证伪' || rawZh === 'intact') return '趋势稳健';
      if (rawZh === '预警' || rawZh === 'watch') return '边际承压';
      if (rawZh === '触发证伪' || rawZh === 'falsified') return '红线触发';
      return rawZh.replace(/未证伪/g, '趋势稳健').replace(/触发证伪/g, '红线触发').replace(/证伪/g, '红线');
    };

    const activeFilter = host.dataset.s4Filter || 'all';
    const normTone = it => it.tone || (it.status === 'falsified' || it.status === 'redline' ? 'danger' : (it.status === 'intact' || it.status === 'steady' ? 'positive' : (it.status === 'watch' || it.status === 'pressure' ? 'watch' : 'neutral')));

    host.innerHTML = `
      <div class="card-head wrap-head">
        <div>
          <h3>${isEn ? 'Earnings Season Core Tracking & Current Judgment' : '财报季核心跟踪与当前判断'}</h3>
          <p class="card-sub">${isEn ? `As of ${sc.asOfDate || 'latest'} · Deterministic threshold ledger across CAPEX, FCF, cloud backlog, depreciation, silicon GM, power orders & credit.` : `截至 ${sc.asOfDate || '最新'} · 零主观确定性硬门槛台账，一目了然对照 8 项资本周期核心指标的当前状态、最新读数与转向观察点。`}</p>
        </div>
        <div class="seg-group" id="s4-filter-tabs" role="group" aria-label="${isEn ? 'Filter scorecard by status' : '按状态筛选跟踪项'}">
          <button type="button" data-s4-f="all" class="${activeFilter === 'all' ? 'active' : ''}">${isEn ? `All ${items.length}` : `全部 ${items.length}`}</button>
          <button type="button" data-s4-f="danger" class="${activeFilter === 'danger' ? 'active' : ''}">${isEn ? `Redline ${redlineCount}` : `红线触发 ${redlineCount}`}</button>
          <button type="button" data-s4-f="watch" class="${activeFilter === 'watch' ? 'active' : ''}">${isEn ? `Pressure ${pressureCount}` : `边际承压 ${pressureCount}`}</button>
          <button type="button" data-s4-f="positive" class="${activeFilter === 'positive' ? 'active' : ''}">${isEn ? `Steady ${steadyCount}` : `趋势稳健 ${steadyCount}`}</button>
        </div>
      </div>

      <div class="s4-meter-bar" aria-label="${isEn ? 'Scorecard status distribution' : '8 项跟踪状态分布'}">
        ${redPct > 0 ? `<div class="s4-meter-seg seg-danger" style="width:${redPct.toFixed(1)}%"></div>` : ''}
        ${warnPct > 0 ? `<div class="s4-meter-seg seg-watch" style="width:${warnPct.toFixed(1)}%"></div>` : ''}
        ${okPct > 0 ? `<div class="s4-meter-seg seg-positive" style="width:${okPct.toFixed(1)}%"></div>` : ''}
      </div>

      <div class="table-wrap s4-ledger-wrap">
        <table class="s4-ledger-table" id="s4-scorecard-grid">
          <colgroup>
            <col style="width:19%">
            <col style="width:10%">
            <col style="width:24%">
            <col style="width:26%">
            <col style="width:21%">
          </colgroup>
          <thead>
            <tr>
              <th>${isEn ? 'Tracked Signal' : '跟踪项'}</th>
              <th>${isEn ? 'Status' : '状态'}</th>
              <th>${isEn ? 'Latest Reading' : '最新读数'}</th>
              <th>${isEn ? 'Current Judgment' : '当前判断'}</th>
              <th class="hide-sm">${isEn ? 'Flip Trigger & Verify' : '转向观察点 / 底层验证'}</th>
            </tr>
          </thead>
          <tbody>
            ${items.map(it => {
              const title = isEn ? (it.titleEn || it.title) : (it.title || it.titleEn);
              const stLbl = cleanStatusLabel(it);
              const reading = isEn ? (it.readingEn || it.reading) : (it.reading || it.readingEn);
              const curRead = isEn
                ? (it.verdictEn || it.ruleIntactEn || it.verdict || it.ruleIntact || '—')
                : (it.verdict || it.ruleIntact || '—');
              const flipWatch = isEn
                ? (it.flipTriggerEn || it.ruleFalsifiedEn || it.flipTrigger || it.ruleFalsified || '—')
                : (it.flipTrigger || it.ruleFalsified || '—');
              const tone = normTone(it);
              const hiddenRow = activeFilter !== 'all' && tone !== activeFilter;
              const verdictCls = tone === 'danger' ? 's4-v-danger' : (tone === 'watch' ? 's4-v-watch' : 's4-v-positive');
              return `
                <tr class="v5-sc-tile s4-row tone-${esc(tone)}" data-scorecard-id="${esc(it.id)}" data-s4-tone="${esc(tone)}"${hiddenRow ? ' hidden' : ''}>
                  <td class="s4-item-cell">
                    <div class="s4-item-top">
                      <span class="s1-id-tag">${esc(it.id)}</span>
                      ${evTierBadgeHtml(it.evidenceBadge, isEn)}
                    </div>
                    <div class="s4-item-title">${esc(title)}</div>
                  </td>
                  <td class="s4-status-cell">
                    <span class="stance-state-pill tone-${esc(tone)}">${esc(stLbl)}</span>
                  </td>
                  <td class="s4-reading-cell">${esc(reading || '—')}</td>
                  <td class="s4-verdict-cell ${verdictCls}">${esc(curRead)}</td>
                  <td class="hide-sm s4-flip-cell">
                    <div class="s4-flip-txt">${esc(flipWatch)}</div>
                    ${it.targetAnchor ? `<div class="s4-flip-foot"><button type="button" class="fracture-inspect-btn" data-scroll-target="${esc(it.targetAnchor)}">${isEn ? 'Verify →' : '底层验证 →'}</button></div>` : ''}
                  </td>
                </tr>
              `;
            }).join('')}
          </tbody>
        </table>
      </div>
    `;

    const fWrap = document.getElementById('s4-filter-tabs');
    if (fWrap) {
      fWrap.addEventListener('click', e => {
        const btn = e.target.closest('button[data-s4-f]');
        if (!btn) return;
        const f = btn.getAttribute('data-s4-f') || 'all';
        host.dataset.s4Filter = f;
        fWrap.querySelectorAll('button[data-s4-f]').forEach(b => b.classList.toggle('active', b === btn));
        host.querySelectorAll('#s4-scorecard-grid tbody tr.v5-sc-tile').forEach(tr => {
          const t = tr.getAttribute('data-s4-tone') || '';
          tr.hidden = (f !== 'all' && t !== f);
        });
      });
    }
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
      const targetId = String(options.scrollTarget).replace(/^#/, '');
      if (targetId === 'full-seesaw-card' || targetId === 'full-seesaw-slot') {
        const det = document.getElementById('full-seesaw-collapse');
        if (det) det.open = true;
      }
      const targetEl = document.getElementById(targetId);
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
        if (isEnLang()) applyI18n(document.getElementById('section-b1'));
        return;
      }

      // B1 dynamic sub-controls (compare sub-toggle & payback util)
      const cmpBtn = e.target.closest('#b1-compare-sub button[data-sub]');
      if (cmpBtn) {
        STATE.b1CompareSub = cmpBtn.getAttribute('data-sub');
        renderB1Desk();
        if (isEnLang()) applyI18n(document.getElementById('section-b1'));
        return;
      }
      const utilBtn = e.target.closest('#b1-util-tabs button[data-util]');
      if (utilBtn) {
        STATE.b1PaybackUtil = Number(utilBtn.getAttribute('data-util'));
        renderB1Desk();
        if (isEnLang()) applyI18n(document.getElementById('section-b1'));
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
    bindSeg('a6-chart-toggle', 'data-a6-chart', v => { STATE.a6ChartView = v; renderA6MemoryDesk((STORE.lineA || {}).a6MemoryPriceDesk || {}); });

    // Line B controls
    bindSeg('b1-mode-tabs', 'data-mode', v => { STATE.b1Mode = v; syncStateToUrl(); renderB1Desk(); });
    bindSeg('b1-view-tabs', 'data-view', v => { STATE.b1View = v; syncStateToUrl(); renderB1Desk(); });
    const histCb = document.getElementById('b1-show-history');
    if (histCb) histCb.addEventListener('change', () => {
      STATE.b1ShowHistory = histCb.checked;
      syncStateToUrl();
      renderB1Desk();
      if (isEnLang()) applyI18n(document.getElementById('section-b1'));
    });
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
      if (isEnLang()) applyI18n(document.getElementById('line-b'));
    });

    // Line C controls
    bindSeg('c1-view-tabs', 'data-view', v => { STATE.c1View = v; syncStateToUrl(); renderC1Scissors(); });
    bindSeg('c1-window-tabs', 'data-win', v => { STATE.c1Window = v; syncStateToUrl(); renderC1Scissors(); });
    bindSeg('c1-scale-tabs', 'data-scale', v => { STATE.c1Scale = v; renderC1Scissors(); });
    bindSeg('c2-view-tabs', 'data-view', v => { STATE.c2View = v; renderC2Matrix(); });
    bindSeg('c2-util-tabs', 'data-util', v => {
      if (STATE.c2PoolMode !== 'elastic') return;
      STATE.c2Util = Number(v);
      syncControlsFromState();
      syncStateToUrl();
      renderC2Matrix();
    });
    bindSeg('c2-hw-tabs', 'data-hw', v => { STATE.c2Hw = v; syncStateToUrl(); renderC2Matrix(); });
    bindSeg('c2-pool-tabs', 'data-pool', v => {
      STATE.c2PoolMode = v;
      if (v !== 'elastic') STATE.c2Util = 60;
      syncControlsFromState();
      syncStateToUrl();
      renderC2Matrix();
    });
    const gbCb = document.getElementById('c2-gb300-toggle');
    if (gbCb) gbCb.addEventListener('change', () => {
      STATE.c2ShowGb300 = gbCb.checked;
      renderC2Matrix();
      if (isEnLang()) applyI18n(document.getElementById('section-c2'));
    });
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
      const mcpCopyBtn = e.target.closest('[data-mcp-copy]');
      if (mcpCopyBtn) {
        const key = mcpCopyBtn.getAttribute('data-mcp-copy');
        const payload = getMcpCopyPayload(key);
        if (payload) copyTextWithToast(payload.text, payload.toast);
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
    if (['pipeline', 'drift', 'permitting'].includes(a3v)) STATE.a3View = a3v;
    else if (a3v === 'friction') STATE.a3View = 'permitting';
    const a4t = params.get('a4t');
    if (['inventory', 'equipment'].includes(a4t)) STATE.a4Tab = a4t;
    else if (a4t === 'bullwhip') { STATE.a4Tab = 'equipment'; STATE.a4EqView = 'qoq'; }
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
    const c1win = params.get('c1win');
    if (['90D', '105D', '6M*'].includes(c1win)) STATE.c1Window = c1win;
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
    if (['share', 'mcp_vs_direct', 'volume'].includes(c4b)) STATE.c4bFilter = c4b;
    else if (c4b === 'eco_proxy') STATE.c4bFilter = 'share';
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
    syncSeg('a6-chart-toggle', 'data-a6-chart', STATE.a6ChartView);
    syncSeg('b1-mode-tabs', 'data-mode', STATE.b1Mode);
    syncSeg('b1-view-tabs', 'data-view', STATE.b1View);
    syncSeg('b2-view-tabs', 'data-view', STATE.b2View);
    syncSeg('b2-gpu-tabs', 'data-gpu', STATE.b2Gpu);
    syncSeg('b2-unit-tabs', 'data-unit', STATE.b2Unit);
    syncSeg('b3-view-tabs', 'data-view', STATE.b3View);
    syncSeg('b4b-metric-tabs', 'data-metric', STATE.b4bMetric);
    syncSeg('c1-view-tabs', 'data-view', STATE.c1View);
    syncSeg('c1-window-tabs', 'data-win', STATE.c1Window);
    syncSeg('c2-hw-tabs', 'data-hw', STATE.c2Hw);
    syncSeg('c2-util-tabs', 'data-util', STATE.c2Util);
    syncSeg('c2-pool-tabs', 'data-pool', STATE.c2PoolMode);
    syncSeg('c4b-filter-tabs', 'data-cat', STATE.c4bFilter);
    syncSeg('sandbox-presets', 'data-preset', STATE.sandboxPreset);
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
      if (STATE.c1Window !== DEFAULT_STATE_SNAPSHOT.c1Window) p.set('c1win', STATE.c1Window);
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

  const MCP_LIVE_ENDPOINT = 'https://trackerv2-git-main-angusggsimids-projects.vercel.app/api/mcp';

  function getMcpCopyPayload(key) {
    if (key === 'endpoint') {
      return { text: MCP_LIVE_ENDPOINT, toast: '已复制 MCP 端点地址' };
    }
    if (key === 'claude-cli') {
      return {
        text: `claude mcp add --transport http ai-compute-monitor ${MCP_LIVE_ENDPOINT}`,
        toast: '已复制 Claude Code 接入命令',
      };
    }
    if (key === 'client-json') {
      return {
        text: JSON.stringify(
          {
            mcpServers: {
              'ai-compute-monitor': {
                type: 'http',
                url: MCP_LIVE_ENDPOINT,
              },
            },
          },
          null,
          2
        ),
        toast: '已复制 MCP 客户端 JSON 配置',
      };
    }
    return null;
  }

  function renderMcpDrawerBody(isEn, cov) {
    const meta = (STORE && STORE.summary && STORE.summary.meta) || {};
    const asOf = meta.maxDate || meta.landscapeAsOf || 'latest';
    const cliSnippet = `claude mcp add --transport http ai-compute-monitor ${MCP_LIVE_ENDPOINT}`;
    const jsonSnippet = JSON.stringify(
      {
        mcpServers: {
          'ai-compute-monitor': {
            type: 'http',
            url: MCP_LIVE_ENDPOINT,
          },
        },
      },
      null,
      2
    );

    const toolGroups = [
      {
        label: isEn ? 'MACRO & CYCLE (3)' : '宏观结论与周期诊断 (3)',
        items: [
          {
            name: 'get_macro_summary',
            zh: '30 秒宏观总判断、双期限罗盘（0–2Q 执行 vs 3–8Q 资本约束）、四时钟、7 日异动与事件锚点。',
            en: 'Live 30-second macro verdict, Dual-Horizon Compass (0-2Q vs 3-8Q), four cycle clocks, 7D What Changed, and event anchors.',
          },
          {
            name: 'get_cycle_diagnostics_and_scorecard',
            zh: 'F1–F4 跨层撕裂卡片、S1 五对稀缺税转移矩阵、S4 季报证伪计分板 (Q1–Q8) 与近期状态跃迁。',
            en: 'F1-F4 Cycle Fracture Cards, S1 5-pair Scarcity Transfer Matrix, S4 Q1-Q8 Earnings Scorecard, and audited state transitions.',
          },
          {
            name: 'get_data_coverage_and_health',
            zh: '24 项指标覆盖与已知盲区、19 个自动化采集器健康状态、已拒源清单与 9 条硬性口径护栏。',
            en: '24-indicator coverage & blind spots, 19 collector health statuses, rejected sources log, and 9 mandatory semantic guardrails.',
          },
        ],
      },
      {
        label: isEn ? 'LINE A · UPSTREAM PHYSICAL SUPPLY (1)' : '主线 A · 上游物理供给与存储 (1)',
        items: [
          {
            name: 'get_supply_chain_and_memory',
            zh: 'A1 台系 15 股 4 环节月营收、A2/A5 芯片出货与供电错配、A3 电网审批、A4 SEC 库存/设备订单、A6 多区域存储价。',
            en: 'A1 Taiwan 15-stock 4-link monthly sales, A2/A5 silicon-vs-power mismatch, A3 EIA grid permitting, A4 SEC DIO/WFE, and A6 global memory spot/contract desk.',
          },
        ],
      },
      {
        label: isEn ? 'LINE B · COMPUTE PRICING, CAPEX & CREDIT (3)' : '主线 B · 算力定价、巨头开支与信用 (3)',
        items: [
          {
            name: 'get_gpu_pricing_and_basis',
            zh: 'B1 标杆 5 卡（H100/H200/B200/B300/A100）挂牌与竞价中位、36 个月回本、B2 Ornn 实成交基差与 1 年期合约。',
            en: 'B1 5-GPU Tier-1 on-demand/spot medians & 36M payback, B2 Ornn real-deal vs public-list basis, 1Y term structure, and vintage cannibalization.',
          },
          {
            name: 'get_gpu_availability',
            zh: 'B3 双源交叉有卡率、GrabGPU 挂牌-在库缺货溢价率，以及 GPUPerHour 挂单深度。',
            en: 'B3 dual-source in-stock availability rates, GrabGPU listed-vs-in-stock scarcity gap, and GPUPerHour orderbook depth.',
          },
          {
            name: 'get_hyperscaler_capex_and_credit',
            zh: 'B4/B5 四大/五大云厂 CAPEX 与扣租赁 FCF、分家隐性租赁、8 季折旧悬崖，及 B6 信用利差与高杠杆算力云债务。',
            en: 'B4/B5 Big-4/Big-5 CAPEX & ex-lease FCF, non-summable lease exposure, 8Q D&A cliff, plus B6 FRED OAS credit spreads & isolated Neocloud debt.',
          },
        ],
      },
      {
        label: isEn ? 'LINE C · TOKEN ECONOMICS & APP MARGIN (1)' : '主线 C · Token 经济与推理盈利 (1)',
        items: [
          {
            name: 'get_token_economics_and_margins',
            zh: 'C1 算力 vs Token 90D 剪刀差、C2 自建/租卡推理毛利矩阵、C3 52 周消费走廊与降价拆解、C4a/C4b/C4c 台账。',
            en: 'C1 compute-vs-token 90D scissors, C2 owned vs rented inference margins, C3 spend corridor & deflation waterfall, C4a revisions, C4b App ROI & C4c SDK proxies.',
          },
        ],
      },
      {
        label: isEn ? 'ANALYTICAL & SIMULATOR TOOLS (5)' : '分析引擎、证伪与交互推演 (5)',
        items: [
          {
            name: 'run_seesaw_stress_test',
            zh: 'Scene 05 算力-应用跷跷板确定性推演（匹配 C2/B1 精确口径）：36 月回本线、加权租卡毛利、闭式保本租金上限与分模型损益。',
            en: 'Deterministic Scene 05 Compute-vs-App Seesaw simulator (canonical C2/B1 math): 36M payback redline, weighted rental GM, closed-form breakeven rent, and per-model P&L.',
          },
          {
            name: 'audit_external_claim',
            zh: '零幻觉买方核查器：将卖方研报/媒体论断确定性映射至全站实测指标，返回支持/反证信号、盲区与适用护栏。',
            en: 'Deterministic skeptical buy-side fact-checker: maps any sell-side or media claim to live quantitative supporting/contradicting signals, blind spots, and guardrails.',
          },
          {
            name: 'get_provider_and_gpu_quotes',
            zh: '按卡型、云商层级（Tier-1/2/云巨头/市集）、按需/竞价与在库状态检索细粒度 SKU 报价与云商汇总。',
            en: 'Granular provider/SKU GPU quote lookup across prices.json, price-index.json & providers.json with tier, billing mode, in-stock filter, and provider stats.',
          },
          {
            name: 'compare_time_series',
            zh: '跨主线对齐时序提取（内置剪刀差/供给-租金/5卡代际预设或自定义序列），支持起点=100 归化、区间涨跌与下采样。',
            en: 'Compact aligned cross-line time series & period deltas (built-in presets or custom series_ids) with optional base-100 rebasing and clean downsampling.',
          },
          {
            name: 'get_regime_diff_and_changelog',
            zh: '实时「最近变了什么」审计轨迹：聚合四时钟/信用体制跃迁、周度算力指数变更日志与 7 日核心异动。',
            en: 'Live "What Changed" audit trail across thesis/credit transitions, weekly GPU price-index changelog, and 7D summary diffs.',
          },
        ],
      },
    ];

    const prompts = [
      {
        name: 'weekly_buy_side_briefing',
        args: 'lang (zh|en)',
        zh: '基于全站实时数据生成机构买方周度 AI 算力周期投委会简报。',
        en: 'Generate an institutional buy-side weekly AI Compute Economics IC briefing grounded strictly in live data.',
      },
      {
        name: 'fact_check_sell_side_report',
        args: 'claim, source_name, lang',
        zh: '用实测多维数据对卖方研报、媒体或行业通讯论断执行审慎证伪核查。',
        en: 'Skeptically fact-check a sell-side, media, or newsletter claim against live monitor quantitative evidence.',
      },
      {
        name: 'gpu_unit_economics_deep_dive',
        args: 'gpu, target_rent_usd_hr',
        zh: '运行单卡代际单位经济与跷跷板深拆（回本红线、保本租金、自建 vs 租卡毛利、云商报价）。',
        en: 'Run a full GPU vintage unit-economics & cloud-vs-app seesaw deep dive (payback redline, breakeven rent, margins, quotes).',
      },
      {
        name: 'earnings_season_redline_check',
        args: 'company, lang',
        zh: '对照 Q1–Q8 季报证伪计分板、云厂扣租赁 FCF、折旧悬崖与算力云信用红线核验财报。',
        en: 'Audit upcoming or reported earnings against the Q1-Q8 falsification scorecard, Big-4/Big-5 FCF, D&A cliff, and credit redlines.',
      },
    ];

    const resources = [
      { uri: 'ai-compute://llms.txt', zh: '实时日期化的 AI Agent 契约与 9 条口径护栏', en: 'Live-dated AI agent contract & 9 semantic guardrails' },
      { uri: 'ai-compute://feed.xml', zh: 'RSS 2.0 周期跃迁与周一简报订阅源', en: 'RSS 2.0 state transitions & weekly Monday digest' },
      { uri: 'ai-compute://data/manifest.json', zh: 'Schema 元数据、数据截止日与字段可用性声明', en: 'Schema metadata, data_as_of cutoff & field availability' },
      { uri: 'ai-compute://data/summary.json', zh: '30 秒宏观总判断、双期限罗盘与四时钟', en: '30-second macro verdict, Dual-Horizon Compass & clocks' },
      { uri: 'ai-compute://data/coverage.json', zh: '24 项指标覆盖、盲区、19 采集器健康与已拒源', en: '24 indicators, blind spots, 19 collectors & rejected sources' },
      { uri: 'ai-compute://data/transitions.json', zh: '经日历抖动过滤的四时钟与信用体制跃迁台账', en: 'Audited four-clock & credit-regime state transitions' },
      { uri: 'ai-compute://data/sandbox.json', zh: '跨主线归化时序、F1–F4 撕裂卡与 S1/S4 矩阵', en: 'Cross-line normalized series, F1-F4 fractures & S1/S4' },
      { uri: 'ai-compute://data/providers.json', zh: '算力云商层级分类与报价覆盖元信息', en: 'Cloud provider tier taxonomy & quote coverage metadata' },
      {
        uri: 'ai-compute://data/price-index/{gpu}.json',
        tag: isEn ? 'URI Template' : 'URI 模板',
        zh: '按卡型提取链式周度与固定样本月度价格指数（支持 h100 / h200 / b200 / b300 / a100 / gh200 / l40s / mi300x / rtx-4090 / rtx-5090 / rtx-pro-6000）。',
        en: 'Chain-linked weekly & fixed-panel monthly GPU supply price index by slug (h100, h200, b200, b300, a100, gh200, l40s, mi300x, rtx-4090, rtx-5090, rtx-pro-6000).',
      },
    ];

    const guardrails = isEn ? [
      'NEVER sum off-balance-sheet lease/purchase commitments across Big-4 hyperscalers (B5); accounting definitions differ per issuer.',
      'NEVER mix single-quarter FCF/CAPEX ratios (B4b chart) with TTM 4-quarter rolling totals (B5 scorecard / top chips).',
      'NEVER sum listed Neocloud debt/CAPEX (B6: CRWV/IREN/APLD/CORZ) with Big-4 Hyperscalers (B4/B5); they sit on different balance sheets.',
      'NEVER equate C4c developer SDK downloads (npm/PyPI) or OpenRouter token volume with paid USD application revenue or GAAP ARR.',
      'NEVER splice the frozen 2023-2026 historical GPU anchor (2023-01..2026-06) into the live self-collected daily neocloud index (2026-07+) as one continuous methodology.',
      'NEVER extrapolate A5 101-frontier-campus power ratios to total grid/colocation power supply.',
      'NEVER treat 3Y/4Y Big-5 economic D&A cliff sensitivity curves as retrospective US GAAP restatements (ASC 250-10-45-17 is strictly prospective).',
      'NEVER equate FP4/FP8 frontier MoE inference stranding on H100/H200 with zero residual value in training/fine-tuning workloads.',
      'NEVER present the M1 parametric caching bridge (proxy) as observed historical OpenRouter cache hit rates, and NEVER sum MW/GW across sumForbidden tables.',
    ] : [
      '严禁跨四大云厂直接加总表外租赁与采购承诺（B5）：各家会计口径与披露边界不同。',
      '严禁混拼单季口径（B4b 折线图）与近 4 季滚动 TTM 口径（B5 计分板与顶部汇总）。',
      '严禁将上市高杠杆算力云债务/开支（B6：CRWV/IREN/APLD/CORZ）与四大云厂（B4/B5）合并加总。',
      '严禁将 C4c 开发者 SDK 下载量（npm/PyPI）或 OpenRouter Token 流量等同于付费美元应用收入或 GAAP ARR。',
      '严禁将冻结的 2023–2026 历史 GPU 锚（2023-01..2026-06）与 2026-07 起自采日频指数无缝拼接为同一口径。',
      '严禁将 A5 101 座前沿园区耗电比外推为全社会电网或全部托管机房的供电供给。',
      '严禁将 3Y/4Y 五大云厂经济折旧悬崖曲线解读为美国会计准则追溯重述（ASC 250-10-45-17 严格前瞻适用）。',
      '严禁将 H100/H200 在 FP4/FP8 前沿 MoE 推理上的搁浅等同于其在训练与微调场景残值为零。',
      '严禁将 M1 参量缓存折价桥（代理）包装为观测历史缓存命中率，严禁对标注 sumForbidden 的 MW/GW 跨行加总。',
    ];

    const colSum = (cov && cov.summary) || {};
    return `
      <div class="mcp-panel">
        <div class="mcp-intro-box">
          <h3 class="mcp-intro-title">${isEn ? 'Public Read-Only MCP Server (Streamable HTTP · Zero Auth)' : '公开只读 MCP 服务（Streamable HTTP · 零鉴权）'}</h3>
          <p class="mcp-intro-desc">${isEn
            ? 'Connect Claude Code, Cursor, Claude Desktop, or Antigravity directly to live automated monitor datasets. Every tool call returns compact JSON (<70 KB) with a uniform _meta provenance & guardrail envelope.'
            : '支持 Claude Code、Cursor、Claude Desktop 与 Antigravity 一键直连本监测器实测数据。每次工具调用均返回紧凑 JSON（<70 KB）并附统一 _meta 溯源与口径护栏信封。'}</p>
          <div class="mcp-meta-row">
            <span class="chip accent">v2.0.0</span>
            <span class="chip up">${isEn ? 'Zero Auth · Read-Only' : '零鉴权 · 纯只读'}</span>
            <span class="chip">${isEn ? '13 Tools' : '13 个工具'}</span>
            <span class="chip">${isEn ? '4 Prompts' : '4 个内置提示'}</span>
            <span class="chip">${isEn ? '8 Resources + 1 Template' : '8 个资源 + 1 模板'}</span>
            <span class="chip">${isEn ? `Data As Of ${esc(asOf)}` : `数据截至 ${esc(asOf)}`}</span>
            ${colSum.totalCollectors ? `<span class="chip">${isEn ? `${colSum.healthyCollectors || 0}/${colSum.totalCollectors} Collectors` : `${colSum.healthyCollectors || 0}/${colSum.totalCollectors} 采集器就绪`}</span>` : ''}
          </div>
        </div>

        <div class="mcp-block">
          <div class="mcp-block-head">
            <h4 class="mcp-block-title">${isEn ? 'Live Endpoint' : '实时接入端点'}</h4>
            <span class="mcp-block-meta">${isEn ? 'GET Discovery · POST JSON-RPC 2.0' : 'GET 自发现 · POST JSON-RPC 2.0'}</span>
          </div>
          <div class="mcp-endpoint-box">
            <code class="mcp-endpoint-url">${esc(MCP_LIVE_ENDPOINT)}</code>
            <div class="mcp-endpoint-actions">
              <button type="button" class="btn-outline mcp-copy-btn" data-mcp-copy="endpoint">${isEn ? 'Copy URL' : '复制地址'}</button>
              <a class="btn-outline mcp-copy-btn" href="${esc(MCP_LIVE_ENDPOINT)}" target="_blank" rel="noopener">${isEn ? 'Inspect ↗' : '查看 ↗'}</a>
            </div>
          </div>
        </div>

        <div class="mcp-block">
          <div class="mcp-block-head">
            <h4 class="mcp-block-title">${isEn ? 'Quick Client Setup' : '一键客户端配置'}</h4>
            <span class="mcp-block-meta">${isEn ? 'Copy & paste · No API key' : '复制即用 · 无需密钥'}</span>
          </div>
          <div class="mcp-snippet-stack">
            <div class="mcp-snippet-card">
              <div class="mcp-snippet-head">
                <span class="mcp-snippet-label">Claude Code CLI</span>
                <button type="button" class="btn-outline mcp-copy-btn" data-mcp-copy="claude-cli">${isEn ? 'Copy CLI' : '复制命令'}</button>
              </div>
              <pre class="mcp-code-pre">${esc(cliSnippet)}</pre>
            </div>
            <div class="mcp-snippet-card">
              <div class="mcp-snippet-head">
                <span class="mcp-snippet-label">${isEn ? 'Cursor / Claude Desktop / Antigravity JSON' : 'Cursor / Claude Desktop / Antigravity JSON 配置'}</span>
                <button type="button" class="btn-outline mcp-copy-btn" data-mcp-copy="client-json">${isEn ? 'Copy JSON' : '复制 JSON'}</button>
              </div>
              <pre class="mcp-code-pre">${esc(jsonSnippet)}</pre>
            </div>
          </div>
        </div>

        <div class="mcp-block">
          <div class="mcp-block-head">
            <h4 class="mcp-block-title">${isEn ? '13 Read-Only Tools' : '13 个只读查询与分析工具'}</h4>
            <span class="mcp-block-meta">${isEn ? 'Uniform _meta provenance envelope' : '统一 _meta 溯源信封'}</span>
          </div>
          ${toolGroups.map(grp => `
            <div class="mcp-group">
              <div class="mcp-group-label">${esc(grp.label)}</div>
              <div class="mcp-item-list">
                ${grp.items.map(item => `
                  <div class="mcp-item-row">
                    <span class="mcp-item-name">${esc(item.name)}</span>
                    <span class="mcp-item-desc">${esc(isEn ? item.en : item.zh)}</span>
                  </div>
                `).join('')}
              </div>
            </div>
          `).join('')}
        </div>

        <div class="mcp-block">
          <div class="mcp-block-head">
            <h4 class="mcp-block-title">${isEn ? '4 Built-in Research Prompts' : '4 个内置买方研究提示词 (Prompts)'}</h4>
            <span class="mcp-block-meta">prompts/list · prompts/get</span>
          </div>
          <div class="mcp-item-list">
            ${prompts.map(p => `
              <div class="mcp-item-row">
                <span class="mcp-item-name">${esc(p.name)}<span class="mcp-item-args">${esc(p.args)}</span></span>
                <span class="mcp-item-desc">${esc(isEn ? p.en : p.zh)}</span>
              </div>
            `).join('')}
          </div>
        </div>

        <div class="mcp-block">
          <div class="mcp-block-head">
            <h4 class="mcp-block-title">${isEn ? '8 Resources + 1 URI Template' : '8 个静态资源 + 1 个 URI 模板'}</h4>
            <span class="mcp-block-meta">resources/list · templates/list</span>
          </div>
          <div class="mcp-item-list">
            ${resources.map(r => `
              <div class="mcp-item-row mcp-res-row">
                <span class="mcp-item-name">${esc(r.uri)}${r.tag ? `<span class="mcp-item-args">${esc(r.tag)}</span>` : ''}</span>
                <span class="mcp-item-desc">${esc(isEn ? r.en : r.zh)}</span>
              </div>
            `).join('')}
          </div>
        </div>

        <div class="mcp-guardrail-box">
          <div class="mcp-guardrail-title">${isEn ? 'Zero-Auth Read-Only Boundary & 9 Mandatory Semantic Guardrails' : '零鉴权只读边界与 9 条强制口径护栏'}</div>
          <p class="mcp-guardrail-sub">${isEn
            ? 'Strictly read-only (no write mutations, no user secrets, 32 KB request cap, max 10 JSON-RPC batch items). All LLM consumers must enforce these 9 non-negotiable accounting & methodology boundaries:'
            : '严格只读公开服务（无写操作、无用户凭证、单次请求上限 32 KB、批处理上限 10 条）。所有接入的 AI Agent 必须严守以下 9 条不可违背的会计与口径边界：'}</p>
          <ol class="mcp-guardrail-list">
            ${guardrails.map(g => `<li>${esc(g)}</li>`).join('')}
          </ol>
        </div>
      </div>
    `;
  }

  function openCoverageDrawer(tab) {
    if (tab && ['indicators', 'collectors', 'rejected', 'mcp'].includes(tab)) {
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
    const isEn = isEnLang();
    const cov = (STORE && STORE.coverage) || {};
    const sum = cov.summary || {};
    const kpiEl = document.getElementById('coverage-kpi-strip');
    const bodyEl = document.getElementById('coverage-drawer-body');
    if (!bodyEl) return;

    if (kpiEl) {
      kpiEl.innerHTML = isEn ? [
        `<span class="chip accent">Tracking ${sum.totalIndicators || 0} Indicators</span>`,
        `<span class="chip up">Measured ${sum.fullCount || 0}</span>`,
        `<span class="chip warn">Partial ${sum.partialCount || 0}</span>`,
        `<span class="chip">Proxy ${sum.proxyCount || 0}</span>`,
        `<span class="chip manual-chip">Manual ${sum.manualCount || 0}</span>`,
        `<span class="chip">Collectors ${sum.healthyCollectors || 0}/${sum.totalCollectors || 0} Ready</span>`,
        `<span class="chip">${sum.rejectedCount || 0} Rejected Sources</span>`,
        cov.registryVersion ? `<span class="chip">Registry ${esc(cov.registryVersion)}</span>` : '',
      ].filter(Boolean).join('') : [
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
      const statusLabel = s => isEn
        ? (s === 'full' ? 'Measured' : (s === 'partial' ? 'Partial' : (s === 'manual' ? 'Manual' : 'Proxy')))
        : (s === 'full' ? '完整实测' : (s === 'partial' ? '部分覆盖' : (s === 'manual' ? '人工核验' : '代理推断')));
      const inds = cov.indicators || [];
      bodyEl.innerHTML = inds.map(ind => {
        const title = isEn ? (ind.titleEn || ind.title || '') : (ind.title || '');
        const freq = isEn ? (ind.frequencyEn || ind.frequency || '') : (ind.frequency || '');
        const desc = isEn ? (ind.whatItShowsEn || ind.whatItShows || '') : (ind.whatItShows || '');
        const bsList = isEn
          ? ((ind.blindSpotsEn && ind.blindSpotsEn.length) ? ind.blindSpotsEn : (ind.blindSpots || []))
          : (ind.blindSpots || []);
        return `
        <div class="cov-item">
          <div class="cov-item-head">
            <span class="cov-item-title">${esc(ind.code || '')} · ${esc(title)}</span>
            <span style="display:inline-flex;gap:6px;align-items:center">
              <span style="font-family:var(--font-mono);font-size:10.5px;color:var(--ink-3)">${esc(freq)}</span>
              <span class="cov-status-pill ${esc(ind.status || 'partial')}">${esc(statusLabel(ind.status))}</span>
            </span>
          </div>
          <div class="cov-item-desc">${esc(desc)}</div>
          ${bsList.length ? `
            <ul class="cov-blind-list">
              ${bsList.map(bs => `<li>${isEn ? 'Blind Spot / Scope: ' : '盲区/边界：'}${esc(bs)}</li>`).join('')}
            </ul>
          ` : ''}
        </div>
      `;
      }).join('') || `<div class="note-muted">${isEn ? 'No coverage registry available' : '暂无覆盖清单'}</div>`;
    } else if (STATE.coverageTab === 'collectors') {
      const cols = cov.collectors || [];
      bodyEl.innerHTML = `
        <div class="note-muted" style="margin-bottom:8px">${isEn
          ? `Latest build: ${esc(cov.generatedAt || '—')} · Blocking failures halt auto-deploy; non-blocking sources retain last-known-good.`
          : `最近发布构建：${esc(cov.generatedAt || '—')} · 阻塞源异常会拦截自动部署，非阻塞积累源保留 last-known-good 并如实标注。`}</div>
        <div class="table-wrap compact-table">
          <table>
            <thead><tr><th>${isEn ? 'Collector' : '采集器'}</th><th>${isEn ? 'Status' : '状态'}</th><th>${isEn ? 'Type' : '类型'}</th><th>${isEn ? 'Latest Data' : '最新数据日'}</th><th class="num">${isEn ? 'Alerts' : '告警'}</th></tr></thead>
            <tbody>
              ${cols.map(c => `
                <tr>
                  <td style="font-family:var(--font-mono);font-size:11.5px"><strong>${esc(c.source)}</strong></td>
                  <td><span class="badge ${c.healthy ? 'confirmed' : 'watch'}">${esc(c.status)}</span></td>
                  <td>${isEn ? (c.blocking ? 'Blocking Core' : 'Non-Blocking') : (c.blocking ? '核心阻塞' : '非阻塞信息源')}</td>
                  <td style="font-family:var(--font-mono);font-size:11.5px">${esc(c.lastDataDate || '—')}${c.staleDays ? (isEn ? ` (${c.staleDays}d lag)` : ` (滞后${c.staleDays}天)`) : ''}</td>
                  <td class="num">${c.warningCount || 0}</td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      `;
    } else if (STATE.coverageTab === 'mcp') {
      bodyEl.innerHTML = renderMcpDrawerBody(isEn, cov);
    } else {
      const rej = cov.rejectedSources || [];
      const meta = (STORE && STORE.summary && STORE.summary.meta) || {};
      bodyEl.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px;padding:8px 10px;background:var(--surface-alt);border:1px solid var(--border)">
          <span style="font-size:12px"><strong>${isEn ? 'Methodology: ' : '方法论版本：'}</strong><code>${esc(meta.methodologyVersion || 'v4')}</code> · ${isEn ? 'Registry' : '清单版本'} <code>${esc(cov.registryVersion || '')}</code></span>
          <button type="button" class="btn-outline" data-copy-citation="1" style="font-size:11.5px;padding:4px 9px">${isEn ? 'Copy Standard Citation' : '复制标准引用口径'}</button>
        </div>
        <div class="sub-label" style="margin-bottom:6px">${isEn ? 'Evaluated & Rejected Sources (Compliance / Hygiene Log)' : '经评估后主动拒绝的数据源（合规 / 口径防污染记录）'}</div>
        ${rej.map(r => `
          <div class="cov-item">
            <div class="cov-item-head">
              <span class="cov-item-title">${esc(isEn ? (r.nameEn || r.name || '') : (r.name || ''))}</span>
              <span style="font-family:var(--font-mono);font-size:10.5px;color:var(--ink-3)">${esc(isEn ? (r.categoryEn || r.category || '') : (r.category || ''))} · ${isEn ? 'Checked' : '核查'} ${esc(r.checkedDate || '')}</span>
            </div>
            <div class="cov-item-desc">${esc(isEn ? (r.reasonEn || r.reason || '') : (r.reason || ''))}</div>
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
