"""DoED license scraper with incremental sync and signal generation.

This module provides a production-oriented scraper built on Playwright with
stealth mode enabled, resilient retry handling for flaky SSL/government
endpoints, and SQLite-backed incremental synchronization.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import random
import re
import sqlite3
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import monotonic, sleep
from typing import Any

from src.asyncio_compat import ensure_windows_proactor_event_loop
from src.analytics.promoter_profile import (
    PromoterProfile,
    ensure_promoter_profile_schema,
    get_promoter_profile,
    refresh_promoter_metrics,
)

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from playwright.async_api import async_playwright


ensure_windows_proactor_event_loop()

try:
    from playwright_stealth import stealth_async as _legacy_stealth_async

    async def _apply_stealth_async(page: Any) -> None:
        await _legacy_stealth_async(page)

except ImportError:
    from playwright_stealth import Stealth

    async def _apply_stealth_async(page: Any) -> None:
        await Stealth().apply_stealth_async(page)

LOGGER = logging.getLogger(__name__)

DEFAULT_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_6_6) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
]

RESEARCH_USER_AGENT = (
    "Mozilla/5.0 (compatible; HydroPulse-Academic-Research; +https://doed.gov.np/)"
)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _isoformat(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _normalize_text(value: Any) -> str:
    return " ".join(str(value or "").strip().split())


def _normalize_identity_token(value: Any) -> str:
    text = _normalize_text(value).lower()
    text = re.sub(r"[^a-z0-9]+", "", text)
    return text or "unknown"


def _record_capacity_mw(record: LicenseRecord) -> float:
    raw = (
        record.metadata.get("capacity_mw")
        or record.metadata.get("Capacity (MW)")
        or record.metadata.get("column_2")
    )
    text = _normalize_text(raw).replace(",", "")
    if not text:
        return 0.0

    match = re.search(r"[-+]?\d+(?:\.\d+)?", text)
    if not match:
        return 0.0
    try:
        return round(float(match.group(0)), 3)
    except ValueError:
        return 0.0


def _canonical_identity_key(record: LicenseRecord) -> str:
    promoter = (
        record.metadata.get("promoter")
        or record.metadata.get("Promoter")
        or record.metadata.get("column_7")
        or "unknown"
    )
    capacity = _record_capacity_mw(record)
    license_number = record.license_number if str(record.license_number or "").upper() != "UNKNOWN" else "unknown"

    payload = "|".join(
        [
            _normalize_identity_token(record.project_name),
            _normalize_identity_token(promoter),
            _normalize_identity_token(license_number),
            f"{capacity:.3f}",
            _normalize_identity_token(record.issued_date),
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _missing_key_columns(raw_rows: list[dict[str, Any]]) -> list[str]:
    if not raw_rows:
        return ["project", "capacity", "promoter"]

    observed = set()
    for row in raw_rows:
        for key in row.keys():
            observed.add(_normalize_text(key).lower())

    checks = {
        "project": any("project" in key for key in observed),
        "capacity": any("capacity" in key for key in observed),
        "promoter": any("promoter" in key for key in observed),
    }
    return [name for name, ok in checks.items() if not ok]


@dataclass(frozen=True)
class LicenseRecord:
    """Normalized representation of a license row scraped from DoED."""

    project_name: str
    location: str
    license_type: str
    issued_date: str
    authority: str
    license_number: str
    source_url: str
    metadata: dict[str, Any]

    @property
    def canonical_key(self) -> str:
        return _canonical_identity_key(self)

    @property
    def project_id(self) -> str:
        payload = self.canonical_key
        digest = hashlib.sha1(payload.encode("utf-8")).hexdigest()[:10].upper()
        return f"PRJ-{_utc_now().year}-{digest}"

    @property
    def license_key(self) -> str:
        key_payload = "|".join(
            [
                self.project_name.lower(),
                self.location.lower(),
                self.license_type.lower(),
                self.issued_date.lower(),
                self.authority.lower(),
                self.license_number.lower(),
            ]
        )
        return hashlib.sha256(key_payload.encode("utf-8")).hexdigest()


class IncrementalLicenseStore:
    """SQLite storage for incremental detection and deduplicated signaling."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _init_schema(self) -> None:
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS licenses (
                    license_key TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    project_name TEXT NOT NULL,
                    location TEXT NOT NULL,
                    license_type TEXT NOT NULL,
                    issued_date TEXT,
                    authority TEXT,
                    license_number TEXT,
                    canonical_key TEXT,
                    source_url TEXT,
                    metadata_json TEXT,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL
                )
                """
            )
            existing_columns = {
                str(col[1]).lower()
                for col in connection.execute("PRAGMA table_info(licenses)").fetchall()
            }
            if "canonical_key" not in existing_columns:
                connection.execute("ALTER TABLE licenses ADD COLUMN canonical_key TEXT")
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_licenses_canonical_key ON licenses(canonical_key)"
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS emitted_signals (
                    license_key TEXT PRIMARY KEY,
                    signal_id TEXT NOT NULL,
                    emitted_at TEXT NOT NULL,
                    signal_json TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS processed_signals (
                    signal_id TEXT PRIMARY KEY,
                    processed_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS merge_history (
                    event_id TEXT PRIMARY KEY,
                    occurred_at TEXT NOT NULL,
                    action TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    canonical_key TEXT,
                    incoming_license_key TEXT,
                    target_license_key TEXT,
                    details_json TEXT
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS sync_runs (
                    run_id TEXT PRIMARY KEY,
                    started_at TEXT NOT NULL,
                    portal_url TEXT NOT NULL,
                    fetched_rows INTEGER NOT NULL,
                    accepted_rows INTEGER NOT NULL,
                    rejected_rows INTEGER NOT NULL,
                    inserted_rows INTEGER NOT NULL,
                    merged_rows INTEGER NOT NULL,
                    refreshed_rows INTEGER NOT NULL,
                    emitted_signals INTEGER NOT NULL,
                    accepted_capacity_mw REAL NOT NULL,
                    anomaly_level TEXT NOT NULL,
                    anomaly_reasons_json TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS rejected_rows (
                    rejection_id TEXT PRIMARY KEY,
                    occurred_at TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    source_url TEXT,
                    row_json TEXT
                )
                """
            )
            ensure_investment_projects_view(connection)
            ensure_promoter_profile_schema(connection)
            connection.commit()

    def refresh_promoter_profiles(self) -> int:
        """Recompute promoter aggregates from persisted license rows."""

        return refresh_promoter_metrics(self.db_path)

    def get_promoter_profile(self, promoter_name: str) -> PromoterProfile | None:
        """Retrieve promoter profile from materialized metrics view."""

        return get_promoter_profile(self.db_path, promoter_name)

    def upsert_license(self, record: LicenseRecord, seen_at: datetime) -> "UpsertResult":
        seen_at_iso = _isoformat(seen_at)
        with sqlite3.connect(self.db_path) as connection:
            row = connection.execute(
                "SELECT first_seen_at FROM licenses WHERE license_key = ?",
                (record.license_key,),
            ).fetchone()

            if row:
                first_seen = datetime.fromisoformat(str(row[0]).replace("Z", "+00:00"))
                connection.execute(
                    """
                    UPDATE licenses
                    SET project_id = ?, project_name = ?, location = ?, license_type = ?,
                        issued_date = ?, authority = ?, license_number = ?, canonical_key = ?, source_url = ?,
                        metadata_json = ?, last_seen_at = ?
                    WHERE license_key = ?
                    """,
                    (
                        record.project_id,
                        record.project_name,
                        record.location,
                        record.license_type,
                        record.issued_date,
                        record.authority,
                        record.license_number,
                        record.canonical_key,
                        record.source_url,
                        json.dumps(record.metadata, separators=(",", ":")),
                        seen_at_iso,
                        record.license_key,
                    ),
                )
                connection.commit()
                return UpsertResult(first_seen=first_seen, action="refreshed", effective_license_key=record.license_key)

            canonical_match = connection.execute(
                "SELECT license_key, first_seen_at, metadata_json, license_number FROM licenses WHERE canonical_key = ? ORDER BY first_seen_at ASC LIMIT 1",
                (record.canonical_key,),
            ).fetchone()

            if canonical_match:
                target_license_key = str(canonical_match[0])
                first_seen = datetime.fromisoformat(str(canonical_match[1]).replace("Z", "+00:00"))
                existing_metadata = {}
                try:
                    existing_metadata = json.loads(str(canonical_match[2]) or "{}")
                except json.JSONDecodeError:
                    existing_metadata = {}

                merged_metadata = dict(existing_metadata)
                merged_metadata.update(record.metadata)

                existing_license_number = str(canonical_match[3] or "UNKNOWN")
                resolved_license_number = existing_license_number
                if existing_license_number.upper() == "UNKNOWN" and str(record.license_number or "").upper() != "UNKNOWN":
                    resolved_license_number = record.license_number

                connection.execute(
                    """
                    UPDATE licenses
                    SET project_id = ?, project_name = ?, location = ?, license_type = ?,
                        issued_date = ?, authority = ?, license_number = ?, canonical_key = ?, source_url = ?,
                        metadata_json = ?, last_seen_at = ?
                    WHERE license_key = ?
                    """,
                    (
                        record.project_id,
                        record.project_name,
                        record.location,
                        record.license_type,
                        record.issued_date,
                        record.authority,
                        resolved_license_number,
                        record.canonical_key,
                        record.source_url,
                        json.dumps(merged_metadata, separators=(",", ":")),
                        seen_at_iso,
                        target_license_key,
                    ),
                )
                self._record_merge_event(
                    connection,
                    occurred_at=seen_at,
                    action="merged",
                    reason="canonical_key_match",
                    canonical_key=record.canonical_key,
                    incoming_license_key=record.license_key,
                    target_license_key=target_license_key,
                    details={"project_name": record.project_name, "license_number": record.license_number},
                )
                connection.commit()
                return UpsertResult(first_seen=first_seen, action="merged", effective_license_key=target_license_key)

            connection.execute(
                """
                INSERT INTO licenses (
                    license_key, project_id, project_name, location, license_type, canonical_key,
                    issued_date, authority, license_number, source_url, metadata_json,
                    first_seen_at, last_seen_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.license_key,
                    record.project_id,
                    record.project_name,
                    record.location,
                    record.license_type,
                    record.canonical_key,
                    record.issued_date,
                    record.authority,
                    record.license_number,
                    record.source_url,
                    json.dumps(record.metadata, separators=(",", ":")),
                    seen_at_iso,
                    seen_at_iso,
                ),
            )
            self._record_merge_event(
                connection,
                occurred_at=seen_at,
                action="inserted",
                reason="new_canonical_record",
                canonical_key=record.canonical_key,
                incoming_license_key=record.license_key,
                target_license_key=record.license_key,
                details={"project_name": record.project_name, "license_number": record.license_number},
            )
            connection.commit()
            return UpsertResult(first_seen=seen_at, action="inserted", effective_license_key=record.license_key)

    def _record_merge_event(
        self,
        connection: sqlite3.Connection,
        *,
        occurred_at: datetime,
        action: str,
        reason: str,
        canonical_key: str,
        incoming_license_key: str,
        target_license_key: str,
        details: dict[str, Any],
    ) -> None:
        connection.execute(
            """
            INSERT INTO merge_history (
                event_id, occurred_at, action, reason, canonical_key,
                incoming_license_key, target_license_key, details_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"MERGE-{uuid.uuid4().hex[:12].upper()}",
                _isoformat(occurred_at),
                action,
                reason,
                canonical_key,
                incoming_license_key,
                target_license_key,
                json.dumps(details, separators=(",", ":")),
            ),
        )

    def record_rejected_row(self, *, occurred_at: datetime, reason: str, source_url: str, row: dict[str, Any]) -> None:
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                INSERT INTO rejected_rows (rejection_id, occurred_at, reason, source_url, row_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    f"REJ-{uuid.uuid4().hex[:12].upper()}",
                    _isoformat(occurred_at),
                    reason,
                    source_url,
                    json.dumps(row, separators=(",", ":")),
                ),
            )
            connection.commit()

    def get_latest_sync_run(self) -> dict[str, Any] | None:
        with sqlite3.connect(self.db_path) as connection:
            row = connection.execute(
                """
                SELECT started_at, fetched_rows, accepted_rows, rejected_rows, inserted_rows,
                       merged_rows, refreshed_rows, emitted_signals, accepted_capacity_mw,
                       anomaly_level, anomaly_reasons_json
                FROM sync_runs
                ORDER BY started_at DESC
                LIMIT 1
                """
            ).fetchone()
        if not row:
            return None
        return {
            "started_at": row[0],
            "fetched_rows": int(row[1]),
            "accepted_rows": int(row[2]),
            "rejected_rows": int(row[3]),
            "inserted_rows": int(row[4]),
            "merged_rows": int(row[5]),
            "refreshed_rows": int(row[6]),
            "emitted_signals": int(row[7]),
            "accepted_capacity_mw": float(row[8]),
            "anomaly_level": str(row[9]),
            "anomaly_reasons": json.loads(str(row[10]) or "[]"),
        }

    def record_sync_run(self, *, started_at: datetime, portal_url: str, metrics: dict[str, Any]) -> None:
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                INSERT INTO sync_runs (
                    run_id, started_at, portal_url, fetched_rows, accepted_rows, rejected_rows,
                    inserted_rows, merged_rows, refreshed_rows, emitted_signals,
                    accepted_capacity_mw, anomaly_level, anomaly_reasons_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f"SYNC-{uuid.uuid4().hex[:12].upper()}",
                    _isoformat(started_at),
                    portal_url,
                    int(metrics.get("fetched_rows", 0)),
                    int(metrics.get("accepted_rows", 0)),
                    int(metrics.get("rejected_rows", 0)),
                    int(metrics.get("inserted_rows", 0)),
                    int(metrics.get("merged_rows", 0)),
                    int(metrics.get("refreshed_rows", 0)),
                    int(metrics.get("emitted_signals", 0)),
                    float(metrics.get("accepted_capacity_mw", 0.0)),
                    str(metrics.get("anomaly_level", "ok")),
                    json.dumps(metrics.get("anomaly_reasons", []), separators=(",", ":")),
                ),
            )
            connection.commit()

    def has_emitted_signal(self, license_key: str) -> bool:
        with sqlite3.connect(self.db_path) as connection:
            row = connection.execute(
                "SELECT 1 FROM emitted_signals WHERE license_key = ?",
                (license_key,),
            ).fetchone()
            return row is not None

    def mark_signal_emitted(self, license_key: str, signal: dict[str, Any], emitted_at: datetime) -> None:
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO emitted_signals (license_key, signal_id, emitted_at, signal_json)
                VALUES (?, ?, ?, ?)
                """,
                (
                    license_key,
                    signal["signal_id"],
                    _isoformat(emitted_at),
                    json.dumps(signal, separators=(",", ":")),
                ),
            )
            connection.commit()

    def get_pending_signals(self, *, limit: int | None = None) -> list[dict[str, Any]]:
        """Return emitted signals that have not yet been processed by downstream agents."""

        query = """
            SELECT e.signal_json
            FROM emitted_signals e
            LEFT JOIN processed_signals p ON p.signal_id = e.signal_id
            WHERE p.signal_id IS NULL
            ORDER BY e.emitted_at DESC
        """
        params: tuple[Any, ...] = ()
        if limit is not None:
            query += " LIMIT ?"
            params = (limit,)

        with sqlite3.connect(self.db_path) as connection:
            rows = connection.execute(query, params).fetchall()

        signals: list[dict[str, Any]] = []
        for row in rows:
            signal_json = row[0]
            try:
                signals.append(json.loads(signal_json))
            except json.JSONDecodeError:
                LOGGER.warning("Skipping malformed signal JSON in store")
        return signals

    def mark_signal_processed(self, signal_id: str, processed_at: datetime | None = None) -> None:
        """Mark a signal as consumed by the orchestrator/agent swarm."""

        effective_processed_at = processed_at or _utc_now()
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO processed_signals (signal_id, processed_at)
                VALUES (?, ?)
                """,
                (signal_id, _isoformat(effective_processed_at)),
            )
            connection.commit()


