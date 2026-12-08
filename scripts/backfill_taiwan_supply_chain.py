#!/usr/bin/env python3
"""Fetch official monthly revenue & standalone quarterly GM% for Taiwan AI compute supply chain.

Locked Line A1 universe — 15-stock, 4-link high-purity composite + 2317 Hon Hai non-composite reference:
- L1 Silicon, Test & Server BMC (3):
    2330 TSMC (TWSE), 2449 KYEC (TWSE), 5274 Aspeed (TPEx)
- L2 High-Speed CCL/PCB & Cluster Interconnect (5):
    2383 EMC (TWSE), 6274 TUC (TPEx), 2368 GCE (TWSE), 2345 Accton (TWSE), 3665 BizLink (TWSE)
- L3 Power & Liquid Cooling (4):
    2308 Delta (TWSE), 3017 AVC (TWSE), 3324 Auras (TPEx), 3653 Jentech (TWSE)
- L4 Pure Cloud Rack ODM (3):
    6669 Wiwynn (TWSE), 2382 Quanta (TWSE), 2376 Gigabyte (TWSE)
    (3231 Wistron excluded due to ~41% 6669 Wiwynn revenue consolidation overlap)
- Reference (non-composite, inComposite=False):
    2317 Hon Hai (TWSE) — NVL72 rack leader kept out of composite due to Sep-Nov iPhone seasonality

Sources (100% free public endpoints):
- Monthly revenue (2023-present): FinMind `TaiwanStockMonthRevenue` + official TWSE OpenAPI
  (`t187ap05_L`) & TPEx OpenAPI (`mopsfin_t187ap05_O`) cross-check & overlay.
- Standalone quarterly Gross Margin % (Q1-Q4): SOLELY FinMind `TaiwanStockFinancialStatements`
  (verified 100% standalone quarterly across Q1-Q4 & covers TPEx; TWSE `t187ap06_L_ci` is NEVER used
  because it reports YTD cumulative figures).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "tracker_data" / "backfills" / "taiwan_supply_chain_revenue.json"

FINMIND_URL = "https://api.finmindtrade.com/api/v4/data"
TWSE_OPENAPI_URL = "https://openapi.twse.com.tw/v1/opendata/t187ap05_L"
TPEX_OPENAPI_URL = "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap05_O"

LINKS: List[Dict[str, Any]] = [
    {
        "id": "L1",
        "name": "Silicon, Test & Server BMC",
        "nameZh": "晶圆 / 测试 / 服务器 BMC",
        "stockIds": ["2330", "2449", "5274"],
    },
    {
        "id": "L2",
        "name": "High-Speed CCL/PCB & Cluster Interconnect",
        "nameZh": "高速 CCL/PCB 与集群互连",
        "stockIds": ["2383", "6274", "2368", "2345", "3665"],
    },
    {
        "id": "L3",
        "name": "Power & Liquid Cooling",
        "nameZh": "供电与液冷散热",
        "stockIds": ["2308", "3017", "3324", "3653"],
    },
    {
        "id": "L4",
        "name": "Pure Cloud Rack ODM",
        "nameZh": "纯云端机柜 ODM",
        "stockIds": ["6669", "2382", "2376"],
    },
]
LINK_BY_ID: Dict[str, Dict[str, Any]] = {lk["id"]: lk for lk in LINKS}

STOCKS_META: List[Dict[str, Any]] = [
    # L1: Silicon, Test & Server BMC (3)
    {
        "stockId": "2330",
        "name": "TSMC",
        "nameZh": "台积电",
        "role": "Foundry / CoWoS",
        "exchange": "TWSE",
        "linkId": "L1",
        "link": "Silicon, Test & Server BMC",
        "inComposite": True,
        "composite": True,
    },
    {
        "stockId": "2449",
        "name": "KYEC",
        "nameZh": "京元电子",
        "role": "AI GPU Test & Burn-in",
        "exchange": "TWSE",
        "linkId": "L1",
        "link": "Silicon, Test & Server BMC",
        "inComposite": True,
        "composite": True,
    },
    {
        "stockId": "5274",
        "name": "Aspeed",
        "nameZh": "信骅",
        "role": "Server BMC Monopoly",
        "exchange": "TPEx",
        "linkId": "L1",
        "link": "Silicon, Test & Server BMC",
        "inComposite": True,
        "composite": True,
    },
    # L2: High-Speed CCL/PCB & Cluster Interconnect (5)
    {
        "stockId": "2383",
        "name": "EMC",
        "nameZh": "台光电",
        "role": "M8/M9 High-Speed CCL",
        "exchange": "TWSE",
        "linkId": "L2",
        "link": "High-Speed CCL/PCB & Cluster Interconnect",
        "inComposite": True,
        "composite": True,
    },
    {
        "stockId": "6274",
        "name": "TUC",
        "nameZh": "台燿",
        "role": "High-Speed CCL",
        "exchange": "TPEx",
        "linkId": "L2",
        "link": "High-Speed CCL/PCB & Cluster Interconnect",
        "inComposite": True,
        "composite": True,
    },
    {
        "stockId": "2368",
        "name": "GCE",
        "nameZh": "金像电",
        "role": "AI UBB / Switch PCB",
        "exchange": "TWSE",
        "linkId": "L2",
        "link": "High-Speed CCL/PCB & Cluster Interconnect",
        "inComposite": True,
        "composite": True,
    },
    {
        "stockId": "2345",
        "name": "Accton",
        "nameZh": "智邦",
        "role": "800G Switch / AI Accelerator",
        "exchange": "TWSE",
        "linkId": "L2",
        "link": "High-Speed CCL/PCB & Cluster Interconnect",
        "inComposite": True,
        "composite": True,
    },
    {
        "stockId": "3665",
        "name": "BizLink",
        "nameZh": "贸联-KY",
        "role": "AEC / Rack Interconnect",
        "exchange": "TWSE",
        "linkId": "L2",
        "link": "High-Speed CCL/PCB & Cluster Interconnect",
        "inComposite": True,
        "composite": True,
    },
    # L3: Power & Liquid Cooling (4)
    {
        "stockId": "2308",
        "name": "Delta",
        "nameZh": "台达电",
        "role": "AI Rack Power / Liquid Cooling",
        "exchange": "TWSE",
        "linkId": "L3",
        "link": "Power & Liquid Cooling",
        "inComposite": True,
        "composite": True,
    },
    {
        "stockId": "3017",
        "name": "AVC",
        "nameZh": "奇鋐",
        "role": "Liquid Cooling Cold Plate",
        "exchange": "TWSE",
        "linkId": "L3",
        "link": "Power & Liquid Cooling",
        "inComposite": True,
        "composite": True,
    },
    {
        "stockId": "3324",
        "name": "Auras",
        "nameZh": "双鸿",
        "role": "Liquid Cooling Thermal",
        "exchange": "TPEx",
        "linkId": "L3",
        "link": "Power & Liquid Cooling",
        "inComposite": True,
        "composite": True,
    },
    {
        "stockId": "3653",
        "name": "Jentech",
        "nameZh": "健策",
        "role": "GPU Heat Spreader / ILM",
        "exchange": "TWSE",
        "linkId": "L3",
        "link": "Power & Liquid Cooling",
        "inComposite": True,
        "composite": True,
    },
    # L4: Pure Cloud Rack ODM (3)
    {
        "stockId": "6669",
        "name": "Wiwynn",
        "nameZh": "纬颖",
        "role": "Hyperscaler ASIC & Cloud ODM",
        "exchange": "TWSE",
        "linkId": "L4",
        "link": "Pure Cloud Rack ODM",
        "inComposite": True,
        "composite": True,
    },
    {
        "stockId": "2382",
        "name": "Quanta",
        "nameZh": "广达",
        "role": "Hyperscaler Nvidia & Cloud ODM",
        "exchange": "TWSE",
        "linkId": "L4",
        "link": "Pure Cloud Rack ODM",
        "inComposite": True,
        "composite": True,
    },
    {
        "stockId": "2376",
        "name": "Gigabyte",
        "nameZh": "技嘉",
        "role": "Neocloud / Enterprise AI ODM",
        "exchange": "TWSE",
        "linkId": "L4",
        "link": "Pure Cloud Rack ODM",
        "inComposite": True,
        "composite": True,
    },
    # Non-composite reference row (NVL72 rack leader; excluded from composite due to iPhone seasonality)
    {
        "stockId": "2317",
        "name": "Hon Hai",
        "nameZh": "鸿海",
        "role": "AI NVL72 Rack ODM (Ref Only)",
        "exchange": "TWSE",
        "linkId": "REF",
        "link": "Reference",
        "inComposite": False,
        "composite": False,
    },
]

# Backward-compatible aliases
BELLWETHERS = STOCKS_META
BELLWETHER_BY_ID: Dict[str, Dict[str, Any]] = {c["stockId"]: c for c in STOCKS_META}
COMPOSITE_IDS: List[str] = [c["stockId"] for c in STOCKS_META if c["inComposite"]]
COMPOSITE_ID_SET: set[str] = set(COMPOSITE_IDS)


def _sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _shift_month(month: str, delta: int) -> str:
    year = int(month[:4])
    m = int(month[5:7])
    total = year * 12 + (m - 1) + delta
    ny, nm = divmod(total, 12)
    return f"{ny:04d}-{nm + 1:02d}"


def _date_to_quarter(date_str: str) -> Optional[str]:
    if len(date_str) < 7:
        return None
    try:
        year = int(date_str[:4])
        month = int(date_str[5:7])
    except ValueError:
        return None
    if not (1 <= month <= 12):
        return None
    q = (month - 1) // 3 + 1
    return f"{year:04d}-Q{q}"


def _median_or_none(vals: List[float], digits: int = 2) -> Optional[float]:
    clean = [v for v in vals if v is not None]
    return round(statistics.median(clean), digits) if clean else None


def _mean_or_none(vals: List[float], digits: int = 2) -> Optional[float]:
    clean = [v for v in vals if v is not None]
    return round(sum(clean) / len(clean), digits) if clean else None


def parse_roc_year_month(raw: Any) -> Optional[Tuple[int, int]]:
    """Convert ROC year-month string like '11510' -> (2026, 10)."""
    text = str(raw or "").strip()
    if not text.isdigit() or len(text) < 4:
        return None
    roc_year = int(text[:-2])
    month = int(text[-2:])
    if not (1 <= month <= 12) or roc_year < 90:
        return None
    return roc_year + 1911, month


def parse_official_openapi_rows(
    payload: List[Dict[str, Any]],
    exchange: str,
    target_ids: set[str],
) -> Dict[Tuple[str, str], Dict[str, Any]]:
    """Extract target stock latest-month rows from TWSE/TPEx OpenAPI JSON."""
    out: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for row in payload:
        stock_id = str(row.get("公司代號") or "").strip()
        if stock_id not in target_ids:
            continue
        ym = parse_roc_year_month(row.get("資料年月"))
        if ym is None:
            continue
        rev_k_raw = str(row.get("營業收入-當月營收") or "").replace(",", "").strip()
        if not rev_k_raw:
            continue
        try:
            rev_ntd = int(round(float(rev_k_raw) * 1000.0))
        except ValueError:
            continue
        if rev_ntd <= 0:
            continue
        year, month = ym
        month_key = f"{year:04d}-{month:02d}"
        out[(stock_id, month_key)] = {
            "stockId": stock_id,
            "month": month_key,
            "year": year,
            "monthNum": month,
            "revenueNtd": rev_ntd,
            "exchange": exchange,
            "officialVerified": True,
        }
    return out


def parse_finmind_gm_rows(stock_id: str, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Extract standalone quarterly Revenue, GrossProfit, and GM% from FinMind FinancialStatements."""
    by_date: Dict[str, Dict[str, float]] = defaultdict(dict)
    for item in items:
        d = str(item.get("date") or "")[:10]
        t = str(item.get("type") or "")
        if len(d) != 10 or t not in ("Revenue", "GrossProfit"):
            continue
        try:
            val = float(item.get("value"))
        except (TypeError, ValueError):
            continue
        by_date[d][t] = val

    out: List[Dict[str, Any]] = []
    prev_gm: Optional[float] = None
    for d in sorted(by_date):
        rev = by_date[d].get("Revenue")
        gp = by_date[d].get("GrossProfit")
        if rev is None or gp is None or rev <= 0:
            continue
        qtr = _date_to_quarter(d)
        if not qtr:
            continue
        gm_raw = gp / rev * 100.0
        gm_pct = round(gm_raw, 2)
        qoq_bp = int(round((gm_raw - prev_gm) * 100.0)) if prev_gm is not None else None
        prev_gm = gm_raw
        out.append({
            "stockId": stock_id,
            "date": d,
            "quarter": qtr,
            "revenueNtd": int(round(rev)),
            "grossProfitNtd": int(round(gp)),
            "gmPct": gm_pct,
            "gmQoqBp": qoq_bp,
        })
    return out


