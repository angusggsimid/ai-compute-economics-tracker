#!/usr/bin/env python3
"""Collect orthogonal multi-source live GPU availability (Shadeform + United Compute + RunPod stockStatus).

Why strictly orthogonal (NO GrabGPU blending):
- Live overlap audit proved 100% of Shadeform's providers on H100/H200/B200/B300/A100
  are a strict subset of GrabGPU. Blending GrabGPU into availability would double-count
  Shadeform and manufacture fake 2/3 consensus. GrabGPU stays isolated as an orthogonal
  Listed-to-In-Stock Price-Gap proxy in its own backfill.
- Shadeform (deployable cloud provider availability) and United Compute (datacenter
  offer-level availability via /api/v1/gpus + /api/v1/offers?gpu=<id>&limit=200&in_stock=all)
  are genuinely orthogonal. RunPod GraphQL adds a first-party live stockStatus badge.

Weighted Orthogonal Consensus:
- H100, H200, A100: 50% Shadeform + 50% United Compute
- B200, B300:       25% Shadeform (thinSample n<=3) + 75% United Compute

Cumulatively appends daily UTC snapshots to
``tracker_data/backfills/gpu_availability_multisource.json`` via atomic write.
Non-blocking per source so any single upstream outage degrades gracefully.
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.net_retry import retry_call  # noqa: E402


OUTPUT_PATH = ROOT / "tracker_data" / "backfills" / "gpu_availability_multisource.json"
USER_AGENT = "AI Compute Economics Research research@aicomputeeconomics.org"

SHADEFORM_TYPES_API = "https://api.shadeform.ai/v1/instances/types"
UNITED_COMPUTE_GPUS_API = "https://unitedcompute.ai/api/v1/gpus"
UNITED_COMPUTE_OFFERS_API = "https://unitedcompute.ai/api/v1/offers"
RUNPOD_GRAPHQL_API = "https://api.runpod.io/graphql"

GPU_FAMILIES: tuple[str, ...] = ("H100", "H200", "B200", "B300", "A100")

CONSENSUS_WEIGHTS: dict[str, dict[str, float]] = {
    "H100": {"shadeform": 0.50, "unitedCompute": 0.50},
    "H200": {"shadeform": 0.50, "unitedCompute": 0.50},
    "A100": {"shadeform": 0.50, "unitedCompute": 0.50},
    "B200": {"shadeform": 0.25, "unitedCompute": 0.75},
    "B300": {"shadeform": 0.25, "unitedCompute": 0.75},
}

RUNPOD_STOCK_QUERY = """
query {
  gpuTypes {
    id
    displayName
    lowestPrice(input: { gpuCount: 1 }) {
      stockStatus
      uninterruptablePrice
    }
  }
}
"""


def _http_get_json(url: str, params: Optional[dict[str, Any]] = None, *, label: str) -> tuple[Any, bytes]:
    full_url = f"{url}?{urlencode(params)}" if params else url

    def _fetch() -> tuple[Any, bytes]:
        req = Request(
            full_url,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        with urlopen(req, timeout=25) as resp:
            raw = resp.read()
        return json.loads(raw), raw

    return retry_call(_fetch, label=label, attempts=3, base_delay=1.5)


def _http_post_json(url: str, body: dict[str, Any], *, label: str) -> tuple[Any, bytes]:
    encoded = json.dumps(body).encode("utf-8")

    def _fetch() -> tuple[Any, bytes]:
        req = Request(
            url,
            data=encoded,
            headers={
                "User-Agent": USER_AGENT,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        with urlopen(req, timeout=25) as resp:
            raw = resp.read()
        return json.loads(raw), raw

    return retry_call(_fetch, label=label, attempts=3, base_delay=1.5)


def normalize_gpu_family(raw_text: Any) -> Optional[str]:
    """Map provider GPU type / slug / displayName to one of the 5 target families."""
    text = str(raw_text or "").lower().replace("_", " ").replace("-", " ")
    if not text or "mig" in text:
        return None
    # Exclude Grace-Hopper / Grace-Blackwell superchips from HGX/PCIe 5-card families
    if any(tok in text for tok in ("gb200", "gb300", "gh200")):
        return None
    for fam in ("B300", "B200", "H200", "H100", "A100"):
        if fam.lower() in text:
            return fam
    return None


def collect_shadeform() -> tuple[dict[str, dict[str, Any]], bytes]:
    """Fetch Shadeform live instance types and compute provider-level availability."""
    payload, raw = _http_get_json(SHADEFORM_TYPES_API, label="shadeform_instances_types")
    items = payload.get("instance_types") if isinstance(payload, dict) else payload
    if not isinstance(items, list) or not items:
        raise ValueError("Shadeform returned empty instance_types")

    # Per-family -> per-cloud stats
    by_fam_cloud: dict[str, dict[str, dict[str, int]]] = {f: {} for f in GPU_FAMILIES}
    for item in items:
        if not isinstance(item, dict):
            continue
        cfg = item.get("configuration") or {}
        gpu_raw = cfg.get("gpu_type") or item.get("gpu_type") or item.get("shade_instance_type")
        fam = normalize_gpu_family(gpu_raw)
        if fam not in by_fam_cloud:
            continue
        cloud = str(item.get("cloud") or "").strip().lower()
        if not cloud:
            continue
        avail_regions = item.get("availability") or []
        is_avail = any(isinstance(r, dict) and r.get("available") is True for r in avail_regions)
        slot = by_fam_cloud[fam].setdefault(cloud, {"availableTypes": 0, "totalTypes": 0})
        slot["totalTypes"] += 1
        if is_avail:
            slot["availableTypes"] += 1

    result: dict[str, dict[str, Any]] = {}
    for fam in GPU_FAMILIES:
        clouds = by_fam_cloud[fam]
        total_providers = len(clouds)
        avail_providers = sum(1 for s in clouds.values() if s["availableTypes"] > 0)
        total_types = sum(s["totalTypes"] for s in clouds.values())
        avail_types = sum(s["availableTypes"] for s in clouds.values())
        avail_pct = round(avail_providers / total_providers * 100.0, 2) if total_providers > 0 else None
        breakdown = [
            {
                "cloud": cloud,
                "available": stats["availableTypes"] > 0,
                "availableTypes": stats["availableTypes"],
                "totalTypes": stats["totalTypes"],
            }
            for cloud, stats in sorted(clouds.items())
        ]
        result[fam] = {
            "availableProviders": avail_providers,
            "totalProviders": total_providers,
            "availPct": avail_pct,
            "availableInstanceTypes": avail_types,
            "totalInstanceTypes": total_types,
            "thinSample": bool(total_providers <= 3),
            "providers": breakdown,
        }
    return result, raw


def collect_united_compute() -> tuple[dict[str, dict[str, Any]], bytes]:
    """Fetch United Compute GPU catalog + per-GPU offers (NEVER bare /offers).

    Uses ``/api/v1/offers?gpu=<id>&limit=200&in_stock=all`` so out-of-stock offers
    are retained in the denominator, preferring ``datacenter``-filtered offers
    (falling back to all offers if 0 datacenter offers exist for a family).
    """
    catalog_payload, catalog_raw = _http_get_json(UNITED_COMPUTE_GPUS_API, label="united_compute_gpus")
    gpus = catalog_payload.get("gpus") if isinstance(catalog_payload, dict) else []
    if not isinstance(gpus, list) or not gpus:
        raise ValueError("United Compute /api/v1/gpus returned empty list")

    fam_gpu_ids: dict[str, list[dict[str, Any]]] = {f: [] for f in GPU_FAMILIES}
    for gpu in gpus:
        if not isinstance(gpu, dict):
            continue
        gid = str(gpu.get("id") or "").strip()
        gname = str(gpu.get("name") or "")
        if not gid or "mig" in gid.lower() or "mig" in gname.lower():
            continue
        fam = normalize_gpu_family(f"{gid} {gname}")
        if fam not in fam_gpu_ids:
            continue
        # Only query SKUs that actually have listed offers
        if int(gpu.get("offers_total") or 0) <= 0:
            continue
        fam_gpu_ids[fam].append(gpu)

    result: dict[str, dict[str, Any]] = {}
    digest_chunks = [catalog_raw]
    for fam in GPU_FAMILIES:
        sku_entries = fam_gpu_ids[fam]
        all_offers: list[dict[str, Any]] = []
        queried_ids: list[str] = []
        catalog_in_stock = sum(int(g.get("offers_in_stock") or 0) for g in sku_entries)
        catalog_total = sum(int(g.get("offers_total") or 0) for g in sku_entries)

        for sku in sku_entries:
            gid = str(sku["id"])
            queried_ids.append(gid)
            o_payload, o_raw = _http_get_json(
                UNITED_COMPUTE_OFFERS_API,
                {"gpu": gid, "limit": 200, "in_stock": "all"},
                label=f"united_compute_offers_{gid}",
            )
            digest_chunks.append(o_raw)
            offers = o_payload.get("offers") if isinstance(o_payload, dict) else []
            if isinstance(offers, list):
                all_offers.extend(o for o in offers if isinstance(o, dict))

        dc_offers = [o for o in all_offers if str(o.get("cloud_type") or "").lower() == "datacenter"]
        if dc_offers:
            pool = dc_offers
            scope = "datacenter"
        else:
            pool = all_offers
            scope = "all_fallback"

        offers_total = len(pool)
        offers_in_stock = sum(1 for o in pool if o.get("in_stock") is True)
        offers_out_of_stock = sum(1 for o in pool if o.get("in_stock") is False)
        offers_unknown = sum(1 for o in pool if o.get("in_stock") is None)
        providers_total = len({str(o.get("provider_id") or "") for o in pool if o.get("provider_id")})
        providers_in_stock = len({
            str(o.get("provider_id") or "")
            for o in pool
            if o.get("in_stock") is True and o.get("provider_id")
        })
        avail_pct = round(offers_in_stock / offers_total * 100.0, 2) if offers_total > 0 else None

        result[fam] = {
            "scope": scope,
            "gpuIds": queried_ids,
            "offersInStock": offers_in_stock,
            "offersTotal": offers_total,
            "offersOutOfStock": offers_out_of_stock,
            "offersUnknownStock": offers_unknown,
            "availPct": avail_pct,
            "providersInStock": providers_in_stock,
            "providersTotal": providers_total,
            "catalogOffersInStock": catalog_in_stock,
            "catalogOffersTotal": catalog_total,
            "catalogAvailPct": (
                round(catalog_in_stock / catalog_total * 100.0, 2) if catalog_total > 0 else None
            ),
        }

    combined_raw = b"\n".join(digest_chunks)
    return result, combined_raw


_RUNPOD_STOCK_RANK = {"High": 3, "Medium": 2, "Low": 1, "None": 0}


def collect_runpod_stock() -> tuple[dict[str, dict[str, Any]], bytes]:
    """Fetch RunPod GraphQL first-party live stockStatus badge per target GPU family."""
    payload, raw = _http_post_json(
        RUNPOD_GRAPHQL_API,
        {"query": RUNPOD_STOCK_QUERY},
        label="runpod_graphql_stock",
    )
    if isinstance(payload, dict) and payload.get("errors"):
        raise RuntimeError(json.dumps(payload["errors"], ensure_ascii=False)[:400])
    gpu_types = ((payload.get("data") or {}).get("gpuTypes") or []) if isinstance(payload, dict) else []
    if not gpu_types:
        raise ValueError("RunPod GraphQL returned empty gpuTypes")

    by_fam: dict[str, list[dict[str, Any]]] = {f: [] for f in GPU_FAMILIES}
    for gt in gpu_types:
        if not isinstance(gt, dict):
            continue
        gid = str(gt.get("id") or "")
        dname = str(gt.get("displayName") or "")
        fam = normalize_gpu_family(f"{gid} {dname}")
        if fam not in by_fam:
            continue
        lp = gt.get("lowestPrice") or {}
        stock_status = lp.get("stockStatus")
        price = lp.get("uninterruptablePrice")
        by_fam[fam].append({
            "id": gid,
            "displayName": dname,
            "stockStatus": str(stock_status) if stock_status else None,
            "uninterruptablePrice": float(price) if isinstance(price, (int, float)) and price > 0 else None,
        })

    result: dict[str, dict[str, Any]] = {}
    for fam, skus in by_fam.items():
        # Prefer SXM / highest-rank live stockStatus for the family headline badge
        ranked = [s for s in skus if s.get("stockStatus")]
        sxm_ranked = [s for s in ranked if "sxm" in (s["id"] + " " + s["displayName"]).lower()]
        primary_pool = sxm_ranked or ranked
        best_status: Optional[str] = None
        if primary_pool:
            best_status = max(
                (s["stockStatus"] for s in primary_pool),
                key=lambda st: _RUNPOD_STOCK_RANK.get(str(st), -1),
            )
        result[fam] = {
            "stockStatus": best_status,
            "skus": skus,
        }
    return result, raw


def compute_orthogonal_consensus(
    shadeform_data: Optional[dict[str, dict[str, Any]]],
    uc_data: Optional[dict[str, dict[str, Any]]],
    runpod_data: Optional[dict[str, dict[str, Any]]],
) -> dict[str, dict[str, Any]]:
    """Compute weighted orthogonal consensus (Shadeform + United Compute, NO GrabGPU)."""
    consensus: dict[str, dict[str, Any]] = {}
    for fam in GPU_FAMILIES:
        sf = (shadeform_data or {}).get(fam)
        uc = (uc_data or {}).get(fam)
        rp = (runpod_data or {}).get(fam)

        sf_pct = sf.get("availPct") if isinstance(sf, dict) else None
        uc_pct = uc.get("availPct") if isinstance(uc, dict) else None
        target_w = CONSENSUS_WEIGHTS[fam]

        components: list[tuple[str, float, float]] = []
        if isinstance(sf_pct, (int, float)):
            components.append(("shadeform", float(sf_pct), target_w["shadeform"]))
        if isinstance(uc_pct, (int, float)):
            components.append(("unitedCompute", float(uc_pct), target_w["unitedCompute"]))

        if components:
            w_sum = sum(w for _, _, w in components)
            weighted_pct = round(sum(v * (w / w_sum) for _, v, w in components), 2)
            effective_weights = {name: round(w / w_sum, 4) for name, _, w in components}
        else:
            weighted_pct = None
            effective_weights = {}

        degraded = len(components) < 2
        consensus[fam] = {
            "consensusAvailPct": weighted_pct,
            "targetWeights": dict(target_w),
            "effectiveWeights": effective_weights,
            "activePillars": [name for name, _, _ in components],
            "degraded": degraded,
            "thinSample": bool(sf.get("thinSample")) if isinstance(sf, dict) else False,
            "thinSampleNote": (
                f"Shadeform n={sf.get('totalProviders')} 样本偏薄（权重降至 {int(target_w['shadeform'] * 100)}%）"
                if (isinstance(sf, dict) and sf.get("thinSample"))
                else None
            ),
            "shadeformAvailPct": sf_pct,
            "unitedComputeAvailPct": uc_pct,
            "runpodStockStatus": rp.get("stockStatus") if isinstance(rp, dict) else None,
        }
    return consensus


def _load_existing_history(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    hist = payload.get("history")
    if isinstance(hist, list):
        return [row for row in hist if isinstance(row, dict) and row.get("date")]
    return []


def refresh(output: Path = OUTPUT_PATH) -> dict[str, Any]:
    fetched_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    date_iso = fetched_at[:10]

    sources: dict[str, dict[str, Any]] = {}
    quality: list[dict[str, Any]] = []

    shadeform_data: Optional[dict[str, dict[str, Any]]] = None
    uc_data: Optional[dict[str, dict[str, Any]]] = None
    runpod_data: Optional[dict[str, dict[str, Any]]] = None

    try:
        shadeform_data, sf_raw = collect_shadeform()
        sources["shadeform"] = {
            "url": SHADEFORM_TYPES_API,
            "fetchedAt": fetched_at,
            "sha256": "sha256:" + hashlib.sha256(sf_raw).hexdigest(),
            "status": "fresh",
        }
    except Exception as exc:
        quality.append({"source": "shadeform", "status": "failed", "message": str(exc)})
        sources["shadeform"] = {
            "url": SHADEFORM_TYPES_API,
            "fetchedAt": fetched_at,
            "status": "failed",
            "message": str(exc),
        }

    try:
        uc_data, uc_raw = collect_united_compute()
        sources["unitedCompute"] = {
            "url": UNITED_COMPUTE_GPUS_API,
            "offersUrlTemplate": f"{UNITED_COMPUTE_OFFERS_API}?gpu=<id>&limit=200&in_stock=all",
            "fetchedAt": fetched_at,
            "sha256": "sha256:" + hashlib.sha256(uc_raw).hexdigest(),
            "status": "fresh",
        }
    except Exception as exc:
        quality.append({"source": "unitedCompute", "status": "failed", "message": str(exc)})
        sources["unitedCompute"] = {
            "url": UNITED_COMPUTE_GPUS_API,
            "fetchedAt": fetched_at,
            "status": "failed",
            "message": str(exc),
        }

    try:
        runpod_data, rp_raw = collect_runpod_stock()
        sources["runpod"] = {
            "url": RUNPOD_GRAPHQL_API,
            "fetchedAt": fetched_at,
            "sha256": "sha256:" + hashlib.sha256(rp_raw).hexdigest(),
            "status": "fresh",
        }
    except Exception as exc:
        quality.append({"source": "runpod", "status": "failed", "message": str(exc)})
        sources["runpod"] = {
            "url": RUNPOD_GRAPHQL_API,
            "fetchedAt": fetched_at,
            "status": "failed",
            "message": str(exc),
        }

    consensus = compute_orthogonal_consensus(shadeform_data, uc_data, runpod_data)

    ok_pillars = sum(1 for k in ("shadeform", "unitedCompute") if sources[k]["status"] == "fresh")
    if ok_pillars == 2 and sources["runpod"]["status"] == "fresh":
        refresh_status = "fresh"
    elif ok_pillars >= 1:
        refresh_status = "partial"
    else:
        refresh_status = "failed"

    daily_entry = {
        "date": date_iso,
        "fetchedAt": fetched_at,
        "refreshStatus": refresh_status,
        "consensus": consensus,
        "shadeform": shadeform_data,
        "unitedCompute": uc_data,
        "runpod": runpod_data,
    }

    previous_history = _load_existing_history(output)
    by_date: dict[str, dict[str, Any]] = {
        str(row["date"]): row for row in previous_history if str(row["date"]) != date_iso
    }
    if ok_pillars >= 1 or runpod_data is not None:
        by_date[date_iso] = daily_entry
    merged_history = [by_date[d] for d in sorted(by_date)]

    payload = {
        "fetchedAt": fetched_at,
        "asOfDate": date_iso,
        "refreshStatus": refresh_status,
        "publishable": True,
        "gpuFamilies": list(GPU_FAMILIES),
        "methodology": {
            "pillars": ["shadeform", "unitedCompute"],
            "firstPartyBadge": "runpod",
            "grabGpuExcludedReason": (
                "100% of Shadeform providers on H100/H200/B200/B300/A100 are a strict subset of GrabGPU; "
                "GrabGPU is kept isolated as a Listed-to-In-Stock Price-Gap proxy to avoid double-counting."
            ),
            "weights": CONSENSUS_WEIGHTS,
            "scopeDisclaimer": "聚合器单卡/单节点在库率（非千卡集群可用率）；United Compute 优先使用 datacenter 过滤口径。",
        },
        "latest": daily_entry if (ok_pillars >= 1 or runpod_data is not None) else (merged_history[-1] if merged_history else daily_entry),
        "history": merged_history,
        "sources": sources,
        "quality": quality,
    }

    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_suffix(output.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(output)
    return payload


def main() -> int:
    payload = refresh(OUTPUT_PATH)
    summary = {
        "output": str(OUTPUT_PATH),
        "asOfDate": payload["asOfDate"],
        "refreshStatus": payload["refreshStatus"],
        "publishable": payload["publishable"],
        "historyDays": len(payload["history"]),
        "consensus": {
            fam: {
                "consensusAvailPct": data["consensusAvailPct"],
                "shadeformAvailPct": data["shadeformAvailPct"],
                "unitedComputeAvailPct": data["unitedComputeAvailPct"],
                "runpodStockStatus": data["runpodStockStatus"],
                "thinSample": data["thinSample"],
            }
            for fam, data in (payload["latest"].get("consensus") or {}).items()
        },
        "failedSources": payload["quality"],
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
