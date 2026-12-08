"""Unit tests for Phase 3 high-signal free data upgrades."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from engine.canonical_metrics import (
    epoch_quarterly_shipments,
    fred_power_summary,
    inference_margin_cushion,
    self_host_cost_per_1m_tokens,
)
from scripts.backfill_taiwan_supply_chain import (
    compute_growth_metrics,
    parse_official_openapi_rows,
    parse_roc_year_month,
    refresh as refresh_taiwan,
)
from scripts.refresh_capex_history import DEFAULT_EVENTS_YAML, load_manual_official_events


def test_parse_roc_year_month() -> None:
    assert parse_roc_year_month("11510") == (2026, 10)
    assert parse_roc_year_month("11401") == (2025, 1)
    assert parse_roc_year_month("bad") is None
    assert parse_roc_year_month("11513") is None


def test_parse_official_openapi_and_growth_math() -> None:
    twse_sample = [
        {"公司代號": "2330", "資料年月": "11510", "營業收入-當月營收": "586890319"},
        {"公司代號": "9999", "資料年月": "11510", "營業收入-當月營收": "1000"},
    ]
    parsed = parse_official_openapi_rows(twse_sample, "TWSE", {"2330"})
    assert ("2330", "2026-10") in parsed
    assert parsed[("2330", "2026-10")]["revenueNtd"] == 586_890_319_000
    assert parsed[("2330", "2026-10")]["officialVerified"] is True

    raw = [
        {"stockId": "2330", "month": "2025-10", "revenueNtd": 400_000_000_000},
        {"stockId": "2330", "month": "2026-09", "revenueNtd": 500_000_000_000},
        {"stockId": "2330", "month": "2026-10", "revenueNtd": 600_000_000_000, "officialVerified": True},
    ]
    rows, companies, _comp = compute_growth_metrics(raw)
    oct26 = next(r for r in rows if r["stockId"] == "2330" and r["month"] == "2026-10")
    assert oct26["yoyPct"] == 50.0
    assert oct26["momPct"] == 20.0
    tsmc = next(c for c in companies if c["stockId"] == "2330")
    assert tsmc["latestYoyPct"] == 50.0
    assert tsmc["officialVerifiedCount"] == 1


def test_taiwan_refresh_preserves_last_good_on_network_failure(tmp_path: Path) -> None:
    out = tmp_path / "tw.json"
    seed = {
        "rows": [
            {"stockId": "2330", "month": "2025-10", "revenueNtd": 300_000_000_000},
            {"stockId": "2330", "month": "2026-10", "revenueNtd": 450_000_000_000},
        ]
    }
    out.write_text(json.dumps(seed), encoding="utf-8")

    def failing_get(url: str, params=None, timeout=20):
        return 503, b"service unavailable"

    summary = refresh_taiwan(output=out, http_get=failing_get)
    assert summary["publishable"] is True
    assert summary["refreshStatus"] == "failed_using_last_good"
    assert summary["rows"] == 2


def test_self_host_cost_and_inference_margin_cushion() -> None:
    # Exact mathematical identity: $8.00/hr / (1000 tok/s * 3600 s/hr * 0.5 util) * 1e6 = $4.4444/1M
    assert self_host_cost_per_1m_tokens(8.0, 1000.0, 0.5) == round(8.0 / (1000.0 * 3600.0 * 0.5) * 1e6, 4)

    neocloud_rows = [
        {"date": "2026-11-20", "series": "B200", "provider": "p1", "kind": "on-demand", "usdPerGpuHour": 8.0},
        {"date": "2026-11-20", "series": "B200", "provider": "p2", "kind": "on-demand", "usdPerGpuHour": 8.0},
        {"date": "2026-11-20", "series": "B200", "provider": "p3", "kind": "on-demand", "usdPerGpuHour": 8.0},
    ]
    throughput = {
        "rows": [
            {
                "model": "DeepSeek-R1-0528",
                "gpu_model": "B200",
                "gpu_count": 8,
                "throughput_tok_per_s": 8000.0,  # 1000 tok/s/gpu
                "engine": "SGLang",
                "precision": "fp8",
                "gpu_hourly_per_gpu": 5.89,
                "throughput_source_url": "https://example.com/bench",
            }
        ]
    }
    otpi = [{"date": "2026-11-19", "series": "openai", "indexValue": 0.30}]
    openrouter_active = {
        "data": {
            "asOf": "2026-11-20",
            "currentModels": {
                "a": {"outputUsdPer1m": 1.0},
                "b": {"outputUsdPer1m": 5.0},
                "c": {"outputUsdPer1m": 10.0},
                "d": {"outputUsdPer1m": 10.0},
            },
        }
    }
    res = inference_margin_cushion(neocloud_rows, throughput, otpi, openrouter_active)
    anchor = res["frontierAnchor"]
    assert anchor["liveGpuRateUsdHr"] == 8.0
    assert anchor["costPer1mOutUtil60"] == self_host_cost_per_1m_tokens(8.0, 1000.0, 0.60)
    assert res["apiOutputReference"]["p75OutputUsdPer1M"] == 10.0
    expected_cushion = round((1.0 - anchor["costPer1mOutUtil60"] / 10.0) * 100.0, 1)
    assert res["frontierMarginCushionPct"] == expected_cushion


def test_epoch_and_fred_canonical_summaries() -> None:
    ep = epoch_quarterly_shipments({
        "rows": [
            {"Name": "Q1 2025 - H100/H200", "Chip manufacturer": "Nvidia", "End date": "2025-03-31", "Compute estimate in H100e (median)": 2_000_000, "Chip type": "H100/H200"},
            {"Name": "Q1 2026 - B300", "Chip manufacturer": "Nvidia", "End date": "2026-03-31", "Compute estimate in H100e (median)": 4_000_000, "Chip type": "B300"},
        ]
    })
    assert ep["latestQuarter"]["quarter"] == "26Q1"
    assert ep["latestQuarter"]["yoyPct"] == 100.0

    fr = fred_power_summary({
        "datasets": {
            "APU000072610": [["2025-09-01", 0.180], ["2026-09-01", 0.198], ["2026-10-01", 0.190]],
            "CPIAUCSL": [["2025-09-01", 300.0], ["2026-09-01", 309.0], ["2026-10-01", 310.0]],
        }
    })
    assert fr["seriesId"] == "APU000072610"
    assert fr["latestElectricity"]["value"] == 0.19
    assert fr["latestElectricityYoy"]["yoyPct"] == 10.0
    assert fr["latestCpiYoy"]["yoyPct"] == 3.0
    assert fr["electricityMinusCpiYoyPp"] == 7.0


def test_manual_official_events_validation(tmp_path: Path) -> None:
    # Real repo YAML must parse cleanly
    curated, rows = load_manual_official_events(DEFAULT_EVENTS_YAML)
    assert len(curated) >= 5
    assert any(r["metric"] == "capex guidance midpoint" for r in rows)

    # Missing source_excerpt must fail loudly
    bad = tmp_path / "bad.yml"
    bad.write_text(
        "events:\n"
        "  - event_id: bad1\n"
        "    company: Meta\n"
        "    announcement_date: 2026-05-01\n"
        "    fiscal_period: FY2026\n"
        "    event_type: rpo\n"
        "    metric: cloud_backlog\n"
        "    value: 100\n"
        "    source_url: https://sec.gov/filing\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="source_excerpt"):
        load_manual_official_events(bad)
