"""v5 Track B (Market/Efficiency Attribution: M1–M4) & Track C (Scarcity Transfer: S1–S4).

Deterministic, zero-LLM, zero-NaN financial analytics builders matching Schema v5:
- M1: ``build_token_deflation_waterfall`` + ``classify_deflation_driver``
      Chained week-over-week exact Bennet additive decomposition splitting
      closed pure list cuts, open-weight host churn, surviving mix shift, and
      generational turnover (residual < 1e-9), plus isolated proxy caching bridge
      and Ornn OTPI realized-to-list wedge.
- M2: ``build_b5_role_flips``
      Curated hyperscaler / frontier pool / sovereign AI role-flip ledger joined
      read-only with Epoch data-center topOwners share (``sumForbidden: True``).
- M3: ``compute_fixed_pool_metrics`` + ``fixed_pool_spec``
      24h diurnal peak-trough fixed-pool owned GM (8h@80% + 16h@15% -> u_eff=36.67%)
      vs R&D-reclassified GM (alpha=80%) and COGS/R&D accounting illusion gap (pp).
      Strictly applies to ``owned`` hardware — never elastic on-demand rental.
- M4: ``build_c4d_vc_funding_tide``
      Isolated non-revenue primary VC funding tide (PitchBook-NVCA quarterly summaries).
- S1: ``build_s1_scarcity_transfer_matrix``
      Five fundamental input-output scarcity rent transfer pairs (P1..P5) powered
      by real SEC/Taiwan/Epoch/Line B/Line C data (strictly zero stock prices/PE/ratings).
- S2: ``build_s2_memory_spread_audit``
      SEC Micron (MU) GAAP GM/DIO hard anchors + optional FRED PPI proxy +
      curated manual memory spot-vs-contract snapshots.
- S3: ``build_s3_physical_friction``
      Auto Epoch 101-campus pipeline & power construction summary + curated
      grid/regulatory friction events (``sumForbidden: True``).
- S4: ``build_s4_earnings_falsification_scorecard``
      Eight deterministic quarterly falsification criteria (Q1..Q8) with graceful
      ``pending`` degradation when upstream inputs are absent and Q5 wired to M2.
"""

from __future__ import annotations

import json
import math
import re
import statistics
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import yaml

