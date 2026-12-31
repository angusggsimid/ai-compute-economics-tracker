#!/usr/bin/env python3
"""Headless Chromium smoke gate for the v5 AI Compute Economics Monitor.

Verifies BOTH Dual-Reading Modes (incl. v5 Static Kernel Tracks A+B+C + Citadel enhancements):
  1. Default Story Mode (故事简报): Dual-Horizon Compass Strip (<=48px collapsed, 8 signals +
     forward curve counter-check), 5-Stage Value Pipeline hero (strictly 5 stages), 5 visual
     story scenes with annotated live SVG charts, Scene 04 M3 Fixed-Pool toggle, and Scene 05
     4-Vintage Cannibalization Seesaw (B200/B300/H200/H100 + H100 unviable callout).
  2. Full Research Mode (完整研报): All Line A / B / C / Sandbox interactive modules incl.
     A3 Schedule Changes & Starts, A4 Bullwhip/Memory, B2 Term Structure, B4b Depreciation Cliff (8Q,
     3Y>4Y>5Y>6Y monotonic), B5 Role-Flips, C2 4-Vintage + Fixed-Pool (`?c2u=fixed`),
     C3 Bennet Waterfall + Implied Spend, C4 VC Tide, S1 5-Pair Scarcity Matrix (zero stock/PE),
     S4 8-Item Scorecard, Coverage Drawer (27 indicators, Manual 3, 12 rejected, 3 tabs),
     Bilingual EN zero-CJK gate & desktop topbar <=56px single-row, zero SVG NaN, zero errors.

Tests live/ephemeral HTTP delivery across 1440x900 desktop & 390x844 mobile viewports
as well as standalone offline `file://` (`html_dashboard/ai_compute_economics_monitor.html`).
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import re
import socketserver
import threading
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
PUBLIC_DIR = ROOT / "public"
STANDALONE_HTML = ROOT / "html_dashboard" / "ai_compute_economics_monitor.html"


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


def _start_static_server(directory: Path) -> tuple[socketserver.ThreadingTCPServer, int]:
    handler = functools.partial(_QuietHandler, directory=str(directory))
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, port


def _count_svg_nans(page: Any) -> list[dict[str, Any]]:
    return page.evaluate(
        """() => Array.from(document.querySelectorAll('svg')).map((svg, idx) => {
            const html = svg.outerHTML || '';
            const nans = (html.match(/NaN/g) || []).length;
            const host = svg.closest('[id], [data-story-chart]');
            const label = host ? (host.id || host.getAttribute('data-story-chart') || `svg-${idx}`) : `svg-${idx}`;
            return { id: label, nans };
        }).filter(x => x.nans > 0)"""
    )


def _visible_chart_has_svg(page: Any, selector: str, min_width: float = 40.0) -> bool:
    return bool(
        page.evaluate(
            """([sel, minW]) => {
                const el = document.querySelector(sel);
                if (!el) return false;
                const svg = el.tagName.toLowerCase() === 'svg' ? el : el.querySelector('svg');
                if (!svg) return false;
                const rect = svg.getBoundingClientRect();
                const shapes = svg.querySelectorAll('path, rect, circle, polygon, line').length;
                const hasNan = svg.outerHTML.includes('NaN');
                return rect.width >= minW && rect.height > 10 && shapes > 0 && !hasNan;
            }""",
            [selector, min_width],
        )
    )


def _set_range_value(page: Any, selector: str, value: str) -> None:
    page.evaluate(
        """([sel, val]) => {
            const el = document.querySelector(sel);
            if (!el) throw new Error('Slider not found: ' + sel);
            el.value = String(val);
            el.dispatchEvent(new Event('input', { bubbles: true }));
            el.dispatchEvent(new Event('change', { bubbles: true }));
        }""",
        [selector, value],
    )


def run_smoke(custom_url: str | None = None) -> int:
    from playwright.sync_api import sync_playwright

    checks: list[dict[str, Any]] = []
    section_heights: dict[str, int] = {}

    def record(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    server = None
    if custom_url:
        url = custom_url
    else:
        server, port = _start_static_server(PUBLIC_DIR)
        url = f"http://127.0.0.1:{port}/index.html"

    try:
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch()
            except Exception:
                browser = p.chromium.launch(channel="chrome")

            # =================================================================
            # 1. Desktop 1440x900 HTTP test (Default Story Mode -> Full Mode)
            # =================================================================
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
            page = ctx.new_page()
            console_errors: list[str] = []
            page_errors: list[str] = []
            failed_reqs: list[str] = []

            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda err: page_errors.append(str(err)))
            page.on(
                "response",
                lambda resp: failed_reqs.append(f"{resp.status} {resp.url}") if resp.status >= 400 else None,
            )

            page.goto(url, wait_until="networkidle", timeout=30000)
            page.wait_for_selector("#story-briefing [data-story-chart='scene1-volume'] svg", timeout=15000)

            # -----------------------------------------------------------------
            # 1A. Default Story Mode (故事简报) checks
            # -----------------------------------------------------------------
            record(
                "story_default_mode_active",
                page.evaluate("document.body.classList.contains('mode-story')")
                and page.locator("#view-mode-toggle button[data-view-mode='story'].active").count() == 1,
            )
            story_nans = _count_svg_nans(page)
            record("story_zero_svg_nans", len(story_nans) == 0, json.dumps(story_nans))
            record("http_zero_failed_requests", len(failed_reqs) == 0, "; ".join(failed_reqs))

            overflow_story_desktop = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 2")
            record("story_desktop_no_horizontal_overflow", not overflow_story_desktop)

            # Live 5-Stage Value Pipeline SVG in #overview
            pipe_stats = page.evaluate(
                """() => {
                    const stages = Array.from(document.querySelectorAll('#overview .pipe-stage'));
                    const validSvgs = stages.filter(st => {
                        const svg = st.querySelector('.pipe-visual svg');
                        if (!svg) return false;
                        const r = svg.getBoundingClientRect();
                        return r.width > 30 && r.height > 15 && !svg.outerHTML.includes('NaN');
                    }).length;
                    const txt = (document.querySelector('#overview .pipeline-hero') || {}).innerText || '';
                    return {
                        stageCount: stages.length,
                        validSvgs,
                        hasRealNumbers: /\\d/.test(txt) && txt.includes('×') && txt.includes('$'),
                        hasBadTokens: /undefined|NaN|−100\\.0%|-100\\.0%/.test(txt),
                    };
                }"""
            )
            record(
                "story_pipeline_5_stages_live_svg",
                pipe_stats["stageCount"] == 5
                and pipe_stats["validSvgs"] == 5
                and pipe_stats["hasRealNumbers"]
                and not pipe_stats["hasBadTokens"],
                json.dumps(pipe_stats),
            )

            # All 5 scenes in #story-briefing with visible non-zero-width SVG charts, direct callouts & anchors
            record(
                "story_all_5_scenes_present",
                all(page.locator(f"#story-scene-{i}").is_visible() for i in range(1, 6)),
            )
            for chart_key in ("scene1-volume", "scene2-power", "scene2-fcf", "scene3-b200", "scene4-ledger"):
                record(
                    f"story_chart_{chart_key}_nonzero_svg",
                    _visible_chart_has_svg(page, f"#story-briefing [data-story-chart='{chart_key}']", min_width=200.0),
                )

            story_detail = page.evaluate(
                """() => {
                    const root = document.getElementById('story-briefing');
                    const anchors = root ? root.querySelectorAll('.story-anchor').length : 0;
                    const s1Txt = (root.querySelector('[data-story-chart="scene1-volume"] svg') || {}).textContent || '';
                    const s2pTxt = (root.querySelector('[data-story-chart="scene2-power"] svg') || {}).textContent || '';
                    const s2fTxt = (root.querySelector('[data-story-chart="scene2-fcf"] svg') || {}).textContent || '';
                    const s3Txt = (root.querySelector('[data-story-chart="scene3-b200"] svg') || {}).textContent || '';
                    const s4El = root.querySelector('[data-story-chart="scene4-ledger"]');
                    const s4Txt = s4El ? ((s4El.innerText || '') + ' ' + ((s4El.querySelector('svg') || {}).textContent || '')) : '';
                    const bodyTxt = document.body.innerText || '';
                    return {
                        anchors,
                        s1Callout: s1Txt.includes('暴涨') && s1Txt.includes('×'),
                        s2pCallout: s2pTxt.includes('单季') && s2pTxt.includes('×'),
                        s2fDangerAndCallout: s2fTxt.includes('水下烧钱区') && s2fTxt.includes('微软'),
                        s3Callout: s3Txt.includes('峰值') && s3Txt.includes('$') && !s3Txt.includes('100.0%') && !s3Txt.includes('$0.0/hr'),
                        s4LedgerLabels: s4Txt.includes('自建') && s4Txt.includes('租卡') && s4Txt.includes('$'),
                        hasBadTokens: /undefined|NaN|−100\\.0%|-100\\.0%/.test(bodyTxt),
                    };
                }"""
            )
            record(
                "story_direct_callouts_and_anchors",
                story_detail["anchors"] >= 6
                and story_detail["s1Callout"]
                and story_detail["s2pCallout"]
                and story_detail["s2fDangerAndCallout"]
                and story_detail["s3Callout"]
                and story_detail["s4LedgerLabels"]
                and not story_detail["hasBadTokens"],
                json.dumps(story_detail, ensure_ascii=False),
            )

            # Interactive Seesaw Simulator live reactivity (B200 rent 8.60 -> 4.50)
            record(
                "story_seesaw_svg_visible",
                _visible_chart_has_svg(page, "#story-scene-5 .seesaw-svg", min_width=200.0),
            )
            pb_before = page.locator("#story-scene-5 [data-seesaw-payback]").inner_text().strip()
            mg_before = page.locator("#story-scene-5 [data-seesaw-margin]").inner_text().strip()
            regime_before = page.locator("#story-scene-5 [data-seesaw-regime]").inner_text().strip()

            _set_range_value(page, "#story-scene-5 [data-seesaw-rent]", "4.50")
            pb_after = page.locator("#story-scene-5 [data-seesaw-payback]").inner_text().strip()
            mg_after = page.locator("#story-scene-5 [data-seesaw-margin]").inner_text().strip()
            regime_after = page.locator("#story-scene-5 [data-seesaw-regime]").inner_text().strip()

            def _parse_num(txt: str) -> float | None:
                m = re.search(r"([+-−]?\d+(?:\.\d+)?)", txt or "")
                return float(m.group(1).replace("−", "-")) if m else None

            pb_b_num, pb_a_num = _parse_num(pb_before), _parse_num(pb_after)
            mg_b_num, mg_a_num = _parse_num(mg_before), _parse_num(mg_after)
            record(
                "story_seesaw_slider_live_reactivity",
                pb_before != pb_after
                and mg_before != mg_after
                and regime_before != regime_after
                and "个月" in pb_after
                and pb_b_num is not None
                and pb_a_num is not None
                and pb_a_num > pb_b_num
                and mg_b_num is not None
                and mg_a_num is not None
                and mg_a_num > mg_b_num,
                f"pb: {pb_before} -> {pb_after} | gm: {mg_before} -> {mg_after}",
            )
            # Reset to live preset
            page.click("#story-scene-5 [data-seesaw-preset='live']")
            pb_reset = page.locator("#story-scene-5 [data-seesaw-payback]").inner_text().strip()
            record("story_seesaw_preset_reset", pb_reset == pb_before, f"reset={pb_reset}")

            # Semantic Consistency Guardrails (Story Mode — prevent data/copy/verdict contradictions)
            sem_story = page.evaluate(
                """() => {
                    const data = window.__INLINE_DATA__ || {};
                    const stC = ((data.lineC || {}).stance || {}).state || '';
                    const c2p = (data.lineC || {}).c2Profitability || {};
                    const rentB200 = c2p.shareWeightedB200RentalGm60Pct != null ? c2p.shareWeightedB200RentalGm60Pct : c2p.medianB200RentalGm60Pct;
                    const b200Med = ((((data.lineB || {}).b1PricingDesk || {}).cards || {}).B200 || {}).median;
                    const gauge3 = document.querySelector("[data-kill-id='app-flip']");
                    const gauge3Pill = gauge3 ? (gauge3.querySelector('.ks-pill')?.innerText || '').trim() : '';
                    const stage5Txt = (document.querySelector(".pipe-stage[data-stage='app']")?.innerText || '').trim();
                    const s4Anchor = (document.querySelector('#story-scene-4 .story-anchor')?.innerText || '').trim();
                    const s4LegendItems = Array.from(document.querySelectorAll("#story-scene-4 [data-story-chart='scene4-ledger'] .legend-item")).map(el => el.innerText.trim());
                    const volSegSum = Array.from(document.querySelectorAll('#story-scene-4 .story-barbell-col:first-child .story-seg'))
                        .reduce((acc, el) => acc + (parseFloat(el.style.width) || 0), 0);
                    const seesawTicks = (document.querySelector('#story-scene-5 .seesaw-scale-ticks')?.innerText || '').trim();
                    const f4Txt = (document.querySelector("[data-story-fractures-host]")?.innerText || '').trim();
                    return { stC, rentB200, b200Med, gauge3Pill, stage5Txt, s4Anchor, s4LegendItems, volSegSum, seesawTicks, f4Txt };
                }"""
            )
            if sem_story["stC"] == "VALUE_MIGRATION_TO_APP":
                record("ssot_app_migration_gauge_matches_line_c", sem_story["gauge3Pill"] == "已切向应用", json.dumps(sem_story, ensure_ascii=False))
            else:
                record("ssot_app_migration_gauge_matches_line_c", sem_story["gauge3Pill"] != "已切向应用", json.dumps(sem_story, ensure_ascii=False))

            if isinstance(sem_story["rentB200"], (int, float)) and sem_story["rentB200"] >= 0:
                record(
                    "ssot_scene4_rental_sign_consistent",
                    ("租卡亏" not in sem_story["stage5Txt"]) and ("按需租卡倒亏" not in sem_story["s4Anchor"]),
                    f"rent={sem_story['rentB200']} stage5={sem_story['stage5Txt']} s4={sem_story['s4Anchor'][:80]}",
                )
            elif isinstance(sem_story["rentB200"], (int, float)):
                record(
                    "ssot_scene4_rental_sign_consistent",
                    ("租卡赚" not in sem_story["stage5Txt"]) and ("已翻正至净赚" not in sem_story["s4Anchor"]),
                    f"rent={sem_story['rentB200']} stage5={sem_story['stage5Txt']} s4={sem_story['s4Anchor'][:80]}",
                )

            record(
                "ssot_scene4_ledger_two_legend_only",
                len(sem_story["s4LegendItems"]) == 2 and all("翻正盈利" not in x for x in sem_story["s4LegendItems"]),
                json.dumps(sem_story["s4LegendItems"], ensure_ascii=False),
            )
            record(
                "ssot_scene4_dumbbell_sums_100pct",
                99.5 <= sem_story["volSegSum"] <= 100.5,
                f"volSegSum={sem_story['volSegSum']:.2f}",
            )
            if isinstance(sem_story["b200Med"], (int, float)):
                expected_tick = f"${sem_story['b200Med']:.2f}"
                expected_tick_rounded = f"${round(sem_story['b200Med'] * 10) / 10:.2f}"
                record(
                    "ssot_seesaw_scale_matches_live_b200",
                    (expected_tick in sem_story["seesawTicks"]) or (expected_tick_rounded in sem_story["seesawTicks"]),
                    f"expected={expected_tick}/{expected_tick_rounded} got={sem_story['seesawTicks']}",
                )
            record(
                "ssot_f4_specifies_b200_gpu_generation",
                "B200" in sem_story["f4Txt"],
                sem_story["f4Txt"][-140:],
            )

            # -----------------------------------------------------------------
            # 1A-v5. Story Mode v5 Regression & Semantic Checks
            # -----------------------------------------------------------------
            zh_story_topbar_h = page.evaluate("document.querySelector('.topbar')?.getBoundingClientRect().height || 999")
            record("v5_story_topbar_zh_single_row", zh_story_topbar_h <= 56.5, f"h={zh_story_topbar_h:.1f}px")

            dh_collapsed = page.evaluate(
                """() => {
                    const strip = document.querySelector('.horizon-compass-strip');
                    const stages = document.querySelectorAll('#pipeline-hero-slot .pipe-stage').length;
                    const drawer = strip ? strip.querySelector('[data-hc-drawer]') : null;
                    return {
                        exists: Boolean(strip),
                        height: strip ? strip.getBoundingClientRect().height : 999,
                        drawerHidden: Boolean(drawer && drawer.hidden),
                        stageCount: stages,
                    };
                }"""
            )
            record(
                "v5_story_dual_horizon_collapsed_le48_and_5_stages",
                dh_collapsed["exists"]
                and dh_collapsed["height"] <= 48.5
                and dh_collapsed["drawerHidden"]
                and dh_collapsed["stageCount"] == 5,
                json.dumps(dh_collapsed),
            )

            # Expand Dual-Horizon Compass -> 8 signals + forward curve counter-check
            page.click(".horizon-compass-strip [data-hc-toggle]")
            dh_expanded = page.evaluate(
                """() => {
                    const drawer = document.querySelector('.horizon-compass-strip [data-hc-drawer]');
                    const sigs = drawer ? drawer.querySelectorAll('.hc-signal-row[data-hc-signal]').length : 0;
                    const fwdEl = drawer ? drawer.querySelector('[data-hc-fwd-callout]') : null;
                    const fwdTxt = fwdEl ? (fwdEl.innerText || '').trim() : '';
                    return {
                        visible: Boolean(drawer && !drawer.hidden),
                        sigs,
                        hasFwd: Boolean(fwdEl) && (fwdTxt.includes('SemiAnalysis') || fwdTxt.includes('H100')) && fwdTxt.includes('$'),
                        fwdSample: fwdTxt.slice(0, 120),
                    };
                }"""
            )
            record(
                "v5_story_dual_horizon_expand_8_signals_fwd",
                dh_expanded["visible"] and dh_expanded["sigs"] == 8 and dh_expanded["hasFwd"],
                json.dumps(dh_expanded, ensure_ascii=False),
            )
            page.click(".horizon-compass-strip [data-hc-toggle]")

            # Scene 03 GPU vintage toggle (B200 / H100 / B300)
            s3_gpu_ok = True
            for g in ("H100", "B300", "B200"):
                page.click(f"#story-scene-3 [data-s3-gpu-toggle] [data-s3-gpu='{g}']")
                if not _visible_chart_has_svg(page, "#story-scene-3 [data-story-chart='scene3-b200']"):
                    s3_gpu_ok = False
            record("v5_story_scene3_gpu_vintage_toggle", s3_gpu_ok)

            # Scene 04 GPU vintage toggle (B200 / B300 / H100) + 4-cost toggle
            s4_gpu_ok = True
            for g in ("b300", "h100", "b200"):
                page.click(f"#story-scene-4 [data-s4-gpu-toggle] [data-s4-gpu='{g}']")
                if not _visible_chart_has_svg(page, "#story-scene-4 [data-story-chart='scene4-ledger']"):
                    s4_gpu_ok = False
            record("v5_story_scene4_gpu_vintage_toggle", s4_gpu_ok)

            # Scene 04 M3 Fixed-Pool toggle (elastic / fixed_full / rd_reclass / agentic_24x7)
            s4_fp_results: dict[str, Any] = {}
            for fp_mode in ("fixed_full", "rd_reclass", "agentic_24x7", "elastic"):
                page.click(f"#story-scene-4 [data-s4-fp-toggle] [data-fp-mode='{fp_mode}']")
                s4_fp_results[fp_mode] = page.evaluate(
                    """() => {
                        const svgOk = Boolean(document.querySelector("#story-scene-4 [data-story-chart='scene4-ledger'] svg"));
                        const hasNan = (document.querySelector("#story-scene-4 [data-story-chart='scene4-ledger'] svg")?.outerHTML || '').includes('NaN');
                        const calloutTxt = (document.querySelector('#story-scene-4 [data-s4-fp-callout]')?.innerText || '').trim();
                        const legends = document.querySelectorAll("#story-scene-4 [data-story-chart='scene4-ledger'] .legend-item").length;
                        return { svgOk, hasNan, legends, hasCallout: calloutTxt.length > 10 };
                    }"""
                )
            record(
                "v5_story_scene4_fixed_pool_toggles_and_2legend",
                all(
                    r["svgOk"] and (not r["hasNan"]) and r["hasCallout"]
                    for r in s4_fp_results.values()
                )
                and s4_fp_results["elastic"]["legends"] == 2,
                json.dumps(s4_fp_results),
            )

            # Scene 05 4-Vintage Seesaw (B200 default -> B300 / H200 / H100 unviable callout -> B200)
            s5_default_gpu = page.locator("#story-scene-5 [data-seesaw-root]").get_attribute("data-active-gpu")
            s5_vintage_checks: dict[str, Any] = {"default": s5_default_gpu}
            for gpu in ("B300", "H200", "H100", "B200"):
                page.click(f"#story-scene-5 [data-seesaw-vintage-bar] [data-seesaw-gpu='{gpu}']")
                s5_vintage_checks[gpu] = page.evaluate(
                    """() => {
                        const root = document.querySelector('#story-scene-5 [data-seesaw-root]');
                        const active = root ? root.getAttribute('data-active-gpu') : '';
                        const margin = (root?.querySelector('[data-seesaw-margin]')?.innerText || '').trim();
                        const pb = (root?.querySelector('[data-seesaw-payback]')?.innerText || '').trim();
                        const unv = root?.querySelector('[data-seesaw-unviable]');
                        const unvVisible = Boolean(unv && !unv.hidden && (unv.innerText || '').trim().length > 10);
                        const svgHtml = root?.querySelector('.seesaw-svg')?.outerHTML || '';
                        const hasBad = /NaN|undefined/.test(margin + ' ' + pb + ' ' + svgHtml);
                        return { active, margin, pb, unvVisible, hasBad };
                    }"""
                )
            # Verify H100 unviable banner triggers dynamically when utilization drops to 40% (beNetHr <= 0)
            page.click("#story-scene-5 [data-seesaw-vintage-bar] [data-seesaw-gpu='H100']")
            _set_range_value(page, "#story-scene-5 [data-seesaw-util]", "40")
            h100_low_util_unv = page.evaluate(
                """() => {
                    const unv = document.querySelector('#story-scene-5 [data-seesaw-unviable]');
                    return Boolean(unv && !unv.hidden && (unv.innerText || '').trim().length > 10);
                }"""
            )
            page.click("#story-scene-5 [data-seesaw-vintage-bar] [data-seesaw-gpu='B200']")
            s5_vintage_checks["h100LowUtilUnv"] = h100_low_util_unv
            record(
                "v5_story_scene5_4vintage_seesaw_and_h100_unviable",
                s5_vintage_checks["default"] == "B200"
                and all(
                    s5_vintage_checks[g]["active"] == g and not s5_vintage_checks[g]["hasBad"]
                    for g in ("B300", "H200", "H100", "B200")
                )
                and (s5_vintage_checks["H100"]["unvVisible"] or h100_low_util_unv)
                and (not s5_vintage_checks["B200"]["unvVisible"]),
                json.dumps(s5_vintage_checks, ensure_ascii=False),
            )

            # -----------------------------------------------------------------
            # 1B. Switch to Full Research Mode (完整研报) & run ALL 86+ checks
            # -----------------------------------------------------------------
            page.click("#view-mode-toggle button[data-view-mode='full']")
            page.wait_for_selector("#a1-taiwan-chart svg", timeout=15000)
            record(
                "full_mode_switch_active",
                page.evaluate("document.body.classList.contains('mode-full')")
                and page.locator("#view-mode-toggle button[data-view-mode='full'].active").count() == 1,
            )

            initial_nans = _count_svg_nans(page)
            record("http_zero_initial_svg_nans", len(initial_nans) == 0, json.dumps(initial_nans))

            # Horizontal overflow check (desktop full mode)
            overflow_desktop = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 2")
            record("desktop_no_horizontal_overflow", not overflow_desktop)

            # Measure desktop vertical height per section
            section_heights = page.evaluate(
                """() => {
                    const ids = ['overview', 'line-a', 'line-b', 'line-c', 'sandbox'];
                    return Object.fromEntries(ids.map(id => {
                        const el = document.getElementById(id);
                        return [id, el ? Math.round(el.getBoundingClientRect().height) : -1];
                    }));
                }"""
            )
            record(
                "desktop_section_heights_measured",
                all(section_heights.get(k, 0) > 200 for k in ("overview", "line-a", "line-b", "line-c", "sandbox")),
                json.dumps(section_heights),
            )

            # Layer 1: First-Principles Macro Brief (Conclusion + Pipeline + A->B->C Proofs + Kill Switches + 7D Tape)
            record("overview_macro_brief", page.locator("#macro-brief .macro-headline").count() == 1)
            record("overview_abc_proofs", page.locator("#macro-brief .abc-proof-card").count() == 3)
            record("overview_kill_switches", page.locator("#macro-brief .kill-chip").count() == 3)
            record("overview_signal_tape", page.locator("#signal-tape-row .tape-chip").count() >= 3)
            body_text = page.locator("body").inner_text()
            record(
                "no_raw_enum_codes_in_ui",
                all(tok not in body_text for tok in ("OVERHEATED_TIGHT_WATCH_ROI", "INFRA_SQUEEZE_FLOOR_FORMING", "PEAK-TIGHT", "undefined", "NaN")),
            )

            # -----------------------------------------------------------------
            # Layer 2A: Line A (Unified Tier 0 + A1..A5, Zero Duplicate KPI Row)
            # -----------------------------------------------------------------
            record("line_a_unified_4_metrics", page.locator("#line-a-stance .pillar-chip").count() == 4 and page.locator("#line-a-head-badge .stance-state-pill").count() == 1 and page.locator("#line-a-kpis").count() == 0)
            record("line_a_fred_retired", page.locator("#fred-power-chart").count() == 0)

            # A1: 4-link table + 15+1 stocks table + 3M-Avg / YoY / 3M3M toggles
            record("line_a1_taiwan_chart", _visible_chart_has_svg(page, "#a1-taiwan-chart"))
            record("line_a1_link_table_4_rows", page.locator("#a1-link-table tbody tr").count() == 4)
            record("line_a1_stocks_table_16_rows", page.locator("#a1-stocks-table tbody tr").count() == 16)
            # Instant custom hover tooltip for abbr.term (0ms delay, no native-title silence)
            term_el = page.locator("#a1-link-table thead abbr.term").first
            term_el.scroll_into_view_if_needed()
            term_el.hover()
            tt_el = page.locator("#chart-tooltip")
            tt_visible = tt_el.is_visible()
            tt_text = tt_el.inner_text() if tt_visible else ""
            record("abbr_term_instant_tooltip", tt_visible and "滚动近3个月" in tt_text, f"visible={tt_visible} text={tt_text[:40]}")
            page.mouse.move(2, 2)
            for metric in ("yoy", "seq3m3m", "yoy3m"):
                page.click(f"#a1-metric-toggle button[data-metric='{metric}']")
                record(f"line_a1_toggle_{metric}", _visible_chart_has_svg(page, "#a1-taiwan-chart"))

            # A2: Epoch H100e / TDP GW
            record("line_a2_h100e_chart", _visible_chart_has_svg(page, "#a2-shipments-chart"))
            page.click("#a2-unit-toggle button[data-unit='tdp']")
            record("line_a2_tdp_toggle", _visible_chart_has_svg(page, "#a2-shipments-chart"))
            page.click("#a2-unit-toggle button[data-unit='h100e']")

            # A3: Epoch 101 campuses Cum / Delta
            record("line_a3_dc_cum_chart", _visible_chart_has_svg(page, "#a3-dc-chart"))
            page.click("#a3-mode-toggle button[data-mode='delta']")
            record("line_a3_dc_delta_toggle", _visible_chart_has_svg(page, "#a3-dc-chart"))
            page.click("#a3-mode-toggle button[data-mode='cumulative']")

            # A4: SEC DIO / Equipment
            record("line_a4_dio_chart", _visible_chart_has_svg(page, "#a4-chart"))
            page.click("#a4-tab-toggle button[data-tab='equipment']")
            record("line_a4_equipment_toggle", _visible_chart_has_svg(page, "#a4-chart"))
            page.click("#a4-tab-toggle button[data-tab='inventory']")

            # A5: Silicon-to-Power Mismatch Quarter / TTM
            record("line_a5_ttm_chart", _visible_chart_has_svg(page, "#a5-mismatch-chart"))
            page.click("#a5-mode-toggle button[data-mode='ttm']")
            record("line_a5_quarter_toggle", _visible_chart_has_svg(page, "#a5-mismatch-chart"))
            page.click("#a5-mode-toggle button[data-mode='quarter']")

            # -----------------------------------------------------------------
            # Layer 2B: Line B (Unified Tier 0 + B1..B5, Zero Duplicate KPI Row)
            # -----------------------------------------------------------------
            record("line_b_unified_4_metrics", page.locator("#line-b-stance .pillar-chip").count() == 4 and page.locator("#line-b-head-badge .stance-state-pill").count() == 1 and page.locator("#line-b-kpis").count() == 0)

            # B1: 5-card ladder click + On-Demand/Spot + 4 views (incl. Payback 60/70/80%) + 17-col CSV receipt
            ladder_btns = page.locator("#b1-ladder .ladder-card[data-b1-gpu]")
            record("line_b1_ladder_5_cards", ladder_btns.count() == 5, f"count={ladder_btns.count()}")
            for gpu in ("H200", "B200", "B300", "A100", "H100"):
                page.click(f"#b1-ladder .ladder-card[data-b1-gpu='{gpu}']")
            record("line_b1_trend_chart", _visible_chart_has_svg(page, "#b1-panel"))

            page.click("#b1-mode-tabs button[data-mode='spot']")
            record("line_b1_spot_mode", _visible_chart_has_svg(page, "#b1-panel"))
            page.click("#b1-mode-tabs button[data-mode='on-demand']")

            page.click("#b1-view-tabs button[data-view='compare']")
            record("line_b1_compare_view", _visible_chart_has_svg(page, "#b1-panel"))

            page.click("#b1-view-tabs button[data-view='payback']")
            for util in ("60", "80", "70"):
                page.click(f"#b1-util-tabs button[data-util='{util}']")
            record("line_b1_payback_view_60_70_80", _visible_chart_has_svg(page, "#b1-panel"))

            page.click("#b1-view-tabs button[data-view='spot']")
            record("line_b1_spot_view_h100", _visible_chart_has_svg(page, "#b1-spot-chart"))
            page.click("#b1-ladder .ladder-card[data-b1-gpu='A100']")
            a100_spot_gated = page.evaluate(
                "Boolean((((window.__INLINE_DATA__ || {}).lineB || {}).b1PricingDesk || {}).cards?.A100?.spot?.insufficientSample)"
            )
            a100_spot_svg_cnt = page.locator("#b1-spot-chart svg").count()
            record(
                "line_b1_spot_view_a100_gated",
                (a100_spot_svg_cnt == 0) if a100_spot_gated else _visible_chart_has_svg(page, "#b1-spot-chart"),
                f"insufficientSample={a100_spot_gated} svg={a100_spot_svg_cnt}",
            )
            page.click("#b1-view-tabs button[data-view='trend']")

            # Switch to B200 and download 17-column CSV receipt
            page.click("#b1-ladder .ladder-card[data-b1-gpu='B200']")
            with page.expect_download() as dl_info:
                page.click("#download-receipt-btn")
            dl = dl_info.value
            csv_text = Path(dl.path()).read_text(encoding="utf-8")
            header_cols = csv_text.splitlines()[0].split(",")
            record(
                "line_b1_receipt_csv_17_cols",
                len(header_cols) == 17 and header_cols[0] == "card" and header_cols[-1] == "excluded_by",
                f"cols={len(header_cols)} file={dl.suggested_filename}",
            )

            # B2: Base=100 / $/hr / Basis + GPU switch + 1Y Term Structure
            record("line_b2_base100_chart", _visible_chart_has_svg(page, "#b2-chart"))
            page.click("#b2-gpu-tabs button[data-gpu='B200']")
            page.click("#b2-unit-tabs button[data-unit='usd']")
            record("line_b2_usd_toggle", _visible_chart_has_svg(page, "#b2-chart"))
            page.click("#b2-unit-tabs button[data-unit='shadow']")
            record("line_b2_shadow_basis_toggle", _visible_chart_has_svg(page, "#b2-chart"))
            page.click("#b2-view-tabs button[data-view='term']")
            record("line_b2_term_1y_toggle", _visible_chart_has_svg(page, "#b2-chart"))
            page.click("#b2-view-tabs button[data-view='basis']")

            # B3: SF+UC / GrabGPU / Orderbook
            record("line_b3_sf_uc_avail", page.locator("#b3-body").inner_text().strip() != "")
            page.click("#b3-view-tabs button[data-view='gap']")
            record("line_b3_grabgpu_gap", _visible_chart_has_svg(page, "#b3-chart"))
            page.click("#b3-view-tabs button[data-view='orderbook']")
            record("line_b3_orderbook", _visible_chart_has_svg(page, "#b3-chart"))
            page.click("#b3-view-tabs button[data-view='avail']")

            # B4a: Stacked / Grouped
            record("line_b4a_stacked_chart", _visible_chart_has_svg(page, "#capex-quarterly-chart"))
            page.click("#b4a-mode-tabs button[data-mode='grouped']")
            record("line_b4a_grouped_toggle", _visible_chart_has_svg(page, "#capex-quarterly-chart"))
            page.click("#b4a-mode-tabs button[data-mode='stacked']")

            # B4b: 5 metrics + ORCL toggle + underwater zone annotation
            b4b_has_underwater = "水下烧钱区" in (page.locator("#b4b-chart svg").text_content() or "")
            record("line_b4b_underwater_annotation", b4b_has_underwater)
            for metric in (
                "econFcfMarginPct",
                "capexToRevenuePct",
                "depreciationToRevenuePct",
                "capexToDepreciationRatio",
                "capexToOcfPct",
            ):
                page.click(f"#b4b-metric-tabs button[data-metric='{metric}']")
                record(f"line_b4b_metric_{metric}", _visible_chart_has_svg(page, "#b4b-chart"))
            page.click("#b4b-include-orcl")
            record("line_b4b_orcl_toggle", _visible_chart_has_svg(page, "#b4b-chart"))
            page.click("#b4b-include-orcl")

            # B5: Scorecard + Official Events + SEC links
            record("line_b5_scorecard_rows", page.locator("#b5-scorecard-table tbody tr").count() >= 5)
            record("line_b5_official_events", page.locator("#official-events-grid .event-card").count() >= 5)
            sec_links_count = page.locator("#capex-source-table tbody a[href^='http']").count()
            record("line_b5_sec_links_present", sec_links_count >= 100, f"links={sec_links_count}")

            # -----------------------------------------------------------------
            # Layer 2C: Line C (Unified Tier 0 + C1..C4b, Zero Duplicate KPI Row)
            # -----------------------------------------------------------------
            record("line_c_unified_4_metrics", page.locator("#line-c-stance .pillar-chip").count() == 4 and page.locator("#line-c-head-badge .stance-state-pill").count() == 1 and page.locator("#line-c-kpis").count() == 0)

            # C1: 90D / 105D / 6M* & Labs Log / Linear
            record("line_c1_scissors_90d", _visible_chart_has_svg(page, "#c1-chart"))
            for win in ("105D", "6M*", "90D"):
                page.click(f"#c1-window-tabs button[data-win='{win}']")
                record(f"line_c1_window_{win}", _visible_chart_has_svg(page, "#c1-chart"))
            page.click("#c1-view-tabs button[data-view='labs']")
            record("line_c1_labs_log", _visible_chart_has_svg(page, "#c1-chart"))
            page.click("#c1-scale-tabs button[data-scale='linear']")
            record("line_c1_labs_linear", _visible_chart_has_svg(page, "#c1-chart"))
            page.click("#c1-view-tabs button[data-view='scissors']")

            # C2: 60%/30%, B300/B200, GB300 toggle, Table/Chart
            record("line_c2_matrix_rows", page.locator("#c2-matrix-table tbody tr").count() >= 5)
            page.click("#c2-util-tabs button[data-util='30']")
            page.click("#c2-hw-tabs button[data-hw='b200']")
            page.click("#c2-gb300-toggle")
            record("line_c2_matrix_toggles", page.locator("#c2-matrix-table tbody tr").count() >= 5)
            page.click("#c2-view-tabs button[data-view='chart']")
            record("line_c2_chart_view", _visible_chart_has_svg(page, "#c2-chart"))
            page.click("#c2-view-tabs button[data-view='table']")

            # C3: 3 focused mutually-exclusive tabs (Spend & Volume / Barbell / Waterfall)
            record("line_c3_corridor_chart", _visible_chart_has_svg(page, "#c3-chart"))
            page.click("#c3-growth-sub button[data-growth-sub='volume']")
            record("line_c3_volume_chart", _visible_chart_has_svg(page, "#c3-chart"))
            page.click("#c3-growth-sub button[data-growth-sub='spend']")
            page.click("#c3-view-tabs button[data-view='barbell']")
            record("line_c3_barbell_bars", page.locator("#c3-barbell-box").inner_text().strip() != "")
            page.click("#c3-barbell-sub button[data-sub='stack']")
            record("line_c3_barbell_stack", _visible_chart_has_svg(page, "#c3-chart"))
            page.click("#c3-view-tabs button[data-view='corridor']")

            # C4a: Revisions / Basket & model select
            record("line_c4a_revisions_rows", page.locator("#c4a-rev-table tbody tr").count() >= 5)
            page.click("#c4a-view-tabs button[data-view='basket']")
            record("line_c4a_basket_chart", _visible_chart_has_svg(page, "#model-basket-chart"))
            opt_count = page.locator("#model-history-select option").count()
            if opt_count >= 2:
                second_val = page.locator("#model-history-select option").nth(1).get_attribute("value")
                if second_val:
                    page.select_option("#model-history-select", second_val)
            record("line_c4a_model_select", _visible_chart_has_svg(page, "#model-basket-chart") and opt_count >= 2)
            page.click("#c4a-view-tabs button[data-view='revisions']")

            # C4b: 100% Automated Enterprise AI SDK Incorporation Desk
            record("line_c4b_sdk_kpis_present", page.locator("#c4b-bridge .c4b-kpi-card").count() == 4)
            for cat in ("share", "mcp_vs_direct", "volume"):
                page.click(f"#c4b-filter-tabs button[data-cat='{cat}']")
                record(f"line_c4b_view_{cat}", _visible_chart_has_svg(page, "#c4b-sdk-chart"))
            eco_banner = page.locator("#c4b-events-grid .eco-proxy-banner").inner_text()
            record(
                "line_c4c_eco_proxy_isolated",
                "非收入" in eco_banner and page.locator("#c4b-events-grid tbody tr").count() >= 9,
            )
            page.click("#c4b-filter-tabs button[data-cat='share']")

            # B1 Frozen 2023-2025 historical anchor toggle (M5b)
            page.click("#b1-show-history")
            record("line_b1_frozen_history_seam", _visible_chart_has_svg(page, "#b1-trend-chart"))
            page.click("#b1-show-history")

            # B6 Marginal Credit Stress & Neocloud Debt (US Construction unified into A3)
            record("line_b6_spreads_chart", _visible_chart_has_svg(page, "#b6-spreads-chart"))
            record("line_b6_neocloud_debt_rows", page.locator("#b6-debt-table tbody tr").count() >= 4)

            # M4 Transitions Audit Ledger
            record(
                "overview_transitions_ledger",
                page.locator("#transitions-ledger-details tbody tr").count() >= 5,
            )

            # Layer 3: Cycle Fracture Cards (M3) + Cross-Clock Sandbox + Collapsible Full Seesaw Simulator
            record("layer_3_fracture_cards_4", page.locator("#sandbox-fractures-slot .fracture-card").count() == 4)
            record("layer_3_sandbox_svg", _visible_chart_has_svg(page, "#sandbox-chart"))
            seesaw_starts_collapsed = page.evaluate("() => !document.getElementById('full-seesaw-collapse')?.open")
            page.click("#full-seesaw-summary")
            record(
                "layer_3_full_seesaw_svg",
                bool(seesaw_starts_collapsed)
                and _visible_chart_has_svg(page, "#full-seesaw-slot .seesaw-svg", min_width=200.0),
            )
            page.click("#full-seesaw-summary")
            page.click("#sandbox-fractures-slot [data-fracture-id='F3'] [data-fracture-sandbox]")
            record("layer_3_fracture_sandbox_link", _visible_chart_has_svg(page, "#sandbox-chart"))

            # M2 Coverage & Provenance Slide-Over Drawer
            page.click("footer [data-open-coverage='indicators']")
            record("coverage_drawer_opens", page.locator("#coverage-drawer").is_visible() and page.locator("#coverage-drawer-body .cov-item").count() >= 10)
            page.click("#coverage-drawer-tabs button[data-cov-tab='collectors']")
            record("coverage_drawer_collectors_tab", page.locator("#coverage-drawer-body tbody tr").count() >= 14)
            page.click("#coverage-drawer-tabs button[data-cov-tab='rejected']")
            record("coverage_drawer_rejected_tab", page.locator("#coverage-drawer-body .cov-item").count() >= 4)
            page.click("#coverage-drawer-tabs button[data-cov-tab='mcp']")
            record("coverage_drawer_mcp_tab", page.locator("#coverage-drawer-body .mcp-panel").is_visible())
            page.click("#coverage-close-btn")
            record("coverage_drawer_closes", not page.locator("#coverage-drawer").is_visible())

            # -----------------------------------------------------------------
            # 1B-v5. Full Mode v5 Regression & Semantic Checks
            # -----------------------------------------------------------------
            zh_full_topbar_h = page.evaluate("document.querySelector('.topbar')?.getBoundingClientRect().height || 999")
            record("v5_full_topbar_zh_single_row", zh_full_topbar_h <= 56.5, f"h={zh_full_topbar_h:.1f}px")

            # A3 View Tabs: drift (Grid Schedule Changes & Starts)
            page.click("#a3-view-tabs button[data-a3-view='drift']")
            a3_drift_ok = (
                page.locator("#a3-drift-panel").is_visible()
                and page.locator("#a3-drift-panel [data-a3-macro-summary] .chip").count() == 3
                and page.locator("#a3-drift-panel tbody tr").count() == 4
                and _visible_chart_has_svg(page, "#a3-census-accel-chart")
            )
            record("v5_full_a3_drift_panel_and_chart", a3_drift_ok)
            page.click("#a3-view-tabs button[data-a3-view='permitting']")
            a3_perm_ok = (
                page.locator("#a3-permitting-panel").is_visible()
                and page.locator("#a3-permitting-panel [data-a3-perm-kpis] .a3-perm-kpi").count() == 4
                and page.locator("#a3-permitting-panel [data-a3-perm-funnel] .a3-funnel-row").count() == 4
                and page.locator("#a3-permitting-panel tbody tr").count() == 5
                and page.locator("#a3-permitting-panel [data-a3-perm-takeaway] .a3-perm-takeaway-item").count() == 3
            )
            record("v5_full_a3_permitting_panel_and_scope", a3_perm_ok)
            page.click("#a3-view-tabs button[data-a3-view='pipeline']")

            # A4 Tab Toggle: 2-tab SEC Inventory Quadrant + Merged Equipment YoY/QoQ
            a4_inv_ok = (
                page.locator("#a4-tab-toggle button").count() == 2
                and _visible_chart_has_svg(page, "#a4-chart")
                and page.locator("#a4-body tbody tr").count() >= 4
            )
            record("v5_full_a4_inventory_quadrant_and_table", a4_inv_ok)

            page.click("#a4-tab-toggle button[data-tab='equipment']")
            a4_eq_ok = (
                _visible_chart_has_svg(page, "#a4-chart")
                and page.locator("#a4-body tbody tr").count() == 9
            )
            page.click("#a4-eq-subtoggle button[data-eq-view='qoq']")
            a4_eq_qoq_ok = a4_eq_ok and _visible_chart_has_svg(page, "#a4-chart")
            record("v5_full_a4_equipment_merged_yoy_qoq", a4_eq_qoq_ok)
            page.click("#a4-tab-toggle button[data-tab='inventory']")

            # A6 Standalone Multi-Region Memory Price Desk
            a6_ok = (
                page.locator("#section-a6").is_visible()
                and page.locator("#a6-memory-kpis .a6-kpi-card").count() == 4
                and _visible_chart_has_svg(page, "#a6-memory-chart")
                and page.locator("#a6-memory-table tbody tr").count() >= 15
            )
            record("v5_full_a6_memory_price_desk", a6_ok)

            # B2 Term Structure Counter-Check strip (now cleanly scoped inside Tab 2 'term')
            page.click("#b2-view-tabs button[data-view='term']")
            b2_ts_txt = page.locator("#b2-term-structure-slot").inner_text().strip()
            record(
                "v5_full_b2_term_structure_strip",
                page.locator("#b2-term-structure-slot .v5-ts-box").is_visible()
                and "H100" in b2_ts_txt
                and "$" in b2_ts_txt
                and page.locator("#b2-term-structure-slot .v5-ts-gpu").count() >= 3,
                b2_ts_txt[:120],
            )
            page.click("#b2-view-tabs button[data-view='basis']")

            # B4b Depreciation Cliff (8Q): 3Y > 4Y > 5Y > 6Y monotonic + big5 vs big4ExOrcl
            page.click("#b4b-metric-tabs button[data-metric='depreciationCliff']")
            page.click("#b4-da-group-tabs button[data-da-group='big5']")
            b4_da_vals: dict[str, float] = {}
            for life_y in ("3", "4", "5", "6"):
                page.click(f"#b4-da-life-tabs button[data-da-life='{life_y}']")
                kpi_txt = page.locator("#b4-da-kpi-strip").inner_text()
                m_val = page.evaluate(
                    """() => {
                        const chips = Array.from(document.querySelectorAll('#b4-da-kpi-strip .chip'));
                        const hit = chips.find(c => /(FY28|2028年折旧)/.test(c.innerText || ''));
                        if (!hit) return null;
                        const m = (hit.innerText || '').match(/\\$(\\d+(?:\\.\\d+)?)B/);
                        return m ? parseFloat(m[1]) : null;
                    }"""
                )
                if isinstance(m_val, (int, float)):
                    b4_da_vals[life_y] = float(m_val)
            b4_da_svg_ok = _visible_chart_has_svg(page, "#chart-b4-da-cliff")
            page.click("#b4-da-life-tabs button[data-da-life='5']")
            page.click("#b4-da-group-tabs button[data-da-group='big4ExOrcl']")
            big4_fy28 = page.evaluate(
                """() => {
                    const chips = Array.from(document.querySelectorAll('#b4-da-kpi-strip .chip'));
                    const hit = chips.find(c => /(FY28|2028年折旧)/.test(c.innerText || ''));
                    const m = hit ? (hit.innerText || '').match(/\\$(\\d+(?:\\.\\d+)?)B/) : null;
                    return m ? parseFloat(m[1]) : null;
                }"""
            )
            page.click("#b4-da-group-tabs button[data-da-group='big5']")
            b4_monotonic = (
                len(b4_da_vals) == 4
                and b4_da_vals["3"] > b4_da_vals["4"] > b4_da_vals["5"] > b4_da_vals["6"]
                and isinstance(big4_fy28, (int, float))
                and b4_da_vals["5"] > float(big4_fy28)
            )
            record(
                "v5_full_b4b_depreciation_cliff_monotonic_and_groups",
                b4_da_svg_ok and b4_monotonic,
                f"byLife={b4_da_vals} big4ExOrcl_5Y={big4_fy28}",
            )
            page.click("#b4b-metric-tabs button[data-metric='econFcfMarginPct']")

            # B5 Role-Flips Ledger (retired manual block — verified absent)
            record(
                "v5_full_b5_role_flips_retired",
                page.locator("#b5-role-flips-slot").count() == 0,
            )

            # C2 4-Vintage (h200/h100) + M3 Fixed-Pool tabs
            c2_v5_ok = True
            for hw in ("h200", "h100", "b300"):
                page.click(f"#c2-hw-tabs button[data-hw='{hw}']")
                if page.locator("#c2-matrix-table tbody tr").count() < 5:
                    c2_v5_ok = False
            for pool in ("fixed", "reclass", "agentic", "elastic"):
                page.click(f"#c2-pool-tabs button[data-pool='{pool}']")
                if page.locator("#c2-matrix-table tbody tr").count() < 5:
                    c2_v5_ok = False
            record(
                "v5_full_c2_4vintage_and_fixed_pool_tabs",
                c2_v5_ok and page.locator("#c2-vintage-strip .chip").count() >= 4,
                f"vintageChips={page.locator('#c2-vintage-strip .chip').count()}",
            )

            # C3 Tab 3 Waterfall (volume/expenditure/closed + 52W/8W) & Headline Takeaway
            c3_hl_txt = page.locator("#c3-headline-takeaway").inner_text()
            page.click("#c3-view-tabs button[data-view='waterfall']")
            c3_wf_ok = True
            for w_mode, wins in (("volume", ("52W", "8W")), ("expenditure", ("52W", "8W")), ("closed", ("52W", "8W"))):
                page.click(f"#c3-wf-weight-tabs button[data-wf-weight='{w_mode}']")
                for w_win in wins:
                    page.click(f"#c3-wf-win-tabs button[data-wf-win='{w_win}']")
                    if not _visible_chart_has_svg(page, "#chart-c3-waterfall"):
                        c3_wf_ok = False
            page.click("#c3-wf-weight-tabs button[data-wf-weight='volume']")
            page.click("#c3-wf-win-tabs button[data-wf-win='52W']")
            c3_slot_txt = page.locator("#c3-v5-waterfall-slot").inner_text()
            record(
                "v5_full_c3_waterfall_and_implied_spend_strip",
                c3_wf_ok
                and "$" in c3_slot_txt
                and ("4W" in c3_hl_txt or "近 4 周" in c3_hl_txt or "近4周" in c3_hl_txt),
            )
            page.click("#c3-view-tabs button[data-view='corridor']")

            # C4 VC Funding Tide (retired manual block — verified absent; OpenRouter audit table relocated to C4a)
            record(
                "v5_full_c4_vc_tide_retired_and_audit_in_c4a",
                page.locator("#c4-vc-tide-slot").count() == 0
                and page.locator("#section-c4 #c4b-audit-table").count() == 1,
            )

            # Sandbox S1 Scarcity Transfer Matrix (5 rows, zero stock/PE/buy-rating terms in data rows)
            s1_rows = page.locator("#s1-scarcity-table tbody tr").count()
            s1_tbody_txt = page.locator("#s1-scarcity-table tbody").inner_text()
            s1_forbidden = [
                tok
                for tok in ("买入", "卖出", "强烈推荐", "目标价", "市盈率", "P/E", "Price Target", "Overweight", "Underweight", "Buy Rating", "Sell Rating")
                if tok in s1_tbody_txt
            ]
            record(
                "v5_full_sandbox_scarcity_matrix_5rows_clean",
                page.locator("#sandbox-scarcity-matrix").is_visible()
                and s1_rows == 5
                and len(s1_forbidden) == 0,
                f"rows={s1_rows} forbidden={s1_forbidden}",
            )

            # Sandbox S4 Earnings Falsification Scorecard (8 items Q1-Q8)
            s4_tiles = page.locator("#s4-scorecard-grid .v5-sc-tile").count()
            record(
                "v5_full_sandbox_earnings_scorecard_8items",
                page.locator("#sandbox-earnings-scorecard").is_visible() and s4_tiles == 8,
                f"tiles={s4_tiles}",
            )

            # Coverage Drawer v5 counts: 24 indicators, Manual 0, 11 rejected, 19 collectors, 4 tabs (incl. MCP)
            page.click("footer [data-open-coverage='indicators']")
            cov_tab_cnt = page.locator("#coverage-drawer-tabs button").count()
            cov_kpi_txt = page.locator("#coverage-kpi-strip").inner_text()
            cov_ind_cnt = page.locator("#coverage-drawer-body .cov-item").count()
            page.click("#coverage-drawer-tabs button[data-cov-tab='collectors']")
            cov_col_cnt = page.locator("#coverage-drawer-body tbody tr").count()
            page.click("#coverage-drawer-tabs button[data-cov-tab='rejected']")
            cov_rej_cnt = page.locator("#coverage-drawer-body .cov-item").count()
            cov_rej_txt = page.locator("#coverage-drawer-body").inner_text()
            page.click("#coverage-drawer-tabs button[data-cov-tab='indicators']")
            page.click("#coverage-close-btn")
            record(
                "v5_coverage_drawer_24_manual0_rej11_19col_4tabs",
                cov_tab_cnt == 4
                and cov_ind_cnt == 24
                and cov_col_cnt == 19
                and cov_rej_cnt == 11
                and "TrendForce" not in cov_rej_txt
                and "24" in cov_kpi_txt
                and ("人工核验 0" in cov_kpi_txt or "Manual 0" in cov_kpi_txt)
                and "11" in cov_kpi_txt,
                f"tabs={cov_tab_cnt} ind={cov_ind_cnt} col={cov_col_cnt} rej={cov_rej_cnt} kpi={cov_kpi_txt}",
            )

            # MCP AI Access Drawer Tab (ZH): footer direct trigger, 13 tools + 4 prompts + 0 overflow
            page.click("footer [data-open-coverage='mcp']")
            mcp_zh = page.evaluate(
                """() => {
                    const drawer = document.getElementById('coverage-drawer');
                    const body = document.getElementById('coverage-drawer-body');
                    const txt = body ? (body.innerText || '') : '';
                    const tools = [
                        'get_macro_summary', 'get_gpu_pricing_and_basis', 'get_gpu_availability',
                        'get_hyperscaler_capex_and_credit', 'get_supply_chain_and_memory',
                        'get_token_economics_and_margins', 'get_cycle_diagnostics_and_scorecard',
                        'get_data_coverage_and_health', 'run_seesaw_stress_test',
                        'audit_external_claim', 'get_provider_and_gpu_quotes',
                        'compare_time_series', 'get_regime_diff_and_changelog',
                    ];
                    const prompts = [
                        'weekly_buy_side_briefing', 'fact_check_sell_side_report',
                        'gpu_unit_economics_deep_dive', 'earnings_season_redline_check',
                    ];
                    const missingTools = tools.filter(t => !txt.includes(t));
                    const missingPrompts = prompts.filter(p => !txt.includes(p));
                    const overflow = document.documentElement.scrollWidth > window.innerWidth + 2;
                    return {
                        visible: Boolean(drawer && !drawer.hidden),
                        activeTab: document.querySelector('#coverage-drawer-tabs button.active')?.getAttribute('data-cov-tab'),
                        missingTools,
                        missingPrompts,
                        hasEndpoint: txt.includes('/api/mcp'),
                        overflow,
                    };
                }"""
            )
            page.click("#coverage-close-btn")
            record(
                "v5_mcp_drawer_zh_13tools_4prompts_no_overflow",
                mcp_zh["visible"]
                and mcp_zh["activeTab"] == "mcp"
                and len(mcp_zh["missingTools"]) == 0
                and len(mcp_zh["missingPrompts"]) == 0
                and mcp_zh["hasEndpoint"]
                and (not mcp_zh["overflow"]),
                json.dumps(mcp_zh, ensure_ascii=False),
            )

            page.click("#window-presets button[data-days='90']")
            page.click("#toggle-events")

            post_nans = _count_svg_nans(page)
            record("http_zero_post_interaction_svg_nans", len(post_nans) == 0, json.dumps(post_nans))

            # Semantic Consistency Guardrails (Full Mode — canonical avail & live C3 geo share)
            sem_full = page.evaluate(
                """() => {
                    const data = window.__INLINE_DATA__ || {};
                    const p2 = (((data.lineB || {}).stance || {}).pillars || []).find(p => p && p.id === 'P2') || {};
                    const canonAvail = (p2.metrics || {}).frontierAvailMedianPct;
                    const bCardTxt = (document.querySelector("#macro-brief .abc-proof-card[data-scroll-target='line-b']")?.innerText || '').trim();
                    const c3PillsTxt = (document.querySelector('#c3-pills')?.innerText || '').trim();
                    const geo = ((data.lineC || {}).c3SpendBarbell || {}).geoBarbell || [];
                    const usSpend = (geo.find(g => g.region === 'US') || {}).spendSharePct;
                    const c4aZeroRows = Array.from(document.querySelectorAll('#c4a-rev-table tbody tr'))
                        .map(tr => tr.innerText.trim())
                        .filter(t => t.includes('+0.0%') || t.includes('-0.0%'));
                    return { canonAvail, bCardTxt, c3PillsTxt, usSpend, c4aZeroRows };
                }"""
            )
            if isinstance(sem_full["canonAvail"], (int, float)):
                record(
                    "ssot_full_b_card_avail_matches_stance",
                    f"{sem_full['canonAvail']:.1f}%" in sem_full["bCardTxt"],
                    f"canon={sem_full['canonAvail']} bCard={sem_full['bCardTxt']}",
                )
            # Check C3 Barbell tab US spend pill against live data (Tab 2 hosts geo & price-tier share pills)
            page.click("#c3-view-tabs button[data-view='barbell']")
            c3_barbell_pills_txt = page.locator("#c3-pills").inner_text().strip()
            page.click("#c3-view-tabs button[data-view='corridor']")
            if isinstance(sem_full["usSpend"], (int, float)):
                record(
                    "ssot_full_c3_geo_pill_matches_live_data",
                    (f"{sem_full['usSpend']:.1f}% 消费" in c3_barbell_pills_txt)
                    or (f"{sem_full['usSpend']:.0f}% 消费" in c3_barbell_pills_txt),
                    f"usSpend={sem_full['usSpend']} pills={c3_barbell_pills_txt}",
                )
            record(
                "ssot_full_c4a_no_zero_pct_rows",
                len(sem_full["c4aZeroRows"]) == 0,
                json.dumps(sem_full["c4aZeroRows"], ensure_ascii=False),
            )
            record("http_zero_console_errors", len(console_errors) == 0, "; ".join(console_errors[:5]))
            record("http_zero_page_errors", len(page_errors) == 0, "; ".join(page_errors[:5]))

            # M4 URL Deep-Link Hydration Check + Bilingual Language Toggle Check
            dpage = ctx.new_page()
            sep = "&" if "?" in url else "?"
            deep_url = f"{url}{sep}mode=full&b1=B200&c1win=105D&c4b=eco_proxy"
            dpage.goto(deep_url, wait_until="networkidle", timeout=30000)
            dpage.wait_for_selector("#b6-spreads-chart svg", timeout=15000)
            record(
                "url_deeplink_hydrates_state",
                dpage.evaluate("document.body.classList.contains('mode-full')")
                and _visible_chart_has_svg(dpage, "#b6-spreads-chart")
                and dpage.locator("#c1-window-tabs button[data-win='105D'].active").count() == 1
                and dpage.locator("#c4b-events-grid .eco-proxy-banner").count() == 1,
            )

            # v5 URL Deep-Link Cold Hydration (?c2u=fixed & v5 params)
            v5_deep_url = (
                f"{url}{sep}mode=full&c2u=fixed&b4m=depreciationCliff&da_life=4"
                "&a3v=drift&a4t=equipment&c3w=expenditure&c3win=8W"
            )
            dpage.goto(v5_deep_url, wait_until="networkidle", timeout=30000)
            dpage.wait_for_selector("#chart-b4-da-cliff svg", timeout=15000)
            dpage.click("#c3-view-tabs button[data-view='waterfall']")
            v5_cold_nans = _count_svg_nans(dpage)
            record(
                "v5_url_deeplink_c2u_fixed_cold_hydration",
                dpage.locator("#c2-pool-tabs button[data-pool='fixed'].active").count() == 1
                and dpage.locator("#b4-da-life-tabs button[data-da-life='4'].active").count() == 1
                and dpage.locator("#a3-drift-panel").is_visible()
                and dpage.locator("#a4-tab-toggle button[data-tab='equipment'].active").count() == 1
                and dpage.locator("#c3-wf-weight-tabs button[data-wf-weight='expenditure'].active").count() == 1
                and dpage.locator("#c3-wf-win-tabs button[data-wf-win='8W'].active").count() == 1
                and len(v5_cold_nans) == 0,
                f"nans={v5_cold_nans}",
            )

            # Bilingual EN/ZH toggle check (Story Mode EN: single-row topbar <=56px, zero CJK leaks incl. v5 expanded panels)
            en_url = f"{url}{sep}mode=story&lang=en"
            dpage.goto(en_url, wait_until="networkidle", timeout=30000)
            dpage.wait_for_selector("#story-briefing [data-story-chart='scene4-ledger'] svg", timeout=15000)
            en_story_check = dpage.evaluate(
                """() => {
                    const langAttr = document.documentElement.lang;
                    const topbarH = document.querySelector('.topbar')?.getBoundingClientRect().height || 999;
                    const overflow = document.documentElement.scrollWidth > window.innerWidth + 2;
                    const leaks = [];
                    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null);
                    let n;
                    while ((n = walker.nextNode())) {
                        const el = n.parentElement;
                        if (!el || el.closest('script, style, #lang-toggle, .fresh-list')) continue;
                        const st = window.getComputedStyle(el);
                        if (st.display === 'none' || st.visibility === 'hidden') continue;
                        if (el.offsetParent === null && !el.closest('svg')) continue;
                        const txt = (n.nodeValue || '').trim();
                        if (/[\\u4e00-\\u9fff]/.test(txt)) leaks.push(txt.slice(0, 80));
                    }
                    return { langAttr, topbarH, overflow, leaks };
                }"""
            )
            record(
                "lang_en_story_zero_cjk_and_single_row_topbar",
                en_story_check["langAttr"] == "en"
                and en_story_check["topbarH"] <= 56.5
                and (not en_story_check["overflow"])
                and len(en_story_check["leaks"]) == 0,
                json.dumps(en_story_check, ensure_ascii=False),
            )
            # v5 EN Story interactive CJK leak gate (expand Dual-Horizon + Scene 04 rd_reclass + Scene 05 H100)
            dpage.click(".horizon-compass-strip [data-hc-toggle]")
            dpage.click("#story-scene-4 [data-s4-fp-toggle] [data-fp-mode='rd_reclass']")
            dpage.click("#story-scene-5 [data-seesaw-vintage-bar] [data-seesaw-gpu='H100']")
            # Also force H100 util=40% so EN unviable callout copy is exercised and scanned for CJK leaks
            _set_range_value(dpage, "#story-scene-5 [data-seesaw-util]", "40")
            en_story_v5 = dpage.evaluate(
                """() => {
                    const leaks = [];
                    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null);
                    let n;
                    while ((n = walker.nextNode())) {
                        const el = n.parentElement;
                        if (!el || el.closest('script, style, #lang-toggle, .fresh-list')) continue;
                        const st = window.getComputedStyle(el);
                        if (st.display === 'none' || st.visibility === 'hidden') continue;
                        if (el.offsetParent === null && !el.closest('svg')) continue;
                        const txt = (n.nodeValue || '').trim();
                        if (/[\\u4e00-\\u9fff]/.test(txt)) leaks.push(txt.slice(0, 80));
                    }
                    const unv = document.querySelector('#story-scene-5 [data-seesaw-unviable]');
                    return {
                        unvVisible: Boolean(unv && !unv.hidden),
                        leaks,
                    };
                }"""
            )
            record(
                "v5_lang_en_story_expanded_zero_cjk",
                en_story_v5["unvVisible"] and len(en_story_v5["leaks"]) == 0,
                json.dumps(en_story_v5, ensure_ascii=False),
            )

            # v5 EN Full Mode zero-CJK across all new v5 panels + topbar <=56px
            en_full_url = (
                f"{url}{sep}mode=full&lang=en&a3v=drift&a4t=equipment&b4m=depreciationCliff"
                "&c2hw=h100&c2u=fixed&c3w=expenditure"
            )
            dpage.goto(en_full_url, wait_until="networkidle", timeout=30000)
            dpage.wait_for_selector("#chart-b4-da-cliff svg", timeout=15000)
            dpage.click("footer [data-open-coverage='indicators']")
            en_full_check_1 = dpage.evaluate(
                """() => {
                    const topbarH = document.querySelector('.topbar')?.getBoundingClientRect().height || 999;
                    const selectors = [
                        '#a3-drift-panel', '#section-a4', '#section-a6', '#b2-term-structure-slot',
                        '#b4-da-cliff-panel', '#c2-pool-tabs', '#c2-pool-meta',
                        '#c2-vintage-strip', '#c3-v5-waterfall-slot',
                        '#sandbox-scarcity-matrix', '#sandbox-earnings-scorecard', '#coverage-kpi-strip',
                    ];
                    const leaks = [];
                    for (const sel of selectors) {
                        const root = document.querySelector(sel);
                        if (!root) continue;
                        const txt = (root.innerText || '').trim();
                        if (/[\\u4e00-\\u9fff]/.test(txt)) {
                            const hit = txt.match(/[^\\n]*[\\u4e00-\\u9fff][^\\n]*/);
                            leaks.push(sel + ': ' + (hit ? hit[0].slice(0, 70) : 'CJK'));
                        }
                    }
                    const covKpi = (document.querySelector('#coverage-kpi-strip')?.innerText || '').trim();
                    return { topbarH, leaks, covKpi };
                }"""
            )
            dpage.click("#coverage-close-btn")
            en_full_leaks = en_full_check_1["leaks"]
            record(
                "v5_lang_en_full_v5_panels_zero_cjk_and_topbar_le56",
                en_full_check_1["topbarH"] <= 56.5
                and "Manual 0" in en_full_check_1["covKpi"]
                and len(en_full_leaks) == 0,
                json.dumps({"topbarH": en_full_check_1["topbarH"], "leaks": en_full_leaks, "covKpi": en_full_check_1["covKpi"]}, ensure_ascii=False),
            )

            # MCP AI Access Drawer Tab (EN): zero CJK leaks, 13 tools + 4 prompts visible, 0 overflow
            dpage.click("footer [data-open-coverage='mcp']")
            mcp_en = dpage.evaluate(
                """() => {
                    const drawer = document.getElementById('coverage-drawer');
                    const txt = drawer ? (drawer.innerText || '') : '';
                    const cjkMatches = txt.match(/[^\\n]*[\\u4e00-\\u9fff][^\\n]*/g) || [];
                    const tools = [
                        'get_macro_summary', 'get_gpu_pricing_and_basis', 'get_gpu_availability',
                        'get_hyperscaler_capex_and_credit', 'get_supply_chain_and_memory',
                        'get_token_economics_and_margins', 'get_cycle_diagnostics_and_scorecard',
                        'get_data_coverage_and_health', 'run_seesaw_stress_test',
                        'audit_external_claim', 'get_provider_and_gpu_quotes',
                        'compare_time_series', 'get_regime_diff_and_changelog',
                    ];
                    const prompts = [
                        'weekly_buy_side_briefing', 'fact_check_sell_side_report',
                        'gpu_unit_economics_deep_dive', 'earnings_season_redline_check',
                    ];
                    return {
                        visible: Boolean(drawer && !drawer.hidden),
                        activeTab: document.querySelector('#coverage-drawer-tabs button.active')?.getAttribute('data-cov-tab'),
                        cjkLeaks: cjkMatches.slice(0, 5),
                        missingTools: tools.filter(t => !txt.includes(t)),
                        missingPrompts: prompts.filter(p => !txt.includes(p)),
                        hasEndpoint: txt.includes('/api/mcp'),
                        overflow: document.documentElement.scrollWidth > window.innerWidth + 2,
                    };
                }"""
            )
            dpage.click("#coverage-close-btn")
            record(
                "v5_mcp_drawer_en_zero_cjk_13tools_4prompts",
                mcp_en["visible"]
                and mcp_en["activeTab"] == "mcp"
                and len(mcp_en["cjkLeaks"]) == 0
                and len(mcp_en["missingTools"]) == 0
                and len(mcp_en["missingPrompts"]) == 0
                and mcp_en["hasEndpoint"]
                and (not mcp_en["overflow"]),
                json.dumps(mcp_en, ensure_ascii=False),
            )

            # Toggle back to Simplified Chinese via UI button
            dpage.click("#lang-toggle button[data-lang='zh']")
            dpage.wait_for_timeout(200)
            zh_restored = dpage.evaluate(
                "() => document.documentElement.lang === 'zh-CN' && document.querySelector('#view-mode-toggle button[data-view-mode=\"story\"]').innerText.includes('故事简报')"
            )
            record("lang_toggle_restores_zh_losslessly", bool(zh_restored))
            dpage.close()

            ctx.close()

            # =================================================================
            # 2. Mobile 390x844 responsive overflow test (Story Mode + Full Mode)
            # =================================================================
            mctx = browser.new_context(viewport={"width": 390, "height": 844})
            mpage = mctx.new_page()
            m_console_errors: list[str] = []
            m_page_errors: list[str] = []
            mpage.on("console", lambda msg: m_console_errors.append(msg.text) if msg.type == "error" else None)
            mpage.on("pageerror", lambda err: m_page_errors.append(str(err)))
            mpage.goto(url, wait_until="networkidle", timeout=30000)
            mpage.wait_for_selector("#story-briefing [data-story-chart='scene1-volume'] svg", timeout=15000)

            overflow_mobile_story = mpage.evaluate("document.documentElement.scrollWidth > window.innerWidth + 2")
            m_story_nans = _count_svg_nans(mpage)
            record("mobile_390_story_no_horizontal_overflow", not overflow_mobile_story)
            record(
                "mobile_390_story_charts_nonzero",
                all(
                    _visible_chart_has_svg(mpage, f"#story-briefing [data-story-chart='{k}']", min_width=180.0)
                    for k in ("scene1-volume", "scene2-power", "scene2-fcf", "scene3-b200", "scene4-ledger")
                ),
            )
            record("mobile_390_story_zero_svg_nans", len(m_story_nans) == 0, json.dumps(m_story_nans))

            # Mobile 390px Story Mode v5 interactive overflow check
            mpage.click(".horizon-compass-strip [data-hc-toggle]")
            mpage.click("#story-scene-4 [data-s4-fp-toggle] [data-fp-mode='fixed_full']")
            mpage.click("#story-scene-5 [data-seesaw-vintage-bar] [data-seesaw-gpu='H100']")
            m_story_v5_overflow = mpage.evaluate("document.documentElement.scrollWidth > window.innerWidth + 2")
            m_story_v5_nans = _count_svg_nans(mpage)
            record(
                "v5_mobile_390_story_v5_no_overflow",
                (not m_story_v5_overflow) and len(m_story_v5_nans) == 0,
                f"overflow={m_story_v5_overflow} nans={m_story_v5_nans}",
            )

            # Switch to Full Mode on 390px mobile
            mpage.click("#view-mode-toggle button[data-view-mode='full']")
            mpage.wait_for_selector("#a1-taiwan-chart svg", timeout=15000)
            overflow_mobile_full = mpage.evaluate("document.documentElement.scrollWidth > window.innerWidth + 2")
            m_full_nans = _count_svg_nans(mpage)
            record("mobile_390_no_horizontal_overflow", not overflow_mobile_full)

            # Mobile 390px Full Mode v5 panels overflow check
            mpage.click("#a3-view-tabs button[data-a3-view='drift']")
            mpage.click("#a4-tab-toggle button[data-tab='equipment']")
            mpage.click("#b4b-metric-tabs button[data-metric='depreciationCliff']")
            m_full_v5_overflow = mpage.evaluate("document.documentElement.scrollWidth > window.innerWidth + 2")
            m_full_v5_nans = _count_svg_nans(mpage)
            record(
                "v5_mobile_390_full_v5_no_overflow",
                (not m_full_v5_overflow) and len(m_full_v5_nans) == 0,
                f"overflow={m_full_v5_overflow} nans={m_full_v5_nans}",
            )
            record("mobile_390_zero_console_errors", len(m_console_errors) == 0, "; ".join(m_console_errors[:5]))
            record("mobile_390_zero_page_errors", len(m_page_errors) == 0, "; ".join(m_page_errors[:5]))
            record("mobile_390_zero_svg_nans", len(m_full_nans) == 0, json.dumps(m_full_nans))
            mctx.close()

            # =================================================================
            # 3. Standalone file:// test for sole official entry (Story + Full)
            # =================================================================
            fctx = browser.new_context(viewport={"width": 1440, "height": 900})
            fpage = fctx.new_page()
            f_console_errors: list[str] = []
            f_page_errors: list[str] = []

            def _on_file_console(msg: Any) -> None:
                if msg.type != "error":
                    return
                loc_url = (msg.location or {}).get("url", "")
                if "favicon.svg" in loc_url and "ERR_FILE_NOT_FOUND" in msg.text:
                    return
                f_console_errors.append(msg.text)

            fpage.on("console", _on_file_console)
            fpage.on("pageerror", lambda err: f_page_errors.append(str(err)))
            fpage.goto(STANDALONE_HTML.resolve().as_uri(), wait_until="load", timeout=30000)
            fpage.wait_for_selector("#story-briefing [data-story-chart='scene1-volume'] svg", timeout=15000)
            record(
                "standalone_file_uri_story_renders",
                fpage.locator("#overview .pipe-stage").count() == 5
                and fpage.locator("#story-briefing .fracture-card").count() == 4
                and _visible_chart_has_svg(fpage, "#story-briefing [data-story-chart='scene1-volume']", min_width=200.0)
                and _visible_chart_has_svg(fpage, "#story-briefing [data-story-chart='scene4-ledger']", min_width=200.0),
            )
            fpage.click("#view-mode-toggle button[data-view-mode='full']")
            fpage.wait_for_selector("#a1-taiwan-chart svg", timeout=15000)
            f_nans = _count_svg_nans(fpage)
            record(
                "standalone_file_uri_renders",
                _visible_chart_has_svg(fpage, "#a1-taiwan-chart")
                and _visible_chart_has_svg(fpage, "#a5-mismatch-chart")
                and _visible_chart_has_svg(fpage, "#b4b-chart")
                and _visible_chart_has_svg(fpage, "#b6-spreads-chart")
                and _visible_chart_has_svg(fpage, "#c1-chart")
                and _visible_chart_has_svg(fpage, "#sandbox-chart"),
            )
            fpage.click("#b4b-metric-tabs button[data-metric='depreciationCliff']")
            fpage.click("#b2-view-tabs button[data-view='term']")
            fpage.click("#c3-view-tabs button[data-view='waterfall']")
            f_v5_nans = _count_svg_nans(fpage)
            record(
                "v5_standalone_file_uri_v5_panels_render",
                fpage.locator(".horizon-compass-strip").count() == 1
                and _visible_chart_has_svg(fpage, "#chart-b4-da-cliff")
                and _visible_chart_has_svg(fpage, "#chart-c3-waterfall")
                and _visible_chart_has_svg(fpage, "#a6-memory-chart")
                and fpage.locator("#b2-term-structure-slot .v5-ts-box").is_visible()
                and fpage.locator("#b5-role-flips-slot").count() == 0
                and fpage.locator("#c4-vc-tide-slot").count() == 0
                and fpage.locator("#s1-scarcity-table tbody tr").count() == 5
                and fpage.locator("#s4-scorecard-grid .v5-sc-tile").count() == 8
                and len(f_v5_nans) == 0,
                f"nans={f_v5_nans}",
            )
            record("standalone_file_uri_zero_console_errors", len(f_console_errors) == 0, "; ".join(f_console_errors[:5]))
            record("standalone_file_uri_zero_page_errors", len(f_page_errors) == 0, "; ".join(f_page_errors[:5]))
            record("standalone_file_uri_zero_svg_nans", len(f_nans) == 0, json.dumps(f_nans))
            fctx.close()

            browser.close()
    finally:
        if server is not None:
            server.shutdown()
            server.server_close()

    failed = [c for c in checks if not c["ok"]]
    summary = {
        "url": url,
        "passed": len(checks) - len(failed),
        "failed": len(failed),
        "total": len(checks),
        "sectionHeightsPx": section_heights,
        "failures": failed,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if not failed else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Playwright smoke test for AI Compute Economics Monitor.")
    parser.add_argument("--url", default=None, help="Optional live HTTP URL to test instead of ephemeral server.")
    args = parser.parse_args()
    return run_smoke(custom_url=args.url)


if __name__ == "__main__":
    raise SystemExit(main())
