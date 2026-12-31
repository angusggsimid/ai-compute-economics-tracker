/**
 * AI Compute Economics Monitor — Public Read-Only MCP Server (Streamable HTTP)
 *
 * Zero-LLM-cost, zero-dependency institutional buy-side Model Context Protocol
 * (JSON-RPC 2.0) server hosted on Vercel (Node CommonJS).
 * Reads live automated JSON datasets from public/data/*.json and
 * public/data/price-index/*.json (bundled via vercel.json includeFiles, with
 * transparent HTTPS self-fetch fallback).
 *
 * Endpoint:
 *   GET  /api/mcp  -> Human/agent discovery JSON (13 tools, 4 prompts, resources,
 *                     resource templates, setup snippets, guardrails); returns 405
 *                     if Accept: text/event-stream per Streamable HTTP spec.
 *   POST /api/mcp  -> Streamable HTTP MCP JSON-RPC 2.0 (initialize, ping,
 *                     tools/list, tools/call, prompts/list, prompts/get,
 *                     resources/list, resources/templates/list, resources/read)
 */

'use strict';

const fs = require('fs');
const path = require('path');

const SERVER_INFO = {
  name: 'ai-compute-economics-monitor',
  version: '2.0.0',
  title: 'AI Compute Economics Monitor — Buy-Side Research MCP',
};

const SUPPORTED_PROTOCOL_VERSIONS = ['2025-03-26', '2024-11-05'];
const DEFAULT_SITE_URL = 'https://trackerv2-git-main-angusggsimids-projects.vercel.app';
const MAX_BODY_BYTES = 32 * 1024;
const MAX_BATCH_SIZE = 10;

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

// Map each tool to the indices of MANDATORY_GUARDRAILS relevant to its output
const TOOL_GUARDRAIL_INDICES = {
  get_macro_summary: [0, 1, 2, 3],
  get_gpu_pricing_and_basis: [4, 7],
  get_gpu_availability: [4],
  get_hyperscaler_capex_and_credit: [0, 1, 2, 6],
  get_supply_chain_and_memory: [5, 8],
  get_token_economics_and_margins: [3, 7, 8],
  get_cycle_diagnostics_and_scorecard: [0, 1, 2, 3, 6],
  get_data_coverage_and_health: [0, 1, 2, 3, 4, 5, 6, 7, 8],
  run_seesaw_stress_test: [7, 8],
  audit_external_claim: [0, 1, 2, 3, 5, 6, 7],
  get_provider_and_gpu_quotes: [4],
  compare_time_series: [3, 4, 6],
  get_regime_diff_and_changelog: [4, 1],
};

const SERVER_INSTRUCTIONS = [
  'AI Compute Economics Monitor provides 100% public, automated, read-only institutional buy-side intelligence across AI hardware supply chains (Line A), GPU rental pricing, availability, hyperscaler CAPEX/FCF & credit (Line B), and token pricing, inference unit economics & monetization (Line C).',
  'Workflow: start with get_macro_summary for the 30-second macro verdict, Dual-Horizon Compass (0-2Q vs 3-8Q), and 4 cycle clocks; use run_seesaw_stress_test for deterministic GPU rent vs app margin stress tests; use audit_external_claim to fact-check sell-side/media claims against live data; use get_provider_and_gpu_quotes, compare_time_series, and get_regime_diff_and_changelog for granular deep dives.',
  'Every tool response carries a _meta provenance envelope (dataAsOf, healthyCollectors/totalCollectors, degradedCollectors, guardrailsApplied).',
  'Mandatory semantic guardrails:',
  ...MANDATORY_GUARDRAILS.map((g, i) => `${i + 1}. ${g}`),
].join('\n');

// Canonical provider taxonomy matching engine/canonical_metrics.py
const TIER1_PROVIDERS = new Set([
  'coreweave', 'nebius', 'lambda', 'crusoe', 'runpod',
  'together', 'hyperstack', 'datacrunch', 'digitalocean',
]);
const HYPERSCALER_PROVIDERS = new Set(['aws', 'azure', 'gcp', 'oracle']);
const TIER2_PROVIDERS = new Set([
  'gmicloud', 'ovh', 'massedcompute', 'jarvislabs',
  'latitude', 'voltagepark', 'thundercompute', 'scaleway',
]);
const MARKETPLACE_PROVIDERS = new Set(['spheron', 'tensordock', 'lium']);

// Canonical Seesaw / Cluster Payback defaults matching engine/canonical_metrics.py & web/story.js
const SEESAW_DEFAULT_SPEC = {
  B200: { hwKey: 'b200', label: 'HGX B200', capexUsd: 70000, fixedOpexUsdHr: 0.65, ownedUsdHr: 3.31, fallbackLive: 8.99 },
  B300: { hwKey: 'b300', label: 'HGX B300', capexUsd: 82000, fixedOpexUsdHr: 0.65, ownedUsdHr: 3.77, fallbackLive: 10.49 },
  H200: { hwKey: 'h200', label: 'HGX H200', capexUsd: 52000, fixedOpexUsdHr: 0.50, ownedUsdHr: 2.65, fallbackLive: 5.40 },
  H100: { hwKey: 'h100', label: 'HGX H100', capexUsd: 45000, fixedOpexUsdHr: 0.50, ownedUsdHr: 2.35, fallbackLive: 4.46 },
};
const PAYBACK_REDLINE_MONTHS = 36;

const PRICE_INDEX_KNOWN_SLUGS = [
  'a100', 'b200', 'b300', 'gh200', 'h100', 'h200',
  'l40s', 'mi300x', 'rtx-4090', 'rtx-5090', 'rtx-pro-6000',
];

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

// ── File / Network Data Loading ──────────────────────────────────────────────

function _findExistingFile(candidates, relPath) {
  for (const dir of candidates) {
    const full = path.join(dir, relPath);
    if (fs.existsSync(full)) return full;
  }
  return null;
}

function _originFromReq(req) {
  if (!req || !req.headers) return DEFAULT_SITE_URL;
  const host = req.headers['x-forwarded-host'] || req.headers.host;
  if (!host) return DEFAULT_SITE_URL;
  const proto = req.headers['x-forwarded-proto']
    || (host.startsWith('localhost') || host.startsWith('127.0.0.1') ? 'http' : 'https');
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

async function loadPriceIndexGpuJson(gpuSlug, req) {
  const slug = String(gpuSlug || '').trim().toLowerCase();
  if (!/^[a-z0-9-]+$/.test(slug)) {
    throw new Error(`Invalid GPU slug "${gpuSlug}". Expected lowercase slug such as h100, h200, b200, b300, a100.`);
  }
  const relPath = path.join('price-index', `${slug}.json`);
  const localPath = _findExistingFile(DATA_DIR_CANDIDATES, relPath);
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
  const url = `${origin}/data/price-index/${slug}.json`;
  const cacheKey = `url:${url}`;
  const cached = _memCache.get(cacheKey);
  if (cached && Date.now() - cached.fetchedAt < CACHE_TTL_MS) {
    return cached.data;
  }
  const resp = await fetch(url, { headers: { Accept: 'application/json' } });
  if (!resp.ok) {
    throw new Error(
      `Unknown price-index GPU "${slug}" (HTTP ${resp.status}). Available slugs: ${PRICE_INDEX_KNOWN_SLUGS.join(', ')}.`,
    );
  }
  const parsed = await resp.json();
  _memCache.set(cacheKey, { fetchedAt: Date.now(), data: parsed });
  return parsed;
}

async function loadPublicText(filename, req) {
  const safeName = path.basename(filename);
  const localPath = _findExistingFile(PUBLIC_DIR_CANDIDATES, safeName);
  if (localPath) {
    const stat = fs.statSync(localPath);
    const cacheKey = `text:${localPath}`;
    const cached = _memCache.get(cacheKey);
    if (cached && cached.mtimeMs === stat.mtimeMs) {
      return cached.data;
    }
    const text = fs.readFileSync(localPath, 'utf8');
    _memCache.set(cacheKey, { mtimeMs: stat.mtimeMs, data: text });
    return text;
  }
  const origin = _originFromReq(req);
  const url = `${origin}/${safeName}`;
  const cacheKey = `texturl:${url}`;
  const cached = _memCache.get(cacheKey);
  if (cached && Date.now() - cached.fetchedAt < CACHE_TTL_MS) {
    return cached.data;
  }
  const resp = await fetch(url);
  if (!resp.ok) {
    throw new Error(`Failed to fetch ${safeName}: HTTP ${resp.status}`);
  }
  const text = await resp.text();
  _memCache.set(cacheKey, { fetchedAt: Date.now(), data: text });
  return text;
}

// ── Small Pure Helpers ───────────────────────────────────────────────────────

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

function _num(v, fallback) {
  const n = Number(v);
  return (v !== null && v !== undefined && v !== '' && Number.isFinite(n)) ? n : fallback;
}

function _round(v, digits) {
  if (typeof v !== 'number' || !Number.isFinite(v)) return null;
  const factor = 10 ** digits;
  const r = Math.round(v * factor) / factor;
  return Object.is(r, -0) ? 0 : r;
}

function _median(values) {
  const clean = (values || []).filter((v) => typeof v === 'number' && Number.isFinite(v)).sort((a, b) => a - b);
  if (!clean.length) return null;
  const mid = Math.floor(clean.length / 2);
  return clean.length % 2 === 1 ? clean[mid] : (clean[mid - 1] + clean[mid]) / 2;
}

function _classifyProviderTier(providerId, market) {
  const pid = String(providerId || '').toLowerCase().trim();
  if (TIER1_PROVIDERS.has(pid)) return 'tier1';
  if (HYPERSCALER_PROVIDERS.has(pid)) return 'hyperscaler';
  if (TIER2_PROVIDERS.has(pid)) return 'tier2';
  if (MARKETPLACE_PROVIDERS.has(pid) || String(market || '').toLowerCase() === 'marketplace') return 'marketplace';
  return 'other';
}

function _parseIsoDateMs(dateStr) {
  if (!dateStr || typeof dateStr !== 'string') return null;
  const s = dateStr.trim();
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) {
    const t = Date.parse(`${s}T00:00:00Z`);
    return Number.isFinite(t) ? t : null;
  }
  if (/^\d{4}-\d{2}$/.test(s)) {
    const t = Date.parse(`${s}-01T00:00:00Z`);
    return Number.isFinite(t) ? t : null;
  }
  const qMatch = /^(\d{2})Q([1-4])$/.exec(s);
  if (qMatch) {
    const yr = 2000 + Number(qMatch[1]);
    const month = String((Number(qMatch[2]) - 1) * 3 + 1).padStart(2, '0');
    const t = Date.parse(`${yr}-${month}-01T00:00:00Z`);
    return Number.isFinite(t) ? t : null;
  }
  return null;
}

function _isoDateShiftDays(isoDay, deltaDays) {
  const ms = _parseIsoDateMs(isoDay);
  if (ms === null) return null;
  return new Date(ms + deltaDays * 86400 * 1000).toISOString().slice(0, 10);
}

function _downsamplePoints(points, maxPoints) {
  if (!Array.isArray(points) || points.length <= maxPoints) return points || [];
  if (maxPoints <= 2) return [points[0], points[points.length - 1]];
  const out = [];
  const step = (points.length - 1) / (maxPoints - 1);
  let lastIdx = -1;
  for (let i = 0; i < maxPoints; i += 1) {
    const idx = i === maxPoints - 1 ? points.length - 1 : Math.round(i * step);
    if (idx !== lastIdx) {
      out.push(points[idx]);
      lastIdx = idx;
    }
  }
  return out;
}

function _shortModelName(raw) {
  const s = String(raw || '').trim();
  if (!s) return '—';
  const idx = s.indexOf(':');
  const clean = idx >= 0 ? s.slice(idx + 1).trim() : s;
  return clean.replace(/\s+20\d{6}$/, '');
}

// ── Uniform Provenance & Guardrail Envelope (_meta) ──────────────────────────

async function buildProvenanceMeta(toolName, req, extraGuardrails) {
  let summary = {};
  let coverage = {};
  try {
    [summary, coverage] = await Promise.all([
      loadDataJson('summary.json', req),
      loadDataJson('coverage.json', req),
    ]);
  } catch (_) {
    // Best-effort fallback if a dataset fails during partial local runs
  }

  const meta = summary.meta || {};
  const covSummary = coverage.summary || {};
  const collectors = Array.isArray(coverage.collectors) ? coverage.collectors : [];
  const degradedCollectors = collectors
    .filter((c) => c && c.healthy === false)
    .map((c) => c.source || c.name || 'unknown');
  const totalCollectors = covSummary.totalCollectors != null ? covSummary.totalCollectors : collectors.length;
  const healthyCollectors = covSummary.healthyCollectors != null
    ? covSummary.healthyCollectors
    : collectors.filter((c) => c && c.healthy !== false).length;

  const idxs = TOOL_GUARDRAIL_INDICES[toolName] || [0, 1, 2, 3];
  const guardrailsApplied = [];
  const seen = new Set();
  for (const idx of idxs) {
    const g = MANDATORY_GUARDRAILS[idx];
    if (g && !seen.has(g)) {
      seen.add(g);
      guardrailsApplied.push(g);
    }
  }
  for (const g of extraGuardrails || []) {
    if (g && !seen.has(g)) {
      seen.add(g);
      guardrailsApplied.push(g);
    }
  }

  return {
    dataAsOf: meta.maxDate || meta.landscapeAsOf || null,
    generatedAt: meta.generatedAt || coverage.generatedAt || null,
    healthyCollectors,
    totalCollectors,
    degradedCollectors,
    tool: toolName,
    guardrailsApplied,
  };
}

// ── Tool Definitions (13 Read-Only Tools) ────────────────────────────────────

