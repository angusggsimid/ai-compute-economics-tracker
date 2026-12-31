#!/usr/bin/env python3
"""Collect automated multi-region quantifiable memory Spot vs. Contract prices.

4 verified zero-API-key, zero-WAF public sources (Python 3.12 stdlib + curl only):
1. Korea BOK ECOS (402Y016, sample key): Monthly USD Export Price Indices (2020=100) for
   DRAM (HBM + DDR5 contract realization proxy), Flash Memory, SSD, and System Semi.
2. Global/Taiwan Benchmark (TrendForce Price Pages + DRAMeXchange): DXI Index, daily DRAM/NAND
   spot, monthly contract (with auto-computed same-SKU Spot-vs-Contract spread), weekly server
   DDR5 RDIMM, weekly TLC wafer, quarterly OEM SSD contract, plus TrendForce HBM press links.
3. China Market (CFM / ChinaFlashMarket): 31-week CFM DRAM & NAND Index curves, daily NAND
   wafer spot, weekly DRAM/SSD/UFS/eMMC, monthly server DDR5/DDR4 RDIMM, Channel vs OEM SSD spread.
4. US & Europe Channel (DiskPrices US/UK/DE): Hourly retail/channel $/TB & $/GB median/P10/min
   for NVMe SSD, SATA SSD, 3.5" HDD, Enterprise SAS HDD, LTO-9 Tape, DDR5/DDR4 UDIMM, archived
   daily into tracker_data/archive/memory_prices/history.json.

Preserves per-source last-known-good cache on transient network errors.
"""

from __future__ import annotations

import argparse
import html as html_lib
import json
import re
import statistics
import subprocess
import sys
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = ROOT / "tracker_data" / "backfills" / "memory_prices.json"
ARCHIVE_HISTORY_PATH = ROOT / "tracker_data" / "archive" / "memory_prices" / "history.json"

CHROME_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
TRACKER_UA = "AIComputeEconomicsTracker/1.0 (+https://github.com/angusggsimid/ai-compute-economics-tracker)"


class _TableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self._cur_tbl: list[list[str]] | None = None
        self._cur_row: list[str] | None = None
        self._cur_cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table":
            self._cur_tbl = []
        elif tag == "tr" and self._cur_tbl is not None:
            self._cur_row = []
        elif tag in ("td", "th") and self._cur_row is not None:
            self._cur_cell = []

    def handle_data(self, data: str) -> None:
        if self._cur_cell is not None:
            self._cur_cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._cur_cell is not None:
            text = " ".join(html_lib.unescape("".join(self._cur_cell)).split())
            self._cur_row.append(text)
            self._cur_cell = None
        elif tag == "tr" and self._cur_row is not None:
            if any(self._cur_row):
                self._cur_tbl.append(self._cur_row)
            self._cur_row = None
        elif tag == "table" and self._cur_tbl is not None:
            if self._cur_tbl:
                self.tables.append(self._cur_tbl)
            self._cur_tbl = None


def _curl_text(url: str, *, ua: str = CHROME_UA, compressed: bool = True, timeout: int = 30) -> str:
    cmd = [
        "curl", "-4", "-sSL", "--http1.1", "--connect-timeout", "15",
        "--retry", "2", "--retry-delay", "1", "--max-time", str(timeout), "-A", ua,
    ]
    if compressed:
        cmd.append("--compressed")
    cmd.append(url)
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 20)
    if proc.returncode != 0:
        raise RuntimeError(f"curl exit {proc.returncode} for {url}: {proc.stderr[:180]}")
    return proc.stdout


def _num(val: Any, *, euro_decimal: bool = False) -> float | None:
    if val is None:
        return None
    s = str(val).strip()
    if not s:
        return None
    m = re.search(r"[-+]?[\d.,]+", s)
    if not m:
        return None
    tok = m.group(0)
    if euro_decimal:
        if "," in tok and "." in tok:
            tok = tok.replace(".", "").replace(",", ".")
        elif "," in tok:
            tok = tok.replace(",", ".")
    else:
        tok = tok.replace(",", "")
    try:
        return float(tok)
    except ValueError:
        return None


def _pct_from_text(val: str) -> float | None:
    s = (val or "").strip()
    m = re.search(r"([-+]?\d+(?:\.\d+)?)\s*%", s)
    if not m:
        return None
    num = float(m.group(1))
    if ("▼" in s or "−" in s) and num > 0:
        num = -num
    return round(num, 2)


# ══════════════════════════════════════════════════════════════════════════════
# 1. Korea BOK ECOS Monthly USD Export Price Indices (2020=100)
# ══════════════════════════════════════════════════════════════════════════════

BOK_ITEMS = [
    ("dram", "30911201AA", "DRAM (含 HBM+DDR5 长协实收)", "DRAM (HBM+DDR5 Realized Export)"),
    ("flash", "30911202AA", "Flash Memory 闪存", "Flash Memory Export"),
    ("ssd", "30941201AA", "SSD 存储单元", "SSD / Storage Units Export"),
    ("system_semi", "30911203AA", "系统半导体（对照）", "System Semiconductors (Ref)"),
]


