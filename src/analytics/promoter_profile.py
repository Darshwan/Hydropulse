"""Promoter profile aggregation and reliability scoring."""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

COMPLETED_STATUS_ALIASES = {
    "completed",
    "commissioned",
    "operational",
    "operation",
    "in operation",
    "in commercial operation",
    "commercial operation",
    "cod",
    "running",
    "generating",
}

_SUFFIX_NORMALIZATION = {
    "pvt ltd": "private limited",
    "pvt. ltd": "private limited",
    "pvt. ltd.": "private limited",
    "private ltd": "private limited",
    "co ltd": "company limited",
    "co. ltd": "company limited",
    "co. ltd.": "company limited",
    "ltd": "limited",
    "ltd.": "limited",
    "inc": "incorporated",
    "inc.": "incorporated",
}


@dataclass(frozen=True)
class PromoterProfile:
    """Normalized promoter-level aggregate metrics."""

    promoter_name: str
    normalized_promoter: str
    total_projects: int
    completed_projects: int
    total_licensed_mw: float
    completed_mw: float
    delayed_construction_projects: int
    success_rate: float
    reliability_score: float
    reliability_band: str
    refreshed_at: str


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _to_float(value: Any) -> float:
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)

    text = str(value).strip().replace(",", "")
    match = re.search(r"[-+]?\d*\.?\d+", text)
    if not match:
        return 0.0
    try:
        return float(match.group(0))
    except ValueError:
        return 0.0