@dataclass(frozen=True)
class UpsertResult:
    first_seen: datetime
    action: str
    effective_license_key: str


@dataclass(frozen=True)
class NormalizationOutcome:
    records: list[LicenseRecord]
    rejected_rows: list[tuple[str, dict[str, Any]]]


def ensure_investment_projects_view(connection: sqlite3.Connection) -> None:
    """Create curated project view used by investment analysis and dashboard."""

    connection.execute("DROP VIEW IF EXISTS investment_projects")
    connection.execute(
        """
        CREATE VIEW investment_projects AS
        SELECT
            license_key,
            canonical_key,
            project_id,
            project_name,
            location,
            license_type,
            issued_date,
            authority,
            license_number,
            source_url,
            metadata_json,
            first_seen_at,
            last_seen_at
        FROM licenses
        WHERE lower(coalesce(license_type, '')) = 'construction_license'
        """
    )


class DoEDScraper:
    """Playwright-powered DoED scraper with stealth and resilient retries."""

    def __init__(
        self,
        portal_url: str,
        sqlite_path: str | Path,
        *,
        timeout_ms: int = 45_000,
        max_retries: int = 4,
        headless: bool = True,
    ) -> None:
        self.portal_url = portal_url
        self.timeout_ms = timeout_ms
        self.max_retries = max(1, int(max_retries))
        self.headless = headless
        self.min_navigation_delay_seconds = 2.0
        self._last_navigation_monotonic: float | None = None
        self.store = IncrementalLicenseStore(sqlite_path)

    async def scrape_and_emit_signals(self) -> list[dict[str, Any]]:
        """Scrape DoED portal and emit only incremental license signals.

        A license is considered incremental when it did not exist in local SQLite
        24 hours ago.
        """

        started_at = _utc_now()
        try:
            raw_rows = await self._scrape_rows_with_retries()
            normalized = self._normalize_rows(raw_rows)
            for reason, raw_row in normalized.rejected_rows:
                self.store.record_rejected_row(
                    occurred_at=started_at,
                    reason=reason,
                    source_url=self.portal_url,
                    row=raw_row,
                )

            metrics = {
                "fetched_rows": len(raw_rows),
                "accepted_rows": len(normalized.records),
                "rejected_rows": len(normalized.rejected_rows),
                "inserted_rows": 0,
                "merged_rows": 0,
                "refreshed_rows": 0,
                "emitted_signals": 0,
                "accepted_capacity_mw": round(sum(_record_capacity_mw(r) for r in normalized.records), 3),
                "anomaly_level": "ok",
                "anomaly_reasons": [],
                "missing_key_columns": _missing_key_columns(raw_rows),
            }

            signals = build_incremental_signals(normalized.records, self.store, metrics=metrics)
            metrics["emitted_signals"] = len(signals)
            self._apply_sync_anomaly_checks(metrics)
            self.store.record_sync_run(started_at=started_at, portal_url=self.portal_url, metrics=metrics)
            return signals
        except Exception as exc:
            failure_metrics = {
                "fetched_rows": 0,
                "accepted_rows": 0,
                "rejected_rows": 0,
                "inserted_rows": 0,
                "merged_rows": 0,
                "refreshed_rows": 0,
                "emitted_signals": 0,
                "accepted_capacity_mw": 0.0,
                "anomaly_level": "critical",
                "anomaly_reasons": [f"Sync execution failed: {exc}"],
            }
            try:
                self.store.record_sync_run(started_at=started_at, portal_url=self.portal_url, metrics=failure_metrics)
            except Exception as metrics_exc:
                LOGGER.warning("Failed to persist sync failure metrics: %s", metrics_exc)
            raise

    async def _scrape_rows_with_retries(self) -> list[dict[str, Any]]:
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                return await self._scrape_rows_once()
            except Exception as exc:
                last_error = exc
                retryable = isinstance(exc, (PlaywrightTimeoutError, PlaywrightError)) or _is_retryable_sync_error(exc)
                if (not retryable) or attempt == self.max_retries:
                    raise

                sleep_seconds = min(2**attempt + random.random(), 15)
                LOGGER.warning(
                    "DoED scrape attempt %s/%s failed (%s). Retrying in %.2fs",
                    attempt,
                    self.max_retries,
                    exc,
                    sleep_seconds,
                )
                await asyncio.sleep(sleep_seconds)

        if last_error:
            raise RuntimeError("DoED scraping failed after retries") from last_error
        return []

    async def _scrape_rows_once(self) -> list[dict[str, Any]]:
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(
                headless=self.headless,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                ],
            )
            try:
                context = await browser.new_context(
                    ignore_https_errors=True,
                    user_agent=RESEARCH_USER_AGENT,
                    viewport={"width": 1366, "height": 768},
                    locale="en-US",
                )
                page = await context.new_page()
                await _apply_stealth_async(page)

                await self._goto_with_compliance(
                    page,
                    self.portal_url,
                    wait_until="domcontentloaded",
                    timeout=self.timeout_ms,
                )
                await page.wait_for_timeout(1200)

                rows = await self._extract_table_rows(page)
                if rows:
                    return rows

                LOGGER.info("No table rows found on DoED page; trying card/list fallback extraction")
                return await self._extract_fallback_rows(page)
            finally:
                await browser.close()

    async def _goto_with_compliance(self, page: Any, url: str, **kwargs: Any) -> None:
        """Navigate while enforcing the minimum delay between consecutive requests."""

        if self._last_navigation_monotonic is not None:
            elapsed = monotonic() - self._last_navigation_monotonic
            remaining = self.min_navigation_delay_seconds - elapsed
            if remaining > 0:
                await asyncio.sleep(remaining)

        await page.goto(url, **kwargs)
        self._last_navigation_monotonic = monotonic()

    async def _extract_table_rows(self, page: Any) -> list[dict[str, Any]]:
        return await page.evaluate(
            """
            () => {
              const out = [];
                            const tables = Array.from(document.querySelectorAll('table'));
                            if (!tables.length) return out;

                            const scoreTable = (table) => {
                                const trCount = table.querySelectorAll('tr').length;
                                const sample = (table.innerText || '').toLowerCase();
                                let score = trCount;
                                if (/project|capacity|river|license|permit|mw|date/.test(sample)) score += 200;
                                if (table.querySelectorAll('tbody tr').length >= 5) score += 100;
                                return score;
                            };

                            const table = tables.sort((a, b) => scoreTable(b) - scoreTable(a))[0];

                            const bodyRows = Array.from(table.querySelectorAll('tbody tr'));
                            if (!bodyRows.length) return out;

                            let headers = Array.from(table.querySelectorAll('thead th')).map((th, index) => {
                                const text = (th.textContent || '').trim();
                                return text || `column_${index}`;
                            });

                            const hasMeaningfulHeaders = headers.length > 0 && headers.some(h => !/^column_\\d+$/i.test(h));
                            let dataRows = bodyRows;

                            // Many DoED pages put header labels in the first tbody row instead of thead.
                            if (!hasMeaningfulHeaders) {
                                const firstRowCells = Array.from(bodyRows[0].querySelectorAll('td')).map(td => (td.textContent || '').trim());
                                const firstRowLooksLikeHeader = firstRowCells.some(cell => /project|capacity|river|decision|validity|promoter|district|vdc|license|permit|mw/i.test(cell));
                                if (firstRowCells.length && firstRowLooksLikeHeader) {
                                    headers = firstRowCells.map((cell, index) => cell || `column_${index}`);
                                    dataRows = bodyRows.slice(1);
                                } else if (firstRowCells.length) {
                                    headers = firstRowCells.map((_, index) => `column_${index}`);
                                }
                            }

                            dataRows.forEach((tr) => {
                                const cells = Array.from(tr.querySelectorAll('td')).map(td => (td.textContent || '').trim());
                                if (!cells.length || cells.every(c => !c)) return;

                                // Skip rows that look like repeated column header rows.
                                const first = (cells[0] || '').toLowerCase();
                                const second = (cells[1] || '').toLowerCase();
                                if ((first === 's no' || first === 's.no' || first === 'sn') && second === 'project') return;

                                const row = {};
                                cells.forEach((cell, idx) => {
                                    row[headers[idx] || `column_${idx}`] = cell;
                                });
                                out.push(row);
                            });

              return out;
            }
            """
        )

    async def _extract_fallback_rows(self, page: Any) -> list[dict[str, Any]]:
        return await page.evaluate(
            """
            () => {
              const candidates = [];
              const nodes = document.querySelectorAll('[class*="license"], [id*="license"], article, li');
              nodes.forEach((node) => {
                const text = (node.textContent || '').trim();
                if (!text || text.length < 20) return;
                if (!/license|permit|approval/i.test(text)) return;

                candidates.push({
                  title: (node.querySelector('h1,h2,h3,h4,strong')?.textContent || '').trim(),
                  description: text,
                });
              });
              return candidates;
            }
            """
        )

    def _normalize_rows(self, raw_rows: list[dict[str, Any]]) -> NormalizationOutcome:
        normalized: list[LicenseRecord] = []
        rejected_rows: list[tuple[str, dict[str, Any]]] = []
        for row in raw_rows:
            parsed = _parse_row_to_license_record(row, self.portal_url)
            if parsed and parsed.license_type.lower() == "construction_license":
                normalized.append(parsed)
                continue

            reason = "parse_failed_or_filtered"
            if parsed and parsed.license_type.lower() != "construction_license":
                reason = "filtered_non_construction_license"
            rejected_rows.append((reason, row))

        return NormalizationOutcome(records=normalized, rejected_rows=rejected_rows)

    def _apply_sync_anomaly_checks(self, metrics: dict[str, Any]) -> None:
        reasons: list[str] = []
        level = "ok"

        fetched_rows = int(metrics.get("fetched_rows", 0))
        accepted_rows = int(metrics.get("accepted_rows", 0))
        accepted_capacity = float(metrics.get("accepted_capacity_mw", 0.0))

        if fetched_rows == 0:
            reasons.append("No rows fetched from source page.")
        if accepted_rows == 0:
            reasons.append("No rows accepted after normalization filters.")
        if fetched_rows > 0 and (accepted_rows / fetched_rows) < 0.4:
            reasons.append("Low acceptance ratio below 40%.")
        missing_key_columns = list(metrics.get("missing_key_columns", []))
        if missing_key_columns:
            reasons.append("Missing key columns: " + ", ".join(missing_key_columns))

        previous = self.store.get_latest_sync_run()
        if previous:
            prev_accepted = int(previous.get("accepted_rows", 0))
            if prev_accepted > 0:
                delta_ratio = abs(accepted_rows - prev_accepted) / prev_accepted
                if delta_ratio >= 0.25:
                    reasons.append(f"Accepted rows changed by {delta_ratio * 100:.1f}% from previous run.")

            prev_capacity = float(previous.get("accepted_capacity_mw", 0.0))
            if prev_capacity > 0:
                cap_delta_ratio = abs(accepted_capacity - prev_capacity) / prev_capacity
                if cap_delta_ratio >= 0.15:
                    reasons.append(f"Accepted MW changed by {cap_delta_ratio * 100:.1f}% from previous run.")

        if reasons:
            level = "warning"
            if len(reasons) >= 3 or accepted_rows == 0:
                level = "critical"

        metrics["anomaly_level"] = level
        metrics["anomaly_reasons"] = reasons


