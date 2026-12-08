#!/usr/bin/env python3
"""Maintain a small, versionable CAPEX history for the static dashboard."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Optional

import yaml


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from company_config import decision_universe_configs  # noqa: E402
from data_sources.sec_capex import (  # noqa: E402
    SecCompanyfactsClient,
    companyfacts_url,
    extract_capex_facts,
    extract_company_lease_exposure,
    extract_company_quarterly_financials,
    fiscal_period_from_period_end,
    select_latest_capex_fact,
)
from engine.canonical_metrics import capex_intensity_metrics  # noqa: E402


DEFAULT_OUTPUT = ROOT / "tracker_data" / "backfills" / "capex_official_history.json"
DEFAULT_EVENTS_YAML = ROOT / "data" / "manual_official_events.yml"
CAPEX_MAX_AGE_DAYS = 150


def load_manual_official_events(events_path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Load and validate quarterly curated official events from YAML.

    Every event must include an official ``source_url`` (http/https) and a non-empty
    ``source_excerpt`` so no unverified management claim enters the tracker.
    Returns ``(curated_events, generated_rows)``.
    """
    if not events_path.is_file():
        return [], []
    raw = yaml.safe_load(events_path.read_text(encoding="utf-8")) or {}
    events = raw.get("events") or []
    if not isinstance(events, list):
        raise ValueError(f"{events_path}: 'events' must be a list")

    curated: list[dict[str, Any]] = []
    generated_rows: list[dict[str, Any]] = []
    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"{events_path}: event #{idx} must be a mapping")
        url = str(ev.get("source_url") or "").strip()
        excerpt = str(ev.get("source_excerpt") or "").strip()
        company = str(ev.get("company") or "").strip()
        ann_date = str(ev.get("announcement_date") or "").strip()
        period = str(ev.get("fiscal_period") or "").strip()
        ev_type = str(ev.get("event_type") or "").strip()
        metric = str(ev.get("metric") or "").strip()
        if not url.startswith(("http://", "https://")):
            raise ValueError(f"{events_path}: event #{idx} ({ev.get('event_id')}) missing valid source_url")
        if not excerpt:
            raise ValueError(f"{events_path}: event #{idx} ({ev.get('event_id')}) missing source_excerpt")
        if not (company and ann_date and period and ev_type and metric):
            raise ValueError(f"{events_path}: event #{idx} missing required metadata fields")

        entry = {
            "eventId": str(ev.get("event_id") or f"{company.lower()}_{ann_date}_{idx}"),
            "ticker": str(ev.get("ticker") or ""),
            "company": company,
            "date": ann_date,
            "period": period,
            "eventType": ev_type,
            "metric": metric,
            "value": ev.get("value"),
            "unit": str(ev.get("unit") or ""),
            "sourceUrl": url,
            "sourceExcerpt": excerpt,
        }
        if "includesLeases" in ev:
            entry["includesLeases"] = bool(ev.get("includesLeases"))
        elif "includes_leases" in ev:
            entry["includesLeases"] = bool(ev.get("includes_leases"))
        if ev.get("yoyNote") or ev.get("yoy_note"):
            entry["yoyNote"] = str(ev.get("yoyNote") or ev.get("yoy_note"))
        if ev.get("usefulLifeChange") or ev.get("useful_life_change"):
            entry["usefulLifeChange"] = ev.get("usefulLifeChange") or ev.get("useful_life_change")
        if ev.get("disclosure_tier") or ev.get("disclosureTier"):
            entry["disclosureTier"] = str(ev.get("disclosure_tier") or ev.get("disclosureTier"))
        curated.append(entry)

        val = ev.get("value")
        unit = str(ev.get("unit") or "USD_B")
        if ev_type == "capex_guidance_revision" and isinstance(val, dict):
            low = val.get("low")
            high = val.get("high")
            if isinstance(low, (int, float)) and isinstance(high, (int, float)):
                mid = round((float(low) + float(high)) / 2.0, 3)
                for m_name, m_val in (
                    ("capex guidance low", float(low)),
                    ("capex guidance high", float(high)),
                    ("capex guidance midpoint", mid),
                ):
                    generated_rows.append({
                        "date": ann_date,
                        "company": company,
                        "metric": m_name,
                        "value": round(m_val, 3),
                        "unit": unit,
                        "period": period,
                        "source_url": url,
                        "curatedEventId": entry["eventId"],
                    })
        elif isinstance(val, (int, float)):
            generated_rows.append({
                "date": ann_date,
                "company": company,
                "metric": metric.replace("_", " "),
                "value": round(float(val), 3),
                "unit": unit,
                "period": period,
                "source_url": url,
                "curatedEventId": entry["eventId"],
            })
    curated.sort(key=lambda e: (e["date"], e["company"]), reverse=True)
    return curated, generated_rows


