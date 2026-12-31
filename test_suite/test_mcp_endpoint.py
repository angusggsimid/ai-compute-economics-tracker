"""Tests for the public read-only Streamable HTTP MCP endpoint (api/mcp.js)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
MCP_PATH = ROOT / "api" / "mcp.js"

NODE_BIN = shutil.which("node")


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
    inc = ((vercel_cfg.get("functions") or {}).get("api/mcp.js") or {}).get("includeFiles", "")
    assert "public/" in inc and "data/*.json" in inc


def test_mcp_get_discovery_and_cors():
    out = _run_node(
        """
        const handler = require('./api/mcp.js');
        (async () => {
          const headers = {};
          let body = '';
          const res = {
            statusCode: 0,
            setHeader(k, v) { headers[k.toLowerCase()] = v; },
            end(chunk) { body = chunk || ''; }
          };
          await handler({ method: 'GET', headers: { host: 'example.test', 'x-forwarded-proto': 'https' } }, res);
          console.log(JSON.stringify({ statusCode: res.statusCode, headers, body: JSON.parse(body) }));
        })();
        """
    )
    assert out["statusCode"] == 200
    assert out["headers"]["access-control-allow-origin"] == "*"
    body = out["body"]
    assert body["transport"] == "streamable-http"
    assert body["endpoint"] == "https://example.test/api/mcp"
    assert len(body["tools"]) == 8
    assert len(body["resources"]) == 5
    assert body["dataAsOf"]
    assert len(body["mandatoryGuardrails"]) >= 8


def test_mcp_initialize_and_tools_list():
    out = _run_node(
        """
        const mcp = require('./api/mcp.js');
        (async () => {
          const init = await mcp.handleJsonRpcMessage(
            { jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2025-03-26' } },
            {}
          );
          const list = await mcp.handleJsonRpcMessage(
            { jsonrpc: '2.0', id: 2, method: 'tools/list', params: {} },
            {}
          );
          const notif = await mcp.handleJsonRpcMessage(
            { jsonrpc: '2.0', method: 'notifications/initialized' },
            {}
          );
          const resList = await mcp.handleJsonRpcMessage(
            { jsonrpc: '2.0', id: 3, method: 'resources/list', params: {} },
            {}
          );
          console.log(JSON.stringify({ init, list, notif, resList }));
        })();
        """
    )
    init_res = out["init"]["result"]
    assert init_res["protocolVersion"] == "2025-03-26"
    assert init_res["serverInfo"]["name"] == "ai-compute-economics-monitor"
    assert "NEVER sum" in init_res["instructions"]
    assert out["notif"] is None

    tools = out["list"]["result"]["tools"]
    assert len(tools) == 8
    for t in tools:
        assert t["annotations"]["readOnlyHint"] is True
        assert t["annotations"]["destructiveHint"] is False
        assert t["inputSchema"]["type"] == "object"

    resources = out["resList"]["result"]["resources"]
    assert len(resources) == 5


def test_mcp_all_eight_tools_and_resources_execute_compactly():
    out = _run_node(
        """
        const mcp = require('./api/mcp.js');
        (async () => {
          const calls = [
            ['get_macro_summary', {}],
            ['get_gpu_pricing_and_basis', { gpu: 'B200' }],
            ['get_gpu_pricing_and_basis', { gpu: 'ALL', include_series: false }],
            ['get_gpu_availability', { gpu: 'B200' }],
            ['get_hyperscaler_capex_and_credit', {}],
            ['get_supply_chain_and_memory', { section: 'memory_prices', region: 'us_eu' }],
            ['get_supply_chain_and_memory', { section: 'all' }],
            ['get_token_economics_and_margins', { gpu: 'B200' }],
            ['get_cycle_diagnostics_and_scorecard', { status_filter: 'redline' }],
            ['get_data_coverage_and_health', { line: 'all' }],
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
              args,
              isError: resp.result.isError,
              chars: text.length,
              keys: Object.keys(parsed),
            });
          }
          const llms = await mcp.handleJsonRpcMessage(
            { jsonrpc: '2.0', id: 11, method: 'resources/read', params: { uri: 'ai-compute://llms.txt' } },
            {}
          );
          const sumRes = await mcp.handleJsonRpcMessage(
            { jsonrpc: '2.0', id: 12, method: 'resources/read', params: { uri: 'ai-compute://data/summary.json' } },
            {}
          );
          console.log(JSON.stringify({
            results,
            llmsLen: llms.result.contents[0].text.length,
            sumHasMeta: Boolean(JSON.parse(sumRes.result.contents[0].text).meta),
          }));
        })();
        """
    )
    for r in out["results"]:
        assert r["isError"] is False, f"Tool {r['name']} returned error"
        assert r["chars"] < 120_000, f"Tool {r['name']} payload too bloated ({r['chars']} chars)"
        assert len(r["keys"]) >= 2
    assert out["llmsLen"] > 500
    assert out["sumHasMeta"] is True


def test_mcp_error_handling_and_batch():
    out = _run_node(
        """
        const handler = require('./api/mcp.js');
        (async () => {
          async function post(payload) {
            let body = '';
            const res = { statusCode: 0, setHeader() {}, end(c) { body = c || ''; } };
            await handler({ method: 'POST', headers: {}, body: payload }, res);
            return { statusCode: res.statusCode, body: body ? JSON.parse(body) : null };
          }
          const unknownTool = await post({ jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name: 'nope' } });
          const badGpu = await post({ jsonrpc: '2.0', id: 2, method: 'tools/call', params: { name: 'get_gpu_pricing_and_basis', arguments: { gpu: 'FAKE99' } } });
          const unknownMethod = await post({ jsonrpc: '2.0', id: 3, method: 'foo/bar' });
          const batch = await post([
            { jsonrpc: '2.0', id: 4, method: 'ping' },
            { jsonrpc: '2.0', method: 'notifications/initialized' },
          ]);
          console.log(JSON.stringify({ unknownTool, badGpu, unknownMethod, batch }));
        })();
        """
    )
    assert out["unknownTool"]["body"]["error"]["code"] == -32602
    assert out["badGpu"]["body"]["result"]["isError"] is True
    assert out["unknownMethod"]["body"]["error"]["code"] == -32601
    assert out["batch"]["statusCode"] == 200
    assert len(out["batch"]["body"]) == 1
    assert out["batch"]["body"][0]["id"] == 4