def _ym_shift(yr: int, mon: int, delta_months: int) -> tuple[int, int]:
    idx = yr * 12 + (mon - 1) + delta_months
    return idx // 12, idx % 12 + 1


def fetch_bok_ecos() -> dict[str, Any]:
    today = datetime.now(timezone.utc).date()
    # Fetch two 10-month windows (~20 months history) using built-in keyless 'sample' endpoint
    e1_y, e1_m = today.year, today.month
    s1_y, s1_m = _ym_shift(e1_y, e1_m, -9)
    e2_y, e2_m = _ym_shift(s1_y, s1_m, -1)
    s2_y, s2_m = _ym_shift(e2_y, e2_m, -9)
    windows = [
        (f"{s2_y:04d}{s2_m:02d}", f"{e2_y:04d}{e2_m:02d}"),
        (f"{s1_y:04d}{s1_m:02d}", f"{e1_y:04d}{e1_m:02d}"),
    ]

    series_out: dict[str, Any] = {}
    latest_month = None
    for key, code, label_zh, label_en in BOK_ITEMS:
        pts_map: dict[str, float] = {}
        for start_ym, end_ym in windows:
            url = (
                f"https://ecos.bok.or.kr/api/StatisticSearch/sample/json/en/1/10/"
                f"402Y016/M/{start_ym}/{end_ym}/{code}/D/"
            )
            raw = json.loads(_curl_text(url, ua=TRACKER_UA, compressed=False, timeout=20))
            rows = (raw.get("StatisticSearch") or {}).get("row") or []
            for r in rows:
                t = str(r.get("TIME") or "")
                v = _num(r.get("DATA_VALUE"))
                if len(t) == 6 and v is not None:
                    ym = f"{t[:4]}-{t[4:6]}"
                    pts_map[ym] = round(v, 2)
        pts = [{"month": m, "value": pts_map[m]} for m in sorted(pts_map)]
        if not pts:
            raise RuntimeError(f"BOK ECOS returned 0 points for {code}")
        cur = pts[-1]
        prev_m = pts[-2] if len(pts) >= 2 else None
        # Exact YoY match (same month prior year)
        cur_y, cur_m = int(cur["month"][:4]), int(cur["month"][5:7])
        yoy_key = f"{cur_y - 1:04d}-{cur_m:02d}"
        yoy_base = pts_map.get(yoy_key)
        mom_pct = round((cur["value"] / prev_m["value"] - 1.0) * 100.0, 2) if (prev_m and prev_m["value"] > 0) else None
        yoy_pct = round((cur["value"] / yoy_base - 1.0) * 100.0, 2) if (yoy_base and yoy_base > 0) else None
        latest_month = cur["month"] if (latest_month is None or cur["month"] > latest_month) else latest_month
        series_out[key] = {
            "code": f"402Y016/{code}/D",
            "labelZh": label_zh,
            "labelEn": label_en,
            "latestMonth": cur["month"],
            "latestValue": cur["value"],
            "momPct": mom_pct,
            "yoyPct": yoy_pct,
            "points": pts[-18:],
            "sourceUrl": (
                f"https://ecos.bok.or.kr/api/StatisticSearch/sample/json/en/1/10/"
                f"402Y016/M/{windows[-1][0]}/{windows[-1][1]}/{code}/D/"
            ),
        }

    return {
        "asOfMonth": latest_month,
        "basis": "USD Export Price Index (2020=100)",
        "series": series_out,
    }


# ══════════════════════════════════════════════════════════════════════════════
# 2. Global / Taiwan Benchmark (TrendForce Price Pages + DRAMeXchange)
# ══════════════════════════════════════════════════════════════════════════════

def _extract_tf_dates(html: str) -> list[str]:
    # Matches patterns like "Last Update: Dec. 28, 2026" or "11/30/2026" or "2026-12-28"
    return re.findall(r"(?:20\d{2}[-/]\d{2}[-/]\d{2}|\d{1,2}/\d{1,2}/20\d{2}|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\.?\s+\d{1,2},\s+20\d{2})", html)


