import json
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest


TRACKER_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TRACKER_ROOT))

from thesis_engine import (  # noqa: E402
    _change_pct_window,
    _count_recent_price_cuts,
    _depth_metrics,
    _family_of,
    _panel_summary,
    evaluate_supply,
)


def _series(days: int, start_value: float, end_value: float, end_date: date | None = None) -> dict[str, list[tuple[date, float]]]:
    end = end_date or date(2026, 8, 22)
    step = (end - timedelta(days=days - 1))
    values = [start_value + (end_value - start_value) * i / (days - 1) for i in range(days)]
    return {"H100": [(step + timedelta(days=i), v) for i, v in enumerate(values)]}


def test_family_of_normalizes_cross_source_series_names():
    assert _family_of("H100 SXM") == "H100"
    assert _family_of("semi:H200") == "H200"  # 跨源命名（semi: 前缀）必须归一到同一家族
    assert _family_of("B200") == "B200"


def test_change_pct_window_requires_base_within_tolerance():
    end = date(2026, 8, 22)
    points = [(end - timedelta(days=30), 2.0), (end, 3.0)]
    change = _change_pct_window(points, 30)

    assert change == pytest.approx(50.0)

    sparse = [(end - timedelta(days=60), 2.0), (end, 3.0)]
    assert _change_pct_window(sparse, 30) is None


def test_panel_summary_flags_thresholds_and_prefixes():
    panels = _panel_summary(_series(12, 2.0, 2.0), source_prefix="semi")
    assert panels[0]["id"] == "semi:H100"
    assert panels[0]["family"] == "H100"
    assert panels[0]["chartReady"] is True
    assert panels[0]["inflectionEligible"] is False

    few = _panel_summary(_series(5, 2.0, 2.0), source_prefix="ornn")
    assert few[0]["chartReady"] is False


def test_depth_metrics_counts_dates_and_growth():
    rows = [
        {"date": "2026-08-21", "offerCount": 20},
        {"date": "2026-08-22", "offerCount": 30},
        {"date": "bad", "offerCount": 5},
        {"date": "2026-08-20", "offerCount": 10},
        {"date": "2026-08-23", "offerCount": None},
    ]

    metrics = _depth_metrics(rows)

    assert metrics["depthValidDates"] == 3
    assert metrics["depthLatestTotalOffers"] == 30
    assert metrics["depthGrowthPct"] is None  # 少于 4 天不计算增长


def test_supply_price_requires_two_distinct_families_for_watch_and_confirm():
    # 单一家族上涨不构成紧缩确认（跨来源去重）
    data = {
        "reference": {
            "datasets": {
                "semiComposite": [
                    {"date": point[0].isoformat(), "series": "H100", "indexValue": point[1]}
                    for point in _series(90, 1.0, 2.0)["H100"]
                ],
                "ornnOcpi": [],
            }
        },
        "neocloud": {"rows": []},
        "orderbook": {"rows": []},
    }

    clock = evaluate_supply(data)

    assert clock["watch"]["intensifying"]["triggered"] is False
    assert clock["state"] in ("Trend", "Observing")
    assert len(clock["metrics"]["looseningConfirmedFamilies"]) == 0


def test_supply_price_confirms_intensifying_with_two_families():
    def rising(series: str, start: float, ratio: float):
        return [
            {"date": (date(2026, 5, 25) + timedelta(days=i)).isoformat(), "series": series,
             "indexValue": start * (1 + ratio * i / 89)}
            for i in range(90)
        ]

    data = {
        "reference": {
            "datasets": {
                "semiComposite": rising("B200", 4.0, 0.30),
                "ornnOcpi": rising("H200", 3.0, 0.25),
            }
        },
        "neocloud": {"rows": []},
        "orderbook": {"rows": []},
    }

    clock = evaluate_supply(data)

    assert clock["state"] == "Confirmed"
    assert clock["direction"] == "intensifying"
    assert set(clock["metrics"]["intensifyingConfirmedFamilies"]) == {"B200", "H200"}


