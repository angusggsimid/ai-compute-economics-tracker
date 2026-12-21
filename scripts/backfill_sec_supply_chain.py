#!/usr/bin/env python3
"""Fetch live SEC EDGAR 10-Q/10-K CompanyFacts for Line A4 (Inventory/DIO/GM% & Equipment Forward Orders).

Tab 1 — Chip / HBM / Server Inventory, DIO & Gross Margin Health:
  - Primary:  NVDA (AI GPU), MU (HBM/Memory), SMCI (AI Server ODM)
  - Secondary: AMD (AI GPU/CPU)
  - Caveated: AVGO (AI ASIC/Networking — `excludeFromDioChart: true` due to VMware software mix)
  - Plus GAAP RPO static reference figures (MU, AVGO where tagged)

Tab 2 — Upstream Equipment Forward Orders (Power/Thermal vs WFE):
  - Power/Thermal: GEV (Rev YoY + GAAP RPO YoY%), ETN (Rev YoY), VRT (Rev YoY)
  - WFE Equipment: AMAT, LRCX (derive COGS = Rev - GP when quarterly COGS absent), KLAC
    (Rev YoY only — NEVER compute GAAP RPO for WFE; tagged with China mature-node caveat)

Accounting & Engineering Guards:
  - Strict SEC User-Agent header: "AI Compute Economics Research research@aicomputeeconomics.org"
  - Exact `actual_period_days = (end - start).days + 1` (standalone) or `d_cur - d_prev` (YTD-diff Q4)
  - `DIO = Inventory / COGS * actual_period_days` (handles 53-week / 14-week 98d Q4 like MU FY26 Q4)
  - ISO `YYYY-MM-DD` filed-date deduplication + form rank (`10-K/A > 10-K > 10-Q/A > 10-Q`)
  - GAAP structural reconciliation guard: `duration in [75, 105]` and `abs((Rev - COGS) - GP) / Rev < 0.01`
    (NO hard GM% > 80% ceiling — MU live Q3/Q4 > 80% GM is genuine standalone GAAP!)
  - Deterministic 3-tier inventory diagnostic tags:
      消化红灯 / 备货爬坡·良性 / 毛利承压·无积压 / 健康扩张 / 平稳
  - Atomic write to `tracker_data/backfills/sec_supply_chain.json`, preserving last-good on error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "tracker_data" / "backfills" / "sec_supply_chain.json"

SEC_USER_AGENT = "AI Compute Economics Research research@aicomputeeconomics.org"
SEC_FACTS_URL_TMPL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"

ALLOWED_FORMS = {"10-Q", "10-K", "10-Q/A", "10-K/A"}
FORM_RANK = {"10-K/A": 4, "10-K": 3, "10-Q/A": 2, "10-Q": 1}

REV_TAGS = [
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "Revenues",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
    "SalesRevenueNet",
]
COGS_TAGS = [
    "CostOfGoodsAndServicesSold",
    "CostOfRevenue",
    "CostOfGoodsSold",
    "CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization",
]
GP_TAGS = [
    "GrossProfit",
]
INV_TAGS = [
    "InventoryNet",
    "Inventories",
]
RPO_TAGS = [
    "RevenueRemainingPerformanceObligation",
]

COMPANIES: List[Dict[str, Any]] = [
    # Tab 1: Inventory / DIO / GM%
    {
        "ticker": "NVDA",
        "cik": "0001045810",
        "name": "NVIDIA",
        "role": "AI GPU",
        "tab": "inventory",
        "tier": "primary",
        "excludeFromDioChart": False,
        "rpoMode": "none",
    },
    {
        "ticker": "MU",
        "cik": "0000723125",
        "name": "Micron",
        "role": "HBM / Memory",
        "tab": "inventory",
        "tier": "primary",
        "excludeFromDioChart": False,
        "rpoMode": "reference",
        "rpoNote": "FY26 10-K GAAP RPO reference",
    },
    {
        "ticker": "SMCI",
        "cik": "0001375365",
        "name": "Supermicro",
        "role": "AI Server ODM",
        "tab": "inventory",
        "tier": "primary",
        "excludeFromDioChart": False,
        "rpoMode": "none",
    },
    {
        "ticker": "AMD",
        "cik": "0000002488",
        "name": "AMD",
        "role": "AI GPU / CPU",
        "tab": "inventory",
        "tier": "secondary",
        "excludeFromDioChart": False,
        "rpoMode": "none",
    },
    {
        "ticker": "AVGO",
        "cik": "0001730168",
        "name": "Broadcom",
        "role": "AI ASIC / Networking",
        "tab": "inventory",
        "tier": "caveated",
        "excludeFromDioChart": True,
        "caveat": "VMware软件并表拉低DIO，不纳入DIO折线图",
        "rpoMode": "reference",
        "rpoNote": "AI+VMware合并口径，仅作参考",
    },
    # Tab 2: Equipment Forward Orders — Power/Thermal
    {
        "ticker": "GEV",
        "cik": "0001996810",
        "name": "GE Vernova",
        "role": "Gas Power & Grid",
        "tab": "equipment",
        "segment": "power_thermal",
        "rpoMode": "actionable",
        "rpoNote": "Power & Electrification GAAP RPO",
    },
    {
        "ticker": "ETN",
        "cik": "0001551182",
        "name": "Eaton",
        "role": "Electrical / Power Mgmt",
        "tab": "equipment",
        "segment": "power_thermal",
        "rpoMode": "none",
    },
    {
        "ticker": "VRT",
        "cik": "0001674101",
        "name": "Vertiv",
        "role": "Thermal & Power Infra",
        "tab": "equipment",
        "segment": "power_thermal",
        "rpoMode": "none",
    },
    {
        "ticker": "POWL",
        "cik": "0000080420",
        "name": "Powell Industries",
        "role": "Switchgear & Substation Power",
        "tab": "equipment",
        "segment": "power_thermal",
        "rpoMode": "actionable",
        "rpoNote": "定制中高压开关柜 GAAP RPO（含工业/石化业务，与 GEV 构成双 RPO 交叉验证）",
    },
    # Tab 2: Equipment Forward Orders — WFE Semiconductor Equipment (NEVER compute GAAP RPO!)
    {
        "ticker": "AMAT",
        "cik": "0000006951",
        "name": "Applied Materials",
        "role": "WFE Equipment",
        "tab": "equipment",
        "segment": "wfe",
        "rpoMode": "never",
    },
    {
        "ticker": "LRCX",
        "cik": "0000707549",
        "name": "Lam Research",
        "role": "WFE Equipment",
        "tab": "equipment",
        "segment": "wfe",
        "rpoMode": "never",
    },
    {
        "ticker": "KLAC",
        "cik": "0000319201",
        "name": "KLA",
        "role": "WFE Inspection / Metrology",
        "tab": "equipment",
        "segment": "wfe",
        "rpoMode": "never",
    },
    # Tab 2 / Bullwhip: Advanced Packaging & High-End Test Equipment (NEVER compute GAAP RPO!)
    {
        "ticker": "ONTO",
        "cik": "0000704532",
        "name": "Onto Innovation",
        "role": "Adv. Packaging Inspection",
        "tab": "equipment",
        "segment": "adv_pkg_test",
        "rpoMode": "never",
        "caveat": "CoWoS/HBM 先进封装光学检测；不计算GAAP RPO",
    },
    {
        "ticker": "TER",
        "cik": "0000097210",
        "name": "Teradyne",
        "role": "GPU / HBM ATE Testing",
        "tab": "equipment",
        "segment": "adv_pkg_test",
        "rpoMode": "never",
        "caveat": "含部分机器人业务，仅看中位趋势；不计算GAAP RPO",
    },
]


def _sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _calendar_quarter(period_end: str) -> str:
    """Assign a fiscal quarter to the calendar quarter containing its midpoint (end - 45 days)."""
    mid = date.fromisoformat(period_end) - timedelta(days=45)
    q = (mid.month - 1) // 3 + 1
    return f"{mid.year:04d}-Q{q}"


def _extract_duration_by_tag(
    gaap: Dict[str, Any],
    tags: List[str],
    min_end: str = "2023-01-01",
) -> Dict[str, Dict[str, Dict[str, Any]]]:
    """Extract deduplicated standalone quarterly USD facts per tag (including YTD->Q4 diff within same tag & start)."""
    out_by_tag: Dict[str, Dict[str, Dict[str, Any]]] = {}

    for tag in tags:
        entries = ((gaap.get(tag) or {}).get("units") or {}).get("USD") or []
        if not entries:
            continue

        # Step 1: deduplicate strictly by (start, end) using latest ISO `filed` then `FORM_RANK`
        dedup_span: Dict[Tuple[str, str], Dict[str, Any]] = {}
        for f in entries:
            form = str(f.get("form") or "")
            if form not in ALLOWED_FORMS:
                continue
            val = f.get("val")
            start_s = str(f.get("start") or "")
            end_s = str(f.get("end") or "")
            filed_s = str(f.get("filed") or "")
            if (
                not isinstance(val, (int, float))
                or len(start_s) != 10
                or len(end_s) != 10
                or len(filed_s) != 10
            ):
                continue
            try:
                days = (date.fromisoformat(end_s) - date.fromisoformat(start_s)).days + 1
            except ValueError:
                continue
            if days < 70 or days > 385:
                continue

            key = (start_s, end_s)
            rank_key = (filed_s, FORM_RANK.get(form, 0))
            prev = dedup_span.get(key)
            if prev is None or rank_key > prev["rankKey"]:
                dedup_span[key] = {
                    "start": start_s,
                    "end": end_s,
                    "days": days,
                    "val": float(val),
                    "filed": filed_s,
                    "form": form,
                    "tag": tag,
                    "derivedQ4": False,
                    "rankKey": rank_key,
                }

        # Step 2: collect direct standalone quarters (75..105d) and YTD/FY spans grouped by identical start
        standalone: Dict[str, Dict[str, Any]] = {}
        ytd_by_start: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

        for rec in dedup_span.values():
            days = rec["days"]
            end_s = rec["end"]
            if 75 <= days <= 105:
                prev = standalone.get(end_s)
                if prev is None or rec["rankKey"] > prev["rankKey"]:
                    standalone[end_s] = rec
            elif 160 <= days <= 380:
                ytd_by_start[rec["start"]].append(rec)

        # Step 3: derive missing Q4 / standalone quarters strictly within identical (tag, start)
        for start_s, spans in ytd_by_start.items():
            # Keep best span per end date for this start_s
            by_end: Dict[str, Dict[str, Any]] = {}
            for sp in spans:
                prev = by_end.get(sp["end"])
                if prev is None or sp["rankKey"] > prev["rankKey"]:
                    by_end[sp["end"]] = sp
            ordered = sorted(by_end.values(), key=lambda x: x["end"])
            # Also include Q1 standalone starting on start_s if present (for Q2 derivation if ever needed)
            q1_candidates = [
                rec for rec in standalone.values() if rec["start"] == start_s
            ]
            combined_by_end = {sp["end"]: sp for sp in ordered}
            for q1 in q1_candidates:
                combined_by_end.setdefault(q1["end"], q1)
            ordered_all = sorted(combined_by_end.values(), key=lambda x: x["end"])

            for i in range(1, len(ordered_all)):
                cur = ordered_all[i]
                prv = ordered_all[i - 1]
                diff_days = cur["days"] - prv["days"]
                if 75 <= diff_days <= 105 and cur["end"] not in standalone:
                    standalone[cur["end"]] = {
                        "start": (date.fromisoformat(prv["end"]) + timedelta(days=1)).isoformat(),
                        "end": cur["end"],
                        "days": diff_days,
                        "val": cur["val"] - prv["val"],
                        "filed": max(cur["filed"], prv["filed"]),
                        "form": cur["form"],
                        "tag": tag,
                        "derivedQ4": True,
                        "rankKey": cur["rankKey"],
                    }

        filtered = {
            end_s: {k: v for k, v in rec.items() if k != "rankKey"}
            for end_s, rec in standalone.items()
            if end_s >= min_end
        }
        if filtered:
            out_by_tag[tag] = filtered

    return out_by_tag


def _extract_instant_merged(
    gaap: Dict[str, Any],
    tags: List[str],
    min_end: str = "2023-01-01",
) -> Dict[str, Dict[str, Any]]:
    """Extract instant balance-sheet / RPO USD facts deduplicated by latest ISO `filed` + form rank."""
    by_end: Dict[str, Dict[str, Any]] = {}
    for tag_idx, tag in enumerate(tags):
        entries = ((gaap.get(tag) or {}).get("units") or {}).get("USD") or []
        if not entries:
            continue
        for f in entries:
            form = str(f.get("form") or "")
            if form not in ALLOWED_FORMS:
                continue
            val = f.get("val")
            end_s = str(f.get("end") or "")
            filed_s = str(f.get("filed") or "")
            # Instant facts have no start date (or start == None)
            if f.get("start"):
                continue
            if not isinstance(val, (int, float)) or len(end_s) != 10 or len(filed_s) != 10 or end_s < min_end:
                continue
            rank_key = (filed_s, FORM_RANK.get(form, 0), -tag_idx)
            prev = by_end.get(end_s)
            if prev is None or rank_key > prev["rankKey"]:
                by_end[end_s] = {
                    "end": end_s,
                    "val": float(val),
                    "filed": filed_s,
                    "form": form,
                    "tag": tag,
                    "rankKey": rank_key,
                }
    return {end_s: {k: v for k, v in rec.items() if k != "rankKey"} for end_s, rec in sorted(by_end.items())}


def _pick_best_tag_series(
    by_tag: Dict[str, Dict[str, Dict[str, Any]]],
    tag_order: List[str],
) -> Tuple[Dict[str, Dict[str, Any]], Optional[str]]:
    """Merge candidate tags favoring the tag with newest period coverage, then priority order."""
    available = [t for t in tag_order if t in by_tag and by_tag[t]]
    if not available:
        return {}, None

    # Sort tags by (latest end date desc, count of periods desc, tag_order index asc)
    ranked = sorted(
        available,
        key=lambda t: (max(by_tag[t].keys()), len(by_tag[t]), -tag_order.index(t)),
        reverse=True,
    )
    primary_tag = ranked[0]
    merged: Dict[str, Dict[str, Any]] = dict(by_tag[primary_tag])
    # Fill any earlier/missing dates from secondary tags only if date not already covered
    for tag in ranked[1:]:
        for end_s, rec in by_tag[tag].items():
            if end_s not in merged:
                merged[end_s] = rec
    return merged, primary_tag


def _find_yoy_base(series_by_end: Dict[str, float], cur_end: str) -> Optional[float]:
    cur_d = date.fromisoformat(cur_end)
    best_diff = 999
    best_val: Optional[float] = None
    for k, v in series_by_end.items():
        if v is None or v <= 0:
            continue
        delta = abs((cur_d - date.fromisoformat(k)).days - 365)
        if delta <= 15 and delta < best_diff:
            best_diff = delta
            best_val = v
    return best_val


def classify_inventory_diagnostic(
    *,
    rev_yoy_pct: Optional[float],
    inv_rev_spread_pp: Optional[float],
    dio_qoq_days: Optional[float],
    gm_qoq_bp: Optional[int],
) -> Tuple[str, str]:
    """Deterministic 3-tier diagnostic tag for Tab 1 Inventory/DIO/GM%."""
    elevated = (
        (inv_rev_spread_pp is not None and inv_rev_spread_pp > 15.0)
        or (dio_qoq_days is not None and dio_qoq_days > 15.0)
    )
    if elevated and gm_qoq_bp is not None and gm_qoq_bp < -100:
        return "消化红灯", "digestion_red"
    if elevated and (gm_qoq_bp is None or gm_qoq_bp >= -100):
        return "备货爬坡·良性", "healthy_restock"
    if gm_qoq_bp is not None and gm_qoq_bp < -200 and (dio_qoq_days is None or dio_qoq_days <= 0):
        return "毛利承压·无积压", "margin_pressure_no_glut"
    if rev_yoy_pct is not None and rev_yoy_pct > 15.0 and (gm_qoq_bp is None or gm_qoq_bp >= -50):
        return "健康扩张", "healthy_expansion"
    return "平稳", "stable"


def extract_company_quarters(meta: Dict[str, Any], facts_payload: Dict[str, Any]) -> Dict[str, Any]:
    """Extract verified standalone quarterly financials + DIO + GM% + RPO for one SEC issuer."""
    gaap = (facts_payload.get("facts") or {}).get("us-gaap") or {}

    rev_by_tag = _extract_duration_by_tag(gaap, REV_TAGS)
    cogs_by_tag = _extract_duration_by_tag(gaap, COGS_TAGS)
    gp_by_tag = _extract_duration_by_tag(gaap, GP_TAGS)

    rev_series, rev_primary_tag = _pick_best_tag_series(rev_by_tag, REV_TAGS)
    cogs_series, cogs_primary_tag = _pick_best_tag_series(cogs_by_tag, COGS_TAGS)
    gp_series, gp_primary_tag = _pick_best_tag_series(gp_by_tag, GP_TAGS)

    inv_series = _extract_instant_merged(gaap, INV_TAGS)
    rpo_mode = meta.get("rpoMode", "none")
    rpo_series = _extract_instant_merged(gaap, RPO_TAGS) if rpo_mode in ("actionable", "reference") else {}

    # Build candidate quarters where Rev exists and either COGS or GrossProfit exists
    valid_quarters: List[Dict[str, Any]] = []
    reconciliation_warnings: List[str] = []

    for end_s in sorted(rev_series):
        rev_rec = rev_series[end_s]
        rev_val = rev_rec["val"]
        days = rev_rec["days"]
        if rev_val <= 0 or not (75 <= days <= 105):
            continue

        gp_rec = gp_series.get(end_s)
        cogs_rec = cogs_series.get(end_s)
        cogs_derived = False
        cogs_val: Optional[float] = None
        cogs_tag_used: Optional[str] = None

        # Try direct COGS first, reconciling against GrossProfit if available
        if cogs_rec is not None and cogs_rec["val"] > 0 and 75 <= cogs_rec["days"] <= 105:
            cand_cogs = cogs_rec["val"]
            if gp_rec is not None:
                err = abs((rev_val - cand_cogs) - gp_rec["val"]) / rev_val
                if err < 0.01:
                    cogs_val = cand_cogs
                    cogs_tag_used = cogs_rec["tag"]
                else:
                    # Try alternate COGS tags before falling back to derivation
                    matched_alt = False
                    for alt_tag, alt_map in cogs_by_tag.items():
                        alt_rec = alt_map.get(end_s)
                        if alt_rec and alt_rec["val"] > 0:
                            alt_err = abs((rev_val - alt_rec["val"]) - gp_rec["val"]) / rev_val
                            if alt_err < 0.01:
                                cogs_val = alt_rec["val"]
                                cogs_tag_used = alt_tag
                                matched_alt = True
                                break
                    if not matched_alt:
                        reconciliation_warnings.append(
                            f"{meta['ticker']}:{end_s}:COGS/GP mismatch ({err:.4f})"
                        )
                        continue
            else:
                cogs_val = cand_cogs
                cogs_tag_used = cogs_rec["tag"]
        elif gp_rec is not None and 75 <= gp_rec["days"] <= 105:
            # Derive COGS = Rev - GrossProfit (fixes LRCX missing quarterly COGS post-2025-06-29!)
            derived = rev_val - gp_rec["val"]
            if derived > 0:
                cogs_val = derived
                cogs_derived = True
                cogs_tag_used = "derived:Rev-GrossProfit"

        if cogs_val is None or cogs_val <= 0:
            continue

        gp_val = gp_rec["val"] if gp_rec is not None else (rev_val - cogs_val)
        gm_raw = gp_val / rev_val * 100.0

        inv_rec = inv_series.get(end_s)
        inv_val = inv_rec["val"] if inv_rec is not None else None
        dio_raw = (inv_val / cogs_val * float(days)) if (inv_val is not None and cogs_val > 0) else None

        rpo_rec = rpo_series.get(end_s)
        rpo_val = rpo_rec["val"] if rpo_rec is not None else None

        filed_dates = [rev_rec["filed"]]
        if cogs_rec:
            filed_dates.append(cogs_rec["filed"])
        if gp_rec:
            filed_dates.append(gp_rec["filed"])
        if inv_rec:
            filed_dates.append(inv_rec["filed"])

        valid_quarters.append({
            "periodEnd": end_s,
            "calendarQuarter": _calendar_quarter(end_s),
            "actualPeriodDays": int(days),
            "derivedQ4": bool(rev_rec["derivedQ4"]),
            "cogsDerived": cogs_derived,
            "filedDate": max(filed_dates),
            "revUsdB": round(rev_val / 1e9, 3),
            "cogsUsdB": round(cogs_val / 1e9, 3),
            "gpUsdB": round(gp_val / 1e9, 3),
            "gmPct": round(gm_raw, 2),
            "invUsdB": round(inv_val / 1e9, 3) if inv_val is not None else None,
            "dioDays": round(dio_raw, 1) if dio_raw is not None else None,
            "rpoUsdB": round(rpo_val / 1e9, 2) if rpo_val is not None else None,
            "_revRaw": rev_val,
            "_invRaw": inv_val,
            "_gmRaw": gm_raw,
            "_dioRaw": dio_raw,
            "_rpoRaw": rpo_val,
            "_revTag": rev_rec["tag"],
            "_cogsTag": cogs_tag_used,
        })

    # Compute YoY% and QoQ diffs
    rev_map = {q["periodEnd"]: q["_revRaw"] for q in valid_quarters}
    inv_map = {q["periodEnd"]: q["_invRaw"] for q in valid_quarters if q["_invRaw"] is not None}
    rpo_all_map = {end_s: rec["val"] for end_s, rec in rpo_series.items()}

    prev_gm: Optional[float] = None
    prev_dio: Optional[float] = None

    for q in valid_quarters:
        end_s = q["periodEnd"]
        rev_base = _find_yoy_base(rev_map, end_s)
        inv_base = _find_yoy_base(inv_map, end_s) if q["_invRaw"] is not None else None
        rpo_base = _find_yoy_base(rpo_all_map, end_s) if q["_rpoRaw"] is not None else None

        rev_yoy = round((q["_revRaw"] - rev_base) / rev_base * 100.0, 1) if rev_base else None
        inv_yoy = round((q["_invRaw"] - inv_base) / inv_base * 100.0, 1) if (inv_base and q["_invRaw"] is not None) else None
        rpo_yoy = round((q["_rpoRaw"] - rpo_base) / rpo_base * 100.0, 1) if (rpo_base and q["_rpoRaw"] is not None) else None
        spread_pp = round(inv_yoy - rev_yoy, 1) if (inv_yoy is not None and rev_yoy is not None) else None

        gm_qoq_bp = int(round((q["_gmRaw"] - prev_gm) * 100.0)) if prev_gm is not None else None
        dio_qoq = round(q["_dioRaw"] - prev_dio, 1) if (q["_dioRaw"] is not None and prev_dio is not None) else None

        q["revYoyPct"] = rev_yoy
        q["invYoyPct"] = inv_yoy
        q["invRevSpreadPp"] = spread_pp
        q["gmQoqBp"] = gm_qoq_bp
        q["dioQoqDays"] = dio_qoq
        q["rpoYoyPct"] = rpo_yoy

        prev_gm = q["_gmRaw"]
        if q["_dioRaw"] is not None:
            prev_dio = q["_dioRaw"]

    # Clean internal keys and trim to 2024-01-01+ for output compactness
    cleaned_quarters = [
        {k: v for k, v in q.items() if not k.startswith("_")}
        for q in valid_quarters
        if q["periodEnd"] >= "2024-01-01"
    ]

    latest = cleaned_quarters[-1] if cleaned_quarters else None

    # Latest RPO (may be reported on FY end or quarterly end in rpo_series)
    rpo_latest_entry: Optional[Dict[str, Any]] = None
    if rpo_series:
        latest_rpo_end = max(rpo_series.keys())
        rpo_rec = rpo_series[latest_rpo_end]
        rpo_base = _find_yoy_base(rpo_all_map, latest_rpo_end)
        rpo_yoy = round((rpo_rec["val"] - rpo_base) / rpo_base * 100.0, 1) if rpo_base else None
        rpo_latest_entry = {
            "periodEnd": latest_rpo_end,
            "calendarQuarter": _calendar_quarter(latest_rpo_end),
            "rpoUsdB": round(rpo_rec["val"] / 1e9, 2),
            "rpoYoyPct": rpo_yoy,
            "filedDate": rpo_rec["filed"],
            "form": rpo_rec["form"],
            "note": meta.get("rpoNote"),
        }

    # RPO history for actionable RPO (GEV)
    rpo_history: List[Dict[str, Any]] = []
    if rpo_mode == "actionable" and rpo_series:
        for end_s in sorted(rpo_series):
            if end_s < "2024-01-01":
                continue
            rec = rpo_series[end_s]
            base = _find_yoy_base(rpo_all_map, end_s)
            yoy = round((rec["val"] - base) / base * 100.0, 1) if base else None
            rpo_history.append({
                "periodEnd": end_s,
                "calendarQuarter": _calendar_quarter(end_s),
                "rpoUsdB": round(rec["val"] / 1e9, 2),
                "rpoYoyPct": yoy,
                "filedDate": rec["filed"],
            })

    diag_tag: Optional[str] = None
    diag_code: Optional[str] = None
    if meta["tab"] == "inventory" and latest is not None:
        diag_tag, diag_code = classify_inventory_diagnostic(
            rev_yoy_pct=latest.get("revYoyPct"),
            inv_rev_spread_pp=latest.get("invRevSpreadPp"),
            dio_qoq_days=latest.get("dioQoqDays"),
            gm_qoq_bp=latest.get("gmQoqBp"),
        )

    return {
        **meta,
        "entityName": facts_payload.get("entityName"),
        "revTag": rev_primary_tag,
        "cogsTag": (valid_quarters[-1]["_cogsTag"] if valid_quarters else cogs_primary_tag),
        "gpTag": gp_primary_tag,
        "latest": latest,
        "diagnosticTag": diag_tag,
        "diagnosticCode": diag_code,
        "rpoLatest": rpo_latest_entry,
        "rpoHistory": rpo_history,
        "quartersAvailable": len(cleaned_quarters),
        "quarters": cleaned_quarters[-10:],
        "reconciliationWarnings": reconciliation_warnings,
    }


def _default_get(url: str, timeout: int = 25) -> Tuple[int, bytes]:
    last_code = 0
    last_body = b""
    for attempt in range(3):
        resp = requests.get(
            url,
            timeout=timeout,
            headers={
                "User-Agent": SEC_USER_AGENT,
                "Accept-Encoding": "gzip, deflate",
            },
        )
        last_code, last_body = resp.status_code, resp.content
        if resp.status_code == 200:
            return last_code, last_body
        if resp.status_code in (429, 500, 502, 503, 504) and attempt < 2:
            time.sleep(0.8 * (attempt + 1))
            continue
        break
    return last_code, last_body


def _write_json_atomic(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _build_equipment_quarterly_series(
    power_companies: List[Dict[str, Any]],
    wfe_companies: List[Dict[str, Any]],
    adv_pkg_companies: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    by_q_power: Dict[str, List[float]] = defaultdict(list)
    by_q_wfe: Dict[str, List[float]] = defaultdict(list)
    by_q_adv: Dict[str, List[float]] = defaultdict(list)
    by_q_gev_rpo: Dict[str, Dict[str, Any]] = {}
    by_q_powl_rpo: Dict[str, Dict[str, Any]] = {}

    for comp in power_companies:
        for q in comp.get("quarters") or []:
            if q.get("revYoyPct") is not None:
                by_q_power[q["calendarQuarter"]].append(q["revYoyPct"])
        if comp["ticker"] == "GEV":
            for r in comp.get("rpoHistory") or []:
                by_q_gev_rpo[r["calendarQuarter"]] = r
        elif comp["ticker"] == "POWL":
            for r in comp.get("rpoHistory") or []:
                by_q_powl_rpo[r["calendarQuarter"]] = r

    for comp in wfe_companies:
        for q in comp.get("quarters") or []:
            if q.get("revYoyPct") is not None:
                by_q_wfe[q["calendarQuarter"]].append(q["revYoyPct"])

    for comp in (adv_pkg_companies or []):
        for q in comp.get("quarters") or []:
            if q.get("revYoyPct") is not None:
                by_q_adv[q["calendarQuarter"]].append(q["revYoyPct"])

    all_qs = sorted(set(by_q_power) | set(by_q_wfe) | set(by_q_adv) | set(by_q_gev_rpo) | set(by_q_powl_rpo))
    series: List[Dict[str, Any]] = []
    for cq in all_qs:
        p_vals = by_q_power.get(cq, [])
        w_vals = by_q_wfe.get(cq, [])
        a_vals = by_q_adv.get(cq, [])
        gev_rpo = by_q_gev_rpo.get(cq)
        powl_rpo = by_q_powl_rpo.get(cq)
        if len(p_vals) < 2 and len(w_vals) < 2 and len(a_vals) < 2 and gev_rpo is None and powl_rpo is None:
            continue
        series.append({
            "calendarQuarter": cq,
            "powerThermalMedianRevYoyPct": round(statistics.median(p_vals), 1) if len(p_vals) >= 2 else None,
            "powerThermalReporting": len(p_vals),
            "wfeMedianRevYoyPct": round(statistics.median(w_vals), 1) if len(w_vals) >= 2 else None,
            "wfeReporting": len(w_vals),
            "advPkgTestMedianRevYoyPct": round(statistics.median(a_vals), 1) if len(a_vals) >= 2 else None,
            "advPkgTestReporting": len(a_vals),
            "gevRpoUsdB": gev_rpo["rpoUsdB"] if gev_rpo else None,
            "gevRpoYoyPct": gev_rpo["rpoYoyPct"] if gev_rpo else None,
            "powlRpoUsdB": powl_rpo["rpoUsdB"] if powl_rpo else None,
            "powlRpoYoyPct": powl_rpo["rpoYoyPct"] if powl_rpo else None,
        })
    return series


def refresh(
    output: Path = DEFAULT_OUTPUT,
    *,
    http_get: Callable[..., Tuple[int, bytes]] = _default_get,
) -> Dict[str, Any]:
    previous = json.loads(output.read_text(encoding="utf-8")) if output.exists() else {}
    prev_by_ticker: Dict[str, Dict[str, Any]] = {}
    for c in (previous.get("companies") or []):
        if c.get("ticker"):
            prev_by_ticker[c["ticker"]] = c

    results_by_ticker: Dict[str, Dict[str, Any]] = {}
    sources: Dict[str, Any] = {}
    errors: List[str] = []
    fetched_ok = 0
    is_live = http_get is _default_get

    for meta in COMPANIES:
        tk = meta["ticker"]
        cik = meta["cik"]
        url = SEC_FACTS_URL_TMPL.format(cik=cik)
        try:
            code, body = http_get(url, timeout=25)
            if code != 200:
                errors.append(f"sec:{tk}:HTTP {code}")
                if tk in prev_by_ticker:
                    results_by_ticker[tk] = prev_by_ticker[tk]
                continue
            facts_payload = json.loads(body.decode("utf-8"))
            extracted = extract_company_quarters(meta, facts_payload)
            results_by_ticker[tk] = extracted
            fetched_ok += 1
            sources[f"sec_{tk}"] = {
                "url": url,
                "cik": cik,
                "status": "ok",
                "latestPeriodEnd": (extracted.get("latest") or {}).get("periodEnd"),
                "quarters": extracted["quartersAvailable"],
                "sha256": _sha256_bytes(body),
            }
        except Exception as exc:  # noqa: BLE001
            errors.append(f"sec:{tk}:{exc}")
            if tk in prev_by_ticker:
                results_by_ticker[tk] = prev_by_ticker[tk]

        if is_live:
            time.sleep(0.15)

    ordered_companies = [results_by_ticker[m["ticker"]] for m in COMPANIES if m["ticker"] in results_by_ticker]
    inv_companies = [c for c in ordered_companies if c["tab"] == "inventory"]
    equip_companies = [c for c in ordered_companies if c["tab"] == "equipment"]
    power_companies = [c for c in equip_companies if c.get("segment") == "power_thermal"]
    wfe_companies = [c for c in equip_companies if c.get("segment") == "wfe"]
    adv_pkg_companies = [c for c in equip_companies if c.get("segment") == "adv_pkg_test"]

    primary_inv = [c for c in inv_companies if c.get("tier") == "primary"]
    digestion_red_count = sum(1 for c in primary_inv if c.get("diagnosticTag") == "消化红灯")

    dio_trajectory: Dict[str, List[Dict[str, Any]]] = {}
    for c in inv_companies:
        if c.get("excludeFromDioChart"):
            continue
        dio_trajectory[c["ticker"]] = [
            {
                "periodEnd": q["periodEnd"],
                "calendarQuarter": q["calendarQuarter"],
                "dioDays": q["dioDays"],
                "gmPct": q["gmPct"],
                "invRevSpreadPp": q["invRevSpreadPp"],
            }
            for q in (c.get("quarters") or [])[-6:]
            if q.get("dioDays") is not None
        ]

    rpo_reference: Dict[str, Any] = {}
    for tk in ("MU", "AVGO", "GEV", "POWL"):
        comp = results_by_ticker.get(tk)
        if comp and comp.get("rpoLatest"):
            rpo_reference[tk] = comp["rpoLatest"]

    equip_series = _build_equipment_quarterly_series(power_companies, wfe_companies, adv_pkg_companies)
    latest_equip = equip_series[-1] if equip_series else None

    gev_comp = results_by_ticker.get("GEV") or {}
    gev_rpo_latest = gev_comp.get("rpoLatest") or {}
    powl_comp = results_by_ticker.get("POWL") or {}
    powl_rpo_latest = powl_comp.get("rpoLatest") or {}
    power_latest_yoy_vals = [
        c["latest"]["revYoyPct"]
        for c in power_companies
        if c.get("latest") and c["latest"].get("revYoyPct") is not None
    ]
    wfe_latest_yoy_vals = [
        c["latest"]["revYoyPct"]
        for c in wfe_companies
        if c.get("latest") and c["latest"].get("revYoyPct") is not None
    ]
    adv_pkg_latest_yoy_vals = [
        c["latest"]["revYoyPct"]
        for c in adv_pkg_companies
        if c.get("latest") and c["latest"].get("revYoyPct") is not None
    ]

    all_latest_dates = [
        c["latest"]["periodEnd"]
        for c in ordered_companies
        if c.get("latest") and c["latest"].get("periodEnd")
    ]
    last_data_date = max(all_latest_dates) if all_latest_dates else None

    run_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    fresh_ok = fetched_ok >= 9 and len(ordered_companies) >= 9
    refresh_status = "fresh" if (fresh_ok and not errors) else ("partial" if fresh_ok else "failed_using_last_good")

    payload = {
        "fetchedAt": run_at,
        "refreshStatus": refresh_status,
        "publishable": len(ordered_companies) > 0,
        "blocking": False,
        "lastDataDate": last_data_date,
        "attribution": "SEC EDGAR XBRL CompanyFacts API (10-Q / 10-K filings, official US-GAAP).",
        "summary": {
            "companiesLoaded": len(ordered_companies),
            "inventoryPrimaryCount": len(primary_inv),
            "digestionRedCount": digestion_red_count,
            "gevRpoUsdB": gev_rpo_latest.get("rpoUsdB"),
            "gevRpoYoyPct": gev_rpo_latest.get("rpoYoyPct"),
            "powlRpoUsdB": powl_rpo_latest.get("rpoUsdB"),
            "powlRpoYoyPct": powl_rpo_latest.get("rpoYoyPct"),
            "powerThermalLatestMedianRevYoyPct": (
                round(statistics.median(power_latest_yoy_vals), 1) if power_latest_yoy_vals else None
            ),
            "wfeLatestMedianRevYoyPct": (
                round(statistics.median(wfe_latest_yoy_vals), 1) if wfe_latest_yoy_vals else None
            ),
            "advPkgTestLatestMedianRevYoyPct": (
                round(statistics.median(adv_pkg_latest_yoy_vals), 1) if len(adv_pkg_latest_yoy_vals) >= 2 else None
            ),
            "latestEquipmentCalendarQuarter": latest_equip["calendarQuarter"] if latest_equip else None,
        },
        "inventoryTab": {
            "companies": inv_companies,
            "dioChartTickers": ["NVDA", "MU", "SMCI"],
            "dioTrajectory": dio_trajectory,
            "digestionRedCount": digestion_red_count,
            "rpoReference": {k: rpo_reference[k] for k in ("MU", "AVGO") if k in rpo_reference},
        },
        "equipmentTab": {
            "powerThermal": power_companies,
            "wfe": wfe_companies,
            "advPkgTest": adv_pkg_companies,
            "wfeCaveat": "含中国成熟制程扰动；WFE与先进封装测试设备不计算GAAP RPO",
            "gevRpoLatest": gev_rpo_latest or None,
            "powlRpoLatest": powl_rpo_latest or None,
            "quarterlySeries": equip_series,
        },
        "companies": ordered_companies,
        "sources": sources,
        "errors": errors,
    }
    _write_json_atomic(output, payload)

    return {
        "output": str(output),
        "refreshStatus": payload["refreshStatus"],
        "publishable": payload["publishable"],
        "blocking": False,
        "lastDataDate": last_data_date,
        "companiesLoaded": len(ordered_companies),
        "digestionRedCount": digestion_red_count,
        "gevRpoUsdB": gev_rpo_latest.get("rpoUsdB"),
        "gevRpoYoyPct": gev_rpo_latest.get("rpoYoyPct"),
        "powlRpoUsdB": powl_rpo_latest.get("rpoUsdB"),
        "powlRpoYoyPct": powl_rpo_latest.get("rpoYoyPct"),
        "failedSources": errors,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Backfill SEC EDGAR supply-chain DIO/GM% and equipment orders.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    summary = refresh(output=args.output)
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if summary["publishable"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