VALID_LINE_C_CATEGORIES = frozenset({"cloud_ai", "saas_ai", "lab_arr"})
VALID_DISCLOSURE_TIERS = frozenset({"SEC_10Q_10K", "EARNINGS_RELEASE", "OFFICIAL_LAB_BLOG"})


def load_line_c_app_roi(events_path: Path) -> list[dict[str, Any]]:
    """Load and validate Line C4b official downstream App/Cloud/Lab ROI disclosures.

    Strictly enforces category, disclosure_tier, source_url, fiscal_period, metric,
    value, and yoyNote. Cloud AI ARR and Lab ARR are kept strictly unsummed.
    """
    if not events_path.is_file():
        return []
    raw = yaml.safe_load(events_path.read_text(encoding="utf-8")) or {}
    items = raw.get("line_c_app_roi") or []
    if not isinstance(items, list):
        raise ValueError(f"{events_path}: 'line_c_app_roi' must be a list")

    entries: list[dict[str, Any]] = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f"{events_path}: line_c_app_roi #{idx} must be a mapping")
        cat = str(item.get("category") or "").strip()
        tier = str(item.get("disclosure_tier") or "").strip()
        url = str(item.get("source_url") or "").strip()
        period = str(item.get("fiscal_period") or "").strip()
        metric = str(item.get("metric") or "").strip()
        val = item.get("value")
        yoy = str(item.get("yoyNote") or "").strip()
        if cat not in VALID_LINE_C_CATEGORIES:
            raise ValueError(f"{events_path}: line_c_app_roi #{idx} invalid category={cat!r}")
        if tier not in VALID_DISCLOSURE_TIERS:
            raise ValueError(f"{events_path}: line_c_app_roi #{idx} invalid disclosure_tier={tier!r}")
        if not url.startswith(("http://", "https://")):
            raise ValueError(f"{events_path}: line_c_app_roi #{idx} missing valid source_url")
        if not (period and metric and yoy) or val is None:
            raise ValueError(f"{events_path}: line_c_app_roi #{idx} missing required fields")
        entries.append({
            "eventId": str(item.get("event_id") or f"line_c_{idx}"),
            "company": str(item.get("company") or "").strip(),
            "ticker": str(item.get("ticker") or "").strip(),
            "category": cat,
            "disclosureTier": tier,
            "announcementDate": str(item.get("announcement_date") or "").strip(),
            "fiscalPeriod": period,
            "metric": metric,
            "value": val,
            "unit": str(item.get("unit") or "").strip(),
            "yoyNote": yoy,
            "sourceUrl": url,
            "sourceExcerpt": str(item.get("source_excerpt") or "").strip(),
        })
    entries.sort(key=lambda e: (e["announcementDate"], e["company"]), reverse=True)
    return entries


def _key(row: dict[str, Any]) -> tuple[str, str, str, str]:
    # 期间标签的"累计"后缀（时长修正）不算新行：按基期标签去重，修正版替换旧版
    base_period = str(row.get("period") or "").split(" 累计")[0].strip()
    return (
        str(row.get("date") or ""),
        str(row.get("company") or ""),
        str(row.get("metric") or ""),
        base_period,
    )


def _seed_rows(db_path: Path) -> list[dict[str, Any]]:
    import duckdb

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        result = con.execute(
            """
            WITH labeled AS (
              SELECT e.date, e.track,
                     CASE e.vendor WHEN 'ORCL' THEN 'Oracle' WHEN 'AMZN' THEN 'Amazon'
                          WHEN 'GOOGL' THEN 'Alphabet' WHEN 'META' THEN 'Meta'
                          WHEN 'MSFT' THEN 'Microsoft' ELSE e.vendor END AS company,
                     e.metric, ROUND(e.value, 3) AS metric_value, e.unit,
                     COALESCE(p.fiscal_period, e.dimension) AS period, e.source_url
              FROM event_observation e
              LEFT JOIN production_capex_actuals p
                ON e.track='cloud_capex_actual' AND e.vendor=p.company AND e.date=p.period_end
              WHERE e.track IN ('cloud_capex_actual','cloud_official_event','china_cloud_capex')
            )
            SELECT CAST(date AS VARCHAR) AS date, company,
                   REPLACE(metric, '_', ' ') AS metric, metric_value AS value,
                   unit, period, source_url
            FROM labeled ORDER BY date DESC, company
            """
        )
        columns = [column[0] for column in result.description]
        return [dict(zip(columns, values)) for values in result.fetchall()]
    finally:
        con.close()


