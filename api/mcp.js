/**
 * AI Compute Economics Monitor — Public Read-Only MCP Server (Streamable HTTP)
 *
 * Zero-LLM-cost Model Context Protocol (JSON-RPC 2.0) endpoint hosted on Vercel.
 * Reads live automated JSON datasets from public/data/*.json (bundled via vercel.json
 * includeFiles, with transparent HTTPS self-fetch fallback).
 *
 * Endpoint:
 *   GET  /api/mcp  -> Human/agent discovery document (tools, setup snippets, guardrails)
 *   POST /api/mcp  -> Streamable HTTP MCP JSON-RPC 2.0 (initialize, tools/list, tools/call,
 *                     resources/list, resources/read, ping)
 */

'use strict';

const fs = require('fs');
const path = require('path');

const SERVER_INFO = {
  name: 'ai-compute-economics-monitor',
  version: '1.0.0',
  title: 'AI Compute Economics Monitor (Public Read-Only MCP)',
};

const SUPPORTED_PROTOCOL_VERSIONS = ['2025-03-26', '2024-11-05'];
const DEFAULT_SITE_URL = 'https://trackerv2-git-main-angusggsimids-projects.vercel.app';

const MANDATORY_GUARDRAILS = [
  'NEVER sum off-balance-sheet lease/purchase commitments across Big-4 hyperscalers (B5); accounting definitions differ per issuer.',
  'NEVER mix single-quarter FCF/CAPEX ratios (B4b chart) with TTM 4-quarter rolling totals (B5 scorecard / top chips).',
  'NEVER sum listed Neocloud debt/CAPEX (B6: CRWV/IREN/APLD/CORZ) with Big-4 Hyperscalers (B4/B5); they sit on different balance sheets.',
  'NEVER equate C4c developer SDK downloads (npm/PyPI) or OpenRouter token volume with paid USD application revenue or GAAP ARR.',
  'NEVER splice the frozen 2023-2026 historical GPU anchor (2023-01..2026-06) into the live self-collected daily neocloud index (2026-07+) as one continuous methodology.',
  'NEVER extrapolate A5 101-frontier-campus power ratios to total grid/colocation power supply.',
  'NEVER treat 3Y/4Y Big-5 economic D&A cliff sensitivity curves as retrospective US GAAP restatements (ASC 250-10-45-17 is strictly prospective).',
  'NEVER equate FP4/FP8 frontier MoE inference stranding on H100/H200 with zero residual value in training/fine-tuning workloads.',
  'NEVER present the M1 parametric caching bridge (proxy) as observed historical OpenRouter cache hit rates, and NEVER sum MW/GW across sumForbidden tables.',
];

const SERVER_INSTRUCTIONS = [
  'AI Compute Economics Monitor provides 100% public, automated, read-only secondary-market intelligence across AI hardware supply chains (Line A), GPU rental pricing, availability, hyperscaler CAPEX/FCF & credit (Line B), and token pricing, inference unit economics & monetization (Line C).',
  'Start with get_macro_summary for the 30-second macro verdict, Dual-Horizon Compass (0-2Q vs 3-8Q), and 4 cycle clocks, then drill down into specific tools.',
  'Mandatory semantic guardrails:',
  ...MANDATORY_GUARDRAILS.map((g, i) => `${i + 1}. ${g}`),
].join('\n');

const DATA_DIR_CANDIDATES = [
  path.join(process.cwd(), 'public', 'data'),
  path.join(__dirname, '..', 'public', 'data'),
];

const PUBLIC_DIR_CANDIDATES = [
  path.join(process.cwd(), 'public'),
  path.join(__dirname, '..', 'public'),
];

const _memCache = new Map();
const CACHE_TTL_MS = 60 * 1000;

function _findExistingFile(candidates, filename) {
  for (const dir of candidates) {
    const full = path.join(dir, filename);
    if (fs.existsSync(full)) return full;
  }
  return null;
}

function _originFromReq(req) {
  if (!req || !req.headers) return DEFAULT_SITE_URL;
  const host = req.headers['x-forwarded-host'] || req.headers.host;
  if (!host) return DEFAULT_SITE_URL;
  const proto = req.headers['x-forwarded-proto'] || (host.startsWith('localhost') || host.startsWith('127.0.0.1') ? 'http' : 'https');
  return `${proto}://${host}`;
}

