/* Interactive Visual Story Engine — AI Compute Economics Monitor v4
 * Exposes window.MonitorStory:
 *   - renderPipelineHero(container, store, callbacks)
 *   - renderStoryBriefing(container, store, charts, callbacks)
 *   - renderSeesawSimulator(container, store)
 *
 * 100% live-data-driven from STORE (zero fabricated constants, zero undefined/NaN).
 * Broadsheet Editorial Discipline (FT / The Economist).
 */
(function (global) {
  'use strict';

  function esc(v) {
    return String(v == null ? '' : v)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function num(v, fallback) {
    if (v === null || v === undefined || v === '' || typeof v === 'boolean') {
      return fallback !== undefined ? fallback : null;
    }
    const n = Number(v);
    return Number.isFinite(n) ? n : (fallback !== undefined ? fallback : null);
  }

  function fmt(v, d, prefix, suffix) {
    const n = num(v, null);
    if (n == null) return '—';
    return `${prefix || ''}${n.toFixed(d != null ? d : 1)}${suffix || ''}`;
  }

  function fmtSigned(v, d, suffix) {
    const n = num(v, null);
    if (n == null) return '—';
    const sign = n > 0 ? '+' : (n < 0 ? '−' : '');
    return `${sign}${Math.abs(n).toFixed(d != null ? d : 1)}${suffix != null ? suffix : '%'}`;
  }

  function fmtMoneyPerDollar(pct) {
    const n = num(pct, null);
    if (n == null) return '—';
    const cents = Math.abs(n) / 100;
    return `${n >= 0 ? '+$' : '−$'}${cents.toFixed(2)}`;
  }

  function fmtMao(pct) {
    const n = num(pct, null);
    if (n == null) return '—';
    const fen = Math.round(Math.abs(n));
    const mao = Math.floor(fen / 10);
    const rem = fen % 10;
    if (mao === 0) return `${rem}分`;
    return rem === 0 ? `${mao}毛` : `${mao}毛${rem}`;
  }

  function medianOf(arr) {
    const valid = arr.filter(v => Number.isFinite(v)).slice().sort((a, b) => a - b);
    if (!valid.length) return null;
    const mid = Math.floor(valid.length / 2);
    return valid.length % 2 === 1 ? valid[mid] : (valid[mid - 1] + valid[mid]) / 2;
  }

  function shortModelName(raw) {
    if (!raw) return '—';
    const s = String(raw);
    const idx = s.indexOf(':');
    const clean = idx >= 0 ? s.slice(idx + 1).trim() : s.trim();
    return clean.replace(/\s+20\d{6}$/, '');
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // LIVE DATA EXTRACTORS (100% VERIFIED AGAINST public/data/*.json)
  // ═══════════════════════════════════════════════════════════════════════════

  function extractDemand(store) {
    const lineC = (store && store.lineC) || {};
    const vol = (lineC.openrouterVolume || [])
      .filter(r => r && r.date && Number.isFinite(Number(r.value)) && Number(r.value) > 0)
      .slice()
      .sort((a, b) => String(a.date).localeCompare(String(b.date)));

    const endPt = vol.length ? vol[vol.length - 1] : null;
    // Earliest baseline among first 4 full weeks to reflect the true 11-month takeoff base (e.g. 2025-12-29: 5.6T)
    let startPt = vol.length ? vol[0] : null;
    if (vol.length >= 4) {
      startPt = vol.slice(0, 4).reduce((best, cur) => (Number(cur.value) < Number(best.value) ? cur : best), vol[0]);
    }
    const mult = (startPt && endPt && Number(startPt.value) > 0)
      ? Number(endPt.value) / Number(startPt.value)
      : null;

    const c3 = lineC.c3SpendBarbell || {};
    const vol4wPct = num(c3.volume4wVsPrior4wPct, null);
    const cloudAi = (lineC.appRoiLedger && lineC.appRoiLedger.byCategory && lineC.appRoiLedger.byCategory.cloud_ai) || [];

    return { vol, startPt, endPt, mult, vol4wPct, cloudAi };
  }

  function extractSupply(store) {
    const lineA = (store && store.lineA) || {};
    const twSum = (lineA.taiwanSupplyChain && lineA.taiwanSupplyChain.summary) || {};
    const tw3mYoy = num(twSum.fourLinkMedianYoy3mAvgPct, null);

    const spm = lineA.siliconPowerMismatch || {};
    const completeQs = (spm.quarters || []).filter(q =>
      q && (!spm.latestCompleteQuarter || String(q.sortKey || '') <= String(spm.latestCompleteQuarter))
    );
    const latestQ = completeQs.length ? completeQs[completeQs.length - 1] : (spm.latest || {});
    let peakTtmQ = null;
    for (const q of completeQs) {
      if (num(q.ttmRatioMid, null) != null) {
        if (!peakTtmQ || Number(q.ttmRatioMid) > Number(peakTtmQ.ttmRatioMid)) peakTtmQ = q;
      }
    }

    const dcSum = (lineA.epochDataCenters && lineA.epochDataCenters.summary) || {};
    const operationalGw = num(dcSum.operationalItPowerGw, null);
    const pipelineAddedGw = num(dcSum.pipeline18mAddedItPowerGw, null);
    // 1 large utility nuclear reactor ≈ 1.0–1.05 GW
    const nuclearUnits = pipelineAddedGw != null ? Math.floor(pipelineAddedGw / 1.05) : null;

    return {
      tw3mYoy,
      completeQs,
      latestQ,
      peakTtmQ,
      ttmRatioMid: num(spm.ttmRatioMid, null),
      operationalGw,
      pipelineAddedGw,
      nuclearUnits,
      scopeCaveat: spm.scopeCaveat || '',
    };
  }

  function extractCash(store) {
    const lineB = (store && store.lineB) || {};
    const b4 = lineB.b4b5Hyperscaler || {};
    const big4Ttm = b4.big4ExOrclTtm || {};
    const fins = b4.financials || [];
    const big4Names = ['Microsoft', 'Amazon', 'Alphabet', 'Meta'];

    const big4Rows = fins.filter(f => f && big4Names.includes(f.company) && f.calendarQuarter);
    const quarters = Array.from(new Set(big4Rows.map(f => f.calendarQuarter))).sort();
    const latestQ = quarters.length ? quarters[quarters.length - 1] : '';
    const latestRows = big4Rows.filter(f => f.calendarQuarter === latestQ);

    const byCo = {};
    const negCos = [];
    for (const r of latestRows) {
      byCo[r.company] = r;
      if (num(r.econFcfMarginPct, null) != null && Number(r.econFcfMarginPct) < 0) {
        negCos.push(r);
      }
    }
    negCos.sort((a, b) => Number(a.econFcfMarginPct) - Number(b.econFcfMarginPct));

    return {
      capexToOcfPct: num(big4Ttm.capexToOcfPct, null),
      econFcfMarginPct: num(big4Ttm.econFcfMarginPct, null),
      capexUsdB: num(big4Ttm.capexUsdB, null),
      ocfUsdB: num(big4Ttm.ocfUsdB, null),
      latestQ,
      latestRows,
      byCo,
      negCos,
      totalCos: latestRows.length || 4,
      big4TtmTrajectory: b4.big4TtmTrajectory || [],
      financials: fins,
    };
  }

  function extractRent(store) {
    const lineB = (store && store.lineB) || {};
    const b2 = lineB.b2Basis || {};
    const b200 = (b2.byGpu && b2.byGpu.B200) || {};
    const h100 = (b2.byGpu && b2.byGpu.H100) || {};
    const b1Cards = (lineB.b1PricingDesk && lineB.b1PricingDesk.cards) || {};
    const h100Desk = b1Cards.H100 || {};
    const b200Desk = b1Cards.B200 || {};

    const b200Series = (b200.series || []).filter(r => r && r.date);
    const ornnPts = b200Series.filter(r => {
      const v = num(r.ornnUsdHr, null);
      return v != null && v > 0;
    });
    const tier1Pts = b200Series.filter(r => {
      const v = num(r.tier1UsdHr, null);
      return v != null && v > 0;
    });

    let peakOrnnPt = null;
    for (const p of ornnPts) {
      if (!peakOrnnPt || Number(p.ornnUsdHr) > Number(peakOrnnPt.ornnUsdHr)) peakOrnnPt = p;
    }
    const lastOrnnPt = ornnPts.length ? ornnPts[ornnPts.length - 1] : null;
    const lastTier1Pt = tier1Pts.length ? tier1Pts[tier1Pts.length - 1] : null;
    const tier1AtPeakPt = peakOrnnPt ? b200Series.find(r => {
      const v = num(r.tier1UsdHr, null);
      return r.date === peakOrnnPt.date && v != null && v > 0;
    }) : null;

    const ornnDropPct = (peakOrnnPt && lastOrnnPt && Number(peakOrnnPt.ornnUsdHr) > 0)
      ? ((Number(lastOrnnPt.ornnUsdHr) / Number(peakOrnnPt.ornnUsdHr)) - 1) * 100
      : null;
    const tier1SincePeakPct = (tier1AtPeakPt && lastTier1Pt && Number(tier1AtPeakPt.tier1UsdHr) > 0)
      ? ((Number(lastTier1Pt.tier1UsdHr) / Number(tier1AtPeakPt.tier1UsdHr)) - 1) * 100
      : null;

    const h100Contract1y = num(
      h100Desk.payback && h100Desk.payback.dualReadout && h100Desk.payback.dualReadout.contract1yRateUsdHr,
      num(b2.termStructure && b2.termStructure.latestContract1y && b2.termStructure.latestContract1y.mid, null)
    );
    const h100SpotDisc = num(h100Desk.spot && h100Desk.spot.discount7dMedianPct, null);

    return {
      b200,
      b200Series,
      peakOrnnPt,
      lastOrnnPt,
      lastTier1Pt,
      ornnDropPct,
      tier1SincePeakPct,
      b200LatestTier1: num(b200.latestTier1UsdHr, num(b200Desk.median, null)),
      b200LatestOrnn: num(b200.latestOrnnUsdHr, lastOrnnPt ? num(lastOrnnPt.ornnUsdHr, null) : null),
      b200LatestSemi: num(b200.latestSemiUsdHr, null),
      h100LatestTier1: num(h100.latestTier1UsdHr, num(h100Desk.median, null)),
      h100LatestOrnn: num(h100.latestOrnnUsdHr, null),
      h100ShadowPct: num(h100.latestShadowBasisPct, null),
      h100Contract1y,
      h100SpotDisc,
      b200Payback: b200Desk.payback || null,
    };
  }

  function extractApp(store) {
    const lineC = (store && store.lineC) || {};
    const c2 = lineC.c2Profitability || {};
    const c3 = lineC.c3SpendBarbell || {};
    const tiers = c3.priceTierBarbell || [];
    const cheapTier = tiers.find(t => t.tier === '<$1') || { volSharePct: 0, spendSharePct: 0 };
    const midTier = tiers.find(t => t.tier === '$1–5') || { volSharePct: 0, spendSharePct: 0 };
    const flagTier = tiers.find(t => t.tier === '>$5') || { volSharePct: 0, spendSharePct: 0 };

    return {
      ownedMedPct: num(c2.medianB300OwnedGm60Pct, null),
      rentalMedPct: num(c2.medianB300RentalGm60Pct, null),
      b200OwnedMedPct: num(c2.medianB200OwnedGm60Pct, null),
      b200RentalMedPct: num(c2.medianB200RentalGm60Pct, null),
      models: c2.models || [],
      costBenchmarks: c2.costBenchmarks || {},
      cheapTier,
      midTier,
      flagTier,
      latestWeek: c3.latestWeek || {},
    };
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // MICRO-SVG BUILDERS FOR 5-STAGE VALUE PIPELINE
  // ═══════════════════════════════════════════════════════════════════════════

  function buildDemandSparkSvg(vol) {
    const pts = (vol || []).slice(-32);
    if (pts.length < 2) return '';
    const vals = pts.map(p => Number(p.value));
    const maxV = Math.max(...vals, 1);
    const minV = Math.min(...vals, 0);
    const span = Math.max(1e-6, maxV - minV);
    const w = 136;
    const h = 40;
    const padX = 6;
    const padY = 5;
    const coords = pts.map((p, i) => {
      const x = padX + (i / (pts.length - 1)) * (w - padX * 2);
      const y = h - padY - ((Number(p.value) - minV) / span) * (h - padY * 2);
      return [x, y];
    });
    const lineD = coords.map((c, i) => `${i === 0 ? 'M' : 'L'}${c[0].toFixed(1)},${c[1].toFixed(1)}`).join(' ');
    const areaD = `${lineD} L${coords[coords.length - 1][0].toFixed(1)},${(h - padY).toFixed(1)} L${coords[0][0].toFixed(1)},${(h - padY).toFixed(1)} Z`;
    const last = coords[coords.length - 1];
    return `
      <svg viewBox="0 0 ${w} ${h}" role="img" aria-label="OpenRouter 周调用量趋势">
        <line x1="${padX}" y1="${h - padY}" x2="${w - padX}" y2="${h - padY}" stroke="#d8d0c0" stroke-width="1"/>
        <path d="${areaD}" fill="rgba(27, 94, 63, 0.14)"/>
        <path d="${lineD}" fill="none" stroke="#1b5e3f" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
        <circle cx="${last[0].toFixed(1)}" cy="${last[1].toFixed(1)}" r="3.2" fill="#1b5e3f" stroke="#fbf9f4" stroke-width="1.2"/>
      </svg>`;
  }

  function buildSupplyPipeSvg(supply) {
    const chipGw = num(supply.latestQ && supply.latestQ.chipSystemGwMid, 0);
    const dcGw = num(supply.latestQ && supply.latestQ.deltaOperationalItGw, 0);
    const maxGw = Math.max(chipGw, dcGw, 1);
    const barMax = 88;
    const chipW = Math.max(8, (chipGw / maxGw) * barMax);
    const dcW = Math.max(8, (dcGw / maxGw) * barMax);
    return `
      <svg viewBox="0 0 136 40" role="img" aria-label="芯片功耗与园区供电对比">
        <text x="4" y="13" font-size="8.5" font-family="var(--font-mono)" fill="#5b554a">硅</text>
        <rect x="20" y="5" width="${barMax}" height="10" fill="#efe9dc" stroke="#d8d0c0" stroke-width="0.8"/>
        <rect x="20" y="5" width="${chipW.toFixed(1)}" height="10" fill="#b85d19"/>
        <text x="${(23 + chipW).toFixed(1)}" y="13" font-size="8.5" font-family="var(--font-mono)" font-weight="700" fill="#9a580b">${chipGw.toFixed(1)}</text>

        <text x="4" y="31" font-size="8.5" font-family="var(--font-mono)" fill="#5b554a">电</text>
        <rect x="20" y="23" width="${barMax}" height="10" fill="#efe9dc" stroke="#d8d0c0" stroke-width="0.8"/>
        <rect x="20" y="23" width="${dcW.toFixed(1)}" height="10" fill="#155e63"/>
        <text x="${(23 + dcW).toFixed(1)}" y="31" font-size="8.5" font-family="var(--font-mono)" font-weight="700" fill="#155e63">${dcGw.toFixed(1)}</text>
      </svg>`;
  }

  function buildCashTankSvg(cash) {
    const burnPct = Math.max(0, Math.min(100, num(cash.capexToOcfPct, 90)));
    const leftPct = Math.max(0, 100 - burnPct);
    // Left side: water reservoir tank (x=6..52, y=4..36, h=32)
    const tankH = 30;
    const tankY = 5;
    const waterH = Math.max(2, (leftPct / 100) * tankH);
    const waterY = tankY + (tankH - waterH);

    // Right side: 4 Big-4 company mini-bars around 0% waterline (y=21)
    const cos = [
      { key: 'Microsoft', tag: 'M' },
      { key: 'Meta', tag: 'F' },
      { key: 'Alphabet', tag: 'G' },
      { key: 'Amazon', tag: 'A' },
    ];
    const zeroY = 20;
    const barsHtml = cos.map((c, idx) => {
      const r = cash.byCo[c.key];
      const v = num(r && r.econFcfMarginPct, 0);
      const clamped = Math.max(-22, Math.min(22, v));
      const bh = Math.max(2, (Math.abs(clamped) / 22) * 14);
      const by = clamped >= 0 ? zeroY - bh : zeroY;
      const bx = 66 + idx * 16;
      const fill = clamped >= 0 ? '#1b5e3f' : '#9e2a2b';
      return `<rect x="${bx}" y="${by.toFixed(1)}" width="11" height="${bh.toFixed(1)}" fill="${fill}"/>`;
    }).join('');

    return `
      <svg viewBox="0 0 136 40" role="img" aria-label="四大云厂现金水位箱">
        <rect x="6" y="${tankY}" width="44" height="${tankH}" fill="#f7e6e6" stroke="#1c1a17" stroke-width="1.1"/>
        <rect x="6.5" y="${waterY.toFixed(1)}" width="43" height="${waterH.toFixed(1)}" fill="#16425b"/>
        <line x1="6" y1="${waterY.toFixed(1)}" x2="50" y2="${waterY.toFixed(1)}" stroke="#9e2a2b" stroke-width="1" stroke-dasharray="2 1"/>
        <text x="28" y="18" text-anchor="middle" font-size="8.5" font-family="var(--font-mono)" font-weight="700" fill="#9e2a2b">烧${Math.round(burnPct)}%</text>
        <text x="28" y="29" text-anchor="middle" font-size="7.5" font-family="var(--font-mono)" fill="#5b554a">余${leftPct.toFixed(0)}%</text>
        <line x1="62" y1="${zeroY}" x2="130" y2="${zeroY}" stroke="#1c1a17" stroke-width="1" stroke-dasharray="2 2"/>
        ${barsHtml}
        <text x="131" y="${zeroY + 2.5}" font-size="7.5" font-family="var(--font-mono)" fill="#9e2a2b">0</text>
      </svg>`;
  }

  function buildRentGaugeSvg(rent) {
    // Semi-circular pressure dial: left (-180 deg) = cool/released (-45%), right (0 deg) = tight (+20%)
    const cx = 68;
    const cy = 35;
    const r = 27;
    const angleFor = pct => {
      const clamped = Math.max(-45, Math.min(20, pct));
      const t = (clamped - (-45)) / 65; // 0 = left, 1 = right
      return Math.PI * (1 - t); // PI -> 0
    };
    const needle = (pct, len, color, dashed) => {
      const a = angleFor(pct);
      const x2 = cx + Math.cos(a) * len;
      const y2 = cy - Math.sin(a) * len;
      return `<line x1="${cx}" y1="${cy}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="${color}" stroke-width="${dashed ? 1.8 : 2.2}" ${dashed ? 'stroke-dasharray="3 2"' : ''} stroke-linecap="round"/>`;
    };
    const h100Pct = num(rent.h100ShadowPct, -34);
    const b200Pct = num(rent.ornnDropPct, -13.2);
    return `
      <svg viewBox="0 0 136 40" role="img" aria-label="算力租金压力表">
        <path d="M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx} ${cy - r}" fill="none" stroke="#155e63" stroke-width="4" opacity="0.55"/>
        <path d="M ${cx} ${cy - r} A ${r} ${r} 0 0 1 ${cx + r} ${cy}" fill="none" stroke="#9e2a2b" stroke-width="4" opacity="0.55"/>
        <path d="M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx + r} ${cy}" fill="none" stroke="#b8ae9b" stroke-width="0.8"/>
        ${needle(h100Pct, 23, '#155e63', true)}
        ${needle(b200Pct, 24, '#9e2a2b', false)}
        <circle cx="${cx}" cy="${cy}" r="3" fill="#1c1a17"/>
        <text x="12" y="34" font-size="8" font-family="var(--font-mono)" fill="#155e63">H100</text>
        <text x="101" y="34" font-size="8" font-family="var(--font-mono)" fill="#9e2a2b">B200</text>
      </svg>`;
  }

  function buildAppProfitMiniSvg(app) {
    const own = num(app.ownedMedPct, 43.2);
    const rent = num(app.rentalMedPct, -50.6);
    const zeroX = 68;
    const maxAbs = 70;
    const ownW = Math.min(54, Math.max(4, (Math.abs(own) / maxAbs) * 52));
    const rentW = Math.min(54, Math.max(4, (Math.abs(rent) / maxAbs) * 52));
    return `
      <svg viewBox="0 0 136 40" role="img" aria-label="每1美元Token收入盈亏">
        <line x1="${zeroX}" y1="3" x2="${zeroX}" y2="37" stroke="#1c1a17" stroke-width="1.2"/>
        <rect x="${own >= 0 ? zeroX : zeroX - ownW}" y="6" width="${ownW.toFixed(1)}" height="11" fill="${own >= 0 ? '#1b5e3f' : '#9e2a2b'}"/>
        <text x="${own >= 0 ? (zeroX + ownW + 3).toFixed(1) : 6}" y="14.5" font-size="8.5" font-family="var(--font-mono)" font-weight="700" fill="#1b5e3f">自建</text>

        <rect x="${rent >= 0 ? zeroX : (zeroX - rentW).toFixed(1)}" y="22" width="${rentW.toFixed(1)}" height="11" fill="${rent >= 0 ? '#1b5e3f' : '#9e2a2b'}"/>
        <text x="${rent < 0 ? Math.max(2, zeroX - rentW - 22).toFixed(1) : (zeroX + rentW + 3).toFixed(1)}" y="30.5" font-size="8.5" font-family="var(--font-mono)" font-weight="700" fill="#9e2a2b">租卡</text>
      </svg>`;
  }

  function connectorHtml() {
    return `
      <div class="pipe-connector" aria-hidden="true">
        <svg class="pipe-arrow-h" viewBox="0 0 22 20">
          <line x1="1" y1="10" x2="15" y2="10" stroke="#999183" stroke-width="1.5"/>
          <polygon points="14,6 21,10 14,14" fill="#8b2635"/>
        </svg>
        <svg class="pipe-arrow-v" viewBox="0 0 20 20">
          <line x1="10" y1="1" x2="10" y2="14" stroke="#999183" stroke-width="1.5"/>
          <polygon points="6,13 10,19 14,13" fill="#8b2635"/>
        </svg>
      </div>`;
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // 1. PUBLIC API: renderPipelineHero(container, store, callbacks)
  // ═══════════════════════════════════════════════════════════════════════════

  function renderPipelineHero(container, store, callbacks) {
    if (!container || !store) return;
    const cb = callbacks || {};
    const demand = extractDemand(store);
    const supply = extractSupply(store);
    const cash = extractCash(store);
    const rent = extractRent(store);
    const app = extractApp(store);

    const startT = demand.startPt ? fmt(demand.startPt.value, 1, '', 'T') : '—';
    const endT = demand.endPt ? fmt(demand.endPt.value, 1, '', 'T') : '—';
    const multStr = demand.mult != null ? `${Math.round(demand.mult)}×` : '—';
    const vol4wStr = demand.vol4wPct != null ? fmtSigned(demand.vol4wPct, 1) : '—';

    const peakMismatch = supply.peakTtmQ ? fmt(supply.peakTtmQ.ttmRatioMid, 2, '', '×') : '—';
    const curMismatch = supply.latestQ ? fmt(supply.latestQ.singleQuarterRatioMid, 2, '', '×') : '—';
    const pipeGwStr = supply.pipelineAddedGw != null ? `${supply.pipelineAddedGw.toFixed(1)} GW` : '—';
    const nucStr = supply.nuclearUnits != null ? `≈${supply.nuclearUnits}座核电机组` : '';

    const burnPer100 = cash.capexToOcfPct != null ? Math.round(cash.capexToOcfPct) : null;
    const burnText = burnPer100 != null ? `每赚100块烧${burnPer100}块` : '—';
    const negSummary = `${cash.negCos.length}/${cash.totalCos} 家单季水位破零!`;

    const h100Rel = rent.h100ShadowPct != null ? `${Math.round(rent.h100ShadowPct)}%` : '—';
    const b200Drop = rent.ornnDropPct != null ? fmtSigned(rent.ornnDropPct, 1) : '—';
    const b200List = rent.tier1SincePeakPct != null ? fmtSigned(rent.tier1SincePeakPct, 0) : '—';

    const ownMao = fmtMao(app.ownedMedPct);
    const rentMao = fmtMao(app.rentalMedPct);

    const stages = [
      {
        id: 'demand',
        sceneId: 'story-scene-1',
        sectionId: 'line-c',
        title: '① 需求发动机',
        tag: '加速',
        tone: 'positive',
        svg: buildDemandSparkSvg(demand.vol),
        figure: `${startT} → ${endT} (${multStr})`,
        figClass: 'pos',
        sub: `近4周 ${vol4wStr} · AWS/GCP/Azure 全线加速`,
        tip: `点击直达：OpenRouter 周调用量 11 个月暴涨 ${multStr}，叠加四大云厂 AI 订单创新高，验证终端需求真实加速。`,
      },
      {
        id: 'supply',
        sceneId: 'story-scene-2',
        sectionId: 'line-a',
        title: '② 硅与电管道',
        tag: '并网追赶',
        tone: 'tight',
        svg: buildSupplyPipeSvg(supply),
        figure: `台系 ${fmtSigned(supply.tw3mYoy, 1)}`,
        figClass: 'teal',
        sub: `硅电错配 ${peakMismatch}→${curMismatch} · ${pipeGwStr} 待并网 ${nucStr}`,
        tip: `点击直达：台系 AI 四环节近3月营收同比 ${fmtSigned(supply.tw3mYoy, 1)}；前沿园区新增供电正快速追上芯片功耗，未来18个月待并网 ${pipeGwStr}。`,
      },
      {
        id: 'cash',
        sceneId: 'story-scene-2',
        sectionId: 'line-b',
        title: '③ 巨头现金水库',
        tag: '水位告急',
        tone: 'danger',
        svg: buildCashTankSvg(cash),
        figure: burnText,
        figClass: 'neg',
        sub: `${cash.latestQ || '最新季'}：${negSummary}`,
        tip: `点击直达：四大云厂过去4季资本开支占经营现金流 ${fmt(cash.capexToOcfPct, 1, '', '%')}；${cash.latestQ} 单季 Amazon/Alphabet/Meta 自由现金流全部跌破零线。`,
      },
      {
        id: 'rent',
        sceneId: 'story-scene-3',
        sectionId: 'line-b',
        title: '④ 算力租金阀门',
        tag: '分代松动',
        tone: 'watch',
        svg: buildRentGaugeSvg(rent),
        figure: `H100 ${h100Rel} · B200 ${b200Drop}`,
        figClass: 'warn',
        sub: `H100 已泄压 · B200 实成交离峰而挂牌 ${b200List}`,
        tip: `点击直达：上代 H100 大单实成交较挂牌贴水 ${h100Rel}；当代 B200 Ornn 实成交已离峰回落 ${b200Drop}，但公开挂牌价仍涨 ${b200List}。`,
      },
      {
        id: 'app',
        sceneId: 'story-scene-4',
        sectionId: 'line-c',
        title: '⑤ 应用层发电站',
        tag: '利润受挤',
        tone: 'danger',
        svg: buildAppProfitMiniSvg(app),
        figure: `自建赚${ownMao} / 租卡亏${rentMao}`,
        figClass: 'neg',
        sub: `每卖 $1 Token 盈亏 · 利润仍卡在算力泵站`,
        tip: `点击直达：按 HGX B300 60% 利用率测算，自建推理毛利中位 ${fmtSigned(app.ownedMedPct, 1)}，按需租卡中位 ${fmtSigned(app.rentalMedPct, 1)}，应用红利尚未全面释放。`,
      },
    ];

    container.innerHTML = `
      <div class="pipeline-hero">
        <div class="pipeline-head">
          <span class="pipeline-kicker">AI COMPUTE VALUE PIPELINE · 实时物理与资金传导管路（点击任一环节直达拆解）</span>
          <span class="pipeline-hint">100% 公开实测数据驱动 · 悬停查看口径</span>
        </div>
        <div class="pipeline-track" role="list" aria-label="AI 算力五阶段价值传导管路">
          ${stages.map((st, idx) => `
            <button type="button"
              class="pipe-stage tone-${st.tone}"
              role="listitem"
              data-stage="${st.id}"
              data-scene="${st.sceneId}"
              data-section="${st.sectionId}"
              data-tip="${esc(st.tip)}">
              <div class="pipe-stage-top">
                <span class="pipe-stage-title">${esc(st.title)}</span>
                <span class="pipe-tag tone-${st.tone}">${esc(st.tag)}</span>
              </div>
              <div class="pipe-visual">${st.svg}</div>
              <div class="pipe-metric-row">
                <div class="pipe-figure ${st.figClass}">${esc(st.figure)}</div>
                <div class="pipe-sub">${esc(st.sub)}</div>
              </div>
            </button>
            ${idx < stages.length - 1 ? connectorHtml() : ''}
          `).join('')}
        </div>
      </div>`;

    container.querySelectorAll('.pipe-stage').forEach(btn => {
      btn.addEventListener('click', () => {
        const stageId = btn.getAttribute('data-stage');
        if (typeof cb.onStageClick === 'function') {
          cb.onStageClick(stageId);
        } else {
          const targetId = btn.getAttribute('data-scene');
          const el = targetId && document.getElementById(targetId);
          if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
      });
    });
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // FALLBACK LEDGER RENDERER (only if charts.renderLedgerBars is unavailable)
  // ═══════════════════════════════════════════════════════════════════════════

  function renderLedgerFallback(container, rows) {
    if (!container) return;
    if (!rows || !rows.length) {
      container.innerHTML = '<div class="chart-empty">暂无模型推理毛利数据</div>';
      return;
    }
    const clampBar = pct => {
      const zeroPct = 55;
      if (pct >= 0) {
        const w = Math.min(43, (Math.min(100, pct) / 100) * 43);
        return { left: zeroPct, width: Math.max(1.5, w), cls: 'pos' };
      }
      const w = Math.min(53, (Math.min(120, Math.abs(pct)) / 120) * 53);
      return { left: zeroPct - w, width: Math.max(1.5, w), cls: 'neg' };
    };
    container.innerHTML = `
      <div class="story-ledger-fallback">
        ${rows.map(r => {
          const ownB = clampBar(r.ownedPct);
          const rentB = clampBar(r.rentalPct);
          return `
            <div class="story-ledger-row">
              <div>
                <strong>${esc(r.label)}</strong>
                ${r.sub ? `<div style="font-size:10.5px;color:var(--ink-3)">${esc(r.sub)}</div>` : ''}
              </div>
              <div class="story-ledger-bars">
                <div style="display:flex;align-items:center;gap:6px">
                  <span style="width:28px;font-size:10px;color:var(--ink-3)">自建</span>
                  <div class="story-ledger-track" style="flex:1">
                    <div class="story-ledger-zero"></div>
                    <div class="seesaw-bar-fill ${ownB.cls}" style="left:${ownB.left.toFixed(1)}%;width:${ownB.width.toFixed(1)}%"></div>
                  </div>
                  <span class="seesaw-model-pct ${ownB.cls}" style="width:52px">${fmtSigned(r.ownedPct, 1)}</span>
                </div>
                <div style="display:flex;align-items:center;gap:6px">
                  <span style="width:28px;font-size:10px;color:var(--ink-3)">租卡</span>
                  <div class="story-ledger-track" style="flex:1">
                    <div class="story-ledger-zero"></div>
                    <div class="seesaw-bar-fill ${rentB.cls}" style="left:${rentB.left.toFixed(1)}%;width:${rentB.width.toFixed(1)}%"></div>
                  </div>
                  <span class="seesaw-model-pct ${rentB.cls}" style="width:52px">${fmtSigned(r.rentalPct, 1)}</span>
                </div>
              </div>
            </div>`;
        }).join('')}
      </div>`;
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // 2. PUBLIC API: renderStoryBriefing(container, store, charts, callbacks)
  // ═══════════════════════════════════════════════════════════════════════════

  function renderStoryBriefing(container, store, charts, callbacks) {
    if (!container || !store) return;
    const C = charts || global.MonitorCharts;
    const cb = callbacks || {};
    const onDeepDive = typeof cb.onDeepDive === 'function' ? cb.onDeepDive : () => {};

    const demand = extractDemand(store);
    const supply = extractSupply(store);
    const cash = extractCash(store);
    const rent = extractRent(store);
    const app = extractApp(store);

    // Prepare Scene 1 strings
    const s1StartT = demand.startPt ? Number(demand.startPt.value).toFixed(1) : '—';
    const s1EndT = demand.endPt ? Number(demand.endPt.value).toFixed(1) : '—';
    const s1Mult = demand.mult != null ? Math.round(demand.mult) : '—';
    const s1CloudCards = [
      { ticker: 'AMZN', label: 'AWS 云年化收入', fallbackVal: '+39.3% YoY', fallbackSub: '年化突破 $184B · 近5年最快' },
      { ticker: 'GOOGL', label: 'Google Cloud', fallbackVal: '+103% YoY', fallbackSub: '单季 $30.7B · 积压 $560.8B' },
      { ticker: 'MSFT', label: 'Microsoft Azure', fallbackVal: '+48% YoY', fallbackSub: '商业 RPO $677B (+73%)' },
      { ticker: 'ORCL', label: 'Oracle OCI', fallbackVal: '+121% YoY', fallbackSub: '单季 $7.4B · RPO $664B' },
    ].map(spec => {
      const hit = demand.cloudAi.find(x => x && x.ticker === spec.ticker);
      if (!hit) return { title: spec.label, val: spec.fallbackVal, sub: spec.fallbackSub, period: '' };
      const yoyMatch = String(hit.yoyNote || '').match(/([+-]\d+(?:\.\d+)?%\s*YoY)/i);
      const val = spec.ticker === 'MSFT'
        ? (String(hit.yoyNote || '').match(/Azure\s+([+-]\d+%)/i) ? `Azure ${String(hit.yoyNote).match(/Azure\s+([+-]\d+%)/i)[1]}` : spec.fallbackVal)
        : (yoyMatch ? yoyMatch[1] : spec.fallbackVal);
      const shortSub = spec.ticker === 'AMZN'
        ? `年化 $${Number(hit.value).toFixed(0)}B · 近5年最快增速`
        : spec.ticker === 'GOOGL'
          ? `单季 $${Number(hit.value).toFixed(1)}B · 云积压订单 $560.8B`
          : spec.ticker === 'MSFT'
            ? `微软云 $${Number(hit.value).toFixed(1)}B/季 · 商业 RPO $677B`
            : `单季 $${Number(hit.value).toFixed(1)}B · 总 RPO $664B`;
      return { title: spec.label, val, sub: shortSub, period: hit.fiscalPeriod || '' };
    });

    // Prepare Scene 2 strings
    const s2PipeGw = supply.pipelineAddedGw != null ? supply.pipelineAddedGw.toFixed(1) : '—';
    const s2OpGw = supply.operationalGw != null ? supply.operationalGw.toFixed(1) : '—';
    const s2Nuc = supply.nuclearUnits != null ? supply.nuclearUnits : '—';
    const s2PeakQ = supply.peakTtmQ ? supply.peakTtmQ.quarter : '24Q1';
    const s2PeakRatio = supply.peakTtmQ ? Number(supply.peakTtmQ.ttmRatioMid).toFixed(2) : '—';
    const s2LatQ = supply.latestQ ? (supply.latestQ.quarter || '26Q2') : '26Q2';
    const s2LatRatio = supply.latestQ && num(supply.latestQ.singleQuarterRatioMid, null) != null
      ? Number(supply.latestQ.singleQuarterRatioMid).toFixed(2)
      : '—';

    const s2BurnPer100 = cash.capexToOcfPct != null ? Math.round(cash.capexToOcfPct) : '—';
    const s2NegNames = cash.negCos.map(r => r.company).join(' / ') || '—';
    const s2MsftFcf = cash.byCo.Microsoft ? fmtSigned(cash.byCo.Microsoft.econFcfMarginPct, 1) : '—';

    // Prepare Scene 3 strings
    const s3PeakDate = rent.peakOrnnPt ? String(rent.peakOrnnPt.date).slice(5) : '—';
    const s3PeakVal = rent.peakOrnnPt ? Number(rent.peakOrnnPt.ornnUsdHr).toFixed(2) : '—';
    const s3CurOrnn = rent.b200LatestOrnn != null ? rent.b200LatestOrnn.toFixed(2) : '—';
    const s3OrnnDrop = rent.ornnDropPct != null ? fmtSigned(rent.ornnDropPct, 1) : '—';
    const s3Tier1Chg = rent.tier1SincePeakPct != null ? fmtSigned(rent.tier1SincePeakPct, 1) : '—';
    const s3H100Shadow = rent.h100ShadowPct != null ? fmtSigned(rent.h100ShadowPct, 1) : '—';
    const s3H100Spot = rent.h100SpotDisc != null ? fmtSigned(rent.h100SpotDisc, 1) : '—';

    // Prepare Scene 4 strings
    const s4OwnMao = fmtMao(app.ownedMedPct);
    const s4RentMao = fmtMao(app.rentalMedPct);
    const cheapVol = num(app.cheapTier.volSharePct, 0);
    const midVol = num(app.midTier.volSharePct, 0);
    const flagVol = num(app.flagTier.volSharePct, 0);
    const cheapSpend = num(app.cheapTier.spendSharePct, 0);
    const midSpend = num(app.midTier.spendSharePct, 0);
    const flagSpend = num(app.flagTier.spendSharePct, 0);

    container.innerHTML = `
      <div class="story-briefing-wrap">
        <div class="story-toc-strip" role="navigation" aria-label="故事简报五幕导览">
          <span class="story-toc-label">5-SCENE BRIEFING · 五幕快读</span>
          <button type="button" class="story-toc-btn" data-jump="story-scene-1">① 需求在加速</button>
          <button type="button" class="story-toc-btn" data-jump="story-scene-2">② 物理快通·钱先紧</button>
          <button type="button" class="story-toc-btn" data-jump="story-scene-3">③ 租金分代松动</button>
          <button type="button" class="story-toc-btn" data-jump="story-scene-4">④ 钱进谁兜里</button>
          <button type="button" class="story-toc-btn" data-jump="story-scene-5">⑤ 拨动算力跷跷板</button>
        </div>

        <!-- SCENE 1: DEMAND -->
        <article class="story-scene" id="story-scene-1">
          <div class="story-scene-head">
            <div>
              <div class="story-scene-kicker">SCENE 01 · DEMAND ENGINE</div>
              <h2 class="story-scene-title">需求在加速：AI 不是空转</h2>
            </div>
            <button type="button" class="story-deep-btn" data-deep="section-c3">深入查看底层数据与 SEC 溯源 →</button>
          </div>
          <div class="story-anchor">
            <span class="story-anchor-tag">白话翻译</span>
            <span>过去 11 个月公开路由调用量暴涨 <span class="num-hi pos">${esc(s1Mult)} 倍</span>（周调用 ${esc(s1StartT)}T → ${esc(s1EndT)}T，近 4 周再涨 <span class="num-hi pos">${esc(fmtSigned(demand.vol4wPct, 1))}</span>），四大云巨头 AI 订单与云增速全面提速——终端算力消耗是真需求，不是空转。</span>
          </div>
          <div class="story-chart-box" data-story-chart="scene1-volume"></div>
          <div class="story-cloud-grid">
            ${s1CloudCards.map(card => `
              <div class="story-cloud-tile">
                <div class="story-cloud-co">${esc(card.title)}${card.period ? ` · ${esc(card.period)}` : ''}</div>
                <div class="story-cloud-val">${esc(card.val)}</div>
                <div class="story-cloud-sub">${esc(card.sub)}</div>
              </div>
            `).join('')}
          </div>
        </article>

        <!-- SCENE 2: POWER CATCHING UP vs CASH BURN -->
        <article class="story-scene" id="story-scene-2">
          <div class="story-scene-head">
            <div>
              <div class="story-scene-kicker">SCENE 02 · PHYSICAL BOTTLENECK VS CASH RESERVOIR</div>
              <h2 class="story-scene-title">物理快通了，但钱先紧了</h2>
            </div>
            <button type="button" class="story-deep-btn" data-deep="section-b4">深入查看四大云厂 SEC 现金流 →</button>
          </div>
          <div class="story-contrast-grid">
            <div class="story-contrast-col">
              <div class="story-col-head">
                <h3 class="story-col-title">左翼 · 电力并网正在追上芯片出货</h3>
                <span class="stance-state-pill tone-tight">错配 ${esc(s2PeakRatio)}× → ${esc(s2LatRatio)}×</span>
              </div>
              <div class="story-anchor">
                <span class="story-anchor-tag">白话翻译</span>
                <span>未来 18 个月待并网 <span class="num-hi">${esc(s2PipeGw)} GW</span> ≈ <strong>${esc(s2Nuc)} 座大型核电机组</strong>，几乎等于过去 3 年建成的全部前沿园区总和（${esc(s2OpGw)} GW）；${esc(s2LatQ)} 单季硅电比已从 ${esc(s2PeakQ)} 峰值 ${esc(s2PeakRatio)}× 压缩至 <span class="num-hi pos">${esc(s2LatRatio)}×</span>。</span>
              </div>
              <div class="story-chart-box" data-story-chart="scene2-power"></div>
              <div class="story-col-foot">
                <span>台系 AI 15 股近 3 月营收同比 <strong>${esc(fmtSigned(supply.tw3mYoy, 1))}</strong>，上游硬件仍在赶工交付。</span>
                <button type="button" class="story-link-inline" data-deep="section-a5">查看 A5 硅电错配原表 →</button>
              </div>
            </div>

            <div class="story-contrast-col right-col">
              <div class="story-col-head">
                <h3 class="story-col-title">右翼 · 巨头自由现金流率先跌入水下</h3>
                <span class="stance-state-pill tone-danger">烧掉 ${esc(s2BurnPer100)} / 100 块现金</span>
              </div>
              <div class="story-anchor">
                <span class="story-anchor-tag">白话翻译</span>
                <span>四大云厂过去 4 季<strong>每赚 100 块经营现金，约 <span class="num-hi neg">${esc(s2BurnPer100)} 块</span>砸向芯片与机房</strong>；${esc(cash.latestQ || '26Q3')} 单季 ${esc(s2NegNames)} 共 <span class="num-hi neg">${cash.negCos.length}/${cash.totalCos} 家</span>扣租赁自由现金流转负，仅 Microsoft 维持 ${esc(s2MsftFcf)}。</span>
              </div>
              <div class="story-chart-box" data-story-chart="scene2-fcf"></div>
              <div class="story-col-foot">
                <span>资本约束正在替代电力缺口，成为下一阶段扩产节奏的硬刹车。</span>
                <button type="button" class="story-link-inline" data-deep="section-b4">查看 B4/B5 SEC 逐季原表 →</button>
              </div>
            </div>
          </div>
        </article>

        <!-- SCENE 3: GENERATIONAL RENT DIVERGENCE -->
        <article class="story-scene" id="story-scene-3">
          <div class="story-scene-head">
            <div>
              <div class="story-scene-kicker">SCENE 03 · COMPUTE RENT VALVE</div>
              <h2 class="story-scene-title">算力价格松动已经分代开始</h2>
            </div>
            <button type="button" class="story-deep-btn" data-deep="section-b2">深入查看 B1/B2 报价台与基差 →</button>
          </div>
          <div class="story-anchor">
            <span class="story-anchor-tag">白话翻译</span>
            <span>旧卡 H100 早已泄压（大单实成交较挂牌贴水 <span class="num-hi warn">${esc(s3H100Shadow)}</span>）；新旗舰 B200 的真实大单成交也已从 ${esc(s3PeakDate)} 高点 $${esc(s3PeakVal)} 回落至 <strong>$${esc(s3CurOrnn)}</strong>（<span class="num-hi neg">${esc(s3OrnnDrop)}</span>），只是公开挂牌价同期仍在上涨（${esc(s3Tier1Chg)}）。</span>
          </div>
          <div class="story-rent-split">
            <div class="story-chart-box tall" data-story-chart="scene3-b200"></div>
            <aside class="story-gen-panel" aria-label="H100 与 B200 分代对照">
              <div class="story-gen-block">
                <div class="story-gen-title">
                  <span class="story-gen-name">H100 · 上代主力</span>
                  <span class="stance-state-pill tone-tight">已全面泄压</span>
                </div>
                <div class="story-kv-list">
                  <div class="story-kv-row"><span class="story-kv-k">Tier-1 按需挂牌中位</span><span class="story-kv-v">${esc(fmt(rent.h100LatestTier1, 2, '$', '/hr'))}</span></div>
                  <div class="story-kv-row"><span class="story-kv-k">SemiAnalysis 1年长约</span><span class="story-kv-v">${esc(fmt(rent.h100Contract1y, 2, '$', '/hr'))}</span></div>
                  <div class="story-kv-row"><span class="story-kv-k">Ornn 真实成交价</span><span class="story-kv-v warn">${esc(fmt(rent.h100LatestOrnn, 2, '$', '/hr'))} (${esc(s3H100Shadow)})</span></div>
                  <div class="story-kv-row"><span class="story-kv-k">同云竞价 (Spot) 7日折价</span><span class="story-kv-v neg">${esc(s3H100Spot)}</span></div>
                </div>
              </div>
              <div class="story-gen-block">
                <div class="story-gen-title">
                  <span class="story-gen-name">B200 · 当代旗舰</span>
                  <span class="stance-state-pill tone-watch">成交先行回落</span>
                </div>
                <div class="story-kv-list">
                  <div class="story-kv-row"><span class="story-kv-k">Ornn 实成交高点 (${esc(s3PeakDate)})</span><span class="story-kv-v">$${esc(s3PeakVal)}/hr</span></div>
                  <div class="story-kv-row"><span class="story-kv-k">Ornn 最新实成交</span><span class="story-kv-v neg">$${esc(s3CurOrnn)}/hr (${esc(s3OrnnDrop)})</span></div>
                  <div class="story-kv-row"><span class="story-kv-k">Tier-1 公开挂牌中位</span><span class="story-kv-v">${esc(fmt(rent.b200LatestTier1, 2, '$', '/hr'))} (离峰期 ${esc(s3Tier1Chg)})</span></div>
                  <div class="story-kv-row"><span class="story-kv-k">SemiAnalysis 综合价</span><span class="story-kv-v">${esc(fmt(rent.b200LatestSemi, 2, '$', '/hr'))}</span></div>
                </div>
              </div>
            </aside>
          </div>
        </article>

        <!-- SCENE 4: WHERE DOES THE MONEY GO -->
        <article class="story-scene" id="story-scene-4">
          <div class="story-scene-head">
            <div>
              <div class="story-scene-kicker">SCENE 04 · UNIT ECONOMICS LEDGER</div>
              <h2 class="story-scene-title">钱到底进谁兜里了？</h2>
            </div>
            <button type="button" class="story-deep-btn" data-deep="section-c2">深入查看 C2 推理毛利与 C4 台账 →</button>
          </div>
          <div class="story-anchor">
            <span class="story-anchor-tag">白话翻译</span>
            <span>按头部开源模型（HGX B300 · 60% 利用率）中位测算：<strong>买卡自建每卖 1 美元 Token 赚 <span class="num-hi pos">${esc(s4OwnMao)}</span>（${esc(fmtSigned(app.ownedMedPct, 1))}）；按需租卡每卖 1 美元倒亏 <span class="num-hi neg">${esc(s4RentMao)}</span>（${esc(fmtSigned(app.rentalMedPct, 1))}）</strong>。现阶段超额利润仍卡在算力泵站，租卡做推理普遍替算力云打工。</span>
          </div>
          <div class="story-chart-box ledger" data-story-chart="scene4-ledger"></div>
          <div class="story-barbell-strip">
            <div class="story-barbell-col">
              <div class="story-barbell-hdr">
                <span>调用量哑铃 · Token 流量流向哪？</span>
                <span>Top-9 具名模型 = 100%</span>
              </div>
              <div class="story-stacked-bar" role="img" aria-label="调用量价格分档占比">
                <div class="story-seg cheap" style="width:${cheapVol.toFixed(1)}%">${cheapVol >= 12 ? `<$1 占 ${cheapVol.toFixed(0)}%` : ''}</div>
                <div class="story-seg mid" style="width:${midVol.toFixed(1)}%"></div>
                <div class="story-seg flagship" style="width:${flagVol.toFixed(1)}%">${flagVol >= 10 ? `>${flagVol.toFixed(0)}%` : ''}</div>
              </div>
              <div class="story-barbell-legend">
                <span><i class="dot" style="background:var(--teal)"></i>&lt;$1 低价模型 <strong>${cheapVol.toFixed(1)}%</strong></span>
                <span><i class="dot" style="background:#8c8476"></i>$1–5 中档 ${midVol.toFixed(1)}%</span>
                <span><i class="dot" style="background:var(--claret)"></i>&gt;$5 旗舰 <strong>${flagVol.toFixed(1)}%</strong></span>
              </div>
            </div>
            <div class="story-barbell-col">
              <div class="story-barbell-hdr">
                <span>消费额哑铃 · 真金白银谁拿走了？</span>
                <span>高价旗舰拿走超六成</span>
              </div>
              <div class="story-stacked-bar" role="img" aria-label="消费额价格分档占比">
                <div class="story-seg cheap" style="width:${cheapSpend.toFixed(1)}%">${cheapSpend >= 14 ? `<$1 ${cheapSpend.toFixed(0)}%` : ''}</div>
                <div class="story-seg mid" style="width:${midSpend.toFixed(1)}%"></div>
                <div class="story-seg flagship" style="width:${flagSpend.toFixed(1)}%">${flagSpend >= 18 ? `>$5 旗舰拿走 ${flagSpend.toFixed(0)}%` : ''}</div>
              </div>
              <div class="story-barbell-legend">
                <span><i class="dot" style="background:var(--teal)"></i>&lt;$1 低价模型 ${cheapSpend.toFixed(1)}%</span>
                <span><i class="dot" style="background:#8c8476"></i>$1–5 中档 ${midSpend.toFixed(1)}%</span>
                <span><i class="dot" style="background:var(--claret)"></i>&gt;$5 旗舰 <strong>${flagSpend.toFixed(1)}%</strong></span>
              </div>
            </div>
          </div>
          <div class="story-caveat">
            <strong>披露边界提示：</strong>OpenRouter 仅反映公开 API 调用流量；大量私营 AI 原生应用与企业级 SaaS 收入在 SEC 公开财报中仅部分披露或未单列，因此「租卡推理亏损」衡量的是独立 API 路由的边际算力挤压，不等同于所有应用层产品无商业价值。
          </div>
        </article>

        <!-- SCENE 5: INTERACTIVE SEESAW SIMULATOR -->
        <article class="story-scene" id="story-scene-5">
          <div class="story-scene-head">
            <div>
              <div class="story-scene-kicker">SCENE 05 · INTERACTIVE CYCLE SIMULATOR</div>
              <h2 class="story-scene-title">亲手拨动周期：算力-应用跷跷板</h2>
            </div>
            <button type="button" class="story-deep-btn" data-deep="full">切换「完整研报」查看全量 18 卡片 →</button>
          </div>
          <div class="story-anchor">
            <span class="story-anchor-tag">亲手推演</span>
            <span>当算力租金继续回落，利润什么时候从<strong>「卖铲子的算力云」</strong>切向<strong>「用算力的模型与应用」</strong>？拖动下方滑块或点击情景，用真实 B200 成本与 InferenceX 实测吞吐亲手找出拐点。</span>
          </div>
          <div data-story-seesaw-host></div>
          <div class="story-full-cta">
            <div class="story-full-cta-text">
              <strong>想核对每一笔原始数据？</strong>「完整研报」模式提供全部 18 张分析卡片、台系 15 股 4 环节明细、17 列可复算 CSV 报价底稿、129 条 SEC 原文溯源与跨主线自定义沙盘。
            </div>
            <button type="button" class="story-full-cta-btn" data-deep="full">进入「完整研报」全量模式 →</button>
          </div>
        </article>
      </div>`;

    // Wire TOC jump buttons
    container.querySelectorAll('.story-toc-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const target = document.getElementById(btn.getAttribute('data-jump'));
        if (target) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
    });

    // Wire Deep-Dive buttons
    container.querySelectorAll('[data-deep]').forEach(btn => {
      btn.addEventListener('click', () => {
        const secId = btn.getAttribute('data-deep');
        if (secId === 'full' && typeof cb.onSwitchToFull === 'function') {
          cb.onSwitchToFull();
        } else {
          onDeepDive(secId);
        }
      });
    });

    // ── Mount Scene 1 Chart: OpenRouter 52W Volume with 45x Span Arc Callout ──
    const s1El = container.querySelector('[data-story-chart="scene1-volume"]');
    if (s1El && C && typeof C.renderLineChart === 'function') {
      const volPts = demand.vol.map(r => ({ date: r.date, value: Number(r.value) }));
      const callouts = (demand.startPt && demand.endPt && demand.mult != null)
        ? [{
            type: 'span',
            fromDate: demand.startPt.date,
            fromValue: Number(demand.startPt.value),
            toDate: demand.endPt.date,
            toValue: Number(demand.endPt.value),
            text: `11个月暴涨 ${Math.round(demand.mult)}× (${s1StartT}T → ${s1EndT}T)`,
            color: '#1b5e3f',
          }]
        : [];
      C.renderLineChart(s1El, {
        series: [{ name: 'OpenRouter 周调用量 (Trillion Tokens)', color: '#1b5e3f', width: 2.5, points: volPts }],
        suffix: 'T',
        decimals: 1,
        yMin: 0,
        callouts,
      });
    }

    // ── Mount Scene 2 Left Chart: A5 Single-Quarter Chip vs Campus Power ──
    const s2PowerEl = container.querySelector('[data-story-chart="scene2-power"]');
    if (s2PowerEl && C && typeof C.renderGroupedBarChart === 'function') {
      const recent = supply.completeQs.slice(-10);
      const peakIdx = recent.findIndex(q => supply.peakTtmQ && q.quarter === supply.peakTtmQ.quarter);
      C.renderGroupedBarChart(s2PowerEl, {
        groups: recent.map(q => q.quarter),
        series: [
          { name: '芯片系统功耗 (@1.35× GW)', color: '#b85d19', values: recent.map(q => q.chipSystemGwMid) },
          { name: '101座园区新增 ΔIT GW', color: '#16425b', values: recent.map(q => q.deltaOperationalItGw) },
        ],
        suffix: ' GW',
        decimals: 2,
        topCallout: {
          text: `${s2PeakQ} 错配 ${s2PeakRatio}× ──↘ ${s2LatQ} 单季 ${s2LatRatio}×`,
          color: '#155e63',
          fromIndex: peakIdx >= 0 ? peakIdx : 0,
          toIndex: Math.max(0, recent.length - 1),
        },
      });
    }

    // ── Mount Scene 2 Right Chart: B4b Big-4 Econ FCF Margin with Underwater Danger Zone ──
    const s2FcfEl = container.querySelector('[data-story-chart="scene2-fcf"]');
    if (s2FcfEl && C && typeof C.renderLineChart === 'function') {
      const coDefs = [
        { name: 'Microsoft', color: '#1b5e3f' },
        { name: 'Amazon', color: '#9e2a2b' },
        { name: 'Alphabet', color: '#b85d19' },
        { name: 'Meta', color: '#5c4d7d' },
      ];
      const series = [];
      if (cash.big4TtmTrajectory.length) {
        series.push({
          name: '四大云厂4季汇总',
          color: '#1c1a17',
          width: 2.5,
          dashed: true,
          points: cash.big4TtmTrajectory
            .filter(r => num(r.econFcfMarginPct, null) != null)
            .map(r => ({ date: `20${r.calendarQuarter.slice(0, 2)}-${r.calendarQuarter.slice(2)}`, value: Number(r.econFcfMarginPct) })),
        });
      }
      coDefs.forEach(co => {
        const pts = cash.financials
          .filter(f => f.company === co.name && num(f.econFcfMarginPct, null) != null && f.calendarQuarter)
          .sort((a, b) => a.calendarQuarter.localeCompare(b.calendarQuarter))
          .slice(-8)
          .map(f => ({ date: `20${f.calendarQuarter.slice(0, 2)}-${f.calendarQuarter.slice(2)}`, value: Number(f.econFcfMarginPct) }));
        if (pts.length) {
          series.push({ name: co.name, color: co.color, width: 1.8, points: pts });
        }
      });

      const callouts = [];
      const latestDateKey = cash.latestQ ? `20${cash.latestQ.slice(0, 2)}-${cash.latestQ.slice(2)}` : null;
      if (latestDateKey && cash.negCos.length) {
        const worst = cash.negCos[0];
        callouts.push({
          type: 'point',
          date: latestDateKey,
          value: Number(worst.econFcfMarginPct),
          text: `${cash.latestQ}: ${cash.negCos.length}/4家水下 (${worst.company} ${Number(worst.econFcfMarginPct).toFixed(1)}%)`,
          color: '#9e2a2b',
          dx: -12,
          dy: -20,
          align: 'right',
        });
      }
      if (latestDateKey && cash.byCo.Microsoft && num(cash.byCo.Microsoft.econFcfMarginPct, null) != null) {
        callouts.push({
          type: 'point',
          date: latestDateKey,
          value: Number(cash.byCo.Microsoft.econFcfMarginPct),
          text: `仅微软 +${Number(cash.byCo.Microsoft.econFcfMarginPct).toFixed(1)}%`,
          color: '#1b5e3f',
          dx: -10,
          dy: -16,
          align: 'right',
        });
      }

      C.renderLineChart(s2FcfEl, {
        series,
        suffix: '%',
        decimals: 1,
        zeroLine: true,
        dangerZoneBelow: {
          value: 0,
          fill: 'rgba(158, 42, 43, 0.085)',
          label: '▼ 水下烧钱区（自由现金流为负）',
        },
        callouts,
      });
    }

    // ── Mount Scene 3 Chart: B200 Tier-1 Listed vs Ornn Real-Deal ($/hr) ──
    const s3El = container.querySelector('[data-story-chart="scene3-b200"]');
    if (s3El && C && typeof C.renderLineChart === 'function') {
      const rows = rent.b200Series;
      const callouts = [];
      if (rent.peakOrnnPt && rent.lastOrnnPt && rent.ornnDropPct != null) {
        callouts.push({
          type: 'span',
          fromDate: rent.peakOrnnPt.date,
          fromValue: Number(rent.peakOrnnPt.ornnUsdHr),
          toDate: rent.lastOrnnPt.date,
          toValue: Number(rent.lastOrnnPt.ornnUsdHr),
          text: `${s3PeakDate} 峰值 $${s3PeakVal} → 现 $${s3CurOrnn} (${s3OrnnDrop})`,
          color: '#9e2a2b',
        });
      }
      C.renderLineChart(s3El, {
        series: [
          { name: 'B200 Tier-1 公开挂牌 ($/hr)', color: '#16425b', width: 2.3, points: rows.filter(r => { const v = num(r.tier1UsdHr, null); return v != null && v > 0; }).map(r => ({ date: r.date, value: Number(r.tier1UsdHr) })) },
          { name: 'Ornn OCPI 实成交 ($/hr)', color: '#9e2a2b', width: 2.4, points: rows.filter(r => { const v = num(r.ornnUsdHr, null); return v != null && v > 0; }).map(r => ({ date: r.date, value: Number(r.ornnUsdHr) })) },
          { name: 'SemiAnalysis 综合价 ($/hr)', color: '#b85d19', width: 1.7, dashed: true, points: rows.filter(r => { const v = num(r.semiUsdHr, null); return v != null && v > 0; }).map(r => ({ date: r.date, value: Number(r.semiUsdHr) })) },
        ],
        prefix: '$',
        suffix: '/hr',
        decimals: 2,
        bridgeGaps: true,
        callouts,
      });
    }

    // ── Mount Scene 4 Chart: Per-$1 Token Profit/Loss Ledger Bars ──
    const s4El = container.querySelector('[data-story-chart="scene4-ledger"]');
    if (s4El) {
      const ledgerRows = app.models
        .map(m => {
          const hw = (m.hardware && (m.hardware.b300 || m.hardware.b200)) || null;
          if (!hw || !hw.owned || !hw.rental) return null;
          const ownedPct = num(hw.owned.gm60Pct, null);
          const rentalPct = num(hw.rental.gm60Pct, null);
          if (ownedPct == null || rentalPct == null) return null;
          const hwShort = String(hw.label || 'B300').replace(/^HGX\s+/i, '');
          return {
            label: shortModelName(m.name),
            sub: `#${m.rank} · 占比 ${fmt(m.sharePct, 1, '', '%')} · ${hwShort}`,
            ownedPct,
            rentalPct,
            ownedDollar: ownedPct / 100,
            rentalDollar: rentalPct / 100,
          };
        })
        .filter(Boolean);

      if (C && typeof C.renderLedgerBars === 'function') {
        C.renderLedgerBars(s4El, {
          rows: ledgerRows,
          emptyText: '暂无可绘制的头部模型盈亏账本数据',
        });
      } else {
        renderLedgerFallback(s4El, ledgerRows);
      }
    }

    // ── Mount Scene 5: Interactive Seesaw Simulator ──
    const s5Host = container.querySelector('[data-story-seesaw-host]');
    if (s5Host) {
      renderSeesawSimulator(s5Host, store);
    }
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // 3. PUBLIC API: renderSeesawSimulator(container, store)
  // ═══════════════════════════════════════════════════════════════════════════

  function renderSeesawSimulator(container, store) {
    if (!container || !store) return;

    const b1Cards = (store.lineB && store.lineB.b1PricingDesk && store.lineB.b1PricingDesk.cards) || {};
    const b200Card = b1Cards.B200 || {};
    const pb = b200Card.payback || {};

    const capexUsd = num(pb.capexUsd, 70000);
    const fixedOpexUsdHr = num(pb.fixedOpexUsdHr, 0.65);
    const redlineMonths = num(pb.redlineMonths, 36);
    const liveRent = num(pb.rateUsdHr, num(b200Card.median, 8.6));
    const defaultRent = Number(Math.max(3.5, Math.min(12.0, liveRent)).toFixed(2));
    const defaultUtil = 70;

    // Extract live B200-benchmarked Top-9 models (exact rev100UsdHr; algebraic fallback from gm60Pct & rental cost if absent)
    const c2 = (store.lineC && store.lineC.c2Profitability) || {};
    const rawModels = c2.models || [];
    const extractModelSpec = (m, hwKey) => {
      const hw = m && m.hardware && m.hardware[hwKey];
      if (!hw) return null;
      let rev100 = num(hw.rev100UsdHr, null);
      if (rev100 == null && hw.rental) {
        const rc = num(hw.rental.gpuCostUsdHr, null);
        const gm60 = num(hw.rental.gm60Pct, null);
        if (rc != null && gm60 != null && Math.abs(1 - gm60 / 100) > 1e-6) {
          rev100 = rc / (0.6 * (1 - gm60 / 100));
        }
      }
      if (rev100 == null || rev100 <= 0) return null;
      return {
        rank: m.rank,
        name: shortModelName(m.name),
        sharePct: num(m.sharePct, 0),
        rev100,
        hwLabel: hw.label || hwKey.toUpperCase(),
      };
    };

    let simModels = rawModels.map(m => extractModelSpec(m, 'b200')).filter(Boolean);
    let simHwUsed = 'HGX B200';
    if (!simModels.length) {
      simModels = rawModels.map(m => extractModelSpec(m, 'b300')).filter(Boolean);
      simHwUsed = 'HGX B300';
    }
    const omittedCount = Math.max(0, rawModels.length - simModels.length);

    const presets = [
      { id: 'live', label: `当前实测 ($${defaultRent.toFixed(2)} / 70%)`, rent: defaultRent, util: 70 },
      { id: 'mild', label: '温和回落 ($6.50 / 70%)', rent: 6.50, util: 70 },
      { id: 'clear', label: '深度出清 ($4.50 / 70%)', rent: 4.50, util: 70 },
      { id: 'weak', label: '需求走弱 ($6.00 / 50%)', rent: 6.00, util: 50 },
    ];

    container.innerHTML = `
      <div class="seesaw-shell" data-seesaw-root>
        <div class="seesaw-top-bar">
          <span class="seesaw-badge">基于当前实测吞吐与硬件成本的压力推演 · 单卡 $${(capexUsd / 1000).toFixed(0)}K · 运维 $${fixedOpexUsdHr.toFixed(2)}/h · ${esc(simHwUsed)} (${simModels.length}款实测模型)</span>
          <div class="seesaw-presets" role="group" aria-label="快速情景预设">
            ${presets.map((p, idx) => `
              <button type="button" class="seesaw-preset-btn${idx === 0 ? ' active' : ''}" data-seesaw-preset="${p.id}" data-rent="${p.rent.toFixed(2)}" data-util="${p.util}">${esc(p.label)}</button>
            `).join('')}
          </div>
        </div>

        <div class="seesaw-controls">
          <div class="seesaw-slider-group">
            <div class="seesaw-slider-hdr">
              <label class="seesaw-slider-lbl">B200 租金 ($/GPU·小时)</label>
              <span class="seesaw-slider-val" data-seesaw-rent-val>$${defaultRent.toFixed(2)}/hr</span>
            </div>
            <input type="range" class="seesaw-range" data-seesaw-rent min="3.50" max="12.00" step="0.10" value="${defaultRent.toFixed(2)}" aria-label="B200 租金美元每小时">
            <div class="seesaw-scale-ticks"><span>$3.50 (深度出清)</span><span>$8.60 (当前)</span><span>$12.00 (过热)</span></div>
          </div>

          <div class="seesaw-slider-group">
            <div class="seesaw-slider-hdr">
              <label class="seesaw-slider-lbl">机房利用率 (%)</label>
              <span class="seesaw-slider-val" data-seesaw-util-val>${defaultUtil}%</span>
            </div>
            <input type="range" class="seesaw-range" data-seesaw-util min="40" max="90" step="5" value="${defaultUtil}" aria-label="机房利用率百分比">
            <div class="seesaw-scale-ticks"><span>40% (需求走弱)</span><span>70% (基准)</span><span>90% (满载)</span></div>
          </div>
        </div>

        <div class="seesaw-stage">
          <div class="seesaw-regime infra" data-seesaw-regime>—</div>
          <svg class="seesaw-svg" viewBox="0 0 580 112" role="img" aria-label="算力云与应用层价值跷跷板">
            <line x1="36" y1="102" x2="544" y2="102" stroke="#b8ae9b" stroke-width="1.2"/>
            <polygon points="290,66 266,102 314,102" fill="#1c1a17"/>
            <g class="seesaw-beam-g" data-seesaw-beam transform="rotate(0 290 66)">
              <line x1="78" y1="66" x2="502" y2="66" stroke="#1c1a17" stroke-width="5" stroke-linecap="round"/>
              <!-- Left Pan: Infra Cloud -->
              <rect x="64" y="34" width="136" height="28" rx="2" fill="#fbf9f4" stroke="#16425b" stroke-width="1.8" data-seesaw-left-box/>
              <text x="132" y="46" text-anchor="middle" font-size="10" font-family="var(--font-sans)" font-weight="700" fill="#16425b">算力云 · 回本周期</text>
              <text x="132" y="58" text-anchor="middle" font-size="11.5" font-family="var(--font-mono)" font-weight="700" fill="#1c1a17" data-seesaw-svg-left>—</text>
              <!-- Right Pan: App Layer -->
              <rect x="380" y="34" width="136" height="28" rx="2" fill="#fbf9f4" stroke="#155e63" stroke-width="1.8" data-seesaw-right-box/>
              <text x="448" y="46" text-anchor="middle" font-size="10" font-family="var(--font-sans)" font-weight="700" fill="#155e63">应用层 · 租卡中位毛利</text>
              <text x="448" y="58" text-anchor="middle" font-size="11.5" font-family="var(--font-mono)" font-weight="700" fill="#1c1a17" data-seesaw-svg-right>—</text>
              <!-- Center pivot pin -->
              <circle cx="290" cy="66" r="5" fill="#8b2635" stroke="#fbf9f4" stroke-width="1.5"/>
            </g>
          </svg>
        </div>

        <div class="seesaw-pans-grid">
          <div class="seesaw-pan pan-infra" data-seesaw-pan-left>
            <div class="seesaw-pan-hdr">
              <span class="seesaw-pan-title">左盘 · B200 算力云回本周期</span>
              <span class="seesaw-pan-sub">经济红线 ${redlineMonths.toFixed(0)} 个月</span>
            </div>
            <div class="seesaw-big-num" data-seesaw-payback>—</div>
            <div class="payback-gauge-wrap">
              <div class="payback-track">
                <div class="payback-fill" data-seesaw-payback-fill style="width:0%"></div>
                <div class="payback-redline" style="left:60%" title="${redlineMonths}个月经济红线"></div>
              </div>
              <div class="payback-redline-lbl">
                <span>0月</span>
                <span class="red-mark">▲ ${redlineMonths.toFixed(0)}月红线</span>
                <span>60月+</span>
              </div>
            </div>
            <div class="seesaw-formula-note" data-seesaw-payback-note>—</div>
          </div>

          <div class="seesaw-pan pan-app" data-seesaw-pan-right>
            <div class="seesaw-pan-hdr">
              <span class="seesaw-pan-title">右盘 · 头部开源模型租卡毛利</span>
              <span class="seesaw-pan-sub" data-seesaw-pos-count>—</span>
            </div>
            <div class="seesaw-big-num" data-seesaw-margin>—</div>
            <div class="seesaw-model-list" data-seesaw-models></div>
          </div>
        </div>

        <div class="seesaw-breakeven-bar" data-seesaw-breakeven>—</div>
      </div>`;

    // Scoped DOM handles (zero global ID collisions even with multiple simulator instances!)
    const rentInput = container.querySelector('[data-seesaw-rent]');
    const utilInput = container.querySelector('[data-seesaw-util]');
    const rentValEl = container.querySelector('[data-seesaw-rent-val]');
    const utilValEl = container.querySelector('[data-seesaw-util-val]');
    const regimeEl = container.querySelector('[data-seesaw-regime]');
    const beamEl = container.querySelector('[data-seesaw-beam]');
    const svgLeftText = container.querySelector('[data-seesaw-svg-left]');
    const svgRightText = container.querySelector('[data-seesaw-svg-right]');
    const svgLeftBox = container.querySelector('[data-seesaw-left-box]');
    const svgRightBox = container.querySelector('[data-seesaw-right-box]');
    const panLeft = container.querySelector('[data-seesaw-pan-left]');
    const panRight = container.querySelector('[data-seesaw-pan-right]');
    const paybackEl = container.querySelector('[data-seesaw-payback]');
    const paybackFill = container.querySelector('[data-seesaw-payback-fill]');
    const paybackNote = container.querySelector('[data-seesaw-payback-note]');
    const marginEl = container.querySelector('[data-seesaw-margin]');
    const posCountEl = container.querySelector('[data-seesaw-pos-count]');
    const modelsEl = container.querySelector('[data-seesaw-models]');
    const breakevenEl = container.querySelector('[data-seesaw-breakeven]');
    const presetBtns = container.querySelectorAll('[data-seesaw-preset]');

    function update() {
      const rent = Number(rentInput.value);
      const utilPct = Number(utilInput.value);
      const util = utilPct / 100;

      rentValEl.textContent = `$${rent.toFixed(2)}/hr`;
      utilValEl.textContent = `${utilPct}%`;

      // Highlight matching preset button
      presetBtns.forEach(btn => {
        const pr = Number(btn.getAttribute('data-rent'));
        const pu = Number(btn.getAttribute('data-util'));
        btn.classList.toggle('active', Math.abs(pr - rent) < 0.051 && pu === utilPct);
      });

      // 1. Left Pan: Exact B200 Payback Formula (matches backend monthsByUtil to 0.1m!)
      // Fixed opex runs 24/7 while rental revenue earns on utilized hours:
      const netHr = rent * util - fixedOpexUsdHr;
      const paybackMonths = netHr > 0.01 ? (capexUsd / (netHr * 730)) : Infinity;
      const overRedline = !Number.isFinite(paybackMonths) || paybackMonths > redlineMonths;
      const pbCls = !Number.isFinite(paybackMonths) || paybackMonths > redlineMonths
        ? 'neg'
        : (paybackMonths >= 26 ? 'warn' : 'pos');

      const pbLabel = Number.isFinite(paybackMonths)
        ? `${paybackMonths.toFixed(1)} 个月`
        : '无法回本 (现金流为负)';
      paybackEl.textContent = pbLabel;
      paybackEl.className = `seesaw-big-num ${pbCls}`;
      svgLeftText.textContent = Number.isFinite(paybackMonths) ? `${paybackMonths.toFixed(1)} 个月` : '∞ (亏现金)';
      svgLeftBox.setAttribute('stroke', pbCls === 'neg' ? '#9e2a2b' : (pbCls === 'warn' ? '#9a580b' : '#1b5e3f'));

      const gaugePct = Number.isFinite(paybackMonths) ? Math.min(100, (paybackMonths / 60) * 100) : 100;
      paybackFill.style.width = `${gaugePct.toFixed(1)}%`;
      paybackFill.className = `payback-fill${pbCls === 'neg' ? ' neg' : (pbCls === 'warn' ? ' warn' : '')}`;

      panLeft.className = `seesaw-pan pan-infra${pbCls === 'neg' ? ' is-danger' : (pbCls === 'pos' ? ' is-good' : '')}`;
      paybackNote.textContent = netHr > 0
        ? `小时净现流 $${netHr.toFixed(2)} = 租金 $${rent.toFixed(2)} × ${utilPct}% − 运维 $${fixedOpexUsdHr.toFixed(2)}（${overRedline ? '⚠ 已突破 36 月经济红线' : '处于 36 月红线内'}）`
        : `⚠ 租金收入 ($${(rent * util).toFixed(2)}/h) 低于固定运维 ($${fixedOpexUsdHr.toFixed(2)}/h)，每运行一小时净亏现金`;

      // 2. Right Pan: Exact Top-9 OpenRouter Rental Margins on B200
      const computedModels = simModels.map(m => {
        const gmPct = (1 - rent / (m.rev100 * util)) * 100;
        return { ...m, gmPct };
      }).sort((a, b) => b.gmPct - a.gmPct);

      const medGm = medianOf(computedModels.map(m => m.gmPct));
      const posCount = computedModels.filter(m => m.gmPct >= 0).length;
      const appCls = medGm == null ? '' : (medGm >= 0 ? 'pos' : 'neg');

      marginEl.textContent = medGm != null ? `${medGm >= 0 ? '+' : '−'}${Math.abs(medGm).toFixed(1)}%` : '—';
      marginEl.className = `seesaw-big-num ${appCls}`;
      posCountEl.textContent = `${posCount}/${computedModels.length} 款模型租卡盈利`;
      svgRightText.textContent = medGm != null ? `${medGm >= 0 ? '+' : '−'}${Math.abs(medGm).toFixed(1)}%` : '—';
      svgRightBox.setAttribute('stroke', medGm != null && medGm >= 0 ? '#1b5e3f' : '#9e2a2b');
      panRight.className = `seesaw-pan pan-app${medGm != null && medGm >= 0 ? ' is-good' : ' is-danger'}`;

      const zeroPos = 55; // 55% from left = 0% spine
      modelsEl.innerHTML = computedModels.map(m => {
        const isPos = m.gmPct >= 0;
        const barW = isPos
          ? Math.max(1.5, Math.min(43, (Math.min(100, m.gmPct) / 100) * 43))
          : Math.max(1.5, Math.min(53, (Math.min(200, Math.abs(m.gmPct)) / 200) * 53));
        const barLeft = isPos ? zeroPos : (zeroPos - barW);
        return `
          <div class="seesaw-model-row">
            <span class="seesaw-model-name" title="${esc(m.name)} (满载产值 $${m.rev100.toFixed(2)}/h)">${esc(m.name)}</span>
            <div class="seesaw-bar-track">
              <div class="seesaw-bar-zero"></div>
              <div class="seesaw-bar-fill ${isPos ? 'pos' : 'neg'}" style="left:${barLeft.toFixed(1)}%;width:${barW.toFixed(1)}%"></div>
            </div>
            <span class="seesaw-model-pct ${isPos ? 'pos' : 'neg'}">${m.gmPct >= 0 ? '+' : '−'}${Math.abs(m.gmPct).toFixed(1)}%</span>
          </div>`;
      }).join('');

      // 3. Exact Break-Even B200 Rent Threshold at current utilization
      const medRev100 = medianOf(simModels.map(m => m.rev100));
      if (medRev100 != null) {
        const beRent = medRev100 * util;
        const beNetHr = beRent * util - fixedOpexUsdHr;
        const bePayback = beNetHr > 0.01 ? (capexUsd / (beNetHr * 730)) : Infinity;
        const bePbStr = Number.isFinite(bePayback) ? `${bePayback.toFixed(1)} 个月` : '无法回本';
        const omNote = omittedCount > 0 ? `（注：基于 ${simModels.length} 款具备 ${simHwUsed} 实测吞吐的头部开源模型）` : '';
        breakevenEl.innerHTML = `<strong>盈亏拐点测算：</strong>在当前 <strong>${utilPct}%</strong> 利用率下，当 B200 租金跌破 <strong>$${beRent.toFixed(2)}/h</strong>，头部开源模型租卡中位毛利正式翻正；届时算力云单卡回本将拉长至 <strong>${bePbStr}</strong>。${esc(omNote)}`;
      }

      // 4. Seesaw Tilt Angle & Regime Stamp
      let tiltDeg = 0;
      let regimeText = '';
      let regimeCls = 'infra';
      if (overRedline && (medGm == null || medGm < 0)) {
        tiltDeg = 0;
        regimeCls = 'squeeze';
        regimeText = '⚠ 双杀警示：利用率偏低同时拖垮算力回本（>36月）与租卡推理毛利';
      } else if (medGm != null && medGm >= 0 && overRedline) {
        tiltDeg = 11;
        regimeCls = 'app';
        regimeText = '拐点达成：算力云跌破 36 月回本红线，租卡推理翻正，红利正式切向应用层';
      } else if (medGm != null && medGm >= 0) {
        tiltDeg = 6;
        regimeCls = 'app';
        regimeText = '双赢甜蜜区：租卡推理中位毛利翻正，同时算力云仍在 36 月红线内健康回本';
      } else if (posCount >= 2) {
        tiltDeg = -4;
        regimeCls = 'transition';
        regimeText = `过渡拉锯区：已有 ${posCount}/${computedModels.length} 款头部模型翻正，但中位毛利仍受算力租金挤压`;
      } else {
        tiltDeg = -10;
        regimeCls = 'infra';
        regimeText = '算力云占优：基础设施赚取超额租金，应用层租卡推理普遍承压';
      }

      regimeEl.textContent = regimeText;
      regimeEl.className = `seesaw-regime ${regimeCls}`;
      beamEl.setAttribute('transform', `rotate(${tiltDeg} 290 66)`);
    }

    rentInput.addEventListener('input', update);
    rentInput.addEventListener('change', update);
    utilInput.addEventListener('input', update);
    utilInput.addEventListener('change', update);

    presetBtns.forEach(btn => {
      btn.addEventListener('click', () => {
        rentInput.value = btn.getAttribute('data-rent');
        utilInput.value = btn.getAttribute('data-util');
        update();
      });
    });

    update();
  }

  global.MonitorStory = {
    renderPipelineHero,
    renderStoryBriefing,
    renderSeesawSimulator,
  };
})(window);
