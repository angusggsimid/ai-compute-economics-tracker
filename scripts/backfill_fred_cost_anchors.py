#!/usr/bin/env python3
"""Cost anchors from FRED (no API key required): CPI (hardware deflator) + US electricity price.

- CPIAUCSL: 全项目 CPI，用于把名义硬件价格换算实际值
- APU000072610: 美国城市平均电价（USD/kWh，月度）——GPU 推理 OPEX 底座
- APU000072620: 美国城市天然气均价（USD/therm，月度）
定位：非阻塞信息源；官方免费公开数据。
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = ROOT / "tracker_data" / "backfills" / "fred_cost_anchors.json"
SERIES = {
    "CPIAUCSL": {"label": "US CPI All Urban Consumers", "unit": "index1982-84=100", "keep_from": "2020-01-01"},
    "APU000072610": {"label": "US City Avg Electricity Price", "unit": "USD per kWh", "keep_from": "2020-01-01"},
    "APU000072620": {"label": "US Utility Piped Gas Price", "unit": "USD per therm", "keep_from": "2020-01-01"},
}
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
MAX_ATTEMPTS = 3
INCREMENTAL_OVERLAP_DAYS = 180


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
        capture_output=True, text=True, timeout=timeout + 15,
    )
    if proc.returncode:
        raise RuntimeError(f"curl exit {proc.returncode}: {proc.stderr.strip()[:200]}")
    return proc.stdout


def parse_fred_csv(raw_csv: str, keep_from: str) -> list[list[Any]]:
    """Validate FRED CSV header and parse [[date, float], ...], dropping blanks/non-numeric."""
    lines = raw_csv.strip().splitlines()
    if len(lines) < 2:
        raise ValueError("Unexpected FRED CSV response (too few lines)")
    header_lc = lines[0].strip().lower()
    if not (header_lc.startswith("observation_date,") or header_lc.startswith("date,")):
        raise ValueError(f"Unexpected FRED CSV header: {lines[0][:80]}")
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
    if not out:
        raise ValueError("FRED CSV parsed 0 valid rows")
    out.sort(key=lambda row: row[0])
    return out


def _fetch_fred_api(series_id: str, start_date: str, keep_from: str, api_key: str) -> list[list[Any]]:
    url = (
        "https://api.stlouisfed.org/fred/series/observations"
        f"?series_id={series_id}&api_key={api_key}&file_type=json&observation_start={start_date}"
    )
    data = json.loads(_curl_fetch(url, timeout=30))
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


def fetch_series(
    series_id: str,
    existing_rows: list[list[Any]] | None = None,
) -> tuple[list[list[Any]], str]:
    keep_from = SERIES[series_id]["keep_from"]
    start_date = _incremental_start(existing_rows, keep_from)
    api_key = (os.environ.get("FRED_API_KEY") or "").strip()
    errors: list[str] = []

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
    series_ids = list(SERIES.keys())
    for idx, sid in enumerate(series_ids):
        if idx > 0:
            time.sleep(1.2)
        try:
            rows, method = fetch_series(sid, prev_datasets.get(sid))
            datasets[sid] = rows
            fetch_methods[sid] = method
            fresh_count += 1
        except Exception as exc:
            quality.append({"source": sid, "status": "failed", "message": str(exc)})
            cached = prev_datasets.get(sid)
            if isinstance(cached, list) and cached:
                datasets[sid] = cached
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
        "lastDataDate": last_data_date,
        "seriesMeta": SERIES,
        "fetchMethods": fetch_methods,
        "datasets": datasets,
        "quality": quality,
        "blocking": False,
        "notes": ["FRED 公开 CSV / 官方 API（可选 FRED_API_KEY）。用于名义->实际换算与电力 OPEX 锚。"],
    }
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = OUTPUT_PATH.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(OUTPUT_PATH)
    print(json.dumps({
        "output": str(OUTPUT_PATH),
        "refreshStatus": payload["refreshStatus"],
        "publishable": True,
        "rowsPerSeries": {k: len(v) for k, v in datasets.items()},
        "failedSources": quality,
        "blocking": False,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