def _compute_all_analytics(
    raw_rows: List[Dict[str, Any]],
    gm_by_stock: Optional[Dict[str, List[Dict[str, Any]]]] = None,
) -> Dict[str, Any]:
    """Build enriched monthly rows, stock summaries, 4-link series, composite series, and GM breadth."""
    gm_map = gm_by_stock or {}

    by_stock_month: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for row in raw_rows:
        sid = str(row.get("stockId") or "")
        month = str(row.get("month") or "")
        rev = row.get("revenueNtd")
        if sid not in BELLWETHER_BY_ID or len(month) != 7 or not isinstance(rev, (int, float)) or rev <= 0:
            continue
        key = (sid, month)
        existing = by_stock_month.get(key)
        merged = dict(row)
        merged["revenueNtd"] = int(round(float(rev)))
        merged["officialVerified"] = bool(
            row.get("officialVerified") or (existing and existing.get("officialVerified"))
        )
        by_stock_month[key] = merged

    # Pass 1: base MoM% and YoY% per (stock, month)
    yoy_lookup: Dict[Tuple[str, str], Optional[float]] = {}
    enriched: List[Dict[str, Any]] = []
    by_stock: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for (sid, month), row in sorted(by_stock_month.items()):
        prev_month = _shift_month(month, -1)
        prev_year = _shift_month(month, -12)
        cur_rev = row["revenueNtd"]
        prev_m_rev = by_stock_month.get((sid, prev_month), {}).get("revenueNtd")
        prev_y_rev = by_stock_month.get((sid, prev_year), {}).get("revenueNtd")
        mom_pct = round((cur_rev - prev_m_rev) / prev_m_rev * 100.0, 2) if prev_m_rev else None
        yoy_pct = round((cur_rev - prev_y_rev) / prev_y_rev * 100.0, 2) if prev_y_rev else None
        yoy_lookup[(sid, month)] = yoy_pct

        # 3M-vs-Prior-3M sequential: sum(m-2..m) / sum(m-5..m-3) - 1
        cur3_months = [_shift_month(month, -2), _shift_month(month, -1), month]
        prev3_months = [_shift_month(month, -5), _shift_month(month, -4), _shift_month(month, -3)]
        cur3_revs = [by_stock_month.get((sid, m), {}).get("revenueNtd") for m in cur3_months]
        prev3_revs = [by_stock_month.get((sid, m), {}).get("revenueNtd") for m in prev3_months]
        seq_3m3m_pct: Optional[float] = None
        if all(v is not None for v in cur3_revs) and all(v is not None for v in prev3_revs):
            cur3_sum = sum(cur3_revs)  # type: ignore[arg-type]
            prev3_sum = sum(prev3_revs)  # type: ignore[arg-type]
            if prev3_sum > 0:
                seq_3m3m_pct = round((cur3_sum - prev3_sum) / prev3_sum * 100.0, 2)

        meta = BELLWETHER_BY_ID[sid]
        rec = {
            "stockId": sid,
            "name": meta["name"],
            "nameZh": meta["nameZh"],
            "role": meta["role"],
            "exchange": meta["exchange"],
            "linkId": meta["linkId"],
            "link": meta["link"],
            "inComposite": meta["inComposite"],
            "composite": meta["composite"],
            "month": month,
            "revenueNtd": cur_rev,
            "revenueNtdBn": round(cur_rev / 1e9, 3),
            "momPct": mom_pct,
            "yoyPct": yoy_pct,
            "yoy3mAvgPct": None,
            "seq3m3mPct": seq_3m3m_pct,
            "officialVerified": bool(row.get("officialVerified")),
        }
        enriched.append(rec)
        by_stock[sid].append(rec)

    # Pass 2: 3M-Avg YoY% (exact 3 consecutive months with valid YoY%)
    for rec in enriched:
        sid = rec["stockId"]
        month = rec["month"]
        m3 = [yoy_lookup.get((sid, _shift_month(month, -2))), yoy_lookup.get((sid, _shift_month(month, -1))), yoy_lookup.get((sid, month))]
        if all(v is not None for v in m3):
            rec["yoy3mAvgPct"] = round(sum(m3) / 3.0, 2)  # type: ignore[arg-type]

    # Determine strict 100%-reported completeMonthCutoff across all 15 composite stocks
    comp_by_month: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    comp_yoy_by_month: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in enriched:
        if r["inComposite"]:
            comp_by_month[r["month"]].append(r)
            if r["yoyPct"] is not None:
                comp_yoy_by_month[r["month"]].append(r)

    full_15_yoy_months = sorted(m for m, rows in comp_yoy_by_month.items() if len(rows) == len(COMPOSITE_IDS))
    full_15_rev_months = sorted(m for m, rows in comp_by_month.items() if len(rows) == len(COMPOSITE_IDS))

    if full_15_yoy_months:
        complete_month_cutoff: Optional[str] = full_15_yoy_months[-1]
        eligible_composite_months = full_15_yoy_months
    elif full_15_rev_months:
        complete_month_cutoff = full_15_rev_months[-1]
        eligible_composite_months = []
    else:
        # Fallback for unit tests with <15 stocks in fixture
        eligible_composite_months = sorted(m for m, rows in comp_yoy_by_month.items() if len(rows) >= 4)
        if not eligible_composite_months:
            all_months = sorted(comp_by_month.keys())
            complete_month_cutoff = all_months[-1] if all_months else None
        else:
            complete_month_cutoff = eligible_composite_months[-1]

    # Build per-link monthly curves strictly locked to complete months (<= completeMonthCutoff)
    link_monthly_map: Dict[str, List[Dict[str, Any]]] = {lk["id"]: [] for lk in LINKS}
    composite: List[Dict[str, Any]] = []

    for month in eligible_composite_months:
        bucket = comp_yoy_by_month[month]
        by_link: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for r in bucket:
            by_link[r["linkId"]].append(r)

        link_medians_snapshot: Dict[str, Dict[str, Any]] = {}
        l_med_yoy: List[float] = []
        l_med_yoy3m: List[float] = []
        l_med_seq3m: List[float] = []
        l_med_mom: List[float] = []

        for lk in LINKS:
            lid = lk["id"]
            lrows = by_link.get(lid, [])
            m_yoy = _median_or_none([r["yoyPct"] for r in lrows if r["yoyPct"] is not None])
            m_yoy3m = _median_or_none([r["yoy3mAvgPct"] for r in lrows if r["yoy3mAvgPct"] is not None])
            m_seq3m = _median_or_none([r["seq3m3mPct"] for r in lrows if r["seq3m3mPct"] is not None])
            m_mom = _median_or_none([r["momPct"] for r in lrows if r["momPct"] is not None])
            tot_bn = round(sum(r["revenueNtdBn"] for r in lrows), 2)
            pt = {
                "month": month,
                "stocksReporting": len(lrows),
                "medianYoyPct": m_yoy,
                "medianYoy3mAvgPct": m_yoy3m,
                "medianSeq3m3mPct": m_seq3m,
                "medianMomPct": m_mom,
                "totalRevenueNtdBn": tot_bn,
            }
            link_monthly_map[lid].append(pt)
            link_medians_snapshot[lid] = {
                "yoyPct": m_yoy,
                "yoy3mAvgPct": m_yoy3m,
                "seq3m3mPct": m_seq3m,
                "momPct": m_mom,
            }
            if m_yoy is not None:
                l_med_yoy.append(m_yoy)
            if m_yoy3m is not None:
                l_med_yoy3m.append(m_yoy3m)
            if m_seq3m is not None:
                l_med_seq3m.append(m_seq3m)
            if m_mom is not None:
                l_med_mom.append(m_mom)

        yoy_vals = [r["yoyPct"] for r in bucket if r["yoyPct"] is not None]
        yoy3m_vals = [r["yoy3mAvgPct"] for r in bucket if r["yoy3mAvgPct"] is not None]
        seq3m_vals = [r["seq3m3mPct"] for r in bucket if r["seq3m3mPct"] is not None]
        mom_vals = [r["momPct"] for r in bucket if r["momPct"] is not None]
        odm_vals = [r["yoyPct"] for r in by_link.get("L4", []) if r["yoyPct"] is not None]
        tsmc_row = next((r for r in bucket if r["stockId"] == "2330"), None)
        aspeed_row = next((r for r in bucket if r["stockId"] == "5274"), None)

        composite.append({
            "month": month,
            "companiesReporting": len(bucket),
            "completeMonth": len(bucket) == len(COMPOSITE_IDS),
            "fourLinkMedianYoyPct": _median_or_none(l_med_yoy),
            "fourLinkMedianYoy3mAvgPct": _median_or_none(l_med_yoy3m),
            "fourLinkMedianSeq3m3mPct": _median_or_none(l_med_seq3m),
            "fourLinkMedianMomPct": _median_or_none(l_med_mom),
            "stockMedianYoyPct": _median_or_none(yoy_vals),
            "stockMedianYoy3mAvgPct": _median_or_none(yoy3m_vals),
            "stockMedianSeq3m3mPct": _median_or_none(seq3m_vals),
            "stockMedianMomPct": _median_or_none(mom_vals),
            # Backward-compatible keys
            "equalWeightYoyPct": _mean_or_none(yoy_vals),
            "odmAvgYoyPct": _mean_or_none(odm_vals),
            "tsmcYoyPct": tsmc_row["yoyPct"] if tsmc_row else None,
            "aspeedYoyPct": aspeed_row["yoyPct"] if aspeed_row else None,
            "totalRevenueNtdBn": round(sum(r["revenueNtdBn"] for r in bucket), 2),
            "linkMedians": link_medians_snapshot,
        })

    # Per-stock summaries (with earlyPrint strictly separated from completeMonthCutoff)
    stocks: List[Dict[str, Any]] = []
    early_print_count = 0

    for meta in STOCKS_META:
        sid = meta["stockId"]
        series = sorted(by_stock.get(sid, []), key=lambda r: r["month"])
        latest = series[-1] if series else None
        complete_row = (
            next((r for r in reversed(series) if r["month"] == complete_month_cutoff), None)
            if complete_month_cutoff
            else latest
        )
        if complete_row is None:
            complete_row = latest

        early_print: Optional[Dict[str, Any]] = None
        if latest and complete_month_cutoff and latest["month"] > complete_month_cutoff:
            early_print_count += 1
            early_print = {
                "month": latest["month"],
                "revenueNtd": latest["revenueNtd"],
                "revenueNtdBn": latest["revenueNtdBn"],
                "yoyPct": latest["yoyPct"],
                "yoy3mAvgPct": latest["yoy3mAvgPct"],
                "seq3m3mPct": latest["seq3m3mPct"],
                "momPct": latest["momPct"],
                "officialVerified": latest["officialVerified"],
            }

        recent3 = [r["yoyPct"] for r in series[-3:] if r["yoyPct"] is not None]
        gm_series = sorted(gm_map.get(sid, []), key=lambda g: g["date"])
        gm_latest = gm_series[-1] if gm_series else None
        gm_prev = gm_series[-2] if len(gm_series) >= 2 else None
        gm_qoq_bp = gm_latest["gmQoqBp"] if gm_latest else None

        stocks.append({
            **meta,
            # Complete-month aligned scorecard fields (apples-to-apples across all 15+1 stocks)
            "completeMonth": complete_row["month"] if complete_row else None,
            "completeRevenueNtdBn": complete_row["revenueNtdBn"] if complete_row else None,
            "completeYoyPct": complete_row["yoyPct"] if complete_row else None,
            "completeYoy3mAvgPct": complete_row["yoy3mAvgPct"] if complete_row else None,
            "completeSeq3m3mPct": complete_row["seq3m3mPct"] if complete_row else None,
            "completeMomPct": complete_row["momPct"] if complete_row else None,
            # Early partial-month print (ONLY populated when stock reported after completeMonthCutoff)
            "earlyPrint": early_print,
            # Backward-compatible latest fields
            "latestMonth": latest["month"] if latest else None,
            "latestRevenueNtdBn": latest["revenueNtdBn"] if latest else None,
            "latestMomPct": latest["momPct"] if latest else None,
            "latestYoyPct": latest["yoyPct"] if latest else None,
            "yoy3mAvgPct": (
                latest["yoy3mAvgPct"]
                if (latest and latest["yoy3mAvgPct"] is not None)
                else (_mean_or_none(recent3) if recent3 else None)
            ),
            "seq3m3mPct": latest["seq3m3mPct"] if latest else None,
            "officialVerifiedCount": sum(1 for r in series if r["officialVerified"]),
            "monthsAvailable": len(series),
            # Standalone quarterly Gross Margin % (FinMind TaiwanStockFinancialStatements ONLY)
            "gmLatestQuarter": gm_latest["quarter"] if gm_latest else None,
            "gmLatestDate": gm_latest["date"] if gm_latest else None,
            "gmLatestPct": gm_latest["gmPct"] if gm_latest else None,
            "gmPrevPct": gm_prev["gmPct"] if gm_prev else None,
            "gmQoqBp": gm_qoq_bp,
            "gmExpanding": (gm_qoq_bp >= -50) if gm_qoq_bp is not None else None,
            "gmQuartersAvailable": len(gm_series),
            "gmHistory": gm_series[-8:],
        })

    stock_by_id = {s["stockId"]: s for s in stocks}

    # Build 4-link summary objects
    links_out: List[Dict[str, Any]] = []
    for lk in LINKS:
        lid = lk["id"]
        members = [stock_by_id[sid] for sid in lk["stockIds"] if sid in stock_by_id]
        gm_vals = [m["gmLatestPct"] for m in members if m["gmLatestPct"] is not None]
        gm_qoq_vals = [m["gmQoqBp"] for m in members if m["gmQoqBp"] is not None]
        gm_exp_cnt = sum(1 for m in members if m["gmExpanding"] is True)
        gm_tot_cnt = sum(1 for m in members if m["gmQoqBp"] is not None)
        all_dip = bool(gm_qoq_vals) and len(gm_qoq_vals) == len(members) and all(bp < 0 for bp in gm_qoq_vals)
        l_monthly = link_monthly_map[lid]
        links_out.append({
            "id": lid,
            "name": lk["name"],
            "nameZh": lk["nameZh"],
            "stockIds": lk["stockIds"],
            "stockCount": len(lk["stockIds"]),
            "latestComplete": l_monthly[-1] if l_monthly else None,
            "gmMedianPct": _median_or_none(gm_vals),
            "gmMedianQoqBp": int(round(statistics.median(gm_qoq_vals))) if gm_qoq_vals else None,
            "gmExpandingCount": gm_exp_cnt,
            "gmTotalCount": gm_tot_cnt,
            "allDipFlag": all_dip,
            "monthly": l_monthly,
        })

    # GM% expansion breadth across the 15 composite stocks
    comp_stocks = [s for s in stocks if s["inComposite"]]
    gm_qtrs = [s["gmLatestQuarter"] for s in comp_stocks if s["gmLatestQuarter"]]
    gm_mode_qtr = max(set(gm_qtrs), key=gm_qtrs.count) if gm_qtrs else None
    gm_with_qoq = [s for s in comp_stocks if s["gmQoqBp"] is not None]
    gm_exp_count = sum(1 for s in gm_with_qoq if s["gmQoqBp"] >= -50)
    gm_total = len(gm_with_qoq)
    l1_members = [stock_by_id[sid] for sid in LINK_BY_ID["L1"]["stockIds"] if sid in stock_by_id]
    l1_qoq = {m["stockId"]: m["gmQoqBp"] for m in l1_members}
    l1_all_dip = (
        len(l1_members) == 3
        and all(m["gmQoqBp"] is not None and m["gmQoqBp"] < 0 for m in l1_members)
    )

    gm_expansion_breadth = {
        "quarter": gm_mode_qtr,
        "thresholdBp": -50,
        "count": gm_exp_count,
        "total": gm_total,
        "pct": round(gm_exp_count / gm_total * 100.0, 1) if gm_total else None,
        "l1AllDipFlag": l1_all_dip,
        "l1GmQoqBp": l1_qoq,
    }

    latest_comp = composite[-1] if composite else None
    summary = {
        "completeMonthCutoff": complete_month_cutoff,
        "compositeStockCount": len(COMPOSITE_IDS),
        "referenceStockCount": sum(1 for s in stocks if not s["inComposite"]),
        "earlyPrintCount": early_print_count,
        "fourLinkMedianYoyPct": latest_comp["fourLinkMedianYoyPct"] if latest_comp else None,
        "fourLinkMedianYoy3mAvgPct": latest_comp["fourLinkMedianYoy3mAvgPct"] if latest_comp else None,
        "fourLinkMedianSeq3m3mPct": latest_comp["fourLinkMedianSeq3m3mPct"] if latest_comp else None,
        "fourLinkMedianMomPct": latest_comp["fourLinkMedianMomPct"] if latest_comp else None,
        "gmExpansionBreadth": gm_expansion_breadth,
    }

    return {
        "rows": enriched,
        "stocks": stocks,
        "companies": stocks,
        "referenceStocks": [s for s in stocks if not s["inComposite"]],
        "links": links_out,
        "compositeMonthly": composite,
        "completeMonthCutoff": complete_month_cutoff,
        "earlyPrintCount": early_print_count,
        "gmExpansionBreadth": gm_expansion_breadth,
        "summary": summary,
    }


