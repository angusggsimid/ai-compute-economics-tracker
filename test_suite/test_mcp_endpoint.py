"""Comprehensive tests for the public read-only Streamable HTTP MCP endpoint (api/mcp.js)."""

from __future__ import annotations

import json
import math
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
MCP_PATH = ROOT / "api" / "mcp.js"
LINE_C_PATH = ROOT / "public" / "data" / "line_c.json"

NODE_BIN = shutil.which("node")

EXPECTED_13_TOOLS = [
    "get_macro_summary",
    "get_gpu_pricing_and_basis",
    "get_gpu_availability",
    "get_hyperscaler_capex_and_credit",
    "get_supply_chain_and_memory",
    "get_token_economics_and_margins",
    "get_cycle_diagnostics_and_scorecard",
    "get_data_coverage_and_health",
    "run_seesaw_stress_test",
    "audit_external_claim",
    "get_provider_and_gpu_quotes",
    "compare_time_series",
    "get_regime_diff_and_changelog",
]

EXPECTED_4_PROMPTS = [
    "weekly_buy_side_briefing",
    "fact_check_sell_side_report",
    "gpu_unit_economics_deep_dive",
    "earnings_season_redline_check",
]

EXPECTED_8_RESOURCES = [
    "ai-compute://llms.txt",
    "ai-compute://feed.xml",
    "ai-compute://data/manifest.json",
    "ai-compute://data/summary.json",
    "ai-compute://data/coverage.json",
    "ai-compute://data/transitions.json",
    "ai-compute://data/sandbox.json",
    "ai-compute://data/providers.json",
]


