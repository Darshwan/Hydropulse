from src.financial.nepse_market import (
    HybridSignal,
    NepseQuote,
    build_hybrid_signal,
    license_asset_value_nrs,
    suggest_nepse_symbol,
)


def test_symbol_suggestion_uses_known_promoter_aliases():
    assert suggest_nepse_symbol("Upper Tamakoshi Hydropower Limited") == "UPPER"
    assert suggest_nepse_symbol("API Power Company Ltd") == "API"
    assert suggest_nepse_symbol("NICA Bank Limited") == "NICA"


def test_hybrid_signal_marks_buy_when_license_value_is_material_and_price_is_flat():
    quote = NepseQuote(
        symbol="UPPER",
        security_name="Upper Tamakoshi Hydropower Limited",
        last_traded_price=700.0,
        previous_close_price=700.0,
        open_price=700.0,
        high_price=705.0,
        low_price=695.0,
        total_traded_quantity=120000,
        total_traded_value=84000000.0,
        total_trades=420,
        market_capitalization=50000000000.0,
        last_updated_time="2026-04-11T10:15:00",
        source="nepse-api",
    )

    signal = build_hybrid_signal(
        capacity_mw=40,
        promoter_reliability=0.7,
        quote=quote,
    )

    assert signal.signal == "BUY SIGNAL"
    assert signal.signal_class == "good"
    assert signal.asset_value_nrs == license_asset_value_nrs(40)
    assert signal.price_change_pct == 0.0
    assert signal.confidence >= 0.7


def test_hybrid_signal_handles_missing_quote():
    signal = build_hybrid_signal(
        capacity_mw=20,
        promoter_reliability=0.5,
        quote=None,
    )

    assert signal.signal == "NO LIVE NEPSE DATA"
    assert signal.symbol is None
    assert signal.quote is None