const READ_ONLY_ANNOTATIONS = {
  readOnlyHint: true,
  destructiveHint: false,
  idempotentHint: true,
  openWorldHint: false,
};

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
    annotations: READ_ONLY_ANNOTATIONS,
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
    annotations: READ_ONLY_ANNOTATIONS,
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
    annotations: READ_ONLY_ANNOTATIONS,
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
    annotations: READ_ONLY_ANNOTATIONS,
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
    annotations: READ_ONLY_ANNOTATIONS,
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
    annotations: READ_ONLY_ANNOTATIONS,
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
          enum: ['all', 'redline', 'watch', 'healthy', 'falsified', 'intact'],
          description: 'Filter S4 earnings scorecard items by live status (default: all; redline maps to falsified, healthy maps to intact).',
          default: 'all',
        },
      },
      additionalProperties: false,
    },
    annotations: READ_ONLY_ANNOTATIONS,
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
    annotations: READ_ONLY_ANNOTATIONS,
  },
  {
    name: 'run_seesaw_stress_test',
    description:
      'Run the deterministic Scene 05 Compute-vs-App Seesaw stress-test simulator matching canonical C2/B1 math: cloud 36-month payback redline, share-weighted & family-deduped open-weight rental GM, closed-form weighted breakeven rent ceiling, win-win rent corridor, per-model P&L breakdown, and regime verdict.',
    inputSchema: {
      type: 'object',
      properties: {
        gpu: {
          type: 'string',
          enum: ['B200', 'B300', 'H200', 'H100'],
          description: 'Target GPU vintage to stress test (default: B200).',
          default: 'B200',
        },
        rent_usd_hr: {
          type: 'number',
          minimum: 0.1,
          maximum: 50,
          description: 'Optional hourly GPU rental price override ($/GPU-hr). Defaults to live Tier-1 on-demand median.',
        },
        utilization_pct: {
          type: 'number',
          minimum: 30,
          maximum: 95,
          description: 'Optional cluster utilization (%) override (30-95). When omitted, uses canonical 70% for cloud payback and 60% for app inference GM (also reports 60% matched cloud payback). When specified, applies that exact utilization to both cloud and app pans.',
        },
        capex_per_gpu_usd: {
          type: 'number',
          minimum: 5000,
          maximum: 300000,
          description: 'Optional all-in CapEx per GPU override (USD). Defaults to canonical cluster spec (B200 $70k, B300 $82k, H200 $52k, H100 $45k).',
        },
      },
      additionalProperties: false,
    },
    annotations: READ_ONLY_ANNOTATIONS,
  },
  {
    name: 'audit_external_claim',
    description:
      'Skeptical buy-side fact-checker (100% deterministic, zero LLM hallucination). Routes an external sell-side, media, or research claim to live quantitative evidence across summary, line_a, line_b, line_c, sandbox, and coverage, returning verdictHint, supportingSignals, contradictingSignals, blindSpots, and applicableGuardrails.',
    inputSchema: {
      type: 'object',
      properties: {
        claim: {
          type: 'string',
          minLength: 3,
          maxLength: 800,
          description: 'The external thesis or factual claim to audit against live monitor data.',
        },
        topic: {
          type: 'string',
          enum: ['auto', 'gpu_rent', 'capex_fcf', 'app_margins', 'supply_memory', 'power_grid', 'credit'],
          description: 'Optional domain routing override (default: auto keyword/topic router).',
          default: 'auto',
        },
      },
      required: ['claim'],
      additionalProperties: false,
    },
    annotations: READ_ONLY_ANNOTATIONS,
  },
  {
    name: 'get_provider_and_gpu_quotes',
    description:
      'Granular provider/SKU GPU quote lookup across prices.json, price-index.json, and providers.json with tier classification (tier1/tier2/hyperscaler/marketplace), billing mode filter (on_demand/spot), price sorting, and per-provider summary statistics.',
    inputSchema: {
      type: 'object',
      properties: {
        gpu: {
          type: 'string',
          description: 'Filter by GPU family/card_id (e.g. ALL, B200, B300, H200, H100, A100, L40S, MI300X, GH200, RTX 4090, RTX 5090, RTX PRO 6000; default: ALL).',
          default: 'ALL',
        },
        provider: {
          type: 'string',
          description: 'Optional case-insensitive provider name or slug filter (e.g. coreweave, lambda, nebius, aws, runpod).',
        },
        tier: {
          type: 'string',
          enum: ['all', 'tier1', 'tier2', 'hyperscaler', 'marketplace', 'other'],
          description: 'Filter by canonical provider tier (default: all).',
          default: 'all',
        },
        billing_mode: {
          type: 'string',
          enum: ['all', 'on_demand', 'spot'],
          description: 'Filter by billing mode: all, on_demand, or spot (default: all).',
          default: 'all',
        },
        in_stock_only: {
          type: 'boolean',
          description: 'Keep only live quoted listings and attach B3 GPU-level in-stock & GrabGPU scarcity context (default: false).',
          default: false,
        },
        sort_by: {
          type: 'string',
          enum: ['price_asc', 'price_desc'],
          description: 'Sort matched quotes by USD/GPU-hr ascending or descending (default: price_asc).',
          default: 'price_asc',
        },
        limit: {
          type: 'integer',
          minimum: 1,
          maximum: 50,
          description: 'Max quote rows to return (default: 20, max: 50).',
          default: 20,
        },
      },
      additionalProperties: false,
    },
    annotations: READ_ONLY_ANNOTATIONS,
  },
  {
    name: 'compare_time_series',
    description:
      'Extract compact aligned time series and period deltas (start, end, min, max, deltaPct, optional base-100 rebasing, clean downsampling) from sandbox.json, line_b.json, and line_c.json using built-in cross-line presets or custom series_ids.',
    inputSchema: {
      type: 'object',
      properties: {
        preset: {
          type: 'string',
          enum: ['compute_vs_token', 'supply_vs_rent', 'gpu_vintages', 'custom'],
          description: 'Series bundle preset (default: compute_vs_token). Use custom with series_ids to pick arbitrary series.',
          default: 'compute_vs_token',
        },
        series_ids: {
          type: 'array',
          items: { type: 'string' },
          maxItems: 8,
          description: 'Optional list of series IDs (used when preset=custom or to override a preset). Example IDs: gpu:B200, gpu:H100, line_b:ornn_b200, line_c:us3_otpi, line_c:openrouter_vol, line_a:taiwan_3m_yoy, line_b:credit_ccc_oas, line_c:scissors_ratio.',
        },
        window_days: {
          type: 'integer',
          minimum: 7,
          maximum: 365,
          description: 'Lookback window in calendar days from each series latest date (default: 90, max: 365).',
          default: 90,
        },
        rebase_to_100: {
          type: 'boolean',
          description: 'Rebase strictly positive level series to 100 at window start for direct comparison (default: true). Signed YoY/rate series preserve raw values.',
          default: true,
        },
        max_points: {
          type: 'integer',
          minimum: 5,
          maximum: 120,
          description: 'Maximum points per series after clean uniform downsampling preserving endpoints (default: 60, max: 120).',
          default: 60,
        },
      },
      additionalProperties: false,
    },
    annotations: READ_ONLY_ANNOTATIONS,
  },
  {
    name: 'get_regime_diff_and_changelog',
    description:
      'Get the live "What Changed" diff and audited state transition trail across transitions.json (thesis clocks & credit regime), changelog.json (weekly GPU supply price index revisions), and summary.json (7D What Changed & industry events).',
    inputSchema: {
      type: 'object',
      properties: {
        days: {
          type: 'integer',
          minimum: 1,
          maximum: 180,
          description: 'Lookback window in calendar days from latest dataAsOf (default: 14, max: 180).',
          default: 14,
        },
        category: {
          type: 'string',
          enum: ['all', 'thesis_clock', 'credit_regime', 'pricing_changelog'],
          description: 'Filter timeline events by category (default: all).',
          default: 'all',
        },
        limit: {
          type: 'integer',
          minimum: 1,
          maximum: 60,
          description: 'Maximum timeline entries to return (default: 25, max: 60).',
          default: 25,
        },
      },
      additionalProperties: false,
    },
    annotations: READ_ONLY_ANNOTATIONS,
  },
];

// ── Prompt Definitions (4 Built-in MCP Prompts) ──────────────────────────────

const PROMPT_DEFINITIONS = [
  {
    name: 'weekly_buy_side_briefing',
    description: 'Generate an institutional buy-side weekly AI Compute Economics IC briefing grounded strictly in live monitor data.',
    arguments: [
      {
        name: 'lang',
        description: 'Output language: zh or en (default: zh).',
        required: false,
      },
    ],
  },
  {
    name: 'fact_check_sell_side_report',
    description: 'Skeptically fact-check a sell-side, media, or newsletter claim against live AI Compute Economics Monitor evidence.',
    arguments: [
      {
        name: 'claim',
        description: 'The exact claim or thesis statement to verify.',
        required: true,
      },
      {
        name: 'source_name',
        description: 'Optional name of the report, broker, or author (e.g. "Sell-Side GPU Note").',
        required: false,
      },
      {
        name: 'lang',
        description: 'Output language: zh or en (default: zh).',
        required: false,
      },
    ],
  },
  {
    name: 'gpu_unit_economics_deep_dive',
    description: 'Run a full GPU vintage unit-economics & cloud-vs-app seesaw deep dive (payback redline, breakeven rent, owned vs rented GM, provider quotes).',
    arguments: [
      {
        name: 'gpu',
        description: 'GPU vintage: B200, B300, H200, or H100 (default: B200).',
        required: false,
      },
      {
        name: 'target_rent_usd_hr',
        description: 'Optional stress-test rental rate ($/GPU-hr) to model alongside live Tier-1 median.',
        required: false,
      },
    ],
  },
  {
    name: 'earnings_season_redline_check',
    description: 'Audit upcoming or just-reported AI compute earnings against the Q1-Q8 falsification scorecard, Big-4/Big-5 cash flow, D&A cliff, and Neocloud credit redlines.',
    arguments: [
      {
        name: 'company',
        description: 'Optional ticker or company focus (e.g. MSFT, AMZN, GOOGL, META, ORCL, CRWV, NVDA, TSMC).',
        required: false,
      },
      {
        name: 'lang',
        description: 'Output language: zh or en (default: zh).',
        required: false,
      },
    ],
  },
];

function getPrompt(name, args) {
  const params = args && typeof args === 'object' ? args : {};
  const guardrailsBlock = MANDATORY_GUARDRAILS.map((g, i) => `${i + 1}. ${g}`).join('\n');

  if (name === 'weekly_buy_side_briefing') {
    const lang = String(params.lang || 'zh').toLowerCase() === 'en' ? 'en' : 'zh';
    const text = lang === 'en'
      ? [
        'Act as a senior buy-side TMT / AI infrastructure analyst preparing this week\'s Investment Committee (IC) briefing using ONLY live data from the AI Compute Economics Monitor MCP tools.',
        '',
        'Required tool calls (execute before writing):',
        '1. `get_macro_summary` — Dual-Horizon Compass (0-2Q vs 3-8Q), 4 cycle clocks, and 7D What Changed.',
        '2. `get_regime_diff_and_changelog` (`days: 14`) — audited thesis/credit transitions and weekly GPU index moves.',
        '3. `get_cycle_diagnostics_and_scorecard` — F1-F4 Cycle Fractures, S1 Scarcity Transfer Matrix, and Q1-Q8 Earnings Redlines.',
        '4. `get_gpu_pricing_and_basis` (`gpu: "ALL"`) and `get_token_economics_and_margins` (`gpu: "B200"`).',
        '5. `get_hyperscaler_capex_and_credit` (`include_da_cliff: true`) and `get_supply_chain_and_memory` (`section: "all"`).',
        '',
        'Structure your IC briefing cleanly:',
        '- **30-Second Verdict & Dual-Horizon Tension**: 0-2Q spot execution vs 3-8Q capital/credit strain.',
        '- **What Changed (Last 7-14 Days)**: audited clock shifts, repricing breadth, and credit spread deltas.',
        '- **Three-Line Evidence Table (Line A / Line B / Line C)**: exact numbers with `asOf` dates.',
        '- **Top Cycle Fractures (F1-F4) & Q1-Q8 Falsification Watchlist**: highlight any `falsified` / `watch` redlines.',
        '- **Data Health & Blind Spots**: cite `_meta.dataAsOf`, `_meta.healthyCollectors`/`_meta.totalCollectors`, and any degraded collectors.',
        '',
        'Mandatory guardrails (strictly obey):',
        guardrailsBlock,
      ].join('\n')
      : [
        '你是一位资深买方 TMT / AI 基础设施研究员，请仅依据 AI Compute Economics Monitor MCP 工具返回的实时数据，撰写本周投委会（IC）周报。',
        '',
        '动笔前必须依次调用以下工具：',
        '1. `get_macro_summary` — 获取双周期罗盘（0-2Q 短期交付 vs 3-8Q 资本/信用承压）、四时钟与 7D 异动。',
        '2. `get_regime_diff_and_changelog`（`days: 14`）— 获取近两周经审计的状态跃迁与周度 GPU 租金变更。',
        '3. `get_cycle_diagnostics_and_scorecard` — 获取 F1-F4 撕裂卡、S1 稀缺传递矩阵与 Q1-Q8 财报证伪计分卡。',
        '4. `get_gpu_pricing_and_basis`（`gpu: "ALL"`）与 `get_token_economics_and_margins`（`gpu: "B200"`）。',
        '5. `get_hyperscaler_capex_and_credit`（`include_da_cliff: true`）与 `get_supply_chain_and_memory`（`section: "all"`）。',
        '',
        '周报输出结构：',
        '- **30 秒核心定调与双周期张力**：明确区分 0-2Q 现货景气与 3-8Q 现金流/折旧/信用约束。',
        '- **近 7-14 天关键变化**：仅列经审计的时钟跃迁、实成交/挂牌背离与信用利差变动。',
        '- **三线硬数据速览（主线 A / B / C）**：全部附精确截止日期，严禁编造或混用口径。',
        '- **核心撕裂点（F1-F4）与 Q1-Q8 红线清单**：突出已触发红线/预警项及下阶段证伪点。',
        '- **数据健康与盲区披露**：注明 `_meta.dataAsOf`、`healthyCollectors/totalCollectors` 及降级源（如有）。',
        '',
        '必须严格遵守的语义防线：',
        guardrailsBlock,
      ].join('\n');
    return {
      description: 'Weekly buy-side AI Compute Economics IC briefing workflow.',
      messages: [{ role: 'user', content: { type: 'text', text } }],
    };
  }

  if (name === 'fact_check_sell_side_report') {
    const claim = String(params.claim || '').trim();
    if (!claim) {
      throw new Error('Missing required prompt argument: claim');
    }
    const sourceName = String(params.source_name || '').trim() || 'External Report';
    const lang = String(params.lang || 'zh').toLowerCase() === 'en' ? 'en' : 'zh';
    const text = lang === 'en'
      ? [
        `Act as a skeptical buy-side research auditor. Fact-check the following external claim from "${sourceName}" using live evidence from the AI Compute Economics Monitor MCP server:`,
        '',
        `Claim: "${claim}"`,
        '',
        'Required verification steps:',
        '1. Call `audit_external_claim` with `{ "claim": <claim>, "topic": "auto" }` to retrieve deterministic supporting signals, contradicting signals, blindSpots, and applicableGuardrails.',
        '2. Follow up with 1-2 targeted deep-dive tools depending on topic (e.g., `run_seesaw_stress_test` for GPU rent/margin claims, `compare_time_series` for trend claims, `get_hyperscaler_capex_and_credit` for CAPEX/FCF/credit claims, or `get_supply_chain_and_memory` for upstream supply/memory/power claims).',
        '3. Output a structured verification memo containing: (a) Verdict (Supported / Partially Supported / Contradicted / Scope-Bounded), (b) Supporting Live Evidence with exact dates & values, (c) Contradicting / Counter-Evidence, (d) Methodological Traps & Blind Spots, and (e) What Would Falsify the Verdict Next.',
        '',
        'Mandatory guardrails (never violate):',
        guardrailsBlock,
      ].join('\n')
      : [
        `你是一位持怀疑态度的买方投研审计员。请利用 AI Compute Economics Monitor MCP 工具中的实时底表，逐条核查来自「${sourceName}」的外部观点：`,
        '',
        `待核查论断：「${claim}」`,
        '',
        '核查执行步骤：',
        '1. 首先调用 `audit_external_claim`（传入该论断，`topic: "auto"`），提取确定性支持信号、反证信号、已知盲区与适用防线。',
        '2. 按论断所属领域追调 1-2 个专项工具（如涉及租金/推理毛利调用 `run_seesaw_stress_test`；涉及趋势对比调用 `compare_time_series`；涉及大厂现金流/信用调用 `get_hyperscaler_capex_and_credit`；涉及供应链/存储/电力调用 `get_supply_chain_and_memory`）。',
        '3. 输出结构化核查备忘录：(a) 核查结论（实测支持 / 局部成立·存在分化 / 与实测相悖 / 超出公开口径边界）；(b) 正面实测证据（附数值与截止日）；(c) 反面证据与分歧点；(d) 口径陷阱与监测盲区；(e) 下一步证伪观察指标。',
        '',
        '必须严格遵守的语义防线：',
        guardrailsBlock,
      ].join('\n');
    return {
      description: `Skeptical buy-side fact-check workflow for "${sourceName}".`,
      messages: [{ role: 'user', content: { type: 'text', text } }],
    };
  }

  if (name === 'gpu_unit_economics_deep_dive') {
    const rawGpu = String(params.gpu || 'B200').toUpperCase();
    const gpu = SEESAW_DEFAULT_SPEC[rawGpu] ? rawGpu : 'B200';
    const targetRent = params.target_rent_usd_hr != null && params.target_rent_usd_hr !== ''
      ? Number(params.target_rent_usd_hr)
      : null;
    const rentStep = Number.isFinite(targetRent) && targetRent > 0
      ? `2. Call \`run_seesaw_stress_test\` again with \`{ "gpu": "${gpu}", "rent_usd_hr": ${targetRent}, "utilization_pct": 60 }\` AND \`{ "gpu": "${gpu}", "rent_usd_hr": ${targetRent}, "utilization_pct": 70 }\` to model the target rent scenario.`
      : `2. Call \`run_seesaw_stress_test\` across a sensitivity grid for ${gpu} (e.g., 50%, 60%, 70% utilization and -20% / -35% negotiated rent discounts) to map where payback crosses the 36-month redline and where app GM flips sign.`;
    const text = [
      `Conduct an institutional GPU unit-economics deep dive on **HGX ${gpu}** using the AI Compute Economics Monitor MCP tools.`,
      '',
      'Required tool calls:',
      `1. Call \`run_seesaw_stress_test\` with \`{ "gpu": "${gpu}" }\` for the canonical baseline (70% cloud payback / 60% app rental GM) and closed-form breakeven rent ceiling.`,
      rentStep,
      `3. Call \`get_gpu_pricing_and_basis\` (\`gpu: "${gpu}"\`) and \`get_provider_and_gpu_quotes\` (\`gpu: "${gpu}"\`, \`sort_by: "price_asc"\`, \`limit: 20\`) to inspect Tier-1 vs marketplace dispersion, Ornn real-deal basis, and spot discounts.`,
      `4. Call \`get_token_economics_and_margins\` (\`gpu: "${gpu}"\`) to inspect owned vs rented GM spread, family-deduped profitability, and fixed-pool idle drag.`,
      `5. Call \`compare_time_series\` (\`preset: "gpu_vintages"\`, \`window_days: 90\`) to compare ${gpu} pricing trajectory vs sibling vintages.`,
      '',
      'Deliverables in your response:',
      '- Cloud Landlord P&L: hourly net cash flow, payback months at 60%/70%/80% utilization vs 36-month redline, and minimum viable rent for 36M payback.',
      '- App / Inference Layer P&L: share-weighted & family-deduped rental GM, owned cluster cost moat, per-model breakdown, and closed-form breakeven rent ceiling.',
      '- Win-Win Corridor vs Structural Squeeze diagnosis & multi-vintage cannibalization impact.',
      '- Explicit assumptions & caveats (including Hopper residual value in training/fine-tuning if evaluating H100/H200).',
      '',
      'Mandatory guardrails:',
      guardrailsBlock,
    ].join('\n');
    return {
      description: `GPU unit-economics & Seesaw stress-test deep dive for ${gpu}.`,
      messages: [{ role: 'user', content: { type: 'text', text } }],
    };
  }

  if (name === 'earnings_season_redline_check') {
    const company = String(params.company || '').trim();
    const lang = String(params.lang || 'zh').toLowerCase() === 'en' ? 'en' : 'zh';
    const focusEn = company ? `with primary focus on **${company}**` : 'across Big-4/Big-5 Hyperscalers, listed Neoclouds, and upstream hardware suppliers';
    const focusZh = company ? `（重点聚焦 **${company}**）` : '（全面覆盖 Big-4/Big-5 云巨头、上市 Neocloud 与上游硬件链）';
    const text = lang === 'en'
      ? [
        `Prepare an earnings-season redline audit ${focusEn} using live data from the AI Compute Economics Monitor MCP server.`,
        '',
        'Required tool calls:',
        '1. `get_cycle_diagnostics_and_scorecard` (`status_filter: "all"`) — pull all 8 Q1-Q8 earnings falsification items and F1-F4 fractures.',
        '2. `get_hyperscaler_capex_and_credit` (`include_quarterly: true`, `include_da_cliff: true`) — check Big-4 ex-ORCL vs Big-5 TTM FCF/CAPEX, single-quarter vs TTM separation, per-issuer lease commitments, 8Q D&A cliff, and Neocloud debt.',
        '3. `get_supply_chain_and_memory` (`section: "sec_inventory"`) and `get_supply_chain_and_memory` (`section: "taiwan"`).',
        '4. `get_token_economics_and_margins` (`gpu: "B200"`) — inspect C4b App ROI ledger and macro payback bridge.',
        '',
        'Deliverables:',
        '- Q1-Q8 Scorecard Status Table (`falsified` / `watch` / `intact`) with live readings and exact falsification thresholds.',
        '- Single-Quarter vs TTM FCF/CAPEX bridge (explicitly separated!) and 8Q prospective D&A cliff sensitivity (noting ASC 250-10-45-17 prospective treatment).',
        '- Per-issuer off-balance-sheet lease risk (NEVER summed across issuers) and Neocloud leverage strictly isolated from Big-4 balance sheets.',
        '- Top 3 earnings-call questions / numbers that would flip the current regime.',
        '',
        'Mandatory guardrails:',
        guardrailsBlock,
      ].join('\n')
      : [
        `请基于 AI Compute Economics Monitor MCP 实时数据，输出一份财报季红线核验备忘录${focusZh}。`,
        '',
        '必须依次调用以下工具：',
        '1. `get_cycle_diagnostics_and_scorecard`（`status_filter: "all"`）— 获取 Q1-Q8 财报证伪计分卡与 F1-F4 撕裂卡。',
        '2. `get_hyperscaler_capex_and_credit`（`include_quarterly: true`, `include_da_cliff: true`）— 核验 Big-4 (ex-ORCL) 与 Big-5 TTM/单季 FCF、分家表外租赁、未来 8 季经济折旧悬崖及 Neocloud 债务。',
        '3. `get_supply_chain_and_memory`（`section: "sec_inventory"` 与 `section: "taiwan"`）— 核验上游库存 DIO、WFE/电力设备订单与台系毛利率广度。',
        '4. `get_token_economics_and_margins`（`gpu: "B200"`）— 核验 C4b 应用层 ROI 账本与宏观回本桥。',
        '',
        '交付结构：',
        '- **Q1-Q8 红线状态表**：明确标注已证伪（`falsified`）、预警（`watch`）、未破（`intact`）项及具体阈值。',
        '- **现金流与折旧拆解**：严格区分单季 FCF% 与 TTM 4 季滚动口径；说明 3Y/4Y 折旧敏感性属于前瞻压力测试而非 GAAP 追溯重述。',
        '- **资产负债表隔离审查**：逐家列示表外租赁承诺（严禁跨家加总），并将上市 Neocloud 债务与 Big-4 资产负债表彻底隔离。',
        '- **财报电话会最关键的 3 个证伪问题**。',
        '',
        '必须严格遵守的语义防线：',
        guardrailsBlock,
      ].join('\n');
    return {
      description: `Earnings-season Q1-Q8 redline verification workflow${company ? ` (${company})` : ''}.`,
      messages: [{ role: 'user', content: { type: 'text', text } }],
    };
  }

  throw new Error(`Unknown prompt: ${name}`);
}

