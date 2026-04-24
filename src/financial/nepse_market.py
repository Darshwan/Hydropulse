"""NEPSE market integration for live equity context and hybrid deal signals."""

from __future__ import annotations

import asyncio
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

from src.asyncio_compat import ensure_windows_proactor_event_loop
from nepse import Client


ensure_windows_proactor_event_loop()


DEFAULT_LICENSE_VALUE_NRS_PER_MW = 33_000_000.0

PROMOTER_SYMBOL_ALIASES: dict[str, str] = {
    "upper tamakoshi hydropower limited": "UPPER",
    "upper tamakoshi hydropower ltd": "UPPER",
    "upper tamakoshi": "UPPER",
    "api power company limited": "API",
    "api power company ltd": "API",
    "api power": "API",
    "nic asia bank limited": "NICA",
    "nic asia bank ltd": "NICA",
    "nica bank limited": "NICA",
    "nica bank ltd": "NICA",
    "nica": "NICA",
}


@dataclass(frozen=True)
class NepseQuote:
    symbol: str
    security_name: str
    last_traded_price: float
    previous_close_price: float
    open_price: float | None
    high_price: float | None
    low_price: float | None
    total_traded_quantity: int | None
    total_traded_value: float | None
    total_trades: int | None
    market_capitalization: float | None
    last_updated_time: str | None
    source: str

    @property
    def day_change_nrs(self) -> float:
        return round(self.last_traded_price - self.previous_close_price, 2)

    @property
    def day_change_pct(self) -> float:
        if self.previous_close_price == 0:
            return 0.0
        return round(((self.last_traded_price - self.previous_close_price) / self.previous_close_price) * 100, 2)


@dataclass(frozen=True)
class HybridSignal:
    symbol: str | None
    signal: str
    signal_class: str
    confidence: float
    asset_value_nrs: float
    price_change_pct: float | None
    reasons: list[str]
    quote: dict[str, Any] | None


def _normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip().lower())


def _normalize_symbol(value: str) -> str:
    return re.sub(r"\s+", "", str(value or "").strip().upper())


