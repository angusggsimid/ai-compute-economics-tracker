#!/usr/bin/env python3
"""Fetch quarterly SEC EDGAR XBRL debt, CAPEX, OCF, and interest metrics for listed Neoclouds.

Tracked quarterly 10-Q/10-K filers (strictly separated from Big-4 Hyperscalers):
- CRWV (CoreWeave, Inc.)
- IREN (IREN Ltd)
- APLD (Applied Digital Corp.)
- CORZ (Core Scientific, Inc.)

Non-blocking informational source. Never mixes period lengths when computing CAPEX/OCF.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = ROOT / "tracker_data" / "backfills" / "neocloud_debt.json"
USER_AGENT = "AIComputeEconomicsTracker/1.0 research@aicomputeecon.local"

PEERS = [
    {"ticker": "CRWV", "name": "CoreWeave", "cik": "0001769628", "role": "Pure-Play AI Neocloud"},
    {"ticker": "IREN", "name": "IREN", "cik": "0001878848", "role": "AI Cloud & Power Infra"},
    {"ticker": "APLD", "name": "Applied Digital", "cik": "0001144879", "role": "AI Factory Hosting"},
    {"ticker": "CORZ", "name": "Core Scientific", "cik": "0001839341", "role": "HPC / AI Hosting"},
]

OMITTED_PEERS = [
    {
        "ticker": "NBIS",
        "name": "Nebius Group",
        "reason": "外籍发行人仅披露年度 20-F，无季度 XBRL 财报，不强行插值。",
    },
    {
        "ticker": "PRIVATE",
        "name": "Lambda / Crusoe / Together",
        "reason": "非上市公司，无 SEC 公开 XBRL 债务与现金流披露。",
    },
]

DEBT_TAGS = [
    "DebtInstrumentCarryingAmount",
    "LongTermDebt",
    "LongTermDebtAndCapitalLeaseObligations",
]
DEBT_CURR_TAGS = ["LongTermDebtCurrent", "NotesPayableCurrent", "ShortTermBorrowings"]
DEBT_NONCURR_TAGS = ["LongTermDebtNoncurrent", "LongTermNotesPayable", "LongTermDebtAndCapitalLeaseObligations"]
MATURITY_12M_TAGS = [
    "LongTermDebtMaturitiesRepaymentsOfPrincipalInNextTwelveMonths",
    "LongTermDebtCurrent",
    "NotesPayableCurrent",
]
CAPEX_TAGS = [
    "PaymentsToAcquirePropertyPlantAndEquipment",
    "PaymentsToAcquireProductiveAssets",
]
OCF_TAGS = ["NetCashProvidedByUsedInOperatingActivities"]
INTEREST_TAGS = ["InterestExpenseDebt", "InterestExpense", "InterestPaidNet"]
REV_TAGS = [
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "Revenues",
    "SalesRevenueNet",
]


def _fetch_companyfacts(cik: str) -> dict[str, Any]:
    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _usd_facts(us_gaap: dict[str, Any], tags: list[str]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for priority, tag in enumerate(tags):
        unit_rows = ((us_gaap.get(tag) or {}).get("units") or {}).get("USD") or []
        for r in unit_rows:
            if r.get("form") not in ("10-Q", "10-K", "20-F"):
                continue
            val = r.get("val")
            end = str(r.get("end") or "")
            if not isinstance(val, (int, float)) or end < "2024-01-01":
                continue
            rows.append({**r, "_tag": tag, "_prio": priority})
    return rows


def _latest_instant(us_gaap: dict[str, Any], tags: list[str]) -> dict[str, Any] | None:
    facts = [r for r in _usd_facts(us_gaap, tags) if not r.get("start")]
    if not facts:
        return None
    # Prefer latest period end, then tag priority, then latest filing date
    best_end = max(str(r.get("end") or "") for r in facts)
    cands = [r for r in facts if str(r.get("end") or "") == best_end]
    cands.sort(key=lambda r: (r["_prio"], str(r.get("filed") or "")), reverse=False)
    # Within best priority, pick latest filed
    best_prio = cands[0]["_prio"]
    same_prio = [r for r in cands if r["_prio"] == best_prio]
    same_prio.sort(key=lambda r: str(r.get("filed") or ""))
    return same_prio[-1]


def _duration_days(row: dict[str, Any]) -> int | None:
    s = str(row.get("start") or "")
    e = str(row.get("end") or "")
    if not s or not e:
        return None
    try:
        return (datetime.fromisoformat(e) - datetime.fromisoformat(s)).days
    except ValueError:
        return None


def _latest_flow(us_gaap: dict[str, Any], tags: list[str]) -> dict[str, Any] | None:
    facts = [r for r in _usd_facts(us_gaap, tags) if r.get("start") and r.get("end")]
    if not facts:
        return None
    best_end = max(str(r.get("end") or "") for r in facts)
    cands = [r for r in facts if str(r.get("end") or "") == best_end]
    # Prefer longest YTD/annual period at that latest end (9M/12M smoother than noisy single quarter),
    # or single quarter if that's all that exists; keep exact start/end for matched ratio calculation.
    best_prio = min(r["_prio"] for r in cands)
    cands = [r for r in cands if r["_prio"] == best_prio]
    cands.sort(key=lambda r: (_duration_days(r) or 0, str(r.get("filed") or "")))
    return cands[-1]


def _matching_flow(us_gaap: dict[str, Any], tags: list[str], start: str, end: str) -> dict[str, Any] | None:
    facts = [
        r for r in _usd_facts(us_gaap, tags)
        if str(r.get("start") or "") == start and str(r.get("end") or "") == end
    ]
    if not facts:
        return None
    best_prio = min(r["_prio"] for r in facts)
    cands = [r for r in facts if r["_prio"] == best_prio]
    cands.sort(key=lambda r: str(r.get("filed") or ""))
    return cands[-1]


def _period_label(start: str, end: str) -> str:
    days = _duration_days({"start": start, "end": end}) or 0
    if 75 <= days <= 105:
        return "单季"
    if 160 <= days <= 200:
        return "6M YTD"
    if 250 <= days <= 290:
        return "9M YTD"
    if 340 <= days <= 380:
        return "12M 财年"
    return f"{days}D"


def extract_peer_record(peer: dict[str, str], facts: dict[str, Any]) -> dict[str, Any]:
    us_gaap = (facts.get("facts") or {}).get("us-gaap") or {}
    debt = _latest_instant(us_gaap, DEBT_TAGS)
    if debt is None:
        curr = _latest_instant(us_gaap, DEBT_CURR_TAGS)
        noncurr = _latest_instant(us_gaap, DEBT_NONCURR_TAGS)
        if curr and noncurr and curr.get("end") == noncurr.get("end"):
            debt = {
                "val": float(curr["val"]) + float(noncurr["val"]),
                "end": curr["end"],
                "form": curr.get("form"),
                "filed": curr.get("filed"),
                "_tag": f"{curr['_tag']}+{noncurr['_tag']}",
            }
        elif noncurr:
            debt = noncurr

    mat12 = _latest_instant(us_gaap, MATURITY_12M_TAGS)
    capex = _latest_flow(us_gaap, CAPEX_TAGS)
    ocf = None
    interest = None
    revenue = None
    if capex and capex.get("start") and capex.get("end"):
        ocf = _matching_flow(us_gaap, OCF_TAGS, str(capex["start"]), str(capex["end"]))
        interest = _matching_flow(us_gaap, INTEREST_TAGS, str(capex["start"]), str(capex["end"]))
        revenue = _matching_flow(us_gaap, REV_TAGS, str(capex["start"]), str(capex["end"]))
    if ocf is None:
        ocf = _latest_flow(us_gaap, OCF_TAGS)
    if interest is None:
        interest = _latest_flow(us_gaap, INTEREST_TAGS)
    if revenue is None:
        revenue = _latest_flow(us_gaap, REV_TAGS)

    capex_b = round(abs(float(capex["val"])) / 1e9, 3) if capex else None
    ocf_b = round(float(ocf["val"]) / 1e9, 3) if ocf else None
    debt_b = round(float(debt["val"]) / 1e9, 3) if debt else None
    mat12_b = round(float(mat12["val"]) / 1e9, 3) if mat12 else None
    interest_b = round(abs(float(interest["val"])) / 1e9, 3) if interest else None
    rev_b = round(float(revenue["val"]) / 1e9, 3) if revenue else None

    same_period = bool(
        capex and ocf and capex.get("start") == ocf.get("start") and capex.get("end") == ocf.get("end")
    )
    capex_to_ocf = None
    if same_period and capex_b is not None and ocf_b is not None and ocf_b > 0:
        capex_to_ocf = round(capex_b / ocf_b, 2)

    period_span = (
        f"{capex.get('start')}–{capex.get('end')} ({_period_label(str(capex.get('start')), str(capex.get('end')))})"
        if capex and capex.get("start")
        else (str(debt.get("end")) if debt else "—")
    )
    return {
        "ticker": peer["ticker"],
        "name": peer["name"],
        "role": peer["role"],
        "cik": peer["cik"],
        "asOf": str((debt or capex or {}).get("end") or ""),
        "form": str((debt or capex or {}).get("form") or ""),
        "filed": str((debt or capex or {}).get("filed") or ""),
        "flowPeriod": period_span,
        "totalDebtB": debt_b,
        "debtTag": debt.get("_tag") if debt else None,
        "maturity12mB": mat12_b,
        "capexB": capex_b,
        "ocfB": ocf_b,
        "capexToOcfX": capex_to_ocf,
        "interestB": interest_b,
        "revenueB": rev_b,
        "sourceUrl": f"https://www.sec.gov/edgar/browse/?CIK={peer['cik']}",
    }


def _load_existing() -> dict[str, Any]:
    if not OUTPUT_PATH.exists():
        return {}
    try:
        return json.loads(OUTPUT_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def main() -> int:
    fetched_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    prev = _load_existing()
    prev_by_ticker = {r.get("ticker"): r for r in (prev.get("peers") or []) if isinstance(r, dict)}

    records: list[dict[str, Any]] = []
    quality: list[dict[str, str]] = []
    fresh = 0
    for idx, peer in enumerate(PEERS):
        if idx > 0:
            time.sleep(0.25)  # Polite SEC EDGAR rate limit
        try:
            facts = _fetch_companyfacts(peer["cik"])
            rec = extract_peer_record(peer, facts)
            records.append(rec)
            fresh += 1
        except Exception as exc:
            quality.append({"source": peer["ticker"], "status": "failed", "message": str(exc)})
            if peer["ticker"] in prev_by_ticker:
                records.append(prev_by_ticker[peer["ticker"]])

    if fresh == len(PEERS):
        status = "fresh"
    elif fresh > 0:
        status = "partial"
    elif records:
        status = "current_for_frequency"
    else:
        status = "failed"

    last_dates = [r["asOf"] for r in records if r.get("asOf")]
    payload = {
        "fetchedAt": fetched_at,
        "refreshStatus": status,
        "publishable": True,
        "blocking": False,
        "lastDataDate": max(last_dates) if last_dates else None,
        "peers": records,
        "omittedPeers": OMITTED_PEERS,
        "quality": quality,
        "notes": [
            "SEC EDGAR 公开 XBRL CompanyFacts（10-Q/10-K）；仅覆盖美股季报算力云/托管运营商。",
            "严禁与 Big-4 云厂商 CAPEX/债务直接加总；各家财年区间不同，CAPEX/OCF 仅在严格同起止区间内计算。",
        ],
    }
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUTPUT_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(OUTPUT_PATH)

    print(
        json.dumps(
            {
                "output": str(OUTPUT_PATH),
                "refreshStatus": status,
                "publishable": True,
                "blocking": False,
                "peerCount": len(records),
                "lastDataDate": payload["lastDataDate"],
                "failedSources": quality,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
