"""Streamlit dashboard for browsing scraped DoED projects."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from src.agents.tools.doed_scraper import run_incremental_doed_sync_sync

DEFAULT_DB_PATH = "data/hydropulse.sqlite"
DEFAULT_PORTAL_URL = "https://doed.gov.np/pages/clhydromorethan1"


def _db_path() -> str:
    return os.getenv("HYDROPULSE_SIGNAL_DB", DEFAULT_DB_PATH)


def _portal_url() -> str:
    return os.getenv("DOED_PORTAL_URL", DEFAULT_PORTAL_URL)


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


def _to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")


def _compact_text(value: Any, max_len: int = 72) -> str:
    text = " ".join(str(value or "").split())
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + "..."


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


def _load_projects(db_path: str) -> pd.DataFrame:
    db = Path(db_path)
    if not db.exists():
        return pd.DataFrame()

    with sqlite3.connect(db_path) as conn:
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
            FROM licenses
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
                "promoter_display": _compact_text(promoter_value, max_len=80),
                "capacity_mw": _coerce_float(capacity_value),
                "license_type": row[3],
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
    st.title("HydroPulse DoED Project Dashboard")
    st.caption("Operations console for live DoED project inventory and ingestion QA")

    db_path = _db_path()
    portal_url = _portal_url()

    with st.sidebar:
        st.subheader("Data Source")
        st.text_input("SQLite DB", value=db_path, disabled=True)
        st.text_input("DoED URL", value=portal_url, disabled=True)

        if st.button("Run Scout Sync", use_container_width=True):
            ok, message = _run_sync(db_path, portal_url)
            if ok:
                st.success(message)
            else:
                st.error(message)

        st.markdown("---")
        st.subheader("Filters")

    df = _load_projects(db_path)
    if df.empty:
        st.warning("No projects found in SQLite yet. Run Scout Sync to populate records.")
        return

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

    inventory_tab, risk_tab = st.tabs(["Project Inventory", "Risk Queue"])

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
            use_container_width=True,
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
            use_container_width=True,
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
                        "promoter_display",
                        "capacity_mw",
                        "location",
                        "license_type",
                        "last_seen_at",
                    ]
                ],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "risk_score": st.column_config.NumberColumn("Risk Score", help="3 = all critical fields missing"),
                    "risk_reason": st.column_config.TextColumn("Missing Fields"),
                    "project_name_display": st.column_config.TextColumn("Project"),
                    "promoter_display": st.column_config.TextColumn("Promoter"),
                    "capacity_mw": st.column_config.NumberColumn("Capacity (MW)", format="%.3f"),
                },
            )

            with st.expander("Show Full Project Names In Queue"):
                st.dataframe(
                    high_risk[["project_id", "project_name", "promoter", "risk_reason", "risk_score"]],
                    use_container_width=True,
                    hide_index=True,
                )

            st.download_button(
                "Download Risk Queue CSV",
                data=_to_csv_bytes(high_risk),
                file_name="hydropulse_risk_queue.csv",
                mime="text/csv",
                use_container_width=True,
            )


if __name__ == "__main__":
    main()
