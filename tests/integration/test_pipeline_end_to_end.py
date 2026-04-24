from __future__ import annotations

import sqlite3
from datetime import UTC, datetime

from src.doed_scraper import LicenseRecord, build_incremental_signals
from src.orchestrator import HydroPulseOrchestrator


class MockLLMClient:
    """Deterministic LLM stub used for full pipeline integration testing."""

    def invoke_json(self, system_prompt: str, user_message: str, **_: object) -> dict:
        if "Now identify the RISKS" in user_message:
            return {
                "project_name": "Upper Marsyangdi Cascade",
                "overall_risk_score": 0.34,
                "risk_categories": {
                    "geological": {
                        "score": 0.4,
                        "issues": ["Seasonal flow variance"],
                        "severity": "medium",
                    },
                    "political": {
                        "score": 0.2,
                        "issues": ["No immediate policy changes observed"],
                        "severity": "low",
                    },
                    "supply_chain": {
                        "score": 0.35,
                        "issues": ["Imported turbine delivery windows"],
                        "severity": "medium",
                    },
                },
                "red_flags": ["Grid interconnection delay risk"],
                "recommendation": "MEDIUM_RISK",
                "confidence": 0.81,
            }

        return {
            "promoter": "Test Hydro Developers Ltd",
            "financial_score": 0.71,
            "track_record_score": 0.66,
            "capex_feasibility": "medium",
            "key_findings": ["Moderate leverage with consistent repayment history"],
            "risks_identified": ["Working-capital pressure during construction peak"],
            "recommendation": "CONDITIONAL_GO",
            "confidence": 0.84,
        }

    def invoke(self, system_prompt: str, user_message: str, **_: object) -> str:
        return (
            "# Investment Memo\n\n"
            "## Executive Summary\n"
            "Conditional go with active construction monitoring and EPC milestone checks.\n"
        )


def _construction_license_record() -> LicenseRecord:
    return LicenseRecord(
        project_name="Upper Marsyangdi Cascade",
        location="Lamjung",
        license_type="construction_license",
        issued_date="2026-04-10",
        authority="DoED",
        license_number="LIC-UMC-001",
        source_url="https://doed.gov.np/pages/clhydromorethan1",
        metadata={
            "promoter": "Test Hydro Developers Ltd",
            "capacity_mw": "74.5",
            "status": "construction",
        },
    )


def test_full_scout_to_gp_pipeline_generates_investment_memo(tmp_path, monkeypatch):
    db_path = tmp_path / "hydropulse.sqlite"
    monkeypatch.setenv("HYDROPULSE_SIGNAL_DB", str(db_path))

    orchestrator = HydroPulseOrchestrator(llm_client=MockLLMClient())

    seeded_signals = build_incremental_signals(
        [_construction_license_record()],
        orchestrator.signal_store,
        now=datetime(2026, 4, 11, 10, 30, tzinfo=UTC),
    )
    assert len(seeded_signals) == 1

    async def _noop_sync() -> list[dict]:
        return []

    monkeypatch.setattr(orchestrator.incremental_scraper, "scrape_and_emit_signals", _noop_sync)

    result = orchestrator.process_project()

    assert result.get("error") is None
    assert result.get("project", {}).get("project_name") == "Upper Marsyangdi Cascade"
    assert result.get("auditor_findings")
    assert result.get("skeptic_findings")

    memo = result.get("investment_memo") or {}
    assert memo.get("memo_id")
    assert memo.get("recommendation") in {"GO", "CONDITIONAL_GO", "NO_GO"}
    assert isinstance(memo.get("memo_content"), str)
    assert len(memo.get("memo_content", "").strip()) > 0

    signal_id = result.get("source_signal_id")
    assert signal_id

    with sqlite3.connect(db_path) as conn:
        processed = conn.execute(
            "SELECT COUNT(*) FROM processed_signals WHERE signal_id = ?",
            (signal_id,),
        ).fetchone()[0]

    assert processed == 1
