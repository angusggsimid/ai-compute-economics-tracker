"""Single Source of Truth for canonical compute economics metrics.

Both ``thesis_engine.py`` (decision state machine) and the dashboard/API builders
must consume the functions here so that charts, tables, and thesis clocks never
compute divergent definitions of the same underlying data.
"""

from __future__ import annotations

import math
import re
import statistics
from collections import defaultdict
from datetime import date, datetime, timedelta
from statistics import median
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


RENTAL_KINDS = frozenset({"on-demand", "secure"})
FRONTIER_FAMILIES: Tuple[str, ...] = ("H100", "H200", "B200")
BENCHMARK_FAMILIES: Tuple[str, ...] = ("H100", "H200", "B200", "B300", "A100")

# ── Line B Provider Taxonomy (Locked Production Spec) ─────────────────────────
TIER1_PROVIDERS = frozenset({
    "coreweave", "nebius", "lambda", "crusoe", "runpod",
    "together", "hyperstack", "datacrunch", "digitalocean",
})
HYPERSCALER_PROVIDERS = frozenset({"aws", "azure", "gcp", "oracle"})
TIER2_PROVIDERS = frozenset({
    "gmicloud", "ovh", "massedcompute", "jarvislabs",
    "latitude", "voltagepark", "thundercompute", "scaleway",
})
MARKETPLACE_PROVIDERS = frozenset({"spheron", "tensordock", "lium"})

PROVIDER_DISPLAY_MAP: Dict[str, str] = {
    "aws": "AWS", "azure": "Azure", "gcp": "GCP", "oracle": "Oracle Cloud",
    "coreweave": "CoreWeave", "crusoe": "Crusoe", "datacrunch": "DataCrunch",
    "digitalocean": "DigitalOcean", "gmicloud": "GMI Cloud", "hyperstack": "HyperStack",
    "jarvislabs": "JarvisLabs", "lambda": "Lambda", "latitude": "Latitude",
    "lium": "Lium", "massedcompute": "Massed Compute", "nebius": "Nebius",
    "ovh": "OVH", "runpod": "RunPod", "scaleway": "Scaleway", "spheron": "Spheron",
    "tensordock": "TensorDock", "thundercompute": "Thunder Compute",
    "together": "Together AI", "voltagepark": "Voltage Park", "daytona": "Daytona",
}

PROVIDER_TAGS: Dict[str, List[str]] = {
    "scaleway": ["EUR折算"],
    "coreweave": ["合约粘性"],
}

# Full-Loaded Cluster Payback Assumptions: (CapEx USD per GPU, Fixed Opex USD/GPU-hr)
# Excludes A100 (legacy fully depreciated fleet).
CLUSTER_PAYBACK_SPEC: Dict[str, Dict[str, Any]] = {
    "H100": {"capexUsd": 45_000.0, "fixedOpexUsdHr": 0.50, "ownedHourlyUsd": 2.35},
    "H200": {"capexUsd": 52_000.0, "fixedOpexUsdHr": 0.50, "ownedHourlyUsd": 2.65},
    "B200": {"capexUsd": 70_000.0, "fixedOpexUsdHr": 0.65, "ownedHourlyUsd": 3.31},
    "B300": {"capexUsd": 82_000.0, "fixedOpexUsdHr": 0.65, "ownedHourlyUsd": 3.77},
}
PAYBACK_REDLINE_MONTHS = 36.0
PAYBACK_UTILS: Tuple[float, ...] = (0.60, 0.70, 0.80)

# Line C Hardware Cost Reference (HGX B300 / B200 / H200 / H100 verified owned; GB300 NVL72 estimated)
INFERENCEX_OWNED_COST_HR: Dict[str, Dict[str, Any]] = {
    "b300": {"label": "HGX B300", "ownedUsdHr": 3.77, "b1Family": "B300", "isEstimatedCost": False, "costBadge": None},
    "b200": {"label": "HGX B200", "ownedUsdHr": 3.31, "b1Family": "B200", "isEstimatedCost": False, "costBadge": None},
    "h200": {"label": "HGX H200", "ownedUsdHr": 2.65, "b1Family": "H200", "isEstimatedCost": False, "costBadge": None},
    "h100": {"label": "HGX H100", "ownedUsdHr": 2.35, "b1Family": "H100", "isEstimatedCost": False, "costBadge": None},
    "gb300": {"label": "GB300 NVL72", "ownedUsdHr": 5.15, "b1Family": None, "isEstimatedCost": True, "costBadge": "Est. $5.15/hr"},
}

US_VENDORS = frozenset({"openai", "anthropic", "google", "x-ai", "meta-llama", "amazon", "cohere", "nvidia"})
CN_VENDORS = frozenset({
    "deepseek", "qwen", "z-ai", "moonshotai", "minimax", "tencent",
    "baidu", "bytedance-seed", "xiaomi", "stepfun", "01-ai",
})

FISCAL_TO_CAL: Dict[str, Dict[str, str]] = {
    "Meta": {"1": "Q1", "2": "Q2", "3": "Q3", "4": "Q4"},
    "Alphabet": {"1": "Q1", "2": "Q2", "3": "Q3", "4": "Q4"},
    "Amazon": {"1": "Q1", "2": "Q2", "3": "Q3", "4": "Q4"},
    "Microsoft": {"1": "Q3", "2": "Q4", "3": "Q1", "4": "Q2"},
    "Oracle": {"1": "Q3", "2": "Q4", "3": "Q1", "4": "Q2"},
}

GUIDANCE_FY_RE = re.compile(r"fy(\d{4})\s+capex\s+guidance(?:\s+previous)?\s+(low|high)$")
GUIDANCE_CAL_RE = re.compile(r"calendar\s+(\d{4})\s+capex\s+guidance$")
FISCAL_QUARTER_RE = re.compile(r"FY(\d{4})\s+Q(\d)")
DATE_SUFFIX_RE = re.compile(r"-20\d{2}(\d{4})$")
FULL_DATE_SUFFIX_RE = re.compile(r"-20\d{6}$")


