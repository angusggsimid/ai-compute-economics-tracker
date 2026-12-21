#!/usr/bin/env python3
"""Fetch official OpenRouter model prices and maintain a self-healing local price ledger.

Primary source (zero-auth, free):
- GET https://openrouter.ai/api/v1/models

Outputs (both written atomically):
- tracker_data/backfills/openrouter_price_ledger.json
    Change-point compressed 5-element ledger [date, in_1m, out_1m, cache_read_1m, cache_write_1m],
    bootstrapped once from local raw snapshots (tracker_snapshots/market_facts/*openrouter-models*.json)
    plus frozen historical records from openrouter_active_price_history.json (preserving discontinued
    models with presentNow=false).
- tracker_data/backfills/openrouter_active_price_history.json
    Backward-compatible artifact with bare-first aliases, currentModels (incl. inputCacheReadUsdPer1m
    and inputCacheWriteUsdPer1m), and 3-element (in/out) change-point history.

jvrck/openrouterlist is strictly an optional non-blocking bootstrap fallback when no local ledger
or prior history exists.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen


try:  # 直接执行（sys.path[0]=scripts/）与作为包导入（scripts.xxx）两种模式都要能用
    from net_retry import retry_call
except ImportError:  # pragma: no cover
    from scripts.net_retry import retry_call

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = ROOT / "tracker_data" / "backfills" / "openrouter_active_price_history.json"
LEDGER_PATH = ROOT / "tracker_data" / "backfills" / "openrouter_price_ledger.json"
SNAPSHOT_DIR = ROOT / "tracker_snapshots" / "market_facts"
MODELS_URL = "https://openrouter.ai/api/v1/models"
HISTORY_URL = "https://raw.githubusercontent.com/jvrck/openrouterlist/main/data/history/prices.json"
SNAPSHOT_DATE_RE = re.compile(r"^(\d{4})-?(\d{2})-?(\d{2})t", re.IGNORECASE)


def _fetch(url: str) -> tuple[dict[str, Any], bytes]:
    # 瞬时故障重试（阻塞源：一次抖动会让整条流水线变红）
    def once() -> tuple[dict[str, Any], bytes]:
        request = Request(url, headers={"User-Agent": "AIComputeEconomicsTracker/1.0"})
        with urlopen(request, timeout=45) as response:
            raw = response.read()
            return json.loads(raw), raw

    return retry_call(once, label=f"GET {url[:60]}")


def _per_million(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if parsed < 0:
        return None
    return round(parsed * 1_000_000, 8)


def _variant_rank(model_id: str) -> int:
    if ":" not in model_id:
        return 0
    if not model_id.endswith(":free"):
        return 1
    return 2


def _set_alias_bare_first(aliases: dict[str, str], slug: str, model_id: str) -> None:
    """Bare models (':' not in model_id) ALWAYS win aliases[canonical_slug]."""
    if not slug or not model_id:
        return
    existing = aliases.get(slug)
    if existing is None:
        aliases[slug] = model_id
        return
    new_rank = _variant_rank(model_id)
    old_rank = _variant_rank(existing)
    if new_rank < old_rank:
        aliases[slug] = model_id
    elif new_rank == old_rank and new_rank == 0:
        # Both bare: prefer latest/explicit mapping (exact self-id beats canonical redirect)
        if existing != slug:
            aliases[slug] = model_id


def _extract_models_and_aliases(
    models_list: list[dict[str, Any]],
) -> tuple[dict[str, str], dict[str, dict[str, Any]]]:
    """Build bare-first aliases and currentModels (with cache read/write pricing)."""
    aliases: dict[str, str] = {}
    current: dict[str, dict[str, Any]] = {}

    # Pass 1: bare models first so variants (:batch/:tee/:extended/:exacto/:free) can never overwrite.
    ordered = sorted(
        (m for m in models_list if isinstance(m, dict) and m.get("id")),
        key=lambda m: _variant_rank(str(m["id"])),
    )
    for model in ordered:
        model_id = str(model["id"])
        canonical_slug = model.get("canonical_slug")
        aliases[model_id] = model_id
        if canonical_slug:
            _set_alias_bare_first(aliases, str(canonical_slug), model_id)
        pricing = model.get("pricing") or {}
        raw_ow = model.get("is_open_weight")
        is_open_weight = raw_ow if isinstance(raw_ow, bool) else None
        raw_hf = model.get("hugging_face_id")
        hugging_face_id = str(raw_hf).strip() if isinstance(raw_hf, str) and raw_hf.strip() else None
        current[model_id] = {
            "name": model.get("name") or model_id,
            "canonicalSlug": canonical_slug,
            "inputUsdPer1m": _per_million(pricing.get("prompt")),
            "outputUsdPer1m": _per_million(pricing.get("completion")),
            "inputCacheReadUsdPer1m": _per_million(pricing.get("input_cache_read")),
            "inputCacheWriteUsdPer1m": _per_million(pricing.get("input_cache_write")),
            "isOpenWeight": is_open_weight,
            "huggingFaceId": hugging_face_id,
        }
    return aliases, current


def _prices_equal(a: float | None, b: float | None) -> bool:
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    return abs(float(a) - float(b)) <= 1e-9


def _point5_same_prices(p1: list[Any], p2: list[Any]) -> bool:
    return all(_prices_equal(p1[i], p2[i]) for i in range(1, 5))


def _compress_points5(raw_points: list[list[Any]]) -> list[list[Any]]:
    """Sort by date and compress to change-points on (in, out, cache_read, cache_write)."""
    # Deduplicate same date keeping the last entry in raw_points order
    by_date: dict[str, list[Any]] = {}
    for pt in raw_points:
        if not isinstance(pt, list) or len(pt) < 3 or not pt[0]:
            continue
        d = str(pt[0])[:10]
        p_in = round(float(pt[1]), 8) if isinstance(pt[1], (int, float)) else None
        p_out = round(float(pt[2]), 8) if isinstance(pt[2], (int, float)) else None
        p_cr = round(float(pt[3]), 8) if len(pt) > 3 and isinstance(pt[3], (int, float)) else None
        p_cw = round(float(pt[4]), 8) if len(pt) > 4 and isinstance(pt[4], (int, float)) else None
        if p_in is None and p_out is None:
            continue
        by_date[d] = [d, p_in, p_out, p_cr, p_cw]

    compressed: list[list[Any]] = []
    for d in sorted(by_date):
        pt = by_date[d]
        if not compressed or not _point5_same_prices(compressed[-1], pt):
            compressed.append(pt)
    return compressed


def _project_points3(points5: list[list[Any]]) -> list[list[Any]]:
    """Project 5-element ledger points to backward-compatible 3-element (in/out) change-points."""
    out: list[list[Any]] = []
    for pt in points5:
        if len(pt) < 3:
            continue
        d, p_in, p_out = pt[0], pt[1], pt[2]
        if p_in is None and p_out is None:
            continue
        if not out or not (_prices_equal(out[-1][1], p_in) and _prices_equal(out[-1][2], p_out)):
            out.append([d, p_in, p_out])
    return out


def normalize(models_payload: dict[str, Any], history_payload: dict[str, Any]) -> dict[str, Any]:
    """Backward-compatible normalization entry point (with bare-first aliases & cache pricing)."""
    current_models = models_payload.get("data")
    history_models = history_payload.get("models")
    if not isinstance(current_models, list) or not isinstance(history_models, dict):
        raise ValueError("OpenRouter/OpenRouterList schema changed")
    if len(current_models) < 100 or len(history_models) < 100:
        raise ValueError("OpenRouter/OpenRouterList response is unexpectedly small")

    aliases, current = _extract_models_and_aliases(current_models)

    cleaned_history = {}
    for model_id, record in history_models.items():
        points = []
        for point in record.get("points") or []:
            if not isinstance(point, list) or len(point) < 3 or not point[0]:
                continue
            points.append([point[0], point[1], point[2]])
        if not points:
            continue
        cleaned_history[model_id] = {
            "name": record.get("name") or model_id,
            "firstSeen": record.get("first_seen") or record.get("firstSeen") or points[0][0],
            "lastSeen": record.get("last_seen") or record.get("lastSeen") or points[-1][0],
            "presentNow": bool(record.get("present_now") if "present_now" in record else record.get("presentNow")),
            "points": sorted(points, key=lambda point: point[0]),
        }
    return {
        "asOf": history_payload.get("as_of") or history_payload.get("asOf"),
        "aliases": aliases,
        "currentModels": current,
        "history": cleaned_history,
    }


def _snapshot_date(path: Path) -> str | None:
    match = SNAPSHOT_DATE_RE.match(path.name)
    if not match:
        return None
    return f"{match.group(1)}-{match.group(2)}-{match.group(3)}"


def _bootstrap_ledger_from_local(
    snapshot_dir: Path,
    prior_active_path: Path,
) -> tuple[dict[str, dict[str, Any]], dict[str, str], dict[str, Any]]:
    """Bootstrap self-healing 5-element ledger from frozen history + local raw OpenRouter snapshots."""
    models: dict[str, dict[str, Any]] = {}
    raw_points_by_model: dict[str, list[list[Any]]] = {}
    historical_aliases: dict[str, str] = {}
    bootstrap_meta: dict[str, Any] = {
        "frozenHistorySource": None,
        "frozenHistoryModels": 0,
        "localSnapshotsScanned": 0,
        "localSnapshotsValid": 0,
        "localSnapshotDates": [],
        "openrouterListFallbackUsed": False,
    }

    # 1. Seed frozen historical records (preserving all discontinued models with presentNow=false)
    frozen_history: dict[str, Any] = {}
    if prior_active_path.exists():
        try:
            prior_payload = json.loads(prior_active_path.read_text(encoding="utf-8"))
            prior_data = prior_payload.get("data") or {}
            frozen_history = prior_data.get("history") or {}
            bootstrap_meta["frozenHistorySource"] = str(prior_active_path.relative_to(ROOT))
            # Harvest clean bare-first aliases from prior artifact (ignore variant-overwritten collisions)
            for slug, target in (prior_data.get("aliases") or {}).items():
                if isinstance(slug, str) and isinstance(target, str):
                    if ":" not in target or ":" in slug:
                        _set_alias_bare_first(historical_aliases, slug, target)
        except Exception as exc:
            print(f"[warn] 跳过无法读取的旧历史文件 {prior_active_path}: {exc}")

    if not frozen_history:
        # Optional non-blocking fallback ONLY when bootstrapping on a clean machine without local history
        try:
            history_payload, _ = _fetch(HISTORY_URL)
            for mid, rec in (history_payload.get("models") or {}).items():
                frozen_history[mid] = {
                    "name": rec.get("name") or mid,
                    "firstSeen": rec.get("first_seen"),
                    "lastSeen": rec.get("last_seen"),
                    "presentNow": bool(rec.get("present_now")),
                    "points": rec.get("points") or [],
                }
            bootstrap_meta["openrouterListFallbackUsed"] = True
            bootstrap_meta["frozenHistorySource"] = HISTORY_URL
        except Exception as exc:
            print(f"[warn] 可选回退源 openrouterlist 不可用（非阻塞，继续使用本地快照与官方 API）: {exc}")

    for model_id, rec in frozen_history.items():
        pts = rec.get("points") or []
        parsed_pts = []
        for pt in pts:
            if isinstance(pt, list) and len(pt) >= 3 and pt[0]:
                parsed_pts.append([
                    str(pt[0])[:10],
                    pt[1],
                    pt[2],
                    pt[3] if len(pt) > 3 else None,
                    pt[4] if len(pt) > 4 else None,
                ])
        if not parsed_pts:
            continue
        parsed_pts.sort(key=lambda p: p[0])
        models[model_id] = {
            "name": rec.get("name") or model_id,
            "canonicalSlug": rec.get("canonicalSlug"),
            "firstSeen": str(rec.get("firstSeen") or parsed_pts[0][0])[:10],
            "lastSeen": str(rec.get("lastSeen") or parsed_pts[-1][0])[:10],
            "presentNow": False,
        }
        raw_points_by_model[model_id] = parsed_pts
    bootstrap_meta["frozenHistoryModels"] = len(models)

    # 2. Overlay all valid local raw snapshots (*openrouter-models*.json, 2026-07-06..present)
    # Use the latest valid snapshot per UTC date so same-day reruns don't double-count.
    snapshots = sorted(snapshot_dir.glob("*openrouter-models*.json")) if snapshot_dir.exists() else []
    bootstrap_meta["localSnapshotsScanned"] = len(snapshots)
    latest_per_date: dict[str, tuple[Path, list[dict[str, Any]]]] = {}
    valid_count = 0
    for snap in snapshots:
        obs_date = _snapshot_date(snap)
        if not obs_date:
            continue
        try:
            payload = json.loads(snap.read_text(encoding="utf-8"))
        except Exception:
            continue
        data_list = payload.get("data")
        if not isinstance(data_list, list) or not data_list:
            continue
        valid_count += 1
        latest_per_date[obs_date] = (snap, data_list)

    bootstrap_meta["localSnapshotsValid"] = valid_count
    sorted_snap_dates = sorted(latest_per_date)
    bootstrap_meta["localSnapshotDates"] = (
        [sorted_snap_dates[0], sorted_snap_dates[-1]] if sorted_snap_dates else []
    )
    bootstrap_meta["localSnapshotUniqueDates"] = len(sorted_snap_dates)

    for obs_date in sorted_snap_dates:
        _, data_list = latest_per_date[obs_date]
        snap_aliases, snap_current = _extract_models_and_aliases(data_list)
        for slug, target in snap_aliases.items():
            _set_alias_bare_first(historical_aliases, slug, target)
        for model_id, info in snap_current.items():
            p_in = info["inputUsdPer1m"]
            p_out = info["outputUsdPer1m"]
            p_cr = info["inputCacheReadUsdPer1m"]
            p_cw = info["inputCacheWriteUsdPer1m"]
            if p_in is None and p_out is None:
                continue
            entry = models.get(model_id)
            if entry is None:
                models[model_id] = {
                    "name": info["name"],
                    "canonicalSlug": info["canonicalSlug"],
                    "firstSeen": obs_date,
                    "lastSeen": obs_date,
                    "presentNow": False,
                    "isOpenWeight": info.get("isOpenWeight"),
                    "huggingFaceId": info.get("huggingFaceId"),
                }
            else:
                entry["name"] = info["name"] or entry["name"]
                if info["canonicalSlug"]:
                    entry["canonicalSlug"] = info["canonicalSlug"]
                if info.get("isOpenWeight") is not None:
                    entry["isOpenWeight"] = info["isOpenWeight"]
                if info.get("huggingFaceId"):
                    entry["huggingFaceId"] = info["huggingFaceId"]
                if obs_date < entry["firstSeen"]:
                    entry["firstSeen"] = obs_date
                if obs_date > entry["lastSeen"]:
                    entry["lastSeen"] = obs_date
            raw_points_by_model.setdefault(model_id, []).append([obs_date, p_in, p_out, p_cr, p_cw])

    for model_id, entry in list(models.items()):
        compressed = _compress_points5(raw_points_by_model.get(model_id) or [])
        if not compressed:
            models.pop(model_id, None)
            continue
        entry["points"] = compressed
        entry["firstSeen"] = min(entry["firstSeen"], compressed[0][0])
        entry["lastSeen"] = max(entry["lastSeen"], compressed[-1][0])

    return models, historical_aliases, bootstrap_meta


def _load_existing_ledger(path: Path) -> tuple[dict[str, dict[str, Any]], dict[str, str], dict[str, Any]]:
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"openrouter_price_ledger.json 损坏（{exc}）；拒绝静默覆盖历史账本。") from exc
    models = stored.get("models")
    if not isinstance(models, dict) or not models:
        raise SystemExit("openrouter_price_ledger.json schema 异常（缺少 models 字典）；拒绝静默覆盖。")
    aliases = stored.get("aliases") if isinstance(stored.get("aliases"), dict) else {}
    bootstrap_meta = stored.get("bootstrappedFrom") if isinstance(stored.get("bootstrappedFrom"), dict) else {}
    return models, dict(aliases), bootstrap_meta


def _append_daily_observation(
    models: dict[str, dict[str, Any]],
    current_models: dict[str, dict[str, Any]],
    obs_date: str,
) -> dict[str, int]:
    """Update presentNow/lastSeen and append change-point [date, in, out, cr, cw] only on change."""
    new_models = 0
    price_changes = 0
    for model_id, entry in models.items():
        entry["presentNow"] = model_id in current_models

    for model_id, info in current_models.items():
        p_in = info["inputUsdPer1m"]
        p_out = info["outputUsdPer1m"]
        p_cr = info["inputCacheReadUsdPer1m"]
        p_cw = info["inputCacheWriteUsdPer1m"]
        if p_in is None and p_out is None:
            continue
        obs_pt = [obs_date, p_in, p_out, p_cr, p_cw]
        entry = models.get(model_id)
        if entry is None:
            models[model_id] = {
                "name": info["name"],
                "canonicalSlug": info["canonicalSlug"],
                "firstSeen": obs_date,
                "lastSeen": obs_date,
                "presentNow": True,
                "isOpenWeight": info.get("isOpenWeight"),
                "huggingFaceId": info.get("huggingFaceId"),
                "points": [obs_pt],
            }
            new_models += 1
            continue

        entry["name"] = info["name"] or entry.get("name") or model_id
        if info["canonicalSlug"]:
            entry["canonicalSlug"] = info["canonicalSlug"]
        if info.get("isOpenWeight") is not None:
            entry["isOpenWeight"] = info["isOpenWeight"]
        if info.get("huggingFaceId"):
            entry["huggingFaceId"] = info["huggingFaceId"]
        entry["presentNow"] = True
        if obs_date > str(entry.get("lastSeen") or ""):
            entry["lastSeen"] = obs_date

        points = list(entry.get("points") or [])
        if not points:
            entry["points"] = [obs_pt]
            price_changes += 1
            continue

        last = points[-1]
        if last[0] == obs_date:
            # Same-day rerun: update today's entry and re-verify change-point compression
            points[-1] = obs_pt
            if len(points) >= 2 and _point5_same_prices(points[-2], points[-1]):
                points.pop()
            entry["points"] = points
        elif obs_date > last[0]:
            if not _point5_same_prices(last, obs_pt):
                points.append(obs_pt)
                entry["points"] = points
                price_changes += 1
        else:
            # Out-of-order date: re-compress cleanly
            points.append(obs_pt)
            entry["points"] = _compress_points5(points)

    return {"newModels": new_models, "priceChangesAppended": price_changes}


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def _backfill_open_weight_from_snapshots(
    models: dict[str, dict[str, Any]],
    snapshot_dir: Path,
) -> int:
    """Populate missing isOpenWeight / huggingFaceId on historical ledger models from local snapshots."""
    if not snapshot_dir.exists():
        return 0
    updated = 0
    for snap in sorted(snapshot_dir.glob("*openrouter-models*.json")):
        try:
            payload = json.loads(snap.read_text(encoding="utf-8"))
        except Exception:
            continue
        data_list = payload.get("data")
        if not isinstance(data_list, list):
            continue
        _, snap_current = _extract_models_and_aliases(data_list)
        for model_id, info in snap_current.items():
            entry = models.get(model_id)
            if entry is None:
                continue
            changed = False
            if info.get("isOpenWeight") is not None and entry.get("isOpenWeight") is None:
                entry["isOpenWeight"] = info["isOpenWeight"]
                changed = True
            if info.get("huggingFaceId") and not entry.get("huggingFaceId"):
                entry["huggingFaceId"] = info["huggingFaceId"]
                changed = True
            if changed:
                updated += 1
    return updated


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Refresh OpenRouter active prices & self-healing ledger.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch live OpenRouter models and verify ledger update without writing files.",
    )
    args = parser.parse_args(argv)

    models_payload, models_raw = _fetch(MODELS_URL)
    raw_models_list = models_payload.get("data")
    if not isinstance(raw_models_list, list) or len(raw_models_list) < 100:
        raise ValueError("OpenRouter /api/v1/models schema changed or response unexpectedly small")

    fetched_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    today_utc = fetched_at[:10]
    stamp = fetched_at.replace("-", "").replace(":", "").lower()

    models_snapshot = SNAPSHOT_DIR / f"{stamp}-openrouter-models-active-prices.json"
    if not args.dry_run:
        SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
        models_snapshot.write_bytes(models_raw)

    # 1. Load or bootstrap local self-healing ledger
    bootstrapped_now = not LEDGER_PATH.exists()
    if bootstrapped_now:
        ledger_models, historical_aliases, bootstrap_meta = _bootstrap_ledger_from_local(
            SNAPSHOT_DIR, OUTPUT_PATH
        )
    else:
        ledger_models, historical_aliases, bootstrap_meta = _load_existing_ledger(LEDGER_PATH)
        _backfill_open_weight_from_snapshots(ledger_models, SNAPSHOT_DIR)

    # 2. Extract live bare-first aliases & currentModels (with cache read/write prices)
    live_aliases, current_models = _extract_models_and_aliases(raw_models_list)

    # Merge historical aliases for discontinued models without ever letting them override live aliases
    merged_aliases: dict[str, str] = {}
    for slug, target in historical_aliases.items():
        if ":" not in target or ":" in slug:
            _set_alias_bare_first(merged_aliases, slug, target)
    # Live aliases strictly take precedence over historical aliases, while still enforcing bare-first
    for slug, target in live_aliases.items():
        if slug in merged_aliases:
            # Live bare always wins; live variant only wins if existing wasn't a live bare
            if _variant_rank(target) == 0 or slug not in live_aliases or merged_aliases[slug] not in current_models:
                merged_aliases[slug] = target
        else:
            merged_aliases[slug] = target
    # Re-assert every live bare canonical_slug -> bare model_id unconditionally
    for model_id, info in current_models.items():
        merged_aliases[model_id] = model_id
        cs = info.get("canonicalSlug")
        if cs and ":" not in model_id:
            merged_aliases[cs] = model_id

    # 3. Append today's observation (change-point compressed)
    daily_stats = _append_daily_observation(ledger_models, current_models, today_utc)

    source_models_meta = {
        "url": MODELS_URL,
        "sha256": "sha256:" + hashlib.sha256(models_raw).hexdigest(),
        "snapshotPath": str(models_snapshot.relative_to(ROOT)),
    }

    # 4. Write primary self-healing ledger (openrouter_price_ledger.json)
    ledger_payload = {
        "schemaVersion": 1,
        "fetchedAt": fetched_at,
        "asOf": today_utc,
        "refreshStatus": "fresh",
        "publishable": True,
        "pointFormat": [
            "date",
            "inputUsdPer1m",
            "outputUsdPer1m",
            "inputCacheReadUsdPer1m",
            "inputCacheWriteUsdPer1m",
        ],
        "bootstrappedFrom": bootstrap_meta,
        "dailyUpdate": daily_stats,
        "sources": {
            "models": source_models_meta,
        },
        "aliases": merged_aliases,
        "currentModels": current_models,
        "models": ledger_models,
    }
    if not args.dry_run:
        _atomic_write_json(LEDGER_PATH, ledger_payload)

    # 5. Write backward-compatible openrouter_active_price_history.json
    compat_history: dict[str, dict[str, Any]] = {}
    for model_id, entry in ledger_models.items():
        pts3 = _project_points3(entry.get("points") or [])
        if not pts3:
            continue
        compat_history[model_id] = {
            "name": entry.get("name") or model_id,
            "firstSeen": entry.get("firstSeen") or pts3[0][0],
            "lastSeen": entry.get("lastSeen") or pts3[-1][0],
            "presentNow": bool(entry.get("presentNow")),
            "points": pts3,
        }

    compat_payload = {
        "fetchedAt": fetched_at,
        "refreshStatus": "fresh",
        "publishable": True,
        "data": {
            "asOf": today_utc,
            "aliases": merged_aliases,
            "currentModels": current_models,
            "history": compat_history,
        },
        "sources": {
            "models": source_models_meta,
            "ledger": {
                "path": str(LEDGER_PATH.relative_to(ROOT)),
                "mode": "self_healing_local_ledger",
                "bootstrappedNow": bootstrapped_now,
            },
        },
    }
    if not args.dry_run:
        _atomic_write_json(OUTPUT_PATH, compat_payload)

    discontinued_count = sum(1 for rec in ledger_models.values() if not rec.get("presentNow"))
    open_weight_mapped = sum(1 for rec in ledger_models.values() if rec.get("isOpenWeight") is not None)
    hf_mapped = sum(1 for rec in ledger_models.values() if rec.get("huggingFaceId"))
    bare_overwritten = sum(
        1 for slug, target in merged_aliases.items()
        if ":" not in slug and ":" in target and any(
            m == target.split(":", 1)[0] for m in current_models
        )
    )
    print(json.dumps({
        "output": str(OUTPUT_PATH),
        "ledger": str(LEDGER_PATH),
        "dryRun": bool(args.dry_run),
        "refreshStatus": "fresh",
        "publishable": True,
        "bootstrappedNow": bootstrapped_now,
        "aliases": len(merged_aliases),
        "currentModels": len(current_models),
        "ledgerModels": len(ledger_models),
        "openWeightMappedModels": open_weight_mapped,
        "huggingFaceMappedModels": hf_mapped,
        "discontinuedModels": discontinued_count,
        "bareCollisionBugs": bare_overwritten,
        "dailyUpdate": daily_stats,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
