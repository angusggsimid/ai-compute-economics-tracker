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

import json
import subprocess
import time
from datetime import datetime, timezone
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


USER_AGENT = "Mozilla/5.0 (compatible; AIComputeEconomicsTracker/1.0)"
MAX_ATTEMPTS = 2


def fetch_series(series_id: str) -> list[list[Any]]:
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
    last_err: Exception | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            proc = subprocess.run(
                [
                    "curl", "-fsSL", "--http1.1", "--max-time", "15",
                    "-A", USER_AGENT,
                    url,
                ],
                capture_output=True,
                text=True,
                timeout=22,
            )
            if proc.returncode:
                raise RuntimeError(f"curl exit {proc.returncode}: {proc.stderr.strip()[:200]}")
            return parse_fred_csv(proc.stdout, SERIES[series_id]["keep_from"])
        except Exception as exc:
            last_err = exc
            if attempt < MAX_ATTEMPTS:
                time.sleep(1.5 * attempt)
    raise RuntimeError(f"{series_id} failed after {MAX_ATTEMPTS} attempts: {last_err}")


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
    quality: list[dict[str, str]] = []
    fresh_count = 0
    results: dict[str, tuple[list[list[Any]] | None, str | None]] = {}
    for idx, sid in enumerate(SERIES):
        if idx > 0:
            time.sleep(0.6)
        try:
            rows = fetch_series(sid)
            if not rows:
                raise ValueError(f"{sid} returned 0 valid rows")
            results[sid] = (rows, None)
        except Exception as exc:
            results[sid] = (None, str(exc))

    for sid in SERIES:
        rows, err = results.get(sid, (None, "missing result"))
        if rows is not None:
            datasets[sid] = rows
            fresh_count += 1
        else:
            quality.append({"source": sid, "status": "failed", "message": err or "unknown error"})
            if sid in prev_datasets and prev_datasets[sid]:
                datasets[sid] = prev_datasets[sid]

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
        "datasets": datasets,
        "quality": quality,
        "notes": [
            "FRED 公开 CSV 端点，零 API Key。用于追踪边际高杠杆借款人信用利差与美国土建现金落地。",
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