// ── Resources & Resource Templates ───────────────────────────────────────────

const RESOURCE_DEFINITIONS = [
  {
    uri: 'ai-compute://llms.txt',
    name: 'llms.txt — Machine-Readable Contract & Guardrails',
    description: 'Live-dated AI agent contract, endpoint catalog, and mandatory semantic guardrails.',
    mimeType: 'text/plain',
  },
  {
    uri: 'ai-compute://feed.xml',
    name: 'feed.xml — Atom/RSS Regime & Event Feed',
    description: 'Live Atom/RSS feed of macro thesis updates, clock transitions, and official compute events.',
    mimeType: 'application/xml',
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
  {
    uri: 'ai-compute://data/sandbox.json',
    name: 'sandbox.json — Cross-Line Series, Fractures & Scorecard',
    description: 'Cross-line comparative time series, F1-F4 Cycle Fracture Cards, S1 Scarcity Matrix, and Q1-Q8 Earnings Scorecard.',
    mimeType: 'application/json',
  },
  {
    uri: 'ai-compute://data/providers.json',
    name: 'providers.json — GPU Cloud Provider Directory',
    description: 'Complete directory of tracked GPU cloud & marketplace providers, supported cards, markets, and cheapest quotes.',
    mimeType: 'application/json',
  },
];

const RESOURCE_TEMPLATE_DEFINITIONS = [
  {
    uriTemplate: 'ai-compute://data/price-index/{gpu}.json',
    name: 'GPU Weekly & Monthly Price Index by Card',
    description:
      'Chain-linked weekly and fixed-panel monthly GPU supply price index for a specific GPU slug (e.g. h100, h200, b200, b300, a100, gh200, l40s, mi300x, rtx-4090, rtx-5090, rtx-pro-6000).',
    mimeType: 'application/json',
  },
];

// ── New Analytical Tool Implementations (#9 - #13) ───────────────────────────

async function _execSeesawStressTest(params, req) {
  const [lineB, lineC] = await Promise.all([
    loadDataJson('line_b.json', req),
    loadDataJson('line_c.json', req),
  ]);

  const gpu = String(params.gpu || 'B200').toUpperCase();
  const base = SEESAW_DEFAULT_SPEC[gpu];
  if (!base) {
    throw new Error(`Unsupported gpu "${gpu}" for run_seesaw_stress_test. Expected one of B200, B300, H200, H100.`);
  }

  const b1Card = ((lineB.b1PricingDesk || {}).cards || {})[gpu] || {};
  const pb = b1Card.payback || {};
  const vc = lineB.vintageCannibalization || {};
  const vRow = (Array.isArray(vc.vintages) ? vc.vintages : []).find(
    (v) => v && String(v.gpu || '').toUpperCase() === gpu,
  ) || {};

  const capexUsd = params.capex_per_gpu_usd !== undefined
    ? _num(params.capex_per_gpu_usd, null)
    : _num(vRow.capexUsd, _num(pb.capexUsd, base.capexUsd));
  if (capexUsd === null || capexUsd < 5000 || capexUsd > 300000) {
    throw new Error('capex_per_gpu_usd must be a number between 5000 and 300000.');
  }

  const fixedOpexUsdHr = _num(vRow.fixedOpexUsdHr, _num(pb.fixedOpexUsdHr, base.fixedOpexUsdHr));
  const redlineMonths = _num(pb.redlineMonths, PAYBACK_REDLINE_MONTHS);
  const liveRentUsdHr = _num(vRow.liveTier1RentUsdHr, _num(pb.rateUsdHr, _num(b1Card.median, base.fallbackLive)));

  const rentUsdHr = params.rent_usd_hr !== undefined
    ? _num(params.rent_usd_hr, null)
    : liveRentUsdHr;
  if (rentUsdHr === null || rentUsdHr < 0.1 || rentUsdHr > 50) {
    throw new Error('rent_usd_hr must be a number between 0.1 and 50.');
  }

  const hasExplicitUtil = params.utilization_pct !== undefined && params.utilization_pct !== null;
  let cloudUtilPct = 70;
  let appUtilPct = 60;
  if (hasExplicitUtil) {
    const u = _num(params.utilization_pct, null);
    if (u === null || u < 30 || u > 95) {
      throw new Error('utilization_pct must be a number between 30 and 95.');
    }
    cloudUtilPct = u;
    appUtilPct = u;
  }
  const cloudUtil = cloudUtilPct / 100;
  const appUtil = appUtilPct / 100;

  // 1. Cloud Payback Math (exact canonical_metrics.py + web/story.js formula)
  const calcPayback = (r, u) => {
    const netHr = r * u - fixedOpexUsdHr;
    if (netHr <= 0.01) return { netCashUsdHr: _round(netHr, 2), paybackMonths: null, exceedsRedline: true };
    const mo = _round(capexUsd / (netHr * 730), 1);
    return { netCashUsdHr: _round(netHr, 2), paybackMonths: mo, exceedsRedline: mo > redlineMonths };
  };

  const cloudPrimary = calcPayback(rentUsdHr, cloudUtil);
  const cloudAtAppUtil = calcPayback(rentUsdHr, appUtil);
  const paybackMonthsByUtil = {
    u60: calcPayback(rentUsdHr, 0.60).paybackMonths,
    u70: calcPayback(rentUsdHr, 0.70).paybackMonths,
    u80: calcPayback(rentUsdHr, 0.80).paybackMonths,
  };
  const cloudMinRentFor36mUsdHr = _round(((capexUsd / (redlineMonths * 730)) + fixedOpexUsdHr) / cloudUtil, 2);
  const cloudStatus = cloudPrimary.paybackMonths === null
    ? 'negative_cash_flow'
    : (cloudPrimary.paybackMonths > redlineMonths ? 'exceeds_redline' : (cloudPrimary.paybackMonths >= 26 ? 'watch' : 'healthy'));

  // 2. App / Inference Layer Per-Model P&L Breakdown (exact C2 / Scene 05 math)
  const c2 = lineC.c2Profitability || {};
  const rawModels = Array.isArray(c2.models) ? c2.models : [];
  const hwKey = base.hwKey;
  const ownedBenchUsdHr = _num(
    (c2.costBenchmarks || {})[`${hwKey}OwnedUsdHr`],
    _num(vRow.ownedCostUsdHr, base.ownedUsdHr),
  );

  const perModel = [];
  for (const m of rawModels) {
    const hw = m && m.hardware && m.hardware[hwKey];
    if (!hw) continue;
    let rev100 = _num(hw.rev100UsdHr, null);
    if (rev100 === null && hw.rental) {
      const rc = _num(hw.rental.gpuCostUsdHr, null);
      const gm60 = _num(hw.rental.gm60Pct, null);
      if (rc !== null && gm60 !== null && Math.abs(1 - gm60 / 100) > 1e-6) {
        rev100 = rc / (0.6 * (1 - gm60 / 100));
      }
    }
    if (rev100 === null || rev100 <= 0) continue;

    const effRevHr = rev100 * appUtil;
    const liveRentMatches = hw.rental && _num(hw.rental.gpuCostUsdHr, null) !== null
      && Math.abs(rentUsdHr - Number(hw.rental.gpuCostUsdHr)) < 1e-6;
    const rentalGmPct = (liveRentMatches && appUtilPct === 60 && _num(hw.rental.gm60Pct, null) !== null)
      ? Number(hw.rental.gm60Pct)
      : (1 - rentUsdHr / effRevHr) * 100;
    const ownedCost = _num(hw.owned && hw.owned.gpuCostUsdHr, ownedBenchUsdHr);
    const ownedGmPct = (appUtilPct === 60 && hw.owned && _num(hw.owned.gm60Pct, null) !== null)
      ? Number(hw.owned.gm60Pct)
      : (1 - ownedCost / effRevHr) * 100;
    const modelBreakevenRent = effRevHr;
    const breakevenUtilPct = (rentUsdHr / rev100) * 100;

    perModel.push({
      rank: m.rank,
      slug: m.openrouterSlug || m.bareSlug,
      name: _shortModelName(m.name),
      familyKey: m.sharedInferencexKey || m.bareSlug || m.name,
      sharePct: _num(m.sharePct, 0),
      rev100UsdHr: _round(rev100, 2),
      effectiveRevUsdHr: _round(effRevHr, 2),
      rentalCostUsdHr: _round(rentUsdHr, 2),
      rentalGmPct: _round(rentalGmPct, 1),
      ownedCostUsdHr: _round(ownedCost, 2),
      ownedGmPct: _round(ownedGmPct, 1),
      ownedVsRentalMoatPp: _round(ownedGmPct - rentalGmPct, 1),
      breakevenRentUsdHr: _round(modelBreakevenRent, 2),
      breakevenUtilAtRentPct: _round(breakevenUtilPct, 1),
      profitableOnRental: rentalGmPct >= 0,
      _rawRentalGm: rentalGmPct,
      _rawOwnedGm: ownedGmPct,
      _rawRev100: rev100,
    });
  }
  perModel.sort((a, b) => b._rawRentalGm - a._rawRentalGm);

  // Share-weighted GM (exact web/story.js + engine/canonical_metrics.py)
  let rentNum = 0;
  let ownNum = 0;
  let shareDen = 0;
  let invRevWeightedSum = 0;
  for (const m of perModel) {
    if (m.sharePct > 0) {
      rentNum += m._rawRentalGm * m.sharePct;
      ownNum += m._rawOwnedGm * m.sharePct;
      shareDen += m.sharePct;
      invRevWeightedSum += m.sharePct / m._rawRev100;
    }
  }
  const shareWeightedRentalGmPct = shareDen > 0
    ? _round(rentNum / shareDen, 1)
    : _round(_median(perModel.map((m) => m._rawRentalGm)), 1);
  const shareWeightedOwnedGmPct = shareDen > 0
    ? _round(ownNum / shareDen, 1)
    : _round(_median(perModel.map((m) => m._rawOwnedGm)), 1);

  // Family-deduped median GM (highest sharePct representative per familyKey)
  const famMap = new Map();
  for (const m of perModel) {
    const prev = famMap.get(m.familyKey);
    if (!prev || m.sharePct > prev.sharePct) {
      famMap.set(m.familyKey, m);
    }
  }
  const famReps = Array.from(famMap.values());
  const familyDedupedRentalGmPct = _round(_median(famReps.map((m) => m._rawRentalGm)), 1);
  const familyDedupedOwnedGmPct = _round(_median(famReps.map((m) => m._rawOwnedGm)), 1);
  const rawMedianRentalGmPct = _round(_median(perModel.map((m) => m._rawRentalGm)), 1);
  const profitableSkuCount = perModel.filter((m) => m._rawRentalGm >= 0).length;
  const profitableFamilyCount = famReps.filter((m) => m._rawRentalGm >= 0).length;

  // 3. Closed-Form Share-Weighted Breakeven Rent
  // GM_wt(r, u) = 1 - (r / u) * [sum(w_i / rev100_i) / sum(w_i)] = 0
  // ==> breakevenRent = u * sum(w_i) / sum(w_i / rev100_i)
  const harmonicRev100 = (shareDen > 0 && invRevWeightedSum > 0)
    ? (shareDen / invRevWeightedSum)
    : _median(perModel.map((m) => m._rawRev100));
  const weightedBreakevenRentUsdHr = harmonicRev100 !== null ? _round(harmonicRev100 * appUtil, 2) : null;
  const rentCushionUsdHr = weightedBreakevenRentUsdHr !== null ? _round(weightedBreakevenRentUsdHr - rentUsdHr, 2) : null;
  const cloudAtBreakeven = weightedBreakevenRentUsdHr !== null
    ? calcPayback(weightedBreakevenRentUsdHr, cloudUtil)
    : { netCashUsdHr: null, paybackMonths: null, exceedsRedline: true };
  const isPhysicallyUnviable = Boolean(
    (weightedBreakevenRentUsdHr !== null && weightedBreakevenRentUsdHr * cloudUtil <= fixedOpexUsdHr + 1e-6)
    || (weightedBreakevenRentUsdHr !== null && weightedBreakevenRentUsdHr <= fixedOpexUsdHr + 1e-6),
  );

  // Win-win corridor: [cloudMinRentFor36mUsdHr, weightedBreakevenRentUsdHr]
  const winWinCorridorExists = (
    cloudMinRentFor36mUsdHr !== null
    && weightedBreakevenRentUsdHr !== null
    && weightedBreakevenRentUsdHr >= cloudMinRentFor36mUsdHr
  );

  // 4. Regime Verdict (exact 6 states from web/story.js)
  let verdictCode;
  let verdictEn;
  let verdictZh;
  const overRedline = cloudPrimary.exceedsRedline;
  if (isPhysicallyUnviable && (shareWeightedRentalGmPct === null || shareWeightedRentalGmPct < 0)) {
    verdictCode = 'STRANDED_FRONTIER_INFERENCE';
    verdictEn = `Frontier Inference Stranded (${gpu}): Share-weighted rental GM is ${shareWeightedRentalGmPct}% and app breakeven rent ($${weightedBreakevenRentUsdHr}/hr) falls below cloud fixed opex ($${fixedOpexUsdHr.toFixed(2)}/hr).`;
    verdictZh = `前沿推理搁浅（${gpu}）：流量加权租卡毛利 ${shareWeightedRentalGmPct}%，应用保本租金 $${weightedBreakevenRentUsdHr}/h 已击穿算力云电费运维底线 $${fixedOpexUsdHr.toFixed(2)}/h。`;
  } else if (overRedline && (shareWeightedRentalGmPct === null || shareWeightedRentalGmPct < 0)) {
    verdictCode = 'DOUBLE_SQUEEZE';
    verdictEn = `Double Squeeze (${gpu}): Cloud breaches ${redlineMonths}m payback redline while share-weighted open-weight app rental GM remains negative (${shareWeightedRentalGmPct}%).`;
    verdictZh = `双杀警示（${gpu}）：算力云回本突破 ${redlineMonths} 月红线，同时开源模型流量加权租卡毛利仍为负（${shareWeightedRentalGmPct}%）。`;
  } else if (shareWeightedRentalGmPct !== null && shareWeightedRentalGmPct >= 0 && overRedline) {
    verdictCode = 'OPEN_WEIGHT_INFLECTION';
    verdictEn = `Open-Weight Inflection (${gpu}): Cloud breaches ${redlineMonths}m payback redline while share-weighted open-model rental GM turns positive (+${shareWeightedRentalGmPct}%).`;
    verdictZh = `开源推理拐点（${gpu}）：算力云跌破 ${redlineMonths} 月回本红线，而开源模型流量加权租卡毛利翻正（+${shareWeightedRentalGmPct}%）。`;
  } else if (shareWeightedRentalGmPct !== null && shareWeightedRentalGmPct >= 0) {
    verdictCode = 'OPEN_WEIGHT_WIN_WIN';
    verdictEn = `Open-Weight Win-Win (${gpu}): Share-weighted rental GM is positive (+${shareWeightedRentalGmPct}%, ${profitableFamilyCount}/${famReps.length} families) while cloud stays inside ${redlineMonths}m payback (${cloudPrimary.paybackMonths}m).`;
    verdictZh = `开源租卡甜蜜区（${gpu}）：流量加权租卡毛利为正（+${shareWeightedRentalGmPct}%，${profitableFamilyCount}/${famReps.length} 家族盈利），同时算力云仍在 ${redlineMonths} 月红线内回本（${cloudPrimary.paybackMonths} 个月）。`;
  } else if (profitableFamilyCount >= 1) {
    verdictCode = 'NEAR_BREAKEVEN_BIFURCATED';
    verdictEn = `Near Breakeven / Bifurcated (${gpu}): ${profitableFamilyCount}/${famReps.length} model family profitable (${profitableSkuCount}/${perModel.length} SKUs), but share-weighted rental GM stays ${shareWeightedRentalGmPct}%.`;
    verdictZh = `贴近盈亏拉锯（${gpu}）：${profitableFamilyCount}/${famReps.length} 个独立模型家族盈利（${profitableSkuCount}/${perModel.length} 款），但流量加权租卡毛利仍为 ${shareWeightedRentalGmPct}%。`;
  } else {
    verdictCode = 'INFRA_FAVORED';
    verdictEn = `Infra Favored (${gpu}): Compute landlords stay inside ${redlineMonths}m payback (${cloudPrimary.paybackMonths}m) while app rental margins remain negative (${shareWeightedRentalGmPct}%).`;
    verdictZh = `算力云占优（${gpu}）：算力基础设施仍在 ${redlineMonths} 月红线内回本（${cloudPrimary.paybackMonths} 个月），应用层租卡推理普遍承压（${shareWeightedRentalGmPct}%）。`;
  }

  return {
    inputs: {
      gpu,
      hardwareLabel: base.label,
      rentUsdHr: _round(rentUsdHr, 2),
      liveTier1RentUsdHr: _round(liveRentUsdHr, 2),
      rentDeltaVsLivePct: liveRentUsdHr > 0 ? _round((rentUsdHr / liveRentUsdHr - 1) * 100, 1) : null,
      cloudUtilizationPct: cloudUtilPct,
      appUtilizationPct: appUtilPct,
      utilizationMode: hasExplicitUtil ? 'matched_user_override' : 'canonical_b1_70_c2_60',
      capexPerGpuUsd: capexUsd,
      fixedOpexUsdHr,
      redlineMonths,
    },
    cloudLandlordPan: {
      effectiveHourlyRevenueUsd: _round(rentUsdHr * cloudUtil, 2),
      netCashFlowUsdHr: cloudPrimary.netCashUsdHr,
      paybackMonths: cloudPrimary.paybackMonths,
      paybackStatus: cloudStatus,
      exceeds36mRedline: cloudPrimary.exceedsRedline,
      paybackAtMatchedAppUtilMonths: cloudAtAppUtil.paybackMonths,
      paybackMonthsByUtil,
      minRentFor36mRedlineUsdHr: cloudMinRentFor36mUsdHr,
    },
    appLayerPan: {
      openrouterLatestWeek: c2.openrouterLatestWeek || null,
      shareWeightedRentalGmPct,
      familyDedupedRentalGmPct,
      rawMedianRentalGmPct,
      shareWeightedOwnedGmPct,
      familyDedupedOwnedGmPct,
      ownedCostUsdHr: ownedBenchUsdHr,
      skuCount: perModel.length,
      profitableSkuCount,
      familyCount: famReps.length,
      profitableFamilyCount,
      models: perModel.map((m) => _omitKeys(m, ['_rawRentalGm', '_rawOwnedGm', '_rawRev100'])),
    },
    breakevenAnalysis: {
      formula: 'breakevenRent = appUtil * sum(share_i) / sum(share_i / rev100_i)',
      weightedBreakevenRentUsdHr,
      rentCushionUsdHr,
      cloudNetCashAtBreakevenUsdHr: cloudAtBreakeven.netCashUsdHr,
      cloudPaybackAtBreakevenMonths: cloudAtBreakeven.paybackMonths,
      isPhysicallyUnviableAtBreakeven: isPhysicallyUnviable,
      winWinCorridorExists,
      winWinCorridorUsdHr: winWinCorridorExists
        ? { floorCloud36m: cloudMinRentFor36mUsdHr, ceilingAppBreakeven: weightedBreakevenRentUsdHr }
        : null,
    },
    regimeVerdict: {
      code: verdictCode,
      en: verdictEn,
      zh: verdictZh,
      vintageStatus: vRow.status || null,
      revEfficiencyVsB300Pct: _num(vRow.revEfficiencyVsB300Pct, null),
    },
    caveats: [
      `Based on ${perModel.length} top OpenRouter open-weight models with InferenceX ${base.label} throughput benchmarks and public list pricing (with cache-hit blend).`,
      ...(gpu === 'H100' || gpu === 'H200' ? [MANDATORY_GUARDRAILS[7]] : []),
    ],
  };
}

// ── Tool #10: audit_external_claim ───────────────────────────────────────────

const CLAIM_TOPIC_RULES = {
  gpu_rent: {
    regex: /\b(gpu|h100|h200|b200|b300|a100|blackwell|hopper|rent|rental|spot|ocpi|ornn|neocloud pric|payback|cannibal|pricing)\b|租金|挂牌|实成交|回本|蚕食|算力价|现货/i,
    guardrails: [4, 7],
    indicatorKeywords: ['b1', 'b2', 'b3', 'pricing', 'basis', 'avail'],
    fractureIds: ['F1', 'F4'],
    scorecardIds: [],
  },
  capex_fcf: {
    regex: /\b(capex|fcf|free cash flow|hyperscaler|big[- ]?[45]|msft|microsoft|amzn|amazon|googl|alphabet|meta|orcl|oracle|depreciation|d&a|cliff|lease|useful life|guidance)\b|资本开支|现金流|折旧|租赁|大厂|巨头|指引/i,
    guardrails: [0, 1, 2, 6],
    indicatorKeywords: ['b4', 'b5', 'capex', 'hyperscaler', 'da'],
    fractureIds: ['F2'],
    scorecardIds: ['Q1', 'Q2', 'Q3', 'Q4', 'Q5'],
  },
  app_margins: {
    regex: /\b(token|inference|margin|gm|otpi|openrouter|api price|deflation|cache|caching|app roi|monetiz|sdk|arr|deepseek|anthropic|openai|gemini|price war)\b|毛利|推理|变现|剪刀差|价格战|通缩|缓存|应用|收入/i,
    guardrails: [3, 7, 8],
    indicatorKeywords: ['c1', 'c2', 'c3', 'c4', 'token', 'margin', 'roi'],
    fractureIds: ['F2', 'F4'],
    scorecardIds: ['Q3'],
  },
  supply_memory: {
    regex: /\b(taiwan|tsmc|cowos|hbm|dram|nand|ssd|hdd|memory|inventory|dio|wfe|equipment|shipment|bullwhip|packaging|sk hynix|micron|samsung)\b|台系|台积电|存储|内存|库存|晶圆|设备|封装|供应链|出货/i,
    guardrails: [5, 8],
    indicatorKeywords: ['a1', 'a2', 'a4', 'a6', 'taiwan', 'memory', 'sec', 'shipment'],
    fractureIds: ['F1'],
    scorecardIds: ['Q6', 'Q7'],
  },
  power_grid: {
    regex: /\b(power|grid|electricity|gigawatt|gw|mw|eia|campus|interconnection|permitting|cooling|thermal|gev|turbine|construction|datacent|data center)\b|电力|电网|并网|园区|供电|散热|机房|土建|变压器/i,
    guardrails: [5, 8],
    indicatorKeywords: ['a3', 'a5', 'power', 'grid', 'campus'],
    fractureIds: ['F1'],
    scorecardIds: ['Q7'],
  },
  credit: {
    regex: /\b(credit|oas|ccc|hy|high yield|spread|debt|leverage|coreweave|crwv|iren|apld|corz|neocloud debt|interest|financing|default|refinanc)\b|信用|利差|债务|杠杆|融资|违约|发债/i,
    guardrails: [2, 0],
    indicatorKeywords: ['b6', 'credit', 'debt', 'neocloud'],
    fractureIds: ['F3'],
    scorecardIds: ['Q8'],
  },
};

function _detectClaimDirection(claim) {
  const sanitized = String(claim || '').replace(/\bhigh[- ]yield\b/gi, 'hy');
  const tightHits = (sanitized.match(/\b(shortage|tight|tighten|surg|boom|spike|rising|rise|rally|expand|healthy|profitable|accelerat|strong|scarce|outstrip|bottleneck)\b|紧缺|大涨|上涨|飙升|盈利|强劲|扩张|缺口|景气|加速/gi) || []).length;
  const looseHits = (sanitized.match(/\b(crash|collaps|plunge|fall|falling|drop|glut|oversupply|bubble|unprofitable|loss|losing|negative|strain|stress|bleed|squeez|slow|slowing|cut|cuts|deflation|strand|cliff|burn|risk|redline|crack|widen|default)\b|暴跌|下跌|崩盘|过剩|泡沫|亏损|承压|放缓|降价|通缩|搁浅|红线|恶化|走阔|悬崖|烧钱/gi) || []).length;
  if (tightHits > looseHits) return 'tightening_or_bullish';
  if (looseHits > tightHits) return 'loosening_or_strain';
  return 'mixed_or_neutral';
}

function _routeClaimTopics(claim, explicitTopic) {
  if (explicitTopic && explicitTopic !== 'auto') {
    return { primary: explicitTopic, secondary: [] };
  }
  const scored = [];
  for (const [topic, rule] of Object.entries(CLAIM_TOPIC_RULES)) {
    const matches = claim.match(new RegExp(rule.regex.source, 'gi')) || [];
    if (matches.length > 0) {
      scored.push({ topic, score: matches.length });
    }
  }
  scored.sort((a, b) => b.score - a.score);
  if (!scored.length) {
    return { primary: 'general_macro', secondary: [] };
  }
  return {
    primary: scored[0].topic,
    secondary: scored.slice(1, 2).filter((s) => s.score >= 1).map((s) => s.topic),
  };
}

async function _execAuditExternalClaim(params, req) {
  const claim = String(params.claim || '').trim();
  if (claim.length < 3) {
    throw new Error('claim must be a non-empty string of at least 3 characters.');
  }
  const requestedTopic = String(params.topic || 'auto').toLowerCase();
  const validTopics = new Set(['auto', 'gpu_rent', 'capex_fcf', 'app_margins', 'supply_memory', 'power_grid', 'credit']);
  if (!validTopics.has(requestedTopic)) {
    throw new Error(`Invalid topic "${requestedTopic}". Expected one of ${Array.from(validTopics).join(', ')}.`);
  }

  const [summary, lineA, lineB, lineC, sandbox, coverage] = await Promise.all([
    loadDataJson('summary.json', req),
    loadDataJson('line_a.json', req),
    loadDataJson('line_b.json', req),
    loadDataJson('line_c.json', req),
    loadDataJson('sandbox.json', req),
    loadDataJson('coverage.json', req),
  ]);

  const routing = _routeClaimTopics(claim, requestedTopic);
  const direction = _detectClaimDirection(claim);
  const activeTopics = [routing.primary, ...routing.secondary];
  const asOfGlobal = (summary.meta || {}).maxDate || (summary.meta || {}).landscapeAsOf || null;

  // Collect neutral/tagged evidence signals: polarity = 'tightening_or_bullish' | 'loosening_or_strain' | 'neutral'
  const allSignals = [];
  const addSig = (metric, value, asOf, source, polarity, note) => {
    if (value === null || value === undefined || value === '') return;
    allSignals.push({ metric, value, asOf: asOf || asOfGlobal, source, polarity, note });
  };

  const pushTopicEvidence = (topic) => {
    if (topic === 'gpu_rent') {
      const cards = (lineB.b1PricingDesk || {}).cards || {};
      const b200 = cards.B200 || {};
      const b300 = cards.B300 || {};
      const h100 = cards.H100 || {};
      const h200 = cards.H200 || {};
      const b2ByGpu = (lineB.b2Basis || {}).byGpu || {};
      const b200Basis = b2ByGpu.B200 || {};
      const h100Basis = b2ByGpu.H100 || {};
      const b3CardsRaw = ((lineB.b3Availability || {}).availability || {}).cards;
      const b3B200 = Array.isArray(b3CardsRaw)
        ? b3CardsRaw.find((c) => c && String(c.gpu || '').toUpperCase() === 'B200')
        : (b3CardsRaw && b3CardsRaw.B200);

      if (b200.median != null) {
        addSig(
          'B200 Tier-1 On-Demand Median',
          `$${b200.median}/hr (30D ${b200.change30dPct >= 0 ? '+' : ''}${b200.change30dPct}%, 90D ${b200.change90dPct >= 0 ? '+' : ''}${b200.change90dPct}%)`,
          (lineB.b1PricingDesk || {}).asOf,
          'line_b.b1PricingDesk',
          (b200.change90dPct || 0) >= 0 ? 'tightening_or_bullish' : 'loosening_or_strain',
          `Payback @70% util: ${b200.payback ? b200.payback.odAt70Months : 'N/A'} mo vs 36m redline; spot discount ${b200.spot ? b200.spot.discount7dMedianPct : 'N/A'}%.`,
        );
      }
      if (b200Basis.latestOrnnUsdHr != null || b200Basis.latestShadowBasisPct != null) {
        addSig(
          'B200 Real-Deal Ornn OCPI vs List Basis',
          `Ornn $${b200Basis.latestOrnnUsdHr}/hr (basis ${b200Basis.latestShadowBasisPct}%, 30D ${b200Basis.ornnChange30dPct}%)`,
          b200Basis.latestShadowDate || b200Basis.latestDate,
          'line_b.b2Basis',
          (b200Basis.ornnChange30dPct || 0) < 0 ? 'loosening_or_strain' : 'tightening_or_bullish',
          'Real-deal transaction pricing diverges from public Tier-1 list rate cards.',
        );
      }
      if (b300.median != null) {
        addSig(
          'B300 Tier-1 On-Demand Median',
          `$${b300.median}/hr (30D ${b300.change30dPct}%, 90D ${b300.change90dPct}%)`,
          (lineB.b1PricingDesk || {}).asOf,
          'line_b.b1PricingDesk',
          (b300.change30dPct || 0) >= 0 ? 'tightening_or_bullish' : 'loosening_or_strain',
          `Payback @70% util: ${b300.payback ? b300.payback.odAt70Months : 'N/A'} mo.`,
        );
      }
      if (h100.median != null) {
        addSig(
          'H100 Tier-1 List vs Ornn Real-Deal',
          `List $${h100.median}/hr vs Ornn $${h100Basis.latestOrnnUsdHr}/hr (basis ${h100Basis.latestShadowBasisPct}%)`,
          (lineB.b1PricingDesk || {}).asOf,
          'line_b.b1PricingDesk + b2Basis',
          (h100Basis.latestShadowBasisPct || 0) < -15 ? 'loosening_or_strain' : 'tightening_or_bullish',
          `H200 List $${h200.median}/hr; cross-layer divergence flags softer negotiated deals vs sticky list prices.`,
        );
      }
      if (b3B200) {
        const b3Pct = b3B200.consensusPct ?? b3B200.latestPct ?? b3B200.ratePct ?? b3B200.medianPct;
        addSig(
          'B200 In-Stock Availability Rate',
          `${b3Pct}%${b3B200.delta7dPp != null ? ` (7D ${b3B200.delta7dPp >= 0 ? '+' : ''}${b3B200.delta7dPp}pp)` : ''}`,
          ((lineB.b3Availability || {}).availability || {}).asOfDate,
          'line_b.b3Availability',
          (b3Pct != null ? b3Pct : 50) < 50 ? 'tightening_or_bullish' : 'loosening_or_strain',
          'Dual-source orthogonal in-stock rate (Shadeform + United Compute).',
        );
      }
      const clocksRaw = (summary.thesis || {}).clocks;
      const clocksArr = Array.isArray(clocksRaw) ? clocksRaw : Object.values(clocksRaw || {});
      const spClock = clocksArr.find((c) => c && (c.clock_id === 'supply_price' || c.id === 'supply_price'));
      if (spClock) {
        addSig(
          'Supply Price Cycle Clock',
          `${spClock.state} (${spClock.direction})`,
          asOfGlobal,
          'summary.thesis.clocks',
          spClock.direction === 'loosening' ? 'loosening_or_strain' : 'tightening_or_bullish',
          spClock.stateBasis || spClock.summary || '',
        );
      }
    }

    if (topic === 'capex_fcf') {
      const hyp = lineB.b4b5Hyperscaler || {};
      const b4 = hyp.big4ExOrclTtm || {};
      const b5 = hyp.big5Ttm || {};
      const cliff = lineB.depreciationCliff || {};
      if (b4.capexUsdB != null) {
        addSig(
          'Big-4 (ex-ORCL) TTM CAPEX & Cash Conversion',
          `CAPEX $${b4.capexUsdB}B vs OCF $${b4.ocfUsdB}B (CAPEX/OCF ${b4.capexToOcfPct}%, +FinLease ${b4.capexPlusFinLeaseToOcfPct}%, Econ FCF Margin ${b4.econFcfMarginPct}%)`,
          asOfGlobal,
          'line_b.b4b5Hyperscaler.big4ExOrclTtm',
          (b4.capexToOcfPct || 0) >= 80 ? 'loosening_or_strain' : 'tightening_or_bullish',
          `CAPEX/Depreciation ratio is ${b4.capexToDepreciationRatio}x (TTM D&A $${b4.depreciationUsdB}B). TTM basis only — do not mix with single-quarter FCF.`,
        );
      }
      if (b5.capexUsdB != null) {
        addSig(
          'Big-5 (incl. Oracle) TTM Cash Strain',
          `CAPEX $${b5.capexUsdB}B, CAPEX/OCF ${b5.capexToOcfPct}%, Econ FCF Margin ${b5.econFcfMarginPct}%`,
          asOfGlobal,
          'line_b.b4b5Hyperscaler.big5Ttm',
          (b5.econFcfMarginPct || 0) < 2 ? 'loosening_or_strain' : 'tightening_or_bullish',
          `CAPEX/Depreciation ${b5.capexToDepreciationRatio}x; Oracle lifts aggregate cash burn significantly.`,
        );
      }
      const guidance = Array.isArray(hyp.guidance) ? hyp.guidance : [];
      if (guidance.length) {
        addSig(
          'Hyperscaler Official CAPEX Guidance',
          `${guidance.length} active company guidance rows tracked (latest anchor: ${cliff.anchorQuarter || 'live'})`,
          asOfGlobal,
          'line_b.b4b5Hyperscaler.guidance',
          'tightening_or_bullish',
          'Management guidance still reflects aggressive near-term AI infrastructure spend commitments.',
        );
      }
      const daGroup = (cliff.groups || {}).big5 || (cliff.groups || {}).big4;
      if (daGroup) {
        const defPath = cliff.defaultPath || 'consensus';
        const pData = (daGroup.paths || {})[defPath] || {};
        addSig(
          'Prospective 8Q Economic D&A Cliff Sensitivity',
          `Anchor ${cliff.anchorQuarter}, path=${defPath}, defaultLife=${cliff.defaultLifeYears || 5}Y`,
          asOfGlobal,
          'line_b.depreciationCliff',
          'loosening_or_strain',
          `Prospective economic sensitivity (not GAAP restatement). ${pData.summary || ''}`.trim(),
        );
      }
    }

    if (topic === 'app_margins') {
      const c1w = ((lineC.c1Scissors || {}).windows || {})['90D'] || {};
      const c2 = lineC.c2Profitability || {};
      const c3 = lineC.c3SpendBarbell || {};
      const rev = lineC.activePriceRevisions || {};
      const wf52 = ((lineC.c3DeflationWaterfall || {}).windows || {})['52W'] || {};

      if (c1w.scissorsRatioLatest != null) {
        addSig(
          'C1 90D Compute-vs-Token Price Scissors',
          `B200 OCPI ${c1w.b200OcpiDeltaPct}% vs US3 OTPI ${c1w.us3GeoMeanDeltaPct}% (Scissors Ratio ${c1w.scissorsRatioLatest}x)`,
          c1w.endDate,
          'line_c.c1Scissors',
          (c1w.scissorsRatioLatest || 1) > 1.05 ? 'loosening_or_strain' : 'tightening_or_bullish',
          `Dispersion: Anthropic ${c1w.dispersion?.anthropicDeltaPct}%, OpenAI ${c1w.dispersion?.openaiDeltaPct}%, Google ${c1w.dispersion?.googleDeltaPct}%, DeepSeek ${c1w.dispersion?.deepseekDeltaPct}%.`,
        );
      }
      if (c2.shareWeightedB200RentalGm60Pct != null || c2.shareWeightedB300RentalGm60Pct != null) {
        addSig(
          'C2 Share-Weighted Open-Weight Inference GM (60% Util)',
          `B300 Owned ${c2.shareWeightedB300OwnedGm60Pct}% / Rental ${c2.shareWeightedB300RentalGm60Pct}%; B200 Owned ${c2.shareWeightedB200OwnedGm60Pct}% / Rental ${c2.shareWeightedB200RentalGm60Pct}%; H100 Rental ${c2.shareWeightedH100RentalGm60Pct}%`,
          c2.openrouterLatestWeek,
          'line_c.c2Profitability',
          (c2.shareWeightedB200RentalGm60Pct || 0) >= 0 ? 'tightening_or_bullish' : 'loosening_or_strain',
          'Sharp vintage bifurcation: Blackwell (B300/B200) turns positive while Hopper (H100/H200) frontier MoE inference is deeply negative.',
        );
      }
      if (c3.latestWeek && c3.latestWeek.totalTokensT != null) {
        addSig(
          'C3 OpenRouter Weekly Token Volume & Implied Spend Corridor',
          `${c3.latestWeek.totalTokensT}T tokens/wk (4W momentum ${c3.volume4wVsPrior4wPct >= 0 ? '+' : ''}${c3.volume4wVsPrior4wPct}%); implied corridor $${c3.latestWeek.floor15to1Cache75UsdM}M–$${c3.latestWeek.ceiling4to1UsdM}M/wk`,
          c3.latestWeek.date,
          'line_c.c3SpendBarbell',
          (c3.volume4wVsPrior4wPct || 0) > 0 ? 'tightening_or_bullish' : 'loosening_or_strain',
          'Public developer/router proxy only — never equate directly to total market paid ARR.',
        );
      }
      if (wf52.totalDeltaPct != null) {
        addSig(
          'C3 52W Blended Token Price Deflation Waterfall',
          `${wf52.totalDeltaPct}% ($${wf52.startBlendedUsdPer1m} -> $${wf52.endBlendedUsdPer1m}/1M); open-weight share +${wf52.openWeightSharePpChange}pp`,
          wf52.endDate,
          'line_c.c3DeflationWaterfall',
          'loosening_or_strain',
          `Mix/turnover (${wf52.mixAndTurnover}) & open-weight host churn (${wf52.openWeightHostChurn}) outweigh closed pure list price cuts (${wf52.closedPurePrice}).`,
        );
      }
      if (rev.hikesCount != null) {
        addSig(
          'C4a 90D Bare-Model API Price Revisions',
          `Hikes ${rev.hikesCount} vs Cuts ${rev.cutsCount} (net breadth ${rev.netBreadth})`,
          rev.asOf,
          'line_c.activePriceRevisions',
          (rev.netBreadth || 0) >= 0 ? 'tightening_or_bullish' : 'loosening_or_strain',
          'Tracks list price revisions on bare model slugs.',
        );
      }
    }

    if (topic === 'supply_memory') {
      const tw = (lineA.taiwanSupplyChain || {}).summary || {};
      const sec = (lineA.secSupplyChain || {}).summary || {};
      const a6 = lineA.a6MemoryPriceDesk || {};
      if (tw.fourLinkMedianYoyPct != null) {
        addSig(
          'A1 Taiwan 4-Link Monthly Revenue Momentum',
          `Median YoY +${tw.fourLinkMedianYoyPct}%, 3M Avg YoY +${tw.fourLinkMedianYoy3mAvgPct}%, Seq 3M/3M +${tw.fourLinkMedianSeq3m3mPct}%`,
          tw.completeMonthCutoff,
          'line_a.taiwanSupplyChain',
          (tw.fourLinkMedianSeq3m3mPct || 0) > 0 ? 'tightening_or_bullish' : 'loosening_or_strain',
          tw.gmExpansionBreadth
            ? `GM expansion breadth ${tw.gmExpansionBreadth.count}/${tw.gmExpansionBreadth.total} (${tw.gmExpansionBreadth.pct}%); L1 all-dip flag: ${tw.gmExpansionBreadth.l1AllDipFlag}.`
            : '',
        );
      }
      if (tw.gmExpansionBreadth && tw.gmExpansionBreadth.l1AllDipFlag) {
        addSig(
          'A1 L1 Foundries/OSAT Gross Margin QoQ Dip',
          `L1 QoQ GM bp changes: ${JSON.stringify(tw.gmExpansionBreadth.l1GmQoqBp)}`,
          tw.gmExpansionBreadth.quarter,
          'line_a.taiwanSupplyChain.gmExpansionBreadth',
          'loosening_or_strain',
          'Signals margin pressure/cost transition even while top-line revenue stays hot.',
        );
      }
      if (sec.digestionRedCount != null) {
        addSig(
          'A4 SEC Inventory Digestion & Equipment Orders',
          `Inventory red flags: ${sec.digestionRedCount}/${sec.inventoryPrimaryCount}; WFE Rev YoY +${sec.wfeLatestMedianRevYoyPct}%; Adv Pkg/Test +${sec.advPkgTestLatestMedianRevYoyPct}%`,
          sec.latestEquipmentCalendarQuarter,
          'line_a.secSupplyChain',
          sec.digestionRedCount === 0 ? 'tightening_or_bullish' : 'loosening_or_strain',
          `Power/Thermal Rev YoY +${sec.powerThermalLatestMedianRevYoyPct}%; GEV RPO $${sec.gevRpoUsdB}B (+${sec.gevRpoYoyPct}% YoY).`,
        );
      }
      for (const hm of (a6.headlineMetrics || []).slice(0, 3)) {
        addSig(
          `A6 Memory/Storage: ${hm.labelEn || hm.key}`,
          `${hm.value} (${hm.subEn || ''})`,
          a6.asOfDate,
          'line_a.a6MemoryPriceDesk',
          hm.tone === 'up' ? 'tightening_or_bullish' : (hm.tone === 'down' ? 'loosening_or_strain' : 'neutral'),
          'Multi-region automated spot vs contract price desk.',
        );
      }
    }

    if (topic === 'power_grid') {
      const spm = lineA.siliconPowerMismatch || {};
      const a3 = lineA.a3GridPermitting || {};
      const sec = (lineA.secSupplyChain || {}).summary || {};
      if (spm.ttmRatioMid != null) {
        addSig(
          'A5 Silicon-to-Power Mismatch (101 Frontier Campuses)',
          `TTM Ratio ${spm.ttmRatioMid}x (band ${spm.ttmRatioLow}x–${spm.ttmRatioHigh}x), 4Q trend ${spm.ttmTrend4qPct}%`,
          spm.latestCompleteQuarter,
          'line_a.siliconPowerMismatch',
          (spm.ttmRatioMid || 0) > 1.2 ? 'tightening_or_bullish' : 'loosening_or_strain',
          'Ratio >1.0x indicates silicon TDP outpacing 101 frontier campus operational IT power additions, though 4Q trend is moderating. NEVER extrapolate to total grid supply.',
        );
      }
      if (a3.usLStillStuckPct != null || a3.regime) {
        addSig(
          'A3 EIA-860M/861M Grid Permitting & Slippage',
          `Stuck queue ratio: ${a3.usLStillStuckPct != null ? `${a3.usLStillStuckPct}%` : 'see regime'} (as of ${a3.asOfMonth860m || 'latest'})`,
          a3.asOfMonth860m,
          'line_a.a3GridPermitting',
          'tightening_or_bullish',
          typeof a3.regime === 'object' ? (a3.regime.summaryEn || a3.regime.summary || a3.regime.label || '') : String(a3.regime || ''),
        );
      }
      if (sec.gevRpoUsdB != null) {
        addSig(
          'A4 Power Equipment Backlog (GEV / POWL)',
          `GEV RPO $${sec.gevRpoUsdB}B (+${sec.gevRpoYoyPct}% YoY); POWL RPO $${sec.powlRpoUsdB}B (+${sec.powlRpoYoyPct}% YoY)`,
          sec.latestEquipmentCalendarQuarter,
          'line_a.secSupplyChain',
          'tightening_or_bullish',
          'Multi-year turbine and switchgear backlog confirms persistent physical power bottleneck.',
        );
      }
    }

    if (topic === 'credit') {
      const b6 = lineB.b6Credit || {};
      const sp = b6.spreads || {};
      const peers = (b6.neocloudDebt || {}).peers || [];
      if (b6.regime) {
        addSig(
          'B6 Credit Regime',
          `${b6.regime.code} (${b6.regime.label})`,
          b6.asOf,
          'line_b.b6Credit.regime',
          b6.regime.code === 'calm' ? 'tightening_or_bullish' : 'loosening_or_strain',
          b6.regime.summary || '',
        );
      }
      if (sp.ccc) {
        addSig(
          'FRED Credit Spreads (CCC / HY / IG / 10Y)',
          `CCC OAS ${sp.ccc.latestPct}% (90D ${sp.ccc.delta90dBps >= 0 ? '+' : ''}${sp.ccc.delta90dBps} bps); HY ${sp.hy?.latestPct}% (90D ${sp.hy?.delta90dBps >= 0 ? '+' : ''}${sp.hy?.delta90dBps} bps); CCC-HY ${sp.cccMinusHyBps} bps (${sp.cccMinusHyPctile2y}th 2Y pctile)`,
          sp.ccc.latestDate,
          'line_b.b6Credit.spreads',
          (sp.cccMinusHyPctile2y || 0) >= 85 ? 'loosening_or_strain' : 'tightening_or_bullish',
          'Elevated CCC-HY dispersion warns of marginal high-yield AI borrower stress even when IG stays calm.',
        );
      }
      if (peers.length) {
        const peerLine = peers.slice(0, 4).map(
          (p) => `${p.ticker}: Debt $${p.totalDebtB}B, CAPEX/OCF ${p.capexToOcfX != null ? `${p.capexToOcfX}x` : 'N/A'}`,
        ).join('; ');
        addSig(
          'Listed Neocloud Balance Sheets (Isolated from Big-4)',
          peerLine,
          (b6.neocloudDebt || {}).asOf,
          'line_b.b6Credit.neocloudDebt',
          'loosening_or_strain',
          'Strictly isolated from Big-4 hyperscalers; never sum Neocloud debt/CAPEX with Big-4.',
        );
      }
    }

    if (topic === 'general_macro') {
      const dh = summary.dualHorizon || {};
      const ex = summary.executiveSummary || {};
      if (dh.regime) {
        addSig(
          'Dual-Horizon Compass',
          `${dh.regime}: ${dh.headlineEn || dh.headlineZh}`,
          asOfGlobal,
          'summary.dualHorizon',
          'neutral',
          `Short 0-2Q: ${(dh.shortHorizon || {}).score}/${(dh.shortHorizon || {}).maxScore}; Long 3-8Q: ${(dh.longHorizon || {}).score}/${(dh.longHorizon || {}).maxScore}.`,
        );
      }
      if (ex.macroStance) {
        addSig(
          'Executive Macro Stance',
          `${ex.stanceLevel}: ${ex.macroStance}`,
          asOfGlobal,
          'summary.executiveSummary',
          ex.stanceLevel === 'watch' ? 'loosening_or_strain' : 'tightening_or_bullish',
          ex.coreNarrative || '',
        );
      }
    }
  };

  for (const t of activeTopics) {
    pushTopicEvidence(t);
  }
  // Always add Dual-Horizon macro anchor if not already included
  if (!activeTopics.includes('general_macro') && summary.dualHorizon) {
    const dh = summary.dualHorizon;
    addSig(
      'Macro Dual-Horizon Anchor',
      `${dh.regime} (0-2Q ${(dh.shortHorizon || {}).score}/${(dh.shortHorizon || {}).maxScore} vs 3-8Q ${(dh.longHorizon || {}).score}/${(dh.longHorizon || {}).maxScore})`,
      asOfGlobal,
      'summary.dualHorizon',
      'neutral',
      dh.headlineEn || dh.headlineZh || '',
    );
  }

  // Partition supporting vs contradicting relative to detected claim direction
  const supportingSignals = [];
  const contradictingSignals = [];
  for (const sig of allSignals) {
    if (direction === 'tightening_or_bullish') {
      if (sig.polarity === 'tightening_or_bullish') supportingSignals.push(sig);
      else if (sig.polarity === 'loosening_or_strain') contradictingSignals.push(sig);
      else supportingSignals.push(sig);
    } else if (direction === 'loosening_or_strain') {
      if (sig.polarity === 'loosening_or_strain') supportingSignals.push(sig);
      else if (sig.polarity === 'tightening_or_bullish') contradictingSignals.push(sig);
      else supportingSignals.push(sig);
    } else {
      // Neutral/mixed claim: split tightening/expansion signals vs strain/softening signals clearly
      if (sig.polarity === 'tightening_or_bullish' || sig.polarity === 'neutral') {
        supportingSignals.push(sig);
      } else {
        contradictingSignals.push(sig);
      }
    }
  }

  // Deterministic verdictHint
  const nonNeutralSup = supportingSignals.filter((s) => s.polarity !== 'neutral').length;
  const nonNeutralCon = contradictingSignals.filter((s) => s.polarity !== 'neutral').length;
  let verdictCode;
  let verdictSummary;
  if (direction === 'mixed_or_neutral') {
    verdictCode = 'MIXED_BIFURCATED_EVIDENCE';
    verdictSummary = `Neutral/multi-angle claim routed to [${activeTopics.join(', ')}]. Live data shows ${nonNeutralSup} tightening/expansion signal(s) vs ${nonNeutralCon} softening/strain signal(s). Deterministic evidence check — final judgment rests with the analyst.`;
  } else if (nonNeutralSup > 0 && nonNeutralCon === 0) {
    verdictCode = 'SUPPORTED_BY_LIVE_DATA';
    verdictSummary = `Live monitor signals across [${activeTopics.join(', ')}] align with the claim's ${direction.replace(/_/g, ' ')} direction (${nonNeutralSup} supporting, 0 contradicting), subject to listed blind spots. Deterministic evidence check.`;
  } else if (nonNeutralCon > 0 && nonNeutralSup === 0) {
    verdictCode = 'CONTRADICTED_BY_LIVE_DATA';
    verdictSummary = `Live monitor signals across [${activeTopics.join(', ')}] contradict the claim's ${direction.replace(/_/g, ' ')} direction (0 supporting, ${nonNeutralCon} contradicting). Deterministic evidence check.`;
  } else if (nonNeutralSup > 0 && nonNeutralCon > 0) {
    verdictCode = 'MIXED_BIFURCATED_EVIDENCE';
    verdictSummary = `Live monitor shows genuine cross-layer bifurcation across [${activeTopics.join(', ')}] (${nonNeutralSup} supporting vs ${nonNeutralCon} contradicting signals). Avoid one-sided conclusions; separate time horizons and GPU vintages.`;
  } else {
    verdictCode = 'INSUFFICIENT_OR_SCOPE_BOUNDED';
    verdictSummary = `Limited direct quantitative overlap for this claim in public monitor slices; review blind spots before drawing conclusions.`;
  }

  // Pull relevant fractures, scorecard items, blind spots, and guardrails
  const fractureIdSet = new Set();
  const scorecardIdSet = new Set();
  const indKeywords = [];
  const guardrailIdxSet = new Set();
  for (const t of activeTopics) {
    const r = CLAIM_TOPIC_RULES[t];
    if (!r) continue;
    for (const f of r.fractureIds) fractureIdSet.add(f);
    for (const q of r.scorecardIds) scorecardIdSet.add(q);
    for (const kw of r.indicatorKeywords) indKeywords.push(kw);
    for (const gi of r.guardrails) guardrailIdxSet.add(gi);
  }

  const relatedFractures = (sandbox.fractureCards || [])
    .filter((f) => fractureIdSet.size === 0 || fractureIdSet.has(f.id))
    .map((f) => _omitKeys(f, ['seriesA', 'seriesB']));

  const relatedScorecardItems = ((sandbox.earningsFalsificationScorecard || {}).items || [])
    .filter((it) => scorecardIdSet.has(it.id));

  const blindSpots = [];
  const seenBs = new Set();
  for (const ind of coverage.indicators || []) {
    const haystack = `${ind.code || ''} ${ind.id || ''} ${ind.title || ''} ${ind.titleEn || ''}`.toLowerCase();
    const matched = indKeywords.length === 0 || indKeywords.some((kw) => haystack.includes(kw));
    if (!matched) continue;
    for (const bs of ind.blindSpots || []) {
      const text = typeof bs === 'string' ? bs : (bs && (bs.en || bs.zh || bs.text));
      if (text && !seenBs.has(text)) {
        seenBs.add(text);
        blindSpots.push({ indicator: ind.code || ind.id, blindSpot: text });
      }
    }
  }

  const applicableGuardrails = guardrailIdxSet.size > 0
    ? Array.from(guardrailIdxSet).map((i) => MANDATORY_GUARDRAILS[i]).filter(Boolean)
    : MANDATORY_GUARDRAILS.slice(0, 4);

  return {
    claim,
    topicRequested: requestedTopic,
    topicResolved: routing.primary,
    secondaryTopics: routing.secondary,
    detectedDirection: direction,
    auditMode: 'deterministic_live_evidence_zero_llm',
    verdictHint: {
      code: verdictCode,
      summary: verdictSummary,
    },
    supportingSignals,
    contradictingSignals,
    relatedFractures,
    relatedScorecardItems,
    blindSpots: blindSpots.slice(0, 12),
    applicableGuardrails,
  };
}

// ── Tool #11: get_provider_and_gpu_quotes ────────────────────────────────────

async function _execProviderAndGpuQuotes(params, req) {
  const [prices, priceIndex, providersData, lineB] = await Promise.all([
    loadDataJson('prices.json', req),
    loadDataJson('price-index.json', req),
    loadDataJson('providers.json', req),
    loadDataJson('line_b.json', req),
  ]);

  const gpuRaw = String(params.gpu || 'ALL').trim();
  const gpuUpper = gpuRaw.toUpperCase();
  const providerQuery = String(params.provider || '').trim().toLowerCase();
  const tierFilter = String(params.tier || 'all').toLowerCase();
  const billingMode = String(params.billing_mode || 'all').toLowerCase();
  const inStockOnly = Boolean(params.in_stock_only);
  const sortBy = String(params.sort_by || 'price_asc').toLowerCase();
  const limit = Math.max(1, Math.min(50, Number(params.limit) || 20));

  const providerMap = new Map();
  for (const p of providersData.providers || []) {
    if (p && p.id) providerMap.set(String(p.id).toLowerCase(), p);
  }

  let quotes = (prices.quotes || []).map((q) => ({
    provider: q.provider,
    providerId: String(q.provider_id || '').toLowerCase(),
    tier: _classifyProviderTier(q.provider_id, q.market),
    card: q.card,
    cardId: q.card_id,
    vramGb: q.vram_gb,
    market: q.market,
    marketLabel: q.market_label,
    risk: q.risk,
    usdPerGpuHour: _num(q.usd_per_gpu_hour, null),
    date: q.date,
    status: q.status,
    quoteCount: q.quotes,
    sourceUrl: q.source_url,
  })).filter((q) => q.usdPerGpuHour !== null);

  if (gpuUpper !== 'ALL') {
    quotes = quotes.filter(
      (q) => String(q.cardId || '').toUpperCase() === gpuUpper
        || String(q.card || '').toUpperCase().includes(gpuUpper),
    );
  }
  if (providerQuery) {
    quotes = quotes.filter(
      (q) => q.providerId.includes(providerQuery)
        || String(q.provider || '').toLowerCase().includes(providerQuery),
    );
  }
  if (tierFilter !== 'all') {
    quotes = quotes.filter((q) => q.tier === tierFilter);
  }
  if (billingMode === 'on_demand') {
    quotes = quotes.filter((q) => q.market === 'on_demand' || q.market === 'secure');
  } else if (billingMode === 'spot') {
    quotes = quotes.filter((q) => q.market === 'spot');
  }
  if (inStockOnly) {
    quotes = quotes.filter((q) => String(q.status || '').toLowerCase() === 'live');
  }

  quotes.sort((a, b) => (sortBy === 'price_desc'
    ? b.usdPerGpuHour - a.usdPerGpuHour
    : a.usdPerGpuHour - b.usdPerGpuHour));

  // Per-provider summary stats across ALL matched quotes
  const byProv = new Map();
  for (const q of quotes) {
    let slot = byProv.get(q.providerId);
    if (!slot) {
      const cat = providerMap.get(q.providerId);
      slot = {
        providerId: q.providerId,
        provider: q.provider,
        tier: q.tier,
        prices: [],
        cards: new Set(),
        markets: new Set(),
        catalogTotalQuotes: cat ? cat.quotes : null,
        cheapestCatalogQuote: cat ? cat.cheapest : null,
      };
      byProv.set(q.providerId, slot);
    }
    slot.prices.push(q.usdPerGpuHour);
    slot.cards.add(q.cardId);
    slot.markets.add(q.market);
  }

  const providerSummary = Array.from(byProv.values())
    .map((s) => ({
      providerId: s.providerId,
      provider: s.provider,
      tier: s.tier,
      matchedQuoteCount: s.prices.length,
      minUsdHr: _round(Math.min(...s.prices), 4),
      medianUsdHr: _round(_median(s.prices), 4),
      maxUsdHr: _round(Math.max(...s.prices), 4),
      cardsCovered: Array.from(s.cards).sort(),
      marketsCovered: Array.from(s.markets).sort(),
      catalogTotalQuotes: s.catalogTotalQuotes,
      cheapestCatalogQuote: s.cheapestCatalogQuote,
    }))
    .sort((a, b) => (sortBy === 'price_desc' ? b.medianUsdHr - a.medianUsdHr : a.minUsdHr - b.minUsdHr))
    .slice(0, 25);

  // Weekly/monthly price-index snapshot for requested GPU(s)
  const piCards = priceIndex.cards || {};
  const targetIndexGpus = gpuUpper === 'ALL'
    ? ['B300', 'B200', 'H200', 'H100', 'A100'].filter((g) => piCards[g])
    : Object.keys(piCards).filter((k) => k.toUpperCase() === gpuUpper);
  const priceIndexSnapshot = {};
  for (const g of targetIndexGpus) {
    const entry = piCards[g] || {};
    const monthlyArr = Array.isArray(entry.monthly) ? entry.monthly : [];
    priceIndexSnapshot[g] = {
      asOf: entry.as_of || priceIndex.as_of,
      latestWeekly: entry.latest || null,
      latestMonthly: monthlyArr.length ? monthlyArr[monthlyArr.length - 1] : null,
    };
  }

  // Availability context from B3
  const b3 = lineB.b3Availability || {};
  const availCardsRaw = (b3.availability || {}).cards;
  const availCardsMap = {};
  if (Array.isArray(availCardsRaw)) {
    for (const c of availCardsRaw) {
      if (c && c.gpu) availCardsMap[String(c.gpu).toUpperCase()] = c;
    }
  } else if (availCardsRaw && typeof availCardsRaw === 'object') {
    for (const [k, v] of Object.entries(availCardsRaw)) {
      availCardsMap[String(k).toUpperCase()] = v;
    }
  }
  const gapMap = (b3.grabGpuGap || {}).latestByGpu || {};
  const availabilityContext = {};
  const availKeys = gpuUpper === 'ALL' ? ['B200', 'B300', 'H200', 'H100', 'A100'] : [gpuUpper];
  for (const g of availKeys) {
    if (availCardsMap[g] || gapMap[g]) {
      availabilityContext[g] = {
        inStockRate: availCardsMap[g] || null,
        grabGpuScarcityGap: gapMap[g] || null,
      };
    }
  }

  const allPriceVals = quotes.map((q) => q.usdPerGpuHour);
  return {
    asOf: prices.as_of,
    methodologyVersion: prices.methodology_version,
    filtersApplied: {
      gpu: gpuUpper,
      provider: providerQuery || null,
      tier: tierFilter,
      billing_mode: billingMode,
      in_stock_only: inStockOnly,
      sort_by: sortBy,
      limit,
    },
    inStockScopeNote: inStockOnly
      ? 'prices.json records quote status="live" (not per-SKU real-time hardware inventory). Filtered to status="live" and paired with B3 GPU-level orthogonal in-stock rates and GrabGPU listed-vs-in-stock gaps.'
      : null,
    matchedStats: {
      totalMatchedQuotes: quotes.length,
      returnedQuotes: Math.min(quotes.length, limit),
      matchedProviders: byProv.size,
      minUsdHr: allPriceVals.length ? _round(Math.min(...allPriceVals), 4) : null,
      medianUsdHr: _round(_median(allPriceVals), 4),
      maxUsdHr: allPriceVals.length ? _round(Math.max(...allPriceVals), 4) : null,
    },
    priceIndexSnapshot,
    providerSummary,
    quotes: quotes.slice(0, limit),
    availabilityContext,
  };
}

// ── Tool #12: compare_time_series ────────────────────────────────────────────

const TIME_SERIES_PRESETS = {
  compute_vs_token: ['line_b:ornn_b200', 'gpu:B200', 'line_c:us3_otpi', 'line_c:openrouter_vol'],
  supply_vs_rent: ['line_a:taiwan_3m_yoy', 'line_a:tsmc_yoy', 'gpu:B200', 'gpu:H100'],
  gpu_vintages: ['gpu:B300', 'gpu:B200', 'gpu:H200', 'gpu:H100', 'gpu:A100'],
};

function _buildSeriesCatalog(sandbox, lineB, lineC) {
  const catalog = new Map();

  // 1. All sandbox.json canonical series
  for (const s of sandbox.series || []) {
    if (!s || !s.id) continue;
    const rawPts = Array.isArray(s.points) ? s.points : (Array.isArray(s.series) ? s.series : []);
    const pts = rawPts
      .map((pt) => ({ date: String(pt.date || ''), value: _num(pt.value, null) }))
      .filter((pt) => pt.date && pt.value !== null);
    catalog.set(s.id, {
      id: s.id,
      label: s.label || s.name || s.id,
      unit: s.unit || null,
      frequency: s.frequency || null,
      source: 'sandbox.json',
      points: pts,
    });
  }

  // 2. Extra Line B daily series (Ornn H100/H200, Spot medians, Credit HY/IG/10Y)
  const b2ByGpu = (lineB.b2Basis || {}).byGpu || {};
  for (const gpu of ['H100', 'H200']) {
    const arr = (b2ByGpu[gpu] || {}).series || [];
    const pts = arr
      .map((pt) => ({ date: String(pt.date || ''), value: _num(pt.ornnUsdHr, null) }))
      .filter((pt) => pt.date && pt.value !== null);
    if (pts.length) {
      const id = `line_b:ornn_${gpu.toLowerCase()}`;
      catalog.set(id, {
        id,
        label: `${gpu} Ornn Real-Deal Price ($/hr)`,
        unit: 'USD/GPU-hr',
        frequency: 'daily',
        source: 'line_b.json',
        points: pts,
      });
    }
  }

  const b1Cards = (lineB.b1PricingDesk || {}).cards || {};
  for (const gpu of ['B200', 'H100', 'H200', 'B300']) {
    const arr = ((b1Cards[gpu] || {}).spot || {}).series || [];
    const pts = arr
      .map((pt) => ({ date: String(pt.date || ''), value: _num(pt.spotMedian, null) }))
      .filter((pt) => pt.date && pt.value !== null);
    if (pts.length) {
      const id = `line_b:${gpu.toLowerCase()}_spot`;
      catalog.set(id, {
        id,
        label: `${gpu} Spot Median ($/hr)`,
        unit: 'USD/GPU-hr',
        frequency: 'daily',
        source: 'line_b.json',
        points: pts,
      });
    }
  }

  const creditSeries = ((lineB.b6Credit || {}).spreads || {}).series || {};
  const creditDefs = [
    ['hy', 'line_b:credit_hy_oas', 'FRED HY Credit OAS (%)'],
    ['ig', 'line_b:credit_ig_oas', 'FRED IG Credit OAS (%)'],
    ['dgs10', 'line_b:us10y_yield', 'US 10Y Treasury Yield (%)'],
  ];
  for (const [key, id, label] of creditDefs) {
    const arr = creditSeries[key] || [];
    const pts = arr
      .map((pt) => ({ date: String(pt.date || ''), value: _num(pt.value, null) }))
      .filter((pt) => pt.date && pt.value !== null);
    if (pts.length) {
      catalog.set(id, { id, label, unit: '%', frequency: 'daily', source: 'line_b.json', points: pts });
    }
  }

  // 3. Extra Line C C1 Scissors & lab token price indices
  const c1Series = (((lineC.c1Scissors || {}).windows || {})['6M*'] || {}).series
    || (((lineC.c1Scissors || {}).windows || {})['90D'] || {}).series
    || [];
  const c1Fields = [
    ['scissorsRatio', 'line_c:scissors_ratio', 'Compute-vs-Token Scissors Ratio (x)', 'ratio'],
    ['anthropicBase100', 'line_c:anthropic_api', 'Anthropic API Index (Base 100)', 'index'],
    ['openaiBase100', 'line_c:openai_api', 'OpenAI API Index (Base 100)', 'index'],
    ['googleBase100', 'line_c:google_api', 'Google API Index (Base 100)', 'index'],
    ['deepseekBase100', 'line_c:deepseek_api', 'DeepSeek API Index (Base 100)', 'index'],
  ];
  for (const [field, id, label, unit] of c1Fields) {
    const pts = c1Series
      .map((pt) => ({ date: String(pt.date || ''), value: _num(pt[field], null) }))
      .filter((pt) => pt.date && pt.value !== null);
    if (pts.length) {
      catalog.set(id, { id, label, unit, frequency: 'daily', source: 'line_c.json', points: pts });
    }
  }

  return catalog;
}

async function _execCompareTimeSeries(params, req) {
  const [sandbox, lineB, lineC] = await Promise.all([
    loadDataJson('sandbox.json', req),
    loadDataJson('line_b.json', req),
    loadDataJson('line_c.json', req),
  ]);

  const catalog = _buildSeriesCatalog(sandbox, lineB, lineC);
  const preset = String(params.preset || 'compute_vs_token').toLowerCase();
  const windowDays = Math.max(7, Math.min(365, Number(params.window_days) || 90));
  const rebaseTo100 = params.rebase_to_100 !== false;
  const maxPoints = Math.max(5, Math.min(120, Number(params.max_points) || 60));

  let requestedIds;
  if (Array.isArray(params.series_ids) && params.series_ids.length > 0) {
    requestedIds = params.series_ids.slice(0, 8).map((s) => String(s).trim()).filter(Boolean);
  } else if (preset === 'custom') {
    throw new Error(
      `preset="custom" requires a non-empty series_ids array. Available IDs: ${Array.from(catalog.keys()).join(', ')}`,
    );
  } else if (TIME_SERIES_PRESETS[preset]) {
    requestedIds = TIME_SERIES_PRESETS[preset];
  } else {
    throw new Error(`Unknown preset "${preset}". Expected compute_vs_token, supply_vs_rent, gpu_vintages, or custom.`);
  }

  const missingIds = requestedIds.filter((id) => !catalog.has(id));
  if (missingIds.length === requestedIds.length) {
    throw new Error(
      `None of the requested series_ids were found (${missingIds.join(', ')}). Available IDs: ${Array.from(catalog.keys()).join(', ')}`,
    );
  }

  // Find common latest date anchor across matched series
  const matchedEntries = requestedIds.map((id) => catalog.get(id)).filter(Boolean);
  let anchorMs = 0;
  for (const entry of matchedEntries) {
    const last = entry.points[entry.points.length - 1];
    const ms = last ? _parseIsoDateMs(last.date) : null;
    if (ms !== null && ms > anchorMs) anchorMs = ms;
  }
  const cutoffMs = anchorMs > 0 ? anchorMs - windowDays * 86400 * 1000 : 0;

  const seriesOut = [];
  for (const entry of matchedEntries) {
    let windowed = entry.points.filter((pt) => {
      const ms = _parseIsoDateMs(pt.date);
      return ms === null ? true : ms >= cutoffMs;
    });
    // Ensure low-frequency (monthly/quarterly) series still return meaningful period span (>= 4 pts if available)
    if (windowed.length < 4 && entry.points.length >= 4) {
      windowed = entry.points.slice(-Math.min(entry.points.length, 6));
    }
    if (!windowed.length) continue;

    const vals = windowed.map((p) => p.value);
    const startPt = windowed[0];
    const endPt = windowed[windowed.length - 1];
    const minVal = Math.min(...vals);
    const maxVal = Math.max(...vals);
    const deltaAbs = _round(endPt.value - startPt.value, 4);
    const deltaPct = Math.abs(startPt.value) > 1e-9
      ? _round(((endPt.value - startPt.value) / Math.abs(startPt.value)) * 100, 2)
      : null;

    // Only rebase strictly positive level series; signed YoY/rate series keep raw values
    const isSignedRate = entry.id.includes('yoy') || entry.id.includes('3m3m') || minVal <= 0 || startPt.value <= 0;
    const canRebase = rebaseTo100 && !isSignedRate;

    const sampled = _downsamplePoints(windowed, maxPoints).map((pt) => {
      if (canRebase) {
        return {
          date: pt.date,
          value: _round(pt.value, 4),
          rebased: _round((pt.value / startPt.value) * 100, 2),
        };
      }
      return { date: pt.date, value: _round(pt.value, 4) };
    });

    seriesOut.push({
      id: entry.id,
      label: entry.label,
      unit: entry.unit,
      source: entry.source,
      pointCountRaw: windowed.length,
      pointCountReturned: sampled.length,
      rebasedTo100: canRebase,
      ...(rebaseTo100 && !canRebase ? { rebaseSkippedReason: 'Signed percentage/rate or non-positive series; raw values preserved.' } : {}),
      startDate: startPt.date,
      endDate: endPt.date,
      startValue: _round(startPt.value, 4),
      endValue: _round(endPt.value, 4),
      minValue: _round(minVal, 4),
      maxValue: _round(maxVal, 4),
      deltaAbs,
      deltaPct,
      points: sampled,
    });
  }

  // Relative performance spread across rebased series
  const rebasedLeaders = seriesOut
    .filter((s) => s.rebasedTo100 && s.deltaPct !== null)
    .map((s) => ({ id: s.id, label: s.label, deltaPct: s.deltaPct }))
    .sort((a, b) => b.deltaPct - a.deltaPct);

  return {
    preset,
    windowDays,
    windowAnchorDate: anchorMs > 0 ? new Date(anchorMs).toISOString().slice(0, 10) : null,
    windowStartDate: cutoffMs > 0 ? new Date(cutoffMs).toISOString().slice(0, 10) : null,
    rebaseTo100Requested: rebaseTo100,
    maxPoints,
    missingSeriesIds: missingIds,
    relativeSpreadSummary: rebasedLeaders.length >= 2
      ? {
        strongest: rebasedLeaders[0],
        weakest: rebasedLeaders[rebasedLeaders.length - 1],
        spreadPp: _round(rebasedLeaders[0].deltaPct - rebasedLeaders[rebasedLeaders.length - 1].deltaPct, 2),
      }
      : null,
    series: seriesOut,
    availableSeriesIds: Array.from(catalog.keys()),
  };
}

// ── Tool #13: get_regime_diff_and_changelog ──────────────────────────────────

async function _execRegimeDiffAndChangelog(params, req) {
  const [transitions, changelog, summary] = await Promise.all([
    loadDataJson('transitions.json', req),
    loadDataJson('changelog.json', req),
    loadDataJson('summary.json', req),
  ]);

  const days = Math.max(1, Math.min(180, Number(params.days) || 14));
  const category = String(params.category || 'all').toLowerCase();
  const limit = Math.max(1, Math.min(60, Number(params.limit) || 25));

  const asOfDate = (summary.meta || {}).maxDate
    || transitions.historyWindowEnd
    || changelog.as_of
    || new Date().toISOString().slice(0, 10);
  const cutoffDate = _isoDateShiftDays(asOfDate, -days) || '1970-01-01';

  const timeline = [];
  const countsByCategory = {
    thesis_clock: 0,
    credit_regime: 0,
    pricing_changelog: 0,
  };

  // 1. transitions.json (clock_transition -> thesis_clock, credit_regime -> credit_regime)
  for (const ev of transitions.events || []) {
    const mappedCat = ev.category === 'credit_regime' ? 'credit_regime' : 'thesis_clock';
    const d = String(ev.date || '');
    if (d < cutoffDate) continue;
    countsByCategory[mappedCat] += 1;
    if (category !== 'all' && category !== mappedCat) continue;
    timeline.push({
      date: d,
      category: mappedCat,
      source: 'transitions.json',
      subject: ev.clockId || ev.category,
      title: ev.clockTitleEn || ev.clockTitle || ev.category,
      fromState: ev.fromStateEn || ev.fromState || null,
      toState: ev.toStateEn || ev.toState || null,
      direction: ev.direction || null,
      summary: ev.summary || null,
      anchor: ev.anchor || null,
    });
  }

  // 2. changelog.json (weekly supply index revisions -> pricing_changelog)
  for (const ch of changelog.events || []) {
    const weekStart = String(ch.week_start || '');
    const weekEnd = _isoDateShiftDays(weekStart, 6) || weekStart;
    if (weekEnd < cutoffDate) continue;
    countsByCategory.pricing_changelog += 1;
    if (category !== 'all' && category !== 'pricing_changelog') continue;
    timeline.push({
      date: weekStart,
      category: 'pricing_changelog',
      source: 'changelog.json',
      subject: ch.card,
      title: `${ch.card_name || ch.card} (${ch.iso_week}, ${ch.vintage})`,
      medianUsdHr: ch.median,
      indexValue: ch.index,
      indexChangePct: ch.index_change_pct,
      providerCount: ch.provider_count,
      status: ch.status,
      summary: `${ch.card} weekly median $${ch.median}/hr (${ch.index_change_pct != null ? `${ch.index_change_pct >= 0 ? '+' : ''}${ch.index_change_pct}% WoW` : 'base week'}, ${ch.provider_count} providers, ${ch.vintage}).`,
    });
  }

  timeline.sort((a, b) => String(b.date || '').localeCompare(String(a.date || '')));

  const recentEvents = (summary.events || []).filter((e) => !e.date || String(e.date) >= cutoffDate);

  return {
    asOfDate,
    windowDays: days,
    windowStartDate: cutoffDate,
    categoryFilter: category,
    whatChanged7d: (summary.thesis || {}).whatChanged || null,
    auditMeta: {
      historyWindowStart: transitions.historyWindowStart,
      historyWindowEnd: transitions.historyWindowEnd,
      snapshotsAudited: transitions.snapshotsAudited,
      filteredJitterCount: transitions.filteredJitterCount,
      filteredWarmupCount: transitions.filteredWarmupCount,
      filteredNoopCount: transitions.filteredNoopCount,
      totalHistoricalTransitions: transitions.totalEvents,
    },
    countsInWindow: countsByCategory,
    returnedCount: Math.min(timeline.length, limit),
    totalMatchingCount: timeline.length,
    timeline: timeline.slice(0, limit),
    recentIndustryEvents: recentEvents,
  };
}

// ── Unified Tool Executor (All 13 Tools + Uniform _meta Envelope) ────────────

async function _executeToolRaw(name, args, req) {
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
      if (Array.isArray(m)) {
        if (gpu === 'ALL') return m;
        return m.filter((item) => item && String(item.gpu || '').toUpperCase() === gpu);
      }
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
      out.siliconPowerMismatch = _omitKeys(lineA.siliconPowerMismatch, ['quarterlySeries', 'series', 'quarters']);
    }

    if (section === 'all' || section === 'grid_power') {
      const a3 = lineA.a3GridPermitting || {};
      out.a3GridPermitting = section === 'all'
        ? {
          ..._omitKeys(a3, ['stateTable', 'baTable']),
          topStates: Array.isArray(a3.stateTable) ? a3.stateTable.slice(0, 10) : undefined,
        }
        : a3;
      out.gridStartsMomentum = _omitKeys(lineA.gridStartsMomentum, ['series', 'monthly']);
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

    const gpuCap = gpu.charAt(0) + gpu.slice(1).toLowerCase();
    const hwHeadline = {
      gpu,
      headlineBasis: c2.headlineBasis,
      shareWeightedOwnedGm60Pct: c2[`shareWeighted${gpuCap}OwnedGm60Pct`],
      shareWeightedRentalGm60Pct: c2[`shareWeighted${gpuCap}RentalGm60Pct`],
      familyDedupedOwnedGm60Pct: c2[`familyDeduped${gpuCap}OwnedGm60Pct`],
      familyDedupedRentalGm60Pct: c2[`familyDeduped${gpuCap}RentalGm60Pct`],
      medianOwnedGm60Pct: c2[`median${gpuCap}OwnedGm60Pct`],
      medianRentalGm60Pct: c2[`median${gpuCap}RentalGm60Pct`],
      familySummary: (c2.familySummary || {})[gpu.toLowerCase()] || (c2.familySummary || {})[gpu] || null,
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
      const aliasMap = {
        redline: new Set(['redline', 'falsified']),
        falsified: new Set(['redline', 'falsified']),
        healthy: new Set(['healthy', 'intact']),
        intact: new Set(['healthy', 'intact']),
        watch: new Set(['watch']),
      };
      const allowed = aliasMap[statusFilter] || new Set([statusFilter]);
      items = items.filter((it) => allowed.has(String(it.status || '').toLowerCase()));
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

  if (name === 'run_seesaw_stress_test') {
    return _execSeesawStressTest(params, req);
  }
  if (name === 'audit_external_claim') {
    return _execAuditExternalClaim(params, req);
  }
  if (name === 'get_provider_and_gpu_quotes') {
    return _execProviderAndGpuQuotes(params, req);
  }
  if (name === 'compare_time_series') {
    return _execCompareTimeSeries(params, req);
  }
  if (name === 'get_regime_diff_and_changelog') {
    return _execRegimeDiffAndChangelog(params, req);
  }

  throw new Error(`Unknown tool: ${name}`);
}

async function executeTool(name, args, req) {
  const [payload, _meta] = await Promise.all([
    _executeToolRaw(name, args, req),
    buildProvenanceMeta(name, req),
  ]);
  return { _meta, ...payload };
}

// ── Resource Reader ──────────────────────────────────────────────────────────

async function readResource(uri, req) {
  if (uri === 'ai-compute://llms.txt') {
    const text = await loadPublicText('llms.txt', req);
    return { contents: [{ uri, mimeType: 'text/plain', text }] };
  }
  if (uri === 'ai-compute://feed.xml') {
    const text = await loadPublicText('feed.xml', req);
    return { contents: [{ uri, mimeType: 'application/xml', text }] };
  }

  const allowed = {
    'ai-compute://data/manifest.json': 'manifest.json',
    'ai-compute://data/summary.json': 'summary.json',
    'ai-compute://data/coverage.json': 'coverage.json',
    'ai-compute://data/transitions.json': 'transitions.json',
    'ai-compute://data/sandbox.json': 'sandbox.json',
    'ai-compute://data/providers.json': 'providers.json',
  };
  const file = allowed[uri];
  if (file) {
    const data = await loadDataJson(file, req);
    return {
      contents: [{ uri, mimeType: 'application/json', text: JSON.stringify(data, null, 2) }],
    };
  }

  const piMatch = /^ai-compute:\/\/data\/price-index\/([a-zA-Z0-9-]+)\.json$/.exec(uri);
  if (piMatch) {
    const data = await loadPriceIndexGpuJson(piMatch[1], req);
    return {
      contents: [{ uri, mimeType: 'application/json', text: JSON.stringify(data, null, 2) }],
    };
  }

  throw new Error(`Unknown resource URI: ${uri}`);
}

// ── JSON-RPC 2.0 Dispatcher ──────────────────────────────────────────────────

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
        prompts: { listChanged: false },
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

  if (method === 'prompts/list') {
    return _rpcResult(id, { prompts: PROMPT_DEFINITIONS });
  }

  if (method === 'prompts/get') {
    const promptName = params && typeof params.name === 'string' ? params.name : '';
    const promptArgs = params && params.arguments ? params.arguments : {};
    if (!promptName) {
      return _rpcError(id, -32602, 'Missing required parameter: name');
    }
    const exists = PROMPT_DEFINITIONS.some((p) => p.name === promptName);
    if (!exists) {
      return _rpcError(id, -32602, `Unknown prompt: ${promptName}`);
    }
    try {
      const promptResult = getPrompt(promptName, promptArgs);
      return _rpcResult(id, promptResult);
    } catch (err) {
      return _rpcError(id, -32602, err.message);
    }
  }

  if (method === 'resources/list') {
    return _rpcResult(id, { resources: RESOURCE_DEFINITIONS });
  }

  if (method === 'resources/templates/list') {
    return _rpcResult(id, { resourceTemplates: RESOURCE_TEMPLATE_DEFINITIONS });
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

// ── HTTP Transport Layer (Vercel Serverless Handler) ─────────────────────────

function _setCors(res) {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, DELETE, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type, Accept, Mcp-Session-Id, MCP-Protocol-Version');
  res.setHeader('Access-Control-Expose-Headers', 'Mcp-Session-Id, MCP-Protocol-Version');
}

class BodyTooLargeError extends Error {
  constructor(limitBytes) {
    super(`Request body exceeds ${Math.round(limitBytes / 1024)} KB limit`);
    this.code = 'BODY_TOO_LARGE';
  }
}

async function _readBody(req) {
  const contentLength = req && req.headers ? Number(req.headers['content-length']) : NaN;
  if (Number.isFinite(contentLength) && contentLength > MAX_BODY_BYTES) {
    throw new BodyTooLargeError(MAX_BODY_BYTES);
  }

  if (req.body !== undefined && req.body !== null) {
    if (typeof req.body === 'string') {
      if (Buffer.byteLength(req.body, 'utf8') > MAX_BODY_BYTES) {
        throw new BodyTooLargeError(MAX_BODY_BYTES);
      }
      return JSON.parse(req.body);
    }
    const serialized = JSON.stringify(req.body);
    if (Buffer.byteLength(serialized, 'utf8') > MAX_BODY_BYTES) {
      throw new BodyTooLargeError(MAX_BODY_BYTES);
    }
    return req.body;
  }

  const chunks = [];
  let totalBytes = 0;
  for await (const chunk of req) {
    const buf = typeof chunk === 'string' ? Buffer.from(chunk, 'utf8') : Buffer.from(chunk);
    totalBytes += buf.length;
    if (totalBytes > MAX_BODY_BYTES) {
      throw new BodyTooLargeError(MAX_BODY_BYTES);
    }
    chunks.push(buf);
  }
  const raw = Buffer.concat(chunks).toString('utf8').trim();
  if (!raw) return null;
  return JSON.parse(raw);
}

function _isSseOnlyGetRequest(req) {
  const accept = String((req && req.headers && req.headers.accept) || '').toLowerCase();
  if (!accept.includes('text/event-stream')) return false;
  if (accept.includes('application/json') || accept.includes('text/html') || accept.includes('*/*')) {
    return false;
  }
  return true;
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
    // Per Streamable HTTP MCP spec: return 405 if client explicitly requests SSE stream on GET
    if (_isSseOnlyGetRequest(req)) {
      res.statusCode = 405;
      res.setHeader('Allow', 'POST, DELETE, OPTIONS');
      res.setHeader('Content-Type', 'application/json; charset=utf-8');
      return res.end(
        JSON.stringify({
          error: 'Method Not Allowed: Server-initiated SSE streams are not enabled on this stateless Streamable HTTP MCP endpoint. Use POST /api/mcp with JSON-RPC 2.0.',
        }),
      );
    }

    const origin = _originFromReq(req);
    const endpoint = `${origin}/api/mcp`;
    let meta = {};
    let covSummary = {};
    try {
      const [summary, coverage] = await Promise.all([
        loadDataJson('summary.json', req),
        loadDataJson('coverage.json', req),
      ]);
      meta = summary.meta || {};
      covSummary = coverage.summary || {};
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
          collectorsHealthy: covSummary.healthyCollectors != null && covSummary.totalCollectors != null
            ? `${covSummary.healthyCollectors}/${covSummary.totalCollectors}`
            : null,
          counts: {
            tools: TOOL_DEFINITIONS.length,
            prompts: PROMPT_DEFINITIONS.length,
            resources: RESOURCE_DEFINITIONS.length,
            resourceTemplates: RESOURCE_TEMPLATE_DEFINITIONS.length,
          },
          limits: {
            maxBodyBytes: MAX_BODY_BYTES,
            maxBatchSize: MAX_BATCH_SIZE,
          },
          tools: TOOL_DEFINITIONS.map((t) => ({ name: t.name, description: t.description })),
          prompts: PROMPT_DEFINITIONS.map((p) => ({ name: p.name, description: p.description, arguments: p.arguments })),
          resources: RESOURCE_DEFINITIONS.map((r) => ({ uri: r.uri, name: r.name, mimeType: r.mimeType })),
          resourceTemplates: RESOURCE_TEMPLATE_DEFINITIONS.map((rt) => ({
            uriTemplate: rt.uriTemplate,
            name: rt.name,
            mimeType: rt.mimeType,
          })),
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
    res.setHeader('Content-Type', 'application/json; charset=utf-8');
    if (err && err.code === 'BODY_TOO_LARGE') {
      res.statusCode = 413;
      return res.end(JSON.stringify(_rpcError(null, -32600, err.message)));
    }
    res.statusCode = 400;
    return res.end(JSON.stringify(_rpcError(null, -32700, `Parse error: ${err.message}`)));
  }

  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.setHeader('Cache-Control', 'no-store');

  if (Array.isArray(body)) {
    if (body.length === 0) {
      res.statusCode = 400;
      return res.end(JSON.stringify(_rpcError(null, -32600, 'Empty JSON-RPC batch')));
    }
    if (body.length > MAX_BATCH_SIZE) {
      res.statusCode = 400;
      return res.end(JSON.stringify(_rpcError(null, -32600, `JSON-RPC batch size ${body.length} exceeds limit of ${MAX_BATCH_SIZE}`)));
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
module.exports.getPrompt = getPrompt;
module.exports.TOOL_DEFINITIONS = TOOL_DEFINITIONS;
module.exports.PROMPT_DEFINITIONS = PROMPT_DEFINITIONS;
module.exports.RESOURCE_DEFINITIONS = RESOURCE_DEFINITIONS;
module.exports.RESOURCE_TEMPLATE_DEFINITIONS = RESOURCE_TEMPLATE_DEFINITIONS;