from engine.canonical_metrics import (
    _ledger_price_asof,
    _resolve_bare_pricing_slug,
    parse_iso_day,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OPEN_WEIGHT_REGISTRY_PATH = ROOT / "data" / "open_weight_registry.yml"
DEFAULT_MANUAL_EVENTS_PATH = ROOT / "data" / "manual_official_events.yml"
DEFAULT_SNAPSHOT_DIR = ROOT / "tracker_snapshots" / "market_facts"

VALID_ENTITY_GROUPS = frozenset({"four_horsemen", "frontier_pool", "sovereign_ai"})
VALID_ROLE_STATES = frozenset({"buyer", "efficiency_pivot", "reallocator_seller", "sovereign_backstop"})
VALID_FLIP_SEVERITIES = frozenset({"neutral", "watch", "structural"})
VALID_DIRECTION_IMPACTS = frozenset({"tightening", "neutral", "loosening"})
VALID_V5_DISCLOSURE_TIERS = frozenset(
    {"SEC_10Q_10K", "EARNINGS_RELEASE", "OFFICIAL_IR_BLOG", "REGULATORY_FILING", "VERIFIED_TIER1_PRESS"}
)
VALID_MEMORY_SPREAD_DIRECTIONS = frozenset(
    {"spot_below_contract_widening", "contract_premium_extreme", "aligned", "spot_leading_up"}
)
VALID_FRICTION_TYPES = frozenset(
    {
        "grid_interconnection_delay",
        "grid_queue_milestone",
        "moratorium_zoning",
        "community_noise_water",
        "power_ppa_cancellation",
    }
)
VALID_FRICTION_STATUSES = frozenset({"active_delay", "resolved", "cancelled"})

# Explicit product-boundary forbidden equity/valuation keys (never emitted anywhere)
FORBIDDEN_EQUITY_KEYS = frozenset(
    {
        "stockPrice",
        "stock_price",
        "sharePrice",
        "share_price",
        "peRatio",
        "pe_ratio",
        "targetPrice",
        "target_price",
        "buyRating",
        "buy_rating",
        "sellRating",
        "sell_rating",
        "priceTarget",
        "marketCap",
        "market_cap",
        "analystRating",
    }
)

# Fixed-pool diurnal & Agentic 24x7 peak-flattening presets (M3)
FIXED_POOL_PRESETS: dict[str, dict[str, Any]] = {
    "diurnal_8h16h": {
        "labelZh": "日内潮汐 8h/16h（人类办公流）",
        "labelEn": "Diurnal 8h/16h (Human Workday Traffic)",
        "peakHours": 8.0,
        "peakUtil": 0.80,
        "offpeakUtil": 0.15,
    },
    "agentic_24x7": {
        "labelZh": "Agentic 24×7 削峰填谷（夜间异步代理）",
        "labelEn": "Agentic 24x7 Peak-Flattening (Async Night Agents)",
        "peakHours": 8.0,
        "peakUtil": 0.80,
        "offpeakUtil": 0.50,
    },
}

# Canonical normalization map for joining role-flip entities to Epoch topOwners
_OWNER_NORMALIZATION = {
    "alphabet": "google",
    "google": "google",
    "meta": "meta",
    "amazon": "amazon",
    "aws": "amazon",
    "microsoft": "microsoft",
    "xai": "xai",
    "x.ai": "xai",
}

# Known proprietary closed-API vendor prefixes (used only if live ledger, snapshots & registry all miss)
_CLOSED_VENDOR_PREFIXES = frozenset({"anthropic", "openai", "google", "x-ai", "cohere", "perplexity"})


def _finite(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        f = float(value)
        return f if math.isfinite(f) else None
    try:
        f = float(value)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _round_finite(value: Any, digits: int = 2) -> float | None:
    f = _finite(value)
    if f is None:
        return None
    return round(f, digits)


def _median_finite(values: list[float | None]) -> float | None:
    clean = [v for v in (_finite(x) for x in values) if v is not None]
    if not clean:
        return None
    return float(statistics.median(clean))


def _require_http_url(url: Any, ctx: str) -> str:
    s = str(url or "").strip()
    if not s.startswith(("http://", "https://")):
        raise ValueError(f"{ctx}: missing or invalid http(s) source_url={s!r}")
    return s


def _require_non_empty(value: Any, field: str, ctx: str) -> str:
    s = str(value or "").strip()
    if not s:
        raise ValueError(f"{ctx}: missing required non-empty field {field!r}")
    return s


# ══════════════════════════════════════════════════════════════════════════════
# Open-Weight Registry & 3-Tier Classifier (M1 support)
# ══════════════════════════════════════════════════════════════════════════════


def load_open_weight_registry(path: Path | None = None) -> dict[str, Any]:
    """Load static fallback open-weight registry YAML."""
    target = path or DEFAULT_OPEN_WEIGHT_REGISTRY_PATH
    if not target.is_file():
        return {"version": None, "prefix_rules": [], "slugs": {}}
    raw = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    return {
        "version": raw.get("version"),
        "prefix_rules": list(raw.get("prefix_rules") or []),
        "slugs": dict(raw.get("slugs") or {}),
    }


def _load_snapshot_open_weight_cache(snapshot_dir: Path | None) -> dict[str, dict[str, Any]]:
    """Harvest is_open_weight / hugging_face_id from recent local raw OpenRouter snapshots.

    Used only as an intermediate fallback when ``openrouter_price_ledger.json`` has not
    yet been refreshed after the backfill script upgrade.
    """
    if snapshot_dir is None or not snapshot_dir.is_dir():
        return {}
    snaps = sorted(snapshot_dir.glob("*openrouter-models*.json"))
    if not snaps:
        return {}
    cache: dict[str, dict[str, Any]] = {}
    # Scan up to the 6 most recent snapshots (covers latest is_open_weight + recent HF IDs)
    for snap in snaps[-6:]:
        try:
            payload = json.loads(snap.read_text(encoding="utf-8"))
        except Exception:
            continue
        data_list = payload.get("data")
        if not isinstance(data_list, list):
            continue
        for m in data_list:
            if not isinstance(m, dict) or not m.get("id"):
                continue
            mid = str(m["id"])
            cs = str(m.get("canonical_slug") or "").strip()
            ow = m.get("is_open_weight") if isinstance(m.get("is_open_weight"), bool) else None
            hf_raw = m.get("hugging_face_id")
            hf = str(hf_raw).strip() if isinstance(hf_raw, str) and hf_raw.strip() else None
            if ow is None and hf is None:
                continue
            for key in (mid, cs):
                if not key:
                    continue
                rec = cache.setdefault(key, {"isOpenWeight": None, "huggingFaceId": None})
                if ow is not None:
                    rec["isOpenWeight"] = ow
                if hf:
                    rec["huggingFaceId"] = hf
    return cache


def classify_model_open_weight(
    rank_slug: str,
    bare_slug: str | None,
    ledger_raw: dict[str, Any],
    registry: dict[str, Any] | None = None,
    snapshot_cache: dict[str, dict[str, Any]] | None = None,
) -> tuple[str, bool]:
    """Classify an OpenRouter slug as ('open_weight' | 'closed' | 'stealth_unknown', classified_flag).

    3-tier deterministic fallback:
    1. Live ledger ``isOpenWeight`` boolean (currentModels -> models).
    2. Live ledger non-empty ``huggingFaceId`` -> ``open_weight``.
    3. Local raw OpenRouter snapshot cache (if ledger hasn't been refreshed yet).
    4. Curated static ``data/open_weight_registry.yml`` (exact slug -> bare slug -> prefix rules).
    """
    cur_models = ledger_raw.get("currentModels") or {}
    ledger_models = ledger_raw.get("models") or {}
    base_rank = rank_slug.split(":", 1)[0]
    candidates = [c for c in (rank_slug, bare_slug, base_rank) if c]

    # Tier 1 & 2: Ledger persisted isOpenWeight & huggingFaceId
    for cand in candidates:
        for store in (cur_models, ledger_models):
            rec = store.get(cand)
            if not isinstance(rec, dict):
                continue
            if isinstance(rec.get("isOpenWeight"), bool):
                return ("open_weight" if rec["isOpenWeight"] else "closed"), True
            hf = rec.get("huggingFaceId")
            if isinstance(hf, str) and hf.strip():
                return "open_weight", True

    # Intermediate fallback: recent local snapshots (for pre-refresh ledger parity)
    if snapshot_cache:
        for cand in candidates:
            srec = snapshot_cache.get(cand)
            if not srec:
                continue
            if isinstance(srec.get("isOpenWeight"), bool):
                return ("open_weight" if srec["isOpenWeight"] else "closed"), True
            if srec.get("huggingFaceId"):
                return "open_weight", True

    # Tier 3: Curated static registry (exact/bare -> prefix rules)
    reg = registry or {}
    slug_map = reg.get("slugs") or {}
    for cand in candidates:
        if cand in slug_map:
            entry = slug_map[cand] or {}
            ow = entry.get("is_open_weight")
            if ow is True:
                return "open_weight", True
            if ow is False:
                return "closed", True
            return "stealth_unknown", True

    for rule in reg.get("prefix_rules") or []:
        pref = str(rule.get("prefix") or "")
        if pref and any(c.startswith(pref) for c in candidates):
            ow = rule.get("is_open_weight")
            if ow is True:
                return "open_weight", True
            if ow is False:
                return "closed", True
            return "stealth_unknown", True

    # Safe vendor fallback (only if nothing above matched)
    vendor = base_rank.split("/", 1)[0].lower()
    if vendor in ("stealth", "openrouter"):
        return "stealth_unknown", False
    if vendor in _CLOSED_VENDOR_PREFIXES:
        return "closed", False
    return "open_weight", False


# ══════════════════════════════════════════════════════════════════════════════
# M1 · Token Deflation Waterfall (Chained Weekly Exact Bennet) + Caching Bridge
# ══════════════════════════════════════════════════════════════════════════════


def _compute_bennet_window(
    week_records: list[dict[str, Any]],
    *,
    weight_mode: str = "volume",
    closed_only: bool = False,
) -> dict[str, Any]:
    """Compute exact zero-residual chained week-over-week Bennet additive decomposition.

    Supports:
    - ``weight_mode="volume"``: token-volume weights $s_i = V_i / \\sum V_j$
    - ``weight_mode="expenditure"``: spend weights $s_i = V_i P_i / \\sum V_j P_j$,
      producing $\\bar{P}_{\\text{spend}} = \\sum s_i P_i$ (zero-price `:free` naturally gets $s_i=0$)
    - ``closed_only=True``: restricts basket to ``weightClass == "closed"`` models
    """
    # Build normalized per-week baskets for the requested weighting & subset
    baskets: list[dict[str, Any]] = []
    for w in week_records:
        raw_models = w.get("models") or {}
        selected: dict[str, dict[str, Any]] = {}
        for slug, m in raw_models.items():
            if closed_only and m.get("weightClass") != "closed":
                continue
            toks = float(m.get("tokens") or 0.0)
            p = float(m.get("price4to1") or 0.0)
            w_raw = (toks * p) if weight_mode == "expenditure" else toks
            if w_raw <= 0.0 and weight_mode == "expenditure":
                continue
            if toks <= 0.0:
                continue
            selected[slug] = {
                "weightRaw": w_raw,
                "tokens": toks,
                "price4to1": p,
                "weightClass": m.get("weightClass", "open_weight"),
                "isFree": bool(m.get("isFree")),
                "classified": bool(m.get("classified")),
            }

        total_w = sum(item["weightRaw"] for item in selected.values())
        if total_w <= 0.0:
            continue

        blended = 0.0
        free_w = 0.0
        ow_w = 0.0
        classified_toks = 0.0
        named_toks = 0.0
        norm_models: dict[str, dict[str, Any]] = {}
        for slug, item in selected.items():
            s = item["weightRaw"] / total_w
            blended += s * item["price4to1"]
            if item["isFree"]:
                free_w += item["weightRaw"]
            if item["weightClass"] == "open_weight":
                ow_w += item["weightRaw"]
            named_toks += item["tokens"]
            if item["classified"]:
                classified_toks += item["tokens"]
            norm_models[slug] = {
                "share": s,
                "price4to1": item["price4to1"],
                "weightClass": item["weightClass"],
            }

        baskets.append(
            {
                "date": w["date"],
                "blendedPrice4to1": blended,
                "freeSharePct": free_w / total_w * 100.0,
                "openWeightSharePct": ow_w / total_w * 100.0,
                "classifiedWeightTokens": classified_toks,
                "namedPricedTokens": named_toks,
                "othersTruncation": bool(w.get("othersTruncation")),
                "models": norm_models,
            }
        )

    if not baskets:
        return {
            "weightMode": weight_mode,
            "closedOnly": closed_only,
            "startDate": None,
            "endDate": None,
            "weeksCount": 0,
            "startBlendedUsdPer1m": None,
            "endBlendedUsdPer1m": None,
            "totalDeltaUsd": None,
            "totalDeltaPct": None,
            "residualError": 0.0,
            "truncationWeeksCount": 0,
            "freeSharePpChange": None,
            "openWeightSharePpChange": None,
            "openWeightCoveragePct": 0.0,
            "closedPurePrice": None,
            "openWeightHostChurn": None,
            "mixAndTurnover": None,
            "steps": [],
        }

    first = baskets[0]
    last = baskets[-1]
    p_start = float(first["blendedPrice4to1"])
    p_end = float(last["blendedPrice4to1"])
    total_delta = p_end - p_start

    closed_price = 0.0
    open_price = 0.0
    surv_mix = 0.0
    gen_turn = 0.0

    for idx in range(1, len(baskets)):
        prev = baskets[idx - 1]
        cur = baskets[idx]
        p_bar = 0.5 * (cur["blendedPrice4to1"] + prev["blendedPrice4to1"])

        prev_m = prev["models"]
        cur_m = cur["models"]
        prev_keys = set(prev_m.keys())
        cur_keys = set(cur_m.keys())

        overlap = cur_keys & prev_keys
        entries = cur_keys - prev_keys
        exits = prev_keys - cur_keys

        for slug in overlap:
            s_cur = cur_m[slug]["share"]
            s_prev = prev_m[slug]["share"]
            p_cur = cur_m[slug]["price4to1"]
            p_prev = prev_m[slug]["price4to1"]
            s_bar = 0.5 * (s_cur + s_prev)
            p_item_bar = 0.5 * (p_cur + p_prev)

            dp = s_bar * (p_cur - p_prev)
            cat = cur_m[slug]["weightClass"]
            if cat == "closed":
                closed_price += dp
            else:
                open_price += dp

            surv_mix += (p_item_bar - p_bar) * (s_cur - s_prev)

        for slug in entries:
            s_cur = cur_m[slug]["share"]
            p_cur = cur_m[slug]["price4to1"]
            gen_turn += s_cur * (p_cur - p_bar)

        for slug in exits:
            s_prev = prev_m[slug]["share"]
            p_prev = prev_m[slug]["price4to1"]
            gen_turn -= s_prev * (p_prev - p_bar)

    reconstructed = closed_price + open_price + surv_mix + gen_turn
    residual = abs(reconstructed - total_delta)

    trunc_cnt = sum(1 for w in baskets if w.get("othersTruncation"))
    free_pp_chg = round(last["freeSharePct"] - first["freeSharePct"], 2)

    all_classified_toks = sum(w["classifiedWeightTokens"] for w in baskets)
    all_named_toks = sum(w["namedPricedTokens"] for w in baskets)
    ow_cov_pct = round(all_classified_toks / all_named_toks * 100.0, 1) if all_named_toks > 0 else 0.0
    ow_pp_chg = (
        round(last["openWeightSharePct"] - first["openWeightSharePct"], 2)
        if ow_cov_pct >= 80.0
        else None
    )

    total_delta_pct = round(total_delta / p_start * 100.0, 1) if p_start > 1e-12 else None
    allow_share = p_start > 1e-12 and abs(total_delta) / p_start >= 0.03 and abs(total_delta) > 1e-12

    def _share(val: float) -> float | None:
        if not allow_share:
            return None
        return round(val / total_delta * 100.0, 1)

    steps = [
        {
            "id": "closed_list_cut",
            "label": "闭源同款目录调价",
            "labelEn": "Closed pure list cuts",
            "deltaUsd": round(closed_price, 4),
            "shareOfDropPct": _share(closed_price),
            "tier": "full",
        },
        {
            "id": "open_host_churn",
            "label": "开源同款托管竞价",
            "labelEn": "Open-weight host churn",
            "deltaUsd": round(open_price, 4),
            "shareOfDropPct": _share(open_price),
            "tier": "full",
        },
        {
            "id": "surviving_mix",
            "label": "存续模型份额迁移",
            "labelEn": "Surviving mix shift",
            "deltaUsd": round(surv_mix, 4),
            "shareOfDropPct": _share(surv_mix),
            "tier": "full",
        },
        {
            "id": "gen_turnover",
            "label": "新一代低价模型换代",
            "labelEn": "Generational turnover",
            "deltaUsd": round(gen_turn, 4),
            "shareOfDropPct": _share(gen_turn),
            "tier": "full",
        },
    ]

    return {
        "weightMode": weight_mode,
        "closedOnly": closed_only,
        "startDate": first["date"],
        "endDate": last["date"],
        "weeksCount": len(baskets),
        "startBlendedUsdPer1m": round(p_start, 4),
        "endBlendedUsdPer1m": round(p_end, 4),
        "totalDeltaUsd": round(total_delta, 4),
        "totalDeltaPct": total_delta_pct,
        "residualError": float(residual),
        "truncationWeeksCount": trunc_cnt,
        "freeSharePpChange": free_pp_chg,
        "openWeightSharePpChange": ow_pp_chg,
        "openWeightCoveragePct": ow_cov_pct,
        "closedPurePrice": round(closed_price, 4),
        "openWeightHostChurn": round(open_price, 4),
        "mixAndTurnover": round(surv_mix + gen_turn, 4),
        "steps": steps,
    }


def _build_caching_bridge(latest_week: dict[str, Any] | None) -> dict[str, Any]:
    """Build isolated parametric caching bridge on the latest week (strictly marked proxy)."""
    if not latest_week or not latest_week.get("models"):
        return {
            "evidenceTier": "proxy",
            "asOfWeek": None,
            "cachePriceMappedPct": 0.0,
            "caveat": "OpenRouter 公开 API 不披露真实缓存命中率；以下为基于账本实测缓存读价的参量敏感度桥。",
            "caveatEn": "OpenRouter public API does not disclose realized cache-hit rates; parametric bridge below uses ledger cache-read pricing.",
            "scenarios": [],
        }

    models = latest_week["models"]
    mapped_share = sum(m["share"] for m in models.values() if m["hasMappedCachePrice"])
    cache_mapped_pct = round(mapped_share * 100.0, 1)

    scenarios: list[dict[str, Any]] = []
    for sid, io_label, w_in, hit_pct in (
        ("4to1_c75", "4:1", 0.80, 75),
        ("15to1_c75", "15:1", 15.0 / 16.0, 75),
    ):
        h = hit_pct / 100.0
        list_usd = 0.0
        eff_usd = 0.0
        for m in models.values():
            s = m["share"]
            p_in = m["pIn"]
            p_out = m["pOut"]
            # Conservative fallback: missing cache_read => 0% cache discount (p_cr = p_in)
            p_cr = m["pCacheRead"] if m["hasMappedCachePrice"] else p_in
            list_usd += s * (w_in * p_in + (1.0 - w_in) * p_out)
            eff_usd += s * (w_in * ((1.0 - h) * p_in + h * p_cr) + (1.0 - w_in) * p_out)
        delta_pct = round((eff_usd / list_usd - 1.0) * 100.0, 1) if list_usd > 1e-12 else 0.0
        scenarios.append(
            {
                "id": sid,
                "ioRatio": io_label,
                "cacheHitPct": hit_pct,
                "listUsd": round(list_usd, 4),
                "effUsd": round(eff_usd, 4),
                "deltaPct": delta_pct,
                "evidenceTier": "proxy",
            }
        )

    return {
        "evidenceTier": "proxy",
        "asOfWeek": latest_week["date"],
        "cachePriceMappedPct": cache_mapped_pct,
        "caveat": "OpenRouter 公开 API 不披露真实缓存命中率；以下为基于账本实测缓存读价的参量敏感度桥。",
        "caveatEn": "OpenRouter public API does not disclose realized cache-hit rates; parametric bridge below uses ledger cache-read pricing.",
        "scenarios": scenarios,
    }


def _build_realized_wedge_ornn(
    reference_indices_raw: dict[str, Any] | None,
    ledger_raw: dict[str, Any],
    week_records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build Ornn OTPI realized-to-list implied discount wedge (strictly marked partial)."""
    otpi_rows = ((reference_indices_raw or {}).get("datasets") or {}).get("ornnOtpi") or []
    if not otpi_rows:
        return {"evidenceTier": "partial", "asOfDate": None, "labs": []}

    latest_by_lab: dict[str, tuple[str, float]] = {}
    for row in otpi_rows:
        lab = str(row.get("series") or "").lower().strip()
        d = str(row.get("date") or "")[:10]
        val = _finite(row.get("indexValue"))
        if not lab or not d or val is None or val <= 0:
            continue
        prev = latest_by_lab.get(lab)
        if prev is None or d >= prev[0]:
            latest_by_lab[lab] = (d, val)

    # Identify each lab's flagship 4:1 listed price from recent 12W Top-9 paid models first,
    # falling back to active non-variant flagship in ledger currentModels.
    recent_lab_prices: dict[str, list[tuple[float, str]]] = {}
    for wk in week_records[-12:]:
        for slug, m in wk["models"].items():
            if m["isFree"] or m["price4to1"] <= 0:
                continue
            vendor = slug.split("/", 1)[0].lower()
            recent_lab_prices.setdefault(vendor, []).append((m["price4to1"], slug))

    cur_models = ledger_raw.get("currentModels") or {}
    labs_out: list[dict[str, Any]] = []
    as_of_dates: list[str] = []

    for lab in ("anthropic", "openai", "google", "deepseek"):
        if lab not in latest_by_lab:
            continue
        d_str, otpi_usd = latest_by_lab[lab]
        as_of_dates.append(d_str)

        flagship_4to1: float | None = None
        flagship_slug: str | None = None

        cands = recent_lab_prices.get(lab) or []
        if cands:
            # Highest-priced recent Top-9 paid model for this lab (e.g., claude-opus-5.5 $7.20)
            best_p, best_s = max(cands, key=lambda x: x[0])
            flagship_4to1, flagship_slug = best_p, best_s
        else:
            # Fallback to active non-variant, non-pro-extreme flagship in currentModels
            active_cands: list[tuple[float, str]] = []
            for mid, info in cur_models.items():
                if not str(mid).startswith(f"{lab}/") or ":" in str(mid):
                    continue
                pi = _finite(info.get("inputUsdPer1m"))
                po = _finite(info.get("outputUsdPer1m"))
                if pi is not None and po is not None and po > 0:
                    active_cands.append((0.80 * pi + 0.20 * po, str(mid)))
            if active_cands:
                active_cands.sort(reverse=True)
                best_p, best_s = active_cands[0]
                flagship_4to1, flagship_slug = best_p, best_s

        implied_disc = (
            round((otpi_usd / flagship_4to1 - 1.0) * 100.0, 1)
            if flagship_4to1 is not None and flagship_4to1 > 1e-12
            else None
        )
        labs_out.append(
            {
                "lab": lab,
                "otpiUsd": round(otpi_usd, 4),
                "flagshipSlug": flagship_slug,
                "flagship4to1ListUsd": round(flagship_4to1, 4) if flagship_4to1 is not None else None,
                "impliedDiscountPct": implied_disc,
            }
        )

    return {
        "evidenceTier": "partial",
        "asOfDate": max(as_of_dates) if as_of_dates else None,
        "note": "含缓存命中、小模型组合与企业承诺折扣三重混合因素，作为实成交低于目录价的独立佐证。",
        "labs": labs_out,
    }


def build_token_deflation_waterfall(
    cost_index_raw: dict[str, Any],
    ledger_raw: dict[str, Any],
    reference_indices_raw: dict[str, Any] | None = None,
    registry_path: Path | None = None,
    snapshot_dir: Path | None = None,
) -> dict[str, Any]:
    """M1: Build chained weekly exact Bennet additive deflation waterfall + caching bridge + Ornn wedge."""
    aliases = ledger_raw.get("aliases") or {}
    cur_models = ledger_raw.get("currentModels") or {}
    ledger_models = ledger_raw.get("models") or {}

    registry = load_open_weight_registry(registry_path)
    # Only scan local snapshots if ledger models haven't been backfilled with isOpenWeight yet
    has_ledger_ow = any(isinstance(rec.get("isOpenWeight"), bool) for rec in ledger_models.values())
    snap_cache = {} if has_ledger_ow else _load_snapshot_open_weight_cache(
        DEFAULT_SNAPSHOT_DIR if snapshot_dir is None else snapshot_dir
    )

    weeks_raw = sorted((cost_index_raw.get("weeks") or []), key=lambda w: str(w.get("date") or ""))
    week_records: list[dict[str, Any]] = []
    prev_others_share: float | None = None

    for w in weeks_raw:
        w_date = str(w.get("date") or "")[:10]
        w_day = parse_iso_day(w_date)
        if not w_day:
            continue
        week_end = (w_day + timedelta(days=6)).isoformat()
        total_tok = _finite(w.get("total_tokens")) or 0.0

        priced_items: dict[str, dict[str, Any]] = {}
        named_tok_all = 0.0
        priced_tok_sum = 0.0
        gt5_tok = 0.0

        for mr in w.get("model_rows") or []:
            rank_slug = str(mr.get("model") or "").strip()
            toks = _finite(mr.get("tokens")) or 0.0
            if not rank_slug or rank_slug == "Others" or toks <= 0:
                continue
            named_tok_all += toks
            is_free = rank_slug.endswith(":free")
            bare = _resolve_bare_pricing_slug(rank_slug, aliases, cur_models, ledger_models)
            rec = ledger_models.get(bare) if bare else None
            cm = cur_models.get(bare) if bare else None

            if is_free:
                p_in = 0.0
                p_out = 0.0
                p_cache = 0.0
                has_mapped_cache = True
            else:
                p_in, p_out, p_cache = _ledger_price_asof(rec, week_end)
                if p_in is None:
                    p_in = _finite(mr.get("input_usd_per_1m"))
                if p_out is None:
                    p_out = _finite(mr.get("output_usd_per_1m"))
                if p_cache is None and cm is not None:
                    c_val = _finite(cm.get("inputCacheReadUsdPer1m"))
                    # Only use currentModels cache price for weeks on/after 2026-12-01 (100% live era)
                    if c_val is not None and w_date >= "2026-12-01":
                        p_cache = c_val
                has_mapped_cache = p_cache is not None and p_in is not None

            if p_in is None or p_out is None:
                continue

            weight_class, classified = classify_model_open_weight(
                rank_slug, bare, ledger_raw, registry, snap_cache
            )
            p_4to1 = 0.80 * p_in + 0.20 * p_out
            if p_out > 5.0:
                gt5_tok += toks

            priced_tok_sum += toks
            priced_items[rank_slug] = {
                "tokens": toks,
                "bareSlug": bare,
                "isFree": is_free,
                "weightClass": weight_class,
                "classified": classified,
                "pIn": p_in,
                "pOut": p_out,
                "pCacheRead": p_cache if has_mapped_cache else p_in,
                "hasMappedCachePrice": has_mapped_cache,
                "price4to1": p_4to1,
            }

        if priced_tok_sum <= 0:
            continue

        blended_4to1 = 0.0
        free_tok = 0.0
        ow_tok = 0.0
        classified_tok = 0.0
        for item in priced_items.values():
            share = item["tokens"] / priced_tok_sum
            item["share"] = share
            blended_4to1 += share * item["price4to1"]
            if item["isFree"]:
                free_tok += item["tokens"]
            if item["weightClass"] == "open_weight":
                ow_tok += item["tokens"]
            if item["classified"]:
                classified_tok += item["tokens"]

        others_tok = max(0.0, total_tok - named_tok_all)
        others_share = (others_tok / total_tok * 100.0) if total_tok > 0 else 0.0
        gt5_share = (gt5_tok / named_tok_all * 100.0) if named_tok_all > 0 else 0.0
        jump_trunc = prev_others_share is not None and abs(others_share - prev_others_share) > 15.0
        others_trunc = (
            (gt5_share == 0.0 and others_share >= 20.0)
            or ("2026-07-20" <= w_date <= "2026-09-28")
            or jump_trunc
        )
        prev_others_share = others_share

        week_records.append(
            {
                "date": w_date,
                "weekEnd": week_end,
                "blendedPrice4to1": blended_4to1,
                "freeSharePct": free_tok / priced_tok_sum * 100.0,
                "openWeightSharePct": ow_tok / priced_tok_sum * 100.0,
                "classifiedWeightTokens": classified_tok,
                "namedPricedTokens": priced_tok_sum,
                "othersSharePct": round(others_share, 2),
                "othersTruncation": others_trunc,
                "models": priced_items,
            }
        )

    # 52W window = trailing up to 52 weeks; 90D window = ~13-14 weeks; 8W window = trailing 8 complete weeks
    win_52w_rows = week_records[-52:] if len(week_records) > 52 else week_records
    win_8w_rows = week_records[-8:] if len(week_records) >= 8 else week_records
    win_90d_rows: list[dict[str, Any]] = []
    if week_records:
        end_d = parse_iso_day(week_records[-1]["date"])
        if end_d:
            cutoff_90 = (end_d - timedelta(days=91)).isoformat()
            win_90d_rows = [w for w in week_records if w["date"] >= cutoff_90]
            if len(win_90d_rows) < 2 and len(week_records) >= 2:
                win_90d_rows = week_records[-min(13, len(week_records)) :]

    vol_52w = _compute_bennet_window(win_52w_rows, weight_mode="volume", closed_only=False)
    vol_90d = _compute_bennet_window(win_90d_rows, weight_mode="volume", closed_only=False)
    vol_8w = _compute_bennet_window(win_8w_rows, weight_mode="volume", closed_only=False)

    exp_52w = _compute_bennet_window(win_52w_rows, weight_mode="expenditure", closed_only=False)
    exp_8w = _compute_bennet_window(win_8w_rows, weight_mode="expenditure", closed_only=False)

    closed_vol_52w = _compute_bennet_window(win_52w_rows, weight_mode="volume", closed_only=True)
    closed_vol_8w = _compute_bennet_window(win_8w_rows, weight_mode="volume", closed_only=True)
    closed_exp_52w = _compute_bennet_window(win_52w_rows, weight_mode="expenditure", closed_only=True)
    closed_exp_8w = _compute_bennet_window(win_8w_rows, weight_mode="expenditure", closed_only=True)

    return {
        "method": "chained_weekly_exact_bennet_additive",
        "evidenceTier": "full_listed_plus_proxy_cache",
        "defaultWindow": "52W",
        "windows": {
            "52W": vol_52w,
            "90D": vol_90d,
            "8W": vol_8w,
        },
        "volumeWeighted": {
            "52w": vol_52w,
            "8w": vol_8w,
        },
        "expenditureWeighted": {
            "52w": exp_52w,
            "8w": exp_8w,
            "formulaNote": "支出加权均价 P_spend = sum(s_i * P_i), 其中 s_i = (V_i * P_i) / sum(V_j * P_j)；消除低价/免费刷榜对付费前沿定价的稀释。",
        },
        "closedSourceOnly": {
            "52w": closed_vol_52w,
            "8w": closed_vol_8w,
            "expenditureWeighted52w": closed_exp_52w,
            "expenditureWeighted8w": closed_exp_8w,
        },
        "cachingBridgeLatest": _build_caching_bridge(week_records[-1] if week_records else None),
        "realizedWedgeOrnn": _build_realized_wedge_ornn(reference_indices_raw, ledger_raw, week_records),
    }


def build_implied_spend_momentum(
    cost_index_raw: dict[str, Any] | None = None,
    ledger_raw: dict[str, Any] | None = None,
    line_c_spend_barbell: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """C3: Compute OpenRouter weekly implied spend (Volume x Price) 4W & 12W momentum with exact Vol/Price split.

    Uses exact zero-residual Bennet/Shapley additive decomposition:
    ``Delta S / S_0 = P_bar * (V_1 - V_0) / S_0 + V_bar * (P_1 - P_0) / S_0``
    so ``volumeContributionPp + priceContributionPp == change4wPct`` exactly.
    """
    weekly_points: list[dict[str, Any]] = []

    if cost_index_raw and ledger_raw:
        aliases = ledger_raw.get("aliases") or {}
        cur_models = ledger_raw.get("currentModels") or {}
        ledger_models = ledger_raw.get("models") or {}
        for w in sorted((cost_index_raw.get("weeks") or []), key=lambda x: str(x.get("date") or "")):
            w_date = str(w.get("date") or "")[:10]
            w_day = parse_iso_day(w_date)
            if not w_day:
                continue
            week_end = (w_day + timedelta(days=6)).isoformat()
            named_tok = 0.0
            spend_4to1_usd_m = 0.0
            for mr in w.get("model_rows") or []:
                slug = str(mr.get("model") or "").strip()
                toks = _finite(mr.get("tokens")) or 0.0
                if not slug or slug == "Others" or toks <= 0:
                    continue
                if slug.endswith(":free"):
                    p_in = p_out = 0.0
                else:
                    bare = _resolve_bare_pricing_slug(slug, aliases, cur_models, ledger_models)
                    rec = ledger_models.get(bare) if bare else None
                    p_in, p_out, _ = _ledger_price_asof(rec, week_end)
                    if p_in is None:
                        p_in = _finite(mr.get("input_usd_per_1m"))
                    if p_out is None:
                        p_out = _finite(mr.get("output_usd_per_1m"))
                if p_in is None or p_out is None:
                    continue
                named_tok += toks
                spend_4to1_usd_m += toks * (0.80 * p_in + 0.20 * p_out) / 1e12
            if named_tok > 0:
                toks_t = named_tok / 1e12
                weekly_points.append(
                    {
                        "date": w_date,
                        "namedTokensT": round(toks_t, 3),
                        "spend4to1UsdM": round(spend_4to1_usd_m, 2),
                        "blendedPrice4to1UsdPer1m": round(spend_4to1_usd_m / toks_t, 4),
                        "_v": toks_t,
                        "_s": spend_4to1_usd_m,
                    }
                )
    elif line_c_spend_barbell:
        for w in line_c_spend_barbell.get("weeklySpendCorridor") or []:
            toks_t = _finite(w.get("namedTokensT"))
            spend_m = _finite(w.get("ceiling4to1UsdM"))
            if toks_t is not None and toks_t > 0 and spend_m is not None:
                weekly_points.append(
                    {
                        "date": str(w.get("date") or "")[:10],
                        "namedTokensT": round(toks_t, 3),
                        "spend4to1UsdM": round(spend_m, 2),
                        "blendedPrice4to1UsdPer1m": round(spend_m / toks_t, 4),
                        "_v": toks_t,
                        "_s": spend_m,
                    }
                )

    def _block_decomp(cur_slice: list[dict[str, Any]], prev_slice: list[dict[str, Any]]) -> dict[str, Any]:
        s1 = sum(p["_s"] for p in cur_slice)
        s0 = sum(p["_s"] for p in prev_slice)
        v1 = sum(p["_v"] for p in cur_slice)
        v0 = sum(p["_v"] for p in prev_slice)
        if s0 <= 1e-12 or v0 <= 1e-12 or v1 <= 1e-12:
            return {
                "changePct": None,
                "volumeContributionPp": None,
                "priceContributionPp": None,
                "curSpendUsdM": round(s1, 2),
                "prevSpendUsdM": round(s0, 2),
            }
        p1 = s1 / v1
        p0 = s0 / v0
        p_bar = 0.5 * (p1 + p0)
        v_bar = 0.5 * (v1 + v0)
        chg_pct = (s1 - s0) / s0 * 100.0
        vol_pp = (p_bar * (v1 - v0)) / s0 * 100.0
        price_pp = (v_bar * (p1 - p0)) / s0 * 100.0
        return {
            "changePct": round(chg_pct, 1),
            "volumeContributionPp": round(vol_pp, 1),
            "priceContributionPp": round(price_pp, 1),
            "residualPp": float(abs((vol_pp + price_pp) - chg_pct)),
            "curSpendUsdM": round(s1, 2),
            "prevSpendUsdM": round(s0, 2),
            "curBlendedPriceUsdPer1m": round(p1, 4),
            "prevBlendedPriceUsdPer1m": round(p0, 4),
        }

    d4 = _block_decomp(weekly_points[-4:], weekly_points[-8:-4]) if len(weekly_points) >= 8 else {}
    trunc_weeks = {
        str(w)[:10] for w in ((line_c_spend_barbell or {}).get("othersTruncationWeeks") or [])
    }
    w12_slice = weekly_points[-24:] if len(weekly_points) >= 24 else []
    w12_overlap_weeks = sorted(p["date"] for p in w12_slice if p["date"] in trunc_weeks)
    w12_suppressed = bool(w12_overlap_weeks)
    if len(weekly_points) >= 24 and not w12_suppressed:
        d12 = _block_decomp(weekly_points[-12:], weekly_points[-24:-12])
    else:
        d12 = {}

    clean_series = [
        {k: v for k, v in p.items() if not k.startswith("_")}
        for p in weekly_points[-16:]
    ]

    return {
        "evidenceTier": "proxy",
        "asOfWeek": weekly_points[-1]["date"] if weekly_points else None,
        "latest4wSpendUsdM": d4.get("curSpendUsdM"),
        "prior4wSpendUsdM": d4.get("prevSpendUsdM"),
        "change4wPct": d4.get("changePct"),
        "change12wPct": None if w12_suppressed else d12.get("changePct"),
        "change12wSuppressed": w12_suppressed,
        "change12wSuppressedReason": "others_truncation_overlap" if w12_suppressed else None,
        "volumeContributionPp": d4.get("volumeContributionPp"),
        "priceContributionPp": d4.get("priceContributionPp"),
        "decompositionResidualPp": d4.get("residualPp", 0.0),
        "window12w": {
            "suppressed": w12_suppressed,
            "overlapTruncationWeeks": w12_overlap_weeks,
            "cur12wSpendUsdM": None if w12_suppressed else d12.get("curSpendUsdM"),
            "prev12wSpendUsdM": None if w12_suppressed else d12.get("prevSpendUsdM"),
            "volumeContributionPp": None if w12_suppressed else d12.get("volumeContributionPp"),
            "priceContributionPp": None if w12_suppressed else d12.get("priceContributionPp"),
        },
        "caveat": "OpenRouter 公开 API 代理，不等同于 Ramp 企业全口径",
        "caveatEn": "OpenRouter public API router proxy (4:1 listed Volume x Price); NOT equivalent to Ramp full enterprise corporate AI spend.",
        "series16w": clean_series,
    }


def classify_deflation_driver(
    line_c_state: str,
    waterfall: dict[str, Any] | None,
    volume_4w_pct: float | None = None,
    window: str = "52W",
) -> dict[str, Any]:
    """M1 helper for Line C stance: separate efficiency/mix deflation, frontier rebound, and list price-war bleeding."""
    if line_c_state != "TOKEN_DEFLATION_SQUEEZE" or not waterfall:
        return {
            "deflationDriver": "NOT_APPLICABLE",
            "driverCode": "not_applicable",
            "stateZhOverride": None,
            "stateEnOverride": None,
            "deflationDriverSummary": None,
            "deflationDriverSummaryEn": None,
        }

    win = (waterfall.get("windows") or {}).get(window) or (waterfall.get("windows") or {}).get("52W") or {}
    total_delta = _finite(win.get("totalDeltaUsd"))
    total_pct = _finite(win.get("totalDeltaPct"))
    closed_pure = _finite(win.get("closedPurePrice"))
    mix_turn = _finite(win.get("mixAndTurnover"))

    if total_delta is None or total_pct is None or total_pct > -5.0 or abs(total_delta) <= 1e-12:
        return {
            "deflationDriver": "NOT_APPLICABLE",
            "driverCode": "not_applicable",
            "stateZhOverride": None,
            "stateEnOverride": None,
            "deflationDriverSummary": None,
            "deflationDriverSummaryEn": None,
        }

    # Share of drop explained by closed list cuts vs structural mix + generational turnover
    closed_cut_share = (abs(closed_pure) / abs(total_delta)) if (closed_pure is not None and closed_pure < 0) else 0.0
    struct_share = (abs(mix_turn) / abs(total_delta)) if (mix_turn is not None and mix_turn < 0) else 0.0
    vol_ok = volume_4w_pct is None or (_finite(volume_4w_pct) is not None and float(volume_4w_pct) >= 0.0)

    closed_pct_disp = round(closed_cut_share * 100.0, 1)
    struct_pct_disp = round(struct_share * 100.0, 1)
    drop_abs_pct = round(abs(total_pct), 1)

    # Citadel balance check: if 52W volume-weighted declines while 8W expenditure-weighted rebounds >= +15%,
    # flag anti-commoditization frontier rebound rather than uniform deflation!
    exp_8w = (waterfall.get("expenditureWeighted") or {}).get("8w") or {}
    exp_8w_pct = _finite(exp_8w.get("totalDeltaPct"))

    if closed_cut_share < 0.15 and struct_share >= 0.65 and vol_ok:
        if exp_8w_pct is not None and exp_8w_pct >= 15.0:
            return {
                "deflationDriver": "EFFICIENCY_DEFLATION_FRONTIER_REBOUND",
                "driverCode": "efficiency_deflation_frontier_rebound",
                "stateZhOverride": "效率通缩·前沿反商品化分化",
                "stateEnOverride": "Efficiency Deflation · Frontier Rebound",
                "expenditure8wDeltaPct": round(exp_8w_pct, 1),
                "deflationDriverSummary": (
                    f"近{window}量加权挂牌均价跌 {drop_abs_pct:.1f}%（闭源官降仅占 {closed_pct_disp:.1f}%、结构换代占 {struct_pct_disp:.1f}%），"
                    f"但近8周支出加权均价反弹 {exp_8w_pct:+.1f}%，呈现效率通缩与前沿付费反商品化分化。"
                ),
                "deflationDriverSummaryEn": (
                    f"{window} volume-weighted avg fell {drop_abs_pct:.1f}% (closed cuts only {closed_pct_disp:.1f}%, "
                    f"mix/turnover {struct_pct_disp:.1f}%), while 8W expenditure-weighted avg rebounded {exp_8w_pct:+.1f}% "
                    "(efficiency deflation with frontier anti-commoditization split)."
                ),
            }
        return {
            "deflationDriver": "EFFICIENCY_MIX_DEFLATION",
            "driverCode": "efficiency_deflation_mix_shift",
            "stateZhOverride": "效率通缩·结构替代",
            "stateEnOverride": "Efficiency Deflation · Mix Shift",
            "expenditure8wDeltaPct": round(exp_8w_pct, 1) if exp_8w_pct is not None else None,
            "deflationDriverSummary": (
                f"近{window}挂牌均价跌 {drop_abs_pct:.1f}%，其中闭源同款目录官降仅占 {closed_pct_disp:.1f}%，"
                f"结构迁移与低价换代占 {struct_pct_disp:.1f}%，属效率通缩而非恶性目录价格战。"
            ),
            "deflationDriverSummaryEn": (
                f"{window} listed avg fell {drop_abs_pct:.1f}%: closed-model pure list cuts explain only "
                f"{closed_pct_disp:.1f}%, while mix shift & generational turnover explain {struct_pct_disp:.1f}%."
            ),
        }

    return {
        "deflationDriver": "LIST_PRICE_WAR_SQUEEZE",
        "driverCode": "price_war_bleeding",
        "stateZhOverride": "价格战失血·偏向硬件",
        "stateEnOverride": "Token Deflation · Hardware-Favored",
        "expenditure8wDeltaPct": round(exp_8w_pct, 1) if exp_8w_pct is not None else None,
        "deflationDriverSummary": (
            f"近{window}挂牌均价跌 {drop_abs_pct:.1f}%，闭源同款官降占比达 {closed_pct_disp:.1f}%（结构迁移 {struct_pct_disp:.1f}%），"
            "呈现显性目录价格战挤压特征。"
        ),
        "deflationDriverSummaryEn": (
            f"{window} listed avg fell {drop_abs_pct:.1f}% with closed pure list cuts at {closed_pct_disp:.1f}% "
            f"(mix/turnover {struct_pct_disp:.1f}%), signaling list price-war pressure."
        ),
    }


# ══════════════════════════════════════════════════════════════════════════════
# M3 · Diurnal Fixed-Pool Cost & COGS/R&D Accounting Illusion (Owned Only)
# ══════════════════════════════════════════════════════════════════════════════


def _single_preset_spec(
    peak_hours: float,
    peak_util: float,
    offpeak_util: float,
    rd_absorb_alpha: float,
    label_zh: str | None = None,
    label_en: str | None = None,
) -> dict[str, Any]:
    offpeak_hours = 24.0 - peak_hours
    u_eff = (peak_hours * peak_util + offpeak_hours * offpeak_util) / 24.0
    f_idle = (offpeak_hours * (1.0 - offpeak_util)) / 24.0
    out: dict[str, Any] = {
        "peakHours": int(peak_hours) if float(peak_hours).is_integer() else round(float(peak_hours), 2),
        "offpeakHours": int(offpeak_hours) if float(offpeak_hours).is_integer() else round(float(offpeak_hours), 2),
        "peakUtil": round(float(peak_util), 4),
        "offpeakUtil": round(float(offpeak_util), 4),
        "effective24hUtil": round(u_eff, 4),
        "offpeakIdleFraction": round(f_idle, 4),
        "defaultRdAbsorbAlpha": round(float(rd_absorb_alpha), 4),
    }
    if label_zh:
        out["labelZh"] = label_zh
    if label_en:
        out["labelEn"] = label_en
    return out


def fixed_pool_spec(
    peak_hours: float = 8.0,
    peak_util: float = 0.80,
    offpeak_util: float = 0.15,
    rd_absorb_alpha: float = 0.80,
) -> dict[str, Any]:
    """Return canonical fixed-pool specification block (including diurnal & agentic_24x7 presets)."""
    base = _single_preset_spec(peak_hours, peak_util, offpeak_util, rd_absorb_alpha)
    base["defaultPreset"] = "diurnal_8h16h"
    base["presets"] = {
        key: _single_preset_spec(
            cfg["peakHours"],
            cfg["peakUtil"],
            cfg["offpeakUtil"],
            rd_absorb_alpha,
            label_zh=cfg["labelZh"],
            label_en=cfg["labelEn"],
        )
        for key, cfg in FIXED_POOL_PRESETS.items()
    }
    return base


def compute_fixed_pool_metrics(
    rev100_usd_hr: float | None,
    owned_cost_usd_hr: float | None,
    *,
    cost_mode: str = "owned",
    preset: str | None = None,
    peak_hours: float = 8.0,
    peak_util: float = 0.80,
    offpeak_util: float = 0.15,
    rd_absorb_alpha: float = 0.80,
) -> dict[str, Any] | None:
    """M3: Compute 24h peak-trough fixed-pool GM vs R&D-reclassified GM (strictly owned hardware).

    Supports ``preset="diurnal_8h16h"`` (8h@80%+16h@15% -> u_eff=36.67%) and
    ``preset="agentic_24x7"`` (8h@80%+16h@50% -> u_eff=60.0%). When no explicit preset is
    passed, computes default diurnal metrics AND attaches an ``agentic_24x7`` comparison
    sub-block quantifying how 24x7 autonomous agents close the COGS-vs-R&D idle gap.
    Elastic on-demand ``rental`` hardware returns ``None``.
    """
    if cost_mode != "owned":
        return None
    rev100 = _finite(rev100_usd_hr)
    cost_hr = _finite(owned_cost_usd_hr)
    if rev100 is None or cost_hr is None or rev100 <= 0 or cost_hr <= 0:
        return None
    if preset is not None:
        if preset not in FIXED_POOL_PRESETS:
            raise ValueError(f"Unknown fixed-pool preset={preset!r}; expected one of {sorted(FIXED_POOL_PRESETS)}")
        cfg = FIXED_POOL_PRESETS[preset]
        peak_hours = cfg["peakHours"]
        peak_util = cfg["peakUtil"]
        offpeak_util = cfg["offpeakUtil"]

    if not (0.0 <= peak_hours <= 24.0 and 0.0 <= peak_util <= 1.0 and 0.0 <= offpeak_util <= 1.0):
        raise ValueError("Invalid peak/offpeak fixed-pool parameters")
    if not (0.0 <= rd_absorb_alpha <= 1.0):
        raise ValueError("rd_absorb_alpha must be in [0.0, 1.0]")

    def _calc(ph: float, pu: float, ou: float, alpha: float) -> dict[str, Any] | None:
        oh = 24.0 - ph
        u_eff = (ph * pu + oh * ou) / 24.0
        f_idle = (oh * (1.0 - ou)) / 24.0
        if u_eff <= 0:
            return None
        denom = u_eff * rev100
        gm_fixed = (1.0 - cost_hr / denom) * 100.0
        gm_reclass = (1.0 - (cost_hr * (1.0 - alpha * f_idle)) / denom) * 100.0
        gap_pp = 0.0 if alpha == 0.0 else (gm_reclass - gm_fixed)
        return {
            "fixedPoolFullGmPct": round(gm_fixed, 1),
            "fixedPoolRdReclassGmPct": round(gm_reclass, 1),
            "cogsRdIllusionGapPp": round(gap_pp, 1),
            "effective24hUtil": round(u_eff, 4),
            "offpeakIdleFraction": round(f_idle, 4),
            "rdAbsorbAlpha": round(alpha, 4),
        }

    primary = _calc(peak_hours, peak_util, offpeak_util, rd_absorb_alpha)
    if primary is None:
        return None

    # Attach agentic_24x7 peak-flattening benchmark alongside default diurnal result
    if preset is None:
        ag_cfg = FIXED_POOL_PRESETS["agentic_24x7"]
        ag_res = _calc(ag_cfg["peakHours"], ag_cfg["peakUtil"], ag_cfg["offpeakUtil"], rd_absorb_alpha)
        if ag_res is not None:
            ag_res["preset"] = "agentic_24x7"
            ag_res["idleGapClosedPp"] = round(
                primary["cogsRdIllusionGapPp"] - ag_res["cogsRdIllusionGapPp"], 1
            )
            primary["agentic_24x7"] = ag_res
    else:
        primary["preset"] = preset

    return primary


# ══════════════════════════════════════════════════════════════════════════════
# Curated v5 YAML Strict Validator (M2 / M4 / S2 / S3)
# ══════════════════════════════════════════════════════════════════════════════


def load_and_validate_v5_curated_blocks(events_path: Path | None = None) -> dict[str, Any]:
    """Load and strictly validate the 4 v5 curated blocks in ``data/manual_official_events.yml``.

    Raises ``ValueError`` on missing/invalid ``source_url``, empty ``source_excerpt``,
    empty ``falsification_trigger``, or out-of-enum governance fields.
    """
    target = events_path or DEFAULT_MANUAL_EVENTS_PATH
    if not target.is_file():
        return {
            "sumForbidden": True,
            "computeRoleFlips": [],
            "vcFundingTide": [],
            "memorySpotContractSnapshots": [],
            "physicalFrictionEvents": [],
        }

    raw = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"{target}: YAML root must be a mapping")

    # 1. compute_role_flips (M2)
    raw_flips = raw.get("compute_role_flips") or []
    if not isinstance(raw_flips, list):
        raise ValueError(f"{target}: 'compute_role_flips' must be a list")
    flips: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_flips):
        ctx = f"{target}: compute_role_flips[{idx}]"
        if not isinstance(item, dict):
            raise ValueError(f"{ctx} must be a mapping")
        flip_id = _require_non_empty(item.get("flip_id"), "flip_id", ctx)
        entity = _require_non_empty(item.get("entity"), "entity", ctx)
        group = _require_non_empty(item.get("entity_group"), "entity_group", ctx)
        if group not in VALID_ENTITY_GROUPS:
            raise ValueError(f"{ctx}: invalid entity_group={group!r}")
        role_state = _require_non_empty(item.get("role_state"), "role_state", ctx)
        if role_state not in VALID_ROLE_STATES:
            raise ValueError(f"{ctx}: invalid role_state={role_state!r}")
        prev_state = item.get("previous_role_state")
        if prev_state is not None:
            prev_state = str(prev_state).strip()
            if prev_state not in VALID_ROLE_STATES:
                raise ValueError(f"{ctx}: invalid previous_role_state={prev_state!r}")
        sev = _require_non_empty(item.get("flip_severity"), "flip_severity", ctx)
        if sev not in VALID_FLIP_SEVERITIES:
            raise ValueError(f"{ctx}: invalid flip_severity={sev!r}")
        impact = _require_non_empty(item.get("direction_impact"), "direction_impact", ctx)
        if impact not in VALID_DIRECTION_IMPACTS:
            raise ValueError(f"{ctx}: invalid direction_impact={impact!r}")
        tier = _require_non_empty(item.get("disclosure_tier"), "disclosure_tier", ctx)
        if tier not in VALID_V5_DISCLOSURE_TIERS:
            raise ValueError(f"{ctx}: invalid disclosure_tier={tier!r}")
        ev_date = _require_non_empty(item.get("event_date"), "event_date", ctx)
        url = _require_http_url(item.get("source_url"), ctx)
        excerpt = _require_non_empty(item.get("source_excerpt"), "source_excerpt", ctx)
        trigger = _require_non_empty(item.get("falsification_trigger"), "falsification_trigger", ctx)
        flips.append(
            {
                "flipId": flip_id,
                "entity": entity,
                "entityGroup": group,
                "ticker": str(item["ticker"]).strip() if item.get("ticker") else None,
                "eventDate": str(ev_date)[:10],
                "roleState": role_state,
                "previousRoleState": prev_state,
                "flipSeverity": sev,
                "directionImpact": impact,
                "capacityScopeNote": str(item.get("capacity_scope_note") or "").strip(),
                "capacityScopeNoteEn": str(item.get("capacity_scope_note_en") or "").strip() or None,
                "affectedGwRef": _round_finite(item.get("affected_gw_ref"), 3),
                "disclosureTier": tier,
                "isMediaVerified": tier == "VERIFIED_TIER1_PRESS",
                "sourceUrl": url,
                "sourceExcerpt": excerpt,
                "falsificationTrigger": trigger,
                "falsificationTriggerEn": str(item.get("falsification_trigger_en") or "").strip() or None,
                "verifiedDate": str(item.get("verified_date") or "").strip()[:10] or None,
            }
        )

    # 2. vc_funding_tide (M4)
    raw_vc = raw.get("vc_funding_tide") or []
    if not isinstance(raw_vc, list):
        raise ValueError(f"{target}: 'vc_funding_tide' must be a list")
    vc_rows: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_vc):
        ctx = f"{target}: vc_funding_tide[{idx}]"
        if not isinstance(item, dict):
            raise ValueError(f"{ctx} must be a mapping")
        quarter = _require_non_empty(item.get("quarter"), "quarter", ctx)
        total_vc = _finite(item.get("total_vc_usd_b"))
        ai_vc = _finite(item.get("ai_vc_usd_b"))
        ai_share = _finite(item.get("ai_share_of_total_vc_pct"))
        if total_vc is None or total_vc <= 0:
            raise ValueError(f"{ctx}: total_vc_usd_b must be positive")
        if ai_vc is None or ai_vc < 0 or ai_vc > total_vc + 1e-6:
            raise ValueError(f"{ctx}: ai_vc_usd_b must be in [0, total_vc_usd_b]")
        if ai_share is None or not (0.0 <= ai_share <= 100.0):
            raise ValueError(f"{ctx}: ai_share_of_total_vc_pct must be in [0, 100]")
        tier = _require_non_empty(item.get("disclosure_tier"), "disclosure_tier", ctx)
        if tier not in VALID_V5_DISCLOSURE_TIERS:
            raise ValueError(f"{ctx}: invalid disclosure_tier={tier!r}")
        url = _require_http_url(item.get("source_url"), ctx)
        excerpt = _require_non_empty(item.get("source_excerpt"), "source_excerpt", ctx)
        trigger = _require_non_empty(item.get("falsification_trigger"), "falsification_trigger", ctx)
        caveat = _require_non_empty(item.get("non_revenue_caveat"), "non_revenue_caveat", ctx)
        vc_rows.append(
            {
                "quarter": quarter,
                "periodBasis": str(item.get("period_basis") or "quarterly").strip(),
                "region": str(item.get("region") or "US").strip(),
                "totalVcUsdB": round(total_vc, 2),
                "aiVcUsdB": round(ai_vc, 2),
                "aiShareOfTotalVcPct": round(ai_share, 1),
                "disclosureTier": tier,
                "sourceUrl": url,
                "sourceExcerpt": excerpt,
                "falsificationTrigger": trigger,
                "nonRevenueCaveat": caveat,
                "verifiedDate": str(item.get("verified_date") or "").strip()[:10] or None,
            }
        )

    # 3. memory_spot_contract_snapshots (S2)
    raw_mem = raw.get("memory_spot_contract_snapshots") or []
    if not isinstance(raw_mem, list):
        raise ValueError(f"{target}: 'memory_spot_contract_snapshots' must be a list")
    mem_rows: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_mem):
        ctx = f"{target}: memory_spot_contract_snapshots[{idx}]"
        if not isinstance(item, dict):
            raise ValueError(f"{ctx} must be a mapping")
        snap_id = _require_non_empty(item.get("snapshot_id"), "snapshot_id", ctx)
        as_of = _require_non_empty(item.get("as_of_date"), "as_of_date", ctx)
        mem_type = _require_non_empty(item.get("memory_type"), "memory_type", ctx)
        spot_note = _require_non_empty(item.get("spot_chg_note"), "spot_chg_note", ctx)
        contract_note = _require_non_empty(item.get("contract_chg_note"), "contract_chg_note", ctx)
        direction = _require_non_empty(item.get("spread_direction"), "spread_direction", ctx)
        if direction not in VALID_MEMORY_SPREAD_DIRECTIONS:
            raise ValueError(f"{ctx}: invalid spread_direction={direction!r}")
        cov_tier = _require_non_empty(item.get("coverage_tier") or "manual", "coverage_tier", ctx)
        if cov_tier != "manual":
            raise ValueError(f"{ctx}: coverage_tier must be 'manual', got {cov_tier!r}")
        tier = _require_non_empty(item.get("disclosure_tier"), "disclosure_tier", ctx)
        if tier not in VALID_V5_DISCLOSURE_TIERS:
            raise ValueError(f"{ctx}: invalid disclosure_tier={tier!r}")
        url = _require_http_url(item.get("source_url"), ctx)
        excerpt = _require_non_empty(item.get("source_excerpt"), "source_excerpt", ctx)
        trigger = _require_non_empty(item.get("falsification_trigger"), "falsification_trigger", ctx)
        mem_rows.append(
            {
                "snapshotId": snap_id,
                "asOfDate": str(as_of)[:10],
                "memoryType": mem_type,
                "spotChgNote": spot_note,
                "spotChgNoteEn": str(item.get("spot_chg_note_en") or "").strip() or None,
                "contractChgNote": contract_note,
                "contractChgNoteEn": str(item.get("contract_chg_note_en") or "").strip() or None,
                "spreadDirection": direction,
                "coverageTier": "manual",
                "disclosureTier": tier,
                "sourceUrl": url,
                "sourceExcerpt": excerpt,
                "falsificationTrigger": trigger,
                "falsificationTriggerEn": str(item.get("falsification_trigger_en") or "").strip() or None,
                "verifiedDate": str(item.get("verified_date") or "").strip()[:10] or None,
            }
        )

    # 4. physical_friction_events (S3)
    raw_phys = raw.get("physical_friction_events") or []
    if not isinstance(raw_phys, list):
        raise ValueError(f"{target}: 'physical_friction_events' must be a list")
    phys_rows: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_phys):
        ctx = f"{target}: physical_friction_events[{idx}]"
        if not isinstance(item, dict):
            raise ValueError(f"{ctx} must be a mapping")
        ev_id = _require_non_empty(item.get("event_id"), "event_id", ctx)
        ev_date = _require_non_empty(item.get("event_date"), "event_date", ctx)
        juris = _require_non_empty(item.get("jurisdiction"), "jurisdiction", ctx)
        ftype = _require_non_empty(item.get("friction_type"), "friction_type", ctx)
        if ftype not in VALID_FRICTION_TYPES:
            raise ValueError(f"{ctx}: invalid friction_type={ftype!r}")
        status = _require_non_empty(item.get("status"), "status", ctx)
        if status not in VALID_FRICTION_STATUSES:
            raise ValueError(f"{ctx}: invalid status={status!r}")
        tier = _require_non_empty(item.get("disclosure_tier"), "disclosure_tier", ctx)
        if tier not in VALID_V5_DISCLOSURE_TIERS:
            raise ValueError(f"{ctx}: invalid disclosure_tier={tier!r}")
        url = _require_http_url(item.get("source_url"), ctx)
        excerpt = _require_non_empty(item.get("source_excerpt"), "source_excerpt", ctx)
        trigger = _require_non_empty(item.get("falsification_trigger"), "falsification_trigger", ctx)
        phys_rows.append(
            {
                "eventId": ev_id,
                "eventDate": str(ev_date)[:10],
                "jurisdiction": juris,
                "frictionType": ftype,
                "status": status,
                "affectedMwRef": _round_finite(item.get("affected_mw_ref"), 1),
                "scopeNote": str(item.get("scope_note") or "").strip(),
                "scopeNoteEn": str(item.get("scope_note_en") or "").strip() or None,
                "disclosureTier": tier,
                "sourceUrl": url,
                "sourceExcerpt": excerpt,
                "falsificationTrigger": trigger,
                "falsificationTriggerEn": str(item.get("falsification_trigger_en") or "").strip() or None,
                "verifiedDate": str(item.get("verified_date") or "").strip()[:10] or None,
            }
        )

    return {
        "sumForbidden": True,
        "computeRoleFlips": flips,
        "vcFundingTide": vc_rows,
        "memorySpotContractSnapshots": mem_rows,
        "physicalFrictionEvents": phys_rows,
    }


# ══════════════════════════════════════════════════════════════════════════════
# M2 · Compute Role-Flip Ledger (Line B · B5b)
# ══════════════════════════════════════════════════════════════════════════════


def build_b5_role_flips(
    curated_flips: list[dict[str, Any]] | None = None,
    epoch_dc_raw: dict[str, Any] | None = None,
    events_path: Path | None = None,
    as_of_date: str | None = None,
) -> dict[str, Any]:
    """M2 (Retired manual block): Returns clean retired/empty payload; SEC guidance & cash-flow metrics govern B5."""
    return {
        "retired": True,
        "evidenceTier": "retired",
        "sumForbidden": True,
        "sumForbiddenNote": "已停用人工维护的角色翻转台账，统一由 SEC 资本开支指引与现金流指标自动跟踪。",
        "sumForbiddenNoteEn": "Manual role-flip ledger retired; hyperscaler posture is tracked automatically via SEC CAPEX guidance and cash-flow filings.",
        "countsByState": {
            "buyer": 0,
            "efficiency_pivot": 0,
            "reallocator_seller": 0,
            "sovereign_backstop": 0,
        },
        "activeReallocatorCount": 0,
        "hasActiveReallocator": False,
        "entities": [],
    }


# ══════════════════════════════════════════════════════════════════════════════
# M4 · VC Funding Tide (Retired manual block)
# ══════════════════════════════════════════════════════════════════════════════


def build_c4d_vc_funding_tide(
    curated_vc: list[dict[str, Any]] | None = None,
    line_c_spend_barbell: dict[str, Any] | None = None,
    events_path: Path | None = None,
) -> dict[str, Any]:
    """M4 (Retired manual block): Returns clean retired/empty payload to maintain 100% automated data hygiene."""
    return {
        "retired": True,
        "evidenceTier": "retired",
        "sumForbidden": True,
        "nonRevenueWarning": "已停用静态人工一级市场 VC 融资表。",
        "nonRevenueWarningEn": "Manual static VC funding table retired.",
        "openrouterAnnualizedMidUsdB": None,
        "quarters": [],
    }


# ══════════════════════════════════════════════════════════════════════════════
# S2 · Memory Spot vs Contract Spread Audit (Line A4)
# ══════════════════════════════════════════════════════════════════════════════


def _sec_company_map(sec_supply_chain_raw: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for comp in (sec_supply_chain_raw or {}).get("companies") or []:
        t = str(comp.get("ticker") or "").upper().strip()
        if t:
            out[t] = comp
    return out


def build_s2_memory_spread_audit(
    sec_supply_chain_raw: dict[str, Any] | None = None,
    curated_snapshots: list[dict[str, Any]] | None = None,
    credit_financing_raw: dict[str, Any] | None = None,
    events_path: Path | None = None,
) -> dict[str, Any]:
    """S2: Combine SEC MU GAAP GM/DIO hard anchors, optional FRED PPI proxy & curated snapshots."""
    if curated_snapshots is None:
        curated_snapshots = load_and_validate_v5_curated_blocks(events_path)["memorySpotContractSnapshots"]

    sec_map = _sec_company_map(sec_supply_chain_raw)
    mu = sec_map.get("MU") or {}
    mu_latest = mu.get("latest") or {}

    # Optional FRED Semiconductor PPI (PCU334413334413) if present in credit_financing_raw
    ppi_rows = ((credit_financing_raw or {}).get("datasets") or {}).get("PCU334413334413") or []
    ppi_latest_month = None
    ppi_yoy = None
    ppi_status = "optional_v5_2"
    if len(ppi_rows) >= 13:
        last_d, last_v = str(ppi_rows[-1][0])[:7], _finite(ppi_rows[-1][1])
        prev_v = _finite(ppi_rows[-13][1])
        if last_v is not None and prev_v is not None and prev_v > 0:
            ppi_latest_month = last_d
            ppi_yoy = round((last_v / prev_v - 1.0) * 100.0, 1)
            ppi_status = "proxy_live"

    snapshots_sorted = sorted(curated_snapshots, key=lambda r: str(r.get("asOfDate") or ""), reverse=True)

    return {
        "evidenceTier": "full_sec_plus_a6_automated",
        "secHardAnchors": {
            "ticker": "MU",
            "periodEnd": mu_latest.get("periodEnd"),
            "calendarQuarter": mu_latest.get("calendarQuarter"),
            "muLatestGmPct": _round_finite(mu_latest.get("gmPct"), 2),
            "muGmQoqBp": _round_finite(mu_latest.get("gmQoqBp"), 0),
            "muDioDays": _round_finite(mu_latest.get("dioDays"), 1),
            "muDioQoqDays": _round_finite(mu_latest.get("dioQoqDays"), 1),
            "muRevYoyPct": _round_finite(mu_latest.get("revYoyPct"), 1),
            "optionalPeers": ["WDC", "STX"],
        },
        "fredPpiProxy": {
            "seriesId": "PCU334413334413",
            "latestMonth": ppi_latest_month,
            "yoyPct": ppi_yoy,
            "status": ppi_status,
        },
        "curatedSpotContractSnapshots": [],
        "retiredManualSnapshotsNote": "已停用手工存储快照，现货与合约价差改由 A6 自动化存储价格台实时驱动。",
    }


def build_a6_memory_price_desk(
    memory_prices_raw: dict[str, Any] | None = None,
    archive_history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """A6: Build 100% automated, strictly objective multi-region Spot vs. Contract memory price desk.

    Zero subjective judgment, zero falsification triggers. Covers Global/Taiwan (TrendForce &
    DRAMeXchange), China (CFM), South Korea (BOK ECOS official USD export price indices),
    and US/Europe (DiskPrices) across HBM, DRAM, NAND, and SSD/HDD/Tape.
    """
    if not isinstance(memory_prices_raw, dict) or not (
        memory_prices_raw.get("bok") or memory_prices_raw.get("trendforce") or memory_prices_raw.get("cfm")
    ):
        return {
            "available": False,
            "asOfDate": None,
            "sourceStatus": {},
            "headlineMetrics": [],
            "charts": {},
            "rows": [],
            "pressLinks": [],
        }

    bok = memory_prices_raw.get("bok") or {}
    bok_ser = bok.get("series") or {}
    tf = memory_prices_raw.get("trendforce") or {}
    cfm = memory_prices_raw.get("cfm") or {}
    dp = memory_prices_raw.get("diskprices") or {}
    dp_loc = dp.get("locales") or {}

    def _signed(v: Any, d: int = 1, sfx: str = "%") -> str:
        n = _finite(v)
        return f"{'+' if n >= 0 else ''}{n:.{d}f}{sfx}" if n is not None else "—"

    def _tone(v: Any) -> str:
        n = _finite(v)
        if n is None or abs(n) < 0.05:
            return "flat"
        return "up" if n > 0 else "down"

    def _find_item(mapping: dict[str, Any], *tokens: str) -> dict[str, Any] | None:
        for k, v in (mapping or {}).items():
            kl = k.lower()
            if all(t.lower() in kl for t in tokens):
                return v
        return None

    rows: list[dict[str, Any]] = []

    def _add_row(
        *,
        region: str,
        product: str,
        spec_zh: str,
        spec_en: str,
        basis_zh: str,
        basis_en: str,
        price_text: str,
        price_text_en: str | None = None,
        change_text: str,
        change_text_en: str | None = None,
        change_tone: str = "flat",
        spread_text_zh: str = "—",
        spread_text_en: str = "—",
        as_of: str = "—",
        source_name: str = "",
        source_name_en: str | None = None,
        source_url: str = "",
    ) -> None:
        reg_map = {
            "global": ("全球/台湾", "Global / TW"),
            "china": ("中国", "China"),
            "korea": ("韩国", "South Korea"),
            "us_eu": ("美国/欧洲", "US / Europe"),
        }
        prod_map = {
            "hbm": "HBM",
            "dram": "DRAM",
            "nand": "NAND",
            "storage": "SSD / HDD",
        }
        rzh, ren = reg_map.get(region, (region, region))
        rows.append(
            {
                "region": region,
                "regionZh": rzh,
                "regionEn": ren,
                "product": product,
                "productLabel": prod_map.get(product, product),
                "specZh": spec_zh,
                "specEn": spec_en,
                "basisZh": basis_zh,
                "basisEn": basis_en,
                "priceText": price_text,
                "priceTextEn": price_text_en or price_text,
                "changeText": change_text,
                "changeTextEn": change_text_en or change_text,
                "changeTone": change_tone,
                "spreadTextZh": spread_text_zh,
                "spreadTextEn": spread_text_en,
                "asOfDate": as_of,
                "sourceName": source_name,
                "sourceNameEn": source_name_en or source_name,
                "sourceUrl": source_url,
            }
        )

    # ── 1. HBM (Brutally honest: contract allocation only, no public spot) ──
    bok_dram = bok_ser.get("dram") or {}
    if bok_dram.get("latestValue") is not None:
        _add_row(
            region="korea",
            product="hbm",
            spec_zh="HBM3e / HBM4（韩国 DRAM 出口实收代理）",
            spec_en="HBM3e / HBM4 (Korea DRAM Export Proxy)",
            basis_zh="仅长协配额（无公开现货）· 美元出口指数",
            basis_en="Contract Allocation Only (No Spot) · USD Export Index",
            price_text=f"{bok_dram['latestValue']:.2f} (2020=100)",
            change_text=f"月 {_signed(bok_dram.get('momPct'), 2)} / 年 {_signed(bok_dram.get('yoyPct'), 1)}",
            change_text_en=f"MoM {_signed(bok_dram.get('momPct'), 2)} / YoY {_signed(bok_dram.get('yoyPct'), 1)}",
            change_tone=_tone(bok_dram.get("momPct")),
            spread_text_zh="无公开现货市场（100% LTA 长协）",
            spread_text_en="No public spot (100% B2B LTA)",
            as_of=str(bok_dram.get("latestMonth") or "—"),
            source_name="BOK ECOS",
            source_url=str(bok_dram.get("sourceUrl") or "https://ecos.bok.or.kr/"),
        )

    # ── 2. Global / Taiwan Benchmark (TrendForce + DRAMeXchange) ──
    dxi = tf.get("dxi") or {}
    if dxi.get("value") is not None:
        dxi_as_of = str(dxi.get("asOfDate") or "")
        if not dxi_as_of or dxi_as_of < "2025-01-01":
            dxi_as_of = str(tf.get("dramSpotDate") or "—")
        _add_row(
            region="global",
            product="dram",
            spec_zh="DXI 现货综合指数",
            spec_en="DXI Spot Composite Index",
            basis_zh="日频现货指数",
            basis_en="Daily Spot Index",
            price_text=f"{dxi['value']:,.2f}",
            change_text=f"{_signed(dxi.get('changePct'), 2)} (日)",
            change_text_en=f"{_signed(dxi.get('changePct'), 2)} (1D)",
            change_tone=_tone(dxi.get("changePct")),
            as_of=dxi_as_of,
            source_name="DRAMeXchange",
            source_url="https://www.dramexchange.com/",
        )

    tf_ds = tf.get("dramDailySpot") or {}
    tf_dc = tf.get("dramMonthlyContract") or {}
    tf_dm = tf.get("dramWeeklyModule") or {}
    tf_gddr = tf.get("dramWeeklyGddr") or {}
    tf_spreads = tf.get("directSpreads") or {}

    ddr5_16 = _find_item(tf_ds, "ddr5", "16gb", "4800")
    if ddr5_16:
        _add_row(
            region="global",
            product="dram",
            spec_zh="DDR5 16Gb (2Gx8) 4800/5600",
            spec_en="DDR5 16Gb (2Gx8) 4800/5600",
            basis_zh="颗粒日现货均值",
            basis_en="Die Daily Spot Avg",
            price_text=f"${ddr5_16['avg']:.3f}",
            change_text=f"{_signed(ddr5_16.get('changePct'), 2)} (日)",
            change_text_en=f"{_signed(ddr5_16.get('changePct'), 2)} (1D)",
            change_tone=_tone(ddr5_16.get("changePct")),
            spread_text_zh=(f"区间 ${ddr5_16['low']:.2f}–${ddr5_16['high']:.2f}" if ddr5_16.get("low") and ddr5_16.get("high") else "—"),
            spread_text_en=(f"Range ${ddr5_16['low']:.2f}–${ddr5_16['high']:.2f}" if ddr5_16.get("low") and ddr5_16.get("high") else "—"),
            as_of=str(tf.get("dramSpotDate") or "—"),
            source_name="TrendForce",
            source_url="https://www.trendforce.com/price/dram/dram_spot",
        )

    ddr5_rdimm = _find_item(tf_dm, "ddr5", "rdimm", "32gb")
    if ddr5_rdimm:
        _add_row(
            region="global",
            product="dram",
            spec_zh="DDR5 RDIMM 32GB 服务器模组",
            spec_en="DDR5 RDIMM 32GB Server Module",
            basis_zh="模组周现货",
            basis_en="Module Weekly Spot",
            price_text=f"${ddr5_rdimm['avg']:,.2f}",
            change_text=f"{_signed(ddr5_rdimm.get('changePct'), 2)} (周)",
            change_text_en=f"{_signed(ddr5_rdimm.get('changePct'), 2)} (1W)",
            change_tone=_tone(ddr5_rdimm.get("changePct")),
            spread_text_zh=(f"区间 ${ddr5_rdimm['low']:,.0f}–${ddr5_rdimm['high']:,.0f}" if ddr5_rdimm.get("low") and ddr5_rdimm.get("high") else "—"),
            spread_text_en=(f"Range ${ddr5_rdimm['low']:,.0f}–${ddr5_rdimm['high']:,.0f}" if ddr5_rdimm.get("low") and ddr5_rdimm.get("high") else "—"),
            as_of=str(tf.get("dramModuleDate") or "—"),
            source_name="TrendForce",
            source_url="https://www.trendforce.com/price/dram/dram_spot",
        )

    for key_sp, lbl_zh, lbl_en in (
        ("ddr4_16gb", "DDR4 16Gb (2Gx8) 3200", "DDR4 16Gb (2Gx8) 3200"),
        ("ddr4_8gb", "DDR4 8Gb (1Gx8) 3200", "DDR4 8Gb (1Gx8) 3200"),
    ):
        sp = tf_spreads.get(key_sp) or {}
        s_row, c_row = sp.get("spot"), sp.get("contract")
        sp_pct = sp.get("spotVsContractPct")
        if s_row and c_row:
            sd = str(tf.get("dramSpotDate") or "")[-5:]
            cd = str(tf.get("dramContractDate") or "")[-5:]
            _add_row(
                region="global",
                product="dram",
                spec_zh=lbl_zh,
                spec_en=lbl_en,
                basis_zh="日现货 vs 月合约（同规格直比）",
                basis_en="Daily Spot vs Monthly Contract",
                price_text=f"现 ${s_row['avg']:.2f} / 合 ${c_row['avg']:.2f}",
                price_text_en=f"Spot ${s_row['avg']:.2f} / Con ${c_row['avg']:.2f}",
                change_text=f"现 {_signed(s_row.get('changePct'), 2)} / 合 {_signed(c_row.get('changePct'), 2)}",
                change_text_en=f"S {_signed(s_row.get('changePct'), 2)} / C {_signed(c_row.get('changePct'), 2)}",
                change_tone=_tone(c_row.get("changePct")),
                spread_text_zh=f"现货较合约 {_signed(sp_pct, 1)}" if sp_pct is not None else "—",
                spread_text_en=f"Spot vs Con {_signed(sp_pct, 1)}" if sp_pct is not None else "—",
                as_of=f"{sd}/{cd}" if (sd and cd) else str(tf.get("dramSpotDate") or "—"),
                source_name="TrendForce",
                source_url="https://www.trendforce.com/price/dram/dram_contract",
            )

    ddr5_sodimm = _find_item(tf_dc, "ddr5", "so-dimm")
    if ddr5_sodimm:
        _add_row(
            region="global",
            product="dram",
            spec_zh="DDR5 8GB SO-DIMM",
            spec_en="DDR5 8GB SO-DIMM",
            basis_zh="月频合约",
            basis_en="Monthly Contract",
            price_text=f"${ddr5_sodimm['avg']:.2f}",
            change_text=f"{_signed(ddr5_sodimm.get('changePct'), 2)} (月)",
            change_text_en=f"{_signed(ddr5_sodimm.get('changePct'), 2)} (1M)",
            change_tone=_tone(ddr5_sodimm.get("changePct")),
            as_of=str(tf.get("dramContractDate") or "—"),
            source_name="TrendForce",
            source_url="https://www.trendforce.com/price/dram/dram_contract",
        )

    gddr6 = _find_item(tf_gddr, "gddr6")
    if gddr6:
        _add_row(
            region="global",
            product="dram",
            spec_zh="GDDR6 8Gb 显存颗粒",
            spec_en="GDDR6 8Gb Graphics DRAM",
            basis_zh="周现货",
            basis_en="Weekly Spot",
            price_text=f"${gddr6['avg']:.3f}",
            change_text=f"{_signed(gddr6.get('changePct'), 2)} (周)",
            change_text_en=f"{_signed(gddr6.get('changePct'), 2)} (1W)",
            change_tone=_tone(gddr6.get("changePct")),
            as_of=str(tf.get("dramModuleDate") or "—"),
            source_name="TrendForce",
            source_url="https://www.trendforce.com/price/dram/dram_spot",
        )

    for wafer_tok, w_zh, w_en in (("512gb tlc", "NAND 512Gb TLC 晶圆", "NAND 512Gb TLC Wafer"), ("256gb tlc", "NAND 256Gb TLC 晶圆", "NAND 256Gb TLC Wafer")):
        w = _find_item(tf.get("flashWaferSpot") or {}, wafer_tok)
        if w:
            _add_row(
                region="global",
                product="nand",
                spec_zh=w_zh,
                spec_en=w_en,
                basis_zh="晶圆周现货",
                basis_en="Wafer Weekly Spot",
                price_text=f"${w['avg']:.3f}",
                change_text=f"{_signed(w.get('changePct'), 2)} (周)",
                change_text_en=f"{_signed(w.get('changePct'), 2)} (1W)",
                change_tone=_tone(w.get("changePct")),
                spread_text_zh=(f"区间 ${w['low']:.2f}–${w['high']:.2f}" if w.get("low") and w.get("high") else "—"),
                spread_text_en=(f"Range ${w['low']:.2f}–${w['high']:.2f}" if w.get("low") and w.get("high") else "—"),
                as_of=str(tf.get("flashWaferDate") or "—"),
                source_name="TrendForce",
                source_url="https://www.trendforce.com/price/flash/flash_spot",
            )

    mlc128 = _find_item(tf.get("flashMlcContract") or {}, "128gb")
    if mlc128:
        _add_row(
            region="global",
            product="nand",
            spec_zh="NAND 128Gb MLC 颗粒",
            spec_en="NAND 128Gb MLC Die",
            basis_zh="月频合约",
            basis_en="Monthly Contract",
            price_text=f"${mlc128['avg']:.3f}",
            change_text=f"{_signed(mlc128.get('changePct'), 2)} (月)",
            change_text_en=f"{_signed(mlc128.get('changePct'), 2)} (1M)",
            change_tone=_tone(mlc128.get("changePct")),
            as_of=str(tf.get("flashMlcDate") or "—"),
            source_name="TrendForce",
            source_url="https://www.trendforce.com/price/flash/flash_contract",
        )

    oem_ssd_1tb = _find_item(tf.get("flashOemSsdContract") or {}, "1tb")
    if oem_ssd_1tb:
        _add_row(
            region="global",
            product="storage",
            spec_zh="PC-Client OEM SSD 1TB (M.2 TLC)",
            spec_en="PC-Client OEM SSD 1TB (M.2 TLC)",
            basis_zh="季度 OEM 合约",
            basis_en="Quarterly OEM Contract",
            price_text=f"${oem_ssd_1tb['avg']:.2f}",
            change_text="季频合约",
            change_text_en="Quarterly",
            change_tone="flat",
            spread_text_zh=(f"区间 ${oem_ssd_1tb['low']:.0f}–${oem_ssd_1tb['high']:.0f}" if oem_ssd_1tb.get("low") and oem_ssd_1tb.get("high") else "—"),
            spread_text_en=(f"Range ${oem_ssd_1tb['low']:.0f}–${oem_ssd_1tb['high']:.0f}" if oem_ssd_1tb.get("low") and oem_ssd_1tb.get("high") else "—"),
            as_of=str(tf.get("flashSsdDate") or "—"),
            source_name="TrendForce",
            source_url="https://www.trendforce.com/price/flash/flash_contract",
        )

    # ── 3. China Market (CFM 闪存市场) ──
    cfm_items = cfm.get("items") or {}
    cfm_dram = cfm.get("dramIndex") or {}
    cfm_nand = cfm.get("nandIndex") or {}
    cfm_date = str(cfm.get("asOfDate") or "—")

    if cfm_dram.get("latest") is not None:
        _add_row(
            region="china",
            product="dram",
            spec_zh="CFM 中国 DRAM 价格指数",
            spec_en="CFM China DRAM Price Index",
            basis_zh="周频综合指数",
            basis_en="Weekly Composite Index",
            price_text=f"{cfm_dram['latest']:,.2f}",
            change_text=f"{_signed(cfm_dram.get('wowPct'), 2)} (周)",
            change_text_en=f"{_signed(cfm_dram.get('wowPct'), 2)} (1W)",
            change_tone=_tone(cfm_dram.get("wowPct")),
            spread_text_zh=f"较31周高点 {_signed(cfm_dram.get('fromPeakPct'), 1)}",
            spread_text_en=f"vs 31W Peak {_signed(cfm_dram.get('fromPeakPct'), 1)}",
            as_of=cfm_date,
            source_name="CFM 闪存市场",
            source_name_en="CFM China",
            source_url="https://en.chinaflashmarket.com/",
        )
    if cfm_nand.get("latest") is not None:
        _add_row(
            region="china",
            product="nand",
            spec_zh="CFM 中国 NAND Flash 价格指数",
            spec_en="CFM China NAND Flash Price Index",
            basis_zh="周频综合指数",
            basis_en="Weekly Composite Index",
            price_text=f"{cfm_nand['latest']:,.2f}",
            change_text=f"{_signed(cfm_nand.get('wowPct'), 2)} (周)",
            change_text_en=f"{_signed(cfm_nand.get('wowPct'), 2)} (1W)",
            change_tone=_tone(cfm_nand.get("wowPct")),
            spread_text_zh=f"较31周高点 {_signed(cfm_nand.get('fromPeakPct'), 1)}",
            spread_text_en=f"vs 31W Peak {_signed(cfm_nand.get('fromPeakPct'), 1)}",
            as_of=cfm_date,
            source_name="CFM 闪存市场",
            source_name_en="CFM China",
            source_url="https://en.chinaflashmarket.com/",
        )

    for tokens, p_cat, szh, sen, bzh, ben in (
        (("ddr5", "rdimm", "64gb"), "dram", "中国服务器 DDR5 RDIMM 64GB", "China Server DDR5 RDIMM 64GB", "月频行业价", "Monthly Server Price"),
        (("ddr5", "rdimm", "32gb"), "dram", "中国服务器 DDR5 RDIMM 32GB", "China Server DDR5 RDIMM 32GB", "月频行业价", "Monthly Server Price"),
        (("ddr4", "rdimm", "64gb"), "dram", "中国服务器 DDR4 RDIMM 64GB", "China Server DDR4 RDIMM 64GB", "月频行业价", "Monthly Server Price"),
        (("ddr5", "16gb", "major"), "dram", "中国 DDR5 16Gb Major 颗粒", "China DDR5 16Gb Major Die", "周现货", "Weekly Spot"),
        (("2tb", "qlc"), "nand", "中国 NAND 2Tb QLC 晶圆", "China NAND 2Tb QLC Wafer", "日现货", "Daily Spot"),
        (("1tb", "tlc"), "nand", "中国 NAND 1Tb TLC 晶圆", "China NAND 1Tb TLC Wafer", "日现货", "Daily Spot"),
        (("512gb", "tlc"), "nand", "中国 NAND 512Gb TLC 晶圆", "China NAND 512Gb TLC Wafer", "日现货", "Daily Spot"),
    ):
        it = _find_item(cfm_items, *tokens)
        if it:
            _add_row(
                region="china",
                product=p_cat,
                spec_zh=szh,
                spec_en=sen,
                basis_zh=bzh,
                basis_en=ben,
                price_text=f"${it['latest']:,.2f}",
                change_text=_signed(it.get("changePct"), 2),
                change_tone=_tone(it.get("changePct")),
                as_of=cfm_date,
                source_name="CFM 闪存市场",
                source_name_en="CFM China",
                source_url="https://en.chinaflashmarket.com/",
            )

    ch_ssd = _find_item(cfm_items, "channel ssd", "1tb", "pcie 4.0") or cfm.get("ssd1tbChannel")
    oem_ssd = _find_item(cfm_items, "oem ssd", "1tb", "pcie 4.0") or cfm.get("ssd1tbOem")
    oem_vs_ch_pct = (
        round((oem_ssd["latest"] / ch_ssd["latest"] - 1.0) * 100.0, 1)
        if (ch_ssd and oem_ssd and ch_ssd.get("latest") and oem_ssd.get("latest"))
        else cfm.get("ssd1tbOemVsChannelPct")
    )
    if ch_ssd and oem_ssd and ch_ssd.get("latest") and oem_ssd.get("latest"):
        _add_row(
            region="china",
            product="storage",
            spec_zh="中国 1TB PCIe 4.0 SSD（渠道 vs 行业 OEM）",
            spec_en="China 1TB PCIe 4.0 SSD (Channel vs OEM)",
            basis_zh="周渠道现货 vs 行业 OEM",
            basis_en="Weekly Channel Spot vs Industry OEM",
            price_text=f"渠道 ${ch_ssd['latest']:.0f} / OEM ${oem_ssd['latest']:.0f}",
            price_text_en=f"Ch ${ch_ssd['latest']:.0f} / OEM ${oem_ssd['latest']:.0f}",
            change_text=f"渠道 {_signed(ch_ssd.get('changePct'), 2)} / OEM {_signed(oem_ssd.get('changePct'), 2)}",
            change_text_en=f"Ch {_signed(ch_ssd.get('changePct'), 2)} / OEM {_signed(oem_ssd.get('changePct'), 2)}",
            change_tone=_tone(oem_ssd.get("changePct")),
            spread_text_zh=f"OEM 较渠道 {_signed(oem_vs_ch_pct, 1)}",
            spread_text_en=f"OEM vs Ch {_signed(oem_vs_ch_pct, 1)}",
            as_of=cfm_date,
            source_name="CFM 闪存市场",
            source_name_en="CFM China",
            source_url="https://en.chinaflashmarket.com/",
        )

    ufs_spot = _find_item(cfm_items, "ufs 2.2", "256gb")
    ufs_con = _find_item(cfm_items, "ufs 4.0", "256gb") or _find_item(cfm_items, "ufs 3.1", "256gb")
    if ufs_spot and ufs_con and ufs_spot.get("latest") and ufs_con.get("latest"):
        ufs_sp = round((ufs_con["latest"] / ufs_spot["latest"] - 1.0) * 100.0, 1)
        _add_row(
            region="china",
            product="nand",
            spec_zh="中国 UFS 256GB（2.2 现货 vs 4.0 合约）",
            spec_en="China UFS 256GB (2.2 Spot vs 4.0 Contract)",
            basis_zh="周现货 vs 合约",
            basis_en="Weekly Spot vs Contract",
            price_text=f"现 ${ufs_spot['latest']:.0f} / 合 ${ufs_con['latest']:.0f}",
            price_text_en=f"Spot ${ufs_spot['latest']:.0f} / Con ${ufs_con['latest']:.0f}",
            change_text=f"现 {_signed(ufs_spot.get('changePct'), 2)} / 合 {_signed(ufs_con.get('changePct'), 2)}",
            change_text_en=f"S {_signed(ufs_spot.get('changePct'), 2)} / C {_signed(ufs_con.get('changePct'), 2)}",
            change_tone="flat",
            spread_text_zh=f"合约较现货 {_signed(ufs_sp, 1)}",
            spread_text_en=f"Con vs Spot {_signed(ufs_sp, 1)}",
            as_of=cfm_date,
            source_name="CFM 闪存市场",
            source_name_en="CFM China",
            source_url="https://en.chinaflashmarket.com/",
        )

    # ── 4. Korea Supply Center (BOK ECOS Flash & SSD; DRAM already added under HBM/DRAM) ──
    for bk, prod, szh, sen in (
        ("flash", "nand", "韩国 Flash Memory 美元出口价格指数", "Korea Flash Memory USD Export Index"),
        ("ssd", "storage", "韩国 SSD 存储单元美元出口价格指数", "Korea SSD Units USD Export Index"),
    ):
        bs = bok_ser.get(bk) or {}
        if bs.get("latestValue") is not None:
            _add_row(
                region="korea",
                product=prod,
                spec_zh=szh,
                spec_en=sen,
                basis_zh="月频官方报关出口指数（2020=100）",
                basis_en="Monthly Official Export Index (2020=100)",
                price_text=f"{bs['latestValue']:.2f}",
                change_text=f"月 {_signed(bs.get('momPct'), 2)} / 年 {_signed(bs.get('yoyPct'), 1)}",
                change_text_en=f"MoM {_signed(bs.get('momPct'), 2)} / YoY {_signed(bs.get('yoyPct'), 1)}",
                change_tone=_tone(bs.get("momPct")),
                as_of=str(bs.get("latestMonth") or "—"),
                source_name="BOK ECOS",
                source_url=str(bs.get("sourceUrl") or "https://ecos.bok.or.kr/"),
            )

    # ── 5. US & Europe Retail/Channel Spot (PricePerGig / DiskPrices) ──
    dp_date = str(dp.get("asOfDate") or "—")
    us_loc = dp_loc.get("us") or {}
    us_cats = us_loc.get("categories") or {}
    us_src_name = str(us_loc.get("sourceName") or "DiskPrices US")
    us_src_url = str(us_loc.get("sourceUrl") or "https://diskprices.com/")
    us_ram_url = str(us_loc.get("ramSourceUrl") or us_src_url)

    def _retail_basis_and_range(c: dict[str, Any]) -> tuple[str, str, str, str]:
        n_val = c.get("n")
        if n_val:
            b_zh, b_en = f"小时频零售现货 (n={n_val})", f"Hourly Retail Spot (n={n_val})"
        else:
            b_zh, b_en = "日频零售中位现货", "Daily Retail Median Spot"
        if c.get("usedMedian") is not None and c.get("min") is not None:
            r_zh = f"二手 {c['usedMedian']:.2f} / 最低 {c['min']:.2f}"
            r_en = f"Used {c['usedMedian']:.2f} / Min {c['min']:.2f}"
        elif c.get("p10") is not None and c.get("min") is not None:
            r_zh = f"P10 {c['p10']:.2f} / 最低 {c['min']:.2f}"
            r_en = f"P10 {c['p10']:.2f} / Min {c['min']:.2f}"
        elif c.get("usedMedian") is not None:
            r_zh = f"二手均价 {c['usedMedian']:.2f}"
            r_en = f"Used {c['usedMedian']:.2f}"
        else:
            r_zh, r_en = "零售渠道中位", "Retail Channel Median"
        return b_zh, b_en, r_zh, r_en

    for ck, prod, szh, sen in (
        ("u2_nvme_ssd_new", "storage", "美国企业级 U.2/U.3 NVMe SSD（全新中位）", "US Enterprise U.2/U.3 NVMe SSD (New Median)"),
        ("nvme_ssd_new", "storage", "美国 M.2 NVMe SSD（全新零售中位）", "US M.2 NVMe SSD (New Retail Median)"),
        ("sata_ssd_new", "storage", "美国 2.5\" SATA SSD（全新零售中位）", "US 2.5\" SATA SSD (New Retail Median)"),
        ("sas_hdd_new", "storage", "美国企业级 SAS HDD（全新中位）", "US Enterprise SAS HDD (New Median)"),
        ("hdd_35_new", "storage", "美国 3.5\" 机械硬盘 HDD（全新中位）", "US 3.5\" HDD (New Median)"),
        ("lto9_tape_new", "storage", "美国 LTO 企业磁带（全新中位）", "US LTO Enterprise Tape (New Median)"),
        ("ddr5_udimm_new", "dram", "美国 DDR5 UDIMM 内存（全新中位）", "US DDR5 UDIMM Memory (New Median)"),
        ("ddr4_udimm_new", "dram", "美国 DDR4 UDIMM 内存（全新中位）", "US DDR4 UDIMM Memory (New Median)"),
    ):
        c = us_cats.get(ck)
        if c:
            b_zh, b_en, r_zh, r_en = _retail_basis_and_range(c)
            _add_row(
                region="us_eu",
                product=prod,
                spec_zh=szh,
                spec_en=sen,
                basis_zh=b_zh,
                basis_en=b_en,
                price_text=f"{c['median']:.2f} {c['unit']}",
                change_text=r_zh,
                change_text_en=r_en,
                change_tone="flat",
                as_of=dp_date,
                source_name=us_src_name,
                source_url=str(c.get("sourceUrl") or (us_ram_url if prod == "dram" else us_src_url)),
            )

    for loc, loc_zh, loc_en, fallback_url in (
        ("uk", "英国", "UK", "https://diskprices.com/?locale=uk"),
        ("de", "德国", "DE", "https://diskprices.com/?locale=de"),
    ):
        loc_obj = dp_loc.get(loc) or {}
        cats = loc_obj.get("categories") or {}
        loc_src_name = str(loc_obj.get("sourceName") or f"DiskPrices {loc.upper()}")
        loc_src_url = str(loc_obj.get("sourceUrl") or fallback_url)
        loc_ram_url = str(loc_obj.get("ramSourceUrl") or loc_src_url)
        nv = cats.get("nvme_ssd_new")
        d5 = cats.get("ddr5_udimm_new")
        if nv:
            b_zh, b_en, r_zh, r_en = _retail_basis_and_range(nv)
            _add_row(
                region="us_eu",
                product="storage",
                spec_zh=f"{loc_zh} M.2 NVMe SSD（全新零售中位）",
                spec_en=f"{loc_en} M.2 NVMe SSD (New Retail Median)",
                basis_zh=b_zh,
                basis_en=b_en,
                price_text=f"{nv['median']:.2f} {nv['unit']}",
                change_text=r_zh,
                change_text_en=r_en,
                change_tone="flat",
                as_of=dp_date,
                source_name=loc_src_name,
                source_url=loc_src_url,
            )
        if d5:
            b_zh, b_en, r_zh, r_en = _retail_basis_and_range(d5)
            _add_row(
                region="us_eu",
                product="dram",
                spec_zh=f"{loc_zh} DDR5 UDIMM 内存（全新中位）",
                spec_en=f"{loc_en} DDR5 UDIMM Memory (New Median)",
                basis_zh=b_zh,
                basis_en=b_en,
                price_text=f"{d5['median']:.2f} {d5['unit']}",
                change_text=r_zh,
                change_text_en=r_en,
                change_tone="flat",
                as_of=dp_date,
                source_name=loc_src_name,
                source_url=str(d5.get("sourceUrl") or loc_ram_url),
            )

    # ── 4 Objective Headline KPIs ──
    ddr4_16_sp = tf_spreads.get("ddr4_16gb") or {}
    nvme_us = us_cats.get("nvme_ssd_new") or {}
    sas_us = us_cats.get("sas_hdd_new") or {}

    headline_metrics = [
        {
            "key": "bok_dram",
            "labelZh": "韩国 DRAM 出口指数（含 HBM 代理）",
            "labelEn": "Korea DRAM Export Index (HBM Proxy)",
            "value": f"{bok_dram['latestValue']:.1f}" if bok_dram.get("latestValue") is not None else "—",
            "subZh": f"同比 {_signed(bok_dram.get('yoyPct'), 1)} · 环比 {_signed(bok_dram.get('momPct'), 2)}（{bok_dram.get('latestMonth') or '—'}）",
            "subEn": f"YoY {_signed(bok_dram.get('yoyPct'), 1)} · MoM {_signed(bok_dram.get('momPct'), 2)} ({bok_dram.get('latestMonth') or '—'})",
            "tone": _tone(bok_dram.get("yoyPct")),
        },
        {
            "key": "ddr4_spread",
            "labelZh": "台湾 DDR4 16Gb 现货 vs 月合约",
            "labelEn": "TW DDR4 16Gb Spot vs Monthly Contract",
            "value": _signed(ddr4_16_sp.get("spotVsContractPct"), 1) if ddr4_16_sp.get("spotVsContractPct") is not None else "—",
            "subZh": (
                f"现货 ${ddr4_16_sp['spot']['avg']:.2f} vs 合约 ${ddr4_16_sp['contract']['avg']:.2f}"
                if ddr4_16_sp.get("spot") and ddr4_16_sp.get("contract")
                else "—"
            ),
            "subEn": (
                f"Spot ${ddr4_16_sp['spot']['avg']:.2f} vs Contract ${ddr4_16_sp['contract']['avg']:.2f}"
                if ddr4_16_sp.get("spot") and ddr4_16_sp.get("contract")
                else "—"
            ),
            "tone": _tone(ddr4_16_sp.get("spotVsContractPct")),
        },
        {
            "key": "china_ssd",
            "labelZh": "中国 1TB SSD 行业 OEM vs 渠道现货",
            "labelEn": "China 1TB SSD OEM vs Channel Spot",
            "value": _signed(oem_vs_ch_pct, 1) if oem_vs_ch_pct is not None else "—",
            "subZh": (
                f"OEM ${oem_ssd['latest']:.0f} vs 渠道 ${ch_ssd['latest']:.0f} · CFM NAND 较峰值 {_signed(cfm_nand.get('fromPeakPct'), 1)}"
                if ch_ssd and oem_ssd
                else "—"
            ),
            "subEn": (
                f"OEM ${oem_ssd['latest']:.0f} vs Channel ${ch_ssd['latest']:.0f} · CFM NAND {_signed(cfm_nand.get('fromPeakPct'), 1)} vs peak"
                if ch_ssd and oem_ssd
                else "—"
            ),
            "tone": "flat",
        },
        {
            "key": "us_channel",
            "labelZh": "美国零售中位：NVMe SSD / 企业 SAS HDD",
            "labelEn": "US Retail Median: NVMe SSD / Enterprise SAS",
            "value": (
                f"${nvme_us['median']:.0f} / ${sas_us['median']:.1f}"
                if nvme_us.get("median") and sas_us.get("median")
                else "—"
            ),
            "subZh": f"单位 $/TB（全新中位 · {dp_date}）",
            "subEn": f"USD / TB (New Median · {dp_date})",
            "tone": "flat",
        },
    ]

    return {
        "available": len(rows) > 0,
        "asOfDate": memory_prices_raw.get("lastDataDate"),
        "fetchedAt": memory_prices_raw.get("fetchedAt"),
        "sourceStatus": memory_prices_raw.get("sourceStatus") or {},
        "headlineMetrics": headline_metrics,
        "charts": {
            "bokKorea": {
                "asOfMonth": bok.get("asOfMonth"),
                "basis": bok.get("basis"),
                "series": bok_ser,
            },
            "cfmChina": {
                "asOfDate": cfm.get("asOfDate"),
                "dramIndex": cfm_dram,
                "nandIndex": cfm_nand,
            },
            "archiveHistory": (archive_history or [])[-180:],
        },
        "rows": rows,
        "pressLinks": tf.get("pressLinks") or [],
    }


# ══════════════════════════════════════════════════════════════════════════════
# S3 · Physical Construction & Grid Interconnection Friction (Line A3)
# ══════════════════════════════════════════════════════════════════════════════


def build_s3_physical_friction(
    epoch_dc_raw: dict[str, Any] | None = None,
    credit_financing_raw: dict[str, Any] | None = None,
    curated_events: list[dict[str, Any]] | None = None,
    power_seq3m3m_pct: float | None = None,
    events_path: Path | None = None,
) -> dict[str, Any]:
    """S3: Combine auto Epoch 101-campus pipeline metrics + curated physical friction ledger."""
    if curated_events is None:
        curated_events = load_and_validate_v5_curated_blocks(events_path)["physicalFrictionEvents"]

    ep_sum = (epoch_dc_raw or {}).get("summary") or {}
    op_gw = _round_finite(ep_sum.get("operationalItPowerGw"), 3)
    pipe_gw = _round_finite(ep_sum.get("pipeline18mAddedItPowerGw"), 3)
    q_delta = _round_finite(ep_sum.get("latestCompletedQuarterDeltaItGw"), 4)
    pipe_ratio = round(pipe_gw / op_gw, 2) if (pipe_gw is not None and op_gw is not None and op_gw > 0) else None

    pwr_seq = _round_finite(power_seq3m3m_pct, 2)
    if pwr_seq is None:
        pwr_rows = ((credit_financing_raw or {}).get("datasets") or {}).get("PRPWRCONS") or []
        if len(pwr_rows) >= 6:
            cur3 = sum(_finite(r[1]) or 0.0 for r in pwr_rows[-3:])
            prev3 = sum(_finite(r[1]) or 0.0 for r in pwr_rows[-6:-3])
            if prev3 > 0:
                pwr_seq = round((cur3 / prev3 - 1.0) * 100.0, 2)

    events_sorted = sorted(curated_events, key=lambda e: str(e.get("eventDate") or ""), reverse=True)
    active_count = sum(1 for e in events_sorted if e.get("status") == "active_delay")

    return {
        "evidenceTier": "partial_plus_manual",
        "sumForbidden": True,
        "sumForbiddenNote": "并网排队含大量重复与投机申报，严禁跨事件直接加总参考装机量。",
        "autoSummary": {
            "operationalItGw": op_gw,
            "pipeline18mAddedItGw": pipe_gw,
            "pipelineToOperationalRatio": pipe_ratio,
            "latestCompletedQuarter": ep_sum.get("latestCompletedQuarter"),
            "latestQuarterDeltaItGw": q_delta,
            "powerConstruction3mSeqPct": pwr_seq,
        },
        "activeDelayCount": active_count,
        "events": events_sorted,
    }


# ══════════════════════════════════════════════════════════════════════════════
# S1 · Five-Pair Input-Output Scarcity Rent Transfer Matrix (Cross-Line)
# ══════════════════════════════════════════════════════════════════════════════


def _tw_link_map(taiwan_supply_raw: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for lk in (taiwan_supply_raw or {}).get("links") or []:
        lid = str(lk.get("id") or "").upper().strip()
        if lid:
            out[lid] = lk
    return out


def _last4_sec_gm(comp: dict[str, Any] | None) -> list[float]:
    if not comp:
        return []
    vals = [_round_finite(q.get("gmPct"), 2) for q in (comp.get("quarters") or [])[-4:]]
    return [v for v in vals if v is not None]


def build_s1_scarcity_transfer_matrix(
    sec_supply_chain_raw: dict[str, Any] | None = None,
    taiwan_supply_raw: dict[str, Any] | None = None,
    line_a: dict[str, Any] | None = None,
    line_b: dict[str, Any] | None = None,
    line_c: dict[str, Any] | None = None,
    capex_raw: dict[str, Any] | None = None,
    memory_audit: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """S1: Build 5 fundamental input-output scarcity transfer pairs (P1..P5), zero stock/PE keys."""
    sec_src = sec_supply_chain_raw or (line_a or {}).get("secSupplyChain")
    tw_src = taiwan_supply_raw or (line_a or {}).get("taiwanSupplyChain")
    sec_map = _sec_company_map(sec_src)
    tw_map = _tw_link_map(tw_src)

    pairs: list[dict[str, Any]] = []

    # ── P1: AI Silicon (NVDA GM%) -> Server ODM (SMCI & TW L4 GM%) ──
    nvda = sec_map.get("NVDA") or {}
    smci = sec_map.get("SMCI") or {}
    nvda_l = nvda.get("latest") or {}
    smci_l = smci.get("latest") or {}
    l4 = tw_map.get("L4") or {}

    nvda_gm = _finite(nvda_l.get("gmPct"))
    nvda_qoq = _finite(nvda_l.get("gmQoqBp"))
    smci_gm = _finite(smci_l.get("gmPct"))
    l4_gm = _finite(l4.get("gmMedianPct"))
    l4_qoq = _finite(l4.get("gmMedianQoqBp"))
    nvda_qs = nvda.get("quarters") or []
    nvda_dio_2up = (
        len(nvda_qs) >= 2
        and (_finite(nvda_qs[-1].get("dioQoqDays")) or 0.0) > 0
        and (_finite(nvda_qs[-2].get("dioQoqDays")) or 0.0) > 0
    )

    if nvda_gm is None or (smci_gm is None and l4_gm is None):
        p1_st, p1_zh, p1_en, p1_tone = "pending", "待补全", "Pending", "neutral"
    elif nvda_qoq is not None and nvda_qoq <= -100 and ((l4_qoq is not None and l4_qoq >= 50) or (_finite(smci_l.get("gmQoqBp")) or 0) >= 50):
        p1_st, p1_zh, p1_en, p1_tone = "transferring_downstream", "溢价向下转移", "Transferring Downstream", "positive"
    elif (nvda_qoq is not None and nvda_qoq <= -100) or nvda_dio_2up:
        p1_st, p1_zh, p1_en, p1_tone = "rent_softening", "溢价钝化", "Rent Softening", "watch"
    elif nvda_gm >= 72.0 and (l4_qoq is None or l4_qoq <= 0):
        p1_st, p1_zh, p1_en, p1_tone = "upstream_taxing", "上游收税", "Upstream Scarcity Tax", "danger"
    else:
        p1_st, p1_zh, p1_en, p1_tone = "balanced_watch", "均衡观察", "Balanced Watch", "watch"

    p1_spread_l4 = round(nvda_gm - l4_gm, 1) if (nvda_gm is not None and l4_gm is not None) else None
    p1_spread_smci = round(nvda_gm - smci_gm, 1) if (nvda_gm is not None and smci_gm is not None) else None
    pairs.append(
        {
            "id": "P1",
            "upstreamLabel": "AI 芯片硅片（英伟达毛利率）",
            "upstreamLabelEn": "AI Silicon (NVDA GAAP GM%)",
            "downstreamLabel": "服务器整机（SMCI 与台系整机厂）",
            "downstreamLabelEn": "Server ODM (SMCI & TW L4)",
            "upstreamReading": f"英伟达 {nvda_gm:.1f}% ({nvda_qoq:+.0f}基点)" if nvda_gm is not None and nvda_qoq is not None else (f"英伟达 {nvda_gm:.1f}%" if nvda_gm is not None else "—"),
            "upstreamReadingEn": f"NVDA {nvda_gm:.1f}% ({nvda_qoq:+.0f}bp)" if nvda_gm is not None and nvda_qoq is not None else (f"NVDA {nvda_gm:.1f}%" if nvda_gm is not None else "—"),
            "downstreamReading": (
                f"SMCI {smci_gm:.1f}% · 台系整机 {l4_gm:.1f}%"
                if smci_gm is not None and l4_gm is not None
                else (f"台系整机 {l4_gm:.1f}%" if l4_gm is not None else "—")
            ),
            "downstreamReadingEn": (
                f"SMCI {smci_gm:.1f}% · L4 ODM {l4_gm:.1f}%"
                if smci_gm is not None and l4_gm is not None
                else (f"L4 ODM {l4_gm:.1f}%" if l4_gm is not None else "—")
            ),
            "spreadReading": (
                f"{p1_spread_smci:.1f}–{p1_spread_l4:.1f} 个百分点"
                if p1_spread_smci is not None and p1_spread_l4 is not None
                else (f"{p1_spread_l4:.1f} 个百分点" if p1_spread_l4 is not None else "—")
            ),
            "spreadReadingEn": (
                f"{p1_spread_smci:.1f}–{p1_spread_l4:.1f} pp"
                if p1_spread_smci is not None and p1_spread_l4 is not None
                else (f"{p1_spread_l4:.1f} pp" if p1_spread_l4 is not None else "—")
            ),
            "status": p1_st,
            "statusLabel": p1_zh,
            "statusLabelEn": p1_en,
            "tone": p1_tone,
            "evidenceBadge": "full",
            "trend4q": _last4_sec_gm(nvda),
            "watchFor": "英伟达毛利率环比降 ≥100 基点且整机厂毛利扩 ≥50 基点，标志硅片溢价向下转移。",
            "watchForEn": "NVDA GM down >=100bp QoQ with ODM GM up >=50bp signals silicon rent shifting downstream.",
            "targetAnchor": "section-a4",
        }
    )

    # ── P2: HBM/Memory (MU GM% + Live Automated A6 Memory Price Desk) -> Rack ODM & Big-4 D&A/Rev ──
    mu = sec_map.get("MU") or {}
    mu_l = mu.get("latest") or {}
    mu_gm = _finite(mu_l.get("gmPct"))
    mu_qoq = _finite(mu_l.get("gmQoqBp"))
    mu_dio = _finite(mu_l.get("dioDays"))
    b45_ttm = ((line_b or {}).get("b4b5Hyperscaler") or {}).get("big4ExOrclTtm") or (
        ((capex_raw or {}).get("ttmSummary") or {}).get("big4ExOracle") or {}
    )
    da_rev = _finite(b45_ttm.get("depreciationToRevenuePct"))

    # Wire directly to live automated A6 Memory Price Desk (Korea DRAM export / TW DDR4 spread / China CFM NAND)
    a6_desk = (line_a or {}).get("a6MemoryPriceDesk") or {}
    a6_headlines = {str(h.get("key") or ""): h for h in (a6_desk.get("headlineMetrics") or []) if isinstance(h, dict)}

    def _parse_pct_from_text(txt: Any) -> float | None:
        if not txt:
            return None
        m = re.search(r"([+-]?\d+(?:\.\d+)?)\s*%", str(txt))
        return float(m.group(1)) if m else None

    ddr4_sp_pct = _parse_pct_from_text((a6_headlines.get("ddr4_spread") or {}).get("value"))
    bok_yoy_pct = None
    bok_sub = (a6_headlines.get("bok_dram") or {}).get("subEn") or (a6_headlines.get("bok_dram") or {}).get("subZh") or ""
    m_bok = re.search(r"(?:YoY|同比)\s*([+-]?\d+(?:\.\d+)?)%", str(bok_sub))
    if m_bok:
        bok_yoy_pct = float(m_bok.group(1))
    cfm_nand_peak_pct = None
    china_sub = (a6_headlines.get("china_ssd") or {}).get("subEn") or (a6_headlines.get("china_ssd") or {}).get("subZh") or ""
    m_nand = re.search(r"NAND[^+-]*([+-]?\d+(?:\.\d+)?)%", str(china_sub))
    if m_nand:
        cfm_nand_peak_pct = float(m_nand.group(1))

    dram_spot_discount = ddr4_sp_pct is not None and ddr4_sp_pct <= -10.0
    nand_pullback = cfm_nand_peak_pct is not None and cfm_nand_peak_pct <= -15.0

    if mu_gm is None:
        p2_st, p2_zh, p2_en, p2_tone = "pending", "待更新", "Pending", "neutral"
    elif mu_qoq is not None and mu_qoq <= -200 and (l4_qoq is not None and l4_qoq >= 50):
        p2_st, p2_zh, p2_en, p2_tone = "relief_materializing", "成本减负兑现", "Cost Relief Materializing", "positive"
    elif (mu_qoq is not None and mu_qoq <= -200) or dram_spot_discount:
        p2_st, p2_zh, p2_en, p2_tone = "pre_fade_watch", "溢价退潮前兆", "Fade Warning (Spot Discount)", "watch"
    elif mu_gm >= 65.0 and nand_pullback and (ddr4_sp_pct is None or ddr4_sp_pct > 0):
        p2_st, p2_zh, p2_en, p2_tone = "dram_tight_nand_split", "DRAM 极紧 · NAND 回调", "DRAM Tight · NAND Cooling", "danger"
    elif mu_gm >= 65.0:
        p2_st, p2_zh, p2_en, p2_tone = "extreme_scarcity_tax", "极端稀缺税", "Extreme Scarcity Tax", "danger"
    else:
        p2_st, p2_zh, p2_en, p2_tone = "balanced_watch", "均衡观察", "Balanced Watch", "watch"

    p2_spread = round(mu_gm - l4_gm, 1) if (mu_gm is not None and l4_gm is not None) else None
    p2_spread_bits_zh = []
    p2_spread_bits_en = []
    if p2_spread is not None:
        p2_spread_bits_zh.append(f"毛利差 {p2_spread:.1f} 个百分点")
        p2_spread_bits_en.append(f"GM gap {p2_spread:.1f} pp")
    if ddr4_sp_pct is not None:
        p2_spread_bits_zh.append(f"台 DDR4 现货较合约 {ddr4_sp_pct:+.1f}%")
        p2_spread_bits_en.append(f"TW DDR4 spot vs con {ddr4_sp_pct:+.1f}%")
    if cfm_nand_peak_pct is not None:
        p2_spread_bits_zh.append(f"中国 CFM NAND 较峰 {cfm_nand_peak_pct:+.1f}%")
        p2_spread_bits_en.append(f"CFM NAND {cfm_nand_peak_pct:+.1f}% vs peak")

    p2_up_zh = f"美光 {mu_gm:.1f}% · 存货 {mu_dio:.1f}天" if mu_gm is not None and mu_dio is not None else (f"美光 {mu_gm:.1f}%" if mu_gm is not None else "—")
    p2_up_en = f"MU {mu_gm:.1f}% · DIO {mu_dio:.1f}d" if mu_gm is not None and mu_dio is not None else (f"MU {mu_gm:.1f}%" if mu_gm is not None else "—")
    if bok_yoy_pct is not None:
        p2_up_zh += f" · 韩国 DRAM 出口同比 {bok_yoy_pct:+.1f}%"
        p2_up_en += f" · KR DRAM export {bok_yoy_pct:+.1f}% YoY"

    pairs.append(
        {
            "id": "P2",
            "upstreamLabel": "HBM 与存储原厂（美光 + A6 实测现货/出口）",
            "upstreamLabelEn": "HBM / Memory (MU GAAP + Live A6 Desk)",
            "downstreamLabel": "机柜整机与四大云厂折旧占营收",
            "downstreamLabelEn": "Rack ODM & Big-4 D&A/Rev",
            "upstreamReading": p2_up_zh,
            "upstreamReadingEn": p2_up_en,
            "downstreamReading": (
                f"整机 {l4_gm:.1f}% · 四大云厂折旧/营收 {da_rev:.2f}%"
                if l4_gm is not None and da_rev is not None
                else (f"整机 {l4_gm:.1f}%" if l4_gm is not None else "—")
            ),
            "downstreamReadingEn": (
                f"L4 {l4_gm:.1f}% · Big-4 D&A/Rev {da_rev:.2f}%"
                if l4_gm is not None and da_rev is not None
                else (f"L4 {l4_gm:.1f}%" if l4_gm is not None else "—")
            ),
            "spreadReading": " · ".join(p2_spread_bits_zh) if p2_spread_bits_zh else "—",
            "spreadReadingEn": " · ".join(p2_spread_bits_en) if p2_spread_bits_en else "—",
            "status": p2_st,
            "statusLabel": p2_zh,
            "statusLabelEn": p2_en,
            "tone": p2_tone,
            "evidenceBadge": "full",
            "trend4q": _last4_sec_gm(mu),
            "watchFor": "美光毛利率环比降 ≥200 基点或 A6 台湾 DDR4 现货较合约转深贴水（≤-10%），将率先预告存储稀缺税退潮。",
            "watchForEn": "MU GM down >=200bp QoQ or A6 TW DDR4 spot flipping to <=-10% discount vs contract signals memory scarcity tax fading.",
            "targetAnchor": "section-a6",
        }
    )

    # ── P3: Interconnect/Power/Thermal (L2/L3 + GEV/VRT/ETN) -> Campus Power Delivery ──
    l2 = tw_map.get("L2") or {}
    l2_gm = _finite(l2.get("gmMedianPct"))
    l2_qoq = _finite(l2.get("gmMedianQoqBp"))
    gev_l = (sec_map.get("GEV") or {}).get("latest") or {}
    vrt_l = (sec_map.get("VRT") or {}).get("latest") or {}
    etn_l = (sec_map.get("ETN") or {}).get("latest") or {}
    gev_gm, gev_qoq = _finite(gev_l.get("gmPct")), _finite(gev_l.get("gmQoqBp"))
    vrt_gm, vrt_qoq = _finite(vrt_l.get("gmPct")), _finite(vrt_l.get("gmQoqBp"))
    etn_qoq = _finite(etn_l.get("gmQoqBp"))
    a5_ratio = _finite(((line_a or {}).get("siliconPowerMismatch") or {}).get("ttmRatioMid"))

    expand_hits = sum(1 for bp in (l2_qoq, gev_qoq, vrt_qoq, etn_qoq) if bp is not None and bp >= 100.0)
    if l2_gm is None and gev_gm is None and vrt_gm is None:
        p3_st, p3_zh, p3_en, p3_tone = "pending", "待补全", "Pending", "neutral"
    elif expand_hits >= 2 and (a5_ratio is None or a5_ratio >= 1.2):
        p3_st, p3_zh, p3_en, p3_tone = "bottleneck_migrating_up", "瓶颈上移·互联电力收税", "Bottleneck Migrating to Power/PCB", "danger"
    elif expand_hits == 0 and (a5_ratio is not None and a5_ratio < 1.2):
        p3_st, p3_zh, p3_en, p3_tone = "easing", "供需缓解", "Bottleneck Easing", "positive"
    else:
        p3_st, p3_zh, p3_en, p3_tone = "selective_tightness", "结构偏紧", "Selective Tightness", "watch"

    pairs.append(
        {
            "id": "P3",
            "upstreamLabel": "高速互联与电力散热（PCB / GEV / VRT）",
            "upstreamLabelEn": "Interconnect & Power/Thermal (L2/GEV/VRT)",
            "downstreamLabel": "前沿园区硅电错配（近4季）",
            "downstreamLabelEn": "Campus Silicon-Power Mismatch (A5)",
            "upstreamReading": (
                f"互联板 {l2_gm:.1f}% ({l2_qoq:+.0f}基点) · GEV {gev_gm:.1f}% · VRT {vrt_gm:.1f}%"
                if l2_gm is not None and gev_gm is not None and vrt_gm is not None and l2_qoq is not None
                else "—"
            ),
            "upstreamReadingEn": (
                f"L2 {l2_gm:.1f}% ({l2_qoq:+.0f}bp) · GEV {gev_gm:.1f}% · VRT {vrt_gm:.1f}%"
                if l2_gm is not None and gev_gm is not None and vrt_gm is not None and l2_qoq is not None
                else "—"
            ),
            "downstreamReading": f"硅电错配 {a5_ratio:.2f}倍" if a5_ratio is not None else "—",
            "downstreamReadingEn": f"Mismatch {a5_ratio:.2f}x" if a5_ratio is not None else "—",
            "spreadReading": f"{expand_hits}/4 环节毛利环比扩 ≥100基点",
            "spreadReadingEn": f"{expand_hits}/4 tiers GM QoQ >=100bp",
            "status": p3_st,
            "statusLabel": p3_zh,
            "statusLabelEn": p3_en,
            "tone": p3_tone,
            "evidenceBadge": "full",
            "trend4q": _last4_sec_gm(sec_map.get("GEV")),
            "watchFor": "高速互联板与电力散热毛利率同步转平且美国电力土建见顶，标志物理瓶颈缓解。",
            "watchForEn": "Flattening PCB & power/thermal GM with peaking US power starts signals physical bottleneck easing.",
            "targetAnchor": "section-a1",
        }
    )

    # ── P4: Bare-Metal Hardware Payback -> Neocloud Realized Rent (B200) ──
    b1_b200 = (((line_b or {}).get("b1PricingDesk") or {}).get("cards") or {}).get("B200") or {}
    b2_b200 = (((line_b or {}).get("b2Basis") or {}).get("byGpu") or {}).get("B200") or {}
    b3_cards_raw = (((line_b or {}).get("b3Availability") or {}).get("availability") or {}).get("cards")
    b3_b200: dict[str, Any] = {}
    if isinstance(b3_cards_raw, dict):
        b3_b200 = b3_cards_raw.get("B200") or {}
    elif isinstance(b3_cards_raw, list):
        b3_b200 = next((c for c in b3_cards_raw if isinstance(c, dict) and str(c.get("gpu") or "").upper() == "B200"), {})

    payback_70 = _finite((b1_b200.get("payback") or {}).get("odAt70Months"))
    shadow_basis = _finite(b2_b200.get("latestShadowBasisPct"))
    ornn_b200 = _finite(b2_b200.get("latestOrnnUsdHr"))
    tier1_b200 = _finite(b2_b200.get("latestTier1UsdHr")) or _finite(b1_b200.get("median"))
    b200_avail = _finite(b3_b200.get("consensusPct") or b3_b200.get("availabilityPct") or b3_b200.get("latestPct"))

    if payback_70 is None and shadow_basis is None:
        p4_st, p4_zh, p4_en, p4_tone = "pending", "待补全", "Pending", "neutral"
    elif payback_70 is not None and payback_70 > 36.0:
        p4_st, p4_zh, p4_en, p4_tone = "neocloud_clearing", "算力云出清", "Neocloud Clearing (>36M)", "danger"
    elif (payback_70 is not None and 24.0 <= payback_70 <= 36.0) or (shadow_basis is not None and shadow_basis <= -15.0):
        p4_st, p4_zh, p4_en, p4_tone = "rent_fading", "稀缺溢价退潮", "Rent Premium Fading", "watch"
    elif payback_70 is not None and payback_70 < 24.0 and (b200_avail is None or b200_avail < 40.0):
        p4_st, p4_zh, p4_en, p4_tone = "cloud_earning_rent", "算力云享溢价", "Cloud Capturing Scarcity Rent", "watch"
    else:
        p4_st, p4_zh, p4_en, p4_tone = "divergent_compression", "跨层贴水分化", "Cross-Layer Basis Compression", "watch"

    pairs.append(
        {
            "id": "P4",
            "upstreamLabel": "裸机回本线（B200 70% 利用率回本）",
            "upstreamLabelEn": "Bare-Metal Payback (B200 @70% util)",
            "downstreamLabel": "算力云实成交 vs 头部云挂牌",
            "downstreamLabelEn": "Realized Cloud Rent (OCPI vs List)",
            "upstreamReading": f"回本 {payback_70:.1f} 个月（红线 36 个月）" if payback_70 is not None else "—",
            "upstreamReadingEn": f"Payback {payback_70:.1f}m (36m redline)" if payback_70 is not None else "—",
            "downstreamReading": (
                f"实成交 ${ornn_b200:.2f}/h vs 挂牌 ${tier1_b200:.2f}/h"
                if ornn_b200 is not None and tier1_b200 is not None
                else "—"
            ),
            "downstreamReadingEn": (
                f"Ornn ${ornn_b200:.2f}/h vs List ${tier1_b200:.2f}/h"
                if ornn_b200 is not None and tier1_b200 is not None
                else "—"
            ),
            "spreadReading": f"实成交折溢价 {shadow_basis:+.1f}%" if shadow_basis is not None else "—",
            "spreadReadingEn": f"Realized basis {shadow_basis:+.1f}%" if shadow_basis is not None else "—",
            "status": p4_st,
            "statusLabel": p4_zh,
            "statusLabelEn": p4_en,
            "tone": p4_tone,
            "evidenceBadge": "partial",
            "trend4q": [],
            "watchFor": "B200 满载回本突破 36 个月红线或实成交贴水加深至 ≤-15%，标志算力云稀缺溢价瓦解。",
            "watchForEn": "B200 payback >36m or realized discount <=-15% signals cloud scarcity rent breaking.",
            "targetAnchor": "section-b2",
        }
    )

    # ── P5: Wholesale Compute Rent (C1 OCPI) -> Realized Token & Inference GM (C1/C2) ──
    c1_w90 = (((line_c or {}).get("c1Scissors") or {}).get("windows") or {}).get("90D") or {}
    c2 = (line_c or {}).get("c2Profitability") or {}
    scissors = _finite(c1_w90.get("scissorsRatioLatest"))
    b200_rent_gm = _finite(c2.get("shareWeightedB200RentalGm60Pct"))
    if b200_rent_gm is None:
        b200_rent_gm = _finite(c2.get("medianB200RentalGm60Pct"))
    b300_rent_gm = _finite(c2.get("shareWeightedB300RentalGm60Pct"))
    if b300_rent_gm is None:
        b300_rent_gm = _finite(c2.get("medianB300RentalGm60Pct"))
    us3_90 = _finite(c1_w90.get("us3GeoMeanDeltaPct"))
    b200_ocpi_90 = _finite(c1_w90.get("b200OcpiDeltaPct"))

    if scissors is None and b200_rent_gm is None and b300_rent_gm is None:
        p5_st, p5_zh, p5_en, p5_tone = "pending", "待补全", "Pending", "neutral"
    elif (
        scissors is not None
        and scissors <= 0.95
        and (b200_rent_gm is None or b200_rent_gm >= 0.0)
        and (b300_rent_gm is None or b300_rent_gm >= 0.0)
    ):
        p5_st, p5_zh, p5_en, p5_tone = "value_to_apps", "利润迁向应用层", "Value Migrating to Apps", "positive"
    elif (b200_rent_gm is not None and b200_rent_gm < 0.0) and (b300_rent_gm is not None and b300_rent_gm >= 0.0):
        p5_st, p5_zh, p5_en, p5_tone = "generational_buffer", "换代缓冲 (B300正/B200负)", "Generational Buffer (B300+/B200-)", "watch"
    elif scissors is not None and scissors >= 1.15 and (b200_rent_gm is not None and b200_rent_gm < 0.0):
        p5_st, p5_zh, p5_en, p5_tone = "value_trapped_in_compute", "价值滞留算力层", "Value Trapped in Compute", "danger"
    else:
        p5_st, p5_zh, p5_en, p5_tone = "transitional", "过渡分化", "Transitional Split", "watch"

    pairs.append(
        {
            "id": "P5",
            "upstreamLabel": "批发算力租金（B200 近90天实成交）",
            "upstreamLabelEn": "Wholesale Compute (B200 OCPI 90D)",
            "downstreamLabel": "实成交 Token 与租卡推理毛利",
            "downstreamLabelEn": "Realized Token & Rental Inference GM",
            "upstreamReading": f"B200 实成交 {b200_ocpi_90:+.1f}%" if b200_ocpi_90 is not None else "—",
            "upstreamReadingEn": f"B200 OCPI {b200_ocpi_90:+.1f}%" if b200_ocpi_90 is not None else "—",
            "downstreamReading": (
                f"美系三厂 Token {us3_90:+.1f}% · B300租卡 {b300_rent_gm:+.1f}% / B200 {b200_rent_gm:+.1f}%"
                if us3_90 is not None and b300_rent_gm is not None and b200_rent_gm is not None
                else "—"
            ),
            "downstreamReadingEn": (
                f"US3 OTPI {us3_90:+.1f}% · B300 rent {b300_rent_gm:+.1f}% / B200 {b200_rent_gm:+.1f}%"
                if us3_90 is not None and b300_rent_gm is not None and b200_rent_gm is not None
                else "—"
            ),
            "spreadReading": f"剪刀差 {scissors:.2f}倍" if scissors is not None else "—",
            "spreadReadingEn": f"Scissors {scissors:.2f}x" if scissors is not None else "—",
            "status": p5_st,
            "statusLabel": p5_zh,
            "statusLabelEn": p5_en,
            "tone": p5_tone,
            "evidenceBadge": "proxy",
            "trend4q": [],
            "watchFor": "剪刀差回落至 ≤ 0.95× 且 B200/B300 主力卡按需推理毛利稳固为正（区别于旧代 H100/H200 残值压力），标志价值真正迁向应用层。",
            "watchForEn": "Scissors <=0.95x with durable positive B200/B300 flagship rental GM (distinct from stranded H100/H200) marks true value migration to apps.",
            "targetAnchor": "section-c1",
        }
    )

    return {
        "evidenceTier": "mixed_full_partial_proxy",
        "noMarketPricePolicy": "仅度量基本面 GAAP 毛利率、物理错配与实测租金/Token 价差，严禁接入股价或 PE。",
        "noMarketPricePolicyEn": "Measures fundamental GAAP gross margins, physical mismatches, and realized rent/token spreads only; strictly zero equity prices or P/E multiples.",
        "pairs": pairs,
    }


# ══════════════════════════════════════════════════════════════════════════════
# S4 · Quarterly Earnings Tracker & Current Assessment (Q1..Q8)
# ══════════════════════════════════════════════════════════════════════════════


_STATUS_LABELS = {
    "intact": ("趋势稳健", "On Track", "positive"),
    "watch": ("边际承压", "Marginal Pressure", "watch"),
    "falsified": ("红线触发", "Redline Triggered", "danger"),
    "pending": ("待更新", "Pending", "neutral"),
}


def _scorecard_item(
    qid: str,
    title: str,
    title_en: str,
    status: str,
    reading: str,
    reading_en: str,
    verdict: str,
    flip_trigger: str,
    evidence_badge: str,
    target_anchor: str,
    verdict_en: str | None = None,
    flip_trigger_en: str | None = None,
) -> dict[str, Any]:
    zh, en, tone = _STATUS_LABELS[status]
    v_en = verdict_en or verdict
    f_en = flip_trigger_en or flip_trigger
    return {
        "id": qid,
        "title": title,
        "titleEn": title_en,
        "status": status,
        "statusLabelZh": zh,
        "statusLabelEn": en,
        "tone": tone,
        "reading": reading,
        "readingEn": reading_en,
        "verdict": verdict,
        "verdictEn": v_en,
        "flipTrigger": flip_trigger,
        "flipTriggerEn": f_en,
        # Backward-compatible aliases (plain directional wording, zero 证伪)
        "ruleIntact": verdict,
        "ruleIntactEn": v_en,
        "ruleFalsified": flip_trigger,
        "ruleFalsifiedEn": f_en,
        "evidenceBadge": evidence_badge,
        "targetAnchor": target_anchor,
    }


def _latest_big4_single_q_neg_fcf(
    capex_raw: dict[str, Any] | None,
    line_b: dict[str, Any] | None = None,
) -> tuple[int | None, float | None]:
    """Count Big-4 companies with negative single-quarter Econ FCF in their latest reported quarter."""
    fin = (capex_raw or {}).get("financials")
    if not fin:
        fin = ((line_b or {}).get("b4b5Hyperscaler") or {}).get("financials")
    if not fin:
        return None, None

    latest_by_tk: dict[str, dict[str, Any]] = {}
    if isinstance(fin, list):
        for row in fin:
            if not isinstance(row, dict):
                continue
            tk = str(row.get("ticker") or "").upper()
            if tk not in ("MSFT", "AMZN", "GOOGL", "META"):
                continue
            pe = str(row.get("periodEnd") or "")
            prev = latest_by_tk.get(tk)
            if prev is None or pe > str(prev.get("periodEnd") or ""):
                latest_by_tk[tk] = row
    elif isinstance(fin, dict):
        for tk in ("MSFT", "AMZN", "GOOGL", "META"):
            qs = (fin.get(tk) or {}).get("quarters") or []
            if qs:
                latest_by_tk[tk] = qs[-1]

    neg_cnt = 0
    total_efcf = 0.0
    total_rev = 0.0
    found = 0
    for tk in ("MSFT", "AMZN", "GOOGL", "META"):
        q = latest_by_tk.get(tk)
        if not q:
            continue
        efcf = _finite(q.get("econFcfUsdB"))
        if efcf is None:
            ocf = _finite(q.get("ocfUsdB"))
            capex = _finite(q.get("capexUsdB"))
            flp = _finite(q.get("finLeasePrincipalUsdB")) or 0.0
            if ocf is not None and capex is not None:
                efcf = ocf - capex - flp
        rev = _finite(q.get("revenueUsdB"))
        if efcf is None:
            continue
        found += 1
        if efcf < 0:
            neg_cnt += 1
        total_efcf += efcf
        if rev is not None:
            total_rev += rev
    if found < 4:
        return None, None
    q_margin = round(total_efcf / total_rev * 100.0, 1) if total_rev > 0 else None
    return neg_cnt, q_margin


def build_s4_earnings_falsification_scorecard(
    line_a: dict[str, Any] | None = None,
    line_b: dict[str, Any] | None = None,
    sec_supply_chain_raw: dict[str, Any] | None = None,
    capex_raw: dict[str, Any] | None = None,
    b5_role_flips: dict[str, Any] | None = None,
    as_of_date: str | None = None,
) -> dict[str, Any]:
    """S4: Evaluate 8 deterministic quarterly falsification criteria (Q1..Q8).

    Gracefully marks individual items ``pending`` if their upstream inputs are absent.
    Q5 is wired directly to M2 ``b5_role_flips``.
    """
    b45 = (line_b or {}).get("b4b5Hyperscaler") or {}
    b6 = (line_b or {}).get("b6Credit") or {}
    sec_map = _sec_company_map(sec_supply_chain_raw or (line_a or {}).get("secSupplyChain"))
    official_events = b45.get("officialEvents") or (capex_raw or {}).get("officialEvents") or []
    flips = b5_role_flips if b5_role_flips is not None else (line_b or {}).get("b5RoleFlips")

    items: list[dict[str, Any]] = []

    # ── Q1: Big-4 CAPEX Guidance Direction ──
    guidance = b45.get("guidance") or []
    if not guidance:
        q1 = _scorecard_item(
            "Q1", "Big-4 CAPEX 指引方向", "Big-4 CAPEX Guidance", "pending",
            "暂无指引数据", "Guidance pending",
            "上修 ≥2 家且下调 0 家", "下调 ≥2 家且上修 0 家", "full", "section-b4",
        )
    else:
        up_cnt = down_cnt = flat_cnt = 0
        for g in guidance:
            lo, hi = _finite(g.get("low")), _finite(g.get("high"))
            plo, phi = _finite(g.get("prevLow")), _finite(g.get("prevHigh"))
            if lo is None or hi is None:
                continue
            mid = 0.5 * (lo + hi)
            if plo is not None and phi is not None:
                pmid = 0.5 * (plo + phi)
                if mid > pmid + 0.01:
                    up_cnt += 1
                elif mid < pmid - 0.01:
                    down_cnt += 1
                else:
                    flat_cnt += 1
            else:
                flat_cnt += 1
        if up_cnt >= 2 and down_cnt == 0:
            st = "intact"
            v1_zh = f"四大云厂资本开支仍处全面扩张（{up_cnt} 家上修、0 家下调）"
            v1_en = f"Big-4 CAPEX guidance remains in broad expansion ({up_cnt} raised, 0 trimmed)"
        elif down_cnt >= 2 and up_cnt == 0:
            st = "falsified"
            v1_zh = f"四大云厂指引已现普遍下修（{down_cnt} 家下调、0 家上修），资本开支周期转弱"
            v1_en = f"Big-4 CAPEX guidance has turned broadly negative ({down_cnt} trimmed, 0 raised)"
        else:
            st = "watch"
            v1_zh = f"指引出现分化（{up_cnt} 家上修、{down_cnt} 家下调），扩张动能边际承压"
            v1_en = f"Guidance is diverging ({up_cnt} raised, {down_cnt} trimmed); expansion momentum is softening"
        q1 = _scorecard_item(
            "Q1", "四大云厂资本开支指引方向", "Big-4 CAPEX Guidance", st,
            f"上修 {up_cnt} 家 · 持平 {flat_cnt} 家 · 下调 {down_cnt} 家",
            f"{up_cnt} raised · {flat_cnt} flat · {down_cnt} trimmed",
            v1_zh, "下调 ≥2 家且上修 0 家", "full", "section-b4",
            v1_en, ">=2 trimmed and 0 raised",
        )
    items.append(q1)

    # ── Q2: Big-4 Ex-ORCL Econ FCF & D&A/Rev Drag ──
    big4_ttm = b45.get("big4ExOrclTtm") or (((capex_raw or {}).get("ttmSummary") or {}).get("big4ExOracle") or {})
    econ_fcf_ttm = _finite(big4_ttm.get("econFcfMarginPct"))
    sc_rows = b45.get("scorecardRows") or []
    max_da_yoy_bp = max(
        (_finite(r.get("daToRevYoyBp")) for r in sc_rows if r.get("isBig4") and _finite(r.get("daToRevYoyBp")) is not None),
        default=None,
    )
    neg_q_cnt, single_q_margin = _latest_big4_single_q_neg_fcf(capex_raw, line_b)

    if econ_fcf_ttm is None and single_q_margin is None:
        q2 = _scorecard_item(
            "Q2", "Big-4 扣租赁 FCF 与折旧反噬", "Big-4 Ex-Lease FCF & D&A Drag", "pending",
            "暂无 FCF 数据", "FCF data pending",
            "TTM 扣租赁 FCF 率 ≥ +5%", "扣租赁 FCF 率 < 0% 且 ≥3/4 单季转负", "full", "section-b4",
        )
    else:
        if (econ_fcf_ttm is not None and econ_fcf_ttm < 0.0 and (neg_q_cnt is None or neg_q_cnt >= 3)) or (
            single_q_margin is not None and single_q_margin < 0.0 and neg_q_cnt is not None and neg_q_cnt >= 3
        ):
            st2 = "falsified"
            v2_zh = f"四大云厂单季扣租赁自由现金流已跌破 0% 且 {neg_q_cnt}/4 家转负，现金约束红线触发"
            v2_en = f"Big-4 single-Q ex-lease FCF breached 0% with {neg_q_cnt}/4 negative — cash constraint redline triggered"
        elif (
            (econ_fcf_ttm is not None and econ_fcf_ttm < 5.0)
            or (max_da_yoy_bp is not None and max_da_yoy_bp >= 150.0)
        ):
            st2 = "watch"
            v2_zh = "四大云厂近4季自由现金流缓冲收窄至 5% 以下，折旧占营收攀升开始反噬利润率"
            v2_en = "Big-4 TTM FCF margin cushion narrowed below 5% while rising D&A/Rev weighs on profitability"
        else:
            st2 = "intact"
            v2_zh = "四大云厂经营造血充分覆盖资本开支，扣租赁自由现金流率稳居 +5% 以上"
            v2_en = "Big-4 operating cash flow comfortably funds CAPEX with TTM ex-lease FCF >= +5%"
        parts_zh = []
        parts_en = []
        if econ_fcf_ttm is not None:
            parts_zh.append(f"四大云厂近4季扣租赁 FCF {econ_fcf_ttm:+.2f}%")
            parts_en.append(f"Big-4 TTM ex-lease FCF {econ_fcf_ttm:+.2f}%")
        if single_q_margin is not None and neg_q_cnt is not None:
            parts_zh.append(f"单季 {single_q_margin:+.1f}% ({neg_q_cnt}/4 转负)")
            parts_en.append(f"Single-Q {single_q_margin:+.1f}% ({neg_q_cnt}/4 neg)")
        if max_da_yoy_bp is not None:
            parts_zh.append(f"折旧占营收最高增 {max_da_yoy_bp:+.0f}基点")
            parts_en.append(f"Max D&A/Rev YoY {max_da_yoy_bp:+.0f}bp")
        q2 = _scorecard_item(
            "Q2", "四大云厂扣租赁自由现金流与折旧反噬", "Big-4 Ex-Lease FCF & D&A Drag", st2,
            " · ".join(parts_zh), " · ".join(parts_en),
            v2_zh, "四大云厂单季或近4季扣租赁自由现金流 < 0% 且 ≥3/4 转负",
            "full", "section-b4",
            v2_en, "Big-4 single-Q or TTM ex-lease FCF < 0% with >=3/4 negative",
        )
    items.append(q2)

    # ── Q3: Cloud AI Growth & RPO Execution (Big-4 Core Clouds ex-ORCL, deduplicated by company) ──
    big4_cloud_tks = {"MSFT", "AMZN", "GOOGL"}
    cloud_revs = [e for e in official_events if e.get("eventType") == "cloud_ai_revenue" and _finite(e.get("value")) is not None]
    rpo_evs = [e for e in official_events if e.get("eventType") == "rpo" and _finite(e.get("value")) is not None]
    if not cloud_revs and not rpo_evs:
        q3 = _scorecard_item(
            "Q3", "主云 AI 增速与在手订单兑现", "Core Cloud AI Growth & RPO", "pending",
            "暂无云增速/在手订单披露", "Cloud/RPO disclosures pending",
            "三大主云增速稳健且在手订单续增", "≥2 家主云同比跌破 20% 或在手订单转缩", "full", "section-b5",
            "Core cloud growth robust with expanding RPO", ">=2 core clouds <20% YoY or contracting RPO",
        )
    else:
        latest_cloud_core: dict[str, float] = {}
        latest_cloud_orcl: float | None = None
        for e in sorted(cloud_revs, key=lambda x: str(x.get("date") or "")):
            tk = str(e.get("ticker") or "").upper()
            val = float(e["value"])
            if tk in big4_cloud_tks:
                latest_cloud_core[tk] = val
            elif tk == "ORCL":
                latest_cloud_orcl = val

        # Deduplicate RPO by company & verify actual expansion vs prior filing or positive YoY note
        rpo_hist_by_co: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for e in sorted(rpo_evs, key=lambda x: str(x.get("date") or "")):
            tk = str(e.get("ticker") or e.get("company") or "").upper()
            if tk:
                rpo_hist_by_co[tk].append(e)

        core_rpo_expanding: list[str] = []
        core_rpo_contracting: list[str] = []
        for tk in ("MSFT", "AMZN", "GOOGL"):
            hist = rpo_hist_by_co.get(tk) or []
            if not hist:
                continue
            latest_ev = hist[-1]
            latest_val = float(latest_ev["value"])
            note = str(latest_ev.get("yoyNote") or "")
            if len(hist) >= 2:
                prev_val = float(hist[-2]["value"])
                if latest_val >= prev_val:
                    core_rpo_expanding.append(f"{tk} ${latest_val:.1f}B" if abs(latest_val - round(latest_val)) > 0.05 else f"{tk} ${latest_val:.0f}B")
                else:
                    core_rpo_contracting.append(tk)
            elif "+" in note or "up from" in note.lower():
                core_rpo_expanding.append(f"{tk} ${latest_val:.1f}B" if abs(latest_val - round(latest_val)) > 0.05 else f"{tk} ${latest_val:.0f}B")

        low_growth = sum(1 for v in latest_cloud_core.values() if v < 20.0)
        med_yoy = _median_finite(list(latest_cloud_core.values()))
        if low_growth >= 2 or len(core_rpo_contracting) >= 1:
            st3 = "falsified"
            v3_zh = "主云增速显著放缓或在手订单转缩，AI 商业化兑现触及红线"
            v3_en = "Core cloud growth slowed materially or RPO contracted — AI monetization redline triggered"
        elif low_growth == 1 or not core_rpo_expanding:
            st3 = "watch"
            v3_zh = "部分主云增速放缓或在手订单增量趋缓，需持续跟踪兑现节奏"
            v3_en = "Core cloud growth or RPO expansion is softening at the margin — monitor execution"
        else:
            st3 = "intact"
            v3_zh = "三大主云（微软/亚马逊/谷歌）增速保持高位且在手订单续增，AI 商业化兑现稳健"
            v3_en = "Core 3 clouds (MSFT/AMZN/GOOGL) maintain strong growth with expanding RPO"
        orcl_suffix_zh = f"；甲骨文 OCI +{latest_cloud_orcl:.1f}%" if latest_cloud_orcl is not None else ""
        orcl_suffix_en = f"; ORCL OCI +{latest_cloud_orcl:.1f}%" if latest_cloud_orcl is not None else ""
        rpo_summary_zh = (
            f"{len(core_rpo_expanding)} 家披露在手订单续增（{' / '.join(core_rpo_expanding)}）"
            if core_rpo_expanding
            else "暂无主云在手订单增量"
        )
        rpo_summary_en = (
            f"{len(core_rpo_expanding)} expanding RPO ({' / '.join(core_rpo_expanding)})"
            if core_rpo_expanding
            else "No core cloud RPO update"
        )
        q3 = _scorecard_item(
            "Q3", "主云 AI 增速与在手订单兑现", "Core Cloud AI Growth & RPO", st3,
            (f"{len(latest_cloud_core)} 家主云（不含甲骨文）中位同比 {med_yoy:+.1f}% · {rpo_summary_zh}{orcl_suffix_zh}" if med_yoy is not None else f"{rpo_summary_zh}{orcl_suffix_zh}"),
            (f"{len(latest_cloud_core)} core clouds (ex-ORCL) median {med_yoy:+.1f}% YoY · {rpo_summary_en}{orcl_suffix_en}" if med_yoy is not None else f"{rpo_summary_en}{orcl_suffix_en}"),
            v3_zh,
            "≥2 家主云同比跌破 20% 或任意主云在手订单转缩",
            "full", "section-b5",
            v3_en,
            ">=2 core clouds <20% YoY or any core cloud RPO contracts",
        )
    items.append(q3)

    # ── Q4: Server Useful-Life Accounting Changes (100% Dynamic from SEC Events) ──
    life_evs = [e for e in official_events if e.get("eventType") in ("useful_life_change", "useful_life_policy")]
    if not life_evs:
        q4 = _scorecard_item(
            "Q4", "服务器折旧年限会计变更", "Server Useful-Life Accounting", "pending",
            "暂无折旧年限披露", "Useful-life disclosures pending",
            "主要云厂折旧年限保持稳定", "≥2 家集中缩短年限（确认贬值加速）或集中拉长掩盖利润", "full", "section-b5",
            "Server depreciation lives remain stable across hyperscalers",
            ">=2 clustered shortenings (faster obsolescence) or extensions",
        )
    else:
        co_zh_map = {"Amazon": "亚马逊", "Microsoft": "微软", "Alphabet": "谷歌", "Meta": "Meta", "Oracle": "甲骨文"}
        changes = [e for e in life_evs if e.get("eventType") == "useful_life_change"]
        short_list_zh: list[str] = []
        short_list_en: list[str] = []
        ext_list_zh: list[str] = []
        ext_list_en: list[str] = []
        for e in changes:
            co_en = str(e.get("company") or e.get("ticker") or "")
            co_zh = co_zh_map.get(co_en, co_en)
            chg_raw = str(e.get("usefulLifeChange") or "")
            m_arrow = re.search(r"([\d.]+)\s*Y\s*->\s*([\d.]+)\s*Y", chg_raw, re.IGNORECASE)
            arrow_zh = f"{m_arrow.group(1)}年→{m_arrow.group(2)}年" if m_arrow else chg_raw.split("(")[0].strip()
            arrow_en = f"{m_arrow.group(1)}Y->{m_arrow.group(2)}Y" if m_arrow else chg_raw.split("(")[0].strip()
            is_short = "shortened" in chg_raw.lower() or (m_arrow and float(m_arrow.group(2)) < float(m_arrow.group(1)))
            is_ext = "extended" in chg_raw.lower() or (m_arrow and float(m_arrow.group(2)) > float(m_arrow.group(1)))
            if is_short:
                short_list_zh.append(f"{co_zh} {arrow_zh}".strip())
                short_list_en.append(f"{co_en} {arrow_en}".strip())
            elif is_ext:
                ext_list_zh.append(f"{co_zh} {arrow_zh}".strip())
                ext_list_en.append(f"{co_en} {arrow_en}".strip())
        shortened = len(short_list_zh)
        extended = len(ext_list_zh)
        if shortened >= 2 or extended >= 2:
            st4 = "falsified"
            v4_zh = "多家云厂已集中调整服务器折旧年限，会计利润可比性与硬件经济寿命承压"
            v4_en = "Clustered server useful-life changes across hyperscalers — hardware obsolescence or earnings-smoothing risk"
        elif len(changes) >= 1:
            st4 = "watch"
            v4_zh = "已出现个别云厂调整折旧年限（尚非全行业同向集中重估），需盯紧其余巨头是否跟进"
            v4_en = "Isolated useful-life adjustments have appeared (not yet industry-wide) — watch whether peers follow"
        else:
            st4 = "intact"
            v4_zh = "主要云厂服务器折旧年限全部维持稳定，未见集中缩短或激进拉长"
            v4_en = "Server depreciation lives remain stable across all tracked hyperscalers"
        if changes:
            parts4_zh = []
            parts4_en = []
            if shortened:
                parts4_zh.append(f"{shortened} 家缩短（{'、'.join(short_list_zh)}）")
                parts4_en.append(f"{shortened} shortened ({', '.join(short_list_en)})")
            if extended:
                parts4_zh.append(f"{extended} 家拉长（{'、'.join(ext_list_zh)}）")
                parts4_en.append(f"{extended} extended ({', '.join(ext_list_en)})")
            r4_zh = "近周期 " + " · ".join(parts4_zh)
            r4_en = " · ".join(parts4_en)
        else:
            r4_zh = "全部主要云厂服务器折旧年限未变更"
            r4_en = "No server useful-life changes across tracked hyperscalers"
        q4 = _scorecard_item(
            "Q4", "服务器折旧年限会计变更", "Server Useful-Life Accounting", st4,
            r4_zh, r4_en,
            v4_zh,
            "≥2 家集中缩短年限（贬值加速）或集中拉长平滑利润",
            "full", "section-b5",
            v4_en,
            ">=2 shortenings (faster obsolescence) or clustered extensions",
        )
    items.append(q4)

    # ── Q5: Big-5 CAPEX Intensity incl. Oracle (100% Automated SEC EDGAR replacement for manual role flips) ──
    big5_ttm = b45.get("big5Ttm") or (((capex_raw or {}).get("ttmSummary") or {}).get("big5") or {})
    b5_cap_ocf = _finite(big5_ttm.get("capexToOcfPct"))
    b5_cap_da = _finite(big5_ttm.get("capexToDepreciationRatio"))
    if b5_cap_da is None:
        _b5_c = _finite(big5_ttm.get("capexUsdB"))
        _b5_d = _finite(big5_ttm.get("depreciationUsdB"))
        if _b5_c is not None and _b5_d is not None and _b5_d > 0:
            b5_cap_da = round(_b5_c / _b5_d, 2)
    b5_efcf = _finite(big5_ttm.get("econFcfMarginPct"))

    if b5_cap_ocf is None:
        q5 = _scorecard_item(
            "Q5", "五大云厂资本开支强度（含甲骨文）", "Big-5 CAPEX Intensity (incl. ORCL)", "pending",
            "暂无五大云厂 TTM 资本开支数据", "Big-5 TTM CAPEX intensity pending",
            "五大云厂开支÷经营现金流 < 85% 且开支÷折旧 < 3.5倍",
            "五大云厂开支÷经营现金流 ≥ 100% 或开支÷折旧 ≥ 5.0倍",
            "full", "section-b4",
            "Big-5 CAPEX/OCF < 85% and CAPEX/D&A < 3.5x",
            "Big-5 CAPEX/OCF >= 100% or CAPEX/D&A >= 5.0x",
        )
    else:
        if b5_cap_ocf >= 100.0 or (b5_cap_da is not None and b5_cap_da >= 5.0):
            st5 = "falsified"
            v5_zh = f"五大云厂（含甲骨文）开支已触及经营现金流红线（{b5_cap_ocf:.1f}%），必须依赖外部融资填补缺口"
            v5_en = f"Big-5 (incl. ORCL) CAPEX breached the OCF redline ({b5_cap_ocf:.1f}%), requiring external funding"
        elif b5_cap_ocf >= 85.0 or (b5_cap_da is not None and b5_cap_da >= 3.5):
            st5 = "watch"
            v5_zh = f"五大云厂（含甲骨文）开支逼近经营现金流上限（{b5_cap_ocf:.1f}%），安全缓冲显著收窄"
            v5_en = f"Big-5 (incl. ORCL) CAPEX is nearing the OCF ceiling ({b5_cap_ocf:.1f}%), leaving a thin cash buffer"
        else:
            st5 = "intact"
            v5_zh = "五大云厂（含甲骨文）经营现金流充裕，资本开支强度处于可控区间"
            v5_en = "Big-5 (incl. ORCL) operating cash flow comfortably funds current CAPEX intensity"
        r5_zh = f"五大云厂近4季开支÷现金流 {b5_cap_ocf:.1f}%"
        r5_en = f"Big-5 TTM CAPEX/OCF {b5_cap_ocf:.1f}%"
        if b5_cap_da is not None:
            r5_zh += f" · 开支÷折旧 {b5_cap_da:.2f}倍"
            r5_en += f" · CAPEX/D&A {b5_cap_da:.2f}x"
        if b5_efcf is not None:
            r5_zh += f" · 五家近4季扣租赁 FCF {b5_efcf:+.2f}%"
            r5_en += f" · Big-5 TTM ex-lease FCF {b5_efcf:+.2f}%"
        q5 = _scorecard_item(
            "Q5", "五大云厂资本开支强度（含甲骨文）", "Big-5 CAPEX Intensity (incl. ORCL)", st5,
            r5_zh, r5_en,
            v5_zh,
            "五大云厂总开支突破经营现金流 100% 红线或开支÷折旧 ≥ 5.0倍",
            "full", "section-b4",
            v5_en,
            "Big-5 CAPEX exceeds 100% of OCF or CAPEX/D&A >= 5.0x",
        )
    items.append(q5)

    # ── Q6: Upstream Silicon & HBM Scarcity Margin Peak (NVDA & MU) ──
    nvda_l = (sec_map.get("NVDA") or {}).get("latest") or {}
    mu_l = (sec_map.get("MU") or {}).get("latest") or {}
    nvda_gm, nvda_qoq, nvda_dio_chg = _finite(nvda_l.get("gmPct")), _finite(nvda_l.get("gmQoqBp")), _finite(nvda_l.get("dioQoqDays"))
    mu_gm, mu_qoq, mu_dio_chg = _finite(mu_l.get("gmPct")), _finite(mu_l.get("gmQoqBp")), _finite(mu_l.get("dioQoqDays"))

    if nvda_gm is None or mu_gm is None:
        q6 = _scorecard_item(
            "Q6", "上游芯片/HBM 稀缺毛利见顶", "Silicon & HBM Scarcity GM Peak", "pending",
            "缺少 NVDA/MU 财报数据", "NVDA/MU SEC data pending",
            "双双高位且 DIO 稳定", "NVDA 与 MU 双双毛利下行且 DIO 走高", "full", "section-a4",
        )
    else:
        nvda_weak = (nvda_qoq is not None and nvda_qoq <= -150) or (nvda_dio_chg is not None and nvda_dio_chg >= 15)
        mu_weak = (mu_qoq is not None and mu_qoq <= -150) or (mu_dio_chg is not None and mu_dio_chg >= 15)
        both_down = (
            nvda_qoq is not None and nvda_qoq < 0 and (nvda_dio_chg or 0) > 0
            and mu_qoq is not None and mu_qoq < 0 and (mu_dio_chg or 0) > 0
        )
        if both_down or (nvda_weak and mu_weak):
            st6 = "falsified"
            v6_zh = "英伟达与美光毛利率双双回落且存货走高，上游硬件稀缺溢价出现见顶信号"
            v6_en = "Both NVDA and MU margins are falling alongside rising DIO — upstream hardware scarcity is peaking"
        elif nvda_weak or mu_weak:
            st6 = "watch"
            v6_zh = "上游单环节毛利率或存货周转出现边际松动，尚未形成芯片与存储全面见顶"
            v6_en = "One upstream link shows margin or DIO pressure, though scarcity has not broadly peaked"
        else:
            st6 = "intact"
            v6_zh = "英伟达与美光毛利率双双稳于高位且存货健康，上游稀缺定价权未松动"
            v6_en = "Both NVDA and MU margins remain elevated with healthy DIO — upstream pricing power is intact"
        q6 = _scorecard_item(
            "Q6", "上游芯片与 HBM 稀缺毛利见顶", "Silicon & HBM Scarcity GM Peak", st6,
            f"英伟达毛利率 {nvda_gm:.1f}% ({nvda_qoq:+.0f}基点) · 美光毛利率 {mu_gm:.1f}% ({mu_qoq:+.0f}基点)",
            f"NVDA GM {nvda_gm:.1f}% ({nvda_qoq:+.0f}bp) · MU GM {mu_gm:.1f}% ({mu_qoq:+.0f}bp)",
            v6_zh, "双双毛利率下行且存货周转天数同步抬升", "full", "section-a4",
            v6_en, "Both margins fall while DIO climbs simultaneously",
        )
    items.append(q6)

    # ── Q7: Power & Thermal Equipment Forward Orders (GEV + optional POWL RPO, VRT/ETN YoY) ──
    gev = sec_map.get("GEV") or {}
    powl = sec_map.get("POWL") or {}
    gev_rpo_yoy = _finite((gev.get("rpoLatest") or {}).get("rpoYoyPct"))
    powl_rpo_yoy = _finite((powl.get("rpoLatest") or {}).get("rpoYoyPct"))
    equip_yoys = [
        _finite((sec_map.get(t) or {}).get("latest", {}).get("revYoyPct"))
        for t in ("GEV", "VRT", "ETN", "POWL")
    ]
    med_equip_yoy = _median_finite(equip_yoys)
    rpo_vals = [v for v in (gev_rpo_yoy, powl_rpo_yoy) if v is not None]

    if not rpo_vals and med_equip_yoy is None:
        q7 = _scorecard_item(
            "Q7", "电力/散热设备订单前瞻", "Power & Thermal Equipment Orders", "pending",
            "暂无设备订单数据", "Equipment order data pending",
            "GEV/POWL RPO YoY ≥ +15% 且设备增速稳健", "RPO 转负或电源散热中位增速 < 5%", "full", "section-a4",
        )
    else:
        min_rpo = min(rpo_vals) if rpo_vals else None
        if (min_rpo is not None and min_rpo < 0.0) or (med_equip_yoy is not None and med_equip_yoy < 5.0):
            st7 = "falsified"
            v7_zh = "电力设备在手订单转负或增速失速，数据中心基建扩产景气回落"
            v7_en = "Power equipment backlog turned negative or stalled — data-center buildout momentum is cooling"
        elif (min_rpo is not None and min_rpo < 15.0) or (med_equip_yoy is not None and med_equip_yoy < 15.0):
            st7 = "watch"
            v7_zh = "电力与散热订单仍处正增长但增速有所回落，关注高基数下的排产斜率"
            v7_en = "Power & thermal orders remain positive but decelerating against high prior comps"
        else:
            st7 = "intact"
            v7_zh = "电力与散热在手订单及营收增速全面高于 +15%，数据中心实体扩产排期饱满"
            v7_en = "Power & thermal backlog and revenue growth exceed +15% — physical DC buildout stays full"
        rpo_txt_zh = f"GEV 在手订单同比 {gev_rpo_yoy:+.1f}%" if gev_rpo_yoy is not None else "在手订单 —"
        rpo_txt_en = f"GEV RPO YoY {gev_rpo_yoy:+.1f}%" if gev_rpo_yoy is not None else "RPO —"
        if powl_rpo_yoy is not None:
            rpo_txt_zh += f" · POWL {powl_rpo_yoy:+.1f}%"
            rpo_txt_en += f" · POWL {powl_rpo_yoy:+.1f}%"
        q7 = _scorecard_item(
            "Q7", "电力与散热设备在手订单前瞻", "Power & Thermal Equipment Orders", st7,
            f"{rpo_txt_zh} · 设备中位同比 {med_equip_yoy:+.1f}%" if med_equip_yoy is not None else rpo_txt_zh,
            f"{rpo_txt_en} · Power/Thermal median YoY {med_equip_yoy:+.1f}%" if med_equip_yoy is not None else rpo_txt_en,
            v7_zh, "在手订单转负或设备中位增速 < +5%", "full", "section-a4",
            v7_en, "RPO turns negative or equipment median YoY < +5%",
        )
    items.append(q7)

    # ── Q8: High-Leverage Neocloud Debt & Credit Regime (B6) ──
    credit_code = str((b6.get("regime") or {}).get("code") or "").lower()
    peers = (b6.get("neocloudDebt") or {}).get("peers") or []
    crwv = next((p for p in peers if str(p.get("ticker") or "").upper() == "CRWV"), None)
    crwv_x = _finite((crwv or {}).get("capexToOcfX"))
    ccc_90 = _finite(((b6.get("spreads") or {}).get("ccc") or {}).get("delta90dBps"))

    if not credit_code:
        q8 = _scorecard_item(
            "Q8", "高杠杆 Neocloud 债务与信用 (B6)", "Neocloud Leverage & Credit (B6)", "pending",
            "暂无信用利差数据", "Credit regime pending",
            "信用体制 benign", "信用 tightening 且 CRWV CAPEX/OCF > 3×", "partial", "section-b6",
        )
    else:
        if credit_code == "tightening" and (crwv_x is None or crwv_x > 3.0):
            st8 = "falsified"
            v8_zh = "信用窗口已全面收紧且高杠杆算力云烧钱倍数超标，边际扩产融资风险触发"
            v8_en = "Credit conditions tightened while leveraged Neocloud burn exceeds 3.0x — funding redline triggered"
        elif credit_code in ("watch", "tightening") or (crwv_x is not None and crwv_x >= 3.5):
            st8 = "watch"
            v8_zh = (
                f"低评级信用利差显著走阔（CCC 近90天 {ccc_90:+.0f}基点）且算力云高杠杆烧钱，边际再融资环境承压"
                if ccc_90 is not None
                else "低评级信用分层走阔且算力云杠杆偏高，边际再融资环境承压"
            )
            v8_en = (
                f"Distressed credit spreads widened sharply (CCC 90D {ccc_90:+.0f}bp) alongside heavy Neocloud leverage — refinancing is under pressure"
                if ccc_90 is not None
                else "Credit bifurcation and elevated Neocloud leverage are pressuring marginal refinancing"
            )
        else:
            st8 = "intact"
            v8_zh = "高收益与低评级信用利差保持平稳，算力云融资窗口暂未收紧"
            v8_en = "High-yield and distressed credit spreads remain calm; Neocloud funding window stays open"
        cred_zh_map = {"benign": "宽松", "watch": "分化预警", "tightening": "收紧"}
        cred_zh = cred_zh_map.get(credit_code, credit_code)
        r_zh = f"信用{cred_zh}" + (f"（CCC 利差近90天 {ccc_90:+.0f}基点）" if ccc_90 is not None else "")
        r_en = f"Credit {credit_code}" + (f" (CCC 90D {ccc_90:+.0f}bp)" if ccc_90 is not None else "")
        if crwv_x is not None:
            r_zh += f" · CoreWeave 开支÷现金流 {crwv_x:.2f}倍"
            r_en += f" · CRWV CAPEX/OCF {crwv_x:.2f}x"
        q8 = _scorecard_item(
            "Q8", "高杠杆算力云债务与信用环境", "Neocloud Leverage & Credit", st8,
            r_zh, r_en,
            v8_zh, "信用收紧且 CoreWeave 开支÷现金流 > 3.0倍",
            "partial", "section-b6",
            v8_en, "Credit tightening with CRWV CAPEX/OCF > 3.0x",
        )
    items.append(q8)

    counts = {k: sum(1 for it in items if it["status"] == k) for k in ("intact", "watch", "falsified", "pending")}

    return {
        "asOfDate": as_of_date or (b6.get("asOf") or date.today().isoformat()),
        "titleZh": "财报季核心跟踪与当前判断",
        "titleEn": "Quarterly Earnings Tracker & Current Assessment",
        "subtitleZh": "基于 SEC 财报、上游供应链与信用利差自动更新，逐项跟踪 AI 资本周期关键变量与转向观察点。",
        "subtitleEn": "Automated quarterly tracker across CAPEX, FCF, cloud backlog, useful life, CAPEX intensity, margins, power orders & credit.",
        "summaryCounts": counts,
        "items": items,
    }
