import sqlite3
from datetime import UTC, datetime

from dashboard import _deal_verdict
from src.agents.tools.doed_scraper import (
    IncrementalLicenseStore,
    LicenseRecord,
    build_incremental_signals,
    ensure_investment_projects_view,
)


def _project(name: str, capacity: float, license_no: str) -> LicenseRecord:
    return LicenseRecord(
        project_name=name,
        location="Nepal",
        license_type="construction_license",
        issued_date="2026-04-01",
        authority="DoED",
        license_number=license_no,
        source_url="https://doed.gov.np/pages/clhydromorethan1",
        metadata={"Promoter": "Golden Hydro", "Capacity (MW)": f"{capacity:.3f}"},
    )


def test_golden_snapshot_count_mw_and_verdict_range(tmp_path):
    db_path = tmp_path / "hydropulse.sqlite"
    store = IncrementalLicenseStore(db_path)
    now = datetime(2026, 4, 11, 12, 0, tzinfo=UTC)

    records = [
        _project("Golden A", 40.0, "LIC-A"),
        _project("Golden B", 30.0, "LIC-B"),
        _project("Golden C", 20.0, "LIC-C"),
    ]
    signals = build_incremental_signals(records, store, now=now)
    assert len(signals) == 3

    with sqlite3.connect(db_path) as conn:
        ensure_investment_projects_view(conn)
        project_count = conn.execute("SELECT COUNT(*) FROM investment_projects").fetchone()[0]
        total_mw = conn.execute(
            """
            SELECT SUM(CAST(COALESCE(json_extract(metadata_json, '$."Capacity (MW)"'), '0') AS REAL))
            FROM investment_projects
            """
        ).fetchone()[0]

    assert project_count == 3
    assert round(float(total_mw or 0.0), 3) == 90.0

    verdict, _, score, _ = _deal_verdict(
        promoter_success_rate=0.55,
        delayed_projects=1,
        total_projects=4,
        payback_base_years=11.0,
        project_type="ror",
        nepse_change_pct=0.0,
        hybrid_boost=0.05,
    )

    assert verdict in {"Watchlist", "Good Buy"}
    assert 0.45 <= score <= 0.8