def _cache_coverage(rows: list[dict[str, Any]], as_of: date) -> dict[str, dict[str, Any]]:
    coverage: dict[str, dict[str, Any]] = {}
    for config in decision_universe_configs():
        candidates = []
        for row in rows:
            if row.get("company") != config.company_name or row.get("metric") != "capex actual":
                continue
            try:
                observed_date = date.fromisoformat(str(row.get("date")))
            except (TypeError, ValueError):
                continue
            candidates.append(observed_date)
        latest = max(candidates) if candidates else None
        age_days = (as_of - latest).days if latest else None
        coverage[config.ticker] = {
            "latestDate": latest.isoformat() if latest else None,
            "ageDays": age_days,
            "current": age_days is not None and 0 <= age_days <= CAPEX_MAX_AGE_DAYS,
        }
    return coverage


def _compute_ttm_summary(financial_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute per-company latest-4Q TTM plus Big-4 (ex-ORCL) and Big-5 dollar-weighted Σ/Σ."""
    by_ticker: dict[str, list[dict[str, Any]]] = {}
    for row in financial_rows:
        t = str(row.get("ticker") or "")
        if not t:
            continue
        if (
            isinstance(row.get("capexUsdB"), (int, float))
            and isinstance(row.get("ocfUsdB"), (int, float))
            and isinstance(row.get("revenueUsdB"), (int, float))
        ):
            by_ticker.setdefault(t, []).append(row)

    per_company: dict[str, dict[str, Any]] = {}
    agg = {
        "big4ExOracle": {"rev": 0.0, "ocf": 0.0, "capex": 0.0, "flp": 0.0, "da": 0.0, "companies": []},
        "big5": {"rev": 0.0, "ocf": 0.0, "capex": 0.0, "flp": 0.0, "da": 0.0, "companies": []},
    }
    for ticker, items in sorted(by_ticker.items()):
        items.sort(key=lambda r: str(r.get("periodEnd") or ""))
        if len(items) < 4:
            continue
        last4 = items[-4:]
        rev = sum(float(r["revenueUsdB"]) for r in last4)
        ocf = sum(float(r["ocfUsdB"]) for r in last4)
        capex = sum(float(r["capexUsdB"]) for r in last4)
        flp = sum(float(r.get("finLeasePrincipalUsdB") or 0.0) for r in last4)
        da = sum(float(r.get("depreciationUsdB") or 0.0) for r in last4)
        fcf = ocf - capex
        econ_fcf = ocf - capex - flp
        per_company[ticker] = {
            "company": last4[-1].get("company"),
            "latestPeriodEnd": last4[-1].get("periodEnd"),
            "quarters": [r.get("periodEnd") for r in last4],
            "revenueUsdB": round(rev, 3),
            "ocfUsdB": round(ocf, 3),
            "capexUsdB": round(capex, 3),
            "finLeasePrincipalUsdB": round(flp, 3),
            "depreciationUsdB": round(da, 3),
            "fcfUsdB": round(fcf, 3),
            "econFcfUsdB": round(econ_fcf, 3),
            "capexToOcfPct": round(capex / ocf * 100.0, 2) if ocf > 0 else None,
            "capexPlusFinLeaseToOcfPct": round((capex + flp) / ocf * 100.0, 2) if ocf > 0 else None,
            "econFcfMarginPct": round(econ_fcf / rev * 100.0, 2) if rev > 0 else None,
            "capexToRevenuePct": round(capex / rev * 100.0, 2) if rev > 0 else None,
            "depreciationToRevenuePct": round(da / rev * 100.0, 2) if rev > 0 else None,
        }
        for bucket_name in ("big5",) + (("big4ExOracle",) if ticker != "ORCL" else ()):
            b = agg[bucket_name]
            b["rev"] += rev
            b["ocf"] += ocf
            b["capex"] += capex
            b["flp"] += flp
            b["da"] += da
            b["companies"].append(ticker)

    def _finalize(b: dict[str, Any]) -> dict[str, Any]:
        rev, ocf, capex, flp, da = b["rev"], b["ocf"], b["capex"], b["flp"], b["da"]
        fcf = ocf - capex
        econ_fcf = ocf - capex - flp
        return {
            "companies": b["companies"],
            "revenueUsdB": round(rev, 3),
            "ocfUsdB": round(ocf, 3),
            "capexUsdB": round(capex, 3),
            "finLeasePrincipalUsdB": round(flp, 3),
            "depreciationUsdB": round(da, 3),
            "fcfUsdB": round(fcf, 3),
            "econFcfUsdB": round(econ_fcf, 3),
            "capexToOcfPct": round(capex / ocf * 100.0, 2) if ocf > 0 else None,
            "capexPlusFinLeaseToOcfPct": round((capex + flp) / ocf * 100.0, 2) if ocf > 0 else None,
            "econFcfMarginPct": round(econ_fcf / rev * 100.0, 2) if rev > 0 else None,
        }

    return {
        "byCompany": per_company,
        "big4ExOracle": _finalize(agg["big4ExOracle"]),
        "big5": _finalize(agg["big5"]),
    }


def refresh(
    output: Path,
    seed_db: Optional[Path] = None,
    client: Optional[Any] = None,
    as_of: Optional[date] = None,
    events_yaml: Optional[Path] = None,
) -> dict[str, Any]:
    previous = json.loads(output.read_text(encoding="utf-8")) if output.exists() else {"rows": []}
    rows = list(previous.get("rows") or [])
    if seed_db is not None:
        rows.extend(_seed_rows(seed_db))

    resolved_events_yaml = events_yaml
    if resolved_events_yaml is None and output.resolve() == DEFAULT_OUTPUT.resolve() and DEFAULT_EVENTS_YAML.is_file():
        resolved_events_yaml = DEFAULT_EVENTS_YAML
    curated_events: list[dict[str, Any]] = list(previous.get("officialEvents") or [])
    line_c_app_roi: list[dict[str, Any]] = list(previous.get("lineCAppRoi") or [])
    if resolved_events_yaml is not None and resolved_events_yaml.is_file():
        curated_events, event_rows = load_manual_official_events(resolved_events_yaml)
        rows.extend(event_rows)
        line_c_app_roi = load_line_c_app_roi(resolved_events_yaml)

    run_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    client = client if client is not None else SecCompanyfactsClient()
    quality = []
    sources = dict(previous.get("sources") or {})
    lease_exposure_by_company: dict[str, dict[str, Any]] = dict(previous.get("leaseExposureByCompany") or {})
    financials_map: dict[tuple[str, str], dict[str, Any]] = {
        (str(item.get("ticker")), str(item.get("periodEnd"))): dict(item)
        for item in (previous.get("financials") or [])
        if isinstance(item, dict) and item.get("ticker") and item.get("periodEnd")
    }
    refreshed_keys: set[tuple[str, str, str]] = set()
    refreshed_tickers: set[str] = set()
    for config in decision_universe_configs():
        url = companyfacts_url(config.cik)
        try:
            payload = client.fetch_companyfacts(config)
            raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
            selected = select_latest_capex_fact(extract_capex_facts(payload, config.capex_xbrl_tag))
            if selected is None:
                raise ValueError(f"No usable {config.capex_xbrl_tag} fact")
            fin_rows = extract_company_quarterly_financials(config, payload)
            for fin_row in fin_rows:
                financials_map[(fin_row["ticker"], fin_row["periodEnd"])] = fin_row
                if fin_row.get("capexUsdB") is not None:
                    rows.append({
                        "date": fin_row["periodEnd"],
                        "company": config.company_name,
                        "metric": "capex actual",
                        "value": fin_row["capexUsdB"],
                        "unit": "USD_B",
                        "period": fin_row["fiscalPeriod"],
                        "source_url": url,
                    })
                    refreshed_keys.add((config.company_name, fin_row["periodEnd"], "capex actual"))
            lease_exposure_by_company[config.ticker] = extract_company_lease_exposure(config, payload)

            # 若 SEC 最新事实是半年/前三季累计（如 GOOGL/META Q2/Q3），优先取同止日拆算出的真实单季值
            standalone_match = next(
                (r for r in fin_rows if r["periodEnd"] == selected.period_end and r.get("capexUsdB") is not None),
                None,
            )
            if standalone_match is not None:
                row_value = standalone_match["capexUsdB"]
                row_period = standalone_match["fiscalPeriod"]
            elif "累计" in selected.fiscal_period:
                row_value = round(abs(selected.raw_value) / 1_000_000_000, 3)
                row_period = selected.fiscal_period
            else:
                row_value = round(abs(selected.raw_value) / 1_000_000_000, 3)
                row_period = fiscal_period_from_period_end(
                    selected.period_end,
                    config.fiscal_year_end_convention,
                )
            rows.append({
                "date": selected.period_end,
                "company": config.company_name,
                "metric": "capex actual",
                "value": row_value,
                "unit": "USD_B",
                "period": row_period,
                "source_url": url,
            })
            refreshed_keys.add((config.company_name, selected.period_end, "capex actual"))
            refreshed_tickers.add(config.ticker)
            sources[config.ticker] = {
                "url": url,
                "fetchedAt": run_at,
                "lastAttemptAt": run_at,
                "sha256": "sha256:" + hashlib.sha256(raw).hexdigest(),
                "status": "fresh",
            }
        except Exception as exc:  # Keep the last verified row and expose the failure.
            quality.append({"source": config.ticker, "status": "failed", "message": str(exc)})
            # 失败时不能写本次运行时间：那会把陈旧数据伪装成刚抓的。
            sources[config.ticker] = {
                "url": url,
                "fetchedAt": (sources.get(config.ticker) or {}).get("fetchedAt"),
                "lastAttemptAt": run_at,
                "status": "failed",
                "message": str(exc),
            }

    deduplicated: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for row in rows:
        key = _key(row)
        if not all(key):
            continue
        # For standalone quarterly capex actuals refreshed in this run, normalize key on
        # (date, company, metric) so corrected deterministic fiscal periods cleanly replace
        # stale comparative-FY mislabels (e.g. Oracle 2026-08-31 FY2026 Q1 -> FY2027 Q1).
        if row.get("metric") == "capex actual" and "累计" not in str(row.get("period") or ""):
            same_day_keys = [
                k for k in list(deduplicated)
                if k[0] == key[0] and k[1] == key[1] and k[2] == key[2]
                and (k[3] == "quarter" or " Q" in k[3])
            ]
            if (row.get("company"), row.get("date"), row.get("metric")) in refreshed_keys:
                for old_k in same_day_keys:
                    if old_k != key:
                        deduplicated.pop(old_k, None)
        existing = deduplicated.get(key)
        # 累计行不得覆盖已有的真实单季行（防止 9 个月累计值把单季 Q3 冲掉）
        if existing is not None and "累计" in str(row.get("period") or "") and "累计" not in str(existing.get("period") or ""):
            continue
        deduplicated[key] = row
    # 逐行标注是否本期实抓：缓存回放必须可区分，否则底表谎报新鲜度。
    for _row in deduplicated.values():
        _row["fromCache"] = (_row.get("company"), _row.get("date"), _row.get("metric")) not in refreshed_keys
    sorted_rows = sorted(
        deduplicated.values(),
        key=lambda row: (row["date"], row["company"]),
        reverse=True,
    )
    coverage = _cache_coverage(sorted_rows, as_of or datetime.now(timezone.utc).date())
    cache_is_current = all(item["current"] for item in coverage.values())
    if not quality:
        refresh_status = "fresh"
        publishable = True
    elif cache_is_current:
        refresh_status = "current_for_frequency"
        publishable = True
    else:
        refresh_status = "blocked"
        publishable = False

    enriched_financials = capex_intensity_metrics(list(financials_map.values()))
    ttm_summary = _compute_ttm_summary(enriched_financials)

    payload = {
        "runAt": run_at,
        # 本次真正抓到数据的时间；全部失败时沿用上一次，避免谎报新鲜度
        "fetchedAt": run_at if refreshed_tickers else previous.get("fetchedAt"),
        "fetchedCount": len(refreshed_tickers),
        "refreshStatus": refresh_status,
        "publishable": publishable,
        "cacheMaxAgeDays": CAPEX_MAX_AGE_DAYS,
        "cacheCoverage": coverage,
        "rows": sorted_rows,
        "financials": enriched_financials,
        "ttmSummary": ttm_summary,
        "leaseExposureByCompany": lease_exposure_by_company,
        "officialEvents": curated_events,
        "lineCAppRoi": line_c_app_roi,
        "sources": sources,
        "quality": quality,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(output)
    return payload


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--seed-db", type=Path)
    parser.add_argument("--events-yaml", type=Path, default=DEFAULT_EVENTS_YAML)
    args = parser.parse_args()
    payload = refresh(args.output, args.seed_db, events_yaml=args.events_yaml)
    print(json.dumps({
        "output": str(args.output),
        "rows": len(payload["rows"]),
        "failedSources": len(payload["quality"]),
        "fetchedCount": payload["fetchedCount"],
        "fetchedAt": payload["fetchedAt"],
        "runAt": payload["runAt"],
        "refreshStatus": payload["refreshStatus"],
        "publishable": payload["publishable"],
        "cacheCoverage": payload["cacheCoverage"],
    }, ensure_ascii=False))
    return 0 if payload["publishable"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
