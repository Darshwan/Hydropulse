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
from time import monotonic
from typing import Any

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from playwright.async_api import async_playwright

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
    def project_id(self) -> str:
        payload = f"{self.project_name}|{self.location}|{self.license_number}"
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
                    source_url TEXT,
                    metadata_json TEXT,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL
                )
                """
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
            connection.commit()

    def upsert_license(self, record: LicenseRecord, seen_at: datetime) -> datetime:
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
                        issued_date = ?, authority = ?, license_number = ?, source_url = ?,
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
                        record.source_url,
                        json.dumps(record.metadata, separators=(",", ":")),
                        seen_at_iso,
                        record.license_key,
                    ),
                )
                connection.commit()
                return first_seen

            connection.execute(
                """
                INSERT INTO licenses (
                    license_key, project_id, project_name, location, license_type,
                    issued_date, authority, license_number, source_url, metadata_json,
                    first_seen_at, last_seen_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.license_key,
                    record.project_id,
                    record.project_name,
                    record.location,
                    record.license_type,
                    record.issued_date,
                    record.authority,
                    record.license_number,
                    record.source_url,
                    json.dumps(record.metadata, separators=(",", ":")),
                    seen_at_iso,
                    seen_at_iso,
                ),
            )
            connection.commit()
            return seen_at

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
        self.max_retries = max_retries
        self.headless = headless
        self.min_navigation_delay_seconds = 2.0
        self._last_navigation_monotonic: float | None = None
        self.store = IncrementalLicenseStore(sqlite_path)

    async def scrape_and_emit_signals(self) -> list[dict[str, Any]]:
        """Scrape DoED portal and emit only incremental license signals.

        A license is considered incremental when it did not exist in local SQLite
        24 hours ago.
        """

        raw_rows = await self._scrape_rows_with_retries()
        records = self._normalize_rows(raw_rows)
        signals = build_incremental_signals(records, self.store)
        return signals

    async def _scrape_rows_with_retries(self) -> list[dict[str, Any]]:
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                return await self._scrape_rows_once()
            except (PlaywrightTimeoutError, PlaywrightError) as exc:
                last_error = exc
                if not _is_transient_ssl_error(exc) and attempt == self.max_retries:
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

    def _normalize_rows(self, raw_rows: list[dict[str, Any]]) -> list[LicenseRecord]:
        normalized: list[LicenseRecord] = []
        for row in raw_rows:
            parsed = _parse_row_to_license_record(row, self.portal_url)
            if parsed:
                normalized.append(parsed)
        return normalized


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
) -> list[dict[str, Any]]:
    """Return only signals for licenses absent in DB 24h ago.

    The incremental condition is:
    first_seen_at >= now - 24h AND signal has never been emitted.
    """

    effective_now = now or _utc_now()
    cutoff = effective_now - timedelta(hours=lookback_hours)
    output_signals: list[dict[str, Any]] = []

    for record in records:
        first_seen = store.upsert_license(record, effective_now)
        already_emitted = store.has_emitted_signal(record.license_key)

        if first_seen >= cutoff and not already_emitted:
            signal = _build_license_discovered_signal(record, effective_now)
            output_signals.append(signal)
            store.mark_signal_emitted(record.license_key, signal, effective_now)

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

    return asyncio.run(
        run_incremental_doed_sync(
            portal_url=portal_url,
            sqlite_path=sqlite_path,
            timeout_ms=timeout_ms,
            max_retries=max_retries,
            headless=headless,
        )
    )


# Compatibility aliases for orchestrator wiring.
SignalStore = IncrementalLicenseStore
IncrementalScraper = DoEDScraper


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