def test_count_recent_price_cuts_only_counts_output_declines():
    today = date.today().isoformat()
    earlier = (date.today() - timedelta(days=30)).isoformat()
    history = {
        "model/a": {"points": [[earlier, 1.0, 10.0], [today, 1.0, 8.0]]},   # output 降 -20% (>=3%, >=7D) -> cut
        "model/b": {"points": [[earlier, 1.0, 8.0], [today, 1.0, 9.0]]},    # 升 -> 不算
        "model/c": {"points": [["bad-date", 1.0, 1.0]]},
    }

    assert _count_recent_price_cuts({"history": history}) == 1


# ---------- Phase 1 引擎硬伤回归与对抗测试 ----------


def test_neocloud_series_uses_one_provider_one_vote_matching_dashboard():
    """单家多 SKU 报价不得绑架中位数：引擎与展示层必须共享 canonical_metrics 同一口径。"""
    from thesis_engine import _neocloud_series
    from engine.canonical_metrics import neocloud_daily_medians

    rows = [
        # provider A 发 10 条低价 $1.00（旧代码未去重会被它主导到 $1.00）
        *[{"date": "2026-10-01", "series": "H100", "kind": "on-demand", "provider": "provA", "usdPerGpuHour": 1.0} for _ in range(10)],
        # provider B 发 1 条 $3.00，provider C 发 1 条 $4.00 -> 每家一票中位应为 $3.00
        {"date": "2026-10-01", "series": "H100", "kind": "on-demand", "provider": "provB", "usdPerGpuHour": 3.0},
        {"date": "2026-10-01", "series": "H100", "kind": "on-demand", "provider": "provC", "usdPerGpuHour": 4.0},
        # community/spot 必须排除
        {"date": "2026-10-01", "series": "H100", "kind": "spot", "provider": "provD", "usdPerGpuHour": 0.5},
    ]

    eng = _neocloud_series(rows)
    dash = neocloud_daily_medians(rows)
    assert eng["H100"] == [(date(2026, 10, 1), 3.0)]
    assert dash["prices"][0]["value"] == 3.0


def test_supply_price_flags_cross_layer_divergence_and_blocks_false_confirm():
    """挂牌涨 +25% 而成交跌 -5% 时，H100 必须标为背离，不得混进 intensifyingConfirmedFamilies。"""
    def linear(series: str, start: float, end: float, field: str = "indexValue"):
        return [
            {
                "date": (date(2026, 5, 25) + timedelta(days=i)).isoformat(),
                "series": series,
                field: start + (end - start) * i / 89,
            }
            for i in range(90)
        ]

    neocloud_rows = [
        {
            "date": (date(2026, 5, 25) + timedelta(days=i)).isoformat(),
            "series": "H100",
            "kind": "on-demand",
            "provider": "p1",
            "usdPerGpuHour": 2.0 + 0.5 * i / 89,  # +25%
        }
        for i in range(90)
    ]
    data = {
        "reference": {
            "datasets": {
                "semiComposite": linear("B200", 4.0, 5.2),  # +30%（无反向）
                "ornnOcpi": linear("H100 SXM", 3.0, 2.85),  # -5%（与 neocloud +25% 背离）
            }
        },
        "neocloud": {"rows": neocloud_rows},
        "orderbook": {"rows": []},
    }

    clock = evaluate_supply(data)
    assert "H100" in clock["metrics"]["divergentFamilies"]
    assert "H100" not in clock["metrics"]["intensifyingConfirmedFamilies"]
    assert clock["metrics"]["intensifyingConfirmedFamilies"] == ["B200"]
    # 只剩 1 个一致家族，不能错误升级 Confirmed
    assert clock["state"] != "Confirmed"
    assert "背离" in clock["stateBasis"]


