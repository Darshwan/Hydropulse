from datetime import UTC, datetime, timedelta
import pytest

import src.doed_scraper as scraper_module
from src.doed_scraper import (
    IncrementalLicenseStore,
    LicenseRecord,
    build_incremental_signals,
    run_incremental_doed_sync_sync,
)


def _record(project_suffix: str) -> LicenseRecord:
    return LicenseRecord(
        project_name=f"Hydro Project {project_suffix}",
        location="Nepal",
        license_type="construction_permit",
        issued_date="2026-04-10",
        authority="DoED",
        license_number=f"LIC-{project_suffix}",
        source_url="https://example.gov/licenses",
        metadata={"k": "v"},
    )


def test_new_license_is_flagged_once(tmp_path):
    store = IncrementalLicenseStore(tmp_path / "hydropulse.sqlite")
    now = datetime(2026, 4, 11, 12, 0, tzinfo=UTC)

    first = build_incremental_signals([_record("A")], store, now=now)
    second = build_incremental_signals([_record("A")], store, now=now + timedelta(hours=1))

    assert len(first) == 1
    assert len(second) == 0


def test_old_license_not_flagged_after_24_hours(tmp_path):
    store = IncrementalLicenseStore(tmp_path / "hydropulse.sqlite")
    record = _record("B")
    old_time = datetime(2026, 4, 8, 8, 0, tzinfo=UTC)

    store.upsert_license(record, old_time)
    now = old_time + timedelta(days=3)

    signals = build_incremental_signals([record], store, now=now)

    assert signals == []


def test_signal_shape_matches_architecture_contract(tmp_path):
    store = IncrementalLicenseStore(tmp_path / "hydropulse.sqlite")
    now = datetime(2026, 4, 11, 12, 0, tzinfo=UTC)

    signals = build_incremental_signals([_record("C")], store, now=now)
    assert len(signals) == 1

    signal = signals[0]
    required_keys = {
        "signal_id",
        "signal_type",
        "project_id",
        "agent_id",
        "timestamp",
        "confidence",
        "severity",
        "source",
        "payload",
        "tags",
        "requires_human_review",
        "linked_signals",
    }
    assert required_keys.issubset(signal.keys())
    assert signal["signal_type"] == "license_discovered"
    assert signal["agent_id"] == "scout"


def test_sync_wrapper_retries_on_transient_errors(monkeypatch, tmp_path):
    calls = {"count": 0}

    async def _flaky_sync(**kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("request timed out")
        return [{"signal_id": "SIG-OK"}]

    monkeypatch.setattr(scraper_module, "run_incremental_doed_sync", _flaky_sync)
    monkeypatch.setattr(scraper_module, "sleep", lambda _: None)

    signals = run_incremental_doed_sync_sync(
        portal_url="https://doed.gov.np/pages/clhydromorethan1",
        sqlite_path=tmp_path / "hydropulse.sqlite",
        max_retries=2,
        headless=True,
    )

    assert calls["count"] == 2
    assert len(signals) == 1


def test_sync_wrapper_raises_non_retryable_errors(monkeypatch, tmp_path):
    async def _hard_failure(**kwargs):
        raise ValueError("malformed schema")

    monkeypatch.setattr(scraper_module, "run_incremental_doed_sync", _hard_failure)
    monkeypatch.setattr(scraper_module, "sleep", lambda _: None)

    with pytest.raises(ValueError):
        run_incremental_doed_sync_sync(
            portal_url="https://doed.gov.np/pages/clhydromorethan1",
            sqlite_path=tmp_path / "hydropulse.sqlite",
            max_retries=3,
            headless=True,
        )
