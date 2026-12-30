#!/usr/bin/env python3
"""Fetch high-frequency AI developer ecosystem proxy metrics (npm & PyPI SDK downloads).

Strictly isolated as NON-REVENUE developer adoption velocity (Line C4c):
- npm: openai, @anthropic-ai/sdk, @google/genai, ai (Vercel AI SDK)
- PyPI: openai, anthropic, google-genai

Zero API keys required. Aggregates daily downloads into complete ISO weeks (Mon-Sun)
and computes 4W vs prior-4W momentum (%) without ever equating downloads to paid ARR.
"""

from __future__ import annotations

import json
import statistics
import subprocess
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = ROOT / "tracker_data" / "backfills" / "ecosystem_proxies.json"

NPM_PACKAGES = [
    {"id": "npm:openai", "pkg": "openai", "label": "OpenAI (npm)", "ecosystem": "npm", "lab": "OpenAI", "layer": "model_direct"},
    {"id": "npm:@anthropic-ai/sdk", "pkg": "@anthropic-ai/sdk", "label": "Anthropic SDK (npm)", "ecosystem": "npm", "lab": "Anthropic", "layer": "model_direct"},
    {"id": "npm:@google/genai", "pkg": "@google/genai", "label": "Google GenAI (npm)", "ecosystem": "npm", "lab": "Google", "layer": "model_direct"},
    {"id": "npm:@modelcontextprotocol/sdk", "pkg": "@modelcontextprotocol/sdk", "label": "MCP SDK (npm)", "ecosystem": "npm", "lab": "MCP", "layer": "agent_mcp"},
    {"id": "npm:ai", "pkg": "ai", "label": "Vercel AI SDK (npm)", "ecosystem": "npm", "lab": "Multi-Model", "layer": "agent_mcp"},
]

PYPI_PACKAGES = [
    {"id": "pypi:openai", "pkg": "openai", "label": "OpenAI (PyPI)", "ecosystem": "pypi", "lab": "OpenAI", "layer": "model_direct"},
    {"id": "pypi:anthropic", "pkg": "anthropic", "label": "Anthropic (PyPI)", "ecosystem": "pypi", "lab": "Anthropic", "layer": "model_direct"},
    {"id": "pypi:google-genai", "pkg": "google-genai", "label": "Google GenAI (PyPI)", "ecosystem": "pypi", "lab": "Google", "layer": "model_direct"},
    {"id": "pypi:mcp", "pkg": "mcp", "label": "MCP (PyPI)", "ecosystem": "pypi", "lab": "MCP", "layer": "agent_mcp"},
    {"id": "pypi:langgraph", "pkg": "langgraph", "label": "LangGraph (PyPI)", "ecosystem": "pypi", "lab": "LangGraph", "layer": "agent_mcp"},
]


def _curl_json(url: str, timeout: int = 25) -> dict[str, Any]:
    proc = subprocess.run(
        ["curl", "-sS", "--max-time", str(timeout), "-H", "User-Agent: AIComputeEconomicsTracker/1.0", url],
        capture_output=True,
        text=True,
        timeout=timeout + 10,
    )
    if proc.returncode:
        raise RuntimeError(f"curl exit {proc.returncode}: {proc.stderr[:180]}")
    return json.loads(proc.stdout)


def aggregate_complete_weeks(daily_rows: list[tuple[str, int]]) -> list[dict[str, Any]]:
    """Aggregate (YYYY-MM-DD, count) into complete Mon-Sun ISO weeks (7 observed days)."""
    by_week: dict[str, dict[str, int]] = defaultdict(dict)
    for day_str, count in daily_rows:
        try:
            d = date.fromisoformat(day_str)
        except ValueError:
            continue
        week_start = (d - timedelta(days=d.weekday())).isoformat()
        by_week[week_start][day_str] = by_week[week_start].get(day_str, 0) + int(count)

    weekly: list[dict[str, Any]] = []
    for ws in sorted(by_week):
        days = by_week[ws]
        if len(days) < 7:
            continue  # Strictly drop incomplete boundary weeks
        weekly.append({"weekStart": ws, "downloads": sum(days.values())})
    return weekly


def fetch_npm(spec: dict[str, str], end_day: date) -> list[dict[str, Any]]:
    start_day = end_day - timedelta(days=180)
    pkg_enc = spec["pkg"].replace("/", "%2F")
    url = f"https://api.npmjs.org/downloads/range/{start_day.isoformat()}:{end_day.isoformat()}/{pkg_enc}"
    raw = _curl_json(url)
    daily = [
        (str(r.get("day") or ""), int(r.get("downloads") or 0))
        for r in (raw.get("downloads") or [])
        if r.get("day") and isinstance(r.get("downloads"), (int, float))
    ]
    return aggregate_complete_weeks(daily)