def _is_transient_ssl_error(exc: Exception) -> bool:
    text = str(exc).lower()
    ssl_tokens = [
        "ssl",
        "tls",
        "certificate",
        "cert_",
        "err_cert",
        "err_ssl",
        "net::err",
    ]
    return any(token in text for token in ssl_tokens)


def _is_retryable_sync_error(exc: Exception) -> bool:
    text = str(exc).lower()
    retryable_tokens = [
        "timeout",
        "timed out",
        "connection reset",
        "connection aborted",
        "temporarily unavailable",
        "try again",
        "econnreset",
        "enetdown",
        "ehostunreach",
        "database is locked",
    ]
    return _is_transient_ssl_error(exc) or any(token in text for token in retryable_tokens)


def _parse_row_to_license_record(row: dict[str, Any], source_url: str) -> LicenseRecord | None:
    normalized_row = {_normalize_text(k).lower(): _normalize_text(v) for k, v in row.items()}

    if _contains_canceled_status(normalized_row):
        return None

    # Column-based fallback for pages like /pages/clhydromorethan1
    project_col = _pick_value(normalized_row, ["column_1"])
    capacity_col = _pick_value(normalized_row, ["column_2", "capacity (mw)", "capacity(mw)"])
    river_col = _pick_value(normalized_row, ["column_3"])
    decision_date_col = _pick_value(normalized_row, ["column_5", "isuue date", "issue date"])
    validity_col = _pick_value(normalized_row, ["column_6", "validity"])
    promoter_col = _pick_value(normalized_row, ["column_7", "promoter", "name and address of promoter"])
    district_col = _pick_value(normalized_row, ["column_13", "vdc/district"])
    lat_start_col = _pick_value(normalized_row, ["column_9"])
    lat_end_col = _pick_value(normalized_row, ["column_10"])
    lon_start_col = _pick_value(normalized_row, ["column_11"])
    lon_end_col = _pick_value(normalized_row, ["column_12"])

    project_name = _pick_value(normalized_row, ["project", "project name", "title", "name"])
    location = _pick_value(normalized_row, ["location", "district", "country", "site"])
    license_type = _pick_value(normalized_row, ["license type", "permit type", "type"])
    issued_date = _pick_value(normalized_row, ["issued date", "issue date", "date", "approval date"])
    authority = _pick_value(normalized_row, ["authority", "issued by", "department", "agency"])
    license_number = _pick_value(normalized_row, ["license no", "license number", "permit no", "permit number", "id"]) or "UNKNOWN"

    if not project_name:
        project_name = _pick_value(normalized_row, ["description", "details", "summary"])
    if not project_name and project_col:
        project_name = project_col
    project_name = _english_project_name(project_name)
    if not license_type:
        license_type = "unspecified_license"
    if license_type == "unspecified_license" and "clhydromorethan1" in source_url.lower():
        license_type = "construction_license"
    if not location:
        location = "unknown"
    if location == "unknown" and district_col:
        location = district_col
    if location == "unknown" and river_col:
        location = river_col
    if not authority:
        authority = "DoED"
    if not issued_date:
        issued_date = "unknown"
    if issued_date == "unknown" and decision_date_col:
        issued_date = decision_date_col

    if not project_name:
        return None

    metadata = dict(row)
    if capacity_col:
        metadata["capacity_mw"] = capacity_col
    if promoter_col:
        metadata["promoter"] = promoter_col
    if validity_col:
        metadata["valid_until"] = validity_col

    lat_raw = _pick_value(normalized_row, ["latitude", "latitude n", "latitiude n", "lat", "gps latitude"])
    lon_raw = _pick_value(
        normalized_row,
        ["longitude", "longitude e", "longitiude e", "lon", "gps longitude", "column_12", "column_11"],
    )

    if not lat_raw:
        lat_raw = lat_start_col or lat_end_col
    if not lon_raw:
        lon_raw = lon_start_col or lon_end_col

    lat_raw, lon_raw = _select_nepal_coordinate_pair(
        lat_raw,
        lon_raw,
        [lat_start_col, lat_end_col],
        [lon_start_col, lon_end_col, _pick_value(normalized_row, ["vdc/district", "column_12", "column_11"])],
    )

    lat_sanitized = _sanitize_coordinate_text(lat_raw)
    lon_sanitized = _sanitize_coordinate_text(lon_raw)
    lat_decimal = _coordinate_to_decimal(lat_sanitized)
    lon_decimal = _coordinate_to_decimal(lon_sanitized)

    if lat_sanitized:
        metadata["latitude_sanitized"] = lat_sanitized
    if lon_sanitized:
        metadata["longitude_sanitized"] = lon_sanitized
    if lat_decimal is not None:
        metadata["latitude_decimal"] = lat_decimal
    if lon_decimal is not None:
        metadata["longitude_decimal"] = lon_decimal

    return LicenseRecord(
        project_name=project_name,
        location=location,
        license_type=license_type,
        issued_date=issued_date,
        authority=authority,
        license_number=license_number,
        source_url=source_url,
        metadata=metadata,
    )


