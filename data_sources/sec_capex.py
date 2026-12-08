from __future__ import annotations

import json
import os
import re
import hashlib
import time
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import requests

from company_config import CompanyConfig, decision_universe_configs
@dataclass
class ProductionProvenance:
    run_id: str
    source_id: str
    source_url: str
    snapshot_path: str
    source_type: str
    collection_method: str
    observed_at: str
    fetched_at: str
    raw_payload_hash: str
    is_production_eligible: bool
    confidence: float
    error_code: Optional[str]


@dataclass
class CapexActualObservation(ProductionProvenance):
    ticker: str
    company: str
    period_start: str
    period_end: str
    fiscal_period: str
    fiscal_year: int
    xbrl_tag: str
    accession_no: str
    capex_value: float
    unit: str
    filed_at: str
    form_type: str


@dataclass
class DataQualityEvent(ProductionProvenance):
    event_id: str
    table_name: str
    severity: str
    message: str
    affected_key: str
    is_blocking: bool





SEC_TAG_NOT_FOUND = "SEC_TAG_NOT_FOUND"
SEC_SOURCE_UNAVAILABLE = "SEC_SOURCE_UNAVAILABLE"
SEC_PERIOD_AMBIGUOUS = "SEC_PERIOD_AMBIGUOUS"

SEC_CAPEX_SNAPSHOT_DIR = Path("tracker_snapshots") / "sec_capex"
# SEC EDGAR fair-access blocks User-Agents containing github.com / users.noreply.
DEFAULT_SEC_USER_AGENT = (
    "AI Compute Economics Research research@aicomputeeconomics.org"
)


class SecCompanyfactsUnavailable(RuntimeError):
    def __init__(self, message: str, status_code: Optional[int], source_url: str):
        super().__init__(message)
        self.status_code = status_code
        self.source_url = source_url


@dataclass(frozen=True)
class SecCapexFact:
    raw: Dict[str, Any]
    raw_unit: str
    raw_value: float
    period_start: str
    period_end: str
    fiscal_year: int
    fiscal_period: str
    accession_no: str
    filed_at: str
    form_type: str


@dataclass
class SecCapexCollectionResult:
    actuals: List[CapexActualObservation]
    quality_events: List[DataQualityEvent]
    trend_availability: Dict[str, Dict[str, Any]]


class SecCompanyfactsClient:
    def __init__(
        self,
        user_agent: Optional[str] = None,
        session: Optional[requests.Session] = None,
        timeout: int = 30,
    ):
        self.user_agent = user_agent or os.environ.get("SEC_USER_AGENT") or DEFAULT_SEC_USER_AGENT
        self._validate_user_agent(self.user_agent)
        self.session = session if session is not None else requests.Session()
        self.timeout = timeout

    @staticmethod
    def _validate_user_agent(user_agent: str) -> None:
        value = (user_agent or "").strip()
        lower = value.lower()
        if not value or "python-requests" in lower:
            raise ValueError("SEC_USER_AGENT_REQUIRED: configure a clear SEC User-Agent.")
        if "@" not in value and "contact" not in lower:
            raise ValueError(
                "SEC_USER_AGENT_REQUIRED: SEC User-Agent must identify the app and contact."
            )

    def fetch_companyfacts(self, config: CompanyConfig) -> Dict[str, Any]:
        url = companyfacts_url(config.cik)
        headers = {
            "User-Agent": self.user_agent,
            "Accept": "application/json",
            "Accept-Encoding": "gzip, deflate",
        }
        response = None
        last_exc: Optional[Exception] = None
        for attempt in range(3):
            if attempt > 0:
                time.sleep(1.5 * attempt)
            try:
                response = self.session.get(url, headers=headers, timeout=self.timeout)
            except requests.RequestException as exc:
                last_exc = exc
                continue
            if response.status_code in (429, 500, 502, 503, 504):
                last_exc = None
                continue
            break

        if response is None:
            raise SecCompanyfactsUnavailable(
                f"SEC request failed for {config.ticker}: {last_exc}",
                status_code=None,
                source_url=url,
            ) from last_exc

        if response.status_code in (403, 429):
            raise SecCompanyfactsUnavailable(
                f"SEC_SOURCE_UNAVAILABLE: HTTP {response.status_code} for {config.ticker}",
                status_code=response.status_code,
                source_url=url,
            )
        if response.status_code >= 400:
            raise SecCompanyfactsUnavailable(
                f"SEC request failed: HTTP {response.status_code} for {config.ticker}",
                status_code=response.status_code,
                source_url=url,
            )
        # Polite pacing well below SEC's 10 req/sec fair-access ceiling.
        time.sleep(0.2)
        try:
            return response.json()
        except ValueError as exc:
            raise SecCompanyfactsUnavailable(
                f"SEC response was not valid JSON for {config.ticker}",
                status_code=response.status_code,
                source_url=url,
            ) from exc


def normalize_cik(cik: str) -> str:
    digits = "".join(ch for ch in str(cik) if ch.isdigit())
    return digits.zfill(10)


def companyfacts_url(cik: str) -> str:
    return f"https://data.sec.gov/api/xbrl/companyfacts/CIK{normalize_cik(cik)}.json"


