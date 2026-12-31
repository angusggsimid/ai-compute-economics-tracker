"""v5 Track A (Direction 1) Capital Cycle, Dual-Horizon & Multi-Vintage Analytics Engine.

Pure deterministic, zero-LLM, zero-NaN/Infinity builders implementing Schema v5 contracts
defined in ``docs/UPGRADE_PLAN_V5.md`` (Part 3.3 & Track A D1–D4):

- D1: ``build_dual_horizon_compass(...)`` (alias ``evaluate_dual_horizon_compass``)
      Read-only Short (0-2Q) vs Long (3-8Q) cycle compass; NEVER mutates four clocks.
- D2a/D2b: ``compute_census_second_derivative(...)``, ``compute_epoch_dc_drift(...)``,
      ``build_grid_starts_momentum(...)``
      US Census ``PROFCONS``/``PRPWRCONS`` MoM/3M3M/2nd-derivative acceleration & deceleration
      streaks + Epoch 101-campus immutable snapshot archive fixed-target-quarter diff.
- D3: ``build_a4_bullwhip_tab(...)`` (alias ``compute_equipment_bullwhip``)
      Consumables/volume (NVDA/MU/SMCI/AMD, excluding AVGO) vs incremental capex equipment
      (WFE + Adv. Pkg/Test ONTO/TER + Power/Thermal GEV/ETN/VRT/POWL) bullwhip split,
      with ``rpoMode="never"`` enforced for WFE/ONTO/TER and dual actionable RPO (GEV + POWL).
- D4a: ``build_depreciation_cliff(...)`` (alias ``compute_big5_depreciation_cliff``)
      Big-5 (MSFT/AMZN/GOOGL/META/ORCL) & Big-4 ex-ORCL deterministic cohort D&A cliff
      across 3Y/4Y/5Y/6Y IT useful lives and CAPEX paths (``guidance_plateau``,
      ``flat_latest``, ``air_pocket_minus25``, ``zero_new_floor``, ``reaccel_plus15``),
      handling None cells explicitly and attaching ASC 250-10-45-17 prospective caveats.
- D4b: ``build_vintage_cannibalization(...)`` (alias ``build_vintage_cannibalization_matrix``)
      4-vintage (B300/B200/H200/H100) cross-generation inference economics, app breakeven rent,
      cloud payback @ 70% util, null-safe ``unviableAtAppBreakeven`` when BE rent <= opex.
"""

from __future__ import annotations

