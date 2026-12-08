#!/usr/bin/env python3
"""Collect live SemiAnalysis InferenceX Pareto throughput benchmarks + RightNow-AI fallback.

Primary source (live, zero-auth):
- GET https://inferencex.semianalysis.com/api/v1/availability
- GET https://inferencex.semianalysis.com/api/v1/benchmarks?model=<key>
Outputs compact Pareto-optimal rows per (model, hardware, benchmark_type), selecting
max(tput_per_gpu) subject to median_intvty >= 30 (NEVER max(revenue)), with exact
disaggregated per-total-GPU throughput normalization and theoretical_cache_hit_rate,
to tracker_data/backfills/inferencex_benchmarks.json.

Fallback source (non-blocking, CC BY 4.0):
- RightNow-AI/inference-cost-truth self-host.json -> tracker_data/backfills/throughput_benchmarks.json
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote
from urllib.request import Request, urlopen


try:  # 直接执行（sys.path[0]=scripts/）与作为包导入（scripts.xxx）两种模式都要能用
    from net_retry import retry_call
except ImportError:  # pragma: no cover
    from scripts.net_retry import retry_call

ROOT = Path(__file__).resolve().parents[1]
INFERENCEX_OUTPUT_PATH = ROOT / "tracker_data" / "backfills" / "inferencex_benchmarks.json"
OUTPUT_PATH = ROOT / "tracker_data" / "backfills" / "throughput_benchmarks.json"
OPENROUTER_COST_INDEX_PATH = ROOT / "tracker_data" / "backfills" / "openrouter_cost_index.json"

INFERENCEX_BASE = "https://inferencex.semianalysis.com/api/v1"
INFERENCEX_AVAILABILITY_URL = f"{INFERENCEX_BASE}/availability"
INFERENCEX_BENCHMARKS_URL = f"{INFERENCEX_BASE}/benchmarks?model={{model}}"
INFERENCEX_ATTRIBUTION = (
    "Data by SemiAnalysis InferenceX (https://inferencex.semianalysis.com); "
    "Pareto rows selected by max(tput_per_gpu) subject to median_intvty >= 30."
)

SOURCE_URL = "https://raw.githubusercontent.com/RightNow-AI/inference-cost-truth/main/data/self-host.json"
ATTRIBUTION = "Data by RightNow-AI/inference-cost-truth, CC BY 4.0; 每行保留上游引用字段。"
USER_AGENT = "AIComputeEconomicsTracker/1.0"

MIN_MEDIAN_INTVTY = 30.0
FALLBACK_ANCHOR_MODELS = ("qwen3.5", "dsr1", "gptoss120b")

# Tier-1 small safety net for non-obvious upstream key contractions
EXPLICIT_ALIASES: dict[str, str] = {
    "deepseek-r1": "dsr1",
    "deepseek-v4.1-flash": "dsv41flash",
    "gpt-oss-120b": "gptoss120b",
    "llama-3.3-70b-instruct": "llama70b",
    "muse-spark": "musespark",
}
TRAILING_QUALIFIER_RE = re.compile(
    r"-(?:pro|instruct|preview|contributor|thinking|turbo|it)$"
)


def _fetch_json(url: str, *, timeout: int = 45) -> Any:
    def once() -> Any:
        request = Request(url, headers={"User-Agent": USER_AGENT})
        with urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    return retry_call(once, label=f"GET {url[:70]}")


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def _strip_slug(slug: str) -> str:
    s = slug.strip().lower()
    if "/" in s:
        s = s.split("/", 1)[1]
    if ":" in s:
        s = s.split(":", 1)[0]
    s = re.sub(r"-20\d{6}$", "", s)
    s = re.sub(r"-\d{4}$", "", s)
    return s


def canonicalize(slug: str) -> str:
    s = _strip_slug(slug)
    s = re.sub(r"^deepseek-", "ds", s)
    return re.sub(r"[^a-z0-9.]", "", s)


def canonicalize_nodot(slug: str) -> str:
    return canonicalize(slug).replace(".", "")


def match_inferencex_model(
    slug: str,
    available_keys: set[str],
) -> tuple[str | None, int | None]:
    """4-tier zero-hardcode cascade matching an OpenRouter slug to a live InferenceX key."""
    stripped = _strip_slug(slug)
    # Tier 1: small EXPLICIT_ALIASES safety net
    alias = EXPLICIT_ALIASES.get(stripped)
    if alias and alias in available_keys:
        return alias, 1

    canon_to_key = {canonicalize(k): k for k in sorted(available_keys)}
    nodot_to_key = {canonicalize_nodot(k): k for k in sorted(available_keys)}

    # Tier 2: canonicalize(slug)
    c2 = canonicalize(stripped)
    if c2 in available_keys:
        return c2, 2
    if c2 in canon_to_key:
        return canon_to_key[c2], 2

    # Tier 3: dot-stripped canonicalize_nodot
    c3 = c2.replace(".", "")
    if c3 in available_keys:
        return c3, 3
    if c3 in nodot_to_key:
        return nodot_to_key[c3], 3

    # Tier 4: strip trailing -(pro|instruct|preview|contributor|thinking|turbo|it)
    trimmed = TRAILING_QUALIFIER_RE.sub("", stripped)
    if trimmed != stripped:
        alias4 = EXPLICIT_ALIASES.get(trimmed)
        if alias4 and alias4 in available_keys:
            return alias4, 4
        c4 = canonicalize(trimmed)
        if c4 in available_keys:
            return c4, 4
        if c4 in canon_to_key:
            return canon_to_key[c4], 4
        c4_nd = c4.replace(".", "")
        if c4_nd in available_keys:
            return c4_nd, 4
        if c4_nd in nodot_to_key:
            return nodot_to_key[c4_nd], 4

    return None, None


def _load_latest_openrouter_top9() -> tuple[str | None, list[dict[str, Any]]]:
    if not OPENROUTER_COST_INDEX_PATH.exists():
        return None, []
    try:
        payload = json.loads(OPENROUTER_COST_INDEX_PATH.read_text(encoding="utf-8"))
        weeks = payload.get("weeks") or []
        if not weeks:
            return None, []
        latest = weeks[-1]
        return str(latest.get("date") or ""), list(latest.get("model_rows") or [])
    except Exception:
        return None, []


def _num_or_none(value: Any, ndigits: int = 6) -> float | None:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    return round(float(value), ndigits)


def _select_pareto_rows(raw_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Select compact Pareto-optimal row per (model, hardware, benchmark_type).

    Rule: max(tput_per_gpu) subject to median_intvty >= 30 (NEVER max(revenue)).
    Applies exact disagg per-total-GPU throughput formula when disagg=True.
    Never sums or stores server_external_cache_hit_rate.
    """
    best_by_key: dict[tuple[str, str, str], tuple[float, dict[str, Any]]] = {}
    for row in raw_rows:
        if not isinstance(row, dict):
            continue
        mt = row.get("metrics") or {}
        intvty = mt.get("median_intvty")
        tput = mt.get("tput_per_gpu")
        if not isinstance(intvty, (int, float)) or isinstance(intvty, bool) or intvty < MIN_MEDIAN_INTVTY:
            continue
        if not isinstance(tput, (int, float)) or isinstance(tput, bool) or tput <= 0:
            continue

        model = str(row.get("model") or "")
        hardware = str(row.get("hardware") or "")
        benchmark_type = str(row.get("benchmark_type") or "")
        if not model or not hardware or not benchmark_type:
            continue

        disagg = bool(row.get("disagg"))
        p = int(row.get("num_prefill_gpu") or 0)
        d = int(row.get("num_decode_gpu") or 0)

        if disagg:
            if p + d <= 0:
                continue
            out_tot = mt.get("output_tput_per_total_gpu")
            if out_tot is None and isinstance(mt.get("output_tput_per_gpu"), (int, float)):
                out_tot = float(mt["output_tput_per_gpu"]) * d / (p + d)
            in_tot = mt.get("input_tput_per_total_gpu")
            if in_tot is None and isinstance(mt.get("input_tput_per_gpu"), (int, float)):
                in_tot = float(mt["input_tput_per_gpu"]) * p / (p + d)
        else:
            out_tot = mt.get("output_tput_per_total_gpu")
            if out_tot is None:
                out_tot = mt.get("output_tput_per_gpu")
            in_tot = mt.get("input_tput_per_total_gpu")
            if in_tot is None:
                in_tot = mt.get("input_tput_per_gpu")

        if not isinstance(in_tot, (int, float)) or not isinstance(out_tot, (int, float)):
            continue

        compact = {
            "model": model,
            "hardware": hardware,
            "benchmark_type": benchmark_type,
            "disagg": disagg,
            "num_prefill_gpu": p,
            "num_decode_gpu": d,
            "in_tput_per_total_gpu": round(float(in_tot), 4),
            "out_tput_per_total_gpu": round(float(out_tot), 4),
            "tput_per_gpu": round(float(tput), 4),
            "median_intvty": round(float(intvty), 4),
            "theoretical_cache_hit_rate": _num_or_none(mt.get("theoretical_cache_hit_rate"), 6),
            "server_gpu_cache_hit_rate": _num_or_none(mt.get("server_gpu_cache_hit_rate"), 6),
            "server_cpu_cache_hit_rate": _num_or_none(mt.get("server_cpu_cache_hit_rate"), 6),
            "framework": str(row.get("framework") or ""),
            "precision": str(row.get("precision") or ""),
            "date": str(row.get("date") or ""),
            "run_url": row.get("run_url"),
            "mean_input_tokens": _num_or_none(mt.get("mean_input_tokens"), 2),
            "mean_output_tokens_actual": _num_or_none(mt.get("mean_output_tokens_actual"), 2),
            "isl": row.get("isl"),
            "osl": row.get("osl"),
        }

        group_key = (model, hardware, benchmark_type)
        prev = best_by_key.get(group_key)
        if prev is None or float(tput) > prev[0]:
            best_by_key[group_key] = (float(tput), compact)

    return [
        item[1]
        for _, item in sorted(best_by_key.items(), key=lambda kv: kv[0])
    ]


