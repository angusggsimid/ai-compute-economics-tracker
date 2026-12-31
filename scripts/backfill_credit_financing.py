#!/usr/bin/env python3
"""Credit spreads & US private construction spending from FRED (no API key required).

Sources (all public FRED graph CSV endpoints):
- BAMLH0A3HYC: ICE BofA US High Yield CCC & Lower Option-Adjusted Spread (%, daily)
- BAMLH0A0HYM2: ICE BofA US High Yield Index Option-Adjusted Spread (%, daily)
- BAMLC0A0CM:  ICE BofA US Corporate IG Index Option-Adjusted Spread (%, daily)
- DGS10:       Market Yield on U.S. Treasury Securities at 10-Year Constant Maturity (%, daily)
- PROFCONS:    US Census Total Private Construction Spending: Office (incl. Data Centers, $M SAAR, monthly)
- PRPWRCONS:   US Census Total Private Construction Spending: Power ($M SAAR, monthly)

Design notes:
- Non-blocking informational source until 14-day stability is proven.
- Preserves last-known-good per-series data if any single FRED series times out.
- Never interpolates missing business days or holidays.
"""

from __future__ import annotations

import csv
import io
import json
import os
import subprocess
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = ROOT / "tracker_data" / "backfills" / "credit_financing.json"

SERIES: dict[str, dict[str, str]] = {
    "BAMLH0A3HYC": {
        "label": "ICE BofA US CCC & Lower OAS",
        "shortLabel": "CCC 信用利差",
        "unit": "%",
        "frequency": "daily",
        "category": "credit_spread",
        "keep_from": "2021-01-01",
        "sourceUrl": "https://fred.stlouisfed.org/series/BAMLH0A3HYC",
    },
    "BAMLH0A0HYM2": {
        "label": "ICE BofA US High Yield OAS",
        "shortLabel": "高收益债 OAS",
        "unit": "%",
        "frequency": "daily",
        "category": "credit_spread",
        "keep_from": "2021-01-01",
        "sourceUrl": "https://fred.stlouisfed.org/series/BAMLH0A0HYM2",
    },
    "BAMLC0A0CM": {
        "label": "ICE BofA US Corporate IG OAS",
        "shortLabel": "投资级债 OAS",
        "unit": "%",
        "frequency": "daily",
        "category": "credit_spread",
        "keep_from": "2021-01-01",
        "sourceUrl": "https://fred.stlouisfed.org/series/BAMLC0A0CM",
    },
    "DGS10": {
        "label": "US 10-Year Treasury Yield",
        "shortLabel": "10Y 美债利率",
        "unit": "%",
        "frequency": "daily",
        "category": "rate_backdrop",
        "keep_from": "2021-01-01",
        "sourceUrl": "https://fred.stlouisfed.org/series/DGS10",
    },
    "PROFCONS": {
        "label": "US Census Private Construction: Office (incl. Data Centers)",
        "shortLabel": "美私人办公/IDC土建",
        "unit": "M USD SAAR",
        "frequency": "monthly",
        "category": "construction",
        "keep_from": "2018-01-01",
        "sourceUrl": "https://fred.stlouisfed.org/series/PROFCONS",
    },
    "PRPWRCONS": {
        "label": "US Census Private Construction: Power",
        "shortLabel": "美私人电力土建",
        "unit": "M USD SAAR",
        "frequency": "monthly",
        "category": "construction",
        "keep_from": "2018-01-01",
        "sourceUrl": "https://fred.stlouisfed.org/series/PRPWRCONS",
    },
}


def parse_fred_csv(raw_csv: str, keep_from: str) -> list[list[Any]]:
    """Parse a FRED graph CSV response into [[date, float_value], ...], dropping '.' blanks."""
    lines = raw_csv.strip().splitlines()
    if len(lines) < 2 or "observation_date" not in lines[0].lower():
        raise ValueError("Unexpected FRED CSV header")
    out: list[list[Any]] = []
    for line in lines[1:]:
        parts = line.split(",")
        if len(parts) < 2:
            continue
        day = parts[0].strip()
        val_str = parts[1].strip()
        if not day or not val_str or val_str == "." or day < keep_from:
            continue
        try:
            val = float(val_str)
        except ValueError:
            continue
        out.append([day, round(val, 6)])
    out.sort(key=lambda row: row[0])
    return out


USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
MAX_ATTEMPTS = 3
INCREMENTAL_OVERLAP_DAYS = 90


def _merge_series(
    existing_rows: list[list[Any]] | None,
    new_rows: list[list[Any]],
    keep_from: str,
) -> list[list[Any]]:
    merged: dict[str, float] = {}
    for row in existing_rows or []:
        if isinstance(row, list) and len(row) >= 2 and isinstance(row[0], str) and row[0] >= keep_from:
            try:
                merged[row[0]] = round(float(row[1]), 6)
            except (TypeError, ValueError):
                continue
    for row in new_rows:
        if isinstance(row, list) and len(row) >= 2 and isinstance(row[0], str) and row[0] >= keep_from:
            try:
                merged[row[0]] = round(float(row[1]), 6)
            except (TypeError, ValueError):
                continue
    return [[d, merged[d]] for d in sorted(merged)]


def _incremental_start(existing_rows: list[list[Any]] | None, keep_from: str) -> str:
    if not existing_rows or len(existing_rows) < 10:
        return keep_from
    try:
        last_day = date.fromisoformat(str(existing_rows[-1][0])[:10])
        cand = (last_day - timedelta(days=INCREMENTAL_OVERLAP_DAYS)).isoformat()
        return max(keep_from, cand)
    except Exception:
        return keep_from


def _curl_fetch(url: str, *, timeout: int = 35) -> str:
    proc = subprocess.run(
        [
            "curl", "-4", "-fsSL", "--http1.1",
            "--connect-timeout", "15", "--max-time", str(timeout),
            url,
        ],
        capture_output=True,
        text=True,
        timeout=timeout + 15,
    )
    if proc.returncode:
        raise RuntimeError(f"curl exit {proc.returncode}: {proc.stderr.strip()[:200]}")
    return proc.stdout


def _fetch_fred_api(series_id: str, start_date: str, keep_from: str, api_key: str) -> list[list[Any]]:
    url = (
        "https://api.stlouisfed.org/fred/series/observations"
        f"?series_id={series_id}&api_key={api_key}&file_type=json&observation_start={start_date}"
    )
    raw = _curl_fetch(url, timeout=30)
    data = json.loads(raw)
    obs = data.get("observations")
    if not isinstance(obs, list):
        raise ValueError(f"Unexpected FRED API response for {series_id}")
    out: list[list[Any]] = []
    for item in obs:
        day = str(item.get("date") or "").strip()
        val_str = str(item.get("value") or "").strip()
        if not day or not val_str or val_str == "." or day < keep_from:
            continue
        try:
            out.append([day, round(float(val_str), 6)])
        except ValueError:
            continue
    out.sort(key=lambda r: r[0])
    return out


def _fetch_treasury_dgs10(keep_from: str) -> list[list[Any]]:
    """Direct zero-key fallback for DGS10 from official US Treasury Daily Par Yield Curve CSV."""
    cur_year = datetime.now(timezone.utc).year
    out: list[list[Any]] = []
    for yr in (cur_year - 1, cur_year):
        url = (
            "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
            f"daily-treasury-rates.csv/{yr}/all?type=daily_treasury_yield_curve"
            f"&field_tdr_date_value={yr}&page&_format=csv"
        )
        try:
            raw = _curl_fetch(url, timeout=30)
        except Exception:
            if yr == cur_year:
                raise
            continue
        reader = csv.DictReader(io.StringIO(raw))
        for row in reader:
            dt_raw = (row.get("Date") or "").strip()
            val_raw = (row.get("10 Yr") or "").strip()
            if not dt_raw or not val_raw:
                continue
            try:
                mm, dd, yyyy = dt_raw.split("/")
                iso = f"{int(yyyy):04d}-{int(mm):02d}-{int(dd):02d}"
                val = round(float(val_raw), 6)
            except Exception:
                continue
            if iso >= keep_from:
                out.append([iso, val])
    if not out:
        raise RuntimeError("US Treasury CSV returned 0 valid 10Y rows")
    out.sort(key=lambda r: r[0])
    return out


