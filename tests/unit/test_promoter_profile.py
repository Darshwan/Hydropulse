from datetime import UTC, datetime

from src.agents.tools.doed_scraper import IncrementalLicenseStore, LicenseRecord
from src.analytics.promoter_profile import (
    canonicalize_promoter_name,
    get_promoter_profile,
    is_completed_status,
)


def _record(
    suffix: str,
    *,
    promoter: str,
    capacity_mw: str,
    status: str,
    issued_date: str,
) -> LicenseRecord:
    return LicenseRecord(
        project_name=f"Project {suffix}",
        location="Nepal",
        license_type="construction_license",
        issued_date=issued_date,
        authority="DoED",
        license_number=f"LIC-{suffix}",
        source_url="https://example.gov",
        metadata={
            "promoter": promoter,
            "capacity_mw": capacity_mw,
            "status": status,
        },
    )


def test_canonicalize_promoter_name_normalizes_suffixes_and_case():
    assert canonicalize_promoter_name("Green Life Energy Pvt.Ltd") == "green life energy private limited"
    assert canonicalize_promoter_name("GREEN LIFE ENERGY private limited") == "green life energy private limited"


def test_completed_status_aliases_are_detected():
    assert is_completed_status("Commissioned and In Operation")
    assert is_completed_status("COD achieved")
    assert not is_completed_status("Under Construction")


def test_promoter_profile_success_rate_and_reliability(tmp_path):
    db_path = tmp_path / "hydropulse.sqlite"
    store = IncrementalLicenseStore(db_path)

    now = datetime(2026, 4, 11, 12, 0, tzinfo=UTC)
    store.upsert_license(
        _record(
            "A",
            promoter="Green Life Energy Pvt.Ltd",
            capacity_mw="100",
            status="Commissioned",
            issued_date="2015-01-01",
        ),
        now,
    )
    store.upsert_license(
        _record(
            "B",
            promoter="Green Life Energy Private Limited",
            capacity_mw="200",
            status="Under Construction",
            issued_date="2016-01-01",
        ),
        now,
    )

    refreshed = store.refresh_promoter_profiles()
    assert refreshed == 1

    profile = get_promoter_profile(db_path, "green life energy pvt ltd")
    assert profile is not None
    assert profile.total_projects == 2
    assert profile.completed_projects == 1
    assert profile.total_licensed_mw == 300.0
    assert profile.completed_mw == 100.0
    assert round(profile.success_rate, 4) == round(100.0 / 300.0, 4)
    assert profile.delayed_construction_projects == 1
    assert 0 <= profile.reliability_score <= 1
