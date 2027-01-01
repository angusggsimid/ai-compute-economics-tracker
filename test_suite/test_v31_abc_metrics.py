"""v3.1 Line A / B / C canonical metrics, data-hygiene, and Tier 0 stance tests."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PUBLIC_DATA = ROOT / "public" / "data"
BACKFILLS = ROOT / "tracker_data" / "backfills"


def _load_json(path: Path) -> dict:
    assert path.is_file(), f"Missing JSON artifact: {path}"
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Refresh Orchestrator & Deploy Validator Sync
# ---------------------------------------------------------------------------


def test_validate_deploy_refresh_matches_refresh_and_build_sources() -> None:
    from scripts import refresh_and_build, validate_deploy_refresh

    assert "sec_supply_chain" in validate_deploy_refresh.EXPECTED_SOURCES
    assert "gpu_availability_multisource" in validate_deploy_refresh.EXPECTED_SOURCES
    assert "sec_supply_chain" in validate_deploy_refresh.INFORMATIONAL_SOURCES
    assert "gpu_availability_multisource" in validate_deploy_refresh.INFORMATIONAL_SOURCES

    # Verify refresh_and_build._collect_all declares the exact same 14 sources
    src_text = (ROOT / "scripts" / "refresh_and_build.py").read_text(encoding="utf-8")
    for source_name in validate_deploy_refresh.EXPECTED_SOURCES:
        assert f'"{source_name}"' in src_text, f"{source_name} missing from refresh_and_build.py"
    assert len(validate_deploy_refresh.EXPECTED_SOURCES) == 14
    assert len(validate_deploy_refresh.INFORMATIONAL_SOURCES) == 10


# ---------------------------------------------------------------------------
# Line A: Upstream Supply Chain & Physical Bottlenecks
# ---------------------------------------------------------------------------


def test_line_a1_taiwan_15_stock_4_link_complete_month_lock_and_gm_breadth() -> None:
    line_a = _load_json(PUBLIC_DATA / "line_a.json")
    tw = line_a["taiwanSupplyChain"]

    # Locked 15 composite stocks across 4 links; 2317 Hon Hai strictly in referenceStocks
    assert len(tw["stocks"]) == 15
    assert len(tw["links"]) == 4
    stock_ids = {s["stockId"] for s in tw["stocks"]}
    assert "2317" not in stock_ids
    excluded = {"3661", "3443", "3711", "3037", "3231"}
    assert stock_ids.isdisjoint(excluded), f"Excluded stocks leaked: {stock_ids & excluded}"
    assert [r["stockId"] for r in tw["referenceStocks"]] == ["2317"]
    assert tw["referenceStocks"][0]["inComposite"] is False
    assert tw["referenceStocks"][0]["composite"] is False

    # Complete-month hard lock: zero partial-month leakage into compositeMonthly or links[*].monthly
    cutoff = tw["completeMonthCutoff"]
    assert cutoff
    assert tw["latestCompositeMonth"] == cutoff
    assert max(row["month"] for row in tw["compositeMonthly"]) == cutoff
    for link in tw["links"]:
        if link.get("monthly"):
            assert max(m["month"] for m in link["monthly"]) <= cutoff

    # Early prints (months after cutoff) isolated strictly under stock.earlyPrint
    early_stocks = [s for s in tw["stocks"] + tw["referenceStocks"] if s.get("earlyPrint")]
    assert len(early_stocks) == tw["earlyPrintCount"]
    for s in early_stocks:
        assert s["earlyPrint"]["month"] > cutoff
        assert s["completeMonth"] == cutoff

    # FinMind standalone GM% breadth + L1 all-dip flag
    gm = tw["gmExpansionBreadth"]
    assert gm["total"] == 15
    assert 0 <= gm["count"] <= 15
    assert gm["thresholdBp"] == -50
    assert isinstance(gm["l1AllDipFlag"], bool)
    l1 = next(link for link in tw["links"] if link["id"] == "L1")
    assert l1["allDipFlag"] == gm["l1AllDipFlag"]


def test_line_a2_epoch_shipments_26q3_cap_and_tdp_gw() -> None:
    line_a = _load_json(PUBLIC_DATA / "line_a.json")
    ep = line_a["epochShipments"]

    quarters = ep["quarters"]
    assert quarters, "Epoch shipments quarters must be non-empty"
    q_labels = [q["quarter"] for q in quarters]
    assert q_labels[-1] >= "26Q3", f"Expected at least 26Q3 coverage, got {q_labels[-1]}"
    # Any quarter marked as partial-only (e.g. uncompleted trailing quarter) must be omitted from the bar chart
    for pq in ep.get("partialQuarters") or []:
        pq_label = pq.get("quarter") if isinstance(pq, dict) else pq
        if pq_label and pq_label != ep.get("latestCompleteQuarter"):
            assert pq_label not in q_labels, f"Partial quarter {pq_label} must be omitted from bar chart"
    assert isinstance(quarters[-1].get("partialNonNv"), bool)

    q2 = next(q for q in quarters if q["quarter"] == "26Q2")
    assert q2["totalH100eM"] > 5.0
    assert q2["h100eP05M"] < q2["totalH100eM"] < q2["h100eP95M"]
    assert q2["totalTdpGw"] > 2.0


def test_line_a3_epoch_data_centers_101_campuses() -> None:
    line_a = _load_json(PUBLIC_DATA / "line_a.json")
    dc = line_a["epochDataCenters"]

    assert dc["totalCampusCount"] >= 101
    assert "101" in dc["scopeNote"]
    assert dc["summary"]["operationalItPowerGw"] > 10.0
    assert dc["summary"]["pipeline18mAddedItPowerGw"] > 10.0
    assert len(dc["topOwners"]) >= 5
    assert len(dc["quarterlySeries"]) >= 8


def test_line_a4_sec_supply_chain_mu_actual_period_days_and_gev_rpo_no_wfe_rpo() -> None:
    sec_raw = _load_json(BACKFILLS / "sec_supply_chain.json")
    line_a = _load_json(PUBLIC_DATA / "line_a.json")
    sec = line_a["secSupplyChain"]

    inv = sec["inventoryTab"]
    assert inv["digestionRedCount"] == 0
    assert "AVGO" not in inv["dioChartTickers"], "AVGO mixed software/hardware must be excluded from DIO chart"

    # MU uses a 52/53-week fiscal calendar (13-week 91-day quarters + periodic 14-week 98-day Q4);
    # exact actualPeriodDays must be used for DIO on both historical 14-week quarters and rolling latest
    mu_raw = next(c for c in sec_raw["inventoryTab"]["companies"] if c["ticker"] == "MU")
    mu_q4_14w = next(q for q in mu_raw["quarters"] if q["periodEnd"] == "2026-09-03")
    assert mu_q4_14w["actualPeriodDays"] == 98
    expected_q4_dio = round(mu_q4_14w["invUsdB"] / mu_q4_14w["cogsUsdB"] * 98, 1)
    assert mu_q4_14w["dioDays"] == pytest.approx(expected_q4_dio, abs=0.2)

    latest_days = mu_raw["latest"]["actualPeriodDays"]
    assert 88 <= latest_days <= 100, f"Unexpected MU latest quarter length: {latest_days}"
    expected_dio = round(mu_raw["latest"]["invUsdB"] / mu_raw["latest"]["cogsUsdB"] * latest_days, 1)
    assert mu_raw["latest"]["dioDays"] == pytest.approx(expected_dio, abs=0.2)

    # Equipment tab: GEV GAAP RPO present, WFE has no fabricated RPO
    eq = sec["equipmentTab"]
    assert eq["gevRpoLatest"]["rpoUsdB"] > 100.0
    assert eq["gevRpoLatest"]["rpoYoyPct"] is not None
    assert eq.get("wfeCaveat"), "WFE caveat explaining absence of GAAP RPO must be present"
    wfe_companies = sec_raw["equipmentTab"]["wfe"]
    assert len(wfe_companies) == 3
    assert all(c.get("rpoLatest") is None for c in wfe_companies)


def test_line_a5_silicon_power_mismatch_2026_q2_cap_and_sensitivity_band() -> None:
    line_a = _load_json(PUBLIC_DATA / "line_a.json")
    mm = line_a["siliconPowerMismatch"]

    assert mm["latestCompleteQuarter"] >= "2026-Q2"
    assert mm["quarters"][-1]["sortKey"] == mm["latestCompleteQuarter"]
    mults = mm["overheadMultipliers"]
    assert mults["low"] == pytest.approx(1.20)
    assert mults["mid"] == pytest.approx(1.35)
    assert mults["high"] == pytest.approx(1.65)
    assert mm["ttmRatioLow"] < mm["ttmRatioMid"] < mm["ttmRatioHigh"]


def test_line_a_tier0_stance_engine() -> None:
    line_a = _load_json(PUBLIC_DATA / "line_a.json")
    st = line_a["stance"]
    assert st["state"] in {"PEAK-TIGHT", "TIGHT-BALANCED", "LOOSENING", "OBSERVING"}
    assert len(st["kpis"]) == 4
    assert len(st["pillars"]) == 4
    assert all(p.get("targetAnchor", "").startswith("section-a") for p in st["pillars"])
    if st.get("l1AllDipFlag"):
        assert st.get("l1AmberCallout"), "Amber callout must accompany l1AllDipFlag"


# ---------------------------------------------------------------------------
# Line B: Hyperscaler CAPEX ROI & Neocloud Pricing / Availability
# ---------------------------------------------------------------------------


def test_line_b1_tier1_pure_median_hyperscaler_separated_payback_and_spot_gate() -> None:
    line_b = _load_json(PUBLIC_DATA / "line_b.json")
    b1 = line_b["b1PricingDesk"]

    assert b1["cardOrder"] == ["H100", "H200", "B200", "B300", "A100"]
    assert b1["paybackRedlineMonths"] == 36.0

    # Tier-1 pure median includes RunPod secure; hyperscaler anchor separated
    h100 = b1["cards"]["H100"]
    assert h100["median"] > 0
    assert h100["usedTier2Backup"] is False
    assert "runpod" in [p.lower() for p in h100["tier1EligibleProviders"]]
    assert h100["hyperscalerAnchor"]["median"] > h100["median"]

    # Tier-2 backup gate: only engages when Tier-1 n < 4
    for card in b1["cards"].values():
        if card["tier1Count"] >= 4:
            assert card["usedTier2Backup"] is False

    # Full-Loaded Payback: A100 excluded; H100 carries dual OD@70% vs 1Y@85%
    assert b1["cards"]["A100"]["payback"] is None
    pb = h100["payback"]
    assert pb["monthsByUtil"]["u60"] > pb["monthsByUtil"]["u70"] > pb["monthsByUtil"]["u80"] > 0
    dual = pb["dualReadout"]
    assert dual["odUtilPct"] == 70
    assert dual["contract1yUtilPct"] == 85
    assert dual["odPaybackMonths"] > 0 and dual["contract1yPaybackMonths"] > 0

    # Same-provider Spot n>=3 gate
    a100_spot = b1["cards"]["A100"]["spot"]
    assert a100_spot["minMatchedGate"] == 3
    if a100_spot["matchedProviderCount"] < 3:
        assert a100_spot["insufficientSample"] is True
        assert a100_spot["discount7dMedianPct"] is None

    for gpu in ("H100", "H200", "B200", "B300"):
        sp = b1["cards"][gpu]["spot"]
        assert sp["matchedProviderCount"] >= 3
        assert sp["insufficientSample"] is False
        assert sp["discount7dMedianPct"] is not None and sp["discount7dMedianPct"] < 0


def test_line_b2_fixed_panel_locf_shadow_basis_and_term_structure() -> None:
    line_b = _load_json(PUBLIC_DATA / "line_b.json")
    b2 = line_b["b2Basis"]

    assert set(b2["byGpu"].keys()) == {"H100", "H200", "B200"}
    for gpu, payload in b2["byGpu"].items():
        assert payload["latestTier1UsdHr"] > 0
        assert payload["latestOrnnUsdHr"] > 0
        assert payload["latestShadowBasisPct"] is not None
        assert len(payload["series"]) >= 30, f"{gpu} B2 series too short"

    ts = b2["termStructure"]
    assert ts["windowExempt"] is True
    assert len(ts["contractBand"]) >= 20, "1Y term structure must remain window-exempt full history"
    assert ts["latestContract1y"]["mid"] > 0
    assert ts["odTo1yRatio"] > 0


def test_line_b3_orthogonal_sf_uc_grabgpu_isolated_and_orderbook_gate() -> None:
    line_b = _load_json(PUBLIC_DATA / "line_b.json")
    b3 = line_b["b3Availability"]

    avail = b3["availability"]
    cards_by_gpu = {c["gpu"]: c for c in avail["cards"]}
    assert set(cards_by_gpu.keys()) == {"H100", "H200", "B200", "B300", "A100"}
    for gpu, c in cards_by_gpu.items():
        assert 0.0 <= c["consensusPct"] <= 100.0
        assert "shadeform" in c and "unitedCompute" in c
        assert "grabgpu" not in c, f"GrabGPU must never be blended into B3 availability ({gpu})"

    gap = b3["grabGpuGap"]
    assert gap["isolatedFromAvailability"] is True
    assert gap["startDate"] >= "2026-11-20"
    assert all(r["date"] >= gap["startDate"] for r in gap["series"])

    ob = b3["orderbook"]
    assert ob["minOfferGate"] == 15
    assert ob["primarySource"] == "gpuperhour"
    for row in ob["latestByGpu"].values():
        assert row.get("truncated") is False


def test_line_b4_b5_oracle_alignment_amzn_ppe_da_big4_ttm_and_unsummed_leases() -> None:
    line_b = _load_json(PUBLIC_DATA / "line_b.json")
    b45 = line_b["b4b5Hyperscaler"]

    assert b45["defaultIncludeOrcl"] is False

    # Oracle periodEnd calendar alignment: >= 10 historical quarters preserved
    orcl_q = [r for r in b45["quarterly"] if r["series"] == "Oracle"]
    assert len(orcl_q) >= 10, f"Expected >=10 Oracle quarterly CAPEX bars, got {len(orcl_q)}"

    # AMZN PP&E Depreciation standardized to pure Depreciation (not bloated D&A+content)
    amzn_fins = [r for r in b45["financials"] if r["ticker"] == "AMZN"]
    assert amzn_fins
    latest_amzn = amzn_fins[-1]
    assert latest_amzn["depreciationXbrlTag"] == "Depreciation"
    assert latest_amzn["depreciationToRevenuePct"] < 9.0

    # Big-4 ex-ORCL TTM CAPEX/OCF & Econ FCF%
    big4 = b45["big4ExOrclTtm"]
    assert set(big4["companies"]) == {"AMZN", "GOOGL", "META", "MSFT"}
    assert big4["capexToOcfPct"] > 50.0
    assert big4["econFcfMarginPct"] is not None
    assert big4["capexUsdB"] > 400.0

    # Unsummed lease exposure across all 5 companies
    assert b45.get("leaseSumForbiddenNote")
    leases = b45["leaseExposureByCompany"]
    assert set(leases.keys()) == {"MSFT", "AMZN", "GOOGL", "META", "ORCL"}
    assert all(item.get("excludedFromBig5Sum") is True for item in leases.values())

    # Line B Tier 0 Stance Engine
    st = line_b["stance"]
    assert st["state"]
    assert len(st["kpis"]) == 4
    assert len(st["pillars"]) == 4
    assert all(p.get("targetAnchor", "").startswith("section-b") for p in st["pillars"])


# ---------------------------------------------------------------------------
# Line C: Model / Inference Economics & App-Layer ROI
# ---------------------------------------------------------------------------


def test_line_c1_calendar_7d_rolling_scissors_and_windows() -> None:
    line_c = _load_json(PUBLIC_DATA / "line_c.json")
    c1 = line_c["c1Scissors"]

    assert c1["defaultWindow"] == "90D"
    assert c1["windowOrder"] == ["90D", "105D", "6M*"]
    assert "d-6" in c1["rollingMethod"] or "7D" in c1["rollingMethod"]
    for win in ("90D", "105D", "6M*"):
        w = c1["windows"][win]
        assert w["scissorsRatioLatest"] > 0
        assert len(w["series"]) >= 60
    assert c1["windows"]["6M*"]["hasUpstreamGap"] is True
    assert len(c1["windows"]["6M*"]["series"]) > len(c1["windows"]["105D"]["series"])


def test_line_c2_inferencex_disagg_exactness_cache_hit_and_hourly_profitability() -> None:
    inf = _load_json(BACKFILLS / "inferencex_benchmarks.json")
    rows = inf["rows"]
    assert len(rows) >= 50

    disagg_rows = [r for r in rows if r.get("disagg") is True]
    assert len(disagg_rows) >= 10
    for r in rows:
        assert r["median_intvty"] >= 30.0
        assert "server_external_cache_hit_rate" not in r
        assert "theoretical_cache_hit_rate" in r
        tot = r["in_tput_per_total_gpu"] + r["out_tput_per_total_gpu"]
        assert abs(tot - r["tput_per_gpu"]) / max(r["tput_per_gpu"], 1e-9) <= 0.01

    line_c = _load_json(PUBLIC_DATA / "line_c.json")
    c2 = line_c["c2Profitability"]
    assert c2["top9MatchedCount"] >= 5
    assert c2["usedFallbackAnchors"] is False
    slugs = [m["openrouterSlug"] for m in c2["models"]]
    assert any(s.endswith("20261017") for s in slugs), "deepseek-v4.1-flash-20261017 must match"

    # Hourly total-GPU revenue & GM across b300 / b200 / gb300
    m0 = c2["models"][0]
    assert set(m0["hardware"].keys()) >= {"b300", "b200", "gb300"}
    b300 = m0["hardware"]["b300"]
    assert b300["cacheHitSource"] == "theoretical_cache_hit_rate"
    assert b300["rev100UsdHr"] > 0
    assert b300["owned"]["gm60Pct"] > b300["rental"]["gm60Pct"]
    assert m0["hardware"]["gb300"]["isEstimatedCost"] is True


def test_line_c3_100pct_named_coverage_corridor_barbell_and_truncation_flag() -> None:
    line_c = _load_json(PUBLIC_DATA / "line_c.json")
    c3 = line_c["c3SpendBarbell"]

    assert c3["minNamedCoveragePct"] == pytest.approx(100.0)
    corridor = c3["weeklySpendCorridor"]
    assert len(corridor) >= 51
    for pt in corridor:
        assert pt["namedCoveragePct"] == pytest.approx(100.0)
        assert pt["floor15to1Cache75UsdM"] <= pt["midpointUsdM"] <= pt["ceiling4to1UsdM"]

    assert len(c3["othersTruncationWeeks"]) > 0
    assert any(pt.get("othersTruncation") is True for pt in corridor)
    assert c3["priceTierBarbell"]
    assert c3["geoBarbell"]


def test_line_c4a_bare_only_revisions_and_self_healing_ledger() -> None:
    line_c = _load_json(PUBLIC_DATA / "line_c.json")
    rev = line_c["activePriceRevisions"]

    assert rev["bareOnly"] is True
    assert rev["hikesCount"] > 0 and rev["cutsCount"] > 0
    assert rev["netBreadth"] == rev["hikesCount"] - rev["cutsCount"]
    for row in rev["rows"]:
        assert ":" not in row["modelId"], f"Variant slug leaked into bare-only revisions: {row['modelId']}"

    ledger = _load_json(BACKFILLS / "openrouter_price_ledger.json")
    assert ledger["publishable"] is True
    assert len(ledger["models"]) >= 1000
    assert any(m.get("presentNow") is False for m in ledger["models"].values()), "Discontinued models must be preserved"
    # Bare-first alias invariant: no variant overwrites a bare slug when bare model exists
    for slug, target in ledger["aliases"].items():
        if ":" in target and ":" not in slug:
            assert target.split(":", 1)[0] not in ledger["currentModels"], (
                f"Bare slug {slug} overwritten by variant {target}"
            )
    sample_pt = next(iter(ledger["models"].values()))["points"][0]
    assert len(sample_pt) == 5, "Ledger change-point must preserve 5-element [date, in, out, cache_read, cache_write]"


def test_line_c4b_unsummed_macro_payback_bridge_and_stance() -> None:
    line_c = _load_json(PUBLIC_DATA / "line_c.json")
    bridge = line_c["macroPaybackBridge"]
    assert bridge["sumForbidden"] is True
    assert bridge["overlapWarning"]
    assert bridge["lineBBig4TtmCapexUsdB"] > 400.0

    roi = line_c["appRoiLedger"]
    assert roi["sumForbidden"] is True
    assert roi["count"] >= 7
    assert len(roi["rows"]) >= 7
    assert all(r.get("sourceUrl") for r in roi["rows"])

    st = line_c["stance"]
    assert st["state"]
    assert len(st["kpis"]) == 4
    assert len(st["pillars"]) == 4
    assert all(p.get("targetAnchor", "").startswith("section-c") for p in st["pillars"])