def _run_node(script: str) -> dict:
    if not NODE_BIN:
        pytest.skip("node runtime not installed")
    proc = subprocess.run(
        [NODE_BIN, "-e", script],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, f"node failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
    return json.loads(proc.stdout)


def test_mcp_file_exists_and_vercel_bundles_data():
    assert MCP_PATH.exists(), "api/mcp.js missing"
    vercel_cfg = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
    fn_cfg = (vercel_cfg.get("functions") or {}).get("api/mcp.js") or {}
    inc = fn_cfg.get("includeFiles", "")
    assert "public/" in inc
    assert "llms.txt" in inc
    assert "feed.xml" in inc
    assert "data/*.json" in inc
    assert "data/price-index/*.json" in inc
    assert fn_cfg.get("maxDuration") == 10


def test_mcp_get_discovery_cors_and_sse_405():
    out = _run_node(
        """
        const handler = require('./api/mcp.js');
        (async () => {
          async function call(req) {
            const headers = {};
            let body = '';
            const res = {
              statusCode: 0,
              setHeader(k, v) { headers[k.toLowerCase()] = v; },
              end(chunk) { body = chunk || ''; }
            };
            await handler(req, res);
            return { statusCode: res.statusCode, headers, raw: body, body: body ? JSON.parse(body) : null };
          }
          const getDisc = await call({
            method: 'GET',
            headers: { host: 'example.test', 'x-forwarded-proto': 'https', accept: 'application/json' },
          });
          const getSse = await call({
            method: 'GET',
            headers: { host: 'example.test', accept: 'text/event-stream' },
          });
          const opts = await call({ method: 'OPTIONS', headers: {} });
          const del = await call({ method: 'DELETE', headers: {} });
          console.log(JSON.stringify({ getDisc, getSse, opts, del }));
        })();
        """
    )
    disc = out["getDisc"]
    assert disc["statusCode"] == 200
    assert disc["headers"]["access-control-allow-origin"] == "*"
    body = disc["body"]
    assert body["transport"] == "streamable-http"
    assert body["auth"] == "none (public read-only)"
    assert body["endpoint"] == "https://example.test/api/mcp"
    assert body["dataAsOf"]
    assert [t["name"] for t in body["tools"]] == EXPECTED_13_TOOLS
    assert [p["name"] for p in body["prompts"]] == EXPECTED_4_PROMPTS
    assert [r["uri"] for r in body["resources"]] == EXPECTED_8_RESOURCES
    assert len(body["resourceTemplates"]) == 1
    assert body["resourceTemplates"][0]["uriTemplate"] == "ai-compute://data/price-index/{gpu}.json"
    assert body["counts"] == {"tools": 13, "prompts": 4, "resources": 8, "resourceTemplates": 1}
    assert len(body["mandatoryGuardrails"]) >= 9

    sse = out["getSse"]
    assert sse["statusCode"] == 405
    assert "POST" in sse["headers"].get("allow", "")

    assert out["opts"]["statusCode"] == 204
    assert out["del"]["statusCode"] == 200
    assert out["del"]["body"]["stateless"] is True


def test_mcp_initialize_prompts_and_resources_lifecycle():
    out = _run_node(
        """
        const handler = require('./api/mcp.js');
        (async () => {
          async function post(payload) {
            let body = '';
            const res = { statusCode: 0, setHeader() {}, end(c) { body = c || ''; } };
            await handler({ method: 'POST', headers: {}, body: payload }, res);
            return { statusCode: res.statusCode, raw: body, body: body ? JSON.parse(body) : null };
          }

          const init = await post({ jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2025-03-26' } });
          const notif = await post({ jsonrpc: '2.0', method: 'notifications/initialized' });
          const toolsList = await post({ jsonrpc: '2.0', id: 2, method: 'tools/list', params: {} });
          const promptsList = await post({ jsonrpc: '2.0', id: 3, method: 'prompts/list', params: {} });

          const promptGets = {};
          const promptSpecs = [
            ['weekly_buy_side_briefing', { lang: 'en' }],
            ['fact_check_sell_side_report', { claim: 'B200 rents collapsed 50%', source_name: 'Street Note', lang: 'zh' }],
            ['gpu_unit_economics_deep_dive', { gpu: 'B200', target_rent_usd_hr: 4.5 }],
            ['earnings_season_redline_check', { company: 'MSFT', lang: 'en' }],
          ];
          for (const [name, args] of promptSpecs) {
            promptGets[name] = await post({ jsonrpc: '2.0', id: 10, method: 'prompts/get', params: { name, arguments: args } });
          }

          const resList = await post({ jsonrpc: '2.0', id: 4, method: 'resources/list', params: {} });
          const tmplList = await post({ jsonrpc: '2.0', id: 5, method: 'resources/templates/list', params: {} });
          const readLlms = await post({ jsonrpc: '2.0', id: 6, method: 'resources/read', params: { uri: 'ai-compute://llms.txt' } });
          const readFeed = await post({ jsonrpc: '2.0', id: 7, method: 'resources/read', params: { uri: 'ai-compute://feed.xml' } });
          const readB200Idx = await post({ jsonrpc: '2.0', id: 8, method: 'resources/read', params: { uri: 'ai-compute://data/price-index/b200.json' } });
          const readSummary = await post({ jsonrpc: '2.0', id: 9, method: 'resources/read', params: { uri: 'ai-compute://data/summary.json' } });

          console.log(JSON.stringify({
            init, notif, toolsList, promptsList, promptGets,
            resList, tmplList,
            llmsLen: readLlms.body.result.contents[0].text.length,
            feedHead: readFeed.body.result.contents[0].text.slice(0, 120),
            feedMime: readFeed.body.result.contents[0].mimeType,
            b200Idx: JSON.parse(readB200Idx.body.result.contents[0].text),
            summaryHasMeta: Boolean(JSON.parse(readSummary.body.result.contents[0].text).meta),
          }));
        })();
        """
    )
    init_res = out["init"]["body"]["result"]
    assert init_res["protocolVersion"] == "2025-03-26"
    assert init_res["serverInfo"]["name"] == "ai-compute-economics-monitor"
    assert init_res["serverInfo"]["version"] == "2.0.0"
    assert "tools" in init_res["capabilities"]
    assert "prompts" in init_res["capabilities"]
    assert "resources" in init_res["capabilities"]
    assert "NEVER sum" in init_res["instructions"]

    assert out["notif"]["statusCode"] == 202
    assert out["notif"]["raw"] == ""

    tools = out["toolsList"]["body"]["result"]["tools"]
    assert [t["name"] for t in tools] == EXPECTED_13_TOOLS
    for t in tools:
        assert t["annotations"]["readOnlyHint"] is True
        assert t["annotations"]["destructiveHint"] is False
        assert t["inputSchema"]["type"] == "object"

    prompts = out["promptsList"]["body"]["result"]["prompts"]
    assert [p["name"] for p in prompts] == EXPECTED_4_PROMPTS
    for pname in EXPECTED_4_PROMPTS:
        resp = out["promptGets"][pname]["body"]
        assert "result" in resp, f"prompts/get failed for {pname}: {resp}"
        msgs = resp["result"]["messages"]
        assert len(msgs) >= 1
        txt = msgs[0]["content"]["text"]
        assert len(txt) > 200
        assert "NEVER sum" in txt

    resources = out["resList"]["body"]["result"]["resources"]
    assert [r["uri"] for r in resources] == EXPECTED_8_RESOURCES
    templates = out["tmplList"]["body"]["result"]["resourceTemplates"]
    assert len(templates) == 1
    assert templates[0]["uriTemplate"] == "ai-compute://data/price-index/{gpu}.json"

    assert out["llmsLen"] > 1000
    assert out["feedMime"] == "application/xml"
    assert "<rss" in out["feedHead"] or "<?xml" in out["feedHead"]
    b200_card = (out["b200Idx"].get("cards") or {}).get("B200") or {}
    assert b200_card.get("latest") and b200_card.get("as_of")
    assert out["summaryHasMeta"] is True


def test_mcp_all_thirteen_tools_compact_with_uniform_provenance_envelope():
    out = _run_node(
        """
        const mcp = require('./api/mcp.js');
        (async () => {
          const calls = [
            ['get_macro_summary', {}],
            ['get_gpu_pricing_and_basis', { gpu: 'ALL', include_series: false }],
            ['get_gpu_availability', { gpu: 'B200' }],
            ['get_hyperscaler_capex_and_credit', {}],
            ['get_supply_chain_and_memory', { section: 'all' }],
            ['get_token_economics_and_margins', { gpu: 'B200' }],
            ['get_cycle_diagnostics_and_scorecard', { status_filter: 'all' }],
            ['get_data_coverage_and_health', { line: 'all' }],
            ['run_seesaw_stress_test', { gpu: 'B200' }],
            ['audit_external_claim', { claim: 'B200 GPU rentals remain tight while hyperscaler FCF is under strain' }],
            ['get_provider_and_gpu_quotes', { gpu: 'B200', in_stock_only: true }],
            ['compare_time_series', { preset: 'compute_vs_token', window_days: 90, rebase_to_100: true }],
            ['get_regime_diff_and_changelog', { days: 14 }],
          ];
          const results = [];
          for (const [name, args] of calls) {
            const resp = await mcp.handleJsonRpcMessage(
              { jsonrpc: '2.0', id: 10, method: 'tools/call', params: { name, arguments: args } },
              {}
            );
            const text = resp.result.content[0].text;
            const parsed = JSON.parse(text);
            results.push({
              name,
              isError: resp.result.isError,
              bytes: Buffer.byteLength(text, 'utf8'),
              hasStructured: Boolean(resp.result.structuredContent),
              meta: parsed._meta || null,
              keyCount: Object.keys(parsed).length,
            });
          }
          console.log(JSON.stringify({ results }));
        })();
        """
    )
    seen = [r["name"] for r in out["results"]]
    assert seen == EXPECTED_13_TOOLS
    for r in out["results"]:
        assert r["isError"] is False, f"Tool {r['name']} returned error"
        assert r["bytes"] < 75_000, f"Tool {r['name']} payload too large ({r['bytes']} bytes >= 75 KB)"
        assert r["hasStructured"] is True
        assert r["keyCount"] >= 3
        meta = r["meta"]
        assert isinstance(meta, dict), f"Tool {r['name']} missing _meta"
        assert meta.get("dataAsOf"), f"Tool {r['name']} missing _meta.dataAsOf"
        assert isinstance(meta.get("healthyCollectors"), int)
        assert isinstance(meta.get("totalCollectors"), int) and meta["totalCollectors"] >= 19
        assert meta["healthyCollectors"] <= meta["totalCollectors"]
        assert meta.get("tool") == r["name"]
        assert isinstance(meta.get("guardrailsApplied"), list) and len(meta["guardrailsApplied"]) >= 1


def test_mcp_math_audit_seesaw_stress_test():
    line_c = json.loads(LINE_C_PATH.read_text(encoding="utf-8"))
    c2 = line_c["c2Profitability"]
    expected_b200_sw_gm = c2["shareWeightedB200RentalGm60Pct"]
    expected_b200_fam_gm = c2["familyDedupedB200RentalGm60Pct"]

    # Independent closed-form share-weighted breakeven rent from public/data/line_c.json
    share_sum = 0.0
    inv_rev_sum = 0.0
    for m in c2["models"]:
        hw = (m.get("hardware") or {}).get("b200")
        if not hw:
            continue
        rev100 = hw.get("rev100UsdHr")
        share = float(m.get("sharePct") or 0.0)
        if share > 0 and isinstance(rev100, (int, float)) and rev100 > 0:
            share_sum += share
            inv_rev_sum += share / float(rev100)
    expected_be_rent = round(0.60 * (share_sum / inv_rev_sum), 2)

    out = _run_node(
        """
        const mcp = require('./api/mcp.js');
        (async () => {
          const base = await mcp.executeTool('run_seesaw_stress_test', { gpu: 'B200' }, {});
          const stress = await mcp.executeTool('run_seesaw_stress_test', { gpu: 'B200', rent_usd_hr: 4.5 }, {});
          const h100Low = await mcp.executeTool('run_seesaw_stress_test', { gpu: 'H100', utilization_pct: 40 }, {});
          const b300 = await mcp.executeTool('run_seesaw_stress_test', { gpu: 'B300' }, {});
          console.log(JSON.stringify({ base, stress, h100Low, b300 }));
        })();
        """
    )
    base = out["base"]
    stress = out["stress"]

    assert math.isclose(
        base["appLayerPan"]["shareWeightedRentalGmPct"], expected_b200_sw_gm, abs_tol=0.11
    ), f"Seesaw B200 GM {base['appLayerPan']['shareWeightedRentalGmPct']} != line_c {expected_b200_sw_gm}"
    assert math.isclose(
        base["appLayerPan"]["familyDedupedRentalGmPct"], expected_b200_fam_gm, abs_tol=0.11
    )
    be_rent = base["breakevenAnalysis"]["weightedBreakevenRentUsdHr"]
    assert math.isclose(be_rent, expected_be_rent, abs_tol=0.05), f"Breakeven {be_rent} != expected {expected_be_rent}"

    # Stress-testing B200 at $4.50/hr flips share-weighted rental GM strictly positive
    # and stretches cloud payback past baseline (and past 36m redline).
    assert stress["appLayerPan"]["shareWeightedRentalGmPct"] > 0
    assert stress["cloudLandlordPan"]["paybackMonths"] > base["cloudLandlordPan"]["paybackMonths"]
    assert stress["cloudLandlordPan"]["exceeds36mRedline"] is True

    # H100 at 40% utilization flags negative GM / unviable frontier inference
    assert out["h100Low"]["appLayerPan"]["shareWeightedRentalGmPct"] < 0
    assert out["h100Low"]["breakevenAnalysis"]["isPhysicallyUnviableAtBreakeven"] is True
    assert out["b300"]["appLayerPan"]["shareWeightedRentalGmPct"] == pytest.approx(
        c2["shareWeightedB300RentalGm60Pct"], abs=0.11
    )


def test_mcp_substance_audits_claim_quotes_timeseries_changelog():
    out = _run_node(
        """
        const mcp = require('./api/mcp.js');
        (async () => {
          const claimRent = await mcp.executeTool('audit_external_claim', {
            claim: 'B200 GPU rental prices are surging due to acute Tier-1 neocloud shortages',
          }, {});
          const claimFcf = await mcp.executeTool('audit_external_claim', {
            claim: 'Hyperscaler CAPEX surge is crushing Big-4 and Big-5 free cash flow margins and creating a D&A cliff',
          }, {});
          const claimMargin = await mcp.executeTool('audit_external_claim', {
            claim: 'Token price deflation makes open-weight app inference margins unprofitable on rented GPUs',
          }, {});
          const quotesB200 = await mcp.executeTool('get_provider_and_gpu_quotes', {
            gpu: 'B200',
            in_stock_only: true,
            sort_by: 'price_asc',
            limit: 15,
          }, {});
          const tsCompute = await mcp.executeTool('compare_time_series', {
            preset: 'compute_vs_token',
            window_days: 90,
            rebase_to_100: true,
            max_points: 40,
          }, {});
          const tsVintages = await mcp.executeTool('compare_time_series', {
            preset: 'gpu_vintages',
            window_days: 90,
            rebase_to_100: true,
            max_points: 30,
          }, {});
          const diff14 = await mcp.executeTool('get_regime_diff_and_changelog', { days: 14 }, {});
          console.log(JSON.stringify({
            claimRent, claimFcf, claimMargin, quotesB200, tsCompute, tsVintages, diff14,
          }));
        })();
        """
    )

    # 1. audit_external_claim across 3 realistic buy-side claims
    for key, expected_topic in (
        ("claimRent", "gpu_rent"),
        ("claimFcf", "capex_fcf"),
        ("claimMargin", "app_margins"),
    ):
        res = out[key]
        assert res["topicResolved"] == expected_topic, f"{key} routed to {res['topicResolved']}"
        assert res["verdictHint"]["code"]
        assert res["verdictHint"]["summary"]
        total_signals = len(res["supportingSignals"]) + len(res["contradictingSignals"])
        assert total_signals >= 3, f"{key} returned too few signals ({total_signals})"
        assert len(res["blindSpots"]) >= 1, f"{key} missing blindSpots"
        assert len(res["applicableGuardrails"]) >= 1, f"{key} missing applicableGuardrails"

    # 2. get_provider_and_gpu_quotes filtered by gpu='B200' & in_stock_only=true
    q = out["quotesB200"]
    assert q["filtersApplied"]["gpu"] == "B200"
    assert q["filtersApplied"]["in_stock_only"] is True
    assert len(q["quotes"]) >= 1
    prices = [row["usdPerGpuHour"] for row in q["quotes"]]
    assert prices == sorted(prices), "Quotes not sorted ascending"
    for row in q["quotes"]:
        assert row["cardId"].upper() == "B200"
        assert row["status"].lower() == "live"
    assert len(q["providerSummary"]) >= 1
    assert "B200" in q["availabilityContext"]

    # 3. compare_time_series returns rebased points starting at 100
    for ts_key, max_pts in (("tsCompute", 40), ("tsVintages", 30)):
        ts = out[ts_key]
        assert len(ts["series"]) >= 3
        rebased_series = [s for s in ts["series"] if s.get("rebasedTo100")]
        assert len(rebased_series) >= 3
        for s in rebased_series:
            pts = s["points"]
            assert 2 <= len(pts) <= max_pts
            assert math.isclose(pts[0]["rebased"], 100.0, abs_tol=0.01), f"{s['id']} first rebased={pts[0]['rebased']}"
            expected_delta = ((s["endValue"] - s["startValue"]) / abs(s["startValue"])) * 100.0
            assert math.isclose(s["deltaPct"], expected_delta, abs_tol=0.06)

    # 4. get_regime_diff_and_changelog returns non-empty recent changes
    diff = out["diff14"]
    assert diff["totalMatchingCount"] >= 1
    assert len(diff["timeline"]) >= 1
    assert diff["whatChanged7d"] is not None


def test_mcp_protocol_edge_cases_and_limits():
    out = _run_node(
        """
        const handler = require('./api/mcp.js');
        (async () => {
          async function post(payload, extraHeaders) {
            let body = '';
            const res = { statusCode: 0, setHeader() {}, end(c) { body = c || ''; } };
            await handler({ method: 'POST', headers: extraHeaders || {}, body: payload }, res);
            return { statusCode: res.statusCode, body: body ? JSON.parse(body) : null };
          }

          const hugePayload = JSON.stringify({
            jsonrpc: '2.0',
            id: 1,
            method: 'tools/call',
            params: { name: 'audit_external_claim', arguments: { claim: 'x'.repeat(35000) } },
          });
          const tooBig = await post(hugePayload);
          const tooManyBatch = await post(
            Array.from({ length: 11 }, (_, i) => ({ jsonrpc: '2.0', id: i + 1, method: 'ping' }))
          );
          const emptyBatch = await post([]);
          const unknownTool = await post({ jsonrpc: '2.0', id: 2, method: 'tools/call', params: { name: 'nope' } });
          const badGpu = await post({ jsonrpc: '2.0', id: 3, method: 'tools/call', params: { name: 'get_gpu_pricing_and_basis', arguments: { gpu: 'FAKE99' } } });
          const unknownPrompt = await post({ jsonrpc: '2.0', id: 4, method: 'prompts/get', params: { name: 'nope_prompt' } });
          const missingClaim = await post({ jsonrpc: '2.0', id: 5, method: 'prompts/get', params: { name: 'fact_check_sell_side_report', arguments: {} } });
          const unknownUri = await post({ jsonrpc: '2.0', id: 6, method: 'resources/read', params: { uri: 'ai-compute://data/does_not_exist.json' } });
          const badSlug = await post({ jsonrpc: '2.0', id: 7, method: 'resources/read', params: { uri: 'ai-compute://data/price-index/nonexistent-gpu.json' } });
          const unknownMethod = await post({ jsonrpc: '2.0', id: 8, method: 'foo/bar' });
          const validBatch = await post([
            { jsonrpc: '2.0', id: 9, method: 'ping' },
            { jsonrpc: '2.0', method: 'notifications/initialized' },
          ]);

          console.log(JSON.stringify({
            tooBig, tooManyBatch, emptyBatch, unknownTool, badGpu,
            unknownPrompt, missingClaim, unknownUri, badSlug, unknownMethod, validBatch,
          }));
        })();
        """
    )
    assert out["tooBig"]["statusCode"] == 413
    assert out["tooBig"]["body"]["error"]["code"] == -32600

    assert out["tooManyBatch"]["statusCode"] == 400
    assert out["tooManyBatch"]["body"]["error"]["code"] == -32600

    assert out["emptyBatch"]["statusCode"] == 400
    assert out["emptyBatch"]["body"]["error"]["code"] == -32600

    assert out["unknownTool"]["body"]["error"]["code"] == -32602
    assert out["badGpu"]["body"]["result"]["isError"] is True
    assert out["unknownPrompt"]["body"]["error"]["code"] == -32602
    assert out["missingClaim"]["body"]["error"]["code"] == -32602
    assert out["unknownUri"]["body"]["error"]["code"] == -32602
    assert out["badSlug"]["body"]["error"]["code"] == -32602
    assert out["unknownMethod"]["body"]["error"]["code"] == -32601

    assert out["validBatch"]["statusCode"] == 200
    assert len(out["validBatch"]["body"]) == 1
    assert out["validBatch"]["body"][0]["id"] == 9
