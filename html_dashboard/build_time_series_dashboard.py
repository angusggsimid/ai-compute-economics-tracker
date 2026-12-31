#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the time-axis-first AI compute economics dashboard."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
from statistics import median
import statistics
from typing import Any

import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from week_quality import drop_partial_first_week
from engine.canonical_metrics import (
    FISCAL_TO_CAL,
    _resolve_bare_pricing_slug,
    build_line_a_v5_extensions,
    build_line_b_v5_extensions,
    build_line_c_v5_extensions,
    build_sandbox_v5_extensions,
    build_summary_dual_horizon,
    capex_quarterly_and_guidance,
    epoch_quarterly_shipments,
    evaluate_line_a_stance,
    evaluate_line_b_stance,
    evaluate_line_c_stance,
    fred_power_summary,
    inference_margin_cushion,
    line_b3_availability_and_orderbook,
    line_b4_b5_hyperscaler,
    line_c1_scissors_and_otpi,
    line_c2_dynamic_profitability,
    line_c3_volume_spend_barbell,
    line_c4_revisions_and_app_roi,
    neocloud_b1_pricing_desk,
    neocloud_b2_basis_and_term_structure,
    neocloud_daily_medians,
    parse_iso_day,
    silicon_to_power_mismatch,
)
from engine.monthly_store import ARCHIVE_ROOT, load_dataset_payload
from engine.v4_extensions import (
    build_coverage_payload,
    build_fracture_cards,
    build_transitions_ledger,
    line_b6_credit_financing,
    line_c4c_ecosystem_proxies,
    load_frozen_gpu_history,
    render_llms_txt,
    render_rss_feed,
)
try:
    from gpu_landscape import (
        full_landscape,
        index_slug,
        public_changelog,
        public_gpus,
        public_index,
        public_manifest,
        public_prices,
        public_providers,
        trim_landscape,
    )
except ImportError:  # package import path
    from .gpu_landscape import (  # type: ignore
        full_landscape,
        index_slug,
        public_changelog,
        public_gpus,
        public_index,
        public_manifest,
        public_prices,
        public_providers,
        trim_landscape,
    )
try:
    from index_freeze import INDEX_SNAPSHOT_DIR, apply_weekly_freezes, build_receipt_index
except ImportError:  # package import path
    from .index_freeze import (  # type: ignore
        INDEX_SNAPSHOT_DIR,
        apply_weekly_freezes,
        build_receipt_index,
    )

ROOT = Path(__file__).resolve().parents[1]
WEB_DIR = ROOT / "web"
BENCHMARK_CARDS = ("H100", "H200", "B200", "B300", "A100")
COST_INDEX_PATH = ROOT / "tracker_data" / "backfills" / "openrouter_cost_index.json"
PROVIDER_DISPLAY = {
    "aws": "AWS", "azure": "Azure", "coreweave": "CoreWeave", "crusoe": "Crusoe",
    "datacrunch": "DataCrunch", "fal": "Fal", "hyperstack": "HyperStack",
    "jarvislabs": "JarvisLabs", "lambda": "Lambda", "massedcompute": "Massed Compute",
    "nebius": "Nebius", "ovh": "OVH", "runpod": "RunPod", "spheron": "Spheron",
    "together": "Together AI", "voltagepark": "Voltage Park", "vultr": "Vultr",
    "modal": "Modal", "vastai": "Vast.ai",
}

NEOCLOUD_PATH = ROOT / "tracker_data" / "backfills" / "neocloud_provider_price_history.json"
GPUFINDER_PATH = ROOT / "tracker_data" / "backfills" / "gpufinder_market.json"
# 2026-11-21 起：市场库存/价差/广度的主源（GrabGPU 单次全市场快照）；GPU Finder 降为切换前的历史
GPU_STOCK_PATH = ROOT / "tracker_data" / "backfills" / "gpu_market_stock.json"
OPENROUTER_ACTIVE_PRICE_PATH = ROOT / "tracker_data" / "backfills" / "openrouter_active_price_history.json"
OPENROUTER_LEDGER_PATH = ROOT / "tracker_data" / "backfills" / "openrouter_price_ledger.json"
CAPEX_HISTORY_PATH = ROOT / "tracker_data" / "backfills" / "capex_official_history.json"
REFERENCE_PATH = ROOT / "tracker_data" / "backfills" / "reference_index_history.json"
ORDERBOOK_PATH = ROOT / "tracker_data" / "backfills" / "gpu_orderbook_history.json"
TAIWAN_SUPPLY_PATH = ROOT / "tracker_data" / "backfills" / "taiwan_supply_chain_revenue.json"
EPOCH_PATH = ROOT / "tracker_data" / "backfills" / "epoch_chip_sales.json"
EPOCH_DC_PATH = ROOT / "tracker_data" / "backfills" / "epoch_data_centers.json"
SEC_SUPPLY_PATH = ROOT / "tracker_data" / "backfills" / "sec_supply_chain.json"
GPU_AVAIL_MULTI_PATH = ROOT / "tracker_data" / "backfills" / "gpu_availability_multisource.json"
INFERENCEX_PATH = ROOT / "tracker_data" / "backfills" / "inferencex_benchmarks.json"
FRED_PATH = ROOT / "tracker_data" / "backfills" / "fred_cost_anchors.json"
THROUGHPUT_PATH = ROOT / "tracker_data" / "backfills" / "throughput_benchmarks.json"
CREDIT_FINANCING_PATH = ROOT / "tracker_data" / "backfills" / "credit_financing.json"
NEOCLOUD_DEBT_PATH = ROOT / "tracker_data" / "backfills" / "neocloud_debt.json"
ECOSYSTEM_PROXIES_PATH = ROOT / "tracker_data" / "backfills" / "ecosystem_proxies.json"
EIA_GRID_PERMITTING_PATH = ROOT / "tracker_data" / "backfills" / "eia_grid_permitting.json"
MEMORY_PRICES_PATH = ROOT / "tracker_data" / "backfills" / "memory_prices.json"
MEMORY_ARCHIVE_PATH = ROOT / "tracker_data" / "archive" / "memory_prices" / "history.json"
FROZEN_GPU_HISTORY_PATH = ROOT / "data" / "frozen_gpu_history_2023_2026.json"
OUTPUT_PATH = Path(__file__).resolve().parent / "ai_compute_economics_monitor.html"
SNAPSHOT_PATH = Path(__file__).resolve().parent / "v4" / "time_series_snapshot.json"
EVENTS_PATH = ROOT / "tracker_data" / "industry_events.json"
PUBLIC_DATA_DIR = ROOT / "public" / "data"
PUBLIC_DIR = ROOT / "public"


def _openrouter_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    raw_rows = []
    for week in payload.get("weeks") or []:
        week_date = week.get("date")
        total = float(week.get("total_tokens") or 0)
        named = 0.0
        for model in week.get("model_rows") or []:
            tokens = float(model.get("tokens") or 0)
            if not week_date or not model.get("model") or tokens < 0:
                continue
            named += tokens
            raw_rows.append({
                "date": week_date,
                "model": model["model"],
                "vendor": model.get("provider") or str(model["model"]).split("/", 1)[0],
                "tokens": tokens,
            })
        raw_rows.append({
            "date": week_date,
            "model": "Others",
            "vendor": "OpenRouter",
            "tokens": max(0.0, total - named),
        })
    if not raw_rows:
        raise ValueError("OpenRouter cost index contains no weekly model rows")
    return sorted(raw_rows, key=lambda row: (row["date"], row["model"]))


