#!/usr/bin/env python3
"""Collect U.S. EIA Form EIA-860M (Permitting & Slippage) and EIA-861M (State Load & Price).

100% free, zero-API-key, zero-WAF official government monthly static workbooks:
- EIA-860M: https://www.eia.gov/electricity/data/eia860m/
  * Permitting & construction funnel across US, Top-5 AI DC states (TX/VA/OH/AZ/GA),
    and core grid operators (ERCO/PJM/MISO/SOCO), split by fuel (Gas/Battery/Solar/Nuclear/Other).
  * Longitudinal 12M YoY matched (Plant ID, Generator ID) slippage, cancellations,
    and (L) approvals-pending stickiness, plus 24M planned natural gas boom.
- EIA-861M: https://www.eia.gov/electricity/data/eia861m/xls/sales_revenue.xlsx
  * Trailing 12-month YoY Commercial load growth and Commercial/Industrial electricity price
    inflation across US and Top-5 AI DC states (eliminating single-month weather noise).

Uses Python 3.12 stdlib only (zipfile + xml.etree.ElementTree + curl) — zero extra packages.
Preserves last-known-good JSON output if EIA is temporarily unreachable.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = ROOT / "tracker_data" / "backfills" / "eia_grid_permitting.json"

EIA_860M_INDEX_URL = "https://www.eia.gov/electricity/data/eia860m/"
EIA_861M_XLSX_URL = "https://www.eia.gov/electricity/data/eia861m/xls/sales_revenue.xlsx"
USER_AGENT = "AIComputeEconomicsTracker/1.0 (+https://github.com/angusggsimid/ai-compute-economics-tracker)"

MONTH_NAME_TO_NUM = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}

TOP5_AI_STATES = ["TX", "VA", "OH", "AZ", "GA"]
TOP5_STATE_META = {
    "TX": {"nameZh": "德州", "nameEn": "Texas", "grid": "ERCOT"},
    "VA": {"nameZh": "弗吉尼亚", "nameEn": "Virginia", "grid": "PJM"},
    "OH": {"nameZh": "俄亥俄", "nameEn": "Ohio", "grid": "PJM"},
    "AZ": {"nameZh": "亚利桑那", "nameEn": "Arizona", "grid": "WECC/AZPS"},
    "GA": {"nameZh": "佐治亚", "nameEn": "Georgia", "grid": "SOCO"},
}
CORE_BAS = ["ERCO", "PJM", "MISO", "SOCO"]
BA_META = {
    "ERCO": {"label": "ERCOT", "regionZh": "德州电网", "regionEn": "Texas"},
    "PJM": {"label": "PJM", "regionZh": "大西洋中北部（含VA/OH）", "regionEn": "Mid-Atlantic (VA/OH)"},
    "MISO": {"label": "MISO", "regionZh": "中西部电网", "regionEn": "Midwest"},
    "SOCO": {"label": "SOCO", "regionZh": "南方电力（含GA）", "regionEn": "Southern / GA"},
}

S_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"

PRE_CONST_CODES = {"P", "L"}
APPROVED_CODES = {"T"}
IN_CONST_CODES = {"U", "V", "TS"}


def _curl_download(url: str, timeout: int = 45) -> tuple[int, str, bytes]:
    """Download URL via curl and return (http_code, content_type, body_bytes)."""
    with tempfile.NamedTemporaryFile(delete=False) as tf:
        tmp_path = Path(tf.name)
    try:
        proc = subprocess.run(
            [
                "curl",
                "-sSL",
                "--max-time",
                str(timeout),
                "-H",
                f"User-Agent: {USER_AGENT}",
                "-o",
                str(tmp_path),
                "-w",
                "%{http_code}\n%{content_type}",
                url,
            ],
            capture_output=True,
            text=True,
            timeout=timeout + 15,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"curl exit {proc.returncode} for {url}: {proc.stderr[:200]}")
        lines = proc.stdout.strip().splitlines()
        code = int(lines[0]) if lines and lines[0].isdigit() else 0
        ctype = lines[1].lower() if len(lines) > 1 else ""
        data = tmp_path.read_bytes()
        return code, ctype, data
    finally:
        tmp_path.unlink(missing_ok=True)


def _is_valid_xlsx(code: int, ctype: str, data: bytes, min_bytes: int = 500_000) -> bool:
    if code != 200 or len(data) < min_bytes:
        return False
    if not data.startswith(b"PK\x03\x04"):
        return False
    if ctype and ("spreadsheetml" not in ctype and "octet-stream" not in ctype and "zip" not in ctype):
        return False
    return True


def _load_shared_strings(zf: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in zf.namelist():
        return []
    sst: list[str] = []
    with zf.open("xl/sharedStrings.xml") as f:
        for _, elem in ET.iterparse(f, events=("end",)):
            if elem.tag == f"{S_NS}si":
                sst.append("".join(t.text or "" for t in elem.iter(f"{S_NS}t")))
                elem.clear()
    return sst


def _sheet_targets(zf: zipfile.ZipFile) -> dict[str, str]:
    wb = ET.fromstring(zf.read("xl/workbook.xml"))
    rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
    rmap = {el.attrib["Id"]: el.attrib["Target"] for el in rels}
    targets: dict[str, str] = {}
    for el in wb.findall(f".//{S_NS}sheet"):
        name = el.attrib.get("name", "")
        rid = el.attrib.get(f"{R_NS}id", "")
        if name and rid in rmap:
            tgt = rmap[rid].lstrip("/")
            if not tgt.startswith("xl/"):
                tgt = f"xl/{tgt}"
            targets[name] = tgt
    return targets


def _iter_sheet_rows(zf: zipfile.ZipFile, target: str, sst: list[str]):
    """Stream rows from an XLSX worksheet as {col_letter: str_value}."""
    with zf.open(target) as f:
        for _, elem in ET.iterparse(f, events=("end",)):
            if elem.tag == f"{S_NS}row":
                row: dict[str, str] = {}
                for c in elem:
                    ref = c.attrib.get("r", "")
                    col = "".join(ch for ch in ref if ch.isalpha())
                    if not col:
                        continue
                    t = c.attrib.get("t", "")
                    if t == "inlineStr":
                        val = "".join(x.text or "" for x in c.iter(f"{S_NS}t"))
                    else:
                        v = c.find(f"{S_NS}v")
                        val = v.text if (v is not None and v.text is not None) else ""
                        if t == "s" and val != "":
                            idx = int(val)
                            val = sst[idx] if 0 <= idx < len(sst) else ""
                    row[col] = val
                if row:
                    yield row
                elem.clear()


def _parse_float(val: Any) -> float | None:
    if val is None:
        return None
    s = str(val).strip().replace(",", "")
    if not s or s in {".", "-", "N/A", "NM", "NA"}:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _parse_int(val: Any) -> int | None:
    f = _parse_float(val)
    return int(round(f)) if f is not None else None


def _extract_status_code(raw: str) -> str:
    s = (raw or "").strip()
    m = re.match(r"^\(([A-Z]{1,3})\)", s)
    if m:
        return m.group(1)
    m2 = re.match(r"^([A-Z]{1,3})\b", s)
    return m2.group(1) if m2 else ""


def _classify_fuel(technology: str, energy_source: str) -> str:
    tech = (technology or "").lower()
    src = (energy_source or "").strip().upper()
    if "nuclear" in tech or src == "NUC":
        return "nuclear"
    if "natural gas" in tech or src == "NG":
        return "gas"
    if "battery" in tech or "energy storage" in tech or "pumped storage" in tech or src in {"MWH", "BA"}:
        return "battery"
    if "solar" in tech or src == "SUN":
        return "solar"
    return "other"


def _discover_860m_links() -> list[tuple[int, int, str]]:
    code, _, body = _curl_download(EIA_860M_INDEX_URL, timeout=25)
    if code != 200:
        raise RuntimeError(f"EIA-860M index returned HTTP {code}")
    html = body.decode("utf-8", errors="replace")
    found: dict[tuple[int, int], str] = {}
    for href in re.findall(r'href="([^"]*generator\d{4}\.xlsx)"', html, re.I):
        m = re.search(r"([a-z]+)_generator(\d{4})\.xlsx$", href, re.I)
        if not m:
            continue
        mon = MONTH_NAME_TO_NUM.get(m.group(1).lower())
        yr = int(m.group(2))
        if not mon:
            continue
        full_url = urljoin(EIA_860M_INDEX_URL, href)
        # Prefer /xls/ over /archive/xls/ if both somehow appear
        key = (yr, mon)
        if key not in found or "/archive/" not in full_url:
            found[key] = full_url
    ordered = sorted(((yr, mon, url) for (yr, mon), url in found.items()), reverse=True)
    if not ordered:
        raise RuntimeError("No EIA-860M .xlsx links found on index page")
    return ordered


def _parse_860m_sheet_records(zf: zipfile.ZipFile, target: str, sst: list[str]) -> list[dict[str, Any]]:
    col_map: dict[str, str] = {}
    records: list[dict[str, Any]] = []
    for row in _iter_sheet_rows(zf, target, sst):
        if not col_map:
            vals = {v.strip(): k for k, v in row.items() if v and v.strip()}
            if "Plant ID" in vals and "Generator ID" in vals:
                for col, hdr in row.items():
                    h = " ".join((hdr or "").split()).lower()
                    if h == "plant id":
                        col_map["plant_id"] = col
                    elif h == "generator id":
                        col_map["gen_id"] = col
                    elif h == "plant state":
                        col_map["state"] = col
                    elif h == "balancing authority code":
                        col_map["ba"] = col
                    elif "nameplate capacity" in h:
                        col_map["mw"] = col
                    elif h == "technology":
                        col_map["tech"] = col
                    elif h == "energy source code":
                        col_map["src"] = col
                    elif h == "planned operation month":
                        col_map["pmon"] = col
                    elif h == "planned operation year":
                        col_map["pyr"] = col
                    elif h == "status":
                        col_map["status"] = col
            continue

        pid = (row.get(col_map.get("plant_id", ""), "") or "").strip()
        gid = (row.get(col_map.get("gen_id", ""), "") or "").strip()
        mw = _parse_float(row.get(col_map.get("mw", ""), ""))
        if not pid or not gid or mw is None or mw <= 0:
            continue
        # Strip trailing .0 from numeric plant IDs
        if re.fullmatch(r"\d+\.0+", pid):
            pid = pid.split(".", 1)[0]
        state = (row.get(col_map.get("state", ""), "") or "").strip().upper()
        ba = (row.get(col_map.get("ba", ""), "") or "").strip().upper()
        tech = (row.get(col_map.get("tech", ""), "") or "").strip()
        src = (row.get(col_map.get("src", ""), "") or "").strip()
        status = _extract_status_code(row.get(col_map.get("status", ""), ""))
        pyr = _parse_int(row.get(col_map.get("pyr", ""), ""))
        pmon = _parse_int(row.get(col_map.get("pmon", ""), ""))
        cod_idx = (pyr * 12 + pmon) if (pyr and pmon and 1 <= pmon <= 12) else None
        records.append(
            {
                "key": f"{pid}::{gid}",
                "state": state,
                "ba": ba,
                "mw": mw,
                "fuel": _classify_fuel(tech, src),
                "status": status,
                "codIdx": cod_idx,
                "codYear": pyr,
            }
        )
    return records


def _parse_860m_workbook(raw_bytes: bytes, include_canceled: bool = False) -> dict[str, list[dict[str, Any]]]:
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        sst = _load_shared_strings(zf)
        targets = _sheet_targets(zf)
        if "Planned" not in targets:
            raise RuntimeError(f"EIA-860M missing 'Planned' sheet; found {list(targets)}")
        out = {"planned": _parse_860m_sheet_records(zf, targets["Planned"], sst)}
        if include_canceled and "Canceled or Postponed" in targets:
            out["canceled"] = _parse_860m_sheet_records(zf, targets["Canceled or Postponed"], sst)
        else:
            out["canceled"] = []
        return out


def _aggregate_funnel(records: list[dict[str, Any]]) -> dict[str, Any]:
    total_mw = 0.0
    stages = defaultdict(float)
    by_fuel: dict[str, dict[str, float]] = {
        f: {"totalMw": 0.0, "preConstMw": 0.0, "approvedMw": 0.0, "inConstMw": 0.0}
        for f in ("gas", "battery", "solar", "nuclear", "other")
    }
    gas_cod = defaultdict(float)

    for r in records:
        mw = r["mw"]
        st = r["status"]
        fuel = r["fuel"]
        total_mw += mw
        stages[st] += mw
        bf = by_fuel[fuel]
        bf["totalMw"] += mw
        if st in PRE_CONST_CODES:
            bf["preConstMw"] += mw
        elif st in APPROVED_CODES:
            bf["approvedMw"] += mw
        elif st in IN_CONST_CODES:
            bf["inConstMw"] += mw
        if fuel == "gas" and r["codYear"]:
            yr = r["codYear"]
            bkt = str(yr) if yr <= 2029 else "2030+"
            gas_cod[bkt] += mw

    pre_mw = stages["P"] + stages["L"]
    app_mw = stages["T"]
    con_mw = stages["U"] + stages["V"] + stages["TS"]
    firm_mw = by_fuel["gas"]["totalMw"] + by_fuel["battery"]["totalMw"] + by_fuel["nuclear"]["totalMw"]

    def _gw(x: float) -> float:
        return round(x / 1000.0, 2)

    def _pct(num: float, den: float) -> float | None:
        return round(num / den * 100.0, 1) if den > 0 else None

    fuel_rows = []
    for fk in ("gas", "battery", "solar", "nuclear"):
        bf = by_fuel[fk]
        t = bf["totalMw"]
        fuel_rows.append(
            {
                "fuel": fk,
                "totalGw": _gw(t),
                "preConstGw": _gw(bf["preConstMw"]),
                "approvedGw": _gw(bf["approvedMw"]),
                "inConstGw": _gw(bf["inConstMw"]),
                "preConstPct": _pct(bf["preConstMw"], t),
                "approvedPct": _pct(bf["approvedMw"], t),
                "inConstPct": _pct(bf["inConstMw"], t),
            }
        )

    return {
        "plannedTotalGw": _gw(total_mw),
        "pNotInitiatedGw": _gw(stages["P"]),
        "lApprovalsPendingGw": _gw(stages["L"]),
        "tApprovedNotStartedGw": _gw(stages["T"]),
        "uConstLe50Gw": _gw(stages["U"]),
        "vConstGt50Gw": _gw(stages["V"]),
        "tsTestingGw": _gw(stages["TS"]),
        "preConstGw": _gw(pre_mw),
        "approvedGw": _gw(app_mw),
        "inConstGw": _gw(con_mw),
        "preConstPct": _pct(pre_mw, total_mw),
        "approvedPct": _pct(app_mw, total_mw),
        "inConstPct": _pct(con_mw, total_mw),
        "firmTotalGw": _gw(firm_mw),
        "firmSharePct": _pct(firm_mw, total_mw),
        "gasTotalGw": _gw(by_fuel["gas"]["totalMw"]),
        "gasPreConstPct": _pct(by_fuel["gas"]["preConstMw"], by_fuel["gas"]["totalMw"]),
        "gasInConstPct": _pct(by_fuel["gas"]["inConstMw"], by_fuel["gas"]["totalMw"]),
        "batteryTotalGw": _gw(by_fuel["battery"]["totalMw"]),
        "nuclearTotalGw": _gw(by_fuel["nuclear"]["totalMw"]),
        "solarTotalGw": _gw(by_fuel["solar"]["totalMw"]),
        "fuelFunnel": fuel_rows,
        "gasCodScheduleGw": {k: _gw(v) for k, v in sorted(gas_cod.items())},
    }


def _compute_slippage(
    prior_planned: list[dict[str, Any]],
    cur_planned: list[dict[str, Any]],
    cur_canceled: list[dict[str, Any]],
    predicate,
) -> dict[str, Any]:
    cur_map = {r["key"]: r for r in cur_planned}
    canc_keys = {r["key"] for r in cur_canceled}

    matched_mw = 0.0
    delayed_mw = 0.0
    weighted_net_months = 0.0
    weighted_delayed_months = 0.0
    newly_canceled_mw = 0.0
    prior_l_matched_mw = 0.0
    prior_l_still_stuck_mw = 0.0

    for pr in prior_planned:
        if not predicate(pr):
            continue
        k = pr["key"]
        mw = pr["mw"]
        if k in cur_map:
            cr = cur_map[k]
            if pr["codIdx"] is not None and cr["codIdx"] is not None:
                diff = cr["codIdx"] - pr["codIdx"]
                matched_mw += mw
                weighted_net_months += diff * mw
                if diff > 0:
                    delayed_mw += mw
                    weighted_delayed_months += diff * mw
            if pr["status"] == "L":
                prior_l_matched_mw += mw
                if cr["status"] in {"L", "P"}:
                    prior_l_still_stuck_mw += mw
        elif k in canc_keys:
            newly_canceled_mw += mw

    return {
        "matchedGw": round(matched_mw / 1000.0, 2),
        "delayedGw": round(delayed_mw / 1000.0, 2),
        "delayedPct": round(delayed_mw / matched_mw * 100.0, 1) if matched_mw > 0 else None,
        "netSlipMonths": round(weighted_net_months / matched_mw, 2) if matched_mw > 0 else None,
        "delayedAvgMonths": round(weighted_delayed_months / delayed_mw, 1) if delayed_mw > 0 else None,
        "newlyCanceledGw": round(newly_canceled_mw / 1000.0, 2),
        "lStillStuckPct": round(prior_l_still_stuck_mw / prior_l_matched_mw * 100.0, 1)
        if prior_l_matched_mw > 0
        else None,
    }


def _collect_861m() -> dict[str, Any]:
    code, ctype, raw = _curl_download(EIA_861M_XLSX_URL, timeout=45)
    if not _is_valid_xlsx(code, ctype, raw, min_bytes=500_000):
        raise RuntimeError(f"EIA-861M download invalid: HTTP {code}, {ctype}, {len(raw)} bytes")

    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        sst = _load_shared_strings(zf)
        targets = _sheet_targets(zf)
        sheet_name = "Monthly-States" if "Monthly-States" in targets else next(iter(targets))

        # Detect column letters from rows 1-3
        hdr_rows: list[dict[str, str]] = []
        data_rows: list[dict[str, str]] = []
        for idx, row in enumerate(_iter_sheet_rows(zf, targets[sheet_name], sst)):
            if idx < 3:
                hdr_rows.append(row)
            else:
                data_rows.append(row)

    # Map sector headers across row 1 (carry-forward left-to-right in column order)
    def _col_num(col: str) -> int:
        n = 0
        for ch in col:
            n = n * 26 + (ord(ch.upper()) - 64)
        return n

    r1 = hdr_rows[0] if len(hdr_rows) > 0 else {}
    r2 = hdr_rows[1] if len(hdr_rows) > 1 else {}
    r3 = hdr_rows[2] if len(hdr_rows) > 2 else {}
    all_cols = sorted(set(r1) | set(r2) | set(r3), key=_col_num)

    sector = ""
    cols: dict[str, str] = {}
    for c in all_cols:
        s1 = (r1.get(c) or "").strip().upper()
        if s1:
            sector = s1
        s2 = (r2.get(c) or "").strip().lower()
        s3 = (r3.get(c) or "").strip().lower()
        if s3 == "year":
            cols["year"] = c
        elif s3 == "month":
            cols["month"] = c
        elif s3 == "state":
            cols["state"] = c
        elif sector == "COMMERCIAL" and s2 == "revenue":
            cols["com_rev"] = c
        elif sector == "COMMERCIAL" and s2 == "sales":
            cols["com_mwh"] = c
        elif sector == "INDUSTRIAL" and s2 == "revenue":
            cols["ind_rev"] = c
        elif sector == "INDUSTRIAL" and s2 == "sales":
            cols["ind_mwh"] = c

    required = {"year", "month", "state", "com_rev", "com_mwh", "ind_rev", "ind_mwh"}
    if not required.issubset(cols):
        raise RuntimeError(f"EIA-861M columns missing: detected {cols}")

    # Accumulate by (year, month) -> state -> (com_rev, com_mwh, ind_rev, ind_mwh)
    by_ym_state: dict[tuple[int, int], dict[str, tuple[float, float, float, float]]] = defaultdict(dict)
    for row in data_rows:
        yr = _parse_int(row.get(cols["year"], ""))
        mon = _parse_int(row.get(cols["month"], ""))
        st = (row.get(cols["state"], "") or "").strip().upper()
        if not yr or not mon or not st or len(st) != 2:
            continue
        cr = _parse_float(row.get(cols["com_rev"], "")) or 0.0
        cm = _parse_float(row.get(cols["com_mwh"], "")) or 0.0
        ir = _parse_float(row.get(cols["ind_rev"], "")) or 0.0
        im = _parse_float(row.get(cols["ind_mwh"], "")) or 0.0
        by_ym_state[(yr, mon)][st] = (cr, cm, ir, im)

    yms = sorted(by_ym_state)
    if len(yms) < 24:
        raise RuntimeError(f"EIA-861M has fewer than 24 months: {len(yms)}")

    cur_12 = yms[-12:]
    prev_12 = yms[-24:-12]
    latest_ym = cur_12[-1]
    as_of_861m = f"{latest_ym[0]:04d}-{latest_ym[1]:02d}"

    def _window_stats(months: list[tuple[int, int]], states_filter: set[str] | None):
        com_rev = com_mwh = ind_rev = ind_mwh = 0.0
        for ym in months:
            for st, (cr, cm, ir, im) in by_ym_state[ym].items():
                if states_filter is not None and st not in states_filter:
                    continue
                if st == "US":
                    continue
                com_rev += cr
                com_mwh += cm
                ind_rev += ir
                ind_mwh += im
        # Revenue is in Thousand Dollars; Sales is in MWh -> Cents/kWh = (rev * 1000 * 100) / (mwh * 1000) = rev * 100 / mwh
        com_price = (com_rev * 100.0 / com_mwh) if com_mwh > 0 else None
        ind_price = (ind_rev * 100.0 / ind_mwh) if ind_mwh > 0 else None
        return com_mwh, com_price, ind_mwh, ind_price

    def _yoy(cur_val: float | None, prev_val: float | None) -> float | None:
        if cur_val is None or prev_val is None or prev_val <= 0:
            return None
        return round((cur_val / prev_val - 1.0) * 100.0, 1)

    def _summarize_scope(states_filter: set[str] | None) -> dict[str, Any]:
        c_cm, c_cp, c_im, c_ip = _window_stats(cur_12, states_filter)
        p_cm, p_cp, p_im, p_ip = _window_stats(prev_12, states_filter)
        return {
            "comLoadTwh12m": round(c_cm / 1e6, 1),
            "comLoadYoyPct": _yoy(c_cm, p_cm),
            "comPriceCents": round(c_cp, 2) if c_cp is not None else None,
            "comPriceYoyPct": _yoy(c_cp, p_cp),
            "indLoadTwh12m": round(c_im / 1e6, 1),
            "indLoadYoyPct": _yoy(c_im, p_im),
            "indPriceCents": round(c_ip, 2) if c_ip is not None else None,
            "indPriceYoyPct": _yoy(c_ip, p_ip),
        }

    us_stats = _summarize_scope(None)
    top5_stats = _summarize_scope(set(TOP5_AI_STATES))
    if us_stats["comLoadYoyPct"] and top5_stats["comLoadYoyPct"] and us_stats["comLoadYoyPct"] > 0:
        top5_stats["comLoadVsUsMultiple"] = round(top5_stats["comLoadYoyPct"] / us_stats["comLoadYoyPct"], 1)
    else:
        top5_stats["comLoadVsUsMultiple"] = None

    by_state = {st: _summarize_scope({st}) for st in TOP5_AI_STATES}
    window_label = f"{cur_12[0][0]:04d}-{cur_12[0][1]:02d}..{cur_12[-1][0]:04d}-{cur_12[-1][1]:02d}"
    return {
        "asOfMonth": as_of_861m,
        "trailingWindow": window_label,
        "sourceUrl": EIA_861M_XLSX_URL,
        "us": us_stats,
        "top5": top5_stats,
        "byState": by_state,
    }


def collect_eia_grid_permitting() -> dict[str, Any]:
    links = _discover_860m_links()

    # 1. Pick newest valid EIA-860M workbook (guard against pre-listed unpublished months)
    latest_info = None
    latest_bytes = b""
    for yr, mon, url in links[:6]:
        code, ctype, data = _curl_download(url, timeout=45)
        if _is_valid_xlsx(code, ctype, data, min_bytes=1_000_000):
            latest_info = (yr, mon, url)
            latest_bytes = data
            break
    if not latest_info:
        raise RuntimeError("Could not download any valid recent EIA-860M workbook")

    lat_yr, lat_mon, lat_url = latest_info
    lat_idx = lat_yr * 12 + lat_mon

    # 2. Pick ~12M-prior and ~24M-prior archive snapshots
    def _pick_prior(target_months_back: int) -> tuple[int, int, str, bytes] | None:
        target_idx = lat_idx - target_months_back
        ranked = sorted(links, key=lambda x: abs((x[0] * 12 + x[1]) - target_idx))
        for yr, mon, url in ranked[:4]:
            if abs((yr * 12 + mon) - target_idx) > 2:
                continue
            code, ctype, data = _curl_download(url, timeout=45)
            if _is_valid_xlsx(code, ctype, data, min_bytes=1_000_000):
                return yr, mon, url, data
        return None

    prior_1y = _pick_prior(12)
    prior_2y = _pick_prior(24)
    if not prior_1y:
        raise RuntimeError("Could not download ~12M prior EIA-860M baseline workbook")

    p1_yr, p1_mon, p1_url, p1_bytes = prior_1y
    slippage_months_window = lat_idx - (p1_yr * 12 + p1_mon)

    cur_wb = _parse_860m_workbook(latest_bytes, include_canceled=True)
    p1_wb = _parse_860m_workbook(p1_bytes, include_canceled=False)
    p2_wb = _parse_860m_workbook(prior_2y[3], include_canceled=False) if prior_2y else None

    cur_planned = cur_wb["planned"]
    cur_canceled = cur_wb["canceled"]
    p1_planned = p1_wb["planned"]
    p2_planned = p2_wb["planned"] if p2_wb else []

    top5_set = set(TOP5_AI_STATES)
    ba_set = set(CORE_BAS)

    scope_preds = {
        "us": lambda r: True,
        "top5": lambda r: r["state"] in top5_set,
        "ba": lambda r: r["ba"] in ba_set,
    }

    scopes: dict[str, Any] = {}
    for sk, pred in scope_preds.items():
        cur_sub = [r for r in cur_planned if pred(r)]
        funnel = _aggregate_funnel(cur_sub)
        slip = _compute_slippage(p1_planned, cur_planned, cur_canceled, pred)
        gas_2y_pct = None
        gas_2y_prior_gw = None
        if p2_planned:
            p2_gas_mw = sum(r["mw"] for r in p2_planned if pred(r) and r["fuel"] == "gas")
            cur_gas_mw = sum(r["mw"] for r in cur_sub if r["fuel"] == "gas")
            if p2_gas_mw > 0:
                gas_2y_prior_gw = round(p2_gas_mw / 1000.0, 2)
                gas_2y_pct = round((cur_gas_mw / p2_gas_mw - 1.0) * 100.0, 1)
        scopes[sk] = {
            **funnel,
            "slippage": slip,
            "gas2yPriorGw": gas_2y_prior_gw,
            "gas2yGrowthPct": gas_2y_pct,
        }

    # Per-state breakdown for Top-5 AI DC states
    by_state_860m: dict[str, Any] = {}
    for st in TOP5_AI_STATES:
        pred = lambda r, s=st: r["state"] == s
        sub = [r for r in cur_planned if pred(r)]
        by_state_860m[st] = {
            "state": st,
            **TOP5_STATE_META[st],
            **_aggregate_funnel(sub),
            "slippage": _compute_slippage(p1_planned, cur_planned, cur_canceled, pred),
        }

    # Per-BA breakdown for ERCOT/PJM/MISO/SOCO
    by_ba_860m: dict[str, Any] = {}
    for ba in CORE_BAS:
        pred = lambda r, b=ba: r["ba"] == b
        sub = [r for r in cur_planned if pred(r)]
        by_ba_860m[ba] = {
            "ba": ba,
            **BA_META[ba],
            **_aggregate_funnel(sub),
            "slippage": _compute_slippage(p1_planned, cur_planned, cur_canceled, pred),
        }

    # Collect EIA-861M state commercial/industrial load & electricity prices
    eia_861m = _collect_861m()

    as_of_860m = f"{lat_yr:04d}-{lat_mon:02d}"
    prior_1y_month = f"{p1_yr:04d}-{p1_mon:02d}"
    prior_2y_month = f"{prior_2y[0]:04d}-{prior_2y[1]:02d}" if prior_2y else None
    fetched_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    return {
        "schemaVersion": 1,
        "fetchedAt": fetched_at,
        "lastDataDate": f"{as_of_860m}-01",
        "asOfMonth860m": as_of_860m,
        "prior1yMonth860m": prior_1y_month,
        "prior2yMonth860m": prior_2y_month,
        "slippageWindowMonths": slippage_months_window,
        "asOfMonth861m": eia_861m["asOfMonth"],
        "sources": {
            "eia860mLatest": lat_url,
            "eia860mPrior1y": p1_url,
            "eia860mPrior2y": prior_2y[2] if prior_2y else None,
            "eia861mSalesRevenue": eia_861m["sourceUrl"],
        },
        "eia860m": {
            "scopes": scopes,
            "byState": by_state_860m,
            "byBa": by_ba_860m,
        },
        "eia861m": eia_861m,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Collect EIA-860M and EIA-861M grid permitting & power scarcity data.")
    parser.add_argument("--dry-run", action="store_true", help="Fetch and print summary without writing output file.")
    args = parser.parse_args(argv)

    try:
        payload = collect_eia_grid_permitting()
    except Exception as exc:
        if OUTPUT_PATH.exists():
            existing = json.loads(OUTPUT_PATH.read_text(encoding="utf-8"))
            print(
                json.dumps(
                    {
                        "source": "eia_grid_permitting",
                        "refreshStatus": "failed_using_last_good",
                        "publishable": True,
                        "lastDataDate": existing.get("lastDataDate"),
                        "error": str(exc)[:300],
                    },
                    ensure_ascii=False,
                )
            )
            return 0
        print(
            json.dumps(
                {
                    "source": "eia_grid_permitting",
                    "refreshStatus": "failed_no_cache",
                    "publishable": False,
                    "error": str(exc)[:300],
                },
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 1

    if not args.dry_run:
        OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = OUTPUT_PATH.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(OUTPUT_PATH)

    top5 = payload["eia860m"]["scopes"]["top5"]
    us = payload["eia860m"]["scopes"]["us"]
    p861 = payload["eia861m"]["top5"]
    print(
        json.dumps(
            {
                "source": "eia_grid_permitting",
                "refreshStatus": "fresh",
                "publishable": True,
                "lastDataDate": payload["lastDataDate"],
                "asOfMonth860m": payload["asOfMonth860m"],
                "asOfMonth861m": payload["asOfMonth861m"],
                "slippageWindowMonths": payload["slippageWindowMonths"],
                "top5PreConstPct": top5["preConstPct"],
                "top5DelayedPct": top5["slippage"]["delayedPct"],
                "usGasPreConstPct": us["gasPreConstPct"],
                "usGas2yGrowthPct": us["gas2yGrowthPct"],
                "top5ComLoadYoyPct": p861["comLoadYoyPct"],
                "top5ComPriceYoyPct": p861["comPriceYoyPct"],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