def hash_raw_payload(payload: Dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def collect_sec_capex_actuals(
    configs: Optional[Iterable[CompanyConfig]] = None,
    client: Optional[Any] = None,
    snapshot_dir: Path = SEC_CAPEX_SNAPSHOT_DIR,
    run_id: Optional[str] = None,
    fetched_at: Optional[str] = None,
) -> SecCapexCollectionResult:
    run_id = run_id or f"sec-capex-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    fetched_at = fetched_at or utc_now_iso()
    configs = list(configs) if configs is not None else decision_universe_configs()
    client = client if client is not None else SecCompanyfactsClient()

    actuals: List[CapexActualObservation] = []
    quality_events: List[DataQualityEvent] = []
    trend_availability: Dict[str, Dict[str, Any]] = {}

    for config in configs:
        source_url = companyfacts_url(config.cik)
        try:
            payload = client.fetch_companyfacts(config)
        except SecCompanyfactsUnavailable as exc:
            error_payload = {
                "ticker": config.ticker,
                "cik": normalize_cik(config.cik),
                "source_url": exc.source_url or source_url,
                "status_code": exc.status_code,
                "error": str(exc),
            }
            raw_hash = hash_raw_payload(error_payload)
            snapshot_path = write_sec_capex_snapshot(
                snapshot_dir=snapshot_dir,
                config=config,
                raw_payload=error_payload,
                raw_payload_hash=raw_hash,
                fetched_at=fetched_at,
                selected_fact=None,
                metadata_extra={"error_code": SEC_SOURCE_UNAVAILABLE},
            )
            quality_events.append(
                build_quality_event(
                    config=config,
                    error_code=SEC_SOURCE_UNAVAILABLE,
                    message=(
                        f"{SEC_SOURCE_UNAVAILABLE}: HTTP {exc.status_code} for "
                        f"{config.ticker}; retry later and do not synthesize CAPEX."
                    ),
                    run_id=run_id,
                    fetched_at=fetched_at,
                    snapshot_path=snapshot_path,
                    raw_payload_hash=raw_hash,
                    source_url=exc.source_url or source_url,
                )
            )
            trend_availability[config.ticker] = trend_summary(0)
            continue

        parsed = parse_companyfacts_capex(
            config=config,
            payload=payload,
            snapshot_dir=snapshot_dir,
            run_id=run_id,
            fetched_at=fetched_at,
        )
        if parsed.actuals:
            actuals.extend(parsed.actuals)
        quality_events.extend(parsed.quality_events)
        trend_availability[config.ticker] = parsed.trend_availability.get(
            config.ticker,
            trend_summary(0),
        )

    return SecCapexCollectionResult(
        actuals=actuals,
        quality_events=quality_events,
        trend_availability=trend_availability,
    )


def parse_companyfacts_capex(
    config: CompanyConfig,
    payload: Dict[str, Any],
    snapshot_dir: Path,
    run_id: str,
    fetched_at: str,
) -> SecCapexCollectionResult:
    raw_hash = hash_raw_payload(payload)
    facts = extract_capex_facts(payload, config.capex_xbrl_tag)

    if not facts:
        snapshot_path = write_sec_capex_snapshot(
            snapshot_dir=snapshot_dir,
            config=config,
            raw_payload=payload,
            raw_payload_hash=raw_hash,
            fetched_at=fetched_at,
            selected_fact=None,
            metadata_extra={
                "error_code": SEC_TAG_NOT_FOUND,
                "candidate_capex_tags": candidate_capex_tags(payload),
            },
        )
        return SecCapexCollectionResult(
            actuals=[],
            quality_events=[
                build_quality_event(
                    config=config,
                    error_code=SEC_TAG_NOT_FOUND,
                    message=(
                        f"{SEC_TAG_NOT_FOUND}: {config.ticker} CIK {config.cik} "
                        f"does not contain tag {config.capex_xbrl_tag}."
                    ),
                    run_id=run_id,
                    fetched_at=fetched_at,
                    snapshot_path=snapshot_path,
                    raw_payload_hash=raw_hash,
                    source_url=companyfacts_url(config.cik),
                )
            ],
            trend_availability={config.ticker: trend_summary(0)},
        )

    selected = select_latest_capex_fact(facts)
    if selected is None:
        snapshot_path = write_sec_capex_snapshot(
            snapshot_dir=snapshot_dir,
            config=config,
            raw_payload=payload,
            raw_payload_hash=raw_hash,
            fetched_at=fetched_at,
            selected_fact=None,
            metadata_extra={"error_code": SEC_PERIOD_AMBIGUOUS},
        )
        return SecCapexCollectionResult(
            actuals=[],
            quality_events=[
                build_quality_event(
                    config=config,
                    error_code=SEC_PERIOD_AMBIGUOUS,
                    message=(
                        f"{SEC_PERIOD_AMBIGUOUS}: {config.ticker} facts lack enough "
                        "period, filing, or value fields for production CAPEX."
                    ),
                    run_id=run_id,
                    fetched_at=fetched_at,
                    snapshot_path=snapshot_path,
                    raw_payload_hash=raw_hash,
                    source_url=companyfacts_url(config.cik),
                )
            ],
            trend_availability={config.ticker: trend_summary(0)},
        )

    quarter_count = count_latest_sequential_quarters(facts)
    snapshot_path = write_sec_capex_snapshot(
        snapshot_dir=snapshot_dir,
        config=config,
        raw_payload=payload,
        raw_payload_hash=raw_hash,
        fetched_at=fetched_at,
        selected_fact=selected,
        metadata_extra={
            "quarter_count_available": quarter_count,
            "raw_unit": selected.raw_unit,
            "raw_value": selected.raw_value,
        },
    )
    actual = build_capex_observation(
        config=config,
        fact=selected,
        run_id=run_id,
        fetched_at=fetched_at,
        snapshot_path=snapshot_path,
        raw_payload_hash=raw_hash,
    )
    return SecCapexCollectionResult(
        actuals=[actual],
        quality_events=[],
        trend_availability={config.ticker: trend_summary(quarter_count)},
    )


def extract_capex_facts(payload: Dict[str, Any], xbrl_tag: str) -> List[SecCapexFact]:
    tag_payload = (
        payload.get("facts", {})
        .get("us-gaap", {})
        .get(xbrl_tag)
    )
    if not tag_payload:
        return []

    facts: List[SecCapexFact] = []
    for raw_unit, rows in tag_payload.get("units", {}).items():
        for row in rows:
            fact = build_fact(row, raw_unit)
            if fact is not None:
                facts.append(fact)
    return facts


def build_fact(row: Dict[str, Any], raw_unit: str) -> Optional[SecCapexFact]:
    required = ("start", "end", "val", "accn", "fy", "fp", "form", "filed")
    if any(row.get(field) in (None, "") for field in required):
        return None
    try:
        raw_value = float(row["val"])
        fiscal_year = int(row["fy"])
    except (TypeError, ValueError):
        return None

    fp = str(row["fp"]).strip().upper()
    fiscal_period = f"FY{fiscal_year}" if fp == "FY" else f"FY{fiscal_year} {fp}"
    # XBRL 把"半年/前三季累计"事实也常标成 fp=Q2/Q3，直接用会误标单季。
    # 按事实真实时长（start→end）修正：超过一个季度就打上"累计（约 N 个月）"。
    try:
        from datetime import date as _date
        span_days = (_date.fromisoformat(str(row["end"])) - _date.fromisoformat(str(row["start"]))).days
        months = round(span_days / 30.44)
        if months > 4:
            fiscal_period = f"{fiscal_period} 累计（约{months}个月）"
    except (TypeError, ValueError):
        pass
    return SecCapexFact(
        raw=dict(row),
        raw_unit=raw_unit,
        raw_value=raw_value,
        period_start=str(row["start"]),
        period_end=str(row["end"]),
        fiscal_year=fiscal_year,
        fiscal_period=fiscal_period,
        accession_no=str(row["accn"]),
        filed_at=str(row["filed"]),
        form_type=str(row["form"]),
    )


def select_latest_capex_fact(facts: List[SecCapexFact]) -> Optional[SecCapexFact]:
    if not facts:
        return None
    return sorted(
        facts,
        key=lambda fact: (
            parse_date(fact.period_end),
            is_quarter_fact(fact),
            parse_date(fact.filed_at),
            parse_date(fact.period_start),
        ),
    )[-1]


def count_latest_sequential_quarters(facts: List[SecCapexFact]) -> int:
    by_end: Dict[date, SecCapexFact] = {}
    for fact in facts:
        if not is_quarter_fact(fact):
            continue
        end = parse_date(fact.period_end)
        existing = by_end.get(end)
        if existing is None or parse_date(fact.filed_at) >= parse_date(existing.filed_at):
            by_end[end] = fact

    quarter_ends = sorted(by_end)
    if not quarter_ends:
        return 0

    count = 1
    latest = quarter_ends[-1]
    for previous in reversed(quarter_ends[:-1]):
        gap = (latest - previous).days
        if 80 <= gap <= 100:
            count += 1
            latest = previous
            continue
        break
    return count


def trend_summary(sequential_quarter_count: int) -> Dict[str, Any]:
    return {
        "sequential_quarter_count": sequential_quarter_count,
        "can_evaluate_trend": sequential_quarter_count >= 4,
        "trend_label": None,
    }


def build_capex_observation(
    config: CompanyConfig,
    fact: SecCapexFact,
    run_id: str,
    fetched_at: str,
    snapshot_path: Path,
    raw_payload_hash: str,
) -> CapexActualObservation:
    return CapexActualObservation(
        ticker=config.ticker,
        company=config.company_name,
        period_start=fact.period_start,
        period_end=fact.period_end,
        fiscal_period=fact.fiscal_period,
        fiscal_year=fact.fiscal_year,
        xbrl_tag=config.capex_xbrl_tag,
        accession_no=fact.accession_no,
        capex_value=round(abs(fact.raw_value) / 1_000_000_000, 6),
        unit="USD_B",
        filed_at=fact.filed_at,
        form_type=fact.form_type,
        run_id=run_id,
        source_id=source_id(config),
        source_url=companyfacts_url(config.cik),
        snapshot_path=str(snapshot_path),
        source_type="official",
        collection_method="sec_companyfacts_api",
        observed_at=f"{fact.filed_at}T00:00:00Z",
        fetched_at=fetched_at,
        raw_payload_hash=raw_payload_hash,
        is_production_eligible=True,
        confidence=1.0,
        error_code=None,
    )


def build_quality_event(
    config: CompanyConfig,
    error_code: str,
    message: str,
    run_id: str,
    fetched_at: str,
    snapshot_path: Path,
    raw_payload_hash: str,
    source_url: str,
) -> DataQualityEvent:
    event_suffix = raw_payload_hash.replace("sha256:", "")[:12]
    return DataQualityEvent(
        event_id=f"{run_id}:{config.ticker}:{error_code}:{event_suffix}",
        table_name="production_capex_actuals",
        severity="error",
        message=message,
        affected_key=f"{config.ticker}:{normalize_cik(config.cik)}:{config.capex_xbrl_tag}",
        is_blocking=True,
        run_id=run_id,
        source_id=source_id(config),
        source_url=source_url,
        snapshot_path=str(snapshot_path),
        source_type="official",
        collection_method="sec_companyfacts_api",
        observed_at=fetched_at,
        fetched_at=fetched_at,
        raw_payload_hash=raw_payload_hash,
        is_production_eligible=False,
        confidence=0.0,
        error_code=error_code,
    )



def write_sec_capex_snapshot(
    snapshot_dir: Path,
    config: CompanyConfig,
    raw_payload: Dict[str, Any],
    raw_payload_hash: str,
    fetched_at: str,
    selected_fact: Optional[SecCapexFact],
    metadata_extra: Optional[Dict[str, Any]] = None,
) -> Path:
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    safe_ts = re.sub(r"[^0-9A-Za-z]+", "-", fetched_at).strip("-")
    hash_suffix = raw_payload_hash.replace("sha256:", "")[:12]
    path = snapshot_dir / f"{config.ticker}_{normalize_cik(config.cik)}_{safe_ts}_{hash_suffix}.json"
    metadata: Dict[str, Any] = {
        "ticker": config.ticker,
        "company": config.company_name,
        "cik": normalize_cik(config.cik),
        "xbrl_tag": config.capex_xbrl_tag,
        "source_url": companyfacts_url(config.cik),
        "fetched_at": fetched_at,
        "raw_payload_hash": raw_payload_hash,
    }
    if selected_fact is not None:
        metadata.update({
            "raw_unit": selected_fact.raw_unit,
            "raw_value": selected_fact.raw_value,
        })
    if metadata_extra:
        metadata.update(metadata_extra)

    snapshot = {
        "metadata": metadata,
        "selected_fact": selected_fact.raw if selected_fact is not None else None,
        "raw_companyfacts": raw_payload,
    }
    path.write_text(
        json.dumps(snapshot, indent=2, sort_keys=True, ensure_ascii=False),
        encoding="utf-8",
    )
    return path


def candidate_capex_tags(payload: Dict[str, Any]) -> List[str]:
    us_gaap = payload.get("facts", {}).get("us-gaap", {})
    return sorted(
        tag
        for tag in us_gaap
        if "PaymentsToAcquire" in tag or "CapitalExpenditure" in tag
    )


def source_id(config: CompanyConfig) -> str:
    return f"sec-companyfacts-CIK{normalize_cik(config.cik)}-{config.capex_xbrl_tag}"


def is_quarter_fact(fact: SecCapexFact) -> bool:
    try:
        duration = (parse_date(fact.period_end) - parse_date(fact.period_start)).days + 1
    except ValueError:
        return False
    return 75 <= duration <= 110 and " Q" in fact.fiscal_period


def parse_date(value: str) -> date:
    return date.fromisoformat(str(value)[:10])


def calendar_quarter_from_period_end(period_end: str) -> str:
    """Derive calendar quarter label (e.g. '26Q3') purely from period_end date."""
    end = parse_date(period_end)
    q = (end.month - 1) // 3 + 1
    return f"{end.year % 100:02d}Q{q}"


def fiscal_period_from_period_end(period_end: str, fiscal_year_end_convention: str) -> str:
    """Deterministically derive 'FYYYYY Q#' from period_end and company FYE convention.

    Avoids SEC XBRL comparative-filing pollution where prior-year quarters are stamped
    with the filing's fiscal year (e.g., Oracle 2025-08-31 stamped FY2026 Q1 alongside
    2026-08-31).
    """
    end = parse_date(period_end)
    m = end.month
    y = end.year
    conv = (fiscal_year_end_convention or "").strip().lower()
    if conv == "fiscal_year_ends_june_30":
        # Q1: Jul-Sep (FY=y+1), Q2: Oct-Dec (FY=y+1), Q3: Jan-Mar (FY=y), Q4: Apr-Jun (FY=y)
        if 7 <= m <= 9:
            return f"FY{y + 1} Q1"
        if 10 <= m <= 12:
            return f"FY{y + 1} Q2"
        if 1 <= m <= 3:
            return f"FY{y} Q3"
        return f"FY{y} Q4"
    if conv == "fiscal_year_ends_may_31":
        # Q1: Jun-Aug (FY=y+1), Q2: Sep-Nov (FY=y+1), Q3: Dec (FY=y+1) or Jan-Feb (FY=y), Q4: Mar-May (FY=y)
        if 6 <= m <= 8:
            return f"FY{y + 1} Q1"
        if 9 <= m <= 11:
            return f"FY{y + 1} Q2"
        if m == 12:
            return f"FY{y + 1} Q3"
        if m in (1, 2):
            return f"FY{y} Q3"
        return f"FY{y} Q4"
    # Default: calendar_year_ends_december_31
    q = (m - 1) // 3 + 1
    return f"FY{y} Q{q}"


def extract_quarterly_usd_facts(
    payload: Dict[str, Any],
    candidate_tags: Iterable[str],
    *,
    min_year: int = 2024,
) -> Dict[str, SecCapexFact]:
    """Return latest-filed standalone quarterly (75-110d) facts keyed by period_end.

    Picks the candidate tag with the most recent quarterly fact so companies
    that migrated XBRL tags (e.g., SalesRevenueNet -> RevenueFromContractWithCustomer)
    always return their current series.
    """
    best_by_end: Dict[str, SecCapexFact] = {}
    best_latest_end = ""
    for tag in candidate_tags:
        facts = [
            fact
            for fact in extract_capex_facts(payload, tag)
            if is_quarter_fact(fact)
            and fact.raw_unit == "USD"
            and parse_date(fact.period_end).year >= min_year
        ]
        if not facts:
            continue
        by_end: Dict[str, SecCapexFact] = {}
        for fact in facts:
            prev = by_end.get(fact.period_end)
            if prev is None or parse_date(fact.filed_at) >= parse_date(prev.filed_at):
                by_end[fact.period_end] = fact
        latest_end = max(by_end)
        if latest_end > best_latest_end:
            best_latest_end = latest_end
            best_by_end = by_end
    return best_by_end


def _standalone_quarterly_values_with_tag(
    payload: Dict[str, Any],
    candidate_tags: Iterable[str],
    *,
    min_year: int = 2024,
    signed: bool = False,
) -> tuple[Dict[str, tuple[float, str, bool, str]], Optional[str]]:
    """Extract standalone quarterly USD values (direct 75-110d OR exact YTD-differenced).

    When ``signed=True`` (cash-flow metrics such as OCF / FCF / finance-lease principal),
    preserves exact signed values and uses signed ``cur - prev`` YTD differencing without
    ``abs()`` or ``> 0`` filtering so negative standalone quarters are never dropped or
    flipped.

    Returns ``({period_end: (value, filed_at, derived_from_ytd, fiscal_period)}, matched_tag)``.
    """
    best_result: Dict[str, tuple[float, str, bool, str]] = {}
    best_latest = ""
    best_tag: Optional[str] = None
    for tag in candidate_tags:
        facts = [
            f
            for f in extract_capex_facts(payload, tag)
            if f.raw_unit == "USD" and parse_date(f.period_end).year >= min_year
        ]
        if not facts:
            continue
        out: Dict[str, tuple[float, str, bool, str]] = {}
        for f in facts:
            if is_quarter_fact(f):
                prev = out.get(f.period_end)
                if prev is None or f.filed_at >= prev[1]:
                    val = f.raw_value if signed else abs(f.raw_value)
                    out[f.period_end] = (val, f.filed_at, False, f.fiscal_period)

        by_start: Dict[str, Dict[str, SecCapexFact]] = {}
        for f in facts:
            span = (parse_date(f.period_end) - parse_date(f.period_start)).days + 1
            if 75 <= span <= 380:
                slot = by_start.setdefault(f.period_start, {})
                prev_f = slot.get(f.period_end)
                if prev_f is None or parse_date(f.filed_at) >= parse_date(prev_f.filed_at):
                    slot[f.period_end] = f

        for _start, ends_map in by_start.items():
            ordered = sorted(ends_map.values(), key=lambda x: x.period_end)
            for prev_f, cur_f in zip(ordered, ordered[1:]):
                if cur_f.period_end in out:
                    continue
                gap = (parse_date(cur_f.period_end) - parse_date(prev_f.period_end)).days
                if 75 <= gap <= 110:
                    if signed:
                        standalone = cur_f.raw_value - prev_f.raw_value
                    else:
                        standalone = abs(cur_f.raw_value) - abs(prev_f.raw_value)
                    if signed or standalone > 0:
                        base_fp = cur_f.fiscal_period.split(" 累计")[0].strip()
                        if base_fp == f"FY{cur_f.fiscal_year}":
                            base_fp = f"FY{cur_f.fiscal_year} Q4"
                        out[cur_f.period_end] = (standalone, cur_f.filed_at, True, base_fp)

        if not out:
            continue
        latest_end = max(out)
        if latest_end > best_latest:
            best_latest = latest_end
            best_result = out
            best_tag = tag
    return best_result, best_tag


def _standalone_quarterly_values(
    payload: Dict[str, Any],
    candidate_tags: Iterable[str],
    *,
    min_year: int = 2024,
    signed: bool = False,
) -> Dict[str, tuple[float, str, bool, str]]:
    """Backward-compatible wrapper returning standalone quarterly USD values."""
    values, _tag = _standalone_quarterly_values_with_tag(
        payload,
        candidate_tags,
        min_year=min_year,
        signed=signed,
    )
    return values


def _latest_instant_usd_fact(
    payload: Dict[str, Any],
    tag: str,
    *,
    min_year: int = 2024,
) -> Optional[Dict[str, Any]]:
    """Return latest balance-sheet instant USD fact for ``tag`` (in USD billions)."""
    rows = (
        payload.get("facts", {})
        .get("us-gaap", {})
        .get(tag, {})
        .get("units", {})
        .get("USD", [])
    )
    best: Optional[Dict[str, Any]] = None
    best_key: tuple[date, date] = (date(1900, 1, 1), date(1900, 1, 1))
    for row in rows:
        if row.get("start") not in (None, ""):
            continue
        end_str = row.get("end")
        filed_str = row.get("filed")
        val = row.get("val")
        if not end_str or not filed_str or val is None:
            continue
        try:
            end_d = parse_date(str(end_str))
            filed_d = parse_date(str(filed_str))
            num = float(val)
        except (TypeError, ValueError):
            continue
        if end_d.year < min_year:
            continue
        key = (end_d, filed_d)
        if key >= best_key:
            best_key = key
            best = {
                "valueUsdB": round(num / 1_000_000_000, 3),
                "periodEnd": str(end_str)[:10],
                "filedAt": str(filed_str)[:10],
                "form": str(row.get("form") or ""),
                "xbrlTag": tag,
            }
    return best


def _latest_annual_flow_usd_fact(
    payload: Dict[str, Any],
    tag: str,
    *,
    min_year: int = 2024,
) -> Optional[Dict[str, Any]]:
    """Return latest full-year (330-380d) flow USD fact for ``tag`` (in USD billions)."""
    facts = [
        f
        for f in extract_capex_facts(payload, tag)
        if f.raw_unit == "USD" and parse_date(f.period_end).year >= min_year
    ]
    best: Optional[SecCapexFact] = None
    best_key: tuple[date, date] = (date(1900, 1, 1), date(1900, 1, 1))
    for f in facts:
        span = (parse_date(f.period_end) - parse_date(f.period_start)).days + 1
        if not (330 <= span <= 380):
            continue
        key = (parse_date(f.period_end), parse_date(f.filed_at))
        if key >= best_key:
            best_key = key
            best = f
    if best is None:
        return None
    return {
        "valueUsdB": round(best.raw_value / 1_000_000_000, 3),
        "periodStart": best.period_start,
        "periodEnd": best.period_end,
        "filedAt": best.filed_at,
        "form": best.form_type,
        "xbrlTag": tag,
    }


def _ttm_contiguous_sum(
    series: Dict[str, tuple[float, str, bool, str]],
) -> Optional[tuple[float, List[str]]]:
    """Sum the latest 4 contiguous standalone quarters (80-105d gaps). Returns USD B."""
    if len(series) < 4:
        return None
    ends = sorted(series)
    last4 = ends[-4:]
    for prev_e, cur_e in zip(last4, last4[1:]):
        gap = (parse_date(cur_e) - parse_date(prev_e)).days
        if not (75 <= gap <= 110):
            return None
    total = sum(series[e][0] for e in last4) / 1_000_000_000
    return round(total, 3), last4


def extract_company_lease_exposure(
    config: CompanyConfig,
    payload: Dict[str, Any],
    *,
    min_year: int = 2024,
) -> Dict[str, Any]:
    """Extract cadence-tagged per-company Lease & Obligation exposure from SEC XBRL.

    IMPORTANT: Disclosure cadence and accounting scope vary materially across the 5
    hyperscalers (e.g., META reports new finance-lease ROU only in 10-K annuals,
    ORCL leaves FY26 Q2 new finance-lease flow untagged, AMZN operating leases are
    dominated by retail fulfillment warehouses). Therefore each record carries explicit
    ``cadence`` and ``scopeNote`` metadata and must NEVER be summed into a fake Big-5
    all-in lease total.
    """
    url = companyfacts_url(config.cik)
    ticker = config.ticker

    new_fin_q = _standalone_quarterly_values(
        payload,
        ("RightOfUseAssetObtainedInExchangeForFinanceLeaseLiability",),
        min_year=min_year,
        signed=True,
    )
    new_op_q = _standalone_quarterly_values(
        payload,
        ("RightOfUseAssetObtainedInExchangeForOperatingLeaseLiability",),
        min_year=min_year,
        signed=True,
    )
    fin_liab = _latest_instant_usd_fact(payload, "FinanceLeaseLiability", min_year=min_year)
    fin_due = _latest_instant_usd_fact(payload, "FinanceLeaseLiabilityPaymentsDue", min_year=min_year)
    op_due = _latest_instant_usd_fact(payload, "LesseeOperatingLeaseLiabilityPaymentsDue", min_year=min_year)
    fin_rou = _latest_instant_usd_fact(payload, "FinanceLeaseRightOfUseAsset", min_year=min_year)
    fin_rou_gross = _latest_instant_usd_fact(
        payload,
        "FinanceLeaseRightOfUseAssetBeforeAccumulatedAmortization",
        min_year=min_year,
    )
    op_rou = _latest_instant_usd_fact(payload, "OperatingLeaseRightOfUseAsset", min_year=min_year)
    purch_obl = _latest_instant_usd_fact(
        payload,
        "UnrecordedUnconditionalPurchaseObligationBalanceSheetAmount",
        min_year=min_year,
    )

    def _val(obj: Optional[Dict[str, Any]]) -> Optional[float]:
        return obj["valueUsdB"] if obj else None

    def _latest_q(series: Dict[str, tuple[float, str, bool, str]]) -> tuple[Optional[float], Optional[str]]:
        if not series:
            return None, None
        end = max(series)
        return round(series[end][0] / 1_000_000_000, 3), end

    fin_ttm = _ttm_contiguous_sum(new_fin_q)
    fin_latest_val, fin_latest_end = _latest_q(new_fin_q)
    op_latest_val, _op_latest_end = _latest_q(new_op_q)

    record: Dict[str, Any] = {
        "ticker": ticker,
        "company": config.company_name,
        "sourceUrl": url,
        "excludedFromBig5Sum": True,
    }

    if ticker == "MSFT":
        as_of = fin_latest_end or (fin_liab["periodEnd"] if fin_liab else None)
        ttm_val = fin_ttm[0] if fin_ttm else None
        due_val = _val(fin_due)
        record.update({
            "cadence": "quarterly",
            "asOfPeriodEnd": as_of,
            "ttmNewFinLeaseRouUsdB": ttm_val,
            "ttmQuarters": fin_ttm[1] if fin_ttm else None,
            "latestQuarterNewFinLeaseRouUsdB": fin_latest_val,
            "latestQuarterNewOpLeaseRouUsdB": op_latest_val,
            "finLeaseLiabilityUsdB": _val(fin_liab),
            "finLeasePaymentsDueUsdB": due_val,
            "opLeaseRouUsdB": _val(op_rou),
            "opLeasePaymentsDueUsdB": _val(op_due),
            "headlineMetric": "TTM 新签融资租赁 ROU",
            "headlineValueUsdB": ttm_val,
            "scopeNote": (
                f"10-Q/10-K 季度口径：TTM 新签融资租赁 ROU ${ttm_val:.2f}B"
                f"（最新单季 ${fin_latest_val:.2f}B），未折现融资租赁应付 ${due_val:.2f}B"
                if (ttm_val is not None and fin_latest_val is not None and due_val is not None)
                else "10-Q/10-K 季度披露融资租赁新签 ROU 及未折现应付。"
            ),
        })
    elif ticker == "AMZN":
        as_of = fin_latest_end or (fin_liab["periodEnd"] if fin_liab else None)
        ttm_val = fin_ttm[0] if fin_ttm else None
        liab_val = _val(fin_liab)
        due_val = _val(fin_due)
        record.update({
            "cadence": "quarterly",
            "asOfPeriodEnd": as_of,
            "ttmNewFinLeaseRouUsdB": ttm_val,
            "ttmQuarters": fin_ttm[1] if fin_ttm else None,
            "latestQuarterNewFinLeaseRouUsdB": fin_latest_val,
            "finLeaseRouGrossUsdB": _val(fin_rou_gross),
            "finLeaseLiabilityUsdB": liab_val,
            "finLeasePaymentsDueUsdB": due_val,
            "retailOpLeaseExcluded": True,
            "headlineMetric": "TTM 新签融资租赁 ROU（剔除零售经营租赁）",
            "headlineValueUsdB": ttm_val,
            "scopeNote": (
                f"10-Q/10-K 季度口径：仅计融资租赁（TTM 新签 ${ttm_val:.2f}B / 负债 ${liab_val:.2f}B / 应付 ${due_val:.2f}B）；"
                "已明确剔除由零售与履约仓主导的经营租赁"
                if (ttm_val is not None and liab_val is not None and due_val is not None)
                else "仅计融资租赁，剔除零售履约仓主导的经营租赁。"
            ),
        })
    elif ticker == "GOOGL":
        as_of = fin_latest_end or (fin_liab["periodEnd"] if fin_liab else None)
        ttm_val = fin_ttm[0] if fin_ttm else None
        op_due_val = _val(op_due)
        record.update({
            "cadence": "quarterly",
            "asOfPeriodEnd": as_of,
            "ttmNewFinLeaseRouUsdB": ttm_val,
            "ttmQuarters": fin_ttm[1] if fin_ttm else None,
            "latestQuarterNewFinLeaseRouUsdB": fin_latest_val,
            "finLeaseRouUsdB": _val(fin_rou),
            "finLeaseLiabilityUsdB": _val(fin_liab),
            "finLeasePaymentsDueUsdB": _val(fin_due),
            "opLeaseRouUsdB": _val(op_rou),
            "opLeasePaymentsDueUsdB": op_due_val,
            "headlineMetric": "TTM 新签融资租赁 ROU",
            "headlineValueUsdB": ttm_val,
            "scopeNote": (
                f"10-Q/10-K 季度口径：TTM 新签融资租赁 ROU ${ttm_val:.2f}B"
                f"（最新单季 ${fin_latest_val:.2f}B），未折现经营租赁应付 ${op_due_val:.2f}B"
                if (ttm_val is not None and fin_latest_val is not None and op_due_val is not None)
                else "10-Q/10-K 季度披露融资与经营租赁敞口。"
            ),
        })
    elif ticker == "META":
        annual_new_fin = _latest_annual_flow_usd_fact(
            payload,
            "RightOfUseAssetObtainedInExchangeForFinanceLeaseLiability",
            min_year=min_year,
        )
        as_of = (
            (purch_obl["periodEnd"] if purch_obl else None)
            or (op_rou["periodEnd"] if op_rou else None)
            or (annual_new_fin["periodEnd"] if annual_new_fin else None)
        )
        fin_g = _val(fin_rou_gross)
        op_r = _val(op_rou)
        tot_rou = round((fin_g or 0.0) + (op_r or 0.0), 3) if (fin_g is not None or op_r is not None) else None
        po_val = _val(purch_obl)
        ann_val = _val(annual_new_fin)
        ann_end = annual_new_fin["periodEnd"] if annual_new_fin else None
        record.update({
            "cadence": "10-K annual",
            "balanceSheetCadence": "quarterly",
            "asOfPeriodEnd": as_of,
            "annualNewFinLeaseRouUsdB": ann_val,
            "annualNewFinLeasePeriodEnd": ann_end,
            "finLeaseRouGrossUsdB": fin_g,
            "opLeaseRouUsdB": op_r,
            "totalLeaseRouUsdB": tot_rou,
            "finLeasePaymentsDueAnnualUsdB": _val(fin_due),
            "opLeasePaymentsDueAnnualUsdB": _val(op_due),
            "purchaseObligationsUsdB": po_val,
            "headlineMetric": "租赁 ROU + 未入账采购承诺（新签仅 10-K 年报）",
            "headlineValueUsdB": po_val,
            "scopeNote": (
                f"新签融资租赁仅 10-K 年报披露（{ann_end[:4] if ann_end else 'FY'} ${ann_val:.2f}B）；"
                f"10-Q 季度资产负债表租赁 ROU 总计 ${tot_rou:.2f}B（融资原值 ${fin_g:.2f}B + 经营 ${op_r:.2f}B），"
                f"未入账无条件采购承诺 ${po_val:.2f}B（不可与友商新签流量直接相加）"
                if (ann_val is not None and tot_rou is not None and fin_g is not None and op_r is not None and po_val is not None)
                else "新签融资租赁仅 10-K 年报披露；季度跟踪资产负债表 ROU 与未入账采购承诺。"
            ),
        })
    elif ticker == "ORCL":
        as_of = (
            (fin_rou["periodEnd"] if fin_rou else None)
            or (fin_due["periodEnd"] if fin_due else None)
            or fin_latest_end
        )
        fr_v = _val(fin_rou)
        or_v = _val(op_rou)
        tot_rou = round((fr_v or 0.0) + (or_v or 0.0), 3) if (fr_v is not None or or_v is not None) else None
        fd_v = _val(fin_due)
        od_v = _val(op_due)
        tot_due = round((fd_v or 0.0) + (od_v or 0.0), 3) if (fd_v is not None or od_v is not None) else None
        po_val = _val(purch_obl)
        record.update({
            "cadence": "quarterly",
            "asOfPeriodEnd": as_of,
            "finLeaseRouUsdB": fr_v,
            "opLeaseRouUsdB": or_v,
            "totalLeaseRouUsdB": tot_rou,
            "finLeaseLiabilityUsdB": _val(fin_liab),
            "finLeasePaymentsDueUsdB": fd_v,
            "opLeasePaymentsDueUsdB": od_v,
            "totalLeasePaymentsDueUsdB": tot_due,
            "purchaseObligationsUsdB": po_val,
            "latestQuarterNewFinLeaseRouUsdB": fin_latest_val,
            "ttmNewFinLeaseFlowComplete": fin_ttm is not None,
            "headlineMetric": "未折现租赁总应付 / 资产负债表 ROU",
            "headlineValueUsdB": tot_due,
            "scopeNote": (
                f"10-Q/10-K 季度口径：资产负债表租赁 ROU ${tot_rou:.2f}B（融资 ${fr_v:.2f}B + 经营 ${or_v:.2f}B），"
                f"未折现租赁总应付 ${tot_due:.2f}B，未入账采购承诺 ${po_val:.2f}B"
                f"（新签融资租赁流量存在单季缺标，不拼凑伪 TTM）"
                if (tot_rou is not None and fr_v is not None and or_v is not None and tot_due is not None and po_val is not None)
                else "10-Q/10-K 季度披露资产负债表租赁 ROU、未折现应付及采购承诺。"
            ),
        })
    else:
        record.update({
            "cadence": "quarterly" if fin_ttm else "10-K annual",
            "asOfPeriodEnd": fin_latest_end,
            "ttmNewFinLeaseRouUsdB": fin_ttm[0] if fin_ttm else None,
            "finLeaseLiabilityUsdB": _val(fin_liab),
            "scopeNote": "SEC XBRL 租赁敞口（不与其他公司直接汇总）。",
        })

    return record


def extract_company_quarterly_financials(
    config: CompanyConfig,
    payload: Dict[str, Any],
    *,
    min_year: int = 2024,
) -> List[Dict[str, Any]]:
    """Extract quarterly CAPEX, Revenue, Depreciation, OCF, Finance-Lease Principal & Econ FCF ($B).

    For companies whose 10-Q/10-K reports YTD cumulative values, standalone quarters
    are derived ONLY when matching same-start-date prior YTD facts exist in the same
    filing history. Cash-flow items (OCF / finance-lease principal) use exact signed
    ``cur - prev`` differencing without ``abs()`` or ``> 0`` filtering.
    """
    url = companyfacts_url(config.cik)
    revs = _standalone_quarterly_values(payload, config.revenue_xbrl_tags, min_year=min_year, signed=False)
    das, da_tag = _standalone_quarterly_values_with_tag(
        payload,
        config.depreciation_xbrl_tags,
        min_year=min_year,
        signed=False,
    )
    capex_q = _standalone_quarterly_values(payload, (config.capex_xbrl_tag,), min_year=min_year, signed=False)
    ocfs = _standalone_quarterly_values(payload, config.ocf_xbrl_tags, min_year=min_year, signed=True)
    flps = _standalone_quarterly_values(payload, config.fin_lease_principal_xbrl_tags, min_year=min_year, signed=True)

    all_ends = sorted(set(revs) | set(das) | set(capex_q) | set(ocfs))
    rows: List[Dict[str, Any]] = []
    for end in all_ends:
        rev_e = revs.get(end)
        da_e = das.get(end)
        cap_e = capex_q.get(end)
        ocf_e = ocfs.get(end)
        flp_e = flps.get(end)
        if not cap_e and not rev_e and not ocf_e:
            continue
        fp = fiscal_period_from_period_end(end, config.fiscal_year_end_convention)
        cal_q = calendar_quarter_from_period_end(end)
        cap_b = round(cap_e[0] / 1_000_000_000, 3) if cap_e else None
        rev_b = round(rev_e[0] / 1_000_000_000, 3) if rev_e else None
        da_b = round(da_e[0] / 1_000_000_000, 3) if da_e else None
        ocf_b = round(ocf_e[0] / 1_000_000_000, 3) if ocf_e else None
        flp_b = round(flp_e[0] / 1_000_000_000, 3) if flp_e else None
        fcf_b = (
            round(ocf_b - cap_b, 3)
            if (ocf_b is not None and cap_b is not None)
            else None
        )
        econ_fcf_b = (
            round(ocf_b - cap_b - (flp_b or 0.0), 3)
            if (ocf_b is not None and cap_b is not None)
            else None
        )
        cap_to_ocf_pct = (
            round(cap_b / ocf_b * 100.0, 2)
            if (cap_b is not None and ocf_b is not None and ocf_b > 0)
            else None
        )
        econ_fcf_margin_pct = (
            round(econ_fcf_b / rev_b * 100.0, 2)
            if (econ_fcf_b is not None and rev_b is not None and rev_b > 0)
            else None
        )
        rows.append({
            "ticker": config.ticker,
            "company": config.company_name,
            "periodEnd": end,
            "fiscalPeriod": fp,
            "calendarQuarter": cal_q,
            "capexUsdB": cap_b,
            "capexDerivedFromYtd": bool(cap_e[2]) if cap_e else False,
            "revenueUsdB": rev_b,
            "depreciationUsdB": da_b,
            "depreciationXbrlTag": da_tag if da_e else None,
            "ocfUsdB": ocf_b,
            "ocfDerivedFromYtd": bool(ocf_e[2]) if ocf_e else False,
            "finLeasePrincipalUsdB": flp_b,
            "fcfUsdB": fcf_b,
            "econFcfUsdB": econ_fcf_b,
            "capexToOcfPct": cap_to_ocf_pct,
            "econFcfMarginPct": econ_fcf_margin_pct,
            "sourceUrl": url,
        })
    return rows