def test_capacity_clock_transitions_to_watch_and_confirmed():
    """Capacity 状态机必须能从 Trend 正常跃迁到 Inflection Watch 与 Confirmed。"""
    from thesis_engine import evaluate_capacity

    # 30 天内深度收缩 -50%（仅 1 家族）-> Inflection Watch · intensifying
    rows_watch = []
    for i in range(30):
        day = (date(2026, 9, 1) + timedelta(days=i)).isoformat()
        rows_watch.append({"date": day, "series": "H100", "offerCount": 100 if i < 15 else 50})
    c_watch = evaluate_capacity({"orderbook": {"rows": rows_watch}, "neocloud": {"rows": []}})
    assert c_watch["state"] == "Inflection Watch"
    assert c_watch["direction"] == "intensifying"

    # 65 天、2 个家族同步扩张 +60% -> Confirmed · loosening
    rows_conf = []
    for i in range(65):
        day = (date(2026, 8, 1) + timedelta(days=i)).isoformat()
        cnt = 100 if i < 35 else 160
        rows_conf.append({"date": day, "series": "H100", "offerCount": cnt})
        rows_conf.append({"date": day, "series": "B200", "offerCount": cnt})
    c_conf = evaluate_capacity({"orderbook": {"rows": rows_conf}, "neocloud": {"rows": []}})
    assert c_conf["state"] == "Confirmed"
    assert c_conf["direction"] == "loosening"
    assert "10/20" not in c_conf["next_proof_point"]


def test_demand_51_weeks_does_not_claim_met_threshold():
    """51 个完整周停在 Observing 时，文案绝不能硬写‘达标（≥52）’。"""
    from thesis_engine import evaluate_demand

    weeks = [
        {"date": (date(2025, 11, 1) + timedelta(days=7 * i)).isoformat(), "total_tokens": 1e13}
        for i in range(51)
    ]
    clock = evaluate_demand({"cost_index": {"weeks": weeks}, "active_prices": {}, "reference": {}})
    assert clock["state"] == "Observing"
    assert "达标（≥52）" not in clock["stateBasis"]
    assert "51/52" in clock["stateBasis"]


def test_commitment_detects_calendar_cut_and_actual_confirmation():
    """Commitment 必须识别自然年指引下调、按活跃财年分桶，并在实际 CAPEX 确认时进入 Confirmed。"""
    from thesis_engine import evaluate_commitment

    # 1) Alphabet/Meta 上修 + Microsoft 自然年下调 -> 混合指引，停在 Watch 不升 Confirmed
    mixed_rows = [
        {"date": "2026-10-28", "company": "Microsoft", "metric": "calendar 2026 capex guidance", "value": 170.0, "period": "cal"},
        {"date": "2026-07-29", "company": "Microsoft", "metric": "calendar 2026 capex guidance", "value": 175.0, "period": "cal"},
        {"date": "2026-10-21", "company": "Meta", "metric": "fy2026 capex guidance low", "value": 135.0, "period": "rev"},
        {"date": "2026-10-21", "company": "Meta", "metric": "fy2026 capex guidance high", "value": 145.0, "period": "rev"},
        {"date": "2026-10-21", "company": "Meta", "metric": "fy2026 capex guidance previous low", "value": 130.0, "period": "rev"},
        {"date": "2026-10-21", "company": "Meta", "metric": "fy2026 capex guidance previous high", "value": 145.0, "period": "rev"},
        {"date": "2026-07-22", "company": "Alphabet", "metric": "fy2026 capex guidance low", "value": 195.0, "period": "rev"},
        {"date": "2026-07-22", "company": "Alphabet", "metric": "fy2026 capex guidance high", "value": 205.0, "period": "rev"},
        {"date": "2026-07-22", "company": "Alphabet", "metric": "fy2026 capex guidance previous low", "value": 175.0, "period": "rev"},
        {"date": "2026-07-22", "company": "Alphabet", "metric": "fy2026 capex guidance previous high", "value": 185.0, "period": "rev"},
        {"date": "2026-06-30", "company": "Meta", "metric": "capex actual", "value": 30.0, "period": "FY2026 Q2"},
        {"date": "2026-09-30", "company": "Meta", "metric": "capex actual", "value": 34.0, "period": "FY2026 Q3"},
        {"date": "2026-06-30", "company": "Alphabet", "metric": "capex actual", "value": 45.0, "period": "FY2026 Q2"},
        {"date": "2026-09-30", "company": "Alphabet", "metric": "capex actual", "value": 51.0, "period": "FY2026 Q3"},
    ]
    c_mixed = evaluate_commitment({"capex": {"rows": mixed_rows}, "reference": {}})
    assert c_mixed["metrics"]["guidanceRevisedDown"] == ["Microsoft"]
    assert c_mixed["metrics"]["guidanceRevisedUp"] == ["Alphabet", "Meta"]
    assert c_mixed["metrics"]["mixedGuidance"] is True
    assert c_mixed["state"] == "Inflection Watch"

    # 2) 纯松动：2 家下调指引 + 2 家后续单季 actual 环比下降 -> Confirmed · loosening
    down_rows = [
        {"date": "2026-10-28", "company": "Microsoft", "metric": "calendar 2026 capex guidance", "value": 160.0, "period": "cal"},
        {"date": "2026-07-29", "company": "Microsoft", "metric": "calendar 2026 capex guidance", "value": 175.0, "period": "cal"},
        {"date": "2026-10-29", "company": "Amazon", "metric": "calendar 2026 capex guidance", "value": 190.0, "period": "cal"},
        {"date": "2026-07-29", "company": "Amazon", "metric": "calendar 2026 capex guidance", "value": 220.0, "period": "cal"},
        {"date": "2026-06-30", "company": "Meta", "metric": "capex actual", "value": 35.0, "period": "FY2026 Q2"},
        {"date": "2026-09-30", "company": "Meta", "metric": "capex actual", "value": 28.0, "period": "FY2026 Q3"},
        {"date": "2026-06-30", "company": "Amazon", "metric": "capex actual", "value": 70.0, "period": "FY2026 Q2"},
        {"date": "2026-09-30", "company": "Amazon", "metric": "capex actual", "value": 60.0, "period": "FY2026 Q3"},
    ]
    c_down = evaluate_commitment({"capex": {"rows": down_rows}, "reference": {}})
    assert c_down["state"] == "Confirmed"
    assert c_down["direction"] == "loosening"


