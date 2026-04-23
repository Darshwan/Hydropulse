"""Valuation and CAPEX scenario helpers."""

from __future__ import annotations

from dataclasses import dataclass


# Derived from 1.5M/1.75M/2.0M USD per MW converted to NRS using conservative 132.
CAPEX_SCENARIOS_NRS_PER_MW = {
    "low": 198_000_000.0,
    "base": 231_000_000.0,
    "high": 264_000_000.0,
}


@dataclass(frozen=True)
class ValuationEstimate:
    capacity_mw: float
    annual_revenue_nrs: float
    construction_cost_low_nrs: float
    construction_cost_base_nrs: float
    construction_cost_high_nrs: float
    payback_low_years: float | None
    payback_base_years: float | None
    payback_high_years: float | None


def _payback_years(cost_nrs: float, annual_revenue_nrs: float) -> float | None:
    if annual_revenue_nrs <= 0:
        return None
    return round(cost_nrs / annual_revenue_nrs, 2)


def estimate_valuation_range(capacity_mw: float, annual_revenue_nrs: float) -> ValuationEstimate:
    """Estimate low/base/high construction cost and payback years."""

    capacity = max(0.0, float(capacity_mw))
    annual_revenue = max(0.0, float(annual_revenue_nrs))

    low_cost = round(capacity * CAPEX_SCENARIOS_NRS_PER_MW["low"], 2)
    base_cost = round(capacity * CAPEX_SCENARIOS_NRS_PER_MW["base"], 2)
    high_cost = round(capacity * CAPEX_SCENARIOS_NRS_PER_MW["high"], 2)

    return ValuationEstimate(
        capacity_mw=capacity,
        annual_revenue_nrs=annual_revenue,
        construction_cost_low_nrs=low_cost,
        construction_cost_base_nrs=base_cost,
        construction_cost_high_nrs=high_cost,
        payback_low_years=_payback_years(low_cost, annual_revenue),
        payback_base_years=_payback_years(base_cost, annual_revenue),
        payback_high_years=_payback_years(high_cost, annual_revenue),
    )
