import sqlite3
from datetime import UTC, datetime

from src.agents.tools.doed_scraper import (
    IncrementalLicenseStore,
    LicenseRecord,
    build_incremental_signals,
    get_recent_merge_history,
    get_recent_sync_runs,
)


def _record(*, suffix: str, location: str) -> LicenseRecord:
    return LicenseRecord(
        project_name="Sample Hydro",
        location=location,
        license_type="construction_license",
        issued_date="2026-04-01",
        authority="DoED",
        license_number="LIC-100",
        source_url="https://doed.gov.np/pages/clhydromorethan1",
        metadata={"Promoter": "Alpha Hydro Pvt Ltd", "Capacity (MW)": "40.000"},
    )


def test_canonical_merge_deduplicates_and_tracks_history(tmp_path):
    db_path = tmp_path / "hydropulse.sqlite"
    store = IncrementalLicenseStore(db_path)
    now = datetime(2026, 4, 11, 12, 0, tzinfo=UTC)

    rec1 = _record(suffix="A", location="Kathmandu")
    rec2 = _record(suffix="B", location="Lalitpur")

    signals = build_incremental_signals([rec1, rec2], store, now=now)

    assert len(signals) == 1

    with sqlite3.connect(db_path) as conn:
        total_rows = conn.execute("SELECT COUNT(*) FROM licenses").fetchone()[0]
        assert total_rows == 1

    merge_rows = get_recent_merge_history(db_path, limit=10)
    assert any(row["action"] == "merged" for row in merge_rows)


def test_sync_runs_can_be_recorded_and_read(tmp_path):
    db_path = tmp_path / "hydropulse.sqlite"
    store = IncrementalLicenseStore(db_path)
    now = datetime(2026, 4, 11, 12, 0, tzinfo=UTC)

    store.record_sync_run(
        started_at=now,
        portal_url="https://doed.gov.np/pages/clhydromorethan1",
        metrics={
            "fetched_rows": 10,
            "accepted_rows": 8,
            "rejected_rows": 2,
            "inserted_rows": 3,
            "merged_rows": 1,
            "refreshed_rows": 4,
            "emitted_signals": 3,
            "accepted_capacity_mw": 100.0,
            "anomaly_level": "warning",
            "anomaly_reasons": ["Low acceptance ratio below 40%."],
        },
    )

    runs = get_recent_sync_runs(db_path, limit=5)
    assert len(runs) == 1
    assert runs[0]["anomaly_level"] == "warning"
    assert runs[0]["accepted_rows"] == 8
