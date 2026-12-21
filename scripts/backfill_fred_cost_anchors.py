#!/usr/bin/env python3
"""Cost anchors from FRED (no API key required): CPI (hardware deflator) + US electricity price.

- CPIAUCSL: 全项目 CPI，用于把名义硬件价格换算实际值
- APU000072610: 美国城市平均电价（USD/kWh，月度）——GPU 推理 OPEX 底座
- APU000072620: 美国城市天然气均价（USD/therm，月度）
定位：非阻塞信息源；官方免费公开数据。
"""

from __future__ import annotations

import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = ROOT / "tracker_data" / "backfills" / "fred_cost_anchors.json"
SERIES = {
    "CPIAUCSL": {"label": "US CPI All Urban Consumers", "unit": "index1982-84=100", "keep_from": "2020-01-01"},
    "APU000072610": {"label": "US City Avg Electricity Price", "unit": "USD per kWh", "keep_from": "2020-01-01"},
    "APU000072620": {"label": "US Utility Piped Gas Price", "unit": "USD per therm", "keep_from": "2020-01-01"},
}
USER_AGENT = "Mozilla/5.0 (compatible; AIComputeEconomicsTracker/1.0)"
MAX_ATTEMPTS = 2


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
                capture_output=True, text=True, timeout=22,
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
    series_ids = list(SERIES.keys())
    for idx, sid in enumerate(series_ids):
        if idx > 0:
            time.sleep(0.6)
        try:
            rows = fetch_series(sid)
            datasets[sid] = rows
            fresh_count += 1
        except Exception as exc:
            quality.append({"source": sid, "status": "failed", "message": str(exc)})
            cached = prev_datasets.get(sid)
            if isinstance(cached, list) and cached:
                datasets[sid] = cached

    if fresh_count == len(SERIES):
        refresh_status = "fresh"
    elif fresh_count > 0:
        refresh_status = "partial"
    elif datasets:
        refresh_status = "failed_using_last_good"
    else:
        refresh_status = "failed"

    payload = {
        "fetchedAt": fetched_at,
        "refreshStatus": refresh_status,
        "publishable": True,
        "seriesMeta": SERIES,
        "datasets": datasets,
        "quality": quality,
        "blocking": False,
        "notes": ["FRED 公开 CSV 端点，无需 API key。用于名义->实际换算与电力 OPEX 锚。"],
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