def test_weekly_delta_reports_state_and_divergence_changes(tmp_path):
    from thesis_engine import compute_weekly_deltas

    history = tmp_path / "history"
    history.mkdir()
    prev = {
        "generatedAt": "2026-11-14T00:00:00Z",
        "clocks": [
            {"clock_id": "supply_price", "title": "Supply Price", "state": "Trend", "direction": None, "metrics": {"divergentFamilies": [], "frontierPanels": {"ornn:B200": {"change30dPct": 1.0}}}},
            {"clock_id": "capacity", "title": "Capacity & Utilization", "state": "Trend", "direction": None, "metrics": {"latestTotalOffers": 200}},
            {"clock_id": "demand_unit_economics", "title": "Demand & Unit Economics", "state": "Observing", "direction": None, "metrics": {}},
            {"clock_id": "commitment_monetization", "title": "Commitment & Monetization", "state": "Observing", "direction": None, "metrics": {"guidanceRevisedUp": [], "guidanceRevisedDown": []}},
        ],
    }
    (history / "2026-11-14.json").write_text(json.dumps(prev), encoding="utf-8")

    cur = {
        "generatedAt": "2026-11-21T00:00:00Z",
        "clocks": [
            {"clock_id": "supply_price", "title": "Supply Price", "state": "Confirmed", "direction": "intensifying", "metrics": {"divergentFamilies": ["H100"], "frontierPanels": {"ornn:B200": {"change30dPct": 12.0}}}},
            {"clock_id": "capacity", "title": "Capacity & Utilization", "state": "Trend", "direction": None, "metrics": {"latestTotalOffers": 250}},
            {"clock_id": "demand_unit_economics", "title": "Demand & Unit Economics", "state": "Observing", "direction": None, "metrics": {}},
            {"clock_id": "commitment_monetization", "title": "Commitment & Monetization", "state": "Inflection Watch", "direction": "intensifying", "metrics": {"guidanceRevisedUp": ["Meta"], "guidanceRevisedDown": ["Microsoft"]}},
        ],
    }
    delta = compute_weekly_deltas(cur, history)
    assert delta["baselineDate"] == "2026-11-14"
    kinds = {item["kind"] for item in delta["items"]}
    assert {"state_change", "divergence", "panel_move", "depth_move", "guidance_change"} <= kinds