def fetch_pypi(spec: dict[str, str]) -> list[dict[str, Any]]:
    url = f"https://pypistats.org/api/packages/{spec['pkg']}/overall?mirrors=false"
    raw = _curl_json(url)
    daily_map: dict[str, int] = defaultdict(int)
    for r in raw.get("data") or []:
        if r.get("category") != "without_mirrors":
            continue
        day_str = str(r.get("date") or "")
        cnt = r.get("downloads")
        if day_str and isinstance(cnt, (int, float)):
            daily_map[day_str] += int(cnt)
    return aggregate_complete_weeks(list(daily_map.items()))


def _summarize_package(spec: dict[str, str], weekly: list[dict[str, Any]]) -> dict[str, Any]:
    latest_wk = weekly[-1] if weekly else None
    mom_4w = None
    if len(weekly) >= 8:
        cur4 = sum(w["downloads"] for w in weekly[-4:])
        prev4 = sum(w["downloads"] for w in weekly[-8:-4])
        if prev4 > 0:
            mom_4w = round((cur4 / prev4 - 1.0) * 100.0, 1)
    return {
        **spec,
        "latestWeek": latest_wk["weekStart"] if latest_wk else None,
        "latestWeeklyDownloads": latest_wk["downloads"] if latest_wk else None,
        "growth4wVsPrior4wPct": mom_4w,
        "completeWeeks": len(weekly),
        "weekly": weekly[-20:],  # Keep compact 20-week window
    }


def _load_existing() -> dict[str, Any]:
    if not OUTPUT_PATH.exists():
        return {}
    try:
        return json.loads(OUTPUT_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def main() -> int:
    now_utc = datetime.now(timezone.utc)
    fetched_at = now_utc.replace(microsecond=0).isoformat().replace("+00:00", "Z")
    end_day = now_utc.date() - timedelta(days=1)

    prev = _load_existing()
    prev_map = {p.get("id"): p for p in (prev.get("packages") or []) if isinstance(p, dict)}

    all_specs = NPM_PACKAGES + PYPI_PACKAGES
    results: dict[str, tuple[list[dict[str, Any]] | None, str | None]] = {}
    # Fetch npm packages in parallel, and pace PyPI sequentially (pypistats.org throttles concurrent bursts)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(fetch_npm, spec, end_day): spec["id"] for spec in NPM_PACKAGES}
        for fut in as_completed(futs):
            pid = futs[fut]
            try:
                wks = fut.result()
                if not wks:
                    raise ValueError("0 complete weeks returned")
                results[pid] = (wks, None)
            except Exception as exc:
                results[pid] = (None, str(exc))

    import time
    for idx, spec in enumerate(PYPI_PACKAGES):
        if idx > 0:
            time.sleep(0.4)
        last_err = None
        wks = None
        for attempt in range(2):
            try:
                wks = fetch_pypi(spec)
                if not wks:
                    raise ValueError("0 complete weeks returned")
                last_err = None
                break
            except Exception as exc:
                last_err = str(exc)
                time.sleep(1.0)
        results[spec["id"]] = (wks, last_err)

    packages: list[dict[str, Any]] = []
    quality: list[dict[str, str]] = []
    fresh = 0
    for spec in all_specs:
        wks, err = results.get(spec["id"], (None, "missing"))
        if wks is not None:
            packages.append(_summarize_package(spec, wks))
            fresh += 1
        else:
            quality.append({"source": spec["id"], "status": "failed", "message": err or "unknown"})
            if spec["id"] in prev_map:
                packages.append(prev_map[spec["id"]])

    g4w_vals = [p["growth4wVsPrior4wPct"] for p in packages if p.get("growth4wVsPrior4wPct") is not None]
    median_4w = round(statistics.median(g4w_vals), 1) if g4w_vals else None
    last_weeks = [p["latestWeek"] for p in packages if p.get("latestWeek")]

    if fresh == len(all_specs):
        status = "fresh"
    elif fresh > 0:
        status = "partial"
    elif packages:
        status = "failed_using_last_good"
    else:
        status = "failed"

    payload = {
        "fetchedAt": fetched_at,
        "refreshStatus": status,
        "publishable": True,
        "blocking": False,
        "lastDataDate": max(last_weeks) if last_weeks else None,
        "summary": {
            "medianGrowth4wPct": median_4w,
            "trackedCount": len(packages),
            "acceleratingCount": sum(1 for v in g4w_vals if v > 0),
        },
        "packages": packages,
        "quality": quality,
        "scopeWarning": "高频生态代理（非收入）：npm 与 PyPI SDK 下载量包含 CI/测试与免费调用，仅反映开发者集成加速度，严禁等同付费应用收入。",
    }
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUTPUT_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(OUTPUT_PATH)

    print(
        json.dumps(
            {
                "output": str(OUTPUT_PATH),
                "refreshStatus": status,
                "publishable": True,
                "blocking": False,
                "lastDataDate": payload["lastDataDate"],
                "medianGrowth4wPct": median_4w,
                "failedSources": quality,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
