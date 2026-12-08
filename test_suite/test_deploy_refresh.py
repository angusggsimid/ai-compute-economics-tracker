import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from company_config import decision_universe_configs
from scripts import refresh_and_build
from scripts.refresh_capex_history import refresh
from scripts.validate_deploy_refresh import validate


class FailingSecClient:
    def fetch_companyfacts(self, config):
        raise RuntimeError(f"HTTP 403 for {config.ticker}")


def _cached_rows(observed_date: str):
    return [
        {
            "date": observed_date,
            "company": config.company_name,
            "metric": "capex actual",
            "value": 1.0,
            "unit": "USD_B",
            "period": "quarter",
            "source_url": f"https://data.sec.gov/{config.ticker}",
        }
        for config in decision_universe_configs()
    ]


def test_capex_failures_use_current_quarterly_cache_without_claiming_fresh(tmp_path):
    output = tmp_path / "capex.json"
    output.write_text(json.dumps({"rows": _cached_rows("2026-03-31")}), encoding="utf-8")

    payload = refresh(
        output,
        client=FailingSecClient(),
        as_of=date(2026, 7, 13),
    )

    assert payload["refreshStatus"] == "current_for_frequency"
    assert payload["publishable"] is True
    assert len(payload["quality"]) == len(decision_universe_configs())
    assert all(item["current"] for item in payload["cacheCoverage"].values())


def test_capex_failures_block_publish_when_quarterly_cache_is_stale(tmp_path):
    output = tmp_path / "capex.json"
    output.write_text(json.dumps({"rows": _cached_rows("2025-12-31")}), encoding="utf-8")

    payload = refresh(
        output,
        client=FailingSecClient(),
        as_of=date(2026, 7, 13),
    )

    assert payload["refreshStatus"] == "blocked"
    assert payload["publishable"] is False


def test_refresh_runner_preserves_structured_source_status(monkeypatch, tmp_path):
    required_output = tmp_path / "capex.json"
    required_output.write_text("{}", encoding="utf-8")
    result = {
        "refreshStatus": "current_for_frequency",
        "publishable": True,
        "failedSources": 5,
        "cacheCoverage": {"MSFT": {"current": True}},
    }
    monkeypatch.setattr(refresh_and_build, "ROOT", tmp_path)
    monkeypatch.setattr(
        refresh_and_build.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=0,
            stdout=json.dumps(result),
            stderr="",
        ),
    )

    row = refresh_and_build._run("sec_capex", ["python", "refresh.py"], required_output)

    assert row["status"] == "current_for_frequency"
    assert row["publishable"] is True
    assert row["qualityWarnings"] == 5


def _base_sources(**overrides):
    defaults = {
        "openrouter_usage": {"status": "fresh", "publishable": True},
        "openrouter_active_prices": {"status": "fresh", "publishable": True},
        "sec_capex": {
            "status": "current_for_frequency",
            "publishable": True,
            "cacheCoverage": {"MSFT": {"current": True}},
        },
        "sec_supply_chain": {"status": "fresh", "publishable": True},
        "gpu_orderbook": {"status": "fresh", "publishable": True},
        "gpu_availability_multisource": {"status": "fresh", "publishable": True},
        "reference_indices": {"status": "fresh", "publishable": True},
        "neocloud_provider_prices": {"status": "fresh", "publishable": True},
        "neocloud_gap_backfill": {"status": "current_for_frequency", "publishable": True},
        "epoch_supply": {"status": "fresh", "publishable": True},
        "fred_cost_anchors": {"status": "fresh", "publishable": True},
        "throughput_benchmarks": {"status": "fresh", "publishable": True},
        "grabgpu_market": {"status": "fresh", "publishable": True},
        "taiwan_supply_chain": {"status": "fresh", "publishable": True},
    }
    defaults.update(overrides)
    return [{"source": name, **cfg} for name, cfg in defaults.items()]


def test_deploy_validator_accepts_current_quarterly_capex():
    payload = {
        "generatedAt": "2026-07-13T08:00:00Z",
        "status": "ready",
        "publishable": True,
        "sources": _base_sources(),
    }

    assert validate(payload, date(2026, 7, 13)) == []


def test_deploy_validator_accepts_informational_current_for_frequency():
    """非阻塞源的 current_for_frequency 不得被部署门当成未知状态拦下。"""
    payload = {
        "generatedAt": "2026-10-11T05:30:00Z",
        "status": "ready",
        "publishable": True,
        "sources": _base_sources(grabgpu_market={"status": "current_for_frequency", "publishable": True}),
    }

    assert validate(payload, date(2026, 10, 11)) == []