def _pick_value(row: dict[str, str], key_candidates: list[str]) -> str:
    for candidate in key_candidates:
        if candidate in row and row[candidate]:
            return row[candidate]
    return ""


def _contains_canceled_status(row: dict[str, str]) -> bool:
    status_text = " ".join(
        [
            _pick_value(row, ["status"]),
            _pick_value(row, ["remark", "remarks"]),
            _pick_value(row, ["validity"]),
            _pick_value(row, ["decision"]),
        ]
    ).lower()
    if not status_text:
        status_text = " ".join(v for v in row.values() if isinstance(v, str)).lower()
    return any(token in status_text for token in ["cancel", "cancelled", "canceled", "रद्द"])


def _english_project_name(value: str) -> str:
    text = _normalize_text(value)
    if not text:
        return ""

    if re.search(r"[A-Za-z]", text):
        return text

    # If text is fully Nepali/non-Latin and lacks English tokens, skip it.
    return ""


def _sanitize_coordinate_text(value: str) -> str:
    text = _normalize_text(value)
    if not text:
        return ""

    # DoED often uses lowercase 'o' instead of degree symbol.
    text = re.sub(r"(?<=\d)\s*[oO]\s*(?=\d)", "°", text)
    text = text.replace("º", "°")
    return text


def _coordinate_to_decimal(value: str) -> float | None:
    text = _normalize_text(value)
    if not text:
        return None

    decimal_match = re.search(r"[-+]?\d+(?:\.\d+)?", text)
    if "°" not in text and decimal_match:
        try:
            return float(decimal_match.group(0))
        except ValueError:
            return None

    dms_match = re.search(
        r"(?P<deg>\d+(?:\.\d+)?)\s*[°]\s*(?P<min>\d+(?:\.\d+)?)?\s*['’′]?\s*(?P<sec>\d+(?:\.\d+)?)?\s*[\"”″]?\s*(?P<hem>[NSEW])?",
        text,
        flags=re.IGNORECASE,
    )
    if not dms_match:
        return None

    deg = float(dms_match.group("deg"))
    minute = float(dms_match.group("min") or 0)
    second = float(dms_match.group("sec") or 0)
    hem = (dms_match.group("hem") or "").upper()
    decimal = deg + (minute / 60) + (second / 3600)
    if hem in {"S", "W"}:
        decimal *= -1
    return round(decimal, 7)