def suggest_nepse_symbol(
    promoter_name: str,
    project_name: str = "",
    *,
    override_symbol: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> str | None:
    """Infer a likely NEPSE ticker from promoter/project text.

    Returns a best-effort symbol hint. The user can override it in the UI.
    """

    if override_symbol:
        symbol = _normalize_symbol(override_symbol)
        return symbol or None

    metadata = metadata or {}
    for key in ("nepse_symbol", "stock_symbol", "ticker", "symbol"):
        candidate = metadata.get(key)
        if candidate:
            symbol = _normalize_symbol(str(candidate))
            if symbol:
                return symbol

    text = f"{promoter_name or ''} {project_name or ''}"
    normalized = _normalize_text(text)
    if not normalized:
        return None

    alias = PROMOTER_SYMBOL_ALIASES.get(normalized)
    if alias:
        return alias

    for alias_text, symbol in PROMOTER_SYMBOL_ALIASES.items():
        if alias_text in normalized:
            return symbol

    tokens = re.findall(r"[A-Za-z][A-Za-z0-9&.-]{2,10}", text)
    upper_tokens = [token.upper().replace(".", "").replace("&", "") for token in tokens]
    for token in upper_tokens:
        if token in {"UPPER", "API", "NICA", "CHCL", "AKPL", "NHPC", "SBI", "NABIL"}:
            return token

    return None


async def _fetch_live_quote_async(symbol: str) -> NepseQuote:
    client = Client(use_cache=False)
    try:
        try:
            trade = await client.security_client.get_company_live_price(symbol)
        except Exception:
            trades = await client.security_client.get_companies_live_prices()
            trade = next((item for item in trades if _normalize_symbol(item.symbol) == _normalize_symbol(symbol)), None)
            if trade is None:
                raise RuntimeError(f"No live price available for symbol {symbol}")

        return NepseQuote(
            symbol=_normalize_symbol(trade.symbol),
            security_name=str(trade.security_name or ""),
            last_traded_price=float(trade.last_updated_price or trade.close_price or 0),
            previous_close_price=float(trade.previous_day_close_price or 0),
            open_price=float(trade.open_price) if trade.open_price is not None else None,
            high_price=float(trade.high_price) if trade.high_price is not None else None,
            low_price=float(trade.low_price) if trade.low_price is not None else None,
            total_traded_quantity=int(trade.total_traded_quantity) if trade.total_traded_quantity is not None else None,
            total_traded_value=float(trade.total_traded_value) if trade.total_traded_value is not None else None,
            total_trades=int(trade.total_trades) if trade.total_trades is not None else None,
            market_capitalization=float(trade.market_capitalization) if trade.market_capitalization is not None else None,
            last_updated_time=trade.last_updated_time.isoformat() if getattr(trade, "last_updated_time", None) else None,
            source="nepse-api",
        )
    finally:
        await client.close()


def fetch_live_quote(symbol: str) -> NepseQuote | None:
    """Synchronously fetch a live NEPSE quote. Returns None on any failure."""

    try:
        return asyncio.run(_fetch_live_quote_async(symbol))
    except Exception:
        return None


def license_asset_value_nrs(capacity_mw: float, value_per_mw_nrs: float = DEFAULT_LICENSE_VALUE_NRS_PER_MW) -> float:
    return round(max(0.0, float(capacity_mw)) * float(value_per_mw_nrs), 2)


def build_hybrid_signal(
    *,
    capacity_mw: float,
    promoter_reliability: float,
    quote: NepseQuote | None,
    value_per_mw_nrs: float = DEFAULT_LICENSE_VALUE_NRS_PER_MW,
) -> HybridSignal:
    asset_value = license_asset_value_nrs(capacity_mw, value_per_mw_nrs=value_per_mw_nrs)
    reasons: list[str] = [f"License asset uplift estimated at NRs {asset_value:,.0f}."]

    if quote is None:
        return HybridSignal(
            symbol=None,
            signal="NO LIVE NEPSE DATA",
            signal_class="watch",
            confidence=0.25,
            asset_value_nrs=asset_value,
            price_change_pct=None,
            reasons=reasons + ["Live NEPSE quote unavailable in this session."],
            quote=None,
        )

    price_change_pct = quote.day_change_pct
    reasons.append(
        f"{quote.symbol} last traded at NRs {quote.last_traded_price:,.2f} vs previous close NRs {quote.previous_close_price:,.2f} ({price_change_pct:+.2f}%)."
    )

    score = 0.35
    if asset_value >= 300_000_000:
        score += 0.25
        reasons.append("Project license value is material relative to market context.")
    elif asset_value >= 150_000_000:
        score += 0.12
        reasons.append("Project license value is meaningful.")
    else:
        reasons.append("Project license value is still early-stage.")

    if abs(price_change_pct) <= 1.0:
        score += 0.2
        reasons.append("NEPSE price is broadly flat, so the market may not have priced the license yet.")
    elif abs(price_change_pct) <= 2.5:
        score += 0.08
        reasons.append("NEPSE price moved only modestly today.")
    else:
        score -= 0.08
        reasons.append("NEPSE price already moved materially today.")

    if promoter_reliability >= 0.7:
        score += 0.15
        reasons.append("Promoter track record is strong.")
    elif promoter_reliability >= 0.45:
        score += 0.07
        reasons.append("Promoter track record is acceptable.")
    else:
        score -= 0.1
        reasons.append("Promoter track record is weak.")

    if asset_value >= 300_000_000 and abs(price_change_pct) <= 1.0 and promoter_reliability >= 0.45:
        signal = "BUY SIGNAL"
        signal_class = "good"
    elif asset_value >= 150_000_000 and abs(price_change_pct) <= 2.5:
        signal = "WATCH SIGNAL"
        signal_class = "watch"
    else:
        signal = "NO SIGNAL"
        signal_class = "avoid"

    confidence = round(max(0.0, min(1.0, score)), 2)
    return HybridSignal(
        symbol=quote.symbol,
        signal=signal,
        signal_class=signal_class,
        confidence=confidence,
        asset_value_nrs=asset_value,
        price_change_pct=price_change_pct,
        reasons=reasons,
        quote=asdict(quote),
    )


def enrich_project_with_nepse(project: dict[str, Any]) -> dict[str, Any]:
    """Attach NEPSE context to a project dictionary in-place and return it."""

    project = dict(project)
    symbol = suggest_nepse_symbol(
        promoter_name=project.get("promoter", ""),
        project_name=project.get("project_name", ""),
        override_symbol=project.get("nepse_symbol"),
        metadata=project,
    )
    project["nepse_symbol"] = symbol

    quote = fetch_live_quote(symbol) if symbol else None
    project["nepse_quote"] = asdict(quote) if quote else None
    project["license_asset_value_nrs"] = license_asset_value_nrs(project.get("capacity_mw", 0) or 0)
    project["hybrid_signal"] = asdict(
        build_hybrid_signal(
            capacity_mw=project.get("capacity_mw", 0) or 0,
            promoter_reliability=float(project.get("promoter_reliability_score", project.get("track_record_score", 0.5)) or 0.5),
            quote=quote,
        )
    )
    return project
