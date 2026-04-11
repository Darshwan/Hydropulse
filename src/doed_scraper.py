"""
DoED (Department of Energy) Data Scraper.
Simulates fetching hydropower projects and licenses from DoED sources.
In production, this would integrate with real DoED APIs.
"""

from datetime import datetime
from typing import List, Dict, Any
import json

from src.agents.tools.doed_scraper import (
    DoEDScraper as IncrementalScraper,
    IncrementalLicenseStore as SignalStore,
    run_incremental_doed_sync_sync,
)


def scrape_doed_projects() -> List[Dict[str, Any]]:
    """
    Fetch recent hydropower projects and licenses from DoED sources.
    
    Returns:
        List of project dictionaries with license information
    """
    projects = [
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
            "discovered_date": datetime.now().isoformat(),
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
            "discovered_date": datetime.now().isoformat(),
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
            "discovered_date": datetime.now().isoformat(),
        },
    ]
    
    return projects


def filter_new_licenses(projects: List[Dict[str, Any]], last_sync: str = "") -> List[Dict[str, Any]]:
    """
    Filter projects with new licenses (for demo, return all).
    
    Args:
        projects: List of projects from scraper
        last_sync: Last sync timestamp (ISO format)
    
    Returns:
        Filtered list of projects with new licenses
    """
    if not last_sync:
        return projects
    
    from datetime import datetime
    last_sync_dt = datetime.fromisoformat(last_sync)
    filtered = [
        p for p in projects
        if datetime.fromisoformat(p["discovered_date"]) > last_sync_dt
    ]
    return filtered


def run_incremental_sync(
    portal_url: str,
    sqlite_path: str,
    *,
    timeout_ms: int = 45_000,
    max_retries: int = 4,
    headless: bool = True,
) -> List[Dict[str, Any]]:
    """Synchronous convenience wrapper for incremental DoED sync."""

    return run_incremental_doed_sync_sync(
        portal_url=portal_url,
        sqlite_path=sqlite_path,
        timeout_ms=timeout_ms,
        max_retries=max_retries,
        headless=headless,
    )


if __name__ == "__main__":
    projects = scrape_doed_projects()
    print(json.dumps(projects, indent=2))