async function loadDataJson(filename, req) {
  const safeName = path.basename(filename);
  const localPath = _findExistingFile(DATA_DIR_CANDIDATES, safeName);
  if (localPath) {
    const stat = fs.statSync(localPath);
    const cacheKey = `file:${localPath}`;
    const cached = _memCache.get(cacheKey);
    if (cached && cached.mtimeMs === stat.mtimeMs) {
      return cached.data;
    }
    const parsed = JSON.parse(fs.readFileSync(localPath, 'utf8'));
    _memCache.set(cacheKey, { mtimeMs: stat.mtimeMs, data: parsed });
    return parsed;
  }

  const origin = _originFromReq(req);
  const url = `${origin}/data/${safeName}`;
  const cacheKey = `url:${url}`;
  const cached = _memCache.get(cacheKey);
  if (cached && Date.now() - cached.fetchedAt < CACHE_TTL_MS) {
    return cached.data;
  }
  const resp = await fetch(url, { headers: { Accept: 'application/json' } });
  if (!resp.ok) {
    throw new Error(`Failed to fetch ${url}: HTTP ${resp.status}`);
  }
  const parsed = await resp.json();
  _memCache.set(cacheKey, { fetchedAt: Date.now(), data: parsed });
  return parsed;
}

async function loadPublicText(filename, req) {
  const safeName = path.basename(filename);
  const localPath = _findExistingFile(PUBLIC_DIR_CANDIDATES, safeName);
  if (localPath) {
    return fs.readFileSync(localPath, 'utf8');
  }
  const origin = _originFromReq(req);
  const resp = await fetch(`${origin}/${safeName}`);
  if (!resp.ok) {
    throw new Error(`Failed to fetch ${safeName}: HTTP ${resp.status}`);
  }
  return resp.text();
}

function _omitKeys(obj, keys) {
  if (!obj || typeof obj !== 'object') return obj;
  const skip = new Set(keys);
  const out = {};
  for (const [k, v] of Object.entries(obj)) {
    if (!skip.has(k)) out[k] = v;
  }
  return out;
}

function _tail(arr, n) {
  if (!Array.isArray(arr)) return [];
  const count = Math.max(1, Math.min(365, Number(n) || 30));
  return arr.slice(-count);
}

