#!/usr/bin/env python3
"""Refresh public sources, preserve last-known-good data, and build the deployable site."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional, Sequence


ROOT = Path(__file__).resolve().parents[1]
STATUS_PATH = ROOT / "tracker_data" / "deploy_refresh_status.json"
PUBLIC_INDEX = ROOT / "public" / "index.html"


def _structured_stdout(stdout: str) -> dict:
    for line in reversed(stdout.splitlines()):
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            return payload
    return {}


def _run(name: str, command: list[str], required_output: Path) -> dict:
    completed = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
    details = _structured_stdout(completed.stdout)
    publishable = bool(details.get("publishable", completed.returncode == 0))
    status = {
        "source": name,
        "status": details.get(
            "refreshStatus",
            "fresh" if completed.returncode == 0 else "failed_using_last_good",
        ),
        "publishable": publishable,
        "returnCode": completed.returncode,
        "stdout": completed.stdout[-2000:],
        "stderr": completed.stderr[-2000:],
        "output": str(required_output.relative_to(ROOT)),
    }
    if "failedSources" in details:
        status["qualityWarnings"] = details["failedSources"]
    if "cacheCoverage" in details:
        status["cacheCoverage"] = details["cacheCoverage"]
    for key in ("staleDays", "lastDataDate", "error"):
        if key in details:
            status[key] = details[key]
    if completed.returncode and not required_output.exists():
        raise RuntimeError(f"{name} failed and has no last-known-good output: {completed.stderr}")
    return status


def _collect_all(python: str) -> dict:
    # 统一 UTC：本地时区在 00:00–08:00 会比 UTC 早一天，370 天窗口可能只剩 51 个完整周
    start_date = (datetime.now(timezone.utc).date() - timedelta(days=370)).isoformat()
    jobs = [
        (
            # 先刷新 OpenRouter 官方牌价与本地自愈账本，供 openrouter_usage 查价使用
            "openrouter_active_prices",
            [python, "scripts/backfill_openrouter_active_prices.py"],
            ROOT / "tracker_data" / "backfills" / "openrouter_active_price_history.json",
        ),
        (
            "openrouter_usage",
            [python, "scripts/backfill_openrouter_cost_index.py", "--start-date", start_date, "--reuse-commits"],
            ROOT / "tracker_data" / "backfills" / "openrouter_cost_index.json",
        ),
        (
            "sec_capex",
            [python, "scripts/refresh_capex_history.py"],
            ROOT / "tracker_data" / "backfills" / "capex_official_history.json",
        ),
        (
            "sec_supply_chain",
            [python, "scripts/backfill_sec_supply_chain.py"],
            ROOT / "tracker_data" / "backfills" / "sec_supply_chain.json",
        ),
        (
            "gpu_orderbook",
            [python, "scripts/backfill_gpu_orderbook.py"],
            ROOT / "tracker_data" / "archive" / "orderbook" / "index.json",
        ),
        (
            "gpu_availability_multisource",
            [python, "scripts/backfill_gpu_availability_multisource.py"],
            ROOT / "tracker_data" / "backfills" / "gpu_availability_multisource.json",
        ),
        (
            "reference_indices",
            [python, "scripts/backfill_reference_indices.py"],
            ROOT / "tracker_data" / "backfills" / "reference_index_history.json",
        ),
        (
            "neocloud_provider_prices",
            [python, "scripts/backfill_neocloud_prices.py"],
            ROOT / "tracker_data" / "archive" / "neocloud" / "index.json",
        ),
        (
            # 只补"上游有逐日快照、我们漏采"的日期；非阻塞，稳态下 0 次请求
            "neocloud_gap_backfill",
            [python, "scripts/backfill_neocloud_gaps.py"],
            ROOT / "tracker_data" / "archive" / "neocloud" / "index.json",
        ),
        (
            "epoch_supply",
            [python, "scripts/backfill_epoch_supply.py"],
            ROOT / "tracker_data" / "backfills" / "epoch_chip_sales.json",
        ),
        (
            "fred_cost_anchors",
            [python, "scripts/backfill_fred_cost_anchors.py"],
            ROOT / "tracker_data" / "backfills" / "fred_cost_anchors.json",
        ),
        (
            "throughput_benchmarks",
            [python, "scripts/backfill_throughput_benchmarks.py"],
            ROOT / "tracker_data" / "backfills" / "inferencex_benchmarks.json",
        ),
        (
            "grabgpu_market",
            [python, "scripts/backfill_grabgpu_market.py"],
            ROOT / "tracker_data" / "backfills" / "gpu_market_stock.json",
        ),
        (
            "taiwan_supply_chain",
            [python, "scripts/backfill_taiwan_supply_chain.py"],
            ROOT / "tracker_data" / "backfills" / "taiwan_supply_chain_revenue.json",
        ),
        (
            "credit_financing",
            [python, "scripts/backfill_credit_financing.py"],
            ROOT / "tracker_data" / "backfills" / "credit_financing.json",
        ),
        (
            "neocloud_debt",
            [python, "scripts/backfill_neocloud_debt.py"],
            ROOT / "tracker_data" / "backfills" / "neocloud_debt.json",
        ),
        (
            "ecosystem_proxies",
            [python, "scripts/backfill_ecosystem_proxies.py"],
            ROOT / "tracker_data" / "backfills" / "ecosystem_proxies.json",
        ),
        (
            "eia_grid_permitting",
            [python, "scripts/collect_eia_grid_permitting.py"],
            ROOT / "tracker_data" / "backfills" / "eia_grid_permitting.json",
        ),
        (
            "memory_prices",
            [python, "scripts/backfill_memory_prices.py"],
            ROOT / "tracker_data" / "backfills" / "memory_prices.json",
        ),
    ]
    results = [_run(*job) for job in jobs]
    INFORMATIONAL_SOURCES = {
        "gpu_orderbook",
        "gpu_availability_multisource",
        "reference_indices",
        "epoch_supply",
        "fred_cost_anchors",
        "throughput_benchmarks",
        "grabgpu_market",
        "neocloud_gap_backfill",
        "taiwan_supply_chain",
        "sec_supply_chain",
        "credit_financing",
        "neocloud_debt",
        "ecosystem_proxies",
        "eia_grid_permitting",
        "memory_prices",
    }
    for row in results:
        if row["source"] in INFORMATIONAL_SOURCES:
            # 积累型信息源（时点观测/外部滚动窗口）：失败必须暴露在状态里，
            # 但当前不阻塞主链路发布；未来接入页面展示或时钟门槛时再升级。
            row["blocking"] = False
            row["publishable"] = True
    publishable = all(row["publishable"] for row in results)
    generated_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    payload = {
        "generatedAt": generated_at,
        "status": "ready" if publishable else "degraded",
        "publishable": publishable,
        "sources": results,
        "publicIndex": str(PUBLIC_INDEX.relative_to(ROOT)),
    }
    # 状态文件必须在构建【之前】落盘：页面顶部的新鲜度徽章由构建时读取该文件生成，
    # 先构建后写会让徽章永远显示上一轮的时间戳（数据是新的、标称时间是旧的）。
    STATUS_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_status = STATUS_PATH.with_suffix(".json.tmp")
    tmp_status.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_status.replace(STATUS_PATH)
    return payload


def _build_site(python: str) -> None:
    # 四时钟判断层：读取已通过数据门的 JSON / 月度归档底表，产出状态报告（阻塞步骤）。
    thesis = subprocess.run(
        [python, "thesis_engine.py"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    if thesis.returncode:
        raise RuntimeError(f"thesis_engine failed: {thesis.stderr or thesis.stdout}")
    build = subprocess.run(
        [python, "html_dashboard/build_time_series_dashboard.py"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    if build.returncode:
        raise RuntimeError(build.stderr or build.stdout)

    if not PUBLIC_INDEX.exists():
        PUBLIC_INDEX.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / "html_dashboard" / "ai_compute_economics_monitor.html", PUBLIC_INDEX)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Collect data and/or build the static monitor site.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--collect-only", action="store_true", help="只采集与落盘，不构建页面（与发布解耦）")
    group.add_argument("--build-only", "--skip-collect", dest="build_only", action="store_true", help="只基于已落盘底表跑判断引擎与页面构建")
    args = parser.parse_args(list(argv) if argv is not None else [])
    python = sys.executable

    if args.build_only:
        payload = json.loads(STATUS_PATH.read_text(encoding="utf-8")) if STATUS_PATH.exists() else {"publishable": True}
        _build_site(python)
        print(json.dumps({"mode": "build_only", "publishable": payload.get("publishable", True)}, ensure_ascii=False))
        return 0

    payload = _collect_all(python)
    if not args.collect_only and payload["publishable"]:
        _build_site(python)
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if payload["publishable"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
