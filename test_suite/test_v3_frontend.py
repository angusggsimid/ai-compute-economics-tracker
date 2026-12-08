"""Structural and contract tests for the v3 unified single-page architecture."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "html_dashboard"))

from build_time_series_dashboard import (  # noqa: E402
    BENCHMARK_CARDS,
    build_html,
    build_slices,
    build_snapshot,
    write_public_site,
)


def test_public_site_is_slim_single_page_with_modular_assets_and_slices(tmp_path: Path) -> None:
    snapshot = build_snapshot(freeze=False)
    site = write_public_site(snapshot, public_dir=tmp_path, freeze=False)

    # Exactly ONE HTML page under public/ (no 174-page directory sprawl)
    html_files = list(tmp_path.rglob("*.html"))
    assert [p.relative_to(tmp_path).as_posix() for p in html_files] == ["index.html"]

    index_html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert len(index_html) < 60_000, "public/index.html should be a slim HTTP shell, not a multi-MB monolith"
    assert 'href="assets/styles.css' in index_html
    assert 'href="assets/story.css' in index_html
    assert 'src="assets/charts.js' in index_html
    assert 'src="assets/story.js' in index_html
    assert 'src="assets/app.js' in index_html
    assert "window.__INLINE_DATA__" not in index_html

    for asset in ("styles.css", "story.css", "charts.js", "story.js", "app.js"):
        assert (tmp_path / "assets" / asset).is_file()

    # All 6 v3 slices + manifest exist and parse cleanly
    for slice_name in ("summary.json", "line_a.json", "line_b.json", "line_c.json", "landscape.json", "sandbox.json", "manifest.json"):
        path = tmp_path / "data" / slice_name
        assert path.is_file(), f"Missing v3 slice: {slice_name}"
        parsed = json.loads(path.read_text(encoding="utf-8"))
        assert isinstance(parsed, dict) and parsed

    # Landscape slice focuses strictly on the 5 benchmark GPUs with reproducible receipts
    land = json.loads((tmp_path / "data" / "landscape.json").read_text(encoding="utf-8"))
    assert tuple(c["id"] for c in land["cards"]) == BENCHMARK_CARDS
    h100 = next(c for c in land["cards"] if c["id"] == "H100")
    assert h100["markets"]["on_demand"]["latest"]["offers"], "Latest offers must be present"
    assert "offers" not in h100["markets"]["on_demand"]["series"][0], "Historical series must not carry per-day offers bloat"
    assert h100["weeklyIndex"]["series"], "Weekly frozen index series must be populated"
    assert h100["receipt"] and h100["receipt"]["included"], "Reproducible receipt must be attached"

    # Line A / B / C v3.1 (schemaVersion 4) high-signal data present
    line_a = json.loads((tmp_path / "data" / "line_a.json").read_text(encoding="utf-8"))
    tw = line_a["taiwanSupplyChain"]
    assert len(tw["stocks"]) == 15
    assert len(tw["companies"]) == 15
    assert len(tw["links"]) == 4
    assert all(s["stockId"] != "2317" for s in tw["stocks"]), "2317 Hon Hai must stay excluded from composite stocks"
    assert [r["stockId"] for r in tw["referenceStocks"]] == ["2317"]
    assert len(tw["compositeMonthly"]) >= 24
    assert line_a["epochShipments"]["quarters"]
    assert line_a["epochDataCenters"]["totalCampusCount"] >= 100
    assert line_a["secSupplyChain"]["inventoryTab"]["companies"]
    assert line_a["siliconPowerMismatch"]["quarters"]
    assert line_a["stance"]["state"]
    assert "fred-power-chart" not in index_html, "Legacy FRED electricity chart should be retired from index.html"

    line_b = json.loads((tmp_path / "data" / "line_b.json").read_text(encoding="utf-8"))
    assert line_b["stance"]["state"]
    assert line_b["b1PricingDesk"]["cards"]
    assert line_b["b2Basis"]["byGpu"]
    assert line_b["b3Availability"]["availability"]
    assert line_b["b4b5Hyperscaler"]["scorecardRows"]
    assert line_b["capexFinancials"]
    assert line_b["officialEvents"]

    line_c = json.loads((tmp_path / "data" / "line_c.json").read_text(encoding="utf-8"))
    assert line_c["stance"]["state"]
    assert line_c["c1Scissors"]["windows"]
    assert line_c["c2Profitability"]["models"]
    assert line_c["c3SpendBarbell"]["weeklySpendCorridor"]
    assert line_c["activePriceRevisions"]["bareOnly"] is True
    assert line_c["macroPaybackBridge"]["sumForbidden"] is True
    assert line_c["inferenceMargin"]["benchmarks"]
    assert line_c["inferenceMargin"]["dailyFloorSeries"]
    assert line_c["inferenceMargin"]["frontierMarginCushionPct"] is not None


def test_standalone_monitor_html_embeds_inline_data_and_all_three_lines() -> None:
    snapshot = build_snapshot(freeze=False)
    html = build_html(snapshot, inline_assets=True)
    assert "window.__INLINE_DATA__=" in html
    for anchor in (
        'id="view-mode-toggle"',
        'id="overview"',
        'id="pipeline-hero-slot"',
        'id="story-briefing"',
        'id="line-a"',
        'id="line-b"',
        'id="line-c"',
        'id="sandbox"',
        'id="full-seesaw-slot"',
        'id="landscape"',
    ):
        assert anchor in html
    slices = build_slices(snapshot)
    assert len(slices["sandbox"]["series"]) >= 7
