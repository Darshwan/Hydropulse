"""Streamlit dashboard for browsing scraped DoED projects."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from src.analytics.promoter_profile import (
    canonicalize_promoter_name,
    is_completed_status,
    refresh_promoter_metrics,
)
from src.doed_scraper import (
    ensure_investment_projects_view,
    get_recent_merge_history,
    get_recent_rejections,
    get_recent_sync_runs,
    run_incremental_doed_sync_sync,
)
from src.financial.nepse_market import (
    build_hybrid_signal,
    NepseQuote,
    fetch_live_quote,
    license_asset_value_nrs,
    suggest_nepse_symbol,
)
from src.financial.ppa_calculator import estimate_ppa_revenue, normalize_project_type
from src.financial.valuation import estimate_valuation_range

DEFAULT_DB_PATH = "data/hydropulse.sqlite"
DEFAULT_PORTAL_URL = "https://doed.gov.np/pages/clhydromorethan1"
DEFAULT_EXPECTED_PROJECT_COUNT = 257
DEFAULT_EXPECTED_TOTAL_MW = 10936.058
CAPACITY_TOLERANCE_MW = 0.5
NEPSE_CACHE_TTL_SECONDS = 300


def _db_path() -> str:
    return os.getenv("HYDROPULSE_SIGNAL_DB", DEFAULT_DB_PATH)


def _portal_url() -> str:
    return os.getenv("DOED_PORTAL_URL", DEFAULT_PORTAL_URL)


def _expected_project_count() -> int:
    value = os.getenv("HYDROPULSE_EXPECTED_PROJECT_COUNT", str(DEFAULT_EXPECTED_PROJECT_COUNT))
    try:
        return max(1, int(value))
    except ValueError:
        return DEFAULT_EXPECTED_PROJECT_COUNT


def _expected_total_mw() -> float:
    value = os.getenv("HYDROPULSE_EXPECTED_TOTAL_MW", str(DEFAULT_EXPECTED_TOTAL_MW))
    try:
        return max(0.0, float(value))
    except ValueError:
        return DEFAULT_EXPECTED_TOTAL_MW


def _coerce_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)

    text = str(value).strip().replace(",", "")
    if not text:
        return None

    out = ""
    decimal_seen = False
    sign_seen = False
    for ch in text:
        if ch.isdigit():
            out += ch
            continue
        if ch in "+-" and not sign_seen and not out:
            out += ch
            sign_seen = True
            continue
        if ch == "." and not decimal_seen:
            out += ch
            decimal_seen = True

    if out in {"", "+", "-", ".", "+.", "-."}:
        return None

    try:
        return float(out)
    except ValueError:
        return None


def _derive_status(metadata: dict[str, Any]) -> str:
    status_raw = str(metadata.get("status", "")).strip().lower()
    remarks_raw = str(metadata.get("remarks", "")).strip().lower()
    validity_raw = str(metadata.get("validity", "") or metadata.get("valid_until", "")).strip().lower()
    combined = " ".join([status_raw, remarks_raw, validity_raw]).strip()

    if any(token in combined for token in ["cancel", "cancelled", "canceled", "revoked", "रद्द"]):
        return "canceled"
    if any(token in combined for token in ["expired", "expire", "inactive"]):
        return "expired"
    if not combined:
        return "active"
    return "active"


def _inject_theme() -> None:
    st.markdown(
        """
        <style>
            .stApp {
                background: radial-gradient(1400px 700px at 0% 0%, #ecf7ff 0%, #f7fbff 36%, #fbfdff 70%, #ffffff 100%);
            }
            .hp-banner {
                border: 1px solid #bdd7ee;
                background: linear-gradient(120deg, #0f4c81, #2b78c5);
                color: #f3f9ff;
                padding: 0.9rem 1rem;
                border-radius: 12px;
                margin: 0.5rem 0 1rem 0;
                font-size: 0.95rem;
                font-weight: 500;
                letter-spacing: 0.02em;
            }
            .hp-verdict {
                border-radius: 12px;
                padding: 0.9rem 1rem;
                border: 1px solid #c6d8ea;
                margin: 0.6rem 0 0.8rem 0;
            }
            .hp-verdict.good {
                background: linear-gradient(135deg, #e8f7ed, #f7fff9);
                border-color: #9bd5aa;
                color: #1f5d30;
            }
            .hp-verdict.watch {
                background: linear-gradient(135deg, #fff7e8, #fffdf7);
                border-color: #e5c58f;
                color: #6a4a12;
            }
            .hp-verdict.avoid {
                background: linear-gradient(135deg, #ffecec, #fff8f8);
                border-color: #df9d9d;
                color: #7d2222;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")


def _compact_text(value: Any, max_len: int = 72) -> str:
    text = " ".join(str(value or "").split())
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + "..."


def _format_nrs(value: float | int | None) -> str:
    amount = float(value or 0)
    sign = "-" if amount < 0 else ""
    integer = int(abs(amount))
    if integer < 1000:
        return f"NRs {sign}{integer}"

    raw = str(integer)
    last_three = raw[-3:]
    remaining = raw[:-3]
    chunks: list[str] = []
    while remaining:
        chunks.insert(0, remaining[-2:])
        remaining = remaining[:-2]

    grouped = ",".join(chunks + [last_three])
    return f"NRs {sign}{grouped}"


def _format_nrs_compact(value: float | int | None) -> str:
    """Compact NRS formatter for metric cards to prevent overflow."""

    amount = float(value or 0)
    abs_amount = abs(amount)
    if abs_amount >= 10_000_000_000:
        return f"NRs {amount / 10_000_000_000:.2f} Arab"
    if abs_amount >= 10_000_000:
        return f"NRs {amount / 10_000_000:.2f} Cr"
    if abs_amount >= 100_000:
        return f"NRs {amount / 100_000:.2f} Lakh"
    return _format_nrs(amount)


def _build_risk_queue(df: pd.DataFrame) -> pd.DataFrame:
    queue = df.copy()
    queue["missing_promoter"] = queue["promoter"].fillna("").str.strip().eq("")
    queue["missing_capacity"] = queue["capacity_mw"].isna() | queue["capacity_mw"].fillna(0).eq(0)
    queue["missing_coordinates"] = queue["latitude"].isna() | queue["longitude"].isna()
    queue["risk_score"] = (
        queue["missing_promoter"].astype(int)
        + queue["missing_capacity"].astype(int)
        + queue["missing_coordinates"].astype(int)
    )
    queue["risk_reason"] = (
        queue["missing_promoter"].map({True: "missing_promoter", False: ""})
        + queue["missing_capacity"].map({True: "|missing_capacity", False: ""})
        + queue["missing_coordinates"].map({True: "|missing_coordinates", False: ""})
    ).str.strip("|")
    queue["project_name_display"] = queue["project_name"].map(lambda x: _compact_text(x, max_len=90))

    queue = queue.sort_values(["risk_score", "last_seen_at"], ascending=[False, False])
    return queue


def _infer_project_type(license_type: str, project_name: str) -> str:
    combined = f"{license_type or ''} {project_name or ''}".lower()
    if "peaking" in combined:
        return "peaking_ror"
    if "pror" in combined:
        return "ror"
    if "ror" in combined or "run of river" in combined or "run-off-river" in combined or "run off river" in combined:
        return "ror"
    if "construction" in (license_type or "").lower():
        return "ror"
    return "unknown"


def _build_promoter_trend(projects: pd.DataFrame, normalized_promoter: str) -> pd.DataFrame:
    promoter_df = projects.copy()
    promoter_df["normalized_promoter"] = promoter_df["promoter"].fillna("").map(canonicalize_promoter_name)
    promoter_df = promoter_df[promoter_df["normalized_promoter"] == normalized_promoter]
    if promoter_df.empty:
        return pd.DataFrame()

    promoter_df["issued_dt"] = pd.to_datetime(promoter_df["issued_date"], errors="coerce", utc=True, format="mixed")
    promoter_df = promoter_df.dropna(subset=["issued_dt"]).sort_values("issued_dt")
    if promoter_df.empty:
        return pd.DataFrame()

    promoter_df["capacity_mw_clean"] = promoter_df["capacity_mw"].fillna(0).astype(float)
    promoter_df["completed_capacity"] = promoter_df.apply(
        lambda row: row["capacity_mw_clean"] if is_completed_status(str(row.get("status", ""))) else 0.0,
        axis=1,
    )

    promoter_df["licensed_mw_cum"] = promoter_df["capacity_mw_clean"].cumsum()
    promoter_df["completed_mw_cum"] = promoter_df["completed_capacity"].cumsum()
    promoter_df["success_rate_pct"] = (
        promoter_df["completed_mw_cum"]
        .div(promoter_df["licensed_mw_cum"].replace(0, pd.NA))
        .fillna(0)
        * 100
    )

    return promoter_df[["issued_dt", "licensed_mw_cum", "completed_mw_cum", "success_rate_pct"]].copy()


def _nepse_sentiment(change_pct: float) -> tuple[str, float]:
    if change_pct >= 1.5:
        return "Bullish", 0.05
    if change_pct <= -1.5:
        return "Bearish", -0.05
    return "Neutral", 0.0


def _deal_verdict(
    *,
    promoter_success_rate: float,
    delayed_projects: int,
    total_projects: int,
    payback_base_years: float | None,
    project_type: str,
    nepse_change_pct: float,
    hybrid_boost: float = 0.0,
) -> tuple[str, str, float, list[str]]:
    reasons: list[str] = []
    score = 0.5

    if promoter_success_rate >= 0.6:
        score += 0.22
        reasons.append("Promoter has strong completion ratio.")
    elif promoter_success_rate >= 0.35:
        score += 0.08
        reasons.append("Promoter track record is moderate.")
    else:
        score -= 0.18
        reasons.append("Promoter completion track record is weak.")

    if total_projects > 0:
        delay_ratio = delayed_projects / total_projects
        if delay_ratio > 0.5:
            score -= 0.2
            reasons.append("High share of delayed construction projects.")
        elif delay_ratio > 0.2:
            score -= 0.1
            reasons.append("Some delays in promoter portfolio.")

    if payback_base_years is None:
        score -= 0.1
        reasons.append("Payback could not be estimated from available data.")
    elif payback_base_years <= 10:
        score += 0.18
        reasons.append("Base payback horizon is investment-friendly.")
    elif payback_base_years <= 14:
        score += 0.04
        reasons.append("Base payback horizon is acceptable but not strong.")
    else:
        score -= 0.14
        reasons.append("Base payback horizon is long.")

    if project_type == "unknown":
        score -= 0.05
        reasons.append("Project type is uncertain; estimates use conservative defaults.")

    sentiment, nepse_adjustment = _nepse_sentiment(nepse_change_pct)
    score += nepse_adjustment
    reasons.append(f"NEPSE market context: {sentiment} ({nepse_change_pct:+.2f}%).")

    score += hybrid_boost
    if hybrid_boost > 0:
        reasons.append("Hybrid DoED + NEPSE setup is supportive of a buy signal.")

    final_score = max(0.0, min(1.0, score))
    if final_score >= 0.67:
        return "Good Buy", "good", final_score, reasons
    if final_score >= 0.45:
        return "Watchlist", "watch", final_score, reasons
    return "Avoid", "avoid", final_score, reasons


def _get_cached_nepse_quote(symbol: str) -> tuple[NepseQuote | None, str, float | None]:
    cache_key = f"nepse_quote::{symbol}"
    now = datetime.now(UTC)
    cache = st.session_state.setdefault("nepse_quote_cache", {})
    entry = cache.get(cache_key)

    if entry:
        cached_at = datetime.fromisoformat(str(entry["cached_at"]).replace("Z", "+00:00")).astimezone(UTC)
        age_seconds = (now - cached_at).total_seconds()
        if age_seconds <= NEPSE_CACHE_TTL_SECONDS:
            return entry.get("quote"), "Cached", age_seconds

    quote = fetch_live_quote(symbol)
    if quote is not None:
        cache[cache_key] = {
            "quote": quote,
            "cached_at": now.isoformat().replace("+00:00", "Z"),
        }
        return quote, "Live", 0.0

    if entry:
        cached_at = datetime.fromisoformat(str(entry["cached_at"]).replace("Z", "+00:00")).astimezone(UTC)
        age_seconds = (now - cached_at).total_seconds()
        return entry.get("quote"), "Cached", age_seconds

    return None, "Unavailable", None


def _project_data_quality(selected_project: pd.Series) -> tuple[float, str, list[str]]:
    lat = selected_project.get("latitude")
    lon = selected_project.get("longitude")
    capacity = _coerce_float(selected_project.get("capacity_mw"))
    checks = {
        "Promoter present": bool(str(selected_project.get("promoter") or "").strip()),
        "Capacity present": bool(capacity is not None and capacity > 0),
        "Coordinates present": bool(pd.notna(lat) and pd.notna(lon)),
        "Issued date present": str(selected_project.get("issued_date") or "").strip().lower() not in {"", "unknown"},
        "License number present": str(selected_project.get("license_number") or "").strip().upper() not in {"", "UNKNOWN"},
        "Type confidence": str(selected_project.get("project_type") or "unknown") != "unknown",
    }

    passed = sum(1 for ok in checks.values() if ok)
    score = round((passed / len(checks)) * 100.0, 1)
    if score >= 85:
        label = "High"
    elif score >= 60:
        label = "Medium"
    else:
        label = "Low"

    missing = [name for name, ok in checks.items() if not ok]
    return score, label, missing


def _load_projects(db_path: str) -> pd.DataFrame:
    db = Path(db_path)
    if not db.exists():
        return pd.DataFrame()

    with sqlite3.connect(db_path) as conn:
        ensure_investment_projects_view(conn)
        rows = conn.execute(
            """
            SELECT
                project_id,
                project_name,
                location,
                license_type,
                issued_date,
                authority,
                license_number,
                source_url,
                metadata_json,
                first_seen_at,
                last_seen_at
            FROM investment_projects
            ORDER BY last_seen_at DESC
            """
        ).fetchall()

    projects: list[dict[str, Any]] = []
    for row in rows:
        metadata = {}
        try:
            metadata = json.loads(row[8]) if row[8] else {}
        except json.JSONDecodeError:
            metadata = {}

        capacity_value = metadata.get("capacity_mw")
        if capacity_value is None:
            capacity_value = metadata.get("Capacity (MW)")
        if capacity_value is None:
            capacity_value = metadata.get("column_2")
        promoter_value = metadata.get("promoter")
        if not promoter_value:
            promoter_value = metadata.get("Promoter")

        lat = metadata.get("latitude_decimal")
        lon = metadata.get("longitude_decimal")

        projects.append(
            {
                "project_id": row[0],
                "project_name": row[1],
                "project_name_display": _compact_text(row[1], max_len=90),
                "location": row[2],
                "promoter": promoter_value,
                "promoter_display": str(promoter_value or "Unknown").strip() or "Unknown",
                "capacity_mw": _coerce_float(capacity_value),
                "license_type": row[3],
                "project_type": _infer_project_type(row[3], row[1]),
                "status": _derive_status(metadata),
                "issued_date": row[4],
                "authority": row[5],
                "license_number": row[6],
                "source_url": row[7],
                "latitude": _coerce_float(lat),
                "longitude": _coerce_float(lon),
                "first_seen_at": row[9],
                "last_seen_at": row[10],
            }
        )

    df = pd.DataFrame(projects)
    if not df.empty:
        df["first_seen_at"] = pd.to_datetime(df["first_seen_at"], errors="coerce", utc=True)
        df["last_seen_at"] = pd.to_datetime(df["last_seen_at"], errors="coerce", utc=True)
    return df


def _reconciliation_status(df: pd.DataFrame) -> dict[str, Any]:
    expected_count = _expected_project_count()
    expected_mw = _expected_total_mw()
    actual_count = int(len(df))
    actual_mw = float(df["capacity_mw"].fillna(0).sum()) if not df.empty else 0.0

    count_ok = actual_count == expected_count
    mw_ok = abs(actual_mw - expected_mw) <= CAPACITY_TOLERANCE_MW
    ok = count_ok and mw_ok

    return {
        "ok": ok,
        "count_ok": count_ok,
        "mw_ok": mw_ok,
        "expected_count": expected_count,
        "actual_count": actual_count,
        "expected_mw": expected_mw,
        "actual_mw": actual_mw,
        "delta_mw": actual_mw - expected_mw,
    }


def _load_promoter_profiles(db_path: str) -> pd.DataFrame:
    db = Path(db_path)
    if not db.exists():
        return pd.DataFrame()

    refresh_promoter_metrics(db_path)
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                promoter_name,
                normalized_promoter,
                total_projects,
                completed_projects,
                total_licensed_mw,
                completed_mw,
                delayed_construction_projects,
                success_rate,
                refreshed_at
            FROM PromoterProfile
            ORDER BY success_rate DESC, total_licensed_mw DESC
            """
        ).fetchall()

    if not rows:
        return pd.DataFrame()

    profiles = pd.DataFrame(
        rows,
        columns=[
            "promoter_name",
            "normalized_promoter",
            "total_projects",
            "completed_projects",
            "total_licensed_mw",
            "completed_mw",
            "delayed_construction_projects",
            "success_rate",
            "refreshed_at",
        ],
    )
    profiles["refreshed_at"] = pd.to_datetime(profiles["refreshed_at"], errors="coerce", utc=True)
    return profiles


def _run_sync(db_path: str, portal_url: str) -> tuple[bool, str]:
    try:
        signals = run_incremental_doed_sync_sync(
            portal_url=portal_url,
            sqlite_path=db_path,
            headless=True,
        )
        return True, f"Sync complete: {len(signals)} new incremental signal(s)."
    except Exception as exc:
        return False, f"Sync failed: {exc}"


def main() -> None:
    st.set_page_config(page_title="HydroPulse DoED Dashboard", layout="wide")
    _inject_theme()
    st.title("HydroPulse DoED Project Dashboard")
    st.caption("Operations console for live DoED project inventory and ingestion QA")
    st.markdown(
        '<div class="hp-banner">Live Data Mode: this dashboard reads only from SQLite records generated by DoED scout sync. No demo/sample projects are rendered.</div>',
        unsafe_allow_html=True,
    )

    db_path = _db_path()
    portal_url = _portal_url()

    with st.sidebar:
        st.subheader("Data Source")
        st.text_input("SQLite DB", value=db_path, disabled=True)
        st.text_input("DoED URL", value=portal_url, disabled=True)

        if st.button("Run Scout Sync", width="stretch"):
            ok, message = _run_sync(db_path, portal_url)
            if ok:
                st.success(message)
            else:
                st.error(message)

        st.markdown("---")
        st.subheader("Filters")

    df = _load_projects(db_path)
    if df.empty:
        st.error("No live DoED records found in SQLite. Run Scout Sync to ingest real projects.")
        return

    reconciliation = _reconciliation_status(df)
    if reconciliation["ok"]:
        st.success(
            (
                "Official Reconciliation: PASS | "
                f"Projects {reconciliation['actual_count']}/{reconciliation['expected_count']} | "
                f"Capacity {reconciliation['actual_mw']:.3f}/{reconciliation['expected_mw']:.3f} MW"
            )
        )
    else:
        st.error(
            (
                "Official Reconciliation: DRIFT DETECTED | "
                f"Projects {reconciliation['actual_count']}/{reconciliation['expected_count']} | "
                f"Capacity {reconciliation['actual_mw']:.3f}/{reconciliation['expected_mw']:.3f} MW "
                f"(delta {reconciliation['delta_mw']:+.3f} MW)."
            )
        )
        st.warning("Deal Verdict is temporarily disabled until official reconciliation passes.")

    promoter_profiles = _load_promoter_profiles(db_path)

    license_types = ["All"] + sorted(x for x in df["license_type"].dropna().unique().tolist())
    statuses = ["All"] + sorted(x for x in df["status"].dropna().unique().tolist())
    authorities = ["All"] + sorted(x for x in df["authority"].dropna().unique().tolist())

    with st.sidebar:
        selected_license = st.selectbox("License Type", options=license_types, index=0)
        selected_status = st.selectbox("Status", options=statuses, index=0)
        selected_authority = st.selectbox("Authority", options=authorities, index=0)
        max_capacity = float(df["capacity_mw"].fillna(0).max()) if not df["capacity_mw"].dropna().empty else 0.0
        min_capacity_filter, max_capacity_filter = st.slider(
            "Capacity Range (MW)",
            min_value=0.0,
            max_value=max(1.0, max_capacity),
            value=(0.0, max(1.0, max_capacity)),
        )
        coords_only = st.checkbox("Only Projects With Coordinates", value=False)
        risk_top_n = st.slider("Risk Queue Size", min_value=10, max_value=200, value=50, step=10)

    search = st.text_input("Search projects/promoters/locations")
    filtered = df.copy()

    if selected_license != "All":
        filtered = filtered[filtered["license_type"] == selected_license]

    if selected_status != "All":
        filtered = filtered[filtered["status"] == selected_status]

    if selected_authority != "All":
        filtered = filtered[filtered["authority"] == selected_authority]

    filtered = filtered[
        filtered["capacity_mw"].fillna(0).between(min_capacity_filter, max_capacity_filter)
    ]

    if coords_only:
        filtered = filtered[
            filtered["latitude"].notna() & filtered["longitude"].notna()
        ]

    if search.strip():
        q = search.strip().lower()
        mask = (
            filtered["project_name"].fillna("").str.lower().str.contains(q)
            | filtered["promoter"].fillna("").str.lower().str.contains(q)
            | filtered["location"].fillna("").str.lower().str.contains(q)
        )
        filtered = filtered[mask]

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Projects", len(df))
    col2.metric("Filtered Projects", len(filtered))
    col3.metric("With Coordinates", int((filtered["latitude"].notna() & filtered["longitude"].notna()).sum()))
    col4.metric("Unique Promoters", int(filtered["promoter"].fillna("").replace("", pd.NA).dropna().nunique()))

    latest_seen = filtered["last_seen_at"].dropna().max() if not filtered.empty else None
    if latest_seen is not None:
        st.caption(f"Last observed update: {latest_seen.strftime('%Y-%m-%d %H:%M:%S UTC')}")

    inventory_tab, analysis_tab, risk_tab, ops_tab = st.tabs(["Project Inventory", "Investment Analysis", "Risk Queue", "Ops Monitoring"])

    with inventory_tab:
        st.subheader("Project Inventory")
        st.dataframe(
            filtered[
                [
                    "project_id",
                    "project_name_display",
                    "promoter_display",
                    "capacity_mw",
                    "location",
                    "license_type",
                    "status",
                    "latitude",
                    "longitude",
                    "last_seen_at",
                    "source_url",
                ]
            ],
            width="stretch",
            hide_index=True,
            column_config={
                "project_name_display": st.column_config.TextColumn("Project"),
                "promoter_display": st.column_config.TextColumn("Promoter"),
                "source_url": st.column_config.LinkColumn("Source URL"),
                "capacity_mw": st.column_config.NumberColumn("Capacity (MW)", format="%.3f"),
                "latitude": st.column_config.NumberColumn("Latitude", format="%.6f"),
                "longitude": st.column_config.NumberColumn("Longitude", format="%.6f"),
                "status": st.column_config.TextColumn("Status"),
            },
        )

        st.download_button(
            "Download Filtered CSV",
            data=_to_csv_bytes(filtered),
            file_name="hydropulse_filtered_projects.csv",
            mime="text/csv",
            width="stretch",
        )

    with analysis_tab:
        st.subheader("Promoter Track Record + PPA & ROI Analysis")
        if filtered.empty:
            st.info("No projects match current filters.")
        else:
            options = filtered[["project_id", "project_name", "promoter", "capacity_mw", "project_type"]].copy()
            options["label"] = (
                options["project_name"].fillna("Unknown")
                + " | "
                + options["promoter"].fillna("Unknown")
                + " | "
                + options["capacity_mw"].fillna(0).astype(float).round(2).astype(str)
                + " MW"
            )

            option_map = dict(zip(options["project_id"], options["label"]))
            selected_project_id = st.selectbox(
                "Select Project For Investment Analysis",
                options=options["project_id"].tolist(),
                format_func=lambda pid: option_map.get(pid, str(pid)),
            )
            project_id = selected_project_id
            selected_project = filtered.loc[filtered["project_id"] == project_id].iloc[0]

            normalized = canonicalize_promoter_name(selected_project.get("promoter") or "")
            promoter_profile = None
            if not promoter_profiles.empty:
                hits = promoter_profiles.loc[promoter_profiles["normalized_promoter"] == normalized]
                if not hits.empty:
                    promoter_profile = hits.iloc[0]

            ppa = estimate_ppa_revenue(
                capacity_mw=float(selected_project.get("capacity_mw") or 0),
                project_type=normalize_project_type(selected_project.get("project_type") or "unknown"),
                scenario=st.selectbox("Financial Scenario", options=["base", "upside", "downside"], index=0),
            )
            valuation = estimate_valuation_range(
                capacity_mw=float(selected_project.get("capacity_mw") or 0),
                annual_revenue_nrs=ppa.annual_revenue_nrs,
            )

            suggested_symbol = suggest_nepse_symbol(
                promoter_name=str(selected_project.get("promoter") or ""),
                project_name=str(selected_project.get("project_name") or ""),
                metadata=dict(selected_project),
            )
            nepse_symbol = st.text_input(
                "NEPSE Symbol",
                value=suggested_symbol or "",
                help="Auto-suggested from promoter name. Override if the listed ticker differs.",
            ).strip().upper()
            if nepse_symbol:
                live_quote, quote_status, quote_age_seconds = _get_cached_nepse_quote(nepse_symbol)
            else:
                live_quote, quote_status, quote_age_seconds = None, "Unavailable", None
            hybrid_signal = build_hybrid_signal(
                capacity_mw=float(selected_project.get("capacity_mw") or 0),
                promoter_reliability=float(promoter_profile["success_rate"]) if promoter_profile is not None else 0.5,
                quote=live_quote,
            )
            hybrid_boost = 0.12 if hybrid_signal.signal == "BUY SIGNAL" else 0.05 if hybrid_signal.signal == "WATCH SIGNAL" else 0.0

            m1, m2, m3, m4 = st.columns(4)
            with m1:
                st.markdown("**Promoter**")
                st.markdown(
                    f"<div style='font-size:0.95rem; line-height:1.4; white-space:normal; word-break:break-word;'>{selected_project.get('promoter') or 'Unknown'}</div>",
                    unsafe_allow_html=True,
                )
            m2.metric("Project Type", ppa.project_type)
            m3.metric("Annual PPA Revenue", _format_nrs_compact(ppa.annual_revenue_nrs))
            m4.metric("Base Construction Cost", _format_nrs_compact(valuation.construction_cost_base_nrs))

            st.markdown("#### Hybrid DoED + NEPSE Signal")
            h1, h2, h3, h4 = st.columns(4)
            h1.metric("License Asset Value", _format_nrs_compact(license_asset_value_nrs(float(selected_project.get("capacity_mw") or 0))))
            h2.metric("Signal", hybrid_signal.signal)
            h3.metric("NEPSE Signal Confidence", f"{float(hybrid_signal.confidence) * 100:.1f}%")
            h4.metric("Live NEPSE Price", _format_nrs_compact(live_quote.last_traded_price if live_quote else None))
            if quote_status == "Cached" and quote_age_seconds is not None:
                st.caption(f"NEPSE Quote Status: Cached ({int(quote_age_seconds)}s old)")
            else:
                st.caption(f"NEPSE Quote Status: {quote_status}")

            if live_quote is None:
                st.warning("Live NEPSE quote unavailable for this symbol in the current session. The hybrid verdict will use DoED-only context.")
            else:
                st.caption(
                    f"{live_quote.symbol} last traded at {_format_nrs(live_quote.last_traded_price)} vs previous close {_format_nrs(live_quote.previous_close_price)} ({live_quote.day_change_pct:+.2f}%)."
                )
                st.caption("; ".join(hybrid_signal.reasons))

            quality_score, quality_label, quality_missing = _project_data_quality(selected_project)
            q1, q2 = st.columns([1, 2])
            q1.metric("Data Quality Score", f"{quality_score:.1f}/100")
            q2.markdown(f"**Data Quality:** {quality_label}")
            if quality_missing:
                st.caption("Missing/weak fields: " + ", ".join(quality_missing))

            st.markdown(f"#### Deal Verdict - {selected_project.get('project_name') or 'Unknown Project'}")
            nepse_col1, nepse_col2, nepse_col3 = st.columns([1, 1, 1.2])
            with nepse_col1:
                nepse_index = st.number_input(
                    "NEPSE Index (manual)",
                    min_value=0.0,
                    value=2000.0,
                    step=1.0,
                )
            with nepse_col2:
                nepse_change_pct = st.number_input(
                    "NEPSE Day Change %",
                    min_value=-15.0,
                    max_value=15.0,
                    value=0.0,
                    step=0.1,
                )
            with nepse_col3:
                st.markdown(
                    "Small NEPSE add-on: use daily index context to stress-test decision confidence. "
                    "(Kept manual because public endpoints are unstable/limited.)"
                )
                st.caption(f"Current input context: NEPSE {nepse_index:,.2f} ({nepse_change_pct:+.2f}%).")
                st.caption(f"Tariff source: {ppa.rates_source}")

            promoter_success_rate = float(promoter_profile["success_rate"]) if promoter_profile is not None else 0.0
            delayed_projects = int(promoter_profile["delayed_construction_projects"]) if promoter_profile is not None else 0
            total_projects = int(promoter_profile["total_projects"]) if promoter_profile is not None else 0
            verdict, verdict_class, verdict_score, verdict_reasons = _deal_verdict(
                promoter_success_rate=promoter_success_rate,
                delayed_projects=delayed_projects,
                total_projects=total_projects,
                payback_base_years=valuation.payback_base_years,
                project_type=ppa.project_type,
                nepse_change_pct=float(nepse_change_pct),
                hybrid_boost=hybrid_boost,
            )

            if reconciliation["ok"]:
                st.markdown(
                    f"""
                    <div class="hp-verdict {verdict_class}">
                        <div style="font-size: 1.15rem; font-weight: 700;">Verdict: {verdict}</div>
                        <div style="margin-top: 0.35rem;">Verdict Confidence: {verdict_score * 100:.1f}/100</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                for reason in verdict_reasons:
                    st.caption(f"- {reason}")
            else:
                st.info(
                    "Verdict disabled: official dataset check is not passing. "
                    "Use inventory/risk tabs to resolve data drift, then rerun sync."
                )

            c1, c2 = st.columns([1.2, 1])

            with c1:
                st.markdown("#### Promoter Track Record")
                if promoter_profile is None:
                    st.warning("No promoter profile found yet for this promoter. Run sync again after more licenses are ingested.")
                else:
                    s1, s2, s3, s4 = st.columns(4)
                    s1.metric("Success Rate", f"{float(promoter_profile['success_rate']) * 100:.1f}%")
                    s2.metric("Completed MW", f"{float(promoter_profile['completed_mw']):,.2f}")
                    s3.metric("Total Licensed MW", f"{float(promoter_profile['total_licensed_mw']):,.2f}")
                    s4.metric("Delayed Construction", int(promoter_profile["delayed_construction_projects"]))

                    st.dataframe(
                        pd.DataFrame(
                            {
                                "Metric": [
                                    "Promoter",
                                    "Completed Projects",
                                    "Total Projects",
                                    "Profile Refreshed At",
                                ],
                                "Value": [
                                    str(promoter_profile["promoter_name"]),
                                    str(int(promoter_profile["completed_projects"])),
                                    str(int(promoter_profile["total_projects"])),
                                    str(promoter_profile["refreshed_at"]),
                                ],
                            }
                        ),
                        hide_index=True,
                        width="stretch",
                    )

            with c2:
                st.markdown("#### PPA & ROI Estimator")
                sensitivity_rows: list[dict[str, Any]] = []
                for scenario_name in ["downside", "base", "upside"]:
                    scenario_ppa = estimate_ppa_revenue(
                        capacity_mw=float(selected_project.get("capacity_mw") or 0),
                        project_type=normalize_project_type(selected_project.get("project_type") or "unknown"),
                        scenario=scenario_name,
                    )
                    scenario_val = estimate_valuation_range(
                        capacity_mw=float(selected_project.get("capacity_mw") or 0),
                        annual_revenue_nrs=scenario_ppa.annual_revenue_nrs,
                    )
                    sensitivity_rows.append(
                        {
                            "Scenario": scenario_name.title(),
                            "Annual Revenue (NRS)": _format_nrs(scenario_ppa.annual_revenue_nrs),
                            "Base Cost (NRS)": _format_nrs(scenario_val.construction_cost_base_nrs),
                            "Base Payback (Years)": scenario_val.payback_base_years,
                        }
                    )

                scenario_df = pd.DataFrame(
                    [
                        {
                            "Scenario": "Low",
                            "Construction Cost (NRS)": _format_nrs(valuation.construction_cost_low_nrs),
                            "Payback (Years)": valuation.payback_low_years,
                        },
                        {
                            "Scenario": "Base",
                            "Construction Cost (NRS)": _format_nrs(valuation.construction_cost_base_nrs),
                            "Payback (Years)": valuation.payback_base_years,
                        },
                        {
                            "Scenario": "High",
                            "Construction Cost (NRS)": _format_nrs(valuation.construction_cost_high_nrs),
                            "Payback (Years)": valuation.payback_high_years,
                        },
                    ]
                )
                st.dataframe(
                    scenario_df,
                    hide_index=True,
                    width="stretch",
                    column_config={
                        "Construction Cost (NRS)": st.column_config.TextColumn(),
                        "Payback (Years)": st.column_config.NumberColumn(format="%.2f"),
                    },
                )

                st.caption(
                    f"Seasonal split: Dry {ppa.dry_energy_mwh:,.0f} MWh @ NRs {ppa.dry_rate_nrs_per_kwh:.2f}/kWh, "
                    f"Wet {ppa.wet_energy_mwh:,.0f} MWh @ NRs {ppa.wet_rate_nrs_per_kwh:.2f}/kWh"
                )
                st.caption("Calibration notes: " + " | ".join(ppa.calibration_notes))

                st.markdown("##### Scenario Sensitivity")
                st.dataframe(
                    pd.DataFrame(sensitivity_rows),
                    hide_index=True,
                    width="stretch",
                    column_config={
                        "Base Payback (Years)": st.column_config.NumberColumn(format="%.2f"),
                    },
                )

            st.markdown("#### Promoter Historical Trends")
            trend_df = _build_promoter_trend(df, normalized)
            if trend_df.empty:
                st.info("Not enough dated promoter records to build trend charts yet.")
            else:
                trend_success = trend_df[["issued_dt", "success_rate_pct"]].set_index("issued_dt")
                trend_mw = trend_df[["issued_dt", "licensed_mw_cum", "completed_mw_cum"]].set_index("issued_dt")

                t1, t2 = st.columns(2)
                with t1:
                    st.caption("Success Rate (%) over project issuance timeline")
                    st.line_chart(trend_success, height=260, width="stretch")
                with t2:
                    st.caption("Cumulative Licensed vs Completed MW")
                    st.line_chart(trend_mw, height=260, width="stretch")

            if not promoter_profiles.empty:
                st.markdown("#### Promoter Leaderboard (Live Portfolio Track Record)")
                board = promoter_profiles.copy()
                board["success_rate_pct"] = board["success_rate"].astype(float) * 100
                st.dataframe(
                    board[
                        [
                            "promoter_name",
                            "total_projects",
                            "completed_projects",
                            "total_licensed_mw",
                            "completed_mw",
                            "success_rate_pct",
                            "delayed_construction_projects",
                        ]
                    ],
                    hide_index=True,
                    width="stretch",
                    column_config={
                        "promoter_name": st.column_config.TextColumn("Promoter"),
                        "success_rate_pct": st.column_config.NumberColumn("Success Rate (%)", format="%.2f"),
                        "total_licensed_mw": st.column_config.NumberColumn("Total Licensed MW", format="%.2f"),
                        "completed_mw": st.column_config.NumberColumn("Completed MW", format="%.2f"),
                    },
                )

    with risk_tab:
        st.subheader("Risk Queue")
        risk_queue = _build_risk_queue(filtered)
        high_risk = risk_queue[risk_queue["risk_score"] > 0].head(risk_top_n)

        st.metric("Projects Requiring Data QA", len(risk_queue[risk_queue["risk_score"] > 0]))

        if high_risk.empty:
            st.success("No projects with missing critical fields in current filter.")
        else:
            st.dataframe(
                high_risk[
                    [
                        "risk_score",
                        "risk_reason",
                        "project_id",
                        "project_name_display",
                            "promoter",
                        "capacity_mw",
                        "location",
                        "license_type",
                        "last_seen_at",
                    ]
                ],
                width="stretch",
                hide_index=True,
                column_config={
                    "risk_score": st.column_config.NumberColumn("Risk Score", help="3 = all critical fields missing"),
                    "risk_reason": st.column_config.TextColumn("Missing Fields"),
                    "project_name_display": st.column_config.TextColumn("Project"),
                    "promoter": st.column_config.TextColumn("Promoter"),
                    "capacity_mw": st.column_config.NumberColumn("Capacity (MW)", format="%.3f"),
                },
            )

            with st.expander("Show Full Project Names In Queue"):
                st.dataframe(
                    high_risk[["project_id", "project_name", "promoter", "risk_reason", "risk_score"]],
                    width="stretch",
                    hide_index=True,
                )

            st.download_button(
                "Download Risk Queue CSV",
                data=_to_csv_bytes(high_risk),
                file_name="hydropulse_risk_queue.csv",
                mime="text/csv",
                width="stretch",
            )

    with ops_tab:
        st.subheader("Daily Sync Monitoring")
        runs = get_recent_sync_runs(db_path, limit=30)
        if not runs:
            st.info("No sync run history yet. Run Scout Sync to start monitoring.")
        else:
            runs_df = pd.DataFrame(runs)
            runs_df["started_at"] = pd.to_datetime(runs_df["started_at"], errors="coerce", utc=True)
            runs_df = runs_df.sort_values("started_at", ascending=False)
            latest_run = runs_df.iloc[0]

            o1, o2, o3, o4 = st.columns(4)
            o1.metric("Fetched Rows", int(latest_run["fetched_rows"]))
            o2.metric("Accepted Rows", int(latest_run["accepted_rows"]))
            o3.metric("Rejected Rows", int(latest_run["rejected_rows"]))
            o4.metric("Emitted Signals", int(latest_run["emitted_signals"]))

            anomaly_level = str(latest_run["anomaly_level"])
            if anomaly_level == "critical":
                st.error("Latest sync anomaly level: CRITICAL")
            elif anomaly_level == "warning":
                st.warning("Latest sync anomaly level: WARNING")
            else:
                st.success("Latest sync anomaly level: OK")

            latest_reasons = latest_run.get("anomaly_reasons") or []
            if latest_reasons:
                for reason in latest_reasons:
                    st.caption(f"- {reason}")

            st.markdown("##### Recent Sync Runs")
            st.dataframe(
                runs_df[
                    [
                        "started_at",
                        "fetched_rows",
                        "accepted_rows",
                        "rejected_rows",
                        "inserted_rows",
                        "merged_rows",
                        "refreshed_rows",
                        "emitted_signals",
                        "accepted_capacity_mw",
                        "anomaly_level",
                    ]
                ],
                hide_index=True,
                width="stretch",
                column_config={
                    "accepted_capacity_mw": st.column_config.NumberColumn("Accepted MW", format="%.3f"),
                },
            )

            st.markdown("##### Merge History")
            merge_rows = get_recent_merge_history(db_path, limit=40)
            if merge_rows:
                merge_df = pd.DataFrame(merge_rows)
                st.dataframe(
                    merge_df[["occurred_at", "action", "reason", "incoming_license_key", "target_license_key"]],
                    hide_index=True,
                    width="stretch",
                )
            else:
                st.caption("No merge history recorded yet.")

            st.markdown("##### Rejected Rows")
            rejected_rows = get_recent_rejections(db_path, limit=40)
            if rejected_rows:
                rejected_df = pd.DataFrame(rejected_rows)
                st.dataframe(
                    rejected_df[["occurred_at", "reason", "source_url"]],
                    hide_index=True,
                    width="stretch",
                )
            else:
                st.caption("No rejected rows recorded yet.")


if __name__ == "__main__":
    main()