def _norm_date(s: str, fallback: str) -> str:
    s = (s or "").strip()
    m1 = re.search(r"(20\d{2})[-/](\d{1,2})[-/](\d{1,2})", s)
    if m1:
        return f"{int(m1.group(1)):04d}-{int(m1.group(2)):02d}-{int(m1.group(3)):02d}"
    m2 = re.search(r"(\d{1,2})/(\d{1,2})/(20\d{2})", s)
    if m2:
        return f"{int(m2.group(3)):04d}-{int(m2.group(1)):02d}-{int(m2.group(2)):02d}"
    months = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
    m3 = re.search(r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\.?\s+(\d{1,2}),\s+(20\d{2})", s, re.I)
    if m3:
        return f"{int(m3.group(3)):04d}-{months[m3.group(1).lower()[:3]]:02d}-{int(m3.group(2)):02d}"
    return fallback


def fetch_trendforce_dramexchange() -> dict[str, Any]:
    today_iso = datetime.now(timezone.utc).date().isoformat()

    # A. DRAMeXchange DXI
    dxi = None
    try:
        dx_html = _curl_text("https://www.dramexchange.com/", ua=CHROME_UA, compressed=True, timeout=25)
        m_dxi = re.search(r'/Market/DXI"[^>]*>\s*([\d,]+\.\d+)[\s\S]{0,160}?([-+]?[\d,]+\.\d+)\s*\(([-+]?\d+(?:\.\d+)?)\s*%\)', dx_html)
        if m_dxi:
            m_lu = re.search(r"Last Update[^<\n]{0,40}", dx_html, re.I)
            dxi_dt = _norm_date(m_lu.group(0) if m_lu else "", today_iso)
            if dxi_dt < "2025-01-01":
                dxi_dt = today_iso
            dxi = {
                "value": _num(m_dxi.group(1)),
                "change": _num(m_dxi.group(2)),
                "changePct": _num(m_dxi.group(3)),
                "asOfDate": dxi_dt,
                "sourceUrl": "https://www.dramexchange.com/",
            }
    except Exception:
        dxi = None

    # B. TrendForce DRAM page (contains Daily Spot, Monthly Contract, Weekly Modules, Weekly GDDR)
    dram_html = _curl_text("https://www.trendforce.com/price/dram/dram_spot", ua=CHROME_UA, compressed=True, timeout=25)
    tp_d = _TableParser()
    tp_d.feed(dram_html)

    # Extract section dates near table headers
    dram_dates = re.findall(r"Last Update[^<\n]{0,60}|updated on[^<\n]{0,40}", dram_html, re.I)
    dram_spot_date = _norm_date(dram_dates[0], today_iso) if len(dram_dates) > 0 else today_iso
    dram_contract_date = _norm_date(dram_dates[1], today_iso) if len(dram_dates) > 1 else today_iso
    dram_mod_date = _norm_date(dram_dates[2], today_iso) if len(dram_dates) > 2 else today_iso

    def _parse_tf_table(tbl: list[list[str]], *, avg_col: int, chg_col: int, high_col: int | None = None, low_col: int | None = None) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for r in tbl[1:]:
            if len(r) <= max(avg_col, chg_col):
                continue
            item = r[0].strip()
            avg = _num(r[avg_col])
            if not item or avg is None:
                continue
            out[item] = {
                "item": item,
                "avg": avg,
                "high": _num(r[high_col]) if (high_col is not None and len(r) > high_col) else None,
                "low": _num(r[low_col]) if (low_col is not None and len(r) > low_col) else None,
                "changePct": _pct_from_text(r[chg_col]),
            }
        return out

    dram_daily_spot = _parse_tf_table(tp_d.tables[0], avg_col=5, chg_col=6, high_col=1, low_col=2) if len(tp_d.tables) > 0 else {}
    dram_monthly_contract = _parse_tf_table(tp_d.tables[1], avg_col=3, chg_col=4, high_col=1, low_col=2) if len(tp_d.tables) > 1 else {}
    dram_weekly_mod = _parse_tf_table(tp_d.tables[2], avg_col=5, chg_col=6, high_col=1, low_col=2) if len(tp_d.tables) > 2 else {}
    dram_weekly_gddr = _parse_tf_table(tp_d.tables[3], avg_col=5, chg_col=6, high_col=1, low_col=2) if len(tp_d.tables) > 3 else {}

    # C. TrendForce Flash page (Daily Spot, Monthly MLC Contract, Weekly TLC Wafer Spot, Quarterly OEM SSD Contract)
    flash_html = _curl_text("https://www.trendforce.com/price/flash/flash_spot", ua=CHROME_UA, compressed=True, timeout=25)
    tp_f = _TableParser()
    tp_f.feed(flash_html)
    flash_dates = re.findall(r"Last Update[^<\n]{0,60}|updated on[^<\n]{0,40}", flash_html, re.I)
    flash_wafer_date = _norm_date(flash_dates[2], today_iso) if len(flash_dates) > 2 else today_iso
    flash_mlc_date = _norm_date(flash_dates[1], today_iso) if len(flash_dates) > 1 else today_iso
    flash_ssd_date = _norm_date(
        next((d for d in flash_dates if "10/29" in d or "OEM SSD" in d or "updated on" in d.lower()), ""),
        today_iso,
    )

    flash_mlc_contract = _parse_tf_table(tp_f.tables[1], avg_col=3, chg_col=4, high_col=1, low_col=2) if len(tp_f.tables) > 1 else {}
    flash_wafer_spot = _parse_tf_table(tp_f.tables[2], avg_col=5, chg_col=6, high_col=1, low_col=2) if len(tp_f.tables) > 2 else {}
    flash_oem_ssd = {}
    if len(tp_f.tables) > 4:
        for r in tp_f.tables[4][1:]:
            if len(r) >= 4 and _num(r[3]) is not None:
                flash_oem_ssd[r[0].strip()] = {
                    "item": r[0].strip(),
                    "avg": _num(r[3]),
                    "high": _num(r[1]),
                    "low": _num(r[2]),
                    "changePct": None,
                }
            elif len(r) >= 1 and "updated on" in r[0].lower():
                flash_ssd_date = _norm_date(r[0], flash_ssd_date)

    # D. Compute exact same-SKU Spot vs Contract spreads (DDR4 16Gb & DDR4 8Gb)
    def _find_key(d: dict[str, Any], *tokens: str) -> dict[str, Any] | None:
        for k, v in d.items():
            kl = k.lower()
            if all(t.lower() in kl for t in tokens):
                return v
        return None

    ddr4_16_spot = _find_key(dram_daily_spot, "ddr4", "16gb", "3200")
    ddr4_16_con = _find_key(dram_monthly_contract, "ddr4", "16gb", "2gx8")
    ddr4_8_spot = _find_key(dram_daily_spot, "ddr4", "8gb", "3200")
    ddr4_8_con = _find_key(dram_monthly_contract, "ddr4", "8gb", "1gx8")

    def _spread_pct(spot_row: dict[str, Any] | None, con_row: dict[str, Any] | None) -> float | None:
        if not spot_row or not con_row:
            return None
        s, c = spot_row.get("avg"), con_row.get("avg")
        if s is None or c is None or c <= 0:
            return None
        return round((s / c - 1.0) * 100.0, 1)

    # E. Lightweight official press-release metadata index for HBM / DRAM / NAND contract notices
    press_links: list[dict[str, str]] = []
    try:
        pr_html = _curl_text("https://www.trendforce.com/presscenter/news", ua=CHROME_UA, compressed=True, timeout=20)
        for href, title in re.findall(r'href="(/presscenter/news/(\d{8})-\d+\.html)"[^>]*>([^<]{15,180})</a>', pr_html):
            pass  # fallback below handles both attribute orders
        for m in re.finditer(r'href="((?:https://www\.trendforce\.com)?/presscenter/news/(\d{8})-\d+\.html)"[^>]*>([\s\S]{10,240}?)</a>', pr_html):
            url = m.group(1)
            if url.startswith("/"):
                url = "https://www.trendforce.com" + url
            dt_raw = m.group(2)
            dt_iso = f"{dt_raw[:4]}-{dt_raw[4:6]}-{dt_raw[6:8]}"
            txt = " ".join(html_lib.unescape(re.sub(r"<[^>]+>", " ", m.group(3))).split())
            if any(k in txt.lower() for k in ("hbm", "dram", "nand", "ssd", "memory")) and len(txt) >= 20:
                if not any(p["url"] == url for p in press_links):
                    press_links.append({"date": dt_iso, "title": txt[:140], "url": url})
            if len(press_links) >= 6:
                break
    except Exception:
        pass

    return {
        "asOfDate": dram_spot_date,
        "dramSpotDate": dram_spot_date,
        "dramContractDate": dram_contract_date,
        "dramModuleDate": dram_mod_date,
        "flashWaferDate": flash_wafer_date,
        "flashMlcDate": flash_mlc_date,
        "flashSsdDate": flash_ssd_date,
        "dxi": dxi,
        "dramDailySpot": dram_daily_spot,
        "dramMonthlyContract": dram_monthly_contract,
        "dramWeeklyModule": dram_weekly_mod,
        "dramWeeklyGddr": dram_weekly_gddr,
        "flashMlcContract": flash_mlc_contract,
        "flashWaferSpot": flash_wafer_spot,
        "flashOemSsdContract": flash_oem_ssd,
        "directSpreads": {
            "ddr4_16gb": {
                "spot": ddr4_16_spot,
                "contract": ddr4_16_con,
                "spotVsContractPct": _spread_pct(ddr4_16_spot, ddr4_16_con),
            },
            "ddr4_8gb": {
                "spot": ddr4_8_spot,
                "contract": ddr4_8_con,
                "spotVsContractPct": _spread_pct(ddr4_8_spot, ddr4_8_con),
            },
        },
        "pressLinks": press_links,
    }


# ══════════════════════════════════════════════════════════════════════════════
# 3. China Market — CFM 闪存市场 (31-Week Indices + Spot / Server RDIMM / OEM SSD)
# ══════════════════════════════════════════════════════════════════════════════

def _extract_cfm_series(html: str, box_id: str) -> list[dict[str, Any]]:
    pat = rf'\$\("#{re.escape(box_id)}"\)[\s\S]{{0,500}}?var\s+data\s*=\s*(\[[^\]]+\])'
    m = re.search(pat, html)
    if not m:
        return []
    try:
        arr = json.loads(m.group(1))
    except json.JSONDecodeError:
        return []
    out = []
    today = datetime.now(timezone.utc).date()
    # Assign calendar year cleanly (descending across year boundary if needed)
    for row in arr:
        d = str(row.get("date") or "").strip()
        v = _num(row.get("index"))
        if d and v is not None:
            # CFM dates are MM-DD within recent ~7 months
            mm = int(d.split("-")[0]) if "-" in d else today.month
            yr = today.year if mm <= today.month + 1 else today.year - 1
            out.append({"date": f"{yr:04d}-{d}", "shortDate": d, "value": round(v, 2)})
    return out


def fetch_cfm() -> dict[str, Any]:
    html = ""
    try:
        html = _curl_text("https://en.chinaflashmarket.com/", ua=CHROME_UA, compressed=True, timeout=60)
    except Exception:
        # Fallback to urllib (accepting >100KB partial read if server drops trailing footer)
        import http.client
        import urllib.request

        req = urllib.request.Request("https://en.chinaflashmarket.com/", headers={"User-Agent": CHROME_UA})
        try:
            html = urllib.request.urlopen(req, timeout=50).read().decode("utf-8", "replace")
        except http.client.IncompleteRead as inc:
            if len(inc.partial) >= 90_000:
                html = inc.partial.decode("utf-8", "replace")
            else:
                raise
    nand_series = _extract_cfm_series(html, "box-nand")
    dram_series = _extract_cfm_series(html, "box-dram")

    tp = _TableParser()
    tp.feed(html)

    items: dict[str, dict[str, Any]] = {}
    for tbl in tp.tables:
        if len(tbl) < 2:
            continue
        hdr = [h.lower() for h in tbl[0]]
        if "product item" not in hdr[0] and "product" not in hdr[0]:
            continue
        for r in tbl[1:]:
            if len(r) < 4:
                continue
            name = r[0].strip()
            latest = _num(r[1])
            prev = _num(r[2])
            chg_pct = _pct_from_text(r[3])
            if name and latest is not None:
                # Disambiguate repeated capacity names (e.g., 1TB PCIe 4.0 SSD in Channel vs OEM)
                key = name
                if key in items:
                    idx = 2
                    while f"{name} #{idx}" in items:
                        idx += 1
                    key = f"{name} #{idx}"
                items[key] = {
                    "item": name,
                    "latest": latest,
                    "previous": prev,
                    "changePct": chg_pct,
                    "currency": r[4].strip() if len(r) > 4 else "USD",
                }

    # Also detect channel SSD vs OEM SSD explicitly by table context around each table
    # Scan table headers & surrounding section titles
    section_tables: list[dict[str, Any]] = []
    for m in re.finditer(r'(<h[2345][^>]*>[\s\S]*?</h[2345]>|<div[^>]*class="[^"]*title[^"]*"[^>]*>[\s\S]*?</div>)\s*[\s\S]{0,600}?(<table[\s\S]*?</table>)', html, re.I):
        sec_title = " ".join(html_lib.unescape(re.sub(r"<[^>]+>", " ", m.group(1))).split())
        sub_tp = _TableParser()
        sub_tp.feed(m.group(2))
        if sub_tp.tables:
            section_tables.append({"section": sec_title, "rows": sub_tp.tables[0]})

    def _series_meta(ser: list[dict[str, Any]]) -> dict[str, Any]:
        if not ser:
            return {"latest": None, "asOfDate": None, "wowPct": None, "peak": None, "fromPeakPct": None, "points": []}
        cur = ser[-1]["value"]
        prev = ser[-2]["value"] if len(ser) >= 2 else None
        peak = max(p["value"] for p in ser)
        return {
            "latest": cur,
            "asOfDate": ser[-1]["date"],
            "wowPct": round((cur / prev - 1.0) * 100.0, 2) if (prev and prev > 0) else None,
            "peak": peak,
            "fromPeakPct": round((cur / peak - 1.0) * 100.0, 1) if peak > 0 else None,
            "points": ser,
        }

    # Find Channel vs Industry/OEM 1TB PCIe 4.0 SSD directly from exact CFM item names
    ssd_channel_1tb = next(
        (v for v in items.values() if "channel ssd" in v["item"].lower() and "1tb" in v["item"].lower() and "pcie 4.0" in v["item"].lower()),
        None,
    )
    ssd_oem_1tb = next(
        (v for v in items.values() if "oem ssd" in v["item"].lower() and "1tb" in v["item"].lower() and "pcie 4.0" in v["item"].lower()),
        None,
    )

    oem_vs_ch_pct = None
    if ssd_channel_1tb and ssd_oem_1tb and ssd_channel_1tb.get("latest") and ssd_oem_1tb.get("latest"):
        oem_vs_ch_pct = round((ssd_oem_1tb["latest"] / ssd_channel_1tb["latest"] - 1.0) * 100.0, 1)

    dram_meta = _series_meta(dram_series)
    nand_meta = _series_meta(nand_series)

    return {
        "asOfDate": dram_meta["asOfDate"] or nand_meta["asOfDate"] or datetime.now(timezone.utc).date().isoformat(),
        "sourceUrl": "https://en.chinaflashmarket.com/",
        "dramIndex": dram_meta,
        "nandIndex": nand_meta,
        "ssd1tbChannel": ssd_channel_1tb,
        "ssd1tbOem": ssd_oem_1tb,
        "ssd1tbOemVsChannelPct": oem_vs_ch_pct,
        "items": items,
    }


# ══════════════════════════════════════════════════════════════════════════════
# 4. US & Europe Channel Spot — DiskPrices (US / UK / DE)
# ══════════════════════════════════════════════════════════════════════════════

def _percentile(sorted_vals: list[float], pct: float) -> float | None:
    if not sorted_vals:
        return None
    idx = max(0, min(len(sorted_vals) - 1, int(round((len(sorted_vals) - 1) * pct))))
    return sorted_vals[idx]


def _parse_diskprices_locale(locale: str, url: str, currency: str, euro_decimal: bool) -> dict[str, Any]:
    html = _curl_text(url, ua=TRACKER_UA, compressed=False, timeout=25)
    if len(html) < 50_000:
        raise RuntimeError(f"DiskPrices ({locale}) unexpectedly short: {len(html)} bytes")

    buckets: dict[str, list[float]] = {
        "nvme_ssd_new": [],
        "u2_nvme_ssd_new": [],
        "sata_ssd_new": [],
        "hdd_35_new": [],
        "hdd_35_used": [],
        "sas_hdd_new": [],
        "sas_hdd_used": [],
        "lto9_tape_new": [],
        "ddr5_udimm_new": [],
        "ddr4_udimm_new": [],
    }

    for tr in re.findall(r"<tr[^>]*>([\s\S]*?)</tr>", html):
        tds = re.findall(r"<td[^>]*>([\s\S]*?)</td>", tr)
        if len(tds) < 8:
            continue
        cells = [" ".join(html_lib.unescape(re.sub(r"<[^>]+>", " ", c)).split()) for c in tds[:9]]
        px_gb = _num(cells[0], euro_decimal=euro_decimal)
        px_tb = _num(cells[1], euro_decimal=euro_decimal)
        ff = cells[5].lower()
        tech = cells[6].lower()
        cond = cells[7].lower()
        is_new = cond == "new"
        is_used = cond in {"used", "refurbished"}

        if is_new and "m.2" in ff and "nvme" in tech and px_tb is not None and 20 <= px_tb <= 2000:
            buckets["nvme_ssd_new"].append(px_tb)
        elif is_new and "u.2" in ff and "nvme" in tech and px_tb is not None and 20 <= px_tb <= 4000:
            buckets["u2_nvme_ssd_new"].append(px_tb)
        elif is_new and ff == "internal" and tech == "ssd" and px_tb is not None and 20 <= px_tb <= 2000:
            buckets["sata_ssd_new"].append(px_tb)
        elif "internal" in ff and "3.5" in ff and tech == "hdd" and px_tb is not None and 5 <= px_tb <= 500:
            if is_new:
                buckets["hdd_35_new"].append(px_tb)
            elif is_used:
                buckets["hdd_35_used"].append(px_tb)
        elif tech == "sas" and px_tb is not None and 5 <= px_tb <= 500:
            if is_new:
                buckets["sas_hdd_new"].append(px_tb)
            elif is_used:
                buckets["sas_hdd_used"].append(px_tb)
        elif is_new and "lto-9" in tech and px_tb is not None and 1 <= px_tb <= 100:
            buckets["lto9_tape_new"].append(px_tb)
        elif is_new and ff == "udimm" and tech == "ddr5" and px_gb is not None and 1 <= px_gb <= 100:
            buckets["ddr5_udimm_new"].append(px_gb)
        elif is_new and ff == "udimm" and tech == "ddr4" and px_gb is not None and 0.5 <= px_gb <= 60:
            buckets["ddr4_udimm_new"].append(px_gb)

    stats: dict[str, Any] = {}
    for bk, vals in buckets.items():
        if not vals:
            continue
        sv = sorted(vals)
        unit = f"{currency}/GB" if "ddr" in bk else f"{currency}/TB"
        stats[bk] = {
            "n": len(sv),
            "unit": unit,
            "median": round(statistics.median(sv), 2),
            "p10": round(_percentile(sv, 0.10) or sv[0], 2),
            "min": round(sv[0], 2),
        }
    return {
        "locale": locale,
        "currency": currency,
        "sourceUrl": url,
        "categories": stats,
    }


def _fetch_pricepergig_drives_bucket(query: str, lo: float, hi: float) -> list[float]:
    url = f"https://api.pricepergig.com/drives?{query}&select=price_per_tb&order=last_updated.desc&limit=50"
    raw = _curl_text(url, ua=TRACKER_UA, compressed=True, timeout=20)
    rows = json.loads(raw)
    if not isinstance(rows, list):
        return []
    vals: list[float] = []
    for r in rows:
        px = _num(r.get("price_per_tb"))
        if px is not None and lo <= px <= hi:
            vals.append(px)
    return sorted(vals)


def _fetch_pricepergig_ram(locale: str, currency: str) -> dict[str, Any]:
    url = f"https://pricepergig.com/en/ram-prices/{locale}"
    html = _curl_text(url, ua=TRACKER_UA, compressed=True, timeout=20)
    out: dict[str, Any] = {}
    cur_esc = re.escape(currency)
    # Match structured FAQ JSON-LD answers on pricepergig.com/en/ram-prices/{us,uk,de}
    m_d5 = re.search(rf"New desktop DDR5 typically costs\s+{cur_esc}(\d+(?:\.\d+)?)\s+per GB", html, re.I)
    m_d5_used = re.search(rf"Used and refurbished desktop DDR5 costs\s+{cur_esc}(\d+(?:\.\d+)?)\s+per GB", html, re.I)
    m_d5_32_min = re.search(rf"The cheapest one I can see is\s+{cur_esc}(\d+(?:,\d+)?(?:\.\d+)?)", html, re.I)
    m_d4 = re.search(rf"New desktop DDR4 costs\s+{cur_esc}(\d+(?:\.\d+)?)\s+per GB", html, re.I)
    if m_d5:
        med = round(float(m_d5.group(1)), 2)
        min_gb = round(float(m_d5_32_min.group(1).replace(",", "")) / 32.0, 2) if m_d5_32_min else None
        used_gb = round(float(m_d5_used.group(1)), 2) if m_d5_used else None
        out["ddr5_udimm_new"] = {
            "n": None,
            "unit": f"{currency}/GB",
            "median": med,
            "p10": used_gb,
            "min": min_gb,
            "usedMedian": used_gb,
            "sourceUrl": url,
        }
    if m_d4:
        med4 = round(float(m_d4.group(1)), 2)
        out["ddr4_udimm_new"] = {
            "n": None,
            "unit": f"{currency}/GB",
            "median": med4,
            "p10": None,
            "min": None,
            "sourceUrl": url,
        }
    return out


def _fetch_pricepergig_locale(locale: str, marketplace: str, currency: str) -> dict[str, Any]:
    if locale == "us":
        bucket_queries = [
            ("nvme_ssd_new", f"marketplace=eq.{marketplace}&condition=eq.New&technology=eq.SSD&interface=eq.PCIe&form_factor=ilike.*M.2*&capacity_gb=gte.1000", 20.0, 2000.0),
            ("u2_nvme_ssd_new", f"marketplace=eq.{marketplace}&condition=eq.New&form_factor=ilike.*U.2*&capacity_gb=gte.1000", 20.0, 4000.0),
            ("sata_ssd_new", f"marketplace=eq.{marketplace}&condition=eq.New&technology=eq.SSD&interface=eq.SATA&capacity_gb=gte.1000", 20.0, 2000.0),
            ("hdd_35_new", f"marketplace=eq.{marketplace}&condition=eq.New&technology=eq.HDD&form_factor=ilike.*3.5*&capacity_gb=gte.4000", 5.0, 500.0),
            ("sas_hdd_new", f"marketplace=eq.{marketplace}&condition=eq.New&technology=eq.HDD&interface=ilike.*SAS*&capacity_gb=gte.4000", 5.0, 500.0),
            ("lto9_tape_new", f"marketplace=eq.{marketplace}&condition=eq.New&technology=eq.Tape%20Storage", 1.0, 100.0),
        ]
    else:
        bucket_queries = [
            ("nvme_ssd_new", f"marketplace=eq.{marketplace}&condition=eq.New&technology=eq.SSD&interface=eq.PCIe&form_factor=ilike.*M.2*&capacity_gb=gte.1000", 20.0, 2000.0),
        ]

    stats: dict[str, Any] = {}
    for bk, q, lo, hi in bucket_queries:
        try:
            sv = _fetch_pricepergig_drives_bucket(q, lo, hi)
        except Exception:
            sv = []
        if not sv:
            continue
        stats[bk] = {
            "n": len(sv),
            "unit": f"{currency}/TB",
            "median": round(statistics.median(sv), 2),
            "p10": round(_percentile(sv, 0.10) or sv[0], 2),
            "min": round(sv[0], 2),
        }

    try:
        ram_stats = _fetch_pricepergig_ram(locale, currency)
        stats.update(ram_stats)
    except Exception:
        pass

    if not stats:
        raise RuntimeError(f"PricePerGig ({locale}) returned 0 valid categories")

    return {
        "locale": locale,
        "provider": "PricePerGig",
        "sourceName": f"PricePerGig {locale.upper()}",
        "currency": currency,
        "sourceUrl": "https://pricepergig.com/en/api",
        "ramSourceUrl": f"https://pricepergig.com/en/ram-prices/{locale}",
        "categories": stats,
    }


def fetch_diskprices() -> dict[str, Any]:
    """Fetch US/UK/DE retail storage & RAM channel prices via PricePerGig open API."""
    out: dict[str, Any] = {
        "asOfDate": datetime.now(timezone.utc).date().isoformat(),
        "provider": "PricePerGig",
        "locales": {},
    }
    specs = [
        ("us", "amazon.com", "$"),
        ("uk", "amazon.co.uk", "£"),
        ("de", "amazon.de", "€"),
    ]
    for loc, mp, cur in specs:
        try:
            out["locales"][loc] = _fetch_pricepergig_locale(loc, mp, cur)
        except Exception:
            if loc == "us":
                raise
    return out


def _append_daily_archive(payload: dict[str, Any]) -> int:
    ARCHIVE_HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    hist: list[dict[str, Any]] = []
    if ARCHIVE_HISTORY_PATH.exists():
        try:
            hist = json.loads(ARCHIVE_HISTORY_PATH.read_text(encoding="utf-8"))
            if not isinstance(hist, list):
                hist = []
        except Exception:
            hist = []

    today_iso = datetime.now(timezone.utc).date().isoformat()
    us_cats = (((payload.get("diskprices") or {}).get("locales") or {}).get("us") or {}).get("categories") or {}
    tf = payload.get("trendforce") or {}
    spreads = tf.get("directSpreads") or {}
    snap = {
        "date": today_iso,
        "dxi": (tf.get("dxi") or {}).get("value"),
        "ddr5_16gb_spot": next((v.get("avg") for k, v in (tf.get("dramDailySpot") or {}).items() if "ddr5" in k.lower() and "4800" in k.lower()), None),
        "ddr4_16gb_spot": ((spreads.get("ddr4_16gb") or {}).get("spot") or {}).get("avg"),
        "ddr4_16gb_contract": ((spreads.get("ddr4_16gb") or {}).get("contract") or {}).get("avg"),
        "us_nvme_tb_med": (us_cats.get("nvme_ssd_new") or {}).get("median"),
        "us_hdd35_tb_med": (us_cats.get("hdd_35_new") or {}).get("median"),
        "us_sas_tb_med": (us_cats.get("sas_hdd_new") or {}).get("median"),
        "us_ddr5_gb_med": (us_cats.get("ddr5_udimm_new") or {}).get("median"),
    }
    hist = [h for h in hist if h.get("date") != today_iso]
    hist.append(snap)
    hist.sort(key=lambda r: str(r.get("date") or ""))
    hist = hist[-365:]
    tmp = ARCHIVE_HISTORY_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(hist, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(ARCHIVE_HISTORY_PATH)
    return len(hist)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Collect multi-region memory Spot vs Contract prices.")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    existing: dict[str, Any] = {}
    if OUTPUT_PATH.exists():
        try:
            existing = json.loads(OUTPUT_PATH.read_text(encoding="utf-8"))
        except Exception:
            existing = {}

    fetchers = {
        "bok": fetch_bok_ecos,
        "trendforce": fetch_trendforce_dramexchange,
        "cfm": fetch_cfm,
        "diskprices": fetch_diskprices,
    }
    sections: dict[str, Any] = {}
    source_status: dict[str, str] = {}
    failed_sources: list[str] = []

    for name, fn in fetchers.items():
        try:
            sections[name] = fn()
            source_status[name] = "fresh"
        except Exception as exc:
            if name in existing and existing[name]:
                sections[name] = existing[name]
                source_status[name] = f"cached ({str(exc)[:100]})"
                failed_sources.append(name)
            else:
                sections[name] = {}
                source_status[name] = f"failed ({str(exc)[:100]})"
                failed_sources.append(name)

    ok_count = sum(1 for v in source_status.values() if v == "fresh")
    if ok_count == 0 and not existing:
        print(json.dumps({"source": "memory_prices", "refreshStatus": "failed_no_cache", "publishable": False, "failedSources": failed_sources}, ensure_ascii=False), file=sys.stderr)
        return 1

    fetched_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    today_iso = datetime.now(timezone.utc).date().isoformat()
    payload = {
        "schemaVersion": 1,
        "fetchedAt": fetched_at,
        "lastDataDate": today_iso,
        "sourceStatus": source_status,
        "bok": sections["bok"],
        "trendforce": sections["trendforce"],
        "cfm": sections["cfm"],
        "diskprices": sections["diskprices"],
    }

    archive_days = 0
    if not args.dry_run:
        OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = OUTPUT_PATH.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(OUTPUT_PATH)
        archive_days = _append_daily_archive(payload)

    print(
        json.dumps(
            {
                "source": "memory_prices",
                "refreshStatus": "fresh" if not failed_sources else "partial",
                "publishable": True,
                "lastDataDate": today_iso,
                "freshSources": ok_count,
                "failedSources": failed_sources,
                "archiveDays": archive_days,
                "bokDram": ((sections["bok"].get("series") or {}).get("dram") or {}).get("latestValue"),
                "dxi": (sections["trendforce"].get("dxi") or {}).get("value"),
                "cfmDram": (sections["cfm"].get("dramIndex") or {}).get("latest"),
                "cfmNand": (sections["cfm"].get("nandIndex") or {}).get("latest"),
                "usNvmeMed": ((((sections["diskprices"].get("locales") or {}).get("us") or {}).get("categories") or {}).get("nvme_ssd_new") or {}).get("median"),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