def _collect_inferencex(fetched_at: str) -> tuple[dict[str, Any], list[dict[str, str]]]:
    quality: list[dict[str, str]] = []
    try:
        availability = _fetch_json(INFERENCEX_AVAILABILITY_URL, timeout=45)
        if not isinstance(availability, list) or not availability:
            raise ValueError("InferenceX availability returned empty list")

        available_models: dict[str, str] = {}
        for item in availability:
            if not isinstance(item, dict):
                continue
            m = item.get("model")
            d = str(item.get("date") or "")
            if m:
                key = str(m)
                if d > available_models.get(key, ""):
                    available_models[key] = d

        available_keys = set(available_models)
        latest_week, top9_rows = _load_latest_openrouter_top9()

        top9_matching: list[dict[str, Any]] = []
        matched_keys: set[str] = set()
        for mr in top9_rows:
            slug = str(mr.get("model") or "")
            if not slug:
                continue
            matched_key, tier = match_inferencex_model(slug, available_keys)
            if matched_key:
                matched_keys.add(matched_key)
            top9_matching.append({
                "openrouterSlug": slug,
                "sharePct": mr.get("share_pct"),
                "inferencexModel": matched_key,
                "matchTier": tier,
                "matched": matched_key is not None,
                "latestDate": available_models.get(matched_key) if matched_key else None,
            })

        anchor_keys = [k for k in FALLBACK_ANCHOR_MODELS if k in available_keys]
        fetch_keys = sorted(matched_keys | set(anchor_keys))

        pareto_rows: list[dict[str, Any]] = []
        fetched_models: list[str] = []
        for model_key in fetch_keys:
            url = INFERENCEX_BENCHMARKS_URL.format(model=quote(model_key, safe=""))
            try:
                raw_rows = _fetch_json(url, timeout=60)
                if not isinstance(raw_rows, list):
                    raise ValueError(f"unexpected payload type {type(raw_rows).__name__}")
                selected = _select_pareto_rows(raw_rows)
                pareto_rows.extend(selected)
                fetched_models.append(model_key)
            except Exception as exc:
                quality.append({
                    "source": f"inferencex:{model_key}",
                    "status": "failed",
                    "message": str(exc),
                })

        if not pareto_rows:
            raise ValueError("InferenceX returned zero usable Pareto rows")

        refresh_status = "fresh" if not quality else "partial"
        payload = {
            "schemaVersion": 1,
            "fetchedAt": fetched_at,
            "refreshStatus": refresh_status,
            "stale": False,
            "publishable": True,
            "blocking": False,
            "source": "SemiAnalysis InferenceX",
            "attribution": INFERENCEX_ATTRIBUTION,
            "availabilityUrl": INFERENCEX_AVAILABILITY_URL,
            "benchmarksUrlTemplate": INFERENCEX_BENCHMARKS_URL,
            "selectionRule": f"max(tput_per_gpu) subject to median_intvty >= {int(MIN_MEDIAN_INTVTY)} per (model, hardware, benchmark_type)",
            "availableModels": dict(sorted(available_models.items())),
            "openrouterLatestWeek": latest_week,
            "top9Matching": top9_matching,
            "top9Summary": {
                "totalRows": len(top9_matching),
                "matchedRows": sum(1 for item in top9_matching if item["matched"]),
                "uniqueMatchedModels": sorted(matched_keys),
                "fallbackAnchors": anchor_keys,
                "fetchedModels": fetched_models,
            },
            "rows": sorted(pareto_rows, key=lambda r: (r["model"], r["benchmark_type"], r["hardware"])),
            "quality": quality,
        }
        _atomic_write_json(INFERENCEX_OUTPUT_PATH, payload)
        return payload, quality

    except Exception as exc:
        quality.append({"source": "inferencex", "status": "failed", "message": str(exc)})
        # Retain last-good snapshot on API error + mark stale=True
        if INFERENCEX_OUTPUT_PATH.exists():
            try:
                prior = json.loads(INFERENCEX_OUTPUT_PATH.read_text(encoding="utf-8"))
                if isinstance(prior, dict) and prior.get("rows"):
                    prior["stale"] = True
                    prior["refreshStatus"] = "stale_last_good"
                    prior["lastAttemptAt"] = fetched_at
                    prior["quality"] = quality
                    _atomic_write_json(INFERENCEX_OUTPUT_PATH, prior)
                    return prior, quality
            except Exception:
                pass
        failed_payload = {
            "schemaVersion": 1,
            "fetchedAt": fetched_at,
            "refreshStatus": "failed",
            "stale": True,
            "publishable": True,
            "blocking": False,
            "source": "SemiAnalysis InferenceX",
            "attribution": INFERENCEX_ATTRIBUTION,
            "availabilityUrl": INFERENCEX_AVAILABILITY_URL,
            "benchmarksUrlTemplate": INFERENCEX_BENCHMARKS_URL,
            "rows": [],
            "quality": quality,
        }
        _atomic_write_json(INFERENCEX_OUTPUT_PATH, failed_payload)
        return failed_payload, quality


