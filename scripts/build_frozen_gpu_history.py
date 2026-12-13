#!/usr/bin/env python3
"""Build a one-time, SHA-256 hash-pinned frozen 2023-2026 GPU rental historical anchor.

Source: MIT-licensed `rahilmittal1/gpu-price-history` (`data/rent/rent_index_monthly.csv`),
reconstructed from versioned public sources (AWS EC2 Price List Bulk API, SkyPilot Catalog
Git history, dstack gpuhunt numbered snapshots).

Strict separation discipline:
- Truncated at 2026-06 (month before our live self-collected daily neocloud archive begins in 2026-07).
- Stored as a frozen static reference artifact in `data/frozen_gpu_history_2023_2026.json`.
- Rendered in UI strictly as an opt-in dashed reference layer separated by a hard seam line.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = ROOT / "data" / "frozen_gpu_history_2023_2026.json"
SOURCE_URL = "https://raw.githubusercontent.com/rahilmittal1/gpu-price-history/main/data/rent/rent_index_monthly.csv"
SEAM_CUTOFF_MONTH = "2026-06"

TARGET_SPECS = {
    "H100": [
        ("H100", "SXM", "neocloud_on_demand", "neocloud"),
        ("H100", "SXM", "hyperscaler_on_demand", "hyperscaler"),
    ],
    "H200": [
        ("H200", "SXM", "neocloud_on_demand", "neocloud"),
        ("H200", "SXM", "hyperscaler_on_demand", "hyperscaler"),
    ],
    "B200": [
        ("B200", "SXM", "neocloud_on_demand", "neocloud"),
    ],
    "A100": [
        ("A100-80GB", "SXM", "neocloud_on_demand", "neocloud"),
        ("A100-80GB", "SXM", "hyperscaler_on_demand", "hyperscaler"),
    ],
}


def main() -> int:
    proc = subprocess.run(
        ["curl", "-sS", "--max-time", "30", SOURCE_URL],
        capture_output=True,
        text=True,
        timeout=40,
    )
    if proc.returncode or not proc.stdout.strip():
        raise RuntimeError(f"Failed fetching historical CSV: {proc.stderr[:200]}")

    raw_csv = proc.stdout
    source_sha = hashlib.sha256(raw_csv.encode("utf-8")).hexdigest()
    reader = csv.DictReader(io.StringIO(raw_csv))

    by_gpu: dict[str, dict[str, list[dict[str, Any]]]] = {
        gpu: {"neocloud": [], "hyperscaler": []} for gpu in TARGET_SPECS
    }
    lookup = {}
    for gpu, specs in TARGET_SPECS.items():
        for raw_gpu, ff, seg, bucket in specs:
            lookup[(raw_gpu, ff, seg)] = (gpu, bucket)

    for row in reader:
        month = (row.get("month") or "").strip()
        if not month or month < "2023-01" or month > SEAM_CUTOFF_MONTH:
            continue
        key = ((row.get("gpu") or "").strip(), (row.get("form_factor") or "").strip(), (row.get("segment") or "").strip())
        if key not in lookup:
            continue
        gpu, bucket = lookup[key]
        try:
            med = float(row["median_usd_per_gpu_hour"])
            n_prov = int(row.get("n_providers") or 0)
        except (KeyError, ValueError):
            continue
        by_gpu[gpu][bucket].append({
            "date": f"{month}-15",
            "month": month,
            "value": round(med, 3),
            "nProviders": n_prov,
        })

    for gpu in by_gpu:
        for bucket in ("neocloud", "hyperscaler"):
            by_gpu[gpu][bucket].sort(key=lambda r: r["month"])

    payload = {
        "schemaVersion": 1,
        "frozenAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "seamCutoffMonth": SEAM_CUTOFF_MONTH,
        "seamLabel": "2026-07 自采日频口径起点",
        "sourceRepo": "https://github.com/rahilmittal1/gpu-price-history",
        "sourceUrl": SOURCE_URL,
        "license": "MIT",
        "sourceCsvSha256": source_sha,
        "methodologyNote": "由带不可变版本历史的公开源（AWS EC2 价目表历史版本 + SkyPilot Git 历史 + dstack gpuhunt 快照）按月重建的挂牌中位价，截断至 2026-06，严禁与 2026-07 起的实时自采口径混拼。",
        "byGpu": by_gpu,
    }
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    OUTPUT_PATH.write_text(text, encoding="utf-8")
    out_sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    counts = {g: {k: len(v) for k, v in buckets.items()} for g, buckets in by_gpu.items()}
    print(json.dumps({"output": str(OUTPUT_PATH), "sha256": out_sha[:16], "sourceSha256": source_sha[:16], "counts": counts}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