const TOOL_DEFINITIONS = [
  {
    name: 'get_macro_summary',
    description:
      'Get the live 30-second AI compute macro verdict, Dual-Horizon Compass (0-2Q near-term execution vs 3-8Q long-term capital/credit strain), four cycle clocks, 7D What Changed, and recent industry event anchors.',
    inputSchema: {
      type: 'object',
      properties: {
        include_events: {
          type: 'boolean',
          description: 'Include recent official industry event anchors (default: true).',
          default: true,
        },
      },
      additionalProperties: false,
    },
    annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false },
  },
  {
    name: 'get_gpu_pricing_and_basis',
    description:
      'Get Line B GPU rental pricing (B1 5-GPU Tier-1 on-demand/spot medians, IQR, 36M payback, repricing breadth), B2 Ornn OCPI real-deal vs public list basis & 1Y term structure, and multi-vintage GPU cannibalization.',
    inputSchema: {
      type: 'object',
      properties: {
        gpu: {
          type: 'string',
          enum: ['ALL', 'B200', 'B300', 'H200', 'H100', 'A100'],
          description: 'Filter to a single benchmark GPU family or ALL (default: ALL).',
          default: 'ALL',
        },
        include_series: {
          type: 'boolean',
          description: 'Include trailing daily price/basis time series (default: false to keep payload compact).',
          default: false,
        },
        series_days: {
          type: 'integer',
          minimum: 7,
          maximum: 365,
          description: 'Number of trailing daily points to include when include_series=true (default: 30).',
          default: 30,
        },
      },
      additionalProperties: false,
    },
    annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false },
  },
  {
    name: 'get_gpu_availability',
    description:
      'Get Line B3 GPU supply availability: dual-source in-stock availability rates, GrabGPU listed-vs-in-stock scarcity gap (quote water), and GPUPerHour orderbook listing depth by GPU.',
    inputSchema: {
      type: 'object',
      properties: {
        gpu: {
          type: 'string',
          enum: ['ALL', 'B200', 'B300', 'H200', 'H100', 'A100'],
          description: 'Filter to a single GPU or ALL (default: ALL).',
          default: 'ALL',
        },
      },
      additionalProperties: false,
    },
    annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false },
  },
  {
    name: 'get_hyperscaler_capex_and_credit',
    description:
      'Get Line B4/B5 Hyperscaler CAPEX, ex-lease FCF (Big-4 and Big-5 incl. Oracle), official CAPEX guidance, per-issuer lease exposure (NON-SUMMABLE), 8Q economic D&A cliff sensitivity, and B6 Credit & Neocloud Debt (FRED CCC/HY/IG/10Y spreads, US construction spending, and listed Neocloud balance sheets strictly separated from Big-4).',
    inputSchema: {
      type: 'object',
      properties: {
        include_quarterly: {
          type: 'boolean',
          description: 'Include full quarterly hyperscaler CAPEX/FCF history (default: false; returns latest 8 quarters summary when false).',
          default: false,
        },
        include_da_cliff: {
          type: 'boolean',
          description: 'Include 8Q economic D&A cliff group trajectories (default: true).',
          default: true,
        },
      },
      additionalProperties: false,
    },
    annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false },
  },
  {
    name: 'get_supply_chain_and_memory',
    description:
      'Get Line A upstream hardware supply chain: Taiwan 15-stock 4-link monthly revenue (A1), Epoch chip shipments & 101 frontier campuses silicon-to-power mismatch (A2/A5), EIA-860M/861M grid permitting & slippage (A3), SEC 10-Q/10-K inventory/DIO & equipment orders (A4), and automated multi-region HBM/DRAM/NAND/SSD/HDD Spot vs Contract prices (A6).',
    inputSchema: {
      type: 'object',
      properties: {
        section: {
          type: 'string',
          enum: ['all', 'taiwan', 'shipments', 'grid_power', 'sec_inventory', 'memory_prices'],
          description: 'Sub-section of Line A to retrieve (default: all).',
          default: 'all',
        },
        region: {
          type: 'string',
          enum: ['all', 'global', 'china', 'korea', 'us_eu'],
          description: 'Region filter for A6 memory_prices rows (default: all).',
          default: 'all',
        },
        product: {
          type: 'string',
          enum: ['all', 'hbm', 'dram', 'nand', 'storage'],
          description: 'Product filter for A6 memory_prices rows (default: all).',
          default: 'all',
        },
      },
      additionalProperties: false,
    },
    annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false },
  },
  {
    name: 'get_token_economics_and_margins',
    description:
      'Get Line C AI demand & unit economics: C1 compute-vs-token 90D price scissors, C2 share-weighted & family-deduped inference profitability (owned vs rented GPUs), C3 OpenRouter weekly spend corridor/barbell & deflation waterfall, C4a bare-model API price revisions, C4b SEC App ROI ledger, and isolated C4c developer SDK proxies.',
    inputSchema: {
      type: 'object',
      properties: {
        gpu: {
          type: 'string',
          enum: ['B200', 'B300', 'H200', 'H100'],
          description: 'Benchmark GPU hardware for C2 unit economics headline metrics (default: B200).',
          default: 'B200',
        },
        include_models: {
          type: 'boolean',
          description: 'Include per-model C2 profitability table (default: true).',
          default: true,
        },
        include_revisions: {
          type: 'boolean',
          description: 'Include C4a top bare-model API price revisions (default: true).',
          default: true,
        },
      },
      additionalProperties: false,
    },
    annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false },
  },
  {
    name: 'get_cycle_diagnostics_and_scorecard',
    description:
      'Get cross-line diagnostics: F1-F4 deterministic Cycle Fracture Cards, S1 5-pair upstream/downstream Scarcity Transfer Matrix, S4 8-item Quarterly Earnings Scorecard (Q1-Q8), and recent audited thesis/credit state transitions.',
    inputSchema: {
      type: 'object',
      properties: {
        status_filter: {
          type: 'string',
          enum: ['all', 'redline', 'watch', 'healthy'],
          description: 'Filter S4 earnings scorecard items by live status (default: all).',
          default: 'all',
        },
      },
      additionalProperties: false,
    },
    annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false },
  },
  {
    name: 'get_data_coverage_and_health',
    description:
      'Get data provenance, 19 collector health statuses & latest dates, indicator coverage matrix with known blind spots, rejected sources ledger, and mandatory LLM semantic guardrails.',
    inputSchema: {
      type: 'object',
      properties: {
        line: {
          type: 'string',
          enum: ['all', 'A', 'B', 'C', 'CROSS'],
          description: 'Filter indicator coverage entries by line (default: all).',
          default: 'all',
        },
      },
      additionalProperties: false,
    },
    annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false },
  },
];

const RESOURCE_DEFINITIONS = [
  {
    uri: 'ai-compute://llms.txt',
    name: 'llms.txt — Machine-Readable Contract & Guardrails',
    description: 'Live-dated AI agent contract, endpoint catalog, and mandatory semantic guardrails.',
    mimeType: 'text/plain',
  },
  {
    uri: 'ai-compute://data/manifest.json',
    name: 'manifest.json — Schema & Field Availability',
    description: 'Schema metadata, data_as_of date, methodology version, and field availability contract.',
    mimeType: 'application/json',
  },
  {
    uri: 'ai-compute://data/summary.json',
    name: 'summary.json — Executive Macro Summary',
    description: '30-second macro verdict, Dual-Horizon Compass, four clocks, and event anchors.',
    mimeType: 'application/json',
  },
  {
    uri: 'ai-compute://data/coverage.json',
    name: 'coverage.json — Coverage, Blind Spots & Collector Health',
    description: '24 indicators, known blind spots, 19 automated collector statuses, and rejected sources.',
    mimeType: 'application/json',
  },
  {
    uri: 'ai-compute://data/transitions.json',
    name: 'transitions.json — Audited State Transition Ledger',
    description: 'Historical four-clock and credit-regime state transitions (calendar-jitter filtered).',
    mimeType: 'application/json',
  },
];

