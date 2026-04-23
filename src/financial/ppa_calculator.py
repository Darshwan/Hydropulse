"""PPA revenue estimation utilities for Nepal hydropower projects."""

from __future__ import annotations

import re
from dataclasses import dataclass

import requests

DEFAULT_CAPACITY_FACTORS = {
    "ror": 0.5,
    "peaking_ror": 0.42,
    "unknown": 0.4,
}

SCENARIO_PROFILES = {
    "downside": {"capacity_factor_multiplier": 0.9, "rate_multiplier": 0.93},
    "base": {"capacity_factor_multiplier": 1.0, "rate_multiplier": 1.0},
    "upside": {"capacity_factor_multiplier": 1.08, "rate_multiplier": 1.05},
}

NEPAL_BENCHMARK_CAPACITY_FACTOR_RANGE = {
    "ror": (0.45, 0.58),
    "peaking_ror": (0.35, 0.5),
    "unknown": (0.35, 0.58),
}

NEPAL_BENCHMARK_RATE_RANGE_NRS_PER_KWH = {
    "ror": {"dry": (7.5, 9.5), "wet": (4.0, 5.8)},
    "peaking_ror": {"dry": (9.0, 12.0), "wet": (6.2, 8.5)},
    "unknown": {"dry": (7.5, 12.0), "wet": (4.0, 8.5)},
}

# Baseline NEA-like fallback rates in NRs per kWh.
DEFAULT_PPA_RATES_NRS_PER_KWH = {
    "ror": {"dry": 8.4, "wet": 4.8},
    "peaking_ror": {"dry": 10.55, "wet": 7.1},
    "unknown": {"dry": 8.0, "wet": 5.0},
}

DEFAULT_PPA_SOURCE_URL = "https://nea.org.np/pages/ppa-tarrif-rates"


def _parse_currency_value(text: str) -> float | None:
    match = re.search(r"(?:npr|nrs|rs\.?)[\s:]*([0-9]+(?:\.[0-9]+)?)", text, flags=re.IGNORECASE)
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def fetch_nea_ppa_rates_nrs(source_url: str = DEFAULT_PPA_SOURCE_URL, timeout_seconds: int = 15) -> tuple[dict[str, dict[str, float]], str]:
    """Attempt to scrape NRs/kWh rates from NEA tariff page content.

    Returns (rates_dict, source_note). Falls back to defaults when parsing fails.
    """

    try:
        resp = requests.get(source_url, timeout=timeout_seconds)
        resp.raise_for_status()
        text = " ".join(resp.text.split())

        # Pattern supports examples like "ROR dry NRs 8.4" or "Peaking wet Rs. 7.1".
        ror_dry = _parse_currency_value(" ".join(re.findall(r"(?:ror|run\s*of\s*river)[^\.]{0,160}(?:dry|winter)[^\.]{0,100}(?:npr|nrs|rs\.?)[^\.]{0,20}[0-9]+(?:\.[0-9]+)?", text, flags=re.IGNORECASE)))
        ror_wet = _parse_currency_value(" ".join(re.findall(r"(?:ror|run\s*of\s*river)[^\.]{0,160}(?:wet|monsoon|summer)[^\.]{0,100}(?:npr|nrs|rs\.?)[^\.]{0,20}[0-9]+(?:\.[0-9]+)?", text, flags=re.IGNORECASE)))
        peak_dry = _parse_currency_value(" ".join(re.findall(r"(?:peaking)[^\.]{0,160}(?:dry|winter)[^\.]{0,100}(?:npr|nrs|rs\.?)[^\.]{0,20}[0-9]+(?:\.[0-9]+)?", text, flags=re.IGNORECASE)))
        peak_wet = _parse_currency_value(" ".join(re.findall(r"(?:peaking)[^\.]{0,160}(?:wet|monsoon|summer)[^\.]{0,100}(?:npr|nrs|rs\.?)[^\.]{0,20}[0-9]+(?:\.[0-9]+)?", text, flags=re.IGNORECASE)))

        if all(v is not None for v in [ror_dry, ror_wet, peak_dry, peak_wet]):
            return (
                {
                    "ror": {"dry": float(ror_dry), "wet": float(ror_wet)},
                    "peaking_ror": {"dry": float(peak_dry), "wet": float(peak_wet)},
                    "unknown": {"dry": float(ror_dry), "wet": float(ror_wet)},
                },
                f"live_scrape:{source_url}",
            )
    except Exception:
        pass

    return DEFAULT_PPA_RATES_NRS_PER_KWH, f"fallback_default:{source_url}"


@dataclass(frozen=True)
class PPAEstimate:
    project_type: str
    capacity_mw: float
    capacity_factor: float
    annual_energy_mwh: float
    dry_energy_mwh: float
    wet_energy_mwh: float
    dry_rate_nrs_per_kwh: float
    wet_rate_nrs_per_kwh: float
    annual_revenue_nrs: float
    rates_source: str
    scenario: str
    calibration_notes: list[str]


def normalize_project_type(value: str) -> str:
    text = str(value or "").strip().lower().replace("-", "_")
    if "peaking" in text:
        return "peaking_ror"
    if "pror" in text:
        return "ror"
    if "ror" in text or "run of river" in text or "run_off_river" in text or "run off river" in text:
        return "ror"
    if "construction_license" in text:
        return "ror"
    return "unknown"