def _collect_rightnow_fallback(fetched_at: str) -> tuple[dict[str, Any], list[dict[str, str]]]:
    quality: list[dict[str, str]] = []
    rows: list[dict[str, Any]] = []
    formula = ""
    try:
        payload = _fetch_json(SOURCE_URL, timeout=30)
        rows = payload.get("rows") or []
        formula = str(payload.get("formula") or "")
        if not rows:
            raise ValueError("上游 rows 为空")
    except Exception as exc:
        quality.append({"source": "throughput_benchmarks", "status": "failed", "message": str(exc)})
        if OUTPUT_PATH.exists():
            try:
                prior = json.loads(OUTPUT_PATH.read_text(encoding="utf-8"))
                if isinstance(prior, dict) and prior.get("rows"):
                    prior["refreshStatus"] = "stale_last_good"
                    prior["lastAttemptAt"] = fetched_at
                    prior["quality"] = quality
                    _atomic_write_json(OUTPUT_PATH, prior)
                    return prior, quality
            except Exception:
                pass

    output = {
        "fetchedAt": fetched_at,
        "refreshStatus": "fresh" if rows else "failed",
        "publishable": True,
        "attribution": ATTRIBUTION,
        "sourceUrl": SOURCE_URL,
        "formula": formula,
        "utilizationLevels": [0.1, 0.3, 0.6, 0.9] if not quality else [],
        "rows": rows,
        "quality": quality,
        "blocking": False,
        "notes": ["每行含 engine/precision/并发/序列长度与 throughput_source_url；无引用的吞吐上游拒绝发布。"],
    }
    _atomic_write_json(OUTPUT_PATH, output)
    return output, quality