async function executeTool(name, args, req) {
  const params = args && typeof args === 'object' ? args : {};

  if (name === 'get_macro_summary') {
    const summary = await loadDataJson('summary.json', req);
    const includeEvents = params.include_events !== false;
    return {
      meta: summary.meta,
      executiveSummary: summary.executiveSummary,
      dualHorizon: summary.dualHorizon,
      thesis: summary.thesis,
      ...(includeEvents ? { events: summary.events || [] } : {}),
    };
  }

  if (name === 'get_gpu_pricing_and_basis') {
    const lineB = await loadDataJson('line_b.json', req);
    const gpu = String(params.gpu || 'ALL').toUpperCase();
    const includeSeries = Boolean(params.include_series);
    const seriesDays = params.series_days || 30;
    const desk = lineB.b1PricingDesk || {};
    const basis = lineB.b2Basis || {};

    const cardsIn = desk.cards || {};
    const selectedGpus = gpu === 'ALL' ? Object.keys(cardsIn) : (cardsIn[gpu] ? [gpu] : []);
    if (gpu !== 'ALL' && selectedGpus.length === 0) {
      throw new Error(`Unknown gpu "${gpu}". Expected one of ALL, B200, B300, H200, H100, A100.`);
    }

    const cards = {};
    for (const g of selectedGpus) {
      const c = cardsIn[g];
      const spotObj = c && c.spot && typeof c.spot === 'object'
        ? (includeSeries ? { ...c.spot, series: _tail(c.spot.series, seriesDays) } : _omitKeys(c.spot, ['series']))
        : c.spot;
      cards[g] = includeSeries
        ? { ..._omitKeys(c, ['offers']), spot: spotObj, series: _tail(c.series, seriesDays) }
        : { ..._omitKeys(c, ['offers', 'series']), spot: spotObj };
    }

    const basisByGpuIn = basis.byGpu || {};
    const basisByGpu = {};
    for (const [g, b] of Object.entries(basisByGpuIn)) {
      if (gpu === 'ALL' || g === gpu) {
        basisByGpu[g] = includeSeries
          ? { ...b, series: _tail(b.series, seriesDays) }
          : _omitKeys(b, ['series']);
      }
    }

    return {
      asOf: desk.asOf,
      stance: lineB.stance,
      paybackRedlineMonths: desk.paybackRedlineMonths,
      pricingByGpu: cards,
      realDealBasisByGpu: basisByGpu,
      termStructure: basis.termStructure,
      termStructureCheck: basis.termStructureCheck,
      vintageCannibalization: lineB.vintageCannibalization,
    };
  }

  if (name === 'get_gpu_availability') {
    const lineB = await loadDataJson('line_b.json', req);
    const gpu = String(params.gpu || 'ALL').toUpperCase();
    const b3 = lineB.b3Availability || {};
    const avail = b3.availability || {};
    const gap = b3.grabGpuGap || {};
    const ob = b3.orderbook || {};

    const filterMap = (m) => {
      if (!m || typeof m !== 'object') return {};
      if (gpu === 'ALL') return m;
      return m[gpu] ? { [gpu]: m[gpu] } : {};
    };

    return {
      asOfDate: avail.asOfDate,
      methodology: avail.methodology,
      historyDays: avail.historyDays,
      availabilityByGpu: filterMap(avail.cards),
      grabGpuScarcityGap: {
        startDate: gap.startDate,
        note: gap.note,
        latestByGpu: filterMap(gap.latestByGpu),
      },
      orderbookDepth: {
        primarySource: ob.primarySource,
        minOfferGate: ob.minOfferGate,
        latestByGpu: filterMap(ob.latestByGpu),
      },
    };
  }

  if (name === 'get_hyperscaler_capex_and_credit') {
    const lineB = await loadDataJson('line_b.json', req);
    const includeQuarterly = Boolean(params.include_quarterly);
    const includeDaCliff = params.include_da_cliff !== false;
    const hyp = lineB.b4b5Hyperscaler || {};
    const b6 = lineB.b6Credit || {};
    const cliff = lineB.depreciationCliff || {};

    const quarterly = Array.isArray(hyp.quarterly)
      ? (includeQuarterly ? hyp.quarterly : hyp.quarterly.slice(-8))
      : [];

    const out = {
      guardrails: [
        hyp.leaseSumForbiddenNote || MANDATORY_GUARDRAILS[0],
        MANDATORY_GUARDRAILS[1],
        MANDATORY_GUARDRAILS[2],
      ],
      hyperscalers: {
        big4ExOrclTtm: hyp.big4ExOrclTtm,
        big5Ttm: hyp.big5Ttm,
        orclStressBadge: hyp.orclStressBadge,
        guidance: hyp.guidance,
        leaseExposureByCompany: hyp.leaseExposureByCompany,
        quarterly,
      },
      creditAndNeoclouds: {
        asOf: b6.asOf,
        regime: b6.regime,
        spreads: _omitKeys(b6.spreads, ['series']),
        construction: _omitKeys(b6.construction, ['series']),
        neocloudDebt: b6.neocloudDebt,
        recentRegimeTransitions: Array.isArray(b6.regimeTransitions) ? b6.regimeTransitions.slice(-5) : [],
      },
    };

    if (includeDaCliff) {
      const defPath = cliff.defaultPath || 'consensus';
      const compactGroups = {};
      for (const [gk, gv] of Object.entries(cliff.groups || {})) {
        if (!gv || typeof gv !== 'object') continue;
        const paths = gv.paths || {};
        compactGroups[gk] = {
          ..._omitKeys(gv, ['paths']),
          defaultPathKey: defPath,
          defaultPath: paths[defPath] || null,
          availablePaths: Object.keys(paths),
        };
      }
      out.depreciationCliff = {
        anchorQuarter: cliff.anchorQuarter,
        assumptions: cliff.assumptions,
        defaultPath: defPath,
        defaultLifeYears: cliff.defaultLifeYears,
        groups: compactGroups,
        asc250Caveat: MANDATORY_GUARDRAILS[6],
      };
    }
    return out;
  }

  if (name === 'get_supply_chain_and_memory') {
    const lineA = await loadDataJson('line_a.json', req);
    const section = String(params.section || 'all').toLowerCase();
    const region = String(params.region || 'all').toLowerCase();
    const product = String(params.product || 'all').toLowerCase();

    const out = {
      stance: lineA.stance,
    };

    if (section === 'all' || section === 'taiwan') {
      const tw = lineA.taiwanSupplyChain || {};
      const linksSummary = {};
      for (const [lk, lv] of Object.entries(tw.links || {})) {
        linksSummary[lk] = _omitKeys(lv, ['series', 'companies', 'monthly', 'points']);
      }
      out.taiwanSupplyChain = {
        lastDataDate: tw.lastDataDate,
        latestCompositeMonth: tw.latestCompositeMonth,
        completeMonthCutoff: tw.completeMonthCutoff,
        summary: tw.summary,
        gmExpansionBreadth: tw.gmExpansionBreadth,
        links: linksSummary,
      };
    }

    if (section === 'all' || section === 'shipments') {
      const ship = lineA.epochShipments || {};
      const dcs = lineA.epochDataCenters || {};
      out.epochShipments = {
        latestQuarter: ship.latestQuarter,
        latestCompleteQuarter: ship.latestCompleteQuarter,
        latestNvidiaQuarter: ship.latestNvidiaQuarter,
        recentQuarters: Array.isArray(ship.quarters) ? ship.quarters.slice(-6) : [],
      };
      out.epochDataCenters = {
        asOfDate: dcs.asOfDate,
        totalCampusCount: dcs.totalCampusCount,
        scopeNote: dcs.scopeNote,
        summary: dcs.summary,
        topOwners: Array.isArray(dcs.topOwners) ? dcs.topOwners.slice(0, 10) : [],
      };
      out.siliconPowerMismatch = _omitKeys(lineA.siliconPowerMismatch, ['quarterlySeries', 'series']);
    }

    if (section === 'all' || section === 'grid_power') {
      out.a3GridPermitting = lineA.a3GridPermitting;
      out.gridStartsMomentum = lineA.gridStartsMomentum;
      out.a3PhysicalFriction = lineA.a3PhysicalFriction;
    }

    if (section === 'all' || section === 'sec_inventory') {
      const sec = lineA.secSupplyChain || {};
      out.secSupplyChain = {
        lastDataDate: sec.lastDataDate,
        summary: sec.summary,
        inventoryCompanies: ((sec.inventoryTab || {}).companies || []).map((c) => _omitKeys(c, ['series', 'quarterly', 'quarters', 'points'])),
        equipmentCompanies: ((sec.equipmentTab || {}).companies || []).map((c) => _omitKeys(c, ['series', 'quarterly', 'quarters', 'points'])),
      };
    }

    if (section === 'all' || section === 'memory_prices') {
      const a6 = lineA.a6MemoryPriceDesk || {};
      let rows = Array.isArray(a6.rows) ? a6.rows : [];
      if (region !== 'all') rows = rows.filter((r) => String(r.region || '').toLowerCase() === region);
      if (product !== 'all') rows = rows.filter((r) => String(r.product || '').toLowerCase() === product);
      out.memoryPricesA6 = {
        available: a6.available,
        asOfDate: a6.asOfDate,
        sourceStatus: a6.sourceStatus,
        headlineMetrics: a6.headlineMetrics,
        rowCount: rows.length,
        rows,
        pressLinks: a6.pressLinks || [],
      };
    }

    return out;
  }

  if (name === 'get_token_economics_and_margins') {
    const lineC = await loadDataJson('line_c.json', req);
    const gpu = String(params.gpu || 'B200').toUpperCase();
    const includeModels = params.include_models !== false;
    const includeRevisions = params.include_revisions !== false;
    const c1 = lineC.c1Scissors || {};
    const c2 = lineC.c2Profitability || {};
    const c3 = lineC.c3SpendBarbell || {};
    const rev = lineC.activePriceRevisions || {};

    const gpuCap = gpu.charAt(0) + gpu.slice(1).toLowerCase(); // B200 -> B200, H100 -> H100
    const hwHeadline = {
      gpu,
      headlineBasis: c2.headlineBasis,
      shareWeightedOwnedGm60Pct: c2[`shareWeighted${gpuCap}OwnedGm60Pct`],
      shareWeightedRentalGm60Pct: c2[`shareWeighted${gpuCap}RentalGm60Pct`],
      familyDedupedOwnedGm60Pct: c2[`familyDeduped${gpuCap}OwnedGm60Pct`],
      familyDedupedRentalGm60Pct: c2[`familyDeduped${gpuCap}RentalGm60Pct`],
      medianOwnedGm60Pct: c2[`median${gpuCap}OwnedGm60Pct`],
      medianRentalGm60Pct: c2[`median${gpuCap}RentalGm60Pct`],
      familySummary: (c2.familySummary || {})[gpu] || null,
    };

    const compactWindows = {};
    for (const [wk, wv] of Object.entries(c1.windows || {})) {
      compactWindows[wk] = _omitKeys(wv, ['series']);
    }

    const out = {
      stance: lineC.stance,
      c1Scissors: {
        asOfDate: c1.asOfDate,
        defaultWindow: c1.defaultWindow,
        windows: compactWindows,
        labLatest: c1.labLatest,
      },
      c2UnitEconomics: {
        openrouterLatestWeek: c2.openrouterLatestWeek,
        formula: c2.formula,
        costBenchmarks: c2.costBenchmarks,
        fixedPoolSpec: c2.fixedPoolSpec,
        headline: hwHeadline,
        ...(includeModels ? { models: c2.models || [] } : {}),
      },
      c3DemandAndDeflation: {
        latestWeek: c3.latestWeek,
        volume4wVsPrior4wPct: c3.volume4wVsPrior4wPct,
        priceTierBarbell: c3.priceTierBarbell,
        geoBarbell: c3.geoBarbell,
        impliedSpendMomentum: lineC.impliedSpendMomentum,
        deflationWaterfall: _omitKeys(lineC.c3DeflationWaterfall, ['series']),
      },
      c4bAppRoiAndPaybackBridge: {
        appRoiLedger: lineC.appRoiLedger,
        macroPaybackBridge: lineC.macroPaybackBridge,
      },
      c4cDeveloperSdkProxies: {
        asOf: (lineC.c4cEcosystem || {}).asOf,
        medianGrowth4wPct: (lineC.c4cEcosystem || {}).medianGrowth4wPct,
        trackedCount: (lineC.c4cEcosystem || {}).trackedCount,
        acceleratingCount: (lineC.c4cEcosystem || {}).acceleratingCount,
        scopeWarning: (lineC.c4cEcosystem || {}).scopeWarning || MANDATORY_GUARDRAILS[3],
      },
    };

    if (includeRevisions) {
      out.c4aApiPriceRevisions = {
        windowDays: rev.windowDays,
        asOf: rev.asOf,
        hikesCount: rev.hikesCount,
        cutsCount: rev.cutsCount,
        netBreadth: rev.netBreadth,
        totalRevisedModels: rev.totalRevisedModels,
        rows: Array.isArray(rev.rows) ? rev.rows.slice(0, 20) : [],
      };
    }

    return out;
  }

  if (name === 'get_cycle_diagnostics_and_scorecard') {
    const [sandbox, transitions] = await Promise.all([
      loadDataJson('sandbox.json', req),
      loadDataJson('transitions.json', req),
    ]);
    const statusFilter = String(params.status_filter || 'all').toLowerCase();
    const sc = sandbox.earningsFalsificationScorecard || {};
    let items = Array.isArray(sc.items) ? sc.items : [];
    if (statusFilter !== 'all') {
      items = items.filter((it) => String(it.status || '').toLowerCase() === statusFilter);
    }

    return {
      fractureCards: (sandbox.fractureCards || []).map((f) => _omitKeys(f, ['seriesA', 'seriesB'])),
      scarcityTransferMatrix: sandbox.scarcityTransferMatrix,
      earningsScorecard: {
        asOfDate: sc.asOfDate,
        titleZh: sc.titleZh,
        titleEn: sc.titleEn,
        summaryCounts: sc.summaryCounts,
        items,
      },
      recentTransitions: {
        historyWindowStart: transitions.historyWindowStart,
        historyWindowEnd: transitions.historyWindowEnd,
        totalEvents: transitions.totalEvents,
        latest10: Array.isArray(transitions.events) ? transitions.events.slice(0, 10) : [],
      },
    };
  }

  if (name === 'get_data_coverage_and_health') {
    const [coverage, manifest] = await Promise.all([
      loadDataJson('coverage.json', req),
      loadDataJson('manifest.json', req),
    ]);
    const lineFilter = String(params.line || 'all').toUpperCase();
    let indicators = Array.isArray(coverage.indicators) ? coverage.indicators : [];
    if (lineFilter !== 'ALL') {
      indicators = indicators.filter((ind) => String(ind.line || '').toUpperCase() === lineFilter);
    }

    return {
      generatedAt: coverage.generatedAt,
      lastRefreshAt: coverage.lastRefreshAt,
      dataAsOf: manifest.data_as_of,
      methodologyVersion: manifest.methodology_version,
      publishable: coverage.publishable,
      summary: coverage.summary,
      collectors: coverage.collectors,
      indicators,
      rejectedSourcesCount: Array.isArray(coverage.rejectedSources) ? coverage.rejectedSources.length : 0,
      mandatoryGuardrails: MANDATORY_GUARDRAILS,
    };
  }

  throw new Error(`Unknown tool: ${name}`);
}

