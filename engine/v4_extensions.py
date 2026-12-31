"""v4.1–v4.3 modular financial-analytics & distribution extensions.

Provides:
- M1a/M1b: line_b6_credit_financing() — FRED credit spreads (CCC/HY/IG/10Y),
  US Census via FRED private Office/Power construction spending, and listed
  Neocloud SEC XBRL debt/leverage panel (strictly separated from Big-4).
- M2: build_coverage_payload() — Single-source-of-truth coverage matrix,
  collector health table, and rejected-sources ledger.
- M3: build_fracture_cards() — Four deterministic cross-layer cycle fracture
  diagnostic cards (F1–F4) with compact dual-series sparklines & sandbox links.
- M4: build_transitions_ledger() + render_rss_feed() — Auditable four-clock
  and credit-regime transition ledger (filtering 51<->52W calendar jitter)
  plus static RSS 2.0 feed.
- M5: line_c4c_ecosystem_proxies() + load_frozen_gpu_history() — Isolated
  non-revenue SDK adoption velocity and SHA-256-verified 2023-2026 frozen
  historical GPU rental anchor (strict seam at 2026-06).
- M6: render_llms_txt() — Machine-readable AI Agent contract & guardrails.
"""

from __future__ import annotations

import hashlib
import json
import statistics
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

import yaml


ROOT = Path(__file__).resolve().parents[1]
SITE_URL = "https://trackerv2-git-main-angusggsimids-projects.vercel.app"


def _parse_day(val: Any) -> date | None:
    if not val:
        return None
    s = str(val).strip()[:10]
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def _value_near_days_ago(
    rows: list[list[Any]], target_days: int, tolerance: int = 12
) -> tuple[str | None, float | None]:
    if len(rows) < 2:
        return None, None
    last_day = _parse_day(rows[-1][0])
    if last_day is None:
        return None, None
    lo = last_day - timedelta(days=target_days + tolerance)
    hi = last_day - timedelta(days=max(1, target_days - tolerance))
    for day_str, val in reversed(rows):
        d = _parse_day(day_str)
        if d is None:
            continue
        if lo <= d <= hi:
            return day_str, float(val)
        if d < lo:
            break
    return None, None


def _credit_regime_at(
    ccc_delta90_bps: float | None,
    hy_delta90_bps: float | None,
    ccc_minus_hy_pctile: float | None,
) -> tuple[str, str, str]:
    """Return (regime_code, label_zh, tone) for marginal credit stress."""
    if (
        ccc_delta90_bps is not None
        and hy_delta90_bps is not None
        and ccc_delta90_bps >= 200.0
        and hy_delta90_bps >= 75.0
    ):
        return "tightening", "信用收紧", "danger"
    if (
        (ccc_delta90_bps is not None and ccc_delta90_bps >= 150.0)
        or (ccc_minus_hy_pctile is not None and ccc_minus_hy_pctile >= 85.0)
    ):
        return "watch", "分化预警", "watch"
    return "benign", "信用宽松", "positive"


def _extract_credit_regime_transitions(
    ccc_rows: list[list[Any]],
    hy_rows: list[list[Any]],
    cooldown_days: int = 30,
) -> list[dict[str, Any]]:
    """Scan daily FRED OAS history (since 2024-01) for real regime shifts with cooldown."""
    hy_map = {str(d): float(v) for d, v in hy_rows}
    aligned: list[tuple[date, str, float, float]] = []
    for d_str, ccc_val in ccc_rows:
        if str(d_str) in hy_map:
            d = _parse_day(d_str)
            if d is not None:
                aligned.append((d, str(d_str), float(ccc_val), hy_map[str(d_str)]))
    if len(aligned) < 70:
        return []

    events: list[dict[str, Any]] = []
    prev_regime: str | None = None
    last_emit_day: date | None = None

    for idx, (day, day_str, ccc, hy) in enumerate(aligned):
        if day_str < "2024-01-01":
            continue
        # Find ~90D prior observation
        target_lo = day - timedelta(days=100)
        target_hi = day - timedelta(days=80)
        base_ccc = base_hy = None
        for j in range(idx - 1, -1, -1):
            bd = aligned[j][0]
            if target_lo <= bd <= target_hi:
                base_ccc = aligned[j][2]
                base_hy = aligned[j][3]
                break
            if bd < target_lo:
                break
        if base_ccc is None or base_hy is None:
            continue

        # 2Y rolling percentile of (CCC - HY)
        cut_2y = day - timedelta(days=730)
        spreads_2y = [c - h for bd, _, c, h in aligned[: idx + 1] if bd >= cut_2y]
        cur_spread = ccc - hy
        pctile = (
            round(sum(1 for s in spreads_2y if s <= cur_spread) / len(spreads_2y) * 100.0, 1)
            if len(spreads_2y) >= 60
            else None
        )
        d90_ccc = round((ccc - base_ccc) * 100.0, 0)
        d90_hy = round((hy - base_hy) * 100.0, 0)
        code, label_zh, _ = _credit_regime_at(d90_ccc, d90_hy, pctile)

        if prev_regime is None:
            prev_regime = code
            continue
        if code != prev_regime:
            if last_emit_day is not None and (day - last_emit_day).days < cooldown_days:
                continue
            prev_label = {"benign": "信用宽松", "watch": "分化预警", "tightening": "信用收紧"}.get(
                prev_regime, prev_regime
            )
            events.append({
                "date": day_str,
                "category": "credit_regime",
                "clockId": "credit_financing",
                "clockTitle": "B6 边际信用融资体制",
                "fromState": prev_label,
                "toState": label_zh,
                "direction": "tightening" if code in ("watch", "tightening") else "easing",
                "summary": (
                    f"CCC 信用利差升至 {ccc:.2f}%（90D {d90_ccc:+.0f} bps），"
                    f"高收益债 OAS {hy:.2f}%（90D {d90_hy:+.0f} bps），"
                    f"CCC−HY 剪刀差处于近 2 年 {pctile:.0f}% 分位。"
                    if pctile is not None
                    else f"CCC OAS {ccc:.2f}%（90D {d90_ccc:+.0f} bps），HY OAS {hy:.2f}%（90D {d90_hy:+.0f} bps）。"
                ),
                "metrics": {
                    "cccOasPct": round(ccc, 2),
                    "hyOasPct": round(hy, 2),
                    "cccDelta90dBps": int(d90_ccc),
                    "hyDelta90dBps": int(d90_hy),
                    "cccMinusHyPctile2y": pctile,
                },
                "anchor": "section-b6",
                "sourceUrl": "https://fred.stlouisfed.org/series/BAMLH0A3HYC",
            })
            prev_regime = code
            last_emit_day = day

    return events


def _summarize_construction(rows: list[list[Any]], label: str, sid: str) -> dict[str, Any]:
    pts = [{"date": str(d)[:7], "fullDate": str(d), "valueUsdB": round(float(v) / 1000.0, 2)} for d, v in rows]
    latest = pts[-1] if pts else None
    yoy_pct = None
    seq3m_pct = None
    if len(pts) >= 13 and pts[-13]["valueUsdB"] > 0:
        yoy_pct = round((pts[-1]["valueUsdB"] / pts[-13]["valueUsdB"] - 1.0) * 100.0, 1)
    if len(pts) >= 6:
        cur3 = sum(p["valueUsdB"] for p in pts[-3:])
        prev3 = sum(p["valueUsdB"] for p in pts[-6:-3])
        if prev3 > 0:
            seq3m_pct = round((cur3 / prev3 - 1.0) * 100.0, 1)
    from engine.v5_capital_cycle import compute_census_second_derivative

    d2a = compute_census_second_derivative(rows, series_id=sid, label_zh=label)
    return {
        "seriesId": sid,
        "label": label,
        "latestMonth": latest["date"] if latest else None,
        "latestUsdB": latest["valueUsdB"] if latest else None,
        "momPct": d2a.get("momPct"),
        "yoyPct": yoy_pct,
        "seq3m3mPct": seq3m_pct,
        "accel3m3mPp": d2a.get("accel3m3mPp"),
        "peakAccel3m3mPp": d2a.get("peakAccel3m3mPp"),
        "peakAccelMonth": d2a.get("peakAccelMonth"),
        "decelStreakMonths": d2a.get("decelStreakMonths", 0),
        "points": pts[-72:],  # 6 years of monthly SAAR
        "sourceUrl": f"https://fred.stlouisfed.org/series/{sid}",
    }