def test_deploy_validator_rejects_false_freshness():
    payload = {
        "generatedAt": "2026-07-13T08:00:00Z",
        "status": "ready",
        "publishable": True,
        "sources": _base_sources(
            sec_capex={
                "status": "current_for_frequency",
                "publishable": True,
                "cacheCoverage": {"MSFT": {"current": False}},
            }
        ),
    }

    assert "sec_capex 缓存覆盖不完整或已过期" in validate(payload, date(2026, 7, 13))


def test_neocloud_stale_last_good_within_grace_passes():
    payload = {
        "generatedAt": "2026-09-27T08:00:00Z",
        "status": "ready",
        "publishable": True,
        "sources": _base_sources(
            neocloud_provider_prices={"status": "stale_last_good", "publishable": True, "staleDays": 3}
        ),
    }

    assert validate(payload, date(2026, 9, 27)) == []


def test_status_file_is_written_before_dashboard_build(monkeypatch, tmp_path):
    """新鲜度徽章由构建时读取状态文件生成——状态文件必须先落盘。

    曾经的缺陷：先构建页面、后写状态文件，导致页面顶部"数据更新于 X"
    永远显示【上一轮】的时间戳（数据是新的、标称时间是旧的），
    与 capex 的 fetchedAt 谎报同属"新鲜度元数据说谎"。
    """
    status_path = tmp_path / "tracker_data" / "deploy_refresh_status.json"
    public_index = tmp_path / "public" / "index.html"
    seen: dict = {}

    monkeypatch.setattr(refresh_and_build, "STATUS_PATH", status_path)
    monkeypatch.setattr(refresh_and_build, "PUBLIC_INDEX", public_index)
    monkeypatch.setattr(refresh_and_build, "ROOT", tmp_path)
    (tmp_path / "html_dashboard").mkdir(parents=True, exist_ok=True)
    (tmp_path / "html_dashboard" / "ai_compute_economics_monitor.html").write_text("<html>ok</html>")

    def fake_run(name, command, required_output):
        required_output.parent.mkdir(parents=True, exist_ok=True)
        required_output.write_text("{}")
        return {
            "source": name, "status": "fresh", "publishable": True,
            "returnCode": 0, "stdout": "{}", "stderr": "", "output": "x",
        }

    def fake_subprocess(command, **kwargs):
        joined = " ".join(command)
        if "build_time_series_dashboard.py" in joined:
            # 构建被调用的瞬间，状态文件必须已经存在
            seen["status_exists_at_build"] = status_path.exists()
            seen["generated_at_at_build"] = (
                json.loads(status_path.read_text(encoding="utf-8"))["generatedAt"] if status_path.exists() else None
            )
        return _Completed()

    monkeypatch.setattr(refresh_and_build, "_run", fake_run)
    monkeypatch.setattr(refresh_and_build.subprocess, "run", fake_subprocess)

    assert refresh_and_build.main() == 0
    assert seen.get("status_exists_at_build") is True, "构建时状态文件尚未落盘，徽章会滞后一轮"
    assert seen.get("generated_at_at_build"), "构建时读到的状态缺少 generatedAt"
    assert status_path.exists()


class _Completed:
    def __init__(self, code=0, out="", err=""):
        self.returncode, self.stdout, self.stderr = code, out, err


def test_sec_ytd_cumulative_row_never_clobbers_standalone_quarter(tmp_path):
    """SEC 10-Q 返回 9 个月累计行时，绝不能把已有的真实单季 CAPEX 行冲掉。"""
    output = tmp_path / "capex.json"
    output.write_text(
        json.dumps(
            {
                "rows": [
                    {
                        "date": "2026-09-30",
                        "company": "Meta",
                        "metric": "capex actual",
                        "value": 33.942,
                        "unit": "USD_B",
                        "period": "FY2026 Q3",
                        "source_url": "https://investor.atmeta.com/q3",
                    }
                ],
                "sources": {},
            }
        ),
        encoding="utf-8",
    )

    class _YtdOnlyClient:
        def fetch_companyfacts(self, config):
            if config.ticker != "META":
                raise RuntimeError("offline")
            return {
                "facts": {
                    "us-gaap": {
                        config.capex_xbrl_tag: {
                            "units": {
                                "USD": [
                                    {
                                        "start": "2026-01-01",
                                        "end": "2026-09-30",
                                        "val": 83_055_000_000,
                                        "accn": "0001-26-0001",
                                        "fy": 2026,
                                        "fp": "Q3",
                                        "form": "10-Q",
                                        "filed": "2026-10-30",
                                    }
                                ]
                            }
                        }
                    }
                }
            }

    payload = refresh(output, client=_YtdOnlyClient(), as_of=date(2026, 11, 20))
    meta_q3 = [r for r in payload["rows"] if r["company"] == "Meta" and r["date"] == "2026-09-30"]
    assert len(meta_q3) == 1
    assert meta_q3[0]["period"] == "FY2026 Q3"
    assert meta_q3[0]["value"] == 33.942
