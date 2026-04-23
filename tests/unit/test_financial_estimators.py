from src.financial.ppa_calculator import estimate_annual_generation_mwh, estimate_ppa_revenue
from src.financial.valuation import estimate_valuation_range


def test_estimate_annual_generation_mwh_uses_capacity_factor():
    annual = estimate_annual_generation_mwh(10, 0.5)
    assert annual == 10 * 8760 * 0.5


def test_ppa_revenue_differs_between_ror_and_peaking():
    ror = estimate_ppa_revenue(capacity_mw=25, project_type="ROR", scrape_live_rates=False)
    peaking = estimate_ppa_revenue(capacity_mw=25, project_type="Peaking ROR", scrape_live_rates=False)

    assert ror.project_type == "ror"
    assert peaking.project_type == "peaking_ror"
    assert peaking.annual_revenue_nrs > ror.annual_revenue_nrs


def test_valuation_range_low_base_high_and_payback():
    annual_revenue = 500_000_000
    valuation = estimate_valuation_range(capacity_mw=20, annual_revenue_nrs=annual_revenue)

    assert valuation.construction_cost_low_nrs == 3_960_000_000
    assert valuation.construction_cost_base_nrs == 4_620_000_000
    assert valuation.construction_cost_high_nrs == 5_280_000_000
    assert valuation.payback_low_years == 7.92
    assert valuation.payback_base_years == 9.24
    assert valuation.payback_high_years == 10.56


def test_ppa_scenarios_change_revenue_in_expected_direction():
    downside = estimate_ppa_revenue(capacity_mw=25, project_type="ROR", scrape_live_rates=False, scenario="downside")
    base = estimate_ppa_revenue(capacity_mw=25, project_type="ROR", scrape_live_rates=False, scenario="base")
    upside = estimate_ppa_revenue(capacity_mw=25, project_type="ROR", scrape_live_rates=False, scenario="upside")

    assert downside.annual_revenue_nrs < base.annual_revenue_nrs < upside.annual_revenue_nrs
    assert upside.scenario == "upside"
    assert isinstance(base.calibration_notes, list)
    assert len(base.calibration_notes) >= 1
