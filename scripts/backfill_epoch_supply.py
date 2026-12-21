#!/usr/bin/env python3
"""Ingest Epoch AI chip sales timelines (A2) and 101 Frontier AI Data Centers (A3).

Outputs (both atomic writes, last-good preserved on transient network failure):
1. tracker_data/backfills/epoch_chip_sales.json
   - Preserves full backward compatibility with existing `rows` schema.
   - Adds 5th/95th percentile H100e bounds, Unit bounds, and Total TDP (W) (+ 5th/95th bounds).
   - Adds pre-aggregated `quarterlySummary` & `latestCompleteQuarter` (e.g. 2026-Q2).
2. tracker_data/backfills/epoch_data_centers.json
   - Ingests Epoch AI `data_center_timelines.csv` & `data_centers.csv` (101 frontier AI campuses).
   - Computes operational IT/Total GW by quarter, quarterly delta operational IT GW,
     18-month forward unrisked pipeline GW, and Top-5 Owners breakdown
     (Google / Meta / Amazon / xAI / Microsoft + Other).

License: Epoch AI open databases (epoch.ai/data); attribution required.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import re
import statistics
import subprocess
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = ROOT / "tracker_data" / "backfills" / "epoch_chip_sales.json"
DC_OUTPUT_PATH = ROOT / "tracker_data" / "backfills" / "epoch_data_centers.json"
DC_ARCHIVE_DIR = ROOT / "tracker_data" / "archive" / "epoch_dc_snapshots"

SOURCE_URL = "https://epoch.ai/data/ai_chip_sales_timelines_by_chip.csv"
DC_TIMELINES_URL = "https://epoch.ai/data/data_centers/data_center_timelines.csv"
DC_METADATA_URL = "https://epoch.ai/data/data_centers/data_centers.csv"

USER_AGENT = "AIComputeEconomicsTracker/1.0"
ATTRIBUTION = "Data by Epoch AI (epoch.ai/data/ai-chip-sales), open database; attribution required."
DC_ATTRIBUTION = "Data by Epoch AI (epoch.ai/data/data-centers), open database; attribution required."
DC_SCOPE_NOTE = "101座前沿AI园区（不含托管Colo/旧机房改造）"

NUMERIC_CHIP_COLUMNS = {
    "Number of Units",
    "Number of Units (5th percentile)",
    "Number of Units (95th percentile)",
    "Compute estimate in H100e (median)",
    "H100e (5th percentile)",
    "H100e (95th percentile)",
    "Chip TDP (W)",
    "Total TDP (W)",
    "Total TDP (W) (5th percentile)",
    "Total TDP (W) (95th percentile)",
}

KEEP_COLUMNS = (
    "Name",
    "Chip manufacturer",
    "Start date",
    "End date",
    "Incomplete",
    "Number of Units",
    "Number of Units (5th percentile)",
    "Number of Units (95th percentile)",
    "Compute estimate in H100e (median)",
    "H100e (5th percentile)",
    "H100e (95th percentile)",
    "Chip type",
    "Chip TDP (W)",
    "Total TDP (W)",
    "Total TDP (W) (5th percentile)",
    "Total TDP (W) (95th percentile)",
)

OWNER_DISPLAY_MAP = {
    "SpaceXAI": "xAI",
}


def _sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _http_get_bytes(url: str, timeout: int = 30) -> bytes:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=timeout) as response:
        return response.read()


def _write_json_atomic(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def _write_gzip_json_atomic(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
    temporary.write_bytes(gzip.compress(raw, compresslevel=6, mtime=0))
    temporary.replace(path)


def _compact_campus_timelines(
    by_dc: Dict[str, List[Tuple[str, float, float, float]]],
    min_step_mw: float = 10.0,
) -> Dict[str, List[List[Any]]]:
    """Keep compact step-change milestones (>= min_step_mw) per campus for D2b slippage tracking."""
    out: Dict[str, List[List[Any]]] = {}
    for dc_name in sorted(by_dc):
        pts = by_dc[dc_name]
        if not pts:
            continue
        kept: List[List[Any]] = []
        last_it: Optional[float] = None
        last_tot: Optional[float] = None
        for idx, (d_str, it_mw, tot_mw, _h100e) in enumerate(pts):
            is_last = idx == len(pts) - 1
            if last_it is None:
                if it_mw > 0 or tot_mw > 0 or is_last:
                    kept.append([d_str, round(it_mw, 1), round(tot_mw, 1)])
                    last_it, last_tot = it_mw, tot_mw
                continue
            if (
                abs(it_mw - last_it) >= min_step_mw
                or abs(tot_mw - (last_tot or 0.0)) >= min_step_mw
                or (is_last and (round(it_mw, 1) != kept[-1][1] or round(tot_mw, 1) != kept[-1][2]))
            ):
                kept.append([d_str, round(it_mw, 1), round(tot_mw, 1)])
                last_it, last_tot = it_mw, tot_mw
        if kept:
            out[dc_name] = kept
    return out


def archive_epoch_dc_snapshot(
    dc_payload: Dict[str, Any],
    *,
    archive_dir: Path = DC_ARCHIVE_DIR,
    snapshot_date: Optional[str] = None,
    force: bool = False,
    max_unchanged_days: int = 30,
) -> Dict[str, Any]:
    """Persist a change-triggered immutable gzipped snapshot into `epoch_dc_snapshots/`.

    Writes `YYYY-MM-DD.json.gz` + updates `index.json` only when:
    - no prior archive snapshot exists, OR
    - `sourceSha256.timelines` / `sourceSha256.dataCenters` changed vs latest archive entry, OR
    - `>= max_unchanged_days` elapsed since the latest archived snapshot (or `force=True`).
    Never overwrites an existing `YYYY-MM-DD.json.gz` file.
    """
    snap_date = (snapshot_date or str(dc_payload.get("asOfDate") or "")[:10]).strip()
    if len(snap_date) != 10:
        snap_date = datetime.now(timezone.utc).date().isoformat()

    archive_dir.mkdir(parents=True, exist_ok=True)
    index_path = archive_dir / "index.json"
    if index_path.exists():
        try:
            index_doc = json.loads(index_path.read_text(encoding="utf-8"))
        except Exception:
            index_doc = {"snapshots": []}
    else:
        index_doc = {"snapshots": []}

    snapshots: List[Dict[str, Any]] = list(index_doc.get("snapshots") or [])
    snapshots.sort(key=lambda s: str(s.get("snapshotDate") or ""))

    target_file = archive_dir / f"{snap_date}.json.gz"
    if target_file.exists():
        return {"written": False, "reason": "already_exists", "snapshotDate": snap_date, "file": target_file.name}

    sha_map = dc_payload.get("sourceSha256") or {}
    sha_tl = sha_map.get("timelines")
    sha_dc = sha_map.get("dataCenters")

    if snapshots and not force:
        last = snapshots[-1]
        sha_changed = (sha_tl != last.get("timelinesSha256")) or (sha_dc != last.get("dataCentersSha256"))
        try:
            days_since = (date.fromisoformat(snap_date) - date.fromisoformat(str(last.get("snapshotDate") or ""))).days
        except ValueError:
            days_since = max_unchanged_days
        if not sha_changed and days_since < max_unchanged_days:
            return {
                "written": False,
                "reason": "unchanged_within_interval",
                "snapshotDate": snap_date,
                "daysSinceLast": days_since,
            }

    snapshot_obj: Dict[str, Any] = {
        "snapshotDate": snap_date,
        "asOfDate": dc_payload.get("asOfDate"),
        "fetchedAt": dc_payload.get("fetchedAt"),
        "sourceSha256": {"timelines": sha_tl, "dataCenters": sha_dc},
        "totalCampusCount": dc_payload.get("totalCampusCount"),
        "summary": dc_payload.get("summary") or {},
        "quarterlySeries": dc_payload.get("quarterlySeries") or [],
        "campuses": dc_payload.get("campuses") or [],
    }
    if dc_payload.get("campusTimelines"):
        snapshot_obj["campusTimelines"] = dc_payload["campusTimelines"]

    _write_gzip_json_atomic(target_file, snapshot_obj)

    entry = {
        "snapshotDate": snap_date,
        "file": target_file.name,
        "asOfDate": dc_payload.get("asOfDate"),
        "timelinesSha256": sha_tl,
        "dataCentersSha256": sha_dc,
        "totalCampusCount": dc_payload.get("totalCampusCount"),
        "operationalItPowerGw": (dc_payload.get("summary") or {}).get("operationalItPowerGw"),
        "pipeline18mAddedItPowerGw": (dc_payload.get("summary") or {}).get("pipeline18mAddedItPowerGw"),
    }
    by_date = {str(s.get("snapshotDate")): s for s in snapshots if s.get("snapshotDate")}
    by_date[snap_date] = entry
    ordered_snaps = [by_date[k] for k in sorted(by_date)]
    _write_json_atomic(
        index_path,
        {
            "schemaVersion": 1,
            "updatedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "snapshotCount": len(ordered_snaps),
            "snapshots": ordered_snaps,
        },
    )
    return {"written": True, "reason": "archived", "snapshotDate": snap_date, "file": target_file.name}


def seed_archive_from_git_history(
    *,
    repo_root: Path = ROOT,
    archive_dir: Path = DC_ARCHIVE_DIR,
    rel_path: str = "tracker_data/backfills/epoch_data_centers.json",
) -> Dict[str, Any]:
    """Read-only git history seed for `epoch_dc_snapshots/` (unique sourceSha256 change points only)."""
    proc = subprocess.run(
        ["git", "-C", str(repo_root), "log", "--format=%H %cs", "--", rel_path],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return {"seeded": 0, "skipped": 0, "error": proc.stderr.strip() or "no_git_history"}

    commits = [line.strip().split() for line in reversed(proc.stdout.strip().splitlines()) if line.strip()]
    seeded = 0
    skipped = 0
    written_dates: List[str] = []

    for parts in commits:
        if len(parts) < 2:
            continue
        commit_hash, commit_date = parts[0], parts[1]
        show = subprocess.run(
            ["git", "-C", str(repo_root), "show", f"{commit_hash}:{rel_path}"],
            capture_output=True,
            text=True,
            check=False,
        )
        if show.returncode != 0 or not show.stdout.strip():
            continue
        try:
            payload = json.loads(show.stdout)
        except json.JSONDecodeError:
            continue
        res = archive_epoch_dc_snapshot(
            payload,
            archive_dir=archive_dir,
            snapshot_date=commit_date,
            force=False,
        )
        if res.get("written"):
            seeded += 1
            written_dates.append(commit_date)
        else:
            skipped += 1

    return {"seeded": seeded, "skipped": skipped, "writtenDates": written_dates}


def _quarter_from_chip_row(row: Dict[str, Any]) -> Optional[str]:
    name = str(row.get("Name") or "")
    m = re.match(r"^Q([1-4])\s+(20\d{2})\b", name)
    if m:
        return f"{m.group(2)}-Q{m.group(1)}"
    end_s = str(row.get("End date") or "")
    if len(end_s) >= 7:
        try:
            yr = int(end_s[:4])
            mo = int(end_s[5:7])
            return f"{yr:04d}-Q{(mo - 1) // 3 + 1}"
        except ValueError:
            return None
    return None


def _summarize_chip_quarters(rows: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    buckets: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        q = _quarter_from_chip_row(row)
        if not q:
            continue
        b = buckets.setdefault(
            q,
            {
                "quarter": q,
                "startDate": row.get("Start date"),
                "endDate": row.get("End date"),
                "nvidiaH100eM": 0.0,
                "googleTpuH100eM": 0.0,
                "otherH100eM": 0.0,
                "totalH100eM": 0.0,
                "h100eP05M": 0.0,
                "h100eP95M": 0.0,
                "totalTdpGw": 0.0,
                "tdpP05Gw": 0.0,
                "tdpP95Gw": 0.0,
                "nvidiaIncomplete": False,
                "nonNvidiaIncomplete": False,
                "hasNonNvidiaRows": False,
                "rowCount": 0,
            },
        )
        h_med = float(row.get("Compute estimate in H100e (median)") or 0.0) / 1e6
        h_p05 = float(row.get("H100e (5th percentile)") or 0.0) / 1e6
        h_p95 = float(row.get("H100e (95th percentile)") or 0.0) / 1e6
        tdp_gw = float(row.get("Total TDP (W)") or 0.0) / 1e9
        tdp_p05 = float(row.get("Total TDP (W) (5th percentile)") or 0.0) / 1e9
        tdp_p95 = float(row.get("Total TDP (W) (95th percentile)") or 0.0) / 1e9
        inc = str(row.get("Incomplete") or "").strip().lower() == "true"
        mfr = str(row.get("Chip manufacturer") or "").strip().lower()

        if mfr == "nvidia":
            b["nvidiaH100eM"] += h_med
            if inc:
                b["nvidiaIncomplete"] = True
        elif mfr == "google":
            b["googleTpuH100eM"] += h_med
            b["hasNonNvidiaRows"] = True
            if inc:
                b["nonNvidiaIncomplete"] = True
        else:
            b["otherH100eM"] += h_med
            b["hasNonNvidiaRows"] = True
            if inc:
                b["nonNvidiaIncomplete"] = True

        b["totalH100eM"] += h_med
        b["h100eP05M"] += h_p05
        b["h100eP95M"] += h_p95
        b["totalTdpGw"] += tdp_gw
        b["tdpP05Gw"] += tdp_p05
        b["tdpP95Gw"] += tdp_p95
        b["rowCount"] += 1

    ordered: List[Dict[str, Any]] = []
    latest_complete: Optional[str] = None
    for q in sorted(buckets):
        b = buckets[q]
        # Complete quarter = Nvidia complete AND non-Nvidia present and complete
        is_complete = (not b["nvidiaIncomplete"]) and (not b["nonNvidiaIncomplete"]) and b["hasNonNvidiaRows"]
        entry = {
            "quarter": q,
            "startDate": b["startDate"],
            "endDate": b["endDate"],
            "nvidiaH100eM": round(b["nvidiaH100eM"], 4),
            "googleTpuH100eM": round(b["googleTpuH100eM"], 4),
            "otherH100eM": round(b["otherH100eM"], 4),
            "totalH100eM": round(b["totalH100eM"], 4),
            "h100eP05M": round(b["h100eP05M"], 4),
            "h100eP95M": round(b["h100eP95M"], 4),
            "totalTdpGw": round(b["totalTdpGw"], 4),
            "tdpP05Gw": round(b["tdpP05Gw"], 4),
            "tdpP95Gw": round(b["tdpP95Gw"], 4),
            "nvidiaIncomplete": b["nvidiaIncomplete"],
            "nonNvidiaIncomplete": b["nonNvidiaIncomplete"] or (not b["hasNonNvidiaRows"]),
            "isCompleteQuarter": is_complete,
            "rowCount": b["rowCount"],
        }
        ordered.append(entry)
        if is_complete:
            latest_complete = q
    return ordered, latest_complete


def fetch_and_normalize() -> Tuple[List[Dict[str, Any]], bytes]:
    raw = _http_get_bytes(SOURCE_URL, timeout=30)
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    rows: List[Dict[str, Any]] = []
    for record in reader:
        row: Dict[str, Any] = {}
        for col in KEEP_COLUMNS:
            value = (record.get(col) or "").strip()
            if not value:
                continue
            if col in NUMERIC_CHIP_COLUMNS:
                try:
                    row[col] = float(value)
                except ValueError:
                    continue
            else:
                row[col] = value
        if row.get("Start date") and row.get("Number of Units") is not None:
            rows.append(row)
    rows.sort(key=lambda r: (r.get("Start date", ""), str(r.get("Name", ""))))
    return rows, raw


def _normalize_owner(raw_owner: str) -> Tuple[str, str]:
    cleaned = re.sub(r"#\w+", "", raw_owner or "").strip()
    if not cleaned:
        return "Unattributed", ""
    display = OWNER_DISPLAY_MAP.get(cleaned, cleaned)
    return display, cleaned


def _quarter_end_dates(start_year: int, end_year: int) -> List[Tuple[str, str]]:
    q_ends = [(1, "03-31"), (2, "06-30"), (3, "09-30"), (4, "12-31")]
    out: List[Tuple[str, str]] = []
    for yr in range(start_year, end_year + 1):
        for qn, md in q_ends:
            out.append((f"{yr:04d}-Q{qn}", f"{yr:04d}-{md}"))
    return out


def fetch_and_build_data_centers(as_of: Optional[date] = None) -> Tuple[Dict[str, Any], bytes, bytes]:
    raw_tl = _http_get_bytes(DC_TIMELINES_URL, timeout=30)
    raw_dc = _http_get_bytes(DC_METADATA_URL, timeout=30)

    today = as_of or datetime.now(timezone.utc).date()
    as_of_iso = today.isoformat()
    pipeline_18m_date = today + timedelta(days=548)  # ~18 months forward
    pipeline_18m_iso = pipeline_18m_date.isoformat()

    dc_meta: Dict[str, Dict[str, Any]] = {}
    for rec in csv.DictReader(io.StringIO(raw_dc.decode("utf-8-sig"))):
        name = (rec.get("Name") or "").strip()
        if not name:
            continue
        owner_display, owner_raw = _normalize_owner(rec.get("Owner") or "")
        dc_meta[name] = {
            "name": name,
            "owner": owner_display,
            "ownerRaw": owner_raw or None,
            "ownerConfidenceRaw": (rec.get("Owner") or "").strip() or None,
            "country": (rec.get("Country") or "").strip() or None,
            "currentChipTypes": (rec.get("Current chip types") or "").strip() or None,
        }

    by_dc: Dict[str, List[Tuple[str, float, float, float]]] = defaultdict(list)
    pue_samples: List[float] = []
    timeline_row_count = 0

    for rec in csv.DictReader(io.StringIO(raw_tl.decode("utf-8-sig"))):
        dc_name = (rec.get("Data center") or "").strip()
        d_str = (rec.get("Date") or "").strip()[:10]
        if not dc_name or len(d_str) != 10:
            continue
        try:
            it_mw = float(rec.get("IT power (MW)") or 0.0)
            tot_mw = float(rec.get("Power (MW)") or 0.0)
            h100e = float(rec.get("H100 equivalents") or 0.0)
        except ValueError:
            continue
        by_dc[dc_name].append((d_str, it_mw, tot_mw, h100e))
        timeline_row_count += 1
        if it_mw > 0 and tot_mw >= it_mw:
            pue_samples.append(tot_mw / it_mw)
        if dc_name not in dc_meta:
            dc_meta[dc_name] = {
                "name": dc_name,
                "owner": "Unattributed",
                "ownerRaw": None,
                "ownerConfidenceRaw": None,
                "country": None,
                "currentChipTypes": None,
            }

    for pts in by_dc.values():
        pts.sort(key=lambda x: x[0])

    def state_as_of(cutoff_iso: str) -> Dict[str, Tuple[float, float, float]]:
        out: Dict[str, Tuple[float, float, float]] = {}
        for dc_name, pts in by_dc.items():
            latest: Optional[Tuple[float, float, float]] = None
            for d_str, it_mw, tot_mw, h100e in pts:
                if d_str <= cutoff_iso:
                    latest = (it_mw, tot_mw, h100e)
                else:
                    break
            if latest is not None:
                out[dc_name] = latest
        return out

    # Quarterly series from 2022-Q1 through 8 quarters beyond current year-quarter
    end_yr = min(today.year + 2, 2030)
    q_grid = _quarter_end_dates(2022, end_yr)
    quarterly_series: List[Dict[str, Any]] = []
    prev_state: Optional[Dict[str, Tuple[float, float, float]]] = None
    prev_it_gw: Optional[float] = None
    prev_tot_gw: Optional[float] = None

    for q_label, q_end in q_grid:
        cur_state = state_as_of(q_end)
        it_gw = sum(v[0] for v in cur_state.values()) / 1000.0
        tot_gw = sum(v[1] for v in cur_state.values()) / 1000.0
        active_sites = sum(1 for v in cur_state.values() if v[1] > 0)

        d_it_gw = (it_gw - prev_it_gw) if prev_it_gw is not None else None
        d_tot_gw = (tot_gw - prev_tot_gw) if prev_tot_gw is not None else None

        top_deltas: List[Dict[str, Any]] = []
        if prev_state is not None:
            deltas: List[Tuple[float, str]] = []
            for dc_name in set(cur_state) | set(prev_state):
                cur_it = cur_state.get(dc_name, (0.0, 0.0, 0.0))[0]
                prv_it = prev_state.get(dc_name, (0.0, 0.0, 0.0))[0]
                diff = cur_it - prv_it
                if abs(diff) >= 1.0:
                    deltas.append((diff, dc_name))
            deltas.sort(key=lambda x: -x[0])
            for diff, dc_name in deltas[:3]:
                if diff > 0:
                    top_deltas.append({"dataCenter": dc_name, "deltaItMw": round(diff, 1)})

        quarterly_series.append({
            "quarter": q_label,
            "quarterEnd": q_end,
            "isFuture": q_end > as_of_iso,
            "operationalItPowerGw": round(it_gw, 4),
            "operationalTotalPowerGw": round(tot_gw, 4),
            "deltaOperationalItPowerGw": round(d_it_gw, 4) if d_it_gw is not None else None,
            "deltaOperationalTotalPowerGw": round(d_tot_gw, 4) if d_tot_gw is not None else None,
            "activeCampuses": active_sites,
            "topNewCampuses": top_deltas,
        })
        prev_state = cur_state
        prev_it_gw = it_gw
        prev_tot_gw = tot_gw

    # Current snapshot & 18-month forward unrisked pipeline
    cur_map = state_as_of(as_of_iso)
    fut_map = state_as_of(pipeline_18m_iso)

    cur_it_gw = sum(v[0] for v in cur_map.values()) / 1000.0
    cur_tot_gw = sum(v[1] for v in cur_map.values()) / 1000.0
    cur_active = sum(1 for v in cur_map.values() if v[1] > 0)

    fut_it_gw = sum(v[0] for v in fut_map.values()) / 1000.0
    fut_tot_gw = sum(v[1] for v in fut_map.values()) / 1000.0
    fut_active = sum(1 for v in fut_map.values() if v[1] > 0)

    # Top-5 Named Owners breakdown (excluding blank/Unattributed from Top-5 ranking)
    owner_agg: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"campusCount": 0, "curItMw": 0.0, "curTotMw": 0.0, "futItMw": 0.0, "futTotMw": 0.0}
    )
    campuses_out: List[Dict[str, Any]] = []
    for dc_name, meta in sorted(dc_meta.items()):
        owner = meta["owner"]
        c_it, c_tot, c_h = cur_map.get(dc_name, (0.0, 0.0, 0.0))
        f_it, f_tot, f_h = fut_map.get(dc_name, (0.0, 0.0, 0.0))
        oa = owner_agg[owner]
        oa["campusCount"] += 1
        oa["curItMw"] += c_it
        oa["curTotMw"] += c_tot
        oa["futItMw"] += f_it
        oa["futTotMw"] += f_tot
        campuses_out.append({
            "name": dc_name,
            "owner": owner,
            "country": meta["country"],
            "operationalItMw": round(c_it, 1),
            "operationalTotalMw": round(c_tot, 1),
            "pipeline18mItMw": round(f_it, 1),
            "pipeline18mAddedItMw": round(max(0.0, f_it - c_it), 1),
            "currentH100e": round(c_h, 0),
        })

    named_owners = [
        (owner, vals) for owner, vals in owner_agg.items() if owner != "Unattributed"
    ]
    named_owners.sort(key=lambda kv: (-kv[1]["curItMw"], -kv[1]["futItMw"], kv[0]))
    top5_names = [kv[0] for kv in named_owners[:5]]

    top_owners: List[Dict[str, Any]] = []
    other_bucket = {"campusCount": 0, "curItMw": 0.0, "curTotMw": 0.0, "futItMw": 0.0, "futTotMw": 0.0}
    for owner, vals in owner_agg.items():
        if owner in top5_names:
            continue
        other_bucket["campusCount"] += vals["campusCount"]
        other_bucket["curItMw"] += vals["curItMw"]
        other_bucket["curTotMw"] += vals["curTotMw"]
        other_bucket["futItMw"] += vals["futItMw"]
        other_bucket["futTotMw"] += vals["futTotMw"]

    def _owner_row(name: str, vals: Dict[str, Any], is_other: bool = False) -> Dict[str, Any]:
        c_it_gw = vals["curItMw"] / 1000.0
        c_tot_gw = vals["curTotMw"] / 1000.0
        f_it_gw = vals["futItMw"] / 1000.0
        add_it_gw = max(0.0, f_it_gw - c_it_gw)
        return {
            "owner": name,
            "isOther": is_other,
            "campusCount": vals["campusCount"],
            "operationalItPowerGw": round(c_it_gw, 3),
            "operationalTotalPowerGw": round(c_tot_gw, 3),
            "operationalItSharePct": round(c_it_gw / cur_it_gw * 100.0, 1) if cur_it_gw > 0 else None,
            "pipeline18mTargetItPowerGw": round(f_it_gw, 3),
            "pipeline18mAddedItPowerGw": round(add_it_gw, 3),
            "pipeline18mSharePct": round(f_it_gw / fut_it_gw * 100.0, 1) if fut_it_gw > 0 else None,
        }

    for owner in top5_names:
        top_owners.append(_owner_row(owner, owner_agg[owner], is_other=False))
    top_owners.append(_owner_row("Other", other_bucket, is_other=True))

    completed_quarters = [q for q in quarterly_series if not q["isFuture"]]
    latest_completed_q = completed_quarters[-1] if completed_quarters else None

    campus_timelines = _compact_campus_timelines(by_dc, min_step_mw=10.0)

    result = {
        "asOfDate": as_of_iso,
        "pipeline18mCutoffDate": pipeline_18m_iso,
        "totalCampusCount": len(dc_meta),
        "timelineRowsCount": timeline_row_count,
        "scopeNote": DC_SCOPE_NOTE,
        "summary": {
            "totalCampusCount": len(dc_meta),
            "operationalCampusCount": cur_active,
            "pipeline18mActiveCampusCount": fut_active,
            "operationalItPowerGw": round(cur_it_gw, 3),
            "operationalTotalPowerGw": round(cur_tot_gw, 3),
            "pipeline18mTargetItPowerGw": round(fut_it_gw, 3),
            "pipeline18mAddedItPowerGw": round(max(0.0, fut_it_gw - cur_it_gw), 3),
            "pipeline18mTargetTotalPowerGw": round(fut_tot_gw, 3),
            "pipeline18mAddedTotalPowerGw": round(max(0.0, fut_tot_gw - cur_tot_gw), 3),
            "medianPue": round(statistics.median(pue_samples), 2) if pue_samples else None,
            "latestCompletedQuarter": latest_completed_q["quarter"] if latest_completed_q else None,
            "latestCompletedQuarterDeltaItGw": (
                latest_completed_q["deltaOperationalItPowerGw"] if latest_completed_q else None
            ),
        },
        "topOwners": top_owners,
        "quarterlySeries": quarterly_series,
        "campuses": sorted(campuses_out, key=lambda c: (-c["operationalItMw"], -c["pipeline18mItMw"])),
        "campusTimelines": campus_timelines,
    }
    return result, raw_tl, raw_dc


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Ingest Epoch AI chip sales & 101 frontier AI data centers.")
    parser.add_argument(
        "--seed-from-git",
        action="store_true",
        help="Seed tracker_data/archive/epoch_dc_snapshots/ from git history without network fetch.",
    )
    args = parser.parse_args(argv)
    if args.seed_from_git:
        res = seed_archive_from_git_history()
        print(json.dumps(res, ensure_ascii=False))
        return 0

    fetched_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    # 1. A2: Epoch AI Chip Sales Timelines
    prev_chips = json.loads(OUTPUT_PATH.read_text(encoding="utf-8")) if OUTPUT_PATH.exists() else {}
    try:
        rows, raw_chips = fetch_and_normalize()
        chip_status = "fresh"
        chip_msg = ""
    except Exception as exc:  # noqa: BLE001
        rows = prev_chips.get("rows") or []
        raw_chips = b""
        chip_status = "failed_using_last_good" if rows else "failed"
        chip_msg = str(exc)

    quarterly_summary, latest_complete_q = _summarize_chip_quarters(rows)
    chip_payload = {
        "fetchedAt": fetched_at,
        "refreshStatus": chip_status,
        "publishable": len(rows) > 0,
        "attribution": ATTRIBUTION,
        "sourceUrl": SOURCE_URL,
        "sourceSha256": _sha256_bytes(raw_chips) if raw_chips else prev_chips.get("sourceSha256"),
        "latestCompleteQuarter": latest_complete_q,
        "quarterlySummary": quarterly_summary,
        "rows": rows,
        "quality": [{"status": "failed", "message": chip_msg}] if chip_msg else [],
        "blocking": False,
    }
    _write_json_atomic(OUTPUT_PATH, chip_payload)

    # 2. A3: Epoch AI 101 Frontier AI Data Centers
    prev_dc = json.loads(DC_OUTPUT_PATH.read_text(encoding="utf-8")) if DC_OUTPUT_PATH.exists() else {}
    try:
        dc_data, raw_tl, raw_dc = fetch_and_build_data_centers()
        dc_status = "fresh"
        dc_msg = ""
        dc_payload: Dict[str, Any] = {
            "fetchedAt": fetched_at,
            "refreshStatus": dc_status,
            "publishable": dc_data["totalCampusCount"] > 0,
            "attribution": DC_ATTRIBUTION,
            "sourceUrls": {
                "timelines": DC_TIMELINES_URL,
                "dataCenters": DC_METADATA_URL,
            },
            "sourceSha256": {
                "timelines": _sha256_bytes(raw_tl),
                "dataCenters": _sha256_bytes(raw_dc),
            },
            **dc_data,
            "quality": [],
            "blocking": False,
        }
    except Exception as exc:  # noqa: BLE001
        dc_msg = str(exc)
        dc_status = "failed_using_last_good" if prev_dc.get("quarterlySeries") else "failed"
        dc_payload = {
            **prev_dc,
            "fetchedAt": fetched_at,
            "refreshStatus": dc_status,
            "publishable": bool(prev_dc.get("quarterlySeries")),
            "scopeNote": prev_dc.get("scopeNote") or DC_SCOPE_NOTE,
            "attribution": DC_ATTRIBUTION,
            "quality": [{"status": "failed", "message": dc_msg}],
            "blocking": False,
        }
    _write_json_atomic(DC_OUTPUT_PATH, dc_payload)
    archive_result: Dict[str, Any] = {"written": False, "reason": "skipped_non_fresh"}
    if dc_status == "fresh" and dc_payload.get("publishable"):
        archive_result = archive_epoch_dc_snapshot(dc_payload)

    chips = sorted({str(r.get("Chip type")) for r in rows})
    failed_sources = list(chip_payload["quality"]) + list(dc_payload.get("quality") or [])
    print(json.dumps({
        "output": str(OUTPUT_PATH),
        "dataCentersOutput": str(DC_OUTPUT_PATH),
        "refreshStatus": chip_status,
        "dataCentersRefreshStatus": dc_status,
        "publishable": bool(chip_payload["publishable"] and dc_payload["publishable"]),
        "rowsTotal": len(rows),
        "chipTypes": len(chips),
        "latestCompleteQuarter": latest_complete_q,
        "dataCentersCount": dc_payload.get("totalCampusCount"),
        "operationalItPowerGw": (dc_payload.get("summary") or {}).get("operationalItPowerGw"),
        "pipeline18mAddedItPowerGw": (dc_payload.get("summary") or {}).get("pipeline18mAddedItPowerGw"),
        "campusTimelinesCount": len(dc_payload.get("campusTimelines") or {}),
        "archiveSnapshot": archive_result,
        "failedSources": failed_sources,
        "blocking": False,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