import gzip
import json
import math
import statistics
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from engine.canonical_metrics import (
    CLUSTER_PAYBACK_SPEC,
    _compute_hourly_profitability,
    _resolve_bare_pricing_slug,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EPOCH_ARCHIVE_DIR = ROOT / "tracker_data" / "archive" / "epoch_dc_snapshots"

# ── Shared Constants ──────────────────────────────────────────────────────────

BIG5_TICKERS: Tuple[str, ...] = ("MSFT", "AMZN", "GOOGL", "META", "ORCL")
BIG4_TICKERS: Tuple[str, ...] = ("MSFT", "AMZN", "GOOGL", "META")

COMPANY_DISPLAY: Dict[str, str] = {
    "MSFT": "Microsoft",
    "AMZN": "Amazon",
    "GOOGL": "Alphabet",
    "META": "Meta",
    "ORCL": "Oracle",
}

DEFAULT_GAAP_SERVER_LIFE_Y: Dict[str, float] = {
    "MSFT": 6.0,
    "AMZN": 5.0,
    "META": 5.5,
    "GOOGL": 6.0,
    "ORCL": 5.0,
}

VOLUME_GROUP_TICKERS: Tuple[str, ...] = ("NVDA", "MU", "SMCI", "AMD")
EQUIPMENT_BUCKETS: Dict[str, Tuple[str, ...]] = {
    "wfe": ("AMAT", "LRCX", "KLAC"),
    "adv_pkg_test": ("ONTO", "TER"),
    "power_thermal": ("GEV", "ETN", "VRT", "POWL"),
}
RPO_NEVER_TICKERS = frozenset({"AMAT", "LRCX", "KLAC", "ONTO", "TER"})
RPO_ACTIONABLE_TICKERS: Tuple[str, ...] = ("GEV", "POWL")

VINTAGE_ORDER: Tuple[Tuple[str, str, str], ...] = (
    ("B300", "b300", "HGX B300"),
    ("B200", "b200", "HGX B200"),
    ("H200", "h200", "HGX H200"),
    ("H100", "h100", "HGX H100"),
)

HOURS_PER_MONTH = 730.0


def _finite(val: Any) -> Optional[float]:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    f = float(val)
    return f if math.isfinite(f) else None


def _r(val: Optional[float], digits: int = 2) -> Optional[float]:
    f = _finite(val)
    return round(f, digits) if f is not None else None


def _safe_median(values: Iterable[Any], *, min_count: int = 1, digits: int = 1) -> Optional[float]:
    clean = [f for v in values if (f := _finite(v)) is not None]
    if len(clean) < min_count:
        return None
    return round(float(statistics.median(clean)), digits)


def _parse_day(val: Any) -> Optional[date]:
    if not val:
        return None
    s = str(val).strip()[:10]
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def _quarter_sort_key(q: str) -> Tuple[int, int]:
    """Parse ``26Q3`` or ``2026-Q3`` into ``(2026, 3)``."""
    s = str(q or "").strip().upper()
    if "-Q" in s:
        yr_s, qn_s = s.split("-Q", 1)
        return int(yr_s), int(qn_s)
    if "Q" in s:
        yr_s, qn_s = s.split("Q", 1)
        yr = int(yr_s)
        if yr < 100:
            yr += 2000
        return yr, int(qn_s)
    raise ValueError(f"Invalid quarter label: {q!r}")


def _next_quarter_short(q: str, steps: int = 1) -> str:
    yr, qn = _quarter_sort_key(q)
    idx = yr * 4 + (qn - 1) + steps
    nyr, nq = divmod(idx, 4)
    return f"{nyr % 100:02d}Q{nq + 1}"


def _quarter_sequence_short(start_q: str, end_q: str) -> List[str]:
    sy, sq = _quarter_sort_key(start_q)
    ey, eq = _quarter_sort_key(end_q)
    start_idx = sy * 4 + (sq - 1)
    end_idx = ey * 4 + (eq - 1)
    out: List[str] = []
    for idx in range(start_idx, end_idx + 1):
        yr, q0 = divmod(idx, 4)
        out.append(f"{yr % 100:02d}Q{q0 + 1}")
    return out


# ── D2a · US Census Construction Second Derivative ────────────────────────────


def compute_census_second_derivative(
    rows: Sequence[Any],
    *,
    series_id: str,
    label_zh: str = "",
    label_en: str = "",
) -> Dict[str, Any]:
    """Compute MoM%, YoY%, 3M/3M%, 2nd-derivative acceleration (pp), and decel streak.

    Accepts either raw FRED ``[[YYYY-MM-DD, value_usd_m], ...]`` rows (from
    ``credit_financing.json["datasets"]``) or pre-scaled dicts containing ``fullDate``
    and ``valueUsdB``.
    """
    parsed: List[Tuple[str, float]] = []
    for item in rows or []:
        if isinstance(item, (list, tuple)) and len(item) >= 2:
            d_str = str(item[0])[:7]
            val_m = _finite(item[1])
            if len(d_str) == 7 and val_m is not None and val_m > 0:
                parsed.append((d_str, val_m / 1000.0))
        elif isinstance(item, dict):
            d_str = str(item.get("fullDate") or item.get("date") or item.get("month") or "")[:7]
            val_b = _finite(item.get("valueUsdB") if "valueUsdB" in item else item.get("usdB"))
            if len(d_str) == 7 and val_b is not None and val_b > 0:
                parsed.append((d_str, val_b))

    # Deduplicate by month keeping latest ordering
    dedup: Dict[str, float] = {}
    for m, v in parsed:
        dedup[m] = v
    ordered = sorted(dedup.items(), key=lambda kv: kv[0])

    if not ordered:
        return {
            "seriesId": series_id,
            "labelZh": label_zh,
            "labelEn": label_en,
            "latestMonth": None,
            "latestUsdB": None,
            "momPct": None,
            "yoyPct": None,
            "seq3m3mPct": None,
            "accel3m3mPp": None,
            "peakAccel3m3mPp": None,
            "peakAccelMonth": None,
            "decelStreakMonths": 0,
            "series": [],
        }

    months = [m for m, _ in ordered]
    vals = [v for _, v in ordered]
    n = len(vals)

    mom_raw: List[Optional[float]] = [None] * n
    yoy_raw: List[Optional[float]] = [None] * n
    seq3_raw: List[Optional[float]] = [None] * n
    accel_raw: List[Optional[float]] = [None] * n

    for i in range(n):
        if i >= 1 and vals[i - 1] > 0:
            mom_raw[i] = (vals[i] / vals[i - 1] - 1.0) * 100.0
        if i >= 12 and vals[i - 12] > 0:
            yoy_raw[i] = (vals[i] / vals[i - 12] - 1.0) * 100.0
        if i >= 5:
            prev3 = sum(vals[i - 5 : i - 2])
            cur3 = sum(vals[i - 2 : i + 1])
            if prev3 > 0:
                seq3_raw[i] = (cur3 / prev3 - 1.0) * 100.0
        if i >= 8 and seq3_raw[i] is not None and seq3_raw[i - 3] is not None:
            accel_raw[i] = seq3_raw[i] - seq3_raw[i - 3]

    # Count consecutive months where MoM_k < MoM_{k-1}
    decel_streak = 0
    for i in range(n - 1, 0, -1):
        cur_m = mom_raw[i]
        prv_m = mom_raw[i - 1]
        if cur_m is not None and prv_m is not None and cur_m < prv_m:
            decel_streak += 1
        else:
            break

    # Peak 2nd-derivative acceleration over trailing 24 months
    trail_start = max(0, n - 24)
    peak_val: Optional[float] = None
    peak_month: Optional[str] = None
    for i in range(trail_start, n):
        a = accel_raw[i]
        if a is not None and (peak_val is None or a > peak_val):
            peak_val = a
            peak_month = months[i]

    series_out: List[Dict[str, Any]] = []
    for i in range(max(0, n - 36), n):
        series_out.append({
            "month": months[i],
            "usdB": round(vals[i], 2),
            "momPct": _r(mom_raw[i], 2),
            "yoyPct": _r(yoy_raw[i], 1),
            "seq3m3mPct": _r(seq3_raw[i], 2),
            "accel3m3mPp": _r(accel_raw[i], 2),
        })

    return {
        "seriesId": series_id,
        "labelZh": label_zh,
        "labelEn": label_en,
        "latestMonth": months[-1],
        "latestUsdB": round(vals[-1], 2),
        "momPct": _r(mom_raw[-1], 2),
        "yoyPct": _r(yoy_raw[-1], 1),
        "seq3m3mPct": _r(seq3_raw[-1], 2),
        "accel3m3mPp": _r(accel_raw[-1], 2),
        "peakAccel3m3mPp": _r(peak_val, 2),
        "peakAccelMonth": peak_month,
        "decelStreakMonths": decel_streak,
        "series": series_out,
    }


# ── D2b · Epoch Immutable Snapshot Archive Fixed-Target-Quarter Diff ──────────


def _load_epoch_snapshot_file(path: Path) -> Optional[Dict[str, Any]]:
    if not path.is_file():
        return None
    try:
        if path.suffix == ".gz":
            raw = gzip.decompress(path.read_bytes()).decode("utf-8")
        else:
            raw = path.read_text(encoding="utf-8")
        return json.loads(raw)
    except Exception:
        return None


def _load_epoch_archive_snapshots(archive_dir: Path) -> List[Dict[str, Any]]:
    if not archive_dir.is_dir():
        return []
    snaps: List[Dict[str, Any]] = []
    index_path = archive_dir / "index.json"
    if index_path.is_file():
        try:
            idx = json.loads(index_path.read_text(encoding="utf-8"))
            for entry in idx.get("snapshots") or []:
                fname = entry.get("file")
                if not fname:
                    continue
                doc = _load_epoch_snapshot_file(archive_dir / fname)
                if doc:
                    doc.setdefault("snapshotDate", entry.get("snapshotDate") or doc.get("asOfDate"))
                    snaps.append(doc)
        except Exception:
            snaps = []
    if not snaps:
        for p in sorted(archive_dir.glob("*.json*")):
            if p.name == "index.json":
                continue
            doc = _load_epoch_snapshot_file(p)
            if doc:
                stem = p.name.split(".", 1)[0]
                doc.setdefault("snapshotDate", doc.get("asOfDate") or stem)
                snaps.append(doc)
    snaps.sort(key=lambda s: str(s.get("snapshotDate") or s.get("asOfDate") or ""))
    return snaps


def _first_date_reaching_mw(timeline: Sequence[Sequence[Any]], threshold_mw: float) -> Optional[date]:
    for pt in timeline or []:
        if len(pt) >= 2:
            mw = _finite(pt[1])
            if mw is not None and mw >= threshold_mw:
                return _parse_day(pt[0])
    return None


def _it_mw_at_cutoff(timeline: Sequence[Sequence[Any]], cutoff_iso: str) -> float:
    latest = 0.0
    for pt in timeline or []:
        if len(pt) >= 2 and str(pt[0]) <= cutoff_iso:
            mw = _finite(pt[1])
            if mw is not None:
                latest = mw
        elif len(pt) >= 1 and str(pt[0]) > cutoff_iso:
            break
    return latest


def compute_epoch_dc_drift(
    epoch_current: Optional[Dict[str, Any]],
    *,
    archive_dir: Optional[Path] = DEFAULT_EPOCH_ARCHIVE_DIR,
    snapshots: Optional[Sequence[Dict[str, Any]]] = None,
    target_window_days: int = 90,
) -> Dict[str, Any]:
    """Compute fixed-target-quarter GW drift & campus slippage events from immutable snapshots.

    Immune to rolling-18M calendar drift: compares identical fixed calendar quarters
    (e.g. ``2026-Q4``, ``2027-Q2``, ``2027-Q4``, ``2028-Q2``) across baseline vs current
    snapshots and skips campus diffs when ``sourceSha256`` is identical.
    """
    cur = epoch_current or {}
    cur_date_str = str(cur.get("snapshotDate") or cur.get("asOfDate") or "")[:10]
    cur_d = _parse_day(cur_date_str)

    if snapshots is not None:
        loaded = sorted(
            [dict(s) for s in snapshots if isinstance(s, dict)],
            key=lambda s: str(s.get("snapshotDate") or s.get("asOfDate") or ""),
        )
    elif archive_dir is not None:
        loaded = _load_epoch_archive_snapshots(Path(archive_dir))
    else:
        loaded = []

    # Candidate baselines strictly older than current (or earliest if comparing archive internally)
    candidates: List[Tuple[date, str, Dict[str, Any]]] = []
    for snap in loaded:
        sd_str = str(snap.get("snapshotDate") or snap.get("asOfDate") or "")[:10]
        sd = _parse_day(sd_str)
        if sd is None:
            continue
        if cur_d is None or sd < cur_d:
            candidates.append((sd, sd_str, snap))

    if not cur.get("quarterlySeries") or not candidates:
        return {
            "asOfDate": cur_date_str or None,
            "baselineSnapshotDate": None,
            "windowDays": 0,
            "isWarmup": True,
            "warmupNote": "快照归档冷启动积累中（需至少 2 份不同日期快照，满 90 天后启用标准 90D 漂移窗口）",
            "warmupNoteEn": "Archive warming up (requires >=2 snapshots; standard 90D window activates at 90 days).",
            "snapshotCount": len(loaded),
            "fixedQuarterGrid": [],
            "netFixedQuarterDeltaGw": None,
            "maxNegativeQuarterDeltaGw": None,
            "campusEvents": [],
        }

    if cur_d is None:
        cur_d = candidates[-1][0]
        cur_date_str = candidates[-1][1]

    # Pick baseline closest to target_window_days ago (oldest available during <90d warmup)
    target_d = date.fromordinal(cur_d.toordinal() - target_window_days)
    earliest_d = candidates[0][0]
    if earliest_d >= target_d:
        base_d, base_date_str, base_snap = candidates[0]
    else:
        base_d, base_date_str, base_snap = min(
            candidates,
            key=lambda item: (abs((item[0] - target_d).days), item[0]),
        )

    window_days = max(0, (cur_d - base_d).days)
    is_warmup = window_days < target_window_days
    warmup_note = (
        f"快照归档始于 {base_date_str}（已积累 {window_days} 天，满 {target_window_days} 天后启用标准 {target_window_days}D 漂移窗口）"
        if is_warmup
        else f"标准 {window_days}D 固定季度排期漂移窗口（基线 {base_date_str} → {cur_date_str}）"
    )
    warmup_note_en = (
        f"Archive started {base_date_str} ({window_days}d span; standard {target_window_days}D drift window activates at {target_window_days} days)."
        if is_warmup
        else f"Standard {window_days}D fixed-quarter drift window ({base_date_str} to {cur_date_str})."
    )

    base_q_map = {
        str(q["quarter"]): _finite(q.get("operationalItPowerGw"))
        for q in (base_snap.get("quarterlySeries") or [])
        if q.get("quarter") and _finite(q.get("operationalItPowerGw")) is not None
    }
    cur_q_map = {
        str(q["quarter"]): _finite(q.get("operationalItPowerGw"))
        for q in (cur.get("quarterlySeries") or [])
        if q.get("quarter") and _finite(q.get("operationalItPowerGw")) is not None
    }

    common_qs = sorted(set(base_q_map) & set(cur_q_map), key=_quarter_sort_key)
    cur_yr, cur_q_num = cur_d.year, (cur_d.month - 1) // 3 + 1
    cur_q_key = (cur_yr, cur_q_num)

    # Select 4 semi-annual (Q2/Q4) fixed anchors at or after current quarter
    semi_anchors = [
        q for q in common_qs
        if _quarter_sort_key(q) >= cur_q_key and _quarter_sort_key(q)[1] in (2, 4)
    ][:4]
    if len(semi_anchors) < 4:
        semi_anchors = [q for q in common_qs if _quarter_sort_key(q) >= cur_q_key][:4]

    fixed_grid: List[Dict[str, Any]] = []
    for q in semi_anchors:
        b_gw = base_q_map[q]
        c_gw = cur_q_map[q]
        assert b_gw is not None and c_gw is not None
        fixed_grid.append({
            "quarter": q,
            "baseItGw": round(b_gw, 3),
            "curItGw": round(c_gw, 3),
            "deltaItGw": round(c_gw - b_gw, 3),
        })

    deltas = [row["deltaItGw"] for row in fixed_grid]
    net_delta = round(deltas[-1], 3) if deltas else None
    max_neg_delta = round(min(deltas), 3) if deltas else None

    # Check whether underlying sourceSha256 actually changed (rolling calendar immunity)
    base_sha = base_snap.get("sourceSha256") or {}
    cur_sha = cur.get("sourceSha256") or {}
    same_source_sha = (
        bool(base_sha.get("timelines"))
        and base_sha.get("timelines") == cur_sha.get("timelines")
        and base_sha.get("dataCenters") == cur_sha.get("dataCenters")
    )

    campus_events: List[Dict[str, Any]] = []
    if not same_source_sha:
        base_campuses = {str(c.get("name")): c for c in (base_snap.get("campuses") or []) if c.get("name")}
        cur_campuses = {str(c.get("name")): c for c in (cur.get("campuses") or []) if c.get("name")}
        base_tl = base_snap.get("campusTimelines") or {}
        cur_tl = cur.get("campusTimelines") or {}
        has_both_tl = bool(base_tl) and bool(cur_tl)
        horizon_end = f"{semi_anchors[-1][:4]}-{'06-30' if semi_anchors[-1].endswith('Q2') else '12-31'}" if semi_anchors else None

        for name in sorted(set(base_campuses) & set(cur_campuses)):
            bc = base_campuses[name]
            cc = cur_campuses[name]
            owner = cc.get("owner") or bc.get("owner") or "Unattributed"
            base_op = _finite(bc.get("operationalItMw")) or 0.0
            cur_op = _finite(cc.get("operationalItMw")) or 0.0
            delta_op = round(cur_op - base_op, 1)

            slippage_days: Optional[int] = None
            if has_both_tl and name in base_tl and name in cur_tl and horizon_end:
                b_pts = base_tl[name]
                c_pts = cur_tl[name]
                b_target = _it_mw_at_cutoff(b_pts, horizon_end)
                c_target = _it_mw_at_cutoff(c_pts, horizon_end)
                delta_target = round(c_target - b_target, 1)
                b_max = max((_finite(pt[1]) or 0.0 for pt in b_pts), default=0.0)
                c_max = max((_finite(pt[1]) or 0.0 for pt in c_pts), default=0.0)
                p_star = min(b_max, c_max)
                if p_star >= 50.0:
                    d_base = _first_date_reaching_mw(b_pts, p_star)
                    d_cur = _first_date_reaching_mw(c_pts, p_star)
                    if d_base and d_cur:
                        slippage_days = (d_cur - d_base).days
            else:
                b_p18 = _finite(bc.get("pipeline18mItMw")) or 0.0
                c_p18 = _finite(cc.get("pipeline18mItMw")) or 0.0
                delta_target = round(c_p18 - b_p18, 1)

            kind: Optional[str] = None
            if (slippage_days is not None and slippage_days >= 30) or delta_target <= -100.0:
                kind = "SLIPPED"
            elif (
                (slippage_days is not None and slippage_days <= -30)
                or delta_target >= 100.0
                or delta_op >= 100.0
            ):
                kind = "ACCELERATED_OR_EXPANDED"

            if kind is not None:
                campus_events.append({
                    "name": name,
                    "owner": owner,
                    "kind": kind,
                    "deltaTargetItMw": delta_target,
                    "deltaOpItMw": delta_op,
                    "slippageDays": slippage_days,
                })

        campus_events.sort(
            key=lambda e: (-abs(e["deltaTargetItMw"]), -abs(e["deltaOpItMw"]), e["name"])
        )
        campus_events = campus_events[:15]

    return {
        "asOfDate": cur_date_str,
        "baselineSnapshotDate": base_date_str,
        "windowDays": window_days,
        "isWarmup": is_warmup,
        "warmupNote": warmup_note,
        "warmupNoteEn": warmup_note_en,
        "snapshotCount": len(loaded),
        "fixedQuarterGrid": fixed_grid,
        "netFixedQuarterDeltaGw": net_delta,
        "maxNegativeQuarterDeltaGw": max_neg_delta,
        "campusEvents": campus_events,
    }


def build_grid_starts_momentum(
    credit_payload: Optional[Dict[str, Any]],
    epoch_current: Optional[Dict[str, Any]] = None,
    *,
    archive_dir: Optional[Path] = DEFAULT_EPOCH_ARCHIVE_DIR,
    snapshots: Optional[Sequence[Dict[str, Any]]] = None,
    target_window_days: int = 90,
) -> Dict[str, Any]:
    """Build ``line_a.gridStartsMomentum`` combining D2a (Census) and D2b (Epoch Drift)."""
    datasets = (credit_payload or {}).get("datasets") or {}
    office = compute_census_second_derivative(
        datasets.get("PROFCONS") or [],
        series_id="PROFCONS",
        label_zh="美私人办公/含IDC土建 (SAAR)",
        label_en="US Private Office / IDC Construction (SAAR)",
    )
    power = compute_census_second_derivative(
        datasets.get("PRPWRCONS") or [],
        series_id="PRPWRCONS",
        label_zh="美私人电力土建 (SAAR)",
        label_en="US Private Power Construction (SAAR)",
    )
    as_of_months = [m for m in (office.get("latestMonth"), power.get("latestMonth")) if m]
    epoch_drift = compute_epoch_dc_drift(
        epoch_current,
        archive_dir=archive_dir,
        snapshots=snapshots,
        target_window_days=target_window_days,
    )
    return {
        "epochDrift": epoch_drift,
        "censusMomentum": {
            "asOfMonth": max(as_of_months) if as_of_months else None,
            "office": office,
            "power": power,
        },
    }


# ── D2c · Line A3 Automated Grid Permitting & Power Scarcity (EIA-860M/861M) ──


def build_a3_grid_permitting(
    eia_raw: Optional[Dict[str, Any]],
    *,
    epoch_drift_net_delta_gw: Optional[float] = None,
) -> Dict[str, Any]:
    """Build ``line_a.a3GridPermitting`` from automated EIA-860M + EIA-861M snapshots.

    Strictly scoped to A3: permitting/construction funnel, 12M matched-unit slippage,
    firm gas/battery/nuclear bottleneck, Top-5 AI DC state load & electricity inflation,
    and rule-driven buy-side directional takeaways (no academic falsification clauses).
    """
    if not isinstance(eia_raw, dict) or not (eia_raw.get("eia860m") or {}).get("scopes"):
        return {
            "available": False,
            "asOfMonth860m": None,
            "asOfMonth861m": None,
            "regime": None,
            "scopes": {},
            "stateTable": [],
            "baTable": [],
            "takeaways": [],
        }

    e860 = eia_raw.get("eia860m") or {}
    e861 = eia_raw.get("eia861m") or {}
    raw_scopes = e860.get("scopes") or {}
    top5_860 = raw_scopes.get("top5") or {}
    us_860 = raw_scopes.get("us") or {}
    ba_860 = raw_scopes.get("ba") or {}
    top5_861 = e861.get("top5") or {}
    us_861 = e861.get("us") or {}
    by_state_860 = e860.get("byState") or {}
    by_state_861 = e861.get("byState") or {}
    by_ba_860 = e860.get("byBa") or {}

    win_m = int(eia_raw.get("slippageWindowMonths") or 12)
    top5_slip = top5_860.get("slippage") or {}
    us_slip = us_860.get("slippage") or {}

    top5_delay = _finite(top5_slip.get("delayedPct"))
    us_gas_pre = _finite(us_860.get("gasPreConstPct"))
    us_gas_con = _finite(us_860.get("gasInConstPct"))
    top5_com_px = _finite(top5_861.get("comPriceYoyPct"))

    # Rule-driven 3-tier permitting regime
    if (
        ((top5_delay is not None and top5_delay >= 40.0) or (us_gas_pre is not None and us_gas_pre >= 65.0))
        and (top5_com_px is not None and top5_com_px >= 5.0)
    ):
        regime = {
            "code": "tight",
            "tone": "warn",
            "labelZh": "审批偏紧 · 供给滞后",
            "labelEn": "Tight Permitting · Supply Lagging",
        }
    elif (
        (top5_delay is not None and top5_delay < 25.0)
        and (us_gas_con is not None and us_gas_con >= 35.0)
        and (top5_com_px is not None and top5_com_px < 3.0)
    ):
        regime = {
            "code": "easing",
            "tone": "confirmed",
            "labelZh": "审批疏通 · 供给提速",
            "labelEn": "Permitting Easing · Supply Accelerating",
        }
    else:
        regime = {
            "code": "mixed",
            "tone": "watch",
            "labelZh": "区域分化 · 结构偏紧",
            "labelEn": "Regional Divergence · Structural Tightness",
        }

    # Build enriched scope payloads for scope toggle: top5 (default) | us | ba
    scopes_out: Dict[str, Any] = {}
    for sk, s860, s861 in (("top5", top5_860, top5_861), ("us", us_860, us_861), ("ba", ba_860, None)):
        scopes_out[sk] = {
            "plannedTotalGw": _finite(s860.get("plannedTotalGw")),
            "preConstGw": _finite(s860.get("preConstGw")),
            "approvedGw": _finite(s860.get("approvedGw")),
            "inConstGw": _finite(s860.get("inConstGw")),
            "preConstPct": _finite(s860.get("preConstPct")),
            "approvedPct": _finite(s860.get("approvedPct")),
            "inConstPct": _finite(s860.get("inConstPct")),
            "firmTotalGw": _finite(s860.get("firmTotalGw")),
            "firmSharePct": _finite(s860.get("firmSharePct")),
            "gasTotalGw": _finite(s860.get("gasTotalGw")),
            "gasPreConstPct": _finite(s860.get("gasPreConstPct")),
            "gasInConstPct": _finite(s860.get("gasInConstPct")),
            "gas2yGrowthPct": _finite(s860.get("gas2yGrowthPct")),
            "gas2yPriorGw": _finite(s860.get("gas2yPriorGw")),
            "slippage": s860.get("slippage") or {},
            "fuelFunnel": s860.get("fuelFunnel") or [],
            "loadPrice": s861 or {},
        }

    # Top-5 AI DC states table ordered by grid pressure (OH, VA, GA, TX, AZ)
    state_order = ["OH", "VA", "GA", "TX", "AZ"]
    state_table: List[Dict[str, Any]] = []
    for st in state_order:
        s860 = by_state_860.get(st) or {}
        s861 = by_state_861.get(st) or {}
        if not s860:
            continue
        slip = s860.get("slippage") or {}
        state_table.append(
            {
                "state": st,
                "nameZh": s860.get("nameZh") or st,
                "nameEn": s860.get("nameEn") or st,
                "grid": s860.get("grid") or "",
                "plannedTotalGw": _finite(s860.get("plannedTotalGw")),
                "firmTotalGw": _finite(s860.get("firmTotalGw")),
                "firmSharePct": _finite(s860.get("firmSharePct")),
                "preConstPct": _finite(s860.get("preConstPct")),
                "delayedPct": _finite(slip.get("delayedPct")),
                "netSlipMonths": _finite(slip.get("netSlipMonths")),
                "comLoadYoyPct": _finite(s861.get("comLoadYoyPct")),
                "comPriceYoyPct": _finite(s861.get("comPriceYoyPct")),
                "indPriceYoyPct": _finite(s861.get("indPriceYoyPct")),
            }
        )

    # Core Balancing Authority (grid operator) table
    ba_order = ["ERCO", "SOCO", "PJM", "MISO"]
    ba_table: List[Dict[str, Any]] = []
    for ba in ba_order:
        b = by_ba_860.get(ba) or {}
        if not b:
            continue
        slip = b.get("slippage") or {}
        ba_table.append(
            {
                "ba": ba,
                "label": b.get("label") or ba,
                "regionZh": b.get("regionZh") or ba,
                "regionEn": b.get("regionEn") or ba,
                "plannedTotalGw": _finite(b.get("plannedTotalGw")),
                "firmTotalGw": _finite(b.get("firmTotalGw")),
                "gasTotalGw": _finite(b.get("gasTotalGw")),
                "preConstPct": _finite(b.get("preConstPct")),
                "delayedPct": _finite(slip.get("delayedPct")),
                "netSlipMonths": _finite(slip.get("netSlipMonths")),
                "newlyCanceledGw": _finite(slip.get("newlyCanceledGw")),
                "lStillStuckPct": _finite(slip.get("lStillStuckPct")),
            }
        )

    # Dynamic plain-Chinese & English buy-side directional takeaways (100% regime- & data-driven, zero falsification clauses)
    def _f(v: Any, d: int = 1, sfx: str = "") -> str:
        n = _finite(v)
        return f"{n:.{d}f}{sfx}" if n is not None else "—"

    def _fs(v: Any, d: int = 1, sfx: str = "") -> str:
        n = _finite(v)
        return f"{'+' if n >= 0 else ''}{n:.{d}f}{sfx}" if n is not None else "—"

    # Dynamically pick top-2 commercial power inflation states & highest pre-construction backlog state
    px_ranked = sorted(
        [s for s in state_table if s.get("comPriceYoyPct") is not None],
        key=lambda x: x["comPriceYoyPct"],
        reverse=True,
    )
    top_px_pair = px_ranked[:2]
    top_pre = max(
        (s for s in state_table if s.get("preConstPct") is not None),
        key=lambda x: x["preConstPct"],
        default=None,
    )

    if len(top_px_pair) == 2:
        s1, s2 = top_px_pair
        px_pair_zh = (
            f"{s1['nameZh']}与{s2['nameZh']}规划稳定基荷仅 {_f(s1.get('firmTotalGw'), 2, ' GW')} / {_f(s2.get('firmTotalGw'), 2, ' GW')}，"
            f"商业电价 12 个月同比已达 {_fs(s1.get('comPriceYoyPct'), 1, '%')} / {_fs(s2.get('comPriceYoyPct'), 1, '%')}"
        )
        px_pair_en = (
            f"{s1['state']} ({_f(s1.get('firmTotalGw'), 2, ' GW')} firm) and {s2['state']} ({_f(s2.get('firmTotalGw'), 2, ' GW')} firm) "
            f"logged {_fs(s1.get('comPriceYoyPct'), 1, '%')} / {_fs(s2.get('comPriceYoyPct'), 1, '%')} YoY commercial power price changes"
        )
    elif len(top_px_pair) == 1:
        s1 = top_px_pair[0]
        px_pair_zh = (
            f"{s1['nameZh']}规划稳定基荷 {_f(s1.get('firmTotalGw'), 2, ' GW')}，"
            f"商业电价 12 个月同比 {_fs(s1.get('comPriceYoyPct'), 1, '%')}"
        )
        px_pair_en = (
            f"{s1['state']} ({_f(s1.get('firmTotalGw'), 2, ' GW')} firm) logged {_fs(s1.get('comPriceYoyPct'), 1, '%')} YoY commercial power change"
        )
    else:
        px_pair_zh = f"核心五州商业电价 12 个月同比 {_fs(top5_com_px, 1, '%')}"
        px_pair_en = f"Top-5 AI states logged {_fs(top5_com_px, 1, '%')} YoY commercial power inflation"

    pre_clause_zh = (
        f"，叠加{top_pre['nameZh']}未开工占比高达 {_f(top_pre.get('preConstPct'), 1, '%')}"
        if top_pre is not None
        else ""
    )
    pre_clause_en = (
        f", alongside {_f(top_pre.get('preConstPct'), 1, '%')} pre-construction backlog in {top_pre['state']}"
        if top_pre is not None
        else ""
    )

    drift_val = _finite(epoch_drift_net_delta_gw)
    if drift_val is not None and drift_val < -0.05:
        drift_ref_zh = f"，直接呼应本卡前两页远期并网排期净下修 {_fs(drift_val, 3, ' GW')}"
        drift_ref_en = f", directly echoing the {_fs(drift_val, 3, ' GW')} forward grid schedule revision in Tab 2"
    elif drift_val is not None and drift_val > 0.05:
        drift_ref_zh = f"，需对照本卡前两页远期排期上修 {_fs(drift_val, 3, ' GW')} 的兑现节奏"
        drift_ref_en = f", a constraint to weigh against Tab 2's {_fs(drift_val, 3, ' GW')} upward schedule revision"
    else:
        drift_ref_zh = ""
        drift_ref_en = ""

    # Branch 1 & 2 strictly aligned with regime (tight / mixed / easing) so badge and body never contradict
    if regime["code"] == "easing":
        rent_bias_zh, rent_bias_en, rent_tone = "存量溢价趋缓", "Easing Existing Scarcity", "watch"
        rent_body_zh = (
            f"核心五州近 {win_m} 个月项目延期率降至 {_f(top5_delay, 1, '%')}（净变化 {_fs(top5_slip.get('netSlipMonths'), 1, ' 个月')}），"
            f"全美规划气电在建占比升至 {_f(us_gas_con, 1, '%')}，新增供电落地提速，已通电算力云的稀缺租金溢价将边际收窄。"
        )
        rent_body_en = (
            f"Top-5 AI DC state project slippage eased to {_f(top5_delay, 1, '%')} over the past {win_m}M "
            f"(net {_fs(top5_slip.get('netSlipMonths'), 1, 'm')}) while U.S. gas in-construction share rose to {_f(us_gas_con, 1, '%')}—"
            f"accelerating new power delivery and moderating scarcity rents for incumbent GPU clouds."
        )
        capex_bias_zh, capex_bias_en, capex_tone = "兑现提速", "Faster Deployment", "confirmed"
        capex_body_zh = (
            f"核心五州商业电价同比回落至 {_fs(top5_com_px, 1, '%')}（{px_pair_zh}），"
            f"审批与并网瓶颈缓解，后续机柜上架与资本开支兑现的物理阻力明显减轻{drift_ref_zh}。"
        )
        capex_body_en = (
            f"Commercial power inflation across Top-5 AI states cooled to {_fs(top5_com_px, 1, '%')} ({px_pair_en}), "
            f"easing physical bottlenecks for forward rack energization and capex conversion{drift_ref_en}."
        )
    elif regime["code"] == "tight":
        rent_bias_zh, rent_bias_en, rent_tone = "存量偏多", "Bullish Powered Capacity", "confirmed"
        rent_body_zh = (
            f"核心五州近 {win_m} 个月有 {_f(top5_delay, 1, '%')} 规划装机延期（净推迟 {_fs(top5_slip.get('netSlipMonths'), 1, ' 个月')}），"
            f"全美规划气电仍有 {_f(us_gas_pre, 1, '%')} 未开工，新增供电落地慢于园区计划，延长已通电算力云的稀缺窗口，短期支撑租金与有卡率。"
        )
        rent_body_en = (
            f"{_f(top5_delay, 1, '%')} of planned capacity across the Top-5 AI DC states slipped over the past {win_m}M "
            f"(net {_fs(top5_slip.get('netSlipMonths'), 1, 'm')}), with {_f(us_gas_pre, 1, '%')} of U.S. planned gas still pre-construction—"
            f"extending scarcity support for already-powered GPU clouds."
        )
        capex_bias_zh, capex_bias_en, capex_tone = "远期偏慢", "Slower Forward Ramp", "warn"
        capex_body_zh = (
            f"{px_pair_zh}{pre_clause_zh}，"
            f"远期机柜上架与并网兑现面临顺延风险{drift_ref_zh}。"
        )
        capex_body_en = (
            f"{px_pair_en}{pre_clause_en}, "
            f"pointing to slower forward rack energization and grid delivery{drift_ref_en}."
        )
    else:
        rent_bias_zh, rent_bias_en, rent_tone = "结构偏多", "Selective Scarcity Support", "watch"
        rent_body_zh = (
            f"核心五州近 {win_m} 个月项目延期率 {_f(top5_delay, 1, '%')}（净推迟 {_fs(top5_slip.get('netSlipMonths'), 1, ' 个月')}），"
            f"全美规划气电未开工占比 {_f(us_gas_pre, 1, '%')}，供电约束呈区域分化，核心热点区已通电算力仍享结构性租金支撑。"
        )
        rent_body_en = (
            f"Top-5 AI state slippage stands at {_f(top5_delay, 1, '%')} over {win_m}M (net {_fs(top5_slip.get('netSlipMonths'), 1, 'm')}) "
            f"with {_f(us_gas_pre, 1, '%')} of U.S. planned gas pre-construction, leaving selective scarcity support in constrained hubs."
        )
        capex_bias_zh, capex_bias_en, capex_tone = "区域分化", "Uneven Deployment Pace", "watch"
        capex_body_zh = (
            f"{px_pair_zh}{pre_clause_zh}，"
            f"老牌紧缺区上架受限而新建大电网州相对宽裕，资本开支落地节奏将按区域明显分化{drift_ref_zh}。"
        )
        capex_body_en = (
            f"{px_pair_en}{pre_clause_en}; "
            f"deployment pace diverges sharply between tight legacy hubs and larger expansion grids{drift_ref_en}."
        )

    # Branch 3 strictly aligned with 2Y natural gas pipeline expansion
    gas_2y = _finite(us_860.get("gas2yGrowthPct"))
    if gas_2y is not None and gas_2y >= 30.0:
        equip_bias_zh, equip_bias_en, equip_tone = "偏多", "Constructive", "confirmed"
        equip_body_zh = (
            f"全美规划天然气发电两年增至 {_f(us_860.get('gasTotalGw'), 1, ' GW')}（{_fs(gas_2y, 1, '%')}），"
            f"核心五州气电同期增 {_fs(top5_860.get('gas2yGrowthPct'), 1, '%')}，前期审批池持续扩容，支撑燃气轮机与变电设备的中长期订单能见度。"
        )
        equip_body_en = (
            f"U.S. planned natural gas capacity surged {_fs(gas_2y, 1, '%')} over 2 years to {_f(us_860.get('gasTotalGw'), 1, ' GW')} "
            f"(Top-5 AI states {_fs(top5_860.get('gas2yGrowthPct'), 1, '%')}), expanding multi-year backlog visibility for turbines and grid gear."
        )
    elif gas_2y is not None and gas_2y >= 0.0:
        equip_bias_zh, equip_bias_en, equip_tone = "温和偏多", "Modestly Constructive", "watch"
        equip_body_zh = (
            f"全美规划天然气发电两年变动 {_fs(gas_2y, 1, '%')} 至 {_f(us_860.get('gasTotalGw'), 1, ' GW')}，"
            f"增速趋于温和，电力设备需求转为消化存量在手订单与区域补网为主。"
        )
        equip_body_en = (
            f"U.S. planned natural gas capacity rose {_fs(gas_2y, 1, '%')} over 2 years to {_f(us_860.get('gasTotalGw'), 1, ' GW')}, "
            f"shifting power equipment demand from rapid backlog expansion toward steady execution."
        )
    else:
        equip_bias_zh, equip_bias_en, equip_tone = "转弱警示", "Cooling Backlog", "warn"
        equip_body_zh = (
            f"全美规划天然气发电两年回落 {_fs(gas_2y, 1, '%')} 至 {_f(us_860.get('gasTotalGw'), 1, ' GW')}，"
            f"前期电源申报池收缩，需警惕燃气轮机与变电设备新增订单增速见顶回落。"
        )
        equip_body_en = (
            f"U.S. planned natural gas capacity contracted {_fs(gas_2y, 1, '%')} over 2 years to {_f(us_860.get('gasTotalGw'), 1, ' GW')}, "
            f"signaling cooling upstream backlog additions for turbines and substation equipment."
        )

    takeaways = [
        {
            "key": "rent",
            "titleZh": "对算力租金",
            "titleEn": "Compute Rent Impact",
            "biasZh": rent_bias_zh,
            "biasEn": rent_bias_en,
            "tone": rent_tone,
            "bodyZh": rent_body_zh,
            "bodyEn": rent_body_en,
        },
        {
            "key": "capex",
            "titleZh": "对芯片交付与开支节奏",
            "titleEn": "Deployment & Capex Pace",
            "biasZh": capex_bias_zh,
            "biasEn": capex_bias_en,
            "tone": capex_tone,
            "bodyZh": capex_body_zh,
            "bodyEn": capex_body_en,
        },
        {
            "key": "equipment",
            "titleZh": "对电力设备",
            "titleEn": "Power Equipment Demand",
            "biasZh": equip_bias_zh,
            "biasEn": equip_bias_en,
            "tone": equip_tone,
            "bodyZh": equip_body_zh,
            "bodyEn": equip_body_en,
        },
    ]

    return {
        "available": True,
        "asOfMonth860m": eia_raw.get("asOfMonth860m"),
        "prior1yMonth860m": eia_raw.get("prior1yMonth860m"),
        "prior2yMonth860m": eia_raw.get("prior2yMonth860m"),
        "slippageWindowMonths": win_m,
        "asOfMonth861m": eia_raw.get("asOfMonth861m"),
        "trailingWindow861m": e861.get("trailingWindow"),
        "sources": eia_raw.get("sources") or {},
        "regime": regime,
        "scopes": scopes_out,
        "stateTable": state_table,
        "baTable": ba_table,
        "takeaways": takeaways,
        "usLStillStuckPct": _finite(us_slip.get("lStillStuckPct")),
    }


# ── D3 · Line A4 Equipment Bullwhip Split ─────────────────────────────────────


def build_a4_bullwhip_tab(sec_supply_raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Build ``line_a.secSupplyChain.bullwhipTab`` separating volume vs incremental capex equipment.

    Strict rules:
    - ``volumeGroupTickers`` = NVDA, MU, SMCI, AMD (AVGO excluded due to VMware software mix).
    - ``equipmentBuckets`` = ``wfe`` (AMAT/LRCX/KLAC), ``adv_pkg_test`` (ONTO/TER),
      ``power_thermal`` (GEV/ETN/VRT/POWL).
    - ``rpoMode="never"`` enforced for WFE and ONTO/TER (never read or aggregate their RPO).
    - ``rpoCompositeYoyPct`` aggregates actionable RPO strictly from GEV and POWL.
    - Any sub-bucket with <2 reporting companies outputs ``None`` (never fakes a median from 1).
    """
    raw = sec_supply_raw or {}
    companies = raw.get("companies") or []
    by_ticker: Dict[str, Dict[str, Any]] = {
        str(c.get("ticker")).upper(): c for c in companies if c.get("ticker")
    }

    vol_set = set(VOLUME_GROUP_TICKERS)
    bucket_sets = {k: set(v) for k, v in EQUIPMENT_BUCKETS.items()}
    all_equip_set = set().union(*bucket_sets.values())

    # Collect per-(calendarQuarter, ticker) metrics including sequential QoQ revenue growth
    q_vol_yoy: Dict[str, List[float]] = defaultdict(list)
    q_vol_qoq: Dict[str, List[float]] = defaultdict(list)
    q_vol_gm_bp: Dict[str, List[float]] = defaultdict(list)

    q_eq_yoy: Dict[str, List[float]] = defaultdict(list)
    q_eq_qoq: Dict[str, List[float]] = defaultdict(list)
    q_bucket_yoy: Dict[str, Dict[str, List[float]]] = {
        b: defaultdict(list) for b in EQUIPMENT_BUCKETS
    }
    q_rpo_yoy: Dict[str, Dict[str, float]] = defaultdict(dict)

    for tk, comp in by_ticker.items():
        quarters = sorted(
            comp.get("quarters") or [],
            key=lambda q: str(q.get("periodEnd") or q.get("calendarQuarter") or ""),
        )
        prev_rev: Optional[float] = None
        for q in quarters:
            cq = str(q.get("calendarQuarter") or "")
            rev = _finite(q.get("revUsdB"))
            yoy = _finite(q.get("revYoyPct"))
            gm_bp = _finite(q.get("gmQoqBp"))
            qoq: Optional[float] = None
            if rev is not None and prev_rev is not None and prev_rev > 0:
                qoq = (rev / prev_rev - 1.0) * 100.0
            if rev is not None and rev > 0:
                prev_rev = rev
            if not cq:
                continue

            if tk in vol_set:
                if yoy is not None:
                    q_vol_yoy[cq].append(yoy)
                if qoq is not None:
                    q_vol_qoq[cq].append(qoq)
                if gm_bp is not None:
                    q_vol_gm_bp[cq].append(gm_bp)

            if tk in all_equip_set:
                if yoy is not None:
                    q_eq_yoy[cq].append(yoy)
                if qoq is not None:
                    q_eq_qoq[cq].append(qoq)
                for b_name, b_set in bucket_sets.items():
                    if tk in b_set and yoy is not None:
                        q_bucket_yoy[b_name][cq].append(yoy)

        # Actionable RPO strictly for GEV & POWL (NEVER WFE or ONTO/TER)
        if tk in RPO_ACTIONABLE_TICKERS and tk not in RPO_NEVER_TICKERS and comp.get("rpoMode") == "actionable":
            for r in comp.get("rpoHistory") or []:
                cq = str(r.get("calendarQuarter") or "")
                ryoy = _finite(r.get("rpoYoyPct"))
                if cq and ryoy is not None:
                    q_rpo_yoy[cq][tk] = ryoy

    all_cqs = sorted(
        set(q_vol_yoy) | set(q_eq_yoy) | set(q_rpo_yoy),
        key=_quarter_sort_key,
    )

    quarterly_series: List[Dict[str, Any]] = []
    for cq in all_cqs:
        vol_yoy = _safe_median(q_vol_yoy.get(cq, []), min_count=2, digits=1)
        vol_qoq = _safe_median(q_vol_qoq.get(cq, []), min_count=2, digits=1)
        vol_gm_bp = _safe_median(q_vol_gm_bp.get(cq, []), min_count=2, digits=0)

        eq_yoy = _safe_median(q_eq_yoy.get(cq, []), min_count=3, digits=1)
        eq_qoq = _safe_median(q_eq_qoq.get(cq, []), min_count=3, digits=1)

        wfe_yoy = _safe_median(q_bucket_yoy["wfe"].get(cq, []), min_count=2, digits=1)
        adv_yoy = _safe_median(q_bucket_yoy["adv_pkg_test"].get(cq, []), min_count=2, digits=1)
        pwr_yoy = _safe_median(q_bucket_yoy["power_thermal"].get(cq, []), min_count=2, digits=1)

        rpo_map = q_rpo_yoy.get(cq, {})
        rpo_comp = _safe_median(rpo_map.values(), min_count=1, digits=1)

        if vol_yoy is None and eq_yoy is None and rpo_comp is None:
            continue

        spread_pp = (
            round(eq_yoy - vol_yoy, 1)
            if (eq_yoy is not None and vol_yoy is not None)
            else None
        )
        quarterly_series.append({
            "calendarQuarter": cq,
            "volumeMedianRevYoyPct": vol_yoy,
            "volumeMedianRevQoqPct": vol_qoq,
            "volumeMedianGmQoqBp": int(vol_gm_bp) if vol_gm_bp is not None else None,
            "volumeReporting": len(q_vol_yoy.get(cq, [])),
            "equipMedianRevYoyPct": eq_yoy,
            "equipMedianRevQoqPct": eq_qoq,
            "equipReporting": len(q_eq_yoy.get(cq, [])),
            "wfeMedianRevYoyPct": wfe_yoy,
            "wfeReporting": len(q_bucket_yoy["wfe"].get(cq, [])),
            "advPkgTestMedianRevYoyPct": adv_yoy,
            "advPkgTestReporting": len(q_bucket_yoy["adv_pkg_test"].get(cq, [])),
            "powerThermalMedianRevYoyPct": pwr_yoy,
            "powerThermalReporting": len(q_bucket_yoy["power_thermal"].get(cq, [])),
            "equipMinusVolumeYoyPp": spread_pp,
            "equipYoyAccelPp": None,
            "volumeYoyAccelPp": None,
            "rpoCompositeYoyPct": rpo_comp,
            "gevRpoYoyPct": _r(rpo_map.get("GEV"), 1),
            "powlRpoYoyPct": _r(rpo_map.get("POWL"), 1),
        })

    # Compute sequential YoY accelerations (2nd derivative in pp)
    for i in range(1, len(quarterly_series)):
        cur_row = quarterly_series[i]
        prv_row = quarterly_series[i - 1]
        if cur_row["equipMedianRevYoyPct"] is not None and prv_row["equipMedianRevYoyPct"] is not None:
            cur_row["equipYoyAccelPp"] = round(
                cur_row["equipMedianRevYoyPct"] - prv_row["equipMedianRevYoyPct"], 1
            )
        if cur_row["volumeMedianRevYoyPct"] is not None and prv_row["volumeMedianRevYoyPct"] is not None:
            cur_row["volumeYoyAccelPp"] = round(
                cur_row["volumeMedianRevYoyPct"] - prv_row["volumeMedianRevYoyPct"], 1
            )

    # Pick latest complete quarter with both volume and equipment medians
    aligned_idx: Optional[int] = None
    for i in range(len(quarterly_series) - 1, -1, -1):
        row = quarterly_series[i]
        if row["volumeMedianRevYoyPct"] is not None and row["equipMedianRevYoyPct"] is not None:
            aligned_idx = i
            break

    latest_row = quarterly_series[aligned_idx] if aligned_idx is not None else (
        quarterly_series[-1] if quarterly_series else None
    )

    # Deterministic 3-state bullwhip classifier
    crack_signals: List[str] = []
    if latest_row is not None and aligned_idx is not None:
        # Signal 1: Equipment median QoQ <= -3.0%
        eq_qoq_val = latest_row.get("equipMedianRevQoqPct")
        if eq_qoq_val is not None and eq_qoq_val <= -3.0:
            crack_signals.append("equip_qoq_contraction")

        # Signal 2: wfe or adv_pkg_test YoY decelerated 2 consecutive quarters with >= 10pp cumulative drop
        if aligned_idx >= 2:
            r0 = quarterly_series[aligned_idx - 2]
            r1 = quarterly_series[aligned_idx - 1]
            r2 = quarterly_series[aligned_idx]
            for field in ("wfeMedianRevYoyPct", "advPkgTestMedianRevYoyPct"):
                v0, v1, v2 = r0.get(field), r1.get(field), r2.get(field)
                if (
                    v0 is not None
                    and v1 is not None
                    and v2 is not None
                    and v2 < v1 < v0
                    and (v0 - v2) >= 10.0
                ):
                    crack_signals.append(f"{field}_2q_decel")
                    break

        # Signal 3: Actionable RPO YoY (GEV & POWL) dropped >= 10pp vs 2 quarters prior
        if aligned_idx >= 2:
            r0 = quarterly_series[aligned_idx - 2]
            r2 = quarterly_series[aligned_idx]
            rpo_drops: List[float] = []
            for key in ("gevRpoYoyPct", "powlRpoYoyPct"):
                v0, v2 = r0.get(key), r2.get(key)
                if v0 is not None and v2 is not None:
                    rpo_drops.append(v2 - v0)
            if rpo_drops and all(d <= -10.0 for d in rpo_drops):
                crack_signals.append("actionable_rpo_decel")

    vol_yoy_now = latest_row.get("volumeMedianRevYoyPct") if latest_row else None
    eq_yoy_now = latest_row.get("equipMedianRevYoyPct") if latest_row else None
    eq_acc_now = latest_row.get("equipYoyAccelPp") if latest_row else None

    if vol_yoy_now is not None and vol_yoy_now >= 15.0 and len(crack_signals) >= 2:
        status = "BULLWHIP_CRACK"
        status_zh = "设备失速 · 扩产收缩预警"
        status_en = "Bullwhip Crack · Equip Stall"
        tone = "danger"
    elif eq_yoy_now is not None and eq_yoy_now >= 25.0 and eq_acc_now is not None and eq_acc_now > 0:
        status = "LATE_CYCLE_CATCHUP"
        status_zh = "设备冲高 · 关注见顶"
        status_en = "Late-Cycle Catchup"
        tone = "watch"
    else:
        status = "SYNCHRONIZED"
        status_zh = "量设同步"
        status_en = "Synchronized"
        tone = "positive"

    return {
        "status": status,
        "statusLabelZh": status_zh,
        "statusLabelEn": status_en,
        "tone": tone,
        "latestQuarter": latest_row["calendarQuarter"] if latest_row else None,
        "formulaNoteZh": "扩产设备弹性：当扩产斜率 10% 时，终端需求增速放缓 5 个百分点可致新增产能设备订单收缩 33%–50%。",
        "formulaNoteEn": "Bullwhip elasticity E = 1/(g0+δ): at 10% expansion slope, a 5pp demand slowdown cuts incremental equipment demand by 33%-50%.",
        "excludedVolumeTickers": ["AVGO"],
        "volumeGroupTickers": list(VOLUME_GROUP_TICKERS),
        "equipmentBuckets": {k: list(v) for k, v in EQUIPMENT_BUCKETS.items()},
        "rpoPolicy": {
            "never": sorted(RPO_NEVER_TICKERS),
            "actionable": list(RPO_ACTIONABLE_TICKERS),
        },
        "crackSignalsTriggered": crack_signals,
        "latest": {
            "volumeMedianRevYoyPct": latest_row["volumeMedianRevYoyPct"] if latest_row else None,
            "volumeMedianRevQoqPct": latest_row["volumeMedianRevQoqPct"] if latest_row else None,
            "equipMedianRevYoyPct": latest_row["equipMedianRevYoyPct"] if latest_row else None,
            "equipMedianRevQoqPct": latest_row["equipMedianRevQoqPct"] if latest_row else None,
            "wfeMedianRevYoyPct": latest_row["wfeMedianRevYoyPct"] if latest_row else None,
            "advPkgTestMedianRevYoyPct": latest_row["advPkgTestMedianRevYoyPct"] if latest_row else None,
            "powerThermalMedianRevYoyPct": latest_row["powerThermalMedianRevYoyPct"] if latest_row else None,
            "equipMinusVolumeYoyPp": latest_row["equipMinusVolumeYoyPp"] if latest_row else None,
            "equipYoyAccelPp": latest_row["equipYoyAccelPp"] if latest_row else None,
            "volumeYoyAccelPp": latest_row["volumeYoyAccelPp"] if latest_row else None,
            "rpoCompositeYoyPct": latest_row["rpoCompositeYoyPct"] if latest_row else None,
            "gevRpoYoyPct": latest_row["gevRpoYoyPct"] if latest_row else None,
            "powlRpoYoyPct": latest_row["powlRpoYoyPct"] if latest_row else None,
        },
        "quarterlySeries": quarterly_series[-10:],
    }


compute_equipment_bullwhip = build_a4_bullwhip_tab


# ── D4a · Big-5 8-Quarter Depreciation Cliff Cohort Model ─────────────────────


def _extract_disclosed_lives(manual_events: Optional[Sequence[Dict[str, Any]]]) -> Dict[str, float]:
    lives = dict(DEFAULT_GAAP_SERVER_LIFE_Y)
    for ev in manual_events or []:
        if str(ev.get("event_type") or ev.get("eventType") or "") != "useful_life_change":
            continue
        tk = str(ev.get("ticker") or "").upper()
        new_y = _finite(ev.get("new_useful_life_years") or ev.get("newUsefulLifeYears"))
        if tk in lives and new_y is not None and 2.0 <= new_y <= 10.0:
            lives[tk] = new_y
    return lives


def build_depreciation_cliff(
    capex_history_raw: Optional[Dict[str, Any]],
    *,
    manual_events: Optional[Sequence[Dict[str, Any]]] = None,
    short_lived_share: float = 0.65,
    building_life_years: int = 15,
    cip_lag_quarters: int = 2,
    legacy_quarterly_decay: float = 0.05,
    big5_guidance_quarterly_usd_b: float = 200.0,
    big4_guidance_quarterly_usd_b: float = 175.0,
) -> Dict[str, Any]:
    """Build ``line_b.depreciationCliff`` deterministic 2024+ cohort D&A projection.

    Supports Big-5 (MSFT/AMZN/GOOGL/META/ORCL) and Big-4 ex-ORCL toggles across
    IT useful lives {3Y, 4Y, 5Y, 6Y} and CAPEX paths:
    ``guidance_plateau`` (default), ``flat_latest``, ``air_pocket_minus25``,
    ``zero_new_floor``, and ``reaccel_plus15``.
    """
    raw = capex_history_raw or {}
    financials = raw.get("financials") or []
    gaap_lives = _extract_disclosed_lives(manual_events)
    bldg_q = float(building_life_years * 4)

    by_tq: Dict[Tuple[str, str], Dict[str, Any]] = {}
    quarters_by_ticker: Dict[str, set[str]] = defaultdict(set)
    for row in financials:
        tk = str(row.get("ticker") or "").upper()
        cq = str(row.get("calendarQuarter") or "")
        if tk in BIG5_TICKERS and cq:
            by_tq[(tk, cq)] = row
            quarters_by_ticker[tk].add(cq)

    # Common anchor quarter = latest quarter present across all 4 Big-4 companies
    big4_common = set.intersection(*(quarters_by_ticker[t] for t in BIG4_TICKERS)) if all(
        quarters_by_ticker[t] for t in BIG4_TICKERS
    ) else set()
    if not big4_common:
        all_qs = set().union(*quarters_by_ticker.values()) if quarters_by_ticker else set()
        if not all_qs:
            return {
                "anchorQuarter": None,
                "assumptions": {},
                "missingInputCells": [],
                "defaultPath": "guidance_plateau",
                "defaultLifeYears": 5,
                "groups": {},
                "byCompany": [],
            }
        anchor_q = max(all_qs, key=_quarter_sort_key)
    else:
        anchor_q = max(big4_common, key=_quarter_sort_key)

    earliest_candidates = [q for qs_set in quarters_by_ticker.values() for q in qs_set if _quarter_sort_key(q) <= _quarter_sort_key(anchor_q)]
    start_q = min(earliest_candidates, key=_quarter_sort_key)
    hist_qs = _quarter_sequence_short(start_q, anchor_q)
    T = len(hist_qs) - 1

    # Project 9 forward quarters from anchor+1 (covers full FY27 & FY28 from 26Q3 anchor)
    horizon_n = 9
    fut_qs = [_next_quarter_short(anchor_q, h) for h in range(1, horizon_n + 1)]
    fy1_prefix = fut_qs[1][:2]  # e.g. "27" when anchor=26Q3
    fy2_prefix = fut_qs[5][:2]  # e.g. "28" when anchor=26Q3

    # Audit missing input cells cleanly (never silently fabricate)
    missing_cells: List[str] = []
    for tk in BIG5_TICKERS:
        for q in hist_qs:
            rec = by_tq.get((tk, q)) or {}
            if _finite(rec.get("capexUsdB")) is None:
                missing_cells.append(f"{tk}:{q}:capex")
            if _finite(rec.get("depreciationUsdB")) is None:
                missing_cells.append(f"{tk}:{q}:da")

    # Per-company historical series and anchor calibration
    comp_hist_capex: Dict[str, List[float]] = {}
    comp_anchor_capex: Dict[str, float] = {}
    comp_anchor_da: Dict[str, float] = {}
    comp_cohort_gaap_T: Dict[str, float] = {}
    comp_legacy_T: Dict[str, float] = {}
    comp_fallback_anchor: Dict[str, bool] = {}

    for tk in BIG5_TICKERS:
        c_seq = [(_finite((by_tq.get((tk, q)) or {}).get("capexUsdB")) or 0.0) for q in hist_qs]
        comp_hist_capex[tk] = c_seq

        # Anchor CAPEX (fallback to latest valid quarter if anchor missing)
        anc_c = _finite((by_tq.get((tk, anchor_q)) or {}).get("capexUsdB"))
        if anc_c is None:
            valid_c = [v for v in c_seq if v > 0]
            anc_c = valid_c[-1] if valid_c else 0.0
        comp_anchor_capex[tk] = anc_c

        # Anchor D&A (fallback to latest valid prior quarter if anchor missing)
        anc_da = _finite((by_tq.get((tk, anchor_q)) or {}).get("depreciationUsdB"))
        fallback = False
        if anc_da is None:
            fallback = True
            for q in reversed(hist_qs[:-1]):
                cand = _finite((by_tq.get((tk, q)) or {}).get("depreciationUsdB"))
                if cand is not None:
                    anc_da = cand
                    break
            if anc_da is None:
                anc_da = 0.0
        comp_anchor_da[tk] = anc_da
        comp_fallback_anchor[tk] = fallback

        # Cohort D&A at anchor T under company's disclosed GAAP server useful life
        gaap_q = gaap_lives[tk] * 4.0
        coh_T = 0.0
        for k in range(0, max(0, T - cip_lag_quarters + 1)):
            age = T - k - cip_lag_quarters + 1
            it_rate = (short_lived_share / gaap_q) if 1 <= age <= gaap_q else 0.0
            bl_rate = ((1.0 - short_lived_share) / bldg_q) if 1 <= age <= bldg_q else 0.0
            coh_T += c_seq[k] * (it_rate + bl_rate)
        comp_cohort_gaap_T[tk] = coh_T
        comp_legacy_T[tk] = max(0.0, anc_da - coh_T)

    def _project_company_life(
        tk: str,
        fut_capex: Sequence[float],
        life_years: int,
    ) -> List[Dict[str, Any]]:
        life_q = float(life_years * 4)
        c_all = comp_hist_capex[tk] + list(fut_capex)
        leg_base = comp_legacy_T[tk]
        rows_out: List[Dict[str, Any]] = []
        for h, fq in enumerate(fut_qs, start=1):
            t_idx = T + h
            coh = 0.0
            for k in range(0, max(0, t_idx - cip_lag_quarters + 1)):
                age = t_idx - k - cip_lag_quarters + 1
                it_rate = (short_lived_share / life_q) if 1 <= age <= life_q else 0.0
                bl_rate = ((1.0 - short_lived_share) / bldg_q) if 1 <= age <= bldg_q else 0.0
                coh += c_all[k] * (it_rate + bl_rate)
            leg = leg_base * ((1.0 - legacy_quarterly_decay) ** h)
            tot_da = leg + coh
            rows_out.append({
                "quarter": fq,
                "capexUsdB": fut_capex[h - 1],
                "legacyDaUsdB": leg,
                "cohortDaUsdB": coh,
                "daUsdB": tot_da,
            })
        return rows_out

    # Precompute static per-company metadata (TTM CAPEX/D&A, anchor ratios)
    ttm_qs = hist_qs[-4:]
    comp_meta: Dict[str, Dict[str, Any]] = {}
    for tk in BIG5_TICKERS:
        ttm_c = sum(_finite((by_tq.get((tk, q)) or {}).get("capexUsdB")) or 0.0 for q in ttm_qs)
        ttm_d = sum(_finite((by_tq.get((tk, q)) or {}).get("depreciationUsdB")) or 0.0 for q in ttm_qs)
        anc_rec = by_tq.get((tk, anchor_q)) or {}
        anc_rev = _finite(anc_rec.get("revenueUsdB"))
        da_to_rev = (
            round(comp_anchor_da[tk] / anc_rev * 100.0, 1)
            if (anc_rev is not None and anc_rev > 0)
            else None
        )
        comp_meta[tk] = {
            "ticker": tk,
            "company": COMPANY_DISPLAY.get(tk, tk),
            "disclosedUsefulLifeY": gaap_lives[tk],
            "anchorQuarter": anchor_q,
            "anchorCapexUsdB": round(comp_anchor_capex[tk], 2),
            "anchorDaUsdB": round(comp_anchor_da[tk], 2),
            "cohortGaapAnchorUsdB": round(comp_cohort_gaap_T[tk], 2),
            "legacyDaAnchorUsdB": round(comp_legacy_T[tk], 2),
            "fallbackAnchor": comp_fallback_anchor[tk],
            "ttmCapexUsdB": round(ttm_c, 2),
            "ttmDaUsdB": round(ttm_d, 2),
            "capexToDaX": round(ttm_c / ttm_d, 2) if ttm_d > 0 else None,
            "daToRevPct": da_to_rev,
        }

    def _build_group(group_tickers: Sequence[str], guidance_q_usd_b: float) -> Dict[str, Any]:
        # Observed quarterly history for the group
        observed: List[Dict[str, Any]] = []
        for idx, q in enumerate(hist_qs):
            g_cap = sum(comp_hist_capex[tk][idx] for tk in group_tickers)
            da_vals = [_finite((by_tq.get((tk, q)) or {}).get("depreciationUsdB")) for tk in group_tickers]
            g_da = sum(v for v in da_vals if v is not None) if all(v is not None for v in da_vals) else None
            observed.append({
                "quarter": q,
                "capexUsdB": round(g_cap, 2),
                "daUsdB": round(g_da, 2) if g_da is not None else None,
                "capexToDaX": round(g_cap / g_da, 2) if (g_da is not None and g_da > 0) else None,
            })

        ttm_capex = sum(
            _finite((by_tq.get((tk, q)) or {}).get("capexUsdB")) or 0.0
            for tk in group_tickers
            for q in ttm_qs
        )
        ttm_da = sum(
            _finite((by_tq.get((tk, q)) or {}).get("depreciationUsdB")) or 0.0
            for tk in group_tickers
            for q in ttm_qs
        )
        anchor_total_capex = sum(comp_anchor_capex[tk] for tk in group_tickers)
        anchor_total_da = sum(comp_anchor_da[tk] for tk in group_tickers)
        legacy_total_T = sum(comp_legacy_T[tk] for tk in group_tickers)
        cohort_total_T = sum(comp_cohort_gaap_T[tk] for tk in group_tickers)

        shares = {
            tk: (comp_anchor_capex[tk] / anchor_total_capex if anchor_total_capex > 0 else 1.0 / len(group_tickers))
            for tk in group_tickers
        }

        path_defs: Dict[str, Tuple[str, str, Dict[str, List[float]], float]] = {
            "guidance_plateau": (
                f"指引平台 (${guidance_q_usd_b:.0f}B/季)",
                f"Guidance Plateau (${guidance_q_usd_b:.0f}B/Q)",
                {tk: [guidance_q_usd_b * shares[tk]] * horizon_n for tk in group_tickers},
                round(guidance_q_usd_b, 1),
            ),
            "flat_latest": (
                f"持平 {anchor_q} (${anchor_total_capex:.1f}B/季)",
                f"Flat at {anchor_q} (${anchor_total_capex:.1f}B/Q)",
                {tk: [comp_anchor_capex[tk]] * horizon_n for tk in group_tickers},
                round(anchor_total_capex, 1),
            ),
            "air_pocket_minus25": (
                "空窗缩表 (-25% 线性)",
                "Air Pocket (-25% Linear Cut)",
                {
                    tk: [comp_anchor_capex[tk] * (1.0 - 0.25 * (h / horizon_n)) for h in range(1, horizon_n + 1)]
                    for tk in group_tickers
                },
                round(anchor_total_capex * 0.75, 1),
            ),
            "zero_new_floor": (
                "零新增开支底板 ($0/季)",
                "Zero New CAPEX Floor ($0/Q)",
                {tk: [0.0] * horizon_n for tk in group_tickers},
                0.0,
            ),
            "reaccel_plus15": (
                "再加速扩张 (+15% 线性)",
                "Re-Acceleration (+15% Linear)",
                {
                    tk: [comp_anchor_capex[tk] * (1.0 + 0.15 * (h / horizon_n)) for h in range(1, horizon_n + 1)]
                    for tk in group_tickers
                },
                round(anchor_total_capex * 1.15, 1),
            ),
        }

        paths_out: Dict[str, Any] = {}
        for path_key, (lbl_zh, lbl_en, per_tk_fut, q_capex_ref) in path_defs.items():
            by_life: Dict[str, Any] = {}
            for life_y in (3, 4, 5, 6):
                per_tk_proj = {
                    tk: _project_company_life(tk, per_tk_fut[tk], life_y)
                    for tk in group_tickers
                }
                life_by_company: List[Dict[str, Any]] = []
                for tk in group_tickers:
                    co_fy27 = round(
                        sum(r["daUsdB"] for r in per_tk_proj[tk] if r["quarter"].startswith(fy1_prefix)), 1
                    )
                    co_fy28 = round(
                        sum(r["daUsdB"] for r in per_tk_proj[tk] if r["quarter"].startswith(fy2_prefix)), 1
                    )
                    life_by_company.append({
                        **comp_meta[tk],
                        "fy27UsdB": co_fy27,
                        "fy28UsdB": co_fy28,
                        "fy28DaUsdB": co_fy28,
                    })
                q_rows: List[Dict[str, Any]] = []
                fy1_sum = 0.0
                fy2_sum = 0.0
                for idx, fq in enumerate(fut_qs):
                    c_sum = sum(per_tk_proj[tk][idx]["capexUsdB"] for tk in group_tickers)
                    leg_sum = sum(per_tk_proj[tk][idx]["legacyDaUsdB"] for tk in group_tickers)
                    coh_sum = sum(per_tk_proj[tk][idx]["cohortDaUsdB"] for tk in group_tickers)
                    da_sum = leg_sum + coh_sum
                    if fq.startswith(fy1_prefix):
                        fy1_sum += da_sum
                    if fq.startswith(fy2_prefix):
                        fy2_sum += da_sum
                    q_rows.append({
                        "quarter": fq,
                        "capexUsdB": round(c_sum, 2),
                        "legacyDaUsdB": round(leg_sum, 2),
                        "cohortDaUsdB": round(coh_sum, 2),
                        "daUsdB": round(da_sum, 2),
                        "annualizedDaUsdB": round(da_sum * 4.0, 1),
                    })
                q27q4_ann = round(q_rows[4]["daUsdB"] * 4.0, 1) if len(q_rows) > 4 else None
                q28q4_ann = round(q_rows[-1]["daUsdB"] * 4.0, 1) if q_rows else None
                by_life[str(life_y)] = {
                    "fy27UsdB": round(fy1_sum, 1),
                    "fy28UsdB": round(fy2_sum, 1),
                    "q27q4AnnualizedUsdB": q27q4_ann,
                    "q28q4AnnualizedUsdB": q28q4_ann,
                    "fy28VsTtmMultiple": round(fy2_sum / ttm_da, 2) if ttm_da > 0 else None,
                    "quarters": q_rows,
                    "byCompany": life_by_company,
                }
            paths_out[path_key] = {
                "labelZh": lbl_zh,
                "labelEn": lbl_en,
                "quarterlyCapexUsdB": q_capex_ref,
                "byLifeYears": by_life,
            }

        return {
            "tickers": list(group_tickers),
            "observedQuarters": observed,
            "anchorCapexUsdB": round(anchor_total_capex, 2),
            "anchorDaUsdB": round(anchor_total_da, 2),
            "anchorCapexToDaX": round(anchor_total_capex / anchor_total_da, 2) if anchor_total_da > 0 else None,
            "ttmCapexUsdB": round(ttm_capex, 2),
            "ttmDaUsdB": round(ttm_da, 2),
            "ttmCapexToDaX": round(ttm_capex / ttm_da, 2) if ttm_da > 0 else None,
            "cohortGaapAnchorUsdB": round(cohort_total_T, 2),
            "legacyDaAnchorUsdB": round(legacy_total_T, 2),
            "paths": paths_out,
        }

    big5_group = _build_group(BIG5_TICKERS, big5_guidance_quarterly_usd_b)
    big4_group = _build_group(BIG4_TICKERS, big4_guidance_quarterly_usd_b)

    # Top-level byCompany rows (Big-5) with per-(path, life) matrix + guidance_plateau default
    by_company_out: List[Dict[str, Any]] = []
    for tk in BIG5_TICKERS:
        fy28_by_path_life: Dict[str, Dict[str, float]] = {}
        for pk, pnode in (big5_group.get("paths") or {}).items():
            fy28_by_path_life[pk] = {}
            for ly, lnode in (pnode.get("byLifeYears") or {}).items():
                co_entry = next((c for c in (lnode.get("byCompany") or []) if c.get("ticker") == tk), None)
                if co_entry and co_entry.get("fy28UsdB") is not None:
                    fy28_by_path_life[pk][ly] = co_entry["fy28UsdB"]
        fy28_by_life = dict(fy28_by_path_life.get("guidance_plateau") or {})
        by_company_out.append({
            **comp_meta[tk],
            "fy28DaByLifeUsdB": fy28_by_life,
            "fy28DaByPathAndLifeUsdB": fy28_by_path_life,
        })

    return {
        "anchorQuarter": anchor_q,
        "assumptions": {
            "shortLivedShare": short_lived_share,
            "shortLivedSourceNote": "Microsoft FY26 Q2 财报官方口径（约 2/3 CAPEX 投向短寿命资产）",
            "shortLivedSourceNoteEn": "Anchored to Microsoft FY26 Q2 filing (~2/3 of CAPEX on short-lived server/network assets).",
            "buildingLifeYears": building_life_years,
            "cipCommissioningLagQuarters": cip_lag_quarters,
            "legacyQuarterlyDecayRate": legacy_quarterly_decay,
            "accountingNote": (
                "3Y/4Y 反映 2024+ 队列经济折旧敏感度；US GAAP（ASC 250-10-45-17）缩短年限采用未来适用法，不追溯重述历史财报。"
            ),
            "accountingNoteEn": (
                "3Y/4Y curves reflect 2024+ cohort economic true-up sensitivity; under US GAAP (ASC 250-10-45-17), "
                "useful-life reductions are prospective changes in accounting estimate and do not restate historical filings."
            ),
        },
        "missingInputCells": missing_cells,
        "defaultPath": "guidance_plateau",
        "defaultLifeYears": 5,
        "groups": {
            "big5": big5_group,
            "big4ExOrcl": big4_group,
        },
        "byCompany": by_company_out,
    }


compute_big5_depreciation_cliff = build_depreciation_cliff


# ── D4b · 4-Vintage GPU Cannibalization Matrix ────────────────────────────────


def build_vintage_cannibalization(
    b1_desk: Optional[Dict[str, Any]],
    *,
    c2_profitability: Optional[Dict[str, Any]] = None,
    inferencex_raw: Optional[Dict[str, Any]] = None,
    ledger_raw: Optional[Dict[str, Any]] = None,
    b2_basis: Optional[Dict[str, Any]] = None,
    as_of_date: Optional[str] = None,
    app_util_pct: int = 60,
    cloud_payback_util_pct: int = 70,
) -> Dict[str, Any]:
    """Build ``line_b.vintageCannibalization`` across B300 / B200 / H200 / H100.

    Consumes per-model ``rev100UsdHr`` from ``c2_profitability`` where available and
    seamlessly computes missing vintages (e.g. ``h200``/``h100``) directly from
    ``inferencex_raw`` + ``ledger_raw`` using canonical hourly profitability math.
    Guarantees zero ``NaN``/``Infinity``: unviable breakeven rent (<= fixed opex at 70% util)
    returns ``cloudPaybackAtAppBreakeven70Months: None`` and ``unviableAtAppBreakeven: True``.
    """
    b1_cards = (b1_desk or {}).get("cards") or {}
    b2_by_gpu = (b2_basis or {}).get("byGpu") or {}

    app_util = float(app_util_pct) / 100.0
    cloud_util = float(cloud_payback_util_pct) / 100.0

    # Collect per-(model_slug, hw_key) profitability records from c2_profitability first
    model_hw_data: Dict[str, Dict[str, Dict[str, Any]]] = defaultdict(dict)
    for m in (c2_profitability or {}).get("models") or []:
        slug = str(m.get("openrouterSlug") or m.get("bareSlug") or "")
        sh = _finite(m.get("sharePct")) or 0.0
        fam_key = str(m.get("sharedInferencexKey") or m.get("bareSlug") or m.get("name") or slug)
        hw_map = m.get("hardware") or {}
        for hw_key, entry in hw_map.items():
            r100 = _finite((entry or {}).get("rev100UsdHr"))
            if slug and r100 is not None and r100 > 0:
                model_hw_data[hw_key.lower()][slug] = {
                    "rev100": r100,
                    "sharePct": sh,
                    "familyKey": fam_key,
                    "ownedGm60": _finite(((entry or {}).get("owned") or {}).get("gm60Pct")),
                    "rentalGm60": _finite(((entry or {}).get("rental") or {}).get("gm60Pct")),
                }

    # Fill any missing vintages (notably h200/h100 before Wave 2 canonical_metrics update)
    if inferencex_raw and ledger_raw:
        ix_by_pair: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
        for r in inferencex_raw.get("rows") or []:
            mk = str(r.get("model") or "")
            hw = str(r.get("hardware") or "").lower()
            if mk and hw:
                ix_by_pair[(mk, hw)].append(r)

        def _pick_ix(mk: str, hw: str) -> Optional[Dict[str, Any]]:
            cands = ix_by_pair.get((mk, hw)) or []
            if not cands:
                return None
            ag = [c for c in cands if c.get("benchmark_type") == "agentic_traces"]
            pool = ag if ag else cands
            return max(pool, key=lambda c: float(c.get("tput_per_gpu") or 0.0))

        aliases = ledger_raw.get("aliases") or {}
        cur_models = ledger_raw.get("currentModels") or {}
        ledger_models = ledger_raw.get("models") or {}

        for m in inferencex_raw.get("top9Matching") or []:
            if not m.get("matched") or not m.get("inferencexModel"):
                continue
            rank_slug = str(m.get("openrouterSlug") or "")
            ix_key = str(m["inferencexModel"])
            bare = _resolve_bare_pricing_slug(rank_slug, aliases, cur_models, ledger_models)
            cm = cur_models.get(bare) if bare else None
            lm = ledger_models.get(bare) if bare else None
            p_in = (cm or {}).get("inputUsdPer1m")
            p_out = (cm or {}).get("outputUsdPer1m")
            p_cache = (cm or {}).get("inputCacheReadUsdPer1m")
            if p_in is None and lm and (lm.get("points") or []):
                last_pt = lm["points"][-1]
                p_in, p_out = last_pt[1], last_pt[2]
                p_cache = last_pt[3] if len(last_pt) > 3 else None
            if _finite(p_in) is None or _finite(p_out) is None:
                continue
            for gpu, hw_key, _lbl in VINTAGE_ORDER:
                if rank_slug in model_hw_data[hw_key]:
                    continue
                ix_row = _pick_ix(ix_key, hw_key)
                if not ix_row:
                    continue
                spec = CLUSTER_PAYBACK_SPEC[gpu]
                rent_hr_raw = _finite((b1_cards.get(gpu) or {}).get("median"))
                rent_hr = round(rent_hr_raw, 2) if rent_hr_raw is not None else None
                prof = _compute_hourly_profitability(
                    ix_row, float(p_in), float(p_out), p_cache, spec["ownedHourlyUsd"], rent_hr
                )
                r100 = _finite(prof.get("rev100UsdHr"))
                if r100 is not None and r100 > 0:
                    model_hw_data[hw_key][rank_slug] = {
                        "rev100": r100,
                        "sharePct": _finite(m.get("sharePct")) or 0.0,
                        "familyKey": ix_key or rank_slug,
                        "ownedGm60": _finite((prof.get("owned") or {}).get("gm60Pct")),
                        "rentalGm60": _finite((prof.get("rental") or {}).get("gm60Pct")),
                    }

    b300_rev_map = {s: d["rev100"] for s, d in (model_hw_data.get("b300") or {}).items() if d.get("rev100")}
    vintages: List[Dict[str, Any]] = []

    for gpu, hw_key, label in VINTAGE_ORDER:
        spec = CLUSTER_PAYBACK_SPEC[gpu]
        capex = float(spec["capexUsd"])
        opex = float(spec["fixedOpexUsdHr"])
        owned_hr = float(spec["ownedHourlyUsd"])
        live_rent_raw = _finite((b1_cards.get(gpu) or {}).get("median"))
        live_rent = round(live_rent_raw, 2) if live_rent_raw is not None else None
        live_ornn = _finite((b2_by_gpu.get(gpu) or {}).get("latestOrnnUsdHr"))

        model_revs = model_hw_data.get(hw_key) or {}
        owned_gms_60: List[float] = []
        rental_gms_60: List[float] = []
        rental_gms_70: List[float] = []
        be_rents: List[float] = []
        eff_ratios: List[float] = []
        wt_own_num = 0.0
        wt_rent_num = 0.0
        wt_inv_rev_num = 0.0
        wt_den = 0.0
        fam_best: Dict[str, Tuple[float, float]] = {}

        for slug, rec in model_revs.items():
            rev100 = rec.get("rev100")
            if rev100 is None or rev100 <= 0:
                continue
            sh = float(rec.get("sharePct") or 0.0)
            fk = str(rec.get("familyKey") or slug)
            own_gm = float(rec["ownedGm60"]) if (app_util_pct == 60 and rec.get("ownedGm60") is not None) else (1.0 - owned_hr / (app_util * rev100)) * 100.0
            owned_gms_60.append(own_gm)
            rent_gm: Optional[float] = None
            if live_rent is not None and live_rent > 0:
                rent_gm = float(rec["rentalGm60"]) if (app_util_pct == 60 and rec.get("rentalGm60") is not None) else (1.0 - live_rent / (app_util * rev100)) * 100.0
                rental_gms_60.append(rent_gm)
                rental_gms_70.append((1.0 - live_rent / (cloud_util * rev100)) * 100.0)
                prev_f = fam_best.get(fk)
                if prev_f is None or sh > prev_f[0]:
                    fam_best[fk] = (sh, rent_gm)
            if sh > 0:
                wt_own_num += own_gm * sh
                if rent_gm is not None:
                    wt_rent_num += rent_gm * sh
                wt_inv_rev_num += (sh / rev100)
                wt_den += sh
            be_rents.append(app_util * rev100)
            if hw_key == "b300":
                eff_ratios.append(100.0)
            elif slug in b300_rev_map and b300_rev_map[slug] > 0:
                eff_ratios.append(rev100 / b300_rev_map[slug] * 100.0)

        med_owned_60 = _safe_median(owned_gms_60, min_count=1, digits=1)
        med_rental_60 = _safe_median(rental_gms_60, min_count=1, digits=1)
        wt_owned_60 = round(wt_own_num / wt_den, 1) if wt_den > 0 else med_owned_60
        wt_rental_60 = round(wt_rent_num / wt_den, 1) if (wt_den > 0 and rental_gms_60) else med_rental_60
        med_rental_70 = _safe_median(rental_gms_70, min_count=1, digits=1)
        med_be_rent = _safe_median(be_rents, min_count=1, digits=2)
        wt_be_rent = round(app_util * wt_den / wt_inv_rev_num, 2) if (wt_den > 0 and wt_inv_rev_num > 0) else med_be_rent
        med_eff_vs_b300 = 100.0 if hw_key == "b300" and model_revs else _safe_median(eff_ratios, min_count=1, digits=1)
        fam_cnt = len(fam_best)
        fam_pos_cnt = sum(1 for _, gm in fam_best.values() if gm > 0)

        headline_rental = wt_rental_60 if wt_rental_60 is not None else med_rental_60
        headline_owned = wt_owned_60 if wt_owned_60 is not None else med_owned_60
        headline_be_rent = wt_be_rent if wt_be_rent is not None else med_be_rent

        repricing_pct: Optional[float] = None
        if headline_be_rent is not None and live_rent is not None and live_rent > 0:
            repricing_pct = round((headline_be_rent / live_rent - 1.0) * 100.0, 1)

        pb_live_70: Optional[float] = None
        if live_rent is not None:
            denom_live = (live_rent * cloud_util - opex) * HOURS_PER_MONTH
            if denom_live > 0:
                pb_live_70 = round(capex / denom_live, 1)

        pb_be_70: Optional[float] = None
        unviable_at_be = False
        if headline_be_rent is not None:
            denom_be = (headline_be_rent * cloud_util - opex) * HOURS_PER_MONTH
            if headline_be_rent <= opex or denom_be <= 0:
                pb_be_70 = None
                unviable_at_be = True
            else:
                pb_be_70 = round(capex / denom_be, 1)

        if headline_rental is not None and headline_rental >= 0.0:
            status = "CANNIBALIZER"
            status_zh = "盈利主力 · 蚕食旧卡"
            status_en = "Profitable Cannibalizer"
        elif headline_owned is not None and headline_owned >= 0.0 and (headline_rental is None or headline_rental < 0.0):
            status = "SQUEEZED_TRANSITION"
            status_zh = "逼近盈亏 · 租卡微亏" if (headline_rental is not None and headline_rental > -10.0) else "主力承压 · 被新代蚕食"
            status_en = "Near Breakeven · Rental Negative" if (headline_rental is not None and headline_rental > -10.0) else "Squeezed Transition"
        elif unviable_at_be:
            status = "STRANDED_FRONTIER_INFERENCE"
            status_zh = "前沿推理搁浅 · 击穿运维"
            status_en = "Stranded · Below Opex"
        else:
            status = "STRANDED_FRONTIER_INFERENCE"
            status_zh = "前沿推理搁浅"
            status_en = "Stranded Frontier Inference"

        vintages.append({
            "gpu": gpu,
            "hwKey": hw_key,
            "label": label,
            "liveTier1RentUsdHr": _r(live_rent, 2),
            "liveOrnnUsdHr": _r(live_ornn, 2),
            "ownedCostUsdHr": round(owned_hr, 2),
            "capexUsd": round(capex, 1),
            "fixedOpexUsdHr": round(opex, 2),
            "matchedModelCount": len(model_revs),
            "familyCount": fam_cnt,
            "profitableFamilyCount": fam_pos_cnt,
            "medianOwnedGm60Pct": med_owned_60,
            "medianRentalGm60Pct": med_rental_60,
            "shareWeightedOwnedGm60Pct": wt_owned_60,
            "shareWeightedRentalGm60Pct": wt_rental_60,
            "medianRentalGm70Pct": med_rental_70,
            "medianAppBreakevenRent60UsdHr": med_be_rent,
            "shareWeightedAppBreakevenRent60UsdHr": wt_be_rent,
            "impliedRentRepricingPct": repricing_pct,
            "cloudPaybackAtLive70Months": pb_live_70,
            "cloudPaybackAtAppBreakeven70Months": pb_be_70,
            "unviableAtAppBreakeven": unviable_at_be,
            "revEfficiencyVsB300Pct": med_eff_vs_b300,
            "status": status,
            "statusLabelZh": status_zh,
            "statusLabelEn": status_en,
        })

    return {
        "asOfDate": as_of_date or (b1_desk or {}).get("asOfDate"),
        "utilizationAssumedPct": app_util_pct,
        "cloudPaybackUtilPct": cloud_payback_util_pct,
        "scopeNote": (
            "基于 InferenceX agentic_traces（FP4/FP8 MoE 推理）与 OpenRouter Top-9 开源主力模型定价；"
            "Hopper 在非 FP4 训练/微调仍具残值，但前沿低价推理已被 Blackwell 深度蚕食。"
        ),
        "scopeNoteEn": (
            "Measured on InferenceX agentic_traces (FP4/FP8 MoE inference) and OpenRouter Top-9 open-weight pricing; "
            "Hopper retains residual value for BF16/FP8 training & fine-tuning, but frontier low-price inference is cannibalized by Blackwell."
        ),
        "vintages": vintages,
    }


build_vintage_cannibalization_matrix = build_vintage_cannibalization


# ── D1b / B2 · GPU Term Structure / Forward Curve Counter-Check ───────────────


def _find_value_near_days(
    points: Sequence[Tuple[date, float]],
    target_date: date,
    *,
    min_days: int = 60,
    max_days: int = 120,
) -> Optional[Tuple[str, float]]:
    """Find observation closest to ``target_date - 90d`` within ``[min_days, max_days]``."""
    best: Optional[Tuple[int, str, float]] = None
    for d, val in points:
        gap = (target_date - d).days
        if min_days <= gap <= max_days:
            dist = abs(gap - 90)
            if best is None or dist < best[0]:
                best = (dist, d.isoformat(), val)
    return (best[1], best[2]) if best is not None else None


def build_gpu_term_structure_check(
    b2_basis: Optional[Dict[str, Any]],
    *,
    neocloud_rows: Optional[Sequence[Dict[str, Any]]] = None,
    prices_quotes: Optional[Sequence[Dict[str, Any]]] = None,
    b1_desk: Optional[Dict[str, Any]] = None,
    min_reserved_providers: int = 3,
) -> Dict[str, Any]:
    """Build GPU Term Structure / Forward Curve Counter-Check (D1 & B2 Citadel balance).

    Cross-checks Spot/On-Demand rentals against:
    1. SemiAnalysis window-exempt H100 1Y contract history (``b2Basis.termStructure``)
    2. Live Neocloud 1Y/3Y reserved offers with strict ``n >= 3`` provider gate per GPU

    Deterministic ``counterCheckStatus``:
    - ``scarcity_priced_forward``: 1Y forward rising & backwardation contained (market prices forward scarcity)
    - ``backwardation_deepening``: Spot premium over 1Y forward is wide/widening (spot tight, forward cautious)
    - ``insufficient_reserved_sample``: No valid 1Y forward anchor AND <3 reserved providers per GPU
    """
    ts = (b2_basis or {}).get("termStructure") or {}
    b1_cards = (b1_desk or {}).get("cards") or {}

    # 1. SemiAnalysis 1Y Contract Band (H100 forward curve)
    band_pts: List[Tuple[date, float]] = []
    for row in ts.get("contractBand") or []:
        d = _parse_day(row.get("date"))
        mid = _finite(row.get("mid"))
        if mid is None:
            lo, hi = _finite(row.get("low")), _finite(row.get("high"))
            if lo is not None and hi is not None:
                mid = (lo + hi) / 2.0
        if d is not None and mid is not None and mid > 0:
            band_pts.append((d, mid))
    band_pts.sort(key=lambda x: x[0])

    latest_1y = ts.get("latestContract1y") or {}
    fwd_1y_usd = _finite(latest_1y.get("mid"))
    fwd_1y_date = str(latest_1y.get("date") or "")[:10] or None
    if fwd_1y_usd is None and band_pts:
        fwd_1y_date = band_pts[-1][0].isoformat()
        fwd_1y_usd = band_pts[-1][1]

    fwd_90d_chg: Optional[float] = None
    fwd_90d_base_val: Optional[float] = None
    if fwd_1y_usd is not None and fwd_1y_date and band_pts:
        fwd_d = _parse_day(fwd_1y_date)
        if fwd_d is not None:
            base_pt = _find_value_near_days(band_pts, fwd_d, min_days=60, max_days=125)
            if base_pt is not None and base_pt[1] > 0:
                fwd_90d_base_val = base_pt[1]
                fwd_90d_chg = round((fwd_1y_usd / base_pt[1] - 1.0) * 100.0, 1)

    # 2. Live Tier-1 H100 On-Demand Spot Overlay
    overlay_pts: List[Tuple[date, float]] = []
    for row in ts.get("liveTier1Overlay") or []:
        d = _parse_day(row.get("date"))
        v = _finite(row.get("value"))
        if d is not None and v is not None and v > 0:
            overlay_pts.append((d, v))
    overlay_pts.sort(key=lambda x: x[0])

    spot_usd = _finite(ts.get("liveTier1H100OdUsdHr"))
    spot_date = str(ts.get("liveTier1H100Date") or "")[:10] or None
    if spot_usd is None and overlay_pts:
        spot_date = overlay_pts[-1][0].isoformat()
        spot_usd = overlay_pts[-1][1]
    if spot_usd is None:
        spot_usd = _finite((b1_cards.get("H100") or {}).get("median"))

    spot_90d_chg: Optional[float] = None
    spot_90d_base_val: Optional[float] = None
    if spot_usd is not None and overlay_pts:
        sp_d = _parse_day(spot_date) or overlay_pts[-1][0]
        base_sp = _find_value_near_days(overlay_pts, sp_d, min_days=75, max_days=108)
        if base_sp is not None and base_sp[1] > 0:
            spot_90d_base_val = base_sp[1]
            spot_90d_chg = round((spot_usd / base_sp[1] - 1.0) * 100.0, 1)

    # 3. Neocloud 1Y/3Y Reserved Offers (strict n >= 3 provider gate per GPU)
    reserved_by_gpu_prov: Dict[str, Dict[str, List[float]]] = defaultdict(lambda: defaultdict(list))

    if neocloud_rows:
        # Use latest date per (gpu, provider) for reserved / 1y / 3y kinds
        latest_res_day: Dict[Tuple[str, str], str] = {}
        temp_vals: Dict[Tuple[str, str, str], List[float]] = defaultdict(list)
        for r in neocloud_rows:
            kind = str(r.get("kind") or "").lower()
            if not any(tok in kind for tok in ("reserv", "1y", "3y", "commit")):
                continue
            gpu = str(r.get("series") or "").upper()
            prov = str(r.get("provider") or "").strip().lower()
            day_s = str(r.get("date") or "")[:10]
            px = _finite(r.get("usdPerGpuHour"))
            if gpu in ("H100", "H200", "B200", "B300") and prov and len(day_s) == 10 and px is not None and px > 0:
                if day_s >= latest_res_day.get((gpu, prov), ""):
                    latest_res_day[(gpu, prov)] = day_s
                temp_vals[(gpu, prov, day_s)].append(px)
        for (gpu, prov), day_s in latest_res_day.items():
            reserved_by_gpu_prov[gpu][prov].extend(temp_vals[(gpu, prov, day_s)])

    if prices_quotes:
        for q in prices_quotes:
            mkt = str(q.get("market") or "").lower()
            if "reserv" not in mkt and "1y" not in mkt and "3y" not in mkt:
                continue
            gpu = str(q.get("card_id") or q.get("card") or "").split()[0].upper()
            prov = str(q.get("provider_id") or q.get("provider") or "").strip().lower()
            px = _finite(q.get("usd_per_gpu_hour"))
            if gpu in ("H100", "H200", "B200", "B300") and prov and px is not None and px > 0:
                reserved_by_gpu_prov[gpu][prov].append(px)

    reserved_panel: Dict[str, Dict[str, Any]] = {}
    qualifying_gpus: List[str] = []
    for gpu in ("B300", "B200", "H200", "H100"):
        prov_map = reserved_by_gpu_prov.get(gpu) or {}
        prov_medians = {p: float(statistics.median(vs)) for p, vs in prov_map.items() if vs}
        n_prov = len(prov_medians)
        passes = n_prov >= min_reserved_providers
        res_med = round(float(statistics.median(prov_medians.values())), 2) if passes else None
        sp_gpu = _finite((b1_cards.get(gpu) or {}).get("median"))
        bk_usd = round(sp_gpu - res_med, 2) if (passes and res_med is not None and sp_gpu is not None) else None
        bk_pct = (
            round((sp_gpu / res_med - 1.0) * 100.0, 1)
            if (passes and res_med is not None and res_med > 0 and sp_gpu is not None)
            else None
        )
        if passes:
            qualifying_gpus.append(gpu)
        reserved_panel[gpu] = {
            "providerCount": n_prov,
            "passesGate": passes,
            "insufficientSample": not passes,
            "reservedMedianUsdHr": res_med,
            "spotTier1UsdHr": _r(sp_gpu, 2),
            "backwardationUsdHr": bk_usd,
            "backwardationPct": bk_pct,
        }

    # If SemiAnalysis 1Y anchor is missing but a Neocloud reserved GPU passes n>=3 gate, fall back to it
    anchor_source = "semianalysis_1y_contract_h100"
    if (spot_usd is None or fwd_1y_usd is None) and qualifying_gpus:
        lead_gpu = qualifying_gpus[0]
        lead = reserved_panel[lead_gpu]
        fwd_1y_usd = lead["reservedMedianUsdHr"]
        spot_usd = lead["spotTier1UsdHr"]
        anchor_source = f"neocloud_reserved_{lead_gpu.lower()}"

    backwardation_usd: Optional[float] = None
    backwardation_pct: Optional[float] = None
    od_to_1y_ratio: Optional[float] = None
    backwardation_90d_chg_pp: Optional[float] = None

    if spot_usd is not None and fwd_1y_usd is not None and fwd_1y_usd > 0:
        backwardation_usd = round(spot_usd - fwd_1y_usd, 3)
        backwardation_pct = round((spot_usd / fwd_1y_usd - 1.0) * 100.0, 1)
        od_to_1y_ratio = round(spot_usd / fwd_1y_usd, 3)
        if spot_90d_base_val and fwd_90d_base_val and fwd_90d_base_val > 0:
            prior_bk_pct = (spot_90d_base_val / fwd_90d_base_val - 1.0) * 100.0
            backwardation_90d_chg_pp = round(backwardation_pct - prior_bk_pct, 1)

    # 4. Deterministic counterCheckStatus
    if spot_usd is None or fwd_1y_usd is None:
        status = "insufficient_reserved_sample"
        label_zh = "远期样本不足 (n<3)"
        label_en = "Insufficient Reserved Sample (n<3)"
        tone = "neutral"
        reading_zh = "缺少 SemiAnalysis 1Y 合约锚点且 Neocloud 保留价样本不足 3 家，暂不判定远期曲线。"
        reading_en = "No SemiAnalysis 1Y anchor and <3 Neocloud reserved providers per GPU; forward curve check deferred."
    else:
        spot_minus_fwd_pp = (
            (spot_90d_chg - fwd_90d_chg)
            if (spot_90d_chg is not None and fwd_90d_chg is not None)
            else None
        )
        deepening = (
            backwardation_pct is not None
            and backwardation_pct > 0.0
            and (
                (backwardation_90d_chg_pp is not None and backwardation_90d_chg_pp >= 10.0)
                or (spot_minus_fwd_pp is not None and spot_minus_fwd_pp >= 10.0)
                or (backwardation_pct >= 35.0 and (fwd_90d_chg is None or fwd_90d_chg < 10.0))
            )
        )
        if deepening:
            status = "backwardation_deepening"
            label_zh = "现货溢价扩大 · 远期偏谨慎"
            label_en = "Backwardation Deepening · Forward Cautious"
            tone = "watch"
            fwd_txt = f"{fwd_90d_chg:+.1f}%" if fwd_90d_chg is not None else "N/A"
            sp_txt = f"{spot_90d_chg:+.1f}%" if spot_90d_chg is not None else "N/A"
            reading_zh = (
                f"H100 现货 ${spot_usd:.2f} vs 1 年合约 ${fwd_1y_usd:.2f}（现货较长约溢价 {backwardation_pct:+.1f}%）；"
                f"现货近90天 {sp_txt} 远强于 1 年合约近90天 {fwd_txt}，印证短期紧缺但远期定价仍克制。"
            )
            reading_en = (
                f"H100 spot ${spot_usd:.2f} vs 1Y contract ${fwd_1y_usd:.2f} (backwardation {backwardation_pct:+.1f}%); "
                f"spot 90D {sp_txt} outpaced 1Y forward 90D {fwd_txt} — near-term tight, forward cautious."
            )
        elif fwd_90d_chg is not None and fwd_90d_chg >= 0.0:
            status = "scarcity_priced_forward"
            label_zh = "远期曲线定价紧缺"
            label_en = "Scarcity Priced Forward"
            tone = "positive"
            sp_txt = f"{spot_90d_chg:+.1f}%" if spot_90d_chg is not None else "N/A"
            reading_zh = (
                f"1Y合约 ${fwd_1y_usd:.2f}（90D {fwd_90d_chg:+.1f}%）与现货 ${spot_usd:.2f}（90D {sp_txt}）同步走强，"
                f"远期市场正在定价跨季算力稀缺，为长期需求提供多头支撑信号。"
            )
            reading_en = (
                f"1Y forward ${fwd_1y_usd:.2f} (90D {fwd_90d_chg:+.1f}%) tracks spot ${spot_usd:.2f} (90D {sp_txt}) higher, "
                f"pricing multi-quarter scarcity into forward commitments as a bullish demand signal."
            )
        else:
            status = "backwardation_deepening"
            label_zh = "远期合约走弱 · 曲线贴水"
            label_en = "Forward Softening · Curve Discount"
            tone = "watch"
            fwd_txt = f"{fwd_90d_chg:+.1f}%" if fwd_90d_chg is not None else "N/A"
            reading_zh = (
                f"1Y合约 ${fwd_1y_usd:.2f}（90D {fwd_txt}）相对现货 ${spot_usd:.2f} 呈贴水（{backwardation_pct:+.1f}%）。"
            )
            reading_en = (
                f"1Y forward ${fwd_1y_usd:.2f} (90D {fwd_txt}) trades at a discount ({backwardation_pct:+.1f}%) vs spot ${spot_usd:.2f}."
            )

    return {
        "anchorSource": anchor_source,
        "spotDate": spot_date,
        "forward1yDate": fwd_1y_date,
        "spotUsdHr": _r(spot_usd, 3),
        "forward1yUsdHr": _r(fwd_1y_usd, 3),
        "backwardationUsdHr": backwardation_usd,
        "backwardationPct": backwardation_pct,
        "odTo1yRatio": od_to_1y_ratio,
        "forward90dChangePct": fwd_90d_chg,
        "spot90dChangePct": spot_90d_chg,
        "backwardation90dChangePp": backwardation_90d_chg_pp,
        "counterCheckStatus": status,
        "statusLabelZh": label_zh,
        "statusLabelEn": label_en,
        "tone": tone,
        "readingZh": reading_zh,
        "readingEn": reading_en,
        "neocloudReserved": {
            "minProvidersGate": min_reserved_providers,
            "qualifyingGpuCount": len(qualifying_gpus),
            "qualifyingGpus": qualifying_gpus,
            "byGpu": reserved_panel,
        },
        "caveatZh": "1Y 远期主锚来自 SemiAnalysis 公开 H100 1Y 合约区间（非付费 Silicon Data 1y1y 曲线）；Neocloud 保留价单卡严格执行 n≥3 供应商门禁。",
        "caveatEn": "Primary 1Y anchor uses SemiAnalysis public H100 1Y contract band (not paid Silicon Data 1y1y); Neocloud reserved quotes require n>=3 providers per GPU.",
    }


# ── D1 · Dual-Horizon Cycle Compass (Short 0-2Q vs Long 3-8Q) ─────────────────


def build_dual_horizon_compass(
    *,
    line_a: Optional[Dict[str, Any]] = None,
    line_b: Optional[Dict[str, Any]] = None,
    line_c: Optional[Dict[str, Any]] = None,
    summary: Optional[Dict[str, Any]] = None,
    grid_starts_momentum: Optional[Dict[str, Any]] = None,
    depreciation_cliff: Optional[Dict[str, Any]] = None,
    forward_curve_counter_check: Optional[Dict[str, Any]] = None,
    neocloud_rows: Optional[Sequence[Dict[str, Any]]] = None,
    prices_quotes: Optional[Sequence[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Build ``summary.dualHorizon`` read-only synthesis layer (NEVER mutates inputs/clocks).

    Exact Schema v5 regime enum:
    ``ALIGNED_EXPANSION`` | ``DISSONANT_AIR_POCKET_WATCH`` |
    ``DISSONANT_BOTTOMING_RECOVERY`` | ``ALIGNED_CONTRACTION`` | ``TRANSITIONAL_MIXED``.
    """
    la = line_a or {}
    lb = line_b or {}
    lc = line_c or {}
    sm = summary or {}
    gsm = grid_starts_momentum if grid_starts_momentum is not None else (la.get("gridStartsMomentum") or {})
    cliff = depreciation_cliff if depreciation_cliff is not None else (lb.get("depreciationCliff") or {})

    # ── Short Horizon (0-2Q) Signals ──────────────────────────────────────────
    short_signals: List[Dict[str, Any]] = []

    # S1_SUPPLY_EXEC
    tw_seq = _finite(((la.get("taiwanSupplyChain") or {}).get("summary") or {}).get("fourLinkMedianSeq3m3mPct"))
    inv_red = _finite(((la.get("secSupplyChain") or {}).get("inventoryTab") or {}).get("digestionRedCount"))
    if tw_seq is not None or inv_red is not None:
        red_i = int(inv_red) if inv_red is not None else 0
        if tw_seq is not None and tw_seq >= 5.0 and red_i == 0:
            s1_score = 1
        elif (tw_seq is not None and tw_seq < -5.0) or red_i >= 2:
            s1_score = -1
        else:
            s1_score = 0
        seq_txt = f"{tw_seq:+.1f}%" if tw_seq is not None else "N/A"
        short_signals.append({
            "id": "S1_SUPPLY_EXEC",
            "labelZh": "上游交付与库存",
            "labelEn": "Supply Execution & Inv",
            "score": s1_score,
            "reading": f"台系近3月环比 {seq_txt} · 红灯{red_i}家",
            "readingEn": f"TW 3M/3M {seq_txt} · {red_i} inv red flags",
            "anchor": "section-a1",
        })
    else:
        short_signals.append({
            "id": "S1_SUPPLY_EXEC",
            "labelZh": "上游交付与库存",
            "labelEn": "Supply Execution & Inv",
            "score": None,
            "reading": "暂无上游数据",
            "readingEn": "Supply data unavailable",
            "anchor": "section-a1",
        })

    # S2_RENT_SPOT (B200 Tier-1 30D + Ornn B200 30D + crossLayerDivergent)
    b1_b200 = ((lb.get("b1PricingDesk") or {}).get("cards") or {}).get("B200") or {}
    b2_b200 = ((lb.get("b2Basis") or {}).get("byGpu") or {}).get("B200") or {}
    supply_panels = (
        ((((sm.get("thesis") or {}).get("clocks") or {}).get("supply") or {}).get("metrics") or {}).get("frontierPanels")
        or {}
    )
    tier1_30d = _finite(b1_b200.get("change30dPct"))
    ornn_30d = _finite(b2_b200.get("ornnChange30dPct"))
    if ornn_30d is None:
        ornn_30d = _finite((supply_panels.get("ornn:B200") or {}).get("change30dPct"))
    cross_div = bool(b2_b200.get("crossLayerDivergent"))

    if tier1_30d is not None and ornn_30d is not None:
        if tier1_30d <= -5.0 and ornn_30d <= -5.0:
            s2_score = -1
        elif tier1_30d >= -3.0 and ornn_30d >= -3.0 and not cross_div:
            s2_score = 1
        else:
            s2_score = 0
        t1_txt = "0.0%" if abs(tier1_30d) < 0.05 else f"{tier1_30d:+.1f}%"
        ornn_txt = "0.0%" if abs(ornn_30d) < 0.05 else f"{ornn_30d:+.1f}%"
        short_signals.append({
            "id": "S2_RENT_SPOT",
            "labelZh": "B200 现货与成交",
            "labelEn": "B200 Spot & Realized",
            "score": s2_score,
            "reading": f"B200 头部云挂牌30天 {t1_txt} vs 实成交30天 {ornn_txt}",
            "readingEn": f"B200 Tier-1 list 30D {t1_txt} vs Ornn 30D {ornn_txt}",
            "anchor": "section-b2",
        })
    else:
        short_signals.append({
            "id": "S2_RENT_SPOT",
            "labelZh": "B200 现货与成交",
            "labelEn": "B200 Spot & Realized",
            "score": None,
            "reading": "暂无 B200 30D 价差数据",
            "readingEn": "B200 30D rent data unavailable",
            "anchor": "section-b2",
        })

    # S3_AVAIL_TIGHT (frontier cards H100/H200/B200/B300 median consensusPct)
    avail_cards = ((lb.get("b3Availability") or {}).get("availability") or {}).get("cards") or []
    frontier_avails = [
        _finite(c.get("consensusPct"))
        for c in avail_cards
        if str(c.get("gpu") or "").upper() in ("H100", "H200", "B200", "B300")
    ]
    med_avail = _safe_median(frontier_avails, min_count=1, digits=1)
    if med_avail is not None:
        if med_avail < 55.0:
            s3_score = 1
        elif med_avail > 75.0:
            s3_score = -1
        else:
            s3_score = 0
        short_signals.append({
            "id": "S3_AVAIL_TIGHT",
            "labelZh": "4主力卡实时有卡率",
            "labelEn": "4-GPU Availability (H100-B300)",
            "score": s3_score,
            "reading": f"4主力卡有卡率中位 (H100–B300) {med_avail:.1f}%",
            "readingEn": f"4-GPU avail median (H100-B300) {med_avail:.1f}%",
            "anchor": "section-b3",
        })
    else:
        short_signals.append({
            "id": "S3_AVAIL_TIGHT",
            "labelZh": "前沿卡实时有卡率",
            "labelEn": "Frontier GPU Availability",
            "score": None,
            "reading": "暂无有卡率数据",
            "readingEn": "Availability data unavailable",
            "anchor": "section-b3",
        })

    # S4_TOKEN_FLOW (OpenRouter 4W volume growth)
    vol_4w = _finite((lc.get("c3SpendBarbell") or {}).get("volume4wVsPrior4wPct"))
    if vol_4w is not None:
        if vol_4w >= 5.0:
            s4_score = 1
        elif vol_4w < -5.0:
            s4_score = -1
        else:
            s4_score = 0
        short_signals.append({
            "id": "S4_TOKEN_FLOW",
            "labelZh": "公开路由 Token 流量",
            "labelEn": "OpenRouter Token Flow",
            "score": s4_score,
            "reading": f"OpenRouter 近4周 {vol_4w:+.1f}%",
            "readingEn": f"OpenRouter 4W volume {vol_4w:+.1f}%",
            "anchor": "section-c3",
        })
    else:
        short_signals.append({
            "id": "S4_TOKEN_FLOW",
            "labelZh": "公开路由 Token 流量",
            "labelEn": "OpenRouter Token Flow",
            "score": None,
            "reading": "暂无 Token 流量数据",
            "readingEn": "Token flow data unavailable",
            "anchor": "section-c3",
        })

    # ── Long Horizon (3-8Q) Signals ───────────────────────────────────────────
    long_signals: List[Dict[str, Any]] = []

    # L1_STARTS_GRID (Census PROFCONS/PRPWRCONS 2nd derivative + Epoch fixed-Q drift)
    census_m = gsm.get("censusMomentum") or {}
    office_m = census_m.get("office") or {}
    power_m = census_m.get("power") or {}
    epoch_d = gsm.get("epochDrift") or {}
    off_acc = _finite(office_m.get("accel3m3mPp"))
    off_decel = int(office_m.get("decelStreakMonths") or 0) if office_m.get("latestMonth") else None
    pwr_decel = int(power_m.get("decelStreakMonths") or 0) if power_m.get("latestMonth") else None
    ep_max_neg = _finite(epoch_d.get("maxNegativeQuarterDeltaGw"))
    ep_warmup = bool(epoch_d.get("isWarmup", True))
    top_slip = next(
        (e for e in (epoch_d.get("campusEvents") or []) if e.get("kind") == "SLIPPED"),
        None,
    )

    if off_acc is not None or ep_max_neg is not None:
        both_decel = (off_decel is not None and off_decel >= 2) and (pwr_decel is not None and pwr_decel >= 2)
        severe_epoch_slip = ep_max_neg is not None and ep_max_neg <= -1.5 and (not ep_warmup)
        if (off_acc is not None and off_acc <= -3.0) or both_decel or severe_epoch_slip:
            l1_score = -1
        elif (
            off_acc is not None
            and off_acc > 0.0
            and (off_decel is None or off_decel == 0)
            and (ep_max_neg is None or ep_max_neg >= -0.5)
        ):
            l1_score = 1
        else:
            l1_score = 0

        slip_note_zh = ""
        slip_note_en = ""
        if top_slip and _finite(top_slip.get("deltaTargetItMw")) is not None:
            gw_v = float(top_slip["deltaTargetItMw"]) / 1000.0
            slip_note_zh = f" · Epoch {gw_v:+.2f}GW"
            slip_note_en = f" · Epoch {gw_v:+.2f}GW"
        elif ep_max_neg is not None and ep_max_neg < 0:
            slip_note_zh = f" · Epoch {ep_max_neg:+.2f}GW"
            slip_note_en = f" · Epoch {ep_max_neg:+.2f}GW"

        long_signals.append({
            "id": "L1_STARTS_GRID",
            "labelZh": "土建增速放缓与并网排期",
            "labelEn": "Construction Momentum & Grid",
            "score": l1_score,
            "reading": f"美办公/IDC土建 月环比增速连缓 {off_decel or 0}月 · 电力连缓 {pwr_decel or 0}月{slip_note_zh}",
            "readingEn": f"US office/IDC MoM growth slowed {off_decel or 0}m · power slowed {pwr_decel or 0}m{slip_note_en}",
            "anchor": "section-a3",
        })
    else:
        long_signals.append({
            "id": "L1_STARTS_GRID",
            "labelZh": "土建增速放缓与并网排期",
            "labelEn": "Construction Momentum & Grid",
            "score": None,
            "reading": "暂无土建与并网数据",
            "readingEn": "Construction & grid data unavailable",
            "anchor": "section-a3",
        })

    # L2_CAPEX_FCF (Big-4 TTM CAPEX/OCF + latest-quarter negative econ FCF count + guidance direction)
    b45 = lb.get("b4b5Hyperscaler") or {}
    big4_ttm = b45.get("big4ExOrclTtm") or {}
    capex_ocf = _finite(big4_ttm.get("capexToOcfPct"))
    fins = b45.get("financials") or []
    big4_fins = [f for f in fins if str(f.get("ticker") or "").upper() in BIG4_TICKERS and f.get("calendarQuarter")]
    neg_fcf_count = 0
    if big4_fins:
        latest_b4_q = max((str(f["calendarQuarter"]) for f in big4_fins), key=_quarter_sort_key)
        for f in big4_fins:
            if str(f["calendarQuarter"]) == latest_b4_q:
                efcf = _finite(f.get("econFcfUsdB"))
                if efcf is not None and efcf < 0.0:
                    neg_fcf_count += 1
    up_cnt = 0
    down_cnt = 0
    for g in b45.get("guidance") or []:
        lo, hi = _finite(g.get("low")), _finite(g.get("high"))
        plo, phi = _finite(g.get("prevLow")), _finite(g.get("prevHigh"))
        if lo is not None and hi is not None and plo is not None and phi is not None:
            mid = (lo + hi) / 2.0
            pmid = (plo + phi) / 2.0
            if mid > pmid:
                up_cnt += 1
            elif mid < pmid:
                down_cnt += 1

    if capex_ocf is not None:
        if (capex_ocf >= 90.0 and neg_fcf_count >= 3) or (down_cnt > up_cnt):
            l2_score = -1
        elif up_cnt >= 2 and down_cnt == 0 and capex_ocf < 85.0:
            l2_score = 1
        else:
            l2_score = 0
        long_signals.append({
            "id": "L2_CAPEX_FCF",
            "labelZh": "云巨头现金流与指引",
            "labelEn": "Hyperscaler CAPEX & FCF",
            "score": l2_score,
            "reading": f"四大云厂开支÷现金流 {capex_ocf:.1f}% · {neg_fcf_count}/4 家单季现金流转负",
            "readingEn": f"Big-4 CAPEX/OCF {capex_ocf:.1f}% · {neg_fcf_count}/4 neg Q FCF",
            "anchor": "section-b4",
        })
    else:
        long_signals.append({
            "id": "L2_CAPEX_FCF",
            "labelZh": "云巨头现金流与指引",
            "labelEn": "Hyperscaler CAPEX & FCF",
            "score": None,
            "reading": "暂无云巨头现金流数据",
            "readingEn": "Hyperscaler FCF data unavailable",
            "anchor": "section-b4",
        })

    # L3_DA_CLIFF (Big-5 anchor CAPEX/D&A + FY28 5Y D&A vs TTM multiple)
    big5_cliff = ((cliff.get("groups") or {}).get("big5") or {})
    cap_da_x = _finite(big5_cliff.get("anchorCapexToDaX"))
    if cap_da_x is None:
        obs = big5_cliff.get("observedQuarters") or []
        if obs:
            cap_da_x = _finite(obs[-1].get("capexToDaX"))
    gp_5y = (
        (((big5_cliff.get("paths") or {}).get("guidance_plateau") or {}).get("byLifeYears") or {}).get("5")
        or {}
    )
    fy28_5y = _finite(gp_5y.get("fy28UsdB"))
    fy28_mult = _finite(gp_5y.get("fy28VsTtmMultiple"))
    if fy28_mult is None and fy28_5y is not None:
        ttm_da = _finite(big5_cliff.get("ttmDaUsdB"))
        if ttm_da and ttm_da > 0:
            fy28_mult = fy28_5y / ttm_da

    if cap_da_x is not None and fy28_5y is not None and fy28_mult is not None:
        if cap_da_x >= 4.0 and fy28_mult >= 2.0:
            l3_score = -1
        elif cap_da_x < 3.0 and fy28_mult < 1.5:
            l3_score = 1
        else:
            l3_score = 0
        long_signals.append({
            "id": "L3_DA_CLIFF",
            "labelZh": "五大云厂折旧悬崖",
            "labelEn": "Big-5 D&A Cliff",
            "score": l3_score,
            "reading": f"五大云厂开支是折旧 {cap_da_x:.2f}倍 · 2028年折旧 ${fy28_5y:.0f}B",
            "readingEn": f"Big-5 CAPEX/D&A {cap_da_x:.2f}x · FY28 5Y D&A ${fy28_5y:.0f}B",
            "anchor": "section-b4",
        })
    else:
        long_signals.append({
            "id": "L3_DA_CLIFF",
            "labelZh": "Big-5 折旧悬崖",
            "labelEn": "Big-5 D&A Cliff",
            "score": None,
            "reading": "暂无折旧悬崖测算",
            "readingEn": "D&A cliff projection unavailable",
            "anchor": "section-b4",
        })

    # L4_CREDIT_LEV (B6 credit regime + CRWV CAPEX/OCF)
    b6 = lb.get("b6Credit") or {}
    cred_code = str((b6.get("regime") or {}).get("code") or "").lower() or None
    ccc_d90 = _finite(((b6.get("spreads") or {}).get("ccc") or {}).get("delta90dBps"))
    peers = (b6.get("neocloudDebt") or {}).get("peers") or []
    crwv_peer = next((p for p in peers if str(p.get("ticker") or "").upper() == "CRWV"), None)
    crwv_x = _finite((crwv_peer or {}).get("capexToOcfX"))

    if cred_code is not None:
        if cred_code == "tightening" or (cred_code == "watch" and crwv_x is not None and crwv_x >= 3.5):
            l4_score = -1
        elif cred_code == "benign" and (crwv_x is None or crwv_x < 2.5):
            l4_score = 1
        else:
            l4_score = 0
        ccc_txt = f"{ccc_d90:+.0f}基点" if ccc_d90 is not None else cred_code
        ccc_txt_en = f"{ccc_d90:+.0f}bps" if ccc_d90 is not None else cred_code
        crwv_txt = f" · CoreWeave 杠杆 {crwv_x:.2f}倍" if crwv_x is not None else ""
        crwv_txt_en = f" · CRWV {crwv_x:.2f}x" if crwv_x is not None else ""
        long_signals.append({
            "id": "L4_CREDIT_LEV",
            "labelZh": "边际信用与算力杠杆",
            "labelEn": "Marginal Credit & Leverage",
            "score": l4_score,
            "reading": f"高风险信用利差近90天 {ccc_txt}{crwv_txt}",
            "readingEn": f"CCC OAS 90D {ccc_txt_en}{crwv_txt_en}",
            "anchor": "section-b6",
        })
    else:
        long_signals.append({
            "id": "L4_CREDIT_LEV",
            "labelZh": "边际信用与算力杠杆",
            "labelEn": "Marginal Credit & Leverage",
            "score": None,
            "reading": "暂无信用利差数据",
            "readingEn": "Credit spread data unavailable",
            "anchor": "section-b6",
        })

    # ── Score Aggregation & Four-Quadrant Regime ──────────────────────────────
    short_valid = [s["score"] for s in short_signals if s["score"] is not None]
    long_valid = [s["score"] for s in long_signals if s["score"] is not None]
    short_score = sum(short_valid)
    long_score = sum(long_valid)
    insufficient = len(short_valid) < 3 or len(long_valid) < 3

    if len(short_valid) < 3:
        s_state, s_zh, s_en = "MIXED_NEUTRAL", "数据不足", "Insufficient Signals"
    elif short_score >= 2:
        s_state, s_zh, s_en = "TIGHT_EXPANDING", "偏紧扩张", "Tight & Expanding"
    elif short_score <= -2:
        s_state, s_zh, s_en = "SOFTENING", "现货走弱", "Spot Softening"
    else:
        s_state, s_zh, s_en = "MIXED_NEUTRAL", "分化拉锯", "Mixed / Neutral"

    if len(long_valid) < 3:
        l_state, l_zh, l_en = "CAUTIOUS", "数据不足", "Insufficient Signals"
    elif long_score >= 2:
        l_state, l_zh, l_en = "EXPANSIVE", "远期健康", "Long-Horizon Expansive"
    elif long_score <= -2:
        l_state, l_zh, l_en = "STRAINED", "远期承压", "Long-Horizon Strained"
    else:
        l_state, l_zh, l_en = "CAUTIOUS", "远期分化", "Long-Horizon Cautious"

    if insufficient:
        regime = "TRANSITIONAL_MIXED"
        r_zh = "双期拉锯 · 过渡观察"
        r_en = "Transitional · Mixed"
        tone = "neutral"
    elif s_state == "TIGHT_EXPANDING" and l_state == "EXPANSIVE":
        regime = "ALIGNED_EXPANSION"
        r_zh = "双期共振 · 景气扩张"
        r_en = "Aligned · Expansion"
        tone = "positive"
    elif (s_state == "TIGHT_EXPANDING" or (s_state == "MIXED_NEUTRAL" and short_score >= 1)) and l_state == "STRAINED":
        regime = "DISSONANT_AIR_POCKET_WATCH"
        r_zh = "短紧长压 · 谨防空窗"
        r_en = "Tight Near-Term · Strained Long-Term"
        tone = "danger"
    elif s_state == "SOFTENING" and l_state == "EXPANSIVE":
        regime = "DISSONANT_BOTTOMING_RECOVERY"
        r_zh = "短弱长强 · 筑底修复"
        r_en = "Dissonant · Early Recovery"
        tone = "watch"
    elif s_state == "SOFTENING" and l_state in ("STRAINED", "CAUTIOUS"):
        regime = "ALIGNED_CONTRACTION"
        r_zh = "双期共振 · 周期下行"
        r_en = "Aligned · Contraction"
        tone = "danger"
    else:
        regime = "TRANSITIONAL_MIXED"
        r_zh = "双期拉锯 · 过渡观察"
        r_en = "Transitional · Mixed"
        tone = "neutral"

    headline_map = {
        "ALIGNED_EXPANSION": (
            f"短期 0–2Q 现货交付偏紧（{short_score:+d}/{len(short_valid)}），长期 3–8Q 资本开支与融资同步健康（{long_score:+d}/{len(long_valid)}）。",
            f"Near-term 0-2Q spot/execution is tight ({short_score:+d}/{len(short_valid)}) and 3-8Q capital cycle conditions remain supportive ({long_score:+d}/{len(long_valid)}).",
        ),
        "DISSONANT_AIR_POCKET_WATCH": (
            f"短期 0–2Q 现货与交付仍偏紧（{short_score:+d}/{len(short_valid)}），但 3–8Q 现金流、折旧悬崖、信用与土建增速放缓全面承压（{long_score:+d}/{len(long_valid)}）。",
            f"Near-term 0-2Q spot/execution remains tight ({short_score:+d}/{len(short_valid)}), while 3-8Q cash burn, D&A cliff, credit, and slowing construction starts flash red ({long_score:+d}/{len(long_valid)}).",
        ),
        "DISSONANT_BOTTOMING_RECOVERY": (
            f"短期 0–2Q 现货仍在消化走弱（{short_score:+d}/{len(short_valid)}），但 3–8Q 远期开工、现金流与融资环境已率先改善（{long_score:+d}/{len(long_valid)}）。",
            f"Near-term 0-2Q spot pricing is still digesting ({short_score:+d}/{len(short_valid)}), while 3-8Q starts, cash flows, and credit are already improving ({long_score:+d}/{len(long_valid)}).",
        ),
        "ALIGNED_CONTRACTION": (
            f"短期 0–2Q 现货走弱（{short_score:+d}/{len(short_valid)}）与 3–8Q 远期资本周期承压（{long_score:+d}/{len(long_valid)}）共振下行。",
            f"Near-term 0-2Q spot softness ({short_score:+d}/{len(short_valid)}) aligns with 3-8Q capital-cycle strain ({long_score:+d}/{len(long_valid)}).",
        ),
        "TRANSITIONAL_MIXED": (
            f"短期 0–2Q（{short_score:+d}/{len(short_valid)}）与长期 3–8Q（{long_score:+d}/{len(long_valid)}）信号分化拉锯，维持过渡观察。",
            f"Near-term 0-2Q ({short_score:+d}/{len(short_valid)}) and 3-8Q ({long_score:+d}/{len(long_valid)}) signals remain mixed; monitor for directional break.",
        ),
    }
    headline_zh, headline_en = headline_map[regime]

    counter_check = (
        forward_curve_counter_check
        if forward_curve_counter_check is not None
        else build_gpu_term_structure_check(
            lb.get("b2Basis"),
            neocloud_rows=neocloud_rows,
            prices_quotes=prices_quotes,
            b1_desk=lb.get("b1PricingDesk"),
        )
    )

    return {
        "regime": regime,
        "regimeLabelZh": r_zh,
        "regimeLabelEn": r_en,
        "tone": tone,
        "insufficientSignals": insufficient,
        "headlineZh": headline_zh,
        "headlineEn": headline_en,
        "shortHorizon": {
            "state": s_state,
            "labelZh": s_zh,
            "labelEn": s_en,
            "score": short_score,
            "maxScore": 4,
            "validCount": len(short_valid),
            "signals": short_signals,
        },
        "longHorizon": {
            "state": l_state,
            "labelZh": l_zh,
            "labelEn": l_en,
            "score": long_score,
            "maxScore": 4,
            "validCount": len(long_valid),
            "signals": long_signals,
        },
        "forwardCurveCounterCheck": counter_check,
    }


evaluate_dual_horizon_compass = build_dual_horizon_compass


__all__ = [
    "BIG4_TICKERS",
    "BIG5_TICKERS",
    "DEFAULT_EPOCH_ARCHIVE_DIR",
    "DEFAULT_GAAP_SERVER_LIFE_Y",
    "EQUIPMENT_BUCKETS",
    "RPO_ACTIONABLE_TICKERS",
    "RPO_NEVER_TICKERS",
    "VOLUME_GROUP_TICKERS",
    "build_a4_bullwhip_tab",
    "build_depreciation_cliff",
    "build_dual_horizon_compass",
    "build_gpu_term_structure_check",
    "build_grid_starts_momentum",
    "build_vintage_cannibalization",
    "build_vintage_cannibalization_matrix",
    "compute_big5_depreciation_cliff",
    "compute_census_second_derivative",
    "compute_epoch_dc_drift",
    "compute_equipment_bullwhip",
    "evaluate_dual_horizon_compass",
]