async function readResource(uri, req) {
  if (uri === 'ai-compute://llms.txt') {
    const text = await loadPublicText('llms.txt', req);
    return { contents: [{ uri, mimeType: 'text/plain', text }] };
  }
  const allowed = {
    'ai-compute://data/manifest.json': 'manifest.json',
    'ai-compute://data/summary.json': 'summary.json',
    'ai-compute://data/coverage.json': 'coverage.json',
    'ai-compute://data/transitions.json': 'transitions.json',
  };
  const file = allowed[uri];
  if (!file) {
    throw new Error(`Unknown resource URI: ${uri}`);
  }
  const data = await loadDataJson(file, req);
  return {
    contents: [{ uri, mimeType: 'application/json', text: JSON.stringify(data, null, 2) }],
  };
}

function _rpcResult(id, result) {
  return { jsonrpc: '2.0', id, result };
}

function _rpcError(id, code, message, data) {
  const err = { code, message };
  if (data !== undefined) err.data = data;
  return { jsonrpc: '2.0', id: id === undefined ? null : id, error: err };
}

async function handleJsonRpcMessage(msg, req) {
  if (!msg || typeof msg !== 'object' || msg.jsonrpc !== '2.0' || typeof msg.method !== 'string') {
    return _rpcError(msg && msg.id, -32600, 'Invalid JSON-RPC 2.0 request');
  }

  const { id, method, params } = msg;
  const isNotification = id === undefined || id === null;

  // Notifications require no response body (Streamable HTTP returns 202)
  if (method === 'notifications/initialized' || method === 'notifications/cancelled') {
    return null;
  }

  if (method === 'ping') {
    return isNotification ? null : _rpcResult(id, {});
  }

  if (method === 'initialize') {
    const requested = params && typeof params.protocolVersion === 'string' ? params.protocolVersion : null;
    const protocolVersion =
      requested && SUPPORTED_PROTOCOL_VERSIONS.includes(requested)
        ? requested
        : SUPPORTED_PROTOCOL_VERSIONS[0];
    return _rpcResult(id, {
      protocolVersion,
      capabilities: {
        tools: { listChanged: false },
        resources: { subscribe: false, listChanged: false },
      },
      serverInfo: SERVER_INFO,
      instructions: SERVER_INSTRUCTIONS,
    });
  }

  if (method === 'tools/list') {
    return _rpcResult(id, { tools: TOOL_DEFINITIONS });
  }

  if (method === 'tools/call') {
    const toolName = params && typeof params.name === 'string' ? params.name : '';
    const toolArgs = params && params.arguments ? params.arguments : {};
    if (!toolName) {
      return _rpcError(id, -32602, 'Missing required parameter: name');
    }
    const exists = TOOL_DEFINITIONS.some((t) => t.name === toolName);
    if (!exists) {
      return _rpcError(id, -32602, `Unknown tool: ${toolName}`);
    }
    try {
      const payload = await executeTool(toolName, toolArgs, req);
      return _rpcResult(id, {
        content: [{ type: 'text', text: JSON.stringify(payload) }],
        structuredContent: payload,
        isError: false,
      });
    } catch (err) {
      return _rpcResult(id, {
        content: [{ type: 'text', text: `Error executing ${toolName}: ${err.message}` }],
        isError: true,
      });
    }
  }

  if (method === 'resources/list') {
    return _rpcResult(id, { resources: RESOURCE_DEFINITIONS });
  }

  if (method === 'resources/read') {
    const uri = params && typeof params.uri === 'string' ? params.uri : '';
    if (!uri) {
      return _rpcError(id, -32602, 'Missing required parameter: uri');
    }
    try {
      const resPayload = await readResource(uri, req);
      return _rpcResult(id, resPayload);
    } catch (err) {
      return _rpcError(id, -32602, err.message);
    }
  }

  if (isNotification) return null;
  return _rpcError(id, -32601, `Method not found: ${method}`);
}

