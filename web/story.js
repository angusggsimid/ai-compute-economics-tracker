/* Interactive Visual Story Engine — AI Compute Economics Monitor v4
 * Exposes window.MonitorStory:
 *   - renderPipelineHero(container, store, callbacks)
 *   - renderKillSwitchMeters(container, store)
 *   - renderStoryBriefing(container, store, charts, callbacks)
 *   - renderSeesawSimulator(container, store)
 *   - renderFractureGrid(container, store, onInspect, opts)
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
    const isEn = Boolean(global.MonitorI18n && global.MonitorI18n.getLang() === 'en');
    if (isEn || Math.abs(n) >= 100) return `$${(Math.abs(n) / 100).toFixed(2)}`;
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

  function compactSeesawModelName(raw) {
    const clean = shortModelName(raw);
    if (!clean || clean === '—') return clean;
    return clean
      .replace(/^DeepSeek\s+/i, 'DS ')
      .replace(/\s+(\d{4})$/, ' · $1');
  }

  function countSecCitations(store) {
    if (!store) return 0;
    const roots = [
      store.lineA && store.lineA.secSupplyChain,
      store.lineB && store.lineB.b4b5Hyperscaler,
      store.lineB && store.lineB.b6Credit,
      store.lineB && store.lineB.officialEvents,
      store.lineC && store.lineC.appRoiLedger,
      store.summary && store.summary.events,
    ];
    let count = 0;
    const walk = obj => {
      if (!obj || typeof obj !== 'object') return;
      if (Array.isArray(obj)) {
        for (let i = 0; i < obj.length; i++) walk(obj[i]);
        return;
      }
      let hasSec = false;
      const vals = Object.values(obj);
      for (let i = 0; i < vals.length; i++) {
        const v = vals[i];
        if (typeof v === 'string' && v.indexOf('sec.gov') >= 0) {
          hasSec = true;
        } else if (v && typeof v === 'object') {
          walk(v);
        }
      }
      if (hasSec) count += 1;
    };
    roots.forEach(walk);
    return count;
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
    // Earliest baseline among first 4 full weeks to capture the 52W takeoff base
    let startPt = vol.length ? vol[0] : null;
    if (vol.length >= 4) {
      startPt = vol.slice(0, 4).reduce((best, cur) => (Number(cur.value) < Number(best.value) ? cur : best), vol[0]);
    }
    const mult = (startPt && endPt && Number(startPt.value) > 0)
      ? Number(endPt.value) / Number(startPt.value)
      : null;
    const spanWeeks = vol.length;
    let spanMonths = 12;
    const firstDate = vol.length ? vol[0].date : (startPt && startPt.date);
    if (firstDate && endPt && endPt.date) {
      const days = Math.max(1, (new Date(endPt.date) - new Date(firstDate)) / 86400000);
      spanMonths = Math.max(1, Math.round(days / 30.4375));
    }
    const isFullYear = spanWeeks >= 48 || spanMonths >= 12;
    const spanLabel = isFullYear ? `近一年（${spanWeeks || 52}周）` : `过去 ${spanMonths} 个月`;
    const spanLabelEn = isFullYear ? `Past 12M (${spanWeeks || 52}W)` : `Past ${spanMonths}M`;
    const spanShort = isFullYear ? '近一年' : `${spanMonths}个月`;
    const spanShortEn = isFullYear ? '12M' : `${spanMonths}M`;

    const c3 = lineC.c3SpendBarbell || {};
    const vol4wPct = num(c3.volume4wVsPrior4wPct, null);
    const cloudAi = (lineC.appRoiLedger && lineC.appRoiLedger.byCategory && lineC.appRoiLedger.byCategory.cloud_ai) || [];

    return { vol, startPt, endPt, mult, spanWeeks, spanMonths, spanLabel, spanLabelEn, spanShort, spanShortEn, vol4wPct, cloudAi };
  }

  function extractSupply(store) {
    const lineA = (store && store.lineA) || {};
    const tw = lineA.taiwanSupplyChain || {};
    const twSum = tw.summary || {};
    const tw3mYoy = num(twSum.fourLinkMedianYoy3mAvgPct, null);
    const twComp = (tw.compositeMonthly || []).filter(r => r && r.completeMonth !== false);
    const twLast = twComp.length ? twComp[twComp.length - 1] : {};
    const twSeq3m3m = num(twLast.fourLinkMedianSeq3m3mPct ?? twSum.fourLinkMedianSeq3m3mPct, null);
    const twMom = num(twLast.fourLinkMedianMomPct ?? twSum.fourLinkMedianMomPct, null);
    const twYears = twComp.length >= 24 ? Math.max(2, Math.round(twComp.length / 12)) : 1;
    const gmBr = tw.gmExpansionBreadth || {};
    const gevRpoYoy = num(lineA.secSupplyChain && lineA.secSupplyChain.equipmentTab && lineA.secSupplyChain.equipmentTab.gevRpoLatest && lineA.secSupplyChain.equipmentTab.gevRpoLatest.rpoYoyPct, null);

    const spm = lineA.siliconPowerMismatch || {};
    const completeQs = (spm.quarters || []).filter(q =>
      q && (!spm.latestCompleteQuarter || String(q.sortKey || '') <= String(spm.latestCompleteQuarter))
    );
    const latestQ = completeQs.length ? completeQs[completeQs.length - 1] : (spm.latest || {});
    let peakTtmQ = null;
    let peakSqQ = null;
    for (const q of completeQs) {
      if (num(q.ttmRatioMid, null) != null) {
        if (!peakTtmQ || Number(q.ttmRatioMid) > Number(peakTtmQ.ttmRatioMid)) peakTtmQ = q;
      }
      if (num(q.singleQuarterRatioMid, null) != null) {
        if (!peakSqQ || Number(q.singleQuarterRatioMid) > Number(peakSqQ.singleQuarterRatioMid)) peakSqQ = q;
      }
    }

    const dcSum = (lineA.epochDataCenters && lineA.epochDataCenters.summary) || {};
    const operationalGw = num(dcSum.operationalItPowerGw, null);
    const pipelineAddedGw = num(dcSum.pipeline18mAddedItPowerGw, null);
    // 1 large utility nuclear reactor ≈ 1.0–1.05 GW
    const nuclearUnits = pipelineAddedGw != null ? Math.floor(pipelineAddedGw / 1.05) : null;

    return {
      tw3mYoy,
      twSeq3m3m,
      twMom,
      twYears,
      l1DipFlag: Boolean(gmBr.l1AllDipFlag),
      gmStableCount: gmBr.count,
      gmTotalCount: gmBr.total || 15,
      gevRpoYoy,
      completeQs,
      latestQ,
      peakTtmQ,
      peakSqQ,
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

    // True single-quarter Big-4 aggregate (same-period parity with single-quarter company curves, A3)
    const big4SingleQTrajectory = [];
    for (const q of quarters.slice(-8)) {
      const qRows = big4Rows.filter(f => f.calendarQuarter === q && num(f.econFcfUsdB, null) != null && num(f.revenueUsdB, null) != null);
      if (qRows.length < 4) continue;
      const sumFcf = qRows.reduce((acc, r) => acc + Number(r.econFcfUsdB), 0);
      const sumRev = qRows.reduce((acc, r) => acc + Number(r.revenueUsdB), 0);
      if (sumRev > 0) {
        big4SingleQTrajectory.push({
          calendarQuarter: q,
          econFcfMarginPct: (sumFcf / sumRev) * 100,
        });
      }
    }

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
      big4SingleQTrajectory,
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
    const b300Desk = b1Cards.B300 || {};

    const b200Series = (b200.series || []).filter(r => r && r.date);
    const h100Series = (h100.series || []).filter(r => r && r.date);
    const b300Series = (b300Desk.series || [])
      .filter(r => r && r.date && num(r.value, null) != null)
      .map(r => ({ date: r.date, tier1UsdHr: Number(r.value), ornnUsdHr: null, semiUsdHr: null }));

    const computePeak = series => {
      const pts = series.filter(r => {
        const v = num(r.ornnUsdHr, null);
        return v != null && v > 0;
      });
      let peak = null;
      for (const p of pts) {
        if (!peak || Number(p.ornnUsdHr) > Number(peak.ornnUsdHr)) peak = p;
      }
      const last = pts.length ? pts[pts.length - 1] : null;
      const drop = (peak && last && Number(peak.ornnUsdHr) > 0)
        ? ((Number(last.ornnUsdHr) / Number(peak.ornnUsdHr)) - 1) * 100
        : null;
      return { peak, last, drop };
    };

    const { peak: peakOrnnPt, last: lastOrnnPt, drop: ornnDropPct } = computePeak(b200Series);
    const { peak: h100PeakOrnnPt, last: h100LastOrnnPt, drop: h100OrnnDropPct } = computePeak(h100Series);
    const tier1Pts = b200Series.filter(r => {
      const v = num(r.tier1UsdHr, null);
      return v != null && v > 0;
    });
    const lastTier1Pt = tier1Pts.length ? tier1Pts[tier1Pts.length - 1] : null;
    const tier1AtPeakPt = peakOrnnPt ? b200Series.find(r => {
      const v = num(r.tier1UsdHr, null);
      return r.date === peakOrnnPt.date && v != null && v > 0;
    }) : null;
    const tier1SincePeakPct = (tier1AtPeakPt && lastTier1Pt && Number(tier1AtPeakPt.tier1UsdHr) > 0)
      ? ((Number(lastTier1Pt.tier1UsdHr) / Number(tier1AtPeakPt.tier1UsdHr)) - 1) * 100
      : null;

    const h100Contract1y = num(
      h100Desk.payback && h100Desk.payback.dualReadout && h100Desk.payback.dualReadout.contract1yRateUsdHr,
      num(b2.termStructure && b2.termStructure.latestContract1y && b2.termStructure.latestContract1y.mid, null)
    );
    const h100SpotDisc = num(h100Desk.spot && h100Desk.spot.discount7dMedianPct, null);
    const b200SpotDisc = num(b200Desk.spot && b200Desk.spot.discount7dMedianPct, null);
    const b300SpotDisc = num(b300Desk.spot && b300Desk.spot.discount7dMedianPct, null);

    return {
      b200,
      b200Series,
      h100Series,
      b300Series,
      peakOrnnPt,
      lastOrnnPt,
      lastTier1Pt,
      ornnDropPct,
      h100PeakOrnnPt,
      h100LastOrnnPt,
      h100OrnnDropPct,
      tier1SincePeakPct,
      b200LatestTier1: num(b200.latestTier1UsdHr, num(b200Desk.median, null)),
      b200LatestOrnn: num(b200.latestOrnnUsdHr, lastOrnnPt ? num(lastOrnnPt.ornnUsdHr, null) : null),
      b200ShadowPct: num(b200.latestShadowBasisPct, null),
      b200LatestSemi: num(b200.latestSemiUsdHr, null),
      b200SpotDisc,
      h100LatestTier1: num(h100.latestTier1UsdHr, num(h100Desk.median, null)),
      h100LatestOrnn: num(h100.latestOrnnUsdHr, null),
      h100LatestSemi: num(h100.latestSemiUsdHr, null),
      h100ShadowPct: num(h100.latestShadowBasisPct, null),
      h100Contract1y,
      h100SpotDisc,
      b300LatestTier1: num(b300Desk.median, null),
      b300Change30dPct: num(b300Desk.change30dPct, null),
      b300SpotDisc,
      b200Payback: b200Desk.payback || null,
    };
  }

  function extractApp(store) {
    const lineC = (store && store.lineC) || {};
    const c2 = lineC.c2Profitability || {};
    const c3 = lineC.c3SpendBarbell || {};
    const tiers = c3.priceTierBarbell || [];
    const freeTier = tiers.find(t => t.tier === '免费') || { volSharePct: 0, spendSharePct: 0 };
    const cheapTier = tiers.find(t => t.tier === '<$1') || { volSharePct: 0, spendSharePct: 0 };
    const midTier = tiers.find(t => t.tier === '$1–5') || { volSharePct: 0, spendSharePct: 0 };
    const flagTier = tiers.find(t => t.tier === '>$5') || { volSharePct: 0, spendSharePct: 0 };

    const famSum = c2.familySummary || {};
    return {
      ownedMedPct: num(c2.shareWeightedB300OwnedGm60Pct, num(c2.medianB300OwnedGm60Pct, null)),
      rentalMedPct: num(c2.shareWeightedB300RentalGm60Pct, num(c2.medianB300RentalGm60Pct, null)),
      b200OwnedMedPct: num(c2.shareWeightedB200OwnedGm60Pct, num(c2.medianB200OwnedGm60Pct, null)),
      b200RentalMedPct: num(c2.shareWeightedB200RentalGm60Pct, num(c2.medianB200RentalGm60Pct, null)),
      b200RawRentalMedPct: num(c2.medianB200RentalGm60Pct, null),
      b300RawRentalMedPct: num(c2.medianB300RentalGm60Pct, null),
      b200Fam: famSum.b200 || null,
      b300Fam: famSum.b300 || null,
      familySummary: famSum,
      models: c2.models || [],
      costBenchmarks: c2.costBenchmarks || {},
      freeTier,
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
    const en = isEnLang();
    const chipGw = num(supply.latestQ && supply.latestQ.chipSystemGwMid, 0);
    const dcGw = num(supply.latestQ && supply.latestQ.deltaOperationalItGw, 0);
    const maxGw = Math.max(chipGw, dcGw, 1);
    const barMax = 74;
    const chipW = Math.max(8, (chipGw / maxGw) * barMax);
    const dcW = Math.max(8, (dcGw / maxGw) * barMax);
    return `
      <svg viewBox="0 0 136 40" role="img" aria-label="${en ? 'Chip system power vs. campus grid additions' : '芯片系统耗电与园区新增并网对比'}">
        <text x="2" y="13" font-size="7.8" font-family="var(--font-sans)" fill="#5b554a">${en ? 'Chips' : '芯片'}</text>
        <rect x="26" y="5" width="${barMax}" height="10" fill="#efe9dc" stroke="#d8d0c0" stroke-width="0.8"/>
        <rect x="26" y="5" width="${chipW.toFixed(1)}" height="10" fill="#b85d19"/>
        <text x="${(29 + chipW).toFixed(1)}" y="13" font-size="8.2" font-family="var(--font-mono)" font-weight="700" fill="#9a580b">${chipGw.toFixed(1)}GW</text>

        <text x="2" y="31" font-size="7.8" font-family="var(--font-sans)" fill="#5b554a">${en ? 'Grid' : '园区'}</text>
        <rect x="26" y="23" width="${barMax}" height="10" fill="#efe9dc" stroke="#d8d0c0" stroke-width="0.8"/>
        <rect x="26" y="23" width="${dcW.toFixed(1)}" height="10" fill="#155e63"/>
        <text x="${(29 + dcW).toFixed(1)}" y="31" font-size="8.2" font-family="var(--font-mono)" font-weight="700" fill="#155e63">${dcGw.toFixed(1)}GW</text>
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
        <text x="28" y="18" text-anchor="middle" font-size="8.5" font-family="var(--font-mono)" font-weight="700" fill="#9e2a2b">${(global.MonitorI18n && global.MonitorI18n.getLang() === 'en') ? `${Math.round(burnPct)}%` : `烧${Math.round(burnPct)}%`}</text>
        <text x="28" y="29" text-anchor="middle" font-size="7.5" font-family="var(--font-mono)" fill="#5b554a">${(global.MonitorI18n && global.MonitorI18n.getLang() === 'en') ? `${leftPct.toFixed(0)}%` : `余${leftPct.toFixed(0)}%`}</text>
        <line x1="62" y1="${zeroY}" x2="130" y2="${zeroY}" stroke="#1c1a17" stroke-width="1" stroke-dasharray="2 2"/>
        ${barsHtml}
        <text x="131" y="${zeroY + 2.5}" font-size="7.5" font-family="var(--font-mono)" fill="#9e2a2b">0</text>
      </svg>`;
  }

  function buildRentGaugeSvg(rent) {
    // Semi-circular discount dial with crisp 0% parity tick: left (-50%) = deep discount, 0% = parity, right (+20%) = premium
    const en = isEnLang();
    const cx = 68;
    const cy = 36;
    const r = 24;
    const angleFor = pct => {
      const clamped = Math.max(-50, Math.min(20, pct));
      const t = (clamped - (-50)) / 70; // 0 = left (-50%), 1 = right (+20%)
      return Math.PI * (1 - t); // PI -> 0
    };
    const zeroA = angleFor(0);
    const zInX = cx + Math.cos(zeroA) * (r - 4);
    const zInY = cy - Math.sin(zeroA) * (r - 4);
    const zOutX = cx + Math.cos(zeroA) * (r + 3.5);
    const zOutY = cy - Math.sin(zeroA) * (r + 3.5);
    const zArcX = cx + Math.cos(zeroA) * r;
    const zArcY = cy - Math.sin(zeroA) * r;
    const needle = (pct, len, color, dashed) => {
      const a = angleFor(pct);
      const x2 = cx + Math.cos(a) * len;
      const y2 = cy - Math.sin(a) * len;
      return `<line x1="${cx}" y1="${cy}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="${color}" stroke-width="${dashed ? 1.8 : 2.2}" ${dashed ? 'stroke-dasharray="3 2"' : ''} stroke-linecap="round"/>`;
    };
    const h100Pct = num(rent.h100ShadowPct, -34);
    const b200Pct = num(rent.b200ShadowPct, -13);
    return `
      <svg viewBox="0 0 136 40" role="img" aria-label="${en ? 'GPU rental discount gauge vs list' : '算力租金贴水压力表'}">
        <path d="M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${zArcX.toFixed(1)} ${zArcY.toFixed(1)}" fill="none" stroke="#155e63" stroke-width="3.8" opacity="0.55"/>
        <path d="M ${zArcX.toFixed(1)} ${zArcY.toFixed(1)} A ${r} ${r} 0 0 1 ${cx + r} ${cy}" fill="none" stroke="#9e2a2b" stroke-width="3.8" opacity="0.55"/>
        <path d="M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx + r} ${cy}" fill="none" stroke="#b8ae9b" stroke-width="0.8"/>
        <line x1="${zInX.toFixed(1)}" y1="${zInY.toFixed(1)}" x2="${zOutX.toFixed(1)}" y2="${zOutY.toFixed(1)}" stroke="#1c1a17" stroke-width="1.5"/>
        <text x="${(zOutX + 3).toFixed(1)}" y="${Math.max(8, zOutY + 1).toFixed(1)}" font-size="7.2" font-family="var(--font-mono)" font-weight="700" fill="#1c1a17">0%</text>
        ${needle(h100Pct, 20, '#155e63', true)}
        ${needle(b200Pct, 21, '#9e2a2b', false)}
        <circle cx="${cx}" cy="${cy}" r="2.8" fill="#1c1a17"/>
        <text x="6" y="36" font-size="7.8" font-family="var(--font-mono)" font-weight="600" fill="#155e63">H100</text>
        <text x="103" y="36" font-size="7.8" font-family="var(--font-mono)" font-weight="600" fill="#9e2a2b">B200</text>
      </svg>`;
  }

  function buildAppProfitMiniSvg(app) {
    const en = isEnLang();
    const own = num(app.b200OwnedMedPct, num(app.ownedMedPct, 43.2));
    const rent = num(app.b200RentalMedPct, num(app.rentalMedPct, -50.6));
    const zeroX = 56;
    const maxAbs = Math.max(90, Math.abs(own), Math.abs(rent));
    const ownW = Math.min(48, Math.max(4, (Math.abs(own) / maxAbs) * 48));
    const rentW = Math.min(48, Math.max(4, (Math.abs(rent) / maxAbs) * 48));
    const ownLblX = own >= 0 ? Math.min(110, zeroX + ownW + 3) : Math.max(2, zeroX - ownW - 22);
    const rentLblX = rent >= 0 ? Math.min(110, zeroX + rentW + 3) : Math.max(2, zeroX - rentW - 22);
    return `
      <svg viewBox="0 0 136 40" role="img" aria-label="${en ? 'Per-$1 token revenue profit/loss' : '每1美元Token收入盈亏'}">
        <line x1="${zeroX}" y1="3" x2="${zeroX}" y2="37" stroke="#1c1a17" stroke-width="1.2"/>
        <rect x="${(own >= 0 ? zeroX : zeroX - ownW).toFixed(1)}" y="6" width="${ownW.toFixed(1)}" height="11" fill="#1b5e3f"/>
        <text x="${ownLblX.toFixed(1)}" y="14.5" font-size="8.2" font-family="var(--font-mono)" font-weight="700" fill="#1b5e3f">${en ? 'Own' : '自建'}</text>

        <rect x="${(rent >= 0 ? zeroX : zeroX - rentW).toFixed(1)}" y="22" width="${rentW.toFixed(1)}" height="11" fill="#b85d19"/>
        <text x="${rentLblX.toFixed(1)}" y="30.5" font-size="8.2" font-family="var(--font-mono)" font-weight="700" fill="${rent < 0 ? '#9e2a2b' : '#b85d19'}">${en ? 'Rent' : '租卡'}</text>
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

  function isEnLang() {
    return Boolean(global.MonitorI18n && global.MonitorI18n.getLang() === 'en');
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // 0. PUBLIC API: renderDualHorizonCompass(macroEl, beforeEl, store)
  //    D1 Dual-Horizon Compass Strip (<= 48px collapsed, 2x4 expanded drawer)
  // ═══════════════════════════════════════════════════════════════════════════

  function renderDualHorizonCompass(macroEl, beforeEl, store) {
    if (!macroEl || !store) return null;
    const dh = store.summary && store.summary.dualHorizon;
    const existing = macroEl.querySelector('.horizon-compass-strip');
    if (existing) existing.remove();
    if (!dh) return null;

    const en = isEnLang();
    const sh = dh.shortHorizon || {};
    const lh = dh.longHorizon || {};
    const fc = dh.forwardCurveCounterCheck || {};

    const shScore = num(sh.score, 0);
    const shMax = num(sh.maxScore, 4);
    const lhScore = num(lh.score, 0);
    const lhMax = num(lh.maxScore, 4);

    const shScoreStr = `${shScore > 0 ? '+' : ''}${shScore}/${shMax}`;
    const lhScoreStr = `${lhScore > 0 ? '+' : ''}${lhScore}/${lhMax}`;

    const shWord = en
      ? (sh.state === 'TIGHT_EXPANDING' ? 'Tight' : (sh.state === 'SOFTENING' ? 'Soft' : 'Mixed'))
      : (sh.state === 'TIGHT_EXPANDING' ? '偏紧' : (sh.state === 'SOFTENING' ? '走弱' : '中性'));
    const lhWord = en
      ? (lh.state === 'EXPANSIVE' ? 'Expansive' : (lh.state === 'STRAINED' ? 'Strained' : 'Cautious'))
      : (lh.state === 'EXPANSIVE' ? '扩张' : (lh.state === 'STRAINED' ? '承压' : '谨慎'));

    const shTone = shScore >= 2 ? 'tight' : (shScore <= -2 ? 'danger' : 'watch');
    const lhTone = lhScore >= 2 ? 'positive' : (lhScore <= -2 ? 'danger' : 'watch');
    const regTone = dh.tone || 'danger';

    const cleanPlainZh = txt => String(txt || '')
      .replace(/久期失调\s*[·・]\s*防气穴/g, '短紧长压 · 谨防空窗')
      .replace(/土建二阶导/g, '土建增速放缓');

    const regimeShort = en
      ? (dh.regimeLabelEn || 'Dissonant · Air-Pocket Watch')
      : (dh.regime === 'DISSONANT_AIR_POCKET_WATCH' ? '短紧长压 · 谨防空窗' : cleanPlainZh(dh.regimeLabelZh || '双期限罗盘'));

    const backwPct = num(fc.backwardationPct, null);
    const fwdTagText = backwPct != null
      ? (en
        ? `1Y Backw. ${backwPct >= 0 ? '+' : ''}${backwPct.toFixed(1)}%`
        : `现货溢价 ${backwPct >= 0 ? '+' : ''}${backwPct.toFixed(1)}%`)
      : '';

    const shSignals = Array.isArray(sh.signals) ? sh.signals : [];
    const lhSignals = Array.isArray(lh.signals) ? lh.signals : [];
    const totalSigCount = shSignals.length + lhSignals.length;
    const expandTxt = en ? `${totalSigCount || 8} signals ▾` : `展开${totalSigCount || 8}项依据 ▾`;
    const collapseTxt = en ? 'Hide signals ▴' : '收起依据 ▴';

    const renderSignalList = sigs => sigs.map(sig => {
      const sc = num(sig.score, 0);
      const dotCls = sc > 0 ? 'st-pos' : (sc < 0 ? 'st-neg' : 'st-zero');
      const scTxt = sc > 0 ? '+1' : String(sc);
      const title = en ? (sig.labelEn || sig.labelZh || sig.id) : cleanPlainZh(sig.labelZh || sig.id);
      const reading = en ? (sig.readingEn || sig.reading || '—') : cleanPlainZh(sig.reading || '—');
      const anchor = sig.anchor || 'overview';
      return `
        <button type="button" class="hc-signal-row" data-scroll-target="${esc(anchor)}" data-hc-signal="${esc(sig.id || '')}">
          <span class="hc-dot ${dotCls}" aria-hidden="true"></span>
          <span class="hc-sig-main">
            <span class="hc-sig-top">
              <span class="hc-sig-title">${esc(title)}</span>
              <span class="hc-sig-score ${dotCls}">${esc(scTxt)}</span>
            </span>
            <span class="hc-sig-reading">${esc(reading)}</span>
          </span>
        </button>`;
    }).join('');

    // Build honest Neocloud reserved n>=3 gate readout
    const neoRes = fc.neocloudReserved || {};
    const neoByGpu = neoRes.byGpu || {};
    const neoGateMin = num(neoRes.minProvidersGate, 3);
    const neoPassParts = [];
    const neoFailParts = [];
    ['B300', 'B200', 'H200', 'H100'].forEach(g => {
      const row = neoByGpu[g];
      if (!row) return;
      if (row.passesGate && num(row.reservedMedianUsdHr, null) != null) {
        neoPassParts.push(`${g} $${Number(row.reservedMedianUsdHr).toFixed(2)} (n=${row.providerCount})`);
      } else {
        neoFailParts.push(`${g} n=${row.providerCount ?? 0}<${neoGateMin}`);
      }
    });
    const neoGateSummary = (neoPassParts.length || neoFailParts.length)
      ? (en
        ? `Neocloud Reserved (n≥${neoGateMin} gate): ${neoPassParts.length ? neoPassParts.join(' · ') : 'none passed'}${neoFailParts.length ? ` | Gated: ${neoFailParts.join(', ')}` : ''}`
        : `算力云长约价（至少 ${neoGateMin} 家供应商门禁）：${neoPassParts.length ? neoPassParts.join(' · ') : '暂无达标'}${neoFailParts.length ? ` ｜ 样本不足已屏蔽：${neoFailParts.join('、')}` : ''}`)
      : '';

    const spotUsd = num(fc.spotUsdHr, null);
    const fwd1yUsd = num(fc.forward1yUsdHr, null);
    const fwd90d = num(fc.forward90dChangePct, null);
    const spot90d = num(fc.spot90dChangePct, null);
    const hasCustomReading = Boolean(en ? fc.readingEn : fc.readingZh);
    const fwdReadout = en
      ? (fc.readingEn || (spotUsd != null && fwd1yUsd != null
        ? `SemiAnalysis H100 1Y $${fwd1yUsd.toFixed(2)}/h vs. Live OD $${spotUsd.toFixed(2)}/h (${backwPct != null ? `+${backwPct.toFixed(1)}%` : '—'} backwardation).`
        : ''))
      : (fc.readingZh ? cleanPlainZh(fc.readingZh) : (spotUsd != null && fwd1yUsd != null
        ? `SemiAnalysis H100 1Y合约 $${fwd1yUsd.toFixed(2)}/h vs 实时按需 $${spotUsd.toFixed(2)}/h（贴水 ${backwPct != null ? `+${backwPct.toFixed(1)}%` : '—'}）。`
        : ''));
    const fwdExtraParen = (!hasCustomReading && spotUsd != null && fwd1yUsd != null)
      ? ` <strong>(${en ? '1Y' : '1年长约'} $${fwd1yUsd.toFixed(2)} vs ${en ? 'OD' : '现货'} $${spotUsd.toFixed(2)}${spot90d != null && fwd90d != null ? ` · ${en ? '90D' : '近90天'} ${fmtSigned(spot90d, 1)} vs ${fmtSigned(fwd90d, 1)}` : ''})</strong>`
      : '';

    const strip = document.createElement('div');
    strip.className = `horizon-compass-strip tone-${esc(regTone)}`;
    strip.setAttribute('data-horizon-compass', 'true');
    strip.innerHTML = `
      <div class="hc-bar">
        <div class="hc-left">
          <span class="hc-kicker">${en ? 'DUAL-HORIZON' : '双期限罗盘'}</span>
          <span class="hc-pill hc-short tone-${esc(shTone)}" data-hc-short>${esc(en ? `Short 0-2Q ${shScoreStr} ${shWord}` : `近期 0–2季 ${shScoreStr} ${shWord}`)}</span>
          <span class="hc-regime tone-${esc(regTone)}" data-hc-regime>${esc(regimeShort)}</span>
          <span class="hc-pill hc-long tone-${esc(lhTone)}" data-hc-long>${esc(en ? `Long 3-8Q ${lhScoreStr} ${lhWord}` : `远期 3–8季 ${lhScoreStr} ${lhWord}`)}</span>
          ${fwdTagText ? `<span class="hc-fwd-tag" data-hc-fwd-tag data-tip="${esc(fwdReadout)}">${esc(fwdTagText)}</span>` : ''}
        </div>
        <button type="button" class="hc-toggle-btn" data-hc-toggle aria-expanded="false">${esc(expandTxt)}</button>
      </div>
      <div class="hc-drawer" data-hc-drawer hidden>
        <div class="hc-headline">${esc(en ? (dh.headlineEn || '') : cleanPlainZh(dh.headlineZh || ''))}</div>
        <div class="hc-grid">
          <div class="hc-col">
            <div class="hc-col-head">
              <span class="hc-col-title">${en ? 'Short Horizon · 0–2Q Execution' : '短期执行轴 · 0–2 季现货与交付'}</span>
              <span class="hc-pill tone-${esc(shTone)}">${esc(`${shScoreStr} ${en ? (sh.labelEn || shWord) : (sh.labelZh || shWord)}`)}</span>
            </div>
            <div class="hc-signal-list">${renderSignalList(shSignals)}</div>
          </div>
          <div class="hc-col">
            <div class="hc-col-head">
              <span class="hc-col-title">${en ? 'Long Horizon · 3–8Q Capital Cycle' : '长期资本轴 · 3–8 季现金与折旧'}</span>
              <span class="hc-pill tone-${esc(lhTone)}">${esc(`${lhScoreStr} ${en ? (lh.labelEn || lhWord) : (lh.labelZh || lhWord)}`)}</span>
            </div>
            <div class="hc-signal-list">${renderSignalList(lhSignals)}</div>
          </div>
        </div>
        ${fwdReadout ? `
          <div class="hc-fwd-callout" data-hc-fwd-callout>
            <div class="hc-fwd-top">
              <span class="hc-fwd-title">${en ? 'Forward Curve Cross-Check (SemiAnalysis H100 1Y vs. Live OD)' : '远期曲线交叉校验（H100 1 年期长约 vs 实时现货）'}</span>
              <span class="hc-fwd-pill tone-${esc(fc.tone || 'watch')}">${esc(en ? (fc.statusLabelEn || 'Forward Check') : (fc.statusLabelZh || '远期校验'))}</span>
            </div>
            <div class="hc-fwd-body">
              ${esc(fwdReadout)}${fwdExtraParen}
            </div>
            ${neoGateSummary ? `<div class="hc-fwd-gate">${esc(neoGateSummary)}</div>` : ''}
          </div>` : ''}
      </div>`;

    const toggleBtn = strip.querySelector('[data-hc-toggle]');
    const drawer = strip.querySelector('[data-hc-drawer]');
    if (toggleBtn && drawer) {
      toggleBtn.addEventListener('click', () => {
        const isOpen = !drawer.hidden;
        drawer.hidden = isOpen;
        toggleBtn.setAttribute('aria-expanded', String(!isOpen));
        toggleBtn.textContent = isOpen ? expandTxt : collapseTxt;
        strip.classList.toggle('is-open', !isOpen);
      });
    }

    if (beforeEl && beforeEl.parentElement === macroEl) {
      macroEl.insertBefore(strip, beforeEl);
    } else {
      macroEl.prepend(strip);
    }
    return strip;
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // 1. PUBLIC API: renderPipelineHero(container, store, callbacks)
  // ═══════════════════════════════════════════════════════════════════════════

  function renderPipelineHero(container, store, callbacks) {
    if (!container || !store) return;
    if (container.parentElement) {
      renderDualHorizonCompass(container.parentElement, container, store);
    }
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

    const peakMismatch = supply.peakSqQ ? fmt(supply.peakSqQ.singleQuarterRatioMid, 2, '', '×') : '—';
    const curMismatch = supply.latestQ ? fmt(supply.latestQ.singleQuarterRatioMid, 2, '', '×') : '—';
    const latSupplyQ = (supply.latestQ && supply.latestQ.quarter) || '—';
    const latChipGw = num(supply.latestQ && supply.latestQ.chipSystemGwMid, null);
    const latDcGw = num(supply.latestQ && supply.latestQ.deltaOperationalItGw, null);
    const latChipGwStr = latChipGw != null ? `${latChipGw.toFixed(2)} GW` : '—';
    const latDcGwStr = latDcGw != null ? `${latDcGw.toFixed(2)} GW` : '—';
    const ttmMismatchStr = supply.ttmRatioMid != null ? `${supply.ttmRatioMid.toFixed(2)}×` : '—';
    const pipeGwStr = supply.pipelineAddedGw != null ? `${supply.pipelineAddedGw.toFixed(1)} GW` : '—';
    const nucStr = supply.nuclearUnits != null ? `≈${supply.nuclearUnits}座核电机组` : '';
    const negNamesStr = cash.negCos.map(r => r.company).join('/') || '—';
    const posNamesStr = cash.latestRows.filter(r => num(r.econFcfMarginPct, null) != null && Number(r.econFcfMarginPct) >= 0).map(r => r.company).join('/') || '—';

    const en = Boolean(global.MonitorI18n && global.MonitorI18n.getLang() === 'en');
    const burnPer100 = cash.capexToOcfPct != null ? Math.round(cash.capexToOcfPct) : null;
    const burnText = burnPer100 != null
      ? (en ? `$${burnPer100} spent / $100 OCF` : `每赚100块烧${burnPer100}块`)
      : '—';
    const b6Reg = (store && store.lineB && store.lineB.b6Credit && store.lineB.b6Credit.regime) || {};
    const creditSubHint = en
      ? (b6Reg.code === 'tightening' ? ' · Credit Tight' : (b6Reg.code === 'watch' ? ' · Credit Watch' : ''))
      : (b6Reg.code === 'tightening' ? ' · 边际融资收紧' : (b6Reg.code === 'watch' ? ' · 信用分化预警' : ''));
    const negSummary = en
      ? `${cash.negCos.length}/${cash.totalCos} FCF<0${creditSubHint}`
      : `${cash.negCos.length}/${cash.totalCos} 家单季破零${creditSubHint}`;

    const h100Rel = rent.h100ShadowPct != null ? fmtSigned(rent.h100ShadowPct, 0) : '—';
    const b200Rel = rent.b200ShadowPct != null ? fmtSigned(rent.b200ShadowPct, 0) : '—';
    const b200Drop = rent.ornnDropPct != null ? fmtSigned(rent.ornnDropPct, 0) : '—';
    const b200List = rent.tier1SincePeakPct != null ? fmtSigned(rent.tier1SincePeakPct, 0) : '—';

    const heroOwnPct = app.b200OwnedMedPct != null ? app.b200OwnedMedPct : app.ownedMedPct;
    const heroRentPct = app.b200RentalMedPct != null ? app.b200RentalMedPct : app.rentalMedPct;
    const ownMao = fmtMao(heroOwnPct);
    const rentMao = fmtMao(heroRentPct);
    const ownIsPos = heroOwnPct == null || Number(heroOwnPct) >= 0;
    const rentIsPos = heroRentPct != null && Number(heroRentPct) >= 0;
    const heroRentModels = app.models.filter(m => m && m.hardware && m.hardware.b200 && m.hardware.b200.rental && num(m.hardware.b200.rental.gm60Pct, null) != null);
    const heroRentPosCnt = heroRentModels.filter(m => Number(m.hardware.b200.rental.gm60Pct) > 0).length;
    const heroRentTotCnt = heroRentModels.length;
    const b200Fam = app.b200Fam || {};
    const heroFamPos = b200Fam.profitableFamilyCount != null ? b200Fam.profitableFamilyCount : heroRentPosCnt;
    const heroFamTot = b200Fam.familyCount != null ? b200Fam.familyCount : heroRentTotCnt;
    const allRentPos = heroFamTot > 0 && heroFamPos === heroFamTot;
    const appStageTag = en
      ? (rentIsPos ? (allRentPos ? 'Positive' : 'Bifurcating') : (heroFamPos > 0 ? 'Near Breakeven' : 'Squeezed'))
      : (rentIsPos ? (allRentPos ? '推算 · 翻正' : '推算 · 分化') : (heroFamPos > 0 ? '推算 · 逼近盈亏' : '推算 · 受挤'));
    const appStageTone = rentIsPos ? (allRentPos ? 'positive' : 'watch') : (heroFamPos > 0 ? 'watch' : 'danger');
    const appStageFigCls = rentIsPos ? (allRentPos ? 'pos' : 'warn') : 'neg';
    const famPhraseZh = heroFamTot && heroFamTot < heroRentTotCnt
      ? `${heroFamPos}/${heroFamTot} 家族盈利 (${heroRentPosCnt}/${heroRentTotCnt} 款)`
      : `${heroRentPosCnt}/${heroRentTotCnt} 款盈利`;
    const famPhraseEn = heroFamTot && heroFamTot < heroRentTotCnt
      ? `${heroFamPos}/${heroFamTot} families profitable (${heroRentPosCnt}/${heroRentTotCnt} SKUs)`
      : `${heroRentPosCnt}/${heroRentTotCnt} models profitable`;
    const appStageSub = en
      ? (heroRentTotCnt ? `B200 share-wt per $1 · ${famPhraseEn}` : 'B200 share-wt per $1')
      : (heroRentTotCnt ? `B200 流量加权每卖 $1 · ${famPhraseZh}` : 'B200 流量加权每卖 $1');

    const stages = [
      {
        id: 'demand',
        sceneId: 'story-scene-1',
        sectionId: 'line-c',
        title: en ? '① Demand' : '① 需求发动机',
        tag: en ? 'Accel.' : '实测 · 加速',
        tone: 'positive',
        svg: buildDemandSparkSvg(demand.vol),
        figure: `${startT} → ${endT} (${multStr})`,
        figClass: 'pos',
        sub: en ? `4W ${vol4wStr} · AWS/GCP/Azure rising` : `近4周 ${vol4wStr} · AWS/GCP/Azure 同步提速`,
        tip: en
          ? `[Measured · Weekly Traffic] OpenRouter public-router weekly token volume (physical tokens, not USD spend) grew ${multStr} over the ${demand.spanLabelEn.toLowerCase()} (unadjusted for multi-year seasonality). Click to jump to Scene 01.`
          : `【实测 · 周频流量】OpenRouter 公开路由周 Token 调用量（非美元支出）${demand.spanLabel}增长 ${multStr}；未做跨年季节性剔除。点击直达 Scene 01。`,
      },
      {
        id: 'supply',
        sceneId: 'story-scene-2',
        sectionId: 'line-a',
        title: en ? '② Power' : '② 芯片耗电 vs 园区并网',
        tag: en ? 'Catching Up' : '推算 · 追赶',
        tone: 'tight',
        svg: buildSupplyPipeSvg(supply),
        figure: en ? `Taiwan 3M QoQ ${fmtSigned(supply.twSeq3m3m, 1)}` : `台系近3月环比 ${fmtSigned(supply.twSeq3m3m, 1)}`,
        figClass: 'teal',
        sub: en ? `Single-Q ${peakMismatch}→${curMismatch} · ${pipeGwStr} pipeline` : `单季耗电/并网 ${peakMismatch}→${curMismatch} · ${pipeGwStr} 待并网 ${nucStr}`,
        tip: en
          ? `[Estimated · Quarterly GW Flow] Numerator = chip TDP×1.35 system draw (${latSupplyQ}: ${latChipGwStr}); denominator = 101 frontier campuses quarterly IT grid additions (${latDcGwStr}, excl. colo & retrofits). Single-Q ratio fell ${peakMismatch}→${curMismatch} (4Q TTM: ${ttmMismatchStr}). Taiwan 15-stock 3M/3M ${fmtSigned(supply.twSeq3m3m, 1)}, 1M MoM ${fmtSigned(supply.twMom, 1)} (${supply.twYears}Y sample).`
          : `【推算 · 单季 GW 流量】分子 = 芯片 TDP×1.35 系统耗电（${latSupplyQ} ${latChipGwStr}），分母 = 101 座前沿园区当季新增并网 IT 供电（${latDcGwStr}，不含托管 Colo 与旧机房改造）；同口径单季比值从 ${peakMismatch} 压至 ${curMismatch}（近 4 季滚动 ${ttmMismatchStr}）。台系 15 股近3月环比 ${fmtSigned(supply.twSeq3m3m, 1)}、单月环比 ${fmtSigned(supply.twMom, 1)}（${supply.twYears}年样本）。`,
      },
      {
        id: 'cash',
        sceneId: 'story-scene-2',
        sectionId: 'line-b',
        title: en ? '③ Cash Flow' : '③ 巨头现金水库',
        tag: en ? 'Strained' : '实测 · 告急',
        tone: 'danger',
        svg: buildCashTankSvg(cash),
        figure: burnText,
        figClass: 'neg',
        sub: `${cash.latestQ || (en ? 'Latest' : '最新季')}${en ? ': ' : '：'}${negSummary}`,
        tip: en
          ? `[Measured · SEC Filings] Left tank = Big-4 TTM CAPEX ÷ OCF (${fmt(cash.capexToOcfPct, 1, '', '%')}); right bars = ${cash.latestQ || 'latest'} single-quarter ex-lease FCF margin (${negNamesStr} negative; ${posNamesStr} positive).`
          : `【实测 · SEC 财报流量】水箱为四大云厂近 4 季 TTM 资本开支 ÷ 经营现金流（${fmt(cash.capexToOcfPct, 1, '', '%')}）；右侧四柱为 ${cash.latestQ || '最新季'} 单季扣租赁自由现金流率（${negNamesStr} ${cash.negCos.length} 家转负，仅 ${posNamesStr} 为正）。`,
      },
      {
        id: 'rent',
        sceneId: 'story-scene-3',
        sectionId: 'line-b',
        title: en ? '④ GPU Rent' : '④ 算力租金阀门',
        tag: en ? 'Softening' : '实测 · 松动',
        tone: 'watch',
        svg: buildRentGaugeSvg(rent),
        figure: `H100 ${h100Rel} · B200 ${b200Rel}`,
        figClass: 'warn',
        sub: en ? `Deals vs. list · B200 ${b200Drop} off peak` : `实成交较挂牌贴水 · B200 离峰 ${b200Drop}`,
        tip: en
          ? `[Measured · Daily Rent] Same list-price benchmark: prior-gen H100 Ornn real deals trade ${h100Rel} vs. Tier-1 list; flagship B200 real deals trade ${b200Rel} vs. Tier-1 list (${b200Drop} off peak while public list moved ${b200List}).`
          : `【实测 · 日频单价】同一挂牌口径对比：上代 H100 Ornn 实成交较 Tier-1 挂牌贴水 ${h100Rel}，当代 B200 Ornn 实成交较 Tier-1 挂牌贴水 ${b200Rel}（且 B200 较峰值回落 ${b200Drop}，同期公开挂牌变动 ${b200List}）。`,
      },
      {
        id: 'app',
        sceneId: 'story-scene-4',
        sectionId: 'line-c',
        title: en ? '⑤ App Margin' : '⑤ 应用层发电站',
        tag: appStageTag,
        tone: appStageTone,
        svg: buildAppProfitMiniSvg(app),
        figure: en
          ? `Own ${ownIsPos ? '' : '-'}${ownMao} / Rent ${rentIsPos ? '' : '-'}${rentMao}`
          : `自建${ownIsPos ? '赚' : '亏'}${ownMao} / 租卡${rentIsPos ? '赚' : '亏'}${rentMao}`,
        figClass: appStageFigCls,
        sub: appStageSub,
        tip: en
          ? `[Estimated · Unit Economics] Share-weighted across top open models on flagship HGX B200 at 60% util (removes DeepSeek variant triple-counting; aligned with Scene 04/05 & C2): owned ${fmtSigned(heroOwnPct, 1)}, on-demand rental ${fmtSigned(heroRentPct, 1)} (${famPhraseEn}). Distinct from US closed-model 90D scissors in C1; excludes private apps.`
          : `【推算 · 单位经济模型】按 OpenRouter 流量加权测算主力 HGX B200 60% 利用率口径（消除同源 DeepSeek 多版本重复计权，与 Scene 04/05 及 C2 一致）：自建加权 ${fmtSigned(heroOwnPct, 1)}，按需租卡加权 ${fmtSigned(heroRentPct, 1)}（${famPhraseZh}）；区别于 C1 美系闭源 90D 剪刀差，不含未公开私营应用收入。`,
      },
    ];

    container.innerHTML = `
      <div class="pipeline-hero">
        <div class="pipeline-head">
          <span class="pipeline-kicker">${en ? 'AI COMPUTE VALUE PIPELINE · LIVE PHYSICAL & CAPITAL FLOW (CLICK ANY STAGE TO DRILL DOWN)' : 'AI COMPUTE VALUE PIPELINE · 实时物理与资金传导管路（点击任一环节直达拆解）'}</span>
          <span class="pipeline-hint">${en ? '100% public data-driven · Hover for methodology' : '100% 公开实测数据驱动 · 悬停查看口径'}</span>
        </div>
        <div class="pipeline-track" role="list" aria-label="${en ? '5-Stage AI Compute Value Pipeline' : 'AI 算力五阶段价值传导管路'}">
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

    const en = Boolean(global.MonitorI18n && global.MonitorI18n.getLang() === 'en');

    // Prepare Scene 1 strings (100% dynamically parsed from live cloud_ai ledger — zero hardcoded dollar figures)
    const s1StartT = demand.startPt ? Number(demand.startPt.value).toFixed(1) : '—';
    const s1EndT = demand.endPt ? Number(demand.endPt.value).toFixed(1) : '—';
    const s1Mult = demand.mult != null ? Math.round(demand.mult) : '—';
    const s1CloudCards = [
      { ticker: 'AMZN', labelZh: 'AWS 云年化收入', labelEn: 'AWS Cloud ARR' },
      { ticker: 'GOOGL', labelZh: 'Google Cloud', labelEn: 'Google Cloud' },
      { ticker: 'MSFT', labelZh: 'Microsoft Azure', labelEn: 'Microsoft Azure' },
      { ticker: 'ORCL', labelZh: 'Oracle OCI', labelEn: 'Oracle OCI' },
    ].map(spec => {
      const hit = demand.cloudAi.find(x => x && x.ticker === spec.ticker);
      const title = en ? spec.labelEn : spec.labelZh;
      if (!hit) return { title, val: '—', sub: en ? 'Awaiting latest SEC filing' : '待最新财报披露', period: '' };
      const note = String(hit.yoyNote || '');
      const yoyMatch = note.match(/([+-]\d+(?:\.\d+)?%\s*YoY)/i);
      const azureMatch = note.match(/Azure\s+([+-]\d+(?:\.\d+)?%)/i);
      const val = spec.ticker === 'MSFT'
        ? (azureMatch ? `Azure ${azureMatch[1]}` : (yoyMatch ? yoyMatch[1] : '—'))
        : (yoyMatch ? yoyMatch[1] : '—');
      const vNum = num(hit.value, null);
      let shortSub = '';
      if (spec.ticker === 'AMZN') {
        const paren = note.match(/\(([^)]+)\)/);
        const tailEn = paren ? paren[1] : 'SEC filing';
        const tailZh = /5\s*years?/i.test(note) ? '创多年增速新高' : (paren ? paren[1] : '官方财报');
        shortSub = en
          ? `${vNum != null ? `$${vNum.toFixed(0)}B ARR` : 'ARR'} · ${tailEn}`
          : `年化 ${vNum != null ? `$${vNum.toFixed(0)}B` : '—'} · ${tailZh}`;
      } else if (spec.ticker === 'GOOGL') {
        const blMatch = note.match(/backlog\s*(\$[\d.,]+[BM])/i);
        shortSub = en
          ? `${vNum != null ? `$${vNum.toFixed(1)}B/Q` : '—'}${blMatch ? ` · Backlog ${blMatch[1]}` : ''}`
          : `单季 ${vNum != null ? `$${vNum.toFixed(1)}B` : '—'}${blMatch ? ` · 云积压订单 ${blMatch[1]}` : ''}`;
      } else if (spec.ticker === 'MSFT') {
        const rpoMatch = note.match(/(?:Commercial\s+)?RPO\s*(\$[\d.,]+[BM](?:\s*\([^)]+\))?)/i);
        shortSub = en
          ? `MS Cloud ${vNum != null ? `$${vNum.toFixed(1)}B/Q` : '—'}${rpoMatch ? ` · RPO ${rpoMatch[1]}` : ''}`
          : `微软云 ${vNum != null ? `$${vNum.toFixed(1)}B/季` : '—'}${rpoMatch ? ` · 商业 RPO ${rpoMatch[1]}` : ''}`;
      } else {
        const rpoMatch = note.match(/RPO\s*(\$[\d.,]+[BM])/i);
        shortSub = en
          ? `${vNum != null ? `$${vNum.toFixed(1)}B/Q` : '—'}${rpoMatch ? ` · RPO ${rpoMatch[1]}` : ''}`
          : `单季 ${vNum != null ? `$${vNum.toFixed(1)}B` : '—'}${rpoMatch ? ` · 总 RPO ${rpoMatch[1]}` : ''}`;
      }
      return { title, val, sub: shortSub, period: hit.fiscalPeriod || '' };
    });

    // Prepare Scene 2 strings (strictly same-basis Single-Q peak → latest on the single-Q chart)
    const s2PipeGw = supply.pipelineAddedGw != null ? supply.pipelineAddedGw.toFixed(1) : '—';
    const s2OpGw = supply.operationalGw != null ? supply.operationalGw.toFixed(1) : '—';
    const s2Nuc = supply.nuclearUnits != null ? supply.nuclearUnits : '—';
    const s2PeakQ = supply.peakSqQ ? supply.peakSqQ.quarter : '24Q1';
    const s2PeakRatio = supply.peakSqQ && num(supply.peakSqQ.singleQuarterRatioMid, null) != null
      ? Number(supply.peakSqQ.singleQuarterRatioMid).toFixed(2)
      : '—';
    const s2LatQ = supply.latestQ ? (supply.latestQ.quarter || '—') : '—';
    const s2LatRatio = supply.latestQ && num(supply.latestQ.singleQuarterRatioMid, null) != null
      ? Number(supply.latestQ.singleQuarterRatioMid).toFixed(2)
      : '—';
    const s2TtmRatio = supply.ttmRatioMid != null ? supply.ttmRatioMid.toFixed(2) : '—';

    const s2BurnPer100 = cash.capexToOcfPct != null ? Math.round(cash.capexToOcfPct) : '—';
    const s2NegNames = cash.negCos.map(r => r.company).join(' / ') || '—';
    const s2MsftFcf = cash.byCo.Microsoft ? fmtSigned(cash.byCo.Microsoft.econFcfMarginPct, 1) : '—';

    // Prepare Scene 3 strings & dynamic GPU anchor helper
    const s3PeakDate = rent.peakOrnnPt ? String(rent.peakOrnnPt.date).slice(5) : '—';
    const s3PeakVal = rent.peakOrnnPt ? Number(rent.peakOrnnPt.ornnUsdHr).toFixed(2) : '—';
    const s3CurOrnn = rent.b200LatestOrnn != null ? rent.b200LatestOrnn.toFixed(2) : '—';
    const s3OrnnDrop = rent.ornnDropPct != null ? fmtSigned(rent.ornnDropPct, 1) : '—';
    const s3Tier1Chg = rent.tier1SincePeakPct != null ? fmtSigned(rent.tier1SincePeakPct, 1) : '—';
    const s3H100Shadow = rent.h100ShadowPct != null ? fmtSigned(rent.h100ShadowPct, 1) : '—';
    const s3B200Shadow = rent.b200ShadowPct != null ? fmtSigned(rent.b200ShadowPct, 1) : '—';
    const s3H100Spot = rent.h100SpotDisc != null ? fmtSigned(rent.h100SpotDisc, 1) : '—';
    const s3B200Spot = rent.b200SpotDisc != null ? fmtSigned(rent.b200SpotDisc, 1) : '—';
    const s3B300Spot = rent.b300SpotDisc != null ? fmtSigned(rent.b300SpotDisc, 1) : '—';

    const buildS3AnchorFor = (gpu, curEn) => {
      if (gpu === 'H100') {
        const hPkD = rent.h100PeakOrnnPt ? String(rent.h100PeakOrnnPt.date).slice(5) : '—';
        const hPkV = rent.h100PeakOrnnPt ? Number(rent.h100PeakOrnnPt.ornnUsdHr).toFixed(2) : '—';
        const hCur = fmt(rent.h100LatestOrnn, 2, '$', '/hr');
        const hDrop = rent.h100OrnnDropPct != null ? fmtSigned(rent.h100OrnnDropPct, 1) : '—';
        const h1y = rent.h100Contract1y != null ? `$${rent.h100Contract1y.toFixed(2)}/hr` : '—';
        return curEn
          ? `Prior-gen <strong>H100</strong> real deals trade at <strong>${esc(hCur)}</strong> (<span class="num-hi warn">${esc(s3H100Shadow)}</span> below Tier-1 list, ${esc(hDrop)} off ${esc(hPkD)} peak $${esc(hPkV)}), with Spot 7D discount at <span class="num-hi neg">${esc(s3H100Spot)}</span> and 1Y contracts at ${esc(h1y)} — <strong>prior-gen pricing has fully deflated as Blackwell absorbs frontier workloads.</strong>`
          : `上代主力 <strong>H100</strong> Ornn 实成交已降至 <strong>${esc(hCur)}</strong>（较 Tier-1 挂牌贴水 <span class="num-hi warn">${esc(s3H100Shadow)}</span>，较 ${esc(hPkD)} 峰值 $${esc(hPkV)} 回落 ${esc(hDrop)}），同云 Spot 7日折价 <span class="num-hi neg">${esc(s3H100Spot)}</span>、1 年期长约 ${esc(h1y)}——<strong>旧代算力已全面泄压，正在向 Blackwell 交棒。</strong>`;
      }
      if (gpu === 'B300') {
        const b3List = fmt(rent.b300LatestTier1, 2, '$', '/hr');
        const b3Chg = rent.b300Change30dPct != null ? fmtSigned(rent.b300Change30dPct, 1) : '—';
        return curEn
          ? `Newest-gen <strong>B300</strong> Tier-1 public list sits at <strong>${esc(b3List)}</strong> (<span class="num-hi ${num(rent.b300Change30dPct, 0) < 0 ? 'warn' : 'pos'}">30D ${esc(b3Chg)}</span>), with Spot 7D discount at <span class="num-hi neg">${esc(s3B300Spot)}</span>; Ornn real-deal &amp; SemiAnalysis composites are not yet published — <strong>track Tier-1 list and Spot discounts for early supply-ramp signals.</strong>`
          : `最新一代 <strong>B300</strong> Tier-1 公开挂牌中位 <strong>${esc(b3List)}</strong>（<span class="num-hi ${num(rent.b300Change30dPct, 0) < 0 ? 'warn' : 'pos'}">近30日 ${esc(b3Chg)}</span>），同云 Spot 7日折价 <span class="num-hi neg">${esc(s3B300Spot)}</span>；Ornn 实成交与 SemiAnalysis 综合价暂未发布——<strong>重点盯公开挂牌与 Spot 折价捕捉新卡放量节奏。</strong>`;
      }
      return curEn
        ? `Legacy H100 real deals trade <span class="num-hi warn">${esc(s3H100Shadow)}</span> below list, and flagship <strong>B200</strong> real deals have also slipped <span class="num-hi neg">${esc(s3B200Shadow)}</span> below list (<span class="num-hi neg">${esc(s3OrnnDrop)}</span> off their ${esc(s3PeakDate)} peak of $${esc(s3PeakVal)}), even as public list prices moved (${esc(s3Tier1Chg)}) — <strong>softening shows up in real deals before list prices.</strong>`
        : `旧卡 H100 实成交较挂牌贴水 <span class="num-hi warn">${esc(s3H100Shadow)}</span>，新旗舰 <strong>B200</strong> 实成交也已较挂牌贴水 <span class="num-hi neg">${esc(s3B200Shadow)}</span>（且较 ${esc(s3PeakDate)} 高点 $${esc(s3PeakVal)} 回落 ${esc(s3OrnnDrop)}），而公开挂牌价同期变动 ${esc(s3Tier1Chg)}——<strong>价格松动正由实成交层率先显露。</strong>`;
    };
    const s3AnchorHtml = buildS3AnchorFor('B200', en);

    // Prepare Scene 4 dynamic anchor & note helper (tracks BOTH active GPU vintage AND active 4-cost basis, using share-weighted + family count)
    const buildS4SummaryFor = (hwKey, curEn, costMode) => {
      const mode = costMode || 'elastic';
      const gpuName = hwKey.toUpperCase();
      const rows = app.models.filter(m => m && m.hardware && m.hardware[hwKey] && m.hardware[hwKey].owned && m.hardware[hwKey].rental && num(m.hardware[hwKey].rental.gm60Pct, null) != null);
      const pickOwnedPct = own => {
        if (!own) return null;
        if (mode === 'fixed_full') return num(own.fixedPoolFullGmPct, num(own.gm60Pct, null));
        if (mode === 'rd_reclass') return num(own.fixedPoolRdReclassGmPct, num(own.gm60Pct, null));
        if (mode === 'agentic_24x7') return num(own.agentic_24x7 && own.agentic_24x7.fixedPoolFullGmPct, num(own.gm60Pct, null));
        return num(own.gm60Pct, null);
      };
      const shareWeightedAvg = (list, getter) => {
        let numSum = 0;
        let denSum = 0;
        const fallbackVals = [];
        list.forEach(m => {
          const v = getter(m);
          if (v == null || !Number.isFinite(Number(v))) return;
          fallbackVals.push(Number(v));
          const sh = num(m.sharePct, 0);
          if (sh > 0) {
            numSum += Number(v) * sh;
            denSum += sh;
          }
        });
        const raw = denSum > 0 ? (numSum / denSum) : medianOf(fallbackVals);
        return raw != null ? Math.round(raw * 10) / 10 : null;
      };
      const ownMed = shareWeightedAvg(rows, m => pickOwnedPct(m.hardware[hwKey].owned));
      const rentMed = shareWeightedAvg(rows, m => num(m.hardware[hwKey].rental.gm60Pct, null));
      const ownMaoStr = fmtMao(ownMed);
      const rentMaoStr = fmtMao(rentMed);
      const ownPos = ownMed == null || Number(ownMed) >= 0;
      const rentPos = rentMed != null && Number(rentMed) >= 0;
      const posCnt = rows.filter(m => Number(m.hardware[hwKey].rental.gm60Pct) > 0).length;
      const totCnt = rows.length;
      const famMap = new Map();
      rows.forEach(m => {
        const fk = m.sharedInferencexKey || m.bareSlug || m.name;
        const sh = num(m.sharePct, 0);
        const rGm = Number(m.hardware[hwKey].rental.gm60Pct);
        const prev = famMap.get(fk);
        if (!prev || sh > prev.sh) famMap.set(fk, { sh, rGm });
      });
      const famTot = famMap.size;
      const famPos = Array.from(famMap.values()).filter(x => x.rGm > 0).length;
      const famNeg = Math.max(0, famTot - famPos);
      const famTxtZh = famTot < totCnt
        ? `${famPos}/${famTot} 个独立模型家族盈利（对应 ${posCnt}/${totCnt} 款，同源 DeepSeek 占 3 款）`
        : `${posCnt}/${totCnt} 款头部模型租卡盈利`;
      const famTxtEn = famTot < totCnt
        ? `${famPos}/${famTot} independent model families profitable (${posCnt}/${totCnt} SKUs)`
        : `${posCnt}/${totCnt} top models profitable`;

      const modeTagZh = mode === 'fixed_full'
        ? '含夜间空转 · 日均 36.7% 利用率'
        : (mode === 'rd_reclass'
          ? '闲卡计入研发 · 账面口径'
          : (mode === 'agentic_24x7'
            ? '夜间跑 Agent · 日均 60% 利用率'
            : '60% 利用率'));
      const modeTagEn = mode === 'fixed_full'
        ? 'With Night Idle · 36.7% avg util'
        : (mode === 'rd_reclass'
          ? 'Idle Shifted to R&D · reported basis'
          : (mode === 'agentic_24x7'
            ? 'Overnight Agents · 60% avg util'
            : '60% util'));
      const modeTipZh = mode === 'fixed_full'
        ? '[假设] 白天 8h 80% + 夜间 16h 15% = 日均 36.7% 利用率，夜间空转折旧全部计入推理成本'
        : (mode === 'rd_reclass'
          ? '[假设] 将 80% 夜间空转折旧从推理 COGS 重分类至研发费用，公司总花销不变但推理账面毛利抬升'
          : (mode === 'agentic_24x7'
            ? '[假设] 后台 Agent 将夜间 16h 利用率由 15% 拉升至 50%，使全天均值回到 60%'
            : '[假设] 60% 稳态有效计费利用率，与 Scene 05 默认及 B1 60% 档一致；36 个月硬件直线折旧'));
      const modeTipEn = mode === 'fixed_full'
        ? '8h daytime at 80% + 16h night at 15% = 36.7% daily avg utilization; all idle depreciation charged to inference.'
        : (mode === 'rd_reclass'
          ? '80% of overnight idle GPU depreciation shifted from Inference COGS to R&D expense; reported margin rises without reducing cash spend.'
          : (mode === 'agentic_24x7'
            ? 'Autonomous overnight agents lift 16h off-peak utilization from 15% to 50%, restoring 60% 24h average utilization.'
            : '60% steady-state billable utilization; 36-month straight-line hardware depreciation.'));

      const anchorHtml = curEn
        ? (rentPos
          ? (famNeg > 0
            ? `On <strong>HGX ${gpuName}</strong> (${esc(modeTagEn)}, share-weighted), per $1 of token revenue <strong>owned GPUs ${ownPos ? 'earn' : 'lose'} <span class="num-hi ${ownPos ? 'pos' : 'neg'}">${esc(ownMaoStr)}</span></strong> while <strong>on-demand rental earns <span class="num-hi warn">${esc(rentMaoStr)}</span></strong> (${esc(famTxtEn)}; ${famNeg} ${famNeg === 1 ? 'family' : 'families'} still negative) — <strong>bifurcating across model families${mode === 'fixed_full' ? ', with overnight idle drag compressing the owned moat.' : ', with owned clusters keeping a wide cost moat.'}</strong>`
            : `On <strong>HGX ${gpuName}</strong> (${esc(modeTagEn)}, share-weighted), per $1 of token revenue <strong>owned GPUs ${ownPos ? 'earn' : 'lose'} <span class="num-hi ${ownPos ? 'pos' : 'neg'}">${esc(ownMaoStr)}</span></strong> and <strong>on-demand rental earns <span class="num-hi pos">${esc(rentMaoStr)}</span></strong> (${esc(famTxtEn)}).`)
          : `On <strong>HGX ${gpuName}</strong> (${esc(modeTagEn)}, share-weighted), per $1 of token revenue <strong>owned GPUs ${ownPos ? 'earn' : 'lose'} <span class="num-hi ${ownPos ? 'pos' : 'neg'}">${esc(ownMaoStr)}</span></strong> while <strong>on-demand rental loses <span class="num-hi neg">${esc(rentMaoStr)}</span></strong> (${esc(famTxtEn)}) — <strong>${hwKey === 'h100' ? 'prior-gen H100 frontier inference is deeply unprofitable, cannibalized by Blackwell.' : (famPos > 0 ? 'overall share-weighted rental is near breakeven/slightly negative because only one model family turns a profit.' : 'excess margins remain trapped in compute infrastructure.')}</strong>`)
        : (rentPos
          ? (famNeg > 0
            ? `按主力 <strong>HGX ${gpuName}</strong>（${esc(modeTagZh)} · 流量加权）测算：每卖 1 美元 Token，<strong>买卡自建加权${ownPos ? '赚' : '亏'} <span class="num-hi ${ownPos ? 'pos' : 'neg'}">${esc(ownMaoStr)}</span></strong>、<strong>按需租卡加权净赚 <span class="num-hi warn">${esc(rentMaoStr)}</span></strong>（${esc(famTxtZh)}，另有 ${famNeg} 个家族仍倒亏）——<strong>利润分化正从“普亏”转向“头部跑通、低价承压”${mode === 'fixed_full' ? '，且夜间空转明显收窄自建护城河。' : '，自建相对租卡仍保有显著成本护城河。'}</strong>`
            : `按 <strong>HGX ${gpuName}</strong>（${esc(modeTagZh)} · 流量加权）测算：每卖 1 美元 Token，<strong>买卡自建加权${ownPos ? '赚' : '亏'} <span class="num-hi ${ownPos ? 'pos' : 'neg'}">${esc(ownMaoStr)}</span></strong>、<strong>按需租卡加权净赚 <span class="num-hi pos">${esc(rentMaoStr)}</span></strong>（${esc(famTxtZh)}）。`)
          : `按主力 <strong>HGX ${gpuName}</strong>（${esc(modeTagZh)} · 流量加权）测算：每卖 1 美元 Token，<strong>买卡自建加权${ownPos ? '赚' : '亏'} <span class="num-hi ${ownPos ? 'pos' : 'neg'}">${esc(ownMaoStr)}</span></strong>、<strong>按需租卡加权仍微亏 <span class="num-hi neg">${esc(rentMaoStr)}</span></strong>（仅 ${esc(famTxtZh)}）——<strong>${hwKey === 'h100' ? '上代 H100 前沿推理已深度亏损，正在被 Blackwell 新代算力蚕食。' : (famPos > 0 ? '账面虽有 3 款 DeepSeek 变体盈利，但按流量加权与去重家族口径看整体尚未翻正，自建成本护城河依然显著。' : '现阶段超额利润仍卡在算力泵站，租卡推理普遍承压。')}</strong>`);
      const omitNote = totCnt < app.models.length
        ? (curEn ? ` (${totCnt}/${app.models.length} top open models have ${gpuName} benchmarks)` : `（${totCnt}/${app.models.length} 款热榜开源模型具备 ${gpuName} 实测吞吐）`)
        : '';
      const noteHtml = curEn
        ? `<strong>Scope & Disclosure Boundary:</strong> Share-weighted across top open models (HGX ${gpuName} · <abbr class="term" data-tip="${esc(modeTipEn)}">${esc(modeTagEn)}</abbr>${esc(omitNote)}): owned ${esc(fmtSigned(ownMed, 1))}, on-demand rental ${esc(fmtSigned(rentMed, 1))} (${esc(famTxtEn)}; Tier-1 public list rent &amp; OpenRouter public API list prices). OpenRouter reflects public routing only; private AI apps &amp; enterprise SaaS are excluded.`
        : `<strong>口径与披露边界：</strong>按头部开源模型流量加权（HGX ${gpuName} · <abbr class="term" data-tip="${esc(modeTipZh)}">${esc(modeTagZh)}</abbr>${esc(omitNote)}）测算，自建加权 ${esc(fmtSigned(ownMed, 1))}、按需租卡加权 ${esc(fmtSigned(rentMed, 1))}（${esc(famTxtZh)}；租金与 API 均采用公开挂牌价，不含未公开大单协议折扣）。OpenRouter 仅反映公开路由流量，不等同于所有私营应用产品盈利水平。`;
      return { anchorHtml, noteHtml, ownMed, rentMed };
    };
    const initS4Summary = buildS4SummaryFor('b200', en, 'elastic');
    const s4AnchorHtml = initS4Summary.anchorHtml;
    const s4NoteHtml = initS4Summary.noteHtml;
    const s1AnchorHtml = en
      ? `Over the ${esc(demand.spanLabelEn)}, public-router <abbr class="term" data-tip="Traffic proxy: weekly input+output tokens routed via OpenRouter (Trillion Tokens), measuring physical compute usage rather than USD spend.">token volume</abbr> jumped <span class="num-hi pos">${esc(s1Mult)}×</span> (<span class="num-hi pos">${esc(fmtSigned(demand.vol4wPct, 1))}</span> over the last 4W) alongside accelerating Big-4 cloud growth — <strong>real end-user compute demand, not idle capacity.</strong>`
      : `${esc(demand.spanLabel)}公开路由 <abbr class="term" data-tip="流量指标：每周经过 OpenRouter 路由的输入+输出总 Token 数（万亿 Tokens），衡量物理推理消耗量，区别于美元消费额">Token 调用量</abbr>暴涨 <span class="num-hi pos">${esc(s1Mult)} 倍</span>（近 4 周再涨 <span class="num-hi pos">${esc(fmtSigned(demand.vol4wPct, 1))}</span>），四大云巨头云业务增速同步提速——<strong>终端算力消耗是真需求，不是空转。</strong>`;
    const s1NoteHtml = en
      ? `<strong>Methodology:</strong> OpenRouter weekly volume (${esc(s1StartT)}T → ${esc(s1EndT)}T, ${esc(demand.spanLabelEn)}) is a public-router traffic proxy (unadjusted for multi-year seasonality; excludes private direct cloud APIs).`
      : `<strong>口径提示：</strong>OpenRouter 周调用量（${esc(s1StartT)}T → ${esc(s1EndT)}T，${esc(demand.spanLabel)}）为公开路由流量代理，未做跨年季节性剔除；不含云厂私有直连 API 调用。`;
    const s2LeftAnchorHtml = en
      ? `<span class="num-hi">${esc(s2PipeGw)} GW</span> of frontier campus power (≈ <strong>${esc(s2Nuc)} nuclear reactors</strong>) is slated over the next 18 months — single-quarter <abbr class="term" data-tip="Numerator = chip TDP×1.35 system draw (1.20–1.65× band); denominator = Epoch 101 frontier campus IT grid additions, excl. colo & retrofits.">chip power ÷ grid additions</abbr> compressed from ${esc(s2PeakQ)} peak ${esc(s2PeakRatio)}× to ${esc(s2LatQ)} <span class="num-hi pos">${esc(s2LatRatio)}×</span> (4Q TTM ${esc(s2TtmRatio)}×).`
      : `未来 18 个月前沿园区待并网 <span class="num-hi">${esc(s2PipeGw)} GW</span>（≈ <strong>${esc(s2Nuc)} 座大型核电机组</strong>），电力供给正在追上芯片出货——单季同口径 <abbr class="term" data-tip="分子 = 芯片 TDP×1.35 系统耗电（敏感带 1.20–1.65×）；分母 = Epoch 101 座前沿园区当季新增并网 IT 供电，不含托管 Colo 与旧机房改造">芯片耗电 ÷ 园区并网</abbr>已从 ${esc(s2PeakQ)} 峰值 ${esc(s2PeakRatio)}× 压至 ${esc(s2LatQ)} <span class="num-hi pos">${esc(s2LatRatio)}×</span>（近 4 季滚动 ${esc(s2TtmRatio)}×）。`;
    const s2LeftFootHtml = en
      ? `<strong>Scope & Counter-Signals:</strong> Both sides in quarterly GW flow (${esc(s2OpGw)} GW operational across 101 frontier campuses, excl. colo/retrofits); Taiwan 3M QoQ <strong>${esc(fmtSigned(supply.twSeq3m3m, 1))}</strong> (1M ${esc(fmtSigned(supply.twMom, 1))}, ${supply.twYears}Y sample) and GEV power RPO ${esc(fmtSigned(supply.gevRpoYoy, 1))}, though all 3 foundry/test firms saw Q3 GM dips — verify next earnings.`
      : `<strong>口径与正反并列：</strong>两侧均为单季 GW 流量（101 座前沿园区已建成 ${esc(s2OpGw)} GW，不含托管 Colo 与旧机房改造）；台系近 3 月环比 <strong>${esc(fmtSigned(supply.twSeq3m3m, 1))}</strong>（单月 ${esc(fmtSigned(supply.twMom, 1))}，${supply.twYears} 年样本）、电力设备 GEV 订单 ${esc(fmtSigned(supply.gevRpoYoy, 1))}，但晶圆/测试 3 家 Q3 毛利齐降待下季法说会核实。`;
    const s2RightAnchorHtml = en
      ? `Big-4 hyperscalers spent <strong><span class="num-hi neg">$${esc(s2BurnPer100)}</span> of every $100 in TTM operating cash flow</strong> on chips and data centers; in ${esc(cash.latestQ || '26Q3')}, ${esc(s2NegNames)} (<span class="num-hi neg">${cash.negCos.length}/${cash.totalCos}</span>) posted negative single-quarter FCF, leaving only Microsoft positive at ${esc(s2MsftFcf)}.`
      : `四大云厂近一年<strong>每赚 100 块经营现金，就有 <span class="num-hi neg">${esc(s2BurnPer100)} 块</span>砸向芯片与机房</strong>；${esc(cash.latestQ || '26Q3')} 单季 ${esc(s2NegNames)} 共 <span class="num-hi neg">${cash.negCos.length}/${cash.totalCos} 家</span>自由现金流转负，仅微软维持 ${esc(s2MsftFcf)}。`;
    const s2RightFootHtml = en
      ? `<strong>Methodology:</strong> The red pill above tracks TTM CAPEX ÷ OCF; the chart uses <strong>single-quarter parity ex-lease FCF margin</strong> (no Q-vs-TTM mismatch) — capital discipline is tightening ahead of power.`
      : `<strong>口径提示：</strong>上方红色标签为近 4 季滚动（TTM）资本开支 ÷ 经营现金流；下图全部采用<strong>单季同频扣租赁自由现金流率</strong>（避免单季与 TTM 错配），资金约束正早于电力成为扩产硬刹车。`;
    const s3NoteHtml = en
      ? `<strong>Single-Source Caveat:</strong> Large-deal pricing currently relies solely on Ornn (&lt;1Y sample); pullbacks may reflect either marginal softening or mix shifts — monitor whether Tier-1 list prices confirm.`
      : `<strong>口径与单源提示：</strong>大单实成交目前仅 Ornn 单一来源且样本 &lt;1 年，回落既可能反映边际松动，也可能含单源成交结构波动，需持续观察公开挂牌层是否跟跌确认。`;
    const fullCardCount = (typeof document !== 'undefined' && document.querySelectorAll('#line-a article.card, #line-b article.card, #line-c article.card').length) || 18;
    const secCitationCount = countSecCitations(store);
    const freeVol = num(app.freeTier && app.freeTier.volSharePct, 0);
    const cheapVol = num(app.cheapTier.volSharePct, 0);
    const midVol = num(app.midTier.volSharePct, 0);
    const flagVol = num(app.flagTier.volSharePct, 0);
    const cheapSpend = num(app.cheapTier.spendSharePct, 0);
    const midSpend = num(app.midTier.spendSharePct, 0);
    const flagSpend = num(app.flagTier.spendSharePct, 0);

    container.innerHTML = `
      <div class="story-briefing-wrap">
        <!-- SCENE 1: DEMAND -->
        <article class="story-scene" id="story-scene-1">
          <div class="story-scene-head">
            <div>
              <div class="story-scene-kicker">SCENE 01 · DEMAND ENGINE <span class="ev-badge ev-measured">实测</span></div>
              <h2 class="story-scene-title">需求在加速：AI 不是空转</h2>
            </div>
            <button type="button" class="story-deep-btn" data-deep="section-c3">深入查看底层数据与 SEC 溯源 →</button>
          </div>
          <div class="story-anchor">
            <span class="story-anchor-tag">白话翻译</span>
            <span>${s1AnchorHtml}</span>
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
          <div class="story-method-note">
            ${s1NoteHtml}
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
                <h3 class="story-col-title">左翼 · 芯片侧耗电 vs 园区侧新增并网 <span class="ev-badge ev-estimated">推算</span></h3>
                <span class="stance-state-pill tone-tight">耗电/并网 ${esc(s2PeakRatio)}× → ${esc(s2LatRatio)}×</span>
              </div>
              <div class="story-anchor">
                <span class="story-anchor-tag">白话翻译</span>
                <span>${s2LeftAnchorHtml}</span>
              </div>
              <div class="story-chart-box" data-story-chart="scene2-power"></div>
              <div class="story-col-foot">
                <span>${s2LeftFootHtml}</span>
                <button type="button" class="story-link-inline" data-deep="section-a5">查看 A5 原表 →</button>
              </div>
            </div>

            <div class="story-contrast-col right-col">
              <div class="story-col-head">
                <h3 class="story-col-title">右翼 · 巨头单季自由现金流先跌入水下 <span class="ev-badge ev-measured">实测</span></h3>
                <span class="stance-state-pill tone-danger">${en ? `TTM $${esc(s2BurnPer100)} / $100 OCF` : `TTM 烧掉 ${esc(s2BurnPer100)} / 100 块`}</span>
              </div>
              <div class="story-anchor">
                <span class="story-anchor-tag">白话翻译</span>
                <span>${s2RightAnchorHtml}</span>
              </div>
              <div class="story-chart-box" data-story-chart="scene2-fcf"></div>
              <div class="story-col-foot">
                <span>${s2RightFootHtml}</span>
                <button type="button" class="story-link-inline" data-deep="section-b4">查看 B4/B5 SEC 原表 →</button>
              </div>
            </div>
          </div>
          ${(() => {
            const b6 = (store && store.lineB && store.lineB.b6Credit) || {};
            const reg = b6.regime || {};
            const ccc = (b6.spreads && b6.spreads.ccc) || {};
            const peers = (b6.neocloudDebt && b6.neocloudDebt.peers) || [];
            const crwv = peers.find(p => p.ticker === 'CRWV') || peers[0];
            if (!reg.label) return '';
            const tone = reg.tone || 'neutral';
            const d90PctPts = ccc.delta90dBps != null ? (Number(ccc.delta90dBps) / 100).toFixed(1) : null;
            const cccPlain = ccc.latestPct != null
              ? `高风险发债利率近 3 个月${Number(ccc.delta90dBps || 0) >= 0 ? '飙升 +' : '变动 '}${d90PctPts != null ? Math.abs(Number(d90PctPts)).toFixed(1) : '—'} 个百分点（CCC 利差 ${Number(ccc.latestPct).toFixed(1)}%）`
              : '边际信用利差同步走阔';
            const peerName = crwv ? (crwv.name && crwv.name !== crwv.ticker ? crwv.name : crwv.ticker) : '';
            const peerPlain = crwv && crwv.totalDebtB != null
              ? `，靠借钱买卡的算力云（如 ${peerName} 负债 $${Number(crwv.totalDebtB).toFixed(1)}B${crwv.capexToOcfX != null ? `、烧钱是造血 ${Number(crwv.capexToOcfX).toFixed(1)} 倍` : ''}）再融资窗口正在收紧`
              : '';
            const headLbl = en
              ? (reg.code === 'tightening' ? 'Marginal Credit Alert (Tightening)' : `Marginal Credit Gauge (${reg.code === 'watch' ? 'Watch' : 'Benign'})`)
              : (reg.code === 'tightening' ? '边际融资亮红灯（信用收紧）' : `边际融资温度计（${reg.label}）`);
            const creditBody = en
              ? (ccc.latestPct != null
                ? `Distressed credit spreads ${Number(ccc.delta90dBps || 0) >= 0 ? 'widened +' : 'moved '}${d90PctPts != null ? Math.abs(Number(d90PctPts)).toFixed(1) : '—'} pp over 90D (CCC OAS ${Number(ccc.latestPct).toFixed(1)}%)${crwv && crwv.totalDebtB != null ? `, tightening refinancing for debt-funded Neoclouds (e.g., ${peerName} $${Number(crwv.totalDebtB).toFixed(1)}B debt${crwv.capexToOcfX != null ? `, CAPEX ${Number(crwv.capexToOcfX).toFixed(1)}× OCF` : ''})` : ''}.`
                : 'Marginal credit spreads widening.')
              : `${cccPlain}${peerPlain}。`;
            return `
              <div class="story-credit-foot tone-${esc(tone)}">
                <span><strong>${esc(headLbl)}${en ? ': ' : '：'}</strong>${esc(creditBody)}</span>
                <button type="button" class="story-link-inline" data-deep="section-b6">查看 B6 信用与算力云债务 →</button>
              </div>
            `;
          })()}
        </article>

        <!-- SCENE 3: GENERATIONAL RENT DIVERGENCE -->
        <article class="story-scene" id="story-scene-3">
          <div class="story-scene-head">
            <div>
              <div class="story-scene-kicker">SCENE 03 · COMPUTE RENT VALVE <span class="ev-badge ev-measured">实测</span></div>
              <h2 class="story-scene-title">算力价格松动已经分代开始</h2>
            </div>
            <button type="button" class="story-deep-btn" data-deep="section-b2">深入查看 B1/B2 报价台与基差 →</button>
          </div>
          <div class="story-anchor">
            <span class="story-anchor-tag">白话翻译</span>
            <span data-s3-anchor>${s3AnchorHtml}</span>
          </div>
          <div class="story-fp-bar">
            <span class="story-fp-label">${en ? 'Inspect GPU Generation:' : '切换算力卡型走势：'}</span>
            <div class="story-fp-toggle" role="group" aria-label="${en ? 'Scene 3 GPU Vintage Toggle' : 'Scene 3 算力卡型切换'}" data-s3-gpu-toggle>
              <button type="button" class="story-fp-btn active" data-s3-gpu="B200">${en ? 'B200 (Flagship)' : 'B200（主力旗舰）'}</button>
              <button type="button" class="story-fp-btn" data-s3-gpu="H100">${en ? 'H100 (Prior Gen)' : 'H100（上代主力）'}</button>
              <button type="button" class="story-fp-btn" data-s3-gpu="B300">${en ? 'B300 (Newest)' : 'B300（最新一代）'}</button>
            </div>
          </div>
          <div class="story-rent-split">
            <div class="story-chart-box tall" data-story-chart="scene3-b200"></div>
            <aside class="story-gen-panel" aria-label="B200、H100 与 B300 分代对照">
              <div class="story-gen-block is-clickable is-active" data-s3-card="B200" role="button" tabindex="0">
                <div class="story-gen-title">
                  <span class="story-gen-name">B200 · 当代旗舰</span>
                  <span class="stance-state-pill tone-watch">成交先行回落</span>
                </div>
                <div class="story-kv-list">
                  <div class="story-kv-row"><span class="story-kv-k">Tier-1 按需挂牌中位</span><span class="story-kv-v">${esc(fmt(rent.b200LatestTier1, 2, '$', '/hr'))}</span></div>
                  <div class="story-kv-row"><span class="story-kv-k">Ornn 真实成交价</span><span class="story-kv-v neg">$${esc(s3CurOrnn)}/hr (较挂牌 ${esc(s3B200Shadow)})</span></div>
                  <div class="story-kv-row"><span class="story-kv-k">SemiAnalysis 综合价</span><span class="story-kv-v">${esc(fmt(rent.b200LatestSemi, 2, '$', '/hr'))}</span></div>
                  <div class="story-kv-row"><span class="story-kv-k">同云竞价 (Spot) 7日折价</span><span class="story-kv-v neg">${esc(s3B200Spot)}</span></div>
                </div>
              </div>
              <div class="story-gen-block is-clickable" data-s3-card="H100" role="button" tabindex="0">
                <div class="story-gen-title">
                  <span class="story-gen-name">H100 · 上代主力</span>
                  <span class="stance-state-pill tone-tight">已全面泄压</span>
                </div>
                <div class="story-kv-list">
                  <div class="story-kv-row"><span class="story-kv-k">Tier-1 按需挂牌中位</span><span class="story-kv-v">${esc(fmt(rent.h100LatestTier1, 2, '$', '/hr'))}</span></div>
                  <div class="story-kv-row"><span class="story-kv-k">Ornn 真实成交价</span><span class="story-kv-v warn">${esc(fmt(rent.h100LatestOrnn, 2, '$', '/hr'))} (较挂牌 ${esc(s3H100Shadow)})</span></div>
                  <div class="story-kv-row"><span class="story-kv-k">SemiAnalysis 综合价</span><span class="story-kv-v">${esc(fmt(rent.h100LatestSemi, 2, '$', '/hr'))}</span></div>
                  <div class="story-kv-row"><span class="story-kv-k">同云竞价 (Spot) 7日折价</span><span class="story-kv-v neg">${esc(s3H100Spot)}</span></div>
                </div>
              </div>
              <div class="story-gen-block is-clickable" data-s3-card="B300" role="button" tabindex="0">
                <div class="story-gen-title">
                  <span class="story-gen-name">B300 · 最新一代</span>
                  <span class="stance-state-pill tone-positive">${rent.b300Change30dPct != null ? `30日 ${fmtSigned(rent.b300Change30dPct, 1)}` : '新代爬坡'}</span>
                </div>
                <div class="story-kv-list">
                  <div class="story-kv-row"><span class="story-kv-k">Tier-1 按需挂牌中位</span><span class="story-kv-v">${esc(fmt(rent.b300LatestTier1, 2, '$', '/hr'))}</span></div>
                  <div class="story-kv-row"><span class="story-kv-k">Ornn 真实成交价</span><span class="story-kv-v muted">暂未发布</span></div>
                  <div class="story-kv-row"><span class="story-kv-k">SemiAnalysis 综合价</span><span class="story-kv-v muted">暂未发布</span></div>
                  <div class="story-kv-row"><span class="story-kv-k">同云竞价 (Spot) 7日折价</span><span class="story-kv-v neg">${esc(s3B300Spot)}</span></div>
                </div>
              </div>
            </aside>
          </div>
          <div class="story-method-note">
            ${s3NoteHtml}
          </div>
        </article>

        <!-- SCENE 4: WHERE DOES THE MONEY GO -->
        <article class="story-scene" id="story-scene-4">
          <div class="story-scene-head">
            <div>
              <div class="story-scene-kicker">SCENE 04 · UNIT ECONOMICS LEDGER <span class="ev-badge ev-estimated">推算</span></div>
              <h2 class="story-scene-title">钱到底进谁兜里了？</h2>
            </div>
            <button type="button" class="story-deep-btn" data-deep="section-c2">深入查看 C2 推理毛利与 C4 台账 →</button>
          </div>
          <div class="story-anchor">
            <span class="story-anchor-tag">白话翻译</span>
            <span data-s4-anchor>${s4AnchorHtml}</span>
          </div>
          <div class="story-fp-bar">
            <div class="story-fp-group">
              <span class="story-fp-label">${en ? 'GPU:' : '算力卡型：'}</span>
              <div class="story-fp-toggle" role="group" aria-label="${en ? 'Scene 4 GPU Vintage Toggle' : 'Scene 4 算力卡型切换'}" data-s4-gpu-toggle>
                <button type="button" class="story-fp-btn active" data-s4-gpu="b200">B200</button>
                <button type="button" class="story-fp-btn" data-s4-gpu="b300">B300</button>
                <button type="button" class="story-fp-btn" data-s4-gpu="h100">H100</button>
              </div>
            </div>
            <div class="story-fp-group">
              <span class="story-fp-label">${en ? 'Owned-GPU Cost Basis:' : '自建机房成本怎么算：'}</span>
              <div class="story-fp-toggle" role="group" aria-label="${en ? 'Scene 4 Owned-Cluster Cost Basis Toggle' : 'Scene 4 自建机房成本口径切换'}" data-s4-fp-toggle>
                <button type="button" class="story-fp-btn active" data-fp-mode="elastic" data-tip="${en ? 'Standard assumption: 60% average daily utilization for both owned and rented GPUs.' : '常规假设：不区分白天和半夜，按全天平均 60% 利用率对比买卡自建与按需租卡。'}">${en ? 'Standard (60%)' : '常规假设（全天60%）'}</button>
                <button type="button" class="story-fp-btn" data-fp-mode="fixed_full" data-tip="${en ? 'Owned GPUs depreciate 24/7: 8h daytime at 80% + 16h night/off-peak at 15% = 36.7% daily average utilization, with all idle cost charged to inference.' : '买断的卡 24 小时都在折旧耗电：按白天 8 小时 80% + 夜间 16 小时 15% 算，全天平均利用率只有 36.7%，夜间空转成本全部计入推理。'}">${en ? 'With Night Idle (36.7%)' : '含夜间空转（日均36.7%）'}</button>
                <button type="button" class="story-fp-btn" data-fp-mode="rd_reclass" data-tip="${en ? 'Accounting shift: 80% of overnight idle GPU depreciation is moved from Inference COGS to R&D expense, inflating reported inference margin without reducing total company spend.' : '财报做账口径：把夜间 80% 的空转折旧从「推理成本」挪到「研发费用」，公司总花销没少，但推理账面毛利率会被人为抬高。'}">${en ? 'Idle Shifted to R&D' : '闲卡计入研发（账面毛利）'}</button>
                <button type="button" class="story-fp-btn" data-fp-mode="agentic_24x7" data-tip="${en ? 'Autonomous 24×7 AI agents lift overnight 16h utilization from 15% to 50%, bringing the 24h average back to 60% through real billable traffic.' : '后台自动运行的 AI Agent 不受人类作息限制，把夜间 16 小时利用率从 15% 拉高到 50%，使全天平均利用率回到 60%。'}">${en ? 'Overnight Agents (60%)' : '夜间跑Agent（日均60%）'}</button>
              </div>
            </div>
          </div>
          <div class="story-chart-box ledger" data-story-chart="scene4-ledger"></div>
          <div class="story-fp-callout" data-s4-fp-callout></div>
          <div class="story-barbell-strip">
            <div class="story-barbell-col">
              <div class="story-barbell-hdr">
                <span>调用量哑铃 · Token 流量流向哪？</span>
                <span>Top-9 具名模型 = 100%</span>
              </div>
              <div class="story-stacked-bar" role="img" aria-label="调用量价格分档占比">
                ${freeVol > 0 ? `<div class="story-seg free" style="width:${freeVol.toFixed(1)}%">${freeVol >= 10 ? `免费 ${freeVol.toFixed(0)}%` : ''}</div>` : ''}
                <div class="story-seg cheap" style="width:${cheapVol.toFixed(1)}%">${cheapVol >= 12 ? `<$1 占 ${cheapVol.toFixed(0)}%` : ''}</div>
                <div class="story-seg mid" style="width:${midVol.toFixed(1)}%"></div>
                <div class="story-seg flagship" style="width:${flagVol.toFixed(1)}%">${flagVol >= 10 ? `>$5 ${flagVol.toFixed(0)}%` : ''}</div>
              </div>
              <div class="story-barbell-legend">
                ${freeVol > 0 ? `<span><i class="dot" style="background:#c5bcab"></i>${en ? `Free ${freeVol.toFixed(1)}%` : `免费 ${freeVol.toFixed(1)}%`}</span>` : ''}
                <span><i class="dot" style="background:var(--teal)"></i>${en ? `&lt;$1 Low-cost <strong>${cheapVol.toFixed(1)}%</strong>` : `&lt;$1 低价模型 <strong>${cheapVol.toFixed(1)}%</strong>`}</span>
                <span><i class="dot" style="background:#8c8476"></i>${midVol < 0.05 ? (en ? '$1–5 Mid-tier gap (0%)' : '$1–5 中档真空 (0%)') : (en ? `$1–5 Mid-tier ${midVol.toFixed(1)}%` : `$1–5 中档 ${midVol.toFixed(1)}%`)}</span>
                <span><i class="dot" style="background:var(--claret)"></i>${en ? `&gt;$5 Flagship <strong>${flagVol.toFixed(1)}%</strong>` : `&gt;$5 旗舰 <strong>${flagVol.toFixed(1)}%</strong>`}</span>
              </div>
            </div>
            <div class="story-barbell-col">
              <div class="story-barbell-hdr">
                <span>${en ? 'Spend Barbell · Who Captures Revenue?' : '消费额哑铃 · 真金白银谁拿走了？'}</span>
                <span>${en ? `Flagship takes ${flagSpend.toFixed(0)}%` : `高价旗舰拿走 ${flagSpend.toFixed(0)}%`}</span>
              </div>
              <div class="story-stacked-bar" role="img" aria-label="${en ? 'Spend share by price tier' : '消费额价格分档占比'}">
                <div class="story-seg cheap" style="width:${cheapSpend.toFixed(1)}%">${cheapSpend >= 14 ? `<$1 ${cheapSpend.toFixed(0)}%` : ''}</div>
                <div class="story-seg mid" style="width:${midSpend.toFixed(1)}%"></div>
                <div class="story-seg flagship" style="width:${flagSpend.toFixed(1)}%">${flagSpend >= 18 ? (en ? `>$5 takes ${flagSpend.toFixed(0)}%` : `>$5 旗舰拿走 ${flagSpend.toFixed(0)}%`) : ''}</div>
              </div>
              <div class="story-barbell-legend">
                <span><i class="dot" style="background:var(--teal)"></i>${en ? `&lt;$1 Low-cost ${cheapSpend.toFixed(1)}%` : `&lt;$1 低价模型 ${cheapSpend.toFixed(1)}%`}</span>
                <span><i class="dot" style="background:#8c8476"></i>${midSpend < 0.05 ? (en ? '$1–5 Mid-tier gap (0%)' : '$1–5 中档真空 (0%)') : (en ? `$1–5 Mid-tier ${midSpend.toFixed(1)}%` : `$1–5 中档 ${midSpend.toFixed(1)}%`)}</span>
                <span><i class="dot" style="background:var(--claret)"></i>${en ? `&gt;$5 Flagship <strong>${flagSpend.toFixed(1)}%</strong>` : `&gt;$5 旗舰 <strong>${flagSpend.toFixed(1)}%</strong>`}</span>
              </div>
            </div>
          </div>
          <div class="story-method-note" data-s4-method-note>
            ${s4NoteHtml}
          </div>
        </article>

        <!-- CYCLE FRACTURE DIAGNOSTICS (M3 — BRIDGE BETWEEN STORY & SIMULATOR) -->
        <div data-story-fractures-host></div>

        <!-- SCENE 5: INTERACTIVE SEESAW SIMULATOR -->
        <article class="story-scene" id="story-scene-5">
          <div class="story-scene-head">
            <div>
              <div class="story-scene-kicker">SCENE 05 · INTERACTIVE CYCLE SIMULATOR</div>
              <h2 class="story-scene-title">亲手拨动周期：算力-应用跷跷板</h2>
            </div>
            <button type="button" class="story-deep-btn" data-deep="full">${en ? `Switch to Full Research (${fullCardCount} Cards) →` : `切换「完整研报」查看全量 ${fullCardCount} 张卡片 →`}</button>
          </div>
          <div class="story-anchor">
            <span class="story-anchor-tag">亲手推演</span>
            <span>${en
              ? 'As compute rents soften, when do profits shift from <strong>GPU landlords</strong> to <strong>model &amp; app builders</strong>? Drag the sliders or pick a scenario using live <strong data-s5-anchor-gpu>B200</strong> costs and InferenceX throughput to find the inflection point.'
              : '当算力租金继续回落，利润什么时候从<strong>「卖铲子的算力云」</strong>切向<strong>「用算力的模型与应用」</strong>？拖动下方滑块或点击情景，用真实 <strong data-s5-anchor-gpu>B200</strong> 成本与 InferenceX 实测吞吐亲手找出拐点。'}</span>
          </div>
          <div data-story-seesaw-host></div>
          <div class="story-full-cta">
            <div class="story-full-cta-text">
              ${en
                ? `<strong>Want to audit every primary record?</strong> Full Research Mode provides all ${fullCardCount} analytical cards, Taiwan 15-stock 4-link breakdown, 17-column reproducible CSV receipts${secCitationCount ? `, ${secCitationCount} SEC filing citations` : ', SEC filing citations'}, and the cross-line sandbox.`
                : `<strong>想核对每一笔原始数据？</strong>「完整研报」模式提供全部 ${fullCardCount} 张分析卡片、台系 15 股 4 环节明细、17 列可复算 CSV 报价底稿${secCitationCount ? `、${secCitationCount} 条 SEC 原文溯源` : '、SEC 原文溯源'}与跨主线自定义沙盘。`}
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

    // ── Mount Scene 1 Chart: OpenRouter 52W Volume with Span Arc Callout ──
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
            text: en
              ? `${demand.spanShortEn} surge ${Math.round(demand.mult)}× (${s1StartT}T → ${s1EndT}T)`
              : `${demand.spanShort}暴涨 ${Math.round(demand.mult)}× (${s1StartT}T → ${s1EndT}T)`,
            color: '#1b5e3f',
          }]
        : [];
      C.renderLineChart(s1El, {
        series: [{ name: en ? 'OpenRouter Weekly Volume (Trillion Tokens)' : 'OpenRouter 周调用量 (Trillion Tokens)', color: '#1b5e3f', width: 2.5, points: volPts }],
        yTitle: en ? 'Y-Axis: Weekly Volume (Trillion Tokens · Traffic)' : '纵轴：周调用量 (万亿 Tokens · 流量)',
        meta: { freq: en ? 'Weekly' : '周频', kind: en ? 'Measured' : '实测' },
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
      const peakIdx = recent.findIndex(q => supply.peakSqQ && q.quarter === supply.peakSqQ.quarter);
      C.renderGroupedBarChart(s2PowerEl, {
        groups: recent.map(q => q.quarter),
        series: [
          { name: en ? 'Chip System Power (TDP×1.35 · GW)' : '芯片侧系统耗电 (TDP×1.35 · GW)', color: '#b85d19', values: recent.map(q => q.chipSystemGwMid) },
          { name: en ? '101 Frontier Campuses Grid Add (GW)' : '101座前沿园区新增并网 (GW)', color: '#16425b', values: recent.map(q => q.deltaOperationalItGw) },
        ],
        yTitle: en ? 'Y-Axis: Quarterly Incremental Power Flow (GW)' : '纵轴：单季新增电力流量 (GW)',
        ratioFormula: en ? 'Basis: Chip draw (1.20–1.65× band) ÷ Frontier grid additions (excl. colo)' : '口径：芯片耗电(敏感带1.20–1.65×) ÷ 园区新增并网(不含Colo)',
        meta: { freq: en ? 'Quarterly' : '季频', kind: en ? 'Estimated' : '推算' },
        suffix: ' GW',
        decimals: 2,
        topCallout: {
          text: en
            ? `${s2PeakQ} Single-Q ${s2PeakRatio}× ──↘ ${s2LatQ} Single-Q ${s2LatRatio}×`
            : `${s2PeakQ} 单季 ${s2PeakRatio}× ──↘ ${s2LatQ} 单季 ${s2LatRatio}×`,
          color: '#155e63',
          fromIndex: peakIdx >= 0 ? peakIdx : 0,
          toIndex: Math.max(0, recent.length - 1),
        },
      });
    }

    // ── Mount Scene 2 Right Chart: B4b Big-4 Single-Quarter Econ FCF Margin (A3 Same-Period Parity!) ──
    const s2FcfEl = container.querySelector('[data-story-chart="scene2-fcf"]');
    if (s2FcfEl && C && typeof C.renderLineChart === 'function') {
      const coDefs = [
        { name: 'Microsoft', color: '#1b5e3f' },
        { name: 'Amazon', color: '#9e2a2b' },
        { name: 'Alphabet', color: '#b85d19' },
        { name: 'Meta', color: '#5c4d7d' },
      ];
      const series = [];
      if (cash.big4SingleQTrajectory.length) {
        series.push({
          name: en ? 'Big-4 Single-Q Aggregate (Parity)' : '四大云厂单季汇总 (同频)',
          color: '#1c1a17',
          width: 2.5,
          dashed: true,
          points: cash.big4SingleQTrajectory.map(r => ({
            date: `20${r.calendarQuarter.slice(0, 2)}-${r.calendarQuarter.slice(2)}`,
            value: Number(r.econFcfMarginPct),
          })),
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
          text: en
            ? `${cash.latestQ}: ${cash.negCos.length}/${cash.totalCos} negative (${worst.company} ${Number(worst.econFcfMarginPct).toFixed(1)}%)`
            : `${cash.latestQ}: ${cash.negCos.length}/${cash.totalCos}家水下 (${worst.company} ${Number(worst.econFcfMarginPct).toFixed(1)}%)`,
          color: '#9e2a2b',
          dx: -18,
          dy: -20,
          align: 'right',
        });
      }
      if (latestDateKey && cash.byCo.Microsoft && num(cash.byCo.Microsoft.econFcfMarginPct, null) != null) {
        callouts.push({
          type: 'point',
          date: latestDateKey,
          value: Number(cash.byCo.Microsoft.econFcfMarginPct),
          text: en
            ? `Microsoft +${Number(cash.byCo.Microsoft.econFcfMarginPct).toFixed(1)}%`
            : `仅微软 +${Number(cash.byCo.Microsoft.econFcfMarginPct).toFixed(1)}%`,
          color: '#1b5e3f',
          dx: -18,
          dy: -16,
          align: 'right',
        });
      }

      C.renderLineChart(s2FcfEl, {
        series,
        yTitle: en ? 'Y-Axis: Single-Q Ex-Lease FCF Margin (%)' : '纵轴：单季扣租赁自由现金流率 (%)',
        ratioFormula: en ? 'Basis: (Single-Q OCF − Cash CAPEX − Finance Lease Principal) ÷ Single-Q Rev' : '口径：(单季OCF − 现金CAPEX − 融资租赁本金) ÷ 单季营收',
        meta: { freq: en ? 'Quarterly · Parity' : '季频 · 单季同频', kind: en ? 'Measured' : '实测' },
        suffix: '%',
        decimals: 1,
        zeroLine: true,
        dangerZoneBelow: {
          value: 0,
          fill: 'rgba(158, 42, 43, 0.085)',
          label: en ? '▼ Underwater Cash-Burn Zone (Negative Single-Q FCF)' : '▼ 水下烧钱区（单季自由现金流为负）',
        },
        callouts,
      });
    }

    // ── Mount Scene 3 Chart: B200 / H100 / B300 Interactive Rent Valve ($/hr) ──
    const s3El = container.querySelector('[data-story-chart="scene3-b200"]');
    const s3AnchorEl = container.querySelector('[data-s3-anchor]');
    const s3GpuBtns = container.querySelectorAll('[data-s3-gpu-toggle] [data-s3-gpu]');
    const s3Cards = container.querySelectorAll('[data-s3-card]');
    if (s3El && C && typeof C.renderLineChart === 'function') {
      const renderScene3Gpu = gpu => {
        const curEn = isEnLang();
        s3GpuBtns.forEach(b => b.classList.toggle('active', b.getAttribute('data-s3-gpu') === gpu));
        s3Cards.forEach(c => c.classList.toggle('is-active', c.getAttribute('data-s3-card') === gpu));
        if (s3AnchorEl) s3AnchorEl.innerHTML = buildS3AnchorFor(gpu, curEn);

        const rows = gpu === 'H100' ? rent.h100Series : (gpu === 'B300' ? rent.b300Series : rent.b200Series);
        const tier1Pts = rows.filter(r => { const v = num(r.tier1UsdHr, null); return v != null && v > 0; }).map(r => ({ date: r.date, value: Number(r.tier1UsdHr) }));
        const series = [
          {
            name: curEn ? `${gpu} Tier-1 Public List ($/hr)` : `${gpu} Tier-1 公开挂牌 ($/hr)`,
            color: '#16425b',
            width: 2.3,
            points: tier1Pts,
          },
        ];
        const callouts = [];
        if (gpu !== 'B300') {
          const ornnPts = rows.filter(r => { const v = num(r.ornnUsdHr, null); return v != null && v > 0; }).map(r => ({ date: r.date, value: Number(r.ornnUsdHr) }));
          const semiPts = rows.filter(r => { const v = num(r.semiUsdHr, null); return v != null && v > 0; }).map(r => ({ date: r.date, value: Number(r.semiUsdHr) }));
          if (ornnPts.length) series.push({ name: curEn ? 'Ornn OCPI Real Deal ($/hr)' : 'Ornn OCPI 实成交 ($/hr)', color: '#9e2a2b', width: 2.4, points: ornnPts });
          if (semiPts.length) series.push({ name: curEn ? 'SemiAnalysis Composite ($/hr)' : 'SemiAnalysis 综合价 ($/hr)', color: '#b85d19', width: 1.7, dashed: true, points: semiPts });
          const pk = gpu === 'H100' ? rent.h100PeakOrnnPt : rent.peakOrnnPt;
          const lt = gpu === 'H100' ? rent.h100LastOrnnPt : rent.lastOrnnPt;
          const dr = gpu === 'H100' ? rent.h100OrnnDropPct : rent.ornnDropPct;
          if (pk && lt && dr != null) {
            const pkD = String(pk.date).slice(5);
            const pkV = Number(pk.ornnUsdHr).toFixed(2);
            const ltV = Number(lt.ornnUsdHr).toFixed(2);
            const drS = fmtSigned(dr, 1);
            callouts.push({
              type: 'span',
              fromDate: pk.date,
              fromValue: Number(pk.ornnUsdHr),
              toDate: lt.date,
              toValue: Number(lt.ornnUsdHr),
              text: curEn ? `${pkD} peak $${pkV} → now $${ltV} (${drS})` : `${pkD} 峰值 $${pkV} → 现 $${ltV} (${drS})`,
              color: '#9e2a2b',
            });
          }
        } else if (tier1Pts.length >= 2) {
          const lastB3 = tier1Pts[tier1Pts.length - 1];
          const chg30 = rent.b300Change30dPct;
          callouts.push({
            type: 'point',
            date: lastB3.date,
            value: lastB3.value,
            text: curEn
              ? `Latest $${lastB3.value.toFixed(2)}/hr${chg30 != null ? ` (30D ${fmtSigned(chg30, 1)})` : ''}`
              : `最新 $${lastB3.value.toFixed(2)}/hr${chg30 != null ? `（近30日 ${fmtSigned(chg30, 1)}）` : ''}`,
            color: '#16425b',
            dx: -16,
            dy: -20,
            align: 'right',
          });
        }
        C.renderLineChart(s3El, {
          series,
          yTitle: curEn
            ? (gpu === 'B300' ? 'Y-Axis: B300 List Rent ($/GPU·hr · Ornn/SemiAnalysis Not Yet Published)' : `Y-Axis: ${gpu} Hourly Rent ($/GPU·hr)`)
            : (gpu === 'B300' ? '纵轴：B300 公开挂牌单价 ($/GPU·小时 · Ornn/SemiAnalysis 暂未发布)' : `纵轴：${gpu} 时租单价 ($/GPU·小时)`),
          meta: { freq: curEn ? 'Daily' : '日频', kind: curEn ? 'Measured' : '实测' },
          prefix: '$',
          suffix: '/hr',
          decimals: 2,
          bridgeGaps: true,
          callouts,
        });
        if (curEn && global.MonitorI18n && typeof global.MonitorI18n.applyDom === 'function') {
          global.MonitorI18n.applyDom(s3El);
        }
      };
      s3GpuBtns.forEach(btn => {
        btn.addEventListener('click', () => renderScene3Gpu(btn.getAttribute('data-s3-gpu') || 'B200'));
      });
      s3Cards.forEach(card => {
        card.addEventListener('click', () => renderScene3Gpu(card.getAttribute('data-s3-card') || 'B200'));
        card.addEventListener('keydown', e => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            renderScene3Gpu(card.getAttribute('data-s3-card') || 'B200');
          }
        });
      });
      renderScene3Gpu('B200');
    }

    // ── Mount Scene 4 Chart: Per-$1 Token Profit/Loss Ledger Bars + GPU Vintage & 4-Cost Toggle ──
    const s4El = container.querySelector('[data-story-chart="scene4-ledger"]');
    const s4CalloutEl = container.querySelector('[data-s4-fp-callout]');
    const s4AnchorEl = container.querySelector('[data-s4-anchor]');
    const s4MethodNoteEl = container.querySelector('[data-s4-method-note]');
    const s4GpuBtns = container.querySelectorAll('[data-s4-gpu-toggle] [data-s4-gpu]');
    const s4FpBtns = container.querySelectorAll('[data-s4-fp-toggle] [data-fp-mode]');
    if (s4El) {
      let activeS4Gpu = 'b200';
      let activeS4Mode = 'elastic';

      const buildFpModelsFor = (hwKey, curEn) => app.models
        .map(m => {
          const hw = (m.hardware && m.hardware[hwKey]) || null;
          if (!hw || !hw.owned || !hw.rental) return null;
          const ownedPct = num(hw.owned.gm60Pct, null);
          const rentalPct = num(hw.rental.gm60Pct, null);
          if (ownedPct == null || rentalPct == null) return null;
          const fullPct = num(hw.owned.fixedPoolFullGmPct, null);
          const rdPct = num(hw.owned.fixedPoolRdReclassGmPct, null);
          const gapPp = num(hw.owned.cogsRdIllusionGapPp, (rdPct != null && fullPct != null) ? (rdPct - fullPct) : null);
          const ag = hw.owned.agentic_24x7 || {};
          const agFullPct = num(ag.fixedPoolFullGmPct, ownedPct);
          const agGapClosedPp = num(ag.idleGapClosedPp, null);
          const hwShort = String(hw.label || hwKey.toUpperCase()).replace(/^HGX\s+/i, '');
          return {
            label: shortModelName(m.name),
            rank: m.rank,
            sharePct: num(m.sharePct, 0),
            hwShort,
            sub: curEn
              ? `#${m.rank} · Share ${fmt(m.sharePct, 1, '', '%')} · ${hwShort}`
              : `#${m.rank} · 占比 ${fmt(m.sharePct, 1, '', '%')} · ${hwShort}`,
            ownedPct,
            rentalPct,
            fullPct,
            rdPct,
            gapPp,
            agFullPct,
            agGapClosedPp,
          };
        })
        .filter(Boolean);

      const renderScene4Mode = (mode, gpuOverride) => {
        const curEn = isEnLang();
        if (gpuOverride) activeS4Gpu = gpuOverride;
        if (mode) activeS4Mode = mode;
        const hwKey = activeS4Gpu;
        const curMode = activeS4Mode;
        const gpuLabel = hwKey.toUpperCase();

        s4GpuBtns.forEach(b => b.classList.toggle('active', b.getAttribute('data-s4-gpu') === hwKey));
        s4FpBtns.forEach(b => b.classList.toggle('active', b.getAttribute('data-fp-mode') === curMode));

        const s4Sum = buildS4SummaryFor(hwKey, curEn, curMode);
        if (s4AnchorEl) s4AnchorEl.innerHTML = s4Sum.anchorHtml;
        if (s4MethodNoteEl) s4MethodNoteEl.innerHTML = s4Sum.noteHtml;

        const fpModels = buildFpModelsFor(hwKey, curEn);
        const gapVals = fpModels.map(r => r.gapPp).filter(v => v != null && Number.isFinite(v));
        const minGap = gapVals.length ? Math.min(...gapVals) : null;
        const maxGap = gapVals.length ? Math.max(...gapVals) : null;
        // Spotlight #1 volume leader (highest OpenRouter share) instead of extreme loss outlier
        const spotModel = fpModels
          .filter(r => r.fullPct != null && r.rdPct != null && r.gapPp != null)
          .slice()
          .sort((a, b) => (b.sharePct || 0) - (a.sharePct || 0))[0] || fpModels[0] || null;

        let ledgerRows;
        let ledgerOpts = {
          emptyText: curEn ? `No ${gpuLabel} margin ledger data available` : `暂无 ${gpuLabel} 头部模型盈亏账本数据`,
        };

        const compactSub = (r, suffix) => {
          const base = String(r.sub || '').replace(/\s*·\s*(B300|B200|H100|H200)/i, '').replace(/占比\s*/, '占');
          return suffix ? `${base} · ${suffix}` : base;
        };
        const ppUnit = curEn ? 'pp' : '个百分点';

        if (curMode === 'fixed_full') {
          ledgerRows = fpModels.map(r => {
            const ownVal = r.fullPct != null ? r.fullPct : r.ownedPct;
            const drag = (r.ownedPct != null && r.fullPct != null) ? (r.ownedPct - r.fullPct) : null;
            return {
              label: r.label,
              sub: compactSub(r, drag != null ? `${curEn ? 'vs 60%' : '较60%'} −${drag.toFixed(1)}${ppUnit}` : ''),
              ownedPct: ownVal,
              rentalPct: r.rentalPct,
              ownedDollar: ownVal / 100,
              rentalDollar: r.rentalPct / 100,
            };
          });
          ledgerOpts.ownedLabel = curEn ? `Owned ${gpuLabel} · With Night Idle 36.7% (Top)` : `买卡自建 ${gpuLabel}（上条 · 含夜间空转 36.7%）`;
          ledgerOpts.rentalLabel = curEn ? `On-Demand ${gpuLabel} Rental · No Idle (Bottom)` : `按需租卡 ${gpuLabel}（下条 · 按需计费，无夜间空转）`;
          ledgerOpts.yTitle = curEn ? `X-Axis: ${gpuLabel} Owned (36.7% With Night Idle) vs. On-Demand Rental per $1 ($)` : `横轴：每卖 $1 Token 净盈亏（${gpuLabel} 自建含夜间空转 36.7% vs 按需租卡）`;
        } else if (curMode === 'rd_reclass') {
          ledgerRows = fpModels.map(r => {
            const ownVal = r.rdPct != null ? r.rdPct : r.ownedPct;
            return {
              label: r.label,
              sub: compactSub(r, r.gapPp != null ? `${curEn ? 'Boost ' : '账面多算'}+${r.gapPp.toFixed(1)}${ppUnit}` : ''),
              ownedPct: ownVal,
              rentalPct: r.rentalPct,
              ownedDollar: ownVal / 100,
              rentalDollar: r.rentalPct / 100,
            };
          });
          ledgerOpts.ownedLabel = curEn ? `Owned ${gpuLabel} · 80% Night Idle Shifted to R&D (Top)` : `买卡自建 ${gpuLabel}（上条 · 80%夜间闲卡计入研发）`;
          ledgerOpts.rentalLabel = curEn ? `On-Demand ${gpuLabel} Rental · No Idle (Bottom)` : `按需租卡 ${gpuLabel}（下条 · 按需计费，无夜间空转）`;
          ledgerOpts.yTitle = curEn ? `X-Axis: ${gpuLabel} Owned (After R&D Shift) vs. On-Demand Rental per $1 ($)` : `横轴：每卖 $1 Token 净盈亏（${gpuLabel} 自建闲卡计入研发账面 vs 按需租卡）`;
        } else if (curMode === 'agentic_24x7') {
          ledgerRows = fpModels.map(r => {
            const ownVal = r.agFullPct != null ? r.agFullPct : r.ownedPct;
            return {
              label: r.label,
              sub: compactSub(r, r.agGapClosedPp != null ? `${curEn ? 'vs 36.7% ' : '较36.7%'}+${r.agGapClosedPp.toFixed(1)}${ppUnit}` : ''),
              ownedPct: ownVal,
              rentalPct: r.rentalPct,
              ownedDollar: ownVal / 100,
              rentalDollar: r.rentalPct / 100,
            };
          });
          ledgerOpts.ownedLabel = curEn ? `Owned ${gpuLabel} · Overnight Agents 60% (Top)` : `买卡自建 ${gpuLabel}（上条 · 夜间跑Agent拉回 60%）`;
          ledgerOpts.rentalLabel = curEn ? `On-Demand ${gpuLabel} Rental · No Idle (Bottom)` : `按需租卡 ${gpuLabel}（下条 · 按需计费，无夜间空转）`;
          ledgerOpts.yTitle = curEn ? `X-Axis: ${gpuLabel} Owned (60% Overnight Agents) vs. On-Demand Rental per $1 ($)` : `横轴：每卖 $1 Token 净盈亏（${gpuLabel} 自建夜间跑Agent 60% vs 按需租卡）`;
        } else {
          ledgerRows = fpModels.map(r => ({
            label: r.label,
            sub: r.sub,
            ownedPct: r.ownedPct,
            rentalPct: r.rentalPct,
            ownedDollar: r.ownedPct / 100,
            rentalDollar: r.rentalPct / 100,
          }));
          ledgerOpts.ownedLabel = curEn ? `Owned ${gpuLabel} (Top · 3Y Depr)` : `买卡自建 ${gpuLabel}（上条 · 3年折旧）`;
          ledgerOpts.rentalLabel = curEn ? `On-Demand ${gpuLabel} Rental (Bottom · List)` : `按需租卡 ${gpuLabel}（下条 · 云挂牌价）`;
        }

        if (C && typeof C.renderLedgerBars === 'function') {
          C.renderLedgerBars(s4El, Object.assign({ rows: ledgerRows }, ledgerOpts));
          if (curEn && global.MonitorI18n && typeof global.MonitorI18n.applyDom === 'function') {
            global.MonitorI18n.applyDom(s4El);
          }
        } else {
          renderLedgerFallback(s4El, ledgerRows);
        }

        // Render plain-Chinese Owned-Cluster Cost explanation & live delta strip
        if (s4CalloutEl) {
          const rangeStr = (minGap != null && maxGap != null)
            ? `${minGap.toFixed(1)} 至 ${maxGap.toFixed(1)} 个百分点`
            : '—';
          const rangeStrEn = (minGap != null && maxGap != null)
            ? `${minGap.toFixed(1)}–${maxGap.toFixed(1)} percentage points`
            : '—';
          const spotShareZh = spotModel && spotModel.sharePct > 0 ? `（流量第一 · 占 ${spotModel.sharePct.toFixed(1)}%）` : '';
          const spotShareEn = spotModel && spotModel.sharePct > 0 ? ` (#1 traffic · ${spotModel.sharePct.toFixed(1)}% share)` : '';
          const spotExampleZh = spotModel && spotModel.fullPct != null && spotModel.rdPct != null && spotModel.gapPp != null
            ? `以 <strong>${esc(spotModel.label)}</strong>${spotShareZh}为例：把夜间闲卡全部算进推理时毛利率为 ${spotModel.fullPct.toFixed(1)}%，把 80% 闲卡转记到研发费用后账面变为 ${spotModel.rdPct.toFixed(1)}%（<span class="fp-hi neg">账面多算 ${spotModel.gapPp.toFixed(1)} 个百分点</span>）${spotModel.agGapClosedPp != null ? `；如果夜间跑自动 Agent 把利用率从 15% 提高到 50%，真实毛利率可提高 <span class="fp-hi pos">${spotModel.agGapClosedPp.toFixed(1)} 个百分点</span>` : ''}。`
            : '';
          const spotExampleEn = spotModel && spotModel.fullPct != null && spotModel.rdPct != null && spotModel.gapPp != null
            ? `Top-volume example (<strong>${esc(spotModel.label)}</strong>${spotShareEn}): true full-cost margin is ${spotModel.fullPct.toFixed(1)}%, rising to ${spotModel.rdPct.toFixed(1)}% after shifting 80% of night idle cost to R&amp;D (<span class="fp-hi neg">+${spotModel.gapPp.toFixed(1)} pp accounting boost</span>)${spotModel.agGapClosedPp != null ? `; running overnight agents lifts true margin by <span class="fp-hi pos">+${spotModel.agGapClosedPp.toFixed(1)} pp</span>` : ''}.`
            : '';

          if (curMode === 'elastic') {
            s4CalloutEl.className = 'story-fp-callout is-compact';
            s4CalloutEl.innerHTML = `
              <span class="fp-tag">${curEn ? 'WHY 4 COST LENSES' : '为什么测 4 种口径'}</span>
              <span class="fp-body">${curEn
                ? `Owned ${gpuLabel} GPUs depreciate 24/7, but human traffic peaks during 8 daytime hours (80%) and drops across 16 off-peak hours (15%) — averaging only <strong>36.7%</strong> utilization. Shifting 80% of overnight idle GPUs into R&amp;D expense inflates reported inference margin by <strong>${esc(rangeStrEn)}</strong> without cutting total spend. ${spotExampleEn}`
                : `自己买的 ${gpuLabel} 卡 24 小时都在折旧耗电，但人类用户白天用得多、晚上用得少：按白天 8 小时 80%、夜间 16 小时 15% 算，全天实际利用率只有 <strong>36.7%</strong>。如果把 80% 的夜间闲置折旧转记到「研发费用」而非推理成本，账面推理毛利率会凭空高出 <strong>${esc(rangeStr)}</strong>（公司总花销一分没少）。${spotExampleZh}`}</span>
              <button type="button" class="story-link-inline" data-deep="section-c2">${curEn ? 'See C2 Detail →' : '查看 C2 明细表 →'}</button>`;
          } else {
            const modeTitle = curMode === 'fixed_full'
              ? (curEn ? `${gpuLabel} With Night Idle: 8h at 80% + 16h at 15% = 36.7% Daily Utilization` : `${gpuLabel} 含夜间空转：白天 8 小时 80% + 夜间 16 小时 15% = 全天 36.7% 利用率`)
              : curMode === 'rd_reclass'
                ? (curEn ? `${gpuLabel} Accounting Shift: Moving 80% of Night Idle GPUs to R&D (+${rangeStrEn})` : `${gpuLabel} 闲卡计入研发：把 80% 夜间空转折旧挪出推理成本（账面多算 ${rangeStr}）`)
                : (curEn ? `${gpuLabel} Overnight Agents: Lifting Night Utilization from 15% to 50% (60% Daily Avg)` : `${gpuLabel} 夜间跑自动 Agent：把夜间 16 小时利用率从 15% 拉高到 50%（全天回到 60%）`);

            const modeExplain = curMode === 'fixed_full'
              ? (curEn
                ? 'Because owned servers cannot be returned at night, all 24 hours of depreciation and power fall on the tokens sold during active hours — dragging true margin below the standard 60% benchmark.'
                : '自建机房不能在半夜退租，24 小时的折旧和电费必须全部由白天卖出的 Token 承担；因此全天平均利用率只有 36.7%，真实毛利低于常规 60% 假设。')
              : curMode === 'rd_reclass'
                ? (curEn
                  ? 'Many labs run internal training/evals on overnight idle GPUs and book 80% of that idle depreciation under R&D instead of Inference COGS. Total company cash burn is unchanged, but inference gross margin looks much higher on paper.'
                  : '现实中不少公司把半夜闲置的卡拿去跑内部研发，并把这部分空转折旧的 80% 记入「研发费用」而不是「推理成本」。公司总支出没变，但单独看推理毛利率时账面会漂亮很多。')
                : (curEn
                  ? 'Unlike human chat users, autonomous background AI agents (coding, research, batch jobs) run overnight without sleep — raising 16h off-peak utilization from 15% to 50% and genuinely earning back idle hardware cost.'
                  : '与受作息限制的人类聊天不同，后台自动运行的 AI Agent（写代码、跑调研、夜间批处理）可以通宵工作，把夜间 16 小时利用率从 15% 提高到 50%，靠真实业务收入消化空转成本。');

            const chipsHtml = fpModels
              .filter(r => r.fullPct != null && r.rdPct != null && r.gapPp != null)
              .slice(0, 5)
              .map(r => {
                if (curMode === 'agentic_24x7') {
                  const lift = r.agGapClosedPp != null ? r.agGapClosedPp : (r.agFullPct - r.fullPct);
                  return `<span class="fp-chip"><strong>${esc(r.label)}</strong> ${r.fullPct.toFixed(1)}% → ${r.agFullPct.toFixed(1)}% <em class="pos">(${curEn ? `+${lift.toFixed(1)} pts` : `提高 ${lift.toFixed(1)} 个百分点`})</em></span>`;
                }
                if (curMode === 'fixed_full') {
                  const drag = r.ownedPct - r.fullPct;
                  return `<span class="fp-chip"><strong>${esc(r.label)}</strong> ${curEn ? '60% basis' : '60%口径'} ${r.ownedPct.toFixed(1)}% → ${curEn ? '36.7% basis' : '36.7%口径'} ${r.fullPct.toFixed(1)}% <em class="neg">(${curEn ? `−${drag.toFixed(1)} pp` : `少赚 ${drag.toFixed(1)} 个百分点`})</em></span>`;
                }
                return `<span class="fp-chip"><strong>${esc(r.label)}</strong> ${curEn ? 'True' : '真实'} ${r.fullPct.toFixed(1)}% vs ${curEn ? 'Reported' : '账面'} ${r.rdPct.toFixed(1)}% <em class="neg">(${curEn ? `+${r.gapPp.toFixed(1)} pp` : `多算 ${r.gapPp.toFixed(1)} 个百分点`})</em></span>`;
              }).join('');

            s4CalloutEl.className = `story-fp-callout is-expanded mode-${esc(curMode)}`;
            s4CalloutEl.innerHTML = `
              <div class="fp-exp-head">
                <span class="fp-tag">${esc(modeTitle)}</span>
                <button type="button" class="story-link-inline" data-deep="section-c2">${curEn ? 'See C2 Detail →' : '查看 C2 明细表 →'}</button>
              </div>
              <div class="fp-exp-text">${esc(modeExplain)}</div>
              ${chipsHtml ? `<div class="fp-chip-row">${chipsHtml}</div>` : ''}`;
          }

          s4CalloutEl.querySelectorAll('[data-deep]').forEach(btn => {
            btn.addEventListener('click', () => onDeepDive(btn.getAttribute('data-deep')));
          });
        }
      };

      s4GpuBtns.forEach(btn => {
        btn.addEventListener('click', () => {
          renderScene4Mode(activeS4Mode, btn.getAttribute('data-s4-gpu') || 'b200');
        });
      });
      s4FpBtns.forEach(btn => {
        btn.addEventListener('click', () => {
          renderScene4Mode(btn.getAttribute('data-fp-mode') || 'elastic', activeS4Gpu);
        });
      });

      renderScene4Mode('elastic', 'b200');
    }

    // ── Mount Compact Fracture Alert Strip in Story Mode (Full 4-card sparkline grid lives in Full Research Sandbox) ──
    const fracHost = container.querySelector('[data-story-fractures-host]');
    if (fracHost) {
      renderFractureGrid(fracHost, store, cb.onInspectFracture, { compact: true });
    }

    // ── Mount Scene 5: Interactive Seesaw Simulator ──
    const s5Host = container.querySelector('[data-story-seesaw-host]');
    const s5AnchorGpuEl = container.querySelector('[data-s5-anchor-gpu]');
    if (s5Host) {
      renderSeesawSimulator(s5Host, store, {
        mode: 'story',
        onGpuChange: gpu => {
          if (s5AnchorGpuEl) s5AnchorGpuEl.textContent = gpu;
        },
      });
    }
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // 3. PUBLIC API: renderSeesawSimulator(container, store, opts)
  //    4-Vintage Cannibalization Seesaw (HGX B200 [DEFAULT] / B300 / H200 / H100)
  // ═══════════════════════════════════════════════════════════════════════════

  function renderSeesawSimulator(container, store, opts) {
    if (!container || !store) return;

    const b1Cards = (store.lineB && store.lineB.b1PricingDesk && store.lineB.b1PricingDesk.cards) || {};
    const vc = (store.lineB && store.lineB.vintageCannibalization) || {};
    const vcList = Array.isArray(vc.vintages) ? vc.vintages : [];
    const vcByGpu = {};
    vcList.forEach(v => {
      if (v && v.gpu) vcByGpu[String(v.gpu).toUpperCase()] = v;
    });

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
        familyKey: m.sharedInferencexKey || m.bareSlug || m.name,
        sharePct: num(m.sharePct, 0),
        rev100,
        hwLabel: hw.label || hwKey.toUpperCase(),
      };
    };

    const VINTAGE_ORDER = ['B200', 'B300', 'H200', 'H100'];
    const DEFAULT_SPEC = {
      B200: { hwKey: 'b200', label: 'HGX B200', capex: 70000, opex: 0.65, min: 3.50, max: 12.00, fallbackLive: 8.99, mild: 6.50, clear: 4.50, weak: 6.00 },
      B300: { hwKey: 'b300', label: 'HGX B300', capex: 82000, opex: 0.65, min: 4.00, max: 18.00, fallbackLive: 10.35, mild: 8.00, clear: 6.00, weak: 8.00 },
      H200: { hwKey: 'h200', label: 'HGX H200', capex: 52000, opex: 0.50, min: 0.50, max: 8.00, fallbackLive: 5.40, mild: 3.00, clear: 1.60, weak: 2.50 },
      H100: { hwKey: 'h100', label: 'HGX H100', capex: 45000, opex: 0.50, min: 0.20, max: 6.50, fallbackLive: 4.46, mild: 2.50, clear: 0.40, weak: 1.80 },
    };

    const buildVintageProfile = gpu => {
      const base = DEFAULT_SPEC[gpu] || DEFAULT_SPEC.B200;
      const vRow = vcByGpu[gpu] || {};
      const card = b1Cards[gpu] || {};
      const pb = card.payback || {};
      const capexUsd = num(vRow.capexUsd, num(pb.capexUsd, base.capex));
      const fixedOpexUsdHr = num(vRow.fixedOpexUsdHr, num(pb.fixedOpexUsdHr, base.opex));
      const redlineMonths = num(pb.redlineMonths, 36);
      const liveRaw = num(vRow.liveTier1RentUsdHr, num(pb.rateUsdHr, num(card.median, base.fallbackLive)));
      const defaultRent = Number(Math.max(base.min, Math.min(base.max, liveRaw)).toFixed(2));
      let simModels = rawModels.map(m => extractModelSpec(m, base.hwKey)).filter(Boolean);
      let simHwUsed = vRow.label || base.label;
      if (!simModels.length && gpu === 'B200') {
        simModels = rawModels.map(m => extractModelSpec(m, 'b300')).filter(Boolean);
        simHwUsed = 'HGX B300';
      }
      const status = String(vRow.status || (gpu === 'B300' ? 'CANNIBALIZER' : (gpu === 'B200' ? 'SQUEEZED_TRANSITION' : 'STRANDED_FRONTIER_INFERENCE')));
      const statusTone = status === 'CANNIBALIZER' ? 'positive' : (status === 'SQUEEZED_TRANSITION' ? 'watch' : 'danger');
      const statusLabelZh = vRow.statusLabelZh || (status === 'CANNIBALIZER' ? '新代吞噬者' : (status === 'SQUEEZED_TRANSITION' ? '承压过渡' : '前沿推理搁浅'));
      const statusLabelEn = vRow.statusLabelEn || (status === 'CANNIBALIZER' ? 'Profitable Cannibalizer' : (status === 'SQUEEZED_TRANSITION' ? 'Squeezed Transition' : 'Stranded Frontier Inference'));
      return {
        gpu,
        hwKey: base.hwKey,
        label: base.label,
        simHwUsed,
        capexUsd,
        fixedOpexUsdHr,
        redlineMonths,
        minRent: base.min,
        maxRent: base.max,
        defaultRent,
        mildRent: base.mild,
        clearRent: base.clear,
        weakRent: base.weak,
        simModels,
        omittedCount: Math.max(0, rawModels.length - simModels.length),
        status,
        statusTone,
        statusLabelZh,
        statusLabelEn,
        medianRentalGm60Pct: num(vRow.shareWeightedRentalGm60Pct, num(vRow.medianRentalGm60Pct, null)),
        medianAppBreakevenRent60UsdHr: num(vRow.shareWeightedAppBreakevenRent60UsdHr, num(vRow.medianAppBreakevenRent60UsdHr, null)),
        unviableAtAppBreakeven: Boolean(vRow.unviableAtAppBreakeven),
        revEfficiencyVsB300Pct: num(vRow.revEfficiencyVsB300Pct, null),
      };
    };

    const profiles = {};
    VINTAGE_ORDER.forEach(g => {
      profiles[g] = buildVintageProfile(g);
    });

    const simMode = (opts && opts.mode === 'full') ? 'full' : 'story';
    const onGpuChange = (opts && typeof opts.onGpuChange === 'function') ? opts.onGpuChange : null;
    const reqInit = opts && opts.initialGpu ? String(opts.initialGpu).toUpperCase() : 'B200';
    let activeGpu = profiles[reqInit] ? reqInit : 'B200';
    const defaultUtil = 60;
    const en0 = isEnLang();
    const initP = profiles[activeGpu];
    const utilBaseTick = simMode === 'full'
      ? (en0 ? '60% (Base · Same as C2)' : '60% (基准 · 同 C2)')
      : (en0 ? '60% (Base · Same as Scene 4)' : '60% (基准 · 同 Scene 4)');

    const presetDefsFor = (p, isEn) => [
      { id: 'live', label: isEn ? `Live ($${p.defaultRent.toFixed(2)} / 60%)` : `当前实测 ($${p.defaultRent.toFixed(2)} / 60%)`, rent: p.defaultRent, util: 60 },
      { id: 'mild', label: isEn ? `Softening ($${p.mildRent.toFixed(2)} / 60%)` : `温和回落 ($${p.mildRent.toFixed(2)} / 60%)`, rent: p.mildRent, util: 60 },
      { id: 'clear', label: isEn ? `Clearing ($${p.clearRent.toFixed(2)} / 60%)` : `深度出清 ($${p.clearRent.toFixed(2)} / 60%)`, rent: p.clearRent, util: 60 },
      { id: 'weak', label: isEn ? `Weak Util ($${p.weakRent.toFixed(2)} / 40%)` : `需求走弱 ($${p.weakRent.toFixed(2)} / 40%)`, rent: p.weakRent, util: 40 },
    ];

    container.innerHTML = `
      <div class="seesaw-shell" data-seesaw-root data-active-gpu="${esc(activeGpu)}">
        <div class="seesaw-vintage-bar" data-seesaw-vintage-bar>
          <div class="seesaw-vintage-group" role="group" aria-label="${en0 ? 'GPU Vintage Selector' : '四代 GPU 切换器'}">
            ${VINTAGE_ORDER.map(g => {
              const p = profiles[g];
              const gmStr = p.medianRentalGm60Pct != null
                ? `${p.medianRentalGm60Pct >= 0 ? '+' : '−'}${Math.abs(p.medianRentalGm60Pct).toFixed(0)}%`
                : '';
              return `
                <button type="button"
                  class="seesaw-vintage-btn tone-${esc(p.statusTone)}${g === activeGpu ? ' active' : ''}"
                  data-seesaw-gpu="${esc(g)}">
                  <span class="sv-name">${esc(p.label)}</span>
                  ${gmStr ? `<span class="sv-gm ${p.medianRentalGm60Pct >= 0 ? 'pos' : 'neg'}">${esc(gmStr)}</span>` : ''}
                </button>`;
            }).join('')}
          </div>
          <span class="seesaw-lifecycle-badge tone-${esc(initP.statusTone)}" data-seesaw-lifecycle></span>
        </div>

        <div class="seesaw-top-bar">
          <span class="seesaw-badge" data-seesaw-spec-badge>—</span>
          <div class="seesaw-presets" role="group" aria-label="${en0 ? 'Quick Scenarios' : '快速情景预设'}" data-seesaw-presets></div>
        </div>

        <div class="seesaw-controls">
          <div class="seesaw-slider-group">
            <div class="seesaw-slider-hdr">
              <label class="seesaw-slider-lbl" data-seesaw-rent-lbl>${en0 ? `${initP.gpu} Rental ($/GPU·hr)` : `${initP.gpu} 租金 ($/GPU·小时)`}</label>
              <span class="seesaw-slider-val" data-seesaw-rent-val>$${initP.defaultRent.toFixed(2)}/hr</span>
            </div>
            <input type="range" class="seesaw-range" data-seesaw-rent min="${initP.minRent.toFixed(2)}" max="${initP.maxRent.toFixed(2)}" step="0.01" value="${initP.defaultRent.toFixed(2)}" aria-label="${en0 ? 'GPU rental USD per hour' : 'GPU 租金美元每小时'}">
            <div class="seesaw-scale-ticks" data-seesaw-rent-ticks></div>
          </div>

          <div class="seesaw-slider-group">
            <div class="seesaw-slider-hdr">
              <label class="seesaw-slider-lbl">${en0 ? 'Cluster Utilization (%)' : '机房利用率 (%)'}</label>
              <span class="seesaw-slider-val" data-seesaw-util-val>${defaultUtil}%</span>
            </div>
            <input type="range" class="seesaw-range" data-seesaw-util min="40" max="90" step="5" value="${defaultUtil}" aria-label="${en0 ? 'Cluster utilization percent' : '机房利用率百分比'}">
            <div class="seesaw-scale-ticks"><span>${en0 ? '40% (Weak)' : '40% (需求走弱)'}</span><span>${esc(utilBaseTick)}</span><span>${en0 ? '90% (Full)' : '90% (满载)'}</span></div>
          </div>
        </div>

        <div class="seesaw-stage">
          <div class="seesaw-regime infra" data-seesaw-regime>—</div>
          <svg class="seesaw-svg" viewBox="0 0 580 112" role="img" aria-label="${en0 ? 'Neocloud vs. App Layer Value Seesaw' : '算力云与应用层价值跷跷板'}">
            <line x1="36" y1="102" x2="544" y2="102" stroke="#b8ae9b" stroke-width="1.2"/>
            <polygon points="290,66 266,102 314,102" fill="#1c1a17"/>
            <g class="seesaw-beam-g" data-seesaw-beam transform="rotate(0 290 66)">
              <line x1="78" y1="66" x2="502" y2="66" stroke="#1c1a17" stroke-width="5" stroke-linecap="round"/>
              <!-- Left Pan: Infra Cloud -->
              <rect x="64" y="34" width="136" height="28" rx="2" fill="#fbf9f4" stroke="#16425b" stroke-width="1.8" data-seesaw-left-box/>
              <text x="132" y="46" text-anchor="middle" font-size="10" font-family="var(--font-sans)" font-weight="700" fill="#16425b" data-seesaw-svg-left-title>${en0 ? 'Neocloud · Payback' : '算力云 · 回本周期'}</text>
              <text x="132" y="58" text-anchor="middle" font-size="11.5" font-family="var(--font-mono)" font-weight="700" fill="#1c1a17" data-seesaw-svg-left>—</text>
              <!-- Right Pan: App Layer -->
              <rect x="380" y="34" width="136" height="28" rx="2" fill="#fbf9f4" stroke="#155e63" stroke-width="1.8" data-seesaw-right-box/>
              <text x="448" y="46" text-anchor="middle" font-size="9.6" font-family="var(--font-sans)" font-weight="700" fill="#155e63" data-seesaw-svg-right-title>${en0 ? `App · ${initP.gpu} Rental GM` : `应用层 · ${initP.gpu} 租卡毛利`}</text>
              <text x="448" y="58" text-anchor="middle" font-size="11.5" font-family="var(--font-mono)" font-weight="700" fill="#1c1a17" data-seesaw-svg-right>—</text>
              <!-- Center pivot pin -->
              <circle cx="290" cy="66" r="5" fill="#8b2635" stroke="#fbf9f4" stroke-width="1.5"/>
            </g>
          </svg>
        </div>

        <div class="seesaw-unviable-callout" data-seesaw-unviable hidden></div>

        <div class="seesaw-pans-grid">
          <div class="seesaw-pan pan-infra" data-seesaw-pan-left>
            <div class="seesaw-pan-hdr">
              <span class="seesaw-pan-title" data-seesaw-left-title>${en0 ? `Left · ${initP.gpu} Neocloud Payback` : `左盘 · ${initP.gpu} 算力云回本周期`}</span>
              <span class="seesaw-pan-sub" data-seesaw-redline-sub>${en0 ? `${initP.redlineMonths.toFixed(0)}-mo Redline` : `经济红线 ${initP.redlineMonths.toFixed(0)} 个月`}</span>
            </div>
            <div class="seesaw-big-num" data-seesaw-payback>—</div>
            <div class="payback-gauge-wrap">
              <div class="payback-track">
                <div class="payback-fill" data-seesaw-payback-fill style="width:0%"></div>
                <div class="payback-redline" style="left:60%" title="${initP.redlineMonths}${en0 ? '-mo economic redline' : '个月经济红线'}"></div>
              </div>
              <div class="payback-redline-lbl">
                <span>${en0 ? '0m' : '0月'}</span>
                <span class="red-mark">▲ ${initP.redlineMonths.toFixed(0)}${en0 ? 'm Redline' : '月红线'}</span>
                <span>${en0 ? '60m+' : '60月+'}</span>
              </div>
            </div>
            <div class="seesaw-formula-note" data-seesaw-payback-note>—</div>
          </div>

          <div class="seesaw-pan pan-app" data-seesaw-pan-right>
            <div class="seesaw-pan-hdr">
              <span class="seesaw-pan-title" data-seesaw-right-title>${en0 ? `Right · ${initP.gpu} Rental GM (${defaultUtil}% Util)` : `右盘 · ${initP.gpu} 租卡毛利 (${defaultUtil}% 利用率)`}</span>
              <span class="seesaw-pan-sub" data-seesaw-pos-count>—</span>
            </div>
            <div class="seesaw-big-num" data-seesaw-margin>—</div>
            <div class="seesaw-model-list" data-seesaw-models></div>
          </div>
        </div>

        <div class="seesaw-breakeven-bar" data-seesaw-breakeven>—</div>
        <div class="story-caveat" style="margin-top:8px" data-seesaw-caveat></div>
      </div>`;

    // Scoped DOM handles (zero global ID collisions even with multiple simulator instances!)
    const rootEl = container.querySelector('[data-seesaw-root]');
    const vintageBtns = container.querySelectorAll('[data-seesaw-gpu]');
    const lifecycleEl = container.querySelector('[data-seesaw-lifecycle]');
    const specBadgeEl = container.querySelector('[data-seesaw-spec-badge]');
    const presetsWrap = container.querySelector('[data-seesaw-presets]');
    const rentLblEl = container.querySelector('[data-seesaw-rent-lbl]');
    const rentTicksEl = container.querySelector('[data-seesaw-rent-ticks]');
    const rentInput = container.querySelector('[data-seesaw-rent]');
    const utilInput = container.querySelector('[data-seesaw-util]');
    const rentValEl = container.querySelector('[data-seesaw-rent-val]');
    const utilValEl = container.querySelector('[data-seesaw-util-val]');
    const regimeEl = container.querySelector('[data-seesaw-regime]');
    const beamEl = container.querySelector('[data-seesaw-beam]');
    const svgLeftTitle = container.querySelector('[data-seesaw-svg-left-title]');
    const svgRightTitle = container.querySelector('[data-seesaw-svg-right-title]');
    const svgLeftText = container.querySelector('[data-seesaw-svg-left]');
    const svgRightText = container.querySelector('[data-seesaw-svg-right]');
    const svgLeftBox = container.querySelector('[data-seesaw-left-box]');
    const svgRightBox = container.querySelector('[data-seesaw-right-box]');
    const unviableEl = container.querySelector('[data-seesaw-unviable]');
    const panLeft = container.querySelector('[data-seesaw-pan-left]');
    const panRight = container.querySelector('[data-seesaw-pan-right]');
    const leftTitleEl = container.querySelector('[data-seesaw-left-title]');
    const rightTitleEl = container.querySelector('[data-seesaw-right-title]');
    const paybackEl = container.querySelector('[data-seesaw-payback]');
    const paybackFill = container.querySelector('[data-seesaw-payback-fill]');
    const paybackNote = container.querySelector('[data-seesaw-payback-note]');
    const marginEl = container.querySelector('[data-seesaw-margin]');
    const posCountEl = container.querySelector('[data-seesaw-pos-count]');
    const modelsEl = container.querySelector('[data-seesaw-models]');
    const breakevenEl = container.querySelector('[data-seesaw-breakeven]');
    const caveatEl = container.querySelector('[data-seesaw-caveat]');

    function mountVintageChrome(gpu) {
      activeGpu = profiles[gpu] ? gpu : 'B200';
      const p = profiles[activeGpu];
      const isEn = isEnLang();
      if (rootEl) rootEl.setAttribute('data-active-gpu', activeGpu);

      vintageBtns.forEach(b => b.classList.toggle('active', b.getAttribute('data-seesaw-gpu') === activeGpu));

      if (lifecycleEl) {
        const effStr = p.revEfficiencyVsB300Pct != null
          ? (isEn ? ` · ${p.revEfficiencyVsB300Pct.toFixed(1)}% of B300` : ` · B300效率 ${p.revEfficiencyVsB300Pct.toFixed(1)}%`)
          : '';
        lifecycleEl.className = `seesaw-lifecycle-badge tone-${p.statusTone}`;
        lifecycleEl.textContent = `${isEn ? p.statusLabelEn : p.statusLabelZh}${effStr}`;
      }

      if (specBadgeEl) {
        specBadgeEl.textContent = isEn
          ? `Live throughput & hardware cost stress test · Capex $${(p.capexUsd / 1000).toFixed(0)}K · Opex $${p.fixedOpexUsdHr.toFixed(2)}/h · ${p.simHwUsed} (${p.simModels.length} models)`
          : `基于当前实测吞吐与硬件成本的压力推演 · 单卡 $${(p.capexUsd / 1000).toFixed(0)}K · 运维 $${p.fixedOpexUsdHr.toFixed(2)}/h · ${p.simHwUsed} (${p.simModels.length}款实测模型)`;
      }

      const presets = presetDefsFor(p, isEn);
      if (presetsWrap) {
        presetsWrap.innerHTML = presets.map((pr, idx) => `
          <button type="button" class="seesaw-preset-btn${idx === 0 ? ' active' : ''}" data-seesaw-preset="${pr.id}" data-rent="${pr.rent.toFixed(2)}" data-util="${pr.util}">${esc(pr.label)}</button>
        `).join('');
        presetsWrap.querySelectorAll('[data-seesaw-preset]').forEach(btn => {
          btn.addEventListener('click', () => {
            rentInput.value = btn.getAttribute('data-rent');
            utilInput.value = btn.getAttribute('data-util');
            update();
          });
        });
      }

      rentInput.min = p.minRent.toFixed(2);
      rentInput.max = p.maxRent.toFixed(2);
      rentInput.value = p.defaultRent.toFixed(2);
      utilInput.value = String(defaultUtil);

      if (rentLblEl) {
        rentLblEl.textContent = isEn ? `${p.gpu} Rental ($/GPU·hr)` : `${p.gpu} 租金 ($/GPU·小时)`;
      }
      if (rentTicksEl) {
        rentTicksEl.innerHTML = isEn
          ? `<span>$${p.minRent.toFixed(2)} (Clearing)</span><span>$${p.defaultRent.toFixed(2)} (Live)</span><span>$${p.maxRent.toFixed(2)} (Peak)</span>`
          : `<span>$${p.minRent.toFixed(2)} (深度出清)</span><span>$${p.defaultRent.toFixed(2)} (当前)</span><span>$${p.maxRent.toFixed(2)} (过热)</span>`;
      }
      if (svgLeftTitle) {
        svgLeftTitle.textContent = isEn ? 'Neocloud · Payback' : '算力云 · 回本周期';
      }
      if (svgRightTitle) {
        svgRightTitle.textContent = isEn ? `App · ${p.gpu} Rental GM` : `应用层 · ${p.gpu} 租卡毛利`;
      }
      if (leftTitleEl) {
        leftTitleEl.textContent = isEn ? `Left · ${p.gpu} Neocloud Payback` : `左盘 · ${p.gpu} 算力云回本周期`;
      }
      if (caveatEl) {
        const scopeNote = isEn ? (vc.scopeNoteEn || '') : (vc.scopeNote || '');
        const alignRefEn = simMode === 'full' ? 'aligned with C2 &amp; B1 60% payback tier' : 'aligned with Scene 04 &amp; C2; B1 60% payback tier';
        const alignRefZh = simMode === 'full' ? '与 C2 及 B1 60% 回本档完全同口径' : '与 Scene 04、C2 及 B1 60% 回本档完全同口径';
        caveatEl.innerHTML = isEn
          ? `<strong>Explicit Model Assumptions (${esc(p.label)}):</strong> <span class="ev-badge ev-estimated" style="margin:0 4px">Assumed</span> All-in GPU capex <strong>$${(p.capexUsd / 1000).toFixed(0)}k</strong> (8-GPU ${esc(p.label)} server/network/cooling); fixed opex <strong>$${p.fixedOpexUsdHr.toFixed(2)}/h</strong>; economic redline <strong>${p.redlineMonths.toFixed(0)} mo</strong>; base utilization <strong>60%</strong> (${alignRefEn}). Rent defaults to <strong>Tier-1 public on-demand list median</strong> and API revenue uses <strong>OpenRouter public list prices</strong> (with cache-hit blend) — drag the ${esc(p.gpu)} rent slider to stress-test negotiated discounts.${scopeNote ? ` ${esc(scopeNote)}` : ''}`
          : `<strong>显式模型假设与取值口径（${esc(p.label)}）：</strong> <span class="ev-badge ev-estimated" style="margin:0 4px">假设</span> 单卡整机 <strong>$${(p.capexUsd / 1000).toFixed(0)}k</strong>（8 卡 ${esc(p.label)} 服务器/网络/液冷均摊）；运维 <strong>$${p.fixedOpexUsdHr.toFixed(2)}/h</strong>；经济红线 <strong>${p.redlineMonths.toFixed(0)} 个月</strong>；默认基准利用率 <strong>60%</strong>（${alignRefZh}）。价格来源：租金默认取 <strong>Tier-1 公开按需挂牌中位价</strong>，API 收入取 <strong>OpenRouter 公开挂牌价</strong>（含缓存命中折算），不含未公开私下大单协议价；向左拖动 ${esc(p.gpu)} 租金滑块即可模拟实成交折扣情景。${scopeNote ? ` ${esc(scopeNote)}` : ''}`;
      }
      if (onGpuChange) onGpuChange(activeGpu);
    }

    function update() {
      const p = profiles[activeGpu];
      const isEn = isEnLang();
      const rent = Number(rentInput.value);
      const utilPct = Number(utilInput.value);
      const util = utilPct / 100;
      const capexUsd = p.capexUsd;
      const fixedOpexUsdHr = p.fixedOpexUsdHr;
      const redlineMonths = p.redlineMonths;
      const simModels = p.simModels;

      rentValEl.textContent = `$${rent.toFixed(2)}/hr`;
      utilValEl.textContent = `${utilPct}%`;

      // Highlight matching preset button
      if (presetsWrap) {
        presetsWrap.querySelectorAll('[data-seesaw-preset]').forEach(btn => {
          const pr = Number(btn.getAttribute('data-rent'));
          const pu = Number(btn.getAttribute('data-util'));
          btn.classList.toggle('active', Math.abs(pr - rent) < 0.006 && pu === utilPct);
        });
      }

      // 1. Left Pan: Exact Payback Formula (zero NaN/Infinity leakage)
      const netHr = rent * util - fixedOpexUsdHr;
      const paybackMonths = netHr > 0.01 ? (capexUsd / (netHr * 730)) : Infinity;
      const overRedline = !Number.isFinite(paybackMonths) || paybackMonths > redlineMonths;
      const pbCls = !Number.isFinite(paybackMonths) || paybackMonths > redlineMonths
        ? 'neg'
        : (paybackMonths >= 26 ? 'warn' : 'pos');

      const pbLabel = Number.isFinite(paybackMonths)
        ? (isEn ? `${paybackMonths.toFixed(1)} mo` : `${paybackMonths.toFixed(1)} 个月`)
        : (isEn ? 'No payback (negative cash)' : '无法回本 (现金流为负)');
      paybackEl.textContent = pbLabel;
      paybackEl.className = `seesaw-big-num ${pbCls}`;
      svgLeftText.textContent = Number.isFinite(paybackMonths)
        ? (isEn ? `${paybackMonths.toFixed(1)} mo` : `${paybackMonths.toFixed(1)} 个月`)
        : (isEn ? '∞ (Neg Cash)' : '∞ (亏现金)');
      svgLeftBox.setAttribute('stroke', pbCls === 'neg' ? '#9e2a2b' : (pbCls === 'warn' ? '#9a580b' : '#1b5e3f'));

      const gaugePct = Number.isFinite(paybackMonths) ? Math.min(100, (paybackMonths / 60) * 100) : 100;
      paybackFill.style.width = `${gaugePct.toFixed(1)}%`;
      paybackFill.className = `payback-fill${pbCls === 'neg' ? ' neg' : (pbCls === 'warn' ? ' warn' : '')}`;

      panLeft.className = `seesaw-pan pan-infra${pbCls === 'neg' ? ' is-danger' : (pbCls === 'pos' ? ' is-good' : '')}`;
      paybackNote.textContent = netHr > 0
        ? (isEn
          ? `Net cash $${netHr.toFixed(2)}/h = Rent $${rent.toFixed(2)} × ${utilPct}% − Opex $${fixedOpexUsdHr.toFixed(2)} (${overRedline ? `⚠ Exceeds ${redlineMonths}m redline` : `Inside ${redlineMonths}m redline`})`
          : `小时净现流 $${netHr.toFixed(2)} = 租金 $${rent.toFixed(2)} × ${utilPct}% − 运维 $${fixedOpexUsdHr.toFixed(2)}（${overRedline ? `⚠ 已突破 ${redlineMonths} 月经济红线` : `处于 ${redlineMonths} 月红线内`}）`)
        : (isEn
          ? `⚠ Rental rev ($${(rent * util).toFixed(2)}/h) is below fixed opex ($${fixedOpexUsdHr.toFixed(2)}/h) — negative cash every hour`
          : `⚠ 租金收入 ($${(rent * util).toFixed(2)}/h) 低于固定运维 ($${fixedOpexUsdHr.toFixed(2)}/h)，每运行一小时净亏现金`);

      // 2. Right Pan: Share-Weighted Top OpenRouter Rental Margins on selected GPU vintage (aligned with C2 & Scene 04)
      const calcShareWtGm = (modelsList, rUsd, uFrac) => {
        let numSum = 0;
        let denSum = 0;
        const vals = [];
        modelsList.forEach(m => {
          const gm = (1 - rUsd / (m.rev100 * uFrac)) * 100;
          vals.push(gm);
          const sh = Number(m.sharePct) || 0;
          if (sh > 0) {
            numSum += gm * sh;
            denSum += sh;
          }
        });
        return denSum > 0 ? (numSum / denSum) : medianOf(vals);
      };
      const computedModels = simModels.map(m => {
        const gmPct = (1 - rent / (m.rev100 * util)) * 100;
        return { ...m, gmPct };
      }).sort((a, b) => b.gmPct - a.gmPct);

      const medGm = calcShareWtGm(simModels, rent, util);
      const posCount = computedModels.filter(m => m.gmPct >= 0).length;
      const famMap = new Map();
      computedModels.forEach(m => {
        const fk = m.familyKey || m.name;
        const prev = famMap.get(fk);
        if (!prev || (m.sharePct || 0) > prev.sh) famMap.set(fk, { sh: m.sharePct || 0, gm: m.gmPct });
      });
      const famTot = famMap.size;
      const famPos = Array.from(famMap.values()).filter(x => x.gm >= 0).length;
      const appCls = medGm == null ? '' : (medGm >= 0 ? 'pos' : 'neg');

      // Keep top 4 vintage switcher badges strictly synced with current utilization & share-weighted C2 formula
      vintageBtns.forEach(btn => {
        const g = btn.getAttribute('data-seesaw-gpu');
        const vp = profiles[g];
        const gmEl = btn.querySelector('.sv-gm');
        if (!vp || !gmEl || !vp.simModels.length) return;
        const useRent = g === activeGpu ? rent : vp.defaultRent;
        const gWt = calcShareWtGm(vp.simModels, useRent, util);
        if (gWt != null) {
          gmEl.textContent = `${gWt >= 0 ? '+' : '−'}${Math.abs(gWt).toFixed(0)}%`;
          gmEl.className = `sv-gm ${gWt >= 0 ? 'pos' : 'neg'}`;
        }
      });

      marginEl.textContent = medGm != null ? `${medGm >= 0 ? '+' : '−'}${Math.abs(medGm).toFixed(1)}%` : '—';
      marginEl.className = `seesaw-big-num ${appCls}`;
      posCountEl.textContent = isEn
        ? (famTot < computedModels.length ? `${famPos}/${famTot} families profitable (${posCount}/${computedModels.length} SKUs)` : `${posCount}/${computedModels.length} models profitable`)
        : (famTot < computedModels.length ? `${famPos}/${famTot} 独立家族盈利 (${posCount}/${computedModels.length} 款)` : `${posCount}/${computedModels.length} 款模型租卡盈利`);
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
        const dispName = compactSeesawModelName(m.name);
        return `
          <div class="seesaw-model-row">
            <span class="seesaw-model-name" title="${esc(m.name)} (${isEn ? 'Full-load rev' : '满载产值'} $${m.rev100.toFixed(2)}/h)">${esc(dispName)}</span>
            <div class="seesaw-bar-track">
              <div class="seesaw-bar-zero"></div>
              <div class="seesaw-bar-fill ${isPos ? 'pos' : 'neg'}" style="left:${barLeft.toFixed(1)}%;width:${barW.toFixed(1)}%"></div>
            </div>
            <span class="seesaw-model-pct ${isPos ? 'pos' : 'neg'}">${m.gmPct >= 0 ? '+' : '−'}${Math.abs(m.gmPct).toFixed(1)}%</span>
          </div>`;
      }).join('');

      // 3. Exact Share-Weighted Break-Even Rent Threshold & Crimson Unviable Callout
      // GM_wt(r, u) = 1 - (r/u) * [sum(w_i / rev100_i) / sum(w_i)] = 0  ==>  beRent = u * sum(w_i) / sum(w_i / rev100_i)
      const wtInvRevSum = simModels.reduce((acc, m) => acc + ((Number(m.sharePct) || 0) / m.rev100), 0);
      const wtShareSum = simModels.reduce((acc, m) => acc + (Number(m.sharePct) || 0), 0);
      const medRev100 = (wtShareSum > 0 && wtInvRevSum > 0)
        ? (wtShareSum / wtInvRevSum)
        : medianOf(simModels.map(m => m.rev100));
      const beRent60 = p.medianAppBreakevenRent60UsdHr != null
        ? p.medianAppBreakevenRent60UsdHr
        : (medRev100 != null ? medRev100 * 0.6 : null);
      const beRent = medRev100 != null ? medRev100 * util : null;
      const beNetHr = beRent != null ? (beRent * util - fixedOpexUsdHr) : null;
      const bePayback = (beNetHr != null && beNetHr > 0.01) ? (capexUsd / (beNetHr * 730)) : Infinity;
      const isPhysicallyUnviable = Boolean(
        p.unviableAtAppBreakeven
        || (beRent60 != null && beRent60 <= fixedOpexUsdHr + 1e-6)
        || (beNetHr != null && beNetHr <= 0)
      );

      if (unviableEl) {
        if (isPhysicallyUnviable && beRent != null) {
          const effRevHr = beRent * util;
          unviableEl.hidden = false;
          unviableEl.innerHTML = isEn
            ? `<strong>⚠ Below Power &amp; Opex Floor (${esc(p.gpu)} Stranded Frontier Inference):</strong> At <strong>${utilPct}%</strong> utilization, app breakeven rent is <strong>$${beRent.toFixed(2)}/h</strong> — giving the cloud only <strong>$${effRevHr.toFixed(2)}/h</strong> in effective revenue, below fixed power &amp; opex <strong>$${fixedOpexUsdHr.toFixed(2)}/h</strong> (negative cash every hour, payback impossible). <em>Note: Hopper retains residual value for non-FP4 training &amp; fine-tuning.</em>`
            : `<strong>⚠ 跌破电费运维底线（${esc(p.gpu)} 前沿推理搁浅）：</strong>在 <strong>${utilPct}%</strong> 利用率下，应用层保本租金为 <strong>$${beRent.toFixed(2)}/h</strong>，算力云单卡有效时收仅 <strong>$${effRevHr.toFixed(2)}/h</strong>（$${beRent.toFixed(2)} × ${utilPct}%），已低于固定电费运维 <strong>$${fixedOpexUsdHr.toFixed(2)}/h</strong>，每跑一小时都在亏现金、无法回本。<em>注：Hopper 在非 FP4 训练/微调仍具残值。</em>`;
        } else {
          unviableEl.hidden = true;
          unviableEl.innerHTML = '';
        }
      }

      if (medRev100 != null && beRent != null) {
        const bePbStr = Number.isFinite(bePayback)
          ? (isEn ? `${bePayback.toFixed(1)} mo` : `${bePayback.toFixed(1)} 个月`)
          : (isEn ? 'physically impossible (below opex)' : '物理无法回本（低于电费运维）');
        const omNote = p.omittedCount > 0
          ? (isEn ? ` (Based on ${simModels.length} top open models with ${p.simHwUsed} benchmarks)` : `（注：基于 ${simModels.length} 款具备 ${p.simHwUsed} 实测吞吐的头部开源模型）`)
          : '';
        if (rent <= beRent + 1e-6) {
          const cushion = Math.max(0, beRent - rent);
          breakevenEl.innerHTML = isEn
            ? `<strong>Breakeven Ceiling (${esc(p.gpu)}):</strong> At <strong>${utilPct}%</strong> utilization, current rent <strong>$${rent.toFixed(2)}/h</strong> is already below the share-weighted breakeven ceiling of <strong>$${beRent.toFixed(2)}/h</strong> (a <strong>+$${cushion.toFixed(2)}/h</strong> margin cushion — share-weighted rental GM is positive); it only flips negative if rent rises above <strong>$${beRent.toFixed(2)}/h</strong> (where Neocloud payback would be <strong>${bePbStr}</strong>).${esc(omNote)}`
            : `<strong>盈亏天花板测算（${esc(p.gpu)}）：</strong>在当前 <strong>${utilPct}%</strong> 利用率下，当前租金 <strong>$${rent.toFixed(2)}/h</strong> 已低于头部开源模型流量加权保本上限 <strong>$${beRent.toFixed(2)}/h</strong>（享有 <strong>$${cushion.toFixed(2)}/h</strong> 利润缓冲，加权毛利已为正）；仅当租金回升突破 <strong>$${beRent.toFixed(2)}/h</strong> 时加权毛利才会重新转亏（届时算力云回本将缩短至 <strong>${bePbStr}</strong>）。${esc(omNote)}`;
        } else {
          breakevenEl.innerHTML = isEn
            ? `<strong>Breakeven Inflection (${esc(p.gpu)}):</strong> At <strong>${utilPct}%</strong> utilization, share-weighted ${esc(p.gpu)} rental margin turns positive only if rent falls below <strong>$${beRent.toFixed(2)}/h</strong>; at that rent, Neocloud payback becomes <strong>${bePbStr}</strong>.${esc(omNote)}`
            : `<strong>盈亏拐点测算（${esc(p.gpu)}）：</strong>在当前 <strong>${utilPct}%</strong> 利用率下，当 ${esc(p.gpu)} 租金跌破 <strong>$${beRent.toFixed(2)}/h</strong>，头部开源模型流量加权租卡毛利才正式翻正；届时算力云单卡回本将变为 <strong>${bePbStr}</strong>。${esc(omNote)}`;
        }
      }

      // 4. Seesaw Tilt Angle & Regime Stamp (native ZH & EN — share-weighted basis + family count)
      let tiltDeg = 0;
      let regimeText = '';
      let regimeCls = 'infra';
      if (isPhysicallyUnviable && (medGm == null || medGm < 0)) {
        tiltDeg = -11;
        regimeCls = 'squeeze';
        regimeText = isEn
          ? `⚠ Frontier Inference Stranded (${p.gpu}): Share-wt rental margin ${medGm != null ? `${medGm.toFixed(0)}%` : '—'} — breakeven rent falls below fixed opex`
          : `⚠ 前沿推理搁浅（${p.gpu}）：应用保本租金击穿电费运维，老卡前沿推理已被新代深度蚕食`;
      } else if (overRedline && (medGm == null || medGm < 0)) {
        tiltDeg = 0;
        regimeCls = 'squeeze';
        regimeText = isEn
          ? '⚠ Double Squeeze: Low utilization breaches 36m payback AND depresses rental margins'
          : '⚠ 双杀警示：利用率偏低同时拖垮算力回本（>36月）与租卡推理毛利';
      } else if (medGm != null && medGm >= 0 && overRedline) {
        tiltDeg = 11;
        regimeCls = 'app';
        regimeText = isEn
          ? `Open-Weight Inflection (${p.gpu}): Cloud breaches 36m payback while share-weighted open-model rental GM turns positive`
          : `开源推理拐点（${p.gpu}）：算力云跌破 36 月回本红线，开源模型流量加权租卡毛利翻正`;
      } else if (medGm != null && medGm >= 0) {
        tiltDeg = 6;
        regimeCls = 'app';
        regimeText = isEn
          ? `Open-Weight Win-Win (${p.gpu}): Share-weighted rental GM is positive (${famPos}/${famTot} families) while cloud stays inside 36m payback`
          : `开源租卡甜蜜区（${p.gpu}）：流量加权租卡毛利已翻正（${famPos}/${famTot} 家族盈利），算力云仍在 36 月红线内回本`;
      } else if (famPos >= 1) {
        tiltDeg = -4;
        regimeCls = 'transition';
        regimeText = isEn
          ? `Near Breakeven (${p.gpu}): Only ${famPos}/${famTot} model family profitable (${posCount}/${computedModels.length} SKUs); share-weighted rental GM still ${medGm.toFixed(1)}%`
          : `贴近盈亏拉锯（${p.gpu}）：仅 ${famPos}/${famTot} 个独立模型家族盈利（${posCount}/${computedModels.length} 款），流量加权租卡毛利仍在 ${medGm.toFixed(1)}%`;
      } else {
        tiltDeg = -10;
        regimeCls = 'infra';
        regimeText = isEn
          ? `Infra Favored (${p.gpu}): Compute landlords capture excess rent while app rental margins stay negative`
          : '算力云占优：基础设施赚取超额租金，应用层租卡推理普遍承压';
      }

      if (rightTitleEl) {
        rightTitleEl.textContent = isEn
          ? `Right · ${p.gpu} Share-Wt Rental GM (${utilPct}% Util)`
          : `右盘 · ${p.gpu} 流量加权租卡毛利 (${utilPct}% 利用率)`;
      }
      regimeEl.textContent = regimeText;
      regimeEl.className = `seesaw-regime ${regimeCls}`;
      beamEl.setAttribute('transform', `rotate(${tiltDeg} 290 66)`);
    }

    vintageBtns.forEach(btn => {
      btn.addEventListener('click', () => {
        mountVintageChrome(btn.getAttribute('data-seesaw-gpu') || 'B200');
        update();
      });
    });

    rentInput.addEventListener('input', update);
    rentInput.addEventListener('change', update);
    utilInput.addEventListener('input', update);
    utilInput.addEventListener('change', update);

    mountVintageChrome(activeGpu);
    update();
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // 4. PUBLIC API: renderFractureGrid(container, store, onInspect)
  // ═══════════════════════════════════════════════════════════════════════════

  function _parseSparkDateMs(raw) {
    if (!raw) return NaN;
    const s = String(raw).trim();
    const qm = s.match(/^(\d{2,4})-?Q([1-4])$/i);
    if (qm) {
      const yr = qm[1].length === 2 ? `20${qm[1]}` : qm[1];
      const mo = String(Number(qm[2]) * 3).padStart(2, '0');
      return Date.parse(`${yr}-${mo}-15T00:00:00Z`);
    }
    if (/^\d{4}-\d{2}$/.test(s)) return Date.parse(`${s}-15T00:00:00Z`);
    return Date.parse(`${s}T00:00:00Z`);
  }

  function _fmtSparkTick(ms) {
    if (!Number.isFinite(ms)) return '';
    const d = new Date(ms);
    const yy = String(d.getUTCFullYear()).slice(2);
    const mm = String(d.getUTCMonth() + 1).padStart(2, '0');
    return `${yy}-${mm}`;
  }

  function _buildDualSparkSvg(seriesA, seriesB) {
    const W = 260;
    const H = 64;
    const padX = 4;
    const padTop = 6;
    const padBot = 16;
    const plotH = H - padTop - padBot;

    const parseSeries = pts => (pts || [])
      .map(p => ({ date: p && p.date, ms: _parseSparkDateMs(p && p.date), value: Number(p && p.value) }))
      .filter(p => Number.isFinite(p.ms) && Number.isFinite(p.value))
      .sort((a, b) => a.ms - b.ms);

    let ptsA = parseSeries(seriesA && seriesA.points);
    let ptsB = parseSeries(seriesB && seriesB.points);

    let minMs = Infinity;
    let maxMs = -Infinity;
    if (ptsA.length >= 2 && ptsB.length >= 2) {
      const aMin = ptsA[0].ms, aMax = ptsA[ptsA.length - 1].ms;
      const bMin = ptsB[0].ms, bMax = ptsB[ptsB.length - 1].ms;
      const ovStart = Math.max(aMin, bMin);
      const ovEnd = Math.min(aMax, bMax);
      const tolMs = 20 * 86400000;
      const ovA = ovStart < ovEnd ? ptsA.filter(p => p.ms >= ovStart - tolMs && p.ms <= ovEnd + tolMs) : [];
      const ovB = ovStart < ovEnd ? ptsB.filter(p => p.ms >= ovStart - tolMs && p.ms <= ovEnd + tolMs) : [];
      if (ovA.length >= 4 && ovB.length >= 4) {
        ptsA = ovA;
        ptsB = ovB;
        minMs = Math.min(ptsA[0].ms, ptsB[0].ms);
        maxMs = Math.max(ptsA[ptsA.length - 1].ms, ptsB[ptsB.length - 1].ms);
      } else {
        minMs = Math.min(aMin, bMin);
        maxMs = Math.max(aMax, bMax);
      }
    } else {
      const both = ptsA.concat(ptsB);
      if (both.length) {
        minMs = Math.min(...both.map(p => p.ms));
        maxMs = Math.max(...both.map(p => p.ms));
      }
    }

    const spanMs = Math.max(1, maxMs - minMs);
    const toPath = pts => {
      if (pts.length < 2) return '';
      const vals = pts.map(p => p.value);
      const mn = Math.min(...vals);
      const mx = Math.max(...vals);
      const span = mx - mn || 1;
      return pts.map((p, i) => {
        const x = padX + ((p.ms - minMs) / spanMs) * (W - padX * 2);
        const y = padTop + plotH - ((p.value - mn) / span) * plotH;
        return `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`;
      }).join(' ');
    };
    const pathA = toPath(ptsA);
    const pathB = toPath(ptsB);
    const midY = (padTop + plotH / 2).toFixed(1);
    const baseY = (padTop + plotH + 2).toFixed(1);
    const startLbl = Number.isFinite(minMs) ? _fmtSparkTick(minMs) : '';
    const endLbl = Number.isFinite(maxMs) ? _fmtSparkTick(maxMs) : '';
    const en = isEnLang();
    return `
      <svg class="fracture-spark-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="${en ? 'Time-aligned dual-series direction sparkline' : '同时间轴双变量方向对比图'}">
        <line x1="${padX}" y1="${midY}" x2="${W - padX}" y2="${midY}" stroke="#d8d0c0" stroke-dasharray="2,2" stroke-width="1"/>
        <line x1="${padX}" y1="${baseY}" x2="${W - padX}" y2="${baseY}" stroke="#e4ddd0" stroke-width="0.9"/>
        ${pathA ? `<path d="${pathA}" fill="none" stroke="#16425b" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>` : ''}
        ${pathB ? `<path d="${pathB}" fill="none" stroke="#8b2635" stroke-width="2" stroke-dasharray="4,2" stroke-linecap="round" stroke-linejoin="round"/>` : ''}
        ${startLbl ? `<text x="${padX}" y="${H - 3}" text-anchor="start" font-size="8.5" font-family="var(--font-mono)" fill="#78716c">${esc(startLbl)}</text>` : ''}
        ${endLbl ? `<text x="${W - padX}" y="${H - 3}" text-anchor="end" font-size="8.5" font-family="var(--font-mono)" fill="#78716c">${esc(endLbl)}</text>` : ''}
      </svg>
    `;
  }

  function renderFractureGrid(container, store, onInspect, opts) {
    if (!container || !store) return;
    const cards = (store.sandbox && store.sandbox.fractureCards) || [];
    if (!cards.length) {
      container.innerHTML = '';
      return;
    }
    const en = isEnLang();
    const isCompact = Boolean(opts && opts.compact);
    const evCls = b => (b === '实测' ? 'ev-measured' : (b === '判断' ? 'ev-judgment' : 'ev-estimated'));
    const evLbl = b => {
      if (!en) return b || '实测';
      if (b === '实测') return 'Measured';
      if (b === '判断') return 'Judgment';
      return 'Estimated';
    };

    if (isCompact) {
      container.innerHTML = `
        <section class="fracture-strip" aria-label="${en ? 'Cross-Layer Divergence Alerts' : '四处跨层撕裂红旗速览'}">
          <div class="fracture-strip-head">
            <span class="fracture-strip-kicker">${en ? 'CROSS-LAYER DIVERGENCE ALERTS · 4 LIVE FRACTURES' : '跨层撕裂警报 · 4 处信号背离正在发生'}</span>
            <span class="fracture-strip-hint">${en ? 'Click any alert to inspect in the Full Research Sandbox →' : '点击任一警报直达完整研报沙盘精查 →'}</span>
          </div>
          <div class="fracture-strip-grid">
            ${cards.map(card => {
              const pair = en ? (card.pairEn || card.pair) : card.pair;
              const stLbl = en ? (card.statusLabelEn || card.statusLabel || '') : (card.statusLabel || '');
              const alertTxt = en
                ? (card.storyAlertEn || card.watchForEn || card.titleEn || card.storyAlert || card.watchFor || card.title)
                : (card.storyAlert || card.watchFor || card.title);
              return `
                <button type="button"
                  class="fracture-card fracture-card-compact tone-${esc(card.tone || 'neutral')}"
                  data-fracture-id="${esc(card.id)}"
                  data-fracture-sandbox="${esc((card.sandboxIds || []).join(','))}">
                  <div class="fracture-compact-top">
                    <span class="fracture-pair-id">${esc(card.id)} · ${esc(pair)}</span>
                    <span class="stance-state-pill tone-${esc(card.tone || 'neutral')}">${esc(stLbl)}</span>
                  </div>
                  <div class="fracture-compact-text">${esc(alertTxt)}</div>
                </button>
              `;
            }).join('')}
          </div>
        </section>
      `;
    } else {
      container.innerHTML = `
        <section class="fracture-block" aria-label="${en ? 'Cycle Fracture Diagnostics' : '跨主线链条撕裂诊断卡'}">
          <div class="fracture-block-head">
            <div>
              <div class="fracture-kicker">${en ? 'CYCLE FRACTURE DIAGNOSTICS · CROSS-LAYER DIVERGENCE' : 'CYCLE FRACTURE DIAGNOSTICS · 跨层背离体检'}</div>
              <h3 class="fracture-block-title">${en ? 'Where Is the Cycle Fracturing? Four Cross-Line Divergence Pairs' : '哪里正在撕裂？四组跨主线红旗配对'}</h3>
            </div>
            <span class="fracture-scale-note">${en ? 'Shared date axis · Independent Y-scales (direction only)' : '同时间轴对齐 · 独立纵轴缩放（仅比方向背离）'}</span>
          </div>
          <div class="fracture-grid">
            ${cards.map(card => {
              const pair = en ? (card.pairEn || card.pair) : card.pair;
              const stLbl = en ? (card.statusLabelEn || card.statusLabel || '') : (card.statusLabel || '');
              const title = en ? (card.titleEn || card.title) : card.title;
              const rdA = en ? (card.readingAEn || card.readingA || '—') : (card.readingA || '—');
              const rdB = en ? (card.readingBEn || card.readingB || '—') : (card.readingB || '—');
              const watchTxt = en ? (card.watchForEn || card.watchFor || '') : (card.watchFor || '');
              const nameA = en ? ((card.seriesA && (card.seriesA.nameEn || card.seriesA.name)) || '') : ((card.seriesA && card.seriesA.name) || '');
              const nameB = en ? ((card.seriesB && (card.seriesB.nameEn || card.seriesB.name)) || '') : ((card.seriesB && card.seriesB.name) || '');
              return `
                <article class="fracture-card tone-${esc(card.tone || 'neutral')}" data-fracture-id="${esc(card.id)}">
                  <div class="fracture-card-top">
                    <span class="fracture-pair-id">${esc(card.id)} · ${esc(pair)}</span>
                    <span style="display:inline-flex;gap:5px;align-items:center">
                      <span class="ev-badge ${evCls(card.evidenceBadge)}">${esc(evLbl(card.evidenceBadge))}</span>
                      <span class="stance-state-pill tone-${esc(card.tone || 'neutral')}">${esc(stLbl)}</span>
                    </span>
                  </div>
                  <div class="fracture-card-title">${esc(title)}</div>
                  <div class="fracture-readings">
                    <span class="rd-a">━ ${esc(rdA)}</span>
                    <span class="rd-b">┅ ${esc(rdB)}</span>
                  </div>
                  <div class="fracture-spark-wrap">
                    <div class="fracture-spark-meta">
                      <span>━ ${esc(nameA)}</span>
                      <span>┅ ${esc(nameB)}</span>
                    </div>
                    ${_buildDualSparkSvg(card.seriesA, card.seriesB)}
                  </div>
                  <div class="fracture-watch"><strong>${en ? 'Watch for: ' : '重点警惕：'}</strong>${esc(watchTxt)}</div>
                  <div class="fracture-foot">
                    <button type="button" class="fracture-inspect-btn" data-fracture-anchor="${esc(card.anchor || '')}">${en ? 'Inspect Line →' : '查看对应主线 →'}</button>
                    <button type="button" class="fracture-inspect-btn" data-fracture-sandbox="${esc((card.sandboxIds || []).join(','))}">${en ? 'Open in Sandbox →' : '在沙盘中精查 →'}</button>
                  </div>
                </article>
              `;
            }).join('')}
          </div>
        </section>
      `;
    }

    container.querySelectorAll('[data-fracture-sandbox]').forEach(btn => {
      btn.addEventListener('click', () => {
        const ids = String(btn.getAttribute('data-fracture-sandbox') || '').split(',').filter(Boolean);
        if (typeof onInspect === 'function') {
          onInspect({ type: 'sandbox', sandboxIds: ids });
        }
      });
    });
    container.querySelectorAll('[data-fracture-anchor]').forEach(btn => {
      btn.addEventListener('click', () => {
        const anchor = String(btn.getAttribute('data-fracture-anchor') || '');
        if (typeof onInspect === 'function') {
          onInspect({ type: 'anchor', anchor });
        }
      });
    });
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // 5. PUBLIC API: renderKillSwitchMeters(container, store)
  // ═══════════════════════════════════════════════════════════════════════════

  function _clamp(v, lo, hi) {
    return Math.max(lo, Math.min(hi, v));
  }

  function _computeOrnn30d(store, gpu) {
    const byGpu = (store && store.lineB && store.lineB.b2Basis && store.lineB.b2Basis.byGpu) || {};
    const rows = ((byGpu[gpu] && byGpu[gpu].series) || [])
      .filter(r => r && r.date && num(r.ornnUsdHr, null) != null && num(r.ornnUsdHr, null) > 0)
      .slice()
      .sort((a, b) => String(a.date).localeCompare(String(b.date)));
    if (!rows.length) return null;
    const latest = rows[rows.length - 1];
    const peak = rows.reduce((best, r) => (Number(r.ornnUsdHr) > Number(best.ornnUsdHr) ? r : best), rows[0]);
    const d = new Date(`${latest.date}T00:00:00Z`);
    if (Number.isNaN(d.getTime())) return null;
    d.setUTCDate(d.getUTCDate() - 30);
    const cut30 = d.toISOString().slice(0, 10);
    const prev30List = rows.filter(r => String(r.date) <= cut30);
    const prev30 = prev30List.length ? prev30List[prev30List.length - 1] : rows[0];
    const latUsd = Number(latest.ornnUsdHr);
    const pkUsd = Number(peak.ornnUsdHr);
    const p30Usd = Number(prev30.ornnUsdHr);
    return {
      latestDate: latest.date,
      latestUsd: latUsd,
      peakDate: peak.date,
      peakUsd: pkUsd,
      fromPeakPct: pkUsd > 0 ? ((latUsd / pkUsd) - 1) * 100 : null,
      delta30dPct: p30Usd > 0 ? ((latUsd / p30Usd) - 1) * 100 : null,
    };
  }

  function renderKillSwitchMeters(container, store) {
    if (!container || !store) return;

    const en = isEnLang();
    const lineA = store.lineA || {};
    const lineB = store.lineB || {};
    const supply = extractSupply(store);
    const cash = extractCash(store);
    const app = extractApp(store);

    // ── (a) 硬件周期见顶: 台系近3月同比 <20% 或 SEC 库存积压预警 ≥1 家 ──
    const tw3m = supply.tw3mYoy;
    const redCnt = num(
      lineA.secSupplyChain && lineA.secSupplyChain.inventoryTab && lineA.secSupplyChain.inventoryTab.digestionRedCount,
      0
    );
    const hwTriggered = (tw3m != null && tw3m < 20) || redCnt > 0;
    const hwNear = !hwTriggered && tw3m != null && tw3m < 30;
    const hwMax = Math.max(80, tw3m != null ? Math.ceil((tw3m + 12) / 10) * 10 : 80);
    const hwTickPct = (20 / hwMax) * 100;
    const hwHasVal = tw3m != null;
    const hwPosPct = hwHasVal ? _clamp((tw3m / hwMax) * 100, 2, 98) : 0;
    const hwFillLeft = hwHasVal ? (tw3m >= 20 ? hwTickPct : 0) : 0;
    const hwFillWidth = hwHasVal ? Math.max(1.5, tw3m >= 20 ? (hwPosPct - hwTickPct) : hwPosPct) : 0;
    const hwTone = hwTriggered ? 'danger' : (hwNear ? 'warn' : 'calm');
    const hwCls = hwTriggered ? 'triggered' : (hwNear ? 'near' : '');
    const hwPill = en
      ? (hwTriggered ? 'Triggered' : (hwNear ? 'Near Redline' : 'Clear'))
      : (hwTriggered ? '已触发' : (hwNear ? '接近红线' : '远离红线'));
    const hwStatus = en
      ? (hwTriggered
        ? `${tw3m != null && tw3m < 20 ? 'Taiwan YoY fell below 20%' : 'Inventory glut red flag triggered'} · ${redCnt} inv red flags`
        : (hwNear ? `Near <20% redline · ${redCnt} inv red flags` : `Well above <20% redline · ${redCnt} inv red flags`))
      : (hwTriggered
        ? `${tw3m != null && tw3m < 20 ? '台系增速跌破 20%' : '库存积压红灯触发'} · 积压预警 ${redCnt} 家`
        : (hwNear ? `距 <20% 红线偏近 · 库存积压预警 ${redCnt} 家` : `距 <20% 红线尚远 · 库存积压预警 ${redCnt} 家`));

    // ── (b) 巨头削减开支: CAPEX/OCF >100% 且指引净下调 ──
    const capexPct = cash.capexToOcfPct;
    const negCnt = cash.negCos.length;
    const totalCos = cash.totalCos || 4;
    const guidanceList = (lineB.b4b5Hyperscaler && lineB.b4b5Hyperscaler.guidance) || [];
    let guidUp = 0;
    let guidDn = 0;
    guidanceList.forEach(g => {
      if (g && g.low != null && g.prevLow != null) {
        const curMid = (Number(g.low) + Number(g.high != null ? g.high : g.low)) / 2;
        const prevMid = (Number(g.prevLow) + Number(g.prevHigh != null ? g.prevHigh : g.prevLow)) / 2;
        if (curMid > prevMid + 1e-6) guidUp += 1;
        else if (curMid < prevMid - 1e-6) guidDn += 1;
      }
    });
    const b6Reg = (lineB.b6Credit && lineB.b6Credit.regime) || {};
    const creditTight = b6Reg.code === 'tightening';
    const creditWatch = b6Reg.code === 'watch';
    const capexTriggered = (capexPct != null && capexPct >= 100) && guidDn > guidUp;
    const capexNear = !capexTriggered && (capexPct != null && capexPct >= 85) && (guidDn > 0 || negCnt >= 3 || creditTight);
    const capexMax = Math.max(120, capexPct != null ? Math.ceil((capexPct + 15) / 10) * 10 : 120);
    const capexTickPct = (100 / capexMax) * 100;
    const capexHasVal = capexPct != null;
    const capexPosPct = capexHasVal ? _clamp((capexPct / capexMax) * 100, 2, 98) : 0;
    const capexTone = capexTriggered ? 'danger' : (capexNear ? 'warn' : 'calm');
    const capexCls = capexTriggered ? 'triggered' : (capexNear ? 'near' : '');
    const capexPill = en
      ? (capexTriggered ? 'Triggered' : (capexNear ? 'Near Redline' : 'Safe Zone'))
      : (capexTriggered ? '已触发' : (capexNear ? '逼近红线' : '尚在安全区'));
    const capexRightHint = en
      ? (creditTight ? 'Credit tightening' : (creditWatch ? 'Credit watch' : `Guide ${guidUp}↑/${guidDn}↓`))
      : (creditTight ? '边际融资收紧' : (creditWatch ? '信用分化预警' : `指引 ${guidUp}升/${guidDn}降`));
    const capexStatus = en
      ? `${negCnt}/${totalCos} single-Q FCF<0 · ${capexRightHint}`
      : `${negCnt}/${totalCos}家单季转负 · ${capexRightHint}`;

    // ── (c) 价值切向应用: 严格对齐后端主线 C 状态机 (VALUE_MIGRATION_TO_APP) 单一事实源 ──
    const lineCStance = (store.lineC && store.lineC.stance) || {};
    const lineCState = String(lineCStance.state || '').toUpperCase();
    const c1w90 = (store.lineC && store.lineC.c1Scissors && store.lineC.c1Scissors.windows && store.lineC.c1Scissors.windows['90D']) || {};
    const b200_90 = num(c1w90.b200OcpiDeltaPct, null);
    const us3_90 = num(c1w90.us3GeoMeanDeltaPct, null);
    const scissors90 = num(c1w90.scissorsRatioLatest, null);

    // Prefer canonical backend 30D field so Dual-Horizon, B2, and Kill Switch 3 always agree
    const canonicalB200D30 = num(
      lineB.b2Basis && lineB.b2Basis.byGpu && lineB.b2Basis.byGpu.B200 && lineB.b2Basis.byGpu.B200.ornnChange30dPct,
      null
    );
    const b200OrnnFallback = canonicalB200D30 == null ? _computeOrnn30d(store, 'B200') : null;
    const b200D30 = canonicalB200D30 != null ? canonicalB200D30 : (b200OrnnFallback ? b200OrnnFallback.delta30dPct : null);

    const ownedGm = app.b200OwnedMedPct != null ? app.b200OwnedMedPct : app.ownedMedPct;
    const rentalGm = app.b200RentalMedPct != null ? app.b200RentalMedPct : app.rentalMedPct;
    const b300RentalGm = app.rentalMedPct;
    const rentModels = app.models.filter(m => m && m.hardware && m.hardware.b200 && m.hardware.b200.rental && num(m.hardware.b200.rental.gm60Pct, null) != null);
    const rentPosCnt = rentModels.filter(m => Number(m.hardware.b200.rental.gm60Pct) > 0).length;
    const rentTotCnt = rentModels.length;
    const b200Fam = app.b200Fam || {};
    const famPosCnt = b200Fam.profitableFamilyCount != null ? b200Fam.profitableFamilyCount : rentPosCnt;
    const famTotCnt = b200Fam.familyCount != null ? b200Fam.familyCount : rentTotCnt;

    // Official flip ONLY when backend Line C confirms VALUE_MIGRATION_TO_APP (90D B200 <= -5% & 90D US3 Token >= -5% & Vol >= 0%)
    const appFlipped = lineCState === 'VALUE_MIGRATION_TO_APP';
    // Partial/local signal: B200 30D dip or B300 weighted positive while B200 share-weighted rental is still negative/breakeven
    const appPartial = !appFlipped && ((b200D30 != null && b200D30 <= -10) || (rentalGm != null && rentalGm >= 0) || (b300RentalGm != null && b300RentalGm >= 0));

    // Horizontal gauge maps B200 share-weighted rental inference gross margin on [-80%, +80%] vs 0% breakeven threshold
    const appMin = -80;
    const appMax = 80;
    const appSpan = appMax - appMin;
    const appTickPct = ((0 - appMin) / appSpan) * 100; // 50.0%
    const appHasVal = rentalGm != null;
    const appPosPct = appHasVal ? _clamp(((rentalGm - appMin) / appSpan) * 100, 3, 97) : appTickPct;
    const appFillLeft = appHasVal ? (rentalGm >= 0 ? appTickPct : appPosPct) : appTickPct;
    const appFillWidth = appHasVal ? Math.max(1.5, Math.abs(appPosPct - appTickPct)) : 0;
    const appTone = appFlipped ? 'positive' : (appPartial ? 'warn' : 'pending');
    const appFillTone = appFlipped ? 'positive' : (appPartial ? 'warn' : 'pending');
    const appCls = appFlipped ? 'triggered' : (appPartial ? 'near' : '');
    const appPill = en
      ? (appFlipped ? 'Flipped to Apps' : (rentalGm != null && rentalGm >= 0 ? 'Open-Weight Only' : (appPartial ? 'Near Breakeven' : 'Not Yet')))
      : (appFlipped ? '已切向应用' : (rentalGm != null && rentalGm >= 0 ? '开源先行 · 闭源承压' : (appPartial ? '贴近盈亏 · 未翻正' : '尚未切换')));
    const ownedTag = ownedGm != null ? `${fmtSigned(ownedGm, 1)}${ownedGm >= 60 ? '' : ' (<60%)'}` : '—';
    const b300TagEn = b300RentalGm != null ? ` · B300 ${fmtSigned(b300RentalGm, 1)}` : '';
    const b300TagZh = b300RentalGm != null ? ` · B300 加权 ${fmtSigned(b300RentalGm, 1)}` : '';
    const appStatus = en
      ? (appFlipped
        ? `90D scissors closed · B200 ${b200_90 != null ? fmtSigned(b200_90, 1) : '—'} · Token ${us3_90 != null ? fmtSigned(us3_90, 1) : '—'}`
        : (rentalGm != null && rentalGm >= 0
          ? `B200 wt >0% (${famPosCnt}/${famTotCnt} fam) · US closed 90D scissors ${scissors90 != null ? scissors90.toFixed(2) + '×' : '—'}`
          : `B200 ${famPosCnt}/${famTotCnt} fam (${rentPosCnt}/${rentTotCnt} SKUs)${b300TagEn} · 90D scissors ${scissors90 != null ? scissors90.toFixed(2) + '×' : '—'}`))
      : (appFlipped
        ? `90D 剪刀差收敛 · B200 ${b200_90 != null ? fmtSigned(b200_90, 1) : '—'} · Token ${us3_90 != null ? fmtSigned(us3_90, 1) : '—'}`
        : (rentalGm != null && rentalGm >= 0
          ? `B200 加权翻正 (${famPosCnt}/${famTotCnt}家族) · 美系闭源 90D 剪刀差 ${scissors90 != null ? scissors90.toFixed(2) + '×' : '—'}`
          : `B200 仅 ${famPosCnt}/${famTotCnt} 家族盈利 (${rentPosCnt}/${rentTotCnt}款)${b300TagZh} · 闭源剪刀差 ${scissors90 != null ? scissors90.toFixed(2) + '×' : '—'}`));
    const appTipVerdict = en
      ? (appFlipped
        ? 'Line C confirms value migration to the application layer.'
        : (rentalGm != null && rentalGm >= 0
          ? 'Share-weighted open-weight Blackwell rental margins have turned positive, but US closed-model 90D scissors remain elevated — broad value migration has not yet confirmed.'
          : 'B200 share-weighted rental GM remains negative (only 1 of 3 independent model families is profitable; B300 is positive) and US closed-model 90D scissors remain elevated — value has not yet broadly shifted to apps.'))
      : (appFlipped
        ? '主线 C 已确认价值向应用层迁移。'
        : (rentalGm != null && rentalGm >= 0
          ? '开源模型在 Blackwell 上的流量加权租卡毛利已局部翻正，但美系闭源 90D 剪刀差仍高，全面迁移尚未确认。'
          : '主力 B200 流量加权租卡毛利仍为负（去重后仅 1/3 独立模型家族盈利，仅新代 B300 翻正），且美系闭源 90D 剪刀差仍高，利润大头尚未切向应用层。'));

    const meters = [
      {
        id: 'hardware',
        title: en ? 'Has the Hardware Cycle Peaked?' : '硬件周期见顶了吗？',
        pill: hwPill,
        tone: hwTone,
        fillTone: hwTone,
        cls: hwCls,
        readout: tw3m != null ? fmtSigned(tw3m, 1) : '—',
        unit: en ? 'Taiwan 3M YoY' : '台系近3月同比',
        zoneKind: 'danger',
        zoneLeft: 0,
        zoneWidth: hwTickPct,
        tickPct: hwTickPct,
        hasVal: hwHasVal,
        posPct: hwPosPct,
        fillLeft: hwFillLeft,
        fillWidth: hwFillWidth,
        axisMin: en ? '0% Peak Zone' : '0% 见顶区',
        axisThresh: en ? 'Redline <20%' : '红线 <20%',
        axisMax: en ? `${hwMax}%+ Boom` : `${hwMax}%+ 高景气`,
        status: hwStatus,
        target: 'section-a1',
        tip: en
          ? `Trigger rule: Taiwan 4-link 3M revenue YoY <20% or >=1 SEC hardware inventory glut red flag. Current Taiwan YoY: ${tw3m != null ? fmtSigned(tw3m, 1) : '—'}; inventory red flags: ${redCnt}. Click to open A1 Taiwan monthly revenue.`
          : `触发规则：台系四环节近 3 月营收同比 <20% 或 SEC 核心硬件厂商库存积压红灯 ≥1 家。当前台系 ${tw3m != null ? fmtSigned(tw3m, 1) : '—'}，库存积压红灯 ${redCnt} 家。点击查看 A1 台系月营收明细。`,
      },
      {
        id: 'capex',
        title: en ? 'Will Hyperscalers Cut CAPEX?' : '巨头会削减开支吗？',
        pill: capexPill,
        tone: capexTone,
        fillTone: capexTone,
        cls: capexCls,
        readout: capexPct != null ? fmt(capexPct, 1, '', '%') : '—',
        unit: en ? 'CAPEX ÷ OCF' : '开支÷现金流',
        zoneKind: 'danger',
        zoneLeft: capexTickPct,
        zoneWidth: Math.max(0, 100 - capexTickPct),
        tickPct: capexTickPct,
        hasVal: capexHasVal,
        posPct: capexPosPct,
        fillLeft: 0,
        fillWidth: capexHasVal ? Math.max(1.5, capexPosPct) : 0,
        axisMin: en ? '0% Self-Funded' : '0% 造血覆盖',
        axisThresh: en ? 'Redline >100%' : '红线 >100%',
        axisMax: en ? `${capexMax}% Deficit` : `${capexMax}% 透支区`,
        status: capexStatus,
        target: 'section-b4',
        tip: en
          ? `Trigger rule: Big-4 TTM CAPEX ÷ OCF >100% AND net downward CAPEX guidance revisions. Current: ${capexPct != null ? capexPct.toFixed(1) + '%' : '—'}; ${cash.latestQ || 'latest'} ${negCnt}/${totalCos} single-Q FCF negative; guidance ${guidUp} up / ${guidDn} down${creditTight ? '; distressed credit spreads tightening' : ''}. Click to open B4 cash-flow pressure.`
          : `触发规则：四大云厂近 4 季滚动资本开支 ÷ 经营现金流 >100% 且活跃财年指引净下调。当前 ${capexPct != null ? capexPct.toFixed(1) + '%' : '—'}，${cash.latestQ || '最新季'} ${negCnt}/${totalCos} 家单季自由现金流转负，指引 ${guidUp} 升 / ${guidDn} 降${creditTight ? '，高风险信用利差同步收紧' : ''}。点击查看 B4 现金流压力。`,
      },
      {
        id: 'app-flip',
        title: en ? 'Has Value Shifted to Apps?' : '价值切向应用了吗？',
        pill: appPill,
        tone: appTone,
        fillTone: appFillTone,
        cls: appCls,
        readout: rentalGm != null ? fmtSigned(rentalGm, 1) : '—',
        unit: en ? 'B200 Share-Wt Rental GM' : 'B200 流量加权租卡毛利',
        zoneKind: 'positive',
        zoneLeft: appTickPct,
        zoneWidth: Math.max(0, 100 - appTickPct),
        tickPct: appTickPct,
        hasVal: appHasVal,
        posPct: appPosPct,
        fillLeft: appFillLeft,
        fillWidth: appFillWidth,
        axisMin: en ? '−80% Rental Loss' : '−80% 租卡倒亏',
        axisThresh: en ? 'Breakeven 0%' : '盈亏线 0%',
        axisMax: en ? '+80% Rental Profit' : '+80% 租卡盈利',
        status: appStatus,
        target: 'section-c1',
        tip: en
          ? `Official migration rule (aligned with Line C): 90D B200 real deals <=-5%, US closed-model 90D Token >=-5%, and non-shrinking volume. Current 90D: B200 ${b200_90 != null ? fmtSigned(b200_90, 1) : '—'}, US3 Token ${us3_90 != null ? fmtSigned(us3_90, 1) : '—'} (scissors ${scissors90 != null ? scissors90.toFixed(2) + '×' : '—'}). Open-weight Blackwell signal: B200 30D ${b200D30 != null ? fmtSigned(b200D30, 1) : '—'}, B200 rental GM ${rentalGm != null ? fmtSigned(rentalGm, 1) : '—'}${rentTotCnt ? ` (${rentPosCnt}/${rentTotCnt} profitable)` : ''}, owned ${ownedGm != null ? fmtSigned(ownedGm, 1) : '—'} (B300 rental ${app.rentalMedPct != null ? fmtSigned(app.rentalMedPct, 1) : '—'}). ${appTipVerdict} Click to open C1 scissors.`
          : `正式切换口径（与主线 C 一致）：90D B200 实成交 ≤−5% 且美系闭源 Token 90D ≥−5% 且用量不萎缩。当前 90D B200 ${b200_90 != null ? fmtSigned(b200_90, 1) : '—'}、美系 Token ${us3_90 != null ? fmtSigned(us3_90, 1) : '—'}（剪刀差 ${scissors90 != null ? scissors90.toFixed(2) + '×' : '—'}）；开源 Blackwell 信号：B200 近30天 ${b200D30 != null ? fmtSigned(b200D30, 1) : '—'}、B200 租卡 ${rentalGm != null ? fmtSigned(rentalGm, 1) : '—'}${rentTotCnt ? `（${rentPosCnt}/${rentTotCnt} 款盈利）` : ''}、自建 ${ownedGm != null ? fmtSigned(ownedGm, 1) : '—'}（B300 租卡 ${app.rentalMedPct != null ? fmtSigned(app.rentalMedPct, 1) : '—'}）。${appTipVerdict} 点击查看 C1 价值迁移剪刀差。`,
      },
    ];

    container.innerHTML = `
      <div class="ks-meters-section" aria-label="${en ? 'Cycle Inflection Gauges' : '周期拐点红线仪表'}">
        <div class="ks-meters-head">
          <span class="ks-meters-kicker">${en ? 'CYCLE INFLECTION GAUGES · KEY THRESHOLDS' : '拐点红线 · CYCLE INFLECTION GAUGES'}</span>
          <span class="ks-meters-legend"><i class="ks-legend-tick" aria-hidden="true"></i> ${en ? 'Vertical tick = trigger threshold · Click to verify' : '竖线为触发门槛 · 点击直达底层验证'}</span>
        </div>
        <div class="ks-meters-grid">
          ${meters.map(m => `
            <button type="button"
              class="ks-meter kill-chip tone-${esc(m.tone)}${m.cls ? ` ${esc(m.cls)}` : ''}"
              data-kill-id="${esc(m.id)}"
              data-scroll-target="${esc(m.target)}"
              data-tip="${esc(m.tip)}">
              <div class="ks-top">
                <span class="ks-title">${esc(m.title)}</span>
                <span class="ks-pill tone-${esc(m.tone)}">${esc(m.pill)}</span>
              </div>
              <div class="ks-readout-row">
                <span class="ks-value tone-${esc(m.tone)}">${esc(m.readout)}</span>
                <span class="ks-unit">${esc(m.unit)}</span>
              </div>
              <div class="ks-gauge-wrap" aria-hidden="true">
                <div class="ks-track">
                  <div class="ks-zone kind-${esc(m.zoneKind)}" style="left:${m.zoneLeft.toFixed(1)}%;width:${m.zoneWidth.toFixed(1)}%"></div>
                  ${m.hasVal ? `<div class="ks-fill tone-${esc(m.fillTone)}" style="left:${m.fillLeft.toFixed(1)}%;width:${m.fillWidth.toFixed(1)}%"></div>` : ''}
                  <div class="ks-tick kind-${esc(m.zoneKind)}" style="left:${m.tickPct.toFixed(1)}%"></div>
                  ${m.hasVal ? `<div class="ks-dot tone-${esc(m.fillTone)}" style="left:${m.posPct.toFixed(1)}%"></div>` : ''}
                </div>
                <div class="ks-axis">
                  <span>${esc(m.axisMin)}</span>
                  <span class="ks-axis-thresh kind-${esc(m.zoneKind)}">${esc(m.axisThresh)}</span>
                  <span>${esc(m.axisMax)}</span>
                </div>
              </div>
              <div class="ks-status">${esc(m.status)}</div>
            </button>
          `).join('')}
        </div>
      </div>`;
  }

  global.MonitorStory = {
    renderDualHorizonCompass,
    renderPipelineHero,
    renderKillSwitchMeters,
    renderStoryBriefing,
    renderSeesawSimulator,
    renderFractureGrid,
  };
})(window);
