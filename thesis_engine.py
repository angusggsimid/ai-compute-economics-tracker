#!/usr/bin/env python3
"""JSON-native four-clock thesis state engine (v3 — Single Source of Truth + Divergence + 7D Delta).

读取 tracker_data/backfills/*.json，独立评估四个时钟并产出状态报告：
- 状态机：Unobservable -> Observing -> Trend -> Inflection Watch -> Confirmed
- 双向化：每个时钟同时评估 loosening（松动）与 intensifying（紧缩）两套 Watch 条件
- 单一口径：neocloud 每家一票中位与 CAPEX 财季/指引解析全部委托 engine.canonical_metrics
- 跨层背离：同一 GPU 家族挂牌层与成交层方向相反时标记 Divergence，禁止单源 OR 放水确认
- 纪律：证据不足时保持低状态并在 blockers 说明，不用文案升级。

用法：python3 thesis_engine.py [--data-dir tracker_data/backfills] [--out-dir tracker_data/thesis_states]
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from engine.canonical_metrics import (
    FRONTIER_FAMILIES,
    RENTAL_KINDS,
    capex_fiscal_quarters,
    capex_quarterly_and_guidance,
    latest_guidance_directions,
    neocloud_family_series,
    parse_iso_day,
)
from engine.monthly_store import ARCHIVE_ROOT, load_dataset_payload
from week_quality import complete_week_count


STATES = ("Unobservable", "Observing", "Trend", "Inflection Watch", "Confirmed")
FRONTIER = FRONTIER_FAMILIES


def _load(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _family_of(series: str) -> str:
    text = str(series or "").lower()
    for needle, family in (("h100", "H100"), ("h200", "H200"), ("b200", "B200"), ("b300", "B300"), ("a100", "A100")):
        if needle in text:
            return family
    return str(series)


def _parse_day(value: str) -> Optional[date]:
    return parse_iso_day(value)


def _series_by_key(
    rows: List[Dict[str, Any]], value_field: str
) -> Dict[str, List[tuple[date, float]]]:
    out: Dict[str, List[tuple[date, float]]] = {}
    for row in rows or []:
        day = _parse_day(row.get("date") or "")
        value = row.get(value_field)
        if day is None or not isinstance(value, (int, float)) or value <= 0:
            continue
        out.setdefault(str(row.get("series")), []).append((day, float(value)))
    for series in out:
        out[series].sort()
    return out


def _change_pct_window(
    points: List[tuple[date, float]], days: int, *, tolerance: int = 10, min_points: int = 2
) -> Optional[float]:
    """最新值相对约 N 天前值的百分比变化；窗口内样本不足返回 None。"""
    if len(points) < min_points:
        return None
    latest_day, latest_value = points[-1]
    target_low = latest_day - timedelta(days=days + tolerance)
    target_high = latest_day - timedelta(days=max(1, days - tolerance))
    base = None
    for day, value in reversed(points):
        if target_low <= day <= target_high:
            base = (day, value)
            break
        if day < target_low:
            break
    if base is None or base[1] <= 0:
        return None
    return round((latest_value / base[1] - 1) * 100, 2)


def _neocloud_series(rows: List[Dict[str, Any]]) -> Dict[str, List[tuple[date, float]]]:
    """委托 canonical_metrics：正规 on-demand、每家一票先取中位再跨家取中位，与页面完全同口径。"""
    return neocloud_family_series(rows, families=FRONTIER)


def _panel_summary(
    series_map: Dict[str, List[tuple[date, float]]],
    source_prefix: str = "",
    frontier_only: bool = True,
) -> List[Dict[str, Any]]:
    panels = []
    for series, points in sorted(series_map.items()):
        if not points:
            continue
        if frontier_only and _family_of(series) not in FRONTIER:
            continue
        span_days = (points[-1][0] - points[0][0]).days + 1
        panels.append({
            "id": f"{source_prefix}:{series}" if source_prefix else series,
            "source": source_prefix or "unknown",
            "family": _family_of(series),
            "series": series,
            "validDays": len(points),
            "first": points[0][0].isoformat(),
            "last": points[-1][0].isoformat(),
            "spanDays": span_days,
            "chartReady": len(points) >= 10,
            "inflectionEligible": len(points) >= 20,
            "confirmed90dEligible": len(points) >= 60,
            "change30dPct": _change_pct_window(points, 30),
            "change90dPct": _change_pct_window(points, 90),
        })
    return panels


def _depth_metrics(orderbook_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    daily: Dict[date, int] = {}
    by_family: Dict[str, Dict[date, int]] = defaultdict(dict)
    for row in orderbook_rows or []:
        day = _parse_day(row.get("date") or "")
        offers = row.get("offerCount")
        if day is None or not isinstance(offers, int):
            continue
        daily[day] = daily.get(day, 0) + offers
        fam = _family_of(str(row.get("series") or ""))
        if fam:
            by_family[fam][day] = by_family[fam].get(day, 0) + offers

    dates = sorted(daily)
    metrics: Dict[str, Any] = {
        "depthValidDates": len(dates),
        "depthLatestTotalOffers": daily[dates[-1]] if dates else None,
    }
    if len(dates) >= 4:
        window = dates[-60:] if len(dates) > 60 else dates
        half = max(1, len(window) // 2)
        early = statistics.mean(daily[d] for d in window[:half])
        late = statistics.mean(daily[d] for d in window[half:])
        if early > 0:
            metrics["depthGrowthPct"] = round((late / early - 1) * 100, 2)
        else:
            metrics["depthGrowthPct"] = None
        metrics["depthWindowDays"] = len(window)
    else:
        metrics["depthGrowthPct"] = None

    family_growth: Dict[str, float] = {}
    for fam, fam_daily in sorted(by_family.items()):
        f_dates = sorted(fam_daily)
        if len(f_dates) < 4:
            continue
        f_win = f_dates[-60:] if len(f_dates) > 60 else f_dates
        f_half = max(1, len(f_win) // 2)
        f_early = statistics.mean(fam_daily[d] for d in f_win[:f_half])
        f_late = statistics.mean(fam_daily[d] for d in f_win[f_half:])
        if f_early > 0:
            family_growth[fam] = round((f_late / f_early - 1) * 100, 2)
    metrics["familyDepthGrowthPct"] = family_growth
    return metrics


def _analyze_cross_layer_confirmation(
    confirmed90: List[Dict[str, Any]],
) -> Tuple[List[str], List[str], List[str], Dict[str, str]]:
    """按家族做跨层一致性确认与背离检测。

    铁律：同一 GPU 家族内，如果成交层（ornn）或综合层（semi）90D 方向与挂牌层相反
    （例如挂牌 +20% 而成交 -4.5%），该家族记为 divergent，**不得**计入 Confirmed。
    """
    by_family: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for panel in confirmed90:
        by_family[panel["family"]].append(panel)

    loosening_confirmed: List[str] = []
    intensifying_confirmed: List[str] = []
    divergent: List[str] = []
    divergence_notes: Dict[str, str] = {}

    for family, panels in sorted(by_family.items()):
        changes = [(p["id"], p["source"], float(p["change90dPct"])) for p in panels]
        max_chg = max(c for _, _, c in changes)
        min_chg = min(c for _, _, c in changes)

        # 跨层背离：同家族既有显著上涨（≥10%），又有明确下跌（≤-3%）；或反之
        is_divergent = (max_chg >= 10.0 and min_chg <= -3.0) or (min_chg <= -10.0 and max_chg >= 3.0)
        if is_divergent:
            divergent.append(family)
            summary = " vs ".join(f"{pid} {c:+.1f}%" for pid, _, c in changes)
            divergence_notes[family] = f"{family} 跨层背离（{summary}）"

        # 权威外部层（ornn / semi）若反向明确移动（≥3%），禁止仅凭另一源把该家族判为 Confirmed
        ext_changes = [c for _, src, c in changes if src in ("ornn", "semi")]
        ext_blocks_up = any(c <= -3.0 for c in ext_changes)
        ext_blocks_down = any(c >= 3.0 for c in ext_changes)

        if max_chg >= 15.0 and not ext_blocks_up and not is_divergent:
            intensifying_confirmed.append(family)
        if min_chg <= -15.0 and not ext_blocks_down and not is_divergent:
            loosening_confirmed.append(family)

    return loosening_confirmed, intensifying_confirmed, divergent, divergence_notes


def evaluate_supply(data: Dict[str, Any]) -> Dict[str, Any]:
    """Supply Price：报价层（Neocloud 每家一票）× 成交层（Ornn/SemiAnalysis）× 合约层 × 深度。"""
    composite = _series_by_key(
        (data.get("reference", {}).get("datasets", {}).get("semiComposite")) or [], "indexValue"
    )
    neocloud = _neocloud_series((data.get("neocloud", {}) or {}).get("rows") or [])
    ornn = _series_by_key(
        (data.get("reference", {}).get("datasets", {}).get("ornnOcpi")) or [], "indexValue"
    )

    composite_panels = _panel_summary(composite, "semi")
    ornn_panels = _panel_summary(ornn, "ornn")
    neocloud_panels = _panel_summary(neocloud, "neocloud")
    all_panels = composite_panels + ornn_panels + neocloud_panels

    depth = _depth_metrics(data.get("orderbook", {}).get("rows") or [])

    eligible_watch = [p for p in all_panels if p["inflectionEligible"] and p["change30dPct"] is not None]
    declining = sorted({p["family"] for p in eligible_watch if p["change30dPct"] <= -10})
    rising = sorted({p["family"] for p in eligible_watch if p["change30dPct"] >= 10})

    loosening_conditions = [
        {"condition": ">=2 个前沿 GPU 家族 30D 跌幅 >=10%（短线触发窗口 · 跨来源去重）", "met": len(declining) >= 2, "evidence": declining},
        {"condition": "订单簿深度增长 >=10%", "met": depth.get("depthGrowthPct") is not None and depth["depthGrowthPct"] >= 10, "evidence": []},
        {"condition": "深度序列 >=20 个有效日", "met": depth["depthValidDates"] >= 20, "evidence": []},
    ]
    intensifying_conditions = [
        {"condition": ">=2 个前沿 GPU 家族 30D 涨幅 >=10%（短线触发窗口 · 跨来源去重）", "met": len(rising) >= 2, "evidence": rising},
        {"condition": "订单簿深度收缩 >=10%", "met": depth.get("depthGrowthPct") is not None and depth["depthGrowthPct"] <= -10, "evidence": []},
        {"condition": "深度序列 >=20 个有效日", "met": depth["depthValidDates"] >= 20, "evidence": []},
    ]
    loosening_watch = all(c["met"] for c in loosening_conditions)
    intensifying_watch = all(c["met"] for c in intensifying_conditions)

    chart_ready = [p for p in all_panels if p["chartReady"]]
    confirmed90 = [p for p in all_panels if p["confirmed90dEligible"] and p["change90dPct"] is not None]
    loosening_confirmed, intensifying_confirmed, divergent, divergence_notes = _analyze_cross_layer_confirmation(
        confirmed90
    )

    blockers: List[str] = []
    if not all_panels:
        state, direction = "Unobservable", None
    elif not chart_ready:
        state, direction = "Observing", None
        blockers.append("insufficient_panel_history")
    elif len(loosening_confirmed) >= 2 and not intensifying_confirmed:
        state, direction = "Confirmed", "loosening"
    elif len(intensifying_confirmed) >= 2 and not loosening_confirmed:
        state, direction = "Confirmed", "intensifying"
    elif loosening_watch or intensifying_watch:
        state, direction = "Inflection Watch", ("loosening" if loosening_watch else "intensifying")
    else:
        state, direction = "Trend", None
        if divergent:
            blockers.append("cross_layer_divergence_" + "_".join(divergent))

    contract_rows = (data.get("reference", {}).get("datasets", {}).get("semiContract1y")) or []
    bands = []
    for row in contract_rows:
        if row.get("series") == "H100-1y" and row.get("lowValue") and row.get("highValue"):
            bands.append({
                "label": row.get("label"),
                "midpoint": round((row["lowValue"] + row["highValue"]) / 2, 3),
            })

    div_suffix = (
        f"；⚠ 跨层背离：{'、'.join(divergent)} 挂牌与成交方向相反，未计入确认"
        if divergent
        else ""
    )
    if state == "Confirmed":
        _fams = intensifying_confirmed or loosening_confirmed
        _dir = "涨幅 ≥15%" if intensifying_confirmed else "跌幅 ≤−15%"
        state_basis = (
            f"90D 跨层一致确认：{'、'.join(_fams)} 家族{_dir}（无成交/综合层反向背离，≥2 家族达标）{div_suffix}"
        )
    elif state == "Inflection Watch":
        state_basis = f"30D 触发窗口：短线 Watch 条件全部满足（见下方）{div_suffix}"
    elif state == "Trend":
        state_basis = f"面板已达标可连线；30D/90D 一致确认条件未满足{div_suffix}"
    else:
        state_basis = "证据不足"

    return {
        "clock_id": "supply_price",
        "stateBasis": state_basis,
        "title": "Supply Price",
        "natural_frequency": "daily",
        "state": state,
        "direction": direction,
        "basis": "固定来源价格面板（SemiAnalysis 综合指数/Ornn 成交指数/Neocloud 正规 on-demand 每家一票中位，不含 community/spot），跨层一致才确认，背离单列。",
        "confirms": [
            "松动：≥2 前沿家族 30D 跌幅≥10% 且订单簿深度增长≥10%（Watch）；90D 跌幅≥15% 且成交层不背离（Confirmed）",
            "紧缩：≥2 前沿家族 30D 涨幅≥10% 且订单簿深度收缩≥10%（Watch）；90D 涨幅≥15% 且成交层不背离（Confirmed）",
        ],
        "disconfirms": ["变化孤立于单一 GPU 家族", "挂牌层与成交层方向背离", "价格与深度方向矛盾"],
        "next_proof_point": (
            f"订单簿深度已积累 {depth['depthValidDates']} 有效日（60D 对半变化 {depth.get('depthGrowthPct'):+.1f}%）；关注跨层背离是否收敛。"
            if depth.get("depthGrowthPct") is not None
            else f"订单簿深度已积累 {depth['depthValidDates']}/20 有效日；面板 30D/90D 变化每日更新。"
        ),
        "watch": {
            "loosening": {"triggered": loosening_watch, "conditions": loosening_conditions},
            "intensifying": {"triggered": intensifying_watch, "conditions": intensifying_conditions},
        },
        "metrics": {
            "chartReadyPanels": len(chart_ready),
            "looseningConfirmedFamilies": loosening_confirmed,
            "intensifyingConfirmedFamilies": intensifying_confirmed,
            "divergentFamilies": divergent,
            "divergenceNotes": divergence_notes,
            "frontierPanels": {
                p["id"]: {"days": p["validDays"], "change30dPct": p["change30dPct"], "change90dPct": p["change90dPct"]}
                for p in all_panels
            },
            "depth": {k: v for k, v in depth.items() if k != "familyDepthGrowthPct"},
            "h100Contract1yBands": bands[-6:],
        },
        "blockers": blockers,
        "sources": ["semianalysis_public", "ornn_ocpi", "neocloud_provider_prices", "gpu_orderbook"],
    }


def evaluate_capacity(data: Dict[str, Any]) -> Dict[str, Any]:
    """Capacity：订单簿 offer 数、GPU 总量与跨家族深度的扩张/收缩。"""
    rows = data.get("orderbook", {}).get("rows") or []
    depth = _depth_metrics(rows)
    gpu_daily: Dict[date, int] = {}
    for row in rows:
        day = _parse_day(row.get("date") or "")
        gpus = row.get("gpuCountTotal")
        if day is None or not isinstance(gpus, int):
            continue
        gpu_daily[day] = gpu_daily.get(day, 0) + gpus

    providers: Dict[str, int] = {}
    provider_rows = data.get("neocloud", {}).get("rows") or []
    for row in provider_rows:
        providers[str(row.get("provider"))] = providers.get(str(row.get("provider")), 0) + 1

    valid = depth["depthValidDates"]
    growth = depth.get("depthGrowthPct")
    fam_growth: Dict[str, float] = depth.get("familyDepthGrowthPct") or {}
    expanding_fams = sorted(f for f, g in fam_growth.items() if g >= 25.0)
    shrinking_fams = sorted(f for f, g in fam_growth.items() if g <= -25.0)

    loosening_watch = bool(growth is not None and growth >= 25.0 and valid >= 20)
    intensifying_watch = bool(growth is not None and growth <= -25.0 and valid >= 20)
    loosening_confirmed = bool(loosening_watch and valid >= 60 and len(expanding_fams) >= 2)
    intensifying_confirmed = bool(intensifying_watch and valid >= 60 and len(shrinking_fams) >= 2)

    direction: Optional[str] = None
    blockers: List[str] = []
    if valid == 0:
        state = "Unobservable"
        blockers.append("no_orderbook_history")
    elif valid < 10:
        state = "Observing"
        blockers.append(f"insufficient_orderbook_history_{valid}_of_10")
    elif loosening_confirmed:
        state, direction = "Confirmed", "loosening"
    elif intensifying_confirmed:
        state, direction = "Confirmed", "intensifying"
    elif loosening_watch:
        state, direction = "Inflection Watch", "loosening"
        if valid < 60:
            blockers.append(f"needs_60_valid_days_for_confirmed_{valid}_of_60")
        elif len(expanding_fams) < 2:
            blockers.append("needs_2_gpu_families_expanding_for_confirmed")
    elif intensifying_watch:
        state, direction = "Inflection Watch", "intensifying"
        if valid < 60:
            blockers.append(f"needs_60_valid_days_for_confirmed_{valid}_of_60")
        elif len(shrinking_fams) < 2:
            blockers.append("needs_2_gpu_families_shrinking_for_confirmed")
    else:
        state = "Trend"

    if valid < 10:
        next_proof = f"订单簿已积累 {valid}/10 有效日，达标后进入 Trend。"
    elif valid < 20:
        next_proof = f"订单簿已积累 {valid}/20 有效日，满 20 日可评估 ±25% 深度拐点。"
    elif state == "Trend":
        g_txt = f"当前 60D 对半变化 {growth:+.1f}%" if growth is not None else "深度变化待算"
        next_proof = f"已满 {valid} 有效日（{g_txt}）；需跨 60D 深度变化 ≥±25% 才触发 Inflection Watch。"
    elif state == "Inflection Watch":
        next_proof = f"已触发短线深度预警（{direction}）；需满 60 有效日且 ≥2 个 GPU 家族同向 ≥25% 方可确认。"
    else:
        next_proof = f"已满 {valid} 有效日且多家族深度同向确认（{direction}）；持续跟踪反转信号。"

    growth_txt = f"，60D 深度变化 {growth:+.1f}%" if growth is not None else ""
    if state == "Confirmed":
        fams = expanding_fams if direction == "loosening" else shrinking_fams
        state_basis = f"订单簿已满 {valid} 日{growth_txt}，且 {'、'.join(fams)} 等 ≥2 个家族同向 ≥25%，确认{direction}"
    elif state == "Inflection Watch":
        state_basis = f"订单簿已满 {valid} 日{growth_txt}，触发 ±25% 深度预警（{direction}）"
    elif state == "Trend":
        state_basis = f"订单簿已积累 {valid} 个有效日（≥10 达标{growth_txt}）；未触发 ±25% 拐点阈值；最新 offers {depth['depthLatestTotalOffers']}"
    else:
        state_basis = f"订单簿仅 {valid} 个有效日（<10，仅观测点）；最新 offers {depth['depthLatestTotalOffers']}"

    return {
        "clock_id": "capacity",
        "stateBasis": state_basis,
        "title": "Capacity & Utilization",
        "natural_frequency": "daily",
        "state": state,
        "direction": direction,
        "basis": "订单簿 offer 数与可租 GPU 总量（60D 对半窗口）+ 跨 GPU 家族广度验证；供应商覆盖为截面快照。",
        "confirms": [
            "松动：60D 深度扩大 ≥25% 且 ≥20 有效日（Watch）；≥60 日且 ≥2 家族同向扩大（Confirmed）",
            "紧缩：60D 深度收缩 ≥25% 且 ≥20 有效日（Watch）；≥60 日且 ≥2 家族同向收缩（Confirmed）",
        ],
        "disconfirms": ["单一来源驱动", "GPU 构成漂移"],
        "next_proof_point": next_proof,
        "watch": {
            "loosening": {
                "triggered": loosening_watch,
                "conditions": [
                    {"condition": "深度扩大 ≥25% 且 ≥20 日", "met": loosening_watch, "evidence": expanding_fams},
                    {"condition": "≥60 有效日且 ≥2 家族同向扩大（Confirmed）", "met": loosening_confirmed, "evidence": expanding_fams},
                ],
            },
            "intensifying": {
                "triggered": intensifying_watch,
                "conditions": [
                    {"condition": "深度收缩 ≥25% 且 ≥20 日", "met": intensifying_watch, "evidence": shrinking_fams},
                    {"condition": "≥60 有效日且 ≥2 家族同向收缩（Confirmed）", "met": intensifying_confirmed, "evidence": shrinking_fams},
                ],
            },
        },
        "metrics": {
            "depthValidDates": valid,
            "latestTotalOffers": depth.get("depthLatestTotalOffers"),
            "depthGrowthPct": growth,
            "expandingFamilies": expanding_fams,
            "shrinkingFamilies": shrinking_fams,
            "latestGpuCapacity": gpu_daily[max(gpu_daily)] if gpu_daily else None,
            "providerSnapshotRows": len(provider_rows),
            "providersCovered": len(providers),
        },
        "blockers": blockers,
        "sources": ["gpu_orderbook", "neocloud_provider_prices"],
    }


def evaluate_demand(data: Dict[str, Any]) -> Dict[str, Any]:
    """Demand：OpenRouter 完整周用量 proxy + 牌价账本调价事件 + OTPI 实现价。"""
    cost_index = _load_cost_index(data)
    weeks = cost_index.get("weeks") or []
    complete_weeks = complete_week_count(weeks)
    latest = weeks[-1] if weeks else {}

    rev_stats = _count_recent_price_revisions(
        data.get("price_ledger") or (data.get("active_prices") or {}).get("data") or {}
    )
    cuts = rev_stats["cuts"]
    hikes = rev_stats["hikes"]
    otpi_rows = (data.get("reference", {}).get("datasets", {}).get("ornnOtpi")) or []
    otpi_series = _series_by_key(otpi_rows, "indexValue")
    otpi_30d = {
        lab: chg
        for lab, pts in sorted(otpi_series.items())
        if (chg := _change_pct_window(pts, 30)) is not None
    }

    if complete_weeks == 0:
        state, blockers = "Unobservable", ["no_usage_series"]
        state_basis = "尚无可用周度用量数据"
    elif complete_weeks >= 52:
        state, blockers = "Trend", []
        state_basis = (
            f"OpenRouter 用量 {complete_weeks} 个完整周（已剔除抓取窗口起点的残周）达标（≥52）；"
            "但用量为公开 proxy——契约规定 proxy 不得升级 Inflection，封顶 Trend 属纪律而非保守"
        )
    else:
        state, blockers = "Observing", [f"incomplete_weeks_{complete_weeks}_of_52"]
        state_basis = (
            f"OpenRouter 当前 {complete_weeks}/52 个完整周（已剔除残周，仍缺 {52 - complete_weeks} 周达标）；"
            "且用量为公开 proxy，后续即便满 52 周也封顶 Trend"
        )
    blockers.append("proxy_ceiling_requires_official_usage_for_inflection")

    return {
        "clock_id": "demand_unit_economics",
        "stateBasis": state_basis,
        "title": "Demand & Unit Economics",
        "natural_frequency": "weekly/event",
        "state": state,
        "direction": None,
        "basis": "OpenRouter 完整周公开 proxy（封顶 Trend）+ 活跃模型牌价账本真实调价点 + Ornn OTPI 已实现 token 价。",
        "confirms": [
            "Inflection：非 proxy usage 序列出现拐点 + 多个真实 token 降价",
            "Confirmed：两个官方 usage 序列且商业化持续改善",
        ],
        "disconfirms": ["降价未换来用量上升", "重复目录快照冒充连续曲线"],
        "next_proof_point": (
            f"补齐至 52 个完整周（当前 {complete_weeks}/52）；OTPI 与推理成本持续按日累积。"
            if complete_weeks < 52
            else "受公开 proxy 封顶限制；继续跟踪 Ornn OTPI 成交 token 价与推理毛利空间。"
        ),
        "watch": {
            "loosening": {"triggered": False, "conditions": [{"condition": "受 proxy 天花板限制", "met": False}]},
            "intensifying": {"triggered": False, "conditions": [{"condition": "受 proxy 天花板限制", "met": False}]},
        },
        "metrics": {
            "completeWeeks": complete_weeks,
            "latestWeeklyTokens": latest.get("total_tokens"),
            "recentPriceCutModels": cuts,
            "recentPriceHikeModels": hikes,
            "recentPriceNetBreadth": hikes - cuts,
            "otpiLabsCovered": len(otpi_series),
            "otpiLatestDate": max((row["date"] for row in otpi_rows), default=None),
            "otpiChange30dByLab": otpi_30d,
        },
        "blockers": blockers,
        "sources": ["openrouter_cost_index", "openrouter_active_prices", "ornn_otpi"],
    }


def _load_cost_index(data: Dict[str, Any]) -> Dict[str, Any]:
    payload = data.get("cost_index")
    if payload is not None:
        return payload
    return {}


def _count_recent_price_revisions(active_price_data: Dict[str, Any], window_days: int = 90) -> Dict[str, int]:
    """Count trailing-window bare-slug price hikes AND cuts (excludes :batch/:tee/:free variants)."""
    if not isinstance(active_price_data, dict):
        return {"cuts": 0, "hikes": 0, "netBreadth": 0}
    history = active_price_data.get("models") or active_price_data.get("history") or {}
    as_of_raw = active_price_data.get("asOf")
    anchor = parse_iso_day(as_of_raw) if as_of_raw else None
    cutoff = (anchor or datetime.now(timezone.utc).date()) - timedelta(days=window_days)
    cut_models = set()
    hike_models = set()
    for model_id, entry in history.items():
        # Bare slugs only: prevent :batch/:tee/:exacto/:nitro/:free double-counting
        if ":" in str(model_id):
            continue
        if not isinstance(entry, dict):
            continue
        points = entry.get("points") or []
        parsed = []
        for point in points:
            try:
                day = datetime.strptime(str(point[0])[:10], "%Y-%m-%d").date()
            except (ValueError, TypeError, IndexError):
                continue
            if len(point) >= 3 and isinstance(point[1], (int, float)) and isinstance(point[2], (int, float)):
                parsed.append((day, float(point[1]), float(point[2])))
        parsed.sort(key=lambda item: item[0])
        # Track the latest price change whose effective date falls within the trailing window
        last_dir = None
        for i in range(1, len(parsed)):
            d_cur, _in_cur, out_cur = parsed[i]
            _d_prev, _in_prev, out_prev = parsed[i - 1]
            if d_cur < cutoff:
                continue
            if out_cur < out_prev - 1e-9:
                last_dir = "cut"
            elif out_cur > out_prev + 1e-9:
                last_dir = "hike"
        if last_dir == "cut":
            cut_models.add(model_id)
        elif last_dir == "hike":
            hike_models.add(model_id)
    return {
        "cuts": len(cut_models),
        "hikes": len(hike_models),
        "netBreadth": len(hike_models) - len(cut_models),
    }


def _count_recent_price_cuts(active_price_data: Dict[str, Any], window_days: int = 90) -> int:
    return _count_recent_price_revisions(active_price_data, window_days=window_days)["cuts"]


def _fiscal_quarters(rows: List[Dict[str, Any]]) -> Dict[str, List[Tuple[int, int]]]:
    """委托 canonical_metrics，返回每家公司去重后的单季 (fy, q) 列表。"""
    return {
        company: [(fy, q) for fy, q, _val in quarters]
        for company, quarters in capex_fiscal_quarters(rows).items()
    }


def evaluate_commitment(data: Dict[str, Any]) -> Dict[str, Any]:
    """Commitment：季度 CAPEX 轨迹 + 活跃财年 guidance 修订方向 + 实际 CAPEX 验证 + 合约区间。"""
    rows = data.get("capex", {}).get("rows") or []
    by_company_vals = capex_fiscal_quarters(rows)
    by_company = {c: [(fy, q) for fy, q, _v in qs] for c, qs in by_company_vals.items()}

    qualified = 0
    quarter_counts: Dict[str, int] = {}
    actual_up_companies: List[str] = []
    actual_down_companies: List[str] = []
    for company, q_vals in by_company_vals.items():
        quarters = [(fy, q) for fy, q, _v in q_vals]
        consecutive = 1
        best = 1
        for prev, cur in zip(quarters, quarters[1:]):
            expected = (prev[0], prev[1] + 1) if prev[1] < 4 else (prev[0] + 1, 1)
            if cur == expected:
                consecutive += 1
                best = max(best, consecutive)
            else:
                consecutive = 1
        quarter_counts[company] = best
        if best >= 3:
            qualified += 1
        if len(q_vals) >= 2:
            prev_q, cur_q = q_vals[-2], q_vals[-1]
            expected_next = (prev_q[0], prev_q[1] + 1) if prev_q[1] < 4 else (prev_q[0] + 1, 1)
            if (cur_q[0], cur_q[1]) == expected_next and prev_q[2] > 0:
                qoq = cur_q[2] / prev_q[2] - 1.0
                if qoq >= 0.02:
                    actual_up_companies.append(company)
                elif qoq <= -0.02:
                    actual_down_companies.append(company)

    # 统一走 canonical_metrics：按 (company, fiscalYear) 分桶，只看各公司最新活跃财年/自然年指引
    _q_bars, guidance_buckets = capex_quarterly_and_guidance(rows)
    gdir = latest_guidance_directions(guidance_buckets)
    up_companies = gdir["up"]
    down_companies = gdir["down"]
    mixed_guidance = bool(up_companies and down_companies)

    loosening_watch = len(down_companies) >= 2
    intensifying_watch = len(up_companies) >= 2
    actual_confirms_loosening = len(actual_down_companies) >= 2
    actual_confirms_intensifying = len(actual_up_companies) >= 2

    bands = []
    for row in (data.get("reference", {}).get("datasets", {}).get("semiContract1y")) or []:
        if row.get("series") == "H100-1y" and row.get("lowValue") and row.get("highValue"):
            bands.append((_parse_day(row.get("date") or ""), (row["lowValue"] + row["highValue"]) / 2))
    bands = sorted(b for b in bands if b[0])
    contract_direction = None
    if len(bands) >= 2:
        delta = bands[-1][1] - bands[0][1]
        contract_direction = "rising" if delta > 0 else ("falling" if delta < 0 else "flat")

    blockers: List[str] = []
    direction: Optional[str] = None
    if not by_company and not up_companies and not down_companies:
        state = "Unobservable"
        blockers.append("no_capex_actuals")
    elif loosening_watch and actual_confirms_loosening and not up_companies:
        state, direction = "Confirmed", "loosening"
    elif intensifying_watch and actual_confirms_intensifying and not down_companies:
        state, direction = "Confirmed", "intensifying"
    elif loosening_watch or intensifying_watch:
        state = "Inflection Watch"
        direction = "loosening" if loosening_watch else "intensifying"
        if mixed_guidance:
            blockers.append("mixed_guidance_revisions_block_confirmed")
    elif qualified >= 3:
        state = "Trend"
    else:
        state = "Observing"
        blockers.append(f"companies_with_3_consecutive_quarters_{qualified}_of_3")
        if quarter_counts:
            top = sorted(quarter_counts.items(), key=lambda kv: (-kv[1], kv[0]))[0]
            blockers.append(f"longest_true_quarter_run_{top[1]}_({top[0]})_needs_3")

    if state == "Confirmed":
        cos = up_companies if direction == "intensifying" else down_companies
        act = actual_up_companies if direction == "intensifying" else actual_down_companies
        state_basis = f"指引修订（{'、'.join(cos)}）已获后续单季实际 CAPEX 同向验证（{'、'.join(act)}），确认{direction}"
    elif state == "Inflection Watch":
        if mixed_guidance:
            state_basis = (
                f"活跃财年指引分化：上修 {'、'.join(up_companies)}，下调 {'、'.join(down_companies)}；"
                "单边 ≥2 家触发 Watch，但存在反向修订故暂不升级 Confirmed"
            )
        elif intensifying_watch:
            state_basis = f"{len(up_companies)} 家公司最新活跃财年指引上修（{'、'.join(up_companies)}）触发紧缩 Watch"
        else:
            state_basis = f"{len(down_companies)} 家公司最新活跃财年指引下修（{'、'.join(down_companies)}）触发松动 Watch"
    elif state == "Trend":
        state_basis = f"{qualified}/{len(by_company)} 家公司已有 ≥3 个连续单季 CAPEX；最新活跃财年无 ≥2 家同向指引修订"
    elif state == "Observing":
        state_basis = "季度数据积累中（≥3 家公司达 3 连续季度后进 Trend）"
    else:
        state_basis = "无可用 CAPEX 披露"

    return {
        "clock_id": "commitment_monetization",
        "stateBasis": state_basis,
        "title": "Commitment & Monetization",
        "natural_frequency": "quarterly/event",
        "state": state,
        "direction": direction,
        "basis": "SEC/官方单季 CAPEX actual（按财季去重，不插值）+ 各公司最新活跃财年指引修订 + SemiAnalysis H100 1Y 合约带。",
        "confirms": [
            "松动：≥2 家公司活跃财年指引下修（Watch）且 ≥2 家后续单季 actual 环比下降（Confirmed）",
            "紧缩：≥2 家公司活跃财年指引上修（Watch）且 ≥2 家后续单季 actual 环比上升、无反向指引下调（Confirmed）",
        ],
        "disconfirms": ["单季度数据冒充趋势", "旧财年历史修订冒充当季信号", "指引与实际支出分化"],
        "next_proof_point": "下一财报季更新 SEC 单季 actual 与活跃财年指引修订；关注指引分化是否收敛。",
        "watch": {
            "loosening": {
                "triggered": loosening_watch,
                "conditions": [
                    {"condition": ">=2 家公司最新活跃财年 guidance 下修", "met": loosening_watch, "evidence": down_companies},
                    {"condition": ">=2 家公司后续单季 actual 环比下降（Confirmed）", "met": actual_confirms_loosening, "evidence": actual_down_companies},
                ],
            },
            "intensifying": {
                "triggered": intensifying_watch,
                "conditions": [
                    {"condition": ">=2 家公司最新活跃财年 guidance 上修", "met": intensifying_watch, "evidence": up_companies},
                    {"condition": ">=2 家公司后续单季 actual 环比上升（Confirmed）", "met": actual_confirms_intensifying, "evidence": actual_up_companies},
                    {"condition": "合约区间同向（旁证）", "met": contract_direction == "rising"},
                ],
            },
        },
        "metrics": {
            "companiesCovered": len(by_company),
            "companiesWith3ConsecutiveQuarters": qualified,
            "maxConsecutiveQuarters": max(quarter_counts.values()) if quarter_counts else 0,
            "consecutiveQuartersByCompany": dict(sorted(quarter_counts.items())),
            "guidanceRevisedUp": up_companies,
            "guidanceRevisedDown": down_companies,
            "mixedGuidance": mixed_guidance,
            "actualCapexQoQUp": sorted(actual_up_companies),
            "actualCapexQoQDown": sorted(actual_down_companies),
            "h100ContractDirectionSinceStart": contract_direction,
            "h100ContractFirstMidpoint": round(bands[0][1], 3) if bands else None,
            "h100ContractLatestMidpoint": round(bands[-1][1], 3) if bands else None,
        },
        "blockers": blockers,
        "sources": ["sec_capex", "semianalysis_contract"],
    }


def compute_weekly_deltas(report: Dict[str, Any], history_dir: Path) -> Dict[str, Any]:
    """对比今日与约 7 天前历史快照，产出高频阅读所需的“过去 7 天真正发生了什么”。"""
    today_str = str(report.get("generatedAt") or "")[:10]
    today = _parse_day(today_str)
    if today is None or not history_dir.is_dir():
        return {"baselineDate": None, "daysApart": None, "items": []}

    target = today - timedelta(days=7)
    candidates: List[Tuple[int, date, Path]] = []
    for path in sorted(history_dir.glob("*.json")):
        snap_day = _parse_day(path.stem)
        if snap_day is None or snap_day >= today:
            continue
        age = (today - snap_day).days
        if 1 <= age <= 30:
            candidates.append((abs((snap_day - target).days), snap_day, path))
    if not candidates:
        return {"baselineDate": None, "daysApart": None, "items": []}

    candidates.sort(key=lambda item: (item[0], -item[1].toordinal()))
    _, base_day, base_path = candidates[0]
    try:
        prev_report = json.loads(base_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"baselineDate": None, "daysApart": None, "items": []}

    prev_map = {c.get("clock_id"): c for c in prev_report.get("clocks") or [] if isinstance(c, dict)}
    cur_map = {c.get("clock_id"): c for c in report.get("clocks") or [] if isinstance(c, dict)}
    items: List[Dict[str, Any]] = []

    for cid in ("supply_price", "capacity", "demand_unit_economics", "commitment_monetization"):
        cur = cur_map.get(cid)
        prev = prev_map.get(cid)
        if not cur or not prev:
            continue
        if (cur.get("state"), cur.get("direction")) != (prev.get("state"), prev.get("direction")):
            items.append({
                "clock": cur.get("title"),
                "kind": "state_change",
                "text": (
                    f"{cur.get('title')} 状态变更：{prev.get('state')}({prev.get('direction') or 'neutral'})"
                    f" → {cur.get('state')}({cur.get('direction') or 'neutral'})"
                ),
            })

    # Supply: 30D 面板显著变动或新增背离
    cur_sp = (cur_map.get("supply_price") or {}).get("metrics") or {}
    prev_sp = (prev_map.get("supply_price") or {}).get("metrics") or {}
    cur_div = set(cur_sp.get("divergentFamilies") or [])
    prev_div = set(prev_sp.get("divergentFamilies") or [])
    if cur_div - prev_div:
        items.append({
            "clock": "Supply Price",
            "kind": "divergence",
            "text": f"新增跨层背离：{'、'.join(sorted(cur_div - prev_div))} 挂牌与成交层方向相反",
        })
    cur_panels = cur_sp.get("frontierPanels") or {}
    prev_panels = prev_sp.get("frontierPanels") or {}
    movers = []
    for pid, node in sorted(cur_panels.items()):
        c_now = (node or {}).get("change30dPct")
        c_prev = (prev_panels.get(pid) or {}).get("change30dPct")
        if isinstance(c_now, (int, float)) and isinstance(c_prev, (int, float)) and abs(c_now - c_prev) >= 3.0:
            movers.append(f"{pid} 30D {c_prev:+.1f}%→{c_now:+.1f}%")
    if movers:
        items.append({
            "clock": "Supply Price",
            "kind": "panel_move",
            "text": "价格动量显著变化：" + "；".join(movers[:3]),
        })

    # Capacity: 订单簿 offers 变动
    cur_cap = (cur_map.get("capacity") or {}).get("metrics") or {}
    prev_cap = (prev_map.get("capacity") or {}).get("metrics") or {}
    o_now, o_prev = cur_cap.get("latestTotalOffers"), prev_cap.get("latestTotalOffers")
    if isinstance(o_now, int) and isinstance(o_prev, int) and o_prev > 0:
        pct = (o_now / o_prev - 1) * 100
        if abs(pct) >= 5.0:
            items.append({
                "clock": "Capacity",
                "kind": "depth_move",
                "text": f"在架订单簿 offers：{o_prev} → {o_now}（{pct:+.1f}%）",
            })

    # Commitment: 指引上下修名单变动
    cur_cm = (cur_map.get("commitment_monetization") or {}).get("metrics") or {}
    prev_cm = (prev_map.get("commitment_monetization") or {}).get("metrics") or {}
    if (cur_cm.get("guidanceRevisedUp"), cur_cm.get("guidanceRevisedDown")) != (
        prev_cm.get("guidanceRevisedUp"), prev_cm.get("guidanceRevisedDown")
    ):
        items.append({
            "clock": "Commitment",
            "kind": "guidance_change",
            "text": (
                f"活跃指引修订更新：上修 {'、'.join(cur_cm.get('guidanceRevisedUp') or []) or '无'}，"
                f"下调 {'、'.join(cur_cm.get('guidanceRevisedDown') or []) or '无'}"
            ),
        })

    return {
        "baselineDate": base_day.isoformat(),
        "daysApart": (today - base_day).days,
        "items": items,
    }


def evaluate_report(data_dir: Path, history_dir: Optional[Path] = None) -> Dict[str, Any]:
    def opt(name: str) -> Dict[str, Any]:
        path = data_dir / name
        return _load(path) if path.exists() else {}

    archive_base = data_dir.parent / "archive"
    data = {
        "cost_index": opt("openrouter_cost_index.json"),
        "price_ledger": opt("openrouter_price_ledger.json"),
        "active_prices": opt("openrouter_active_price_history.json"),
        "capex": opt("capex_official_history.json"),
        "orderbook": load_dataset_payload(
            archive_dir=archive_base / "orderbook",
            legacy_path=data_dir / "gpu_orderbook_history.json",
        ),
        "reference": opt("reference_index_history.json"),
        "neocloud": load_dataset_payload(
            archive_dir=archive_base / "neocloud",
            legacy_path=data_dir / "neocloud_provider_price_history.json",
        ),
    }
    clocks = [
        evaluate_supply(data),
        evaluate_capacity(data),
        evaluate_demand(data),
        evaluate_commitment(data),
    ]
    for clock in clocks:
        assert clock["state"] in STATES, clock["clock_id"]
    report: Dict[str, Any] = {
        "generatedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "inputs": sorted(p.name for p in data_dir.glob("*.json")),
        "clocks": clocks,
        "methodology": {
            "states": list(STATES),
            "bidirectional": "每个时钟并行评估松动(loosening)与紧缩(intensifying)两套 Watch 条件。",
            "discipline": "证据不足保持低状态；跨层背离单列不强行确认；proxy 用量封顶 Trend；季度数据不插值。",
        },
    }
    if history_dir is not None:
        report["whatChanged"] = compute_weekly_deltas(report, history_dir)
    return report


def render_markdown(report: Dict[str, Any]) -> str:
    lines = [
        f"# Thesis State | {report['generatedAt']}",
        "",
        "| 时钟 | 状态 | 方向 | 关键读数 | 下一个证明点 |",
        "|---|---|---|---|---|",
    ]
    for clock in report["clocks"]:
        key = ""
        metrics = clock.get("metrics", {})
        if clock["clock_id"] == "supply_price":
            fp = metrics.get("frontierPanels", {})
            key = "; ".join(
                f"{s} 30D {v['change30dPct']}%" for s, v in sorted(fp.items()) if v.get("change30dPct") is not None
            ) or "30D 变化待积累"
            div = metrics.get("divergentFamilies") or []
            if div:
                key += f" | ⚠背离: {'/'.join(div)}"
        elif clock["clock_id"] == "capacity":
            key = f"订单簿 {metrics.get('depthValidDates')} 日 · 最新 offers {metrics.get('latestTotalOffers')}"
        elif clock["clock_id"] == "demand_unit_economics":
            key = f"{metrics.get('completeWeeks')} 完整周 · 近90日调价 ↑{metrics.get('recentPriceHikeModels', 0)}/↓{metrics.get('recentPriceCutModels', 0)}"
        else:
            up = metrics.get("guidanceRevisedUp") or []
            dn = metrics.get("guidanceRevisedDown") or []
            key = f"{metrics.get('companiesWith3ConsecutiveQuarters')}/{metrics.get('companiesCovered')} 家达3连续季"
            if up or dn:
                key += f" · 指引 ↑{len(up)}/↓{len(dn)}"
        direction = clock.get("direction") or "-"
        lines.append(f"| {clock['title']} | **{clock['state']}** | {direction} | {key} | {clock['next_proof_point']} |")
    delta = report.get("whatChanged") or {}
    if delta.get("items"):
        lines += ["", f"## 相对 {delta.get('baselineDate')} 的关键变化", ""]
        for item in delta["items"]:
            lines.append(f"- **{item['clock']}**：{item['text']}")
    lines.append("")
    return "\n".join(lines)


def generate_executive_summary(clocks: List[Dict[str, Any]], facts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """四时钟 → 30 秒简报。只使用时钟指标和调用方注入的事实，不写死数字。"""
    facts = facts or {}

    def unevaluated(reason: str) -> Dict[str, Any]:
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

    if not clocks:
        return unevaluated("四时钟未运行")
    clock_map = {c.get("clock_id"): c for c in clocks}
    required = ("supply_price", "capacity", "demand_unit_economics", "commitment_monetization")
    missing = [clock_id for clock_id in required if clock_id not in clock_map]
    if missing:
        return unevaluated(f"缺少时钟 {'、'.join(missing)}")
    supply = clock_map.get("supply_price") or {}
    capacity = clock_map.get("capacity") or {}
    demand = clock_map.get("demand_unit_economics") or {}
    commitment = clock_map.get("commitment_monetization") or {}

    supply_state = str(supply.get("state") or "Observing")
    supply_dir = supply.get("direction")
    commit_dir = commitment.get("direction")
    sp_metrics = supply.get("metrics") or {}
    divergent = sp_metrics.get("divergentFamilies") or []
    ups = list(dict.fromkeys(facts.get("guidanceUp") or []))
    downs = list(dict.fromkeys(facts.get("guidanceDown") or []))
    div_note = f"（注：{'、'.join(divergent)} 挂牌与成交背离，未计入确认）" if divergent else ""

    if supply_state == "Confirmed" and supply_dir == "intensifying":
        if downs:
            stance, level = "现货偏紧，但资本开支指引不是单边上修", "intensifying"
            narrative = (
                f"供给价格长窗口确认偏紧{div_note}。指引里同时有上移和下移，不能写成两套时钟同向上修。"
                if ups
                else f"供给价格长窗口确认偏紧{div_note}。指引里出现下移，不能写成云厂商承诺继续加码。"
            )
        elif commit_dir == "intensifying" and ups:
            stance, level = "现货偏紧，部分公司上修了指引", "intensifying"
            narrative = f"供给价格时钟为 Confirmed·intensifying{div_note}。指引上修只覆盖名单里的公司，不是五家一起加码。"
        else:
            stance, level = "现货价格偏紧，资本开支指引并未同向确认", "intensifying"
            narrative = f"供给价格时钟为 Confirmed·intensifying{div_note}。资本开支指引没有同步上修，不能把现货涨价写成云厂商承诺已全面加码。"
    elif supply_state == "Confirmed" and supply_dir == "loosening":
        stance, level = "供给价格长窗口确认松动", "loosening"
        narrative = f"前沿卡价格的 90 日窗口已确认下行{div_note}。是否伴随订单簿变厚，要看容量时钟，不能只靠这一句。"
    elif supply_state == "Inflection Watch":
        stance, level = "供给价格处于短线预警，尚未长窗口确认", "watch"
        narrative = f"30 日条件已触发，方向是 {supply_dir or '未标注'}{div_note}。90 日跨来源确认还没成立。"
    else:
        stance, level = "各周期信号尚未共振出单一方向", "neutral"
        narrative = f"价格、容量、用量、资本开支没有同时指向一边{div_note}。读细分代际，不要读一个总判断。"

    panels = sp_metrics.get("frontierPanels") or {}
    family_values: Dict[str, List[float]] = {}
    for name, item in panels.items():
        if not isinstance(item, dict):
            continue
        change = item.get("change90dPct")
        if not isinstance(change, (int, float)):
            continue
        family = str(name).split(":")[-1].replace(" SXM", "").strip()
        family_values.setdefault(family, []).append(float(change))
    family_order = ["B200", "H100", "H200"]
    panel_bits = []
    for family in family_order + sorted(set(family_values) - set(family_order)):
        values = family_values.get(family)
        if not values:
            continue
        lo, hi = min(values), max(values)
        tag = "⚠背离" if family in divergent else ""
        if len(values) == 1 or abs(hi - lo) < 0.05:
            panel_bits.append(f"{family} {lo:+.1f}%{tag}")
        else:
            panel_bits.append(f"{family} {lo:+.1f}% 至 {hi:+.1f}%（{len(values)} 源{tag}）")
    panel_text = "；".join(panel_bits) if panel_bits else "90日面板读数不足"

    gap_map = facts.get("listedGaps")
    gap_items: List[Tuple[str, float, Optional[str]]] = []
    if isinstance(gap_map, dict) and gap_map:
        for label in ("H100", "H200", "B200"):
            item = gap_map.get(label) or {}
            value = item.get("value") if isinstance(item, dict) else item
            as_of = item.get("date") if isinstance(item, dict) else None
            if isinstance(value, (int, float)):
                gap_items.append((label, float(value), str(as_of) if as_of else None))
    else:
        for label, key in (("H100", "listedGapH100"), ("H200", "listedGapH200"), ("B200", "listedGapB200")):
            value = facts.get(key)
            if isinstance(value, (int, float)):
                gap_items.append((label, float(value), None))
    gap_dates = [as_of for _, _, as_of in gap_items if as_of]
    same_date = bool(gap_dates) and len(set(gap_dates)) == 1
    gap_bits = [
        f"{label} {value:.1f}%" + ("" if same_date or not as_of else f"（{as_of}）")
        for label, value, as_of in gap_items
    ]
    if gap_bits:
        if same_date:
            date_text = f"快照日期：{gap_dates[0]}。"
        elif gap_dates:
            date_text = "快照日期见各读数。"
        else:
            date_text = "快照日期未注入。"
        capacity_text = (
            f"报价虚低度：{'，'.join(gap_bits)}。{date_text}"
            "这是快照，不是趋势；虚低度高表示最低挂牌价和最低在库价分开。"
        )
    else:
        capacity_text = "报价虚低度本轮没有注入最新读数，不引用记忆中的旧百分比。订单簿天数见容量时钟。"

    tokens = (demand.get("metrics") or {}).get("latestWeeklyTokens")
    latest_week = facts.get("latestTokenWeek")
    if isinstance(tokens, (int, float)):
        token_text = f"{tokens / 1e12:.1f}T" + (f"（{latest_week}）" if latest_week else "")
    else:
        token_text = "无最新周读数"
    cuts = (demand.get("metrics") or {}).get("recentPriceCutModels")
    hikes = (demand.get("metrics") or {}).get("recentPriceHikeModels")
    cuts_text = f"↑{hikes} / ↓{cuts}" if isinstance(cuts, int) and isinstance(hikes, int) else (str(cuts) if isinstance(cuts, int) else "未计数")
    demand_blockers = " ".join(str(b) for b in demand.get("blockers") or [])
    demand_suffix = " · 公开 proxy" if "proxy" in demand_blockers else ""
    if ups or downs:
        commit_text = (
            f"指引上移：{'、'.join(ups) or '无'}；下移或收紧：{'、'.join(downs) or '无'}。"
            "只覆盖名单内公司，不能外推为全行业。"
        )
    else:
        commit_text = "本轮没有注入可核对的指引修订名单。看 CAPEX 区的指引条，不要用旧财报季的上修代替当前结论。"
    depth_days = (capacity.get("metrics") or {}).get("depthValidDates")
    depth_badge = f"订单簿 {depth_days} 日" if isinstance(depth_days, int) else "订单簿见时钟"
    disconfirms = [str(x) for x in (supply.get("disconfirms") or []) if x]
    risk_notice = (
        "供给时钟的反证条件：" + "；".join(disconfirms) + "。任一条成立，当前方向就不能外推。"
        if disconfirms
        else "时钟文件没有给出反证条件，本页不代写。"
    )

    takeaways = [
        {
            "clock": "Supply Price",
            "title": "现货价格",
            "badge": f"{supply_state} · {supply_dir or 'neutral'}",
            "text": f"90 日面板：{panel_text}。这些是时钟用来确认的面板读数（成交、综合、正规 on-demand 挂牌），不是单一挂牌价。哪一代没进确认名单，就不能写成同涨。",
        },
        {
            "clock": "Capacity",
            "title": "在库与挂牌水分",
            "badge": f"{capacity.get('state') or 'Observing'} · {depth_badge}",
            "text": capacity_text,
        },
        {
            "clock": "Demand",
            "title": "Token 用量",
            "badge": f"{demand.get('state') or 'Observing'}{demand_suffix}",
            "text": f"最新完整周 token {token_text}。近 90 日裸模型调价 {cuts_text}。用量是公开榜代理，不能乘牌价篮子估算全市场支出。",
        },
        {
            "clock": "Commitment",
            "title": "资本开支指引",
            "badge": f"{commitment.get('state') or 'Observing'} · {commitment.get('direction') or 'neutral'}",
            "text": commit_text,
        },
    ]
    return {
        "generatedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "macroStance": stance,
        "stanceLevel": level,
        "coreNarrative": narrative,
        "takeaways": takeaways,
        "riskNotice": risk_notice,
    }


def format_freshness_business(source: str, status: str) -> Optional[Dict[str, str]]:
    """工程状态 → 买方能读的一句。没有映射就返回 None，调用方保留原状态。"""
    table = {
        ("sec_capex", "current_for_frequency"): {
            "title": "季度财报仍在披露节奏内",
            "desc": "最近一期官方资本开支已入库。频率达标不等于本期重新抓到了新文件。",
        },
        ("sec_capex", "blocked"): {
            "title": "官方资本开支已超过允许的披露间隔",
            "desc": "超过 150 天没有新的可用披露，发布应被挡住。",
        },
        ("foundry_signals", "failed_using_last_good"): {
            "title": "Foundry 已退出价格图",
            "desc": "2026-09-27 起价格图改用供应商租赁数据集。本行失败不代表页面价格停更。",
        },
        ("foundry_signals", "stale_last_good"): {
            "title": "Foundry 暂用旧文件，且已不喂价格图",
            "desc": "宽限内不阻塞发布。价格图不读这一行。",
        },
        ("gpufinder_market", "current_for_frequency"): {
            "title": "紧张度按轨道到期采集",
            "desc": "未到期日不发请求。可用率窗口内的逐日点仍保留。",
        },
    }
    return table.get((source, status))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=Path("tracker_data/backfills"))
    parser.add_argument("--out-dir", type=Path, default=Path("tracker_data/thesis_states"))
    args = parser.parse_args()

    history_dir = args.out_dir / "history"
    report = evaluate_report(args.data_dir, history_dir=history_dir)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    history_dir.mkdir(parents=True, exist_ok=True)
    today_iso = report["generatedAt"][:10]
    (history_dir / f"{today_iso}.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    month = today_iso[:7]
    lines = [
        f"# 时钟月度审计 | {month}",
        "",
        "> 每次刷新覆盖更新当月文件；历史轨迹见 history/ 目录。",
        "",
    ]
    for c in report["clocks"]:
        m_ = c.get("metrics", {})
        key = {
            k: v
            for k, v in m_.items()
            if isinstance(v, (int, str, float)) or (isinstance(v, list) and len(str(v)) < 120)
        }
        lines += [
            f"## {c['title']} — {c['state']}" + (f"（{c['direction']}）" if c.get("direction") else ""),
            f"- 状态依据：{c.get('stateBasis', '')}",
            f"- 下一个证明点：{c['next_proof_point']}",
            f"- 关键指标：`{json.dumps(key, ensure_ascii=False)[:320]}`",
            f"- 阻塞项：{c['blockers'] or '无'}",
            "",
        ]
    (args.out_dir / f"clock_audit_{month}.md").write_text("\n".join(lines), encoding="utf-8")
    (args.out_dir / "latest-thesis-state.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (args.out_dir / "latest-thesis-state.md").write_text(render_markdown(report), encoding="utf-8")
    print(json.dumps({
        "output": str(args.out_dir / "latest-thesis-state.json"),
        "states": {c["clock_id"]: c["state"] for c in report["clocks"]},
        "publishable": True,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