def estimate_annual_generation_mwh(capacity_mw: float, capacity_factor: float) -> float:
    return max(0.0, float(capacity_mw)) * 8760.0 * max(0.0, min(1.0, float(capacity_factor)))


def estimate_ppa_revenue(
    *,
    capacity_mw: float,
    project_type: str,
    dry_energy_ratio: float = 0.45,
    capacity_factors: dict[str, float] | None = None,
    ppa_rates_nrs_per_kwh: dict[str, dict[str, float]] | None = None,
    scrape_live_rates: bool = True,
    ppa_source_url: str = DEFAULT_PPA_SOURCE_URL,
    scenario: str = "base",
) -> PPAEstimate:
    """Estimate annual PPA revenue split by dry and wet seasons."""

    kind = normalize_project_type(project_type)
    factors = capacity_factors or DEFAULT_CAPACITY_FACTORS
    scenario_key = str(scenario or "base").strip().lower()
    if scenario_key not in SCENARIO_PROFILES:
        scenario_key = "base"

    scenario_profile = SCENARIO_PROFILES[scenario_key]
    if ppa_rates_nrs_per_kwh is not None:
        rates = ppa_rates_nrs_per_kwh
        source = "caller_provided"
    elif scrape_live_rates:
        rates, source = fetch_nea_ppa_rates_nrs(source_url=ppa_source_url)
    else:
        rates = DEFAULT_PPA_RATES_NRS_PER_KWH
        source = "fallback_default"

    cf = factors.get(kind, factors["unknown"]) * float(scenario_profile["capacity_factor_multiplier"])
    cf = max(0.0, min(1.0, cf))
    annual_energy = estimate_annual_generation_mwh(capacity_mw, cf)

    dry_ratio = max(0.0, min(1.0, float(dry_energy_ratio)))
    dry_energy = annual_energy * dry_ratio
    wet_energy = annual_energy - dry_energy

    type_rates = rates.get(kind, rates["unknown"])
    dry_rate = float(type_rates["dry"]) * float(scenario_profile["rate_multiplier"])
    wet_rate = float(type_rates["wet"]) * float(scenario_profile["rate_multiplier"])
    # Rates are in NRs/kWh while energy is in MWh.
    revenue = ((dry_energy * 1000.0) * dry_rate) + ((wet_energy * 1000.0) * wet_rate)

    calibration_notes = _validate_against_benchmarks(
        project_type=kind,
        capacity_factor=cf,
        dry_rate_nrs_per_kwh=dry_rate,
        wet_rate_nrs_per_kwh=wet_rate,
        scenario=scenario_key,
    )

    return PPAEstimate(
        project_type=kind,
        capacity_mw=float(capacity_mw),
        capacity_factor=round(cf, 4),
        annual_energy_mwh=round(annual_energy, 2),
        dry_energy_mwh=round(dry_energy, 2),
        wet_energy_mwh=round(wet_energy, 2),
        dry_rate_nrs_per_kwh=dry_rate,
        wet_rate_nrs_per_kwh=wet_rate,
        annual_revenue_nrs=round(revenue, 2),
        rates_source=source,
        scenario=scenario_key,
        calibration_notes=calibration_notes,
    )


def _validate_against_benchmarks(
    *,
    project_type: str,
    capacity_factor: float,
    dry_rate_nrs_per_kwh: float,
    wet_rate_nrs_per_kwh: float,
    scenario: str,
) -> list[str]:
    notes: list[str] = []

    cf_low, cf_high = NEPAL_BENCHMARK_CAPACITY_FACTOR_RANGE.get(
        project_type,
        NEPAL_BENCHMARK_CAPACITY_FACTOR_RANGE["unknown"],
    )
    if capacity_factor < cf_low or capacity_factor > cf_high:
        notes.append(
            f"Capacity factor {capacity_factor:.3f} is outside Nepal benchmark range {cf_low:.2f}-{cf_high:.2f}."
        )

    rate_ranges = NEPAL_BENCHMARK_RATE_RANGE_NRS_PER_KWH.get(
        project_type,
        NEPAL_BENCHMARK_RATE_RANGE_NRS_PER_KWH["unknown"],
    )
    dry_low, dry_high = rate_ranges["dry"]
    wet_low, wet_high = rate_ranges["wet"]
    if dry_rate_nrs_per_kwh < dry_low or dry_rate_nrs_per_kwh > dry_high:
        notes.append(
            f"Dry rate {dry_rate_nrs_per_kwh:.2f} NRs/kWh is outside benchmark range {dry_low:.2f}-{dry_high:.2f}."
        )
    if wet_rate_nrs_per_kwh < wet_low or wet_rate_nrs_per_kwh > wet_high:
        notes.append(
            f"Wet rate {wet_rate_nrs_per_kwh:.2f} NRs/kWh is outside benchmark range {wet_low:.2f}-{wet_high:.2f}."
        )

    if not notes:
        notes.append(f"Scenario {scenario} assumptions are within benchmark ranges.")
    return notes
