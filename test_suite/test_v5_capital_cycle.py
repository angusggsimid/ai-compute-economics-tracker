"""Comprehensive unit & live-data smoke tests for v5 Track A (Direction 1: Capital Cycle).

Covers:
- D1: Dual-Horizon Compass (4 quadrants + transitional + missing-signal guards + immutability)
- D2a: US Census PROFCONS & PRPWRCONS MoM / 3M3M / 2nd-derivative acceleration & decel streaks
- D2b: Epoch 101-campus immutable gzipped snapshot archive & rolling-calendar-immune fixed-Q diff
- D3: Line A4 Equipment Bullwhip Split (AVGO excluded, ONTO/TER/WFE rpoMode="never", GEV+POWL dual RPO)
- D4a: Big-5 & Big-4 ex-ORCL 8Q Depreciation Cliff (None-cell handling, 26Q3 calibration, ASC 250)
- D4b: 4-Vintage GPU Cannibalization Matrix (B300/B200/H200/H100, H100 null payback, allow_nan=False)
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine.v5_capital_cycle import (
    DEFAULT_EPOCH_ARCHIVE_DIR,
    build_a4_bullwhip_tab,
    build_depreciation_cliff,
    build_dual_horizon_compass,
    build_gpu_term_structure_check,
    build_grid_starts_momentum,
    build_vintage_cannibalization,
    compute_census_second_derivative,
    compute_epoch_dc_drift,
)
from scripts.backfill_epoch_supply import archive_epoch_dc_snapshot

BACKFILLS = ROOT / "tracker_data" / "backfills"
PUBLIC_DATA = ROOT / "public" / "data"


def _load(path: Path) -> Dict[str, Any]:
    assert path.is_file(), f"Missing repo JSON artifact: {path}"
    return json.loads(path.read_text(encoding="utf-8"))


def _synthetic_compass_inputs(
    *,
    tw_seq: float = 15.0,
    inv_red: int = 0,
    b200_t1_30d: float = 0.0,
    b200_ornn_30d: float = 0.0,
    b200_div: bool = False,
    avail_pct: float = 48.0,
    token_4w: float = 20.0,
    off_acc: float = 5.0,
    off_decel: int = 0,
    pwr_decel: int = 0,
    capex_ocf: float = 75.0,
    neg_fcf_n: int = 0,
    guid_up: int = 2,
    guid_down: int = 0,
    cap_da_x: float = 2.5,
    fy28_mult: float = 1.3,
    cred_code: str = "benign",
    crwv_x: float = 2.0,
) -> Dict[str, Any]:
    big4_fins = []
    for idx, tk in enumerate(("MSFT", "AMZN", "GOOGL", "META")):
        big4_fins.append({
            "ticker": tk,
            "calendarQuarter": "26Q3",
            "econFcfUsdB": -5.0 if idx < neg_fcf_n else 10.0,
        })
    guidance = []
    for i in range(guid_up):
        guidance.append({"company": f"Up{i}", "low": 120.0, "high": 130.0, "prevLow": 100.0, "prevHigh": 110.0})
    for i in range(guid_down):
        guidance.append({"company": f"Dn{i}", "low": 90.0, "high": 100.0, "prevLow": 110.0, "prevHigh": 120.0})

    return {
        "line_a": {
            "taiwanSupplyChain": {"summary": {"fourLinkMedianSeq3m3mPct": tw_seq}},
            "secSupplyChain": {"inventoryTab": {"digestionRedCount": inv_red}},
        },
        "line_b": {
            "b1PricingDesk": {"cards": {"B200": {"change30dPct": b200_t1_30d}}},
            "b2Basis": {"byGpu": {"B200": {"ornnChange30dPct": b200_ornn_30d, "crossLayerDivergent": b200_div}}},
            "b3Availability": {
                "availability": {
                    "cards": [
                        {"gpu": g, "consensusPct": avail_pct}
                        for g in ("H100", "H200", "B200", "B300")
                    ]
                }
            },
            "b4b5Hyperscaler": {
                "big4ExOrclTtm": {"capexToOcfPct": capex_ocf},
                "financials": big4_fins,
                "guidance": guidance,
            },
            "b6Credit": {
                "regime": {"code": cred_code},
                "spreads": {"ccc": {"delta90dBps": 210.0 if cred_code != "benign" else -20.0}},
                "neocloudDebt": {"peers": [{"ticker": "CRWV", "capexToOcfX": crwv_x}]},
            },
        },
        "line_c": {"c3SpendBarbell": {"volume4wVsPrior4wPct": token_4w}},
        "summary": {
            "thesis": {
                "clocks": {
                    "supply": {
                        "metrics": {"frontierPanels": {"ornn:B200": {"change30dPct": b200_ornn_30d}}}
                    }
                }
            }
        },
        "grid_starts_momentum": {
            "censusMomentum": {
                "office": {"latestMonth": "2026-10", "accel3m3mPp": off_acc, "decelStreakMonths": off_decel},
                "power": {"latestMonth": "2026-10", "accel3m3mPp": 1.0, "decelStreakMonths": pwr_decel},
            },
            "epochDrift": {"isWarmup": True, "maxNegativeQuarterDeltaGw": None, "campusEvents": []},
        },
        "depreciation_cliff": {
            "groups": {
                "big5": {
                    "anchorCapexToDaX": cap_da_x,
                    "ttmDaUsdB": 150.0,
                    "paths": {
                        "guidance_plateau": {
                            "byLifeYears": {
                                "5": {"fy28UsdB": round(150.0 * fy28_mult, 1), "fy28VsTtmMultiple": fy28_mult}
                            }
                        }
                    },
                }
            }
        },
    }


# ---------------------------------------------------------------------------
# D1 · Dual-Horizon Compass (9 tests)
# ---------------------------------------------------------------------------


def test_d1_live_repo_snapshot_hits_dissonant_air_pocket_watch() -> None:
    cred = _load(BACKFILLS / "credit_financing.json")
    epoch_cur = _load(BACKFILLS / "epoch_data_centers.json")
    capex_raw = _load(BACKFILLS / "capex_official_history.json")
    summ = _load(PUBLIC_DATA / "summary.json")
    la = _load(PUBLIC_DATA / "line_a.json")
    lb = _load(PUBLIC_DATA / "line_b.json")
    lc = _load(PUBLIC_DATA / "line_c.json")

    gsm = build_grid_starts_momentum(cred, epoch_cur)
    cliff = build_depreciation_cliff(capex_raw)
    res = build_dual_horizon_compass(
        line_a=la, line_b=lb, line_c=lc, summary=summ,
        grid_starts_momentum=gsm, depreciation_cliff=cliff,
    )

    assert res["regime"] == "DISSONANT_AIR_POCKET_WATCH"
    assert res["regime"] in {
        "ALIGNED_EXPANSION",
        "DISSONANT_AIR_POCKET_WATCH",
        "DISSONANT_BOTTOMING_RECOVERY",
        "ALIGNED_CONTRACTION",
        "TRANSITIONAL_MIXED",
    }
    assert res["insufficientSignals"] is False
    assert res["shortHorizon"]["validCount"] >= 3
    assert res["longHorizon"]["validCount"] >= 3
    assert len(res["shortHorizon"]["signals"]) == 4
    assert len(res["longHorizon"]["signals"]) == 4
    for sig in res["shortHorizon"]["signals"] + res["longHorizon"]["signals"]:
        assert sig["reading"] and sig["readingEn"]
        assert sig["anchor"].startswith("section-")
    fc = res["forwardCurveCounterCheck"]
    assert fc["counterCheckStatus"] in {
        "backwardation_deepening",
        "scarcity_priced_forward",
        "neutral_term_structure",
        "insufficient_reserved_sample",
    }
    assert fc["spotUsdHr"] is not None and fc["forward1yUsdHr"] is not None
    assert fc["backwardationUsdHr"] == pytest.approx(
        round(fc["spotUsdHr"] - fc["forward1yUsdHr"], 3), abs=0.01
    )


def test_d1_warmup_epoch_still_hits_dissonant_air_pocket_watch() -> None:
    cred = _load(BACKFILLS / "credit_financing.json")
    capex_raw = _load(BACKFILLS / "capex_official_history.json")
    summ = _load(PUBLIC_DATA / "summary.json")
    la = _load(PUBLIC_DATA / "line_a.json")
    lb = _load(PUBLIC_DATA / "line_b.json")
    lc = _load(PUBLIC_DATA / "line_c.json")

    # No Epoch snapshots -> warmup fallback; L1 must still score -1 from PROFCONS/PRPWRCONS decel
    gsm = build_grid_starts_momentum(cred, epoch_current=None, snapshots=[])
    assert gsm["epochDrift"]["isWarmup"] is True
    cliff = build_depreciation_cliff(capex_raw)
    res = build_dual_horizon_compass(
        line_a=la, line_b=lb, line_c=lc, summary=summ,
        grid_starts_momentum=gsm, depreciation_cliff=cliff,
    )
    assert res["insufficientSignals"] is False
    assert res["longHorizon"]["validCount"] == 4
    assert res["shortHorizon"]["validCount"] >= 3


def test_d1_aligned_expansion_quadrant() -> None:
    inp = _synthetic_compass_inputs()
    res = build_dual_horizon_compass(**inp)
    assert res["regime"] == "ALIGNED_EXPANSION"
    assert res["tone"] == "positive"
    assert res["shortHorizon"]["score"] == 4
    assert res["longHorizon"]["score"] == 4


def test_d1_dissonant_bottoming_recovery_quadrant() -> None:
    inp = _synthetic_compass_inputs(
        tw_seq=-8.0, b200_t1_30d=-7.0, b200_ornn_30d=-8.0, avail_pct=82.0, token_4w=-9.0,
        off_acc=6.0, off_decel=0, capex_ocf=70.0, neg_fcf_n=0, guid_up=3, cap_da_x=2.4, fy28_mult=1.2,
        cred_code="benign", crwv_x=1.8,
    )
    res = build_dual_horizon_compass(**inp)
    assert res["regime"] == "DISSONANT_BOTTOMING_RECOVERY"
    assert res["shortHorizon"]["state"] == "SOFTENING"
    assert res["longHorizon"]["state"] == "EXPANSIVE"


def test_d1_aligned_contraction_quadrant() -> None:
    inp = _synthetic_compass_inputs(
        tw_seq=-10.0, b200_t1_30d=-6.0, b200_ornn_30d=-9.0, avail_pct=80.0, token_4w=-12.0,
        off_acc=-5.0, off_decel=3, pwr_decel=3, capex_ocf=95.0, neg_fcf_n=3,
        cap_da_x=5.0, fy28_mult=2.5, cred_code="tightening", crwv_x=4.5,
    )
    res = build_dual_horizon_compass(**inp)
    assert res["regime"] == "ALIGNED_CONTRACTION"
    assert res["tone"] == "danger"
    assert res["shortHorizon"]["score"] == -4
    assert res["longHorizon"]["score"] == -4


def test_d1_transitional_mixed_quadrant() -> None:
    inp = _synthetic_compass_inputs(
        tw_seq=1.0, b200_t1_30d=0.0, b200_ornn_30d=-4.0, b200_div=True, avail_pct=65.0, token_4w=1.0,
        off_acc=1.0, off_decel=1, pwr_decel=0, capex_ocf=87.0, neg_fcf_n=1, guid_up=1, guid_down=1,
        cap_da_x=3.5, fy28_mult=1.7, cred_code="watch", crwv_x=2.8,
    )
    res = build_dual_horizon_compass(**inp)
    assert res["regime"] == "TRANSITIONAL_MIXED"
    assert res["insufficientSignals"] is False


def test_d1_missing_one_signal_still_scores_validly() -> None:
    inp = _synthetic_compass_inputs()
    inp["line_c"] = {}  # Drop S4_TOKEN_FLOW -> 3/4 valid short signals (+3)
    res = build_dual_horizon_compass(**inp)
    assert res["insufficientSignals"] is False
    assert res["shortHorizon"]["validCount"] == 3
    assert res["regime"] == "ALIGNED_EXPANSION"


def test_d1_missing_two_signals_falls_back_to_transitional() -> None:
    inp = _synthetic_compass_inputs()
    inp["line_c"] = {}
    inp["line_b"]["b3Availability"] = {}  # Only 2/4 short signals valid
    res = build_dual_horizon_compass(**inp)
    assert res["insufficientSignals"] is True
    assert res["regime"] == "TRANSITIONAL_MIXED"


def test_d1_does_not_mutate_input_clocks_or_slices() -> None:
    inp = _synthetic_compass_inputs()
    before = copy.deepcopy(inp)
    _ = build_dual_horizon_compass(**inp)
    assert inp == before


# ---------------------------------------------------------------------------
# D2a & D2b · US Census 2nd Derivative & Epoch Archive Drift (9 tests)
# ---------------------------------------------------------------------------


def test_d2a_census_profcons_live_exact_second_derivative() -> None:
    cred = _load(BACKFILLS / "credit_financing.json")
    off = compute_census_second_derivative(cred["datasets"]["PROFCONS"], series_id="PROFCONS")
    assert off["latestMonth"] >= "2026-10"
    assert off["latestUsdB"] > 50.0
    assert isinstance(off["momPct"], float)
    assert isinstance(off["yoyPct"], float)
    assert isinstance(off["seq3m3mPct"], float)
    assert isinstance(off["accel3m3mPp"], float)
    assert isinstance(off["peakAccel3m3mPp"], float)
    assert off["peakAccelMonth"] is not None
    assert isinstance(off["decelStreakMonths"], int) and off["decelStreakMonths"] >= 0


def test_d2a_census_prpwrcons_live_exact_second_derivative() -> None:
    cred = _load(BACKFILLS / "credit_financing.json")
    pwr = compute_census_second_derivative(cred["datasets"]["PRPWRCONS"], series_id="PRPWRCONS")
    assert pwr["latestMonth"] >= "2026-10"
    assert pwr["latestUsdB"] > 50.0
    assert isinstance(pwr["momPct"], float)
    assert isinstance(pwr["yoyPct"], float)
    assert isinstance(pwr["seq3m3mPct"], float)
    assert isinstance(pwr["accel3m3mPp"], float)
    assert isinstance(pwr["decelStreakMonths"], int) and pwr["decelStreakMonths"] >= 0


def test_d2a_census_empty_and_short_series_null_safe() -> None:
    empty = compute_census_second_derivative([], series_id="PROFCONS")
    assert empty["latestMonth"] is None
    assert empty["accel3m3mPp"] is None
    assert empty["decelStreakMonths"] == 0

    short = compute_census_second_derivative(
        [["2026-08-01", 100000.0], ["2026-09-01", 105000.0], ["2026-10-01", 108000.0]],
        series_id="PROFCONS",
    )
    assert short["latestMonth"] == "2026-10"
    assert short["momPct"] == pytest.approx(2.86, abs=0.01)
    assert short["seq3m3mPct"] is None
    assert short["accel3m3mPp"] is None
    assert short["decelStreakMonths"] == 1


def test_d2b_epoch_drift_rolling_18m_calendar_immunity() -> None:
    """Identical underlying Epoch data & SHA across different asOfDates must yield 0.0 GW drift."""
    base = {
        "snapshotDate": "2026-10-01",
        "asOfDate": "2026-10-01",
        "sourceSha256": {"timelines": "sha256:same", "dataCenters": "sha256:same_dc"},
        "quarterlySeries": [
            {"quarter": "2026-Q4", "operationalItPowerGw": 18.0},
            {"quarter": "2027-Q2", "operationalItPowerGw": 21.0},
            {"quarter": "2027-Q4", "operationalItPowerGw": 26.5},
            {"quarter": "2028-Q2", "operationalItPowerGw": 31.0},
        ],
        "campuses": [
            {"name": "Campus A", "owner": "Meta", "operationalItMw": 500.0, "pipeline18mItMw": 1000.0}
        ],
    }
    cur = copy.deepcopy(base)
    cur["snapshotDate"] = "2026-12-01"
    cur["asOfDate"] = "2026-12-01"
    # Even if rolling 18m pipeline changed purely from calendar rollover, same sourceSha256 => 0 events
    cur["campuses"][0]["pipeline18mItMw"] = 1400.0

    drift = compute_epoch_dc_drift(cur, snapshots=[base])
    assert drift["windowDays"] == 61
    assert drift["isWarmup"] is True
    assert all(row["deltaItGw"] == 0.0 for row in drift["fixedQuarterGrid"])
    assert drift["campusEvents"] == []


def test_d2b_epoch_drift_live_git_archive_captures_fairwater_and_prometheus() -> None:
    import gzip

    assert (DEFAULT_EPOCH_ARCHIVE_DIR / "index.json").is_file()
    # Deterministic immutable archive pair check (immune to future rolling snapshots)
    snap_08 = json.loads(gzip.decompress((DEFAULT_EPOCH_ARCHIVE_DIR / "2026-12-08.json.gz").read_bytes()))
    snap_15 = json.loads(gzip.decompress((DEFAULT_EPOCH_ARCHIVE_DIR / "2026-12-15.json.gz").read_bytes()))
    drift = compute_epoch_dc_drift(snap_15, snapshots=[snap_08, snap_15])

    assert drift["baselineSnapshotDate"] == "2026-12-08"
    assert drift["isWarmup"] is True
    assert drift["snapshotCount"] == 2
    grid = {row["quarter"]: row for row in drift["fixedQuarterGrid"]}
    assert "2028-Q2" in grid
    assert grid["2028-Q2"]["deltaItGw"] == pytest.approx(-1.341, abs=0.005)

    events_by_name = {e["name"]: e for e in drift["campusEvents"]}
    assert "Microsoft Fairwater Wisconsin" in events_by_name
    fw = events_by_name["Microsoft Fairwater Wisconsin"]
    assert fw["kind"] == "SLIPPED"
    assert fw["deltaTargetItMw"] == pytest.approx(-1894.0, abs=1.0)

    assert "Meta Prometheus" in events_by_name
    pr = events_by_name["Meta Prometheus"]
    assert pr["kind"] == "ACCELERATED_OR_EXPANDED"
    assert pr["deltaTargetItMw"] == pytest.approx(553.0, abs=1.0)
    assert pr["deltaOpItMw"] == pytest.approx(157.0, abs=1.0)

    # Structural live check against current epoch_data_centers.json
    epoch_cur = _load(BACKFILLS / "epoch_data_centers.json")
    live_drift = compute_epoch_dc_drift(epoch_cur, archive_dir=DEFAULT_EPOCH_ARCHIVE_DIR)
    assert live_drift["snapshotCount"] >= 5
    assert isinstance(live_drift["fixedQuarterGrid"], list) and len(live_drift["fixedQuarterGrid"]) >= 3


def test_d2b_epoch_drift_warmup_when_fewer_than_two_snapshots() -> None:
    epoch_cur = _load(BACKFILLS / "epoch_data_centers.json")
    drift = compute_epoch_dc_drift(epoch_cur, snapshots=[])
    assert drift["isWarmup"] is True
    assert drift["baselineSnapshotDate"] is None
    assert drift["fixedQuarterGrid"] == []
    assert drift["campusEvents"] == []


def test_d2b_epoch_drift_exits_warmup_at_90_days_and_computes_slippage_days() -> None:
    base = {
        "snapshotDate": "2026-09-10",
        "asOfDate": "2026-09-10",
        "sourceSha256": {"timelines": "sha256:v1", "dataCenters": "sha256:dc1"},
        "quarterlySeries": [
            {"quarter": "2026-Q4", "operationalItPowerGw": 18.0},
            {"quarter": "2027-Q2", "operationalItPowerGw": 22.0},
            {"quarter": "2027-Q4", "operationalItPowerGw": 27.0},
            {"quarter": "2028-Q2", "operationalItPowerGw": 33.0},
        ],
        "campuses": [
            {"name": "Alpha Campus", "owner": "Microsoft", "operationalItMw": 200.0, "pipeline18mItMw": 1000.0}
        ],
        "campusTimelines": {
            "Alpha Campus": [["2026-06-01", 200.0, 260.0], ["2027-06-01", 1000.0, 1300.0]]
        },
    }
    cur = {
        "snapshotDate": "2026-12-15",
        "asOfDate": "2026-12-15",
        "sourceSha256": {"timelines": "sha256:v2", "dataCenters": "sha256:dc1"},
        "quarterlySeries": [
            {"quarter": "2026-Q4", "operationalItPowerGw": 18.0},
            {"quarter": "2027-Q2", "operationalItPowerGw": 21.2},
            {"quarter": "2027-Q4", "operationalItPowerGw": 27.0},
            {"quarter": "2028-Q2", "operationalItPowerGw": 32.0},
        ],
        "campuses": [
            {"name": "Alpha Campus", "owner": "Microsoft", "operationalItMw": 200.0, "pipeline18mItMw": 200.0}
        ],
        "campusTimelines": {
            "Alpha Campus": [["2026-06-01", 200.0, 260.0], ["2027-11-28", 1000.0, 1300.0]]
        },
    }
    drift = compute_epoch_dc_drift(cur, snapshots=[base], target_window_days=90)
    assert drift["windowDays"] == 96
    assert drift["isWarmup"] is False
    assert len(drift["campusEvents"]) == 1
    ev = drift["campusEvents"][0]
    assert ev["kind"] == "SLIPPED"
    assert ev["slippageDays"] == 180


def test_d2b_epoch_archive_immutability_and_change_trigger(tmp_path: Path) -> None:
    payload_v1 = {
        "asOfDate": "2026-12-01",
        "fetchedAt": "2026-12-01T00:00:00Z",
        "sourceSha256": {"timelines": "sha256:aaa", "dataCenters": "sha256:111"},
        "totalCampusCount": 101,
        "summary": {"operationalItPowerGw": 16.0, "pipeline18mAddedItPowerGw": 15.0},
        "quarterlySeries": [{"quarter": "2026-Q4", "operationalItPowerGw": 18.0}],
        "campuses": [],
    }
    r1 = archive_epoch_dc_snapshot(payload_v1, archive_dir=tmp_path)
    assert r1["written"] is True
    assert (tmp_path / "2026-12-01.json.gz").is_file()

    # Same date -> immutable, never overwritten
    r_dup = archive_epoch_dc_snapshot(payload_v1, archive_dir=tmp_path)
    assert r_dup["written"] is False and r_dup["reason"] == "already_exists"

    # Next day, unchanged SHA within 30d -> skipped
    payload_same = {**payload_v1, "asOfDate": "2026-12-05"}
    r_skip = archive_epoch_dc_snapshot(payload_same, archive_dir=tmp_path)
    assert r_skip["written"] is False and r_skip["reason"] == "unchanged_within_interval"

    # SHA changed -> archived
    payload_v2 = {
        **payload_v1,
        "asOfDate": "2026-12-06",
        "sourceSha256": {"timelines": "sha256:bbb", "dataCenters": "sha256:111"},
    }
    r_chg = archive_epoch_dc_snapshot(payload_v2, archive_dir=tmp_path)
    assert r_chg["written"] is True
    idx = json.loads((tmp_path / "index.json").read_text(encoding="utf-8"))
    assert idx["snapshotCount"] == 2


def test_d2b_epoch_live_backfill_has_compact_campus_timelines() -> None:
    epoch_cur = _load(BACKFILLS / "epoch_data_centers.json")
    tls = epoch_cur.get("campusTimelines") or {}
    assert len(tls) >= 100
    sample_pts = next(iter(tls.values()))
    assert sample_pts and len(sample_pts[0]) == 3


# ---------------------------------------------------------------------------
# D3 · Line A4 Equipment Bullwhip Split (7 tests)
# ---------------------------------------------------------------------------


def test_d3_live_sec_supply_chain_has_14_issuers_and_onto_ter_powl() -> None:
    sec_raw = _load(BACKFILLS / "sec_supply_chain.json")
    assert sec_raw["blocking"] is False
    by_tk = {c["ticker"]: c for c in sec_raw["companies"]}
    assert len(by_tk) == 14
    for tk in ("ONTO", "TER"):
        assert tk in by_tk
        assert by_tk[tk]["segment"] == "adv_pkg_test"
        assert by_tk[tk]["rpoMode"] == "never"
        assert by_tk[tk]["rpoLatest"] is None
        assert by_tk[tk]["latest"] is not None
    assert "POWL" in by_tk
    assert by_tk["POWL"]["segment"] == "power_thermal"
    assert by_tk["POWL"]["rpoMode"] == "actionable"
    assert by_tk["POWL"]["rpoLatest"] is not None
    assert by_tk["POWL"]["rpoLatest"]["rpoUsdB"] > 0


def test_d3_live_bullwhip_tab_hits_late_cycle_catchup() -> None:
    sec_raw = _load(BACKFILLS / "sec_supply_chain.json")
    bw = build_a4_bullwhip_tab(sec_raw)

    assert bw["status"] == "LATE_CYCLE_CATCHUP"
    assert bw["tone"] == "watch"
    assert bw["latestQuarter"] == "2026-Q3"
    assert "AVGO" not in bw["volumeGroupTickers"]
    assert bw["latest"]["wfeMedianRevYoyPct"] is not None
    assert bw["latest"]["advPkgTestMedianRevYoyPct"] is not None
    assert bw["latest"]["powerThermalMedianRevYoyPct"] is not None
    assert bw["latest"]["gevRpoYoyPct"] is not None
    assert bw["latest"]["powlRpoYoyPct"] is not None
    assert bw["latest"]["rpoCompositeYoyPct"] is not None


def test_d3_avgo_strictly_excluded_from_volume_group() -> None:
    sec_raw = _load(BACKFILLS / "sec_supply_chain.json")
    base = build_a4_bullwhip_tab(sec_raw)

    mutated = copy.deepcopy(sec_raw)
    for c in mutated["companies"]:
        if c["ticker"] == "AVGO":
            for q in c["quarters"]:
                q["revYoyPct"] = -99.0
    after = build_a4_bullwhip_tab(mutated)
    assert after["latest"]["volumeMedianRevYoyPct"] == base["latest"]["volumeMedianRevYoyPct"]


def test_d3_onto_ter_wfe_rpo_never_aggregated() -> None:
    sec_raw = _load(BACKFILLS / "sec_supply_chain.json")
    base = build_a4_bullwhip_tab(sec_raw)

    mutated = copy.deepcopy(sec_raw)
    for c in mutated["companies"]:
        if c["ticker"] in ("ONTO", "TER", "AMAT", "LRCX", "KLAC"):
            c["rpoMode"] = "actionable"  # Even if caller erroneously flips rpoMode, hard guard blocks it
            c["rpoHistory"] = [{"calendarQuarter": "2026-Q3", "rpoUsdB": 999.0, "rpoYoyPct": -80.0}]
    after = build_a4_bullwhip_tab(mutated)
    assert after["latest"]["rpoCompositeYoyPct"] == base["latest"]["rpoCompositeYoyPct"]


def test_d3_single_reporter_subbucket_returns_none() -> None:
    sec_raw = _load(BACKFILLS / "sec_supply_chain.json")
    trimmed = copy.deepcopy(sec_raw)
    trimmed["companies"] = [c for c in trimmed["companies"] if c["ticker"] != "TER"]
    bw = build_a4_bullwhip_tab(trimmed)
    assert bw["latest"]["advPkgTestMedianRevYoyPct"] is None


def test_d3_bullwhip_crack_state_triggers_on_two_signals() -> None:
    def _mk_comp(tk: str, seg: str, revs: List[float], yoys: List[float], rpo_mode: str = "never", rpo_yoys: List[float] | None = None) -> Dict[str, Any]:
        cqs = ["2026-Q1", "2026-Q2", "2026-Q3"]
        ends = ["2026-03-31", "2026-06-30", "2026-09-30"]
        qs = [
            {"calendarQuarter": cq, "periodEnd": pe, "revUsdB": rv, "revYoyPct": yy, "gmQoqBp": 10}
            for cq, pe, rv, yy in zip(cqs, ends, revs, yoys)
        ]
        rpo_h = (
            [{"calendarQuarter": cq, "rpoUsdB": 10.0, "rpoYoyPct": ry} for cq, ry in zip(cqs, rpo_yoys)]
            if rpo_yoys is not None
            else []
        )
        return {"ticker": tk, "segment": seg, "rpoMode": rpo_mode, "quarters": qs, "rpoHistory": rpo_h}

    synth = {
        "companies": [
            _mk_comp("NVDA", "inventory", [30.0, 35.0, 40.0], [40.0, 38.0, 35.0]),
            _mk_comp("MU", "inventory", [10.0, 12.0, 14.0], [35.0, 32.0, 30.0]),
            _mk_comp("AMAT", "wfe", [8.0, 7.6, 7.0], [30.0, 22.0, 15.0]),
            _mk_comp("LRCX", "wfe", [6.0, 5.7, 5.2], [28.0, 20.0, 14.0]),
            _mk_comp("GEV", "power_thermal", [10.0, 9.6, 9.1], [20.0, 14.0, 8.0], "actionable", [45.0, 35.0, 25.0]),
            _mk_comp("POWL", "power_thermal", [0.4, 0.38, 0.35], [22.0, 15.0, 9.0], "actionable", [50.0, 38.0, 28.0]),
        ]
    }
    bw = build_a4_bullwhip_tab(synth)
    assert bw["status"] == "BULLWHIP_CRACK"
    assert bw["tone"] == "danger"
    assert len(bw["crackSignalsTriggered"]) >= 2


def test_d3_synchronized_state_on_moderate_steady_growth() -> None:
    def _mk(tk: str, revs: List[float], yoys: List[float]) -> Dict[str, Any]:
        cqs = ["2026-Q1", "2026-Q2", "2026-Q3"]
        ends = ["2026-03-31", "2026-06-30", "2026-09-30"]
        return {
            "ticker": tk,
            "rpoMode": "never",
            "quarters": [
                {"calendarQuarter": cq, "periodEnd": pe, "revUsdB": rv, "revYoyPct": yy, "gmQoqBp": 0}
                for cq, pe, rv, yy in zip(cqs, ends, revs, yoys)
            ],
            "rpoHistory": [],
        }

    synth = {
        "companies": [
            _mk("NVDA", [20.0, 21.0, 22.0], [18.0, 18.0, 18.0]),
            _mk("MU", [10.0, 10.5, 11.0], [16.0, 16.0, 16.0]),
            _mk("AMAT", [6.0, 6.2, 6.4], [14.0, 14.0, 14.0]),
            _mk("LRCX", [5.0, 5.2, 5.4], [15.0, 15.0, 15.0]),
            _mk("GEV", [9.0, 9.3, 9.6], [16.0, 16.0, 16.0]),
        ]
    }
    bw = build_a4_bullwhip_tab(synth)
    assert bw["status"] == "SYNCHRONIZED"
    assert bw["tone"] == "positive"


# ---------------------------------------------------------------------------
# D4a & D4b · Big-5 Depreciation Cliff & 4-Vintage Cannibalization (10 tests)
# ---------------------------------------------------------------------------


def test_d4a_live_missing_cells_and_26q3_calibration_identity() -> None:
    capex_raw = _load(BACKFILLS / "capex_official_history.json")
    cliff = build_depreciation_cliff(capex_raw)

    assert cliff["anchorQuarter"] == "26Q3"
    assert set(cliff["missingInputCells"]) == {
        "MSFT:24Q1:da", "MSFT:24Q2:da", "ORCL:24Q1:capex", "ORCL:24Q1:da"
    }
    for grp_key in ("big5", "big4ExOrcl"):
        grp = cliff["groups"][grp_key]
        assert grp["legacyDaAnchorUsdB"] + grp["cohortGaapAnchorUsdB"] == pytest.approx(
            grp["anchorDaUsdB"], abs=0.05
        )
    for comp in cliff["byCompany"]:
        assert comp["legacyDaAnchorUsdB"] + comp["cohortGaapAnchorUsdB"] == pytest.approx(
            comp["anchorDaUsdB"], abs=0.05
        )


def test_d4a_life_monotonicity_across_all_paths() -> None:
    capex_raw = _load(BACKFILLS / "capex_official_history.json")
    cliff = build_depreciation_cliff(capex_raw)

    for grp_key in ("big5", "big4ExOrcl"):
        paths = cliff["groups"][grp_key]["paths"]
        assert {"guidance_plateau", "flat_latest", "air_pocket_minus25", "zero_new_floor", "reaccel_plus15"} <= set(paths.keys())
        for pk, pdata in paths.items():
            fy28 = [pdata["byLifeYears"][ly]["fy28UsdB"] for ly in ("3", "4", "5", "6")]
            assert fy28[0] > fy28[1] > fy28[2] > fy28[3], f"Non-monotonic FY28 D&A for {grp_key}.{pk}: {fy28}"


def test_d4a_big5_guidance_and_air_pocket_ranges() -> None:
    capex_raw = _load(BACKFILLS / "capex_official_history.json")
    cliff = build_depreciation_cliff(capex_raw)
    b5 = cliff["groups"]["big5"]

    gp5 = b5["paths"]["guidance_plateau"]["byLifeYears"]["5"]["fy28UsdB"]
    gp4 = b5["paths"]["guidance_plateau"]["byLifeYears"]["4"]["fy28UsdB"]
    ap5 = b5["paths"]["air_pocket_minus25"]["byLifeYears"]["5"]["fy28UsdB"]
    z5_fy27 = b5["paths"]["zero_new_floor"]["byLifeYears"]["5"]["fy27UsdB"]

    assert 380.0 <= gp5 <= 420.0
    assert 450.0 <= gp4 <= 485.0
    assert 390.0 <= ap5 <= 425.0
    assert z5_fy27 > b5["ttmDaUsdB"] * 1.4


def test_d4a_big5_exceeds_big4_ex_orcl_and_asc250_caveat() -> None:
    capex_raw = _load(BACKFILLS / "capex_official_history.json")
    cliff = build_depreciation_cliff(capex_raw)

    assert "ASC 250" in cliff["assumptions"]["accountingNote"]
    assert "ASC 250" in cliff["assumptions"]["accountingNoteEn"]
    for pk in ("guidance_plateau", "flat_latest", "air_pocket_minus25", "zero_new_floor"):
        b5_v = cliff["groups"]["big5"]["paths"][pk]["byLifeYears"]["5"]["fy28UsdB"]
        b4_v = cliff["groups"]["big4ExOrcl"]["paths"][pk]["byLifeYears"]["5"]["fy28UsdB"]
        assert b5_v > b4_v


def test_d4a_fallback_anchor_when_latest_da_is_none() -> None:
    capex_raw = _load(BACKFILLS / "capex_official_history.json")
    mutated = copy.deepcopy(capex_raw)
    for row in mutated["financials"]:
        if row["ticker"] == "MSFT" and row["calendarQuarter"] == "26Q3":
            row["depreciationUsdB"] = None
    cliff = build_depreciation_cliff(mutated)
    msft = next(c for c in cliff["byCompany"] if c["ticker"] == "MSFT")
    assert msft["fallbackAnchor"] is True
    assert msft["anchorDaUsdB"] > 5.0
    assert "MSFT:26Q3:da" in cliff["missingInputCells"]


def test_d4b_live_four_vintage_cannibalization_monotonic_order() -> None:
    lb = _load(PUBLIC_DATA / "line_b.json")
    lc = _load(PUBLIC_DATA / "line_c.json")
    inf = _load(BACKFILLS / "inferencex_benchmarks.json")
    ledger = _load(BACKFILLS / "openrouter_price_ledger.json")

    vint = build_vintage_cannibalization(
        lb["b1PricingDesk"],
        c2_profitability=lc["c2Profitability"],
        inferencex_raw=inf,
        ledger_raw=ledger,
        b2_basis=lb["b2Basis"],
        as_of_date="2026-12-20",
    )
    rows = vint["vintages"]
    assert [r["gpu"] for r in rows] == ["B300", "B200", "H200", "H100"]

    owned_gms = [r["medianOwnedGm60Pct"] for r in rows]
    rental_gms = [r["medianRentalGm60Pct"] for r in rows]
    be_rents = [r["medianAppBreakevenRent60UsdHr"] for r in rows]
    effs = [r["revEfficiencyVsB300Pct"] for r in rows]

    assert owned_gms[0] > owned_gms[1] > owned_gms[2] > owned_gms[3]
    assert rental_gms[0] > rental_gms[1] > rental_gms[2] > rental_gms[3]
    assert be_rents[0] > be_rents[1] > be_rents[2] > be_rents[3]
    assert effs[0] == 100.0 and effs[0] > effs[1] > effs[2] > effs[3]


def test_d4b_h100_unviable_at_app_breakeven_null_safe() -> None:
    # 1. Deterministic synthetic check: breakeven rent <= fixed opex -> unviable & null payback
    syn_b1 = {
        "cards": {
            "B300": {"median": 9.5},
            "B200": {"median": 8.99},
            "H200": {"median": 2.95},
            "H100": {"median": 2.40},
        }
    }
    syn_c2 = {
        "models": [
            {
                "openrouterSlug": "syn/model-a",
                "name": "Synthetic Model A",
                "hardware": {
                    "b300": {"rev100UsdHr": 28.0},
                    "b200": {"rev100UsdHr": 12.0},
                    "h200": {"rev100UsdHr": 2.2},
                    "h100": {"rev100UsdHr": 0.65},  # 0.65 * 0.60 = $0.39/hr <= $0.50/hr fixed opex
                },
            }
        ]
    }
    syn_vint = build_vintage_cannibalization(syn_b1, c2_profitability=syn_c2)
    syn_h100 = next(r for r in syn_vint["vintages"] if r["gpu"] == "H100")
    assert syn_h100["medianAppBreakevenRent60UsdHr"] <= syn_h100["fixedOpexUsdHr"]
    assert syn_h100["cloudPaybackAtAppBreakeven70Months"] is None
    assert syn_h100["unviableAtAppBreakeven"] is True
    assert syn_h100["status"] == "STRANDED_FRONTIER_INFERENCE"
    syn_b200 = next(r for r in syn_vint["vintages"] if r["gpu"] == "B200")
    assert syn_b200["status"] == "SQUEEZED_TRANSITION"
    json.dumps(syn_vint, allow_nan=False)

    # 2. Live data check: formula consistency & strict JSON safety regardless of live pricing regime
    lb = _load(PUBLIC_DATA / "line_b.json")
    inf = _load(BACKFILLS / "inferencex_benchmarks.json")
    ledger = _load(BACKFILLS / "openrouter_price_ledger.json")

    vint = build_vintage_cannibalization(
        lb["b1PricingDesk"], inferencex_raw=inf, ledger_raw=ledger
    )
    h100 = next(r for r in vint["vintages"] if r["gpu"] == "H100")
    be_r = h100["medianAppBreakevenRent60UsdHr"]
    opex = h100["fixedOpexUsdHr"]
    expected_unviable = (be_r <= opex) or (be_r * 0.7 - opex <= 0)
    assert h100["unviableAtAppBreakeven"] is expected_unviable
    if expected_unviable:
        assert h100["cloudPaybackAtAppBreakeven70Months"] is None
    else:
        assert h100["cloudPaybackAtAppBreakeven70Months"] > 60.0
    assert h100["status"] == "STRANDED_FRONTIER_INFERENCE"
    json.dumps(vint, allow_nan=False)


def test_d4b_b300_cannibalizer_and_b200_squeezed_statuses() -> None:
    lb = _load(PUBLIC_DATA / "line_b.json")
    lc = _load(PUBLIC_DATA / "line_c.json")
    inf = _load(BACKFILLS / "inferencex_benchmarks.json")
    ledger = _load(BACKFILLS / "openrouter_price_ledger.json")

    vint = build_vintage_cannibalization(
        lb["b1PricingDesk"],
        c2_profitability=lc["c2Profitability"],
        inferencex_raw=inf,
        ledger_raw=ledger,
    )
    by_gpu = {r["gpu"]: r for r in vint["vintages"]}
    assert by_gpu["B300"]["status"] == "CANNIBALIZER"
    for gpu, r in by_gpu.items():
        rent_basis = r.get("shareWeightedRentalGm60Pct")
        if rent_basis is None:
            rent_basis = r["medianRentalGm60Pct"]
        own_basis = r.get("shareWeightedOwnedGm60Pct")
        if own_basis is None:
            own_basis = r["medianOwnedGm60Pct"]
        expected_status = (
            "CANNIBALIZER"
            if rent_basis >= 0.0
            else ("SQUEEZED_TRANSITION" if own_basis >= 0.0 else "STRANDED_FRONTIER_INFERENCE")
        )
        assert r["status"] == expected_status, f"{gpu}: {r['status']} != {expected_status}"
        assert r["medianRentalGm70Pct"] > r["medianRentalGm60Pct"], f"Expected 70% GM > 60% GM on {gpu}"


def test_d4b_works_with_c2_only_missing_h100_h200_via_inferencex_fallback() -> None:
    lb = _load(PUBLIC_DATA / "line_b.json")
    lc = _load(PUBLIC_DATA / "line_c.json")
    inf = _load(BACKFILLS / "inferencex_benchmarks.json")
    ledger = _load(BACKFILLS / "openrouter_price_ledger.json")

    # Strip h100/h200 from a deep copy of c2Profitability to verify InferenceX fallback cleanly
    c2_stripped = copy.deepcopy(lc["c2Profitability"])
    for m in c2_stripped.get("models") or []:
        hw = m.get("hardware") or {}
        hw.pop("h100", None)
        hw.pop("h200", None)
    assert "h100" not in c2_stripped["models"][0]["hardware"]
    assert "h200" not in c2_stripped["models"][0]["hardware"]

    vint = build_vintage_cannibalization(
        lb["b1PricingDesk"],
        c2_profitability=c2_stripped,
        inferencex_raw=inf,
        ledger_raw=ledger,
    )
    by_gpu = {r["gpu"]: r for r in vint["vintages"]}
    assert by_gpu["H200"]["matchedModelCount"] >= 4
    assert by_gpu["H100"]["matchedModelCount"] >= 4


def test_all_v5_capital_cycle_outputs_strict_json_no_nan_no_equity_keys() -> None:
    cred = _load(BACKFILLS / "credit_financing.json")
    epoch_cur = _load(BACKFILLS / "epoch_data_centers.json")
    sec_raw = _load(BACKFILLS / "sec_supply_chain.json")
    capex_raw = _load(BACKFILLS / "capex_official_history.json")
    inf = _load(BACKFILLS / "inferencex_benchmarks.json")
    ledger = _load(BACKFILLS / "openrouter_price_ledger.json")
    summ = _load(PUBLIC_DATA / "summary.json")
    la = _load(PUBLIC_DATA / "line_a.json")
    lb = _load(PUBLIC_DATA / "line_b.json")
    lc = _load(PUBLIC_DATA / "line_c.json")

    gsm = build_grid_starts_momentum(cred, epoch_cur)
    bw = build_a4_bullwhip_tab(sec_raw)
    cliff = build_depreciation_cliff(capex_raw)
    vint = build_vintage_cannibalization(
        lb["b1PricingDesk"], c2_profitability=lc["c2Profitability"],
        inferencex_raw=inf, ledger_raw=ledger, b2_basis=lb["b2Basis"],
    )
    compass = build_dual_horizon_compass(
        line_a=la, line_b=lb, line_c=lc, summary=summ,
        grid_starts_momentum=gsm, depreciation_cliff=cliff,
    )

    bundle = {"gsm": gsm, "bw": bw, "cliff": cliff, "vint": vint, "compass": compass}
    serialized = json.dumps(bundle, ensure_ascii=False, allow_nan=False)
    assert "NaN" not in serialized and "Infinity" not in serialized

    forbidden = {"stockprice", "peratio", "targetprice", "buyrating", "pricetarget", "sellrating"}

    def _scan_keys(obj: Any) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                assert k.lower() not in forbidden, f"Forbidden equity key detected: {k}"
                _scan_keys(v)
        elif isinstance(obj, list):
            for item in obj:
                _scan_keys(item)

    _scan_keys(bundle)


# ---------------------------------------------------------------------------
# D1b / B2 · GPU Term Structure / Forward Curve Counter-Check (5 tests)
# ---------------------------------------------------------------------------


def test_d1b_term_structure_live_backwardation_and_reserved_gate() -> None:
    lb = _load(PUBLIC_DATA / "line_b.json")
    prices = _load(PUBLIC_DATA / "prices.json")
    fc = build_gpu_term_structure_check(
        lb["b2Basis"],
        prices_quotes=prices.get("quotes"),
        b1_desk=lb["b1PricingDesk"],
    )
    assert fc["anchorSource"] == "semianalysis_1y_contract_h100"
    assert fc["spotUsdHr"] > 0 and fc["forward1yUsdHr"] > 0
    assert fc["backwardationUsdHr"] == pytest.approx(
        round(fc["spotUsdHr"] - fc["forward1yUsdHr"], 3), abs=0.01
    )
    assert fc["backwardationPct"] == pytest.approx(
        round((fc["spotUsdHr"] / fc["forward1yUsdHr"] - 1.0) * 100.0, 1), abs=0.2
    )
    assert isinstance(fc["forward90dChangePct"], float)
    assert isinstance(fc["spot90dChangePct"], float)
    assert fc["counterCheckStatus"] in {
        "backwardation_deepening",
        "scarcity_priced_forward",
        "neutral_term_structure",
        "insufficient_reserved_sample",
    }
    res_panel = fc["neocloudReserved"]
    assert res_panel["minProvidersGate"] == 3
    for gpu in ("B300", "B200", "H200", "H100"):
        row = res_panel["byGpu"][gpu]
        if row["providerCount"] >= 3:
            assert row["passesGate"] is True
            assert row["reservedMedianUsdHr"] is not None
        else:
            assert row["passesGate"] is False
            assert row["reservedMedianUsdHr"] is None


def test_d1b_term_structure_scarcity_priced_forward_regime() -> None:
    synth_b2 = {
        "termStructure": {
            "contractBand": [
                {"date": "2026-08-01", "mid": 2.60},
                {"date": "2026-11-01", "mid": 3.00},  # +15.4% 90D
            ],
            "latestContract1y": {"date": "2026-11-01", "mid": 3.00},
            "liveTier1H100OdUsdHr": 3.45,
            "liveTier1H100Date": "2026-12-19",
            "liveTier1Overlay": [
                {"date": "2026-09-20", "value": 3.10},
                {"date": "2026-12-19", "value": 3.45},  # +11.3% 90D
            ],
        }
    }
    fc = build_gpu_term_structure_check(synth_b2)
    assert fc["counterCheckStatus"] == "scarcity_priced_forward"
    assert fc["tone"] == "positive"
    assert fc["forward90dChangePct"] > fc["spot90dChangePct"]


def test_d1b_term_structure_insufficient_reserved_sample_when_empty() -> None:
    fc = build_gpu_term_structure_check(
        {},
        prices_quotes=[
            {"market": "reserved", "card_id": "B300", "provider_id": "prov_a", "usd_per_gpu_hour": 6.2},
            {"market": "reserved", "card_id": "B300", "provider_id": "prov_b", "usd_per_gpu_hour": 6.8},
        ],
    )
    assert fc["counterCheckStatus"] == "insufficient_reserved_sample"
    assert fc["backwardationUsdHr"] is None
    assert fc["neocloudReserved"]["qualifyingGpuCount"] == 0


def test_d1b_term_structure_neocloud_reserved_passes_n3_gate() -> None:
    quotes = [
        {"market": "reserved", "card_id": "B200", "provider_id": "p1", "usd_per_gpu_hour": 5.0},
        {"market": "reserved", "card_id": "B200", "provider_id": "p2", "usd_per_gpu_hour": 5.5},
        {"market": "reserved", "card_id": "B200", "provider_id": "p3", "usd_per_gpu_hour": 6.0},
    ]
    b1 = {"cards": {"B200": {"median": 8.99}}}
    fc = build_gpu_term_structure_check({}, prices_quotes=quotes, b1_desk=b1)
    assert fc["neocloudReserved"]["qualifyingGpuCount"] == 1
    b200_res = fc["neocloudReserved"]["byGpu"]["B200"]
    assert b200_res["passesGate"] is True
    assert b200_res["reservedMedianUsdHr"] == pytest.approx(5.5, abs=0.01)
    assert b200_res["backwardationUsdHr"] == pytest.approx(3.49, abs=0.01)
    assert fc["anchorSource"] == "neocloud_reserved_b200"
    assert fc["counterCheckStatus"] == "backwardation_deepening"


def test_d1b_term_structure_strict_json_no_nan() -> None:
    lb = _load(PUBLIC_DATA / "line_b.json")
    prices = _load(PUBLIC_DATA / "prices.json")
    fc = build_gpu_term_structure_check(lb["b2Basis"], prices_quotes=prices.get("quotes"), b1_desk=lb["b1PricingDesk"])
    raw = json.dumps(fc, ensure_ascii=False, allow_nan=False)
    assert "NaN" not in raw and "Infinity" not in raw