def line_b6_credit_financing(
    credit_payload: dict[str, Any] | None,
    neocloud_debt_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute Line B6: marginal credit stress regime, US construction proxy, and Neocloud debt."""
    datasets = (credit_payload or {}).get("datasets") or {}
    ccc_rows = datasets.get("BAMLH0A3HYC") or []
    hy_rows = datasets.get("BAMLH0A0HYM2") or []
    ig_rows = datasets.get("BAMLC0A0CM") or []
    dgs10_rows = datasets.get("DGS10") or []
    office_rows = datasets.get("PROFCONS") or []
    power_rows = datasets.get("PRPWRCONS") or []

    def _spread_stats(rows: list[list[Any]]) -> dict[str, Any]:
        if not rows:
            return {"latestDate": None, "latestPct": None, "delta90dBps": None, "delta1yBps": None}
        latest_date, latest_val = str(rows[-1][0]), float(rows[-1][1])
        _, val_90 = _value_near_days_ago(rows, 90, tolerance=12)
        _, val_1y = _value_near_days_ago(rows, 365, tolerance=15)
        return {
            "latestDate": latest_date,
            "latestPct": round(latest_val, 2),
            "delta90dBps": round((latest_val - val_90) * 100.0, 0) if val_90 is not None else None,
            "delta1yBps": round((latest_val - val_1y) * 100.0, 0) if val_1y is not None else None,
        }

    ccc_st = _spread_stats(ccc_rows)
    hy_st = _spread_stats(hy_rows)
    ig_st = _spread_stats(ig_rows)
    dgs10_st = _spread_stats(dgs10_rows)

    # 2Y rolling percentile of (CCC - HY)
    hy_map = {str(d): float(v) for d, v in hy_rows}
    spread_pts: list[tuple[date, str, float]] = []
    for d_str, val in ccc_rows:
        if str(d_str) in hy_map:
            d = _parse_day(d_str)
            if d is not None:
                spread_pts.append((d, str(d_str), float(val) - hy_map[str(d_str)]))

    ccc_minus_hy_bps = None
    ccc_minus_hy_pctile = None
    if spread_pts:
        last_d, _, last_sp = spread_pts[-1]
        ccc_minus_hy_bps = round(last_sp * 100.0, 0)
        cut_2y = last_d - timedelta(days=730)
        win_2y = [sp for d, _, sp in spread_pts if d >= cut_2y]
        if len(win_2y) >= 60:
            ccc_minus_hy_pctile = round(sum(1 for x in win_2y if x <= last_sp) / len(win_2y) * 100.0, 1)

    regime_code, regime_label, regime_tone = _credit_regime_at(
        ccc_st["delta90dBps"], hy_st["delta90dBps"], ccc_minus_hy_pctile
    )
    if regime_code == "tightening":
        regime_summary = (
            f"边际融资红灯：CCC 利差 {ccc_st['latestPct']:.2f}%（90D {ccc_st['delta90dBps']:+.0f} bps）与高收益债 OAS "
            f"{hy_st['latestPct']:.2f}%（90D {hy_st['delta90dBps']:+.0f} bps）同步显著走阔，高杠杆算力云再融资窗口承压。"
            if ccc_st["latestPct"] is not None and hy_st["latestPct"] is not None
            else "边际信用利差同步走阔，融资窗口收紧。"
        )
    elif regime_code == "watch":
        regime_summary = (
            f"信用分化预警：最弱借款人（CCC OAS {ccc_st['latestPct']:.2f}%，90D {ccc_st['delta90dBps']:+.0f} bps）"
            f"明显走阔，CCC−HY 剪刀差处于近 2 年 {ccc_minus_hy_pctile:.0f}% 分位，需盯紧高杠杆 Neocloud 融资成本。"
            if ccc_st["latestPct"] is not None and ccc_st["delta90dBps"] is not None and ccc_minus_hy_pctile is not None
            else "CCC 信用利差出现走阔分化，需跟踪边际融资成本。"
        )
    else:
        regime_summary = (
            f"信用市场整体平稳：CCC OAS {ccc_st['latestPct']:.2f}%（90D {ccc_st['delta90dBps']:+.0f} bps），"
            f"HY OAS {hy_st['latestPct']:.2f}%，暂未出现全市场高收益抽贷。"
            if ccc_st["latestPct"] is not None and ccc_st["delta90dBps"] is not None and hy_st["latestPct"] is not None
            else "信用利差处于历史正常区间。"
        )

    regime_transitions = _extract_credit_regime_transitions(ccc_rows, hy_rows)

    # Compact daily points (last ~2.5 years / 650 trading days for fast static bundle)
    def _compact_daily(rows: list[list[Any]], limit: int = 650) -> list[dict[str, Any]]:
        return [{"date": str(d), "value": round(float(v), 3)} for d, v in rows[-limit:]]

    office_con = _summarize_construction(office_rows, "美私人办公土建（含数据中心父口径 · SAAR）", "PROFCONS")
    power_con = _summarize_construction(power_rows, "美私人电力土建（SAAR）", "PRPWRCONS")

    debt_raw = neocloud_debt_payload or {}
    debt_peers = debt_raw.get("peers") or []

    return {
        "asOf": ccc_st["latestDate"] or hy_st["latestDate"],
        "regime": {
            "code": regime_code,
            "label": regime_label,
            "tone": regime_tone,
            "summary": regime_summary,
            "rules": {
                "tightening": "CCC OAS 90D ≥ +200 bps 且 HY OAS 90D ≥ +75 bps",
                "watch": "CCC OAS 90D ≥ +150 bps 或 CCC−HY 利差 ≥ 近 2 年 85 分位",
            },
        },
        "spreads": {
            "ccc": ccc_st,
            "hy": hy_st,
            "ig": ig_st,
            "dgs10": dgs10_st,
            "cccMinusHyBps": ccc_minus_hy_bps,
            "cccMinusHyPctile2y": ccc_minus_hy_pctile,
            "series": {
                "ccc": _compact_daily(ccc_rows),
                "hy": _compact_daily(hy_rows),
                "ig": _compact_daily(ig_rows),
                "dgs10": _compact_daily(dgs10_rows),
            },
        },
        "construction": {
            "office": office_con,
            "power": power_con,
            "scopeNote": (
                "来源：US Census C30 建筑支出（经 FRED 官方镜像 PROFCONS / PRPWRCONS，季调年率 SAAR）。"
                "PROFCONS 为含数据中心的私人办公父口径，不含土地与 GPU 服务器设备；独立 Data Center Excel 源受 Cloudflare 拦阻已记入已拒清单。"
            ),
        },
        "neocloudDebt": {
            "asOf": debt_raw.get("lastDataDate"),
            "peers": debt_peers,
            "omittedPeers": debt_raw.get("omittedPeers") or [],
            "scopeNote": (
                "仅统计美股季度 10-Q/10-K 上市算力云/托管运营商（SEC EDGAR XBRL）；严禁与 Big-4 云厂商现金 CAPEX 或债务直接加总。"
            ),
        },
        "regimeTransitions": regime_transitions,
    }


def line_c4c_ecosystem_proxies(ecosystem_payload: dict[str, Any] | None) -> dict[str, Any]:
    """Package C4c non-revenue high-frequency developer ecosystem proxy metrics."""
    raw = ecosystem_payload or {}
    pkgs = raw.get("packages") or []
    summary = raw.get("summary") or {}
    return {
        "asOf": raw.get("lastDataDate"),
        "refreshStatus": raw.get("refreshStatus") or "missing",
        "medianGrowth4wPct": summary.get("medianGrowth4wPct"),
        "trackedCount": summary.get("trackedCount", len(pkgs)),
        "acceleratingCount": summary.get("acceleratingCount", 0),
        "packages": pkgs,
        "scopeWarning": raw.get(
            "scopeWarning",
            "高频生态代理（非收入）：npm 与 PyPI SDK 下载量包含 CI/测试与免费调用，仅反映开发者集成加速度，严禁等同付费应用收入。",
        ),
    }


def load_frozen_gpu_history(path: Path | None = None) -> dict[str, Any]:
    """Load and SHA-256-verify the frozen 2023-2026 historical GPU rental reference anchor."""
    target = path or (ROOT / "data" / "frozen_gpu_history_2023_2026.json")
    if not target.exists():
        return {}
    raw_bytes = target.read_bytes()
    payload = json.loads(raw_bytes.decode("utf-8"))
    payload["artifactSha256"] = hashlib.sha256(raw_bytes).hexdigest()[:16]
    return payload


ALL_COLLECTOR_OUTPUTS: dict[str, str] = {
    "openrouter_active_prices": "tracker_data/backfills/openrouter_active_price_history.json",
    "openrouter_usage": "tracker_data/backfills/openrouter_cost_index.json",
    "sec_capex": "tracker_data/backfills/capex_official_history.json",
    "sec_supply_chain": "tracker_data/backfills/sec_supply_chain.json",
    "gpu_orderbook": "tracker_data/archive/orderbook/index.json",
    "gpu_availability_multisource": "tracker_data/backfills/gpu_availability_multisource.json",
    "reference_indices": "tracker_data/backfills/reference_index_history.json",
    "neocloud_provider_prices": "tracker_data/archive/neocloud/index.json",
    "neocloud_gap_backfill": "tracker_data/archive/neocloud/index.json",
    "epoch_supply": "tracker_data/backfills/epoch_chip_sales.json",
    "fred_cost_anchors": "tracker_data/backfills/fred_cost_anchors.json",
    "throughput_benchmarks": "tracker_data/backfills/inferencex_benchmarks.json",
    "grabgpu_market": "tracker_data/backfills/gpu_market_stock.json",
    "taiwan_supply_chain": "tracker_data/backfills/taiwan_supply_chain_revenue.json",
    "credit_financing": "tracker_data/backfills/credit_financing.json",
    "neocloud_debt": "tracker_data/backfills/neocloud_debt.json",
    "ecosystem_proxies": "tracker_data/backfills/ecosystem_proxies.json",
    "eia_grid_permitting": "tracker_data/backfills/eia_grid_permitting.json",
    "memory_prices": "tracker_data/backfills/memory_prices.json",
}


def _extract_last_data_date(bp: dict[str, Any], file_path: Path | None = None) -> str | None:
    """Extract the most accurate YYYY-MM-DD data date from a tracker backfill/archive JSON."""
    if not isinstance(bp, dict):
        return None
    for key in ("lastDataDate", "asOfDate", "asOf", "latestDate"):
        val = bp.get(key)
        if isinstance(val, str) and len(val) >= 10 and val[:4].isdigit():
            return val[:10]
    data_sub = bp.get("data")
    if isinstance(data_sub, dict):
        for key in ("asOf", "asOfDate", "lastDataDate"):
            val = data_sub.get(key)
            if isinstance(val, str) and len(val) >= 10 and val[:4].isdigit():
                return val[:10]
    # Monthly archive index.json -> read latest month's .json.gz for exact max row date
    months = bp.get("months")
    if isinstance(months, list) and months:
        cand_dates = []
        for m in months:
            if isinstance(m, dict):
                for mk in ("maxDate", "max_date", "endDate", "lastDate"):
                    mv = m.get(mk)
                    if isinstance(mv, str) and len(mv) >= 10 and mv[:4].isdigit():
                        cand_dates.append(mv[:10])
        if cand_dates:
            return max(cand_dates)
        if file_path is not None:
            latest_m = max(
                (m for m in months if isinstance(m, dict) and m.get("file")),
                key=lambda x: str(x.get("month") or ""),
                default=None,
            )
            if latest_m:
                gz_path = file_path.parent / str(latest_m["file"])
                if gz_path.exists():
                    try:
                        import gzip

                        with gzip.open(gz_path, "rt", encoding="utf-8") as fh:
                            m_payload = json.load(fh)
                        m_rows = m_payload if isinstance(m_payload, list) else (m_payload.get("rows") or [])
                        mdates = [
                            str(r.get("date") or "")[:10]
                            for r in m_rows
                            if isinstance(r, dict) and r.get("date")
                        ]
                        mdates = [d for d in mdates if len(d) == 10 and d[:4].isdigit()]
                        if mdates:
                            return max(mdates)
                    except Exception:
                        pass
        meta = bp.get("metadata")
        if isinstance(meta, dict):
            for mk in ("fetchedAt", "asOfDate", "lastDataDate"):
                mv = meta.get(mk)
                if isinstance(mv, str) and len(mv) >= 10 and mv[:4].isdigit():
                    return mv[:10]
    # OpenRouter weekly cost index
    weeks = bp.get("weeks")
    if isinstance(weeks, list) and weeks:
        wdates = [str(w.get("date") or "")[:10] for w in weeks if isinstance(w, dict) and w.get("date")]
        wdates = [d for d in wdates if len(d) == 10 and d[:4].isdigit()]
        if wdates:
            return max(wdates)
    # SEC CAPEX cacheCoverage
    cc = bp.get("cacheCoverage")
    if isinstance(cc, dict) and cc:
        cdates = [
            str(v.get("latestDate") or "")[:10]
            for v in cc.values()
            if isinstance(v, dict) and v.get("latestDate")
        ]
        cdates = [d for d in cdates if len(d) == 10 and d[:4].isdigit()]
        if cdates:
            return max(cdates)
    # FRED / Reference datasets dict
    ds = bp.get("datasets")
    if isinstance(ds, dict) and ds:
        ddates = []
        for rows in ds.values():
            if not isinstance(rows, list) or not rows:
                continue
            last = rows[-1]
            if isinstance(last, list) and last and isinstance(last[0], str) and len(last[0]) >= 10:
                ddates.append(last[0][:10])
            elif isinstance(last, dict):
                d_str = str(last.get("date") or "")[:10]
                if len(d_str) == 10 and d_str[:4].isdigit():
                    ddates.append(d_str)
        if ddates:
            return max(ddates)
    # Rows list
    rows_top = bp.get("rows")
    if isinstance(rows_top, list) and rows_top:
        rdates = [
            str(r.get("date") or r.get("periodEnd") or "")[:10]
            for r in rows_top
            if isinstance(r, dict) and (r.get("date") or r.get("periodEnd"))
        ]
        rdates = [d for d in rdates if len(d) == 10 and d[:4].isdigit()]
        if rdates:
            return max(rdates)
    # Epoch quarterly fallback
    lcq = bp.get("latestCompleteQuarter")
    if isinstance(lcq, str) and len(lcq) == 7 and "-Q" in lcq:
        yr, qn = lcq.split("-Q", 1)
        q_end = {"1": "03-31", "2": "06-30", "3": "09-30", "4": "12-31"}.get(qn)
        if yr.isdigit() and q_end:
            return f"{yr}-{q_end}"
    for key in ("capturedAt", "fetchedAt", "generatedAt", "generated_at"):
        val = bp.get(key)
        if isinstance(val, str) and len(val) >= 10 and val[:4].isdigit():
            return val[:10]
    return None


def build_coverage_payload(
    registry_path: Path | None = None,
    status_path: Path | None = None,
    root: Path | None = None,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Merge coverage_registry.yml with deploy_refresh_status.json into coverage.json."""
    base = root or ROOT
    reg_file = registry_path or (base / "data" / "coverage_registry.yml")
    st_file = status_path or (base / "tracker_data" / "deploy_refresh_status.json")

    registry: dict[str, Any] = {}
    if reg_file.exists():
        registry = yaml.safe_load(reg_file.read_text(encoding="utf-8")) or {}

    deploy_status: dict[str, Any] = {}
    if st_file.exists():
        try:
            deploy_status = json.loads(st_file.read_text(encoding="utf-8"))
        except Exception:
            deploy_status = {}

    sources_list = deploy_status.get("sources") or []
    source_map = {str(s.get("source")): dict(s) for s in sources_list if isinstance(s, dict)}

    # Ensure ALL 19 collectors (including newly added eia_grid_permitting & memory_prices)
    # are represented and have real lastDataDate populated from actual tracker files.
    for sid, rel_out in ALL_COLLECTOR_OUTPUTS.items():
        bpath = base / rel_out
        if sid not in source_map:
            if bpath.exists():
                try:
                    bp = json.loads(bpath.read_text(encoding="utf-8"))
                    inferred_date = _extract_last_data_date(bp, bpath)
                    qw = bp.get("quality") or []
                    source_map[sid] = {
                        "source": sid,
                        "status": bp.get("refreshStatus", "fresh"),
                        "publishable": bp.get("publishable", True),
                        "blocking": False,
                        "lastDataDate": inferred_date,
                        "qualityWarnings": qw,
                        "output": rel_out,
                    }
                except Exception:
                    pass
        else:
            row = source_map[sid]
            if not row.get("output"):
                row["output"] = rel_out
            if not row.get("lastDataDate") and bpath.exists():
                try:
                    bp = json.loads(bpath.read_text(encoding="utf-8"))
                    inferred_date = _extract_last_data_date(bp, bpath)
                    if inferred_date:
                        row["lastDataDate"] = inferred_date
                except Exception:
                    pass

    collectors: list[dict[str, Any]] = []
    for sid, row in sorted(source_map.items()):
        qw = row.get("qualityWarnings")
        warn_count = len(qw) if isinstance(qw, list) else (int(qw) if isinstance(qw, int) else 0)
        st = str(row.get("status") or "unknown")
        healthy = st in ("fresh", "current_for_frequency") and warn_count == 0
        collectors.append({
            "source": sid,
            "status": st,
            "healthy": healthy,
            "blocking": bool(row.get("blocking", True)),
            "publishable": bool(row.get("publishable", True)),
            "lastDataDate": row.get("lastDataDate"),
            "staleDays": row.get("staleDays"),
            "warningCount": warn_count,
            "output": row.get("output"),
        })

    indicators = registry.get("indicators") or []
    rejected = registry.get("rejectedSources") or []

    full_cnt = sum(1 for i in indicators if i.get("status") == "full")
    partial_cnt = sum(1 for i in indicators if i.get("status") == "partial")
    proxy_cnt = sum(1 for i in indicators if i.get("status") == "proxy")
    manual_cnt = sum(1 for i in indicators if i.get("status") == "manual")
    healthy_collectors = sum(1 for c in collectors if c["healthy"])

    cov_generated_at = (
        generated_at
        or datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    )
    return {
        "schemaVersion": 5,
        "registryVersion": registry.get("version") or "2026-12-30.5",
        "generatedAt": cov_generated_at,
        "lastRefreshAt": deploy_status.get("generatedAt"),
        "publishable": deploy_status.get("publishable", True),
        "summary": {
            "totalIndicators": len(indicators),
            "fullCount": full_cnt,
            "partialCount": partial_cnt,
            "proxyCount": proxy_cnt,
            "manualCount": manual_cnt,
            "rejectedCount": len(rejected),
            "totalCollectors": len(collectors),
            "healthyCollectors": healthy_collectors,
        },
        "indicators": indicators,
        "collectors": collectors,
        "rejectedSources": rejected,
    }


def _is_openrouter_51_52_jitter(
    cid: str, prev_state: str | None, cur_state: str | None, prev_metrics: dict[str, Any], cur_metrics: dict[str, Any]
) -> bool:
    """Filter rolling calendar-boundary 51<->52 week jitter in demand_unit_economics."""
    if cid != "demand_unit_economics":
        return False
    if {prev_state, cur_state} != {"Observing", "Trend"}:
        return False
    pw = prev_metrics.get("completeWeeks")
    cw = cur_metrics.get("completeWeeks")
    if isinstance(pw, int) and isinstance(cw, int) and {pw, cw} == {51, 52}:
        return True
    return False


def build_transitions_ledger(
    history_dir: Path | None = None,
    credit_analysis: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Mine real four-clock state/direction/divergence transitions + credit regime shifts."""
    hdir = history_dir or (ROOT / "tracker_data" / "thesis_states" / "history")
    files = sorted(hdir.glob("*.json")) if hdir.exists() else []

    prev_map: dict[str, dict[str, Any]] = {}
    events: list[dict[str, Any]] = []
    filtered_jitter = 0

    anchor_by_clock = {
        "supply_price": "section-b1",
        "capacity": "section-b3",
        "demand_unit_economics": "section-c3",
        "commitment": "section-b4",
        "commitment_monetization": "section-b4",
    }
    zh_clock_name = {
        "supply_price": "B · 算力租金",
        "capacity": "B · 供给深度",
        "demand_unit_economics": "C · 需求与推理经济",
        "commitment": "B · 巨头资本开支",
        "commitment_monetization": "B · 巨头开支与变现",
    }
    en_clock_name = {
        "supply_price": "B · Compute Rent",
        "capacity": "B · Supply Depth",
        "demand_unit_economics": "C · Demand & Inference Economics",
        "commitment": "B · Hyperscaler CAPEX",
        "commitment_monetization": "B · Hyperscaler CAPEX & Monetization",
    }
    zh_state_map = {
        "Observing": "观察期",
        "Trend": "趋势形成",
        "Confirmed": "趋势确认",
        "Inflection Watch": "拐点观察",
        "Confirmed Inflection": "拐点确认",
    }
    zh_dir_map = {
        "intensifying": "强化",
        "easing": "趋缓",
        "loosening": "趋缓",
        "diverging": "分化",
        "tightening": "收紧",
        "neutral": "中性",
    }

    def _fmt_zh_state(st: str, dr: Any) -> str:
        base = zh_state_map.get(st, st)
        if dr and str(dr) in zh_dir_map and str(dr) != "neutral":
            return f"{base}（{zh_dir_map[str(dr)]}）"
        return base

    def _fmt_en_state(st: str, dr: Any) -> str:
        if dr and str(dr) != "neutral":
            return f"{st} ({dr})"
        return st

    def _is_crawler_warmup_noise(summary_txt: str) -> bool:
        return any(
            tok in summary_txt
            for tok in ("订单簿深度已积累", "积累订单簿至", "有效日（当前", "下一财报季追加季度行")
        )

    def _clean_transition_summary(summary_txt: str) -> str:
        if "面板已达标可连线" in summary_txt and "均未满足" in summary_txt:
            return "30D/90D 涨幅暂回落至确认阈值以下，回归趋势观察。"
        return summary_txt[:180]

    filtered_warmup = 0
    filtered_noop = 0

    for fpath in files:
        day = fpath.stem
        try:
            snap = json.loads(fpath.read_text(encoding="utf-8"))
        except Exception:
            continue
        for c in snap.get("clocks") or []:
            cid = str(c.get("clock_id") or "")
            if not cid:
                continue
            state = str(c.get("state") or "")
            direction = c.get("direction")
            metrics = c.get("metrics") or {}
            div = tuple(sorted(metrics.get("divergentFamilies") or []))
            sig = (state, direction, div)
            raw_summary = str(c.get("stateBasis") or c.get("next_proof_point") or "")

            if cid in prev_map:
                p = prev_map[cid]
                if p["sig"] != sig:
                    if _is_openrouter_51_52_jitter(cid, p["state"], state, p["metrics"], metrics):
                        filtered_jitter += 1
                    elif _is_crawler_warmup_noise(raw_summary):
                        filtered_warmup += 1
                    else:
                        from_lbl = _fmt_zh_state(p["state"], p["direction"])
                        to_lbl = _fmt_zh_state(state, direction)
                        from_lbl_en = _fmt_en_state(p["state"], p["direction"])
                        to_lbl_en = _fmt_en_state(state, direction)
                        if p["div"] != div and div:
                            to_lbl += f" · 分化:{'/'.join(div)}"
                            to_lbl_en += f" · Div:{'/'.join(div)}"
                        if from_lbl == to_lbl:
                            filtered_noop += 1
                        else:
                            events.append({
                                "date": day,
                                "category": "clock_transition",
                                "clockId": cid,
                                "clockTitle": zh_clock_name.get(cid, str(c.get("title") or cid)),
                                "clockTitleEn": en_clock_name.get(cid, str(c.get("title") or cid)),
                                "fromState": from_lbl,
                                "toState": to_lbl,
                                "fromStateEn": from_lbl_en,
                                "toStateEn": to_lbl_en,
                                "direction": direction or "neutral",
                                "summary": _clean_transition_summary(raw_summary),
                                "anchor": anchor_by_clock.get(cid, "overview"),
                            })
            prev_map[cid] = {
                "sig": sig,
                "state": state,
                "direction": direction,
                "div": div,
                "metrics": metrics,
            }

    # Merge credit regime transitions (already filtered with 30-day cooldown)
    credit_events = (credit_analysis or {}).get("regimeTransitions") or []
    for ce in credit_events:
        if ce.get("fromState") == ce.get("toState"):
            filtered_noop += 1
            continue
        if ce.get("clockTitle") == "B6 边际信用融资体制":
            ce = dict(ce, clockTitle="B6 · 边际信用融资", clockTitleEn="B6 · Marginal Credit Regime")
        elif "clockTitleEn" not in ce:
            ce = dict(ce, clockTitleEn="B6 · Marginal Credit Regime")
        events.append(ce)
    events.sort(key=lambda e: (str(e.get("date") or ""), str(e.get("clockId") or "")), reverse=True)

    first_day = files[0].stem if files else None
    last_day = files[-1].stem if files else None
    return {
        "schemaVersion": 5,
        "historyWindowStart": first_day,
        "historyWindowEnd": last_day,
        "snapshotsAudited": len(files),
        "filteredJitterCount": filtered_jitter,
        "filteredWarmupCount": filtered_warmup,
        "filteredNoopCount": filtered_noop,
        "totalEvents": len(events),
        "events": events[:40],
    }


def _norm_spark(points: list[dict[str, Any]], date_key: str = "date", val_key: str = "value", max_pts: int = 24) -> list[dict[str, Any]]:
    clean = [
        {"date": str(p.get(date_key) or ""), "value": float(p[val_key])}
        for p in points
        if p.get(date_key) and isinstance(p.get(val_key), (int, float))
    ]
    if not clean:
        return []
    if len(clean) > max_pts:
        step = (len(clean) - 1) / (max_pts - 1)
        clean = [clean[round(i * step)] for i in range(max_pts)]
    return clean


def build_fracture_cards(
    line_a: dict[str, Any],
    line_b: dict[str, Any],
    line_c: dict[str, Any],
) -> list[dict[str, Any]]:
    """Build 4 deterministic cross-layer cycle fracture diagnostic cards (F1-F4)."""
    cards: list[dict[str, Any]] = []

    # F1: Supply (Taiwan 3M seq/yoy) x Rent (B200 Ornn real transaction)
    tw_comp = [
        r for r in ((line_a.get("taiwanSupplyChain") or {}).get("compositeMonthly") or [])
        if r.get("completeMonth") is not False and r.get("fourLinkMedianSeq3m3mPct") is not None
    ]
    tw_last = tw_comp[-1] if tw_comp else {}
    tw_seq = tw_last.get("fourLinkMedianSeq3m3mPct")
    b200_series = [
        {"date": r["date"], "value": r["ornnUsdHr"]}
        for r in ((((line_b.get("b2Basis") or {}).get("byGpu") or {}).get("B200") or {}).get("series") or [])
        if r.get("ornnUsdHr") is not None
    ]
    b200_drop = None
    if b200_series:
        peak_v = max(p["value"] for p in b200_series)
        if peak_v > 0:
            b200_drop = round((b200_series[-1]["value"] / peak_v - 1.0) * 100.0, 1)

    if isinstance(tw_seq, (int, float)) and isinstance(b200_drop, (int, float)) and tw_seq >= 10.0 and b200_drop <= -10.0:
        f1_st, f1_lbl, f1_lbl_en, f1_tone = "fracture", "早期撕裂", "Early Fracture", "danger"
    elif isinstance(tw_seq, (int, float)) and isinstance(b200_drop, (int, float)) and tw_seq >= 5.0 and b200_drop <= -5.0:
        f1_st, f1_lbl, f1_lbl_en, f1_tone = "diverging", "轻度分化", "Mild Divergence", "watch"
    else:
        f1_st, f1_lbl, f1_lbl_en, f1_tone = "aligned", "同向共振", "Aligned", "positive"

    cards.append({
        "id": "F1",
        "pair": "供给 × 租金",
        "pairEn": "Supply × Rent",
        "title": "上游台系出货 vs B200 实成交租金",
        "titleEn": "Taiwan Supply Shipments vs. B200 Realized Rent",
        "status": f1_st,
        "statusLabel": f1_lbl,
        "statusLabelEn": f1_lbl_en,
        "tone": f1_tone,
        "evidenceBadge": "实测",
        "evidenceBadgeEn": "Observed",
        "readingA": f"台系近3月环比 {tw_seq:+.1f}%" if isinstance(tw_seq, (int, float)) else "台系环比 —",
        "readingAEn": f"TW 3M/3M {tw_seq:+.1f}%" if isinstance(tw_seq, (int, float)) else "TW 3M/3M —",
        "readingB": f"B200 实成交离峰 {b200_drop:+.1f}%" if isinstance(b200_drop, (int, float)) else "B200 实成交 —",
        "readingBEn": f"B200 realized {b200_drop:+.1f}% vs peak" if isinstance(b200_drop, (int, float)) else "B200 realized —",
        "storyAlert": f"台系出货环比 {tw_seq:+.1f}% 仍在冲高，B200 大单实成交已离峰 {b200_drop:+.1f}%" if isinstance(tw_seq, (int, float)) and isinstance(b200_drop, (int, float)) else "上游出货与旗舰租金出现分化",
        "storyAlertEn": f"Taiwan shipments are still surging ({tw_seq:+.1f}% 3M/3M) while B200 realized rent sits {b200_drop:+.1f}% below peak" if isinstance(tw_seq, (int, float)) and isinstance(b200_drop, (int, float)) else "Upstream shipments and flagship rent are diverging",
        "watchFor": "上游月营收环比仍在冲高，而当代旗舰卡实成交租金率先转跌 → 典型产能滞后过剩前兆。",
        "watchForEn": "Upstream monthly revenue keeps accelerating while flagship realized rent turns lower first — classic lagged oversupply early warning.",
        "seriesA": {"name": "台系近3月环比 (%)", "nameEn": "TW 3M/3M Revenue (%)", "points": _norm_spark(tw_comp[-18:], "month", "fourLinkMedianSeq3m3mPct")},
        "seriesB": {"name": "B200 实成交租金 ($/h)", "nameEn": "B200 Realized Rent ($/h)", "points": _norm_spark(b200_series)},
        "sandboxIds": ["line_a:taiwan_3m_yoy", "line_b:ornn_b200", "gpu:B200"],
        "anchor": "section-b2",
    })

    # F2: Cash Burn (Big-4 single-Q FCF%) x Downstream Monetization (OpenRouter weekly spend $M)
    fins = (line_b.get("b4b5Hyperscaler") or {}).get("financials") or []
    big4 = {"Microsoft", "Amazon", "Alphabet", "Meta"}
    q_buckets: dict[str, dict[str, float]] = {}
    for row in fins:
        if row.get("company") not in big4 or not row.get("calendarQuarter"):
            continue
        q = str(row["calendarQuarter"])
        b = q_buckets.setdefault(q, {"num": 0.0, "rev": 0.0, "neg": 0, "cnt": 0})
        rev = row.get("revenueUsdB")
        econ_fcf = row.get("econFcfUsdB")
        if isinstance(econ_fcf, (int, float)) and isinstance(rev, (int, float)) and rev > 0:
            fcf = float(econ_fcf)
        else:
            ocf = row.get("ocfUsdB")
            capex = row.get("capexUsdB")
            lease = (
                row.get("finLeasePrincipalUsdB")
                if row.get("finLeasePrincipalUsdB") is not None
                else (row.get("financeLeaseRepayUsdB") or 0.0)
            )
            if not (isinstance(ocf, (int, float)) and isinstance(capex, (int, float)) and isinstance(rev, (int, float)) and rev > 0):
                continue
            fcf = float(ocf) - float(capex) - (float(lease) if isinstance(lease, (int, float)) else 0.0)
        b["num"] += fcf
        b["rev"] += float(rev)
        b["cnt"] += 1
        if fcf < 0:
            b["neg"] += 1
    big4_q_series = [
        {"date": q, "value": round(v["num"] / v["rev"] * 100.0, 2), "neg": int(v["neg"]), "cnt": int(v["cnt"])}
        for q, v in sorted(q_buckets.items())
        if v["cnt"] >= 3 and v["rev"] > 0
    ]
    last_fcf = big4_q_series[-1] if big4_q_series else {}
    c3_weeks = (line_c.get("c3SpendBarbell") or {}).get("weeklySpendCorridor") or []
    c3_spend = [
        {
            "date": w["date"],
            "value": round(
                float(w["midpointUsdM"])
                if w.get("midpointUsdM") is not None
                else (float(w.get("floor15to1Cache75UsdM", 0)) + float(w.get("ceiling4to1UsdM", 0))) / 2.0,
                2,
            ),
        }
        for w in c3_weeks
        if w.get("date") and (w.get("midpointUsdM") is not None or w.get("ceiling4to1UsdM") is not None)
    ]
    spend_latest = c3_spend[-1]["value"] if c3_spend else None
    spend_4w_pct = None
    if len(c3_spend) >= 8:
        cur4 = sum(p["value"] for p in c3_spend[-4:])
        prev4 = sum(p["value"] for p in c3_spend[-8:-4])
        if prev4 > 0:
            spend_4w_pct = round((cur4 / prev4 - 1.0) * 100.0, 1)
    fcf_val = last_fcf.get("value")
    neg_cnt = last_fcf.get("neg", 0)

    if isinstance(fcf_val, (int, float)) and fcf_val <= 2.0 and neg_cnt >= 3:
        f2_st, f2_lbl, f2_lbl_en, f2_tone = "fracture", "现金逼近红线", "Cash Near Redline", "danger"
    elif isinstance(fcf_val, (int, float)) and fcf_val <= 8.0:
        f2_st, f2_lbl, f2_lbl_en, f2_tone = "diverging", "资本开支承压", "CAPEX Strain", "watch"
    else:
        f2_st, f2_lbl, f2_lbl_en, f2_tone = "aligned", "造血覆盖开支", "Cash Covers CAPEX", "positive"

    spend_read = (
        f"路由周支出 ${spend_latest:.1f}M" + (f"（近4周 {spend_4w_pct:+.1f}%）" if spend_4w_pct is not None else "")
        if spend_latest is not None
        else "路由周支出 —"
    )
    spend_read_en = (
        f"Router spend ${spend_latest:.1f}M/wk" + (f" ({spend_4w_pct:+.1f}% 4W)" if spend_4w_pct is not None else "")
        if spend_latest is not None
        else "Router spend —"
    )
    if isinstance(spend_4w_pct, (int, float)) and spend_4w_pct >= 0:
        f2_watch = f"四大云厂单季扣租赁自由现金流已跌破 0% 水位；虽下游路由周支出维持增长（近4周 {spend_4w_pct:+.1f}%），但绝对变现体量尚难覆盖百亿级资本开支 → 回报期拉长。"
        f2_watch_en = f"Big-4 single-Q ex-lease FCF dropped below 0%; while router USD spend is still growing ({spend_4w_pct:+.1f}% 4W), absolute monetization scale lags quarterly CAPEX -> payback stretches."
    else:
        f2_watch = "四大云厂单季扣租赁自由现金流跌破 0% 水位，同时下游路由美元支出同步走弱 → 资本开支回报期显著拉长。"
        f2_watch_en = "Big-4 single-Q ex-lease FCF dropped below 0% alongside softening downstream router USD spend -> CAPEX payback stretches sharply."

    cards.append({
        "id": "F2",
        "pair": "烧钱 × 变现",
        "pairEn": "Cash Burn × Monetization",
        "title": "四大云厂单季扣租赁 FCF% vs 路由周支出",
        "titleEn": "Big-4 Single-Q Ex-Lease FCF% vs. Router Weekly Spend",
        "status": f2_st,
        "statusLabel": f2_lbl,
        "statusLabelEn": f2_lbl_en,
        "tone": f2_tone,
        "evidenceBadge": "实测",
        "evidenceBadgeEn": "Observed",
        "readingA": f"四大云厂单季 FCF 率 {fcf_val:+.1f}%（{neg_cnt}/4 转负）" if isinstance(fcf_val, (int, float)) else "四大云厂 FCF —",
        "readingAEn": f"Big-4 Single-Q FCF {fcf_val:+.1f}% ({neg_cnt}/4 neg)" if isinstance(fcf_val, (int, float)) else "Big-4 FCF —",
        "readingB": spend_read,
        "readingBEn": spend_read_en,
        "storyAlert": f"四大云厂单季 FCF 率跌至 {fcf_val:+.1f}%（{neg_cnt}/4 家转负），下游路由周支出约 ${spend_latest:.0f}M" if isinstance(fcf_val, (int, float)) and spend_latest is not None else "云厂资本开支压低自由现金流",
        "storyAlertEn": f"Big-4 single-Q ex-lease FCF fell to {fcf_val:+.1f}% ({neg_cnt}/4 negative), while public router spend runs ~${spend_latest:.0f}M/wk" if isinstance(fcf_val, (int, float)) and spend_latest is not None else "Hyperscaler CAPEX is compressing free cash flow",
        "watchFor": f2_watch,
        "watchForEn": f2_watch_en,
        "seriesA": {"name": "四大云厂单季扣租赁 FCF%", "nameEn": "Big-4 Single-Q Ex-Lease FCF%", "points": _norm_spark(big4_q_series[-10:])},
        "seriesB": {"name": "OpenRouter 估算周支出中值 ($M)", "nameEn": "OpenRouter Implied Weekly Spend ($M)", "points": _norm_spark(c3_spend[-24:])},
        "sandboxIds": ["line_c:openrouter_vol", "line_c:us3_otpi", "gpu:B200"],
        "anchor": "section-b4",
    })

    # F3: Marginal Credit Tier Bifurcation (CCC vs Investment Grade OAS) + Levered Neocloud Exposure
    b6 = line_b.get("b6Credit") or {}
    ccc_info = ((b6.get("spreads") or {}).get("ccc")) or {}
    ig_info = ((b6.get("spreads") or {}).get("ig")) or {}
    ccc_series = ((b6.get("spreads") or {}).get("series") or {}).get("ccc") or []
    ig_series = ((b6.get("spreads") or {}).get("series") or {}).get("ig") or []
    reg = b6.get("regime") or {}
    peers = ((b6.get("neocloudDebt") or {}).get("peers")) or []
    crwv = next((p for p in peers if p.get("ticker") == "CRWV"), peers[0] if peers else {})

    reg_code = reg.get("code", "benign")
    if reg_code == "tightening":
        f3_st, f3_lbl, f3_lbl_en, f3_tone = "fracture", "融资窗口收紧", "Credit Tightening", "danger"
    elif reg_code == "watch":
        f3_st, f3_lbl, f3_lbl_en, f3_tone = "diverging", "信用分化预警", "Credit Bifurcation Watch", "watch"
    else:
        f3_st, f3_lbl, f3_lbl_en, f3_tone = "aligned", "信用窗口平稳", "Credit Window Benign", "positive"

    ccc_pct = ccc_info.get("latestPct")
    ccc_90 = ccc_info.get("delta90dBps")
    ig_pct = ig_info.get("latestPct")
    crwv_x = crwv.get("capexToOcfX")
    crwv_debt = crwv.get("totalDebtB")
    crwv_tag = f" · 敞口 {crwv.get('ticker', 'CRWV')} 负债 ${crwv_debt:.1f}B ({crwv_x:.1f}×)" if crwv_debt and crwv_x else ""
    crwv_tag_en = f" · {crwv.get('ticker', 'CRWV')} Debt ${crwv_debt:.1f}B ({crwv_x:.1f}x)" if crwv_debt and crwv_x else ""
    cards.append({
        "id": "F3",
        "pair": "融资 × 杠杆",
        "pairEn": "Credit × Leverage",
        "title": "高风险垃圾债 vs 投资级信用分层撕裂",
        "titleEn": "CCC High-Yield vs. Investment-Grade Credit Split",
        "status": f3_st,
        "statusLabel": f3_lbl,
        "statusLabelEn": f3_lbl_en,
        "tone": f3_tone,
        "evidenceBadge": "实测",
        "evidenceBadgeEn": "Observed",
        "readingA": f"CCC 利差 {ccc_pct:.2f}%（90D {ccc_90:+.0f} 基点）" if ccc_pct is not None and ccc_90 is not None else "CCC 利差 —",
        "readingAEn": f"CCC OAS {ccc_pct:.2f}% ({ccc_90:+.0f}bp 90D)" if ccc_pct is not None and ccc_90 is not None else "CCC OAS —",
        "readingB": (f"投资级 IG {ig_pct:.2f}%{crwv_tag}" if ig_pct is not None else f"投资级 IG —{crwv_tag}"),
        "readingBEn": (f"IG OAS {ig_pct:.2f}%{crwv_tag_en}" if ig_pct is not None else f"IG OAS —{crwv_tag_en}"),
        "storyAlert": f"高风险借债利率 90 天飙升 +{ccc_90/100:.1f} 个百分点（CCC {ccc_pct:.1f}% vs 投资级 {ig_pct:.2f}%），CoreWeave 等高杠杆算力云承压" if ccc_pct is not None and ccc_90 is not None and ig_pct is not None else "边际信用利差分层走阔",
        "storyAlertEn": f"CCC junk spreads widened {ccc_90:+.0f}bp over 90D (CCC {ccc_pct:.1f}% vs IG {ig_pct:.2f}%), pressuring levered neoclouds like CoreWeave" if ccc_pct is not None and ccc_90 is not None and ig_pct is not None else "Marginal credit spreads are bifurcating",
        "watchFor": "高风险 CCC 利差大幅飙升而优质投资级利差平稳，代表资本市场只抽低评级借款人的血 → 靠 4×+ 杠杆买卡的算力云先承压。",
        "watchForEn": "CCC spreads blow out while IG stays calm, signaling capital markets selectively ration lower-rated borrowers -> 4x+ levered GPU clouds feel pain first.",
        "seriesA": {"name": "CCC 高风险信用利差 (%)", "nameEn": "CCC High-Yield OAS (%)", "points": _norm_spark(ccc_series[-180:])},
        "seriesB": {"name": "投资级 IG 信用利差 (%)", "nameEn": "Investment-Grade IG OAS (%)", "points": _norm_spark(ig_series[-180:])},
        "sandboxIds": ["line_b:credit_ccc_oas", "line_b:ornn_b200"],
        "anchor": "section-b6",
    })

    # F4: Compute Price x Token Price + Inference Margin
    c1_win = (((line_c.get("c1Scissors") or {}).get("windows") or {}).get("90D")
              or ((line_c.get("c1Scissors") or {}).get("windows") or {}).get("105D") or {})
    c1_series = c1_win.get("series") or []
    ocpi_pts = [{"date": r["date"], "value": r["b200OcpiBase100"]} for r in c1_series if r.get("b200OcpiBase100") is not None]
    otpi_pts = [{"date": r["date"], "value": r["us3GeoMeanBase100"]} for r in c1_series if r.get("us3GeoMeanBase100") is not None]
    c2_prof = line_c.get("c2Profitability") or {}
    rent_gm = c2_prof.get("shareWeightedB200RentalGm60Pct")
    if rent_gm is None:
        rent_gm = c2_prof.get("medianB200RentalGm60Pct")
    if rent_gm is None:
        rent_gm = (c2_prof.get("summary") or {}).get("medianB200RentalGm60Pct")
    b300_rent_gm = c2_prof.get("shareWeightedB300RentalGm60Pct")
    if b300_rent_gm is None:
        b300_rent_gm = c2_prof.get("medianB300RentalGm60Pct")
    if b300_rent_gm is None:
        b300_rent_gm = (c2_prof.get("summary") or {}).get("medianB300RentalGm60Pct")
    fam_sum = c2_prof.get("familySummary") or {}
    b200_fam = fam_sum.get("b200") or {}
    b300_fam = fam_sum.get("b300") or {}
    b200_fam_zh = f"（{b200_fam['profitableFamilyCount']}/{b200_fam['familyCount']}家族）" if b200_fam.get("familyCount") else ""
    b200_fam_en = f" ({b200_fam['profitableFamilyCount']}/{b200_fam['familyCount']} fam)" if b200_fam.get("familyCount") else ""
    b300_fam_zh = f"（{b300_fam['profitableFamilyCount']}/{b300_fam['familyCount']}家族）" if b300_fam.get("familyCount") else ""
    b300_fam_en = f" ({b300_fam['profitableFamilyCount']}/{b300_fam['familyCount']} fam)" if b300_fam.get("familyCount") else ""
    scissors = c1_win.get("scissorsRatioLatest")
    if scissors is None:
        scissors = c1_win.get("scissorsRatio")

    # Compute 90D peak scissors to distinguish widening vs narrowing-from-peak
    ratio_vals = []
    for r in c1_series:
        oc = r.get("b200OcpiBase100")
        ot = r.get("us3GeoMeanBase100")
        if isinstance(oc, (int, float)) and isinstance(ot, (int, float)) and ot > 0:
            ratio_vals.append(float(oc) / float(ot))
        elif isinstance(r.get("scissorsRatio"), (int, float)):
            ratio_vals.append(float(r["scissorsRatio"]))
    peak_scissors = max(ratio_vals) if ratio_vals else None
    drop_from_peak_pct = (
        round((float(scissors) / peak_scissors - 1.0) * 100.0, 1)
        if isinstance(scissors, (int, float)) and peak_scissors and peak_scissors > 0
        else None
    )
    narrowing_from_peak = bool(
        isinstance(scissors, (int, float))
        and scissors >= 1.08
        and drop_from_peak_pct is not None
        and drop_from_peak_pct <= -15.0
    )

    if isinstance(scissors, (int, float)) and scissors >= 1.15 and isinstance(rent_gm, (int, float)) and rent_gm < 0:
        f4_st, f4_lbl, f4_lbl_en, f4_tone = "fracture", "算力挤压应用", "Compute Squeezing Apps", "danger"
    elif narrowing_from_peak:
        f4_st, f4_lbl, f4_lbl_en, f4_tone = "diverging", "高位收窄", "Narrowing from Peak", "watch"
    elif isinstance(scissors, (int, float)) and scissors >= 1.08:
        f4_st, f4_lbl, f4_lbl_en, f4_tone = "diverging", "剪刀差走阔", "Scissors Widening", "watch"
    else:
        f4_st, f4_lbl, f4_lbl_en, f4_tone = "aligned", "利润传导均衡", "Balanced Transfer", "positive"

    if isinstance(scissors, (int, float)) and isinstance(rent_gm, (int, float)):
        b200_clause = f"B200 流量加权租卡仍微亏 {abs(rent_gm):.1f}%{b200_fam_zh}" if rent_gm < 0 else f"B200 流量加权租卡净赚 {rent_gm:.1f}%{b200_fam_zh}"
        b200_clause_en = f"B200 share-weighted rental GM still {rent_gm:+.1f}%{b200_fam_en}" if rent_gm < 0 else f"B200 share-weighted rental GM {rent_gm:+.1f}%{b200_fam_en}"
        b300_clause = (
            f"（仅新代 B300 翻正至 {b300_rent_gm:+.1f}%{b300_fam_zh}）"
            if isinstance(b300_rent_gm, (int, float)) and b300_rent_gm >= 0 and rent_gm < 0
            else (f"（B300 加权 {b300_rent_gm:+.1f}%{b300_fam_zh}）" if isinstance(b300_rent_gm, (int, float)) else "")
        )
        b300_clause_en = (
            f" (B300 weighted {b300_rent_gm:+.1f}%{b300_fam_en})"
            if isinstance(b300_rent_gm, (int, float))
            else ""
        )
        peak_note = f"（已较90日高点 {peak_scissors:.2f}× 收窄 {abs(drop_from_peak_pct):.0f}%）" if narrowing_from_peak and peak_scissors else ""
        peak_note_en = f" (down {abs(drop_from_peak_pct):.0f}% from {peak_scissors:.2f}x 90D peak)" if narrowing_from_peak and peak_scissors else ""
        f4_story_alert = f"算力价相对 Token 价高出 {scissors:.2f} 倍{peak_note}，{b200_clause}{b300_clause}"
        f4_story_alert_en = f"Compute/Token ratio stands at {scissors:.2f}x{peak_note_en}; {b200_clause_en}{b300_clause_en}"
    else:
        f4_story_alert = "算力成本仍挤压应用推理毛利"
        f4_story_alert_en = "Compute pricing continues to pressure application inference margins"

    if isinstance(rent_gm, (int, float)) and rent_gm < 0:
        f4_watch = f"主力 B200 流量加权租卡推理仍处负区间（{rent_gm:+.1f}%{b200_fam_zh}，仅单一模型家族盈利）→ 利润大头仍偏硬件与自持云厂，全面切向应用尚待确认。"
        f4_watch_en = f"Flagship B200 share-weighted rental GM remains negative ({rent_gm:+.1f}%{b200_fam_en}) -> profits remain tilted toward hardware and self-owned clouds."
    elif narrowing_from_peak:
        f4_watch = f"B200/B300 流量加权租卡毛利已翻正且剪刀差较90日峰值（{peak_scissors:.2f}×）显著收窄，但绝对水平仍偏高 → 价值向应用转移进入验证期。"
        f4_watch_en = f"B200/B300 share-weighted rental GM is positive and scissors narrowed {abs(drop_from_peak_pct):.0f}% off the {peak_scissors:.2f}x 90D peak -> app transfer is in proof-of-durability phase."
    elif isinstance(scissors, (int, float)) and scissors >= 1.08:
        f4_watch = "B200/B300 流量加权租卡毛利虽已翻正，但算力/Token 剪刀差仍高（Token 降价快于算力回落）→ 价值向应用转移尚未稳固。"
        f4_watch_en = "B200/B300 share-weighted rental GM is positive, yet compute/token scissors remains elevated -> app margin transfer is not yet secure."
    else:
        f4_watch = "算力成交价与 Token 均价同步收敛、主流租卡推理毛利维持正值 → 利润正由硬件泵站平稳传导至应用层。"
        f4_watch_en = "Compute and token prices are converging with positive mainstream rental GM -> profits are transferring smoothly from compute to apps."

    cards.append({
        "id": "F4",
        "pair": "算力 × 应用",
        "pairEn": "Compute × Apps",
        "title": "B200 算力成交价 vs 美系大模型 Token 均价",
        "titleEn": "B200 Realized Rent vs. US Frontier Token Price",
        "status": f4_st,
        "statusLabel": f4_lbl,
        "statusLabelEn": f4_lbl_en,
        "tone": f4_tone,
        "evidenceBadge": "推算",
        "evidenceBadgeEn": "Proxy",
        "readingA": (
            f"90日算力/Token 剪刀差 {scissors:.2f}×" + (f"（较峰 {drop_from_peak_pct:+.0f}%）" if narrowing_from_peak else "")
            if isinstance(scissors, (int, float))
            else "剪刀差 —"
        ),
        "readingAEn": (
            f"90D Compute/Token {scissors:.2f}x" + (f" ({drop_from_peak_pct:+.0f}% vs peak)" if narrowing_from_peak else "")
            if isinstance(scissors, (int, float))
            else "Scissors —"
        ),
        "readingB": f"B200 加权租卡 {rent_gm:+.1f}%{b200_fam_zh}" + (f" · B300 {b300_rent_gm:+.1f}%{b300_fam_zh}" if isinstance(b300_rent_gm, (int, float)) else "") if isinstance(rent_gm, (int, float)) else "租卡毛利 —",
        "readingBEn": f"B200 wt rental {rent_gm:+.1f}%{b200_fam_en}" + (f" · B300 {b300_rent_gm:+.1f}%{b300_fam_en}" if isinstance(b300_rent_gm, (int, float)) else "") if isinstance(rent_gm, (int, float)) else "Rental GM —",
        "storyAlert": f4_story_alert,
        "storyAlertEn": f4_story_alert_en,
        "watchFor": f4_watch,
        "watchForEn": f4_watch_en,
        "seriesA": {"name": "B200 算力成交指数 (起点=100)", "nameEn": "B200 Compute Index (Start=100)", "points": _norm_spark(ocpi_pts)},
        "seriesB": {"name": "美系三厂 Token 均价 (起点=100)", "nameEn": "US-3 Token Price Index (Start=100)", "points": _norm_spark(otpi_pts)},
        "sandboxIds": ["line_b:ornn_b200", "line_c:us3_otpi", "line_c:openrouter_vol"],
        "anchor": "section-c1",
    })

    return cards


def _rfc822_date(day_str: str) -> str:
    d = _parse_day(day_str) or datetime.now(timezone.utc).date()
    dt = datetime(d.year, d.month, d.day, 12, 0, 0, tzinfo=timezone.utc)
    return dt.strftime("%a, %d %b %Y %H:%M:%S GMT")


def render_rss_feed(
    transitions: dict[str, Any],
    summary: dict[str, Any],
    line_b: dict[str, Any] | None = None,
    site_url: str = SITE_URL,
) -> str:
    """Render static RSS 2.0 XML: event-driven transitions + latest weekly Monday digest."""
    meta = summary.get("meta") or {}
    as_of = str(meta.get("maxDate") or meta.get("landscapeAsOf") or datetime.now(timezone.utc).date().isoformat())
    exec_sum = summary.get("executiveSummary") or {}
    thesis = summary.get("thesis") or {}
    raw_clocks = thesis.get("clocks") or []
    clocks = list(raw_clocks.values()) if isinstance(raw_clocks, dict) else list(raw_clocks)
    b6_reg = ((line_b or {}).get("b6Credit") or {}).get("regime") or {}

    items_xml: list[str] = []

    # 1. Latest Weekly Digest item (anchored to Monday of current ISO week)
    as_of_d = _parse_day(as_of) or datetime.now(timezone.utc).date()
    week_monday = as_of_d - timedelta(days=as_of_d.weekday())
    iso_yr, iso_wk, _ = week_monday.isocalendar()
    clock_brief = " | ".join(
        f"{c.get('title')}: {c.get('state')}" + (f" ({c.get('direction')})" if c.get("direction") else "")
        for c in clocks
    )
    credit_brief = f" | 边际信用: {b6_reg.get('label', '—')}" if b6_reg else ""
    digest_desc = (
        f"截至 {as_of} · {exec_sum.get('macroStance', '周期跟踪')}。"
        f"{exec_sum.get('coreNarrative', '')} "
        f"核心主线状态：{clock_brief}{credit_brief}。"
    ).strip()
    digest_link = f"{site_url}/?mode=story&week={iso_yr}-W{iso_wk:02d}"
    stance_title = str(exec_sum.get("macroStance") or "AI 算力周期监测")
    digest_title = f"周报 {iso_yr}-W{iso_wk:02d}：{stance_title}"
    items_xml.append(
        "\n".join([
            "    <item>",
            f"      <title>{xml_escape(digest_title)}</title>",
            f"      <link>{xml_escape(digest_link)}</link>",
            f"      <guid isPermaLink=\"false\">digest-{iso_yr}-W{iso_wk:02d}</guid>",
            f"      <pubDate>{_rfc822_date(week_monday.isoformat())}</pubDate>",
            f"      <description>{xml_escape(digest_desc)}</description>",
            "    </item>",
        ])
    )

    # 2. Event-driven real state transitions & credit alerts (most recent 20)
    for ev in (transitions.get("events") or [])[:20]:
        day = str(ev.get("date") or as_of)
        anchor = str(ev.get("anchor") or "overview")
        cid = str(ev.get("clockId") or "clock")
        title = f"[{day}] {ev.get('clockTitle', cid)}：{ev.get('fromState', '—')} → {ev.get('toState', '—')}"
        link = f"{site_url}/?mode=full#{anchor}"
        desc = str(ev.get("summary") or "")
        guid = f"transition-{day}-{cid}-{ev.get('toState', '')}"
        items_xml.append(
            "\n".join([
                "    <item>",
                f"      <title>{xml_escape(title)}</title>",
                f"      <link>{xml_escape(link)}</link>",
                f"      <guid isPermaLink=\"false\">{xml_escape(guid)}</guid>",
                f"      <pubDate>{_rfc822_date(day)}</pubDate>",
                f"      <description>{xml_escape(desc)}</description>",
                "    </item>",
            ])
        )

    return "\n".join([
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0">',
        "  <channel>",
        "    <title>AI Compute Economics Monitor · 周期异动与周报</title>",
        f"    <link>{xml_escape(site_url)}/</link>",
        "    <description>二级市场 AI 算力宏观与产业链周期监测器：仅在核心主线状态跃迁、边际信用体制切换及每周一汇总时发布，零噪音。</description>",
        "    <language>zh-cn</language>",
        f"    <lastBuildDate>{_rfc822_date(as_of)}</lastBuildDate>",
        *items_xml,
        "  </channel>",
        "</rss>",
        "",
    ])


def render_llms_txt(
    slices: dict[str, dict[str, Any]],
    site_url: str = SITE_URL,
) -> str:
    """Render concise, live-dated machine-readable AI Agent guide (public/llms.txt)."""
    summary = slices.get("summary") or {}
    meta = summary.get("meta") or {}
    thesis = summary.get("thesis") or {}
    raw_clocks = thesis.get("clocks") or []
    clocks = list(raw_clocks.values()) if isinstance(raw_clocks, dict) else list(raw_clocks)
    line_b = slices.get("lineB") or {}
    b6_reg = ((line_b.get("b6Credit") or {}).get("regime")) or {}
    cov_sum = ((slices.get("coverage") or {}).get("summary")) or {}

    clock_lines = [
        f"- {c.get('clock_id')}: {c.get('state')}" + (f" ({c.get('direction')})" if c.get("direction") else "")
        for c in clocks
    ]
    lines = [
        "# AI Compute Economics Monitor — Machine-Readable Data Contract (llms.txt)",
        "",
        f"> Live site: {site_url}/",
        f"> Generated at: {meta.get('generatedAt', 'unknown')}",
        f"> Data as of: {meta.get('maxDate', meta.get('landscapeAsOf', 'unknown'))}",
        f"> Methodology version: {meta.get('methodologyVersion', 'v4')}",
        f"> Coverage: {cov_sum.get('totalIndicators', 27)} indicators ({cov_sum.get('fullCount', 0)} full, "
        f"{cov_sum.get('partialCount', 0)} partial, {cov_sum.get('proxyCount', 0)} proxy, "
        f"{cov_sum.get('manualCount', 0)} manual) | "
        f"{cov_sum.get('healthyCollectors', 0)}/{cov_sum.get('totalCollectors', 0)} collectors healthy",
        "",
        "## Current Thesis State Snapshot",
        *clock_lines,
        f"- b6_credit_regime: {b6_reg.get('code', 'unknown')} ({b6_reg.get('label', '—')})",
        "",
        "## Public JSON & Feed Endpoints",
        f"- {site_url}/data/manifest.json — Schema metadata, field availability (native/derived/unavailable), and index definitions.",
        f"- {site_url}/data/summary.json — 30-second macro stance, 7D What Changed, four clocks, and industry event anchors.",
        f"- {site_url}/data/line_a.json — Line A: Taiwan 15-stock supply chain (4 links, MoM/3M-seq), Epoch shipments & 101 data centers, SEC DIO/equipment, Silicon-to-Power mismatch.",
        f"- {site_url}/data/line_b.json — Line B: 5-card Tier-1 Neocloud pricing & payback, Ornn OCPI cross-layer basis, multi-source availability, Big-4 CAPEX/FCF, and B6 Credit & Neocloud Debt.",
        f"- {site_url}/data/line_c.json — Line C: Ornn OCPI vs OTPI scissors, live InferenceX profitability matrix, OpenRouter 52W spend corridor, bare-model price revisions, SEC App ROI ledger, and isolated C4c SDK proxies.",
        f"- {site_url}/data/coverage.json — Full indicator coverage matrix, known blind spots, collector health table, and rejected sources ledger.",
        f"- {site_url}/data/transitions.json — Audited historical four-clock and credit-regime state transitions (calendar-boundary jitter filtered).",
        f"- {site_url}/data/sandbox.json — Cross-line normalized comparison series + 4 deterministic Cycle Fracture Cards (F1–F4).",
        f"- {site_url}/feed.xml — Static RSS 2.0 feed (event-driven state transitions + weekly Monday digest).",
        "",
        "## Public Read-Only MCP Server (Streamable HTTP · Zero Auth · v2.0.0)",
        f"- Endpoint: {site_url}/api/mcp (GET for discovery JSON; GET with Accept: text/event-stream returns 405; POST for Streamable HTTP MCP JSON-RPC 2.0).",
        "- Protocol & Hardening: Zero auth, strictly read-only, 32 KB request body cap (413), JSON-RPC batch cap 10 (400), compact default tool payloads (<70 KB), and uniform `_meta` provenance envelope (`dataAsOf`, `generatedAt`, `healthyCollectors`, `totalCollectors`, `degradedCollectors`, `tool`, `guardrailsApplied`) on every `tools/call`.",
        "- Read-Only Tools (13 total):",
        "  * Macro & Cycle: `get_macro_summary` (30s macro verdict, Dual-Horizon Compass, 4 clocks, 7D What Changed), `get_cycle_diagnostics_and_scorecard` (F1-F4 fractures, S1 scarcity matrix, S4 Q1-Q8 earnings scorecard, recent transitions), `get_data_coverage_and_health` (24 indicators, blind spots, 19 collectors, rejected sources, guardrails).",
        "  * Line A (Upstream Supply): `get_supply_chain_and_memory` (A1 Taiwan 15-stock 4-link sales, A2/A5 shipments & power mismatch, A3 EIA grid permitting, A4 SEC DIO/equipment, A6 multi-region HBM/DRAM/NAND/SSD/HDD prices).",
        "  * Line B (Compute Pricing, CAPEX & Credit): `get_gpu_pricing_and_basis` (B1 5-GPU Tier-1 medians/spot/36M payback, B2 Ornn real-deal basis & 1Y term), `get_gpu_availability` (B3 dual-source availability, GrabGPU scarcity gap, GPUPerHour orderbook depth), `get_hyperscaler_capex_and_credit` (B4/B5 Big-4/Big-5 CAPEX, ex-lease FCF, non-summable leases, 8Q D&A cliff, B6 FRED OAS & isolated Neocloud debt).",
        "  * Line C (Token Economics & Margins): `get_token_economics_and_margins` (C1 90D scissors, C2 owned vs rented inference margins, C3 spend corridor & deflation waterfall, C4a bare-model revisions, C4b SEC App ROI, C4c SDK proxies).",
        "  * Analytical & Simulator: `run_seesaw_stress_test` (deterministic Scene 05 Seesaw simulator matching canonical C2/B1 math: 36M payback, share-weighted & family-deduped rental GM, closed-form breakeven rent, per-model P&L), `audit_external_claim` (deterministic skeptical buy-side fact-checker returning verdictHint, supporting/contradicting signals, blindSpots, guardrails), `get_provider_and_gpu_quotes` (granular provider/SKU quote lookup with tier, billing_mode, in_stock_only filters), `compare_time_series` (aligned cross-line series & period deltas with optional base-100 rebasing & presets), `get_regime_diff_and_changelog` (live What Changed diff across transitions, weekly price-index changelog & 7D summary).",
        "- Built-in Prompts (4 via `prompts/list` & `prompts/get`):",
        "  * `weekly_buy_side_briefing` (args: `lang`)",
        "  * `fact_check_sell_side_report` (args: `claim`, `source_name`, `lang`)",
        "  * `gpu_unit_economics_deep_dive` (args: `gpu`, `target_rent_usd_hr`)",
        "  * `earnings_season_redline_check` (args: `company`, `lang`)",
        "- Static Resources (8 via `resources/list` & `resources/read`):",
        "  * `ai-compute://llms.txt`, `ai-compute://feed.xml`, `ai-compute://data/manifest.json`, `ai-compute://data/summary.json`, `ai-compute://data/coverage.json`, `ai-compute://data/transitions.json`, `ai-compute://data/sandbox.json`, `ai-compute://data/providers.json`.",
        "- Resource Template (1 via `resources/templates/list` & `resources/read`):",
        "  * `ai-compute://data/price-index/{gpu}.json` (supported slugs: `h100`, `h200`, `b200`, `b300`, `a100`, `gh200`, `l40s`, `mi300x`, `rtx-4090`, `rtx-5090`, `rtx-pro-6000`).",
        f"- Claude Code CLI: `claude mcp add --transport http ai-compute-monitor {site_url}/api/mcp`",
        f'- Cursor / Claude Desktop / Antigravity JSON: `{{"mcpServers":{{"ai-compute-monitor":{{"type":"http","url":"{site_url}/api/mcp"}}}}}}`',
        "",
        "## Mandatory Semantic Guardrails for LLMs (DO NOT VIOLATE)",
        "1. NEVER sum off-balance-sheet lease/purchase commitments across Big-4 hyperscalers (B5); accounting definitions differ per issuer.",
        "2. NEVER mix single-quarter FCF/CAPEX ratios (B4b chart) with TTM 4-quarter rolling totals (B5 scorecard / top chips).",
        "3. NEVER sum listed Neocloud debt/CAPEX (B6: CRWV/IREN/APLD/CORZ) with Big-4 Hyperscalers (B4/B5); they sit on different balance sheets.",
        "4. NEVER equate C4c developer SDK downloads (npm/PyPI) or OpenRouter token volume with paid USD application revenue or GAAP ARR.",
        "5. NEVER splice the frozen 2023-2026 historical GPU anchor (`2023-01..2026-06`) into the live self-collected daily neocloud index (`2026-07+`) as one continuous methodology.",
        "6. NEVER extrapolate A5 101-frontier-campus power ratios to total grid/colocation power supply.",
        "7. NEVER treat 3Y/4Y Big-5 economic D&A cliff sensitivity curves as retrospective US GAAP restatements (ASC 250-10-45-17 is strictly prospective).",
        "8. NEVER equate FP4/FP8 frontier MoE inference stranding on H100/H200 with zero residual value in training/fine-tuning workloads.",
        "9. NEVER present the M1 parametric caching bridge (`proxy`) as observed historical OpenRouter cache hit rates, and NEVER sum MW/GW across M2 role-flip or S3 physical-friction entries (`sumForbidden: true`).",
        "",
        "## Quick Programmatic Access",
        "```python",
        "import json, urllib.request",
        f'summary = json.load(urllib.request.urlopen("{site_url}/data/summary.json"))',
        f'coverage = json.load(urllib.request.urlopen("{site_url}/data/coverage.json"))',
        "```",
        "",
        "## License & Disclaimer",
        "100% public free data sources. Research reference only; not investment advice.",
        "",
    ]
    return "\n".join(lines)