def _select_nepal_coordinate_pair(
    lat_raw: str,
    lon_raw: str,
    lat_candidates: list[str],
    lon_candidates: list[str],
) -> tuple[str, str]:
    """Select best lat/lon strings for Nepal when source columns are shifted."""

    def _first_in_range(candidates: list[str], low: float, high: float) -> str:
        for candidate in candidates:
            value = _coordinate_to_decimal(_sanitize_coordinate_text(candidate))
            if value is None:
                continue
            if low <= abs(value) <= high:
                return candidate
        return ""

    selected_lat = lat_raw
    selected_lon = lon_raw

    lat_dec = _coordinate_to_decimal(_sanitize_coordinate_text(selected_lat))
    lon_dec = _coordinate_to_decimal(_sanitize_coordinate_text(selected_lon))

    if lat_dec is None or not (20 <= abs(lat_dec) <= 35):
        replacement = _first_in_range([selected_lat] + lat_candidates, 20, 35)
        if replacement:
            selected_lat = replacement

    if lon_dec is None or not (70 <= abs(lon_dec) <= 100):
        replacement = _first_in_range([selected_lon] + lon_candidates, 70, 100)
        if replacement:
            selected_lon = replacement

    return selected_lat, selected_lon


def build_incremental_signals(
    records: list[LicenseRecord],
    store: IncrementalLicenseStore,
    *,
    now: datetime | None = None,
    lookback_hours: int = 24,
    metrics: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Return only signals for licenses absent in DB 24h ago.

    The incremental condition is:
    first_seen_at >= now - 24h AND signal has never been emitted.
    """

    effective_now = now or _utc_now()
    cutoff = effective_now - timedelta(hours=lookback_hours)
    output_signals: list[dict[str, Any]] = []

    for record in records:
        upsert = store.upsert_license(record, effective_now)
        first_seen = upsert.first_seen
        already_emitted = store.has_emitted_signal(upsert.effective_license_key)

        if metrics is not None:
            action_key = f"{upsert.action}_rows"
            metrics[action_key] = int(metrics.get(action_key, 0)) + 1
            if upsert.action == "inserted":
                metrics["inserted_rows"] = int(metrics.get("inserted_rows", 0)) + 1
            elif upsert.action == "merged":
                metrics["merged_rows"] = int(metrics.get("merged_rows", 0)) + 1
            elif upsert.action == "refreshed":
                metrics["refreshed_rows"] = int(metrics.get("refreshed_rows", 0)) + 1

        if first_seen >= cutoff and not already_emitted:
            signal = _build_license_discovered_signal(record, effective_now)
            output_signals.append(signal)
            store.mark_signal_emitted(upsert.effective_license_key, signal, effective_now)

            # Keep promoter profile view in sync for downstream audit scoring.
            store.refresh_promoter_profiles()

    return output_signals


def _build_license_discovered_signal(record: LicenseRecord, now: datetime) -> dict[str, Any]:
    payload = {
        "project_name": record.project_name,
        "location": record.location,
        "license_type": record.license_type,
        "issued_date": record.issued_date,
        "authority": record.authority,
        "license_number": record.license_number,
        "source_url": record.source_url,
        "raw": record.metadata,
    }
    confidence = _compute_confidence(record)

    return {
        "signal_id": f"SIG-{now.year}-{uuid.uuid4().hex[:8].upper()}",
        "signal_type": "license_discovered",
        "project_id": record.project_id,
        "agent_id": "scout",
        "timestamp": _isoformat(now),
        "confidence": confidence,
        "severity": _compute_severity(record),
        "source": "DoED_Database",
        "payload": payload,
        "tags": _build_tags(record),
        "requires_human_review": False,
        "linked_signals": [],
    }


def _compute_confidence(record: LicenseRecord) -> float:
    fields = [
        bool(record.project_name),
        bool(record.location and record.location != "unknown"),
        bool(record.license_type and record.license_type != "unspecified_license"),
        bool(record.issued_date and record.issued_date != "unknown"),
        bool(record.authority and record.authority != "DoED"),
        bool(record.license_number and record.license_number != "UNKNOWN"),
    ]
    score = 0.6 + (sum(fields) / len(fields)) * 0.4
    return round(min(score, 0.99), 2)


def _compute_severity(record: LicenseRecord) -> str:
    text = f"{record.license_type} {record.project_name}".lower()
    if "suspended" in text or "revoked" in text:
        return "high"
    if "construction" in text or "generation" in text:
        return "medium"
    return "low"


def _build_tags(record: LicenseRecord) -> list[str]:
    location_tag = record.location.replace(" ", "_") if record.location else "unknown_location"
    return [
        "new_license",
        record.license_type.replace(" ", "_").lower(),
        location_tag,
    ]


async def run_incremental_doed_sync(
    portal_url: str,
    sqlite_path: str | Path,
    *,
    timeout_ms: int = 45_000,
    max_retries: int = 4,
    headless: bool = True,
) -> list[dict[str, Any]]:
    """Convenience function to execute one DoED incremental sync cycle."""

    scraper = DoEDScraper(
        portal_url=portal_url,
        sqlite_path=sqlite_path,
        timeout_ms=timeout_ms,
        max_retries=max_retries,
        headless=headless,
    )
    return await scraper.scrape_and_emit_signals()


def run_incremental_doed_sync_sync(
    portal_url: str,
    sqlite_path: str | Path,
    *,
    timeout_ms: int = 45_000,
    max_retries: int = 4,
    headless: bool = True,
) -> list[dict[str, Any]]:
    """Synchronous wrapper for CLI/schedulers that are not async-native."""

    effective_retries = max(1, int(max_retries))
    last_error: Exception | None = None
    for attempt in range(1, effective_retries + 1):
        try:
            return asyncio.run(
                run_incremental_doed_sync(
                    portal_url=portal_url,
                    sqlite_path=sqlite_path,
                    timeout_ms=timeout_ms,
                    max_retries=effective_retries,
                    headless=headless,
                )
            )
        except Exception as exc:
            last_error = exc
            if attempt == effective_retries or not _is_retryable_sync_error(exc):
                raise

            sleep_seconds = min(2**attempt + random.random(), 20)
            LOGGER.warning(
                "DoED sync cycle attempt %s/%s failed (%s). Retrying in %.2fs",
                attempt,
                effective_retries,
                exc,
                sleep_seconds,
            )
            sleep(sleep_seconds)

    if last_error:
        raise RuntimeError("DoED sync failed after all retries") from last_error
    return []


def get_recent_sync_runs(sqlite_path: str | Path, limit: int = 14) -> list[dict[str, Any]]:
    db_path = Path(sqlite_path)
    if not db_path.exists():
        return []

    with sqlite3.connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT started_at, fetched_rows, accepted_rows, rejected_rows, inserted_rows,
                   merged_rows, refreshed_rows, emitted_signals, accepted_capacity_mw,
                   anomaly_level, anomaly_reasons_json
            FROM sync_runs
            ORDER BY started_at DESC
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()

    out: list[dict[str, Any]] = []
    for row in rows:
        out.append(
            {
                "started_at": row[0],
                "fetched_rows": int(row[1]),
                "accepted_rows": int(row[2]),
                "rejected_rows": int(row[3]),
                "inserted_rows": int(row[4]),
                "merged_rows": int(row[5]),
                "refreshed_rows": int(row[6]),
                "emitted_signals": int(row[7]),
                "accepted_capacity_mw": float(row[8]),
                "anomaly_level": str(row[9]),
                "anomaly_reasons": json.loads(str(row[10]) or "[]"),
            }
        )
    return out


def get_recent_merge_history(sqlite_path: str | Path, limit: int = 50) -> list[dict[str, Any]]:
    db_path = Path(sqlite_path)
    if not db_path.exists():
        return []

    with sqlite3.connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT occurred_at, action, reason, canonical_key, incoming_license_key, target_license_key, details_json
            FROM merge_history
            ORDER BY occurred_at DESC
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()

    out: list[dict[str, Any]] = []
    for row in rows:
        out.append(
            {
                "occurred_at": row[0],
                "action": str(row[1]),
                "reason": str(row[2]),
                "canonical_key": str(row[3] or ""),
                "incoming_license_key": str(row[4] or ""),
                "target_license_key": str(row[5] or ""),
                "details": json.loads(str(row[6]) or "{}"),
            }
        )
    return out


def get_recent_rejections(sqlite_path: str | Path, limit: int = 50) -> list[dict[str, Any]]:
    db_path = Path(sqlite_path)
    if not db_path.exists():
        return []

    with sqlite3.connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT occurred_at, reason, source_url, row_json
            FROM rejected_rows
            ORDER BY occurred_at DESC
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()

    out: list[dict[str, Any]] = []
    for row in rows:
        out.append(
            {
                "occurred_at": row[0],
                "reason": str(row[1]),
                "source_url": str(row[2] or ""),
                "row": json.loads(str(row[3]) or "{}"),
            }
        )
    return out


# Compatibility aliases for orchestrator wiring.
SignalStore = IncrementalLicenseStore
IncrementalScraper = DoEDScraper


def scrape_doed_projects() -> list[dict[str, Any]]:
    """Return static sample projects for local demos and agent __main__ hooks."""

    now = _isoformat(_utc_now())
    return [
        {
            "project_id": "PRJ-2026-00123",
            "project_name": "Upper Volta Hydro Dam Phase 2",
            "location": "Burkina Faso",
            "country": "BF",
            "capacity_mw": 120,
            "project_stage": "permitting",
            "license_type": "construction_permit",
            "issued_date": "2026-03-15",
            "authority": "Ministry of Water Resources",
            "status": "active",
            "promoter": "Volta Energy Ltd.",
            "estimated_capex_millions": 350,
            "source": "DoED_Database",
            "discovered_date": now,
        },
        {
            "project_id": "PRJ-2026-00124",
            "project_name": "Senegal River Basin Development",
            "location": "Senegal",
            "country": "SN",
            "capacity_mw": 80,
            "project_stage": "feasibility",
            "license_type": "exploration_permit",
            "issued_date": "2026-02-20",
            "authority": "Ministry of Energy",
            "status": "active",
            "promoter": "West Africa Hydro Corp",
            "estimated_capex_millions": 280,
            "source": "DoED_Database",
            "discovered_date": now,
        },
        {
            "project_id": "PRJ-2026-00125",
            "project_name": "Ethiopia Highland Cascade",
            "location": "Ethiopia",
            "country": "ET",
            "capacity_mw": 250,
            "project_stage": "construction",
            "license_type": "construction_permit",
            "issued_date": "2025-12-10",
            "authority": "Federal Ministry of Water, Irrigation and Electricity",
            "status": "active",
            "promoter": "Nile Power Solutions Inc.",
            "estimated_capex_millions": 650,
            "source": "DoED_Database",
            "discovered_date": now,
        },
    ]


def filter_new_licenses(projects: list[dict[str, Any]], last_sync: str = "") -> list[dict[str, Any]]:
    """Filter projects newer than the last sync timestamp."""

    if not last_sync:
        return projects

    last_sync_dt = datetime.fromisoformat(last_sync)
    return [
        project
        for project in projects
        if datetime.fromisoformat(str(project.get("discovered_date", ""))) > last_sync_dt
    ]


def run_incremental_sync(
    portal_url: str,
    sqlite_path: str,
    *,
    timeout_ms: int = 45_000,
    max_retries: int = 4,
    headless: bool = True,
) -> list[dict[str, Any]]:
    """Compatibility wrapper for old sync call sites."""

    return run_incremental_doed_sync_sync(
        portal_url=portal_url,
        sqlite_path=sqlite_path,
        timeout_ms=timeout_ms,
        max_retries=max_retries,
        headless=headless,
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run DoED incremental license sync")
    parser.add_argument("--portal-url", required=True, help="DoED license portal URL")
    parser.add_argument("--db-path", default="data/hydropulse.sqlite", help="SQLite DB path")
    parser.add_argument("--headful", action="store_true", help="Run Chromium in headed mode")
    parser.add_argument("--timeout-ms", type=int, default=45_000)
    parser.add_argument("--max-retries", type=int, default=4)
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    with closing(sqlite3.connect(args.db_path)):
        pass

    result_signals = run_incremental_doed_sync_sync(
        portal_url=args.portal_url,
        sqlite_path=args.db_path,
        timeout_ms=args.timeout_ms,
        max_retries=args.max_retries,
        headless=not args.headful,
    )
    print(json.dumps(result_signals, indent=2))