def fetch_series(
    series_id: str,
    existing_rows: list[list[Any]] | None = None,
) -> tuple[list[list[Any]], str]:
    keep_from = SERIES[series_id]["keep_from"]
    start_date = _incremental_start(existing_rows, keep_from)
    api_key = (os.environ.get("FRED_API_KEY") or "").strip()
    errors: list[str] = []

    # Tier 1: Official FRED JSON API (when FRED_API_KEY is configured)
    if api_key:
        for attempt in range(1, 3):
            try:
                rows = _fetch_fred_api(series_id, start_date, keep_from, api_key)
                merged = _merge_series(existing_rows, rows, keep_from)
                if merged:
                    return merged, "fred_api"
            except Exception as exc:
                errors.append(f"api#{attempt}: {exc}")
                if attempt < 2:
                    time.sleep(1.5)

    # Tier 2: Hardened zero-key FRED graph CSV (IPv4 + incremental cosd + 45s timeout)
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}&cosd={start_date}"
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            raw = _curl_fetch(url, timeout=35)
            rows = parse_fred_csv(raw, keep_from)
            merged = _merge_series(existing_rows, rows, keep_from)
            if merged:
                return merged, "fred_csv"
            raise ValueError(f"{series_id} parsed 0 rows")
        except Exception as exc:
            errors.append(f"csv#{attempt}: {exc}")
            if attempt < MAX_ATTEMPTS:
                time.sleep(2.0 * attempt)

    # Tier 3: Official direct primary gov fallback where available (DGS10 -> US Treasury)
    if series_id == "DGS10":
        try:
            rows = _fetch_treasury_dgs10(keep_from)
            merged = _merge_series(existing_rows, rows, keep_from)
            if merged:
                return merged, "us_treasury_csv"
        except Exception as exc:
            errors.append(f"treasury: {exc}")

    raise RuntimeError(f"{series_id} failed: {' | '.join(errors[-2:])}")


def _load_existing() -> dict[str, Any]:
    if not OUTPUT_PATH.exists():
        return {}
    try:
        return json.loads(OUTPUT_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def main() -> int:
    fetched_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    existing = _load_existing()
    prev_datasets = existing.get("datasets") if isinstance(existing.get("datasets"), dict) else {}

    datasets: dict[str, list[list[Any]]] = {}
    fetch_methods: dict[str, str] = {}
    quality: list[dict[str, str]] = []
    fresh_count = 0
    results: dict[str, tuple[list[list[Any]] | None, str | None, str]] = {}
    for idx, sid in enumerate(SERIES):
        if idx > 0:
            time.sleep(1.2)
        try:
            rows, method = fetch_series(sid, prev_datasets.get(sid))
            if not rows:
                raise ValueError(f"{sid} returned 0 valid rows")
            results[sid] = (rows, None, method)
        except Exception as exc:
            results[sid] = (None, str(exc), "cached")

    for sid in SERIES:
        rows, err, method = results.get(sid, (None, "missing result", "cached"))
        if rows is not None:
            datasets[sid] = rows
            fetch_methods[sid] = method
            fresh_count += 1
        else:
            quality.append({"source": sid, "status": "failed", "message": err or "unknown error"})
            if sid in prev_datasets and prev_datasets[sid]:
                datasets[sid] = prev_datasets[sid]
                fetch_methods[sid] = "cached"

    if fresh_count == len(SERIES):
        refresh_status = "fresh"
    elif fresh_count > 0:
        refresh_status = "partial"
    elif datasets:
        refresh_status = "failed_using_last_good"
    else:
        refresh_status = "failed"

    latest_dates = [rows[-1][0] for rows in datasets.values() if rows]
    last_data_date = max(latest_dates) if latest_dates else None

    payload = {
        "fetchedAt": fetched_at,
        "refreshStatus": refresh_status,
        "publishable": True,
        "blocking": False,
        "lastDataDate": last_data_date,
        "seriesMeta": SERIES,
        "fetchMethods": fetch_methods,
        "datasets": datasets,
        "quality": quality,
        "notes": [
            "FRED 公开 CSV / 官方 API（可选 FRED_API_KEY）+ DGS10 美国财政部官网回退。用于追踪边际高杠杆借款人信用利差与美国土建现金落地。",
            "PROFCONS 为 US Census C30 Private Office（含数据中心的父口径），不含土地与 GPU 服务器设备。",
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
                "refreshStatus": refresh_status,
                "publishable": True,
                "blocking": False,
                "lastDataDate": last_data_date,
                "rowsPerSeries": {k: len(v) for k, v in datasets.items()},
                "failedSources": quality,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