function _setCors(res) {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, DELETE, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type, Accept, Mcp-Session-Id, MCP-Protocol-Version');
  res.setHeader('Access-Control-Expose-Headers', 'Mcp-Session-Id');
}

async function _readBody(req) {
  if (req.body !== undefined && req.body !== null) {
    if (typeof req.body === 'string') return JSON.parse(req.body);
    return req.body;
  }
  const chunks = [];
  for await (const chunk of req) {
    chunks.push(typeof chunk === 'string' ? Buffer.from(chunk) : chunk);
  }
  const raw = Buffer.concat(chunks).toString('utf8').trim();
  if (!raw) return null;
  return JSON.parse(raw);
}

async function handler(req, res) {
  _setCors(res);

  const method = (req.method || 'GET').toUpperCase();
  if (method === 'OPTIONS') {
    res.statusCode = 204;
    return res.end();
  }

  if (method === 'DELETE') {
    res.statusCode = 200;
    res.setHeader('Content-Type', 'application/json; charset=utf-8');
    return res.end(JSON.stringify({ ok: true, stateless: true }));
  }

  if (method === 'GET') {
    const origin = _originFromReq(req);
    const endpoint = `${origin}/api/mcp`;
    let meta = {};
    try {
      const summary = await loadDataJson('summary.json', req);
      meta = summary.meta || {};
    } catch (_) {
      meta = {};
    }
    res.statusCode = 200;
    res.setHeader('Content-Type', 'application/json; charset=utf-8');
    res.setHeader('Cache-Control', 'public, max-age=60, s-maxage=300');
    return res.end(
      JSON.stringify(
        {
          serverInfo: SERVER_INFO,
          transport: 'streamable-http',
          auth: 'none (public read-only)',
          protocolVersions: SUPPORTED_PROTOCOL_VERSIONS,
          endpoint,
          dataAsOf: meta.maxDate || meta.landscapeAsOf || null,
          generatedAt: meta.generatedAt || null,
          methodologyVersion: meta.methodologyVersion || null,
          tools: TOOL_DEFINITIONS.map((t) => ({ name: t.name, description: t.description })),
          resources: RESOURCE_DEFINITIONS.map((r) => ({ uri: r.uri, name: r.name })),
          quickStart: {
            claudeCode: `claude mcp add --transport http ai-compute-monitor ${endpoint}`,
            mcpJsonConfig: {
              mcpServers: {
                'ai-compute-monitor': {
                  type: 'http',
                  url: endpoint,
                },
              },
            },
          },
          mandatoryGuardrails: MANDATORY_GUARDRAILS,
        },
        null,
        2,
      ),
    );
  }

  if (method !== 'POST') {
    res.statusCode = 405;
    res.setHeader('Allow', 'GET, POST, DELETE, OPTIONS');
    res.setHeader('Content-Type', 'application/json; charset=utf-8');
    return res.end(JSON.stringify({ error: 'Method Not Allowed. Use POST for MCP JSON-RPC 2.0 or GET for discovery.' }));
  }

  let body;
  try {
    body = await _readBody(req);
  } catch (err) {
    res.statusCode = 400;
    res.setHeader('Content-Type', 'application/json; charset=utf-8');
    return res.end(JSON.stringify(_rpcError(null, -32700, `Parse error: ${err.message}`)));
  }

  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.setHeader('Cache-Control', 'no-store');

  if (Array.isArray(body)) {
    if (body.length === 0) {
      res.statusCode = 400;
      return res.end(JSON.stringify(_rpcError(null, -32600, 'Empty JSON-RPC batch')));
    }
    const responses = (await Promise.all(body.map((item) => handleJsonRpcMessage(item, req)))).filter(Boolean);
    if (responses.length === 0) {
      res.statusCode = 202;
      return res.end();
    }
    res.statusCode = 200;
    return res.end(JSON.stringify(responses));
  }

  const response = await handleJsonRpcMessage(body, req);
  if (response === null) {
    res.statusCode = 202;
    return res.end();
  }
  res.statusCode = 200;
  return res.end(JSON.stringify(response));
}

module.exports = handler;
module.exports.handleJsonRpcMessage = handleJsonRpcMessage;
module.exports.executeTool = executeTool;
module.exports.readResource = readResource;
module.exports.TOOL_DEFINITIONS = TOOL_DEFINITIONS;
module.exports.RESOURCE_DEFINITIONS = RESOURCE_DEFINITIONS;