def _openrouter_extract(raw_rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_date: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in raw_rows:
        by_date[row["date"]].append(row)

    weeks = []
    for week_date, model_rows in sorted(by_date.items()):
        weeks.append({"date": week_date, "total_tokens": sum(float(row["tokens"]) for row in model_rows)})
    volume = []
    trailing = []
    for index, row in enumerate(weeks):
        volume.append({"date": row["date"], "series": "Weekly tokens", "value": row["total_tokens"] / 1e12})
        if index >= 3:
            average = sum(item["total_tokens"] for item in weeks[index - 3:index + 1]) / 4 / 1e12
            trailing.append({"date": row["date"], "series": "4W average", "value": average})

    leadership = []
    composition = []
    disclosure = []
    for week_date, model_rows in sorted(by_date.items()):
        total = sum(float(row["tokens"]) for row in model_rows)
        named = sorted(
            (row for row in model_rows if str(row["model"]) != "Others"),
            key=lambda row: float(row["tokens"]),
            reverse=True,
        )
        for rank, row in enumerate(named[:3], start=1):
            leadership.append({
                "date": week_date,
                "rank": rank,
                "model": row["model"],
                "vendor": row["vendor"],
                "tokens": float(row["tokens"]) / 1e12,
                "share": float(row["tokens"]) / total * 100 if total else 0.0,
            })
        for rank, row in enumerate(named, start=1):
            composition.append({
                "date": week_date,
                "rank": rank,
                "model": row["model"],
                "vendor": row["vendor"],
                "tokens": float(row["tokens"]) / 1e12,
                "share": float(row["tokens"]) / total * 100 if total else 0.0,
            })
        others = next((float(row["tokens"]) for row in model_rows if str(row["model"]) == "Others"), 0.0)
        composition.append({
            "date": week_date,
            "rank": len(named) + 1,
            "model": "Others",
            "vendor": "OpenRouter",
            "tokens": others / 1e12,
            "share": others / total * 100 if total else 0.0,
        })
        disclosure.append({
            "date": week_date,
            "othersShare": others / total * 100 if total else 0.0,
            "namedShare": (total - others) / total * 100 if total else 0.0,
        })
    return {
        "volume": volume + trailing,
        "leadership": leadership,
        "composition": composition,
        "disclosure": disclosure,
        "raw": raw_rows,
    }


def _price_asof(record: dict[str, Any] | None, observed_date: str, index: int) -> float | None:
    if not record:
        return None
    value = None
    for point in record.get("points") or []:
        if point[0] > observed_date:
            break
        value = point[index]
    return float(value) if isinstance(value, (int, float)) and value >= 0 else None


def _moving_average(rows: list[dict[str, Any]], window: int = 4) -> list[dict[str, Any]]:
    result = []
    for index, row in enumerate(rows):
        if index + 1 < window:
            continue
        selected = rows[index - window + 1:index + 1]
        result.append({
            "date": row["date"],
            "series": "4W average",
            "value": sum(item["value"] for item in selected) / window,
            "coverage": sum(item.get("coverage", 0) for item in selected) / window,
        })
    return result


def _active_model_price_extract(
    ranking_rows: list[dict[str, Any]],
    payload: dict[str, Any],
    ledger_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Bare-first OpenRouter price extraction with Sunday ``week_end = week_date + 6d`` lookup.

    Fixes:
    - Bare-first ``openrouter_price_ledger.json`` resolution (preserving ``-MMDD`` before stripping dates).
    - Sunday ``week_end = week_date + 6d`` as-of lookup → 100% named coverage across all 52W.
    - Removes legacy ``0.8`` cumulative truncation on ``activeModels`` so all top active models render cleanly.
    """
    use_ledger = isinstance(ledger_payload, dict) and bool(ledger_payload.get("models"))
    if use_ledger:
        aliases = ledger_payload.get("aliases") or {}
        history = ledger_payload.get("models") or {}
        current = ledger_payload.get("currentModels") or {}
        as_of_default = ledger_payload.get("asOf")
    else:
        data = payload.get("data") or payload
        aliases = data.get("aliases") or {}
        history = data.get("history") or {}
        current = data.get("currentModels") or {}
        as_of_default = data.get("asOf")

    by_date: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in ranking_rows:
        by_date[row["date"]].append(row)

    tier_order = ["免费", "<$1", "$1–5", ">$5", "Others / 无法匹配"]
    tiers = []
    input_weekly = []
    output_weekly = []
    resolved_rows = []
    for week_date, rows in sorted(by_date.items()):
        w_day = parse_iso_day(week_date)
        week_end = (w_day + timedelta(days=6)).isoformat() if w_day else week_date
        total = sum(float(row["tokens"]) for row in rows)
        tier_tokens = {name: 0.0 for name in tier_order}
        input_numerator = output_numerator = input_weight = output_weight = 0.0
        for row in rows:
            tokens = float(row["tokens"])
            rank_id = str(row["model"])
            if rank_id == "Others":
                tier_tokens["Others / 无法匹配"] += tokens
                continue
            free = rank_id.endswith(":free")
            base_id = _resolve_bare_pricing_slug(rank_id, aliases, current, history)
            record = history.get(base_id) if base_id else None
            input_price = 0.0 if free else _price_asof(record, week_end, 1)
            output_price = 0.0 if free else _price_asof(record, week_end, 2)
            resolved_rows.append({
                **row,
                "baseId": base_id,
                "inputPrice": input_price,
                "outputPrice": output_price,
                "free": free,
            })
            if output_price is None:
                tier_tokens["Others / 无法匹配"] += tokens
            elif output_price == 0:
                tier_tokens["免费"] += tokens
            elif output_price < 1:
                tier_tokens["<$1"] += tokens
            elif output_price <= 5:
                tier_tokens["$1–5"] += tokens
            else:
                tier_tokens[">$5"] += tokens
            if input_price is not None:
                input_numerator += tokens * input_price
                input_weight += tokens
            if output_price is not None:
                output_numerator += tokens * output_price
                output_weight += tokens
        for tier in tier_order:
            tiers.append({"date": week_date, "series": tier, "value": tier_tokens[tier] / total * 100 if total else 0})
        if input_weight:
            input_weekly.append({
                "date": week_date,
                "series": "Weekly weighted rate",
                "value": input_numerator / input_weight,
                "coverage": input_weight / total * 100,
            })
        if output_weight:
            output_weekly.append({
                "date": week_date,
                "series": "Weekly weighted rate",
                "value": output_numerator / output_weight,
                "coverage": output_weight / total * 100,
            })

    recent_dates = sorted(by_date)[-4:]
    recent_total = sum(float(row["tokens"]) for row in ranking_rows if row["date"] in recent_dates)
    recent_by_model: dict[str, float] = defaultdict(float)
    for row in ranking_rows:
        if row["date"] in recent_dates and row["model"] != "Others":
            recent_by_model[row["model"]] += float(row["tokens"])
    active_models = []
    for rank_id, tokens in sorted(recent_by_model.items(), key=lambda item: item[1], reverse=True):
        if len(active_models) >= 12:
            break
        free = rank_id.endswith(":free")
        base_id = _resolve_bare_pricing_slug(rank_id, aliases, current, history)
        record = history.get(base_id) if base_id else None
        current_record = current.get(base_id) if base_id else None
        price_date = as_of_default or recent_dates[-1]
        input_price = 0.0 if free else _price_asof(record, price_date, 1)
        output_price = 0.0 if free else _price_asof(record, price_date, 2)
        cache_read = 0.0 if free else (current_record or {}).get("inputCacheReadUsdPer1m")
        active_models.append({
            "rankId": rank_id,
            "baseId": base_id,
            "name": (current_record or {}).get("name") or (record or {}).get("name") or rank_id,
            "tokens": tokens / 1e12,
            "share": tokens / recent_total * 100 if recent_total else 0,
            "inputPrice": input_price,
            "outputPrice": output_price,
            "inputCacheReadUsdPer1m": cache_read,
            "historyPoints": len((record or {}).get("points") or []),
            "firstSeen": (record or {}).get("firstSeen"),
            "lastSeen": (record or {}).get("lastSeen"),
            "priceHistory": [
                {"date": point[0], "input": point[1], "output": point[2]}
                for point in ((record or {}).get("points") or [])
            ],
            "free": free,
        })
    return {
        "tiers": tiers,
        "inputBasket": input_weekly + _moving_average(input_weekly),
        "outputBasket": output_weekly + _moving_average(output_weekly),
        "activeModels": active_models,
        "tierOrder": tier_order,
    }


def _gpu_from_neocloud(neocloud_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """委托 engine.canonical_metrics，保证图表与 thesis_engine 使用同一每家一票口径。"""
    return neocloud_daily_medians(neocloud_rows)


def _reference_extract(reference_raw: dict[str, Any], orderbook_raw: dict[str, Any], gpu_prices: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    """三源价格对照（按前沿 GPU 分面）+ 合约带 + OTPI 序列与各自的有效日数。"""
    datasets_ref = reference_raw.get("datasets") or {}
    basis_rows: dict[str, list[dict[str, Any]]] = {"H100": [], "H200": [], "B200": []}
    family_map = {"semiComposite": "SemiAnalysis 综合指数", "ornnOcpi": "Ornn 成交指数"}
    for dataset_name, label in family_map.items():
        for row in datasets_ref.get(dataset_name) or []:
            family = str(row.get("series", "")).split()[0]
            if family in basis_rows and isinstance(row.get("indexValue"), (int, float)):
                basis_rows[family].append({
                    "date": row["date"],
                    "series": label,
                    "value": round(float(row["indexValue"]), 4),
                })
    foundry_prices = gpu_prices
    for row in foundry_prices:
        family = str(row.get("series", ""))
        if family in basis_rows and isinstance(row.get("value"), (int, float)):
            basis_rows[family].append({
                "date": row["date"],
                "series": "Neocloud 报价中位",
                "value": round(float(row["value"]), 4),
            })
    # 对照图归一化：截到所有线共存的窗口，各自以共同起点=100 重定基。
    # 绝对水平因口径不同本就不可比；归一化后看的是"相对变化是否同步"（扇形开口=分歧）。
    basis_common_start: dict[str, str] = {}
    for family, rows in basis_rows.items():
        if not rows:
            continue
        by_series: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            by_series.setdefault(row["series"], []).append(row)
        if len(by_series) < 2:
            continue
        starts = {name: min(r["date"] for r in rs) for name, rs in by_series.items()}
        common_start = max(starts.values())
        rebased = []
        for name, rs in by_series.items():
            rs = sorted(rs, key=lambda r: r["date"])
            base = next((r["value"] for r in rs if r["date"] >= common_start), None)
            if not base:
                continue
            for r in rs:
                if r["date"] >= common_start:
                    rebased.append({"date": r["date"], "series": name, "value": round(100 * r["value"] / base, 2)})
        basis_rows[family] = sorted(rebased, key=lambda r: (r["date"], r["series"]))
        basis_common_start[family] = common_start

    contract = [
        {"date": row["date"], "series": name, "value": round(float(row[field]), 3)}
        for row in datasets_ref.get("semiContract1y") or []
        if row.get("series") == "H100-1y"
        for name, field in (("H100 1Y 合约下限", "lowValue"), ("H100 1Y 合约上限", "highValue"))
        if isinstance(row.get(field), (int, float))
    ]
    otpi = [
        {"date": row["date"], "series": f"{row['series']} OTPI", "value": round(float(row["indexValue"]), 4)}
        for row in datasets_ref.get("ornnOtpi") or []
        if isinstance(row.get("indexValue"), (int, float))
    ]

    def _valid_days(rows: list[dict[str, Any]]) -> int:
        return len({row["date"] for row in rows})

    # E2 固定供应商面板指数：Foundry providerPrices，固定成员、起点=100
    import statistics as _statistics
    panel_rows: list[dict[str, Any]] = []
    panel_meta: dict[str, Any] = {"members": {}}
    for family in ("H100", "B200"):
        per_day: dict[str, dict[str, float]] = {}
        for row in foundry_prices:
            if row.get("series") != family:
                continue
            pp = row.get("providerPrices")
            if isinstance(pp, dict):
                day_prices = {str(k): float(v) for k, v in pp.items() if isinstance(v, (int, float)) and v > 0}
                if day_prices:
                    per_day[str(row["date"])] = day_prices
        if len(per_day) < 10:
            continue
        # 从最近端向回搜索最大的连续后缀窗口，使 >=3 家供应商在该窗口内全程报价
        dates_all = sorted(per_day)
        chosen = None
        for start_idx in range(len(dates_all)):
            window = dates_all[start_idx:]
            if len(window) < 10:
                break
            cov_w: dict[str, int] = {}
            for _d in window:
                for prov in per_day[_d]:
                    cov_w[prov] = cov_w.get(prov, 0) + 1
            members_w = sorted(p_ for p_, cnt in cov_w.items() if cnt >= 0.9 * len(window))
            if len(members_w) >= 3:
                chosen = (window, members_w)
                break
        if not chosen:
            continue
        window, members = chosen
        # 窗口起点推进到全体成员均有报价的首日（否则固定面板无法取基期）
        while window and not all(m in per_day[window[0]] for m in members):
            window = window[1:]
        if len(window) < 10:
            continue
        base_date = window[0]
        base_mean = sum(per_day[base_date][m] for m in members) / len(members)
        panel_meta["members"][family] = {"members": members, "windowStart": base_date, "windowDays": len(window)}
        panel_meta.setdefault("annotations", {})[family] = []
        prev_vals: dict[str, float] | None = None
        prev_mean: float | None = None
        for d in window:
            vals_map = {m: per_day[d][m] for m in members if m in per_day[d]}
            if len(vals_map) != len(members):
                continue
            mean_now = sum(vals_map.values()) / len(vals_map)
            # 台阶归因：环比 >5% 的跳变标注最大变动成员（多为单家调价，避免被误读为市场崩盘）
            if prev_mean is not None and prev_mean > 0 and abs(mean_now / prev_mean - 1) > 0.05 and prev_vals:
                movers = sorted(
                    ((m, vals_map[m] / prev_vals[m] - 1) for m in members if m in prev_vals and prev_vals[m] > 0),
                    key=lambda x: abs(x[1]), reverse=True,
                )
                if movers:
                    m, chg = movers[0]
                    panel_meta["annotations"][family].append({
                        "date": d,
                        "label": f"{PROVIDER_DISPLAY.get(m, m)} {chg * 100:+.0f}%",
                    })
            prev_mean, prev_vals = mean_now, vals_map
            panel_rows.append({
                "date": d,
                "series": f"{family} 固定面板",
                "value": round(100 * (mean_now / base_mean), 2),
            })

        # 持久性成员大变动（≥20% 且新价连续站稳 ≥3 天）：即使面板位移 <5% 也要标注——
        # 只标持久台阶，不标 spheron 式两档翻烧饼的日度振荡。
        annotated_dates = {a["date"] for a in panel_meta["annotations"][family]}
        for m in members:
            member_prices = {d: per_day[d][m] for d in window if m in per_day[d]}
            days_sorted = sorted(member_prices)
            i = 1
            while i < len(days_sorted):
                prev_d, cur_d = days_sorted[i - 1], days_sorted[i]
                if prev_d and member_prices[prev_d] > 0:
                    chg = member_prices[cur_d] / member_prices[prev_d] - 1
                    if abs(chg) >= 0.20:
                        head = days_sorted[max(0, i - 3):i]
                        tail = days_sorted[i + 1:i + 6]
                        head_stable = len(head) == 3 and all(
                            abs(member_prices[h] / member_prices[prev_d] - 1) <= 0.10 for h in head
                        )
                        tail_stable = len(tail) == 5 and all(
                            abs(member_prices[t] / member_prices[cur_d] - 1) <= 0.10 for t in tail
                        )
                        # 真台阶 = 稳(≥3天) → 跳(≥20%) → 稳(≥5天)；滤掉 spheron 式两档翻烧饼
                        if head_stable and tail_stable:
                            if cur_d not in annotated_dates:
                                panel_meta["annotations"][family].append({
                                    "date": cur_d,
                                    "label": f"{PROVIDER_DISPLAY.get(m, m)} {chg * 100:+.0f}%",
                                })
                                annotated_dates.add(cur_d)
                            i += 6
                            continue
                i += 1
        panel_meta["annotations"][family].sort(key=lambda a: a["date"])

    return (
        {
            "panelIndex": sorted(panel_rows, key=lambda r: (r["date"], r["series"])),
            "basisH100": sorted(basis_rows["H100"], key=lambda r: (r["date"], r["series"])),
            "basisH200": sorted(basis_rows["H200"], key=lambda r: (r["date"], r["series"])),
            "basisB200": sorted(basis_rows["B200"], key=lambda r: (r["date"], r["series"])),
            "contractBand": sorted(contract, key=lambda r: r["date"]),
            "otpi": sorted(otpi, key=lambda r: (r["date"], r["series"])),
        },
        {
            "basisCommonStart": basis_common_start,
            "orderbookValidDays": _valid_days(orderbook_raw.get("rows") or []),
            "otpiValidDays": _valid_days(otpi),
            "contractPeriods": len({row["date"] for row in contract}),
            "panelMembers": panel_meta["members"],
            "panelAnnotations": panel_meta.get("annotations") or {},
        },
    )


CAPEX_METRIC_LABELS = {
    "capex actual": "资本开支（实际）",
    "PaymentsToAcquirePropertyPlantAndEquipment": "购置固定资产（现金流）",
    "PaymentsToAcquireProductiveAssets": "购置生产性资产（现金流）",
    "capex total incl finance leases": "资本开支（含融资租赁）",
    "capex quarterly": "资本开支（季度）",
    "ttm capex actual net": "资本开支 TTM（净额）",
    "remaining performance obligations": "剩余履约义务（RPO）",
    "cloud backlog": "云订单积压",
    "customer demand exceeds supply": "管理层：需求超过供给",
    "capex short lived assets comment": "管理层：短周期资产说明",
    "cloud revenue including other segments": "云收入（含其他分部）",
    "rd spending": "研发支出",
    "ai cloud capex ttm": "AI 云基建支出（TTM）",
    "ttm capex increase reflects ai investment": "管理层：资本开支增长反映 AI 投入",
}

# 指引类指标按正则生成中文标签，不逐年登记——写死 "fy2026 ..." 会让 FY2027 行
# 回退成机器串，进而使冒烟门的中文正则匹配失败（2026-10 财报季会挂 CI）。
_GUIDANCE_FY_RE = re.compile(r"fy(\d{4})\s+capex\s+guidance(?:\s+previous)?\s+(low|high)$")
_GUIDANCE_CAL_RE = re.compile(r"calendar\s+(\d{4})\s+capex\s+guidance$")


def _capex_metric_label(metric: str) -> str:
    """任何财年/自然年的指引指标都能得到中文标签，年份由数据决定。"""
    m = _GUIDANCE_FY_RE.match(metric)
    if m:
        fy, bound = m.group(1), "下限" if m.group(2) == "low" else "上限"
        prev = "（上调前）" if "previous" in metric else ""
        return f"FY{fy} 指引{bound}{prev}"
    m = _GUIDANCE_CAL_RE.match(metric)
    if m:
        return f"{m.group(1)} 自然年指引"
    return CAPEX_METRIC_LABELS.get(metric, metric)
CAPEX_PERIOD_LABELS = {
    "capex_guidance_revision": "指引修订",
    "management_capacity_comment": "管理层口径（供给）",
    "capacity_comment": "管理层口径",
    "rpo": "订单储备",
    "cloud_context_not_capex": "背景信息（非资本开支）",
    "annual_rd_context_not_capex": "背景信息（非资本开支）",
    "ttm_ai_cloud_infrastructure": "AI 云基建 TTM",
    "q1_2026_total_capex": "2026 Q1（总计）",
    "q1_2026_consolidated_capex": "2026 Q1（合并）",
    "calendar_2026_guidance_after_lease_reclassification": "2026 指引（租赁重分类后）",
}
CAPEX_UNIT_LABELS = {"USD_B": "十亿美元", "CNY_B": "十亿人民币", "evidence_flag": "定性"}


def _capex_display(row: dict[str, Any]) -> dict[str, Any]:
    """把底表的机器格式（XBRL 标签/下划线期间/代码单位）翻译成人话；原始值保留不动。"""
    out = dict(row)
    out["metricLabel"] = _capex_metric_label(str(row.get("metric")))
    out["periodLabel"] = CAPEX_PERIOD_LABELS.get(str(row.get("period")), row.get("period") or "")
    out["unitLabel"] = CAPEX_UNIT_LABELS.get(str(row.get("unit")), row.get("unit") or "")
    if row.get("unit") == "evidence_flag":
        out["valueDisplay"] = "—"
    else:
        value = row.get("value")
        out["valueDisplay"] = f"{value:g}" if isinstance(value, (int, float)) else str(value)
    return out


def _src_entry(raw: dict[str, Any], *keys: str) -> tuple[str, str]:
    """从底表 sources 里取真实抓取 URL 与 sha256（展示层不得写死 URL）。"""
    sources = raw.get("sources") or {}
    url = str(raw.get("sourceUrl") or "")
    sha = ""
    for key in keys:
        node = sources.get(key)
        if not isinstance(node, dict):
            continue
        url = url or str(node.get("url") or "")
        sha = sha or str(node.get("sha256") or node.get("raw_sha256") or "")
    return url, sha


def _links(urls: list[str], sha: str = "") -> dict[str, Any]:
    """多来源渲染成 urls 数组；单来源额外保留 url 兼容旧字段。"""
    seen: list[str] = []
    for u in urls:
        u = str(u or "").strip()
        if u and u not in seen:
            seen.append(u)
    out: dict[str, Any] = {"urls": seen}
    if seen:
        out["url"] = seen[0]
    if sha:
        out["sha256"] = sha
    return out


def build_snapshot(freeze: bool = False, snapshot_dir: Path | None = None) -> dict[str, Any]:
    if not COST_INDEX_PATH.exists():
        raise FileNotFoundError(COST_INDEX_PATH)
    if not OPENROUTER_ACTIVE_PRICE_PATH.exists():
        raise FileNotFoundError(OPENROUTER_ACTIVE_PRICE_PATH)
    if not CAPEX_HISTORY_PATH.exists():
        raise FileNotFoundError(CAPEX_HISTORY_PATH)
    openrouter_raw = json.loads(COST_INDEX_PATH.read_text(encoding="utf-8"))
    active_price_raw = json.loads(OPENROUTER_ACTIVE_PRICE_PATH.read_text(encoding="utf-8"))
    ledger_raw = json.loads(OPENROUTER_LEDGER_PATH.read_text(encoding="utf-8")) if OPENROUTER_LEDGER_PATH.exists() else {}
    reference_raw = json.loads(REFERENCE_PATH.read_text(encoding="utf-8")) if REFERENCE_PATH.exists() else {}
    orderbook_raw = load_dataset_payload(archive_dir=ARCHIVE_ROOT / "orderbook", legacy_path=ORDERBOOK_PATH)
    neocloud_raw = load_dataset_payload(archive_dir=ARCHIVE_ROOT / "neocloud", legacy_path=NEOCLOUD_PATH)
    gpufinder_raw = json.loads(GPUFINDER_PATH.read_text(encoding="utf-8")) if GPUFINDER_PATH.exists() else {}
    gpu_stock_raw = json.loads(GPU_STOCK_PATH.read_text(encoding="utf-8")) if GPU_STOCK_PATH.exists() else {}
    capex_raw = json.loads(CAPEX_HISTORY_PATH.read_text(encoding="utf-8"))
    openrouter = _openrouter_extract(_openrouter_rows(openrouter_raw))
    active_prices = _active_model_price_extract(openrouter["raw"], active_price_raw, ledger_raw)

    neocloud_rows = neocloud_raw.get("rows") or []
    if not neocloud_rows:
        # 价格层已 2026-09-27 起全面切换到 neocloud（非中断性租赁口径）；
        # 缺失时硬失败而非静默回退到 Foundry 旧口径，避免两种口径混用。
        raise FileNotFoundError(f"neocloud 价格数据缺失：{NEOCLOUD_PATH}")
    gpu = _gpu_from_neocloud(neocloud_rows)
    landscape_full = full_landscape(neocloud_rows)
    if freeze:
        # Closed weeks are immutable: apply the snapshot before trim/public_*
        # so the page and the public files read exactly the same frozen values.
        apply_weekly_freezes(
            landscape_full,
            snapshot_dir=snapshot_dir if snapshot_dir is not None else INDEX_SNAPSHOT_DIR,
        )
    # 供给端三图：GrabGPU（provider 在库口径）为主源，GPU Finder 只补切换日之前的历史。
    feed_switch, scarcity, listed_gap, breadth = _supply_datasets(gpu_stock_raw, gpufinder_raw)
    capex = [_capex_display(row) for row in sorted(capex_raw.get("rows") or [], key=lambda r: (r["date"], r["company"]), reverse=True)]

    generated_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    # ---- 真实抓取 URL 与 sha256 一律从底表取，展示层不得写死 ----
    neocloud_url, neocloud_sha = _src_entry(neocloud_raw, "dataset")
    if not neocloud_sha:
        neocloud_sha = str(neocloud_raw.get("sourceSha256") or "")
    ref_sources = reference_raw.get("sources") or {}
    ob_sources = orderbook_raw.get("sources") or {}

    def _ref_url(*keys: str) -> str:
        for k in keys:
            node = ref_sources.get(k)
            if isinstance(node, dict) and node.get("url"):
                return str(node["url"])
        return ""

    def _ref_sha(*keys: str) -> str:
        for k in keys:
            node = ref_sources.get(k)
            if isinstance(node, dict) and (node.get("sha256") or node.get("raw_sha256")):
                return str(node.get("sha256") or node.get("raw_sha256"))
        return ""

    BASIS_URLS = [u for u in [_ref_url("semianalysis_public"), _ref_url("ornn_ocpi"), neocloud_url] if u]
    BASIS_SHA = " ".join(x for x in [_ref_sha("semianalysis_public"), _ref_sha("ornn_ocpi"), neocloud_sha] if x)
    CONTRACT_URL = _ref_url("semianalysis_public")
    OTPI_URL = _ref_url("ornn_otpi")
    ORDERBOOK_URLS = [u for u in [(ob_sources.get(k) or {}).get("url", "") for k in ob_sources] if u]
    _gf = gpufinder_raw.get("sources") or {}
    GFINDER_URLS = [str(v.get("url")) for v in _gf.values() if isinstance(v, dict) and v.get("url")]
    GFINDER_SHA = " ".join(str(v.get("sha256")) for v in _gf.values() if isinstance(v, dict) and v.get("sha256"))
    STOCK_URLS = [u for u in [str(gpu_stock_raw.get("sourceUrl") or "")] if u]
    STOCK_SHA = str(gpu_stock_raw.get("sourceSha256") or "")
    STOCK_CAPTURED = str(gpu_stock_raw.get("capturedAt") or "")[:16].replace("T", " ")

    # CAPEX：每行自带一手披露链接，来源区必须能点开
    capex_urls = [r["source_url"] for r in (capex_raw.get("rows") or []) if r.get("source_url")]
    capex_sha = " ".join(
        str(v.get("sha256")) for v in (capex_raw.get("sources") or {}).values()
        if isinstance(v, dict) and v.get("sha256")
    )
    _cov = capex_raw.get("cacheCoverage") or {}
    capex_cache_txt = "、".join(
        f"{k} 最新 {v.get('latestDate')}（滞后 {v.get('ageDays')} 天）" for k, v in sorted(_cov.items())
    ) or "无缓存记录"
    capex_quality = capex_raw.get("quality") or []
    if capex_quality:
        capex_cache_txt += f"；本期 {len(capex_quality)} 家上游失败，全部来自缓存"

    # 家数一律从数据推导：全域家数 vs 最新日实际参与家数
    n_providers_all = len({str(r.get("provider")) for r in (neocloud_rows or []) if r.get("provider")})
    _gpu_latest: dict[str, dict[str, Any]] = {}
    for r in gpu["prices"]:
        cur = _gpu_latest.get(r["series"])
        if cur is None or r["date"] > cur["date"]:
            _gpu_latest[r["series"]] = r
    latest_prov_counts = "、".join(
        f"{k} {v.get('providerCount')} 家" + ("（偶数家，中位为两家均值）" if v.get("medianSynthetic") else "")
        for k, v in sorted(_gpu_latest.items())
    )
    dated_rows = (
        openrouter["volume"] + openrouter["composition"]
        + gpu["prices"] + scarcity + active_prices["tiers"]
    )
    ref_datasets, ref_meta = _reference_extract(reference_raw, orderbook_raw, gpu["prices"])
    snapshot = {
        "meta": {
            "generatedAt": generated_at,
            "minDate": min(row["date"] for row in dated_rows),
            "maxDate": max(row["date"] for row in dated_rows),
        },
        "datasets": {
            "openrouterVolume": openrouter["volume"],
            "openrouterComposition": openrouter["composition"],
            "openrouterDisclosure": openrouter["disclosure"],
            "activePriceTiers": active_prices["tiers"],
            "activeInputBasket": active_prices["inputBasket"],
            "activeOutputBasket": active_prices["outputBasket"],
            "activeModels": active_prices["activeModels"],
            "activeTierOrder": active_prices["tierOrder"],
            "gpuPrice": gpu["prices"],
            "gpuPriceAnnotations": gpu["annotations"],
            "gpuPremium": gpu["premium"],
            "scarcity": sorted(scarcity, key=lambda r: (r["date"], r["series"])),
            "listedGap": sorted(listed_gap, key=lambda r: (r["date"], r["series"])),
            "breadth": sorted(breadth, key=lambda r: (r["date"], r["series"])),
            "priceChangeCounts": _price_change_counts(active_price_raw, active_prices.get("activeModels") or []),
            "capexQuarterly": _capex_quarterly(capex)[0],
            "capex": capex,
        },
        "sources": {
            "openrouter": {
                "label": "OpenRouter 公开模型排行榜",
                **_links([_src_entry(openrouter_raw, "openrouter")[0]], _src_entry(openrouter_raw, "openrouter")[1]),
                "definition": openrouter_raw["method"]["volume"],
            },
            "openrouterComposition": {
                "label": "OpenRouter public weekly named-model composition",
                **_links([_src_entry(openrouter_raw, "openrouter")[0]], _src_entry(openrouter_raw, "openrouter")[1]),
                "definition": "Each weekly column independently stacks every model disclosed by the public chart plus Others. Segment height is share of that week's total token volume. Columns are not connected, so a model missing from another week is never treated as zero usage.",
            },
            "activePrice": {
                "label": "OpenRouter 公开周榜 + 模型列表 + OpenRouterList 价格史",
                **_links(
                    [
                        (active_price_raw.get("sources") or {}).get("models", {}).get("url", ""),
                        (active_price_raw.get("sources") or {}).get("history", {}).get("url", ""),
                    ],
                    " ".join(
                        x for x in [
                            (active_price_raw.get("sources") or {}).get("models", {}).get("sha256", ""),
                            (active_price_raw.get("sources") or {}).get("history", {}).get("sha256", ""),
                        ] if x
                    ),
                ),
                "definition": "Weekly named-model token volume is mapped through OpenRouter canonical slugs to OpenRouterList change-point prices. Free models are zero only when explicitly marked :free; Others and unmapped models remain Unknown. Weighted rates describe visible listed-price exposure, not realized spend, because public token volume is not split into input and output.",
            },
            "gpuPrice": {
                "label": f"gpurentalprices 供应商逐日验证数据集（CC BY 4.0）· 数据集全域 {n_providers_all} 家",
                **_links([neocloud_url], neocloud_sha),
                "definition": f"正规 on-demand 挂牌价（on-demand/secure，剔除 community/spot/serverless）。聚合顺序：先对每家供应商当日多条报价取中位（每家一票），再对各家取中位，因此中位数恒等于一家真实供应商的报价；家数为偶数时中位是两家均值（页面上标 ⚠）。最新参与家数：{latest_prov_counts}。含 min–max 区间与 30 日均线。2026-09-27 起替代 Foundry Signals（口径断点）。",
            },
            "gpuPremium": {
                "label": "由上述供应商中位价推导",
                **_links([neocloud_url], neocloud_sha),
                "definition": "Rolling 30-day median of H200/H100 and B200/H100 daily rental-price ratios. A value above 1 means a premium to H100.",
            },
            "scarcity": {
                "label": f"GrabGPU 逐日在库快照（grabgpu.com）· 最近抓取 {STOCK_CAPTURED} UTC",
                **_links(STOCK_URLS, STOCK_SHA),
                "definition": (
                    "有报价的 provider 中，当前报告有库存的占比（分母只算状态已知的 provider）。"
                    f"切换日 {feed_switch or '—'} 之前的历史点用 GPU Finder 的 availabilityByProvider 按同一公式现算，"
                    "所以两段是同一条公式、不同 provider 池（旧 19 家 / 新 29 家，状态已知 15 家）；"
                    "跨池比较只看形状与转折，不看绝对高度。2026-11-01→11-19 链路停摆无观测，图上用虚线连接并标注，虚线不代表测量值。"
                ),
            },
            "listedGap": {
                "label": "GrabGPU 报价 vs 在库价差",
                **_links(STOCK_URLS, STOCK_SHA),
                "definition": f"最低在库价 ÷ 最低报价 − 1（与 GPU Finder 同名指标公式一致，{feed_switch or '接入日'} 起改由 GrabGPU 每日产出）。市场越紧，最低报价越可能是没有库存的虚价，该差值越大。",
            },
            "breadth": {
                "label": "GrabGPU 供应商广度（切换前为 GPU Finder）",
                **_links(STOCK_URLS, STOCK_SHA),
                "definition": f"报告在库库存的 provider 家数（同一 provider 多条报价只算一次）。2026-10-11 起放弃‘目录挂牌家数’，{feed_switch or '接入日'} 起统一为‘有库存的 provider 数’——价格上行+家数增加=供给在响应；价格上行+家数减少=实质性紧缩。",
            },
            "capex": {
                "label": "SEC companyfacts + 各公司官方业绩披露（原始单位，不插值）",
                **_links(capex_urls, capex_sha),
                "definition": f"季度与事件频率观测保留来源单位、不插值。共 {len(capex_urls)} 个一手披露链接（SEC EDGAR / 投资者关系页），表中每行均可回溯。缓存覆盖：{capex_cache_txt}。",
            },
        },
    }
    snapshot["datasets"].update(ref_datasets)
    snapshot["meta"].update(ref_meta)
    snapshot["meta"]["panelAnnotations"] = ref_meta.get("panelAnnotations") or {}
    _cq, _cg = _capex_quarterly(snapshot["datasets"].get("capex") or [])
    snapshot["meta"]["capexGuidance"] = _cg
    snapshot["meta"]["providerUniverse"] = n_providers_all
    _vol = [r for r in snapshot["datasets"].get("openrouterVolume", []) if r.get("series") == "Weekly tokens"]
    if len(_vol) >= 3 and _vol[0]["value"] > 0:
        # 残周在图上与倍数口径里都必须剔除（尺子见 week_quality，与时钟共用），
        # 否则角标说 ×24 而曲线从 0.75T 起步，自相矛盾。
        _vol_sorted = sorted(_vol, key=lambda r: r["date"])
        _kept, _dropped = drop_partial_first_week(_vol_sorted, "value")
        if _dropped:
            snapshot["datasets"]["openrouterVolume"] = [
                r for r in snapshot["datasets"]["openrouterVolume"] if r.get("date") != _dropped
            ]
        _base = _kept[0]
        _ratio = _kept[-1]["value"] / _base["value"]
        snapshot["meta"]["volumeYoYLabel"] = f"自首个完整周（{_base['date']}起）×{_ratio:.0f}"
        snapshot["meta"]["volumePartialWeekDropped"] = _dropped
    snapshot["meta"]["scarcityValidDays"] = len({r["date"] for r in scarcity})
    snapshot["meta"]["gapValidDays"] = len({r["date"] for r in listed_gap})
    snapshot["meta"]["supplySwitch"] = feed_switch or ""
    snapshot["meta"]["supplyPointsSinceSwitch"] = len(
        {r["date"] for r in scarcity if feed_switch and r["date"] >= feed_switch}
    )
    snapshot["meta"]["supplyFeed"] = (
        f"GrabGPU provider 在库占比（{feed_switch} 起）" if feed_switch else "GPU Finder 实例数加权（历史）"
    )
    snapshot["events"] = _load_industry_events()
    snapshot["gpuLandscape"] = trim_landscape(landscape_full)
    snapshot["meta"]["landscapeAsOf"] = landscape_full["asOf"]
    snapshot["meta"]["methodologyVersion"] = landscape_full["methodologyVersion"]
    snapshot["meta"]["executiveSummary"] = _executive_summary(snapshot)
    # 全局时间轴纪律：周频/日频序列不早于 OpenRouter 用量窗口起点（52 周滚动）。
    # 例外：季度/事件频率数据（官方披露、合约调查）绝不能跟着周窗口走——
    # 它们永远追不上 52 周滚动窗口，会被逐周静默删行（CAPEX 溯源表曾只剩 57 天余量）。
    _WINDOW_EXEMPT = {"capex", "capexQuarterly", "contractBand"}
    _or_rows = snapshot["datasets"].get("openrouterVolume") or []
    if _or_rows:
        _or_min = min(str(r.get("date", "")) for r in _or_rows)
        for _key, _rows in list(snapshot["datasets"].items()):
            if _key in _WINDOW_EXEMPT:
                continue
            if (
                isinstance(_rows, list)
                and _rows
                and all(isinstance(r, dict) and "date" in r for r in _rows)
            ):
                _kept = [r for r in _rows if str(r.get("date", "")) >= _or_min]
                if _kept:
                    snapshot["datasets"][_key] = _kept
        snapshot["meta"]["minDate"] = _or_min
    # 订单簿：同一平台当日含多个 GPU 家族行，需按 (日期, 平台) 求和后再成序列，
    # 否则同一日期的多个点会被连线成锯齿（2026-09-27 修复）。
    _ob_agg: dict[tuple[str, str], int] = {}
    for row in (orderbook_raw.get("rows") or []):
        day = row.get("date")
        offers = row.get("offerCount")
        if not day or not isinstance(offers, int):
            continue
        key = (str(day), str(row.get("source", "unknown")))
        _ob_agg[key] = _ob_agg.get(key, 0) + offers
    snapshot["datasets"]["orderbookDepth"] = sorted(
        (
            {"date": day, "series": source, "value": total}
            for (day, source), total in _ob_agg.items()
        ),
        key=lambda r: (r["date"], r["series"]),
    )
    snapshot["sources"].update({
        "basisH100": {**_links(BASIS_URLS, BASIS_SHA), "label": "H100 三源价格对照", "definition": "同一 GPU 家族下三种口径并列：供应商报价中位、综合现货-合约指数、成交加权指数。口径不同，仅作交叉对照，不构成同质序列。"},
        "basisH200": {**_links(BASIS_URLS, BASIS_SHA), "label": "H200 两源价格对照（SemiAnalysis 无公开 H200 指数）", "definition": "口径同上（H200 无 SemiAnalysis 公开指数，为两源对照）。Neocloud 与 Ornn 可能方向分歧，分歧本身是证据而非噪声。"},
        "basisB200": {**_links(BASIS_URLS, BASIS_SHA), "label": "B200 三源价格对照", "definition": "口径同上。"},
        "contractBand": {**_links([CONTRACT_URL], _ref_sha("semianalysis_public")), "label": "SemiAnalysis H100 1Y 合约调查区间", "definition": "月度调查的25-75分位合约价区间，半年期阶梯展示。许可：公开页引用需署名。"},
        "orderbookDepth": {**_links(ORDERBOOK_URLS, " ".join(str(v.get("sha256")) for v in ob_sources.values() if isinstance(v, dict) and v.get("sha256"))), "label": "GPU 订单簿逐源观测", "definition": "gpuperhour/vast 为逐条报价 offers、runpod 为型号挂牌 types，单位语义不同故分序列展示不合并。时点观测，<10 有效日只画点不连线。"},
        "otpi": {**_links([OTPI_URL], _ref_sha("ornn_otpi")), "label": "Ornn OTPI 已实现 token 价", "definition": "按 lab 的成交加权 token 实现价（USD/Mtok），免费层滚动窗口每日快照累积。许可：Ornn 免费层署名引用。"},
        "top5Share": {**_links([_src_entry(openrouter_raw, "openrouter")[0]], _src_entry(openrouter_raw, "openrouter")[1]), "label": "OpenRouter 公开周榜（Top-5 派生）", "definition": "每周公开榜单里最新 Top-5 模型各自的用量占比走势。看的是排名与份额的稳定性：曲线频繁交叉=头部不稳。"},
        "priceChanges": {**_links([(active_price_raw.get("sources") or {}).get("models", {}).get("url", "")], (active_price_raw.get("sources") or {}).get("models", {}).get("sha256", "")), "label": "OpenRouter 模型牌价调价点（change-point 账本）", "definition": "头部模型牌价近 4 周被修改的次数（来自我们记录的调价点账本）。高频调价=定价试探/竞争响应，是'价格战'的直接痕迹。"},
        "panelIndex": {**_links([neocloud_url], neocloud_sha), "label": "固定供应商面板指数", "definition": "从 34 家供应商数据集取窗口内持续在架成员（覆盖率≥90%），按非中断性租赁价计算成员均值，起点=100；成员当日缺价即断点。消除供应商构成漂移，是供给价格的首选趋势证据。橙色虚线标注 = 固定成员里当日环比跳变最大的那一家（如「Together AI −50%」，同规格单家调价，非市场整体事件）；台阶来自成员个体动作，判断趋势请看均线。"},
    })
    _pm = snapshot["meta"].get("panelMembers") or {}
    if _pm:
        _member_txt = "；".join(
            f"{gpu}（{len(info.get('members') or [])} 家）：" + "、".join(PROVIDER_DISPLAY.get(m, m) for m in (info.get("members") or []))
            for gpu, info in _pm.items()
        )
        snapshot["sources"]["panelIndex"]["definition"] += " 当前成员：" + _member_txt

    # ── Phase 3 high-signal free datasets (Line A / B / C) ────────────────────
    def _load_opt(path: Path) -> dict[str, Any]:
        try:
            return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        except (OSError, json.JSONDecodeError):
            return {}

    tw_raw = _load_opt(TAIWAN_SUPPLY_PATH)
    ep_raw = _load_opt(EPOCH_PATH)
    ep_dc_raw = _load_opt(EPOCH_DC_PATH)
    sec_sc_raw = _load_opt(SEC_SUPPLY_PATH)
    avail_multi_raw = _load_opt(GPU_AVAIL_MULTI_PATH)
    ix_raw = _load_opt(INFERENCEX_PATH)
    fr_raw = _load_opt(FRED_PATH)
    tb_raw = _load_opt(THROUGHPUT_PATH)
    credit_raw = _load_opt(CREDIT_FINANCING_PATH)
    neocloud_debt_raw = _load_opt(NEOCLOUD_DEBT_PATH)
    eco_raw = _load_opt(ECOSYSTEM_PROXIES_PATH)
    eia_perm_raw = _load_opt(EIA_GRID_PERMITTING_PATH)
    mem_prices_raw = _load_opt(MEMORY_PRICES_PATH)
    mem_archive_raw = _load_opt(MEMORY_ARCHIVE_PATH)
    if not isinstance(mem_archive_raw, list):
        mem_archive_raw = []
    frozen_gpu_hist = load_frozen_gpu_history(FROZEN_GPU_HISTORY_PATH)
    thesis_raw = _load_opt(THESIS_PATH)

    # ── Line A canonical payloads ─────────────────────────────────────────────
    tw_composite_stocks = [
        s for s in (tw_raw.get("stocks") or [])
        if isinstance(s, dict) and s.get("inComposite", True) is True
    ]
    tw_payload = {
        "fetchedAt": tw_raw.get("fetchedAt"),
        "refreshStatus": tw_raw.get("refreshStatus"),
        "lastDataDate": tw_raw.get("lastDataDate"),
        "latestCompositeMonth": tw_raw.get("latestCompositeMonth"),
        "completeMonthCutoff": tw_raw.get("completeMonthCutoff"),
        "earlyPrintCount": tw_raw.get("earlyPrintCount", 0),
        "attribution": tw_raw.get("attribution"),
        "summary": tw_raw.get("summary") or {},
        "gmExpansionBreadth": tw_raw.get("gmExpansionBreadth") or {},
        "links": tw_raw.get("links") or [],
        "stocks": tw_composite_stocks,
        "companies": tw_composite_stocks,
        "referenceStocks": tw_raw.get("referenceStocks") or [],
        "compositeMonthly": tw_raw.get("compositeMonthly") or [],
    }
    ep_shipments = epoch_quarterly_shipments(ep_raw) if ep_raw else {}
    ep_dc_payload = {
        "fetchedAt": ep_dc_raw.get("fetchedAt"),
        "asOfDate": ep_dc_raw.get("asOfDate"),
        "pipeline18mCutoffDate": ep_dc_raw.get("pipeline18mCutoffDate"),
        "totalCampusCount": ep_dc_raw.get("totalCampusCount"),
        "scopeNote": ep_dc_raw.get("scopeNote"),
        "attribution": ep_dc_raw.get("attribution"),
        "summary": ep_dc_raw.get("summary") or {},
        "topOwners": ep_dc_raw.get("topOwners") or [],
        "quarterlySeries": ep_dc_raw.get("quarterlySeries") or [],
    } if ep_dc_raw else {}
    sec_sc_payload = {
        "fetchedAt": sec_sc_raw.get("fetchedAt"),
        "lastDataDate": sec_sc_raw.get("lastDataDate"),
        "attribution": sec_sc_raw.get("attribution"),
        "summary": sec_sc_raw.get("summary") or {},
        "inventoryTab": sec_sc_raw.get("inventoryTab") or {},
        "equipmentTab": sec_sc_raw.get("equipmentTab") or {},
    } if sec_sc_raw else {}
    line_a_v5 = build_line_a_v5_extensions(
        credit_raw,
        ep_dc_raw,
        sec_sc_raw,
        eia_permitting_raw=eia_perm_raw,
        memory_prices_raw=mem_prices_raw,
        memory_archive_raw=mem_archive_raw,
    )
    if sec_sc_payload:
        sec_sc_payload["bullwhipTab"] = line_a_v5["bullwhipTab"]
    mismatch_payload = silicon_to_power_mismatch(ep_shipments, ep_dc_payload) if (ep_shipments and ep_dc_payload) else {}
    line_a_stance = evaluate_line_a_stance(tw_payload, ep_shipments, ep_dc_payload, sec_sc_payload, mismatch_payload)

    snapshot["datasets"]["taiwanSupplyChain"] = tw_payload
    snapshot["datasets"]["epochShipments"] = ep_shipments
    snapshot["datasets"]["epochDataCenters"] = ep_dc_payload
    snapshot["datasets"]["secSupplyChain"] = sec_sc_payload
    snapshot["datasets"]["siliconPowerMismatch"] = mismatch_payload
    snapshot["datasets"]["gridStartsMomentum"] = line_a_v5["gridStartsMomentum"]
    snapshot["datasets"]["a3GridPermitting"] = line_a_v5["a3GridPermitting"]
    snapshot["datasets"]["a3PhysicalFriction"] = line_a_v5["a3PhysicalFriction"]
    snapshot["datasets"]["a4MemorySpreadAudit"] = line_a_v5["a4MemorySpreadAudit"]
    snapshot["datasets"]["a6MemoryPriceDesk"] = line_a_v5["a6MemoryPriceDesk"]
    snapshot["datasets"]["lineAStance"] = line_a_stance
    snapshot["datasets"]["fredPower"] = fred_power_summary(fr_raw) if fr_raw else {}

    # ── Line B canonical payloads ─────────────────────────────────────────────
    b1_desk = neocloud_b1_pricing_desk(
        neocloud_rows,
        contract_rows=(reference_raw.get("datasets") or {}).get("semiContract1y") or [],
    )
    b2_basis = neocloud_b2_basis_and_term_structure(neocloud_rows, reference_raw, b1_desk)
    b3_avail = line_b3_availability_and_orderbook(avail_multi_raw, gpu_stock_raw, orderbook_raw)
    b4_b5 = line_b4_b5_hyperscaler(
        capex_raw,
        snapshot["datasets"].get("capexQuarterly") or [],
        snapshot["meta"].get("capexGuidance") or [],
    )
    line_b_stance = evaluate_line_b_stance(b1_desk, b2_basis, b3_avail, b4_b5)

    snapshot["datasets"]["b1PricingDesk"] = b1_desk
    snapshot["datasets"]["b2Basis"] = b2_basis
    snapshot["datasets"]["b3Availability"] = b3_avail
    snapshot["datasets"]["b4b5Hyperscaler"] = b4_b5
    b6_credit = line_b6_credit_financing(credit_raw, neocloud_debt_raw)
    snapshot["datasets"]["b6Credit"] = b6_credit
    snapshot["datasets"]["frozenGpuHistory"] = frozen_gpu_hist
    snapshot["datasets"]["lineBStance"] = line_b_stance
    snapshot["datasets"]["capexFinancials"] = b4_b5.get("financials") or (capex_raw.get("financials") or [])
    snapshot["datasets"]["officialEvents"] = capex_raw.get("officialEvents") or []
    snapshot["meta"]["capexGuidance"] = b4_b5.get("guidance") or (snapshot["meta"].get("capexGuidance") or [])

    # ── Line C canonical payloads ─────────────────────────────────────────────
    c1_scissors = line_c1_scissors_and_otpi(reference_raw)
    c2_prof = line_c2_dynamic_profitability(ix_raw, ledger_raw, openrouter_raw, b1_desk) if ix_raw else {}
    c3_barbell = line_c3_volume_spend_barbell(openrouter_raw, ledger_raw)
    c4_rev_roi = line_c4_revisions_and_app_roi(
        ledger_raw or (active_price_raw.get("data") or {}),
        active_prices.get("activeModels") or [],
        capex_raw,
    )
    line_c_v5 = build_line_c_v5_extensions(openrouter_raw, ledger_raw, reference_raw, c3_barbell)
    line_c_stance = evaluate_line_c_stance(
        c1_scissors,
        c2_prof,
        c3_barbell,
        c4_rev_roi,
        deflation_waterfall=line_c_v5["c3DeflationWaterfall"],
    )

    # ── Line B v5 extensions (needs c2_prof for 4-vintage cannibalization) ────
    as_of_iso = str(snapshot["meta"].get("landscapeAsOf") or snapshot["meta"].get("maxDate") or "")[:10] or None
    line_b_v5 = build_line_b_v5_extensions(
        capex_raw,
        b1_desk,
        b2_basis,
        c2_prof,
        ix_raw,
        ledger_raw,
        ep_dc_raw,
        as_of_date=as_of_iso,
    )
    snapshot["datasets"]["depreciationCliff"] = line_b_v5["depreciationCliff"]
    snapshot["datasets"]["vintageCannibalization"] = line_b_v5["vintageCannibalization"]
    snapshot["datasets"]["b5RoleFlips"] = line_b_v5["b5RoleFlips"]

    snapshot["datasets"]["c1Scissors"] = c1_scissors
    snapshot["datasets"]["c2Profitability"] = c2_prof
    snapshot["datasets"]["c3SpendBarbell"] = c3_barbell
    snapshot["datasets"]["c3DeflationWaterfall"] = line_c_v5["c3DeflationWaterfall"]
    snapshot["datasets"]["impliedSpendMomentum"] = line_c_v5["impliedSpendMomentum"]
    snapshot["datasets"]["c4RevisionsRoi"] = c4_rev_roi
    snapshot["datasets"]["c4cEcosystem"] = line_c4c_ecosystem_proxies(eco_raw)
    snapshot["datasets"]["c4dVcFundingTide"] = line_c_v5["c4dVcFundingTide"]
    snapshot["datasets"]["lineCStance"] = line_c_stance
    snapshot["datasets"]["coverage"] = build_coverage_payload(
        root=ROOT,
        generated_at=snapshot["meta"].get("generatedAt"),
    )
    snapshot["datasets"]["transitions"] = build_transitions_ledger(credit_analysis=b6_credit)
    snapshot["datasets"]["inferenceMargin"] = inference_margin_cushion(
        neocloud_rows,
        tb_raw,
        (reference_raw.get("datasets") or {}).get("ornnOtpi") or [],
        ledger_raw or active_price_raw,
    )
    snapshot["meta"]["lineStances"] = {
        "lineA": {"state": line_a_stance.get("state"), "stateZh": line_a_stance.get("stateZh"), "tone": line_a_stance.get("tone")},
        "lineB": {"state": line_b_stance.get("state"), "stateZh": line_b_stance.get("stateZh"), "tone": line_b_stance.get("tone")},
        "lineC": {"state": line_c_stance.get("state"), "stateZh": line_c_stance.get("stateZh"), "tone": line_c_stance.get("tone")},
    }
    if thesis_raw:
        # Index clocks by short key for easy frontend consumption
        clocks_by_key = {}
        for ck in thesis_raw.get("clocks") or []:
            cid = str(ck.get("clock_id") or "")
            short = {
                "supply_price": "supply",
                "capacity": "capacity",
                "demand_unit_economics": "demand",
                "commitment_monetization": "commitment",
            }.get(cid, cid)
            clocks_by_key[short] = ck
        snapshot["meta"]["thesis"] = {
            "generatedAt": thesis_raw.get("generatedAt"),
            "clocks": clocks_by_key,
            "whatChanged": thesis_raw.get("whatChanged") or {},
        }

    # ── Cross-line v5 synthesis: Sandbox (S1 + S4) & Summary (D1 Dual-Horizon) ──
    line_a_bundle = {
        "taiwanSupplyChain": tw_payload,
        "secSupplyChain": sec_sc_payload,
        "siliconPowerMismatch": mismatch_payload,
        "gridStartsMomentum": line_a_v5["gridStartsMomentum"],
        "a3GridPermitting": line_a_v5["a3GridPermitting"],
        "a3PhysicalFriction": line_a_v5["a3PhysicalFriction"],
        "a4MemorySpreadAudit": line_a_v5["a4MemorySpreadAudit"],
        "a6MemoryPriceDesk": line_a_v5["a6MemoryPriceDesk"],
    }
    line_b_bundle = {
        "b1PricingDesk": b1_desk,
        "b2Basis": b2_basis,
        "b3Availability": b3_avail,
        "b4b5Hyperscaler": b4_b5,
        "b6Credit": b6_credit,
        "depreciationCliff": line_b_v5["depreciationCliff"],
        "vintageCannibalization": line_b_v5["vintageCannibalization"],
        "b5RoleFlips": line_b_v5["b5RoleFlips"],
    }
    line_c_bundle = {
        "stance": line_c_stance,
        "c1Scissors": c1_scissors,
        "c2Profitability": c2_prof,
        "c3SpendBarbell": c3_barbell,
        "c3DeflationWaterfall": line_c_v5["c3DeflationWaterfall"],
        "impliedSpendMomentum": line_c_v5["impliedSpendMomentum"],
        "c4dVcFundingTide": line_c_v5["c4dVcFundingTide"],
    }
    sandbox_v5 = build_sandbox_v5_extensions(
        sec_supply_chain_raw=sec_sc_raw,
        taiwan_supply_raw=tw_payload,
        line_a=line_a_bundle,
        line_b=line_b_bundle,
        line_c=line_c_bundle,
        capex_raw=capex_raw,
        as_of_date=as_of_iso,
    )
    snapshot["datasets"]["scarcityTransferMatrix"] = sandbox_v5["scarcityTransferMatrix"]
    snapshot["datasets"]["earningsFalsificationScorecard"] = sandbox_v5["earningsFalsificationScorecard"]
    snapshot["meta"]["dualHorizon"] = build_summary_dual_horizon(
        line_a=line_a_bundle,
        line_b=line_b_bundle,
        line_c=line_c_bundle,
        summary={"thesis": snapshot["meta"].get("thesis") or {}},
        neocloud_rows=neocloud_rows,
    )
    return snapshot


THESIS_PATH = ROOT / "tracker_data" / "thesis_states" / "latest-thesis-state.json"
CLOCK_LABELS = {
    "supply_price": "Supply Price 供给价格",
    "capacity": "Capacity 供给深度",
    "demand_unit_economics": "Demand 需求与单位经济",
    "commitment_monetization": "Commitment 投入与变现",
}
CLOCK_STATE_CLASS = {
    "Unobservable": "st-unobservable",
    "Observing": "st-observing",
    "Trend": "st-trend",
    "Inflection Watch": "st-watch",
    "Confirmed": "st-confirmed",
}


def _clock_key_metric(clock: dict[str, Any]) -> str:
    metrics = clock.get("metrics", {})
    cid = clock.get("clock_id")
    if cid == "supply_price":
        parts = []
        for panel_id, value in sorted((metrics.get("frontierPanels") or {}).items()):
            if value.get("change90dPct") is not None and str(panel_id).split(":")[0] in ("semi", "ornn"):
                sign = "+" if value["change90dPct"] >= 0 else ""
                parts.append(f"{panel_id} 90D {sign}{value['change90dPct']}%")
        return " · ".join(parts[:3]) if parts else "面板变化待积累"
    if cid == "capacity":
        return f"订单簿 {metrics.get('depthValidDates', 0)} 有效日 · 最新 offers {metrics.get('latestTotalOffers')}"
    if cid == "demand_unit_economics":
        return f"{metrics.get('completeWeeks', 0)} 完整周 · 近90日降价模型 {metrics.get('recentPriceCutModels', 0)}"
    return f"{metrics.get('companiesWith3ConsecutiveQuarters', 0)}/{metrics.get('companiesCovered', 0)} 家公司达3连续季度（单季口径·最长 {metrics.get('maxConsecutiveQuarters', 0)} 个）"


def _capex_quarterly(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """委托 engine.canonical_metrics，保证 CAPEX 季度与指引口径在引擎与页面间唯一。"""
    return capex_quarterly_and_guidance(rows)


def _price_change_counts(active_price_raw: dict[str, Any], active_models: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """头部模型调价点计数：近 4 周 + 累计（change-point 账本）——定价试探频率的直接证据。"""
    history = ((active_price_raw.get("data") or {}).get("history")) or {}
    cutoff = (datetime.now(timezone.utc).date() - timedelta(days=28)).toordinal()
    out = []
    for model in active_models:
        base = str(model.get("baseId") or model.get("rankId") or "")
        entry = history.get(base) or history.get(base.split(":")[0]) or {}
        recent = 0
        for point in entry.get("points") or []:
            try:
                if date.fromisoformat(str(point[0])[:10]).toordinal() >= cutoff:
                    recent += 1
            except Exception:
                continue
        out.append({
            "name": str(model.get("name") or base).split(" (")[0],
            "recent4w": recent,
            "total": int(model.get("historyPoints") or 0),
        })
    return sorted(out, key=lambda r: -r["recent4w"])


def _kpi_html(rows: list[dict[str, Any]], unit: str, backfillable: bool = False) -> str:
    """积累期（<10 有效日）用 KPI 卡替代图：大数字 + 进度条，不画坐标轴。"""
    if not rows:
        return ""
    days = len({r["date"] for r in rows})
    latest_day = max(r["date"] for r in rows)
    latest = {r["series"]: r for r in rows if r["date"] == latest_day}
    # 计数类指标不带小数（曾渲染成"22.0 家"）
    fmt = (lambda v: f"{v:.0f}{unit}") if unit.strip().endswith("家") else (lambda v: f"{v:.1f}{unit}")
    cards = "".join(
        f'<div class="kpi"><div class="kpi-value">{fmt(row["value"])}</div><div class="kpi-label">{series}</div></div>'
        for series, row in sorted(latest.items())
    )
    # 上游保留 7 天滚动窗口的指标，每次入库会把窗口内所有日子一并落盘（可回补）；
    # 快照类指标只看得到当天（缺口真的不可回填）。两者不能共用一句话。
    tail = "（上游保留 7 天滚动窗口，每次入库一并落盘）" if backfillable else "（当天快照指标，缺口不可回填）"
    return (
        f'<div class="kpi-row">{cards}</div>'
        f'<div class="kpi-progress"><div class="kpi-bar" style="width:{min(100, days * 10)}%"></div></div>'
        f'<div class="kpi-note">积累中 {days}/10 天——攒够后自动画趋势线{tail}</div>'
    )


def _clocks_section() -> str:
    try:
        report = json.loads(THESIS_PATH.read_text(encoding="utf-8"))
        clocks = report.get("clocks") or []
    except (OSError, json.JSONDecodeError):
        return ""
    if not clocks:
        return ""
    cards = []
    for clock in clocks:
        state = clock.get("state", "Unobservable")
        direction = clock.get("direction")
        badge = state if not direction else f"{state} · {direction}"
        watch = clock.get("watch", {})
        watch_lines = []
        for wname in ("loosening", "intensifying"):
            w = watch.get(wname) or {}
            label = "松动" if wname == "loosening" else "紧缩"
            mark = "✔" if w.get("triggered") else "✘"
            watch_lines.append(f"<b>{label} Watch {mark}</b>")
            for cond in w.get("conditions") or []:
                cond_mark = "✔" if cond.get("met") else "✘"
                evidence = f"（{'、'.join(cond['evidence'])}）" if cond.get("evidence") else ""
                watch_lines.append(f"<span>{cond_mark} {cond.get('condition','')}{evidence}</span>")
        blockers = clock.get("blockers") or []
        detail_items = [
            "<b>确认条件</b>",
            *[f"<span>· {c}</span>" for c in clock.get("confirms", [])],
            "<b>转向观察点</b>",
            *[f"<span>· {c}</span>" for c in clock.get("disconfirms", [])],
            *watch_lines,
            "<b>当前阻塞</b>",
            f"<span>{'、'.join(blockers) if blockers else '无'}</span>",
            "<b>数据源</b>",
            "<b>术语</b>",
            "<span>有效日=当天有数据算一天（缺口不回填）；30D/90D 窗口=近 30/90 天变化；Watch=短线触发条件，触发后进 Inflection；Confirmed=长窗口确认；panel=固定供应商价格序列；跨来源去重=同一家族多来源只算一次；proxy=公开榜单等非官方口径</span>",
            f"<span>{'、'.join(clock.get('sources', []))}</span>",
        ]
        cards.append(
            f'<article class="clock-card {CLOCK_STATE_CLASS.get(state, "")}">'
            f'<h4>{CLOCK_LABELS.get(clock.get("clock_id"), clock.get("title", ""))}</h4>'
            f'<div class="clock-state">{badge}</div>'
            f'<p class="clock-metric">{_clock_key_metric(clock)}</p>'
            f'<p class="clock-next">{clock.get("next_proof_point", "")}</p>'
            + (f'<p class="clock-basis">状态依据：{clock.get("stateBasis", "")}</p>' if clock.get("stateBasis") else "")
            + f'<details class="clock-detail"><summary>判断依据与转向观察点</summary>'
            f'<div class="clock-evidence">{"".join(f"<p>{x}</p>" for x in detail_items)}</div>'
            f"</details>"
            f"</article>"
        )
    generated = report.get("generatedAt", "")
    return (
        '<section class="section" id="clocks"><div class="section-head"><h2>四时钟判断状态</h2>'
        f'<span class="section-kicker">自动评估 · {str(generated)[:16].replace("T", " ")} UTC</span></div>'
        f'<div class="grid four">{"".join(cards)}</div></section>'
    )


def _stale_note() -> str:
    try:
        status = json.loads((ROOT / "tracker_data" / "deploy_refresh_status.json").read_text(encoding="utf-8"))
        for row in status.get("sources") or []:
            if row.get("source") == "neocloud_provider_prices" and row.get("status") == "stale_last_good":
                days = row.get("staleDays", "?")
                return (
                    '<div class="stale-note">⚠ 价格数据源上游故障中：本区价格/面板指数为最近一次成功抓取的数据'
                    f'（滞后 {days} 天），上游恢复后自动续更；其余来源正常更新。</div>'
                )
    except Exception:
        pass
    return ""


SOURCE_IMPACT = {
    "openrouter_usage": "需求区：Token 总量 / 组合更替 / 价格层级",
    "openrouter_active_prices": "需求区：Input·Output 组合牌价、单模型调价史",
    "foundry_signals": "信息源：2026-09-27 起价格源已切换为 gpurentalprices，本源不再喂任何图表",
    "sec_capex": "CAPEX 季度柱图 / 指引条 / CAPEX 溯源表",
    "gpu_orderbook": "供给深度图（积累中）",
    "reference_indices": "三源对照图 / 合约带 / OTPI",
    "neocloud_provider_prices": "GPU 价格图 / 代际溢价 / 固定面板指数",
    "epoch_supply": "芯片出货（Capacity 长锚，积累中）",
    "fred_cost_anchors": "CPI 平减与电价锚",
    "gpu_markets_fixings": "Spot/On-demand/Reserved 定盘",
    "throughput_benchmarks": "吞吐基准（单位经济）",
    "gpufinder_market": "供给端保底：实例数加权可用率 + 月度历史（snapshot 轨道已停用）",
    "grabgpu_market": "独立标签页：2026-11-20 起报价-在库价差（不混入可用率）",
    "gpu_availability_multisource": "Line B3 两支柱正交可用率（Shadeform + United Compute + RunPod 状态）",
    "sec_supply_chain": "Line A4 产业链库存 DIO & 电力/WFE/封测设备牛鞭前瞻（SEC EDGAR 14 家）",
    "taiwan_supply_chain": "Line A1 台系 AI 供应链 15 股四环节月营收与季毛利",
    "credit_financing": "Line B6 边际信用利差（CCC/HY/IG）与美国办公/电力月度土建支出",
    "neocloud_debt": "Line B6 上市 Neocloud 杠杆与资本开支债务体检（SEC EDGAR）",
    "ecosystem_proxies": "Line C4b 开发者 AI SDK（npm/PyPI）下载动量遥测",
    "eia_grid_permitting": "Line A3 美国 EIA-860M/861M 电网并网排期与电价压力",
    "memory_prices": "Line A6 全球/台湾/中国/韩国/欧美存储现货与合约价格台",
    "neocloud_gap_backfill": "Line B1 专业算力云历史缺口日自愈补齐",
}


def _quality_warning_count(value: Any) -> int:
    """qualityWarnings 有两种形态：int（失败家数，如 sec_capex）与 list（失败明细，如 FRED/GPUFinder）。"""
    if isinstance(value, list):
        return len(value)
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _provider_share(row: dict[str, Any]) -> float | None:
    """有库存 provider / 状态已知 provider（百分比）。

    2026-11-21 起供给端统一用这一口径：新源（GrabGPU）直接给在库状态，历史段（GPU Finder）
    用 availabilityByProvider 的 [available, total] 现算——这样切换日前后是同一条公式，
    差异只剩 provider 池大小（旧 19 家 / 新 29 家，状态已知 15 家），不再混用实例数加权。
    """
    providers = row.get("availabilityByProvider")
    if not isinstance(providers, dict):
        return None
    known = [
        value
        for value in providers.values()
        if isinstance(value, (list, tuple)) and len(value) > 1 and (value[1] or 0) > 0
    ]
    if not known:
        return None
    in_stock = [value for value in known if (value[0] or 0) > 0]
    return round(100 * len(in_stock) / len(known), 2)


def _breadth_value(row: dict[str, Any]) -> int | None:
    """广度 = 当日报告在架库存的供应商数（由 7 天窗口的逐日 provider 明细推导，可回填、零额外成本）。

    旧口径取目录挂牌家数（/gpus providerCount）：只在运行日才有值，且会被滚动窗口回写覆盖，
    每个提交里都只剩最后一天（2026-10-11 复盘确认后切换口径；图注已同步更新）。
    """
    explicit = row.get("breadthProviders")
    if isinstance(explicit, int) and explicit > 0:
        return explicit
    providers = row.get("availabilityByProvider")
    if not isinstance(providers, dict):
        return None
    # 取 value[0]（可用数）而不是 value[1]（在架总数）：面板说的是「报告在架库存的供应商数」，
    # 按 total>0 会把当天全部缺货的家数也算进去（2026-11-21 复核后改成有库存才算）。
    active = sum(
        1
        for value in providers.values()
        if isinstance(value, (list, tuple)) and len(value) > 0 and (value[0] or 0) > 0
    )
    return active or None


def _supply_datasets(
    stock_raw: dict[str, Any], gpufinder_raw: dict[str, Any]
) -> tuple[str | None, list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """供给端三图的装配规则：新源优先、旧源只补切换日之前、历史段换算成同一公式。

    缺观测的日期不会在这里补任何值——缺口交给前端画虚线桥（`bridgeGaps`），
    因为"没有观测"和"值等于某个数"是两件事，混起来就是伪造数据。
    """
    frontier = ("H100", "H200", "B200")
    stock_dates = sorted(
        str(r.get("date") or "") for r in stock_raw.get("rows") or [] if len(str(r.get("date") or "")) == 10
    )
    feed_switch = stock_dates[0] if stock_dates else None
    scarcity: list[dict[str, Any]] = []
    listed_gap: list[dict[str, Any]] = []
    breadth: list[dict[str, Any]] = []
    for source_rows, mode in (
        (
            [r for r in stock_raw.get("rows") or [] if str(r.get("gpu") or "") in frontier],
            "stock",
        ),
        (
            [
                r
                for r in gpufinder_raw.get("rows") or []
                if not (feed_switch and str(r.get("date") or "") >= feed_switch)
            ],
            "legacy",
        ),
    ):
        for row in source_rows:
            day, gpu_name = str(row.get("date") or ""), str(row.get("gpu") or "")
            if len(day) != 10 or gpu_name not in frontier:
                continue
            # 新源自己就是 provider 占比口径，直接用它的 availabilityPct；
            # 历史段（实例数加权）现场换算成同一公式，原始值留在 gpufinder_market.json 可回溯。
            share = row.get("availabilityPct") if mode == "stock" else _provider_share(row)
            if isinstance(share, (int, float)):
                scarcity.append({"date": day, "series": gpu_name, "value": share})
            if isinstance(row.get("listedAvailableGapPct"), (int, float)):
                listed_gap.append({"date": day, "series": gpu_name, "value": row["listedAvailableGapPct"]})
            breadth_value = _breadth_value(row)
            if breadth_value:
                breadth.append({"date": day, "series": gpu_name, "value": breadth_value})
    return feed_switch, scarcity, listed_gap, breadth


def _fresh_badge(snapshot: dict[str, Any]) -> str:
    price_html = ""
    as_of = str((snapshot.get("meta") or {}).get("landscapeAsOf") or "")
    if as_of:
        try:
            age = (datetime.now(timezone.utc).date() - date.fromisoformat(as_of)).days
            price_html = (
                f'<span class="price-asof{" stale-asof" if age > 2 else ""}">'
                f'价格截至 {_esc(as_of)} · {age} 天前</span>'
            )
        except ValueError:
            price_html = ""
    try:
        status = json.loads((ROOT / "tracker_data" / "deploy_refresh_status.json").read_text(encoding="utf-8"))
        sources = list(status.get("sources") or [])
        existing_names = {str(s.get("source") or "") for s in sources}
        # Keep topbar collector denominator aligned with coverage.json (19 collectors incl. A3 EIA & A6 Memory)
        extra_specs = [
            ("eia_grid_permitting", ROOT / "tracker_data" / "backfills" / "eia_grid_permitting.json", False),
            ("memory_prices", ROOT / "tracker_data" / "backfills" / "memory_prices.json", False),
        ]
        for extra_name, extra_path, is_blocking in extra_specs:
            if extra_name not in existing_names and extra_path.exists():
                try:
                    ex_doc = json.loads(extra_path.read_text(encoding="utf-8"))
                    ex_st = str(ex_doc.get("refreshStatus") or "fresh")
                    sources.append({
                        "source": extra_name,
                        "status": ex_st if ex_st in ("fresh", "current_for_frequency", "stale_last_good", "partial") else "fresh",
                        "publishable": True,
                        "blocking": is_blocking,
                        "qualityWarnings": ex_doc.get("qualityWarnings") or [],
                    })
                except Exception:
                    pass
        total = len(sources)
        generated = str(status.get("generatedAt", ""))[:16].replace("T", " ")
    except Exception:
        return price_html

    rows_html = []
    for src in sorted(sources, key=lambda x: (x.get("status") in ("fresh", "current_for_frequency") and not x.get("qualityWarnings"), str(x.get("source")))):
        name = str(src.get("source"))
        st = str(src.get("status"))
        degraded_n = _quality_warning_count(src.get("qualityWarnings"))
        # 上游部分失败时不得显示绿点：frequency 达标 ≠ 数据是本期抓的
        ready = st in ("fresh", "current_for_frequency") and not degraded_n
        dot_cls = "ok" if ready else ("warn" if degraded_n else ("stale" if st == "stale_last_good" else "bad"))
        impact = SOURCE_IMPACT.get(name, "")
        note = ""
        if degraded_n:
            if isinstance(src.get("qualityWarnings"), list):
                # 明细列表型（积累型信息源）：条数即失败上游数，无缓存回放语义
                note = f"（{degraded_n} 个上游失败）"
            else:
                # int 型（sec_capex）：披露缓存覆盖，最旧一条滞后多少天
                cov = src.get("cacheCoverage") or {}
                ages = [int(v.get("ageDays") or 0) for v in cov.values() if isinstance(v, dict)]
                age_txt = f"，最旧一条滞后 {max(ages)} 天" if ages else ""
                note = f"（{degraded_n} 家上游失败，本次全部来自缓存{age_txt}）"
        elif not ready:
            if st == "stale_last_good":
                note = f"（滞后 {src.get('staleDays', '?')} 天，宽限内）"
            elif st == "failed_using_last_good":
                # 非阻塞源超期 ≠ 阻塞发布：按状态行里的降级标记如实披露
                if src.get("publishable") is True and not src.get("blocking"):
                    note = "（超期，非阻塞源）"
                else:
                    note = "（超期，阻塞发布）"
            elif st == "partial":
                note = "（部分成功）"
            else:
                note = "（失败）"
        from thesis_engine import format_freshness_business
        business = format_freshness_business(name, st) or {}
        if business:
            # 买方先读业务结论；工程状态与原始失败明细折进 details，排障时仍可展开。
            rows_html.append(
                f'<div class="fresh-row"><span class="fresh-dot {dot_cls}"></span>'
                f'<b>{name}</b> <span class="fresh-biz-title">{_esc(business.get("title"))}</span>'
                f'<span class="fresh-biz">{_esc(business.get("desc"))}</span>'
                f'<span class="fresh-impact">{impact}</span>'
                f'<details class="dev-trace"><summary>工程状态</summary>'
                f'<span class="fresh-raw">{_esc(st)}{_esc(note)}</span></details></div>'
            )
        else:
            rows_html.append(
                f'<div class="fresh-row"><span class="fresh-dot {dot_cls}"></span>'
                f'<b>{name}</b> {st}{note}<span class="fresh-impact">{impact}</span></div>'
            )
    degraded_total = sum(1 for x in sources if _quality_warning_count(x.get("qualityWarnings")))
    # 就绪数必须直接按"状态达标且无质量告警"计数。先算 healthy 再减 degraded 会在
    # 同一源既失败又带告警时重复扣减（甚至出现负数）。
    ready_total = sum(
        1
        for x in sources
        if x.get("status") in ("fresh", "current_for_frequency")
        and not _quality_warning_count(x.get("qualityWarnings"))
    )
    tone = "ok" if (ready_total == total and status.get("publishable") and not degraded_total) else "warn"
    latest_date = str((snapshot.get("meta") or {}).get("maxDate") or as_of or generated[:10])
    ready_label = f"数据截至 {latest_date} ({ready_total}/{total})" if tone != "ok" else f"数据截至 {latest_date}"
    detail_head = (
        f'<div class="fresh-row" style="font-size:11px;color:var(--ink-3)">'
        f'更新：{generated} UTC · {ready_total}/{total} 源就绪{" · " + price_html if price_html else ""}'
        f' · 各源按日/周/月/季频独立更新（信用日频可新于主市场基准）</div>'
    )
    drawer_cta = (
        '<div class="fresh-drawer-cta">'
        '<button type="button" class="btn-outline fresh-cov-btn" data-open-coverage="indicators">'
        '打开数据覆盖矩阵、盲区与采集健康抽屉 →</button></div>'
    )
    return (
        f'<div class="fresh-stack"><details class="fresh-details"><summary class="fresh-badge {tone}">'
        f'● {_esc(ready_label)} ▾</summary>'
        f'<div class="fresh-list">{detail_head}{drawer_cta}{"".join(rows_html)}</div></details></div>'
    )


def _load_industry_events() -> list[dict[str, Any]]:
    if not EVENTS_PATH.exists():
        print(f"[WARN] industry events missing: {EVENTS_PATH}", file=_sys.stderr)
        return []
    try:
        payload = json.loads(EVENTS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"[WARN] industry events unreadable: {exc}", file=_sys.stderr)
        return []
    if not isinstance(payload, list):
        print("[WARN] industry events must be a list; markers disabled", file=_sys.stderr)
        return []
    return [row for row in payload if isinstance(row, dict) and row.get("date") and row.get("label")]


def _latest_series_point(rows: list[dict[str, Any]], series: str) -> tuple[float | None, str | None]:
    picked = [row for row in rows if row.get("series") == series and isinstance(row.get("value"), (int, float))]
    if not picked:
        return None, None
    last = max(picked, key=lambda row: str(row.get("date")))
    return float(last["value"]), str(last.get("date") or "") or None


def _guidance_moves(guidance: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    ups, downs = [], []
    for item in guidance:
        company = str(item.get("company") or "")
        low, high = item.get("low"), item.get("high")
        prev_low, prev_high = item.get("prevLow"), item.get("prevHigh")
        if not company or not isinstance(low, (int, float)) or not isinstance(high, (int, float)):
            continue
        if isinstance(prev_low, (int, float)) and isinstance(prev_high, (int, float)):
            if low > prev_low or high > prev_high:
                ups.append(company)
            if low < prev_low or high < prev_high:
                downs.append(company)
    return list(dict.fromkeys(ups)), list(dict.fromkeys(downs))


def _executive_summary(snapshot: dict[str, Any]) -> dict[str, Any]:
    from thesis_engine import generate_executive_summary

    try:
        report = json.loads(THESIS_PATH.read_text(encoding="utf-8"))
        clocks = report.get("clocks") if isinstance(report, dict) else None
        clocks = clocks if isinstance(clocks, list) else []
        thesis_readable = isinstance(report, dict)
    except (OSError, json.JSONDecodeError):
        clocks = []
        thesis_readable = False
    if not clocks:
        # 文件缺失和"文件存在但没有时钟"要分开说：两者都不能发出貌似正常的 Observing 简报。
        reason = "时钟文件缺失或不可读" if not thesis_readable else "时钟文件没有四时钟状态"
        return {
            "generatedAt": "",
            "macroStance": f"{reason}，本页不代写结论",
            "stanceLevel": "neutral",
            "coreNarrative": f"{reason}。下面不把快照数字说成时钟判断。",
            "takeaways": [
                {"clock": "Supply Price", "title": "未评估", "badge": "未运行", "text": "供给时钟没有运行，不引用价格涨幅。"},
                {"clock": "Capacity", "title": "未评估", "badge": "未运行", "text": "容量时钟没有运行，不引用订单簿天数。"},
                {"clock": "Demand", "title": "未评估", "badge": "未运行", "text": "需求时钟没有运行，不引用周度 token。"},
                {"clock": "Commitment", "title": "未评估", "badge": "未运行", "text": "承诺时钟没有运行，不引用资本开支指引。"},
            ],
            "riskNotice": "先恢复时钟状态文件，再读这张简报。",
        }
    datasets = snapshot.get("datasets") or {}
    ups, downs = _guidance_moves((snapshot.get("meta") or {}).get("capexGuidance") or [])
    listed_gaps = {}
    for label in ("H100", "H200", "B200"):
        value, as_of = _latest_series_point(datasets.get("listedGap") or [], label)
        listed_gaps[label] = {"value": value, "date": as_of}
    volume_rows = [row for row in datasets.get("openrouterVolume") or [] if row.get("series") == "Weekly tokens"]
    latest_token_week = max((str(row.get("date")) for row in volume_rows), default=None)
    return generate_executive_summary(clocks, {
        "listedGaps": listed_gaps,
        "latestTokenWeek": latest_token_week,
        "guidanceUp": ups,
        "guidanceDown": downs,
    })


def _esc(value: Any) -> str:
    return (
        str(value or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _render_executive_summary(summary: dict[str, Any]) -> str:
    if not summary:
        return ""
    level = {
        "intensifying": "stance-intensifying",
        "loosening": "stance-loosening",
        "watch": "stance-watch",
    }.get(str(summary.get("stanceLevel")), "stance-neutral")
    columns = []
    for item in summary.get("takeaways") or []:
        columns.append(
            '<div class="takeaway-col">'
            f'<div class="takeaway-header"><span class="takeaway-clock">{_esc(item.get("clock"))}</span>'
            f'<span class="takeaway-badge">{_esc(item.get("badge"))}</span></div>'
            f'<div class="takeaway-title">{_esc(item.get("title"))}</div>'
            f'<div class="takeaway-desc">{_esc(item.get("text"))}</div></div>'
        )
    return (
        f'<section class="executive-card {level}" id="executive-summary">'
        '<div class="executive-header"><div class="executive-left">'
        '<span class="executive-kicker">30-Second Buy-Side Briefing · 决策简报</span>'
        f'<h2 class="executive-title">{_esc(summary.get("macroStance"))}</h2></div>'
        f'<div class="executive-badge-pill">{_esc(str(summary.get("stanceLevel") or "").upper())}</div></div>'
        f'<p class="executive-narrative">{_esc(summary.get("coreNarrative"))}</p>'
        f'<div class="takeaway-grid">{"".join(columns)}</div>'
        '<div class="executive-footer"><span class="executive-risk-tag">FALSIFICATION WATCH</span>'
        f'<span class="executive-risk-desc">{_esc(summary.get("riskNotice"))}</span></div></section>'
    )




def _pivot_contract_band(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_date: dict[str, dict[str, Any]] = {}
    for row in rows or []:
        d = str(row.get("date") or "")
        s = str(row.get("series") or "")
        v = row.get("value")
        if not d or not isinstance(v, (int, float)):
            continue
        slot = by_date.setdefault(d, {"date": d, "low": None, "high": None})
        if "下限" in s or "low" in s.lower():
            slot["low"] = round(float(v), 3)
        elif "上限" in s or "high" in s.lower():
            slot["high"] = round(float(v), 3)
    return [slot for _, slot in sorted(by_date.items()) if slot["low"] is not None and slot["high"] is not None]


def _slim_benchmark_card(card: dict[str, Any]) -> dict[str, Any]:
    """Keep full latest offers + weekly frozen index + latest receipt, strip per-day offers bloat."""
    slim_markets: dict[str, Any] = {}
    for mid, mkt in (card.get("markets") or {}).items():
        slim_series = [
            {
                "date": p.get("date"),
                "value": p.get("value"),
                "p25": p.get("p25"),
                "p75": p.get("p75"),
                "low": p.get("low"),
                "high": p.get("high"),
                "providerCount": p.get("providerCount"),
            }
            for p in (mkt.get("series") or [])
        ]
        raw_latest = mkt.get("latest")
        slim_latest = None
        if isinstance(raw_latest, dict):
            slim_latest = {k: v for k, v in raw_latest.items() if k != "providers"}
            offers = raw_latest.get("offers") or raw_latest.get("providers") or []
            slim_latest["offers"] = sorted(
                offers,
                key=lambda o: (float(o.get("value")) if isinstance(o.get("value"), (int, float)) else 1e9),
            )
        slim_markets[mid] = {
            "label": mkt.get("label"),
            "short": mkt.get("short"),
            "risk": mkt.get("risk"),
            "scope": mkt.get("scope"),
            "note": mkt.get("note"),
            "status": mkt.get("status"),
            "latest": slim_latest,
            "change7dPct": mkt.get("change7dPct"),
            "change7dBaseDate": mkt.get("change7dBaseDate"),
            "coverageDays": mkt.get("coverageDays"),
            "quoteRows": mkt.get("quoteRows"),
            "series": slim_series,
        }

    weekly = card.get("weekly") or {}
    weeks = [
        {
            "date": w.get("weekStart"),
            "weekEnd": w.get("weekStart"),
            "isoWeek": w.get("isoWeek"),
            "vintage": w.get("vintage"),
            "index": w.get("index"),
            "median": w.get("median"),
            "p25": w.get("p25"),
            "p75": w.get("p75"),
            "providerCount": w.get("providerCount"),
        }
        for w in (weekly.get("weeks") or [])
        if w.get("index") is not None
    ]
    latest_wi = card.get("weeklyIndex") or weekly.get("latest") or {}
    receipt_key = latest_wi.get("receipt") or latest_wi.get("isoWeek")
    raw_receipt = (weekly.get("receipts") or {}).get(receipt_key) if receipt_key else None
    receipt_out = None
    if isinstance(raw_receipt, dict):
        receipt_out = {
            "iso_week": latest_wi.get("isoWeek"),
            "vintage": latest_wi.get("vintage"),
            "methodology_version": latest_wi.get("methodologyVersion"),
            "published_median": latest_wi.get("median"),
            "published_index": latest_wi.get("index"),
            "p25": latest_wi.get("p25"),
            "p75": latest_wi.get("p75"),
            "provider_count": latest_wi.get("providerCount"),
            "included": raw_receipt.get("included") or [],
            "excluded": raw_receipt.get("excluded") or [],
        }

    return {
        "id": card.get("id"),
        "name": card.get("name"),
        "vramGb": card.get("vramGb"),
        "family": card.get("family"),
        "asOf": card.get("asOf"),
        "status": card.get("status"),
        "median": card.get("median"),
        "p25": card.get("p25"),
        "p75": card.get("p75"),
        "cheapest": card.get("cheapest"),
        "cheapestProvider": card.get("cheapestProvider"),
        "providerCount": card.get("providerCount"),
        "change7dPct": card.get("change7dPct"),
        "weeklyIndex": {"latest": latest_wi, "series": weeks},
        "receipt": receipt_out,
        "markets": slim_markets,
    }


def build_slices(
    snapshot: dict[str, Any],
    landscape_full: dict[str, Any] | None = None,
) -> dict[str, dict[str, Any]]:
    """Split the full snapshot into lean, cacheable v3 JSON slices for Line A/B/C."""
    meta = snapshot.get("meta") or {}
    ds = snapshot.get("datasets") or {}
    if landscape_full is None:
        neocloud_raw = load_dataset_payload(archive_dir=ARCHIVE_ROOT / "neocloud", legacy_path=NEOCLOUD_PATH)
        if neocloud_raw.get("rows"):
            landscape_full = full_landscape(neocloud_raw["rows"])
            apply_weekly_freezes(landscape_full, snapshot_dir=INDEX_SNAPSHOT_DIR)
        else:
            landscape_full = snapshot.get("gpuLandscape") or {}

    # Benchmark 5 cards (H100, H200, B200, B300, A100) for the focused buy-side landscape
    card_by_id = {c["id"]: c for c in (landscape_full.get("cards") or []) if isinstance(c, dict) and c.get("id")}
    bench_cards = [_slim_benchmark_card(card_by_id[cid]) for cid in BENCHMARK_CARDS if cid in card_by_id]

    # Basis combined with explicit gpu key
    basis_all: list[dict[str, Any]] = []
    for gpu, key in (("H100", "basisH100"), ("H200", "basisH200"), ("B200", "basisB200")):
        for r in ds.get(key) or []:
            basis_all.append({"gpu": gpu, **r})

    panel_fixed = [
        {"gpu": str(r.get("series") or "").split()[0], **r}
        for r in (ds.get("panelIndex") or [])
    ]

    # OpenRouter weekly volume (primary weekly series only)
    or_vol = [r for r in (ds.get("openrouterVolume") or []) if r.get("series") == "Weekly tokens"]
    in_basket = [r for r in (ds.get("activeInputBasket") or []) if r.get("series") == "Weekly weighted rate"]
    out_basket = [r for r in (ds.get("activeOutputBasket") or []) if r.get("series") == "Weekly weighted rate"]

    # Active model history map & recent cuts/changes table
    model_history: dict[str, list[dict[str, Any]]] = {}
    price_cuts: list[dict[str, Any]] = []
    change_counts = {str(c.get("name") or ""): c for c in (ds.get("priceChangeCounts") or [])}
    for m in ds.get("activeModels") or []:
        rid = str(m.get("rankId") or m.get("baseId") or "")
        hist = m.get("priceHistory") or []
        if rid and hist:
            model_history[rid] = hist
        if len(hist) >= 2:
            first_out = hist[0].get("output")
            last_out = hist[-1].get("output")
            chg = (
                round((last_out - first_out) / first_out * 100.0, 1)
                if isinstance(first_out, (int, float)) and isinstance(last_out, (int, float)) and first_out > 0
                else None
            )
            price_cuts.append({
                "id": rid,
                "name": m.get("name") or rid,
                "latestOutput": m.get("outputPrice"),
                "changePct": chg,
                "changes": len(hist),
                "lastChangeDate": hist[-1].get("date") or m.get("lastSeen"),
            })
        elif m.get("name") in change_counts:
            cc = change_counts[m["name"]]
            price_cuts.append({
                "id": rid,
                "name": m.get("name"),
                "latestOutput": m.get("outputPrice"),
                "changePct": None,
                "changes": cc.get("recent4w", 0),
                "lastChangeDate": m.get("lastSeen"),
            })

    # OTPI normalized series names
    otpi_clean = [
        {**r, "series": str(r.get("series") or "").replace(" OTPI", "").strip().lower()}
        for r in (ds.get("otpi") or [])
    ]

    # Cross-clock sandbox catalog (replaces standalone compare.html)
    # Use the exact same Tier-1 Neocloud daily series as B1 Pricing Desk so
    # sandbox and B1 never disagree on GPU rental prices.
    sandbox_series: list[dict[str, Any]] = []
    b1_cards_map = (ds.get("b1PricingDesk") or {}).get("cards") or {}
    for cid in BENCHMARK_CARDS:
        b1_series = ((b1_cards_map.get(cid) or {}).get("series") or [])
        cobj = card_by_id.get(cid)
        od_series = b1_series or ((((cobj or {}).get("markets") or {}).get("on_demand") or {}).get("series") or [])
        if od_series:
            sandbox_series.append({
                "id": f"gpu:{cid}",
                "label": f"{cid} 头部云租金 ($/hr)",
                "labelEn": f"{cid} Tier-1 Cloud Rent ($/hr)",
                "shortLabel": cid,
                "shortLabelEn": cid,
                "unit": "$/hr",
                "points": [{"date": p["date"], "value": p["value"]} for p in od_series if p.get("value") is not None],
            })
    tw_comp = (ds.get("taiwanSupplyChain") or {}).get("compositeMonthly") or []
    if tw_comp:
        sandbox_series.append({
            "id": "line_a:taiwan_3m_yoy",
            "label": "台系四环节近3月同比%",
            "labelEn": "TW 4-Tier 3M-Avg Revenue YoY%",
            "shortLabel": "台系近3月同比",
            "shortLabelEn": "TW 3M YoY%",
            "unit": "%",
            "points": [
                {"date": r["month"], "value": r["fourLinkMedianYoy3mAvgPct"]}
                for r in tw_comp
                if r.get("fourLinkMedianYoy3mAvgPct") is not None
            ],
        })
        sandbox_series.append({
            "id": "line_a:taiwan_ew_yoy",
            "label": "台系单月同比%",
            "labelEn": "TW Monthly Revenue YoY%",
            "shortLabel": "台系单月同比",
            "shortLabelEn": "TW 1M YoY%",
            "unit": "%",
            "points": [{"date": r["month"], "value": r["equalWeightYoyPct"]} for r in tw_comp if r.get("equalWeightYoyPct") is not None],
        })
        sandbox_series.append({
            "id": "line_a:tsmc_yoy",
            "label": "台积电 2330 同比%",
            "labelEn": "TSMC (2330) Monthly YoY%",
            "shortLabel": "台积电同比",
            "shortLabelEn": "TSMC YoY%",
            "unit": "%",
            "points": [{"date": r["month"], "value": r["tsmcYoyPct"]} for r in tw_comp if r.get("tsmcYoyPct") is not None],
        })
    c1_90 = (((ds.get("c1Scissors") or {}).get("windows") or {}).get("105D")
             or ((ds.get("c1Scissors") or {}).get("windows") or {}).get("90D") or {})
    us3_pts = [
        {"date": r["date"], "value": r["us3GeoMeanBase100"]}
        for r in (c1_90.get("series") or [])
        if r.get("us3GeoMeanBase100") is not None
    ]
    if us3_pts:
        sandbox_series.append({
            "id": "line_c:us3_otpi",
            "label": "美系三厂 Token 实成交",
            "labelEn": "US-3 Realized Token Price (OTPI)",
            "shortLabel": "美系Token价",
            "shortLabelEn": "US-3 OTPI",
            "unit": "",
            "points": us3_pts,
        })
    if or_vol:
        sandbox_series.append({
            "id": "line_c:openrouter_vol",
            "label": "OpenRouter 周耗量 (T)",
            "labelEn": "OpenRouter Weekly Volume (T)",
            "shortLabel": "Token周量",
            "shortLabelEn": "Weekly Tokens",
            "unit": "T",
            "points": [{"date": r["date"], "value": r["value"]} for r in or_vol if r.get("value") is not None],
        })
    ornn_b200 = [r for r in (ds.get("basisB200") or []) if "Ornn" in str(r.get("series") or "")]
    if ornn_b200:
        sandbox_series.append({
            "id": "line_b:ornn_b200",
            "label": "B200 算力实成交指数",
            "labelEn": "B200 Realized Compute Index (Ornn)",
            "shortLabel": "B200实成交",
            "shortLabelEn": "B200 Ornn",
            "unit": "",
            "points": [{"date": r["date"], "value": r["value"]} for r in ornn_b200 if r.get("value") is not None],
        })
    ccc_series = (((ds.get("b6Credit") or {}).get("spreads") or {}).get("series") or {}).get("ccc") or []
    if ccc_series:
        sandbox_series.append({
            "id": "line_b:credit_ccc_oas",
            "label": "FRED CCC 信用利差 (%)",
            "labelEn": "FRED CCC High-Yield OAS (%)",
            "shortLabel": "CCC利差",
            "shortLabelEn": "CCC OAS",
            "unit": "%",
            "points": [{"date": r["date"], "value": r["value"]} for r in ccc_series if r.get("value") is not None],
        })
    big5_cliff = (((ds.get("depreciationCliff") or {}).get("groups") or {}).get("big5") or {})
    big5_obs = [
        {"date": r["quarter"], "value": r["daUsdB"]}
        for r in (big5_cliff.get("observedQuarters") or [])
        if r.get("quarter") and r.get("daUsdB") is not None
    ]
    big5_proj_5y = [
        {"date": r["quarter"], "value": r["daUsdB"]}
        for r in ((((big5_cliff.get("paths") or {}).get("guidance_plateau") or {}).get("byLifeYears") or {}).get("5") or {}).get("quarters") or []
        if r.get("quarter") and r.get("daUsdB") is not None
    ]
    if big5_obs or big5_proj_5y:
        sandbox_series.append({
            "id": "line_b:big5_da_cliff_5y",
            "label": "Big-5 季度折旧 5Y 轨迹 ($B/Q)",
            "labelEn": "Big-5 Quarterly D&A 5Y Path ($B/Q)",
            "shortLabel": "Big-5折旧5Y",
            "shortLabelEn": "Big-5 D&A 5Y",
            "unit": "$B/Q",
            "points": big5_obs + big5_proj_5y,
        })
    profcons_series = ((((ds.get("gridStartsMomentum") or {}).get("censusMomentum") or {}).get("office") or {}).get("series") or [])
    profcons_pts = [
        {"date": r["month"], "value": r["seq3m3mPct"]}
        for r in profcons_series
        if r.get("month") and r.get("seq3m3mPct") is not None
    ]
    if profcons_pts:
        sandbox_series.append({
            "id": "line_a:profcons_3m3m",
            "label": "美办公/IDC土建 3M/3M (%)",
            "labelEn": "US Office/IDC Construction 3M/3M (%)",
            "shortLabel": "美IDC土建环比",
            "shortLabelEn": "US IDC 3M/3M",
            "unit": "%",
            "points": profcons_pts,
        })

    summary_slice = {
        "schemaVersion": 5,
        "meta": {
            "generatedAt": meta.get("generatedAt"),
            "minDate": meta.get("minDate"),
            "maxDate": meta.get("maxDate"),
            "landscapeAsOf": meta.get("landscapeAsOf"),
            "methodologyVersion": meta.get("methodologyVersion"),
            "scarcityValidDays": meta.get("scarcityValidDays", 0),
            "gapValidDays": meta.get("gapValidDays", 0),
            "providerUniverse": meta.get("providerUniverse", 0),
            "lineStances": meta.get("lineStances") or {},
        },
        "executiveSummary": meta.get("executiveSummary") or {},
        "dualHorizon": meta.get("dualHorizon") or {},
        "thesis": meta.get("thesis") or {},
        "events": snapshot.get("events") or [],
        "sources": snapshot.get("sources") or {},
    }
    meta_slice = {
        "schemaVersion": 5,
        "generatedAt": meta.get("generatedAt"),
        "minDate": meta.get("minDate"),
        "maxDate": meta.get("maxDate"),
        "landscapeAsOf": meta.get("landscapeAsOf"),
        "methodologyVersion": meta.get("methodologyVersion"),
        "providerUniverse": meta.get("providerUniverse", 0),
        "lineStances": meta.get("lineStances") or {},
    }
    line_a_slice = {
        "schemaVersion": 5,
        "stance": ds.get("lineAStance") or {},
        "taiwanSupplyChain": ds.get("taiwanSupplyChain") or {},
        "epochShipments": ds.get("epochShipments") or {},
        "epochDataCenters": ds.get("epochDataCenters") or {},
        "secSupplyChain": ds.get("secSupplyChain") or {},
        "siliconPowerMismatch": ds.get("siliconPowerMismatch") or {},
        "gridStartsMomentum": ds.get("gridStartsMomentum") or {},
        "a3GridPermitting": ds.get("a3GridPermitting") or {},
        "a3PhysicalFriction": ds.get("a3PhysicalFriction") or {},
        "a4MemorySpreadAudit": ds.get("a4MemorySpreadAudit") or {},
        "a6MemoryPriceDesk": ds.get("a6MemoryPriceDesk") or {},
        "fredPower": ds.get("fredPower") or {},
    }
    line_b_slice = {
        "schemaVersion": 5,
        "stance": ds.get("lineBStance") or {},
        "b1PricingDesk": ds.get("b1PricingDesk") or {},
        "b2Basis": ds.get("b2Basis") or {},
        "b3Availability": ds.get("b3Availability") or {},
        "b4b5Hyperscaler": ds.get("b4b5Hyperscaler") or {},
        "b6Credit": ds.get("b6Credit") or {},
        "depreciationCliff": ds.get("depreciationCliff") or {},
        "vintageCannibalization": ds.get("vintageCannibalization") or {},
        "b5RoleFlips": ds.get("b5RoleFlips") or {},
        "frozenGpuHistory": ds.get("frozenGpuHistory") or {},
        # Backward-compatible keys
        "gpuPrice": ds.get("gpuPrice") or [],
        "gpuPriceAnnotations": ds.get("gpuPriceAnnotations") or {},
        "gpuPremium": ds.get("gpuPremium") or [],
        "panelFixed": panel_fixed,
        "panelMembers": meta.get("panelMembers") or {},
        "panelAnnotations": meta.get("panelAnnotations") or {},
        "basis": basis_all,
        "contractBand": _pivot_contract_band(ds.get("contractBand") or []),
        "scarcity": ds.get("scarcity") or [],
        "listedGap": ds.get("listedGap") or [],
        "breadth": ds.get("breadth") or [],
        "orderbook": ds.get("orderbookDepth") or [],
        "capexQuarterly": ds.get("capexQuarterly") or [],
        "capexGuidance": meta.get("capexGuidance") or [],
        "capexFinancials": ds.get("capexFinancials") or [],
        "officialEvents": ds.get("officialEvents") or [],
        "capex": ds.get("capex") or [],
    }
    c4_bundle = ds.get("c4RevisionsRoi") or {}
    line_c_slice = {
        "schemaVersion": 5,
        "stance": ds.get("lineCStance") or {},
        "c1Scissors": ds.get("c1Scissors") or {},
        "c2Profitability": ds.get("c2Profitability") or {},
        "c3SpendBarbell": ds.get("c3SpendBarbell") or {},
        "c3DeflationWaterfall": ds.get("c3DeflationWaterfall") or {},
        "impliedSpendMomentum": ds.get("impliedSpendMomentum") or {},
        "activePriceRevisions": c4_bundle.get("activePriceRevisions") or {},
        "appRoiLedger": c4_bundle.get("appRoiLedger") or {},
        "macroPaybackBridge": c4_bundle.get("macroPaybackBridge") or {},
        "c4cEcosystem": ds.get("c4cEcosystem") or {},
        "c4dVcFundingTide": ds.get("c4dVcFundingTide") or {},
        # Backward-compatible keys
        "inferenceMargin": ds.get("inferenceMargin") or {},
        "ornnOtpi": otpi_clean,
        "openrouterVolume": or_vol,
        "openrouterComposition": ds.get("openrouterComposition") or [],
        "activePriceTiers": ds.get("activePriceTiers") or [],
        "activeModels": ds.get("activeModels") or [],
        "activeInputBasket": in_basket,
        "activeOutputBasket": out_basket,
        "activeModelHistory": model_history,
        "activePriceCuts": price_cuts,
    }
    landscape_slice = {
        "asOf": landscape_full.get("asOf"),
        "methodologyVersion": landscape_full.get("methodologyVersion"),
        "benchmarkCards": list(BENCHMARK_CARDS),
        "markets": landscape_full.get("markets") or [],
        "cards": bench_cards,
    }
    fracture_cards = build_fracture_cards(line_a_slice, line_b_slice, line_c_slice)
    sandbox_slice = {
        "schemaVersion": 5,
        "series": sandbox_series,
        "fractureCards": fracture_cards,
        "scarcityTransferMatrix": ds.get("scarcityTransferMatrix") or {},
        "earningsFalsificationScorecard": ds.get("earningsFalsificationScorecard") or {},
    }
    coverage_slice = ds.get("coverage") or build_coverage_payload(
        root=ROOT,
        generated_at=meta.get("generatedAt"),
    )
    transitions_slice = ds.get("transitions") or build_transitions_ledger(credit_analysis=line_b_slice.get("b6Credit"))
    return {
        "summary": summary_slice,
        "meta": meta_slice,
        "lineA": line_a_slice,
        "lineB": line_b_slice,
        "lineC": line_c_slice,
        "landscape": landscape_slice,
        "sandbox": sandbox_slice,
        "coverage": coverage_slice,
        "transitions": transitions_slice,
    }


def build_html(
    snapshot: dict[str, Any],
    *,
    inline_assets: bool = True,
    data_script_version: str | None = None,
) -> str:
    """Render the v3 unified monitor HTML from standalone web/ templates."""
    template = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    if inline_assets:
        css = (WEB_DIR / "styles.css").read_text(encoding="utf-8")
        story_css = (WEB_DIR / "story.css").read_text(encoding="utf-8")
        i18n_js = (WEB_DIR / "i18n.js").read_text(encoding="utf-8")
        charts_js = (WEB_DIR / "charts.js").read_text(encoding="utf-8")
        story_js = (WEB_DIR / "story.js").read_text(encoding="utf-8")
        app_js = (WEB_DIR / "app.js").read_text(encoding="utf-8")
        slices = build_slices(snapshot)
        inline_json = json.dumps(slices, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")
        styles_tag = f"<style>\n{css}\n</style>\n<style>\n{story_css}\n</style>"
        data_tag = f"<script>window.__INLINE_DATA__={inline_json};</script>"
        scripts_tag = (
            f"<script>\n{i18n_js}\n</script>\n"
            f"<script>\n{charts_js}\n</script>\n"
            f"<script>\n{story_js}\n</script>\n"
            f"<script>\n{app_js}\n</script>"
        )
    else:
        def _ver(fname: str) -> str:
            raw_b = (WEB_DIR / fname).read_bytes()
            return hashlib.sha256(raw_b).hexdigest()[:8]

        styles_tag = (
            f'<link rel="stylesheet" href="assets/styles.css?v={_ver("styles.css")}">\n'
            f'<link rel="stylesheet" href="assets/story.css?v={_ver("story.css")}">'
        )
        # Load dataset via classic <script src="assets/data.js?v=..."> so Vercel
        # Deployment Protection / Safari ITP never blocks XHR fetch() on JSON slices.
        data_tag = (
            f'<script src="assets/data.js?v={data_script_version}"></script>'
            if data_script_version
            else ""
        )
        scripts_tag = (
            f'<script src="assets/i18n.js?v={_ver("i18n.js")}"></script>\n'
            f'<script src="assets/charts.js?v={_ver("charts.js")}"></script>\n'
            f'<script src="assets/story.js?v={_ver("story.js")}"></script>\n'
            f'<script src="assets/app.js?v={_ver("app.js")}"></script>'
        )

    html_output = template.replace("__STYLES__", styles_tag)
    html_output = html_output.replace("__INLINE_DATA__", data_tag)
    html_output = html_output.replace("__SCRIPTS__", scripts_tag)
    html_output = html_output.replace("__EXECUTIVE__", _render_executive_summary(snapshot.get("meta", {}).get("executiveSummary") or {}))
    html_output = html_output.replace("__CLOCKS__", _clocks_section())
    html_output = html_output.replace("__FRESH__", _fresh_badge(snapshot))
    html_output = html_output.replace("__STALENOTE__", _stale_note())

    _gf_days = snapshot.get("meta", {}).get("scarcityValidDays", 0)
    _gap_days = snapshot.get("meta", {}).get("gapValidDays", 0)
    if _gf_days < 4:
        html_output = html_output.replace(
            '<div id="scarcity-chart" class="chart compact"></div>',
            _kpi_html(snapshot["datasets"].get("scarcity") or [], "%", backfillable=True),
        )
    if _gap_days < 4:
        html_output = html_output.replace(
            '<div id="gap-chart" class="chart compact"></div>',
            _kpi_html(snapshot["datasets"].get("listedGap") or [], "%"),
        )
    if _gf_days < 4:
        html_output = html_output.replace(
            '<div id="breadth-chart" class="chart compact"></div>',
            _kpi_html(snapshot["datasets"].get("breadth") or [], " 家"),
        )
    return html_output


def write_public_data(
    snapshot: dict[str, Any],
    out_dir: Path | None = None,
    freeze: bool = False,
    snapshot_dir: Path | None = None,
) -> dict[str, str]:
    """Write concise machine-readable JSON slices and legacy supply endpoints."""
    neocloud_raw = load_dataset_payload(archive_dir=ARCHIVE_ROOT / "neocloud", legacy_path=NEOCLOUD_PATH)
    full = full_landscape(neocloud_raw.get("rows") or [])
    if freeze:
        apply_weekly_freezes(
            full,
            snapshot_dir=snapshot_dir if snapshot_dir is not None else INDEX_SNAPSHOT_DIR,
        )
    target = out_dir or PUBLIC_DATA_DIR
    target.mkdir(parents=True, exist_ok=True)
    slices = build_slices(snapshot, landscape_full=full)
    index_payload = public_index(full)

    payloads: dict[str, Any] = {
        "summary.json": slices["summary"],
        "meta.json": slices["meta"],
        "line_a.json": slices["lineA"],
        "line_b.json": slices["lineB"],
        "line_c.json": slices["lineC"],
        "landscape.json": slices["landscape"],
        "sandbox.json": slices["sandbox"],
        "coverage.json": slices["coverage"],
        "transitions.json": slices["transitions"],
        "prices.json": public_prices(full),
        "gpus.json": public_gpus(full),
        "providers.json": public_providers(full),
        "price-index.json": index_payload,
        "changelog.json": public_changelog(full),
    }
    written: dict[str, str] = {}
    for name, payload in payloads.items():
        path = target / name
        path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
        written[name] = str(path)

    index_dir = target / "price-index"
    index_dir.mkdir(parents=True, exist_ok=True)
    base_index = {key: value for key, value in index_payload.items() if key != "cards"}
    for card_id, card_payload in index_payload["cards"].items():
        slice_payload = dict(base_index)
        slice_payload["cards"] = {card_id: card_payload}
        path = index_dir / f"{index_slug(card_id)}.json"
        path.write_text(json.dumps(slice_payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
        written[f"price-index/{path.name}"] = str(path)
    expected_index_files = {f"{index_slug(card_id)}.json" for card_id in index_payload["cards"]}
    for stale in index_dir.glob("*.json"):
        if stale.name not in expected_index_files:
            stale.unlink()

    receipts_dir = target / "receipts"
    receipts_dir.mkdir(parents=True, exist_ok=True)
    receipt_path = receipts_dir / "index.json"
    receipt_path.write_text(
        json.dumps(build_receipt_index(full), ensure_ascii=False, indent=1, allow_nan=False), encoding="utf-8"
    )
    written["receipts/index.json"] = str(receipt_path)

    manifest = public_manifest(full, str(snapshot.get("meta", {}).get("generatedAt") or ""))
    manifest["schemaVersion"] = 5
    manifest["files"].extend([
        {"path": "summary.json", "description": "30-second macro stance, v5 Dual-Horizon Compass + Forward Curve Counter-Check, 7D What Changed, four clocks, and freshness metadata."},
        {"path": "meta.json", "description": "Lightweight top-level metadata, date bounds, and Line A/B/C deterministic stance summary."},
        {"path": "line_a.json", "description": "Line A: Tier 0 Cycle Stance, Taiwan 15-stock 4-link supply chain, Epoch H100e/TDP shipments, 101 Frontier AI Data Centers, SEC DIO/Equipment Bullwhip, Grid Starts Momentum, Physical Friction, Memory Spread Audit, and Silicon-to-Power Mismatch."},
        {"path": "line_b.json", "description": "Line B: Tier 0 Stance, Tier-1 5-card Pricing Desk + Payback + Spot, Cross-Layer Basis + H100 1Y Term Structure Check, Orthogonal 2-pillar Availability, Big-4 ex-ORCL CAPEX/Cash Flow/Scorecard, Big-5 Depreciation Cliff, 4-Vintage Cannibalization, B5 Role Flips, and B6 Credit."},
        {"path": "line_c.json", "description": "Line C: Tier 0 Stance (with Deflation Driver), Value Migration Scissors & 7D Calendar Ornn OTPI, Dynamic 4-Vintage InferenceX Profitability + M3 Fixed-Pool Spec, 52W Implied Spend Corridor + Momentum + Bennet Deflation Waterfall, Bare Price Revisions, SEC App ROI, C4c Ecosystem, and C4d VC Funding Tide."},
        {"path": "landscape.json", "description": "Benchmark 5-card supply landscape (H100/H200/B200/B300/A100) across market definitions + frozen weekly index + CSV receipt."},
        {"path": "sandbox.json", "description": "Cross-clock normalized comparison sandbox catalog, 4 Cycle Fracture Cards (F1-F4), 5-pair Scarcity Transfer Matrix (P1-P5), and 8-item Earnings Falsification Scorecard (Q1-Q8)."},
        {"path": "coverage.json", "description": "Indicator coverage matrix (27 indicators), blind spots, live collector health, and rejected sources ledger (12 rejected sources)."},
        {"path": "transitions.json", "description": "Audited historical four-clock and credit-regime state transitions (jitter filtered)."},
        {"path": "receipts/index.json", "description": "Every reproducible card x ISO week frozen index receipt metadata."},
    ])
    manifest_path = target / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    written["manifest.json"] = str(manifest_path)
    return written


def write_public_site(
    snapshot: dict[str, Any],
    public_dir: Path = PUBLIC_DIR,
    freeze: bool = False,
    snapshot_dir: Path | None = None,
) -> dict[str, Any]:
    """Write the slim v3 single-page HTTP site under ``public/``."""
    public_dir.mkdir(parents=True, exist_ok=True)
    assets_dir = public_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    asset_files: list[str] = []
    for fname in ("styles.css", "story.css", "i18n.js", "charts.js", "story.js", "app.js"):
        dst = assets_dir / fname
        shutil.copy2(WEB_DIR / fname, dst)
        asset_files.append(str(dst))

    data_files = write_public_data(
        snapshot,
        out_dir=public_dir / "data",
        freeze=freeze,
        snapshot_dir=snapshot_dir,
    )
    # Emit external classic script bundle for data slices (immune to Vercel SSO / Safari fetch issues)
    slices = build_slices(snapshot)
    data_js_text = (
        "window.__INLINE_DATA__="
        + json.dumps(slices, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")
        + ";\n"
    )
    data_js_bytes = data_js_text.encode("utf-8")
    data_js_path = assets_dir / "data.js"
    data_js_path.write_bytes(data_js_bytes)
    asset_files.append(str(data_js_path))
    data_ver = hashlib.sha256(data_js_bytes).hexdigest()[:8]

    index_path = public_dir / "index.html"
    index_path.write_text(
        build_html(snapshot, inline_assets=False, data_script_version=data_ver),
        encoding="utf-8",
    )
    # Emit static RSS 2.0 feed (event-driven transitions + Monday weekly digest) and AI Agent llms.txt
    feed_path = public_dir / "feed.xml"
    feed_path.write_text(
        render_rss_feed(slices["transitions"], slices["summary"], slices["lineB"]),
        encoding="utf-8",
    )
    llms_path = public_dir / "llms.txt"
    llms_path.write_text(render_llms_txt(slices), encoding="utf-8")
    return {
        "index": str(index_path),
        "feed": str(feed_path),
        "llms": str(llms_path),
        "assets": asset_files,
        "data": data_files,
    }


def main() -> int:
    snapshot = build_snapshot(freeze=True)
    SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT_PATH.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    # Sole official entry (standalone offline-capable bundle)
    OUTPUT_PATH.write_text(build_html(snapshot, inline_assets=True), encoding="utf-8")
    # Slim HTTP-deployed site under public/ (single index.html + assets/ + data/*.json)
    site = write_public_site(snapshot, public_dir=PUBLIC_DIR, freeze=True)
    print(
        json.dumps(
            {
                "html": str(OUTPUT_PATH),
                "snapshot": str(SNAPSHOT_PATH),
                "publicIndex": site["index"],
                "assets": len(site["assets"]),
                "dataFiles": len(site["data"]),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
