"""Unit tests for v4.1–v4.3 extensions (M1 Credit/Neocloud, M2 Coverage, M3 Fractures, M4 Transitions/RSS, M5 Proxies/History, M6 llms.txt)."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

from engine.v4_extensions import (
    _credit_regime_at,
    _is_openrouter_51_52_jitter,
    build_coverage_payload,
    build_fracture_cards,
    build_transitions_ledger,
    line_b6_credit_financing,
    line_c4c_ecosystem_proxies,
    load_frozen_gpu_history,
    render_llms_txt,
    render_rss_feed,
)
from scripts.backfill_credit_financing import parse_fred_csv
from scripts.backfill_ecosystem_proxies import aggregate_complete_weeks
from scripts.validate_deploy_refresh import validate

ROOT = Path(__file__).resolve().parents[1]


def test_parse_fred_csv_drops_blanks_and_respects_cutoff():
    raw = "observation_date,BAMLH0A3HYC\n2020-12-31,9.00\n2021-01-04,.\n2021-01-05,8.45\n2026-12-10,13.81\n"
    rows = parse_fred_csv(raw, "2021-01-01")
    assert rows == [["2021-01-05", 8.45], ["2026-12-10", 13.81]]


def test_fred_cost_anchors_rejects_html_and_preserves_cache(tmp_path, monkeypatch):
    import pytest
    from scripts import backfill_fred_cost_anchors as fca

    with pytest.raises(ValueError, match="Unexpected FRED CSV"):
        fca.parse_fred_csv("<html><head><title>Access Denied</title></head><body>403</body></html>", "2020-01-01")
    with pytest.raises(ValueError, match="Unexpected FRED CSV header"):
        fca.parse_fred_csv("<html>\n<head><title>Access Denied</title></head>\n<body>403</body>\n</html>", "2020-01-01")

    cache_file = tmp_path / "fred_cost_anchors.json"
    cache_file.write_text(
        json.dumps(
            {
                "datasets": {
                    "CPIAUCSL": [["2026-10-01", 321.5]],
                    "APU000072610": [["2026-10-01", 0.19]],
                    "APU000072620": [["2026-10-01", 1.55]],
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(fca, "OUTPUT_PATH", cache_file)
    monkeypatch.setattr(fca, "fetch_series", lambda sid: (_ for _ in ()).throw(RuntimeError("HTTP 403")))
    monkeypatch.setattr(fca.time, "sleep", lambda _: None)

    assert fca.main() == 0
    saved = json.loads(cache_file.read_text(encoding="utf-8"))
    assert saved["refreshStatus"] == "failed_using_last_good"
    assert saved["datasets"]["CPIAUCSL"] == [["2026-10-01", 321.5]]
    assert saved["datasets"]["APU000072610"] == [["2026-10-01", 0.19]]
    assert saved["datasets"]["APU000072620"] == [["2026-10-01", 1.55]]
    assert len(saved["quality"]) == 3


def test_credit_regime_thresholds_deterministic():
    assert _credit_regime_at(210.0, 80.0, 90.0)[0] == "tightening"
    assert _credit_regime_at(160.0, 40.0, 70.0)[0] == "watch"
    assert _credit_regime_at(40.0, 20.0, 88.0)[0] == "watch"
    assert _credit_regime_at(30.0, 10.0, 50.0)[0] == "benign"


def test_line_b6_live_backfill_produces_regime_and_neocloud_peers():
    credit_path = ROOT / "tracker_data" / "backfills" / "credit_financing.json"
    debt_path = ROOT / "tracker_data" / "backfills" / "neocloud_debt.json"
    credit_raw = json.loads(credit_path.read_text(encoding="utf-8"))
    debt_raw = json.loads(debt_path.read_text(encoding="utf-8"))

    b6 = line_b6_credit_financing(credit_raw, debt_raw)
    assert b6["regime"]["code"] in ("benign", "watch", "tightening")
    assert b6["spreads"]["ccc"]["latestPct"] is not None
    assert b6["spreads"]["hy"]["latestPct"] is not None
    assert b6["construction"]["office"]["latestUsdB"] is not None
    assert b6["construction"]["power"]["latestUsdB"] is not None
    assert len(b6["neocloudDebt"]["peers"]) == 4
    assert all(p["totalDebtB"] is not None for p in b6["neocloudDebt"]["peers"])


def test_coverage_payload_merges_registry_and_rejected_sources():
    cov = build_coverage_payload(root=ROOT)
    assert cov["summary"]["totalIndicators"] >= 20
    assert cov["summary"]["rejectedCount"] >= 4
    assert cov["summary"]["totalCollectors"] >= 19
    assert cov["summary"]["manualCount"] == 0
    ids = {i["id"] for i in cov["indicators"]}
    assert "b6_credit_financing" in ids
    assert "a6_memory_price_desk" in ids
    assert "c4b_sdk_telemetry" in ids


def test_openrouter_51_52_jitter_filter():
    assert _is_openrouter_51_52_jitter(
        "demand_unit_economics", "Observing", "Trend", {"completeWeeks": 51}, {"completeWeeks": 52}
    )
    assert not _is_openrouter_51_52_jitter(
        "supply_price", "Trend", "Confirmed", {}, {}
    )


def test_transitions_ledger_audits_real_history_and_filters_jitter():
    credit_raw = json.loads((ROOT / "tracker_data" / "backfills" / "credit_financing.json").read_text(encoding="utf-8"))
    b6 = line_b6_credit_financing(credit_raw)
    tr = build_transitions_ledger(credit_analysis=b6)
    assert tr["snapshotsAudited"] >= 80
    assert tr["totalEvents"] >= 5
    assert tr["filteredJitterCount"] >= 1
    dates = [e["date"] for e in tr["events"]]
    assert dates == sorted(dates, reverse=True)


def test_aggregate_complete_weeks_drops_partial_weeks():
    # Mon 2026-11-23 .. Sun 2026-11-29 (7 days) + partial Mon-Tue 2026-11-30..12-01 (2 days)
    rows = [(f"2026-11-{d:02d}", 100) for d in range(23, 30)] + [("2026-11-30", 50), ("2026-12-01", 50)]
    wks = aggregate_complete_weeks(rows)
    assert wks == [{"weekStart": "2026-11-23", "downloads": 700}]


def test_frozen_gpu_history_respects_seam_cutoff():
    hist = load_frozen_gpu_history()
    assert hist["seamCutoffMonth"] == "2026-06"
    assert hist["artifactSha256"]
    for gpu, buckets in (hist.get("byGpu") or {}).items():
        for bucket_rows in buckets.values():
            assert all(r["month"] <= "2026-06" for r in bucket_rows), f"{gpu} crossed seam cutoff"


def test_c4c_ecosystem_proxies_carries_non_revenue_warning():
    eco_raw = json.loads((ROOT / "tracker_data" / "backfills" / "ecosystem_proxies.json").read_text(encoding="utf-8"))
    c4c = line_c4c_ecosystem_proxies(eco_raw)
    assert len(c4c["packages"]) >= 6
    assert "非收入" in c4c["scopeWarning"]


def test_fracture_cards_rss_and_llms_txt_valid():
    line_a = json.loads((ROOT / "public" / "data" / "line_a.json").read_text(encoding="utf-8"))
    line_b = json.loads((ROOT / "public" / "data" / "line_b.json").read_text(encoding="utf-8"))
    line_c = json.loads((ROOT / "public" / "data" / "line_c.json").read_text(encoding="utf-8"))
    summary = json.loads((ROOT / "public" / "data" / "summary.json").read_text(encoding="utf-8"))
    transitions = json.loads((ROOT / "public" / "data" / "transitions.json").read_text(encoding="utf-8"))
    coverage = json.loads((ROOT / "public" / "data" / "coverage.json").read_text(encoding="utf-8"))

    cards = build_fracture_cards(line_a, line_b, line_c)
    assert [c["id"] for c in cards] == ["F1", "F2", "F3", "F4"]
    assert all(len(c["seriesA"]["points"]) >= 2 and len(c["seriesB"]["points"]) >= 2 for c in cards)
    f4 = next(c for c in cards if c["id"] == "F4")
    assert "B200" in f4["storyAlert"] and "B200" in f4["readingB"]
    b300_gm = (line_c.get("c2Profitability") or {}).get("medianB300RentalGm60Pct")
    if isinstance(b300_gm, (int, float)) and b300_gm >= 0:
        assert "B300" in f4["storyAlert"]

    rss_xml = render_rss_feed(transitions, summary, line_b)
    assert "四时钟" not in rss_xml
    root = ET.fromstring(rss_xml)
    assert root.tag == "rss"
    items = root.findall(".//item")
    assert len(items) >= 2
    assert "周报" in (items[0].findtext("title") or "")

    llms = render_llms_txt({"summary": summary, "lineB": line_b, "coverage": coverage})
    assert "Mandatory Semantic Guardrails for LLMs" in llms
    assert "NEVER sum off-balance-sheet" in llms
    assert "NEVER equate C4c developer SDK downloads" in llms


def test_validator_accepts_optional_v4_informational_sources():
    from test_suite.test_deploy_refresh import _base_sources

    sources = _base_sources(
        credit_financing={"status": "fresh", "publishable": True},
        neocloud_debt={"status": "fresh", "publishable": True},
        ecosystem_proxies={"status": "partial", "publishable": True},
    )
    payload = {
        "generatedAt": "2026-12-12T08:00:00Z",
        "status": "ready",
        "publishable": True,
        "sources": sources,
    }
    assert validate(payload, date(2026, 12, 12)) == []