def main() -> int:
    fetched_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    ix_payload, ix_quality = _collect_inferencex(fetched_at)
    rn_payload, rn_quality = _collect_rightnow_fallback(fetched_at)

    all_quality = ix_quality + rn_quality
    ix_status = ix_payload.get("refreshStatus", "failed")
    rn_status = rn_payload.get("refreshStatus", "failed")
    if ix_status == "fresh" and rn_status == "fresh":
        overall_status = "fresh"
    elif ix_payload.get("rows") or rn_payload.get("rows"):
        overall_status = "partial" if ix_status != "stale_last_good" else "stale_last_good"
    else:
        overall_status = "failed"

    summary = ix_payload.get("top9Summary") or {}
    print(json.dumps({
        "output": str(INFERENCEX_OUTPUT_PATH),
        "fallbackOutput": str(OUTPUT_PATH),
        "refreshStatus": overall_status,
        "publishable": True,
        "inferencexRows": len(ix_payload.get("rows") or []),
        "top9MatchedRows": summary.get("matchedRows", 0),
        "top9TotalRows": summary.get("totalRows", 0),
        "uniqueMatchedModels": summary.get("uniqueMatchedModels", []),
        "fetchedModels": summary.get("fetchedModels", []),
        "stale": bool(ix_payload.get("stale")),
        "rowsTotal": len(rn_payload.get("rows") or []),
        "failedSources": all_quality,
        "blocking": False,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