def canonicalize_promoter_name(value: str) -> str:
    """Return deterministic canonical promoter name for aggregation."""

    text = re.sub(r"\s+", " ", str(value or "").strip().lower())
    if not text:
        return "unknown"

    text = re.sub(r"[.,()\-_/]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    # Normalize legal suffix variants so promoter groups are stable.
    for src, dst in _SUFFIX_NORMALIZATION.items():
        text = re.sub(rf"\b{re.escape(src)}\b", dst, text)

    text = re.sub(r"\s+", " ", text).strip()
    return text or "unknown"


def is_completed_status(status_text: str) -> bool:
    """Return True when a status matches completed/operational aliases."""

    text = re.sub(r"\s+", " ", str(status_text or "").strip().lower())
    if not text:
        return False
    return any(alias in text for alias in COMPLETED_STATUS_ALIASES)


def _delay_years(issued_date: str, now: datetime | None = None) -> float:
    now_utc = now or datetime.now(UTC)
    text = str(issued_date or "").strip()
    if not text or text == "unknown":
        return 0.0

    parsed: datetime | None = None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d"):
        try:
            parsed = datetime.strptime(text, fmt).replace(tzinfo=UTC)
            break
        except ValueError:
            continue

    if parsed is None:
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(UTC)
        except ValueError:
            return 0.0

    delta = now_utc - parsed
    return max(0.0, delta.days / 365.25)


def build_reliability_score(
    success_rate: float,
    delayed_construction_projects: int,
    total_projects: int,
) -> float:
    """Calculate promoter reliability score on a 0-1 scale."""

    base = max(0.0, min(1.0, success_rate))
    if total_projects <= 0:
        return 0.35

    delay_ratio = delayed_construction_projects / max(total_projects, 1)
    penalty = min(0.35, delay_ratio * 0.35)
    reliability = base - penalty

    # Light prior to avoid overconfidence on tiny sample sizes.
    sample_boost = min(0.1, total_projects * 0.01)
    return round(max(0.0, min(1.0, reliability + sample_boost)), 4)


def reliability_band(score: float) -> str:
    if score >= 0.7:
        return "high"
    if score >= 0.45:
        return "medium"
    return "low"


def ensure_promoter_profile_schema(connection: sqlite3.Connection) -> None:
    """Create table and SQL view used by promoter profile queries."""

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS promoter_metrics (
            normalized_promoter TEXT PRIMARY KEY,
            promoter_name TEXT NOT NULL,
            total_projects INTEGER NOT NULL DEFAULT 0,
            completed_projects INTEGER NOT NULL DEFAULT 0,
            total_licensed_mw REAL NOT NULL DEFAULT 0,
            completed_mw REAL NOT NULL DEFAULT 0,
            delayed_construction_projects INTEGER NOT NULL DEFAULT 0,
            refreshed_at TEXT NOT NULL
        )
        """
    )

    connection.execute("DROP VIEW IF EXISTS PromoterProfile")
    connection.execute(
        """
        CREATE VIEW PromoterProfile AS
        SELECT
            promoter_name,
            normalized_promoter,
            total_projects,
            completed_projects,
            total_licensed_mw,
            completed_mw,
            delayed_construction_projects,
            CASE
                WHEN total_licensed_mw > 0 THEN completed_mw / total_licensed_mw
                ELSE 0.0
            END AS success_rate,
            refreshed_at
        FROM promoter_metrics
        """
    )


def refresh_promoter_metrics(db_path: str | Path, *, now: datetime | None = None) -> int:
    """Recompute promoter metrics from licenses table and persist aggregates."""

    timestamp = (now or datetime.now(UTC)).isoformat().replace("+00:00", "Z")
    db = Path(db_path)
    db.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(db) as connection:
        ensure_promoter_profile_schema(connection)
        rows = connection.execute(
            """
            SELECT project_name, issued_date, metadata_json
            FROM licenses
            WHERE lower(coalesce(license_type, '')) = 'construction_license'
            """
        ).fetchall()

        aggregates: dict[str, dict[str, Any]] = {}
        for project_name, issued_date, metadata_json in rows:
            metadata: dict[str, Any] = {}
            try:
                metadata = json.loads(metadata_json) if metadata_json else {}
            except json.JSONDecodeError:
                metadata = {}

            promoter_raw = metadata.get("promoter") or metadata.get("Promoter") or "Unknown"
            normalized = canonicalize_promoter_name(promoter_raw)
            status_text = " ".join(
                [
                    str(metadata.get("status", "")),
                    str(metadata.get("remarks", "")),
                    str(metadata.get("valid_until", "")),
                ]
            ).strip()
            capacity = _to_float(metadata.get("capacity_mw") or metadata.get("Capacity (MW)") or metadata.get("column_2"))

            bucket = aggregates.setdefault(
                normalized,
                {
                    "promoter_name": str(promoter_raw).strip() or "Unknown",
                    "total_projects": 0,
                    "completed_projects": 0,
                    "total_licensed_mw": 0.0,
                    "completed_mw": 0.0,
                    "delayed_construction_projects": 0,
                },
            )
            bucket["total_projects"] += 1
            bucket["total_licensed_mw"] += capacity

            if is_completed_status(status_text):
                bucket["completed_projects"] += 1
                bucket["completed_mw"] += capacity
            else:
                years = _delay_years(str(issued_date))
                status_lower = status_text.lower()
                if years >= 8 and ("construct" in status_lower or "progress" in status_lower):
                    bucket["delayed_construction_projects"] += 1

        connection.execute("DELETE FROM promoter_metrics")
        for normalized, values in aggregates.items():
            connection.execute(
                """
                INSERT INTO promoter_metrics (
                    normalized_promoter,
                    promoter_name,
                    total_projects,
                    completed_projects,
                    total_licensed_mw,
                    completed_mw,
                    delayed_construction_projects,
                    refreshed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    normalized,
                    values["promoter_name"],
                    values["total_projects"],
                    values["completed_projects"],
                    round(values["total_licensed_mw"], 4),
                    round(values["completed_mw"], 4),
                    values["delayed_construction_projects"],
                    timestamp,
                ),
            )

        connection.commit()
        return len(aggregates)


def get_promoter_profile(db_path: str | Path, promoter_name: str) -> PromoterProfile | None:
    """Fetch promoter profile from PromoterProfile view for a promoter name."""

    normalized = canonicalize_promoter_name(promoter_name)

    with sqlite3.connect(db_path) as connection:
        ensure_promoter_profile_schema(connection)
        row = connection.execute(
            """
            SELECT
                promoter_name,
                normalized_promoter,
                total_projects,
                completed_projects,
                total_licensed_mw,
                completed_mw,
                delayed_construction_projects,
                success_rate,
                refreshed_at
            FROM PromoterProfile
            WHERE normalized_promoter = ?
            """,
            (normalized,),
        ).fetchone()

    if not row:
        return None

    score = build_reliability_score(
        success_rate=float(row[7] or 0.0),
        delayed_construction_projects=int(row[6] or 0),
        total_projects=int(row[2] or 0),
    )
    return PromoterProfile(
        promoter_name=row[0],
        normalized_promoter=row[1],
        total_projects=int(row[2] or 0),
        completed_projects=int(row[3] or 0),
        total_licensed_mw=float(row[4] or 0.0),
        completed_mw=float(row[5] or 0.0),
        delayed_construction_projects=int(row[6] or 0),
        success_rate=round(float(row[7] or 0.0), 4),
        reliability_score=score,
        reliability_band=reliability_band(score),
        refreshed_at=row[8],
    )
