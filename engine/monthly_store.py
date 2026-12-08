"""Monthly compressed archive store for growing daily time-series datasets.

Replaces single monolithic multi-megabyte JSON files in Git with deterministic
monthly ``YYYY-MM.json.gz`` partitions + a lightweight ``index.json`` manifest.

Design guarantees:
- Deterministic gzip (``compresslevel=9, mtime=0``) so unchanged historical
  months produce byte-identical output and are never rewritten in Git.
- Every month file records ``rows``, ``bytes_raw``, ``bytes_gz``, ``sha256_raw``,
  and ``sha256_gz`` in ``index.json``; corrupt partitions raise ``ValueError``.
- Seamless fallback: callers pointing at a legacy monolithic JSON path (e.g. in
  unit tests using ``tmp_path``) continue to work transparently.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple


MONTH_RE = re.compile(r"^\d{4}-\d{2}$")
ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_ROOT = ROOT / "tracker_data" / "archive"


def _sha256(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _gzip_deterministic(raw: bytes) -> bytes:
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, compresslevel=9, mtime=0) as gz:
        gz.write(raw)
    return buf.getvalue()


def _gunzip(data: bytes) -> bytes:
    with gzip.GzipFile(fileobj=io.BytesIO(data), mode="rb") as gz:
        return gz.read()


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def write_monthly_archive(
    archive_dir: Path,
    rows: Sequence[Dict[str, Any]],
    *,
    metadata: Optional[Dict[str, Any]] = None,
    date_field: str = "date",
    sort_key: Optional[Callable[[Dict[str, Any]], Any]] = None,
) -> Dict[str, Any]:
    """Partition ``rows`` by ``YYYY-MM`` and write deterministic ``.json.gz`` files.

    Existing month files whose ``sha256_raw`` has not changed are left untouched
    on disk to avoid noisy diffs and unnecessary mtime churn.
    """
    archive_dir = Path(archive_dir)
    archive_dir.mkdir(parents=True, exist_ok=True)

    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        day = str(row.get(date_field) or "")
        month = day[:7]
        if not MONTH_RE.match(month):
            raise ValueError(f"Row has invalid {date_field!r} for monthly archive: {day!r}")
        grouped[month].append(row)

    existing_index: Dict[str, Dict[str, Any]] = {}
    index_path = archive_dir / "index.json"
    if index_path.is_file():
        try:
            old = json.loads(index_path.read_text(encoding="utf-8"))
            for item in old.get("months") or []:
                if isinstance(item, dict) and item.get("month"):
                    existing_index[str(item["month"])] = item
        except (OSError, json.JSONDecodeError):
            existing_index = {}

    months_manifest: List[Dict[str, Any]] = []
    all_months = sorted(grouped)
    latest_month = all_months[-1] if all_months else ""

    for month in all_months:
        month_rows = grouped[month]
        if sort_key is not None:
            month_rows = sorted(month_rows, key=sort_key)
        raw = json.dumps(month_rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        raw_sha = _sha256(raw)
        gz_path = archive_dir / f"{month}.json.gz"

        prior = existing_index.get(month)
        if prior and prior.get("sha256_raw") == raw_sha and gz_path.is_file():
            gz_bytes = gz_path.read_bytes()
            gz_sha = _sha256(gz_bytes)
        else:
            gz_bytes = _gzip_deterministic(raw)
            gz_sha = _sha256(gz_bytes)
            _atomic_write_bytes(gz_path, gz_bytes)

        months_manifest.append({
            "month": month,
            "file": gz_path.name,
            "rows": len(month_rows),
            "frozen": month < latest_month,
            "bytes_raw": len(raw),
            "bytes_gz": len(gz_bytes),
            "sha256_raw": raw_sha,
            "sha256_gz": gz_sha,
        })

    # Clean stale partition files that are no longer present
    expected_files = {item["file"] for item in months_manifest}
    for stale in archive_dir.glob("*.json.gz"):
        if stale.name not in expected_files:
            stale.unlink()

    manifest: Dict[str, Any] = {
        "schemaVersion": 1,
        "format": "monthly_json_gz",
        "totalRows": sum(item["rows"] for item in months_manifest),
        "totalBytesRaw": sum(item["bytes_raw"] for item in months_manifest),
        "totalBytesGz": sum(item["bytes_gz"] for item in months_manifest),
        "months": months_manifest,
        "metadata": metadata or {},
    }
    _atomic_write_bytes(
        index_path,
        (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
    )
    return manifest


def load_monthly_archive(
    archive_dir: Path,
    *,
    verify: bool = True,
) -> Dict[str, Any]:
    """Load and verify all ``YYYY-MM.json.gz`` partitions under ``archive_dir``."""
    archive_dir = Path(archive_dir)
    index_path = archive_dir / "index.json"
    if not index_path.is_file():
        raise FileNotFoundError(f"Monthly archive index missing: {index_path}")
    manifest = json.loads(index_path.read_text(encoding="utf-8"))
    months = manifest.get("months")
    if not isinstance(months, list):
        raise ValueError(f"Invalid monthly archive manifest: {index_path}")

    all_rows: List[Dict[str, Any]] = []
    for item in months:
        gz_path = archive_dir / str(item["file"])
        if not gz_path.is_file():
            raise FileNotFoundError(f"Missing monthly partition: {gz_path}")
        gz_bytes = gz_path.read_bytes()
        if verify:
            if len(gz_bytes) != item.get("bytes_gz"):
                raise ValueError(f"{gz_path.name}: bytes_gz mismatch")
            if _sha256(gz_bytes) != item.get("sha256_gz"):
                raise ValueError(f"{gz_path.name}: sha256_gz mismatch")
        raw = _gunzip(gz_bytes)
        if verify:
            if len(raw) != item.get("bytes_raw"):
                raise ValueError(f"{gz_path.name}: bytes_raw mismatch")
            if _sha256(raw) != item.get("sha256_raw"):
                raise ValueError(f"{gz_path.name}: sha256_raw mismatch")
        part_rows = json.loads(raw.decode("utf-8"))
        if verify and len(part_rows) != item.get("rows"):
            raise ValueError(f"{gz_path.name}: row count mismatch")
        all_rows.extend(part_rows)

    meta = dict(manifest.get("metadata") or {})
    meta["rows"] = all_rows
    return meta


def load_dataset_payload(
    *,
    archive_dir: Optional[Path] = None,
    legacy_path: Optional[Path] = None,
    verify: bool = True,
) -> Dict[str, Any]:
    """Load from monthly compressed archive if present, else fall back to legacy JSON."""
    if archive_dir is not None and (Path(archive_dir) / "index.json").is_file():
        return load_monthly_archive(Path(archive_dir), verify=verify)
    if legacy_path is not None and Path(legacy_path).is_file():
        return json.loads(Path(legacy_path).read_text(encoding="utf-8"))
    return {}