def parse_iso_day(value: Any) -> Optional[date]:
    try:
        return datetime.strptime(str(value or "")[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def calendar_quarter_from_date(d: Optional[date]) -> Optional[Tuple[int, int, str, str]]:
    """Return ``(year, q_num, 'YYQ#', 'YYYY-Q#')`` strictly from a period-end date."""
    if d is None:
        return None
    q_num = (d.month - 1) // 3 + 1
    return d.year, q_num, f"{str(d.year)[-2:]}Q{q_num}", f"{d.year}-Q{q_num}"


def _safe_median(values: Sequence[float]) -> Optional[float]:
    clean = [float(v) for v in values if isinstance(v, (int, float)) and not math.isnan(v)]
    return float(median(clean)) if clean else None


def _calendar_7d_rolling_median(points: Sequence[Tuple[date, float]]) -> List[Tuple[date, float]]:
    """Compute exact calendar-day ``[d-6, d]`` 7D rolling median (NEVER row-count 7)."""
    ordered = sorted((d, float(v)) for d, v in points if isinstance(v, (int, float)) and v > 0)
    out: List[Tuple[date, float]] = []
    left = 0
    for idx, (day, _val) in enumerate(ordered):
        cutoff = day - timedelta(days=6)
        while left < idx and ordered[left][0] < cutoff:
            left += 1
        win = [ordered[j][1] for j in range(left, idx + 1)]
        out.append((day, float(median(win))))
    return out


# ── Legacy / Shared Neocloud & CAPEX Primitives ───────────────────────────────

def neocloud_daily_medians(
    neocloud_rows: Sequence[Dict[str, Any]],
    families: Iterable[str] = FRONTIER_FAMILIES,
) -> Dict[str, Any]:
    """Aggregate neocloud raw quotes into canonical one-provider-one-vote daily series.

    Rules:
    - Keep only regular on-demand rental kinds (``on-demand``, ``secure``).
    - Step 1: median within each ``(day, gpu, provider)`` so multi-SKU providers
      never dominate the market median.
    - Step 2: median across providers (one vote per provider).
    - P25/P75 are set to ``None`` when ``providerCount < 4`` (never fake quartiles).
    - ``medianSynthetic`` flags even provider counts where median is a midpoint.
    """
    allowed = set(families)
    by_day_gpu: Dict[Tuple[str, str], List[Tuple[str, float]]] = defaultdict(list)
    for row in neocloud_rows or []:
        gpu = str(row.get("series") or "")
        if gpu not in allowed:
            continue
        if str(row.get("kind") or "").lower() not in RENTAL_KINDS:
            continue
        price = row.get("usdPerGpuHour")
        day = str(row.get("date") or "")
        provider = str(row.get("provider") or "").strip()
        if not provider or not isinstance(price, (int, float)) or price <= 0 or len(day) != 10:
            continue
        by_day_gpu[(day, gpu)].append((provider, float(price)))

    prices: List[Dict[str, Any]] = []
    for (day, gpu), entries in sorted(by_day_gpu.items()):
        per_prov: Dict[str, List[float]] = defaultdict(list)
        for prov, v in entries:
            per_prov[prov].append(v)
        provider_medians = {prov: round(median(vs), 4) for prov, vs in per_prov.items()}
        prov_values = sorted(provider_medians.values())
        if len(prov_values) >= 4:
            quartiles = statistics.quantiles(prov_values, n=4)
            p25, p75 = round(quartiles[0], 4), round(quartiles[2], 4)
        else:
            p25, p75 = None, None
        prices.append({
            "date": day,
            "series": gpu,
            "value": round(median(prov_values), 4),
            "p25": p25,
            "p75": p75,
            "low": round(min(prov_values), 4),
            "high": round(max(prov_values), 4),
            "average": round(sum(prov_values) / len(prov_values), 4),
            "providerCount": len(provider_medians),
            "medianSynthetic": len(prov_values) % 2 == 0,
            "providerPrices": provider_medians,
        })

    by_series: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in prices:
        by_series[row["series"]].append(row)
    for gpu, rows in by_series.items():
        rows.sort(key=lambda r: r["date"])
        for index, row in enumerate(rows):
            window = rows[max(0, index - 29): index + 1]
            row["movingAverage30d"] = round(sum(w["value"] for w in window) / len(window), 4)

    lookup = {(row["date"], row["series"]): row for row in prices}
    dates = sorted({row["date"] for row in prices})
    premium: List[Dict[str, Any]] = []
    for gpu in ("H200", "B200"):
        if gpu not in allowed or "H100" not in allowed:
            continue
        ratios = []
        for observed_date in dates:
            base = lookup.get((observed_date, "H100"))
            target = lookup.get((observed_date, gpu))
            if base and target and base["value"]:
                ratios.append({"date": observed_date, "value": target["value"] / base["value"]})
        for index, row in enumerate(ratios):
            window = ratios[max(0, index - 29): index + 1]
            premium.append({
                "date": row["date"],
                "series": f"{gpu} / H100",
                "value": median(item["value"] for item in window),
            })

    annotations: Dict[str, List[Dict[str, Any]]] = {}
    for gpu, rows in by_series.items():
        previous = None
        changes = []
        for row in sorted(rows, key=lambda item: item["date"]):
            count = int(row["providerCount"])
            if previous is not None and count != previous:
                changes.append({"date": row["date"], "label": f"{previous}→{count}"})
            previous = count
        annotations[gpu] = changes

    return {
        "prices": sorted(prices, key=lambda r: (r["date"], r["series"])),
        "premium": premium,
        "annotations": annotations,
    }


def neocloud_family_series(
    neocloud_rows: Sequence[Dict[str, Any]],
    families: Iterable[str] = FRONTIER_FAMILIES,
) -> Dict[str, List[Tuple[date, float]]]:
    """Date-indexed one-provider-one-vote series for ``thesis_engine``."""
    agg = neocloud_daily_medians(neocloud_rows, families=families)
    out: Dict[str, List[Tuple[date, float]]] = defaultdict(list)
    for row in agg["prices"]:
        day = parse_iso_day(row["date"])
        if day is not None and isinstance(row.get("value"), (int, float)) and row["value"] > 0:
            out[str(row["series"])].append((day, float(row["value"])))
    for gpu in out:
        out[gpu].sort()
    return dict(out)


def capex_fiscal_quarters(rows: Sequence[Dict[str, Any]]) -> Dict[str, List[Tuple[int, int, float]]]:
    """Extract deduplicated single-quarter CAPEX actuals per company.

    Excludes YTD cumulative rows (``累计``) and full-year rows lacking a quarter.
    When duplicate disclosures exist for the same ``(company, fy, q)``, keeps
    the newest filing date's value.
    """
    latest_by_q: Dict[str, Dict[Tuple[int, int], Tuple[str, float]]] = defaultdict(dict)
    for row in rows or []:
        if row.get("metric") != "capex actual":
            continue
        company = str(row.get("company") or "")
        period = str(row.get("period") or "")
        value = row.get("value")
        day = str(row.get("date") or "")
        if not company or "累计" in period or not isinstance(value, (int, float)):
            continue
        m = FISCAL_QUARTER_RE.search(period)
        if not m:
            continue
        q_key = (int(m.group(1)), int(m.group(2)))
        prev = latest_by_q[company].get(q_key)
        if prev is None or day >= prev[0]:
            latest_by_q[company][q_key] = (day, float(value))
    return {
        company: [(fy, q, val) for (fy, q), (_d, val) in sorted(q_map.items())]
        for company, q_map in latest_by_q.items()
    }


def capex_quarterly_and_guidance(
    rows: Sequence[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Build calendar-aligned quarterly CAPEX bars and fiscal-year-bucketed guidance.

    Calendar quarter ``YYQ#`` is derived strictly from ``periodEnd`` (``row["periodEnd"]``
    or ``row["date"]``) so fiscal-year offsets (Oracle May-31 FY, Microsoft Jun-30 FY)
    and comparative ``fy`` stamps never drop or mis-bucket historical bars.
    """
    ordered = sorted(
        (r for r in (rows or []) if isinstance(r, dict)),
        key=lambda r: (str(r.get("date") or ""), str(r.get("company") or "")),
        reverse=True,
    )
    quarterly: List[Dict[str, Any]] = []
    seen: set[Tuple[str, str]] = set()
    guidance: Dict[Tuple[str, str], Dict[str, Any]] = {}

    for row in ordered:
        company = str(row.get("company") or "")
        metric = str(row.get("metric") or "")
        period = str(row.get("period") or "")
        value = row.get("value")
        if company not in FISCAL_TO_CAL or not isinstance(value, (int, float)):
            continue
        if "累计" in period:
            continue
        if metric == "capex actual":
            m = FISCAL_QUARTER_RE.search(period)
            if not m:
                continue
            explicit_pe = parse_iso_day(row.get("periodEnd"))
            row_day = parse_iso_day(row.get("date"))
            # Use explicit periodEnd, or row["date"] when it is an exact month-end periodEnd
            # (SEC XBRL rows); mid-month earnings release dates (e.g. 2026-07-29 for FY2026 Q2)
            # use fiscal-to-calendar mapping with BOTH Microsoft and Oracle FY offset fixed.
            is_month_end = row_day is not None and (row_day + timedelta(days=1)).day == 1
            period_end_day = explicit_pe or (row_day if is_month_end else None)
            cal_info = calendar_quarter_from_date(period_end_day)
            if cal_info is not None:
                _yr, _qnum, group, cal_iso = cal_info
            else:
                fy, q = int(m.group(1)), m.group(2)
                cal_q = FISCAL_TO_CAL[company].get(q)
                if not cal_q:
                    continue
                year = fy - 1 if (company in ("Microsoft", "Oracle") and q in ("1", "2")) else fy
                group = f"{str(year)[-2:]}{cal_q}"
                cal_iso = f"{year}-{cal_q}"
            key = (group, company)
            if key in seen:
                continue
            seen.add(key)
            quarterly.append({
                "group": group,
                "calendarQuarter": cal_iso,
                "periodEnd": str(row.get("periodEnd") or row.get("date") or ""),
                "series": company,
                "value": round(float(value), 2),
            })
        elif "guidance" in metric.lower():
            metric_l = metric.lower()
            m_fy = GUIDANCE_FY_RE.match(metric_l)
            m_cal = GUIDANCE_CAL_RE.match(metric_l)
            if m_fy:
                bucket = f"FY{m_fy.group(1)}"
                kind = m_fy.group(2)
                field = (
                    ("prevLow" if "previous" in metric_l else "low")
                    if kind == "low"
                    else ("prevHigh" if "previous" in metric_l else "high")
                )
            elif m_cal:
                year_str = m_cal.group(1)
                bucket = f"CY{year_str}"
                field = "calendar"
            else:
                continue
            slot = guidance.setdefault((company, bucket), {
                "company": company,
                "fiscalYear": bucket,
                "low": None,
                "high": None,
                "prevLow": None,
                "prevHigh": None,
                "revisionDate": None,
            })
            if field == "calendar":
                if slot["low"] is None:
                    slot["low"] = slot["high"] = float(value)
                    slot["note"] = (
                        f"（租赁重分类后 {bucket}）"
                        if ("租赁" in period or "lease" in period.lower())
                        else f"（{bucket}）"
                    )
                    slot["revisionDate"] = str(row.get("date") or "")
                elif slot["prevLow"] is None:
                    slot["prevLow"] = slot["prevHigh"] = float(value)
            elif slot.get(field) is None:
                slot[field] = float(value)
                if field == "low":
                    slot["revisionDate"] = str(row.get("date") or "")

    quarterly.sort(key=lambda r: (r["group"], r["series"]))
    guidance_out = [
        v
        for _k, v in sorted(guidance.items())
        if v.get("low") is not None or v.get("high") is not None
    ]
    return quarterly, guidance_out


def latest_guidance_directions(guidance_rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Evaluate guidance direction using ONLY each company's latest active fiscal/calendar year."""
    latest_by_company: Dict[str, Dict[str, Any]] = {}
    for item in guidance_rows or []:
        company = str(item.get("company") or "")
        if not company:
            continue
        prev = latest_by_company.get(company)
        cur_date = str(item.get("revisionDate") or "")
        prev_date = str(prev.get("revisionDate") or "") if prev else ""
        if prev is None or cur_date > prev_date:
            latest_by_company[company] = item

    up: List[str] = []
    down: List[str] = []
    flat: List[str] = []
    details: Dict[str, Dict[str, Any]] = {}

    for company, item in sorted(latest_by_company.items()):
        low, high = item.get("low"), item.get("high")
        prev_low, prev_high = item.get("prevLow"), item.get("prevHigh")
        direction = "unchanged"
        if isinstance(low, (int, float)) and isinstance(prev_low, (int, float)):
            hi_cur = high if isinstance(high, (int, float)) else low
            hi_prev = prev_high if isinstance(prev_high, (int, float)) else prev_low
            mid_cur = (low + hi_cur) / 2.0
            mid_prev = (prev_low + hi_prev) / 2.0
            if mid_cur > mid_prev + 1e-6 or (low > prev_low and hi_cur >= hi_prev):
                direction = "up"
                up.append(company)
            elif mid_cur < mid_prev - 1e-6 or (low < prev_low and hi_cur <= hi_prev):
                direction = "down"
                down.append(company)
            else:
                flat.append(company)
        details[company] = {
            "fiscalYear": item.get("fiscalYear"),
            "revisionDate": item.get("revisionDate"),
            "low": low,
            "high": high,
            "prevLow": prev_low,
            "prevHigh": prev_high,
            "direction": direction,
        }
    return {
        "up": sorted(up),
        "down": sorted(down),
        "flat": sorted(flat),
        "byCompany": details,
    }


def capex_intensity_metrics(financial_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Derive quarterly CAPEX/Revenue % and CAPEX/Depreciation ratio per company."""
    out: List[Dict[str, Any]] = []
    for row in financial_rows or []:
        capex = row.get("capexUsdB")
        rev = row.get("revenueUsdB")
        da = row.get("depreciationUsdB")
        entry = dict(row)
        entry["capexToRevenuePct"] = (
            round(capex / rev * 100.0, 2)
            if isinstance(capex, (int, float)) and isinstance(rev, (int, float)) and rev > 0
            else None
        )
        entry["depreciationToRevenuePct"] = (
            round(da / rev * 100.0, 2)
            if isinstance(da, (int, float)) and isinstance(rev, (int, float)) and rev > 0
            else None
        )
        entry["capexToDepreciationRatio"] = (
            round(capex / da, 2)
            if isinstance(capex, (int, float)) and isinstance(da, (int, float)) and da > 0
            else None
        )
        out.append(entry)
    return sorted(out, key=lambda r: (str(r.get("periodEnd") or ""), str(r.get("company") or "")))


# ── Line A: Epoch AI Shipments, Data Centers, Silicon-to-Power Mismatch & Stance ──

def _parse_epoch_quarter(row: Dict[str, Any]) -> Optional[Tuple[str, str]]:
    """Return ``(sortKey='YYYY-Q#', label='YYQ#')`` using Name regex with End date fallback."""
    name = str(row.get("Name") or "")
    m = re.match(r"^(Q[1-4])\s+(\d{4})", name)
    if m:
        yr, q = m.group(2), m.group(1)
        return f"{yr}-{q}", f"{yr[-2:]}{q}"
    end_d = parse_iso_day(row.get("End date"))
    if end_d is not None:
        cal = calendar_quarter_from_date(end_d)
        if cal is not None:
            return cal[3], cal[2]
    return None


def epoch_quarterly_shipments(epoch_payload: Dict[str, Any]) -> Dict[str, Any]:
    """Summarize Epoch AI quarterly AI chip shipments (H100e + 5th/95th CI + TDP GW).

    - Uses ``quarterlySummary`` from Wave 1 collector when present (preserves AMD & Cambricon).
    - Caps bar series at the last quarter with complete Nvidia data (e.g. ``26Q3``), omitting
      mid-quarter partial ``26Q4`` into ``partialQuarters`` / ``partialQ4Note``.
    - Flags ``26Q3`` as ``partialNonNv: True`` (``非NV待补``).
    - Separates ``latestCompleteQuarter`` (full industry, e.g. ``2026-Q2``) with ``nonNvidiaSharePct``
      from ``latestNvidiaQuarter`` (``2026-Q3`` Nvidia-only YoY%).
    """
    rows = epoch_payload.get("rows") or []
    chips_by_q: Dict[str, Dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for row in rows:
        parsed = _parse_epoch_quarter(row)
        if not parsed:
            continue
        sk, _ql = parsed
        h100e = row.get("Compute estimate in H100e (median)")
        if isinstance(h100e, (int, float)) and h100e > 0:
            chip = str(row.get("Chip type") or "Other")
            chips_by_q[sk][chip] += float(h100e)

    q_summary = epoch_payload.get("quarterlySummary") or []
    raw_series: List[Dict[str, Any]] = []

    if q_summary:
        for s in sorted(q_summary, key=lambda x: str(x.get("quarter") or "")):
            sk = str(s.get("quarter") or "")
            if len(sk) < 7:
                continue
            q_label = f"{sk[2:4]}{sk[5:]}"
            tot = float(s.get("totalH100eM") or 0.0)
            nv = float(s.get("nvidiaH100eM") or 0.0)
            tpu = float(s.get("googleTpuH100eM") or 0.0)
            oth = float(s.get("otherH100eM") or 0.0)
            nv_inc = bool(s.get("nvidiaIncomplete"))
            non_nv_inc = bool(s.get("nonNvidiaIncomplete"))
            is_complete = bool(s.get("isCompleteQuarter", not (nv_inc or non_nv_inc)))
            top_chips = sorted(chips_by_q.get(sk, {}).items(), key=lambda kv: kv[1], reverse=True)[:4]
            nv_share = round(nv / tot * 100.0, 1) if tot > 0 else None
            non_nv_share = round((tot - nv) / tot * 100.0, 1) if tot > 0 else None
            raw_series.append({
                "quarter": q_label,
                "sortKey": sk,
                "endDate": str(s.get("endDate") or ""),
                "totalH100eM": round(tot, 3),
                "h100eP05M": round(float(s["h100eP05M"]), 3) if isinstance(s.get("h100eP05M"), (int, float)) else None,
                "h100eP95M": round(float(s["h100eP95M"]), 3) if isinstance(s.get("h100eP95M"), (int, float)) else None,
                "nvidiaH100eM": round(nv, 3),
                "googleTpuH100eM": round(tpu, 3),
                "otherH100eM": round(oth, 3),
                "totalTdpGw": round(float(s["totalTdpGw"]), 4) if isinstance(s.get("totalTdpGw"), (int, float)) else None,
                "tdpP05Gw": round(float(s["tdpP05Gw"]), 4) if isinstance(s.get("tdpP05Gw"), (int, float)) else None,
                "tdpP95Gw": round(float(s["tdpP95Gw"]), 4) if isinstance(s.get("tdpP95Gw"), (int, float)) else None,
                "nvidiaSharePct": nv_share,
                "nonNvidiaSharePct": non_nv_share,
                "nvidiaIncomplete": nv_inc,
                "nonNvidiaIncomplete": non_nv_inc,
                "partialNonNv": (not nv_inc) and non_nv_inc,
                "partialBadge": "非NV待补" if ((not nv_inc) and non_nv_inc) else None,
                "incomplete": not is_complete,
                "isCompleteQuarter": is_complete,
                "topChips": [{"chip": k, "h100eM": round(v / 1e6, 3)} for k, v in top_chips],
            })
    else:
        by_quarter: Dict[str, Dict[str, Any]] = {}
        for row in rows:
            parsed = _parse_epoch_quarter(row)
            if not parsed:
                continue
            sort_key, q_label = parsed
            h100e = row.get("Compute estimate in H100e (median)")
            if not isinstance(h100e, (int, float)) or h100e <= 0:
                continue
            p05 = row.get("H100e (5th percentile)")
            p95 = row.get("H100e (95th percentile)")
            tdp_w = row.get("Total TDP (W)")
            mfr = str(row.get("Chip manufacturer") or "Other")
            chip = str(row.get("Chip type") or "Other")
            incomplete = str(row.get("Incomplete") or "").lower() == "true"

            slot = by_quarter.setdefault(sort_key, {
                "quarter": q_label,
                "sortKey": sort_key,
                "endDate": str(row.get("End date") or ""),
                "totalH100e": 0.0,
                "p05H100e": 0.0,
                "p95H100e": 0.0,
                "hasCi": False,
                "nvidiaH100e": 0.0,
                "googleTpuH100e": 0.0,
                "otherH100e": 0.0,
                "totalTdpW": 0.0,
                "hasTdp": False,
                "nvInc": False,
                "nonNvInc": False,
                "byChip": defaultdict(float),
            })
            slot["totalH100e"] += float(h100e)
            if isinstance(p05, (int, float)) and isinstance(p95, (int, float)):
                slot["p05H100e"] += float(p05)
                slot["p95H100e"] += float(p95)
                slot["hasCi"] = True
            if isinstance(tdp_w, (int, float)) and tdp_w > 0:
                slot["totalTdpW"] += float(tdp_w)
                slot["hasTdp"] = True
            if mfr.lower() == "nvidia":
                slot["nvidiaH100e"] += float(h100e)
                if incomplete:
                    slot["nvInc"] = True
            elif mfr.lower() == "google":
                slot["googleTpuH100e"] += float(h100e)
                if incomplete:
                    slot["nonNvInc"] = True
            else:
                slot["otherH100e"] += float(h100e)
                if incomplete:
                    slot["nonNvInc"] = True
            slot["byChip"][chip] += float(h100e)

        for sk in sorted(by_quarter):
            s = by_quarter[sk]
            top_chips = sorted(s["byChip"].items(), key=lambda kv: kv[1], reverse=True)[:4]
            tot = s["totalH100e"]
            nv = s["nvidiaH100e"]
            is_complete = not (s["nvInc"] or s["nonNvInc"])
            raw_series.append({
                "quarter": s["quarter"],
                "sortKey": sk,
                "endDate": s["endDate"],
                "totalH100eM": round(tot / 1e6, 3),
                "h100eP05M": round(s["p05H100e"] / 1e6, 3) if s["hasCi"] else None,
                "h100eP95M": round(s["p95H100e"] / 1e6, 3) if s["hasCi"] else None,
                "nvidiaH100eM": round(nv / 1e6, 3),
                "googleTpuH100eM": round(s["googleTpuH100e"] / 1e6, 3),
                "otherH100eM": round(s["otherH100e"] / 1e6, 3),
                "totalTdpGw": round(s["totalTdpW"] / 1e9, 4) if s["hasTdp"] else None,
                "tdpP05Gw": None,
                "tdpP95Gw": None,
                "nvidiaSharePct": round(nv / tot * 100.0, 1) if tot > 0 else None,
                "nonNvidiaSharePct": round((tot - nv) / tot * 100.0, 1) if tot > 0 else None,
                "nvidiaIncomplete": s["nvInc"],
                "nonNvidiaIncomplete": s["nonNvInc"],
                "partialNonNv": (not s["nvInc"]) and s["nonNvInc"],
                "partialBadge": "非NV待补" if ((not s["nvInc"]) and s["nonNvInc"]) else None,
                "incomplete": not is_complete,
                "isCompleteQuarter": is_complete,
                "topChips": [{"chip": k, "h100eM": round(v / 1e6, 3)} for k, v in top_chips],
            })

    # YoY% on totalH100eM, nvidiaH100eM, and totalTdpGw
    by_q_map = {item["sortKey"]: item for item in raw_series}
    for item in raw_series:
        yr = int(item["sortKey"][:4])
        q_part = item["sortKey"][5:]
        prior = by_q_map.get(f"{yr - 1}-{q_part}")
        if prior and prior["totalH100eM"] > 0:
            item["yoyPct"] = round((item["totalH100eM"] - prior["totalH100eM"]) / prior["totalH100eM"] * 100.0, 1)
        else:
            item["yoyPct"] = None
        if prior and prior["nvidiaH100eM"] > 0 and item["nvidiaH100eM"] > 0:
            item["nvidiaYoyPct"] = round((item["nvidiaH100eM"] - prior["nvidiaH100eM"]) / prior["nvidiaH100eM"] * 100.0, 1)
        else:
            item["nvidiaYoyPct"] = None
        if prior and isinstance(prior.get("totalTdpGw"), (int, float)) and prior["totalTdpGw"] > 0 and isinstance(item.get("totalTdpGw"), (int, float)):
            item["tdpYoyPct"] = round((item["totalTdpGw"] - prior["totalTdpGw"]) / prior["totalTdpGw"] * 100.0, 1)
        else:
            item["tdpYoyPct"] = None

    # Cap bar series at last Nvidia-complete quarter (omit partial 26Q4 from bars)
    bar_series = [item for item in raw_series if not item.get("nvidiaIncomplete")]
    partial_omitted = [item for item in raw_series if item.get("nvidiaIncomplete")]

    partial_q4_note = None
    if partial_omitted:
        last_part = partial_omitted[-1]
        tdp_txt = f" / {last_part['totalTdpGw']:.2f} GW TDP" if isinstance(last_part.get("totalTdpGw"), (int, float)) else ""
        partial_q4_note = (
            f"{last_part['quarter']} 为季度中段在途数据（已录 {last_part['totalH100eM']:.2f}M H100e{tdp_txt}，"
            "Nvidia 与非NV均未完整），已从主柱图剔除以免制造假环比跳水"
        )

    latest_complete = next(
        (x for x in reversed(bar_series) if x.get("isCompleteQuarter")),
        bar_series[-1] if bar_series else None,
    )
    latest_nv_quarter = next(
        (x for x in reversed(bar_series) if not x.get("nvidiaIncomplete")),
        None,
    )
    return {
        "sourceUrl": epoch_payload.get("sourceUrl"),
        "attribution": epoch_payload.get("attribution"),
        "fetchedAt": epoch_payload.get("fetchedAt"),
        "latestQuarter": bar_series[-1] if bar_series else None,
        "latestCompleteQuarter": latest_complete,
        "latestNvidiaQuarter": latest_nv_quarter,
        "partialQ4Note": partial_q4_note,
        "partialQuarters": partial_omitted,
        "quarters": bar_series,
    }


def silicon_to_power_mismatch(
    epoch_shipments: Dict[str, Any],
    epoch_dc: Dict[str, Any],
    *,
    overhead_low: float = 1.20,
    overhead_mid: float = 1.35,
    overhead_high: float = 1.65,
) -> Dict[str, Any]:
    """Derive A5 Silicon-to-Power Mismatch strictly truncated at ``latestCompleteQuarter``.

    - ``TTM 4Q Mismatch Ratio @ 1.35x`` = ``TTM Chip TDP GW * 1.35 / TTM Δ Operational IT GW``
    - ``1.20x–1.65x`` sensitivity band (`low`, `mid`, `high`)
    - ``Single-Quarter GW Comparison`` (Chip TDP GW @ 1.35x vs Δ Operational IT GW)
    - ``ttmTrend4qPct`` vs 4 quarters earlier
    """
    lcq = epoch_shipments.get("latestCompleteQuarter") or {}
    cutoff_q = str(lcq.get("sortKey") or "")
    ep_quarters = [
        q for q in (epoch_shipments.get("quarters") or [])
        if q.get("isCompleteQuarter")
        and isinstance(q.get("totalTdpGw"), (int, float))
        and (not cutoff_q or str(q.get("sortKey") or "") <= cutoff_q)
    ]
    dc_by_q = {
        str(r.get("quarter") or ""): r
        for r in (epoch_dc.get("quarterlySeries") or [])
        if isinstance(r, dict) and r.get("quarter")
    }

    series: List[Dict[str, Any]] = []
    for idx, q in enumerate(ep_quarters):
        sk = str(q["sortKey"])
        dcr = dc_by_q.get(sk) or {}
        tdp_gw = float(q["totalTdpGw"])
        delta_it = dcr.get("deltaOperationalItPowerGw")
        delta_it_val = float(delta_it) if isinstance(delta_it, (int, float)) else None

        chip_sys_low = round(tdp_gw * overhead_low, 4)
        chip_sys_mid = round(tdp_gw * overhead_mid, 4)
        chip_sys_high = round(tdp_gw * overhead_high, 4)
        sq_ratio = round(chip_sys_mid / delta_it_val, 3) if (delta_it_val is not None and delta_it_val > 0) else None

        ttm_tdp = None
        ttm_delta_it = None
        ttm_low = ttm_mid = ttm_high = None
        if idx >= 3:
            win = ep_quarters[idx - 3: idx + 1]
            win_dits = [
                dc_by_q[w["sortKey"]].get("deltaOperationalItPowerGw")
                for w in win
                if w["sortKey"] in dc_by_q
            ]
            if len(win_dits) == 4 and all(isinstance(v, (int, float)) for v in win_dits):
                ttm_tdp = sum(float(w["totalTdpGw"]) for w in win)
                ttm_delta_it = sum(float(v) for v in win_dits)
                if ttm_delta_it > 0:
                    ttm_low = round(ttm_tdp * overhead_low / ttm_delta_it, 3)
                    ttm_mid = round(ttm_tdp * overhead_mid / ttm_delta_it, 3)
                    ttm_high = round(ttm_tdp * overhead_high / ttm_delta_it, 3)

        series.append({
            "quarter": q["quarter"],
            "sortKey": sk,
            "chipTdpGw": round(tdp_gw, 4),
            "chipSystemGwLow": chip_sys_low,
            "chipSystemGwMid": chip_sys_mid,
            "chipSystemGwHigh": chip_sys_high,
            "deltaOperationalItGw": round(delta_it_val, 4) if delta_it_val is not None else None,
            "singleQuarterRatioMid": sq_ratio,
            "ttmChipTdpGw": round(ttm_tdp, 4) if ttm_tdp is not None else None,
            "ttmChipSystemGwMid": round(ttm_tdp * overhead_mid, 4) if ttm_tdp is not None else None,
            "ttmDeltaOperationalItGw": round(ttm_delta_it, 4) if ttm_delta_it is not None else None,
            "ttmRatioLow": ttm_low,
            "ttmRatioMid": ttm_mid,
            "ttmRatioHigh": ttm_high,
        })

    # Compute 4Q trend delta on ttmRatioMid
    by_sk = {r["sortKey"]: r for r in series}
    for row in series:
        yr = int(row["sortKey"][:4])
        q_part = row["sortKey"][5:]
        prior = by_sk.get(f"{yr - 1}-{q_part}")
        if (
            prior
            and isinstance(prior.get("ttmRatioMid"), (int, float))
            and prior["ttmRatioMid"] > 0
            and isinstance(row.get("ttmRatioMid"), (int, float))
        ):
            row["ttmTrend4qPct"] = round((row["ttmRatioMid"] / prior["ttmRatioMid"] - 1.0) * 100.0, 1)
            row["ttmDelta4qRatio"] = round(row["ttmRatioMid"] - prior["ttmRatioMid"], 3)
        else:
            row["ttmTrend4qPct"] = None
            row["ttmDelta4qRatio"] = None

    latest = next((r for r in reversed(series) if r.get("ttmRatioMid") is not None), series[-1] if series else None)
    return {
        "latestCompleteQuarter": cutoff_q or (latest["sortKey"] if latest else None),
        "overheadMultipliers": {"low": overhead_low, "mid": overhead_mid, "high": overhead_high},
        "formula": "TTM 4Q Mismatch = (TTM Chip TDP GW × 1.35) / TTM Δ Operational IT GW (101 Frontier AI Campuses)",
        "scopeCaveat": (
            "分母仅覆盖 Epoch 101 座前沿 AI 园区新增并网 IT 电力（不含托管 Colo / 旧机房改造），"
            "故绝对值 >1.0x 反映前沿园区缺口，核心看 TTM 比率趋势方向与 1.20x–1.65x 灵敏度带。"
        ),
        "latest": latest,
        "ttmRatioLow": latest.get("ttmRatioLow") if latest else None,
        "ttmRatioMid": latest.get("ttmRatioMid") if latest else None,
        "ttmRatioHigh": latest.get("ttmRatioHigh") if latest else None,
        "ttmTrend4qPct": latest.get("ttmTrend4qPct") if latest else None,
        "ttmDelta4qRatio": latest.get("ttmDelta4qRatio") if latest else None,
        "quarters": series,
    }


def evaluate_line_a_stance(
    taiwan_raw: Dict[str, Any],
    epoch_shipments: Dict[str, Any],
    epoch_dc: Dict[str, Any],
    sec_supply: Dict[str, Any],
    mismatch: Dict[str, Any],
) -> Dict[str, Any]:
    """Tier 0 · Line A 5-Second Deterministic Cycle Stance Engine + 4 KPIs + P1..P4 Pillars."""
    tw_sum = taiwan_raw.get("summary") or {}
    gm_breadth = taiwan_raw.get("gmExpansionBreadth") or tw_sum.get("gmExpansionBreadth") or {}
    sec_sum = sec_supply.get("summary") or {}
    inv_tab = sec_supply.get("inventoryTab") or {}
    dc_sum = epoch_dc.get("summary") or {}

    yoy_3m = tw_sum.get("fourLinkMedianYoy3mAvgPct")
    yoy_1m = tw_sum.get("fourLinkMedianYoyPct")
    seq_3m3m = tw_sum.get("fourLinkMedianSeq3m3mPct")
    cutoff_m = taiwan_raw.get("completeMonthCutoff") or tw_sum.get("completeMonthCutoff")

    gm_cnt = gm_breadth.get("count")
    gm_tot = gm_breadth.get("total")
    gm_pct = gm_breadth.get("pct")
    l1_dip = bool(gm_breadth.get("l1AllDipFlag"))
    l1_bp = gm_breadth.get("l1GmQoqBp") or {}

    inv_cos = {str(c.get("ticker") or ""): c for c in (inv_tab.get("companies") or []) if isinstance(c, dict)}
    nvda = inv_cos.get("NVDA") or {}
    mu = inv_cos.get("MU") or {}
    nvda_gm = nvda.get("grossMarginPct")
    nvda_gm_bp = nvda.get("gmQoqBp")
    mu_gm = mu.get("grossMarginPct")
    mu_gm_bp = mu.get("gmQoqBp")

    pwr_yoy = sec_sum.get("powerThermalLatestMedianRevYoyPct")
    wfe_yoy = sec_sum.get("wfeLatestMedianRevYoyPct")
    gev_rpo = sec_sum.get("gevRpoUsdB")
    gev_rpo_yoy = sec_sum.get("gevRpoYoyPct")
    eq_q = sec_sum.get("latestEquipmentCalendarQuarter")

    red_cnt = int(sec_sum.get("digestionRedCount") or inv_tab.get("digestionRedCount") or 0)
    ttm_mid = mismatch.get("ttmRatioMid")
    ttm_low = mismatch.get("ttmRatioLow")
    ttm_high = mismatch.get("ttmRatioHigh")
    ttm_trend = mismatch.get("ttmTrend4qPct")

    # Pillar evaluations
    p1_strong = isinstance(yoy_3m, (int, float)) and yoy_3m >= 30.0 and isinstance(seq_3m3m, (int, float)) and seq_3m3m >= 0.0
    p1_weak = (isinstance(yoy_3m, (int, float)) and yoy_3m < 10.0) and (isinstance(seq_3m3m, (int, float)) and seq_3m3m < 0.0)
    p1_status = "strong" if p1_strong else ("weak" if p1_weak else "mixed")

    p2_healthy = isinstance(gm_pct, (int, float)) and gm_pct >= 60.0 and not l1_dip
    p2_weak = isinstance(gm_pct, (int, float)) and gm_pct < 45.0
    p2_status = "strong" if p2_healthy else ("weak" if p2_weak else "watch")

    p3_strong = (
        isinstance(gev_rpo_yoy, (int, float)) and gev_rpo_yoy >= 20.0
        and isinstance(pwr_yoy, (int, float)) and pwr_yoy >= 15.0
    )
    p3_weak = isinstance(pwr_yoy, (int, float)) and pwr_yoy < 5.0
    p3_status = "strong" if p3_strong else ("weak" if p3_weak else "mixed")

    p4_tight = red_cnt == 0 and isinstance(ttm_mid, (int, float)) and ttm_mid >= 1.25
    p4_status = "warning" if red_cnt >= 1 else ("tight" if p4_tight else "healthy")

    # Deterministic 4-state cycle stance
    if p1_weak or red_cnt >= 2:
        state, state_zh, state_en, tone = "DECELERATING", "周期减速·消化风险", "Decelerating · Digestion Risk", "loosening"
    elif red_cnt >= 1 or p2_weak or p3_weak:
        state, state_zh, state_en, tone = "DIVERGING", "环节分化·观察传导", "Diverging · Watch Pass-Through", "watch"
    elif p1_strong and red_cnt == 0 and (p4_tight or l1_dip):
        state, state_zh, state_en, tone = "PEAK-TIGHT", "紧缺高位·约束转移", "Peak-Tight · Shifting Constraints", "intensifying"
    elif p1_strong and p2_healthy and p3_strong and red_cnt == 0:
        state, state_zh, state_en, tone = "ACCELERATING", "全面加速·量价齐升", "Accelerating · Broad Expansion", "intensifying"
    else:
        state, state_zh, state_en, tone = "DIVERGING", "信号分化·观察确认", "Diverging · Watch Confirmation", "watch"

    # Active bottleneck tag
    if red_cnt >= 1:
        bottleneck_tag = "芯片与服务器库存消化承压"
    elif isinstance(ttm_mid, (int, float)) and ttm_mid >= 1.40 and isinstance(gev_rpo_yoy, (int, float)) and gev_rpo_yoy >= 30.0:
        bottleneck_tag = "园区电力并网偏紧" + (" · 晶圆/测试毛利微降" if l1_dip else "")
    elif l1_dip:
        bottleneck_tag = "晶圆/测试环节毛利承压"
    elif isinstance(ttm_mid, (int, float)) and ttm_mid >= 1.15:
        bottleneck_tag = "数据中心供电跟进慢于芯片交付"
    else:
        bottleneck_tag = "芯片交付与供电均衡扩张"

    l1_callout = None
    if l1_dip:
        bp_str = " / ".join(f"{sid} {bp:+}bp" for sid, bp in sorted(l1_bp.items()))
        l1_callout = f"上游晶圆/测试 3 家单季毛利率均微降（{bp_str}），留意折旧与汇率影响"

    lcq = epoch_shipments.get("latestCompleteQuarter") or {}
    lnq = epoch_shipments.get("latestNvidiaQuarter") or {}
    summary_sentence = (
        f"台湾 AI 供应链近 3 月营收同比 {yoy_3m:+.1f}%（环比 {seq_3m3m:+.1f}%），财报无库存积压预警（{red_cnt} 家）；"
        f"GE Vernova 电力在手订单同比 {gev_rpo_yoy:+.1f}%，芯片新增功耗仍是园区新增供电的 {ttm_mid:.2f} 倍（较 4 季前缓解 {abs(ttm_trend):.0f}%，但仍偏紧）。"
        if all(isinstance(v, (int, float)) for v in (yoy_3m, seq_3m3m, gev_rpo_yoy, ttm_mid, ttm_trend))
        else "实体供应链各环节信号已加载，详见下方四项核心指标。"
    )

    pillars = [
        {
            "id": "P1",
            "title": "台湾四环节营收动能",
            "targetAnchor": "section-a1",
            "status": p1_status,
            "headline": f"3M-Avg {yoy_3m:+.1f}%" if isinstance(yoy_3m, (int, float)) else "—",
            "sub": f"3M/3M {seq_3m3m:+.1f}% · 单月 {yoy_1m:+.1f}%（截至 {cutoff_m}）" if isinstance(seq_3m3m, (int, float)) and isinstance(yoy_1m, (int, float)) else "",
            "metrics": {
                "completeMonthCutoff": cutoff_m,
                "fourLinkMedianYoy3mAvgPct": yoy_3m,
                "fourLinkMedianYoyPct": yoy_1m,
                "fourLinkMedianSeq3m3mPct": seq_3m3m,
            },
        },
        {
            "id": "P2",
            "title": "供应链毛利广度 & 核心盈利",
            "targetAnchor": "section-a1",
            "status": p2_status,
            "headline": f"{gm_cnt}/{gm_tot} ({gm_pct:.0f}%)" if gm_cnt is not None and gm_tot else "—",
            "sub": f"15 股中 {gm_cnt} 家毛利稳中偏强" if gm_cnt is not None else "",
            "amberCallout": l1_callout,
            "l1AllDipFlag": l1_dip,
            "metrics": {
                "gmBreadthCount": gm_cnt,
                "gmBreadthTotal": gm_tot,
                "gmBreadthPct": gm_pct,
                "l1AllDipFlag": l1_dip,
                "l1GmQoqBp": l1_bp,
            },
        },
        {
            "id": "P3",
            "title": "设备订单前瞻能见度",
            "targetAnchor": "section-a4",
            "status": p3_status,
            "headline": f"GEV RPO {gev_rpo_yoy:+.1f}%" if isinstance(gev_rpo_yoy, (int, float)) else "—",
            "sub": f"电力/热管理 {pwr_yoy:+.1f}% vs WFE {wfe_yoy:+.1f}%（{eq_q}）" if isinstance(pwr_yoy, (int, float)) and isinstance(wfe_yoy, (int, float)) else "",
            "metrics": {
                "powerThermalMedianYoyPct": pwr_yoy,
                "wfeMedianYoyPct": wfe_yoy,
                "gevRpoUsdB": gev_rpo,
                "gevRpoYoyPct": gev_rpo_yoy,
                "latestEquipmentCalendarQuarter": eq_q,
            },
        },
        {
            "id": "P4",
            "title": "库存消化 & 硅-电错配",
            "targetAnchor": "section-a5",
            "status": p4_status,
            "headline": f"红灯 {red_cnt} · {ttm_mid:.2f}x" if isinstance(ttm_mid, (int, float)) else f"红灯 {red_cnt}",
            "sub": f"敏感带 {ttm_low:.2f}–{ttm_high:.2f}x · 较4Q前 {ttm_trend:+.1f}%" if all(isinstance(v, (int, float)) for v in (ttm_low, ttm_high, ttm_trend)) else "",
            "metrics": {
                "digestionRedCount": red_cnt,
                "ttmRatioMid": ttm_mid,
                "ttmRatioLow": ttm_low,
                "ttmRatioHigh": ttm_high,
                "ttmTrend4qPct": ttm_trend,
                "operationalItPowerGw": dc_sum.get("operationalItPowerGw"),
                "pipeline18mAddedItPowerGw": dc_sum.get("pipeline18mAddedItPowerGw"),
                "latestCompleteChipQuarter": lcq.get("sortKey"),
                "latestCompleteChipH100eM": lcq.get("totalH100eM"),
                "latestNvQuarter": lnq.get("sortKey"),
                "latestNvYoyPct": lnq.get("nvidiaYoyPct"),
            },
        },
    ]

    kpis = [
        {"id": "tw_3m_yoy", "label": f"台湾供应链近3月营收同比 ({cutoff_m})", "value": f"{yoy_3m:+.1f}%" if isinstance(yoy_3m, (int, float)) else "—", "sub": f"近3月环比 {seq_3m3m:+.1f}% · 单月同比 {yoy_1m:+.1f}%" if isinstance(seq_3m3m, (int, float)) else ""},
        {"id": "gm_breadth", "label": "毛利率保持稳健家数 (Q3)", "value": f"{gm_cnt}/{gm_tot} ({gm_pct:.0f}%)" if gm_cnt is not None else "—", "sub": "晶圆/测试 3 家毛利小幅回落" if l1_dip else "四环节均衡扩张", "amber": l1_dip},
        {"id": "power_visibility", "label": f"GE Vernova 电力在手订单 ({eq_q})", "value": f"${gev_rpo:.1f}B ({gev_rpo_yoy:+.1f}%)" if isinstance(gev_rpo, (int, float)) and isinstance(gev_rpo_yoy, (int, float)) else "—", "sub": f"电力设备营收 {pwr_yoy:+.1f}% · 半导体设备 {wfe_yoy:+.1f}%" if isinstance(pwr_yoy, (int, float)) else ""},
        {"id": "mismatch_digestion", "label": f"芯片功耗 ÷ 园区新增供电 ({mismatch.get('latestCompleteQuarter')})", "value": f"{ttm_mid:.2f} 倍" if isinstance(ttm_mid, (int, float)) else "—", "sub": f"较4季前 {ttm_trend:+.1f}% · 库存积压预警 {red_cnt} 家" if isinstance(ttm_trend, (int, float)) else f"库存积压预警 {red_cnt} 家"},
    ]

    return {
        "state": state,
        "stateZh": state_zh,
        "stateEn": state_en,
        "tone": tone,
        "activeBottleneckTag": bottleneck_tag,
        "summary": summary_sentence,
        "l1AllDipFlag": l1_dip,
        "l1AmberCallout": l1_callout,
        "kpis": kpis,
        "pillars": pillars,
    }


def fred_power_summary(fred_payload: Dict[str, Any]) -> Dict[str, Any]:
    """Summarize FRED US electricity cost (APU000072610, USD/kWh) and CPI YoY% (deprecated from Line A primary display)."""
    datasets = fred_payload.get("datasets") or {}
    elec_raw = datasets.get("APU000072610") or []
    cpi_raw = datasets.get("CPIAUCSL") or []

    def _to_series(pairs: Sequence[Any]) -> List[Dict[str, Any]]:
        pts = []
        by_ym: Dict[str, float] = {}
        for item in pairs:
            if not isinstance(item, (list, tuple)) or len(item) < 2:
                continue
            d_str, val = str(item[0]), item[1]
            if not isinstance(val, (int, float)) or len(d_str) < 7:
                continue
            ym = d_str[:7]
            by_ym[ym] = float(val)
        for ym in sorted(by_ym):
            yr, mo = int(ym[:4]), int(ym[5:7])
            prev_yr = by_ym.get(f"{yr - 1:04d}-{mo:02d}")
            yoy = round((by_ym[ym] - prev_yr) / prev_yr * 100.0, 2) if prev_yr and prev_yr > 0 else None
            pts.append({"month": ym, "date": f"{ym}-01", "value": round(by_ym[ym], 4), "yoyPct": yoy})
        return pts

    elec = _to_series(elec_raw)
    cpi = _to_series(cpi_raw)
    latest_elec = elec[-1] if elec else None
    latest_cpi = cpi[-1] if cpi else None
    latest_elec_yoy = next((p for p in reversed(elec) if p["yoyPct"] is not None), None)
    latest_cpi_yoy = next((p for p in reversed(cpi) if p["yoyPct"] is not None), None)
    real_spread = (
        round(latest_elec_yoy["yoyPct"] - latest_cpi_yoy["yoyPct"], 2)
        if (latest_elec_yoy and latest_cpi_yoy)
        else None
    )
    return {
        "deprecated": True,
        "deprecatedReason": "Retail US residential/commercial electricity CPI is not a hyperscale AI PPA signal; replaced by Epoch 101 Frontier AI Data Centers + GEV/ETN/VRT equipment orders.",
        "fetchedAt": fred_payload.get("fetchedAt"),
        "seriesId": "APU000072610",
        "unit": "USD/kWh",
        "latestElectricity": latest_elec,
        "latestElectricityYoy": latest_elec_yoy,
        "latestCpi": latest_cpi,
        "latestCpiYoy": latest_cpi_yoy,
        "electricityMinusCpiYoyPp": real_spread,
        "electricitySeries": elec[-36:],
        "cpiSeries": cpi[-36:],
    }


# ── Line B: B1 Pricing Desk, B2 Basis & Term Structure, B3 Avail, B4/B5, Stance ──

def _cluster_payback_months(gpu: str, rate_usd_hr: Optional[float], util: float) -> Optional[float]:
    spec = CLUSTER_PAYBACK_SPEC.get(gpu)
    if not spec or not isinstance(rate_usd_hr, (int, float)) or rate_usd_hr <= 0:
        return None
    net_hr = float(rate_usd_hr) * util - spec["fixedOpexUsdHr"]
    if net_hr <= 0:
        return None
    return round(spec["capexUsd"] / (net_hr * 730.0), 1)


def neocloud_b1_pricing_desk(
    neocloud_rows: Sequence[Dict[str, Any]],
    contract_rows: Optional[Sequence[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Build Line B1 5-card institutional pricing desk (H100/H200/B200/B300/A100).

    - Primary = Tier-1 Pure Median (``kind in {"on-demand", "secure"}``, ``>=85%`` trailing-90d eligibility,
      ``<=2`` valid-day LOCF check).
    - Hyperscalers stripped into ``hyperscalerAnchor`` (``neocloudDiscountVsHyperscalerPct``).
    - ``spheron/tensordock/lium`` reclassified out of Tier-2 into ``marketplaceRef``.
    - Clean Tier-2 backup triggered ONLY when Tier-1 ``n < 4`` (sets ``usedTier2Backup: True``).
    - Market modes strictly ``on-demand`` and ``spot``.
    - Spot Discount % = Same-Provider Matched Ex-Hyperscaler ``median_p(spot_p / od_p - 1)`` gated at ``n >= 3`` + 7D rolling median.
    - Full-loaded Cluster Payback (Months) across 60%/70%/80% util + mandatory H100 dual readout (OD @ 70% vs 1Y-Contract @ 85%) + 36M redline.
    """
    # Collect per-(gpu, date, provider) median for OD/secure and Spot
    od_raw: Dict[str, Dict[str, Dict[str, List[float]]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    spot_raw: Dict[str, Dict[str, Dict[str, List[float]]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    all_dates_set: set[str] = set()

    for row in neocloud_rows or []:
        gpu = str(row.get("series") or "")
        if gpu not in BENCHMARK_FAMILIES:
            continue
        day = str(row.get("date") or "")
        prov = str(row.get("provider") or "").strip().lower()
        kind = str(row.get("kind") or "").strip().lower()
        price = row.get("usdPerGpuHour")
        if len(day) != 10 or not prov or not isinstance(price, (int, float)) or price <= 0:
            continue
        all_dates_set.add(day)
        if kind in RENTAL_KINDS:
            od_raw[gpu][day][prov].append(float(price))
        elif kind == "spot":
            spot_raw[gpu][day][prov].append(float(price))

    all_dates = sorted(all_dates_set)
    if not all_dates:
        return {"asOf": None, "marketModes": ["on-demand", "spot"], "cards": {}, "cardOrder": list(BENCHMARK_FAMILIES)}
    as_of = all_dates[-1]
    last90 = all_dates[-90:]
    last90_set = set(last90)
    n90 = len(last90)

    # Latest H100 1Y contract midpoint for dual payback readout
    h100_1y_mid: Optional[float] = None
    h100_1y_date: Optional[str] = None
    for row in sorted((contract_rows or []), key=lambda r: str(r.get("date") or "")):
        if row.get("series") == "H100-1y" and isinstance(row.get("lowValue"), (int, float)) and isinstance(row.get("highValue"), (int, float)):
            h100_1y_mid = round((float(row["lowValue"]) + float(row["highValue"])) / 2.0, 3)
            h100_1y_date = str(row.get("date") or "")

    cards: Dict[str, Any] = {}
    for gpu in BENCHMARK_FAMILIES:
        gpu_od = {
            d: {p: round(float(median(vs)), 4) for p, vs in pmap.items()}
            for d, pmap in od_raw[gpu].items()
        }
        gpu_spot = {
            d: {p: round(float(median(vs)), 4) for p, vs in pmap.items()}
            for d, pmap in spot_raw[gpu].items()
        }
        gpu_dates = sorted(gpu_od.keys())
        if not gpu_dates:
            continue

        # Trailing 90-valid-day eligibility (>=85%) for Tier-1 and clean Tier-2
        cov_t1: Dict[str, int] = defaultdict(int)
        cov_t2: Dict[str, int] = defaultdict(int)
        for d in last90:
            pmap = gpu_od.get(d) or {}
            for p in pmap:
                if p in TIER1_PROVIDERS:
                    cov_t1[p] += 1
                elif p in TIER2_PROVIDERS:
                    cov_t2[p] += 1
        t1_eligible = sorted(p for p, c in cov_t1.items() if n90 > 0 and (c / n90) >= 0.85)
        t2_eligible = sorted(p for p, c in cov_t2.items() if n90 > 0 and (c / n90) >= 0.85)

        # Build daily series with <=2 valid-day LOCF for Tier-1; backup Tier-2 ONLY if T1 n < 4
        od_series: List[Dict[str, Any]] = []
        hs_series: List[Dict[str, Any]] = []
        spot_matched_series: List[Dict[str, Any]] = []
        last_seen_od: Dict[str, Tuple[int, str, float]] = {}  # prov -> (day_idx, day_str, price)

        for idx, d in enumerate(gpu_dates):
            pmap = gpu_od[d]
            for p, val in pmap.items():
                last_seen_od[p] = (idx, d, val)

            # Tier-1 eligible offers with <=2 valid-day LOCF
            t1_offers: Dict[str, Dict[str, Any]] = {}
            for p in t1_eligible:
                if p in pmap:
                    t1_offers[p] = {"provider": p, "display": PROVIDER_DISPLAY_MAP.get(p, p), "tier": "tier1", "value": pmap[p], "locf": False, "locfValidDays": 0, "asOf": d, "tags": PROVIDER_TAGS.get(p, [])}
                elif p in last_seen_od and (idx - last_seen_od[p][0]) <= 2:
                    age = idx - last_seen_od[p][0]
                    t1_offers[p] = {"provider": p, "display": PROVIDER_DISPLAY_MAP.get(p, p), "tier": "tier1", "value": last_seen_od[p][2], "locf": True, "locfValidDays": age, "asOf": last_seen_od[p][1], "tags": PROVIDER_TAGS.get(p, [])}

            used_backup = False
            active_offers = dict(t1_offers)
            if len(t1_offers) < 4:
                # Trigger clean Tier-2 backup ONLY when Tier-1 n < 4
                for p in t2_eligible:
                    if p in pmap:
                        active_offers[p] = {"provider": p, "display": PROVIDER_DISPLAY_MAP.get(p, p), "tier": "tier2", "value": pmap[p], "locf": False, "locfValidDays": 0, "asOf": d, "tags": PROVIDER_TAGS.get(p, [])}
                    elif p in last_seen_od and (idx - last_seen_od[p][0]) <= 2:
                        age = idx - last_seen_od[p][0]
                        active_offers[p] = {"provider": p, "display": PROVIDER_DISPLAY_MAP.get(p, p), "tier": "tier2", "value": last_seen_od[p][2], "locf": True, "locfValidDays": age, "asOf": last_seen_od[p][1], "tags": PROVIDER_TAGS.get(p, [])}
                used_backup = len(active_offers) > len(t1_offers)

            vals = sorted(o["value"] for o in active_offers.values())
            if vals:
                if len(vals) >= 4:
                    qs = statistics.quantiles(vals, n=4)
                    p25, p75 = round(qs[0], 4), round(qs[2], 4)
                else:
                    p25, p75 = None, None
                od_series.append({
                    "date": d,
                    "value": round(float(median(vals)), 4),
                    "p25": p25,
                    "p75": p75,
                    "low": round(min(vals), 4),
                    "high": round(max(vals), 4),
                    "providerCount": len(vals),
                    "tier1Count": len(t1_offers),
                    "locfCount": sum(1 for o in active_offers.values() if o["locf"]),
                    "usedTier2Backup": used_backup,
                })

            # Hyperscaler Anchor (separate!)
            hs_vals = sorted(pmap[p] for p in HYPERSCALER_PROVIDERS if p in pmap)
            if hs_vals:
                hs_series.append({
                    "date": d,
                    "value": round(float(median(hs_vals)), 4),
                    "providerCount": len(hs_vals),
                    "providers": {p: pmap[p] for p in sorted(HYPERSCALER_PROVIDERS) if p in pmap},
                })

            # Same-provider matched Ex-Hyperscaler Spot discount
            smap = gpu_spot.get(d) or {}
            ratios: List[float] = []
            matched_pairs: List[Dict[str, Any]] = []
            for p, sp_val in sorted(smap.items()):
                if p in HYPERSCALER_PROVIDERS:
                    continue
                od_val = pmap.get(p)
                if od_val and od_val > 0:
                    disc = (sp_val / od_val - 1.0) * 100.0
                    ratios.append(disc)
                    matched_pairs.append({"provider": p, "spot": sp_val, "onDemand": od_val, "discountPct": round(disc, 1)})
            spot_ex_vals = sorted(v for p, v in smap.items() if p not in HYPERSCALER_PROVIDERS)
            if spot_ex_vals or ratios:
                spot_matched_series.append({
                    "date": d,
                    "spotMedian": round(float(median(spot_ex_vals)), 4) if spot_ex_vals else None,
                    "spotProviderCount": len(spot_ex_vals),
                    "matchedCount": len(ratios),
                    "rawDiscountPct": round(float(median(ratios)), 2) if len(ratios) >= 3 else None,
                    "insufficientSample": len(ratios) < 3,
                    "pairs": matched_pairs,
                })

        # 7D rolling median on Spot Discount % (calendar [d-6, d] over valid n>=3 days)
        valid_disc_pts = [
            (parse_iso_day(r["date"]), float(r["rawDiscountPct"]))
            for r in spot_matched_series
            if r["rawDiscountPct"] is not None and parse_iso_day(r["date"]) is not None
        ]
        # Compute 7D rolling median cleanly (can be negative, so handle signed values)
        disc_7d_map: Dict[str, float] = {}
        for i, (day_i, _v) in enumerate(valid_disc_pts):
            cutoff = day_i - timedelta(days=6)
            win = [v for dd, v in valid_disc_pts if cutoff <= dd <= day_i]
            if win:
                disc_7d_map[day_i.isoformat()] = round(float(median(win)), 2)
        for r in spot_matched_series:
            r["discount7dMedianPct"] = disc_7d_map.get(r["date"])

        latest_od = od_series[-1] if od_series else None
        latest_hs = hs_series[-1] if hs_series else None
        latest_spot = spot_matched_series[-1] if spot_matched_series else None
        latest_day = latest_od["date"] if latest_od else gpu_dates[-1]

        # Build detailed latest offers list (Tier-1, Tier-2, Hyperscaler, Marketplace separately tagged)
        latest_pmap = gpu_od.get(latest_day) or {}
        latest_idx = len(gpu_dates) - 1
        latest_t1_list: List[Dict[str, Any]] = []
        for p in t1_eligible:
            if p in latest_pmap:
                latest_t1_list.append({"provider": p, "display": PROVIDER_DISPLAY_MAP.get(p, p), "tier": "tier1", "value": latest_pmap[p], "locf": False, "locfValidDays": 0, "asOf": latest_day, "tags": PROVIDER_TAGS.get(p, [])})
            elif p in last_seen_od and (latest_idx - last_seen_od[p][0]) <= 2:
                latest_t1_list.append({"provider": p, "display": PROVIDER_DISPLAY_MAP.get(p, p), "tier": "tier1", "value": last_seen_od[p][2], "locf": True, "locfValidDays": latest_idx - last_seen_od[p][0], "asOf": last_seen_od[p][1], "tags": PROVIDER_TAGS.get(p, [])})
        latest_t1_list.sort(key=lambda x: x["value"])

        latest_t2_list: List[Dict[str, Any]] = []
        for p in sorted(TIER2_PROVIDERS):
            if p in latest_pmap:
                latest_t2_list.append({"provider": p, "display": PROVIDER_DISPLAY_MAP.get(p, p), "tier": "tier2", "value": latest_pmap[p], "locf": False, "asOf": latest_day, "tags": PROVIDER_TAGS.get(p, [])})
        latest_t2_list.sort(key=lambda x: x["value"])

        latest_mkt_list: List[Dict[str, Any]] = []
        for p in sorted(MARKETPLACE_PROVIDERS):
            if p in latest_pmap:
                latest_mkt_list.append({"provider": p, "display": PROVIDER_DISPLAY_MAP.get(p, p), "tier": "marketplace", "value": latest_pmap[p], "asOf": latest_day, "tags": ["Marketplace"]})
        latest_mkt_list.sort(key=lambda x: x["value"])

        # Repricing breadth (30D / 90D) — exclude 0-change sticky stickers (e.g., CoreWeave) from active repricing denominator
        def _repricing_breadth(window_days: int) -> Dict[str, Any]:
            cur_d = parse_iso_day(latest_day)
            if cur_d is None:
                return {"windowDays": window_days, "up": 0, "down": 0, "activeDenominator": 0, "stickyExcluded": []}
            target_d = cur_d - timedelta(days=window_days)
            up_p, down_p, flat_p, sticky_p = [], [], [], []
            for o in latest_t1_list:
                p = o["provider"]
                # Check if provider had 0 changes across entire 90d window (sticky sticker)
                vals_90 = {gpu_od[d][p] for d in last90 if p in (gpu_od.get(d) or {})}
                is_sticky = (len(vals_90) <= 1) or ("合约粘性" in PROVIDER_TAGS.get(p, []))
                if is_sticky:
                    sticky_p.append(p)
                    continue
                # Find earliest price near target_d (within +/-10d)
                base_val = None
                for d_s in gpu_dates:
                    dd = parse_iso_day(d_s)
                    if dd is not None and abs((dd - target_d).days) <= 10 and p in gpu_od[d_s]:
                        base_val = gpu_od[d_s][p]
                        break
                if base_val and base_val > 0:
                    chg = (o["value"] / base_val - 1.0) * 100.0
                    if chg >= 1.0:
                        up_p.append(p)
                    elif chg <= -1.0:
                        down_p.append(p)
                    else:
                        flat_p.append(p)
            denom = len(up_p) + len(down_p) + len(flat_p)
            return {
                "windowDays": window_days,
                "up": len(up_p),
                "down": len(down_p),
                "flat": len(flat_p),
                "upProviders": up_p,
                "downProviders": down_p,
                "activeDenominator": denom,
                "stickyExcluded": sorted(sticky_p),
            }

        # Window changes (7D / 30D / 90D) on primary Tier-1 series (closest-day selection)
        def _win_chg(series_pts: List[Dict[str, Any]], days: int) -> Optional[float]:
            if len(series_pts) < 2:
                return None
            end_d = parse_iso_day(series_pts[-1]["date"])
            end_v = series_pts[-1]["value"]
            if not end_d or not end_v:
                return None
            tol = 3 if days <= 7 else 10
            lo = end_d - timedelta(days=days + tol)
            hi = end_d - timedelta(days=max(1, days - tol))
            cands: List[Tuple[int, float]] = []
            for pt in series_pts[:-1]:
                dd = parse_iso_day(pt["date"])
                if dd and lo <= dd <= hi and pt["value"] > 0:
                    cands.append((abs((end_d - dd).days - days), float(pt["value"])))
            if not cands:
                return None
            _, base_v = min(cands, key=lambda x: x[0])
            return round((end_v / base_v - 1.0) * 100.0, 2)

        hs_discount = (
            round((latest_od["value"] / latest_hs["value"] - 1.0) * 100.0, 1)
            if (latest_od and latest_hs and latest_hs["value"] > 0)
            else None
        )

        # Full-Loaded Cluster Payback (exclude A100)
        payback = None
        if gpu in CLUSTER_PAYBACK_SPEC and latest_od:
            spec = CLUSTER_PAYBACK_SPEC[gpu]
            by_util = {
                f"u{int(u * 100)}": _cluster_payback_months(gpu, latest_od["value"], u)
                for u in PAYBACK_UTILS
            }
            payback = {
                "capexUsd": spec["capexUsd"],
                "fixedOpexUsdHr": spec["fixedOpexUsdHr"],
                "redlineMonths": PAYBACK_REDLINE_MONTHS,
                "rateUsdHr": latest_od["value"],
                "monthsByUtil": by_util,
                "odAt70Months": by_util["u70"],
                "exceedsRedlineAt70": bool(by_util["u70"] is not None and by_util["u70"] > PAYBACK_REDLINE_MONTHS),
            }
            if gpu == "H100" and h100_1y_mid is not None:
                c1y_85 = _cluster_payback_months("H100", h100_1y_mid, 0.85)
                payback["dualReadout"] = {
                    "odRateUsdHr": latest_od["value"],
                    "odUtilPct": 70,
                    "odPaybackMonths": by_util["u70"],
                    "contract1yRateUsdHr": h100_1y_mid,
                    "contract1yDate": h100_1y_date,
                    "contract1yUtilPct": 85,
                    "contract1yPaybackMonths": c1y_85,
                    "note": "H100 双口径回本：Tier-1 OD @ 70% vs SemiAnalysis 1Y 合约 @ 85%",
                }

        cards[gpu] = {
            "gpu": gpu,
            "asOf": latest_day,
            "primaryLabel": "Tier-1 纯正 Neocloud 中位" + ("（触发 Tier-2 兜底）" if (latest_od and latest_od["usedTier2Backup"]) else ""),
            "usedTier2Backup": bool(latest_od and latest_od["usedTier2Backup"]),
            "median": latest_od["value"] if latest_od else None,
            "p25": latest_od["p25"] if latest_od else None,
            "p75": latest_od["p75"] if latest_od else None,
            "low": latest_od["low"] if latest_od else None,
            "high": latest_od["high"] if latest_od else None,
            "providerCount": latest_od["providerCount"] if latest_od else 0,
            "tier1Count": latest_od["tier1Count"] if latest_od else 0,
            "locfCount": latest_od["locfCount"] if latest_od else 0,
            "tier1EligibleProviders": t1_eligible,
            "change7dPct": _win_chg(od_series, 7),
            "change30dPct": _win_chg(od_series, 30),
            "change90dPct": _win_chg(od_series, 90),
            "hyperscalerAnchor": {
                "median": latest_hs["value"] if latest_hs else None,
                "providerCount": latest_hs["providerCount"] if latest_hs else 0,
                "providers": latest_hs["providers"] if latest_hs else {},
                "neocloudDiscountVsHyperscalerPct": hs_discount,
            },
            "spot": {
                "asOf": latest_spot["date"] if latest_spot else None,
                "median": latest_spot["spotMedian"] if latest_spot else None,
                "spotProviderCount": latest_spot["spotProviderCount"] if latest_spot else 0,
                "matchedProviderCount": latest_spot["matchedCount"] if latest_spot else 0,
                "rawDiscountPct": latest_spot["rawDiscountPct"] if latest_spot else None,
                "discount7dMedianPct": latest_spot["discount7dMedianPct"] if latest_spot else None,
                "insufficientSample": bool(latest_spot["insufficientSample"]) if latest_spot else True,
                "minMatchedGate": 3,
                "matchedPairs": latest_spot["pairs"] if latest_spot else [],
                "series": [
                    {
                        "date": r["date"],
                        "spotMedian": r["spotMedian"],
                        "rawDiscountPct": r["rawDiscountPct"],
                        "discount7dMedianPct": r["discount7dMedianPct"],
                        "matchedCount": r["matchedCount"],
                        "insufficientSample": r["insufficientSample"],
                    }
                    for r in spot_matched_series
                ],
            },
            "payback": payback,
            "repricingBreadth30d": _repricing_breadth(30),
            "repricingBreadth90d": _repricing_breadth(90),
            "offers": {
                "tier1": latest_t1_list,
                "tier2": latest_t2_list,
                "marketplace": latest_mkt_list,
            },
            "series": od_series,
        }

    return {
        "asOf": as_of,
        "marketModes": ["on-demand", "spot"],
        "cardOrder": list(BENCHMARK_FAMILIES),
        "paybackRedlineMonths": PAYBACK_REDLINE_MONTHS,
        "taxonomy": {
            "tier1": sorted(TIER1_PROVIDERS),
            "tier2": sorted(TIER2_PROVIDERS),
            "hyperscalers": sorted(HYPERSCALER_PROVIDERS),
            "marketplace": sorted(MARKETPLACE_PROVIDERS),
            "providerTags": PROVIDER_TAGS,
        },
        "cards": cards,
    }


def neocloud_b2_basis_and_term_structure(
    neocloud_rows: Sequence[Dict[str, Any]],
    reference_raw: Dict[str, Any],
    b1_desk: Dict[str, Any],
) -> Dict[str, Any]:
    """Build Line B2 Cross-Layer Basis (Tier-1 Fixed Panel + <=3 valid-day LOCF vs Ornn OCPI vs SemiAnalysis)
    and Tab 2 H100 1Y Contract Term Structure (window-exempt).
    """
    # Step 1: Build per-(gpu, date, provider) OD/secure medians for Tier-1 ONLY (ex-hyperscaler)
    od_t1: Dict[str, Dict[str, Dict[str, List[float]]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for row in neocloud_rows or []:
        gpu = str(row.get("series") or "")
        prov = str(row.get("provider") or "").strip().lower()
        kind = str(row.get("kind") or "").strip().lower()
        day = str(row.get("date") or "")
        price = row.get("usdPerGpuHour")
        if gpu not in FRONTIER_FAMILIES or prov not in TIER1_PROVIDERS or kind not in RENTAL_KINDS:
            continue
        if len(day) != 10 or not isinstance(price, (int, float)) or price <= 0:
            continue
        od_t1[gpu][day][prov].append(float(price))

    datasets_ref = reference_raw.get("datasets") or {}
    ornn_by_gpu: Dict[str, Dict[str, float]] = defaultdict(dict)
    for row in datasets_ref.get("ornnOcpi") or []:
        fam = str(row.get("series") or "").split()[0]
        if fam in FRONTIER_FAMILIES and isinstance(row.get("indexValue"), (int, float)) and row.get("date"):
            ornn_by_gpu[fam][str(row["date"])] = round(float(row["indexValue"]), 4)

    semi_by_gpu: Dict[str, Dict[str, float]] = defaultdict(dict)
    for row in datasets_ref.get("semiComposite") or []:
        fam = str(row.get("series") or "").split()[0]
        if fam in FRONTIER_FAMILIES and isinstance(row.get("indexValue"), (int, float)) and row.get("date"):
            semi_by_gpu[fam][str(row["date"])] = round(float(row["indexValue"]), 4)

    by_gpu: Dict[str, Any] = {}
    for gpu in FRONTIER_FAMILIES:
        per_day = {d: {p: round(float(median(vs)), 4) for p, vs in pmap.items()} for d, pmap in od_t1[gpu].items()}
        dates_all = sorted(per_day.keys())
        if len(dates_all) < 10:
            continue

        # Select trailing 90d >=85% eligible Tier-1 members (min n>=4)
        last90 = dates_all[-90:]
        cov = defaultdict(int)
        for d in last90:
            for p in per_day[d]:
                cov[p] += 1
        members = sorted(p for p, c in cov.items() if c / len(last90) >= 0.85)
        if len(members) < 4:
            # Fallback to >=70% coverage over trailing 90d
            members = sorted(p for p, c in cov.items() if c / len(last90) >= 0.70)

        # Build Tier-1 Fixed Panel with <=3 valid-day LOCF, >=70% live quorum, min n>=4, chain-link rebase
        panel_pts: List[Dict[str, Any]] = []
        last_obs: Dict[str, Tuple[int, float]] = {}
        prev_active_members: Optional[frozenset[str]] = None
        prev_index: Optional[float] = None
        prev_prices: Dict[str, float] = {}
        rebase_events: List[Dict[str, Any]] = []

        for idx, d in enumerate(dates_all):
            pmap = per_day[d]
            for p in members:
                if p in pmap:
                    last_obs[p] = (idx, pmap[p])

            live_cnt = sum(1 for p in members if p in pmap)
            live_ratio = live_cnt / len(members) if members else 0.0
            active: Dict[str, float] = {}
            locf_cnt = 0
            for p in members:
                if p in pmap:
                    active[p] = pmap[p]
                elif p in last_obs and (idx - last_obs[p][0]) <= 3:
                    active[p] = last_obs[p][1]
                    locf_cnt += 1

            # Require >=70% live quorum OR allow trailing edge with >=55% live + min n>=4
            if len(active) < 4 or live_ratio < 0.70:
                continue

            cur_set = frozenset(active.keys())
            cur_med = float(median(active.values()))
            cur_mean = sum(active.values()) / len(active)

            if prev_index is None:
                idx_val = 100.0
            elif cur_set == prev_active_members:
                prev_mean = sum(prev_prices[p] for p in cur_set) / len(cur_set)
                idx_val = prev_index * (cur_mean / prev_mean) if prev_mean > 0 else prev_index
            else:
                # Chain-link rebase across overlap members (when a member absent >3d drops or returns)
                overlap = cur_set & (prev_active_members or frozenset())
                if len(overlap) >= 3:
                    ov_prev = sum(prev_prices[p] for p in overlap) / len(overlap)
                    ov_cur = sum(active[p] for p in overlap) / len(overlap)
                    idx_val = prev_index * (ov_cur / ov_prev) if ov_prev > 0 else prev_index
                else:
                    idx_val = prev_index
                rebase_events.append({
                    "date": d,
                    "added": sorted(cur_set - (prev_active_members or frozenset())),
                    "dropped": sorted((prev_active_members or frozenset()) - cur_set),
                })

            prev_active_members = cur_set
            prev_index = idx_val
            prev_prices = dict(active)

            panel_pts.append({
                "date": d,
                "panelUsdHr": round(cur_med, 4),
                "panelMeanUsdHr": round(cur_mean, 4),
                "chainIndex": round(idx_val, 2),
                "memberCount": len(active),
                "liveCount": live_cnt,
                "locfCount": locf_cnt,
            })

        panel_by_d = {p["date"]: p for p in panel_pts}
        ornn_map = ornn_by_gpu.get(gpu) or {}
        semi_map = semi_by_gpu.get(gpu) or {}

        # Common start across available layers (panel + ornn + semi if present)
        starts = []
        if panel_by_d:
            starts.append(min(panel_by_d))
        if ornn_map:
            starts.append(min(ornn_map))
        if semi_map:
            starts.append(min(semi_map))
        common_start = max(starts) if starts else None

        # Base values at/after common_start
        def _first_at_or_after(dmap: Dict[str, float], start: Optional[str]) -> Optional[float]:
            if not start or not dmap:
                return None
            for d in sorted(dmap):
                if d >= start and dmap[d] > 0:
                    return dmap[d]
            return None

        p_base = _first_at_or_after({d: p["chainIndex"] for d, p in panel_by_d.items()}, common_start)
        o_base = _first_at_or_after(ornn_map, common_start)
        s_base = _first_at_or_after(semi_map, common_start)

        union_dates = sorted(
            d for d in (set(panel_by_d) | set(ornn_map) | set(semi_map))
            if not common_start or d >= common_start
        )
        aligned_series: List[Dict[str, Any]] = []
        shadow_series: List[Dict[str, Any]] = []
        for d in union_dates:
            p_node = panel_by_d.get(d)
            o_val = ornn_map.get(d)
            s_val = semi_map.get(d)
            p_usd = p_node["panelUsdHr"] if p_node else None
            p_idx = round(100.0 * p_node["chainIndex"] / p_base, 2) if (p_node and p_base) else None
            o_idx = round(100.0 * o_val / o_base, 2) if (o_val is not None and o_base) else None
            s_idx = round(100.0 * s_val / s_base, 2) if (s_val is not None and s_base) else None
            shadow_pct = (
                round((o_val / p_usd - 1.0) * 100.0, 2)
                if (o_val is not None and p_usd is not None and p_usd > 0)
                else None
            )
            aligned_series.append({
                "date": d,
                "tier1UsdHr": p_usd,
                "ornnUsdHr": o_val,
                "semiUsdHr": s_val,
                "tier1Base100": p_idx,
                "ornnBase100": o_idx,
                "semiBase100": s_idx,
                "shadowBasisPct": shadow_pct,
                "locfCount": p_node["locfCount"] if p_node else None,
            })
            if shadow_pct is not None:
                shadow_series.append({"date": d, "value": shadow_pct})

        latest_aligned = aligned_series[-1] if aligned_series else {}
        latest_shadow = shadow_series[-1] if shadow_series else None
        # Compute 30D / 90D change on Tier-1 panel & Ornn via closest-day selection
        def _chg_closest(
            pts: List[Tuple[str, float]],
            target_days: int,
            tol_days: int,
            ndigits: int,
        ) -> Optional[float]:
            if len(pts) < 2:
                return None
            ed = parse_iso_day(pts[-1][0])
            ev = pts[-1][1]
            if not ed or not ev:
                return None
            lo = ed - timedelta(days=target_days + tol_days)
            hi = ed - timedelta(days=max(1, target_days - tol_days))
            cands: List[Tuple[int, float]] = []
            for ds, v in pts[:-1]:
                dd = parse_iso_day(ds)
                if dd and lo <= dd <= hi and v > 0:
                    cands.append((abs((ed - dd).days - target_days), float(v)))
            if not cands:
                return None
            _, base_v = min(cands, key=lambda x: x[0])
            return round((ev / base_v - 1.0) * 100.0, ndigits)

        def _chg30(pts: List[Tuple[str, float]]) -> Optional[float]:
            return _chg_closest(pts, 30, 10, 2)

        def _chg90(pts: List[Tuple[str, float]]) -> Optional[float]:
            return _chg_closest(pts, 90, 10, 1)

        t1_90 = _chg90([(p["date"], p["chainIndex"]) for p in panel_pts])
        ornn_30 = _chg30(sorted(ornn_map.items()))
        ornn_90 = _chg90(sorted(ornn_map.items()))
        semi_90 = _chg90(sorted(semi_map.items()))
        # Unified opposite-direction divergence detector (matches thesis_engine.py):
        # Flag divergence ONLY when listed/composite and realized layers move in opposite directions
        # (one >= +10% while the other <= -3%, or vice versa).
        divergent = bool(
            t1_90 is not None and ornn_90 is not None
            and ((t1_90 >= 10.0 and ornn_90 <= -3.0) or (t1_90 <= -10.0 and ornn_90 >= 3.0))
        )

        by_gpu[gpu] = {
            "gpu": gpu,
            "commonStart": common_start,
            "members": members,
            "memberDisplayNames": [PROVIDER_DISPLAY_MAP.get(m, m) for m in members],
            "hasSemiComposite": bool(semi_map),
            "rebaseEvents": rebase_events[-10:],
            "latestTier1UsdHr": next((r["tier1UsdHr"] for r in reversed(aligned_series) if r["tier1UsdHr"] is not None), None),
            "latestOrnnUsdHr": next((r["ornnUsdHr"] for r in reversed(aligned_series) if r["ornnUsdHr"] is not None), None),
            "latestSemiUsdHr": next((r["semiUsdHr"] for r in reversed(aligned_series) if r["semiUsdHr"] is not None), None),
            "latestShadowBasisPct": latest_shadow["value"] if latest_shadow else None,
            "latestShadowDate": latest_shadow["date"] if latest_shadow else None,
            "tier1Change90dPct": t1_90,
            "ornnChange30dPct": ornn_30,
            "ornnChange90dPct": ornn_90,
            "semiChange90dPct": semi_90,
            "crossLayerDivergent": divergent,
            "series": aligned_series,
        }

    # Tab 2: H100 1Y Contract Term Structure (2023–2026 window-exempt) + Live Tier-1 OD overlay
    contract_band: List[Dict[str, Any]] = []
    for row in sorted((datasets_ref.get("semiContract1y") or []), key=lambda r: str(r.get("date") or "")):
        if row.get("series") == "H100-1y" and isinstance(row.get("lowValue"), (int, float)) and isinstance(row.get("highValue"), (int, float)):
            lo, hi = round(float(row["lowValue"]), 3), round(float(row["highValue"]), 3)
            contract_band.append({
                "date": str(row["date"]),
                "label": row.get("label"),
                "low": lo,
                "high": hi,
                "mid": round((lo + hi) / 2.0, 3),
            })

    h100_card = (b1_desk.get("cards") or {}).get("H100") or {}
    h100_t1_od = h100_card.get("median")
    latest_1y = contract_band[-1] if contract_band else None
    od_to_1y_ratio = (
        round(float(h100_t1_od) / float(latest_1y["mid"]), 3)
        if (isinstance(h100_t1_od, (int, float)) and latest_1y and latest_1y["mid"] > 0)
        else None
    )
    curve_regime = (
        "Backwardation (现货溢价/短期偏紧)"
        if (od_to_1y_ratio is not None and od_to_1y_ratio > 1.03)
        else ("Contango (合约溢价/现货折价)" if (od_to_1y_ratio is not None and od_to_1y_ratio < 0.97) else "Flat (现期贴近)")
    )

    result: Dict[str, Any] = {
        "families": list(FRONTIER_FAMILIES),
        "byGpu": by_gpu,
        "termStructure": {
            "windowExempt": True,
            "contractBand": contract_band,
            "latestContract1y": latest_1y,
            "liveTier1H100OdUsdHr": h100_t1_od,
            "liveTier1H100Date": h100_card.get("asOf"),
            "liveTier1Overlay": [
                {"date": p["date"], "value": p["value"]}
                for p in (h100_card.get("series") or [])
            ],
            "odTo1yRatio": od_to_1y_ratio,
            "curveRegime": curve_regime,
            "isBackwardation": bool(od_to_1y_ratio is not None and od_to_1y_ratio > 1.0),
        },
    }
    from engine.v5_capital_cycle import build_gpu_term_structure_check

    result["termStructureCheck"] = build_gpu_term_structure_check(
        result,
        neocloud_rows=neocloud_rows,
        b1_desk=b1_desk,
    )
    return result


def line_b3_availability_and_orderbook(
    avail_multi_raw: Dict[str, Any],
    gpu_stock_raw: Dict[str, Any],
    orderbook_raw: Dict[str, Any],
) -> Dict[str, Any]:
    """Build Line B3:
    1) Orthogonal 2-pillar availability (Shadeform + United Compute + RunPod badge) — NO GrabGPU blending!
    2) Separate Tab: GrabGPU Listed-to-In-Stock Gap % strictly from 2026-11-20 onward (never stitched onto GPU Finder!).
    3) Orderbook Tab: GPUPerHour gated at offerCount >= 15 (surfaces truncated badge; filters noisy <15 Vast rows).
    """
    latest_multi = avail_multi_raw.get("latest") or {}
    consensus = latest_multi.get("consensus") or {}
    sf = latest_multi.get("shadeform") or {}
    uc = latest_multi.get("unitedCompute") or {}
    rp = latest_multi.get("runpod") or {}

    # Compute 7D availability change (pp) from daily history snapshots
    hist_list = sorted(
        [h for h in (avail_multi_raw.get("history") or []) if isinstance(h, dict) and h.get("date")],
        key=lambda x: str(x.get("date") or ""),
    )
    prior_7d_cons: Dict[str, Any] = {}
    prior_7d_date: Optional[str] = None
    if len(hist_list) >= 2:
        as_of_d = str(avail_multi_raw.get("asOfDate") or hist_list[-1].get("date") or "")
        # Pick snapshot closest to 7 days prior (at least 5 days earlier)
        target_snap = None
        for h in reversed(hist_list[:-1]):
            hd = str(h.get("date") or "")
            try:
                gap_d = (date.fromisoformat(as_of_d) - date.fromisoformat(hd)).days
            except ValueError:
                continue
            if gap_d >= 7:
                target_snap = h
                break
            if gap_d >= 4 and target_snap is None:
                target_snap = h
        if target_snap:
            prior_7d_cons = target_snap.get("consensus") or {}
            prior_7d_date = str(target_snap.get("date") or "")

    avail_cards: List[Dict[str, Any]] = []
    for gpu in BENCHMARK_FAMILIES:
        c = consensus.get(gpu) or {}
        s = sf.get(gpu) or {}
        u = uc.get(gpu) or {}
        r = rp.get(gpu) or {}
        cur_pct = c.get("consensusAvailPct") if c.get("consensusAvailPct") is not None else c.get("availabilityPct")
        prev_c = prior_7d_cons.get(gpu) or {}
        prev_pct = prev_c.get("consensusAvailPct") if prev_c.get("consensusAvailPct") is not None else prev_c.get("availabilityPct")
        delta_7d_pp = (
            round(float(cur_pct) - float(prev_pct), 1)
            if isinstance(cur_pct, (int, float)) and isinstance(prev_pct, (int, float))
            else None
        )
        avail_cards.append({
            "gpu": gpu,
            "consensusPct": cur_pct,
            "delta7dPp": delta_7d_pp,
            "prior7dDate": prior_7d_date,
            "weights": c.get("effectiveWeights") or c.get("weights"),
            "thinSample": bool(c.get("thinSample") or s.get("thinSample")),
            "thinSampleNote": c.get("thinSampleNote"),
            "shadeform": {
                "availabilityPct": s.get("availPct") if s.get("availPct") is not None else c.get("shadeformAvailPct"),
                "inStock": s.get("availableProviders"),
                "total": s.get("totalProviders"),
                "thinSample": bool(s.get("thinSample")),
            },
            "unitedCompute": {
                "availabilityPct": u.get("availPct") if u.get("availPct") is not None else c.get("unitedComputeAvailPct"),
                "inStockOffers": u.get("offersInStock"),
                "totalOffers": u.get("offersTotal"),
                "inStockProviders": u.get("providersInStock"),
                "totalProviders": u.get("providersTotal"),
                "scope": u.get("scope") or "datacenter",
                "datacenterOnly": (u.get("scope") or "datacenter") == "datacenter",
            },
            "runpodBadge": r.get("stockStatus") or c.get("runpodStockStatus") or r.get("status"),
        })

    # GrabGPU Listed-to-In-Stock Gap % strictly from 2026-11-20 onward (separate tab!)
    grab_cutoff = "2026-11-20"
    gap_series: List[Dict[str, Any]] = []
    latest_gap_by_gpu: Dict[str, Dict[str, Any]] = {}
    for row in sorted((gpu_stock_raw.get("rows") or []), key=lambda r: (str(r.get("date") or ""), str(r.get("gpu") or ""))):
        d = str(row.get("date") or "")
        gpu = str(row.get("gpu") or "")
        gap = row.get("listedAvailableGapPct")
        if d < grab_cutoff or gpu not in BENCHMARK_FAMILIES or not isinstance(gap, (int, float)):
            continue
        item = {
            "date": d,
            "gpu": gpu,
            "series": gpu,
            "listedAvailableGapPct": round(float(gap), 2),
            "value": round(float(gap), 2),
            "lowestListed": row.get("lowestListedUsdHr"),
            "lowestAvailable": row.get("lowestAvailableUsdHr"),
        }
        gap_series.append(item)
        latest_gap_by_gpu[gpu] = item

    # Orderbook Tab: GPUPerHour gated at offerCount >= 15; filter noisy <15 rows (e.g. Vast 1–7)
    ob_rows = orderbook_raw.get("rows") or []
    gated_by_day_gpu: List[Dict[str, Any]] = []
    gated_daily_total: Dict[Tuple[str, str], Dict[str, Any]] = {}
    filtered_low_sample: Dict[str, int] = defaultdict(int)
    latest_ob_by_gpu: Dict[str, Dict[str, Any]] = {}

    for row in sorted(ob_rows, key=lambda r: (str(r.get("date") or ""), str(r.get("source") or ""), str(r.get("series") or ""))):
        d = str(row.get("date") or "")
        src = str(row.get("source") or "").lower()
        gpu = str(row.get("series") or "")
        offers = row.get("offerCount")
        trunc = bool(row.get("truncated"))
        if len(d) != 10 or not isinstance(offers, int):
            continue
        if src != "gpuperhour" or offers < 15:
            filtered_low_sample[src] += 1
            continue
        if gpu in BENCHMARK_FAMILIES:
            rec = {
                "date": d,
                "source": src,
                "gpu": gpu,
                "offerCount": offers,
                "gpuCountTotal": row.get("gpuCountTotal"),
                "truncated": trunc,
            }
            gated_by_day_gpu.append(rec)
            latest_ob_by_gpu[gpu] = rec
            slot = gated_daily_total.setdefault((d, src), {"date": d, "series": src, "value": 0, "truncated": False})
            slot["value"] += offers
            if trunc:
                slot["truncated"] = True

    return {
        "availability": {
            "asOfDate": avail_multi_raw.get("asOfDate"),
            "fetchedAt": avail_multi_raw.get("fetchedAt"),
            "methodology": avail_multi_raw.get("methodology") or {},
            "historyDays": len(avail_multi_raw.get("history") or []),
            "cards": avail_cards,
            "history": avail_multi_raw.get("history") or [],
        },
        "grabGpuGap": {
            "startDate": grab_cutoff,
            "isolatedFromAvailability": True,
            "note": "独立标签页：仅保留 GrabGPU 2026-11-20 起真实观测，不混入两支柱可用率，不拼接旧 GPU Finder。",
            "latestByGpu": latest_gap_by_gpu,
            "series": gap_series,
        },
        "orderbook": {
            "minOfferGate": 15,
            "primarySource": "gpuperhour",
            "filteredLowSampleRowsBySource": dict(sorted(filtered_low_sample.items())),
            "latestByGpu": latest_ob_by_gpu,
            "byGpuSeries": gated_by_day_gpu,
            "dailyTotalSeries": sorted(gated_daily_total.values(), key=lambda r: (r["date"], r["series"])),
        },
    }


def line_b4_b5_hyperscaler(
    capex_raw: Dict[str, Any],
    quarterly_bars: List[Dict[str, Any]],
    guidance_rows: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Build Line B4 (CAPEX, Big-4 ex-ORCL default TTM Cash Flow / D&A, ORCL stress badge)
    and Line B5 (5-company Scorecard + Big-4/Big-5 summary, cadence-tagged unsummed leases,
    Cloud/AI Rev YoY & RPO, server life changes).
    """
    financials = capex_intensity_metrics(capex_raw.get("financials") or [])
    ttm_summary = capex_raw.get("ttmSummary") or {}
    ttm_by_ticker = ttm_summary.get("byCompany") or {}
    big4_ttm = ttm_summary.get("big4ExOracle") or ttm_summary.get("big4ExOrcl") or {}
    big5_ttm = ttm_summary.get("big5") or {}
    leases_by_co = capex_raw.get("leaseExposureByCompany") or {}
    events = capex_raw.get("officialEvents") or []

    # Map company name <-> ticker
    ticker_to_name = {"MSFT": "Microsoft", "AMZN": "Amazon", "GOOGL": "Alphabet", "META": "Meta", "ORCL": "Oracle"}
    name_to_ticker = {v: k for k, v in ticker_to_name.items()}

    # Enrich guidance rows with includesLeases from officialEvents
    leases_flag_by_co: Dict[str, bool] = {}
    for ev in events:
        if ev.get("eventType") == "capex_guidance_revision" and "includesLeases" in ev:
            co = str(ev.get("company") or "")
            if co and co not in leases_flag_by_co:
                leases_flag_by_co[co] = bool(ev["includesLeases"])

    enriched_guidance: List[Dict[str, Any]] = []
    for g in guidance_rows:
        co = str(g.get("company") or "")
        item = dict(g)
        if co in leases_flag_by_co:
            item["includesLeases"] = leases_flag_by_co[co]
        enriched_guidance.append(item)

    # Build quarterly Dollar-Weighted (Σ/Σ) TTM trajectory for Big-4 ex-ORCL and Big-5
    by_ticker_q: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for f in financials:
        tk = str(f.get("ticker") or name_to_ticker.get(str(f.get("company") or ""), ""))
        if tk in ticker_to_name:
            by_ticker_q[tk].append(f)
    for tk in by_ticker_q:
        by_ticker_q[tk].sort(key=lambda r: str(r.get("periodEnd") or ""))

    # Map each company's financials by calendarQuarter (YYYY-Q#)
    fin_by_cq: Dict[str, Dict[str, Dict[str, Any]]] = defaultdict(dict)
    for tk, flist in by_ticker_q.items():
        for f in flist:
            cq = str(f.get("calendarQuarter") or "")
            if not cq:
                cal = calendar_quarter_from_date(parse_iso_day(f.get("periodEnd")))
                cq = cal[3] if cal else ""
            if cq:
                fin_by_cq[tk][cq] = f

    all_cqs = sorted({cq for tk_map in fin_by_cq.values() for cq in tk_map})

    def _agg_ttm_trajectory(tickers: Sequence[str]) -> List[Dict[str, Any]]:
        traj: List[Dict[str, Any]] = []
        for idx in range(3, len(all_cqs)):
            win_cqs = all_cqs[idx - 3: idx + 1]
            cur_cq = win_cqs[-1]
            sum_rev = sum_ocf = sum_capex = sum_flp = sum_da = 0.0
            valid = True
            for tk in tickers:
                for cq in win_cqs:
                    rec = fin_by_cq[tk].get(cq)
                    if not rec or not isinstance(rec.get("capexUsdB"), (int, float)) or not isinstance(rec.get("ocfUsdB"), (int, float)):
                        valid = False
                        break
                    sum_rev += float(rec.get("revenueUsdB") or 0.0)
                    sum_ocf += float(rec.get("ocfUsdB") or 0.0)
                    sum_capex += float(rec.get("capexUsdB") or 0.0)
                    sum_flp += float(rec.get("finLeasePrincipalUsdB") or 0.0)
                    sum_da += float(rec.get("depreciationUsdB") or 0.0)
                if not valid:
                    break
            if not valid or sum_ocf <= 0 or sum_rev <= 0:
                continue
            econ_fcf = sum_ocf - sum_capex - sum_flp
            traj.append({
                "calendarQuarter": cur_cq,
                "quarter": f"{cur_cq[2:4]}{cur_cq[5:]}",
                "revenueUsdB": round(sum_rev, 2),
                "ocfUsdB": round(sum_ocf, 2),
                "capexUsdB": round(sum_capex, 2),
                "finLeasePrincipalUsdB": round(sum_flp, 2),
                "depreciationUsdB": round(sum_da, 2),
                "econFcfUsdB": round(econ_fcf, 2),
                "capexToOcfPct": round(sum_capex / sum_ocf * 100.0, 2),
                "capexPlusFinLeaseToOcfPct": round((sum_capex + sum_flp) / sum_ocf * 100.0, 2),
                "econFcfMarginPct": round(econ_fcf / sum_rev * 100.0, 2),
                "capexToRevenuePct": round(sum_capex / sum_rev * 100.0, 2),
                "depreciationToRevenuePct": round(sum_da / sum_rev * 100.0, 2),
                "capexToDepreciationRatio": round(sum_capex / sum_da, 2) if sum_da > 0 else None,
            })
        return traj

    big4_traj = _agg_ttm_trajectory(("MSFT", "AMZN", "GOOGL", "META"))
    big5_traj = _agg_ttm_trajectory(("MSFT", "AMZN", "GOOGL", "META", "ORCL"))

    # Add CAPEX/Rev %, D&A/Rev %, and CAPEX/D&A to big4_ttm / big5_ttm
    def _enrich_agg(node: Dict[str, Any]) -> Dict[str, Any]:
        out = dict(node)
        cap = out.get("capexUsdB")
        da = out.get("depreciationUsdB")
        rev = out.get("revenueUsdB")
        if out.get("capexToRevenuePct") is None and isinstance(cap, (int, float)) and isinstance(rev, (int, float)) and rev > 0:
            out["capexToRevenuePct"] = round(cap / rev * 100.0, 2)
        if out.get("depreciationToRevenuePct") is None and isinstance(da, (int, float)) and isinstance(rev, (int, float)) and rev > 0:
            out["depreciationToRevenuePct"] = round(da / rev * 100.0, 2)
        out["capexToDepreciationRatio"] = round(cap / da, 2) if (isinstance(cap, (int, float)) and isinstance(da, (int, float)) and da > 0) else None
        return out

    big4_enriched = _enrich_agg(big4_ttm)
    big5_enriched = _enrich_agg(big5_ttm)
    orcl_ttm = ttm_by_ticker.get("ORCL") or {}
    orcl_stress_badge = {
        "ticker": "ORCL",
        "company": "Oracle",
        "defaultExcluded": True,
        "capexToOcfPct": orcl_ttm.get("capexToOcfPct"),
        "econFcfMarginPct": orcl_ttm.get("econFcfMarginPct"),
        "econFcfUsdB": orcl_ttm.get("econFcfUsdB"),
        "label": (
            f"ORCL 独立警示：TTM CAPEX/OCF {orcl_ttm.get('capexToOcfPct'):.1f}% · Econ FCF {orcl_ttm.get('econFcfMarginPct'):+.1f}%"
            if isinstance(orcl_ttm.get("capexToOcfPct"), (int, float)) and isinstance(orcl_ttm.get("econFcfMarginPct"), (int, float))
            else "ORCL 独立警示"
        ),
    }

    # Build B5 Scorecard rows for all 5 companies
    latest_cloud_ev: Dict[str, Dict[str, Any]] = {}
    latest_rpo_ev: Dict[str, Dict[str, Any]] = {}
    server_life_ev: Dict[str, Dict[str, Any]] = {}
    for ev in events:
        tk = str(ev.get("ticker") or name_to_ticker.get(str(ev.get("company") or ""), ""))
        et = str(ev.get("eventType") or "")
        if et == "cloud_ai_revenue" and tk not in latest_cloud_ev:
            latest_cloud_ev[tk] = ev
        elif et == "rpo" and tk not in latest_rpo_ev:
            latest_rpo_ev[tk] = ev
        elif et in ("depreciation_policy", "server_useful_life") or "life" in str(ev.get("metric") or "").lower() or "useful" in str(ev.get("sourceExcerpt") or "").lower():
            if tk not in server_life_ev:
                server_life_ev[tk] = ev

    def _build_bilingual_cloud_read(
        tk: str,
        c_ev: Optional[Dict[str, Any]],
        r_ev: Optional[Dict[str, Any]],
    ) -> Tuple[str, str]:
        """Dynamically generate ZH/EN cloud & RPO summary from SEC officialEvents (zero hardcoding)."""
        if tk == "META" and not c_ev and not r_ev:
            return (
                "非公有云（AI 广告与生态变现，无云端待履约订单）",
                "Non-public cloud (AI ad monetization; no cloud RPO)",
            )

        cloud_brand = {
            "MSFT": ("Azure", "Azure"),
            "AMZN": ("AWS", "AWS"),
            "GOOGL": ("Google Cloud", "Google Cloud"),
            "ORCL": ("OCI 基础设施", "OCI (IaaS)"),
            "META": ("AI 变现", "AI Monetization"),
        }.get(tk, (tk, tk))

        parts_zh: List[str] = []
        parts_en: List[str] = []

        if c_ev:
            val = c_ev.get("value")
            note = str(c_ev.get("yoyNote") or "").strip()
            # Extract optional annualized run rate or quarterly revenue from yoyNote
            m_ann = re.search(r"\$([\d.]+)\s*B\s*annualized", note, re.IGNORECASE)
            m_qrev = re.search(r"to\s*\$([\d.]+)\s*B", note, re.IGNORECASE)
            m_msft_cloud = re.search(r"Microsoft Cloud\s*\$([\d.]+)\s*B\s*\(([^)]+)\)", note, re.IGNORECASE)
            if isinstance(val, (int, float)):
                v_str = f"{val:.1f}%" if abs(val - round(val)) > 0.05 else f"{val:.0f}%"
                sep_zh = "" if cloud_brand[0][-1] > "\u007f" else " "
                zh_bit = f"{cloud_brand[0]}{sep_zh}同比 +{v_str}"
                en_bit = f"{cloud_brand[1]} +{v_str} YoY"
                if m_msft_cloud:
                    mc_rev, mc_yoy = m_msft_cloud.group(1), m_msft_cloud.group(2)
                    zh_bit += f"；微软云单季 ${mc_rev}B（{mc_yoy.replace('YoY', '同比').replace('CC', '固定汇率')}）"
                    en_bit += f"; Microsoft Cloud ${mc_rev}B ({mc_yoy})"
                elif m_qrev and m_ann and m_qrev.group(1) != m_ann.group(1):
                    zh_bit += f" 至 ${m_qrev.group(1)}B（年化 ${m_ann.group(1)}B）"
                    en_bit += f" to ${m_qrev.group(1)}B (${m_ann.group(1)}B ann.)"
                elif m_ann:
                    zh_bit += f"（年化 ${m_ann.group(1)}B）"
                    en_bit += f" (${m_ann.group(1)}B ann. run rate)"
                elif m_qrev:
                    zh_bit += f" 至 ${m_qrev.group(1)}B"
                    en_bit += f" to ${m_qrev.group(1)}B"
                parts_zh.append(zh_bit)
                parts_en.append(en_bit)
            elif note:
                parts_zh.append(note)
                parts_en.append(note)

        if r_ev:
            r_val = r_ev.get("value")
            r_note = str(r_ev.get("yoyNote") or "").strip()
            if isinstance(r_val, (int, float)):
                r_str = f"${r_val:.1f}B" if abs(r_val - round(r_val)) > 0.05 else f"${r_val:.0f}B"
                m_yoy_pct = re.search(r"([+-][\d.]+%\s*YoY)", r_note, re.IGNORECASE)
                m_yoy_usd = re.search(r"([+-]\$[\d.]+B\s*YoY)", r_note, re.IGNORECASE)
                m_tot_rpo = re.search(r"total RPO\s*\$([\d.]+)\s*B", r_note, re.IGNORECASE)
                if tk == "MSFT":
                    # Explicitly reconcile Commercial RPO vs 10-Q Total RPO
                    sub_zh_bits: List[str] = []
                    sub_en_bits: List[str] = []
                    if m_yoy_pct:
                        sub_zh_bits.append(m_yoy_pct.group(1).replace("YoY", "同比").strip())
                        sub_en_bits.append(m_yoy_pct.group(1).strip())
                    if m_tot_rpo:
                        sub_zh_bits.append(f"10-Q 总 RPO ${m_tot_rpo.group(1)}B")
                        sub_en_bits.append(f"10-Q total RPO ${m_tot_rpo.group(1)}B")
                    s_zh = f"（{' · '.join(sub_zh_bits)}）" if sub_zh_bits else ""
                    s_en = f" ({', '.join(sub_en_bits)})" if sub_en_bits else ""
                    parts_zh.append(f"商业待履约订单 {r_str}{s_zh}")
                    parts_en.append(f"Commercial RPO {r_str}{s_en}")
                elif tk == "GOOGL":
                    tot_match = re.search(r"of\s*\$([\d.]+)\s*B\s*total RPO", r_note, re.IGNORECASE)
                    if tot_match:
                        parts_zh.append(f"云待履约订单 {r_str}（总 RPO ${tot_match.group(1)}B）")
                        parts_en.append(f"Cloud backlog {r_str} (total RPO ${tot_match.group(1)}B)")
                    else:
                        parts_zh.append(f"云待履约订单 {r_str}")
                        parts_en.append(f"Cloud backlog {r_str}")
                else:
                    yoy_tag_zh = ""
                    yoy_tag_en = ""
                    if m_yoy_usd:
                        yoy_tag_zh = f"（同比 {m_yoy_usd.group(1).replace('YoY', '').strip()}）"
                        yoy_tag_en = f" ({m_yoy_usd.group(1).strip()})"
                    elif m_yoy_pct:
                        yoy_tag_zh = f"（同比 {m_yoy_pct.group(1).replace('YoY', '').strip()}）"
                        yoy_tag_en = f" ({m_yoy_pct.group(1).strip()})"
                    parts_zh.append(f"总待履约订单 {r_str}{yoy_tag_zh}")
                    parts_en.append(f"Total RPO {r_str}{yoy_tag_en}")
            elif r_note:
                parts_zh.append(f"待履约订单：{r_note}")
                parts_en.append(f"RPO: {r_note}")

        if not parts_zh:
            return ("—", "—")
        return ("；".join(parts_zh), "; ".join(parts_en))

    scorecard_rows: List[Dict[str, Any]] = []
    for tk in ("MSFT", "AMZN", "GOOGL", "META", "ORCL"):
        co = ticker_to_name[tk]
        flist = by_ticker_q.get(tk) or []
        latest_f = flist[-1] if flist else {}
        # Find 4Q-ago financial row for D&A/Rev YoY bp
        da_yoy_bp = None
        if len(flist) >= 5 and isinstance(latest_f.get("depreciationToRevenuePct"), (int, float)) and isinstance(flist[-5].get("depreciationToRevenuePct"), (int, float)):
            da_yoy_bp = int(round((latest_f["depreciationToRevenuePct"] - flist[-5]["depreciationToRevenuePct"]) * 100.0))

        t_node = ttm_by_ticker.get(tk) or {}
        lease_node = leases_by_co.get(tk) or {}
        c_ev = latest_cloud_ev.get(tk)
        r_ev = latest_rpo_ev.get(tk)
        sl_ev = server_life_ev.get(tk)
        cloud_read_zh, cloud_read_en = _build_bilingual_cloud_read(tk, c_ev, r_ev)

        scorecard_rows.append({
            "ticker": tk,
            "company": co,
            "isBig4": tk != "ORCL",
            "latestQuarter": latest_f.get("calendarQuarter"),
            "latestPeriodEnd": latest_f.get("periodEnd"),
            "latestQuarterCapexUsdB": latest_f.get("capexUsdB"),
            "ttmCapexUsdB": t_node.get("capexUsdB"),
            "ttmCapexToOcfPct": t_node.get("capexToOcfPct"),
            "ttmCapexPlusFlpToOcfPct": t_node.get("capexPlusFinLeaseToOcfPct"),
            "ttmEconFcfUsdB": t_node.get("econFcfUsdB"),
            "ttmEconFcfMarginPct": t_node.get("econFcfMarginPct"),
            "ttmCapexToRevPct": t_node.get("capexToRevenuePct"),
            "latestDaToRevPct": latest_f.get("depreciationToRevenuePct"),
            "daToRevYoyBp": da_yoy_bp,
            "depreciationXbrlTag": latest_f.get("depreciationXbrlTag"),
            "leaseExposure": lease_node,
            "cloudReadZh": cloud_read_zh,
            "cloudReadEn": cloud_read_en,
            "cloudAiNote": c_ev.get("yoyNote") if c_ev else None,
            "cloudAiValue": c_ev.get("value") if c_ev else None,
            "cloudAiUrl": c_ev.get("sourceUrl") if c_ev else None,
            "rpoNote": r_ev.get("yoyNote") if r_ev else None,
            "rpoUsdB": r_ev.get("value") if r_ev else None,
            "rpoUrl": r_ev.get("sourceUrl") if r_ev else None,
            "serverLifeChangeFlag": bool(sl_ev),
            "serverLifeNote": sl_ev.get("yoyNote") if sl_ev else None,
            "serverLifeUrl": sl_ev.get("sourceUrl") if sl_ev else None,
        })

    return {
        "defaultIncludeOrcl": False,
        "quarterly": quarterly_bars,
        "guidance": enriched_guidance,
        "big4ExOrclTtm": big4_enriched,
        "big5Ttm": big5_enriched,
        "big4TtmTrajectory": big4_traj,
        "big5TtmTrajectory": big5_traj,
        "orclStressBadge": orcl_stress_badge,
        "leaseExposureByCompany": leases_by_co,
        "leaseSumForbiddenNote": "各家租赁口径（季频/年频、剔除零售经营租赁与否）不同，严禁跨公司加总。",
        "scorecardRows": scorecard_rows,
        "financials": financials,
        "officialEvents": events,
    }


def evaluate_line_b_stance(
    b1: Dict[str, Any],
    b2: Dict[str, Any],
    b3: Dict[str, Any],
    b4_b5: Dict[str, Any],
) -> Dict[str, Any]:
    """Tier 0 · Line B 5-State Deterministic Stance Engine + 4 KPIs + P1..P4 Pillars.

    Exact 5 states:
    1. ``资本节流·周期降温``
    2. ``巨头硬烧·租金承压``
    3. ``紧缺扩张·良性循环``
    4. ``高烧紧缺·关注ROI``
    5. ``跨层背离·观察期``
    """
    cards = b1.get("cards") or {}
    h100 = cards.get("H100") or {}
    b200 = cards.get("B200") or {}
    b300 = cards.get("B300") or {}

    b2_gpus = b2.get("byGpu") or {}
    b2_h100 = b2_gpus.get("H100") or {}
    b2_b200 = b2_gpus.get("B200") or {}
    divergent_fams = [g for g, node in b2_gpus.items() if node.get("crossLayerDivergent")]

    # Frontier Tier-1 90D pricing median
    t1_90_vals = [
        cards[g].get("change90dPct")
        for g in ("H100", "H200", "B200")
        if isinstance((cards.get(g) or {}).get("change90dPct"), (int, float))
    ]
    t1_90_med = round(float(median(t1_90_vals)), 1) if t1_90_vals else None
    shadow_b200 = b2_b200.get("latestShadowBasisPct")
    shadow_h100 = b2_h100.get("latestShadowBasisPct")

    # Orthogonal B3 availability median across frontier GPUs
    avail_cards = {c["gpu"]: c for c in ((b3.get("availability") or {}).get("cards") or [])}
    frontier_avail = [
        avail_cards[g]["consensusPct"]
        for g in ("H100", "H200", "B200", "B300")
        if g in avail_cards and isinstance(avail_cards[g].get("consensusPct"), (int, float))
    ]
    avail_med = round(float(median(frontier_avail)), 1) if frontier_avail else None

    # Full-loaded payback (H100 & B200 @ 70%)
    h100_pb = (h100.get("payback") or {}).get("odAt70Months")
    b200_pb = (b200.get("payback") or {}).get("odAt70Months")
    b300_pb = (b300.get("payback") or {}).get("odAt70Months")

    # Guidance direction (active FY/CY)
    gdir = latest_guidance_directions(b4_b5.get("guidance") or [])
    g_up = gdir["up"]
    g_down = gdir["down"]

    # Big-4 ex-ORCL Dollar-Weighted TTM Cash Flow
    big4 = b4_b5.get("big4ExOrclTtm") or {}
    cap_ocf = big4.get("capexToOcfPct")
    econ_fcf = big4.get("econFcfMarginPct")
    cap_da = big4.get("capexToDepreciationRatio")
    da_rev = big4.get("depreciationToRevenuePct")

    # Deterministic 5-State Classification
    capex_cooling = len(g_down) >= 2 and len(g_up) == 0
    capex_burning = isinstance(cap_ocf, (int, float)) and cap_ocf >= 85.0
    fcf_tight = isinstance(econ_fcf, (int, float)) and econ_fcf < 5.0
    rents_falling = isinstance(t1_90_med, (int, float)) and t1_90_med <= -5.0
    avail_tight = isinstance(avail_med, (int, float)) and avail_med < 55.0
    has_divergence = len(divergent_fams) >= 1

    if capex_cooling and (rents_falling or not avail_tight):
        state_zh, state_en, state_code, tone = "资本节流·周期降温", "CAPEX Cooling · Cycle Easing", "CAPEX_COOLING", "loosening"
    elif capex_burning and rents_falling:
        state_zh, state_en, state_code, tone = "巨头硬烧·租金承压", "Heavy Burn · Rent Pressure", "BURN_WITH_RENT_PRESSURE", "watch"
    elif has_divergence and not (avail_tight and capex_burning and fcf_tight):
        state_zh, state_en, state_code, tone = "跨层背离·观察期", "Cross-Layer Divergence · Watch", "CROSS_LAYER_DIVERGENCE", "watch"
    elif avail_tight and (capex_burning or fcf_tight):
        state_zh, state_en, state_code, tone = "高烧紧缺·关注ROI", "Overheated Tight · Watch ROI", "OVERHEATED_TIGHT_WATCH_ROI", "intensifying"
    elif avail_tight and not capex_burning and not fcf_tight:
        state_zh, state_en, state_code, tone = "紧缺扩张·良性循环", "Tight Expansion · Virtuous Cycle", "TIGHT_VIRTUOUS_EXPANSION", "intensifying"
    else:
        state_zh, state_en, state_code, tone = "跨层背离·观察期", "Cross-Layer Divergence · Watch", "CROSS_LAYER_DIVERGENCE", "watch"

    avail_tag_zh = "偏紧" if avail_tight else "趋缓"
    div_note = f"（注：{'/'.join(divergent_fams)} 挂牌与实成交方向背离）" if divergent_fams else ""
    summary_txt = (
        f"4主力卡有卡率中位 (H100–B300) 为 {avail_med:.1f}%（{avail_tag_zh}），但四大云厂过去 12 个月资本开支已占经营现金流 {cap_ocf:.1f}%、"
        f"扣租赁后的真实自由现金流率压缩至 {econ_fcf:+.2f}%，且开支指引开始分化（{len(g_up)} 家上调 / {len(g_down)} 家下调）{div_note}。"
        if all(isinstance(v, (int, float)) for v in (avail_med, cap_ocf, econ_fcf))
        else "云租与资本开支核心指标已更新。"
    )

    pillars = [
        {
            "id": "P1",
            "title": "Tier-1 租金 & Shadow Basis",
            "targetAnchor": "section-b1",
            "status": "watch" if has_divergence else ("strong" if (t1_90_med is not None and t1_90_med >= 0) else "weak"),
            "headline": f"B200 ${b200.get('median'):.2f}/h" if isinstance(b200.get("median"), (int, float)) else "—",
            "sub": f"Shadow Basis B200 {shadow_b200:+.1f}% · H100 {shadow_h100:+.1f}%" if isinstance(shadow_b200, (int, float)) and isinstance(shadow_h100, (int, float)) else "",
            "metrics": {
                "h100Median": h100.get("median"),
                "b200Median": b200.get("median"),
                "b300Median": b300.get("median"),
                "frontierTier1Change90dMedianPct": t1_90_med,
                "shadowBasisB200Pct": shadow_b200,
                "shadowBasisH100Pct": shadow_h100,
                "divergentFamilies": divergent_fams,
            },
        },
        {
            "id": "P2",
            "title": "满载回本 & 两支柱稀缺度",
            "targetAnchor": "section-b3",
            "status": "tight" if avail_tight else "healthy",
            "headline": f"可用率 {avail_med:.1f}%" if isinstance(avail_med, (int, float)) else "—",
            "sub": f"回本@70%：H100 {h100_pb:.0f}M · B200 {b200_pb:.0f}M · B300 {b300_pb:.0f}M" if all(isinstance(v, (int, float)) for v in (h100_pb, b200_pb, b300_pb)) else "",
            "metrics": {
                "frontierAvailMedianPct": avail_med,
                "h100Payback70Months": h100_pb,
                "b200Payback70Months": b200_pb,
                "b300Payback70Months": b300_pb,
                "redlineMonths": PAYBACK_REDLINE_MONTHS,
            },
        },
        {
            "id": "P3",
            "title": "Hyperscaler CAPEX 承诺",
            "targetAnchor": "section-b4",
            "status": "strong" if len(g_up) >= 2 and not g_down else ("watch" if (g_up and g_down) else "weak"),
            "headline": f"指引 ↑{len(g_up)} / ↓{len(g_down)}",
            "sub": f"上修 {'/'.join(g_up) or '无'} · 下调 {'/'.join(g_down) or '无'}",
            "metrics": {
                "guidanceUp": g_up,
                "guidanceDown": g_down,
                "big4TtmCapexUsdB": big4.get("capexUsdB"),
            },
        },
        {
            "id": "P4",
            "title": "Big-4 现金流 & D&A 压力",
            "targetAnchor": "section-b4",
            "status": "warning" if (capex_burning and fcf_tight) else ("watch" if capex_burning else "healthy"),
            "headline": f"CAP/OCF {cap_ocf:.1f}%" if isinstance(cap_ocf, (int, float)) else "—",
            "sub": f"Econ FCF {econ_fcf:+.2f}% · D&A/Rev {da_rev:.1f}% · CAP/D&A {cap_da:.2f}x" if all(isinstance(v, (int, float)) for v in (econ_fcf, da_rev, cap_da)) else "",
            "metrics": {
                "big4CapexToOcfPct": cap_ocf,
                "big4EconFcfMarginPct": econ_fcf,
                "big4DaToRevPct": da_rev,
                "big4CapexToDaRatio": cap_da,
                "orclCapexToOcfPct": (b4_b5.get("orclStressBadge") or {}).get("capexToOcfPct"),
            },
        },
    ]

    b300_avail = avail_cards.get("B300", {}).get("consensusPct")
    orcl_cap_ocf = (b4_b5.get("orclStressBadge") or {}).get("capexToOcfPct")
    kpis = [
        {"id": "t1_b200", "label": "头部算力云 B200 / H100 时租", "value": f"${b200.get('median'):.2f} / ${h100.get('median'):.2f}" if isinstance(b200.get("median"), (int, float)) and isinstance(h100.get("median"), (int, float)) else "—", "sub": f"B200 实成交较挂牌 {shadow_b200:+.1f}%" if isinstance(shadow_b200, (int, float)) else ""},
        {"id": "avail_payback", "label": "4主力卡有卡率中位 (H100–B300) · B200 回本", "value": f"{avail_med:.1f}% · {b200_pb:.0f} 个月" if isinstance(avail_med, (int, float)) and isinstance(b200_pb, (int, float)) else "—", "sub": (f"B300 有卡率 {b300_avail:.0f}% · 警戒线 36 个月" if isinstance(b300_avail, (int, float)) else "警戒线 36 个月")},
        {"id": "big4_cap_ocf", "label": "四大云厂资本开支 ÷ 经营现金流", "value": f"{cap_ocf:.1f}%" if isinstance(cap_ocf, (int, float)) else "—", "sub": f"过去12月开支 ${big4.get('capexUsdB', 0):.0f}B · 甲骨文 {orcl_cap_ocf:.0f}%" if isinstance(orcl_cap_ocf, (int, float)) else f"过去12月开支 ${big4.get('capexUsdB', 0):.0f}B"},
        {"id": "big4_econ_fcf", "label": "四大云厂真实自由现金流率 (扣租赁)", "value": f"{econ_fcf:+.2f}%" if isinstance(econ_fcf, (int, float)) else "—", "sub": f"折旧占营收 {da_rev:.1f}% · 开支/折旧 {cap_da:.2f} 倍" if isinstance(da_rev, (int, float)) and isinstance(cap_da, (int, float)) else ""},
    ]

    return {
        "state": state_code,
        "stateZh": state_zh,
        "stateEn": state_en,
        "tone": tone,
        "summary": summary_txt,
        "divergentFamilies": divergent_fams,
        "kpis": kpis,
        "pillars": pillars,
    }


# ── Line C: Inference Margin Cushion, C1 Scissors, C2 Dynamic Profitability, C3, C4, Stance ──

ANCHOR_THROUGHPUT_MODELS = (
    ("DeepSeek-R1-0528", "B200", "Frontier Open MoE (DeepSeek-R1 / B200)"),
    ("DeepSeek-R1-0528", "H200", "Frontier Open MoE (DeepSeek-R1 / H200)"),
    ("DeepSeek-V4-Pro", "B300", "Next-Gen Open MoE (DeepSeek-V4 / B300)"),
    ("Qwen-3.5-397B-A17B", "B200", "Large Open MoE (Qwen-3.5-397B / B200)"),
    ("GLM-5", "B200", "Frontier Open (GLM-5 / B200)"),
    ("gpt-oss-120b", "B200", "Mid-Large Open (gpt-oss-120b / B200)"),
    ("gpt-oss-120b", "H100", "Mid-Large Open (gpt-oss-120b / H100)"),
    ("Llama-70B", "H200", "Standard 70B Dense (Llama-70B / H200)"),
)


def self_host_cost_per_1m_tokens(
    gpu_hourly_usd: float,
    tok_per_s_per_gpu: float,
    utilization: float,
) -> Optional[float]:
    """Exact theoretical self-hosted output token cost floor in USD per 1M output tokens."""
    if gpu_hourly_usd <= 0 or tok_per_s_per_gpu <= 0 or utilization <= 0:
        return None
    return round(gpu_hourly_usd / (tok_per_s_per_gpu * 3600.0 * utilization) * 1_000_000.0, 4)


def inference_margin_cushion(
    neocloud_rows: Sequence[Dict[str, Any]],
    throughput_payload: Dict[str, Any],
    otpi_rows: Sequence[Dict[str, Any]],
    openrouter_active_payload: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Legacy/backward-compatible output-token floor computation (now bare-slug ONLY for apiOutputReference)."""
    tb_rows = throughput_payload.get("rows") or []
    best_by_pair: Dict[Tuple[str, str], Tuple[float, Dict[str, Any]]] = {}
    for row in tb_rows:
        model = str(row.get("model") or "")
        gpu = str(row.get("gpu_model") or "")
        tput = row.get("throughput_tok_per_s")
        gcount = row.get("gpu_count")
        if not (model and gpu) or not isinstance(tput, (int, float)) or not isinstance(gcount, (int, float)) or gcount <= 0:
            continue
        eff = float(tput) / float(gcount)
        key = (model, gpu)
        if key not in best_by_pair or eff > best_by_pair[key][0]:
            best_by_pair[key] = (eff, row)

    fam_series = neocloud_family_series(neocloud_rows, families=("H100", "H200", "B200", "B300"))
    neocloud_by_gpu: Dict[str, Dict[str, float]] = {}
    latest_gpu_rate: Dict[str, Tuple[str, float]] = {}
    for gpu in ("H100", "H200", "B200", "B300"):
        pts = fam_series.get(gpu) or []
        neocloud_by_gpu[gpu] = {d.isoformat(): val for d, val in pts}
        if pts:
            latest_gpu_rate[gpu] = (pts[-1][0].isoformat(), pts[-1][1])

    benchmarks: List[Dict[str, Any]] = []
    for model, gpu, label in ANCHOR_THROUGHPUT_MODELS:
        found = best_by_pair.get((model, gpu))
        if not found:
            continue
        eff, row = found
        rate_date, live_rate = latest_gpu_rate.get(gpu, (None, row.get("gpu_hourly_per_gpu")))
        if not isinstance(live_rate, (int, float)) or live_rate <= 0:
            continue
        c30 = self_host_cost_per_1m_tokens(live_rate, eff, 0.30)
        c60 = self_host_cost_per_1m_tokens(live_rate, eff, 0.60)
        benchmarks.append({
            "label": label,
            "model": model,
            "gpu": gpu,
            "gpuCount": int(row.get("gpu_count") or 1),
            "engine": str(row.get("engine") or ""),
            "precision": str(row.get("precision") or ""),
            "tokPerSecPerGpu": round(eff, 1),
            "liveGpuRateUsdHr": round(float(live_rate), 2),
            "gpuRateDate": rate_date,
            "costPer1mOutUtil30": c30,
            "costPer1mOutUtil60": c60,
            "sourceUrl": row.get("throughput_source_url") or throughput_payload.get("sourceUrl"),
        })

    r1_b200 = best_by_pair.get(("DeepSeek-R1-0528", "B200"))
    mid_h100 = best_by_pair.get(("gpt-oss-120b", "H100"))
    all_dates = sorted(set(neocloud_by_gpu.get("B200", {})) | set(neocloud_by_gpu.get("H100", {})))
    daily_floor_series: List[Dict[str, Any]] = []
    for d in all_dates:
        rec: Dict[str, Any] = {"date": d}
        if r1_b200 and d in neocloud_by_gpu.get("B200", {}):
            rate = neocloud_by_gpu["B200"][d]
            rec["frontierB200Util30"] = self_host_cost_per_1m_tokens(rate, r1_b200[0], 0.30)
            rec["frontierB200Util60"] = self_host_cost_per_1m_tokens(rate, r1_b200[0], 0.60)
        if mid_h100 and d in neocloud_by_gpu.get("H100", {}):
            rate = neocloud_by_gpu["H100"][d]
            rec["midH100Util30"] = self_host_cost_per_1m_tokens(rate, mid_h100[0], 0.30)
            rec["midH100Util60"] = self_host_cost_per_1m_tokens(rate, mid_h100[0], 0.60)
        if len(rec) > 1:
            daily_floor_series.append(rec)

    otpi_by_lab: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in otpi_rows or []:
        lab = str(r.get("series") or "").lower()
        val = r.get("indexValue")
        if lab and isinstance(val, (int, float)) and r.get("date"):
            otpi_by_lab[lab].append({"date": str(r["date"]), "value": round(float(val), 4)})
    otpi_latest: Dict[str, Dict[str, Any]] = {}
    for lab, pts in sorted(otpi_by_lab.items()):
        pts.sort(key=lambda p: p["date"])
        cur = pts[-1]
        prev = next((p for p in reversed(pts[:-1]) if p["date"] <= cur["date"][:7] + "-01"), pts[0])
        chg = round((cur["value"] - prev["value"]) / prev["value"] * 100.0, 1) if prev["value"] > 0 else None
        otpi_latest[lab] = {
            "date": cur["date"],
            "usdPer1mBlended": cur["value"],
            "changePct": chg,
            "unit": "USD/1M blended tokens (realized)",
        }

    # Bare-only API output price reference (excludes :free, :exacto, :nitro, :batch, :tee, etc.)
    api_output_ref: Dict[str, Any] = {}
    if openrouter_active_payload:
        data_block = openrouter_active_payload.get("data") or openrouter_active_payload
        cur_models = data_block.get("currentModels") or {}
        if isinstance(cur_models, dict) and cur_models:
            out_prices = sorted(
                float(m["outputUsdPer1m"])
                for model_id, m in cur_models.items()
                if ":" not in str(model_id)
                and isinstance(m, dict)
                and isinstance(m.get("outputUsdPer1m"), (int, float))
                and m["outputUsdPer1m"] > 0
            )
            if out_prices:
                n = len(out_prices)
                med = out_prices[n // 2] if n % 2 else (out_prices[n // 2 - 1] + out_prices[n // 2]) / 2.0
                p75 = out_prices[min(n - 1, int(round(0.75 * (n - 1))))]
                p25 = out_prices[int(round(0.25 * (n - 1)))]
                api_output_ref = {
                    "date": data_block.get("asOf"),
                    "bareOnly": True,
                    "activeModels": n,
                    "p25OutputUsdPer1M": round(p25, 3),
                    "medianOutputUsdPer1M": round(med, 3),
                    "p75OutputUsdPer1M": round(p75, 3),
                }

    frontier_row = next((b for b in benchmarks if b["model"] == "DeepSeek-R1-0528" and b["gpu"] == "B200"), None)
    cushion_pct: Optional[float] = None
    if frontier_row and api_output_ref.get("p75OutputUsdPer1M"):
        p75_out = api_output_ref["p75OutputUsdPer1M"]
        f60 = frontier_row["costPer1mOutUtil60"]
        if p75_out > 0 and f60 is not None:
            cushion_pct = round((1.0 - f60 / p75_out) * 100.0, 1)

    return {
        "formula": "cost_per_1M_output = gpu_hourly_median / (tok_per_s_per_gpu * 3600 * utilization) * 1e6",
        "attribution": throughput_payload.get("attribution"),
        "unitNote": "自托管成本底线为纯硬件折算 $/1M Output Tokens（不含运维/网络/冗余）；Ornn OTPI 为实验室实成交综合价 $/1M Blended Tokens。",
        "frontierMarginCushionPct": cushion_pct,
        "frontierAnchor": frontier_row,
        "apiOutputReference": api_output_ref,
        "otpiByLab": otpi_latest,
        "benchmarks": benchmarks,
        "dailyFloorSeries": daily_floor_series,
    }


def line_c1_scissors_and_otpi(reference_raw: Dict[str, Any]) -> Dict[str, Any]:
    """Build Line C1 Value Migration Scissors & Ornn OTPI.

    - Exact calendar ``[d-6, d]`` 7D rolling median (NEVER row-count 7) for Ornn OCPI (B200, H100)
      and Ornn OTPI (anthropic, openai, google, deepseek).
    - Precomputed windows: ``90D`` [default] (2026-09-06..latest), ``105D`` (2026-08-21..latest),
      ``6M*`` (2026-06-04..latest, preserving the 68d upstream gap cleanly so SVG breaks on >7d).
    - US 3-Lab GeoMean (Base=100) + Min–Max band + dispersion readout + B200/US3 Scissors Ratio.
    - Tab 2 raw & 7D rolling per-lab $/1M blended series.
    """
    ds = reference_raw.get("datasets") or {}

    def _collect(rows: Sequence[Dict[str, Any]], key_norm) -> Dict[str, List[Tuple[date, float]]]:
        out: Dict[str, Dict[date, float]] = defaultdict(dict)
        for r in rows or []:
            d = parse_iso_day(r.get("date"))
            v = r.get("indexValue")
            k = key_norm(str(r.get("series") or ""))
            if d and k and isinstance(v, (int, float)) and v > 0:
                out[k][d] = float(v)
        return {k: sorted(m.items()) for k, m in out.items()}

    ocpi_raw = _collect(ds.get("ornnOcpi") or [], lambda s: s.split()[0] if s.split()[0] in ("B200", "H100") else "")
    otpi_raw = _collect(ds.get("ornnOtpi") or [], lambda s: s.strip().lower() if s.strip().lower() in ("anthropic", "openai", "google", "deepseek") else "")

    ocpi_7d = {k: dict(_calendar_7d_rolling_median(pts)) for k, pts in ocpi_raw.items()}
    otpi_7d = {k: dict(_calendar_7d_rolling_median(pts)) for k, pts in otpi_raw.items()}

    all_otpi_dates = sorted({d for m in otpi_7d.values() for d in m})
    latest_date = all_otpi_dates[-1] if all_otpi_dates else None
    if latest_date is None:
        return {"defaultWindow": "90D", "windows": {}, "labSeries": []}

    window_starts = {
        "90D": max(date(2026, 9, 6), latest_date - timedelta(days=90)),
        "105D": date(2026, 8, 21),
        "6M*": date(2026, 6, 4),
    }

    windows: Dict[str, Any] = {}
    for w_key, start_d in window_starts.items():
        w_dates = sorted(
            d for d in (set(all_otpi_dates) | set(ocpi_7d.get("B200", {})) | set(ocpi_7d.get("H100", {})))
            if start_d <= d <= latest_date
        )

        def _base_val(dmap: Dict[date, float]) -> Optional[float]:
            for dd in w_dates:
                if dd in dmap and dmap[dd] > 0:
                    return dmap[dd]
            return None

        bases = {
            "B200": _base_val(ocpi_7d.get("B200", {})),
            "H100": _base_val(ocpi_7d.get("H100", {})),
            "anthropic": _base_val(otpi_7d.get("anthropic", {})),
            "openai": _base_val(otpi_7d.get("openai", {})),
            "google": _base_val(otpi_7d.get("google", {})),
            "deepseek": _base_val(otpi_7d.get("deepseek", {})),
        }

        series_rows: List[Dict[str, Any]] = []
        for dd in w_dates:
            b200_v = ocpi_7d.get("B200", {}).get(dd)
            h100_v = ocpi_7d.get("H100", {}).get(dd)
            anth_v = otpi_7d.get("anthropic", {}).get(dd)
            oai_v = otpi_7d.get("openai", {}).get(dd)
            goog_v = otpi_7d.get("google", {}).get(dd)
            ds_v = otpi_7d.get("deepseek", {}).get(dd)

            b200_idx = round(100.0 * b200_v / bases["B200"], 2) if (b200_v and bases["B200"]) else None
            h100_idx = round(100.0 * h100_v / bases["H100"], 2) if (h100_v and bases["H100"]) else None
            anth_idx = round(100.0 * anth_v / bases["anthropic"], 2) if (anth_v and bases["anthropic"]) else None
            oai_idx = round(100.0 * oai_v / bases["openai"], 2) if (oai_v and bases["openai"]) else None
            goog_idx = round(100.0 * goog_v / bases["google"], 2) if (goog_v and bases["google"]) else None
            ds_idx = round(100.0 * ds_v / bases["deepseek"], 2) if (ds_v and bases["deepseek"]) else None

            us3_vals = [x for x in (anth_idx, oai_idx, goog_idx) if x is not None]
            if len(us3_vals) == 3:
                us3_geo = round((us3_vals[0] * us3_vals[1] * us3_vals[2]) ** (1.0 / 3.0), 2)
                us3_min = round(min(us3_vals), 2)
                us3_max = round(max(us3_vals), 2)
            else:
                us3_geo = us3_min = us3_max = None

            scissors = round(b200_idx / us3_geo, 3) if (b200_idx and us3_geo and us3_geo > 0) else None

            # Preserve upstream gap cleanliness: only emit rows where at least one OTPI or OCPI exists
            if any(x is not None for x in (b200_idx, h100_idx, us3_geo, ds_idx)):
                series_rows.append({
                    "date": dd.isoformat(),
                    "b200OcpiBase100": b200_idx,
                    "h100OcpiBase100": h100_idx,
                    "us3GeoMeanBase100": us3_geo,
                    "us3MinBase100": us3_min,
                    "us3MaxBase100": us3_max,
                    "anthropicBase100": anth_idx,
                    "openaiBase100": oai_idx,
                    "googleBase100": goog_idx,
                    "deepseekBase100": ds_idx,
                    "scissorsRatio": scissors,
                })

        def _last_val(field: str) -> Optional[float]:
            for r in reversed(series_rows):
                if r.get(field) is not None:
                    return r[field]
            return None

        def _delta_from_100(field: str) -> Optional[float]:
            v = _last_val(field)
            return round(v - 100.0, 1) if isinstance(v, (int, float)) else None

        windows[w_key] = {
            "window": w_key,
            "startDate": start_d.isoformat(),
            "endDate": latest_date.isoformat(),
            "hasUpstreamGap": w_key == "6M*",
            "gapNote": "含 2026-06-14 至 2026-08-20 上游 68 天空窗（SVG 超过 7 天自动断线，绝不连直线）" if w_key == "6M*" else None,
            "b200OcpiDeltaPct": _delta_from_100("b200OcpiBase100"),
            "h100OcpiDeltaPct": _delta_from_100("h100OcpiBase100"),
            "us3GeoMeanDeltaPct": _delta_from_100("us3GeoMeanBase100"),
            "scissorsRatioLatest": _last_val("scissorsRatio"),
            "dispersion": {
                "anthropicDeltaPct": _delta_from_100("anthropicBase100"),
                "openaiDeltaPct": _delta_from_100("openaiBase100"),
                "googleDeltaPct": _delta_from_100("googleBase100"),
                "deepseekDeltaPct": _delta_from_100("deepseekBase100"),
            },
            "series": series_rows,
        }

    # Tab 2: Raw & 7D rolling per-lab $/1M blended series
    lab_series: List[Dict[str, Any]] = []
    lab_latest: Dict[str, Any] = {}
    for lab in ("anthropic", "openai", "google", "deepseek"):
        raw_map = dict(otpi_raw.get(lab) or [])
        r7_map = otpi_7d.get(lab) or {}
        for dd in sorted(raw_map):
            lab_series.append({
                "date": dd.isoformat(),
                "lab": lab,
                "rawUsdPer1m": round(raw_map[dd], 4),
                "median7dUsdPer1m": round(r7_map[dd], 4) if dd in r7_map else None,
            })
        if raw_map:
            last_d = max(raw_map)
            lab_latest[lab] = {
                "date": last_d.isoformat(),
                "rawUsdPer1m": round(raw_map[last_d], 4),
                "median7dUsdPer1m": round(r7_map[last_d], 4) if last_d in r7_map else None,
                "delta90dPct": windows["90D"]["dispersion"].get(f"{lab}DeltaPct"),
            }

    return {
        "defaultWindow": "90D",
        "windowOrder": ["90D", "105D", "6M*"],
        "asOfDate": latest_date.isoformat(),
        "rollingMethod": "exact calendar [d-6, d] 7D rolling median (never row-count 7)",
        "windows": windows,
        "labLatest": lab_latest,
        "labSeries": lab_series,
    }


def _resolve_bare_pricing_slug(
    rank_slug: str,
    aliases: Dict[str, str],
    current_models: Dict[str, Any],
    ledger_models: Dict[str, Any],
) -> Optional[str]:
    """Stage A: Zero-hardcode Ranking ID → Bare Pricing Slug.

    1. Try exact bare match in aliases.
    2. Preserve ``-MMDD`` (``-20261017`` → ``-1017``) BEFORE stripping dates!
    3. Try exact slug in currentModels / ledger models.
    4. Only then try stripping ``-YYYYMMDD``.
    """
    if not rank_slug or rank_slug == "Others":
        return None
    base_rank = rank_slug.split(":", 1)[0]
    al = aliases.get(base_rank)
    if al and ":" not in al and (al in current_models or al in ledger_models):
        return al
    # Preserve -MMDD BEFORE stripping date!
    mmdd = DATE_SUFFIX_RE.sub(r"-\1", base_rank)
    if mmdd != base_rank:
        if mmdd in current_models or mmdd in ledger_models:
            return mmdd
        al_mmdd = aliases.get(mmdd)
        if al_mmdd and ":" not in al_mmdd and (al_mmdd in current_models or al_mmdd in ledger_models):
            return al_mmdd
    if base_rank in current_models or base_rank in ledger_models:
        return base_rank
    stripped = FULL_DATE_SUFFIX_RE.sub("", base_rank)
    if stripped != base_rank:
        if stripped in current_models or stripped in ledger_models:
            return stripped
        al_st = aliases.get(stripped)
        if al_st and ":" not in al_st and (al_st in current_models or al_st in ledger_models):
            return al_st
    return None


def _compute_hourly_profitability(
    ix_row: Dict[str, Any],
    p_in: float,
    p_out: float,
    p_cache: Optional[float],
    owned_cost_hr: float,
    rental_cost_hr: Optional[float],
) -> Dict[str, Any]:
    """Exact Unified Hourly Total-GPU Revenue vs Cost Formula (NEVER output-only $/1M!)."""
    in_tg = float(ix_row.get("in_tput_per_total_gpu") or 0.0)
    out_tg = float(ix_row.get("out_tput_per_total_gpu") or 0.0)
    btype = str(ix_row.get("benchmark_type") or "")

    hit_raw = ix_row.get("theoretical_cache_hit_rate")
    if isinstance(hit_raw, (int, float)):
        hit = max(0.0, min(1.0, float(hit_raw)))
        hit_source = "theoretical_cache_hit_rate"
    elif btype == "agentic_traces" and (
        isinstance(ix_row.get("server_gpu_cache_hit_rate"), (int, float))
        or isinstance(ix_row.get("server_cpu_cache_hit_rate"), (int, float))
    ):
        gpu_h = float(ix_row.get("server_gpu_cache_hit_rate") or 0.0)
        cpu_h = float(ix_row.get("server_cpu_cache_hit_rate") or 0.0)
        hit = max(0.0, min(1.0, gpu_h + cpu_h))
        hit_source = "server_gpu+cpu_cache_hit_rate"
    else:
        hit = 0.0
        hit_source = "zero_single_turn"

    cache_price = float(p_cache) if isinstance(p_cache, (int, float)) and p_cache >= 0 else float(p_in)
    rev100_hr = (
        in_tg * (1.0 - hit) * p_in
        + in_tg * hit * cache_price
        + out_tg * p_out
    ) * 3600.0 / 1_000_000.0

    def _margins(cost_hr: Optional[float]) -> Optional[Dict[str, Any]]:
        if not isinstance(cost_hr, (int, float)) or cost_hr <= 0 or rev100_hr <= 0:
            return None
        gm60 = round((1.0 - cost_hr / (0.60 * rev100_hr)) * 100.0, 1)
        gm30 = round((1.0 - cost_hr / (0.30 * rev100_hr)) * 100.0, 1)
        be_util = round((cost_hr / rev100_hr) * 100.0, 1)
        return {
            "gpuCostUsdHr": round(float(cost_hr), 2),
            "gm60Pct": gm60,
            "gm30Pct": gm30,
            "breakevenUtilPct": be_util,
            "unprofitableAt100": be_util > 100.0,
        }

    return {
        "benchmarkType": btype,
        "framework": ix_row.get("framework"),
        "precision": ix_row.get("precision"),
        "disagg": bool(ix_row.get("disagg")),
        "medianIntvty": ix_row.get("median_intvty"),
        "benchmarkDate": ix_row.get("date"),
        "runUrl": ix_row.get("run_url"),
        "inTputPerTotalGpu": round(in_tg, 2),
        "outTputPerTotalGpu": round(out_tg, 2),
        "cacheHitRate": round(hit, 4),
        "cacheHitSource": hit_source,
        "rev100UsdHr": round(rev100_hr, 2),
        "owned": _margins(owned_cost_hr),
        "rental": _margins(rental_cost_hr),
    }


def line_c2_dynamic_profitability(
    inferencex_raw: Dict[str, Any],
    ledger_raw: Dict[str, Any],
    cost_index_raw: Dict[str, Any],
    b1_desk: Dict[str, Any],
) -> Dict[str, Any]:
    """Build Line C2 Dynamic OpenRouter Top-Used Models Inference Profitability.

    - 2-Stage zero-hardcode resolution (Ranking ID → Bare Pricing preserving `-MMDD`, Bare → InferenceX key).
    - Keeps `1017` and `0910` as separate rows annotating shared InferenceX key.
    - Routes closed US/unmatched models to `closedAnchors` strip.
    - Computes unified hourly total-GPU revenue & GM(60%)/GM(30%)/breakevenUtil on HGX B300, HGX B200,
      plus optional badged `GB300 NVL72 [Est. $5.15/hr]`.
    - Auto-appends fallback anchors (`qwen3.5`, `dsr1`, `gptoss120b`) flagged `fallback: True` if <3 live Top-9 matched.
    """
    aliases = ledger_raw.get("aliases") or {}
    cur_models = ledger_raw.get("currentModels") or {}
    ledger_models = ledger_raw.get("models") or {}

    def _r2(val: Any) -> Optional[float]:
        return round(float(val), 2) if isinstance(val, (int, float)) else None

    b1_cards = b1_desk.get("cards") or {}
    b300_rental = _r2((b1_cards.get("B300") or {}).get("median"))
    b200_rental = _r2((b1_cards.get("B200") or {}).get("median"))
    h200_rental = _r2((b1_cards.get("H200") or {}).get("median"))
    h100_rental = _r2((b1_cards.get("H100") or {}).get("median"))

    from engine.v5_market import compute_fixed_pool_metrics, fixed_pool_spec

    def _attach_owned_fixed_pool(prof: Dict[str, Any], owned_cost_hr: float) -> Dict[str, Any]:
        """Attach M3 fixed-pool peak-trough metrics STRICTLY on ``owned`` (never ``rental``)."""
        owned_block = prof.get("owned")
        if isinstance(owned_block, dict):
            fp = compute_fixed_pool_metrics(prof.get("rev100UsdHr"), owned_cost_hr, cost_mode="owned")
            if fp is not None:
                owned_block.update(fp)
        return prof

    # Index InferenceX rows by (model, hardware), preferring agentic_traces over single_turn
    ix_by_pair: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for r in inferencex_raw.get("rows") or []:
        m = str(r.get("model") or "")
        hw = str(r.get("hardware") or "").lower()
        if m and hw:
            ix_by_pair[(m, hw)].append(r)

    def _pick_ix(model_key: str, hw: str) -> Optional[Dict[str, Any]]:
        cands = ix_by_pair.get((model_key, hw)) or []
        if not cands:
            return None
        ag = [c for c in cands if c.get("benchmark_type") == "agentic_traces"]
        pool = ag if ag else cands
        return max(pool, key=lambda c: float(c.get("tput_per_gpu") or 0.0))

    top9_matching = inferencex_raw.get("top9Matching") or []
    # Count how many Top-9 rows share each InferenceX key
    key_usage_count: Dict[str, int] = defaultdict(int)
    for m in top9_matching:
        if m.get("matched") and m.get("inferencexModel"):
            key_usage_count[str(m["inferencexModel"])] += 1

    matched_rows: List[Dict[str, Any]] = []
    closed_anchors: List[Dict[str, Any]] = []

    for rank_idx, m in enumerate(top9_matching, start=1):
        rank_slug = str(m.get("openrouterSlug") or "")
        share_pct = m.get("sharePct")
        bare_slug = _resolve_bare_pricing_slug(rank_slug, aliases, cur_models, ledger_models)
        cm = cur_models.get(bare_slug) if bare_slug else None
        lm = ledger_models.get(bare_slug) if bare_slug else None
        name = (cm or {}).get("name") or (lm or {}).get("name") or bare_slug or rank_slug
        p_in = (cm or {}).get("inputUsdPer1m")
        p_out = (cm or {}).get("outputUsdPer1m")
        p_cache = (cm or {}).get("inputCacheReadUsdPer1m")
        if p_in is None and lm and (lm.get("points") or []):
            last_pt = lm["points"][-1]
            p_in, p_out = last_pt[1], last_pt[2]
            p_cache = last_pt[3] if len(last_pt) > 3 else None

        ix_key = m.get("inferencexModel")
        if not m.get("matched") or not ix_key or not isinstance(p_in, (int, float)) or not isinstance(p_out, (int, float)):
            vendor = rank_slug.split("/", 1)[0]
            closed_anchors.append({
                "rank": rank_idx,
                "openrouterSlug": rank_slug,
                "bareSlug": bare_slug,
                "name": name,
                "vendor": vendor,
                "isUsClosed": vendor in US_VENDORS,
                "sharePct": round(float(share_pct), 2) if isinstance(share_pct, (int, float)) else None,
                "inputUsdPer1m": p_in,
                "outputUsdPer1m": p_out,
                "inputCacheReadUsdPer1m": p_cache,
                "reason": "闭源前沿模型（无公开开源权重吞吐基准）" if vendor in US_VENDORS else "暂无公开 InferenceX 吞吐基准",
            })
            continue

        by_hw: Dict[str, Any] = {}
        for hw, spec in INFERENCEX_OWNED_COST_HR.items():
            ix_row = _pick_ix(str(ix_key), hw)
            if not ix_row:
                continue
            b1_fam = spec.get("b1Family")
            rental_hr = (b1_cards.get(b1_fam) or {}).get("median") if b1_fam else None
            prof = _attach_owned_fixed_pool(
                _compute_hourly_profitability(ix_row, float(p_in), float(p_out), p_cache, spec["ownedUsdHr"], rental_hr),
                spec["ownedUsdHr"],
            )
            by_hw[hw] = {
                "hardware": hw,
                "label": spec["label"],
                "isEstimatedCost": spec["isEstimatedCost"],
                "costBadge": spec["costBadge"],
                **prof,
            }

        matched_rows.append({
            "rank": rank_idx,
            "openrouterSlug": rank_slug,
            "bareSlug": bare_slug,
            "name": name,
            "sharePct": round(float(share_pct), 2) if isinstance(share_pct, (int, float)) else None,
            "inferencexModel": ix_key,
            "matchTier": m.get("matchTier"),
            "sharedInferencexKey": ix_key if key_usage_count[str(ix_key)] > 1 else None,
            "fallback": False,
            "pricing": {
                "inputUsdPer1m": p_in,
                "outputUsdPer1m": p_out,
                "inputCacheReadUsdPer1m": p_cache,
            },
            "hardware": by_hw,
        })

    # Fallback anchors (always computed for reference; auto-appended to primary rows ONLY if <3 matched)
    FALLBACK_MAP = [
        ("qwen3.5", "qwen/qwen3.5-397b-a17b"),
        ("dsr1", "deepseek/deepseek-r1-0528"),
        ("gptoss120b", "openai/gpt-oss-120b"),
    ]
    fallback_rows: List[Dict[str, Any]] = []
    for ix_key, candidate_slug in FALLBACK_MAP:
        bare = _resolve_bare_pricing_slug(candidate_slug, aliases, cur_models, ledger_models)
        cm = cur_models.get(bare) if bare else None
        if not cm:
            continue
        p_in, p_out, p_cache = cm.get("inputUsdPer1m"), cm.get("outputUsdPer1m"), cm.get("inputCacheReadUsdPer1m")
        if not isinstance(p_in, (int, float)) or not isinstance(p_out, (int, float)):
            continue
        by_hw = {}
        for hw, spec in INFERENCEX_OWNED_COST_HR.items():
            ix_row = _pick_ix(ix_key, hw)
            if not ix_row:
                continue
            b1_fam = spec.get("b1Family")
            rental_hr = (b1_cards.get(b1_fam) or {}).get("median") if b1_fam else None
            prof = _attach_owned_fixed_pool(
                _compute_hourly_profitability(ix_row, float(p_in), float(p_out), p_cache, spec["ownedUsdHr"], rental_hr),
                spec["ownedUsdHr"],
            )
            by_hw[hw] = {
                "hardware": hw,
                "label": spec["label"],
                "isEstimatedCost": spec["isEstimatedCost"],
                "costBadge": spec["costBadge"],
                **prof,
            }
        if by_hw:
            fallback_rows.append({
                "rank": None,
                "openrouterSlug": candidate_slug,
                "bareSlug": bare,
                "name": cm.get("name") or bare,
                "sharePct": None,
                "inferencexModel": ix_key,
                "matchTier": None,
                "sharedInferencexKey": None,
                "fallback": True,
                "pricing": {"inputUsdPer1m": p_in, "outputUsdPer1m": p_out, "inputCacheReadUsdPer1m": p_cache},
                "hardware": by_hw,
            })

    used_fallback = len(matched_rows) < 3
    primary_rows = list(matched_rows) + (fallback_rows if used_fallback else [])

    # Compute raw median, traffic-weighted mean, and family-deduped median on primary rows
    def _med_gm(hw: str, cost_mode: str) -> Optional[float]:
        vals = [
            r["hardware"][hw][cost_mode]["gm60Pct"]
            for r in primary_rows
            if hw in r["hardware"] and r["hardware"][hw].get(cost_mode) and isinstance(r["hardware"][hw][cost_mode].get("gm60Pct"), (int, float))
        ]
        return round(float(median(vals)), 1) if vals else None

    def _wt_gm(hw: str, cost_mode: str) -> Optional[float]:
        num_sum = 0.0
        den_sum = 0.0
        for r in primary_rows:
            if hw in r["hardware"] and r["hardware"][hw].get(cost_mode):
                val = r["hardware"][hw][cost_mode].get("gm60Pct")
                sh = r.get("sharePct")
                if isinstance(val, (int, float)) and isinstance(sh, (int, float)) and sh > 0:
                    num_sum += float(val) * float(sh)
                    den_sum += float(sh)
        return round(num_sum / den_sum, 1) if den_sum > 0 else _med_gm(hw, cost_mode)

    def _fam_reps(hw: str, cost_mode: str) -> List[float]:
        by_fam: Dict[str, Tuple[float, float]] = {}
        for r in primary_rows:
            if hw in r["hardware"] and r["hardware"][hw].get(cost_mode):
                val = r["hardware"][hw][cost_mode].get("gm60Pct")
                if not isinstance(val, (int, float)):
                    continue
                sh = float(r.get("sharePct") or 0.0)
                fk = str(r.get("sharedInferencexKey") or r.get("bareSlug") or r.get("name") or "")
                prev = by_fam.get(fk)
                if prev is None or sh > prev[0]:
                    by_fam[fk] = (sh, float(val))
        return [v[1] for v in by_fam.values()]

    def _fam_med_gm(hw: str, cost_mode: str) -> Optional[float]:
        vals = _fam_reps(hw, cost_mode)
        return round(float(median(vals)), 1) if vals else None

    def _fam_summary(hw: str) -> Dict[str, int]:
        sku_vals = [
            float(r["hardware"][hw]["rental"]["gm60Pct"])
            for r in primary_rows
            if hw in r["hardware"] and r["hardware"][hw].get("rental") and isinstance(r["hardware"][hw]["rental"].get("gm60Pct"), (int, float))
        ]
        fam_vals = _fam_reps(hw, "rental")
        return {
            "skuCount": len(sku_vals),
            "profitableSkuCount": sum(1 for v in sku_vals if v > 0),
            "familyCount": len(fam_vals),
            "profitableFamilyCount": sum(1 for v in fam_vals if v > 0),
        }

    return {
        "openrouterLatestWeek": inferencex_raw.get("openrouterLatestWeek"),
        "fetchedAt": inferencex_raw.get("fetchedAt"),
        "stale": bool(inferencex_raw.get("stale")),
        "attribution": inferencex_raw.get("attribution"),
        "formula": "Rev100_hr = [in_tg*(1-hit)*p_in + in_tg*hit*p_cache + out_tg*p_out] * 3600 / 1e6; GM(u) = 1 - GPU_Cost_hr / (u * Rev100_hr)",
        "costBenchmarks": {
            "b300OwnedUsdHr": 3.77,
            "b300RentalUsdHr": b300_rental,
            "b200OwnedUsdHr": 3.31,
            "b200RentalUsdHr": b200_rental,
            "h200OwnedUsdHr": 2.65,
            "h200RentalUsdHr": h200_rental,
            "h100OwnedUsdHr": 2.35,
            "h100RentalUsdHr": h100_rental,
            "gb300EstOwnedUsdHr": 5.15,
        },
        "fixedPoolSpec": fixed_pool_spec(),
        "top9MatchedCount": len(matched_rows),
        "usedFallbackAnchors": used_fallback,
        "headlineBasis": "share_weighted",
        "medianB300OwnedGm60Pct": _med_gm("b300", "owned"),
        "medianB300RentalGm60Pct": _med_gm("b300", "rental"),
        "medianB200OwnedGm60Pct": _med_gm("b200", "owned"),
        "medianB200RentalGm60Pct": _med_gm("b200", "rental"),
        "medianH200OwnedGm60Pct": _med_gm("h200", "owned"),
        "medianH200RentalGm60Pct": _med_gm("h200", "rental"),
        "medianH100OwnedGm60Pct": _med_gm("h100", "owned"),
        "medianH100RentalGm60Pct": _med_gm("h100", "rental"),
        "shareWeightedB300OwnedGm60Pct": _wt_gm("b300", "owned"),
        "shareWeightedB300RentalGm60Pct": _wt_gm("b300", "rental"),
        "shareWeightedB200OwnedGm60Pct": _wt_gm("b200", "owned"),
        "shareWeightedB200RentalGm60Pct": _wt_gm("b200", "rental"),
        "shareWeightedH200OwnedGm60Pct": _wt_gm("h200", "owned"),
        "shareWeightedH200RentalGm60Pct": _wt_gm("h200", "rental"),
        "shareWeightedH100OwnedGm60Pct": _wt_gm("h100", "owned"),
        "shareWeightedH100RentalGm60Pct": _wt_gm("h100", "rental"),
        "familyDedupedB300OwnedGm60Pct": _fam_med_gm("b300", "owned"),
        "familyDedupedB300RentalGm60Pct": _fam_med_gm("b300", "rental"),
        "familyDedupedB200OwnedGm60Pct": _fam_med_gm("b200", "owned"),
        "familyDedupedB200RentalGm60Pct": _fam_med_gm("b200", "rental"),
        "familyDedupedH200OwnedGm60Pct": _fam_med_gm("h200", "owned"),
        "familyDedupedH200RentalGm60Pct": _fam_med_gm("h200", "rental"),
        "familyDedupedH100OwnedGm60Pct": _fam_med_gm("h100", "owned"),
        "familyDedupedH100RentalGm60Pct": _fam_med_gm("h100", "rental"),
        "familySummary": {
            "b300": _fam_summary("b300"),
            "b200": _fam_summary("b200"),
            "h200": _fam_summary("h200"),
            "h100": _fam_summary("h100"),
        },
        "models": primary_rows,
        "closedAnchors": closed_anchors,
        "fallbackAnchors": fallback_rows,
    }


def _ledger_price_asof(
    record: Optional[Dict[str, Any]],
    as_of_date: str,
) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """Lookup (input, output, cache_read) from bare-first ledger as of Sunday week_end."""
    if not record:
        return None, None, None
    p_in = p_out = p_cache = None
    for pt in record.get("points") or []:
        if not pt or str(pt[0]) > as_of_date:
            break
        if len(pt) >= 3:
            p_in = float(pt[1]) if isinstance(pt[1], (int, float)) and pt[1] >= 0 else p_in
            p_out = float(pt[2]) if isinstance(pt[2], (int, float)) and pt[2] >= 0 else p_out
        if len(pt) >= 4 and isinstance(pt[3], (int, float)) and pt[3] >= 0:
            p_cache = float(pt[3])
    return p_in, p_out, p_cache


def line_c3_volume_spend_barbell(
    cost_index_raw: Dict[str, Any],
    ledger_raw: Dict[str, Any],
) -> Dict[str, Any]:
    """Build Line C3 OpenRouter 52W Volume, Implied Spend Corridor & Barbell.

    - Uses bare-first ledger + Sunday ``week_end = week_date + 6d`` as-of lookup (100% named coverage).
    - Weekly Top-9 Named Implied Spend Corridor:
      - ``ceiling4to1UsdM`` (4:1 I:O, 0% cache)
      - ``floor15to1Cache75UsdM`` (15:1 I:O, 75% cache using ``inputCacheReadUsdPer1m``)
    - Barbell comparison (``免费 / <$1 / $1–5 / >$5`` & ``US vs CN`` geo inversion).
    - Flags zero ``>$5`` weeks (e.g. ``2026-07-20..2026-09-28``) as ``othersTruncation: True``.
    """
    aliases = ledger_raw.get("aliases") or {}
    cur_models = ledger_raw.get("currentModels") or {}
    ledger_models = ledger_raw.get("models") or {}

    tier_order = ["免费", "<$1", "$1–5", ">$5"]
    weeks_out: List[Dict[str, Any]] = []
    latest_tier_vol: Dict[str, float] = {}
    latest_tier_spend_mid: Dict[str, float] = {}
    latest_geo_vol: Dict[str, float] = {}
    latest_geo_spend_mid: Dict[str, float] = {}

    weeks_raw = sorted((cost_index_raw.get("weeks") or []), key=lambda w: str(w.get("date") or ""))
    for w in weeks_raw:
        w_date = str(w.get("date") or "")
        w_day = parse_iso_day(w_date)
        if not w_day:
            continue
        week_end = (w_day + timedelta(days=6)).isoformat()
        total_tok = float(w.get("total_tokens") or 0.0)
        named_tok = 0.0
        mapped_tok = 0.0
        ceil_usd_m = 0.0
        floor_usd_m = 0.0

        t_vol = {k: 0.0 for k in tier_order}
        t_ceil = {k: 0.0 for k in tier_order}
        t_floor = {k: 0.0 for k in tier_order}
        geo_vol = {"US": 0.0, "CN": 0.0, "Other": 0.0}
        geo_ceil = {"US": 0.0, "CN": 0.0, "Other": 0.0}
        geo_floor = {"US": 0.0, "CN": 0.0, "Other": 0.0}

        for mr in w.get("model_rows") or []:
            rank_slug = str(mr.get("model") or "")
            toks = float(mr.get("tokens") or 0.0)
            if not rank_slug or rank_slug == "Others" or toks <= 0:
                continue
            named_tok += toks
            free = rank_slug.endswith(":free")
            bare = _resolve_bare_pricing_slug(rank_slug, aliases, cur_models, ledger_models)
            rec = ledger_models.get(bare) if bare else None
            cm = cur_models.get(bare) if bare else None

            if free:
                p_in = p_out = p_cache = 0.0
            else:
                p_in, p_out, p_cache = _ledger_price_asof(rec, week_end)
                # Fallback to cost_index pre-mapped prices if ledger had no point before week_end
                if p_in is None and isinstance(mr.get("input_usd_per_1m"), (int, float)):
                    p_in = float(mr["input_usd_per_1m"])
                if p_out is None and isinstance(mr.get("output_usd_per_1m"), (int, float)):
                    p_out = float(mr["output_usd_per_1m"])
                if p_cache is None and cm and isinstance(cm.get("inputCacheReadUsdPer1m"), (int, float)):
                    p_cache = float(cm["inputCacheReadUsdPer1m"])
                if p_cache is None:
                    p_cache = p_in

            if p_in is not None and p_out is not None:
                mapped_tok += toks
                # Ceiling: 4:1 I:O (80% in, 20% out), 0% cache
                b_ceil = 0.80 * p_in + 0.20 * p_out
                # Floor: 15:1 I:O (15/16 in, 1/16 out), 75% cache read
                pc = p_cache if p_cache is not None else p_in
                b_floor = (15.0 / 16.0) * (0.25 * p_in + 0.75 * pc) + (1.0 / 16.0) * p_out
                s_ceil = toks * b_ceil / 1e12  # $M
                s_floor = toks * b_floor / 1e12  # $M
                ceil_usd_m += s_ceil
                floor_usd_m += s_floor

                tier = "免费" if p_out == 0 else ("<$1" if p_out < 1.0 else ("$1–5" if p_out <= 5.0 else ">$5"))
                t_vol[tier] += toks
                t_ceil[tier] += s_ceil
                t_floor[tier] += s_floor

                vendor = str(mr.get("provider") or rank_slug.split("/", 1)[0]).lower()
                geo = "US" if vendor in US_VENDORS else ("CN" if vendor in CN_VENDORS else "Other")
                geo_vol[geo] += toks
                geo_ceil[geo] += s_ceil
                geo_floor[geo] += s_floor

        others_tok = max(0.0, total_tok - named_tok)
        others_share = round(others_tok / total_tok * 100.0, 2) if total_tok > 0 else 0.0
        named_cov = round(mapped_tok / named_tok * 100.0, 2) if named_tok > 0 else 0.0
        gt5_share = round(t_vol[">$5"] / named_tok * 100.0, 2) if named_tok > 0 else 0.0
        others_trunc = (gt5_share == 0.0 and others_share >= 20.0) or ("2026-07-20" <= w_date <= "2026-09-28")

        weeks_out.append({
            "date": w_date,
            "weekEnd": week_end,
            "totalTokensT": round(total_tok / 1e12, 3),
            "namedTokensT": round(named_tok / 1e12, 3),
            "othersSharePct": others_share,
            "namedCoveragePct": named_cov,
            "ceiling4to1UsdM": round(ceil_usd_m, 2),
            "floor15to1Cache75UsdM": round(floor_usd_m, 2),
            "midpointUsdM": round((ceil_usd_m + floor_usd_m) / 2.0, 2),
            "gt5SharePct": gt5_share,
            "othersTruncation": others_trunc,
        })
        latest_tier_vol = t_vol
        latest_tier_spend_mid = {k: (t_ceil[k] + t_floor[k]) / 2.0 for k in tier_order}
        latest_geo_vol = geo_vol
        latest_geo_spend_mid = {k: (geo_ceil[k] + geo_floor[k]) / 2.0 for k in ("US", "CN", "Other")}

    # Volume 4W vs prior 4W growth
    vol_4w_chg = None
    if len(weeks_out) >= 8:
        cur4 = sum(w["totalTokensT"] for w in weeks_out[-4:])
        prev4 = sum(w["totalTokensT"] for w in weeks_out[-8:-4])
        if prev4 > 0:
            vol_4w_chg = round((cur4 / prev4 - 1.0) * 100.0, 1)

    tot_t_vol = sum(latest_tier_vol.values()) or 1.0
    tot_t_sp = sum(latest_tier_spend_mid.values()) or 1.0
    price_barbell = [
        {
            "tier": k,
            "volSharePct": round(latest_tier_vol.get(k, 0.0) / tot_t_vol * 100.0, 1),
            "spendSharePct": round(latest_tier_spend_mid.get(k, 0.0) / tot_t_sp * 100.0, 1),
        }
        for k in tier_order
    ]

    tot_g_vol = sum(latest_geo_vol.values()) or 1.0
    tot_g_sp = sum(latest_geo_spend_mid.values()) or 1.0
    geo_barbell = [
        {
            "region": k,
            "volSharePct": round(latest_geo_vol.get(k, 0.0) / tot_g_vol * 100.0, 1),
            "spendSharePct": round(latest_geo_spend_mid.get(k, 0.0) / tot_g_sp * 100.0, 1),
        }
        for k in ("US", "CN", "Other")
    ]

    trunc_weeks = [w["date"] for w in weeks_out if w["othersTruncation"]]
    return {
        "latestWeek": weeks_out[-1] if weeks_out else None,
        "volume4wVsPrior4wPct": vol_4w_chg,
        "minNamedCoveragePct": min((w["namedCoveragePct"] for w in weeks_out), default=None),
        "othersTruncationWeeks": trunc_weeks,
        "othersTruncationNote": (
            f"注：{trunc_weeks[0]} 至 {trunc_weeks[-1]} 共 {len(trunc_weeks)} 周因公开榜仅露 Top-9，高价 >$5 模型落入 Others 截断区间（othersTruncation=true），非真实高价需求归零。"
            if trunc_weeks
            else None
        ),
        "priceTierBarbell": price_barbell,
        "geoBarbell": geo_barbell,
        "weeklySpendCorridor": weeks_out,
    }


def count_canonical_price_revisions(
    ledger_raw: Dict[str, Any],
    *,
    window_days: int = 90,
    top_bare_ids: Optional[set[str]] = None,
) -> Dict[str, Any]:
    """Canonical bare-slug 90D price revision counter (7D-median smoothed for open-weight routing, >=3% threshold).

    Shared single source of truth between Line C4a and thesis_engine.py so summary/feed/C4a always match.
    """
    import statistics as _stats

    if not isinstance(ledger_raw, dict):
        return {
            "windowDays": window_days,
            "bareOnly": True,
            "asOf": date.today().isoformat(),
            "hikesCount": 0,
            "cutsCount": 0,
            "netBreadth": 0,
            "totalRevisedModels": 0,
            "rows": [],
        }

    models_map = ledger_raw.get("models") or ledger_raw.get("history") or {}
    as_of_d = parse_iso_day(ledger_raw.get("asOf")) or date.today()
    cutoff_d = as_of_d - timedelta(days=window_days)
    top_set = top_bare_ids or set()

    revisions: List[Dict[str, Any]] = []
    hikes_cnt = 0
    cuts_cnt = 0
    top_hikes_cnt = 0
    top_cuts_cnt = 0

    for model_id, entry in models_map.items():
        mid_str = str(model_id)
        # Strictly BARE non-alias slugs only — exclude :batch/:tee/:free variants AND ~floating-latest aliases!
        if ":" in mid_str or mid_str.startswith("~"):
            continue
        if not isinstance(entry, dict):
            continue
        pts = entry.get("points") or []
        if len(pts) < 2:
            continue
        parsed: List[Tuple[date, float, float]] = []
        for pt in pts:
            d = parse_iso_day(pt[0] if pt else None)
            if d and len(pt) >= 3 and isinstance(pt[1], (int, float)) and isinstance(pt[2], (int, float)):
                parsed.append((d, float(pt[1]), float(pt[2])))
        parsed.sort(key=lambda x: x[0])
        if len(parsed) < 2:
            continue

        in_win = [p for p in parsed if p[0] >= cutoff_d]
        if not in_win:
            continue

        is_ow = bool(entry.get("isOpenWeight"))
        before = [p for p in parsed if p[0] <= cutoff_d]
        if before:
            base_d = before[-1][0]
            if is_ow:
                b_pts = [p for p in parsed if abs((p[0] - cutoff_d).days) <= 7] or [before[-1]]
                base_in = float(_stats.median(p[1] for p in b_pts))
                base_out = float(_stats.median(p[2] for p in b_pts))
            else:
                base_in, base_out = before[-1][1], before[-1][2]
        else:
            base_d = in_win[0][0]
            if (in_win[-1][0] - base_d).days < 7:
                continue
            if is_ow:
                b_pts = [p for p in in_win if (p[0] - base_d).days <= 7]
                base_in = float(_stats.median(p[1] for p in b_pts))
                base_out = float(_stats.median(p[2] for p in b_pts))
            else:
                base_in, base_out = in_win[0][1], in_win[0][2]

        last_d = in_win[-1][0]
        if is_ow:
            e_pts = [p for p in in_win if (last_d - p[0]).days <= 6]
            cur_in = float(_stats.median(p[1] for p in e_pts))
            cur_out = float(_stats.median(p[2] for p in e_pts))
        else:
            cur_in, cur_out = in_win[-1][1], in_win[-1][2]

        out_pct = ((cur_out / base_out) - 1.0) * 100.0 if base_out > 0 else 0.0
        in_pct = ((cur_in / base_in) - 1.0) * 100.0 if base_in > 0 else 0.0
        # Require material >=3% net window move (eliminates sub-1% rounding & 1-day OpenRouter routing bounce)
        if abs(out_pct) >= 3.0:
            direction = "hike" if out_pct > 0 else "cut"
        elif abs(in_pct) >= 3.0:
            direction = "hike" if in_pct > 0 else "cut"
        else:
            continue

        in_top = model_id in top_set
        rev_row = {
            "modelId": model_id,
            "name": entry.get("name") or model_id,
            "direction": direction,
            "baseDate": base_d.isoformat(),
            "changeDate": last_d.isoformat(),
            "oldInput": round(base_in, 4),
            "newInput": round(cur_in, 4),
            "oldOutput": round(base_out, 4),
            "newOutput": round(cur_out, 4),
            "outputChangePct": round(out_pct, 1),
            "inTopActive": in_top,
            "isOpenWeight": is_ow,
            "pricingType": "open_routed" if is_ow else "official_1p",
        }
        revisions.append(rev_row)
        if direction == "hike":
            hikes_cnt += 1
            if in_top:
                top_hikes_cnt += 1
        else:
            cuts_cnt += 1
            if in_top:
                top_cuts_cnt += 1

    revisions.sort(key=lambda r: (r["inTopActive"], r["changeDate"], abs(r.get("outputChangePct") or 0.0)), reverse=True)
    return {
        "windowDays": window_days,
        "bareOnly": True,
        "asOf": as_of_d.isoformat(),
        "hikesCount": hikes_cnt,
        "cutsCount": cuts_cnt,
        "netBreadth": hikes_cnt - cuts_cnt,
        "topHikesCount": top_hikes_cnt,
        "topCutsCount": top_cuts_cnt,
        "totalRevisedModels": len(revisions),
        "rows": revisions[:40],
    }


def line_c4_revisions_and_app_roi(
    ledger_raw: Dict[str, Any],
    active_models: Sequence[Dict[str, Any]],
    capex_raw: Dict[str, Any],
) -> Dict[str, Any]:
    """Build Line C4a (Bare-only 90D net price revisions, 7D-median smoothed for open-weight routing)
    and C4b (Unsummed App ROI Ledger + Macro Payback Bridge)."""
    top_bare_ids = {str(m.get("baseId") or "") for m in (active_models or []) if m.get("baseId")}
    active_revisions = count_canonical_price_revisions(
        ledger_raw,
        window_days=90,
        top_bare_ids=top_bare_ids,
    )

    # C4b App ROI Ledger (strictly unsummed across Cloud AI / SaaS AI / Lab ARR)
    roi_rows = capex_raw.get("lineCAppRoi") or []
    grouped: Dict[str, List[Dict[str, Any]]] = {"cloud_ai": [], "saas_ai": [], "lab_arr": []}
    for r in roi_rows:
        cat = str(r.get("category") or "")
        if cat in grouped:
            grouped[cat].append(r)

    ttm_sum = capex_raw.get("ttmSummary") or {}
    big4_capex = (ttm_sum.get("big4ExOracle") or ttm_sum.get("big4ExOrcl") or {}).get("capexUsdB")

    def _annualized_ref(item: Dict[str, Any]) -> Optional[float]:
        val = item.get("value")
        unit = str(item.get("unit") or "")
        if not isinstance(val, (int, float)):
            return None
        if unit == "USD_B_ARR":
            return round(float(val), 1)
        if unit == "USD_B_QTR":
            return round(float(val) * 4.0, 1)
        return None

    macro_bridge = {
        "lineBBig4TtmCapexUsdB": big4_capex,
        "sumForbidden": True,
        "overlapWarning": (
            "严禁跨层加总：Anthropic $81B Run-Rate 与 AWS/GCP 云收入存在托管重叠，"
            "Salesforce Agentforce 与 Palantir AIP 亦运行于公有云之上；以下三层仅作并列 ROI 参照。"
        ),
        "cloudAi": [
            {
                "ticker": r.get("ticker"),
                "company": r.get("company"),
                "fiscalPeriod": r.get("fiscalPeriod"),
                "annualizedUsdB": _annualized_ref(r),
                "note": r.get("yoyNote"),
                "sourceUrl": r.get("sourceUrl"),
            }
            for r in grouped["cloud_ai"]
        ],
        "saasAi": [
            {
                "ticker": r.get("ticker"),
                "company": r.get("company"),
                "fiscalPeriod": r.get("fiscalPeriod"),
                "metric": r.get("metric"),
                "value": r.get("value"),
                "unit": r.get("unit"),
                "note": r.get("yoyNote"),
                "sourceUrl": r.get("sourceUrl"),
            }
            for r in grouped["saas_ai"]
        ],
        "labArr": [
            {
                "ticker": r.get("ticker"),
                "company": r.get("company"),
                "fiscalPeriod": r.get("fiscalPeriod"),
                "annualizedUsdB": _annualized_ref(r),
                "note": r.get("yoyNote"),
                "sourceUrl": r.get("sourceUrl"),
            }
            for r in grouped["lab_arr"]
        ],
    }

    return {
        "activePriceRevisions": active_revisions,
        "appRoiLedger": {
            "sumForbidden": True,
            "count": len(roi_rows),
            "byCategory": grouped,
            "rows": roi_rows,
        },
        "macroPaybackBridge": macro_bridge,
    }


def evaluate_line_c_stance(
    c1: Dict[str, Any],
    c2: Dict[str, Any],
    c3: Dict[str, Any],
    c4: Dict[str, Any],
    *,
    deflation_waterfall: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Tier 0 · Line C Deterministic 5-State Machine + 4 KPIs + P1..P4 Pillars.

    Exact priority order:
    (1) ``VALUE_MIGRATION_TO_APP`` (``价值向应用迁移``)
    (2) ``DEMAND_AIR_POCKET`` (``需求失速·全栈防御``)
    (3) ``TOKEN_DEFLATION_SQUEEZE`` (``价格战失血·偏向硬件``)
    (4) ``INFRA_SQUEEZE_FLOOR_FORMING`` (``算力挤压·价格筑底``)
    (5) ``TRANSITIONAL_MIXED`` (``过渡观察·信号分化``)
    """
    w90 = (c1.get("windows") or {}).get("90D") or {}
    b200_90 = w90.get("b200OcpiDeltaPct")
    us3_90 = w90.get("us3GeoMeanDeltaPct")
    scissors = w90.get("scissorsRatioLatest")
    disp = w90.get("dispersion") or {}

    gm_b300_own = c2.get("shareWeightedB300OwnedGm60Pct")
    if gm_b300_own is None:
        gm_b300_own = c2.get("medianB300OwnedGm60Pct")
    gm_b300_rent = c2.get("shareWeightedB300RentalGm60Pct")
    if gm_b300_rent is None:
        gm_b300_rent = c2.get("medianB300RentalGm60Pct")
    gm_b200_rent = c2.get("shareWeightedB200RentalGm60Pct")
    if gm_b200_rent is None:
        gm_b200_rent = c2.get("medianB200RentalGm60Pct")
    fam_sum = c2.get("familySummary") or {}
    b200_fam = fam_sum.get("b200") or {}
    b300_fam = fam_sum.get("b300") or {}
    b200_fam_tag = (
        f"（仅 {b200_fam['profitableFamilyCount']}/{b200_fam['familyCount']} 个独立模型家族盈利，对应 {b200_fam['profitableSkuCount']}/{b200_fam['skuCount']} 款）"
        if b200_fam.get("familyCount") else ""
    )

    vol_4w = c3.get("volume4wVsPrior4wPct")
    latest_wk = c3.get("latestWeek") or {}
    revs = c4.get("activePriceRevisions") or {}
    hikes = int(revs.get("hikesCount") or 0)
    cuts = int(revs.get("cutsCount") or 0)
    net_rev = hikes - cuts

    # Deterministic 5-state machine in exact priority order
    if (
        isinstance(us3_90, (int, float)) and us3_90 >= -5.0
        and isinstance(b200_90, (int, float)) and b200_90 <= -5.0
        and (vol_4w is None or vol_4w >= 0.0)
    ):
        state, state_zh, state_en, tone = "VALUE_MIGRATION_TO_APP", "价值向应用迁移", "Value Migrating to Apps", "healthy"
    elif (
        isinstance(vol_4w, (int, float)) and vol_4w <= -10.0
        and ((isinstance(us3_90, (int, float)) and us3_90 <= -10.0) or (isinstance(b200_90, (int, float)) and b200_90 <= -10.0))
    ):
        state, state_zh, state_en, tone = "DEMAND_AIR_POCKET", "需求失速·全栈防御", "Demand Air Pocket · Defensive", "loosening"
    elif (
        isinstance(us3_90, (int, float)) and us3_90 <= -10.0
        and (
            (isinstance(scissors, (int, float)) and scissors >= 1.10)
            or (isinstance(gm_b300_rent, (int, float)) and gm_b300_rent < 20.0)
            or net_rev <= -10
        )
    ):
        state, state_zh, state_en, tone = "TOKEN_DEFLATION_SQUEEZE", "价格战失血·偏向硬件", "Token Deflation · Hardware-Favored", "watch"
    elif (
        isinstance(b200_90, (int, float)) and b200_90 >= 5.0
        and isinstance(us3_90, (int, float)) and us3_90 > -10.0
        and (
            (isinstance(gm_b200_rent, (int, float)) and gm_b200_rent < 35.0)
            or (isinstance(gm_b300_rent, (int, float)) and gm_b300_rent < 50.0)
            or hikes >= 3
        )
    ):
        state, state_zh, state_en, tone = "INFRA_SQUEEZE_FLOOR_FORMING", "算力挤压·价格筑底", "Infra Squeeze · Floor Forming", "intensifying"
    else:
        state, state_zh, state_en, tone = "TRANSITIONAL_MIXED", "过渡观察·信号分化", "Transitional · Mixed Signals", "watch"

    if all(isinstance(v, (int, float)) for v in (b200_90, us3_90, scissors, gm_b200_rent)):
        b200_verb = "涨" if b200_90 >= 0 else "跌"
        if isinstance(gm_b300_rent, (int, float)) and gm_b300_rent >= 0 and gm_b200_rent < 0:
            rent_clause = f"主力 B200 按需租卡流量加权毛利仍在 {gm_b200_rent:+.1f}%{b200_fam_tag}，仅新代 B300 流量加权翻正至 {gm_b300_rent:+.1f}%，存量卡仍倒逼大厂自建或换代 B300"
        elif gm_b200_rent < 0:
            rent_clause = f"头部开源模型按需租卡流量加权仍承压（B200 {gm_b200_rent:+.1f}%{b200_fam_tag}），倒逼大厂自建 B300"
        else:
            rent_clause = f"头部开源模型按需租卡流量加权已翻正（B200 {gm_b200_rent:+.1f}%{b200_fam_tag}）"
        rev_clause = "价格出现筑底迹象" if net_rev >= 0 else "降价广度仍占主导"
        summary_txt = (
            f"近 90 天 B200 算力成交价{b200_verb} {b200_90:+.1f}%，对比美国三大闭源模型成交价（{us3_90:+.1f}%，比值 {scissors:.2f} 倍）；"
            f"{rent_clause}；近 90 天基础模型 API 调价 {hikes} 涨 / {cuts} 降，{rev_clause}。"
        )
    else:
        summary_txt = "需求与推理单位经济核心指标已更新。"

    pillars = [
        {
            "id": "P1",
            "title": "价值迁移剪刀差 (90D)",
            "targetAnchor": "section-c1",
            "status": "intensifying" if (isinstance(scissors, (int, float)) and scissors >= 1.15) else "mixed",
            "headline": f"剪刀差 {scissors:.2f}x" if isinstance(scissors, (int, float)) else "—",
            "sub": f"B200 OCPI {b200_90:+.1f}% vs US3 OTPI {us3_90:+.1f}% (DeepSeek {disp.get('deepseekDeltaPct', 0):+.1f}%)" if isinstance(b200_90, (int, float)) and isinstance(us3_90, (int, float)) else "",
            "metrics": {
                "b200Ocpi90dPct": b200_90,
                "us3Otpi90dPct": us3_90,
                "scissorsRatio": scissors,
                "dispersion": disp,
            },
        },
        {
            "id": "P2",
            "title": "开源头部推理盈利 (60% 流量加权)",
            "targetAnchor": "section-c2",
            "status": "warning" if (isinstance(gm_b200_rent, (int, float)) and gm_b200_rent < 0) else "healthy",
            "headline": f"B300自建 {gm_b300_own:+.1f}%" if isinstance(gm_b300_own, (int, float)) else "—",
            "sub": f"B200外租 {gm_b200_rent:+.1f}% ({b200_fam.get('profitableFamilyCount', 0)}/{b200_fam.get('familyCount', 0)}家族) · B300外租 {gm_b300_rent:+.1f}% ({b300_fam.get('profitableFamilyCount', 0)}/{b300_fam.get('familyCount', 0)}家族)" if isinstance(gm_b300_rent, (int, float)) and isinstance(gm_b200_rent, (int, float)) else "",
            "metrics": {
                "shareWeightedB300OwnedGm60Pct": gm_b300_own,
                "shareWeightedB300RentalGm60Pct": gm_b300_rent,
                "shareWeightedB200RentalGm60Pct": gm_b200_rent,
                "medianB300OwnedGm60Pct": c2.get("medianB300OwnedGm60Pct"),
                "medianB300RentalGm60Pct": c2.get("medianB300RentalGm60Pct"),
                "medianB200RentalGm60Pct": c2.get("medianB200RentalGm60Pct"),
                "familySummary": fam_sum,
                "top9MatchedCount": c2.get("top9MatchedCount"),
            },
        },
        {
            "id": "P3",
            "title": "OpenRouter 用量 & 隐含支出带",
            "targetAnchor": "section-c3",
            "status": "strong" if (isinstance(vol_4w, (int, float)) and vol_4w >= 0) else "weak",
            "headline": f"{latest_wk.get('totalTokensT', 0):.1f}T/wk",
            "sub": f"隐含支出 ${latest_wk.get('floor15to1Cache75UsdM', 0):.1f}M–${latest_wk.get('ceiling4to1UsdM', 0):.1f}M/wk · 4W {vol_4w:+.1f}%" if isinstance(vol_4w, (int, float)) else "",
            "metrics": {
                "latestTotalTokensT": latest_wk.get("totalTokensT"),
                "latestFloorUsdM": latest_wk.get("floor15to1Cache75UsdM"),
                "latestCeilingUsdM": latest_wk.get("ceiling4to1UsdM"),
                "volume4wVsPrior4wPct": vol_4w,
            },
        },
        {
            "id": "P4",
            "title": "基础模型调价广度 (90D)",
            "targetAnchor": "section-c4",
            "status": "watch" if net_rev < 0 else "healthy",
            "headline": f"90D ↑{hikes} / ↓{cuts}",
            "sub": (
                f"净降价 {abs(net_rev)} 款 · 7日平滑 ≥3% 调价（剔除变体）"
                if net_rev < 0
                else (f"净涨价 {net_rev} 款 · 7日平滑 ≥3% 调价（剔除变体）" if net_rev > 0 else "涨降持平 · 7日平滑 ≥3% 调价")
            ),
            "metrics": {
                "hikes90d": hikes,
                "cuts90d": cuts,
                "netBreadth90d": net_rev,
            },
        },
    ]

    net_rev_sub_zh = (
        f"净降价 {abs(net_rev)} 款 · 已剔除批处理等变体"
        if net_rev < 0
        else (f"净涨价 {net_rev} 款 · 已剔除批处理等变体" if net_rev > 0 else "涨降持平 · 已剔除批处理等变体")
    )
    kpis = [
        {"id": "scissors", "label": "算力 vs Token 90天剪刀差", "value": f"{scissors:.2f} 倍" if isinstance(scissors, (int, float)) else "—", "sub": f"B200 租金 {b200_90:+.1f}% vs 美系 Token {us3_90:+.1f}%" if isinstance(b200_90, (int, float)) and isinstance(us3_90, (int, float)) else ""},
        {"id": "inf_gm", "label": "热榜模型推理毛利 (自建 B300)", "value": f"{gm_b300_own:+.1f}%" if isinstance(gm_b300_own, (int, float)) else "—", "sub": f"租卡外跑 B300 {gm_b300_rent:+.1f}% · 覆盖 {c2.get('top9MatchedCount', 0)}/9 热榜" if isinstance(gm_b300_rent, (int, float)) else ""},
        {"id": "or_spend", "label": f"OpenRouter 周消耗量 ({latest_wk.get('date', '')})", "value": f"{latest_wk.get('totalTokensT', 0):.1f}T", "sub": f"估算周支出 ${latest_wk.get('floor15to1Cache75UsdM', 0):.1f}M–${latest_wk.get('ceiling4to1UsdM', 0):.1f}M"},
        {"id": "price_revs", "label": "近90天基础模型 API 调价", "value": f"{hikes} 涨 / {cuts} 降", "sub": net_rev_sub_zh},
    ]

    from engine.v5_market import classify_deflation_driver

    dd = classify_deflation_driver(state, deflation_waterfall, volume_4w_pct=vol_4w, window="52W")
    if dd.get("stateZhOverride"):
        state_zh = dd["stateZhOverride"]
    if dd.get("stateEnOverride"):
        state_en = dd["stateEnOverride"]

    return {
        "state": state,
        "stateZh": state_zh,
        "stateEn": state_en,
        "tone": tone,
        "summary": summary_txt,
        "deflationDriver": dd.get("deflationDriver"),
        "deflationDriverCode": dd.get("driverCode"),
        "deflationDriverSummary": dd.get("deflationDriverSummary"),
        "deflationDriverSummaryEn": dd.get("deflationDriverSummaryEn"),
        "expenditure8wDeltaPct": dd.get("expenditure8wDeltaPct"),
        "kpis": kpis,
        "pillars": pillars,
    }


# ── Schema v5 Canonical Wiring Orchestrators (Track A/B/C) ────────────────────


def build_line_a_v5_extensions(
    credit_raw: Optional[Dict[str, Any]],
    epoch_dc_raw: Optional[Dict[str, Any]],
    sec_supply_raw: Optional[Dict[str, Any]],
    eia_permitting_raw: Optional[Dict[str, Any]] = None,
    memory_prices_raw: Optional[Dict[str, Any]] = None,
    memory_archive_raw: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Assemble additive v5 Line A analytics from ``v5_capital_cycle`` and ``v5_market``."""
    from engine.v5_capital_cycle import (
        build_a3_grid_permitting,
        build_a4_bullwhip_tab,
        build_grid_starts_momentum,
    )
    from engine.v5_market import (
        build_a6_memory_price_desk,
        build_s2_memory_spread_audit,
        build_s3_physical_friction,
    )

    grid_starts = build_grid_starts_momentum(credit_raw, epoch_dc_raw)
    bullwhip = build_a4_bullwhip_tab(sec_supply_raw)
    power_seq_3m = (((grid_starts.get("censusMomentum") or {}).get("power") or {}).get("seq3m3mPct"))
    epoch_drift_delta = (grid_starts.get("epochDrift") or {}).get("netFixedQuarterDeltaGw")
    a3_permitting = build_a3_grid_permitting(
        eia_permitting_raw,
        epoch_drift_net_delta_gw=epoch_drift_delta,
    )
    phys_friction = build_s3_physical_friction(
        epoch_dc_raw=epoch_dc_raw,
        credit_financing_raw=credit_raw,
        power_seq3m3m_pct=power_seq_3m,
    )
    mem_audit = build_s2_memory_spread_audit(
        sec_supply_chain_raw=sec_supply_raw,
        credit_financing_raw=credit_raw,
    )
    a6_memory_desk = build_a6_memory_price_desk(
        memory_prices_raw=memory_prices_raw,
        archive_history=memory_archive_raw,
    )
    return {
        "gridStartsMomentum": grid_starts,
        "a3GridPermitting": a3_permitting,
        "bullwhipTab": bullwhip,
        "a3PhysicalFriction": phys_friction,
        "a4MemorySpreadAudit": mem_audit,
        "a6MemoryPriceDesk": a6_memory_desk,
    }


def build_line_b_v5_extensions(
    capex_raw: Optional[Dict[str, Any]],
    b1_desk: Optional[Dict[str, Any]],
    b2_basis: Optional[Dict[str, Any]],
    c2_profitability: Optional[Dict[str, Any]],
    inferencex_raw: Optional[Dict[str, Any]],
    ledger_raw: Optional[Dict[str, Any]],
    epoch_dc_raw: Optional[Dict[str, Any]],
    *,
    as_of_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Assemble additive v5 Line B analytics from ``v5_capital_cycle`` and ``v5_market``."""
    from engine.v5_capital_cycle import build_depreciation_cliff, build_vintage_cannibalization
    from engine.v5_market import build_b5_role_flips

    depreciation_cliff = build_depreciation_cliff(
        capex_raw,
        manual_events=(capex_raw or {}).get("officialEvents"),
    )
    vintage_cannibalization = build_vintage_cannibalization(
        b1_desk,
        c2_profitability=c2_profitability,
        inferencex_raw=inferencex_raw,
        ledger_raw=ledger_raw,
        b2_basis=b2_basis,
        as_of_date=as_of_date,
    )
    b5_role_flips = build_b5_role_flips(
        epoch_dc_raw=epoch_dc_raw,
        as_of_date=as_of_date,
    )
    return {
        "depreciationCliff": depreciation_cliff,
        "vintageCannibalization": vintage_cannibalization,
        "b5RoleFlips": b5_role_flips,
    }


def build_line_c_v5_extensions(
    cost_index_raw: Optional[Dict[str, Any]],
    ledger_raw: Optional[Dict[str, Any]],
    reference_raw: Optional[Dict[str, Any]],
    c3_spend_barbell: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Assemble additive v5 Line C analytics from ``v5_market``."""
    from engine.v5_market import (
        build_c4d_vc_funding_tide,
        build_implied_spend_momentum,
        build_token_deflation_waterfall,
    )

    waterfall = build_token_deflation_waterfall(
        cost_index_raw or {},
        ledger_raw or {},
        reference_indices_raw=reference_raw,
    )
    spend_momentum = build_implied_spend_momentum(
        cost_index_raw=cost_index_raw,
        ledger_raw=ledger_raw,
        line_c_spend_barbell=c3_spend_barbell,
    )
    vc_tide = build_c4d_vc_funding_tide(line_c_spend_barbell=c3_spend_barbell)
    return {
        "c3DeflationWaterfall": waterfall,
        "impliedSpendMomentum": spend_momentum,
        "c4dVcFundingTide": vc_tide,
    }


def build_sandbox_v5_extensions(
    *,
    sec_supply_chain_raw: Optional[Dict[str, Any]],
    taiwan_supply_raw: Optional[Dict[str, Any]],
    line_a: Optional[Dict[str, Any]],
    line_b: Optional[Dict[str, Any]],
    line_c: Optional[Dict[str, Any]],
    capex_raw: Optional[Dict[str, Any]],
    as_of_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Assemble additive v5 Sandbox cross-line S1 matrix & S4 earnings falsification scorecard."""
    from engine.v5_market import (
        build_s1_scarcity_transfer_matrix,
        build_s4_earnings_falsification_scorecard,
    )

    memory_audit = (line_a or {}).get("a4MemorySpreadAudit")
    scarcity_matrix = build_s1_scarcity_transfer_matrix(
        sec_supply_chain_raw=sec_supply_chain_raw,
        taiwan_supply_raw=taiwan_supply_raw,
        line_a=line_a,
        line_b=line_b,
        line_c=line_c,
        capex_raw=capex_raw,
        memory_audit=memory_audit,
    )
    scorecard = build_s4_earnings_falsification_scorecard(
        line_a=line_a,
        line_b=line_b,
        sec_supply_chain_raw=sec_supply_chain_raw,
        capex_raw=capex_raw,
        b5_role_flips=(line_b or {}).get("b5RoleFlips"),
        as_of_date=as_of_date,
    )
    return {
        "scarcityTransferMatrix": scarcity_matrix,
        "earningsFalsificationScorecard": scorecard,
    }


def build_summary_dual_horizon(
    *,
    line_a: Optional[Dict[str, Any]],
    line_b: Optional[Dict[str, Any]],
    line_c: Optional[Dict[str, Any]],
    summary: Optional[Dict[str, Any]],
    neocloud_rows: Optional[Sequence[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Assemble read-only ``summary.dualHorizon`` (D1 compass + forwardCurveCounterCheck)."""
    from engine.v5_capital_cycle import build_dual_horizon_compass

    fwd_check = ((line_b or {}).get("b2Basis") or {}).get("termStructureCheck")
    return build_dual_horizon_compass(
        line_a=line_a,
        line_b=line_b,
        line_c=line_c,
        summary=summary,
        grid_starts_momentum=(line_a or {}).get("gridStartsMomentum"),
        depreciation_cliff=(line_b or {}).get("depreciationCliff"),
        forward_curve_counter_check=fwd_check,
        neocloud_rows=neocloud_rows,
    )
