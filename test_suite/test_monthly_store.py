"""Tests for deterministic monthly compressed archives and decoupled CI modes."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest

from engine.monthly_store import (
    ARCHIVE_ROOT,
    load_dataset_payload,
    load_monthly_archive,
    write_monthly_archive,
)
from scripts import refresh_and_build


def test_monthly_archive_roundtrip_and_compression(tmp_path: Path) -> None:
    archive_dir = tmp_path / "neocloud"
    rows = [
        {"date": f"2026-01-{day:02d}", "provider": "lambda", "gpu": "H100", "price": 2.49}
        for day in range(1, 20)
    ] + [
        {"date": f"2026-02-{day:02d}", "provider": "coreweave", "gpu": "H200", "price": 3.10}
        for day in range(1, 15)
    ]
    manifest = write_monthly_archive(
        archive_dir,
        rows,
        metadata={"dataset": "neocloud", "schemaVersion": 2},
        sort_key=lambda r: (r["date"], r["provider"]),
    )
    assert manifest["totalRows"] == len(rows)
    assert len(manifest["months"]) == 2
    assert manifest["months"][0]["month"] == "2026-01"
    assert manifest["months"][0]["frozen"] is True
    assert manifest["months"][1]["month"] == "2026-02"
    assert manifest["months"][1]["frozen"] is False
    assert manifest["totalBytesGz"] < manifest["totalBytesRaw"]

    loaded = load_monthly_archive(archive_dir, verify=True)
    assert loaded["dataset"] == "neocloud"
    assert loaded["rows"] == sorted(rows, key=lambda r: (r["date"], r["provider"]))


def test_monthly_archive_unchanged_month_not_rewritten(tmp_path: Path) -> None:
    archive_dir = tmp_path / "orderbook"
    jan = [{"date": "2026-01-10", "sku": "H100", "price": 2.1}]
    feb = [{"date": "2026-02-01", "sku": "H100", "price": 2.0}]
    write_monthly_archive(archive_dir, jan + feb)

    jan_path = archive_dir / "2026-01.json.gz"
    feb_path = archive_dir / "2026-02.json.gz"
    old_jan_bytes = jan_path.read_bytes()
    # Set Jan mtime clearly in the past so any rewrite would change it
    os.utime(jan_path, (1_700_000_000, 1_700_000_000))
    old_jan_mtime = jan_path.stat().st_mtime

    feb_updated = feb + [{"date": "2026-02-02", "sku": "H100", "price": 1.95}]
    write_monthly_archive(archive_dir, jan + feb_updated)

    assert jan_path.stat().st_mtime == old_jan_mtime
    assert jan_path.read_bytes() == old_jan_bytes
    assert len(load_monthly_archive(archive_dir)["rows"]) == 3


def test_monthly_archive_detects_corruption(tmp_path: Path) -> None:
    archive_dir = tmp_path / "corrupt"
    write_monthly_archive(archive_dir, [{"date": "2026-03-01", "v": 1}])
    gz_path = archive_dir / "2026-03.json.gz"
    gz_path.write_bytes(gz_path.read_bytes() + b"\x00")
    with pytest.raises(ValueError, match="bytes_gz mismatch"):
        load_monthly_archive(archive_dir, verify=True)


def test_load_dataset_payload_prefers_archive_and_falls_back_to_legacy(tmp_path: Path) -> None:
    legacy = tmp_path / "legacy.json"
    legacy.write_text(json.dumps({"source": "legacy", "rows": [{"date": "2026-01-01"}]}), encoding="utf-8")

    archive_dir = tmp_path / "arch"
    # Before archive exists, falls back to legacy
    from_legacy = load_dataset_payload(archive_dir=archive_dir, legacy_path=legacy)
    assert from_legacy["source"] == "legacy"

    # Once archive exists, archive takes precedence
    write_monthly_archive(archive_dir, [{"date": "2026-01-02"}], metadata={"source": "archive"})
    from_arch = load_dataset_payload(archive_dir=archive_dir, legacy_path=legacy)
    assert from_arch["source"] == "archive"
    assert from_arch["rows"][0]["date"] == "2026-01-02"


def test_repo_archives_verify_cleanly() -> None:
    for name in ("neocloud", "orderbook"):
        payload = load_monthly_archive(ARCHIVE_ROOT / name, verify=True)
        assert len(payload["rows"]) > 0


def test_refresh_and_build_decoupled_modes(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[str] = []
    status_path = tmp_path / "status.json"
    status_path.write_text(json.dumps({"publishable": True}), encoding="utf-8")
    monkeypatch.setattr(refresh_and_build, "STATUS_PATH", status_path)

    def fake_collect(python: str) -> dict:
        calls.append("collect")
        return {"publishable": True, "status": "ready"}

    def fake_build(python: str) -> None:
        calls.append("build")

    monkeypatch.setattr(refresh_and_build, "_collect_all", fake_collect)
    monkeypatch.setattr(refresh_and_build, "_build_site", fake_build)

    assert refresh_and_build.main(["--collect-only"]) == 0
    assert calls == ["collect"]

    calls.clear()
    assert refresh_and_build.main(["--build-only"]) == 0
    assert calls == ["build"]

    calls.clear()
    assert refresh_and_build.main([]) == 0
    assert calls == ["collect", "build"]
