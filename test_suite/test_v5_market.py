"""Comprehensive unit tests for v5 Track B (M1–M4) & Track C (S1–S4) in engine/v5_market.py.

Covers:
- M1 Chained Weekly Exact Bennet decomposition (< 1e-9 residual), :free/full-turnover edge cases,
  missing cache_read conservative 0-discount fallback, open-weight registry & backfill persistence,
  and Line C deflation driver classification.
- M2/M4/S2/S3 strict YAML governance validation (missing URL/excerpt/trigger/enum => ValueError,
  sumForbidden=True, zero summed MW/GW keys).
- M3 diurnal fixed-pool math (u_eff == 0.3667, alpha=0 => gap 0.0, rental => None).
- S1 scarcity matrix & S4 quarterly falsification scorecard (live data + graceful pending).
- Coverage registry v2026-12-21.5 (all v5 indicators + 10 rejected sources).
- Zero NaN/Infinity JSON serialization & automated anti-equity-key compliance scan.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pytest
import yaml

from engine.v4_extensions import build_coverage_payload
from engine.v5_market import (
    FORBIDDEN_EQUITY_KEYS,
    build_b5_role_flips,
    build_c4d_vc_funding_tide,
    build_implied_spend_momentum,
    build_s1_scarcity_transfer_matrix,
    build_s2_memory_spread_audit,
    build_s3_physical_friction,
    build_s4_earnings_falsification_scorecard,
    build_token_deflation_waterfall,
    classify_deflation_driver,
    classify_model_open_weight,
    compute_fixed_pool_metrics,
    fixed_pool_spec,
    load_and_validate_v5_curated_blocks,
    load_open_weight_registry,
)
from scripts import backfill_openrouter_active_prices as or_backfill

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def live_inputs() -> dict[str, Any]:
    return {
        "cost_index": json.loads((ROOT / "tracker_data/backfills/openrouter_cost_index.json").read_text(encoding="utf-8")),
        "ledger": json.loads((ROOT / "tracker_data/backfills/openrouter_price_ledger.json").read_text(encoding="utf-8")),
        "ref_idx": json.loads((ROOT / "tracker_data/backfills/reference_index_history.json").read_text(encoding="utf-8")),
        "epoch_dc": json.loads((ROOT / "tracker_data/backfills/epoch_data_centers.json").read_text(encoding="utf-8")),
        "sec_sc": json.loads((ROOT / "tracker_data/backfills/sec_supply_chain.json").read_text(encoding="utf-8")),
        "tw_sc": json.loads((ROOT / "tracker_data/backfills/taiwan_supply_chain_revenue.json").read_text(encoding="utf-8")),
        "capex": json.loads((ROOT / "tracker_data/backfills/capex_official_history.json").read_text(encoding="utf-8")),
        "credit": json.loads((ROOT / "tracker_data/backfills/credit_financing.json").read_text(encoding="utf-8")),
        "line_a": json.loads((ROOT / "public/data/line_a.json").read_text(encoding="utf-8")),
        "line_b": json.loads((ROOT / "public/data/line_b.json").read_text(encoding="utf-8")),
        "line_c": json.loads((ROOT / "public/data/line_c.json").read_text(encoding="utf-8")),
    }


# ══════════════════════════════════════════════════════════════════════════════
# M1 · Bennet Decomposition, Caching Bridge, Open-Weight Registry & Backfill
# ══════════════════════════════════════════════════════════════════════════════


def test_m1_live_52w_bennet_exact_zero_residual_and_components(live_inputs):
    wf = build_token_deflation_waterfall(
        live_inputs["cost_index"], live_inputs["ledger"], live_inputs["ref_idx"]
    )
    assert wf["method"] == "chained_weekly_exact_bennet_additive"
    assert wf["defaultWindow"] == "52W"
    w52 = wf["windows"]["52W"]
    assert w52["weeksCount"] == 52
    assert w52["residualError"] < 1e-9
    assert w52["startBlendedUsdPer1m"] > 0.5
    assert w52["endBlendedUsdPer1m"] > 0.1
    assert (w52["endBlendedUsdPer1m"] - w52["startBlendedUsdPer1m"]) == pytest.approx(
        w52["totalDeltaUsd"], abs=1e-3
    )
    assert (
        w52["closedPurePrice"] + w52["openWeightHostChurn"] + w52["mixAndTurnover"]
    ) == pytest.approx(w52["totalDeltaUsd"], abs=1e-3)
    assert w52["totalDeltaPct"] < 0.0
    assert abs(w52["mixAndTurnover"]) > abs(w52["closedPurePrice"])
    assert w52["truncationWeeksCount"] >= 1
    assert isinstance(w52["freeSharePpChange"], float)
    assert w52["openWeightCoveragePct"] >= 90.0
    assert isinstance(w52["openWeightSharePpChange"], float)
    assert [s["id"] for s in w52["steps"]] == [
        "closed_list_cut",
        "open_host_churn",
        "surviving_mix",
        "gen_turnover",
    ]


def test_m1_live_90d_bennet_window_exact_residual(live_inputs):
    wf = build_token_deflation_waterfall(
        live_inputs["cost_index"], live_inputs["ledger"], live_inputs["ref_idx"]
    )
    w90 = wf["windows"]["90D"]
    assert w90["weeksCount"] >= 12
    assert w90["residualError"] < 1e-9
    assert w90["endDate"] == wf["windows"]["52W"]["endDate"]


def test_m1_dual_weight_dual_window_and_closed_source_only(live_inputs):
    """Citadel balance: verify volumeWeighted vs expenditureWeighted across 52w & 8w + closedSourceOnly."""
    wf = build_token_deflation_waterfall(
        live_inputs["cost_index"], live_inputs["ledger"], live_inputs["ref_idx"]
    )
    vol52 = wf["volumeWeighted"]["52w"]
    vol8 = wf["volumeWeighted"]["8w"]
    exp52 = wf["expenditureWeighted"]["52w"]
    exp8 = wf["expenditureWeighted"]["8w"]
    cls52 = wf["closedSourceOnly"]["52w"]
    cls8 = wf["closedSourceOnly"]["8w"]
    cls_exp52 = wf["closedSourceOnly"]["expenditureWeighted52w"]
    cls_exp8 = wf["closedSourceOnly"]["expenditureWeighted8w"]

    for blk in (vol52, vol8, exp52, exp8, cls52, cls8, cls_exp52, cls_exp8):
        assert blk["residualError"] < 1e-9
        assert blk["weeksCount"] >= 8

    assert vol8["weeksCount"] == 8
    assert exp8["weeksCount"] == 8
    assert exp52["weightMode"] == "expenditure"
    assert exp52["startBlendedUsdPer1m"] > vol52["startBlendedUsdPer1m"]
    assert exp52["endBlendedUsdPer1m"] > vol52["endBlendedUsdPer1m"]
    # Expenditure-weighted drop is materially milder than volume-weighted drop
    assert exp52["totalDeltaPct"] > vol52["totalDeltaPct"]
    assert cls52["closedOnly"] is True
    assert cls_exp52["endBlendedUsdPer1m"] > cls52["endBlendedUsdPer1m"]


def test_m1_classify_deflation_driver_frontier_rebound_branch():
    """52W volume-weighted decline + 8W expenditure-weighted rebound >= +15% => frontier rebound."""
    rebound_wf = {
        "windows": {
            "52W": {
                "totalDeltaUsd": -1.10,
                "totalDeltaPct": -59.5,
                "closedPurePrice": -0.02,
                "openWeightHostChurn": -0.24,
                "mixAndTurnover": -0.84,
            }
        },
        "expenditureWeighted": {
            "8w": {"totalDeltaPct": 22.4, "totalDeltaUsd": 0.95},
        },
    }
    res = classify_deflation_driver("TOKEN_DEFLATION_SQUEEZE", rebound_wf, volume_4w_pct=30.0)
    assert res["deflationDriver"] == "EFFICIENCY_DEFLATION_FRONTIER_REBOUND"
    assert res["driverCode"] == "efficiency_deflation_frontier_rebound"
    assert res["stateZhOverride"] == "效率通缩·前沿反商品化分化"
    assert res["expenditure8wDeltaPct"] == 22.4


def test_c3_implied_spend_momentum_live_and_exact_vol_price_split(live_inputs):
    mom = build_implied_spend_momentum(live_inputs["cost_index"], live_inputs["ledger"])
    assert mom["evidenceTier"] == "proxy"
    latest_week = live_inputs["cost_index"]["weeks"][-1]["date"]
    assert mom["asOfWeek"] == latest_week
    assert mom["latest4wSpendUsdM"] > 50.0
    assert isinstance(mom["change4wPct"], float)
    assert mom["change12wPct"] is not None
    assert mom["decompositionResidualPp"] < 1e-9
    assert (mom["volumeContributionPp"] + mom["priceContributionPp"]) == pytest.approx(mom["change4wPct"], abs=0.2)
    assert "Ramp" in mom["caveat"]
    assert len(mom["series16w"]) == 16

    # Fallback mode from line_c.c3SpendBarbell
    mom_fb = build_implied_spend_momentum(line_c_spend_barbell=live_inputs["line_c"]["c3SpendBarbell"])
    assert mom_fb["change4wPct"] is not None
    assert mom_fb["decompositionResidualPp"] < 1e-9

    # Empty graceful
    mom_empty = build_implied_spend_momentum()
    assert mom_empty["asOfWeek"] is None
    assert mom_empty["change4wPct"] is None


def test_m1_bennet_handles_free_zero_price_and_total_turnover_without_nan():
    """Zero-price :free models and 0% week-over-week overlap must produce exact residual < 1e-9."""
    cost_index = {
        "weeks": [
            {
                "date": "2026-01-05",
                "total_tokens": 1000.0,
                "model_rows": [
                    {"model": "anthropic/claude-a", "tokens": 600.0, "input_usd_per_1m": 5.0, "output_usd_per_1m": 25.0},
                    {"model": "vendor/free-a:free", "tokens": 400.0},
                ],
            },
            {
                "date": "2026-01-12",
                "total_tokens": 1000.0,
                "model_rows": [
                    {"model": "deepseek/ds-new", "tokens": 800.0, "input_usd_per_1m": 0.2, "output_usd_per_1m": 0.6},
                    {"model": "vendor/free-b:free", "tokens": 200.0},
                ],
            },
        ]
    }
    ledger = {"aliases": {}, "currentModels": {}, "models": {}}
    wf = build_token_deflation_waterfall(cost_index, ledger, snapshot_dir=Path("/nonexistent"))
    w52 = wf["windows"]["52W"]
    assert w52["residualError"] < 1e-9
    assert math.isfinite(w52["totalDeltaUsd"])
    assert w52["closedPurePrice"] == 0.0
    assert w52["openWeightHostChurn"] == 0.0
    assert w52["freeSharePpChange"] == pytest.approx(-20.0, abs=0.01)


def test_m1_bennet_suppresses_share_pct_when_delta_below_3pct():
    cost_index = {
        "weeks": [
            {
                "date": "2026-01-05",
                "total_tokens": 1000.0,
                "model_rows": [{"model": "anthropic/claude-a", "tokens": 1000.0, "input_usd_per_1m": 1.0, "output_usd_per_1m": 5.0}],
            },
            {
                "date": "2026-01-12",
                "total_tokens": 1000.0,
                "model_rows": [{"model": "anthropic/claude-a", "tokens": 1000.0, "input_usd_per_1m": 0.99, "output_usd_per_1m": 5.0}],
            },
        ]
    }
    wf = build_token_deflation_waterfall(cost_index, {"aliases": {}, "currentModels": {}, "models": {}}, snapshot_dir=Path("/nonexistent"))
    assert all(s["shareOfDropPct"] is None for s in wf["windows"]["52W"]["steps"])


def test_m1_caching_bridge_missing_cache_read_falls_back_to_zero_discount():
    """Missing inputCacheReadUsdPer1m MUST conservatively use p_cr = p_in (0% discount)."""
    cost_index = {
        "weeks": [
            {
                "date": "2026-12-07",
                "total_tokens": 1000.0,
                "model_rows": [
                    {"model": "openai/no-cache-model", "tokens": 1000.0, "input_usd_per_1m": 2.0, "output_usd_per_1m": 10.0},
                ],
            }
        ]
    }
    ledger = {
        "aliases": {"openai/no-cache-model": "openai/no-cache-model"},
        "currentModels": {
            "openai/no-cache-model": {
                "inputUsdPer1m": 2.0,
                "outputUsdPer1m": 10.0,
                "inputCacheReadUsdPer1m": None,
                "isOpenWeight": False,
            }
        },
        "models": {
            "openai/no-cache-model": {
                "points": [["2026-12-01", 2.0, 10.0, None, None]],
                "isOpenWeight": False,
            }
        },
    }
    wf = build_token_deflation_waterfall(cost_index, ledger, snapshot_dir=Path("/nonexistent"))
    cb = wf["cachingBridgeLatest"]
    assert cb["evidenceTier"] == "proxy"
    assert cb["cachePriceMappedPct"] == 0.0
    for sc in cb["scenarios"]:
        assert sc["effUsd"] == sc["listUsd"]
        assert sc["deltaPct"] == 0.0


def test_m1_live_caching_bridge_and_ornn_wedge(live_inputs):
    wf = build_token_deflation_waterfall(
        live_inputs["cost_index"], live_inputs["ledger"], live_inputs["ref_idx"]
    )
    cb = wf["cachingBridgeLatest"]
    assert cb["evidenceTier"] == "proxy"
    assert cb["cachePriceMappedPct"] == 100.0
    by_id = {s["id"]: s for s in cb["scenarios"]}
    assert -60.0 < by_id["4to1_c75"]["deltaPct"] < -5.0
    assert -85.0 < by_id["15to1_c75"]["deltaPct"] < by_id["4to1_c75"]["deltaPct"]

    wedge = wf["realizedWedgeOrnn"]
    assert wedge["evidenceTier"] == "partial"
    labs = {r["lab"]: r for r in wedge["labs"]}
    assert "anthropic" in labs
    assert labs["anthropic"]["flagship4to1ListUsd"] > 1.0
    assert labs["anthropic"]["impliedDiscountPct"] < -50.0


def test_m1_classify_deflation_driver_efficiency_vs_price_war(live_inputs):
    wf = build_token_deflation_waterfall(
        live_inputs["cost_index"], live_inputs["ledger"], live_inputs["ref_idx"]
    )
    eff = classify_deflation_driver("TOKEN_DEFLATION_SQUEEZE", wf, volume_4w_pct=32.6)
    assert eff["deflationDriver"] == "EFFICIENCY_MIX_DEFLATION"
    assert eff["driverCode"] == "efficiency_deflation_mix_shift"
    assert eff["stateZhOverride"] == "效率通缩·结构替代"

    war_wf = {
        "windows": {
            "52W": {
                "totalDeltaUsd": -1.0,
                "totalDeltaPct": -40.0,
                "closedPurePrice": -0.60,
                "openWeightHostChurn": -0.10,
                "mixAndTurnover": -0.30,
            }
        }
    }
    war = classify_deflation_driver("TOKEN_DEFLATION_SQUEEZE", war_wf, volume_4w_pct=5.0)
    assert war["deflationDriver"] == "LIST_PRICE_WAR_SQUEEZE"
    assert war["driverCode"] == "price_war_bleeding"
    assert war["stateZhOverride"] == "价格战失血·偏向硬件"

    na = classify_deflation_driver("VALUE_MIGRATION_TO_APP", wf, volume_4w_pct=10.0)
    assert na["deflationDriver"] == "NOT_APPLICABLE"


def test_open_weight_registry_covers_all_22_delisted_top9_slugs():
    reg = load_open_weight_registry()
    slugs = reg["slugs"]
    expected_22 = [
        "arcee-ai/trinity-large-preview:free",
        "google/gemini-2.0-flash-001",
        "google/gemini-2.5-flash",
        "google/gemini-2.5-pro",
        "meta/muse-ember-1.1-20261208:free",
        "minimax/minimax-m2.1",
        "openrouter/hunter-alpha",
        "openrouter/owl-alpha",
        "qwen/qwen3.6-plus-preview:free",
        "stealth/crouton-alpha",
        "stealth/ox-alpha",
        "stealth/space-bunny-alpha",
        "stepfun/step-3.5-flash",
        "stepfun/step-3.5-flash:free",
        "tencent/hy3-preview-20260421",
        "tencent/hy3-preview-20260421:free",
        "x-ai/grok-4.1-fast",
        "x-ai/grok-code-fast-1",
        "xiaomi/mimo-v2-flash-20251210:free",
        "xiaomi/mimo-v2-pro-20260318",
        "xiaomi/mimo-v2.5-20260422",
        "xiaomi/mimo-v2.5-pro-20260422",
    ]
    for s in expected_22:
        assert s in slugs, f"Missing delisted slug {s} in open_weight_registry.yml"
        cls, ok = classify_model_open_weight(s, None, {}, reg, {})
        assert ok is True
        assert cls in ("open_weight", "closed", "stealth_unknown")

    # Prefix rules check
    assert classify_model_open_weight("openai/gpt-oss-120b", None, {}, reg, {}) == ("open_weight", True)
    assert classify_model_open_weight("google/gemma-4-31b-it", None, {}, reg, {}) == ("open_weight", True)
    assert classify_model_open_weight("stealth/new-mystery", None, {}, reg, {}) == ("stealth_unknown", True)


def test_openrouter_backfill_persists_is_open_weight_and_hf_id():
    models_payload = [
        {
            "id": "deepseek/deepseek-r1:free",
            "canonical_slug": "deepseek/deepseek-r1",
            "name": "DeepSeek R1 Free",
            "is_open_weight": True,
            "hugging_face_id": "deepseek-ai/DeepSeek-R1",
            "pricing": {"prompt": "0", "completion": "0"},
        },
        {
            "id": "deepseek/deepseek-r1",
            "canonical_slug": "deepseek/deepseek-r1",
            "name": "DeepSeek R1",
            "is_open_weight": True,
            "hugging_face_id": "deepseek-ai/DeepSeek-R1",
            "pricing": {"prompt": "0.0000005", "completion": "0.000002", "input_cache_read": "0.0000001"},
        },
        {
            "id": "anthropic/claude-opus",
            "canonical_slug": "anthropic/claude-opus",
            "name": "Claude Opus",
            "is_open_weight": False,
            "hugging_face_id": "",
            "pricing": {"prompt": "0.000005", "completion": "0.000025"},
        },
    ]
    aliases, current = or_backfill._extract_models_and_aliases(models_payload)
    # Bare-first invariant preserved
    assert aliases["deepseek/deepseek-r1"] == "deepseek/deepseek-r1"
    assert current["deepseek/deepseek-r1"]["isOpenWeight"] is True
    assert current["deepseek/deepseek-r1"]["huggingFaceId"] == "deepseek-ai/DeepSeek-R1"
    assert current["anthropic/claude-opus"]["isOpenWeight"] is False
    assert current["anthropic/claude-opus"]["huggingFaceId"] is None

    ledger_models: dict[str, Any] = {}
    stats = or_backfill._append_daily_observation(ledger_models, current, "2026-12-21")
    assert stats["newModels"] == 3
    assert ledger_models["deepseek/deepseek-r1"]["isOpenWeight"] is True
    assert ledger_models["deepseek/deepseek-r1"]["huggingFaceId"] == "deepseek-ai/DeepSeek-R1"
    assert ledger_models["anthropic/claude-opus"]["isOpenWeight"] is False


# ══════════════════════════════════════════════════════════════════════════════
# M3 · Fixed-Pool Peak-Trough Math (Owned Only)
# ══════════════════════════════════════════════════════════════════════════════


def test_m3_fixed_pool_default_spec_and_exact_u_eff():
    spec = fixed_pool_spec()
    assert spec["peakHours"] == 8
    assert spec["offpeakHours"] == 16
    assert spec["effective24hUtil"] == 0.3667
    assert spec["offpeakIdleFraction"] == 0.5667
    assert spec["defaultRdAbsorbAlpha"] == 0.8
    assert "agentic_24x7" in spec["presets"]
    ag = spec["presets"]["agentic_24x7"]
    assert ag["peakUtil"] == 0.8
    assert ag["offpeakUtil"] == 0.5
    assert ag["effective24hUtil"] == 0.6
    assert ag["offpeakIdleFraction"] == 0.3333


def test_m3_agentic_24x7_preset_closes_idle_gap():
    diurnal = compute_fixed_pool_metrics(11.45, 3.77, cost_mode="owned")
    assert diurnal is not None
    assert "agentic_24x7" in diurnal
    ag_inline = diurnal["agentic_24x7"]
    assert ag_inline["effective24hUtil"] == 0.6
    assert ag_inline["fixedPoolFullGmPct"] == pytest.approx(45.1, abs=0.1)
    assert ag_inline["cogsRdIllusionGapPp"] == pytest.approx(14.6, abs=0.1)
    assert ag_inline["idleGapClosedPp"] == pytest.approx(26.1, abs=0.2)

    ag_direct = compute_fixed_pool_metrics(26.14, 3.77, cost_mode="owned", preset="agentic_24x7")
    assert ag_direct is not None
    assert ag_direct["preset"] == "agentic_24x7"
    assert ag_direct["effective24hUtil"] == 0.6
    assert ag_direct["fixedPoolFullGmPct"] == pytest.approx(76.0, abs=0.1)
    assert ag_direct["cogsRdIllusionGapPp"] == pytest.approx(6.4, abs=0.1)

    with pytest.raises(ValueError, match="preset"):
        compute_fixed_pool_metrics(26.14, 3.77, cost_mode="owned", preset="unknown_mode")


def test_m3_fixed_pool_alpha_zero_has_zero_illusion_gap():
    res = compute_fixed_pool_metrics(26.14, 3.77, cost_mode="owned", rd_absorb_alpha=0.0)
    assert res is not None
    assert res["effective24hUtil"] == 0.3667
    assert res["cogsRdIllusionGapPp"] == 0.0
    assert res["fixedPoolRdReclassGmPct"] == res["fixedPoolFullGmPct"]


def test_m3_fixed_pool_matches_live_b300_models():
    ds = compute_fixed_pool_metrics(26.14, 3.77, cost_mode="owned")
    assert ds is not None
    assert ds["fixedPoolFullGmPct"] == pytest.approx(60.7, abs=0.1)
    assert ds["fixedPoolRdReclassGmPct"] == pytest.approx(78.5, abs=0.1)
    assert ds["cogsRdIllusionGapPp"] == pytest.approx(17.8, abs=0.1)

    glm = compute_fixed_pool_metrics(11.45, 3.77, cost_mode="owned")
    assert glm is not None
    assert glm["fixedPoolFullGmPct"] == pytest.approx(10.2, abs=0.1)
    assert glm["fixedPoolRdReclassGmPct"] == pytest.approx(50.9, abs=0.1)
    assert glm["cogsRdIllusionGapPp"] == pytest.approx(40.7, abs=0.1)


def test_m3_fixed_pool_rejects_elastic_rental_and_non_finite_inputs():
    assert compute_fixed_pool_metrics(26.14, 10.35, cost_mode="rental") is None
    assert compute_fixed_pool_metrics(0.0, 3.77, cost_mode="owned") is None
    assert compute_fixed_pool_metrics(-5.0, 3.77, cost_mode="owned") is None
    assert compute_fixed_pool_metrics(float("nan"), 3.77, cost_mode="owned") is None
    assert compute_fixed_pool_metrics(float("inf"), 3.77, cost_mode="owned") is None
    with pytest.raises(ValueError, match="rd_absorb_alpha"):
        compute_fixed_pool_metrics(26.14, 3.77, cost_mode="owned", rd_absorb_alpha=1.2)


# ══════════════════════════════════════════════════════════════════════════════
# M2 / M4 / S2 / S3 · Strict Curated YAML Validation & Builders
# ══════════════════════════════════════════════════════════════════════════════


def test_live_manual_official_events_v5_blocks_pass_strict_validation():
    blocks = load_and_validate_v5_curated_blocks()
    assert blocks["sumForbidden"] is True
    assert len(blocks["computeRoleFlips"]) >= 5
    assert len(blocks["vcFundingTide"]) >= 1
    assert len(blocks["memorySpotContractSnapshots"]) >= 1
    assert len(blocks["physicalFrictionEvents"]) >= 2


def _write_yaml(tmp_path: Path, payload: dict[str, Any]) -> Path:
    p = tmp_path / "events.yml"
    p.write_text(yaml.safe_dump(payload, allow_unicode=True), encoding="utf-8")
    return p


def test_validator_rejects_missing_or_invalid_source_url(tmp_path):
    bad_flip = {
        "compute_role_flips": [
            {
                "flip_id": "bad1",
                "entity": "Meta",
                "entity_group": "four_horsemen",
                "event_date": "2026-10-21",
                "role_state": "efficiency_pivot",
                "flip_severity": "watch",
                "direction_impact": "loosening",
                "disclosure_tier": "EARNINGS_RELEASE",
                "source_url": "ftp://invalid.example/doc",
                "source_excerpt": "excerpt",
                "falsification_trigger": "trigger",
            }
        ]
    }
    with pytest.raises(ValueError, match="source_url"):
        load_and_validate_v5_curated_blocks(_write_yaml(tmp_path, bad_flip))


def test_validator_rejects_empty_excerpt_and_trigger(tmp_path):
    base = {
        "flip_id": "bad2",
        "entity": "Meta",
        "entity_group": "four_horsemen",
        "event_date": "2026-10-21",
        "role_state": "efficiency_pivot",
        "flip_severity": "watch",
        "direction_impact": "loosening",
        "disclosure_tier": "EARNINGS_RELEASE",
        "source_url": "https://example.com/filing",
        "source_excerpt": "",
        "falsification_trigger": "trigger",
    }
    with pytest.raises(ValueError, match="source_excerpt"):
        load_and_validate_v5_curated_blocks(_write_yaml(tmp_path, {"compute_role_flips": [base]}))

    base_no_trig = dict(base, source_excerpt="real excerpt", falsification_trigger="   ")
    with pytest.raises(ValueError, match="falsification_trigger"):
        load_and_validate_v5_curated_blocks(_write_yaml(tmp_path, {"compute_role_flips": [base_no_trig]}))


def test_validator_rejects_invalid_enums_across_m2_s2_s3(tmp_path):
    bad_role = {
        "compute_role_flips": [
            {
                "flip_id": "x",
                "entity": "X",
                "entity_group": "four_horsemen",
                "event_date": "2026-10-01",
                "role_state": "short_seller",
                "flip_severity": "watch",
                "direction_impact": "loosening",
                "disclosure_tier": "SEC_10Q_10K",
                "source_url": "https://sec.gov/x",
                "source_excerpt": "x",
                "falsification_trigger": "y",
            }
        ]
    }
    with pytest.raises(ValueError, match="role_state"):
        load_and_validate_v5_curated_blocks(_write_yaml(tmp_path, bad_role))

    bad_mem = {
        "memory_spot_contract_snapshots": [
            {
                "snapshot_id": "m1",
                "as_of_date": "2026-11-18",
                "memory_type": "NAND_Flash",
                "spot_chg_note": "down",
                "contract_chg_note": "up",
                "spread_direction": "invalid_dir",
                "coverage_tier": "manual",
                "disclosure_tier": "OFFICIAL_IR_BLOG",
                "source_url": "https://trendforce.com/x",
                "source_excerpt": "x",
                "falsification_trigger": "y",
            }
        ]
    }
    with pytest.raises(ValueError, match="spread_direction"):
        load_and_validate_v5_curated_blocks(_write_yaml(tmp_path, bad_mem))

    bad_phys = {
        "physical_friction_events": [
            {
                "event_id": "p1",
                "event_date": "2026-08-03",
                "jurisdiction": "ERCOT",
                "friction_type": "made_up_friction",
                "status": "active_delay",
                "disclosure_tier": "REGULATORY_FILING",
                "source_url": "https://ercot.com/x",
                "source_excerpt": "x",
                "falsification_trigger": "y",
            }
        ]
    }
    with pytest.raises(ValueError, match="friction_type"):
        load_and_validate_v5_curated_blocks(_write_yaml(tmp_path, bad_phys))


def test_validator_rejects_vc_missing_caveat_or_ai_exceeding_total(tmp_path):
    bad_vc = {
        "vc_funding_tide": [
            {
                "quarter": "2026-Q3",
                "total_vc_usd_b": 50.0,
                "ai_vc_usd_b": 60.0,
                "ai_share_of_total_vc_pct": 80.0,
                "disclosure_tier": "OFFICIAL_IR_BLOG",
                "source_url": "https://nvca.org/x",
                "source_excerpt": "x",
                "falsification_trigger": "y",
                "non_revenue_caveat": "not revenue",
            }
        ]
    }
    with pytest.raises(ValueError, match="ai_vc_usd_b"):
        load_and_validate_v5_curated_blocks(_write_yaml(tmp_path, bad_vc))


def test_m2_b5_role_flips_joins_epoch_and_enforces_sum_forbidden(live_inputs):
    b5 = build_b5_role_flips(epoch_dc_raw=live_inputs["epoch_dc"], as_of_date="2026-12-21")
    assert b5["evidenceTier"] == "manual"
    assert b5["sumForbidden"] is True
    assert "totalAffectedGw" not in b5
    assert "sumAffectedGw" not in b5
    assert b5["countsByState"] == {
        "buyer": 4,
        "efficiency_pivot": 1,
        "reallocator_seller": 0,
        "sovereign_backstop": 1,
    }
    assert b5["hasActiveReallocator"] is False
    by_ent = {e["entity"]: e for e in b5["entities"]}
    ep_owners = {
        str(row.get("owner") or "").strip().lower(): float(row["operationalItSharePct"])
        for row in (live_inputs["epoch_dc"].get("topOwners") or [])
        if row.get("owner") and row.get("operationalItSharePct") is not None
    }
    for ent, owner_key in (
        ("Alphabet", "google"),
        ("Meta", "meta"),
        ("Amazon", "amazon"),
        ("Microsoft", "microsoft"),
    ):
        share = by_ent[ent]["epochOperationalGwSharePct"]
        assert share == pytest.approx(round(ep_owners[owner_key], 1), abs=0.05)
        assert 5.0 <= share <= 50.0


def test_m2_b5_role_flips_detects_active_reallocator_within_180d():
    synthetic = [
        {
            "flipId": "x1",
            "entity": "AlphaCloud",
            "entityGroup": "frontier_pool",
            "eventDate": "2026-11-01",
            "roleState": "reallocator_seller",
            "disclosureTier": "VERIFIED_TIER1_PRESS",
            "sourceUrl": "https://example.com/news",
            "sourceExcerpt": "subleased cluster",
            "falsificationTrigger": "re-absorbs cluster",
        }
    ]
    res = build_b5_role_flips(curated_flips=synthetic, as_of_date="2026-12-21")
    assert res["hasActiveReallocator"] is True
    assert res["activeReallocatorCount"] == 1
    assert res["countsByState"]["reallocator_seller"] == 1


def test_m4_vc_funding_tide_carries_non_revenue_warning_and_ratio(live_inputs):
    m4 = build_c4d_vc_funding_tide(line_c_spend_barbell=live_inputs["line_c"]["c3SpendBarbell"])
    assert m4["evidenceTier"] == "manual"
    assert m4["sumForbidden"] is True
    assert "非付费收入" in m4["nonRevenueWarning"]
    assert m4["openrouterAnnualizedMidUsdB"] is not None and m4["openrouterAnnualizedMidUsdB"] > 0
    assert len(m4["quarters"]) >= 2
    assert all(q["aiVcVsOpenrouterAnnualizedRatio"] is not None for q in m4["quarters"])

    # Graceful when spend barbell missing
    m4_empty = build_c4d_vc_funding_tide(line_c_spend_barbell=None)
    assert m4_empty["openrouterAnnualizedMidUsdB"] is None
    assert all(q["aiVcVsOpenrouterAnnualizedRatio"] is None for q in m4_empty["quarters"])


def test_s2_memory_spread_audit_live_and_optional_ppi(live_inputs):
    s2 = build_s2_memory_spread_audit(
        sec_supply_chain_raw=live_inputs["sec_sc"],
        credit_financing_raw=live_inputs["credit"],
    )
    assert s2["evidenceTier"] == "full_sec_plus_manual_spread"
    mu_raw = next(c for c in live_inputs["sec_sc"]["companies"] if c.get("ticker") == "MU")["latest"]
    assert s2["secHardAnchors"]["muLatestGmPct"] == pytest.approx(round(float(mu_raw["gmPct"]), 2), abs=0.01)
    assert s2["secHardAnchors"]["muDioDays"] == pytest.approx(round(float(mu_raw["dioDays"]), 1), abs=0.1)
    assert 0.0 < s2["secHardAnchors"]["muLatestGmPct"] < 100.0
    assert 20.0 < s2["secHardAnchors"]["muDioDays"] < 300.0
    assert s2["fredPpiProxy"]["seriesId"] == "PCU334413334413"
    assert len(s2["curatedSpotContractSnapshots"]) >= 2
    assert all(s["coverageTier"] == "manual" for s in s2["curatedSpotContractSnapshots"])

    # With synthetic FRED PPI series present
    fake_credit = {"datasets": {"PCU334413334413": [[f"2025-{m:02d}-01", 100.0] for m in range(1, 13)] + [["2026-01-01", 112.5]]}}
    s2_ppi = build_s2_memory_spread_audit(sec_supply_chain_raw=live_inputs["sec_sc"], credit_financing_raw=fake_credit)
    assert s2_ppi["fredPpiProxy"]["status"] == "proxy_live"
    assert s2_ppi["fredPpiProxy"]["yoyPct"] == 12.5


def test_s3_physical_friction_live_and_sum_forbidden(live_inputs):
    s3 = build_s3_physical_friction(
        epoch_dc_raw=live_inputs["epoch_dc"],
        credit_financing_raw=live_inputs["credit"],
    )
    assert s3["evidenceTier"] == "partial_plus_manual"
    assert s3["sumForbidden"] is True
    assert "totalAffectedMw" not in s3
    ep_sum = live_inputs["epoch_dc"]["summary"]
    assert s3["autoSummary"]["operationalItGw"] == pytest.approx(round(float(ep_sum["operationalItPowerGw"]), 3), abs=0.001)
    assert s3["autoSummary"]["pipeline18mAddedItGw"] == pytest.approx(round(float(ep_sum["pipeline18mAddedItPowerGw"]), 3), abs=0.001)
    assert s3["autoSummary"]["operationalItGw"] > 10.0
    assert s3["autoSummary"]["pipeline18mAddedItGw"] > 5.0
    pwr_rows = live_inputs["credit"]["datasets"]["PRPWRCONS"]
    expected_pwr_seq = round((sum(r[1] for r in pwr_rows[-3:]) / sum(r[1] for r in pwr_rows[-6:-3]) - 1.0) * 100.0, 2)
    assert s3["autoSummary"]["powerConstruction3mSeqPct"] == pytest.approx(expected_pwr_seq, abs=0.01)
    assert s3["activeDelayCount"] >= 2


# ══════════════════════════════════════════════════════════════════════════════
# S1 · Scarcity Transfer Matrix & S4 · Earnings Falsification Scorecard
# ══════════════════════════════════════════════════════════════════════════════


def test_s1_live_produces_5_pairs_with_real_spreads(live_inputs):
    s2 = build_s2_memory_spread_audit(live_inputs["sec_sc"], credit_financing_raw=live_inputs["credit"])
    s1 = build_s1_scarcity_transfer_matrix(
        live_inputs["sec_sc"],
        live_inputs["tw_sc"],
        live_inputs["line_a"],
        live_inputs["line_b"],
        live_inputs["line_c"],
        live_inputs["capex"],
        s2,
    )
    assert [p["id"] for p in s1["pairs"]] == ["P1", "P2", "P3", "P4", "P5"]
    assert "股价" in s1["noMarketPricePolicy"]
    assert all(p["status"] != "pending" for p in s1["pairs"])
    p5 = next(p for p in s1["pairs"] if p["id"] == "P5")
    assert p5["status"] in {"generational_buffer", "value_to_apps", "infra_capture", "transitional"}


def test_s1_gracefully_degrades_to_pending_when_inputs_missing():
    s1 = build_s1_scarcity_transfer_matrix()
    assert [p["id"] for p in s1["pairs"]] == ["P1", "P2", "P3", "P4", "P5"]
    assert all(p["status"] == "pending" for p in s1["pairs"])


def test_s1_state_transitions_downstream_transfer_and_clearing():
    sec = {
        "companies": [
            {"ticker": "NVDA", "latest": {"gmPct": 70.0, "gmQoqBp": -180}, "quarters": [{"gmPct": 71.8, "dioQoqDays": 1}, {"gmPct": 70.0, "dioQoqDays": 2}]},
            {"ticker": "SMCI", "latest": {"gmPct": 15.0, "gmQoqBp": 80}, "quarters": []},
            {"ticker": "MU", "latest": {"gmPct": 60.0, "gmQoqBp": -250, "dioDays": 140.0}, "quarters": []},
        ]
    }
    tw = {"links": [{"id": "L4", "gmMedianPct": 10.5, "gmMedianQoqBp": 70}]}
    lb = {
        "b1PricingDesk": {"cards": {"B200": {"payback": {"odAt70Months": 40.2}, "median": 5.0}}},
        "b2Basis": {"byGpu": {"B200": {"latestShadowBasisPct": -20.0, "latestOrnnUsdHr": 4.0, "latestTier1UsdHr": 5.0}}},
    }
    lc = {
        "c1Scissors": {"windows": {"90D": {"scissorsRatioLatest": 0.90, "us3GeoMeanDeltaPct": -2.0, "b200OcpiDeltaPct": -15.0}}},
        "c2Profitability": {"medianB200RentalGm60Pct": 12.0, "medianB300RentalGm60Pct": 55.0},
    }
    s1 = build_s1_scarcity_transfer_matrix(sec, tw, None, lb, lc)
    by_id = {p["id"]: p for p in s1["pairs"]}
    assert by_id["P1"]["status"] == "transferring_downstream"
    assert by_id["P2"]["status"] == "relief_materializing"
    assert by_id["P4"]["status"] == "neocloud_clearing"
    assert by_id["P5"]["status"] == "value_to_apps"


def test_s4_live_produces_8_items_with_q5_wired_to_m2(live_inputs):
    b5 = build_b5_role_flips(epoch_dc_raw=live_inputs["epoch_dc"], as_of_date="2026-12-21")
    s4 = build_s4_earnings_falsification_scorecard(
        live_inputs["line_a"],
        live_inputs["line_b"],
        live_inputs["sec_sc"],
        live_inputs["capex"],
        b5,
        as_of_date="2026-12-20",
    )
    assert [it["id"] for it in s4["items"]] == [f"Q{i}" for i in range(1, 9)]
    assert sum(s4["summaryCounts"].values()) == 8
    assert s4["summaryCounts"]["pending"] == 0
    by_id = {it["id"]: it for it in s4["items"]}
    assert by_id["Q5"]["status"] == "watch"  # Meta efficiency_pivot
    assert by_id["Q2"]["status"] in {"intact", "watch", "falsified"}


def test_s4_graceful_pending_when_inputs_or_m2_absent(live_inputs):
    # All None -> all 8 pending
    s4_empty = build_s4_earnings_falsification_scorecard()
    assert s4_empty["summaryCounts"]["pending"] == 8
    assert all(it["status"] == "pending" for it in s4_empty["items"])

    # Live data without b5_role_flips (and without line_b.b5RoleFlips) -> only Q5 degrades to pending
    line_b_no_m2 = {k: v for k, v in live_inputs["line_b"].items() if k != "b5RoleFlips"}
    s4_no_m2 = build_s4_earnings_falsification_scorecard(
        live_inputs["line_a"],
        line_b_no_m2,
        live_inputs["sec_sc"],
        live_inputs["capex"],
        b5_role_flips=None,
    )
    by_id = {it["id"]: it for it in s4_no_m2["items"]}
    assert by_id["Q5"]["status"] == "pending"
    assert s4_no_m2["summaryCounts"]["pending"] == 1


def test_s4_q5_reallocator_and_q8_tightening_trigger_falsified():
    b5_realloc = {
        "countsByState": {"buyer": 3, "efficiency_pivot": 0, "reallocator_seller": 1, "sovereign_backstop": 0},
        "entities": [{"entity": "BigCo", "roleState": "reallocator_seller"}],
    }
    lb_tight = {
        "b6Credit": {
            "regime": {"code": "tightening"},
            "spreads": {"ccc": {"delta90dBps": 240}},
            "neocloudDebt": {"peers": [{"ticker": "CRWV", "capexToOcfX": 4.2}]},
        }
    }
    s4 = build_s4_earnings_falsification_scorecard(line_b=lb_tight, b5_role_flips=b5_realloc)
    by_id = {it["id"]: it for it in s4["items"]}
    assert by_id["Q5"]["status"] == "falsified"
    assert by_id["Q8"]["status"] == "falsified"

    b5_clean = {
        "countsByState": {"buyer": 4, "efficiency_pivot": 0, "reallocator_seller": 0, "sovereign_backstop": 1},
        "entities": [{"entity": "Alpha", "roleState": "buyer"}],
    }
    s4_clean = build_s4_earnings_falsification_scorecard(b5_role_flips=b5_clean)
    assert next(it for it in s4_clean["items"] if it["id"] == "Q5")["status"] == "intact"


# ══════════════════════════════════════════════════════════════════════════════
# Coverage Registry v5 & Zero-NaN + Anti-Equity-Key Compliance Gate
# ══════════════════════════════════════════════════════════════════════════════


def test_coverage_registry_v5_indicators_and_rejected_sources():
    cov = build_coverage_payload(root=ROOT)
    assert cov["registryVersion"] == "2026-12-21.5"
    assert cov["summary"]["rejectedCount"] == 12
    ind_ids = {i["id"] for i in cov["indicators"]}
    expected_v5 = {
        "v5_d1_dual_horizon",
        "v5_d2_grid_starts_momentum",
        "v5_d3_equipment_bullwhip",
        "v5_d4_depreciation_vintage",
        "v5_m1_deflation_waterfall",
        "v5_m2_role_flips",
        "v5_m3_fixed_pool",
        "v5_m4_vc_funding_tide",
        "v5_s1_scarcity_transfer",
        "v5_s2_memory_spread",
        "v5_s3_physical_friction",
        "v5_s4_earnings_falsification",
    }
    assert expected_v5.issubset(ind_ids)
    rej_names = " | ".join(r["name"] for r in cov["rejectedSources"])
    for needle in ("Cleanview", "ERCOT", "20-F", "DRAMeXchange", "PitchBook", "Ramp", "Silicon Data"):
        assert needle in rej_names, f"Missing rejected source containing {needle!r}"

    # Verify Citadel balance blind-spot notes (equity valuation + weekday/weekend Agentic seasonality)
    all_blindspots = " | ".join(
        bs for ind in cov["indicators"] for bs in (ind.get("blindSpots") or [])
    )
    assert "不反映市场估值是否已提前消化风险" in all_blindspots
    assert "工作日 vs 周末" in all_blindspots


def _collect_keys_and_strings(node: Any, keys: set[str], strings: list[str]) -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            keys.add(str(k))
            _collect_keys_and_strings(v, keys, strings)
    elif isinstance(node, list):
        for item in node:
            _collect_keys_and_strings(item, keys, strings)
    elif isinstance(node, str):
        strings.append(node)


def test_full_v5_market_bundle_zero_nan_and_anti_equity_compliance_scan(live_inputs):
    """Hard compliance gate: zero NaN/Infinity AND zero stockPrice/peRatio/targetPrice/buyRating keys."""
    m1 = build_token_deflation_waterfall(
        live_inputs["cost_index"], live_inputs["ledger"], live_inputs["ref_idx"]
    )
    c3_mom = build_implied_spend_momentum(live_inputs["cost_index"], live_inputs["ledger"])
    drv = classify_deflation_driver(
        "TOKEN_DEFLATION_SQUEEZE", m1, live_inputs["line_c"]["c3SpendBarbell"].get("volume4wVsPrior4wPct")
    )
    m2 = build_b5_role_flips(epoch_dc_raw=live_inputs["epoch_dc"], as_of_date="2026-12-21")
    m3 = compute_fixed_pool_metrics(26.14, 3.77, cost_mode="owned")
    m3_ag = compute_fixed_pool_metrics(26.14, 3.77, cost_mode="owned", preset="agentic_24x7")
    m4 = build_c4d_vc_funding_tide(line_c_spend_barbell=live_inputs["line_c"]["c3SpendBarbell"])
    s2 = build_s2_memory_spread_audit(live_inputs["sec_sc"], credit_financing_raw=live_inputs["credit"])
    s3 = build_s3_physical_friction(live_inputs["epoch_dc"], live_inputs["credit"])
    s1 = build_s1_scarcity_transfer_matrix(
        live_inputs["sec_sc"],
        live_inputs["tw_sc"],
        live_inputs["line_a"],
        live_inputs["line_b"],
        live_inputs["line_c"],
        live_inputs["capex"],
        s2,
    )
    s4 = build_s4_earnings_falsification_scorecard(
        live_inputs["line_a"],
        live_inputs["line_b"],
        live_inputs["sec_sc"],
        live_inputs["capex"],
        m2,
        as_of_date="2026-12-20",
    )

    bundle = {
        "m1": m1,
        "c3Momentum": c3_mom,
        "driver": drv,
        "m2": m2,
        "m3": m3,
        "m3Agentic": m3_ag,
        "m3Spec": fixed_pool_spec(),
        "m4": m4,
        "s1": s1,
        "s2": s2,
        "s3": s3,
        "s4": s4,
    }
    # 1. Strict JSON allow_nan=False
    serialized = json.dumps(bundle, ensure_ascii=False, allow_nan=False)
    assert "NaN" not in serialized and "Infinity" not in serialized

    # 2. Anti-equity-key compliance scan
    keys: set[str] = set()
    strings: list[str] = []
    _collect_keys_and_strings(bundle, keys, strings)
    offending_keys = keys & FORBIDDEN_EQUITY_KEYS
    assert offending_keys == set(), f"Forbidden equity/valuation keys emitted: {offending_keys}"

    lower_keys = {k.lower() for k in keys}
    for banned in ("stockprice", "peratio", "targetprice", "buyrating", "sellrating", "marketcap"):
        assert banned not in lower_keys, f"Case-insensitive forbidden key found: {banned}"