def compute_growth_metrics(
    raw_rows: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Attach exact MoM%/YoY%/3M metrics per stock and return (rows, companies, composite).

    Preserves exact 3-tuple signature for backward compatibility with unit tests.
    """
    res = _compute_all_analytics(raw_rows)
    return res["rows"], res["companies"], res["compositeMonthly"]


def _default_get(url: str, params: Optional[Dict[str, Any]] = None, timeout: int = 20) -> Tuple[int, bytes]:
    resp = requests.get(
        url,
        params=params,
        timeout=timeout,
        headers={"User-Agent": "AI-Compute-Economics-Monitor/3.0"},
    )
    return resp.status_code, resp.content


def _write_json_atomic(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def refresh(
    output: Path = DEFAULT_OUTPUT,
    *,
    start_date: str = "2023-01-01",
    gm_start_date: str = "2024-01-01",
    http_get: Callable[..., Tuple[int, bytes]] = _default_get,
) -> Dict[str, Any]:
    previous = json.loads(output.read_text(encoding="utf-8")) if output.exists() else {}

    # Seed from last-good monthly revenue rows
    merged_map: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for row in previous.get("rows") or []:
        sid = str(row.get("stockId") or "")
        month = str(row.get("month") or "")
        if sid in BELLWETHER_BY_ID and month and row.get("revenueNtd"):
            merged_map[(sid, month)] = {
                "stockId": sid,
                "month": month,
                "revenueNtd": int(row["revenueNtd"]),
                "officialVerified": bool(row.get("officialVerified")),
            }

    # Seed from last-good FinMind standalone quarterly GM history
    gm_by_stock: Dict[str, List[Dict[str, Any]]] = {}
    for prev_stock in previous.get("stocks") or previous.get("companies") or []:
        sid = str(prev_stock.get("stockId") or "")
        if sid in BELLWETHER_BY_ID and isinstance(prev_stock.get("gmHistory"), list):
            gm_by_stock[sid] = list(prev_stock["gmHistory"])

    sources: Dict[str, Any] = {}
    errors: List[str] = []
    fetched_finmind_rev = 0
    fetched_finmind_gm = 0
    is_live_http = http_get is _default_get

    # 1. FinMind monthly revenue + standalone quarterly FinancialStatements (GM%)
    for meta in STOCKS_META:
        sid = meta["stockId"]
        # 1a. Monthly revenue
        try:
            code, body = http_get(
                FINMIND_URL,
                params={"dataset": "TaiwanStockMonthRevenue", "data_id": sid, "start_date": start_date},
                timeout=20,
            )
            if code != 200:
                errors.append(f"finmind_rev:{sid}:HTTP {code}")
            else:
                data = json.loads(body.decode("utf-8"))
                items = data.get("data") or []
                for item in items:
                    yr = int(item.get("revenue_year") or 0)
                    mo = int(item.get("revenue_month") or 0)
                    rev = int(item.get("revenue") or 0)
                    if yr >= 2020 and 1 <= mo <= 12 and rev > 0:
                        mkey = f"{yr:04d}-{mo:02d}"
                        prior = merged_map.get((sid, mkey))
                        merged_map[(sid, mkey)] = {
                            "stockId": sid,
                            "month": mkey,
                            "revenueNtd": rev,
                            "officialVerified": bool(prior and prior.get("officialVerified")),
                        }
                fetched_finmind_rev += 1
                sources[f"finmind_rev_{sid}"] = {
                    "url": f"{FINMIND_URL}?dataset=TaiwanStockMonthRevenue&data_id={sid}&start_date={start_date}",
                    "status": "ok",
                    "rows": len(items),
                    "sha256": _sha256_bytes(body),
                }
        except Exception as exc:  # noqa: BLE001
            errors.append(f"finmind_rev:{sid}:{exc}")

        if is_live_http:
            time.sleep(0.06)

        # 1b. Standalone quarterly Gross Margin % (SOLELY FinMind TaiwanStockFinancialStatements)
        try:
            code, body = http_get(
                FINMIND_URL,
                params={"dataset": "TaiwanStockFinancialStatements", "data_id": sid, "start_date": gm_start_date},
                timeout=20,
            )
            if code != 200:
                errors.append(f"finmind_gm:{sid}:HTTP {code}")
            else:
                data = json.loads(body.decode("utf-8"))
                items = data.get("data") or []
                parsed_gm = parse_finmind_gm_rows(sid, items)
                if parsed_gm:
                    gm_by_stock[sid] = parsed_gm
                    fetched_finmind_gm += 1
                sources[f"finmind_gm_{sid}"] = {
                    "url": f"{FINMIND_URL}?dataset=TaiwanStockFinancialStatements&data_id={sid}&start_date={gm_start_date}",
                    "status": "ok",
                    "quarters": len(parsed_gm),
                    "sha256": _sha256_bytes(body),
                }
        except Exception as exc:  # noqa: BLE001
            errors.append(f"finmind_gm:{sid}:{exc}")

        if is_live_http:
            time.sleep(0.06)

    # 2. Official TWSE & TPEx OpenAPI cross-check & latest monthly revenue overlay
    twse_ids = {c["stockId"] for c in STOCKS_META if c["exchange"] == "TWSE"}
    tpex_ids = {c["stockId"] for c in STOCKS_META if c["exchange"] == "TPEx"}
    official_checked = 0
    for name, url, exch, ids in (
        ("twse_openapi", TWSE_OPENAPI_URL, "TWSE", twse_ids),
        ("tpex_openapi", TPEX_OPENAPI_URL, "TPEx", tpex_ids),
    ):
        try:
            code, body = http_get(url, timeout=20)
            if code != 200:
                errors.append(f"{name}:HTTP {code}")
                continue
            parsed = parse_official_openapi_rows(json.loads(body.decode("utf-8")), exch, ids)
            for key, rec in parsed.items():
                merged_map[key] = {
                    "stockId": rec["stockId"],
                    "month": rec["month"],
                    "revenueNtd": rec["revenueNtd"],
                    "officialVerified": True,
                }
                official_checked += 1
            sources[name] = {
                "url": url,
                "status": "ok",
                "matched": len(parsed),
                "sha256": _sha256_bytes(body),
            }
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{name}:{exc}")

    analytics = _compute_all_analytics(list(merged_map.values()), gm_by_stock=gm_by_stock)
    rows = analytics["rows"]
    composite = analytics["compositeMonthly"]
    complete_cutoff = analytics["completeMonthCutoff"]
    latest_month = composite[-1]["month"] if composite else (complete_cutoff or (rows[-1]["month"] if rows else None))

    run_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    fresh_ok = (fetched_finmind_rev >= 12 or official_checked >= 12) and len(rows) > 0
    refresh_status = "fresh" if (fresh_ok and not errors) else ("partial" if fresh_ok else "failed_using_last_good")

    payload = {
        "fetchedAt": run_at,
        "refreshStatus": refresh_status,
        "publishable": len(rows) > 0,
        "lastDataDate": f"{latest_month}-01" if latest_month else None,
        "latestCompositeMonth": latest_month,
        "completeMonthCutoff": complete_cutoff,
        "earlyPrintCount": analytics["earlyPrintCount"],
        "attribution": (
            "Official TWSE/TPEx MOPS monthly revenue disclosures (TWSE/TPEx OpenAPI + FinMind mirror) "
            "& FinMind standalone quarterly FinancialStatements (GM%)."
        ),
        "summary": analytics["summary"],
        "gmExpansionBreadth": analytics["gmExpansionBreadth"],
        "links": analytics["links"],
        "stocks": analytics["stocks"],
        "companies": analytics["companies"],
        "referenceStocks": analytics["referenceStocks"],
        "compositeMonthly": composite,
        "rows": rows,
        "sources": sources,
        "errors": errors,
    }
    _write_json_atomic(output, payload)

    return {
        "output": str(output),
        "refreshStatus": payload["refreshStatus"],
        "publishable": payload["publishable"],
        "lastDataDate": payload["lastDataDate"],
        "latestCompositeMonth": latest_month,
        "completeMonthCutoff": complete_cutoff,
        "earlyPrintCount": analytics["earlyPrintCount"],
        "companies": len(analytics["companies"]),
        "compositeStocks": len(COMPOSITE_IDS),
        "referenceStocks": len(analytics["referenceStocks"]),
        "gmStocksFetched": fetched_finmind_gm,
        "gmExpansionBreadth": analytics["gmExpansionBreadth"],
        "rows": len(rows),
        "compositeMonths": len(composite),
        "officialVerified": official_checked,
        "failedSources": errors,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Backfill Taiwan AI supply chain monthly revenue & standalone quarterly GM%.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--start-date", default="2023-01-01")
    parser.add_argument("--gm-start-date", default="2024-01-01")
    args = parser.parse_args(argv)
    summary = refresh(output=args.output, start_date=args.start_date, gm_start_date=args.gm_start_date)
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if summary["publishable"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
